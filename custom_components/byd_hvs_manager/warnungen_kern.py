"""Zellwarnung und Frühwarnung ohne Home Assistant (Baustein 0, Z-020 im Backlog 2.0).

Übertragen aus den Blueprints des Karten-Pakets 1.x (Stand v1.44.0, Commit 24b8afc):
``byd_akku_zellwarnung(.yaml/_en.yaml)`` und ``byd_akku_fruehwarnung(.yaml/_en.yaml)``. Ziel ist dasselbe Verhalten,
nicht ein besseres. Wo es abweicht, steht es hier und im Backlog.

**Auslöser wie in Home Assistant 2026.12** (``homeassistant/triggers/numeric_state.py`` und ``state.py`` gelesen):
- Zahl-Auslöser (``numeric_state`` mit ``below``/``above`` und ``for``): Er ist „scharf“, solange der Wert außerhalb
  der Grenze liegt. ``unavailable``/``unknown`` zählen als außerhalb. Kommt der Wert in die Grenze, startet die Wartezeit
  (strikt ``<`` bzw. ``>``). Verlässt er sie, fällt sie weg. Ein Text, der keine Zahl ist, macht nicht scharf, hebt
  aber eine laufende Wartezeit auf. Nach dem Auslösen erst wieder, wenn der Wert vorher draußen war.
- Zustands-Auslöser (``state`` mit ``not_to`` und ``for``): Jeder Wechsel auf einen Wert außerhalb der Liste startet
  die Wartezeit neu. Bleibt der Wert so lange gleich, löst er aus. Nur Attribute geändert: nichts.

**Beim Start (bewusst so festgelegt):** Die Blueprints hängen hier von der Reihenfolge beim Start von HA ab. 2.0 nimmt
den Wert beim Start wie einen Wechsel von „nicht verfügbar“: Liegt eine Zelle schon unter der Grenze, kommt nach der
Wartezeit eine Meldung (sofern die Sperrzeit vorbei ist); steht schon ein BMS-Fehler an, ebenso. Die Sperrzeit und die
Wiederholzeit überstehen einen Neustart (sie liegen gespeichert in warnungen.py, wie ``last_triggered``).

**Schwächste Zelle benennen:** Der Blueprint zählt Türme und Module an ``sensor.byd_towers``/``sensor.byd_modules``
(``| int(0)``). Sind die abgeschaltet (B-055), schreibt er „?“. 2.0 nimmt die Zahlen, die die Kennzahlen ohnehin
abzählen.

**Zahlen mit Komma:** Der Blueprint schreibt „2.79 V“, 2.0 „2,79 V“, wo die Sprache ein Komma nimmt (Z-151). Mehr
gewollte Abweichungen gibt es nicht.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from numbers import Number
import re
import sys
from typing import Any

from .sprachen import komma, texte

# ---------------------------------------------------------------------------------------------------------------------
# Werte wie in Vorlagen


def mit_komma(wert: str, lang: str) -> str:
    """Eine Zahl als Text, wie die Sprache sie schreibt; alles andere („unknown“, „–“, „leer“) bleibt."""
    return wert.replace(".", ",") if re.fullmatch(r"-?\d+\.\d+", wert) and komma(lang) else wert


def ganzzahl(wert: Any, sonst: int | None = None) -> int | None:
    """Filter ``int`` von HA: Zahl oder Text, Kommazahl wird abgeschnitten."""
    try:
        return int(wert, 10) if isinstance(wert, str) else int(wert)
    except (TypeError, ValueError):
        try:
            return int(float(wert))
        except (TypeError, ValueError, OverflowError):
            return sonst


def kommazahl(wert: Any, sonst: float | None = None) -> float | None:
    """Filter ``float`` von HA."""
    try:
        return float(wert)
    except (TypeError, ValueError):
        return sonst


def text(wert: Any) -> str:
    """Wie ``~`` in Jinja: ``str()``, auch für None („None“)."""
    return str(wert)


def zustand(wert: Any) -> str:
    """Zustand einer Entität als Text, wie Home Assistant ihn aus ``native_value`` macht (``Entity._stringify_state``)."""
    if wert is None:
        return "unknown"
    if isinstance(wert, float):
        return f"{wert:.{_FLOAT_PRECISION}}"
    return str(wert)


# ---------------------------------------------------------------------------------------------------------------------
# Auslöser

NICHT_DA = ("unavailable", "unknown")
# wie FLOAT_PRECISION in homeassistant/helpers/entity.py (= 15)
_FLOAT_PRECISION = abs(math.floor(math.log10(abs(sys.float_info.epsilon)))) - 1


class ZahlAusloeser:
    """``numeric_state`` mit ``below`` oder ``above`` und ``for``."""

    def __init__(self, below: float | None = None, above: float | None = None, dauer: timedelta = timedelta(0)) -> None:
        self.below, self.above, self.dauer = below, above, dauer
        self.scharf = False
        self.frist: datetime | None = None

    def _passt(self, wert: Any) -> bool | None:
        """True/False; None = kein Zahlwert (in HA ein Fehler: nichts ändern)."""
        if wert is None or wert in NICHT_DA:
            return False
        try:
            f = float(wert)
        except (TypeError, ValueError):
            return None
        if self.below is not None and not f < self.below:
            return False
        if self.above is not None and not f > self.above:
            return False
        return True

    def start(self, wert: Any) -> None:
        """Beim Einrichten: scharf, wenn der Wert außerhalb liegt (Fehler: nicht scharf)."""
        self.scharf = self._passt(wert) is False
        self.frist = None

    def neu(self, wert: Any, jetzt: datetime) -> bool:
        """Neuer Wert. True = löst sofort aus (ohne Wartezeit)."""
        passt = self._passt(wert)
        if passt is not True and self.frist is not None:  # Wartezeit fällt weg (auch bei Fehler)
            self.frist = None
        if passt is None:
            return False
        if not passt:
            self.scharf = True
            return False
        if not self.scharf:
            return False
        self.scharf = False
        if not self.dauer:
            return True
        self.frist = jetzt + self.dauer
        return False

    def faellig(self, jetzt: datetime) -> bool:
        if self.frist is not None and jetzt >= self.frist:
            self.frist = None
            return True
        return False


class ZustandAusloeser:
    """``state`` mit ``not_to`` und ``for`` (ohne ``from``/``to``)."""

    def __init__(self, nicht: tuple[str, ...], dauer: timedelta = timedelta(0)) -> None:
        self.nicht, self.dauer = nicht, dauer
        self.wert: str | None = None
        self.frist: datetime | None = None

    def neu(self, wert: str | None, jetzt: datetime) -> bool:
        alt, self.wert = self.wert, wert
        if wert == alt:  # nur Attribute geändert
            return False
        self.frist = None  # anderer Wert: eine laufende Wartezeit fällt weg
        if wert is None or wert in self.nicht:
            return False
        if not self.dauer:
            return True
        self.frist = jetzt + self.dauer
        return False

    def faellig(self, jetzt: datetime) -> bool:
        if self.frist is not None and jetzt >= self.frist:
            self.frist = None
            return True
        return False


# ---------------------------------------------------------------------------------------------------------------------
# Zellwarnung

TIEF, SPREIZUNG, FEHLER = "tief", "spreizung", "fehler"


@dataclass
class ZellEinstellungen:
    """Eingaben des Blueprints mit seinen Vorgaben."""

    min_cell_v: float = 2.8
    min_cell_minutes: float = 1
    spread_mv: float = 350
    spread_minutes: float = 10
    error_minutes: float = 2
    cooldown_hours: float = 6


class Zellwarnung:
    """Drei Auslöser, eine gemeinsame Sperrzeit (``last_triggered`` der Automation, auch nach einem BMS-Fehler)."""

    def __init__(self, e: ZellEinstellungen, zuletzt: datetime | None = None) -> None:
        self.e = e
        self.zuletzt = zuletzt
        self.tief = ZahlAusloeser(below=e.min_cell_v, dauer=timedelta(minutes=e.min_cell_minutes))
        self.spreizung = ZahlAusloeser(above=e.spread_mv, dauer=timedelta(minutes=e.spread_minutes))
        self.fehler = ZustandAusloeser(("0", *NICHT_DA), timedelta(minutes=e.error_minutes))

    def start(self, jetzt: datetime, tief: Any, spreizung: Any, fehler: str | None) -> list[str]:
        """Beim Start wie ein Wechsel von „nicht verfügbar“ (siehe oben)."""
        self.tief.start(None)
        self.spreizung.start(None)
        return self.werte(jetzt, tief, spreizung) + self.bms(jetzt, fehler)

    def werte(self, jetzt: datetime, tief: Any, spreizung: Any) -> list[str]:
        """Neue Kennzahlen (tiefste Zelle in V, Spreizung in mV; None = nicht verfügbar)."""
        aus = []
        if self.tief.neu(tief, jetzt):
            aus.append(TIEF)
        if self.spreizung.neu(spreizung, jetzt):
            aus.append(SPREIZUNG)
        return aus

    def bms(self, jetzt: datetime, fehler: str | None) -> list[str]:
        return [FEHLER] if self.fehler.neu(fehler, jetzt) else []

    def faellig(self, jetzt: datetime) -> list[str]:
        return [g for g, a in ((TIEF, self.tief), (SPREIZUNG, self.spreizung), (FEHLER, self.fehler)) if a.faellig(jetzt)]

    def naechste(self) -> datetime | None:
        fristen = [a.frist for a in (self.tief, self.spreizung, self.fehler) if a.frist is not None]
        return min(fristen) if fristen else None

    def darf(self, grund: str, jetzt: datetime) -> bool:
        """Bedingung des Blueprints. Erfüllt = die Automation läuft und ``last_triggered`` wird gesetzt."""
        return (grund == FEHLER or self.zuletzt is None
                or (jetzt - self.zuletzt) > timedelta(hours=kommazahl(self.e.cooldown_hours, 6)))

    def ausloesen(self, grund: str, jetzt: datetime) -> bool:
        """Auslöser kam: Bedingung prüfen und bei Erfolg die Zeit merken. True = melden."""
        if not self.darf(grund, jetzt):
            return False
        self.zuletzt = jetzt
        return True


def schwaechste_zelle(module: dict[tuple[int, int], list], tuerme: int, je_turm: int) -> str:
    """Name der tiefsten Zelle wie im Blueprint: „M1.15“, bei mehreren Türmen „T2.M1.15“, sonst „?“.

    ``module``: Zellspannungen (mV) je (Turm, Modul). Erste tiefste Zelle in der Reihenfolge Turm, Modul, Zelle."""
    t_n = max(tuerme, 1)
    bester, name = 999999, "?"
    for t in range(1, t_n + 1):
        for m in range(1, je_turm + 1):
            for i, v in enumerate(module.get((t, m)) or [], start=1):
                mv = ganzzahl(v, 999999)
                if mv < bester:
                    bester = mv
                    name = (f"T{t}." if t_n > 1 else "") + f"M{m}.{i}"
    return name


ZELL_TEXTE = {
    "de": {
        "titel_fehler": "Akku: BMS-Fehler", "titel": "Akku: Zelle schwach",
        TIEF: "Zelle {zelle} bei {tief} V (Ladestand {soc} %).",
        SPREIZUNG: "Zellen-Spreizung {spreizung} mV, schwächste Zelle {zelle} ({abweichung} mV zum Median).",
        FEHLER: "BMS meldet Fehler {fehler}: {fehler_text}.",
    },
    "en": {
        "titel_fehler": "Battery: BMS error", "titel": "Battery: weak cell",
        TIEF: "Cell {zelle} at {tief} V (state of charge {soc} %).",
        SPREIZUNG: "Cell spread {spreizung} mV, weakest cell {zelle} ({abweichung} mV from the median).",
        FEHLER: "BMS reports error {fehler}: {fehler_text}.",
    },
}


def zell_meldung(grund: str, lang: str, *, zelle: str, tief: str, spreizung: str, abweichung: str, soc: str,
                 fehler: str, fehler_text: str) -> tuple[str, str]:
    """Titel und Text. Alle Werte als Zustands-Text (wie ``states(…)``)."""
    t = texte(ZELL_TEXTE, __name__, lang)
    titel = t["titel_fehler"] if grund == FEHLER else t["titel"]
    tief, spreizung, abweichung, soc = (mit_komma(x, lang) for x in (tief, spreizung, abweichung, soc))
    return titel, t[grund].format(zelle=zelle, tief=tief, spreizung=spreizung, abweichung=abweichung, soc=soc,
                                  fehler=fehler, fehler_text=fehler_text)


# ---------------------------------------------------------------------------------------------------------------------
# Akku nicht erreichbar (Z-181, nur in 2.0)

AUSFALL_MIN = 30  # byd_hvs fragt mehrmals in der Minute; ein Neustart von HA oder ein Update des Akkus dauert kürzer


class Ausfall:
    """Wie lange kommen schon keine Werte? Einzelne Fehlabfragen und ein Neustart von HA zählen nicht."""

    def __init__(self) -> None:
        self.seit: datetime | None = None
        self.lange = False

    def werte(self, jetzt: datetime, da: bool | None) -> bool:
        """``da``: False = kein einziger Wert, None = nicht prüfbar. True genau einmal je Ausfall: wenn die Zeit um ist."""
        if da is not False:
            self.seit, self.lange = None, False
            return False
        if self.seit is None:
            self.seit = jetzt
        if self.lange or jetzt - self.seit < timedelta(minutes=AUSFALL_MIN):
            return False
        self.lange = True
        return True


AUSFALL_TEXTE = {
    "de": {
        "titel": "Akku: nicht erreichbar",
        "text": "Seit {minuten} Minuten kommen keine Werte vom Akku. Prüfe seine Netzwerkverbindung und ob er eingeschaltet ist. "
                "So lange gibt es keine Zellwarnung.",
    },
    "en": {
        "titel": "Battery: not reachable",
        "text": "No values from the battery for {minuten} minutes. Check its network connection and whether it is switched on. "
                "Until then there is no cell warning.",
    },
}


def ausfall_meldung(lang: str) -> tuple[str, str]:
    t = texte(AUSFALL_TEXTE, __name__, lang)
    return t["titel"], t["text"].format(minuten=AUSFALL_MIN)


# ---------------------------------------------------------------------------------------------------------------------
# Frühwarnung


@dataclass
class FruehEinstellungen:
    module_limit_mv: float = -150
    module_change_mv: float = 40
    jump_limit: float = 10
    capacity_limit_pct: float = 70
    check_time: str = "09:00:00"
    max_age_days: float = 45
    repeat_days: float = 7


@dataclass
class FruehQuellen:
    """Was der Blueprint von den drei Sensoren liest: Zustand als Text, Attribute wie gespeichert."""

    modul_zustand: str = "unknown"
    modul: dict[str, Any] = field(default_factory=dict)
    sprung: dict[str, Any] = field(default_factory=dict)
    kapazitaet_zustand: str = "unknown"
    kapazitaet: dict[str, Any] = field(default_factory=dict)


FRUEH_TEXTE = {
    "de": {
        "titel": "BYD-Akku: Frühwarnung",
        "modul": "Modul ", "turm": " (Turm {turm})",
        "grenze": "{name}: tiefste Zelle {mv} mV zum Turm-Median beim tiefsten Ladestand (Grenze {grenze} mV, Stand {tag}).",
        "aenderung": "{name}: in 30 Tagen um {mv} mV schlechter geworden (vorher {vorher} mV, Stand {tag}).",
        "sprung": "Ladestand unten: Bei „leer“ lag das BMS im Schnitt der letzten fünf Mal {j5} Prozentpunkte zu hoch "
                  "(zuletzt {vorher} → {ziel} % am {tag}).",
        "kapazitaet": "Nutzbar zuletzt {kwh} kWh = {p} % von {nenn} kWh Nennkapazität ({richtung} am {tag}; geladen leer → "
                      "voll zuletzt {geladen} kWh).",
        "richtung": {"geladen": "geladen", "sonst": "{r}"},  # „entnommen“, wie es im Attribut steht
        "verlauf": "\n\nVerlauf: Akku-Zellen-Karte → Akku-Info → Verlauf & Bericht",
    },
    "en": {
        "titel": "BYD battery: early warning",
        "modul": "Module ", "turm": " (tower {turm})",
        "grenze": "{name}: lowest cell {mv} mV from the tower median at the lowest state of charge (limit {grenze} mV, as of {tag}).",
        "aenderung": "{name}: {mv} mV worse within 30 days (before {vorher} mV, as of {tag}).",
        "sprung": "State of charge at the bottom: at “empty” the BMS was on average {j5} percentage points too high over "
                  "the last five times (last {vorher} → {ziel} % on {tag}).",
        "kapazitaet": "Last usable {kwh} kWh = {p} % of {nenn} kWh nominal capacity ({richtung} on {tag}; last charged "
                      "empty → full {geladen} kWh).",
        "richtung": {"geladen": "charged", "sonst": "discharged"},
        "verlauf": "\n\nHistory: battery cells card → Battery info → History & report",
    },
}


def _zahl(x: Any) -> bool:
    """Jinja-Test ``is number``."""
    return isinstance(x, Number)


def frueh_befunde(q: FruehQuellen, e: FruehEinstellungen, jetzt: datetime, lang: str) -> list[str]:
    """Die Variable ``befunde`` des Blueprints: je ausgelöster Prüfung ein Satz."""
    t = texte(FRUEH_TEXTE, __name__, lang)
    aus: list[str] = []

    def zahl(wert: Any) -> str:
        return mit_komma(text(wert), lang)
    ab = (jetzt - timedelta(days=ganzzahl(e.max_age_days, 45))).strftime("%Y-%m-%d")
    mv = kommazahl(q.modul_zustand)
    a = q.modul.get("aenderung_mv")
    md = text(q.modul.get("letzter_tag") or "")
    name = t["modul"] + text(q.modul.get("modul") or "?") + (
        t["turm"].format(turm=text(q.modul.get("turm"))) if len(q.modul.get("module_mv") or []) > 1 else "")
    grenze = kommazahl(e.module_limit_mv, 0)
    if md[:10] >= ab:
        if grenze < 0 and mv is not None and mv < grenze:
            aus.append(t["grenze"].format(name=name, mv=ganzzahl(mv), grenze=ganzzahl(e.module_limit_mv), tag=md))
        aend = kommazahl(e.module_change_mv, 0)
        if aend > 0 and _zahl(a) and a < -aend:
            aus.append(t["aenderung"].format(name=name, mv=ganzzahl(-a), vorher=zahl(q.modul.get("vergleich_mv")), tag=md))
    j5 = q.sprung.get("mittel_letzte_5")
    jz = text(q.sprung.get("zeit") or "")
    jl = kommazahl(e.jump_limit, 0)
    if jl > 0 and _zahl(j5) and j5 >= jl and jz[:10] >= ab:
        aus.append(t["sprung"].format(j5=zahl(j5), vorher=zahl(q.sprung.get("soc_vorher")), ziel=zahl(q.sprung.get("ziel")),
                                      tag=jz[:10]))
    p = q.kapazitaet.get("anteil_nenn_prozent")
    cd = text(q.kapazitaet.get("gemessen_am") or "")
    cl = kommazahl(e.capacity_limit_pct, 0)
    if cl > 0 and _zahl(p) and p < cl and cd[:10] >= ab:
        r = text(q.kapazitaet.get("richtung"))
        richtung = t["richtung"].get(r, t["richtung"]["sonst"]).format(r=r)
        aus.append(t["kapazitaet"].format(kwh=zahl(q.kapazitaet_zustand), p=zahl(p), nenn=zahl(q.kapazitaet.get("nenn_kwh")),
                                          richtung=richtung, tag=cd,
                                          geladen=zahl(q.kapazitaet.get("geladen_kwh") or "–")))
    return aus


def frueh_meldung(befunde: list[str], url: str, lang: str) -> tuple[str, str]:
    t = texte(FRUEH_TEXTE, __name__, lang)
    return t["titel"], "\n".join(befunde) + t["verlauf"] + ((" – " + url) if url else "")


def nur_beobachtet(letzte: dict[str, Any] | None, aktiv: bool) -> bool:
    """Kam die letzte Meldung nur auf „beobachten“, und jetzt gilt „aktiv“? Dann hat sie niemand gesehen, und ihre Sperr- oder
    Wiederholzeit zählt nicht (Z-236). 1.x kennt das nicht: Dort gibt es diese Stufe bei den Warnungen nicht."""
    return aktiv and letzte is not None and letzte.get("stufe") == "beobachten"


def frueh_darf(zuletzt: datetime | None, jetzt: datetime, repeat_days: float) -> bool:
    """Wiederholzeit wie im Blueprint (10 Minuten Spiel, damit es am selben Uhrzeit-Termin wieder geht)."""
    return zuletzt is None or (jetzt - zuletzt) > timedelta(days=kommazahl(repeat_days, 7), minutes=-10)
