"""Entlade-Bremse (Schutz der schwächsten Zelle) ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_entlade_bremse(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``0633b8d``
(Paket 1.75.1). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Sinkt die tiefste Zelle beim Entladen unter die Schwelle (eine Minute lang), hebt die Bremse die Notstromreserve auf den
aufgerundeten Ladestand (mindestens 5 %) und merkt sich die alte Reserve in einem Text-Helfer (``{"v": vorher, "g":
gesetzt, "t": Zeitpunkt}``). Sie gibt frei, wenn der Ladestand 3 Punkte über der gesetzten Reserve liegt, bei
Stromausfall, in einem anderen Akku-Modus, wenn Laden & Halten startet oder die Stufe umgestellt wird – und stellt die
alte Reserve zurück. Ausnahme alle N Tage: Ist die letzte Leer-Kalibrierung des BMS länger her, darf der Akku leer laufen.

**Zwei Stufen:** Die Stufe der Entlade-Bremse ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``). Die Stufe der Integration sagt nur, wer ausführt (Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: queued, max: 5):** Die Variablen gelten ab dem Auslösen (Schnappschuss); ``states(…)`` in
den Schritten, das Warten und ``now()`` lesen den Stand von dann. Ein Fehler beim Lesen des Merkers (kein JSON) oder des
Datums der Leer-Kalibrierung lässt den Lauf ausfallen, wie ein Fehler in den Variablen der Automation.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from datetime import datetime
import json
import math
from typing import Any, Callable

from .ablauf import (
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
        "rest": " · tiefste Zelle {zelle} {umin} V · Entladen {kw} kW · Ladestand {soc} %",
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
        "rest": " · lowest cell {zelle} {umin} V · discharging {kw} kW · state of charge {soc} %",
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
    zelle: str
    leer_tage: int | None
    ausnahme: bool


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


def _grenze(v: Any, lo: float, hi: float, sonst: Any) -> Any:
    """``([[v | float, lo] | max, hi] | min) if v eine Zahl ist else sonst``"""
    return min(max(float(v), lo), hi) if _zahlwert(v) else sonst


class EntladeBremse:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser."""

    MODUS, MAX = "queued", 5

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
               r.zelle_nr, r.zellen_je_modul, r.leer, r.werte, *r.backup, *r.netzstatus]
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
        t = w.zustand(self.r.merker)
        g = None
        if t.startswith("{"):
            try:
                m = json.loads(t)
                g = m.get("g") if isinstance(m, dict) else None
            except ValueError:
                return False  # Fehler in der Vorlage: der Auslöser bleibt, wie er war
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
        t = w.zustand(r.merker)
        merker: Any = {}
        if t.startswith("{"):
            try:
                merker = json.loads(t)
            except ValueError as err:
                raise _Fehler from err
        m_vorher = _vorlage(merker.get("v")) if isinstance(merker, dict) else None
        m_gesetzt = _vorlage(merker.get("g")) if isinstance(merker, dict) else None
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
        return Schnappschuss(
            schwelle=schwelle, max_soc=max_soc, stufe=w.zustand(r.stufe), umin=umin,
            umin_ok=umin is not None and 2.5 < umin < 3.6, leistung=watt(w, r.leistung), soc=soc,
            reserve=zahl(w.zustand(r.reserve)), eingriff=w.zustand(r.eingriff) == "on", automatik=w.zustand(r.modus) == AUTOMATIK,
            halten=w.zustand(r.halten) == "on", kalib=w.zustand(r.kalib) == "on", notstrom=self._notstrom(w),
            merker=merker if isinstance(merker, dict) else {}, m_vorher=m_vorher, m_gesetzt=m_gesetzt, zelle=zelle,
            leer_tage=leer_tage, ausnahme=bool(ausnahme))

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _reserve_ist(self, w: Welt) -> int:
        """``states(reserve_entity) | float(-1) | int(-1)``"""
        return ganz(zahl(w.zustand(self.r.reserve), -1), -1)

    def _log(self, text: str) -> Logbuch:
        return Logbuch(self.tl["log"], text, self.r.stufe)

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, t, s = self.r, self.tl, a.daten
        soc_num = _nummer(s.soc)
        # ---------- freigeben: Reserve zurückstellen (nie während Laden & Halten) ----------
        if s.eingriff and (s.stufe != AKTIV or not s.automatik or s.halten or s.notstrom
                           or (soc_num and _nummer(s.m_gesetzt) and s.soc >= s.m_gesetzt + 3)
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
            if (not s.halten and _nummer(s.m_vorher) and _nummer(s.reserve)
                    and ganz(s.reserve) == ganz(s.m_gesetzt, -1)):
                vorher = ganz(s.m_vorher)
                yield Aufruf("number.set_value", r.reserve, {"value": vorher}, weiter=True)
                yield Warte(lambda: self._reserve_ist(w) == vorher, 60)
            zurueck = _nummer(s.m_vorher) and self._reserve_ist(w) == ganz(s.m_vorher)
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            if zurueck or not _nummer(s.m_vorher):
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            zusatz = t["z_zurueck"].format(v=ganz(s.m_vorher)) if zurueck else (t["z_halten"] if s.halten else "")
            yield self._log(t["geloest"].format(grund=grund, zusatz=zusatz, zelle=s.zelle,
                                                umin=_v3(s.umin) if _nummer(s.umin) else "–"))
            return
        # ---------- Eingriff, aber der Akku entlädt weiter ----------
        if s.eingriff and a.id == "leck" and s.leistung > 200:
            if not self.haelt_echt():
                return
            yield self._log(t["leck"].format(kw=_kw(s.leistung), r=ganz(s.reserve) if _nummer(s.reserve) else "–",
                                             soc=runden(s.soc) if soc_num else "–"))
            return
        # ---------- aufräumen: Laden & Halten hat die von der Bremse gesetzte Reserve als „vorher“ zurückgestellt ----------
        if (not s.eingriff and not s.halten and a.id in ("takt", "start", "einstellung") and _nummer(s.m_vorher)
                and _nummer(s.reserve) and ganz(s.reserve) == ganz(s.m_gesetzt, -1)):
            vorher = ganz(s.m_vorher)
            yield Aufruf("number.set_value", r.reserve, {"value": vorher}, weiter=True)
            yield Warte(lambda: self._reserve_ist(w) == vorher, 60)
            if self._reserve_ist(w) == vorher:
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
                yield self._log(t["aufgeraeumt"].format(v=vorher))
            return
        # ---------- Merker erledigt oder älter als 3 Tage: leeren ----------
        if (not s.eingriff and not s.halten and a.id in ("takt", "start") and _nummer(s.m_vorher) and _nummer(s.reserve)
                and ganz(s.reserve) != ganz(s.m_gesetzt, -1)
                and (ganz(s.reserve) == ganz(s.m_vorher)
                     or w.jetzt().timestamp() - zahl(s.merker.get("t", 0), 0) > 3 * 86400)):
            yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            return
        # ---------- bremsen ----------
        if (not s.eingriff and s.stufe in (AKTIV, BEOBACHTEN) and s.automatik and not s.halten and not s.notstrom
                and not s.kalib and a.id in ("tief", "takt", "einstellung") and s.umin_ok
                and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 100 and soc_num and s.soc < zahl(s.max_soc, 25)):
            neu = max([5, int(math.ceil(s.soc))])
            umin = _v3(s.umin)
            if s.ausnahme:
                if a.id == "tief":
                    yield self._log(t["leer"].format(tage=s.leer_tage, zelle=s.zelle, umin=umin, soc=runden(s.soc)))
            elif s.stufe == BEOBACHTEN:
                if a.id == "tief":
                    yield self._log(t["wuerde"].format(r=ganz(s.reserve) if _nummer(s.reserve) else "–", neu=neu, zelle=s.zelle,
                                                       umin=umin, kw=_kw(s.leistung), soc=runden(s.soc)))
            elif _nummer(s.reserve) and neu <= ganz(s.reserve):
                if a.id == "tief":
                    yield self._log(t["nichts"].format(r=ganz(s.reserve), zelle=s.zelle, umin=umin, soc=runden(s.soc)))
            elif _nummer(s.reserve) and neu > ganz(s.reserve):
                yield Aufruf("input_text.set_value", r.merker,
                             {"value": '{"v": %d, "g": %d, "t": %d}' % (ganz(s.reserve), neu, int(w.jetzt().timestamp()))})
                yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)
                yield Warte(lambda: self._reserve_ist(w) == neu, 60)
                ok = self._reserve_ist(w) == neu
                if ok:
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                else:
                    yield Aufruf("input_text.set_value", r.merker, {"value": ""})
                kopf = t["bremst"].format(r=ganz(s.reserve), neu=neu) if ok else t["nicht"].format(neu=neu, ist=w.zustand(r.reserve))
                yield self._log(kopf + t["rest"].format(zelle=s.zelle, umin=umin, kw=_kw(s.leistung), soc=runden(s.soc)))
