"""Kalibrierhilfe (SOC-Feinkalibrierung des BMS begünstigen) ohne Home Assistant – Baustein 5 (Z-036 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_kalibrierhilfe(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``bf58fee``
(Paket 1.79.5). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben, gemeldet und ins Logbuch geschrieben wird (S-1).

Im Zeitfenster (02:00–10:00) und unter dem Start-Ladestand (30 %) begrenzt sie das Entladen auf Strom × Türme ×
Akkuspannung (1,7 A je Turm), damit die tiefste Zelle bei kleinem Strom durch die Kalibrierfenster des BMS läuft. Nach
mindestens 2 Stunden und tiefster Zelle unter „Durchgang fertig unter“ (3,14 V) – oder wenn der Akku nicht mehr entlädt
– ist der Durchgang vollständig: Sie löst, merkt sich die Zeit und hilft frühestens nach der Pause (3 Tage) wieder.
Gelöst wird auch am Ende des Fensters, beim Laden, bei Stufe ≠ „Aktiv“, Akku-Modus ≠ „Automatik“, solange die
Lade-Bremse eingreift, während Laden & Halten (nach 5 Minuten) und wenn der Akku vorher still steht. Die tiefste Zelle
zählt nur zwischen 2,5 und 4,0 V, und eine fehlende Akku-Leistung ist kein „entlädt nicht mehr“ (1.x B-191); erst nach 15 Minuten
ohne sie wird gelöst (B-238).

**Nach einem Absturz** (B-251): Der Merker steht vor der Leistung und ist gleich gesichert. Kam die Leistung nicht an, entlädt der Akku
unbegrenzt – in den ersten 10 Minuten schreibt die Kalibrierhilfe sie noch einmal, und als vollständig zählt so ein Durchgang nie.
Klappt es bis dahin nicht, meldet sie das einmal und löst nicht (1.x B-262).

**Zwei Stufen:** Die Stufe der Kalibrierhilfe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 10, still verworfen):** Jede Minute (Sekunde 0), bei Änderung der Stufe und
beim Start. Die obersten Variablen (Feineinstellungen, Fenster, Grenzen) und die Bedingung gelten beim Auslösen
(Schnappschuss); die Variablen der Aktionen (Ladestand, Leistung, Zeiten seit …) liest der Lauf bei seinem Start.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import math
import re
from typing import Any

from .ablauf import (
    KURZ_S,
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
    Welt,
    ganz,
    ist_zahl,
    runden,
    watt,
    zahl,
)
from .lade_bremse_kern import hoechstens_max
from .laden_halten_kern import WERTE_MUSTER
from .winter_schonung_kern import _begrenzt
from .sprachen import helferwert, logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Helfers „Akku Kalibrierhilfe“ (auch englisch)
STUFEN = (AUS, BEOBACHTEN, AKTIV)
AUTOMATIK = "Automatik"
NICHT_DA = ("unavailable", "unknown", "none", "")
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „letzter Durchgang“ genau 00:00:00 = noch keiner
NIE = 999999  # Sekunden „seit …“, wenn es die Entität nicht gibt

TEXTE = {
    "de": {
        "log": "Akku Kalibrierhilfe",
        "g_fertig": "Durchgang vollständig",
        "g_fertig_steht": "Durchgang vollständig, Akku entlädt nicht mehr",
        "g_pause": "Pause nach einem Durchgang",
        "g_stufe": "Stufe {stufe}",
        "g_fenster": "Zeitfenster vorbei",
        "g_laedt": "Akku lädt",
        "g_halten": "Laden & Halten läuft",
        "g_zelle": "tiefste Zelle unter {u} V nach weniger als 2 h",
        "g_modus": "anderer Akku-Modus",
        "g_bremse": "Lade-Bremse greift ein",
        "g_steht": "Akku steht nach weniger als 2 h",
        "g_leistung": "Akku-Leistung fehlt seit 15 Minuten",
        "g_hoch": "Entladen war nicht begrenzt",
        "nochmal": "Entladen war noch nicht begrenzt – stellt noch einmal auf {w} W",
        "g_wr": "Wechselrichter anderweitig umgestellt ({wr})",
        "geloest": "gelöst ({grund}) · Ladestand {soc} % · tiefste Zelle {umin} V",
        "titel": "Akku: Kalibrierhilfe-Durchgang vollständig",
        "fenster": "die tiefste Zelle ist durch alle Kalibrierfenster gelaufen",
        "reserve": "der Akku entlädt nicht mehr (Reserve erreicht)",
        "fehler_titel": "Akku: Kalibrierhilfe – Achtung",
        "fehler": "Der Wechselrichter nimmt die Entladeleistung nicht an: Eingestellt sein sollten {w} W, die Entladebegrenzung steht auf "
                  "{ist} W. Der Akku entlädt in diesem Durchgang ohne diese Grenze, und der Durchgang zählt nicht. Zu tun ist nichts, "
                  "die Kalibrierhilfe versucht es beim nächsten Mal wieder. Kommt das öfter vor, hilft das Protokoll von "
                  "fronius_modbus weiter (Einstellungen → System → Protokolle).",
        "meldung": "{h} h Entladen mit höchstens {w} W; {wie} – tiefste Zelle {umin} V. Ob das BMS kalibriert hat, zeigt "
                   "nur das BMS-Log („SOC calibration fine“).",
        "begrenzt": "begrenzt Entladen auf {w} W ({i} A je Turm) bis {bis} Uhr · Ladestand {soc} % · tiefste Zelle {umin} V",
        "wuerde": "würde Entladen auf {w} W begrenzen (nur beobachtet) · jetzt {p} W · Ladestand {soc} % · tiefste Zelle "
                  "{umin} V",
    },
    "en": {
        "log": "Battery calibration aid",
        "g_fertig": "run complete",
        "g_fertig_steht": "run complete, battery no longer discharging",
        "g_pause": "pause after a run",
        "g_stufe": "stage {stufe}",
        "g_fenster": "time window over",
        "g_laedt": "battery is charging",
        "g_halten": "charge & hold is running",
        "g_zelle": "lowest cell below {u} V after less than 2 h",
        "g_modus": "other battery mode",
        "g_bremse": "charge brake is intervening",
        "g_steht": "battery at rest after less than 2 h",
        "g_leistung": "battery power missing for 15 minutes",
        "g_hoch": "discharging was not limited",
        "nochmal": "discharging was not limited yet – setting it to {w} W again",
        "g_wr": "inverter changed by something else ({wr})",
        "geloest": "released ({grund}) · state of charge {soc} % · lowest cell {umin} V",
        "titel": "Battery: calibration aid run complete",
        "fenster": "the lowest cell has passed all calibration windows",
        "reserve": "the battery is no longer discharging (reserve reached)",
        "fehler_titel": "Battery: calibration aid – warning",
        "fehler": "The inverter does not accept the discharge power: it should be {w} W, but the discharge limit is at {ist} W. The "
                  "battery discharges without this limit during this run, and the run does not count. There is nothing to do, the "
                  "calibration aid tries again next time. If this happens often, the log of fronius_modbus helps (Settings → System → "
                  "Logs).",
        "meldung": "{h} h of discharging with at most {w} W; {wie} – lowest cell {umin} V. Only the BMS log shows whether "
                   "the BMS calibrated (“SOC calibration fine”).",
        "begrenzt": "limits discharging to {w} W ({i} A per tower) until {bis} · state of charge {soc} % · lowest cell "
                    "{umin} V",
        "wuerde": "would limit discharging to {w} W (observed only) · now {p} W · state of charge {soc} % · lowest cell "
                  "{umin} V",
    },
}


@dataclass(frozen=True)
class KalibRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    soc: str  # Ladestand (%)
    leistung: str  # Akku-Leistung (W oder kW, + = Entladen)
    zelle_min: str  # tiefste Zellspannung (V)
    spannung: str  # Akkuspannung (V)
    tuerme: str  # Anzahl Türme
    stufe: str  # Helfer „Akku Kalibrierhilfe“ (Aus / Nur beobachten / Aktiv)
    eingriff: str  # Merker „Kalibrierhilfe greift ein“
    zuletzt: str  # input_datetime „letzter vollständiger Durchgang“
    modus: str | None  # Akku-Modus der Steuerung (ohne: immer „Automatik“)
    bremse: str | None  # Merker „Lade-Bremse greift ein“
    steuermodus: str  # select „Speicher-Steuermodus“
    entladegrenze: str  # number „Entladebegrenzung“ (W)
    werte: str | None = None  # Feineinstellungen der Karte (JSON: a, e, s, i, f, t)
    halten: str | None = None  # Schalter „Laden & Halten“


@dataclass(frozen=True)
class KalibEinstellungen:
    opt_auto: str = "auto"
    opt_grenze: str = "discharge_limit"
    freigabe: Any = 12800  # Entladebegrenzung beim Lösen (W)
    start: str = "02:00:00"  # Zeitfenster von
    ende: str = "10:00:00"  # Zeitfenster bis
    start_soc: Any = 30  # nur unter diesem Ladestand (%)
    strom: Any = 1.7  # Strom je Turm (A)
    stopp: Any = 3.14  # Durchgang fertig unter (V, tiefste Zelle)
    tage: Any = 3  # Pause nach einem vollständigen Durchgang (Tage)
    skript: str | None = None  # Dienst nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    """Die obersten Variablen des Blueprints beim Auslösen."""

    start: Any
    ende: Any
    start_soc: Any
    strom: Any
    stopp: Any
    tage: Any


def _objekt(t: str) -> dict:
    """``(t | from_json) if t is match(MUSTER) else {}`` und ``w if w is mapping else {}`` – nie ein Fehler."""
    m = json.loads(t) if WERTE_MUSTER.match(t) else {}
    return m if isinstance(m, dict) else {}


def _uhr(werte: dict, k: str, sonst: str) -> Any:
    """``v ~ ':00' if v is string and v is match('^HH:MM$') else sonst``"""
    v = werte.get(k)
    return v + ":00" if isinstance(v, str) and UHR.match(v) else sonst


def _im_fenster(start: Any, ende: Any, n: str) -> bool:
    """``(start <= n < ende) if start <= ende else (n >= start or n < ende)`` (Uhrzeiten als Text)."""
    if start <= ende:
        return start <= n < ende
    return n >= start or n < ende


def _v3(x: float) -> str:
    return "%.3f" % x  # noqa: UP031 – wie ``'%.3f' | format(x)``


class Kalibrierhilfe:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (Merker und Datum sind Helfer)."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: KalibRollen, einstellungen: KalibEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or KalibEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 1), AufZustand("einstellung", (self.r.stufe,)), AufStart("start")]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.soc, r.leistung, r.zelle_min, r.spannung, r.tuerme, r.stufe, r.eingriff, r.zuletzt, r.modus, r.bremse,
               r.steuermodus, r.entladegrenze, r.werte, r.halten]
        return [e for e in ids if e]

    def _st(self, w: Welt, e: str | None) -> str:
        return w.zustand(e) if e else "unknown"

    def _seit(self, w: Welt, e: str | None) -> float:
        """``(now() - e.last_changed).total_seconds()``; ohne Entität 999999."""
        g = w.geaendert(e) if e else None
        return (w.jetzt() - g).total_seconds() if g is not None else NIE

    # ---- Schnappschuss beim Auslösen: oberste Variablen und Bedingung --------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        r, e = self.r, self.e
        werte = _objekt(self._st(w, r.werte))
        s = Schnappschuss(
            start=_uhr(werte, "a", e.start), ende=_uhr(werte, "e", e.ende),
            start_soc=_begrenzt(werte, "s", 5, 60, e.start_soc), strom=_begrenzt(werte, "i", 0.5, 1.9, e.strom),
            stopp=_begrenzt(werte, "f", 3.0, 3.25, e.stopp), tage=_begrenzt(werte, "t", 0, 30, e.tage))
        j = w.jetzt()
        stufe = self._st(w, r.stufe)
        if (a.id != "takt" or self._st(w, r.eingriff) == "on"
                or (_im_fenster(s.start, s.ende, j.strftime("%H:%M:%S"))
                    and (stufe == AKTIV or (stufe == BEOBACHTEN and j.minute == 0)))):
            return replace(a, daten=s)
        return None

    # ---- Ablauf ---------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e, t, s = self.r, self.e, self.tl, a.daten
        j = w.jetzt()
        stufe = self._st(w, r.stufe)
        soc = zahl(self._st(w, r.soc), 100)
        p = watt(w, r.leistung, 0)  # in W, auch wenn der Sensor kW liefert (1.x B-196)
        p_da = ist_zahl(self._st(w, r.leistung))
        umin = zahl(self._st(w, r.zelle_min), 0)
        towers = max([ganz(self._st(w, r.tuerme), 1), 1])
        ubat = zahl(self._st(w, r.spannung), 0)
        limit_w = int(max([100, math.floor((towers * zahl(s.strom, 1.7) * ubat) / 100) * 100]))
        eingriff = self._st(w, r.eingriff) == "on"
        wr = self._st(w, r.steuermodus)
        automatik = not r.modus or self._st(w, r.modus) == AUTOMATIK
        bremse = bool(r.bremse) and self._st(w, r.bremse) == "on"
        laden = p < -100
        halten = bool(r.halten) and self._st(w, r.halten) == "on"
        halten_s = self._seit(w, r.halten)
        # fehlt die Leistung ganz, erst nach 15 Minuten: Eine gescheiterte Abfrage von byd_hvs dauert ab Werk etwas über 10 (B-238)
        steht = p < 50 and w.geaendert(r.leistung) is not None and self._seit(w, r.leistung) >= (600 if p_da else KURZ_S)
        im_fenster = _im_fenster(s.start, s.ende, j.strftime("%H:%M:%S"))
        letzte = 0 if UNBEKANNT.search(self._st(w, r.zuletzt)) else zahl(w.attribut(r.zuletzt, "timestamp"), 0)
        faellig = letzte == 0 or (j.timestamp() - letzte) >= zahl(s.tage, 3) * 86400
        wr_da = wr not in NICHT_DA
        merker_s = self._seit(w, r.eingriff)
        pause_ok = eingriff or merker_s >= 3600
        stopp = zahl(s.stopp, 3.14)
        # unmögliche Werte (Aussetzer, Messfehler) sind weder „unter dem Stoppwert“ noch hoch genug zum Begrenzen (1.x B-191)
        umin_ok = ist_zahl(self._st(w, r.zelle_min)) and 2.5 < umin < 4.0
        durch_fenster = umin_ok and umin < stopp
        # Der Merker steht vor der Leistung (B-251). Kam sie nicht an, entlädt der Akku unbegrenzt: noch einmal schreiben, nie als vollständig
        # zählen. Mit Abstand über dem, was einstellbar ist (1,9 A je Turm) – nicht über limit_w, das ändert sich mit der Einstellung. Fehlt
        # die Zahl der Türme, zählen vier; ohne glaubhafte Akku-Spannung gilt nichts als zu hoch.
        grenze_ist = self._st(w, r.entladegrenze)
        viele = towers if 1 <= ganz(self._st(w, r.tuerme), 0) <= 4 else 4
        zu_hoch = eingriff and wr == e.opt_grenze and ist_zahl(grenze_ist) and ubat > 100 and zahl(grenze_ist, 0) > viele * 1.9 * ubat * 1.5 + 200
        fertig = eingriff and not zu_hoch and merker_s >= 7200 and not halten and (durch_fenster or (p < 50 and p_da and halten_s >= 300))

        # ---------- 1) lösen ----------
        if eingriff and wr_da and (fertig or not faellig or stufe != AKTIV or not im_fenster or laden or durch_fenster
                                   or not automatik or bremse or (halten and halten_s >= 300) or steht
                                   or wr != e.opt_grenze):
            if fertig:
                grund = t["g_fertig"] if durch_fenster else t["g_fertig_steht"]
            elif not faellig:
                grund = t["g_pause"]
            elif stufe != AKTIV:
                grund = t["g_stufe"].format(stufe=helferwert(stufe, e.sprache))
            elif not im_fenster:
                grund = t["g_fenster"]
            elif laden:
                grund = t["g_laedt"]
            elif halten:
                grund = t["g_halten"]
            elif zu_hoch and (durch_fenster or steht):
                grund = t["g_hoch"]
            elif durch_fenster:
                grund = t["g_zelle"].format(u=s.stopp)
            elif not automatik:
                grund = t["g_modus"]
            elif bremse:
                grund = t["g_bremse"]
            elif steht:
                grund = t["g_steht"] if p_da else t["g_leistung"]
            else:
                grund = t["g_wr"].format(wr=wr)
            if fertig:  # das Datum zuerst: Scheitert danach das Umstellen, löst der nächste Takt wegen der Pause
                jetzt = w.jetzt()
                ts = int(jetzt.timestamp()) + (1 if jetzt.strftime("%H:%M:%S") == "00:00:00" else 0)
                yield Aufruf("input_datetime.set_datetime", r.zuletzt, {"timestamp": ts}, weiter=True)
            if wr == e.opt_grenze:
                yield Aufruf("number.set_value", r.entladegrenze, {"value": hoechstens_max(w, r.entladegrenze, e.freigabe)},
                             weiter=True)
                yield Pause(2)
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})
                yield Pause(2)
                if e.skript:
                    yield Aufruf(e.skript)
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            yield SICHERN  # auch das Ende (B-251)
            yield Logbuch(t["log"], t["geloest"].format(grund=grund, soc=runden(soc), umin=_v3(umin)), r.stufe)
            if fertig:
                text, log_text = (x["meldung"].format(h=round(merker_s / 3600, 1), w=limit_w, umin=_v3(umin),
                                                      wie=x["fenster"] if durch_fenster else x["reserve"])
                                  for x in (self.t, t))
                yield Meldung("ende", self.t["titel"], text, log=(t["titel"], log_text))
            return

        # ---------- 1b) die Leistung vom Beginn kam nicht an: noch einmal ----------
        if zu_hoch and 30 <= merker_s < 600 and not halten:
            yield Aufruf("number.set_value", r.entladegrenze, {"value": limit_w})
            yield Logbuch(t["log"], t["nochmal"].format(w=limit_w), r.stufe)
            return

        # ---------- 1c) auch nach 10 Minuten nicht: einmal melden (1.x B-262) ----------
        # Genau ein Takt liegt in der 11. Minute nach dem Beginn, darum braucht es keinen eigenen Merker. Nicht lösen: Ein neuer Versuch
        # jede Stunde brächte jedes Mal eine Meldung, mitten in der Nacht. Gelöst wird spätestens am Ende des Zeitfensters.
        seit = w.geaendert(r.eingriff)
        if (a.id == "takt" and zu_hoch and not halten and seit is not None
                and w.jetzt().timestamp() // 60 - seit.timestamp() // 60 == 11):
            ist = ganz(runden(zahl(self._st(w, r.entladegrenze), 0)))
            text, log_text = (x["fehler"].format(w=limit_w, ist=ist) for x in (self.t, t))
            yield Logbuch(t["log"], log_text, r.stufe)
            yield Meldung("fehler", self.t["fehler_titel"], text, log=(t["fehler_titel"], log_text))
            return

        # ---------- 2) begrenzen (Stufe Aktiv) ----------
        unter = soc <= zahl(s.start_soc, 30) and umin_ok and umin >= stopp and ubat > 0
        if (not eingriff and stufe == AKTIV and im_fenster and faellig and automatik and not bremse and unter
                and wr == e.opt_auto and pause_ok and not halten and halten_s >= 300 and p >= 50):
            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_grenze})
            # gleich merken und sichern, vor der Leistung (B-251): Sonst löste die Begrenzung nach einem Absturz niemand mehr
            yield Aufruf("input_boolean.turn_on", r.eingriff)
            yield SICHERN
            yield Pause(2)
            yield Aufruf("number.set_value", r.entladegrenze, {"value": limit_w})
            yield Logbuch(t["log"], t["begrenzt"].format(w=limit_w, i=s.strom, bis=str(s.ende)[:5], soc=runden(soc),
                                                         umin=_v3(umin)), r.stufe)
            return

        # ---------- 3) nur beobachten: einmal je Stunde ins Logbuch ----------
        if (a.id == "takt" and stufe == BEOBACHTEN and w.jetzt().minute == 0 and im_fenster and faellig and automatik
                and not bremse and p >= 50 and not halten and unter):
            yield Logbuch(t["log"], t["wuerde"].format(w=limit_w, p=int(runden(p)), soc=runden(soc), umin=_v3(umin)), r.stufe)
