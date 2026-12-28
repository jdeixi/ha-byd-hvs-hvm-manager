"""Lade-Grenze (höchste Ladeleistung aus PV) ohne Home Assistant – 1.x B-102, Z-011 im Backlog 2.0.

Übertragen aus dem Blueprint ``fronius_akku_lade_grenze(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``a2f6ff9``
(Paket 1.79.0). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand
``dev/s1/lade_grenze_s1.py`` fährt Blueprint und Ablauf durch dieselben Szenarien und vergleicht alles, was geschrieben
und gemeldet wird (S-1).

Der Akku lädt höchstens mit der eingestellten Leistung (Standard 5 kW) – ab einem Ladestand (Standard 80 %) oder immer.
Nur beim Laden aus PV im Akku-Modus „Automatik“. Lädt der Akku mit mindestens 80 % der Grenze, wählt die Lade-Grenze den
Speicher-Steuermodus „PV-Ladebegrenzung“ (bis zu drei Versuche) und schreibt die Grenze in die Zahl „PV-Ladebegrenzung“
(nach dem Wählen auf deren Maximum gekürzt). Steht ihre Grenze, prüft jeder Takt die Zahl (± 60 W) und merkt sich, seit
wann der Akku nicht mehr lädt. Gelöst wird nach 2 min ohne Laden (< 50 W), 3 Punkte unter dem Startwert, bei Stromausfall
oder wenn die Stufe nicht mehr „Aktiv“ ist: Zahl aufs Maximum, „auto“ (drei Versuche), danach ein Skript. Während Laden &
Halten das Entladen sperrt („Entladen sperren“), schreibt sie nur die Zahl. Die Lade-Bremse hat Vorrang. Andere Modi
(Laden aus Netz, Entladen, Ladesperre, Kalibrierhilfe): nichts schreiben, Merker leeren.

**Kurze Ausfälle** (1.x B-238): Liefert ein Sensor des Akkus erst seit weniger als 15 Minuten keine Zahl, bleibt, was eingestellt ist, und
nichts Neues beginnt. Danach gilt: Ladestand unbekannt (lösen), 0 W, ein Turm. Beginn und Ende werden gleich gesichert (B-251).

**Merker** (Text-Helfer, JSON wie ``to_json``): ``s`` („an“ = begrenzt, „beob“ = nur beobachtet), ``w`` Grenze in W,
``t`` seit wann, ``q`` lädt nicht seit, ``f`` letzte Warnung (höchstens alle 30 min), ``b`` würde begrenzen, ``g``
„halten“. Die Lade-Bremse liest ihn beim Lösen (ab 1.53.0).

**Zwei Stufen:** Die Stufe der Lade-Grenze ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer ausführt
(Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: single, max_exceeded: silent):** Läuft ein Lauf, verfallen weitere Auslöser still. Stufe
und Merker gelten ab dem Auslösen (oberste Variablen), alles andere liest der Lauf beim Start. Variablen gehen wie in
Skripten durch „ausgeben und wieder lesen“ (``_nativ``).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from typing import Any

from .ablauf import (
    SICHERN,
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufZustand,
    Lauf,
    Logbuch,
    Meldung,
    Pause,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    kurz_weg,
    runden,
    watt,
    zahl,
)
from .lastspitzen_kern import _json, _nativ
from .sprachen import helferwert, komma, logsprache, texte

AUTOMATIK = "Automatik"
AUS, BEOBACHTEN, AKTIV = "Aus", "Nur beobachten", "Aktiv"  # Werte des Helfers „Stufe der Lade-Grenze“ (auch englisch)
INSELNETZ = ("off_grid", "off_grid_operating")

TEXTE = {
    "de": {
        "log": "Akku Lade-Grenze",
        "titel": "Akku – Lade-Grenze",
        "lage": "lädt {kw} kW · Ladestand {soc}",
        "l_stufe": "Stufe „{stufe}“",
        "l_notstrom": "Stromausfall",
        "l_unlesbar": "Ladestand nicht lesbar",
        "l_soc": "Ladestand unter {soc} %",
        "l_laedt": "lädt nicht mehr",
        "geloest": "gelöst ({grund}) · {lage}",
        "auto_nein": "Achtung: Der Speicher-Steuermodus ließ sich nicht zurück auf „{opt}“ stellen (steht auf „{ist}“). Der "
                     "Akku lädt weiter höchstens mit der Grenze. Neuer Versuch im nächsten Takt.",
        "geaendert": "begrenzt die Ladeleistung jetzt auf {p} (geändert) · {lage}",
        "nachgestellt": "PV-Ladebegrenzung stand auf {zahl} W – auf {p} nachgestellt",
        "zahl_nein": "Achtung: Die PV-Ladebegrenzung ließ sich nicht auf {p} stellen (steht auf {ist})",
        "halten_nein": "Achtung: Die PV-Ladebegrenzung ließ sich nicht auf {ziel} W stellen (steht auf {ist})",
        "halten": "begrenzt die Ladeleistung auf {p}, während das Entladen gesperrt ist · {lage}",
        "halten_geloest": "gelöst ({grund}) – das Entladen bleibt gesperrt",
        "anderer_modus": "anderer Akku-Modus",
        "pv_nein": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“) – der Akku "
                   "lädt ohne Grenze. Neuer Versuch im nächsten Takt.",
        "begrenzt": "begrenzt die Ladeleistung auf {p} · {lage}",
        "begrenzt_nein": "Achtung: Die PV-Ladebegrenzung ließ sich nicht auf {p} stellen (steht auf {ist}) – neuer Versuch "
                         "im nächsten Takt",
        "wuerde": "würde die Ladeleistung auf {p} begrenzen (nur beobachtet) · {lage}",
        "wuerde_loesen": "würde lösen (nur beobachtet) · {lage}",
        "pause": "Pause: Speicher-Steuermodus steht auf „{wr}“",
        "wieder_auto": "Wechselrichter steht wieder auf „{opt}“ – die Grenze greift wieder, sobald der Akku nahe an ihr lädt",
    },
    "en": {
        "log": "Battery charge limit",
        "titel": "Battery – charge limit",
        "lage": "charging {kw} kW · state of charge {soc}",
        "l_stufe": "stage “{stufe}”",
        "l_notstrom": "power outage",
        "l_unlesbar": "state of charge not readable",
        "l_soc": "state of charge below {soc} %",
        "l_laedt": "no longer charging",
        "geloest": "released ({grund}) · {lage}",
        "auto_nein": "Warning: The storage control mode could not be set back to “{opt}” (it is “{ist}”). The battery keeps "
                     "charging at most with the limit. Next attempt in the next cycle.",
        "geaendert": "limits charging power to {p} now (changed) · {lage}",
        "nachgestellt": "PV charge limit was {zahl} W – set back to {p}",
        "zahl_nein": "Warning: The PV charge limit could not be set to {p} (it is {ist})",
        "halten_nein": "Warning: The PV charge limit could not be set to {ziel} W (it is {ist})",
        "halten": "limits charging power to {p} while discharging is blocked · {lage}",
        "halten_geloest": "released ({grund}) – discharging stays blocked",
        "anderer_modus": "other battery mode",
        "pv_nein": "Warning: The storage control mode could not be set to “{opt}” (it is “{ist}”) – the battery charges "
                   "without a limit. Next attempt in the next cycle.",
        "begrenzt": "limits charging power to {p} · {lage}",
        "begrenzt_nein": "Warning: The PV charge limit could not be set to {p} (it is {ist}) – next attempt in the next cycle",
        "wuerde": "would limit charging power to {p} (observed only) · {lage}",
        "wuerde_loesen": "would release (observed only) · {lage}",
        "pause": "Pause: storage control mode is “{wr}”",
        "wieder_auto": "Inverter is on “{opt}” again – the limit applies again as soon as the battery charges close to it",
    },
}


@dataclass(frozen=True)
class LadeGrenzeRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    soc: str  # Ladestand (%)
    leistung: str  # Akku-Leistung (W oder kW, + = Entladen)
    stufe: str  # Helfer „Stufe der Lade-Grenze“ (Aus / Nur beobachten / Aktiv)
    merker: str  # Text-Helfer „Merker der Lade-Grenze“ (schreibt diese Funktion)
    modus: str  # Akku-Modus der Steuerung
    steuermodus: str  # select „Speicher-Steuermodus“
    pv_grenze: str  # number „PV-Ladebegrenzung“
    werte: str | None = None  # Text-Helfer {"p": W, "s": %, "a": 1 = immer, "t": 1 = je Turm}; ohne: 5000 W ab 80 %
    bremse_eingriff: str | None = None  # Merker „Lade-Bremse greift ein“
    bremse_stufe: str | None = None  # Helfer „Stufe der Lade-Bremse“
    bremse_grenze: str | None = None  # aktuelle Grenze der Lade-Bremse (W)
    backup: tuple[str, ...] = ()  # Binärsensoren „Notstrom an“
    netzstatus: tuple[str, ...] = ()  # Sensoren mit off_grid / off_grid_operating
    tuerme: str | None = None  # Anzahl Türme (byd_hvs „Towers“), nur für „Grenze je Turm“ (1.x 1.63.0)


@dataclass(frozen=True)
class LadeGrenzeEinstellungen:
    opt_auto: str = "auto"
    opt_pv_grenze: str = "pv_charge_limit"
    opt_sperren: str = "block_discharging"
    skript: str | None = None  # Dienst nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
    sprache: str = "de"


def _objekt(t: str) -> dict:
    """``(t | from_json) if t.startswith('{') else {}`` – kein JSON: Fehler wie in HA."""
    v = json.loads(t) if t.startswith("{") else {}
    return v if isinstance(v, dict) else {}


class LadeGrenze:
    """Auslöser und ein Ablauf je Auslöser. Eigener Zustand nur im Merker (Helfer)."""

    MODUS, MAX = "single", 1

    def __init__(self, rollen: LadeGrenzeRollen, einstellungen: LadeGrenzeEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or LadeGrenzeEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        self.komma = komma(logsprache(self.e.sprache))  # Leistungen stehen nur im Logbuch

    def ausloeser(self) -> list:
        r = self.r
        aus: list = [
            # zur Sekunde 15 und 45: nie gleichzeitig mit der Lade-Bremse (Sekunde 0 und 30) am Modbus
            AufTakt("takt", 0, sekunden=30, versatz=15),
            AufZustand("einstellung", tuple(e for e in (r.stufe, r.werte, r.modus) if e), nur_zustand=True),
            # eine andere Funktion hat den Steuermodus umgestellt (z. B. zurück auf „auto“ oder auf „Entladen sperren“)
            AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=10),
        ]
        if r.bremse_eingriff:
            aus.append(AufZustand("bremse_frei", (r.bremse_eingriff,), nach="off", dauer=10))
        aus.append(AufStart("start"))
        return aus

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.soc, r.leistung, r.stufe, r.merker, r.modus, r.steuermodus, r.pv_grenze, r.werte, r.bremse_eingriff,
               r.bremse_stufe, r.bremse_grenze, *r.backup, *r.netzstatus, r.tuerme]
        return [e for e in ids if e]

    def _st(self, w: Welt, e: str | None) -> str:
        return w.zustand(e) if e else "unknown"

    # ---- Schnappschuss: die obersten Variablen gelten ab dem Auslösen ------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        stufe = _nativ(self._st(w, self.r.stufe))
        merker = _nativ(_objekt(self._st(w, self.r.merker)))
        merker = merker if isinstance(merker, dict) else {}
        # im Takt nur, wenn es etwas zu tun gibt (Stufe nicht „Aus“ oder der Merker ist noch nicht leer)
        if a.id == "takt" and stufe in (AUS, "unavailable", "unknown") and merker.get("s", "") == "":
            return None
        return replace(a, daten=(stufe, merker))

    # ---- Texte ------------------------------------------------------------------------------------------------------

    def _kw(self, watt: Any) -> str:
        """``((x / 1000) | round(1) | string)`` mit Komma (deutsch) bzw. ohne „.0“ (englisch)."""
        s = str(round(float(watt) / 1000, 1))
        return s.replace(".", ",").replace(",0", "") if self.komma else s.replace(".0", "")

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e, t = self.r, self.e, self.tl
        stufe, merker = a.daten if a.daten is not None else (_nativ(self._st(w, r.stufe)), {})
        st = lambda x: self._st(w, x)  # noqa: E731
        zahl_jetzt = lambda: zahl(st(r.pv_grenze), -1)  # noqa: E731

        # ---- Variablen am Anfang der Aktionen ----
        werte = _nativ(_objekt(st(r.werte)))
        werte = werte if isinstance(werte, dict) else {}
        wr = _nativ(st(r.steuermodus))
        zahl_wert = _nativ(zahl(st(r.pv_grenze), -1))
        zahl_da = ist_zahl(st(r.pv_grenze))
        # Maximum der Zahl nur, solange sie verfügbar ist (sonst kann es fehlen oder veraltet sein)
        maxw = _nativ(zahl(w.attribut(r.pv_grenze, "max"), 12800) if zahl_da else 12800)
        # Grenze: mindestens 100 W, höchstens das Maximum der Zahl. Grenze je Turm (1.x 1.63.0, Wert t = 1): mal Anzahl
        # Türme, erst dann begrenzt; ohne gültige Anzahl (1 bis 4) ein Turm
        n = ganz(st(r.tuerme) if r.tuerme else "unknown", 0)
        tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 4 else 1
        # Sensoren, die erst seit weniger als 15 Minuten keine Zahl liefern (B-238)
        soc_kurz, p_kurz = kurz_weg(w, r.soc), kurz_weg(w, r.leistung)
        turm_kurz = ganz(werte.get("t", 0), 0) == 1 and kurz_weg(w, r.tuerme)
        # Anzahl kurz weg: Die Grenze aus dem eigenen Merker gilt weiter. Ohne ihn ist sie offen – dann nichts begrenzen
        p_merker = ganz(merker.get("w", 0), 0) if turm_kurz and merker.get("s", "") == "an" else 0
        p_offen = turm_kurz and p_merker == 0
        p = runden(min([max([p_merker if p_merker > 0 else zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))
        ab = _nativ(min([max([zahl(werte.get("s", 80), 80), 0]), 100]))
        immer = ganz(werte.get("a", 0), 0) == 1
        soc = _nativ(zahl(st(r.soc), -1))
        laden = runden(max([0, 0 - watt(w, r.leistung, 0)]))  # in W, auch wenn der Sensor kW liefert (1.x B-196)
        automatik = st(r.modus) == AUTOMATIK
        notstrom = (len([x for x in r.backup if st(x) == "on"]) > 0
                    or len([x for x in r.netzstatus if st(x) in INSELNETZ]) > 0)
        bremse = st(r.bremse_eingriff) == "on" or (st(r.bremse_stufe) == AKTIV and zahl(st(r.bremse_grenze), 0) > 0)
        jetzt = int(w.jetzt().timestamp())
        m_s = _nativ(merker.get("s", ""))
        m_q = ganz(merker.get("q", 0), 0)
        m_f = ganz(merker.get("f", 0), 0)
        # die eigene Grenze: Merker „an“ – oder der Wechselrichter steht auf PV-Ladebegrenzung, ohne dass die Lade-Bremse
        # eingreift (dann hat ein früherer Lauf gewählt und konnte den Merker nicht mehr schreiben)
        eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik and st(r.bremse_eingriff) != "on")
        # Ladestand-Bedingung; einmal begrenzt, erst 3 Punkte unter dem Startwert lösen
        # Ladestand kurz weg: Steht die eigene Grenze (laut Merker oder Zahl), gilt die Bedingung weiter; neu begrenzt wird ohne ihn nicht
        soc_ok = (immer or (soc >= 0 and soc >= ab - (3 if eigen else 0))
                  or (eigen and wr != e.opt_auto and soc_kurz and (m_s == "an" or p_offen or abs(zahl_wert - p) <= 60)))
        soll = stufe == AKTIV and automatik and not notstrom and soc_ok
        p_txt = f"{self._kw(p)} kW"
        lage = t["lage"].format(kw=self._kw(laden), soc=f"{ganz(runden(soc), 0)} %" if soc >= 0 else "–")
        if stufe != AKTIV:
            loesen = t["l_stufe"].format(stufe=helferwert(stufe, e.sprache))
        elif notstrom:
            loesen = t["l_notstrom"]
        elif not soc_ok and soc < 0:
            loesen = t["l_unlesbar"]
        elif not soc_ok:
            loesen = t["l_soc"].format(soc=ganz(runden(ab - 3), 0))
        elif m_q > 0 and jetzt - m_q >= 120 and laden < 50 and not p_kurz:
            loesen = t["l_laedt"]
        else:
            loesen = ""
        warnen = jetzt - m_f >= 1800

        # 1) Die Lade-Bremse greift ein: Sie hat Vorrang. Nichts schreiben.
        if bremse and wr == e.opt_pv_grenze:
            return

        # 2) Lösen: eigene Grenze im Wechselrichter, aber nicht mehr gewollt
        if eigen and wr == e.opt_pv_grenze and automatik and loesen != "":
            if zahl_da:
                yield Aufruf("number.set_value", r.pv_grenze, {"value": maxw}, weiter=True)
                yield Pause(3)
            i = 0
            while True:
                i += 1
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_auto, 10)
                if w.zustand(r.steuermodus) != e.opt_auto and i < 3:
                    yield Pause(i * 10)
                if w.zustand(r.steuermodus) == e.opt_auto or i >= 3:
                    break
            if w.zustand(r.steuermodus) == e.opt_auto:
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
                # ausgeschaltet: auch das sichern, sonst begrenzte sie nach einem Absturz wieder. Löst sie von selbst, räumt der nächste Takt auf
                if stufe != AKTIV:
                    yield SICHERN
                yield Logbuch(t["log"], t["geloest"].format(grund=loesen, lage=lage), r.stufe)
                yield Pause(3)
                if e.skript:
                    yield Aufruf(e.skript)
            else:
                text, log_text = (x["auto_nein"].format(opt=e.opt_auto, ist=w.zustand(r.steuermodus)) for x in (self.t, t))
                yield Aufruf("input_text.set_value", r.merker,
                             {"value": _json({**merker, "s": "an", "f": jetzt if warnen else m_f})})
                # Logbuch und Meldung höchstens alle 30 Minuten (der nächste Takt versucht es still wieder)
                if warnen:
                    yield Logbuch(t["log"], log_text, r.stufe)
                    yield Meldung("", self.t["titel"], text, log=(t["titel"], log_text))
            return

        # 3) Eigene Grenze steht: Leerlauf merken (für „lädt nicht mehr“) und die Zahl nachprüfen (± 60 W)
        if eigen and wr == e.opt_pv_grenze:
            q_neu = m_q if p_kurz else (m_q if m_q > 0 else jetzt) if laden < 50 else 0
            nachstellen = automatik and zahl_da and not p_offen and abs(zahl_wert - p) > 60
            if nachstellen:
                i = 0
                while True:
                    i += 1
                    yield Aufruf("number.set_value", r.pv_grenze, {"value": p}, weiter=True)
                    yield Warte(lambda: abs(zahl_jetzt() - p) <= 60, 10)
                    if abs(zahl_jetzt() - p) <= 60 or i >= 3:
                        break
            ok = not nachstellen or abs(zahl_jetzt() - p) <= 60
            f_neu = int((jetzt if warnen else m_f) if not ok else 0)
            w_alt = ganz(merker.get("w", p), 0)
            if nachstellen and (ok or warnen):
                if ok and w_alt != ganz(p, 0):
                    text = t["geaendert"].format(p=p_txt, lage=lage)
                elif ok:
                    text = t["nachgestellt"].format(zahl=ganz(runden(zahl_wert), 0), p=p_txt)
                else:
                    text = t["zahl_nein"].format(p=p_txt, ist=st(r.pv_grenze))
                yield Logbuch(t["log"], text, r.stufe)
            if not p_offen and (m_s != "an" or q_neu != m_q or f_neu != m_f or w_alt != ganz(p, 0) or merker.get("g", "") != ""):
                m: dict[str, Any] = {"s": "an", "w": ganz(p, 0), "t": merker.get("t", jetzt)}
                if q_neu > 0:
                    m["q"] = q_neu
                if f_neu > 0:
                    m["f"] = f_neu
                yield Aufruf("input_text.set_value", r.merker, {"value": _json(m)})
            return

        # 4) Laden & Halten sperrt das Entladen: Die Grenze bleibt in der PV-Ladebegrenzung stehen. Nicht mehr gewollt:
        #    zurück auf das Maximum – das Entladen bleibt gesperrt.
        if wr == e.opt_sperren and zahl_da and ((soll and not p_offen and abs(zahl_wert - p) > 60)
                                                 or (not soll and m_s == "an" and zahl_wert < maxw - 60)):
            ziel = _nativ(p if soll else maxw)
            i = 0
            while True:
                i += 1
                yield Aufruf("number.set_value", r.pv_grenze, {"value": ziel}, weiter=True)
                yield Warte(lambda: abs(zahl_jetzt() - ziel) <= 60, 10)
                if abs(zahl_jetzt() - ziel) <= 60 or i >= 3:
                    break
            ok = abs(zahl_jetzt() - ziel) <= 60
            f_neu = int((jetzt if warnen else m_f) if not ok else 0)
            if soll:
                m = {"s": "an", "w": ganz(p, 0), "t": merker.get("t", jetzt), "g": "halten"}
                if f_neu > 0:
                    m["f"] = f_neu
                wert = _json(m)
            elif f_neu > 0:
                wert = _json({"f": f_neu})
            else:
                wert = ""
            yield Aufruf("input_text.set_value", r.merker, {"value": wert})
            if not soll or m_s != "an":  # Beginn und Ende, nicht jeden Versuch
                yield SICHERN
            if not (ok or warnen):
                return
            if not ok:
                text = t["halten_nein"].format(ziel=ganz(ziel, 0), ist=st(r.pv_grenze))
            elif soll:
                text = t["halten"].format(p=p_txt, lage=lage)
            else:
                text = t["halten_geloest"].format(grund=loesen if loesen != "" else t["anderer_modus"])
            yield Logbuch(t["log"], text, r.stufe)
            return

        # 5) Begrenzen: Wechselrichter auf „auto“, Akku lädt mit mindestens 80 % der Grenze. Merker zuerst.
        if wr == e.opt_auto and soll and not p_offen and not bremse and laden >= 0.8 * p:
            yield Aufruf("input_text.set_value", r.merker, {"value": _json({"s": "an", "w": ganz(p, 0), "t": jetzt})})
            if warnen and m_s != "an":  # gleich sichern: Nach einem Absturz bliebe die Grenze sonst stehen (B-251)
                yield SICHERN
            i = 0
            while True:
                i += 1
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_pv_grenze}, weiter=True)
                yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_pv_grenze, 10)
                if w.zustand(r.steuermodus) != e.opt_pv_grenze and i < 3:
                    yield Pause(i * 10)
                if w.zustand(r.steuermodus) == e.opt_pv_grenze or i >= 3:
                    break
            if w.zustand(r.steuermodus) != e.opt_pv_grenze:
                text, log_text = (x["pv_nein"].format(opt=e.opt_pv_grenze, ist=w.zustand(r.steuermodus))
                                  for x in (self.t, t))
                wert = _json({"f": jetzt if warnen else m_f}) if (warnen or m_f > 0) else ""
                yield Aufruf("input_text.set_value", r.merker, {"value": wert})
                if warnen:
                    yield Logbuch(t["log"], log_text, r.stufe)
                    yield Meldung("", self.t["titel"], text, log=(t["titel"], log_text))
                return  # Steuermodus ließ sich nicht stellen
            # fronius_modbus setzt beim Wählen die Begrenzung auf das Maximum und lässt die Zahl erst danach zu
            yield Warte(lambda: ist_zahl(w.zustand(r.pv_grenze)), 10)
            pw = runden(min([p, zahl(w.attribut(r.pv_grenze, "max"), p)]))
            pw_txt = f"{self._kw(pw)} kW"
            i = 0
            while True:
                i += 1
                yield Aufruf("number.set_value", r.pv_grenze, {"value": pw}, weiter=True)
                yield Warte(lambda: abs(zahl_jetzt() - pw) <= 60, 10)
                if abs(zahl_jetzt() - pw) <= 60 or i >= 3:
                    break
            if abs(zahl_jetzt() - pw) <= 60:
                yield Logbuch(t["log"], t["begrenzt"].format(p=pw_txt, lage=lage), r.stufe)
            else:
                yield Logbuch(t["log"], t["begrenzt_nein"].format(p=pw_txt, ist=st(r.pv_grenze)), r.stufe)
            return

        # 6) Nur beobachten: ins Logbuch, wann die Grenze greifen würde (Merker b = würde gerade begrenzen)
        if stufe == BEOBACHTEN:
            an = ganz(merker.get("b", 0), 0) == 1
            # fehlt ein Wert erst kurz, schaltet das nicht um (B-238)
            wuerde = (automatik and not notstrom and (immer or (soc >= 0 and soc >= ab - (3 if an else 0)) or (an and soc_kurz))
                      and (an if turm_kurz or p_kurz else laden >= (0.8 * p if an else p + 100)))
            if m_s != "beob" or an != wuerde:
                yield Aufruf("input_text.set_value", r.merker,
                             {"value": _json({"s": "beob", "b": 1 if wuerde else 0, "w": ganz(p, 0), "t": jetzt})})
                if m_s == "beob" or wuerde:
                    text = (t["wuerde"].format(p=p_txt, lage=lage) if wuerde else t["wuerde_loesen"].format(lage=lage))
                    yield Logbuch(t["log"], text, r.stufe)
            return

        # 7) sonst: Merker aufräumen – Stufe „Aus“, oder eine andere Funktion hat den Wechselrichter übernommen
        if ((stufe == AUS and m_s != "") or (m_s == "an" and wr not in (e.opt_pv_grenze, e.opt_sperren, "unavailable", "unknown"))
                or (m_s == "beob" and stufe != BEOBACHTEN)):
            yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            if m_s == "an":
                text = t["pause"].format(wr=wr) if wr != e.opt_auto else t["wieder_auto"].format(opt=e.opt_auto)
                yield Logbuch(t["log"], text, r.stufe)
