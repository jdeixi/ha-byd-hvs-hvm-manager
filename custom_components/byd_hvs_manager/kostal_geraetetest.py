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
   Der letzte Sollwert gilt bis dahin weiter – genau daran sieht man, ob der Wechselrichter wieder selbst regelt. Liefen
   4 und 5 nicht, stehen die Grenzen da noch auf 500 W: Dann einmal 1038/1040 = Werte von vorher (Z-214).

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

**Grenzen danach** (Z-214): An einem Kostal standen 1038 und 1040 nach einem Lauf auf 0, sobald er auf „Extern“ stand, und
der Akku tat nichts mehr. Darum liest 2.0 sie nach jedem Lauf noch einmal, wenn die Wartezeit und ``NACHLAUF_S`` vorbei sind
(``grenzen_urteil``), und der Knopf „Kostal-Grenzen zurückstellen“ schreibt einmal ``rueckweg``
(``grenzen_vorbedingungen``).

Was davon gespeichert wird, bildet ``ergebnisse`` aus dem Protokoll (``testergebnisse``), an manchen Stellen strenger als die
Anzeige: Als belegt gilt nur, was kein Zufall (Sonne, Last) erklärt. Teil 2 steht in ``kostal_teil2``.
"""

from __future__ import annotations

from collections.abc import Mapping
import math
from dataclasses import dataclass, field
from statistics import median
from typing import Any

from . import testergebnisse as TE
from . import sprachen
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
GRENZE_MIN_W = LEISTUNG_W  # 1038/1040 von vorher müssen darüber liegen: 500 W ließ vielleicht ein abgebrochener Lauf stehen
NAH_W = 300.0  # so nah am Befehl (W) ist die Leistung von vorher nicht von „folgt“ zu unterscheiden
TOL_W = 50.0  # Toleranz beim Zurücklesen und beim Urteil „gesperrt“
GENAU_W = 25.0  # so genau trifft ein Kostal, der folgt, 500 W (am G1 auf wenige Watt); darunter bremst die Grenze nicht
BELEGT_W = (400.0, 600.0)  # nur so nah an 500 W ist der Befehl belegt: Mehr oder weniger braucht das Haus auch von sich aus
WECHSEL_MESSUNGEN = 3  # so viele Messungen lang darf der Akku nach dem ersten Schreiben noch wie vorher laufen
WIDERLEGT_S = 60  # in kürzeren Schritten ist ein Akku, der folgt, vielleicht noch unterwegs

FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, UEBERSPRUNGEN, ABGEBROCHEN = (
    "folgt", "folgt_nicht", "nicht_pruefbar", "uebersprungen", "abgebrochen")
# Stehen 1038 und 1040 nach einem Lauf wieder offen? (``grenzen_urteil``)
STEHEN, KLEIN, NICHT_EXTERN, NICHT_LESBAR = "stehen", "klein", "nicht_extern", "nicht_lesbar"
LADEN_SPERREN, ENTLADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADEN, ZURUECK = (
    "laden_sperren", "entladen_sperren", "grenzen", "netzladen", "entladen", "zurueck")
SCHRITTE = (LADEN_SPERREN, ENTLADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADEN, ZURUECK)
BEFEHLE = SCHRITTE[:-1]  # „Zurück“ prüft keinen neuen Befehl: „folgt nicht“ heißt dort, dass der letzte noch gilt
GEGENPROBE = {LADEN_SPERREN: ENTLADEN_SPERREN, ENTLADEN_SPERREN: GRENZEN}  # Sperre → Schritt, der ihre Richtung freigibt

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
    "nicht_kostal": ("im Dialog „Wechselrichter“ ist kein Kostal mit Adresse eingetragen: dort Hersteller und Adresse "
                     "eintragen",
                     "no Kostal with an address is set in the “Inverter” dialog: enter the manufacturer and address there"),
    "nicht_erlaubt": ("der Gerätetest ist nicht erlaubt: im Dialog „Kostal-Gerätetest“ beide Häkchen setzen und die "
                      "Wartezeit eintragen",
                      "the device test is not allowed: in the “Kostal device test” dialog, tick both boxes and enter the "
                      "timeout"),
    "laeuft_schon": ("der Gerätetest läuft schon: warten, bis er fertig ist, oder ihn abbrechen",
                     "the device test is already running: wait until it has finished, or abort it"),
    "wird_gesteuert": ("2.0 steuert den Akku gerade: den Akku-Modus auf „Automatik“ stellen und eine Minute warten",
                       "2.0 is controlling the battery right now: set the battery mode to “Automatic” and wait a minute"),
    "probe_alt": ("die Kostal-Lese-Probe fehlt, ist nicht bestanden oder älter als 10 Minuten: erst die Lese-Probe starten",
                  "the Kostal read probe is missing, has not passed or is older than 10 minutes: run the read probe first"),
    "keine_verbindung": ("keine Verbindung zum Wechselrichter: Adresse, Netzwerk und Modbus im Web-Portal prüfen, dann neu "
                         "starten",
                         "no connection to the inverter: check the address, the network and Modbus in the web portal, then "
                         "start again"),
    "nicht_lesbar": ("ein Register für den Test ist nicht lesbar (1034, 1038, 1040, 1042, 1080, 514, 582, 210): noch einmal "
                     "starten, und wenn es dabei bleibt, bitte melden",
                     "a register for the test cannot be read (1034, 1038, 1040, 1042, 1080, 514, 582, 210): start again, "
                     "and if it stays that way, please report"),
    "nicht_modbus": ("die Batteriesteuerung steht nicht auf „Extern über Protokoll (Modbus TCP)“ (1080 ≠ 2): im Web-Portal "
                     "umstellen (Installateur-Zugang), dann neu starten",
                     "battery control is not set to “External via protocol (Modbus TCP)” (1080 ≠ 2): change it in the web "
                     "portal (installer access), then start again"),
    "wortfolge": ("die Wortfolge ist nicht bestätigt (210 passt nicht zu 514): die Lese-Probe noch einmal starten",
                  "the word order is not confirmed (210 does not match 514): run the read probe again"),
    "ladestand": ("der Ladestand liegt nicht zwischen 30 und 80 %: starten, sobald er in diesem Bereich liegt",
                  "the state of charge is not between 30 and 80 %: start once it is in this range"),
    "unter_minimum": ("der Ladestand liegt nicht mindestens 5 Punkte über dem Mindest-Ladestand (1042): den Akku erst "
                      "weiter laden, oder den Mindest-Ladestand im Web-Portal für den Test tiefer stellen und danach wieder "
                      "zurück",
                      "the state of charge is not at least 5 points above the minimum state of charge (1042): charge the "
                      "battery further first, or lower the minimum state of charge in the web portal for the test and set it "
                      "back afterwards"),
    "minimum_zu_hoch": ("der Mindest-Ladestand (1042) ist für den Test zu hoch: im Web-Portal tiefer stellen, neu starten "
                        "und nach dem Test wieder zurückstellen",
                        "the minimum state of charge (1042) is too high for the test: lower it in the web portal, start "
                        "again and set it back after the test"),
    "grenzen_klein": ("die höchste Lade- oder Entladeleistung (1038, 1040) liegt bei 500 W oder darunter: prüfen, ob ein "
                      "anderes Programm sie gerade begrenzt, sonst „Kostal-Grenzen zurückstellen“ drücken und später neu "
                      "starten",
                      "the maximum charging or discharging power (1038, 1040) is at or below 500 W: check whether another "
                      "program is limiting it right now, otherwise press “Reset Kostal limits” and start again later"),
    "grenzen_stehen": ("die Grenzen (1038, 1040) sind offen: Es gibt nichts zurückzustellen",
                       "the limits (1038, 1040) are open: there is nothing to reset"),
    "offen_unbekannt": ("2.0 kennt die Grenzen von vorher nicht, weil hier noch kein Gerätetest zu Ende lief: den Kostal auf "
                        "intern stellen und bitte melden",
                        "2.0 does not know the earlier limits because no device test has finished here yet: switch the "
                        "Kostal to internal control and please report"),
    "grenzen_gross": ("1038 oder 1040 liegt über 20 kW oder ist keine Zahl: bitte melden",
                      "1038 or 1040 is above 20 kW or not a number: please report"),
    "aktiv": ("eine Funktion der Akku-Steuerung steht auf „Aktiv“: auf „Nur beobachten“ oder „Aus“ stellen und neu starten",
              "a battery-control function is set to “Active”: set it to “Observe only” or “Off” and start again"),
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
    # Gespeicherte Ergebnisse (``ergebnisse``)
    "andere_richtung": ("der Akku lief im Schritt in die andere Richtung als davor: den Test bei gleichmäßiger Sonne und "
                        "Last wiederholen",
                        "during the step the battery ran in the opposite direction than before: repeat the test with steady "
                        "sun and load"),
    "nicht_gegengeprueft": ("die Gegenprobe im Schritt danach fehlt, vielleicht fiel nur die Last oder die Sonne weg: den "
                            "Test wiederholen und ganz durchlaufen lassen",
                            "the cross-check in the next step is missing, maybe just the load or the sun was gone: repeat "
                            "the test and let it run to the end"),
    "wechsel_zu_spaet": ("die Akku-Leistung änderte sich nicht gleich nach dem Schreiben, vielleicht war es nur die Last "
                         "oder die Sonne: den Test bei gleichmäßiger Leistung wiederholen",
                         "battery power did not change right after the write, maybe it was just the load or the sun: repeat "
                         "the test with steady power"),
    "neben_befehl": ("die Akku-Leistung lag nicht durchgehend bei 500 W, das kann auch der Verbrauch im Haus oder die Sonne "
                     "gewesen sein: den Test bei gleichmäßiger Leistung wiederholen",
                     "battery power did not stay at 500 W throughout, which may also have been the consumption in the house "
                     "or the sun: repeat the test with steady power"),
    "anderer_befehl": ("einem anderen Befehl folgte der Wechselrichter in diesem Lauf nicht, darum zählt das hier nicht: "
                       "Teil 2 misst es genauer",
                       "the inverter did not follow another command in this run, so this does not count: part 2 measures it "
                       "more precisely"),
    "kurzer_schritt": ("in weniger als 60 s je Schritt ist das nicht sicher zu erkennen: „Dauer je Schritt“ im Dialog auf "
                       "mindestens 60 s stellen und den Test wiederholen",
                       "less than 60 s per step is too short to tell for sure: set “Duration per step” in the dialog to at "
                       "least 60 s and repeat the test"),
    "laedt": ("der Akku lud im Schritt, das war die Sonne und nicht die Sperre: den Test abends ohne Sonne wiederholen",
              "the battery was charging during the step, which was the sun and not the block: repeat the test in the "
              "evening without sun"),
    "entlaedt": ("der Akku entlud im Schritt, das war fehlende Sonne und nicht die Sperre: den Test bei gleichmäßiger Sonne "
                 "wiederholen",
                 "the battery was discharging during the step, which was missing sun and not the block: repeat the test in "
                 "steady sun"),
    TE.FAELLT_ZURUECK: ("regelt danach wieder selbst", "regulates itself again afterwards"),
    TE.FAELLT_NICHT_ZURUECK: ("fällt nicht zurück", "does not fall back"),
    TE.NICHT_GEMESSEN: ("Rückfall nicht gemessen", "fallback not measured"),
    # Gründe: Abbruch
    "knopf": ("der Knopf „Kostal-Gerätetest abbrechen“ wurde gedrückt: für ein vollständiges Ergebnis neu starten",
              "the “Abort Kostal device test” button was pressed: start again for a complete result"),
    "zuruecksetzen": ("„Alles zurücksetzen“ wurde gedrückt: danach bei Bedarf neu starten",
                      "“Reset everything” was pressed: start again afterwards if needed"),
    "neuladen": ("2.0 wurde neu geladen oder beendet: den Test neu starten und währenddessen nichts an 2.0 ändern",
                 "2.0 was reloaded or stopped: start the test again and do not change anything in 2.0 meanwhile"),
    "ladestand_abbruch": ("der Ladestand lag außerhalb 25–85 %: neu starten, wenn er wieder zwischen 30 und 80 % liegt",
                          "the state of charge left 25–85 %: start again when it is back between 30 and 80 %"),
    "lesefehler": ("zweimal hintereinander kein Messwert: Netzwerk zum Wechselrichter prüfen und neu starten",
                   "no reading twice in a row: check the network to the inverter and start again"),
    "schreiben_abgelehnt": ("der Wechselrichter hat das Schreiben abgelehnt: die Batteriesteuerung im Web-Portal prüfen und "
                            "das Protokoll bitte melden",
                            "the inverter refused the write: check battery control in the web portal and please report the "
                            "log"),
    "zurueckgelesen": ("der zurückgelesene Wert passt nicht zum geschriebenen, vielleicht schreibt noch ein anderes "
                       "Programm: es abschalten und neu starten",
                       "the value read back does not match the one written, maybe another program is writing too: switch it "
                       "off and start again"),
    "zurueck_abweichend": ("zeigt beim Zurücklesen", "reads back"),
    "zurueck_gelesen": ("zurückgelesen", "read back"),
    "fehler": ("es gab einen unerwarteten Fehler: das Protokoll von Home Assistant ansehen und bitte melden",
               "there was an unexpected error: check the Home Assistant log and please report"),
}


def text(code: str, sp: str | bool = True) -> str:
    return sprachen.satz(TEXTE[code], __name__, sp) if code in TEXTE else code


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


def grenze_klein(gelesen: float, offen: float) -> bool:
    """Ist diese Grenze (1038 oder 1040) noch zu? So klein lässt sie ein Schritt stehen, oder sie liegt unter der Hälfte von
    vorher. Etwas weniger ist in Ordnung: Am G1 hängt sie an der Akkuspannung."""
    return gelesen <= min(GRENZE_MIN_W + TOL_W, offen - TOL_W) or gelesen < offen / 2


def grenzen_urteil(offen: tuple[float, float], gelesen: Mapping[str, Any]) -> str:
    """Stehen 1038 und 1040 wieder offen? ``gelesen``: ``GRENZEN_LESEN`` aus einer Verbindung. Auf „Intern“ sagt der Kostal
    dazu nichts: Dort sahen sie auch dann normal aus, als sie auf „Extern“ bei 0 standen."""
    if gelesen.get("steuerung") not in (None, STEUERUNG_MODBUS):
        return NICHT_EXTERN
    werte = [gelesen.get(k) for k in ("lade_max_w", "entlade_max_w")]
    if (any(gelesen.get(k) is None for k in GRENZEN_LESEN) or not all(math.isfinite(w) for w in werte)
            or not wortfolge_geprueft(dict(gelesen))):
        return NICHT_LESBAR
    return KLEIN if any(grenze_klein(w, o) for w, o in zip(werte, offen)) else STEHEN


GRENZEN_LESEN = ("soc", "soc_genau", "steuerung", "lade_max_w", "entlade_max_w")


def grenzen_vorbedingungen(offen: tuple[float, float] | None, frisch: Mapping[str, Any] | None,
                           fehler: str | None) -> list[str]:
    """Warum „Kostal-Grenzen zurückstellen“ gerade nichts schreibt (leer = darf). ``frisch``: eben gelesen
    (``GRENZEN_LESEN``). Der Ladestand ist hier egal: Offene Grenzen gelten auch ohne Befehl."""
    if frisch is None or fehler is not None:
        return ["keine_verbindung"]
    if frisch.get("steuerung") is not None and frisch["steuerung"] != STEUERUNG_MODBUS:
        return ["nicht_modbus"]
    if any(frisch.get(k) is None for k in GRENZEN_LESEN):
        return ["nicht_lesbar"]
    if not wortfolge_geprueft(dict(frisch)):
        return ["wortfolge"]
    bekannt = offen is not None and all(GRENZE_MIN_W < x <= GRENZE_MAX_W for x in offen)
    # ohne die Werte von vorher zählt nur, ob sie über den 500 W stehen, die ein Schritt höchstens stehen lässt
    if (urteil_ := grenzen_urteil(offen if bekannt else (2 * GRENZE_MIN_W,) * 2, frisch)) == KLEIN:
        if not bekannt:
            return ["offen_unbekannt"]
        return []
    return ["grenzen_stehen" if urteil_ == STEHEN else "nicht_lesbar"]


def minimum_zu_hoch(min_soc: float | None, abstand: float) -> bool:
    """Gibt es über dem Mindest-Ladestand (1042) keinen Ladestand mehr, bei dem der Test starten darf?"""
    return min_soc is not None and min_soc + abstand > SOC_START[1]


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
    if minimum_zu_hoch(min_soc, START_ABSTAND):
        gruende.append("minimum_zu_hoch")
    elif soc is not None and not SOC_START[0] <= soc <= SOC_START[1]:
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
        if v <= GRENZE_MIN_W:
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


def urteil_zurueck(vorher_w: float | None, letzter_sollwert: float | None, messungen: list[float],
                   letzte_grenze: float | None = None) -> tuple[str, str | None, float | None]:
    """„Zurück auf automatisch“: nach der Wartezeit wieder wie vorher, nicht mehr beim letzten Sollwert? Lief kein Sollwert,
    zählt ``letzte_grenze`` (W, sie gilt in beide Richtungen). „Hält noch“ gilt wie in Teil 2 nur, wenn jede Messung am
    Befehl liegt: In die Nähe kommt der Verbrauch im Haus auch von selbst."""
    m = _mitte(messungen)
    if m is None or vorher_w is None:
        return NICHT_PRUEFBAR, "keine_messung", m
    grenze = letzter_sollwert is None and letzte_grenze is not None
    if (letzter := letzte_grenze if grenze else letzter_sollwert) is not None:
        def daneben(w: float) -> float:
            return abs((abs(w) if grenze else w) - letzter)
        if daneben(vorher_w) <= NAH_W or (grenze and abs(vorher_w) < letzter):  # darunter bremst eine Grenze ohnehin nicht
            return NICHT_PRUEFBAR, "gleich", m
        if all(daneben(w) < TOL_W for w in messungen if w is not None):
            return FOLGT_NICHT, "haelt_noch", m
        if daneben(m) <= 3 * TOL_W:
            return NICHT_PRUEFBAR, "unklar", m
    if abs(m - vorher_w) <= NAH_W:
        return FOLGT, None, m
    losgelassen = letzter is not None and not (grenze and abs(m) < letzter)
    return NICHT_PRUEFBAR, "losgelassen" if losgelassen else "unklar", m


def zweite_haelfte(messungen: list[tuple[float, float | None]], dauer_s: float) -> list[float]:
    """(Sekunden seit Schrittbeginn, 582) → Werte ab der Hälfte des Schritts (der Wechselrichter braucht Zeit)."""
    return [w for t, w in messungen if t >= dauer_s / 2 and w is not None]


def offen_von(vorher: dict[str, Any]) -> tuple[float, float] | None:
    """Die Grenzen von vorher (1038, 1040), so wie der Speicher sie nimmt; fehlt eine, keine."""
    laden_w, entladen_w = vorher.get("lade_max_w"), vorher.get("entlade_max_w")
    return (float(laden_w), float(entladen_w)) if laden_w is not None and entladen_w is not None else None


def am_befehl(e: Mapping[str, Any]) -> str | None:
    """Lag der Akku fest bei 500 W? → None, sonst der Grund. Am Anfang darf er noch unterwegs sein, danach zählt jede
    Messung: Den Median trifft auch ein Verbrauch im Haus, der nur zwischendurch bei 500 W liegt."""
    m = e.get("mittel_w")
    fest = [w for w in (e.get("verlauf_w") or [])[WECHSEL_MESSUNGEN:] if w is not None]
    if m is None or not fest:
        return "kurzer_schritt"
    return None if all(BELEGT_W[0] <= math.copysign(1.0, m) * w <= BELEGT_W[1] for w in (m, *fest)) else "neben_befehl"


def widerlegt(vorher: Mapping[str, Any]) -> bool:
    """War ein Schritt lang genug, dass ein „folgt nicht“ zählt?"""
    return (vorher.get("schritt_s") or SCHRITT_S) >= WIDERLEGT_S


def wechsel_passt(name: str, sperre: Mapping[str, Any], danach: Mapping[str, Any]) -> bool:
    """Stand der Akku gleich nach dem Schreiben der Sperre, und lief er gleich nach dem Freigeben wieder? Sonst war es
    vielleicht nur die Last oder die Sonne. Ohne Verlauf im Protokoll zählt das nicht. (Auch für ``sma_geraetetest``.)"""
    vz = 1.0 if name == ENTLADEN_SPERREN else -1.0

    def anfang(e: Mapping[str, Any]) -> list[float]:
        return [vz * w for w in e["verlauf_w"][:WECHSEL_MESSUNGEN] if w is not None]
    return ((not sperre.get("verlauf_w") or any(w <= TOL_W for w in anfang(sperre)))
            and (not danach.get("verlauf_w") or any(w >= 2 * TOL_W for w in anfang(danach))))


def sollwert_zweifel(e: Mapping[str, Any], gemessen: Mapping[str, Mapping[str, Any]]) -> str | None:
    """Kam die Leistung in „Netzladen“ oder „Entladen“ vom Befehl? → None, sonst der Grund. Eine der ersten Messungen muss
    schon am Befehl liegen. Und zeigte der Wechselrichter irgendwo im Lauf einem anderen Befehl „folgt nicht“ (``gemessen``:
    auch die Schritte danach, auch kurze), traf wohl nur Verbrauch oder Sonne die 500 W. (Auch für ``sma_geraetetest``.)"""
    vz = -1.0 if e["schritt"] == NETZLADEN else 1.0
    anfang = (e.get("verlauf_w") or [])[:WECHSEL_MESSUNGEN]
    if not any(BELEGT_W[0] <= vz * w <= BELEGT_W[1] for w in anfang if w is not None):
        return "wechsel_zu_spaet"
    return "anderer_befehl" if any(n in BEFEHLE and x["ergebnis"] == FOLGT_NICHT for n, x in gemessen.items()) else None


def _wie_vorher(e: Mapping[str, Any], gemessen: Mapping[str, Mapping[str, Any]], davor: Mapping[str, Any] | None,
                ohne_w: float | None) -> bool:
    """Lag der Akku schon vor diesem Sollwert nahe an ihm, ohne Befehl oder im letzten Schritt (``davor``), der etwas maß?

    Bei Sonne lädt er in „Grenzen“ immer schon mit 500 W, auch am ehrlichen Gerät. Das zählt nicht als Zufall, wenn er genau
    an der Grenze lag und danach „Entladen“ belegt ist: Es ist dasselbe Register."""
    name, entladen = e["schritt"], gemessen.get(ENTLADEN)
    soll = -LEISTUNG_W if name == NETZLADEN else LEISTUNG_W
    if ohne_w is not None and abs(ohne_w - soll) <= NAH_W:
        return True
    if davor is None or abs(davor["mittel_w"] - soll) > NAH_W:
        return False
    return not (name == NETZLADEN and davor["schritt"] == GRENZEN and abs(davor["mittel_w"] - soll) <= GENAU_W
                and entladen is not None and entladen.get("ergebnis") == FOLGT
                and _zweifel(entladen, gemessen, e, ohne_w) is None)


def _zweifel(e: Mapping[str, Any], gemessen: Mapping[str, Mapping[str, Any]], davor: Mapping[str, Any] | None,
             ohne_w: float | None) -> str | None:
    """Darf ein „folgt“ in den Speicher? → None, oder der Grund, warum ein Zufall es genauso gut erklärt. ``gemessen``: alle
    Einträge mit einer Messung; ``davor``: der letzte davon vor ``e``; ``ohne_w``: siehe ``ohne_befehl``."""
    name, w = e["schritt"], e.get("mittel_w")
    if name == GRENZEN:
        return am_befehl(e)
    if name in (NETZLADEN, ENTLADEN):
        return (am_befehl(e) or ("wie_vorher" if _wie_vorher(e, gemessen, davor, ohne_w) else None)
                or sollwert_zweifel(e, gemessen))
    if name in GEGENPROBE:
        if name == ENTLADEN_SPERREN and w is not None and w < -TOL_W:
            return "laedt"
        if name == LADEN_SPERREN and w is not None and w > TOL_W:
            return "entlaedt"
        if (danach := gemessen.get(GEGENPROBE[name])) is None:
            return "nicht_gegengeprueft"
        return None if wechsel_passt(name, e, danach) else "wechsel_zu_spaet"
    return None


def ergebnisse(protokoll: list[dict[str, Any]], vorher: dict[str, Any]) -> TE.Lauf:
    """Protokoll eines Laufs → was davon in den Speicher geht. „Grenzen“ zählt für die Richtung, in die der Akku ohne
    Befehl lief (``ohne_befehl``). Der Rückfall gehört zum letzten Sollwert, der lief, und ist nur gemessen (auch „fällt
    nicht zurück“), wenn der Wechselrichter diesem Sollwert auch gefolgt war – sonst gab es nichts, woraus er zurückfallen
    konnte."""
    aus: list[TE.Ergebnis] = []
    rueckfaelle: list[TE.Rueckfall] = []
    mitten: dict[str, float] = {}
    gemessen = {e.get("schritt"): e for e in protokoll if e.get("mittel_w") is not None}
    davor: dict[str, Any] | None = None  # der letzte Eintrag mit einer Messung
    da: set[str | None] = set()
    sollwert: tuple[str, str] | None = None  # letzter Sollwert-Schritt, der lief, und sein Urteil
    abgebrochen = False
    for e in protokoll:
        name, urteil_, grund, w = e.get("schritt"), e.get("ergebnis"), e.get("grund"), e.get("mittel_w")
        if abbruch := urteil_ == ABGEBROCHEN:
            abgebrochen = True
            if name in da:
                continue
            urteil_ = TE.abbruch_urteil(str(grund), e.get("ausnahme"))
        elif urteil_ == FOLGT and (zweifel := _zweifel(
                e, gemessen, davor, ohne_befehl(e.get("vorher_w", vorher.get("akku_w_vorlauf")), mitten))) is not None:
            urteil_, grund = NICHT_PRUEFBAR, zweifel
        elif urteil_ == FOLGT_NICHT and name != ZURUECK and not widerlegt(vorher):
            urteil_, grund = NICHT_PRUEFBAR, "kurzer_schritt"
        da.add(name)
        if name in GEGENPROBE:
            aus.append(TE.Ergebnis(name, urteil_, grund, gemessen_w=w))
        elif name == GRENZEN:
            ohne_w = ohne_befehl(e.get("vorher_w", vorher.get("akku_w_vorlauf")), mitten)
            aus += TE.richtung(TE.LADEGRENZE, TE.ENTLADEGRENZE, urteil_, grund, w, ohne_w)
        elif name in (NETZLADEN, ENTLADEN):
            aus.append(TE.Ergebnis(name, urteil_, grund, int(LEISTUNG_W), w))
            if urteil_ != UEBERSPRUNGEN and grund != "ladestand_nahe_minimum":
                sollwert = name, urteil_
        elif name == ZURUECK and sollwert is not None:
            rueckfall = TE.NICHT_GEMESSEN
            if not abbruch and sollwert[1] == FOLGT:
                rueckfall = (TE.FAELLT_NICHT_ZURUECK if grund == "haelt_noch" else
                             TE.FAELLT_ZURUECK if urteil_ == FOLGT else rueckfall)
            rueckfaelle.append(TE.Rueckfall(sollwert[0], rueckfall))
        if w is not None:
            mitten[name], davor = w, e
    fertig = ZURUECK in da and not abgebrochen
    return TE.Lauf(1, tuple(aus), tuple(rueckfaelle), offen=offen_von(vorher) if fertig else None)
