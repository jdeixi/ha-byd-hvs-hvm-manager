"""Kostal Plenticore, Stufe 4 des Testplans: **geführter Gerätetest** – Plan, Vorbedingungen und Urteil, ohne Home
Assistant (die Unit-Tests prüfen es ohne HA). Den Ablauf in Home Assistant macht ``geraetetest.py``, geschrieben wird nur
über ``kostal_schreiben``.

Der Tester drückt den Knopf „Kostal-Gerätetest starten“ und ist dabei. 2.0 schreibt dann kurz an den Wechselrichter, je
Schritt ``SCHRITT_S`` Sekunden mit höchstens ``LEISTUNG_W`` Watt, und misst dabei die Akku-Leistung (582). Die Akku-
Steuerung bleibt die ganze Zeit bei „Nur beobachten“.

**Reihenfolge** (anders als in der ersten Skizze): zuerst die Grenzen (1038/1040), danach der Sollwert (1034). Ein
geschriebener Sollwert gilt beim Kostal weiter, solange irgendein Akku-Register geschrieben wird (openHAB) – stünde er
vorne, liefe er in den Sperr-Schritten mit und verfälschte sie.

1. Laden sperren: 1038 = 0 (1040 = Wert von vorher)
2. Entladen sperren: 1040 = 0 (1038 = Wert von vorher)
3. Grenzen: 1038 = 1040 = 500 W
4. Netzladen: 1034 = −500 W (1038/1040 = Werte von vorher) – nur wenn Netzladen erlaubt ist (Dialog)
5. Entladen: 1034 = +500 W (1038/1040 = Werte von vorher) – nur wenn der Ladestand deutlich über 1042 liegt
6. Zurück auf automatisch: nichts mehr schreiben, die Wartezeit (Web-Portal) plus ``NACHLAUF_S`` abwarten, dann messen.
   Der letzte Sollwert gilt bis dahin weiter – genau daran sieht man, ob der Wechselrichter wieder selbst regelt.

**1042 (Mindest-Ladestand, „Halten“) wird nie geschrieben:** Am G1 zeigt es die Einstellung aus dem Web-Portal; ob ein
geschriebener Wert nach der Wartezeit verfällt, ist unbelegt.

**Urteil je Schritt** nur aus 582 (Akku-Leistung; minus = laden, plus = entladen), Median der zweiten Hälfte des Schritts:
folgt / folgt nicht / nicht prüfbar (z. B. „Laden sperren“, wenn der Akku vorher gar nicht lud – im Dezember ohne PV
üblich) / übersprungen. Steht 1080 nicht auf 2, ignoriert der Kostal die Befehle still – dafür ist die Vorbedingung da.

**Wolken und Lastwechsel** (Z-094): Der Vorlauf ist bei den späteren Schritten schon Minuten alt. Was der Akku ohne Befehl
täte, zeigt dann der letzte Schritt, der diese Richtung frei ließ (``ohne_befehl``): „Entladen sperren“ lässt das Laden
frei, „Laden sperren“ das Entladen. Eine Sperre gilt nur als befolgt, wenn der Akku nach dem Freigeben wieder lud bzw.
entlud (``nachpruefen``). Die Grenze zählt nur, wenn der Akku wirklich an ihr steht.

**Abbruch** (Knopf, Ladestand außerhalb ``SOC_ABBRUCH``, Lesefehler, Ausnahme beim Schreiben, Zurücklesen passt nicht,
eine Funktion auf „Aktiv“, Neuladen): sofort aufhören; einmal ``rueckweg`` schreiben (1034 = 0, 1038/1040 = Werte von
vorher), dann nichts mehr. Bis die Wartezeit abläuft, gilt dieser letzte Befehl.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import median
from typing import Any

from .kostal_lesen import STEUERUNG_MODBUS, wortfolge_geprueft
from .kostal_schreiben import ENTLADE_MAX, GRENZE_MAX_W, LADE_MAX, SOLLWERT, SOLLWERT_MAX_W
from .sma_lesen import BESTANDEN

LEISTUNG_W = 500.0
assert LEISTUNG_W <= SOLLWERT_MAX_W
SCHRITT_S = 120  # Vorgabe; im Dialog 30–600
SCHRITT_MIN_S, SCHRITT_MAX_S = 30, 600
NACHSCHREIBEN_S = 10  # so oft neu schreiben und messen
VORLAUF_S = 30  # vor dem ersten Schreiben messen (wie regelt der Kostal selbst?)
NACHLAUF_S = 60  # nach der Wartezeit noch so lange warten
MESSEN_S = 30  # am Ende so lange messen
WARTEZEIT_MIN_S, WARTEZEIT_MAX_S = 30, 900  # mindestens 3 × NACHSCHREIBEN_S: sonst übernimmt der Kostal zwischen zwei Runden
assert WARTEZEIT_MIN_S >= 3 * NACHSCHREIBEN_S
SOC_START = (30, 80)  # Ladestand beim Start
SOC_ABBRUCH = (25, 85)  # während des Tests
PROBE_MAX_ALTER_S = 600
ENTLADEN_ABSTAND = 10  # Punkte über 1042
START_ABSTAND = 5  # beim Start mindestens so viele Punkte über 1042: darunter lädt der Kostal selbst nach (Kostal G1: 28 % < 40 %)
GRENZE_MIN_W = LEISTUNG_W  # 1038/1040 von vorher mindestens so hoch, sonst sind 500 W keine Grenze
NAH_W = 300.0  # so nah am Befehl (W) ist die Leistung von vorher nicht von „folgt“ zu unterscheiden
TOL_W = 50.0  # Toleranz beim Zurücklesen und beim Urteil „gesperrt“
GENAU_W = 25.0  # so genau trifft ein Kostal, der folgt, 500 W (am G1 auf wenige Watt); darunter bremst die Grenze nicht

FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, UEBERSPRUNGEN, ABGEBROCHEN = (
    "folgt", "folgt_nicht", "nicht_pruefbar", "uebersprungen", "abgebrochen")
LADEN_SPERREN, ENTLADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADEN, ZURUECK = (
    "laden_sperren", "entladen_sperren", "grenzen", "netzladen", "entladen", "zurueck")
SCHRITTE = (LADEN_SPERREN, ENTLADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADEN, ZURUECK)

# Zustände des Tests (Sensor)
BEREIT, LAEUFT, FERTIG, ABBRUCH = "bereit", "laeuft", "fertig", "abgebrochen"
ZUSTAENDE = (BEREIT, LAEUFT, FERTIG, ABBRUCH)

TEXTE: dict[str, tuple[str, str]] = {
    # Schritte
    LADEN_SPERREN: ("Laden sperren", "Block charging"),
    ENTLADEN_SPERREN: ("Entladen sperren", "Block discharging"),
    GRENZEN: ("Grenzen 500 W", "Limits 500 W"),
    NETZLADEN: ("Netzladen 500 W", "Grid charging 500 W"),
    ENTLADEN: ("Entladen 500 W", "Discharging 500 W"),
    ZURUECK: ("Zurück auf automatisch", "Back to automatic"),
    "vorlauf": ("Vorlauf: messen, wie der Wechselrichter selbst regelt", "Lead-in: measuring how the inverter regulates itself"),
    # Ergebnisse
    FOLGT: ("folgt", "follows"),
    FOLGT_NICHT: ("folgt nicht", "does not follow"),
    NICHT_PRUEFBAR: ("nicht prüfbar", "cannot be checked"),
    UEBERSPRUNGEN: ("übersprungen", "skipped"),
    ABGEBROCHEN: ("abgebrochen", "aborted"),
    # Gründe: Vorbedingungen
    "nicht_kostal": ("im Dialog „Wechselrichter“ ist kein Kostal mit Adresse eingetragen",
                     "no Kostal with an address is set in the “Inverter” dialog"),
    "nicht_erlaubt": ("der Gerätetest ist im Dialog „Kostal-Gerätetest“ nicht erlaubt",
                      "the device test is not allowed in the “Kostal device test” dialog"),
    "laeuft_schon": ("der Gerätetest läuft schon", "the device test is already running"),
    "probe_alt": ("erst die Kostal-Lese-Probe starten (sie muss bestanden und jünger als 10 Minuten sein)",
                  "run the Kostal read probe first (it must have passed and be less than 10 minutes old)"),
    "keine_verbindung": ("keine Verbindung zum Wechselrichter", "no connection to the inverter"),
    "nicht_lesbar": ("ein Register für den Test ist nicht lesbar (1034, 1038, 1040, 1042, 1080, 514, 582, 210)",
                     "a register for the test cannot be read (1034, 1038, 1040, 1042, 1080, 514, 582, 210)"),
    "nicht_modbus": ("die Batteriesteuerung steht nicht auf „extern über Modbus“ (1080 ≠ 2)",
                     "battery control is not set to “external via Modbus” (1080 ≠ 2)"),
    "wortfolge": ("die Wortfolge ist nicht bestätigt (210 passt nicht zu 514)",
                  "the word order is not confirmed (210 does not match 514)"),
    "ladestand": ("der Ladestand liegt nicht zwischen 30 und 80 %", "the state of charge is not between 30 and 80 %"),
    "unter_minimum": ("der Ladestand liegt nicht mindestens 5 Punkte über dem Mindest-Ladestand (1042)",
                      "the state of charge is not at least 5 points above the minimum state of charge (1042)"),
    "grenzen_klein": ("1038 oder 1040 liegt schon unter 500 W", "1038 or 1040 is already below 500 W"),
    "grenzen_gross": ("1038 oder 1040 liegt über 20 kW oder ist keine Zahl – bitte melden",
                      "1038 or 1040 is above 20 kW or not a number – please report"),
    "aktiv": ("eine Funktion der Akku-Steuerung steht auf „Aktiv“", "a battery-control function is set to “Active”"),
    # Gründe: übersprungen / nicht prüfbar
    "netzladen_nicht_erlaubt": ("Netzladen ist im Dialog nicht erlaubt", "grid charging is not allowed in the dialog"),
    "ladestand_nahe_minimum": ("der Ladestand liegt nicht mindestens 10 Punkte über 1042",
                               "the state of charge is not at least 10 points above 1042"),
    "lud_nicht": ("der Akku lud vorher nicht", "the battery was not charging before"),
    "entlud_nicht": ("der Akku entlud vorher nicht", "the battery was not discharging before"),
    "unter_grenze": ("die Akku-Leistung lag vorher schon unter 650 W", "battery power was already below 650 W"),
    "keine_messung": ("keine Messung", "no measurement"),
    "gefallen": ("die Akku-Leistung blieb unter 500 W, die Grenze musste nicht bremsen",
                 "battery power stayed below 500 W, the limit did not have to act"),
    "lud_danach_nicht": ("nach dem Freigeben lud der Akku auch nicht, vielleicht fehlte nur der PV-Überschuss",
                         "after the release the battery did not charge either; maybe there was just no PV surplus"),
    "entlud_danach_nicht": ("nach dem Freigeben entlud der Akku auch nicht, vielleicht fehlte nur die Last",
                            "after the release the battery did not discharge either; maybe there was just no load"),
    "losgelassen": ("der letzte Befehl gilt nicht mehr, die Leistung ist aber anders als vorher",
                    "the last command no longer applies, but the power differs from before"),
    "nachgeprueft": ("nachgeprüft", "rechecked"),
    "unklar": ("die Leistung passt weder zu vorher noch zum letzten Befehl",
               "the power matches neither the earlier value nor the last command"),
    "gleich": ("der letzte Befehl lag zu nah an der Leistung von vorher", "the last command was too close to the earlier power"),
    "wie_vorher": ("die Akku-Leistung lag vorher schon nahe am Befehl", "battery power was already close to the command before"),
    "haelt_noch": ("der Wechselrichter hält noch den letzten Befehl", "the inverter still holds the last command"),
    # Gründe: Abbruch
    "knopf": ("Knopf „abbrechen“", "“abort” button"),
    "zuruecksetzen": ("„Alles zurücksetzen“", "“Reset everything”"),
    "neuladen": ("2.0 wurde neu geladen oder beendet", "2.0 was reloaded or stopped"),
    "ladestand_abbruch": ("der Ladestand lag außerhalb 25–85 %", "the state of charge left 25–85 %"),
    "lesefehler": ("zweimal hintereinander kein Messwert", "no reading twice in a row"),
    "schreiben_abgelehnt": ("der Wechselrichter hat das Schreiben abgelehnt", "the inverter refused the write"),
    "zurueckgelesen": ("der zurückgelesene Wert passt nicht zum geschriebenen", "the value read back does not match the one written"),
    "zurueck_abweichend": ("zeigt beim Zurücklesen", "reads back"),
    "zurueck_gelesen": ("zurückgelesen", "read back"),
    "fehler": ("unerwarteter Fehler", "unexpected error"),
}


def text(code: str, de: bool = True) -> str:
    t = TEXTE.get(code)
    return t[0 if de else 1] if t else code


@dataclass
class Schritt:
    """Ein Schritt: ``schreiben`` = Register → Wert (W), leer bei „zurück“; ``ergebnis``/``grund`` vorab gesetzt, wenn
    er gar nicht läuft (übersprungen, nicht prüfbar)."""

    name: str
    schreiben: dict[int, float] = field(default_factory=dict)
    ergebnis: str | None = None
    grund: str | None = None


def plan(vorher: dict[str, Any], netzladen_erlaubt: bool) -> list[Schritt]:
    """Die sechs Schritte aus den Werten von vorher (``lade_max_w``, ``entlade_max_w``, ``soc``, ``min_soc``)."""
    lade, entlade = float(vorher["lade_max_w"]), float(vorher["entlade_max_w"])
    p = LEISTUNG_W
    s = [Schritt(LADEN_SPERREN, {LADE_MAX: 0.0, ENTLADE_MAX: entlade}),
         Schritt(ENTLADEN_SPERREN, {LADE_MAX: lade, ENTLADE_MAX: 0.0}),
         Schritt(GRENZEN, {LADE_MAX: p, ENTLADE_MAX: p}),
         Schritt(NETZLADEN, {SOLLWERT: -p, LADE_MAX: lade, ENTLADE_MAX: entlade}),
         Schritt(ENTLADEN, {SOLLWERT: p, LADE_MAX: lade, ENTLADE_MAX: entlade}),
         Schritt(ZURUECK)]
    if not netzladen_erlaubt:
        s[3].ergebnis, s[3].grund = UEBERSPRUNGEN, "netzladen_nicht_erlaubt"
    soc, min_soc = vorher.get("soc"), vorher.get("min_soc")
    if soc is None or min_soc is None or soc < min_soc + ENTLADEN_ABSTAND:
        s[4].ergebnis, s[4].grund = NICHT_PRUEFBAR, "ladestand_nahe_minimum"
    for x in s:  # nie mehr als erlaubt (kostal_schreiben prüft es noch einmal)
        assert all(r in (SOLLWERT, LADE_MAX, ENTLADE_MAX) for r in x.schreiben)
        assert abs(x.schreiben.get(SOLLWERT, 0.0)) <= SOLLWERT_MAX_W
    return s


def rueckweg(vorher: dict[str, Any]) -> dict[int, float]:
    """Nach einem Abbruch einmal schreiben: kein Sollwert mehr, die Grenzen von vorher."""
    return {SOLLWERT: 0.0, LADE_MAX: float(vorher["lade_max_w"]), ENTLADE_MAX: float(vorher["entlade_max_w"])}


VORHER = ("soc", "akku_w", "steuerung", "soc_genau", "min_soc", "lade_max_w", "entlade_max_w", "sollwert_w")


def vorbedingungen(*, kostal: bool, erlaubt: bool, laeuft: bool, probe: dict[str, Any] | None,
                   probe_alter_s: float | None, frisch: dict[str, Any] | None, fehler: str | None,
                   aktiv: list[str]) -> list[str]:
    """Warum der Test nicht starten darf (leer = darf). ``frisch``: eben gelesene Werte (``VORHER``); ``aktiv``: Namen
    der Funktionen auf „Aktiv“. Reihenfolge = Reihenfolge der Prüfung, der erste Grund ist der wichtigste."""
    if not kostal:
        return ["nicht_kostal"]
    if not erlaubt:
        return ["nicht_erlaubt"]
    if laeuft:
        return ["laeuft_schon"]
    gruende: list[str] = []
    if not probe or probe.get("zustand") != BESTANDEN or probe_alter_s is None or probe_alter_s > PROBE_MAX_ALTER_S:
        gruende.append("probe_alt")
    if aktiv:
        gruende.append("aktiv")
    if frisch is None or fehler is not None:
        return [*gruende, "keine_verbindung"]
    if any(frisch.get(k) is None for k in VORHER if k != "sollwert_w"):
        gruende.append("nicht_lesbar")
    if frisch.get("steuerung") is not None and frisch["steuerung"] != STEUERUNG_MODBUS:
        gruende.append("nicht_modbus")
    if frisch.get("soc") is not None and frisch.get("soc_genau") is not None and not wortfolge_geprueft(frisch):
        gruende.append("wortfolge")
    soc, min_soc = frisch.get("soc"), frisch.get("min_soc")
    if soc is not None and not SOC_START[0] <= soc <= SOC_START[1]:
        gruende.append("ladestand")
    elif soc is not None and min_soc is not None and soc < min_soc + START_ABSTAND:
        gruende.append("unter_minimum")  # Laden sperren würde gegen das Nachladen des Kostal arbeiten
    for k in ("lade_max_w", "entlade_max_w"):
        v = frisch.get(k)
        if v is None:
            continue
        if not (isinstance(v, (int, float)) and math.isfinite(v)) or v > GRENZE_MAX_W:
            gruende.append("grenzen_gross")  # das ließe sich als „von vorher“ nicht zurückschreiben
            break
        if v < GRENZE_MIN_W:
            gruende.append("grenzen_klein")
            break
    return gruende


def abbrechen_wegen(soc: float | None) -> str | None:
    """Laufende Prüfung je Runde: Ladestand außerhalb ``SOC_ABBRUCH`` → Grund."""
    if soc is not None and not SOC_ABBRUCH[0] <= soc <= SOC_ABBRUCH[1]:
        return "ladestand_abbruch"
    return None


def zurueck_streng(register: int) -> bool:
    """Bricht ein falsch zurückgelesener Wert ab? Nur beim Sollwert (1034). 1038/1040 zeigen am G1 vielleicht immer die
    berechnete Grenze (≈ 13 A × Spannung); dann notiert der Schritt das, und die Akku-Leistung (582) entscheidet."""
    return register == SOLLWERT


def zurueck_ok(register: int, geschrieben: float, gelesen: float | None) -> bool:
    """Passt der zurückgelesene Wert? Betrag und Vorzeichen. Darf kleiner sein (1038/1040 zeigen am G1 die gültige
    Grenze, ≈ 13 A × Spannung), nie größer; beim Sollwert auch nie mit anderem Vorzeichen. Nicht lesbar = passt nicht."""
    if gelesen is None:
        return False
    tol = max(TOL_W, 0.05 * abs(geschrieben))
    if abs(gelesen) > abs(geschrieben) + tol:
        return False
    if register == SOLLWERT:
        return not (abs(gelesen) > tol and (gelesen > 0) != (geschrieben > 0))
    return gelesen >= -tol


def gelesen_bereich(werte: dict[int, list[float | None]]) -> dict[str, list[float] | None]:
    """Zurückgelesene Werte eines Schritts je Register → [kleinster, größter] (None, wenn nie lesbar). Fürs Protokoll:
    So belegt ein Lauf, ob 1038/1040 genau den geschriebenen Wert zeigen (nicht nur „nicht höher“, Z-091)."""
    aus: dict[str, list[float] | None] = {}
    for reg, liste in sorted(werte.items()):
        g = [float(x) for x in liste if x is not None]
        aus[str(reg)] = [round(min(g), 1), round(max(g), 1)] if g else None
    return aus


def gelesen_text(bereich: dict[str, list[float] | None]) -> str:
    """„1038 = 500, 1040 = 498–500, 1034 = –“ (gerundet auf W)."""
    teile = []
    for reg, b in bereich.items():
        if b is None:
            teile.append(f"{reg} = –")
        elif round(b[0]) == round(b[1]):
            teile.append(f"{reg} = {b[0]:.0f}")
        else:
            teile.append(f"{reg} = {b[0]:.0f}–{b[1]:.0f}")
    return ", ".join(teile)


def _mitte(messungen: list[float]) -> float | None:
    m = [float(x) for x in messungen if x is not None]
    return float(median(m)) if m else None


def ohne_befehl(vorher_w: float | None, mitten: dict[str, float]) -> float | None:
    """Was täte der Akku gerade ohne Befehl? Aus den Medianen der bisherigen Schritte, sonst der Vorlauf (Z-094)."""
    g = mitten.get(GRENZEN)
    if g is not None and abs(g) < LEISTUNG_W - GENAU_W:
        return g  # unter der Grenze: sie bremste nicht
    laden, entladen = mitten.get(ENTLADEN_SPERREN), mitten.get(LADEN_SPERREN)  # die andere Richtung war frei
    if laden is not None and laden < -2 * TOL_W:
        return laden
    if entladen is not None and entladen > 2 * TOL_W:
        return entladen
    if laden is not None and entladen is not None:
        return 0.0  # beide Richtungen waren frei, der Akku stand
    return vorher_w


def nachpruefen(ergebnisse: dict[str, str], mitten: dict[str, float]) -> list[tuple[str, str]]:
    """Sperren, die als befolgt gelten, obwohl der Akku nach dem Freigeben auch nicht lud bzw. entlud → (Schritt, Grund)."""
    aus = []
    if ergebnisse.get(LADEN_SPERREN) == FOLGT and mitten.get(ENTLADEN_SPERREN, -math.inf) > -2 * TOL_W:
        aus.append((LADEN_SPERREN, "lud_danach_nicht"))
    if ergebnisse.get(ENTLADEN_SPERREN) == FOLGT and mitten.get(GRENZEN, math.inf) < 2 * TOL_W:
        aus.append((ENTLADEN_SPERREN, "entlud_danach_nicht"))
    return aus


def urteil(name: str, vorher_w: float | None, messungen: list[float],
           mitten: dict[str, float] | None = None) -> tuple[str, str | None, float | None]:
    """Ein Schritt (nicht „zurück“) → (Ergebnis, Grund, Median). ``messungen``: 582 aus der zweiten Hälfte;
    ``mitten``: Mediane der Schritte davor (für ``ohne_befehl``)."""
    m = _mitte(messungen)
    if m is None:
        return NICHT_PRUEFBAR, "keine_messung", None
    p = LEISTUNG_W
    v = vorher_w
    jetzt = ohne_befehl(vorher_w, mitten or {})
    if name in (NETZLADEN, ENTLADEN):
        # Lag der Akku vorher schon nahe am Befehl (nachts entlädt er mit der Hauslast), sähe Befolgen aus wie Nichtstun
        soll = -p if name == NETZLADEN else p
        if v is not None and abs(v - soll) <= NAH_W:
            return NICHT_PRUEFBAR, "wie_vorher", m
        if not 0.5 * p <= math.copysign(1.0, soll) * m <= 1.6 * p:
            return FOLGT_NICHT, None, m
        if jetzt is not None and abs(jetzt - soll) <= NAH_W and abs(m - soll) > GENAU_W:
            return NICHT_PRUEFBAR, "wie_vorher", m  # erst während des Tests in die Nähe gekommen (Wolken)
        return FOLGT, None, m
    if name == LADEN_SPERREN:
        if v is None or v > -2 * TOL_W:
            return NICHT_PRUEFBAR, "lud_nicht", m
        return (FOLGT if m >= -TOL_W else FOLGT_NICHT), None, m
    if name == ENTLADEN_SPERREN:
        v = (mitten or {}).get(LADEN_SPERREN, v)  # da war das Entladen frei
        if v is None or v < 2 * TOL_W:
            return NICHT_PRUEFBAR, "entlud_nicht", m
        return (FOLGT if m <= TOL_W else FOLGT_NICHT), None, m
    if name == GRENZEN:
        if jetzt is None or abs(jetzt) < p + 3 * TOL_W:
            return NICHT_PRUEFBAR, "unter_grenze", m
        if abs(m) < p - GENAU_W:
            return NICHT_PRUEFBAR, "gefallen", m
        return (FOLGT if abs(m) <= 1.2 * p + TOL_W else FOLGT_NICHT), None, m
    raise ValueError(name)


def urteil_zurueck(vorher_w: float | None, letzter_sollwert: float | None,
                   messungen: list[float]) -> tuple[str, str | None, float | None]:
    """„Zurück auf automatisch“: nach der Wartezeit wieder wie vorher, nicht mehr beim letzten Sollwert?"""
    m = _mitte(messungen)
    if m is None or vorher_w is None:
        return NICHT_PRUEFBAR, "keine_messung", m
    nah = NAH_W
    if letzter_sollwert is not None:
        if abs(vorher_w - letzter_sollwert) <= nah:
            return NICHT_PRUEFBAR, "gleich", m
        if abs(m - letzter_sollwert) <= 150.0:
            return FOLGT_NICHT, "haelt_noch", m
    if abs(m - vorher_w) <= nah:
        return FOLGT, None, m
    return NICHT_PRUEFBAR, "unklar" if letzter_sollwert is None else "losgelassen", m


def zweite_haelfte(messungen: list[tuple[float, float | None]], dauer_s: float) -> list[float]:
    """(Sekunden seit Schrittbeginn, 582) → Werte ab der Hälfte des Schritts (der Wechselrichter braucht Zeit)."""
    return [w for t, w in messungen if t >= dauer_s / 2 and w is not None]
