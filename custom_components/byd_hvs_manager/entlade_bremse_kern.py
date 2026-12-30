"""Entlade-Bremse (Schutz der schwächsten Zelle) ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_entlade_bremse(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``3975c9e``
(Paket 1.79.6). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Sinkt die tiefste Zelle beim Entladen unter die Schwelle (eine Minute lang), hebt die Bremse die Notstromreserve auf den
aufgerundeten Ladestand (mindestens 5 %) und merkt sich die alte Reserve in einem Text-Helfer (``{"v": vorher, "g":
gesetzt, "a": davor, "t": Zeitpunkt}``). Sie gibt frei, wenn der Ladestand 3 Punkte über der gesetzten Reserve liegt, bei
Stromausfall, in einem anderen Akku-Modus, wenn Laden & Halten startet oder die Stufe umgestellt wird – und stellt die
alte Reserve zurück. Ausnahme alle N Tage: Ist die letzte Leer-Kalibrierung des BMS länger her, darf der Akku leer laufen.

**Der Merker bleibt nach dem Lösen stehen** (1.x B-239), denn die angehobene Reserve kann noch einmal zurückkommen: Laden & Halten hat sie
sich gemerkt, oder der Web-Zugang schreibt sie spät. Geleert wird er im Takt, wenn die Reserve seit 5 Minuten auf etwas anderem steht, das
letzte Bremsen so lange her ist und Laden & Halten nichts mehr zurückstellt (``gemerkt``, höchstens 2 Stunden nach dessen Ausschalten).
``a`` ist der eigene Wert, den die Bremse beim erneuten Bremsen vorfand. Merker, Beginn und Ende werden gleich gesichert (B-251).

**Ohne Merker kein Eingriff** (1.x B-253): Fehlt der Text-Helfer, ist er zu kurz oder fehlt der Helfer „Eingriff“, bleibt die Reserve, wie sie
ist, und das Logbuch nennt den Grund. Geht der Merker im Eingriff verloren, löst die Bremse trotzdem und bittet um Einstellen von Hand. Ein
beschädigter Merker gilt als leer; ohne Eingriff leert ihn der Takt.

**Zwei Stufen:** Die Stufe der Entlade-Bremse ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``). Die Stufe der Integration sagt nur, wer ausführt (Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: queued, max: 10):** Die Variablen gelten ab dem Auslösen (Schnappschuss); ``states(…)`` in
den Schritten, das Warten und ``now()`` lesen den Stand von dann. Ein Fehler beim Lesen des Datums der Leer-Kalibrierung lässt den
Lauf ausfallen, wie ein Fehler in den Variablen der Automation.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from datetime import datetime
import json
import math
from typing import Any, Callable

from .ablauf import (
    SICHERN,
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufVorlage,
    AufZustand,
    Lauf,
    Logbuch,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    runden,
    watt,
    zahl,
)
from .laden_halten_kern import NETZ_AUS, WERTE_MUSTER
from .sprachen import helferwert, logsprache, texte

AUTOMATIK = "Automatik"
AKTIV, BEOBACHTEN = "Aktiv", "Nur beobachten"  # Werte des Helfers „Stufe der Entlade-Bremse“ (auch englisch)

TEXTE = {
    "de": {
        "log": "Akku Entlade-Bremse",
        "g_notstrom": "Stromausfall erkannt",
        "g_halten": "Laden & Halten übernimmt die Notstromreserve",
        "g_modus": "Akku-Modus „{modus}“",
        "g_stufe": "Stufe „{stufe}“",
        "g_soc": "Ladestand {soc} % – wieder über der Reserve",
        "geloest": "gelöst ({grund}){zusatz} · tiefste Zelle {zelle} {umin} V",
        "z_zurueck": " · Notstromreserve wieder {v} %",
        "z_halten": " · Reserve bleibt bei Laden & Halten",
        "leck": "Achtung: Der Akku entlädt trotz angehobener Notstromreserve weiter ({kw} kW, Reserve {r} %, Ladestand {soc} %) – "
                "hält der Wechselrichter die Reserve? Andere Automationen, die die Reserve oder die Speichersteuerung "
                "zurücksetzen, prüfen.",
        "aufgeraeumt": "aufgeräumt · Notstromreserve wieder {v} %",
        "leer": "lässt leer laufen (letzte Leer-Kalibrierung vor {tage} Tagen) · tiefste Zelle {zelle} {umin} V · Ladestand {soc} %",
        "wuerde": "würde bremsen (nur beobachtet): Notstromreserve {r} → {neu} % · tiefste Zelle {zelle} {umin} V · Entladen {kw} kW "
                  "· Ladestand {soc} %",
        "nichts": "nichts zu tun: Notstromreserve steht schon auf {r} % · tiefste Zelle {zelle} {umin} V · Ladestand {soc} %",
        "bremst": "bremst: Notstromreserve {r} → {neu} %",
        "nicht": "Notstromreserve ließ sich nicht auf {neu} % setzen (steht auf {ist})",
        "umgestellt": " · die Reserve wurde im Eingriff umgestellt",
        "rest": " · tiefste Zelle {zelle} {umin} V · Entladen {kw} kW · Ladestand {soc} %",
        "kein_merker": "Achtung: bremst nicht, weil sich der alte Wert der Notstromreserve nicht merken lässt. Die Helfer {merker} "
                       "(mindestens 60 Zeichen) und {eingriff} müssen vorhanden sein · tiefste Zelle {zelle} {umin} V · Ladestand {soc} %",
        "verloren": "Achtung: Der Merker der Entlade-Bremse ist leer oder beschädigt, die Notstromreserve von vorher ist nicht bekannt. "
                    "{steht}Bitte von Hand einstellen",
        "verloren_halten": "Achtung: Der Merker der Entlade-Bremse ist leer oder beschädigt, die Notstromreserve von vorher ist nicht "
                           "bekannt. {steht}Nach Laden & Halten bitte von Hand einstellen",
        "steht": "Sie steht jetzt auf {r} %. ",
    },
    "en": {
        "log": "Battery discharge brake",
        "g_notstrom": "power outage detected",
        "g_halten": "charge & hold takes over the backup reserve",
        "g_modus": "battery mode “{modus}”",
        "g_stufe": "stage “{stufe}”",
        "g_soc": "state of charge {soc} % – above the reserve again",
        "geloest": "released ({grund}){zusatz} · lowest cell {zelle} {umin} V",
        "z_zurueck": " · backup reserve back to {v} %",
        "z_halten": " · reserve stays with charge & hold",
        "leck": "Warning: the battery keeps discharging despite the raised backup reserve ({kw} kW, reserve {r} %, state of "
                "charge {soc} %) – does the inverter keep the reserve? Check other automations that reset the reserve or "
                "the storage control.",
        "aufgeraeumt": "cleaned up · backup reserve back to {v} %",
        "leer": "lets it run empty (last empty calibration {tage} days ago) · lowest cell {zelle} {umin} V · state of charge {soc} %",
        "wuerde": "would brake (observed only): backup reserve {r} → {neu} % · lowest cell {zelle} {umin} V · discharging {kw} kW "
                  "· state of charge {soc} %",
        "nichts": "nothing to do: backup reserve is already at {r} % · lowest cell {zelle} {umin} V · state of charge {soc} %",
        "bremst": "brakes: backup reserve {r} → {neu} %",
        "nicht": "Backup reserve could not be set to {neu} % (it is {ist})",
        "umgestellt": " · the reserve was changed while the brake was holding",
        "rest": " · lowest cell {zelle} {umin} V · discharging {kw} kW · state of charge {soc} %",
        "kein_merker": "Warning: not braking, because the previous backup reserve cannot be stored. The helpers {merker} (at least 60 "
                       "characters) and {eingriff} must exist · lowest cell {zelle} {umin} V · state of charge {soc} %",
        "verloren": "Warning: the memo of the discharge brake is empty or damaged, the previous backup reserve is not known. {steht}"
                    "Please set it by hand",
        "verloren_halten": "Warning: the memo of the discharge brake is empty or damaged, the previous backup reserve is not known. "
                           "{steht}After charge & hold, please set it by hand",
        "steht": "It is now at {r} %. ",
    },
}


@dataclass(frozen=True)
class EntladeBremseRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_min: str  # tiefste Zellspannung (V)
    leistung: str  # Akku-Leistung (W, kW oder MW, + = Entladen)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Stufe der Entlade-Bremse“ (Aus / Nur beobachten / Aktiv)
    eingriff: str  # Merker „Entlade-Bremse Eingriff“
    merker: str  # Text-Helfer „Entlade-Bremse Reserve“ ({"v", "g", "t"})
    modus: str  # Akku-Modus der Steuerung
    halten: str  # Schalter „Laden & Halten“
    kalib: str  # Merker „Kalibrierhilfe Eingriff“
    reserve: str  # number „Notstromreserve“
    zelle_nr: str | None = None  # Nummer der tiefsten Zelle
    zellen_je_modul: str | None = None  # Zellen je Modul
    leer: str | None = None  # Sensor „SOC-Sprung unten“ (Attribut „zeit“) für die Ausnahme
    werte: str | None = None  # Feineinstellungen der Karte (JSON: u, s, l)
    backup: tuple[str, ...] = ()  # Notstrom aktiv (Binärsensoren)
    netzstatus: tuple[str, ...] = ()  # Netzstatus (Sensoren)
    halten_vorher: str | None = None  # Reserve, die sich Laden & Halten gemerkt hat (ab 5: noch nicht zurückgestellt)


@dataclass(frozen=True)
class EntladeBremseEinstellungen:
    schwelle: float = 3.0  # Bremsen unter (V)
    max_soc: float = 25  # nur unter diesem Ladestand (%)
    ausnahme_tage: float = 14  # alle … Tage einmal leer laufen lassen (0 = nie)
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    """Die Variablen des Blueprints beim Auslösen."""

    schwelle: Any
    max_soc: Any
    stufe: str
    umin: float | None
    umin_ok: bool
    leistung: float
    soc: float | None
    reserve: float | None
    eingriff: bool
    automatik: bool
    halten: bool
    kalib: bool
    notstrom: bool
    merker: dict
    m_vorher: Any
    m_gesetzt: Any
    eigene: bool  # die Reserve steht auf einem Wert der Bremse selbst
    rest: bool  # Laden & Halten ist aus, stellt seine Reserve aber gleich noch zurück (höchstens 30 min)
    gemerkt: int  # die Reserve, die es noch zurückstellen will (0 = keine)
    zelle: str
    leer_tage: int | None
    ausnahme: bool
    umgestellt: bool = False  # jemand hat die Reserve im Eingriff umgestellt, sie hält also nicht mehr


class _Fehler(Exception):
    """Fehler beim Auswerten (in Home Assistant: Fehler in einer Vorlage)."""


def _nummer(v: Any) -> bool:
    """Jinja ``is number`` (auch Wahrheitswerte)."""
    return isinstance(v, (int, float))


def _zahlwert(v: Any) -> bool:
    """``(v is number and v is not boolean) or (v is string and v | is_number)``"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v))


def _vorlage(v: Any) -> Any:
    """Ein Wert, der durch ``"{{ … }}"`` geht: Zahlen, Wahrheitswerte und None bleiben, Text wird gelesen wie in HA."""
    if v is None or isinstance(v, (bool, int, float)):
        return v
    s = str(v).strip()
    try:
        x = ast.literal_eval(s)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return s
    return x if x is None or isinstance(x, (bool, int, float)) else s


def _v3(umin: Any) -> str:
    return "%.3f" % umin  # noqa: UP031 – wie ``'%.3f' | format(umin)``


def _kw(leistung: float) -> float:
    """``(leistung / 1000) | round(1)``"""
    return round(float(leistung) / 1000, 1)


def _merker(text: str) -> dict:
    """Der Merker; ein beschädigter gilt als leer. Sonst fiele jeder Lauf aus, und die angehobene Reserve bliebe stehen (1.x B-253)."""
    return json.loads(text) if WERTE_MUSTER.match(text) else {}


def _grenze(v: Any, lo: float, hi: float, sonst: Any) -> Any:
    """``([[v | float, lo] | max, hi] | min) if v eine Zahl ist else sonst``"""
    return min(max(float(v), lo), hi) if _zahlwert(v) else sonst


class EntladeBremse:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: EntladeBremseRollen, einstellungen: EntladeBremseEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or EntladeBremseEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        # nur 2.0: im Probelauf ist die Reserve nur gedacht – dann keine Zeile „entlädt trotz angehobener Reserve“
        self.haelt_echt: Callable[[], bool] = lambda: True

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufVorlage("tief", self._tief, 60),
            AufVorlage("erholt", self._erholt, 120),
            AufZustand("einstellung", (r.stufe, r.modus, r.halten)),
            AufVorlage("notstrom", self._notstrom, 30),
            AufVorlage("leck", self._leck, 300),  # numeric_state mit Umrechnung in W: über 200 W, 5 min
            AufStart("start"),
            AufTakt("takt", 10),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_min, r.leistung, r.soc, r.stufe, r.eingriff, r.merker, r.modus, r.halten, r.kalib, r.reserve,
               r.zelle_nr, r.zellen_je_modul, r.leer, r.werte, r.halten_vorher, *r.backup, *r.netzstatus]
        return [e for e in ids if e]

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def _tief(self, w: Welt) -> bool:
        g = float(_grenze(self._werte(w).get("u"), 2.9, 3.2, self.e.schwelle))
        s = w.zustand(self.r.zelle_min)
        return ist_zahl(s) and float(s) < g

    def _erholt(self, w: Welt) -> bool:
        g = _merker(w.zustand(self.r.merker)).get("g")
        return w.zustand(self.r.eingriff) == "on" and _nummer(g) and zahl(w.zustand(self.r.soc), 0) >= g + 3

    def _notstrom(self, w: Welt) -> bool:
        return (any(w.zustand(e) == "on" for e in self.r.backup)
                or any(w.zustand(e) in NETZ_AUS for e in self.r.netzstatus))

    def _leck(self, w: Welt) -> bool:
        return watt(w, self.r.leistung) > 200  # in W, auch wenn der Sensor kW liefert (1.x B-196)

    # ---- Schnappschuss beim Auslösen (die Variablen des Blueprints) -------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        try:
            s = self._schnappschuss(w)
        except _Fehler:
            return None  # wie ein Fehler in den Variablen: die Automation läuft nicht
        return replace(a, daten=s)

    def _schnappschuss(self, w: Welt) -> Schnappschuss:
        r, e = self.r, self.e
        werte = self._werte(w)
        schwelle = _grenze(werte.get("u"), 2.9, 3.2, e.schwelle)
        max_soc = _grenze(werte.get("s"), 5, 50, e.max_soc)
        tage = _grenze(werte.get("l"), 0, 90, e.ausnahme_tage)
        umin = zahl(w.zustand(r.zelle_min))
        soc = zahl(w.zustand(r.soc))
        merker = _merker(w.zustand(r.merker))
        m_vorher, m_gesetzt, m_davor = (_vorlage(merker.get(k)) for k in ("v", "g", "a"))
        reserve = zahl(w.zustand(r.reserve))
        halten = w.zustand(r.halten) == "on"
        vorher = zahl(w.zustand(r.halten_vorher) if r.halten_vorher else "unknown", 0)
        halten_seit = w.geaendert(r.halten)  # None: den Schalter gibt es nicht
        halten_s = (w.jetzt() - halten_seit).total_seconds() if halten_seit is not None else None
        nr = ganz(w.zustand(r.zelle_nr) if r.zelle_nr else "unknown", 0)
        zellen = ganz(w.zustand(r.zellen_je_modul) if r.zellen_je_modul else "unknown", 0)
        c = zellen if zellen > 0 else 32
        zelle = f"M{(nr - 1) // c + 1}.{(nr - 1) % c + 1}" if nr > 0 else "?"
        leer_zeit = _vorlage(w.attribut(r.leer, "zeit") if r.leer else None)
        leer_tage = None
        z = "None" if leer_zeit is None else str(leer_zeit)
        if leer_zeit and len(z) >= 10:
            try:
                leer_tage = (w.jetzt().date() - datetime.strptime(z[:10], "%Y-%m-%d").date()).days
            except ValueError as err:
                raise _Fehler from err
        ausnahme = ganz(tage, 0) > 0 and _nummer(leer_tage) and leer_tage >= ganz(tage, 0)
        eingriff = w.zustand(r.eingriff) == "on"
        # 1.x B-263: Dann darf die Bremse neu eingreifen, nicht erst nach dem nächsten Laden. Erst nach einer Minute: Nach dem Schreiben liest
        # der Web-Zugang manchmal noch kurz den alten Wert. Nur 2.0: nicht im Probelauf, dort fällt die nur gedachte Reserve bei jedem Aussetzer weg
        seit = w.geaendert(r.reserve)
        umgestellt = (eingriff and _nummer(reserve) and _nummer(m_gesetzt) and ganz(reserve) != ganz(m_gesetzt) and seit is not None
                      and (w.jetzt() - seit).total_seconds() >= 60 and self.haelt_echt())
        return Schnappschuss(
            schwelle=schwelle, max_soc=max_soc, stufe=w.zustand(r.stufe), umin=umin,
            umin_ok=umin is not None and 2.5 < umin < 3.6, leistung=watt(w, r.leistung), soc=soc,
            reserve=reserve, eingriff=eingriff, automatik=w.zustand(r.modus) == AUTOMATIK,
            halten=halten, kalib=w.zustand(r.kalib) == "on", notstrom=self._notstrom(w),
            merker=merker, m_vorher=m_vorher, m_gesetzt=m_gesetzt,
            eigene=_nummer(reserve) and ganz(reserve) in (ganz(m_gesetzt, -1), ganz(m_davor, -1)),
            # So lange nicht aufräumen und nicht bremsen: Die Bremse merkte sich sonst die Reserve von Laden & Halten (B-239)
            rest=not halten and vorher >= 5 and halten_s is not None and halten_s < 1800,
            gemerkt=ganz(vorher) if halten_s is not None and (halten or halten_s < 7200) else 0, zelle=zelle,
            leer_tage=leer_tage, ausnahme=bool(ausnahme), umgestellt=umgestellt)

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _reserve_ist(self, w: Welt) -> int:
        """``states(reserve_entity) | float(-1) | int(-1)``"""
        return ganz(zahl(w.zustand(self.r.reserve), -1), -1)

    def _log(self, text: str) -> Logbuch:
        return Logbuch(self.tl["log"], text, self.r.stufe)

    def _an(self, w: Welt, e: str) -> bool:
        """Frisch gelesen: Ein Lauf, der hinter einem anderen gewartet hat, rechnet sonst mit alten Werten."""
        return w.zustand(e) == "on"

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        yield from self._lauf(w, a)
        if a.daten.eingriff != self._an(w, self.r.eingriff):  # der Eingriff steht oder endet: gleich sichern (B-251)
            yield SICHERN

    def _lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912 – folgt dem Blueprint
        r, t, s = self.r, self.tl, a.daten
        soc_num = _nummer(s.soc)
        # ---------- Merker erledigt: leeren, erst wenn sicher nichts mehr nachkommt (und danach weiter, sonst bremste derselbe Takt nicht) ----------
        # Ein beschädigter ohne Eingriff kommt ebenfalls weg: „Reserve nachführen“ wartet sonst auf ihn (B-253)
        if (not s.eingriff and not s.halten and not s.rest and a.id in ("takt", "start") and _nummer(s.m_vorher)
                and _nummer(s.reserve) and not s.eigene and s.gemerkt < 5
                and w.jetzt().timestamp() - zahl(s.merker.get("t", 0), 0) > 300
                and (seit := w.geaendert(r.reserve)) is not None and (w.jetzt() - seit).total_seconds() > 300
                and not self._an(w, r.eingriff) and not self._an(w, r.halten)
                or (not s.eingriff and a.id in ("takt", "start") and w.zustand(r.merker).startswith("{") and not s.merker
                    and not self._an(w, r.eingriff))):
            yield Aufruf("input_text.set_value", r.merker, {"value": ""})
        # ---------- freigeben: Reserve zurückstellen (nie während Laden & Halten) ----------
        if s.eingriff and self._an(w, r.eingriff) and (s.stufe != AKTIV or not s.automatik or s.halten or s.notstrom
                           or (soc_num and _nummer(s.m_gesetzt) and s.soc >= s.m_gesetzt + 3)
                           or (soc_num and not _nummer(s.m_gesetzt) and _nummer(s.reserve) and s.soc >= s.reserve + 3)
                           or (soc_num and s.soc > zahl(s.max_soc, 25) + 5)):
            if s.notstrom:
                grund = t["g_notstrom"]
            elif s.halten:
                grund = t["g_halten"]
            elif not s.automatik:
                grund = t["g_modus"].format(modus=helferwert(w.zustand(r.modus), logsprache(self.e.sprache)))
            elif s.stufe != AKTIV:
                grund = t["g_stufe"].format(stufe=helferwert(s.stufe, logsprache(self.e.sprache)))
            else:
                grund = t["g_soc"].format(soc=runden(s.soc))
            if not s.halten and _nummer(s.m_vorher) and s.eigene:
                vorher = ganz(s.m_vorher)
                yield Aufruf("number.set_value", r.reserve, {"value": vorher}, weiter=True)
                yield Warte(lambda: self._reserve_ist(w) == vorher, 120)
            zurueck = _nummer(s.m_vorher) and self._reserve_ist(w) == ganz(s.m_vorher)
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            if not _nummer(s.m_vorher):  # einen brauchbaren Merker leert erst der Takt (oben)
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            zusatz = t["z_zurueck"].format(v=ganz(s.m_vorher)) if zurueck else (t["z_halten"] if s.halten else "")
            yield self._log(t["geloest"].format(grund=grund, zusatz=zusatz, zelle=s.zelle,
                                                umin=_v3(s.umin) if _nummer(s.umin) else "–"))
            if not _nummer(s.m_vorher):  # der Merker ist im Eingriff verloren gegangen: Niemand weiß mehr, wie hoch die Reserve vorher war (B-253)
                ist = w.zustand(r.reserve)
                yield self._log(t["verloren_halten" if s.halten else "verloren"].format(
                    steht=t["steht"].format(r=ganz(ist)) if ist_zahl(ist) else ""))
            return
        # ---------- Eingriff, aber der Akku entlädt weiter ----------
        if s.eingriff and a.id == "leck" and s.leistung > 200:
            if not self.haelt_echt():
                return
            yield self._log(t["leck"].format(kw=_kw(s.leistung), r=ganz(s.reserve) if _nummer(s.reserve) else "–",
                                             soc=runden(s.soc) if soc_num else "–"))
            return
        # ---------- aufräumen: Laden & Halten hat die von der Bremse gesetzte Reserve als „vorher“ zurückgestellt ----------
        if (not s.eingriff and not s.halten and not s.rest and a.id in ("takt", "start", "einstellung") and _nummer(s.m_vorher)
                and s.eigene and self._reserve_ist(w) != ganz(s.m_vorher)
                and not self._an(w, r.eingriff) and not self._an(w, r.halten)):
            vorher = ganz(s.m_vorher)
            yield Aufruf("number.set_value", r.reserve, {"value": vorher}, weiter=True)
            yield Warte(lambda: self._reserve_ist(w) == vorher, 120)
            if self._reserve_ist(w) == vorher:
                yield self._log(t["aufgeraeumt"].format(v=vorher))
            return
        # ---------- bremsen (oder neu bremsen, wenn jemand die Reserve im Eingriff umgestellt hat) ----------
        # Auch „umgestellt“ frisch prüfen: Ein Lauf, der hinter einem anderen gewartet hat, bremste sonst nach dem Lösen noch einmal
        if ((not s.eingriff and not self._an(w, r.eingriff)
             or s.umgestellt and self._an(w, r.eingriff) and self._reserve_ist(w) == ganz(s.reserve))
                and s.stufe in (AKTIV, BEOBACHTEN) and s.automatik and not s.halten and not s.notstrom
                and not s.kalib and a.id in ("tief", "takt", "einstellung") and s.umin_ok
                and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 100 and soc_num and s.soc < zahl(s.max_soc, 25)
                and not self._an(w, r.halten)):
            neu = max([5, int(math.ceil(s.soc))])
            # Reserve und Merker frisch lesen: Hat dieser Lauf hinter einem anderen gewartet, sind die vom Auslösen veraltet
            reserve = zahl(w.zustand(r.reserve))
            m = _merker(w.zustand(r.merker))
            # Was stünde ohne diesen Eingriff bald da? Was Laden & Halten noch zurückstellt, sonst die jetzige Reserve. Ist das ein Wert der
            # Bremse selbst, gilt weiter dessen „vorher“ – sonst bliebe die angehobene Reserve nach dem Lösen für immer stehen (B-239)
            basis = s.gemerkt if s.gemerkt >= 5 else ganz(reserve) if _nummer(reserve) else -1
            offen = _nummer(m.get("v")) and basis in (ganz(m.get("g"), -1), ganz(m.get("a"), -1))
            vorher = ganz(m.get("v")) if offen else basis
            umin = _v3(s.umin)
            if s.ausnahme:
                if a.id == "tief":
                    yield self._log(t["leer"].format(tage=s.leer_tage, zelle=s.zelle, umin=umin, soc=runden(s.soc)))
            elif s.stufe == BEOBACHTEN:
                if a.id == "tief":
                    yield self._log(t["wuerde"].format(r=ganz(reserve) if _nummer(reserve) else "–", neu=neu, zelle=s.zelle,
                                                       umin=umin, kw=_kw(s.leistung), soc=runden(s.soc)))
            elif _nummer(reserve) and neu <= ganz(reserve):
                if a.id == "tief":
                    yield self._log(t["nichts"].format(r=ganz(reserve), zelle=s.zelle, umin=umin, soc=runden(s.soc)))
            elif _nummer(reserve) and neu > ganz(reserve) and not s.rest:  # stellt Laden & Halten noch zurück: im nächsten Takt
                davor = f', "a": {basis}' if basis != vorher else ""
                # Ohne Merker nicht eingreifen (B-253): Fehlt der Helfer oder ist er zu kurz, schreibt Home Assistant nichts und meldet es nur im
                # Protokoll. Darum nachlesen. Fehlt der Helfer „Eingriff“, den Merker nicht anfassen: Der Takt nähme ihn für einen beendeten Eingriff
                merkbar = w.gibt_es(r.eingriff)
                if merkbar:
                    yield Aufruf("input_text.set_value", r.merker,
                                 {"value": f'{{"v": {vorher}, "g": {neu}{davor}, "t": {int(w.jetzt().timestamp())}}}'})
                if not (merkbar and w.zustand(r.merker).startswith(f'{{"v": {vorher}, "g": {neu},')):
                    if a.id != "takt" or w.jetzt().minute < 10:  # im Takt einmal je Stunde: War die Zelle schon tief, käme sonst nie eine Zeile
                        yield self._log(t["kein_merker"].format(merker=r.merker, eingriff=r.eingriff, zelle=s.zelle, umin=umin,
                                                                soc=runden(s.soc)))
                    return
                if s.m_vorher != vorher or s.m_gesetzt != neu:  # gleich sichern, nicht jeden neuen Versuch (B-251)
                    yield SICHERN
                yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)
                yield Warte(lambda: self._reserve_ist(w) == neu, 120)
                ok = self._reserve_ist(w) == neu
                if ok:
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                # misslungen: Der Merker bleibt. Kommt die Reserve noch später an, räumt der Takt sie weg
                kopf = t["bremst"].format(r=ganz(reserve), neu=neu) if ok else t["nicht"].format(neu=neu, ist=w.zustand(r.reserve))
                yield self._log(kopf + (t["umgestellt"] if s.umgestellt else "") + t["rest"].format(zelle=s.zelle, umin=umin, kw=_kw(s.leistung), soc=runden(s.soc)))
