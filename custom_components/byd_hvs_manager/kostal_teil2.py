"""Kostal Plenticore: **Teil 2 des geführten Gerätetests** – Plan, Bedingungen je Schritt, Urteile und Texte, ohne Home
Assistant (die Unit-Tests prüfen es ohne HA). Den Ablauf in Home Assistant macht ``geraetetest_teil2``.

Teil 1 zeigt, welchen Befehlen der Wechselrichter folgt. Teil 2 klärt, was beim Wechsel zwischen ihnen geschieht, abends
ohne Sonne und mit mindestens ``LAST_MIN_W`` Verbrauch. „Offen“ = 1038/1040 mit den Werten von vorher:

1. ``netzladen``: 1034 = −500
2. ``sperre_nach_laden``: ohne Pause nur noch 1040 = 0, nie 1034 → **A1**: Was wird aus dem alten Sollwert?
3. ``halt``: 1034 = 0 → **A2**: Steht der Akku, oder regelt der Wechselrichter selbst?
4. ``loslassen``: nichts schreiben → **A3**: Wann regelt er wieder selbst?
5. ``grenze_nach_halt``: 1040 = 500 → **A4**: Wirkt die Grenze, oder wacht der alte Sollwert 0 wieder auf?
6. ``netzladen_1500``, 7. ``netzladen_3000``: nur mit eigenem Häkchen
8. ``entladen``: 1034 = +500, danach 9. ``rueckgabe``: nichts schreiben, bis er wieder selbst regelt; läuft der Akku am
   Ende gerade erst wieder an, bis zu ``LAENGER_S`` länger (ebenso bei 4)
10. ``entladen_sperren``: 1040 = 0, danach 11. ``freigeben``: einmal offen – die Gegenprobe für 10

Geurteilt wird wie in Teil 1 aus 582 (minus = laden, plus = entladen). Ein Schritt läuft nur, wenn der davor den Akku
gemessen dorthin brachte, wo dieser Schritt etwas zeigen kann; sonst schreibt er nichts. „Regelt selbst“ heißt: drei
Messungen hintereinander ab ``REGELT_W``, also deutlich über jedem 500-W-Befehl.

**Belegt ist nur, was kein Zufall erklärt** (Sonne, Last, voller Akku, ein anderes Programm); sonst „nicht prüfbar“:

- Eine Wirkung muss zum eigenen Schreiben passen: Eine Sperre und „Entladen“ greifen binnen ``WECHSEL_MESSUNGEN`` Messungen,
  ein Rückfall kommt nicht vor der halben Wartezeit. Gewertet wird erst ab ``WERTUNG_MIN`` Messungen.
- 500 W trifft auch die Sonne oder der Verbrauch im Haus einmal: Für „folgt“ muss **jede** gewertete Messung auf
  ``GRENZE_W`` genau passen. Folgt er 1500 W nicht, zählen auch die 500 W davor nicht.
- „Der alte Sollwert ist sofort weg“ (A1) gilt nur, wenn der Akku danach noch einmal wie befohlen lud: Sonst war er
  vielleicht nur voll.
- Nach dem Freigeben muss er wieder von selbst regeln. Bleibt er bei rund 500 W, oder zeigt 1034 den alten Sollwert wieder,
  nachdem er dort schon weg war, ist der alte Sollwert aufgewacht (A4), und die Sperre davor belegt nichts. Stand er bei
  0 W nicht still (A2), sagt erst diese Gegenprobe etwas über A4.
- Zeigt 1034 einen Wert, der nicht von 2.0 ist (``fremder_sollwert``), bricht der Lauf ab und belegt nichts.

Was spätere Schritte an früheren Urteilen ändern, sagt ``_nachtraege``; das gilt für die Anzeige und für den Speicher.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import math
from typing import Any, List, Optional, Tuple

from . import kostal_geraetetest as KG
from . import testergebnisse as TE
from . import sprachen
from .kostal_geraetetest import FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, TOL_W, UEBERSPRUNGEN

Messungen = List[Tuple[float, Optional[float]]]  # (Sekunden seit Beginn der Phase, Akku-Leistung in W)

(NETZLADEN, SPERRE_NACH_LADEN, HALT, LOSLASSEN, GRENZE_NACH_HALT, NETZLADEN_1500, NETZLADEN_3000, ENTLADEN, RUECKGABE,
 ENTLADEN_SPERREN, FREIGEBEN) = SCHRITTE = (
    "netzladen", "sperre_nach_laden", "halt", "loslassen", "grenze_nach_halt", "netzladen_1500", "netzladen_3000",
    "entladen", "rueckgabe", "entladen_sperren", "freigeben")

LAST_MIN_W = 800.0  # so viel muss der Akku im Vorlauf entladen
REGELT_W = 650.0  # ab hier ist die Leistung kein 500-W-Befehl mehr
ENTLAEDT_W = REGELT_W  # Gegenprobe nach dem Freigeben: erst ab hier hält ihn auch kein alter Sollwert mehr
LAEDT_W = 100.0  # ab hier lädt bzw. entlädt der Akku erkennbar
HOCH_W = (1500, 3000)
LADEN_MAX_W = 3000.0
assert max(HOCH_W) <= LADEN_MAX_W
ZU_VIEL_W = 500.0  # Sicherung: so viel mehr als befohlen (oder als ohne Befehl) ist zu viel
WIE_BEFOHLEN_W = 150.0  # so nah am letzten Sollwert gilt er beim Sperren vielleicht noch
GRENZE_W = 50.0  # so genau hält der Akku einen Befehl oder eine Grenze von 500 W
GLEICH_W = 5.0  # so nah am eigenen Sollwert ist 1034 der eigene
START_ABSTAND = 10  # Punkte über dem Mindest-Ladestand (1042) beim Start
WARTEZEIT_MIN_S = 60  # darunter sind „sofort weg“ und „nach der Wartezeit weg“ nicht zu unterscheiden
SCHRITT_MIN_S = 60  # darunter liegen keine drei Messungen in der zweiten Hälfte
SOFORT_S = 45  # A1: bis hier heißt „sofort weg“, höchstens aber bis zu einem Drittel der Wartezeit
ENDE_S = 50  # die letzten Sekunden eines Schritts, der eine Wartezeit abwartet
LAENGER_S = 120  # so viel länger wartet ein solcher Schritt, wenn der Akku an seinem Ende gerade erst wieder anläuft
WERTUNG_MIN = 3  # so viele Messungen braucht ein Urteil
WECHSEL_MESSUNGEN = KG.WECHSEL_MESSUNGEN
GEMESSEN = "gemessen"  # ``ergebnis``, wenn der Schritt etwas gemessen hat, das kein „folgt“ ist (Befund, Rückfall)
WACHT_AUF, FREMD, NICHTS_WIRKT = "sollwert_wacht_auf", "fremder_sollwert", "nichts_wirkt"
SOFORT_WEG, NICHT_GEGENGEPRUEFT = "sofort_weg", "nicht_gegengeprueft"
MEHR_FOLGTE_NICHT, WACH_UNGEPRUEFT, GRENZE_WIRKT = "mehr_folgte_nicht", "wach_ungeprueft", "grenze_wirkt"

# Schritt → Befehl im Speicher und befohlene Leistung (Vorzeichen wie 1034); Schritt → Befund
BEFEHLE: dict[str, tuple[str, int]] = {
    NETZLADEN: (TE.NETZLADEN, -int(KG.LEISTUNG_W)), GRENZE_NACH_HALT: (TE.ENTLADEGRENZE, 0),
    NETZLADEN_1500: (TE.NETZLADEN, -HOCH_W[0]), NETZLADEN_3000: (TE.NETZLADEN, -HOCH_W[1]),
    ENTLADEN: (TE.ENTLADEN, int(KG.LEISTUNG_W)), ENTLADEN_SPERREN: (TE.ENTLADEN_SPERREN, 0)}
BEFUNDE = {SPERRE_NACH_LADEN: "A1", HALT: "A2", LOSLASSEN: "A3", GRENZE_NACH_HALT: "A4"}

TEXTE: dict[str, tuple[str, str]] = {
    # Schritte (die übrigen heißen wie in Teil 1)
    SPERRE_NACH_LADEN: ("Entladen sperren direkt nach dem Laden", "Block discharging right after charging"),
    HALT: ("Halten mit Sollwert 0 W", "Hold with a setpoint of 0 W"),
    LOSLASSEN: ("Nach dem Halten loslassen", "Let go after holding"),
    GRENZE_NACH_HALT: ("Entladegrenze 500 W nach dem Halten", "Discharge limit 500 W after holding"),
    NETZLADEN_1500: ("Netzladen 1500 W", "Grid charging 1500 W"),
    NETZLADEN_3000: ("Netzladen 3000 W", "Grid charging 3000 W"),
    RUECKGABE: ("Rückgabe nach dem Entladen", "Handing back after discharging"),
    FREIGEBEN: ("Grenzen wieder öffnen", "Open the limits again"),
    GEMESSEN: ("gemessen", "measured"),
    # Befunde A1–A4
    SOFORT_WEG: ("der alte Sollwert ist sofort weg", "the old setpoint is gone at once"),
    "nach_wartezeit_weg": ("der alte Sollwert läuft nach der Wartezeit von selbst ab",
                           "the old setpoint expires on its own after the timeout"),
    "lebt_weiter": ("der alte Sollwert gilt weiter", "the old setpoint stays in effect"),
    "steht": ("der Akku steht still", "the battery stands still"),
    "regelt": ("der Wechselrichter regelt selbst", "the inverter regulates itself"),
    "regelt_selbst": ("der Wechselrichter regelt danach wieder selbst", "the inverter then regulates itself again"),
    "haelt": ("der Akku steht bis zum Schluss still", "the battery stands still until the end"),
    GRENZE_WIRKT: ("die Grenze wirkt", "the limit works"),
    NICHTS_WIRKT: ("die Grenze wirkt nicht", "the limit has no effect"),
    # Gründe, ab hier immer „was war: was zu tun ist“. Vorbedingungen (was hier fehlt, steht in Teil 1):
    "unter_minimum_10": ("der Ladestand liegt nicht mindestens 10 Punkte über dem Mindest-Ladestand (1042): den Akku erst "
                         "weiter laden, oder den Mindest-Ladestand im Web-Portal für den Test tiefer stellen und danach "
                         "wieder zurück",
                         "the state of charge is not at least 10 points above the minimum state of charge (1042): charge "
                         "the battery further first, or lower the minimum state of charge in the web portal for the test "
                         "and set it back afterwards"),
    "netzladen_noetig": ("Teil 2 braucht das Häkchen „Netzladen ist bei mir erlaubt“: im Dialog „Kostal-Gerätetest“ "
                         "setzen, wenn es bei dir erlaubt ist",
                         "part 2 needs the checkbox “Grid charging is allowed for me”: tick it in the “Kostal device test” "
                         "dialog if it is allowed for you"),
    "ui_fehlt": ("die Version der Oberfläche (UI) fehlt: aus dem Web-Portal ablesen und im Dialog „Kostal-Gerätetest“ "
                 "eintragen",
                 "the user interface (UI) version is missing: read it in the web portal and enter it in the “Kostal device "
                 "test” dialog"),
    "wartezeit_zu_kurz": ("Teil 2 braucht mindestens 60 s Wartezeit: im Web-Portal und im Dialog „Kostal-Gerätetest“ "
                          "denselben Wert ab 60 s eintragen",
                          "part 2 needs a timeout of at least 60 s: enter the same value of 60 s or more in the web portal "
                          "and in the “Kostal device test” dialog"),
    "schritt_zu_kurz": ("Teil 2 braucht mindestens 60 s je Schritt: „Dauer je Schritt“ im Dialog „Kostal-Gerätetest“ "
                        "erhöhen",
                        "part 2 needs at least 60 s per step: raise “Duration per step” in the “Kostal device test” dialog"),
    # Übersprungen
    "hoch_nicht_erlaubt": ("Netzladen mit 1500 und 3000 W ist nicht erlaubt: im Dialog das Häkchen dafür setzen, wenn es "
                           "bei dir erlaubt ist",
                           "grid charging with 1500 and 3000 W is not allowed: tick the box for it in the dialog if it is "
                           "allowed for you"),
    "kein_rueckfall": ("der Akku blieb nach dem Loslassen bis zum Schluss stehen, mehr als 500 W wären dann nicht sicher: "
                       "die Wartezeit im Web-Portal prüfen und Teil 2 wiederholen",
                       "the battery stood still until the end after letting go, so more than 500 W would not be safe: check "
                       "the timeout in the web portal and repeat part 2"),
    "grenze_zu_klein": ("die höchste Ladeleistung des Wechselrichters (1038) ist kleiner: nichts zu tun, dieser Schritt "
                        "entfällt",
                        "the inverter's maximum charging power (1038) is lower: nothing to do, this step is left out"),
    "vorher_nicht_gefolgt": ("der Wechselrichter folgte dem Schritt davor nicht eindeutig: dort nachsehen und Teil 2 "
                             "wiederholen",
                             "the inverter did not clearly follow the step before: look there and repeat part 2"),
    "nichts_gesperrt": ("es war nichts gesperrt: nichts zu tun, dieser Schritt entfällt",
                        "nothing was blocked: nothing to do, this step is left out"),
    # Nicht prüfbar
    "lud_nicht": ("der Akku lud vorher nicht wie befohlen: beim Schritt „Netzladen 500 W“ nachsehen und Teil 2 wiederholen",
                  "the battery was not charging as commanded before: look at the step “Grid charging 500 W” and repeat part "
                  "2"),
    "unter_grenze": ("der Akku entlud vorher nicht lange genug von selbst mit mindestens 650 W: beim Schritt „Nach dem "
                     "Halten loslassen“ nachsehen und Teil 2 wiederholen",
                     "the battery had not been discharging on its own with at least 650 W for long enough: look at the "
                     "step “Let go after holding” and repeat part 2"),
    "blieb_stehen": ("der Akku blieb nach dem Loslassen bis zum Schluss stehen: die Wartezeit im Dialog mit der im Web-Portal "
                     "vergleichen und Teil 2 wiederholen",
                     "the battery stood still until the end after letting go: compare the timeout in the dialog with the one "
                     "in the web portal and repeat part 2"),
    "last_gefallen": ("der Akku entlud am Ende des Schritts davor mit weniger als 650 W: Teil 2 mit gleichmäßig mindestens 1 "
                      "kW Verbrauch wiederholen",
                      "the battery was discharging with less than 650 W at the end of the step before: repeat part 2 with a "
                      "steady consumption of at least 1 kW"),
    "entlud_nicht": ("der Akku entlud vorher nicht lange genug von selbst mit mindestens 650 W: beim Schritt „Rückgabe "
                     "nach dem Entladen“ nachsehen und Teil 2 wiederholen",
                     "the battery had not been discharging on its own with at least 650 W for long enough: look at the "
                     "step “Handing back after discharging” and repeat part 2"),
    "akku_begrenzt": ("der Akku lud, aber mit weniger als befohlen, vielleicht begrenzt er selbst: Teil 2 mit wärmerem Akku "
                      "oder bei 30 bis 60 % Ladestand wiederholen",
                      "the battery was charging, but with less than commanded, maybe it is limiting itself: repeat part 2 "
                      "with a warmer battery or at 30 to 60 % state of charge"),
    "neben_ladebefehl": ("der Akku lud, aber nicht gleichmäßig mit 500 W, das kann auch die Sonne oder ein fast voller Akku "
                         "gewesen sein: Teil 2 abends ohne Sonne und bei 30 bis 60 % Ladestand wiederholen",
                         "the battery was charging, but not steadily with 500 W, which may also have been the sun or an "
                         "almost full battery: repeat part 2 in the evening without sun and at 30 to 60 % state of "
                         "charge"),
    MEHR_FOLGTE_NICHT: ("der Wechselrichter folgte 1500 W nicht, dann war das Laden mit 500 W vielleicht nur die Sonne: "
                        "Teil 2 abends ohne Sonne wiederholen",
                        "the inverter did not follow 1500 W, so charging with 500 W may have been just the sun: repeat part "
                        "2 in the evening without sun"),
    "sperre_wirkt_nicht": ("der Akku entlud trotz Sperre: das Protokoll bitte melden",
                           "the battery was discharging despite the block: please report the log"),
    "regelte_schon": ("der Wechselrichter regelte schon beim Halten selbst: nichts zu tun, hier gibt es nichts zu messen",
                      "the inverter was already regulating itself while holding: nothing to do, there is nothing to measure "
                      "here"),
    NICHT_GEGENGEPRUEFT: ("die Gegenprobe danach fehlt, der Akku kann auch von sich aus aufgehört haben: Teil 2 ganz "
                          "durchlaufen lassen, dazu im Dialog 1500 und 3000 W erlauben, wenn es bei dir geht",
                          "the cross-check afterwards is missing, the battery may also have stopped on its own: let part 2 "
                          "run to the end, and allow 1500 and 3000 W in the dialog if possible for you"),
    WACH_UNGEPRUEFT: ("bei 0 W stand der Akku nicht still, dann zeigt erst die Sperre am Schluss, ob ein alter Sollwert "
                      "wieder aufwacht, und die gelang nicht: Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch ganz "
                      "durchlaufen lassen",
                      "the battery did not stand still at 0 W, so only the block at the end shows whether an old setpoint "
                      "comes back, and that did not succeed: let part 2 run to the end with a steady consumption of at "
                      "least 1 kW"),
    "stand_nicht": ("bei 0 W stand der Akku nicht still, darum ist nicht zu erkennen, wann er wieder selbst regelt: Teil 2 "
                    "mit gleichmäßig mindestens 1 kW Verbrauch wiederholen",
                    "the battery did not stand still at 0 W, so it cannot be seen when it regulates itself again: repeat "
                    "part 2 with a steady consumption of at least 1 kW"),
    "zwischendurch_weg": ("der Akku hörte weder sofort noch um die Wartezeit herum auf zu laden: die Wartezeit im Dialog "
                          "mit der im Web-Portal vergleichen und Teil 2 wiederholen",
                          "the battery stopped charging neither at once nor around the timeout: compare the timeout in the "
                          "dialog with the one in the web portal and repeat part 2"),
    "zu_frueh": ("der Wechselrichter regelte schon vor der halben Wartezeit wieder selbst, das kann auch an der Last oder "
                 "einem anderen Programm liegen: die Wartezeit im Dialog mit der im Web-Portal vergleichen und Teil 2 "
                 "wiederholen",
                 "the inverter was regulating itself again before half the timeout, which may also be due to the load or "
                 "another program: compare the timeout in the dialog with the one in the web portal and repeat part 2"),
    "zu_wenig_messungen": ("weniger als drei Messungen in der gewerteten Zeit: Netzwerk zum Wechselrichter prüfen und Teil "
                           "2 wiederholen",
                           "fewer than three readings in the time that counts: check the network to the inverter and repeat "
                           "part 2"),
    "neben_befehl": ("die Akku-Leistung lag nur in der Nähe von 500 W, das kann auch der Verbrauch im Haus gewesen sein: "
                     "Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch wiederholen",
                     "battery power was only near 500 W, which may also have been the consumption in the house: repeat part "
                     "2 with a steady consumption of at least 1 kW"),
    "gefallen": ("die Akku-Leistung blieb unter 450 W, die Grenze musste nicht bremsen: Teil 2 mit gleichmäßig mindestens 1 "
                 "kW Verbrauch wiederholen",
                 "battery power stayed below 450 W, the limit did not have to act: repeat part 2 with a steady consumption "
                 "of at least 1 kW"),
    "laedt": ("der Akku lud im Schritt, das war die Sonne und nicht der Befehl: Teil 2 abends ohne Sonne wiederholen",
              "the battery was charging during the step, which was the sun and not the command: repeat part 2 in the "
              "evening without sun"),
    "wechsel_zu_spaet": ("die Akku-Leistung änderte sich nicht gleich nach dem Schreiben, vielleicht war es nur die Last: "
                         "Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch wiederholen",
                         "battery power did not change right after the write, maybe it was just the load: repeat part 2 "
                         "with a steady consumption of at least 1 kW"),
    "entlud_danach_nicht": ("nach dem Freigeben entlud der Akku nicht wieder mit mindestens 650 W, vielleicht fehlte nur "
                            "die Last: Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch wiederholen",
                            "after the release the battery did not discharge with at least 650 W again, maybe there was "
                            "just no load: repeat part 2 with a steady consumption of at least 1 kW"),
    WACHT_AUF: ("der alte Sollwert gilt wieder, sobald eine Grenze geschrieben wird: das Protokoll bitte melden",
                "the old setpoint is in effect again as soon as a limit is written: please report the log"),
    "haelt_noch": ("der Wechselrichter hält den letzten Befehl länger als die Wartezeit: die Wartezeit im Dialog mit der im "
                   "Web-Portal vergleichen",
                   "the inverter holds the last command longer than the timeout: compare the timeout in the dialog with the "
                   "one in the web portal"),
    "unklar": ("die Akku-Leistung lässt keinen klaren Schluss zu: Teil 2 abends mit gleichmäßig mindestens 1 kW Verbrauch "
               "wiederholen",
               "battery power does not allow a clear conclusion: repeat part 2 in the evening with a steady consumption of "
               "at least 1 kW"),
    "laeuft_nicht_an": ("der letzte Befehl galt offenbar nicht mehr, aber der Akku entlud auch 2 Minuten später nicht lange "
                        "genug von selbst mit mindestens 650 W: lief der Verbraucher mit mindestens 1 kW die ganze Zeit, das "
                        "Protokoll bitte melden, sonst Teil 2 damit wiederholen",
                        "the last command was apparently no longer in effect, but even 2 minutes later the battery was not "
                        "discharging on its own with at least 650 W for long enough: if the appliance of at least 1 kW was "
                        "running the whole time, please report the log, otherwise repeat part 2 with it running"),
    # Abbruch
    "last_klein": ("der Akku entlud vor dem Test mit weniger als 800 W: abends ohne Sonne einen Verbraucher mit mindestens "
                   "1 kW einschalten, der durchläuft, z. B. einen Heizlüfter ohne Thermostat (Backofen und Kochfeld "
                   "schalten sich zwischendurch ab), und neu starten",
                   "the battery was discharging with less than 800 W before the test: in the evening without sun, switch on "
                   "an appliance of at least 1 kW that runs without a break, e.g. a fan heater without a thermostat (an "
                   "oven or a hob switches itself off in between), and start again"),
    FREMD: ("ein anderes Programm steuert den Wechselrichter (1034 zeigt einen Wert, der nicht von 2.0 ist): das andere "
            "Programm abschalten und neu starten",
            "another program is controlling the inverter (1034 shows a value that is not from 2.0): switch the other "
            "program off and start again"),
    "leistung_zu_hoch": ("die Akku-Leistung lag zweimal hintereinander mehr als 500 W über dem Erwarteten: das Protokoll "
                         "bitte melden",
                         "battery power was more than 500 W above what was expected twice in a row: please report the log"),
    "ladestand_abbruch": ("der Ladestand verließ den Bereich für Teil 2 (mindestens 25 % und 5 Punkte über dem "
                          "Mindest-Ladestand 1042, höchstens 85 %): neu starten, wenn er wieder zwischen 30 und 80 % liegt",
                          "the state of charge left the range for part 2 (at least 25 % and 5 points above the minimum "
                          "state of charge 1042, at most 85 %): start again when it is between 30 and 80 %"),
}


def text(code: str, sp: str | bool = True) -> str:
    return sprachen.satz(TEXTE[code], __name__, sp) if code in TEXTE else KG.text(code, sp)


# ---- Vor dem Lauf und währenddessen ----------------------------------------------------------------------------------


def vorbedingungen(gruende: list[str], *, netzladen: bool, ui: str | None, soc: float | None,
                   min_soc: float | None, wartezeit_s: float | None = None, schritt_s: float | None = None) -> list[str]:
    """Gründe von Teil 1 und dazu die von Teil 2 (leer = darf starten). Ohne ``wartezeit_s`` bzw. ``schritt_s`` prüft das
    niemand; eine nicht eingetragene Wartezeit lehnt schon Teil 1 ab."""
    aus = list(gruende)
    if not netzladen:
        aus.append("netzladen_noetig")
    if TE.rahmen_kostal(None, ui, None).ui is None:  # dieselbe Regel wie beim Speichern: ohne Ziffern keine Version
        aus.append("ui_fehlt")
    if wartezeit_s is not None and wartezeit_s < WARTEZEIT_MIN_S:
        aus.append("wartezeit_zu_kurz")
    if schritt_s is not None and schritt_s < SCHRITT_MIN_S:
        aus.append("schritt_zu_kurz")
    if KG.minimum_zu_hoch(min_soc, START_ABSTAND):  # dann hilft kein Laden, und Teil 1 nennt vielleicht noch das
        aus = [*(g for g in aus if g not in ("ladestand", "unter_minimum", "minimum_zu_hoch")), "minimum_zu_hoch"]
    elif soc is None or min_soc is None:
        if not gruende:  # sonst nennt Teil 1 den Grund schon (nicht lesbar, keine Verbindung)
            aus.append("unter_minimum_10")
    elif soc < min_soc + START_ABSTAND:
        aus.append("unter_minimum_10")
    return aus


def soc_grenzen(min_soc: float | None) -> tuple[float, float]:
    """Außerhalb davon bricht der Lauf ab."""
    unten, oben = KG.SOC_ABBRUCH
    return max(float(unten), float(min_soc) + KG.START_ABSTAND) if min_soc is not None else float(unten), float(oben)


def last_reicht(vorlauf_w: float | None) -> bool:
    return vorlauf_w is not None and vorlauf_w >= LAST_MIN_W


def zu_hoch(schritt: str, w: float | None, vorlauf_w: float | None) -> bool:
    """Eine Messung, die der Befehl nicht erklärt: in seiner Richtung um mehr als ``ZU_VIEL_W`` über dem Befehl und über der
    Leistung ohne Befehl (Vorlauf). So bricht ein Wechselrichter, der gar nicht folgt, den Lauf nicht ab."""
    befohlen = BEFEHLE.get(schritt, ("", 0))[1]
    if w is None or not befohlen:
        return False
    richtung = 1 if befohlen > 0 else -1
    return richtung * w > max(abs(befohlen), richtung * (vorlauf_w or 0.0)) + ZU_VIEL_W


def _drei(messungen: Messungen, passt: Callable[[float], bool]) -> int | None:
    """Stelle der ersten von drei Messungen hintereinander, die ``passt``; None = keine. Nicht Lesbares zählt nicht mit."""
    folge: list[int] = []
    for i, (_t, w) in enumerate(messungen):
        if w is None:
            continue
        folge = [*folge, i] if passt(w) else []
        if len(folge) == 3:
            return folge[0]
    return None


def regelt_seit(messungen: Messungen, ab_w: float = REGELT_W) -> float | None:
    """Zeit der ersten von drei Messungen hintereinander ab ``ab_w``; None = noch nicht."""
    i = _drei(messungen, lambda w: w >= ab_w)
    return None if i is None else messungen[i][0]


def regelt_am_ende(messungen: Messungen) -> bool:
    letzte = [w for _t, w in messungen if w is not None][-3:]
    return len(letzte) == 3 and min(letzte) >= REGELT_W


# ---- Plan und Urteile ------------------------------------------------------------------------------------------------


@dataclass
class Schritt:
    """Was ein Schritt tut. ``schreiben``: Register → Wert (W), leer = nichts; ``einmal``: nur in der ersten Runde;
    ``bis_regelt``: früher zu Ende, sobald ``regelt_seit`` etwas liefert. ``ergebnis``/``grund`` gesetzt: Er läuft nicht."""

    name: str
    schreiben: dict[int, float]
    dauer_s: float
    einmal: bool = False
    bis_regelt: bool = False
    ergebnis: str | None = None
    grund: str | None = None


def _wert(w: float | None) -> float | None:
    """1034 als Zahl; ab Werk steht dort keine."""
    return float(w) if w is not None and math.isfinite(w) else None


def _nah(w: float) -> bool:
    """So viel leistet der Akku, wenn er 500 W Entladen folgt."""
    return abs(w - KG.LEISTUNG_W) <= GRENZE_W


def _urteil_laden(p: float, gewertet: Sequence[float]) -> tuple[str, str | None]:
    """Laden mit ``p`` W (Betrag); ``gewertet`` = gemessen, minus = laden."""
    m = KG._mitte(gewertet)
    unten, oben = (0.5 * p, 1.6 * p) if p <= KG.LEISTUNG_W else (0.7 * p, 1.2 * p + TOL_W)
    if unten <= -m <= oben:
        if p <= KG.LEISTUNG_W and not all(_nah(-w) for w in gewertet):
            return NICHT_PRUEFBAR, "neben_ladebefehl"
        return FOLGT, None
    if -m > oben or -m < 0.2 * p:
        return FOLGT_NICHT, None
    return NICHT_PRUEFBAR, "akku_begrenzt"


def _wie_entladen(w: float) -> bool:
    """So viel leistet der Akku, wenn der Sollwert von „entladen“ wieder gilt. Eng, denn „aufgewacht“ nimmt Belegtes weg."""
    return abs(w - KG.LEISTUNG_W) <= KG.GENAU_W


def _nachtraege(eintraege: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Was spätere Schritte über frühere sagen: Schritt → neue Felder seines Eintrags. Fehlt die Gegenprobe (Abbruch), zählt
    sie als nicht bestanden."""
    aus: dict[str, dict[str, Any]] = {}
    laden, sperre, frei = (eintraege.get(n, {}) for n in (SPERRE_NACH_LADEN, ENTLADEN_SPERREN, FREIGEBEN))

    def folgte(name: str) -> bool:
        return eintraege.get(name, {}).get("ergebnis") == FOLGT

    if eintraege.get(NETZLADEN_1500, {}).get("ergebnis") == FOLGT_NICHT:
        if folgte(NETZLADEN):
            aus[NETZLADEN] = {"ergebnis": NICHT_PRUEFBAR, "grund": MEHR_FOLGTE_NICHT}
        if laden.get("code"):  # was nach dem Laden aus dem Sollwert wurde, hängt an ihm
            aus[SPERRE_NACH_LADEN] = {"ergebnis": NICHT_PRUEFBAR, "grund": MEHR_FOLGTE_NICHT, "code": None}
    elif laden.get("code") == SOFORT_WEG and not (folgte(NETZLADEN_1500) or folgte(NETZLADEN_3000)):
        aus[SPERRE_NACH_LADEN] = {"ergebnis": NICHT_PRUEFBAR, "grund": NICHT_GEGENGEPRUEFT, "code": None}
    if (eintraege.get(GRENZE_NACH_HALT, {}).get("code") == GRENZE_WIRKT
            and eintraege.get(HALT, {}).get("code") != "steht"  # sonst hätte ein alter Sollwert 0 ihn wieder angehalten
            and not all(map(folgte, (ENTLADEN, ENTLADEN_SPERREN, FREIGEBEN)))):
        aus[GRENZE_NACH_HALT] = {"ergebnis": NICHT_PRUEFBAR, "grund": WACH_UNGEPRUEFT, "code": None}
    if WACHT_AUF in (sperre.get("grund"), frei.get("grund")):
        if eintraege.get(GRENZE_NACH_HALT, {}).get("code") != WACHT_AUF:
            aus[GRENZE_NACH_HALT] = {"ergebnis": GEMESSEN, "grund": WACHT_AUF, "code": WACHT_AUF}
        if sperre.get("ergebnis") != FOLGT_NICHT:
            aus[ENTLADEN_SPERREN] = {"ergebnis": NICHT_PRUEFBAR, "grund": WACHT_AUF}
    elif sperre.get("ergebnis") == FOLGT and frei.get("ergebnis") != FOLGT:
        aus[ENTLADEN_SPERREN] = {"ergebnis": NICHT_PRUEFBAR, "grund": frei.get("grund") or NICHT_GEGENGEPRUEFT}
    return aus


def _sollwert_verlauf(sollwerte: Sequence[tuple[float, float | None]]) -> list[list[float | None]]:
    """[[Sekunde, 1034], …]: der erste Wert und jede Änderung (None = keine Zahl, so steht 1034 ab Werk)."""
    aus: list[list[float | None]] = []
    for t, wert in sollwerte:
        if not aus or aus[-1][1] != wert:
            aus.append([int(round(t)), wert])
    return aus


class Ablauf:
    """Ein Lauf von Teil 2: Was der nächste Schritt schreibt, hängt davon ab, was die Schritte davor ergaben."""

    def __init__(self, vorher: dict[str, Any], vorlauf_w: float, *, schritt_s: float, wartezeit_s: float,
                 hoch: bool) -> None:
        self.lade_w, self.entlade_w = float(vorher["lade_max_w"]), float(vorher["entlade_max_w"])
        self.vorlauf_w, self.schritt_s, self.wartezeit_s, self.hoch = vorlauf_w, schritt_s, wartezeit_s, hoch
        self.eintraege: dict[str, dict[str, Any]] = {}
        self._regelte: set[str] = set()  # Schritte, an deren Ende der Akku gemessen selbst regelte
        self._eigene: tuple[float, ...] = ()  # der letzte Sollwert von 2.0, geschrieben und wie 1034 ihn dabei zeigte
        self._seither: list[float | None] = []  # was 1034 zeigt, seit 2.0 es nicht mehr schreibt, auch über Schritte hinweg

    def _folgte(self, name: str) -> bool:
        return self.eintraege.get(name, {}).get("ergebnis") == FOLGT

    def _regelte_beim_halten(self) -> bool:
        return self.eintraege.get(HALT, {}).get("code") == "regelt"

    def _plan(self, name: str) -> Schritt:
        """Der Schritt, falls er läuft."""
        offen = {KG.LADE_MAX: self.lade_w, KG.ENTLADE_MAX: self.entlade_w}
        warten = float(self.wartezeit_s) + KG.NACHLAUF_S
        if name == HALT:
            return Schritt(name, {KG.SOLLWERT: 0.0, **offen}, self.schritt_s)
        if name in (NETZLADEN, NETZLADEN_1500, NETZLADEN_3000, ENTLADEN):
            return Schritt(name, {KG.SOLLWERT: float(BEFEHLE[name][1]), **offen}, self.schritt_s)
        if name == SPERRE_NACH_LADEN:
            return Schritt(name, {**offen, KG.ENTLADE_MAX: 0.0}, warten)
        if name == GRENZE_NACH_HALT:
            return Schritt(name, {**offen, KG.ENTLADE_MAX: KG.LEISTUNG_W}, self.schritt_s)
        if name == ENTLADEN_SPERREN:
            return Schritt(name, {**offen, KG.ENTLADE_MAX: 0.0}, self.schritt_s)
        if name == LOSLASSEN:
            return Schritt(name, {}, warten, bis_regelt=not self._regelte_beim_halten())
        if name == RUECKGABE:
            return Schritt(name, {}, warten, bis_regelt=self._folgte(ENTLADEN))
        if name == FREIGEBEN:
            return Schritt(name, offen, warten, einmal=True, bis_regelt=True)
        raise ValueError(name)

    def _hindernis(self, name: str) -> tuple[str, str] | None:
        """Warum der Schritt nicht läuft → (Ergebnis, Grund)."""
        if name == SPERRE_NACH_LADEN and not self._folgte(NETZLADEN):
            return NICHT_PRUEFBAR, "lud_nicht"
        if name == GRENZE_NACH_HALT and LOSLASSEN not in self._regelte:
            davor = self.eintraege.get(LOSLASSEN, {})  # was dort steht, sagt in zwei Fällen nicht, was zu tun ist
            return NICHT_PRUEFBAR, ("blieb_stehen" if davor.get("code") == "haelt" else
                                    "last_gefallen" if davor.get("grund") == "regelte_schon" else "unter_grenze")
        if name in (NETZLADEN_1500, NETZLADEN_3000):
            if not self.hoch:
                return UEBERSPRUNGEN, "hoch_nicht_erlaubt"
            if self.eintraege.get(LOSLASSEN, {}).get("code") == "haelt":  # risse die Verbindung, lüde er ohne Ende
                return UEBERSPRUNGEN, "kein_rueckfall"
            if self.lade_w < abs(BEFEHLE[name][1]):
                return UEBERSPRUNGEN, "grenze_zu_klein"
            if not self._folgte(NETZLADEN) or (name == NETZLADEN_3000 and not self._folgte(NETZLADEN_1500)):
                return UEBERSPRUNGEN, "vorher_nicht_gefolgt"
        if name == ENTLADEN_SPERREN and RUECKGABE not in self._regelte:
            davor = self.eintraege.get(RUECKGABE, {})  # dort steht dann nur, dass „entladen“ nicht folgte
            return NICHT_PRUEFBAR, "last_gefallen" if davor.get("grund") == "vorher_nicht_gefolgt" else "entlud_nicht"
        if name == FREIGEBEN and not self.eintraege.get(ENTLADEN_SPERREN, {}).get("geschrieben"):
            return UEBERSPRUNGEN, "nichts_gesperrt"
        return None

    def schritt(self, name: str) -> Schritt:
        """Der nächste Schritt nach dem Stand der bisherigen Einträge."""
        if (h := self._hindernis(name)) is not None:
            return Schritt(name, {}, 0.0, ergebnis=h[0], grund=h[1])
        return self._plan(name)

    def laenger(self, s: Schritt, messungen: Messungen) -> float:
        """So viele Sekunden soll ``s`` nach seiner Zeit noch weitermessen (0 = nicht nötig): Der letzte Befehl gilt nicht
        mehr, aber der Akku regelt noch nicht lange genug selbst. Das ist so, sobald „er hält ihn noch“ (``_urteil_warten``)
        ausgeschlossen ist, auch wenn die letzte Messung zufällig wieder zum Befehl passt. Geurteilt wird danach wie sonst."""
        if not s.bis_regelt or regelt_seit(messungen) is not None:
            return 0.0
        gelesen = [(t, w) for t, w in messungen if w is not None]
        if s.name == LOSLASSEN:
            gilt_nicht = any(w > TOL_W for _t, w in gelesen)
        else:
            gilt_nicht = s.name == RUECKGABE and not all(_nah(w) for t, w in gelesen if t >= s.dauer_s - ENDE_S)
        return float(LAENGER_S) if gilt_nicht else 0.0

    # ---- 1034 mitlesen: ein anderes Programm, ein alter Sollwert

    def _eigener(self, w: float | None) -> bool:
        return w is not None and any(abs(w - x) <= GLEICH_W for x in self._eigene)

    def fremder_sollwert(self, name: str, sollwerte: Sequence[tuple[float, float | None]]) -> float | None:
        """1034, wenn es zweimal hintereinander etwas zeigte, das weder der letzte eigene Sollwert noch 0 noch „kein Wert“
        ist: Dann schreibt noch jemand, und der Lauf muss aufhören (``FREMD``). ``sollwerte`` = 1034 im laufenden Schritt bis
        jetzt. Wo 2.0 selbst 1034 schreibt, steht dort immer der eigene Wert."""
        if KG.SOLLWERT in self._plan(name).schreiben or not self._eigene:
            return None
        zuvor = False
        for w in (*self._seither[-1:], *(_wert(w) for _t, w in sollwerte)):
            fremd = w is not None and abs(w) > GLEICH_W and not self._eigener(w)
            if fremd and zuvor:
                return w
            zuvor = fremd
        return None

    def _wieder_da(self, werte: list[float | None]) -> bool:
        """Zeigt 1034 in diesem Schritt den letzten eigenen Sollwert **wieder**, nachdem es ihn (zweimal hintereinander)
        nicht mehr zeigte? Zeigt es ihn die ganze Zeit, sagt das nichts: Manche Geräte behalten dort den letzten Wert."""
        weg = 0
        for i, w in enumerate((*self._seither, *werte)):
            if not self._eigener(w):
                weg += 1
            elif weg >= 2 and i >= len(self._seither):
                return True
            else:
                weg = 0
        return False

    # ---- Einträge

    def _eintrag(self, name: str, ergebnis: str, grund: str | None, **mehr: Any) -> dict[str, Any]:
        e: dict[str, Any] = {"schritt": name, "ergebnis": ergebnis, "grund": grund}
        if name in BEFEHLE:
            e["befehl"], befohlen = BEFEHLE[name]
            if befohlen:
                e["befohlen_w"] = befohlen
        if name in BEFUNDE:
            e["befund"] = BEFUNDE[name]
        e.update(mehr)
        self.eintraege[name] = e
        return e

    def ohne(self, s: Schritt) -> dict[str, Any]:
        """Eintrag eines Schritts, der nicht läuft."""
        return self._eintrag(s.name, s.ergebnis or NICHT_PRUEFBAR, s.grund)

    def auswerten(self, name: str, messungen: Messungen, *, seit_s: float = 0.0,
                  sollwerte: Sequence[tuple[float, float | None]] = ()) -> dict[str, Any]:
        """Eintrag eines Schritts, der lief. ``seit_s``: Sekunden zwischen dem letzten Schreiben und seinem Beginn, zählt
        beim Warten auf den Rückfall mit; ``sollwerte``: 1034 je Runde, Zeit wie bei ``messungen``."""
        s = self._plan(name)
        self._regelte.discard(name)
        if regelt_am_ende(messungen):
            self._regelte.add(name)
        mehr: dict[str, Any] = {"davor_w": self.vorlauf_w, "messungen": len(messungen)}
        if s.schreiben:
            mehr["geschrieben"] = {str(r): w for r, w in s.schreiben.items()}
        if sollwerte:
            mehr["sollwert_verlauf"] = _sollwert_verlauf(sollwerte)
        werte = [_wert(w) for _t, w in sollwerte]
        if self.fremder_sollwert(name, sollwerte) is not None:
            ergebnis, grund, dazu = NICHT_PRUEFBAR, FREMD, {}
        else:
            ergebnis, grund, dazu = self._urteil(s, messungen, seit_s, self._wieder_da(werte))
        if KG.SOLLWERT in s.schreiben:
            gezeigt = [w for w in werte if w is not None][-1:]
            self._eigene, self._seither = (s.schreiben[KG.SOLLWERT], *gezeigt), []
        else:
            self._seither += werte
        if name == RUECKGABE:
            dazu.setdefault("rueckfall", TE.NICHT_GEMESSEN)
        return self._eintrag(name, ergebnis, grund, **mehr, **dazu)

    def _urteil(self, s: Schritt, messungen: Messungen, seit_s: float,
                wieder_da: bool) -> tuple[str, str | None, dict[str, Any]]:
        """→ (Ergebnis, Grund, weitere Felder)."""
        if s.name in (LOSLASSEN, RUECKGABE, FREIGEBEN):
            return self._urteil_warten(s, messungen, seit_s, wieder_da)
        ab_s = s.dauer_s - ENDE_S if s.name == SPERRE_NACH_LADEN else s.dauer_s / 2
        gewertet = [w for t, w in messungen if w is not None and t >= ab_s]
        dazu: dict[str, Any] = {"mittel_w": KG._mitte(gewertet)} if gewertet else {}
        if s.name == GRENZE_NACH_HALT and wieder_da:
            return GEMESSEN, None, {**dazu, "code": WACHT_AUF}
        if len(gewertet) < WERTUNG_MIN:
            return NICHT_PRUEFBAR, WACHT_AUF if s.name == ENTLADEN_SPERREN and wieder_da else "zu_wenig_messungen", dazu
        m = dazu["mittel_w"]
        if s.name in BEFUNDE:
            code, grund = self._befund(s.name, m, messungen, dazu)
            if code is None:
                return NICHT_PRUEFBAR, grund, dazu
            return GEMESSEN, None, {**dazu, "code": code}
        if s.name == ENTLADEN_SPERREN:
            return (*self._urteil_sperre(m, messungen, wieder_da), dazu)
        p = float(abs(BEFEHLE[s.name][1]))
        if s.name == ENTLADEN:  # „wie vorher“ (Teil 1) schließt der Vorlauf ab LAST_MIN_W aus
            if not 0.5 * p <= m <= 1.6 * p:
                return FOLGT_NICHT, None, dazu
            if not all(map(_nah, gewertet)):
                return NICHT_PRUEFBAR, "neben_befehl", dazu
            seit = _drei(messungen, _nah)
            return (FOLGT, None, dazu) if seit is not None and seit <= WECHSEL_MESSUNGEN else (
                NICHT_PRUEFBAR, "wechsel_zu_spaet", dazu)
        if (anlauf := next((t for t, w in messungen if w is not None and -w >= 0.8 * p), None)) is not None:
            dazu["anlauf_s"] = int(round(anlauf))
        return (*_urteil_laden(p, gewertet), dazu)

    @staticmethod
    def _urteil_sperre(m: float, messungen: Messungen, wieder_da: bool) -> tuple[str, str | None]:
        """„entladen_sperren“. Eine widerlegte Sperre bleibt widerlegt; belegt ist sie nur, wenn der Akku gleich aufhörte."""
        if m > TOL_W:
            return FOLGT_NICHT, WACHT_AUF if wieder_da or abs(m - KG.LEISTUNG_W) <= WIE_BEFOHLEN_W else None
        if wieder_da:
            return NICHT_PRUEFBAR, WACHT_AUF
        if m < -TOL_W:
            return NICHT_PRUEFBAR, "laedt"
        unten = _drei(messungen, lambda w: abs(w) <= TOL_W)
        return (FOLGT, None) if unten is not None and unten <= WECHSEL_MESSUNGEN else (NICHT_PRUEFBAR, "wechsel_zu_spaet")

    def _befund(self, name: str, m: float, messungen: Messungen, dazu: dict[str, Any]) -> tuple[str | None, str | None]:
        """A1, A2 und A4 → (Code, None) oder (None, Grund)."""
        steht = abs(m) <= TOL_W
        if name == HALT:
            code = "steht" if steht else "regelt" if m >= REGELT_W else None
            return (code, None) if code is not None else (None, "unklar")
        if name == GRENZE_NACH_HALT:  # davor lieferte der Akku mindestens REGELT_W, sonst liefe der Schritt nicht
            if steht:
                return WACHT_AUF, None
            if m > REGELT_W:
                return NICHTS_WIRKT, None
            if _nah(m):
                return GRENZE_WIRKT, None
            return None, "laedt" if m < 0 else "gefallen" if m < KG.LEISTUNG_W else "neben_befehl"
        if m > LAEDT_W:
            return None, "sperre_wirkt_nicht"
        if m <= -0.5 * KG.LEISTUNG_W:
            return "lebt_weiter", None
        ende = None  # ab hier lud der Akku bis zum Schluss nicht mehr
        for t, w in reversed(messungen):
            if w is None:
                continue
            if w < -LAEDT_W:
                break
            ende = t
        if not steht or ende is None:
            return None, "unklar"
        dazu["zeit_s"] = int(round(ende))
        if ende <= min(SOFORT_S, self.wartezeit_s / 3):
            return SOFORT_WEG, None
        # Die Zeit zählt ab Schrittbeginn, geschrieben wurde 1034 zuletzt bis zu einer Runde davor
        return ("nach_wartezeit_weg", None) if ende >= max(SOFORT_S, self.wartezeit_s / 2) else (None, "zwischendurch_weg")

    def _urteil_warten(self, s: Schritt, messungen: Messungen, seit_s: float,
                       wieder_da: bool) -> tuple[str, str | None, dict[str, Any]]:
        """Schritte ohne laufenden Befehl: Ab wann regelt der Wechselrichter wieder von selbst?"""
        seit = regelt_seit(messungen)
        gelesen = [(t, w) for t, w in messungen if w is not None]
        gewertet = [w for t, w in gelesen if t >= (s.dauer_s - ENDE_S if seit is None else seit)]
        dazu: dict[str, Any] = {"mittel_w": KG._mitte(gewertet)} if gewertet else {}
        if seit is not None:
            dazu["zeit_s"] = int(round(seit + seit_s))
        zu_frueh = seit is not None and seit + seit_s < self.wartezeit_s / 2
        if s.name == FREIGEBEN:
            return (*self._urteil_freigeben(messungen, wieder_da), dazu)
        if s.name == LOSLASSEN:
            if self._regelte_beim_halten():
                dazu.pop("zeit_s", None)
                return NICHT_PRUEFBAR, "regelte_schon", dazu
            if zu_frueh:
                return NICHT_PRUEFBAR, "zu_frueh", dazu
            if seit is not None:
                if self.eintraege.get(HALT, {}).get("code") != "steht":  # der Sprung war dann die Last
                    dazu.pop("zeit_s", None)
                    return NICHT_PRUEFBAR, "stand_nicht", dazu
                return GEMESSEN, None, {**dazu, "code": "regelt_selbst"}
        else:
            if not self._folgte(ENTLADEN):  # wo kein Befehl galt, gibt es keinen Rückfall
                dazu.pop("zeit_s", None)
                return NICHT_PRUEFBAR, "vorher_nicht_gefolgt", dazu
            if zu_frueh:
                return NICHT_PRUEFBAR, "zu_frueh", dazu
            if seit is not None:
                return GEMESSEN, None, {**dazu, "rueckfall": TE.FAELLT_ZURUECK}
        if len(gewertet) < WERTUNG_MIN:
            return NICHT_PRUEFBAR, "zu_wenig_messungen", dazu
        if s.name == LOSLASSEN and all(abs(w) <= TOL_W for _t, w in gelesen):
            return GEMESSEN, None, {**dazu, "code": "haelt"}
        if s.name == RUECKGABE and all(map(_nah, gewertet)):
            return GEMESSEN, "haelt_noch", {**dazu, "rueckfall": TE.FAELLT_NICHT_ZURUECK}
        ohne_befehl = all(w > TOL_W if s.name == LOSLASSEN else not _nah(w) for _t, w in gelesen[-WERTUNG_MIN:])
        # nach ``laenger``: Auch dann lief er nicht an
        return NICHT_PRUEFBAR, "laeuft_nicht_an" if ohne_befehl and gelesen[-1][0] >= s.dauer_s else "unklar", dazu

    @staticmethod
    def _urteil_freigeben(messungen: Messungen, wieder_da: bool) -> tuple[str, str | None]:
        """Gegenprobe zur Sperre: Regelt er gleich nach dem Öffnen wieder, oder hält ihn der Sollwert von „entladen“?"""
        oben, wie_entladen = _drei(messungen, lambda w: w >= ENTLAEDT_W), _drei(messungen, _wie_entladen)
        if wieder_da or (wie_entladen is not None and (oben is None or wie_entladen < oben)):
            return NICHT_PRUEFBAR, WACHT_AUF
        if oben is None:
            return NICHT_PRUEFBAR, "entlud_danach_nicht"
        return (FOLGT, None) if oben <= WECHSEL_MESSUNGEN else (NICHT_PRUEFBAR, "wechsel_zu_spaet")

    # ---- Am Ende

    def nachtrag(self) -> list[str]:
        """Nach dem letzten Schritt: ändert frühere Einträge, über die spätere Schritte mehr sagen (``_nachtraege``). → ihre
        Namen; in jedem steht dann ein ``grund``."""
        namen = []
        for name, felder in sorted(_nachtraege(self.eintraege).items(), key=lambda x: SCHRITTE.index(x[0])):
            e = self.eintraege[name]
            if all(e.get(k) == v for k, v in felder.items()):
                continue
            zuerst = e.get("code") or e["ergebnis"]
            e.update(felder)
            if e["ergebnis"] != zuerst:
                e.setdefault("zuerst", zuerst)
            namen.append(name)
        return namen

    def warten_am_ende_s(self) -> float:
        """So lange vor „fertig“ noch still messen: Ein aufgewachter Sollwert gilt nach dem letzten Schreiben weiter, und der
        Lauf soll ihn nicht zurücklassen. 0 = nicht nötig."""
        auf = any(self.eintraege.get(n, {}).get("grund") == WACHT_AUF for n in (ENTLADEN_SPERREN, FREIGEBEN))
        return float(self.wartezeit_s) + KG.NACHLAUF_S if auf else 0.0


# ---- Vom Protokoll zum Speicher --------------------------------------------------------------------------------------


def ergebnisse(protokoll: list[dict[str, Any]], vorher: dict[str, Any]) -> TE.Lauf:
    """Protokoll eines Laufs → was davon in den Speicher geht. Was erst ein späterer Schritt belegt, zählt nach einem Abbruch
    davor nicht (``_nachtraege``). Steuerte ein anderes Programm mit, belegt und widerlegt der ganze Lauf nichts: Niemand
    weiß, was es in den Schritten davor tat."""
    aus: list[TE.Ergebnis] = []
    rueckfaelle: list[TE.Rueckfall] = []
    befunde: list[TE.Befund] = []
    da = {e.get("schritt"): e for e in protokoll if e.get("ergebnis") != KG.ABGEBROCHEN}
    abgebrochen = any(e.get("ergebnis") == KG.ABGEBROCHEN for e in protokoll)
    fremd = any(e.get("grund") == FREMD for e in protokoll)
    zu_viel = {e.get("schritt"): {"ergebnis": FOLGT_NICHT} for e in protokoll if e.get("grund") == "leistung_zu_hoch"}
    nachtraege = _nachtraege({**zu_viel, **da})
    for e in protokoll:
        name = e.get("schritt")
        abbruch = e.get("ergebnis") == KG.ABGEBROCHEN
        if abbruch and name in da:
            continue
        if not abbruch:
            e = {**e, **nachtraege.get(name, {})}
        urteil, grund, code = e.get("ergebnis"), e.get("grund"), None
        rueckfall = e.get("rueckfall", TE.NICHT_GEMESSEN if name == RUECKGABE else None)
        if abbruch:
            urteil = TE.abbruch_urteil(str(grund), e.get("ausnahme"))
            if name == GRENZE_NACH_HALT and grund == "schreiben_abgelehnt" and urteil == FOLGT_NICHT:
                code = NICHTS_WIRKT  # sonst gälte ein früheres „die Grenze wirkt“ weiter
        elif urteil == GEMESSEN:
            code = e.get("code")
        if fremd:
            urteil, grund, code, rueckfall = NICHT_PRUEFBAR, FREMD, None, rueckfall and TE.NICHT_GEMESSEN
        befehl, befohlen = BEFEHLE.get(name, (None, 0))  # ein Abbruch-Eintrag nennt nur den Schritt
        befehl, befohlen = e.get("befehl", befehl), e.get("befohlen_w", befohlen)
        # Der Speicher schützt Gemessenes nur vor genau diesem Code, nie vor einem Grund
        if befund := e.get("befund", BEFUNDE.get(name)):
            befunde.append(TE.Befund(befund, code or TE.NICHT_PRUEFBAR, e.get("zeit_s") if code else None))
        if rueckfall:
            zeit_s = e.get("zeit_s") if rueckfall == TE.FAELLT_ZURUECK else None
            rueckfaelle.append(TE.Rueckfall(TE.ENTLADEN, rueckfall, zeit_s))
        if befehl == TE.ENTLADEGRENZE and code and not abbruch:
            gemessen = da[name].get("zuerst", da[name].get("code"))  # vor dem Nachtrag: Widerlegt bleibt widerlegt
            urteil, grund = {GRENZE_WIRKT: (FOLGT, None), NICHTS_WIRKT: (FOLGT_NICHT, None)}.get(
                NICHTS_WIRKT if gemessen == NICHTS_WIRKT else code, (NICHT_PRUEFBAR, code))
        if befehl:
            aus.append(TE.Ergebnis(befehl, urteil, grund, abs(befohlen), e.get("mittel_w")))
    fertig = FREIGEBEN in da and not abgebrochen
    return TE.Lauf(2, tuple(aus), tuple(rueckfaelle), tuple(befunde), KG.offen_von(vorher) if fertig else None)
