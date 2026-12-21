"""SMA Sunny Tripower Smart Energy, Stufe 4 des Testplans: **geführter Gerätetest** – Plan, Vorbedingungen und Urteil, ohne
Home Assistant (die Unit-Tests prüfen es ohne HA). Den Ablauf in Home Assistant macht ``geraetetest_sma``, geschrieben
wird nur über ``sma_schreiben``.

Der Tester drückt den Knopf „SMA-Gerätetest starten“ und ist dabei. 2.0 schreibt dann kurz an den Wechselrichter, je
Schritt ``SCHRITT_S`` Sekunden, erzwingt höchstens ``LEISTUNG_W`` Watt und misst die Akku-Leistung (31395 − 31393; minus =
laden, plus = entladen, wie beim Kostal). Die Akku-Steuerung bleibt die ganze Zeit bei „Nur beobachten“.

Nur das **Fenster** (41259 + 40793–40801), immer als ganzer Satz, alle ``NACHSCHREIBEN_S`` Sekunden neu. Den Sollwert
(40149/40151) schreibt 2.0 hier nie. „offen“ = ``FREI_W`` (sma_befehle).

1. Automatik offen: 1438, Laden und Entladen 0 … offen. Klärt zuerst, ob „offen“ wirklich offen ist, weil alle späteren
   Schritte und der Rückweg diesen Wert schreiben. Wirkt er nicht oder lehnt der SMA ihn ab: Abbruch, **ohne noch etwas
   zu schreiben**; der Wechselrichter regelt nach seiner Rückfallzeit wieder selbst.
2. Entladen sperren: 1438, Entladen 0 … 0
3. Laden sperren: 1438, Laden 0 … 0
4. Grenzen: 1438, Laden und Entladen 0 … 500 W
5. Netzladen: 2289, Laden 500 … 500 W – nur wenn im Dialog erlaubt
6. Entladen: 2290, Entladen 500 … 500 W – nur wenn im Dialog erlaubt (speist ohne Hauslast ins Netz ein)
7. Zurück auf Automatik: wie 1, aber **einmal** geschrieben (so macht es „auto“ in Stufe 3)
8. Rückfall ohne Schreiben: Entladen sperren, **einmal** geschrieben, dann nichts mehr. Entlädt der Akku von selbst
   wieder, ist der Weg bei einem Ausfall von Home Assistant belegt; das Protokoll nennt die gemessene Zeit. Kommt kein
   Rückfall (oder ist er nicht prüfbar, obwohl die Sperre geschrieben ist), schreibt 2.0 am Ende einmal „Automatik
   offen“ – sonst bliebe das Entladen gesperrt.

**Urteil je Schritt** aus dem Median der zweiten Hälfte: folgt / folgt nicht / nicht prüfbar / übersprungen. Wie beim
Kostal (Z-094) zählt nicht nur der Vorlauf: Was der Akku ohne Befehl täte, zeigt der letzte Schritt, der diese Richtung
frei ließ (``ohne_befehl``), und ein „folgt“ gilt nur, wenn der Akku nach dem Freigeben wieder lud bzw. entlud
(``nachpruefen``).

**Abbruch** (Knopf, „Alles zurücksetzen“, Neuladen, Ladestand außerhalb ``SOC_ABBRUCH``, Lesefehler, Ausnahme beim
Schreiben, zu hohe Leistung, eine Funktion auf „Aktiv“): sofort aufhören, einmal „Automatik offen“ schreiben, dann nichts
mehr. In Schritt 1 entfällt auch das: Dort steht ohnehin nur dieser Satz.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import math
from typing import Any

from .kostal_geraetetest import (ABBRUCH, ABGEBROCHEN, BEREIT, FERTIG, FOLGT, FOLGT_NICHT, GENAU_W, LAEUFT, NACHSCHREIBEN_S,
                                 NAH_W, NICHT_PRUEFBAR, PROBE_MAX_ALTER_S, SCHRITT_MAX_S, SCHRITT_MIN_S, SCHRITT_S, SOC_ABBRUCH,
                                 SOC_START, TOL_W, UEBERSPRUNGEN, VORLAUF_S, _mitte as mitte, abbrechen_wegen,
                                 zweite_haelfte)
from .sma_befehle import (AUTOMATIK, BETRIEBSART, ENTLADEN, ENTLADEN_MAX, ENTLADEN_MIN, FREI_W, LADEN, LADEN_MAX, LADEN_MIN,
                          NETZ_ZIEL, SOLLWERT_AN_AUS)
from .sma_lesen import BESTANDEN, JA
from .sma_schreiben import ZWANG_MAX_W, satz_pruefen

LEISTUNG_W = 500
assert LEISTUNG_W <= ZWANG_MAX_W
RUECKFALL_S, RUECKFALL_MIN_S, RUECKFALL_MAX_S = 300, 60, 900  # so lange nach dem letzten Schreiben regelt der SMA selbst
assert RUECKFALL_MIN_S >= 3 * NACHSCHREIBEN_S
NACHLAUF_S = 120  # Schritt 8: nach der Rückfallzeit noch so lange warten (gemessen ist sie erst nach drei Runden)
SPERRE_S = (20, 60)  # Schritt 8: in dieser Zeit nach dem Schreiben muss die Sperre wirken
SPITZE_S = 30  # nach jedem Moduswechsel so lange auf eine Leistungsspitze achten
GEFALLEN_W = 0.7 * LEISTUNG_W  # darunter steht der Akku nicht an der Grenze von 500 W
DEUTLICH_W = LEISTUNG_W + 3 * TOL_W  # ab hier ist die Akku-Leistung klar über 500 W
ZU_HOCH_W = 2 * LEISTUNG_W  # beim erzwungenen Laden/Entladen: zweimal hintereinander mehr → Abbruch

AUTO, ENTLADEN_SPERREN, LADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADE, ZURUECK, RUECKFALL = (
    "automatik", "entladen_sperren", "laden_sperren", "grenzen", "netzladen", "entladen", "zurueck", "rueckfall")
SCHRITTE = (AUTO, ENTLADEN_SPERREN, LADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADE, ZURUECK, RUECKFALL)

LESEN = ("soc", "laden_w", "entladen_w", "ac_w")  # je Runde
VORHER = (*LESEN, "steuerung_verfuegbar")  # frisch vor dem Start
ROH = (SOLLWERT_AN_AUS, BETRIEBSART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)  # einmal roh, fürs Protokoll

TEXTE: dict[str, tuple[str, str]] = {
    # Schritte
    "vorlauf": ("Vorlauf: messen, wie der Wechselrichter selbst regelt", "Lead-in: measuring how the inverter regulates itself"),
    AUTO: ("Automatik mit offenen Grenzen", "Automatic with open limits"),
    ENTLADEN_SPERREN: ("Entladen sperren", "Block discharging"),
    LADEN_SPERREN: ("Laden sperren", "Block charging"),
    GRENZEN: ("Grenzen 500 W", "Limits 500 W"),
    NETZLADEN: ("Netzladen 500 W", "Grid charging 500 W"),
    ENTLADE: ("Entladen 500 W", "Discharging 500 W"),
    ZURUECK: ("Zurück auf Automatik", "Back to automatic"),
    RUECKFALL: ("Rückfall ohne Schreiben", "Fallback without writing"),
    # Ergebnisse
    FOLGT: ("folgt", "follows"),
    FOLGT_NICHT: ("folgt nicht", "does not follow"),
    NICHT_PRUEFBAR: ("nicht prüfbar", "cannot be checked"),
    UEBERSPRUNGEN: ("übersprungen", "skipped"),
    ABGEBROCHEN: ("abgebrochen", "aborted"),
    # Gründe: Vorbedingungen
    "nicht_sma": ("im Dialog „Wechselrichter“ ist kein SMA mit Adresse eingetragen",
                  "no SMA with an address is set in the “Inverter” dialog"),
    "nicht_erlaubt": ("der Gerätetest ist im Dialog „SMA-Gerätetest“ nicht erlaubt",
                      "the device test is not allowed in the “SMA device test” dialog"),
    "laeuft_schon": ("der Gerätetest läuft schon", "the device test is already running"),
    "probe_alt": ("zuerst die SMA-Lese-Probe starten (sie muss bestanden und jünger als 10 Minuten sein)",
                  "run the SMA read probe first (it must have passed and be less than 10 minutes old)"),
    "keine_verbindung": ("keine Verbindung zum Wechselrichter", "no connection to the inverter"),
    "nicht_lesbar": ("ein Register für den Test ist nicht lesbar (30845, 31393, 31395, 31061)",
                     "a register for the test cannot be read (30845, 31393, 31395, 31061)"),
    "steuerung": ("der Wechselrichter meldet, dass er keine Vorgaben von außen annimmt (31061 ≠ 1129)",
                  "the inverter reports that it does not accept external commands (31061 ≠ 1129)"),
    "ladestand": ("der Ladestand liegt nicht zwischen 30 und 80 %", "the state of charge is not between 30 and 80 %"),
    "aktiv": ("eine Funktion der Akku-Steuerung steht auf „Aktiv“", "a battery-control function is set to “Active”"),
    # Gründe: übersprungen / nicht prüfbar / folgt nicht
    "netzladen_nicht_erlaubt": ("Netzladen ist im Dialog nicht erlaubt", "grid charging is not allowed in the dialog"),
    "entladen_nicht_erlaubt": ("Entladen ins Netz ist im Dialog nicht erlaubt",
                               "discharging to the grid is not allowed in the dialog"),
    "keine_messung": ("keine Messung", "no measurement"),
    "last_klein": ("die Akku-Leistung lag unter 650 W, ob die Grenze offen ist, zeigt erst mehr Last",
                   "battery power was below 650 W; only a higher load shows whether the limit is open"),
    "lud_nicht": ("der Akku lud vorher nicht", "the battery was not charging before"),
    "entlud_nicht": ("der Akku entlud vorher nicht", "the battery was not discharging before"),
    "unter_grenze": ("die Akku-Leistung lag vorher schon unter 650 W", "battery power was already below 650 W"),
    "gefallen": ("die Akku-Leistung fiel während des Schritts, die Grenze musste nicht bremsen",
                 "battery power dropped during the step, the limit did not have to act"),
    "danach_kleiner": ("auch ohne Grenze lag die Akku-Leistung danach unter 650 W",
                       "even without the limit battery power stayed below 650 W afterwards"),
    "wie_vorher": ("die Akku-Leistung lag vorher schon nahe am Befehl", "battery power was already close to the command before"),
    "lud_danach_nicht": ("nach dem Freigeben lud der Akku auch nicht, vielleicht fehlte nur der PV-Überschuss",
                         "after the release the battery did not charge either; maybe there was just no PV surplus"),
    "entlud_danach_nicht": ("nach dem Freigeben entlud der Akku auch nicht, vielleicht fehlte nur die Last",
                            "after the release the battery did not discharge either; maybe there was just no load"),
    "haelt_noch": ("der Wechselrichter hält noch den letzten Befehl", "the inverter still holds the last command"),
    "gleich": ("der letzte Befehl lag zu nah an der Leistung ohne Befehl",
               "the last command was too close to the power without a command"),
    "losgelassen": ("der letzte Befehl gilt nicht mehr, die Leistung ist aber anders als vorher",
                    "the last command no longer applies, but the power differs from before"),
    "sperre_wirkte_nicht": ("die einmal geschriebene Sperre wirkte nicht, ein Rückfall lässt sich so nicht messen",
                            "the lock written once did not act, so a fallback cannot be measured"),
    "kein_rueckfall": ("der Akku entlud erst wieder, als 2.0 die Sperre aufhob",
                       "the battery only discharged again after 2.0 lifted the lock"),
    "nachgeprueft": ("nachgeprüft", "rechecked"),
    # Gründe: Abbruch
    "offen_null": ("mit offenen Grenzen stand der Akku; der Wert für „offen“ wirkt wohl als Sperre",
                   "with open limits the battery stood still; the value for “open” seems to act as a lock"),
    "offen_klein": ("mit offenen Grenzen fiel der Akku auf höchstens 500 W; der Wert für „offen“ passt wohl nicht",
                    "with open limits the battery dropped to 500 W or less; the value for “open” does not seem to fit"),
    "knopf": ("Knopf „abbrechen“", "“abort” button"),
    "zuruecksetzen": ("„Alles zurücksetzen“", "“Reset everything”"),
    "neuladen": ("2.0 wurde neu geladen oder beendet", "2.0 was reloaded or stopped"),
    "ladestand_abbruch": ("der Ladestand lag außerhalb 25–85 %", "the state of charge left 25–85 %"),
    "lesefehler": ("zweimal hintereinander kein Messwert", "no reading twice in a row"),
    "schreiben_abgelehnt": ("der Wechselrichter hat das Schreiben abgelehnt", "the inverter refused the write"),
    "leistung_zu_hoch": ("der Akku lud bzw. entlud mit mehr als dem Doppelten des Befehls",
                         "the battery charged or discharged at more than twice the command"),
    "fehler": ("unerwarteter Fehler", "unexpected error"),
    # Hinweis am Ende
    "keiner_folgt": ("kein Schritt folgte: Steuert ein anderes Programm mit (eigene Automation, 40151 = 802), verwirft der "
                     "Wechselrichter diese Vorgaben",
                     "no step was followed: if another program controls too (own automation, 40151 = 802), the inverter "
                     "discards these commands"),
}


def text(code: str, de: bool = True) -> str:
    t = TEXTE.get(code)
    return t[0 if de else 1] if t else code


@dataclass
class Schritt:
    """Ein Schritt: ``satz`` = Register → Wert; ``einmal`` = nur einmal schreiben, danach nur messen;
    ``ergebnis``/``grund`` vorab gesetzt, wenn er gar nicht läuft."""

    name: str
    satz: dict[int, int] = field(default_factory=dict)
    einmal: bool = False
    ergebnis: str | None = None
    grund: str | None = None


def _satz(art: int, laden: tuple[int, int], entladen: tuple[int, int]) -> dict[int, int]:
    """(kleinste, größte) je Richtung → ganzer Satz, geprüft (``sma_schreiben.satz_pruefen``)."""
    return satz_pruefen({BETRIEBSART: art, LADEN_MIN: laden[0], LADEN_MAX: laden[1], ENTLADEN_MIN: entladen[0],
                         ENTLADEN_MAX: entladen[1], NETZ_ZIEL: 0})


AUTOMATIK_OFFEN = _satz(AUTOMATIK, (0, FREI_W), (0, FREI_W))  # auch der Rückweg


def plan(netzladen_erlaubt: bool, entladen_erlaubt: bool) -> list[Schritt]:
    """Die acht Schritte (Reihenfolge = ``SCHRITTE``)."""
    p, frei = LEISTUNG_W, (0, FREI_W)
    s = [Schritt(AUTO, dict(AUTOMATIK_OFFEN)),
         Schritt(ENTLADEN_SPERREN, _satz(AUTOMATIK, frei, (0, 0))),
         Schritt(LADEN_SPERREN, _satz(AUTOMATIK, (0, 0), frei)),
         Schritt(GRENZEN, _satz(AUTOMATIK, (0, p), (0, p))),
         Schritt(NETZLADEN, _satz(LADEN, (p, p), frei)),
         Schritt(ENTLADE, _satz(ENTLADEN, frei, (p, p))),
         Schritt(ZURUECK, dict(AUTOMATIK_OFFEN), einmal=True),
         Schritt(RUECKFALL, _satz(AUTOMATIK, frei, (0, 0)), einmal=True)]
    if not netzladen_erlaubt:
        s[4].ergebnis, s[4].grund = UEBERSPRUNGEN, "netzladen_nicht_erlaubt"
    if not entladen_erlaubt:
        s[5].ergebnis, s[5].grund = UEBERSPRUNGEN, "entladen_nicht_erlaubt"
    return s


def satz_text(satz: dict[int, int]) -> str:
    """„41259 = 2289, 40793 = 500 W, …“ in Reihenfolge der Register, Betriebsart zuerst."""
    return ", ".join(f"{r} = {satz[r]}" + ("" if r == BETRIEBSART else " W")
                     for r in (BETRIEBSART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL))


def vorbedingungen(*, sma: bool, erlaubt: bool, laeuft: bool, probe: dict[str, Any] | None, probe_alter_s: float | None,
                   frisch: dict[str, Any] | None, fehler: str | None, aktiv: list[str]) -> list[str]:
    """Warum der Test nicht starten darf (leer = darf). ``frisch``: eben gelesene Werte (``VORHER``); ``aktiv``: Namen der
    Funktionen auf „Aktiv“. Der erste Grund ist der wichtigste."""
    if not sma:
        return ["nicht_sma"]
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
    if any(frisch.get(k) is None for k in VORHER if k != "ac_w"):
        gruende.append("nicht_lesbar")
    if frisch.get("steuerung_verfuegbar") not in (None, JA):
        gruende.append("steuerung")
    soc = frisch.get("soc")
    if soc is not None and not SOC_START[0] <= soc <= SOC_START[1]:
        gruende.append("ladestand")
    return gruende


def akku_w(werte: dict[str, Any]) -> float | None:
    """Akku-Leistung: minus = laden, plus = entladen (wie beim Kostal). None, wenn eine Seite fehlt."""
    laden, entladen = werte.get("laden_w"), werte.get("entladen_w")
    return None if laden is None or entladen is None else float(entladen) - float(laden)


def spitze(messungen: Sequence[tuple[float, float | None]]) -> float | None:
    """Betragsmäßig größte Akku-Leistung in den ersten ``SPITZE_S`` Sekunden eines Schritts, mit Vorzeichen."""
    w = [x for t, x in messungen if t <= SPITZE_S and x is not None]
    return max(w, key=abs) if w else None


def ohne_befehl(vorher_w: float | None, mitten: dict[str, float]) -> float | None:
    """Was täte der Akku gerade ohne Befehl? Aus den Medianen der bisherigen Schritte, sonst der Vorlauf."""
    g = mitten.get(GRENZEN)
    if g is not None and abs(g) < GEFALLEN_W:
        return g  # deutlich unter der Grenze: sie bremste nicht
    laden, entladen = mitten.get(ENTLADEN_SPERREN), mitten.get(LADEN_SPERREN)  # die andere Richtung war frei
    if entladen is not None and entladen > 2 * TOL_W:
        return entladen
    if laden is not None and laden < -2 * TOL_W:
        return laden
    if laden is not None and entladen is not None:
        return 0.0  # beide Richtungen waren frei, der Akku stand
    return mitten.get(AUTO, vorher_w)


def zu_hoch(name: str, w: float | None, vorher_w: float | None, mitten: dict[str, float]) -> bool:
    """Sicherung beim erzwungenen Laden/Entladen: Der Akku geht mit weit mehr als dem Befehl in die befohlene Richtung,
    und auch ohne Befehl täte er das nicht."""
    if w is None or name not in (NETZLADEN, ENTLADE):
        return False
    vz = -1.0 if name == NETZLADEN else 1.0
    jetzt = ohne_befehl(vorher_w, mitten) or 0.0
    return vz * w > max(ZU_HOCH_W, vz * jetzt + LEISTUNG_W)


def nachpruefen(ergebnisse: dict[str, str], mitten: dict[str, float]) -> list[tuple[str, str]]:
    """Schritte, die als befolgt gelten, obwohl der Akku nach dem Freigeben genauso blieb → (Schritt, Grund)."""
    aus = []
    if ergebnisse.get(ENTLADEN_SPERREN) == FOLGT and mitten.get(LADEN_SPERREN, math.inf) < 2 * TOL_W:
        aus.append((ENTLADEN_SPERREN, "entlud_danach_nicht"))
    if ergebnisse.get(LADEN_SPERREN) == FOLGT and mitten.get(GRENZEN, -math.inf) > -2 * TOL_W:
        aus.append((LADEN_SPERREN, "lud_danach_nicht"))
    if (ergebnisse.get(GRENZEN) == FOLGT and abs(abs(mitten.get(GRENZEN, 0.0)) - LEISTUNG_W) > GENAU_W
            and abs(mitten.get(ZURUECK, math.inf)) < DEUTLICH_W):
        aus.append((GRENZEN, "danach_kleiner"))  # nicht genau an 500 W: erst die Leistung ohne Grenze belegt, dass sie bremste
    return aus


def urteil(name: str, vorher_w: float | None, messungen: list[float],
           mitten: dict[str, float]) -> tuple[str, str | None, float | None]:
    """Schritte 1–7 → (Ergebnis, Grund, Median). ``messungen``: Akku-Leistung aus der zweiten Hälfte; ``mitten``: Mediane der
    Schritte davor. „offen_null“/„offen_klein“ (Schritt 1) heißen: abbrechen, ohne noch etwas zu schreiben."""
    m = mitte(messungen)
    if m is None:
        return NICHT_PRUEFBAR, "keine_messung", None
    p, v = LEISTUNG_W, vorher_w
    if name == AUTO:
        if abs(m) >= DEUTLICH_W:
            return FOLGT, None, m
        if v is not None and abs(v) >= 2 * TOL_W and abs(m) <= TOL_W:
            return FOLGT_NICHT, "offen_null", m
        if v is not None and abs(v) >= DEUTLICH_W:
            return (FOLGT_NICHT, "offen_klein", m) if abs(m) <= p + GENAU_W else (NICHT_PRUEFBAR, "gefallen", m)
        return NICHT_PRUEFBAR, "last_klein", m
    if name == ENTLADEN_SPERREN:
        v = mitten.get(AUTO, v)
        if v is None or v < 2 * TOL_W:
            return NICHT_PRUEFBAR, "entlud_nicht", m
        return (FOLGT if m <= TOL_W else FOLGT_NICHT), None, m
    if name == LADEN_SPERREN:
        v = mitten.get(ENTLADEN_SPERREN, mitten.get(AUTO, v))  # dort war das Laden frei
        if v is None or v > -2 * TOL_W:
            return NICHT_PRUEFBAR, "lud_nicht", m
        return (FOLGT if m >= -TOL_W else FOLGT_NICHT), None, m
    jetzt = ohne_befehl(v, mitten)
    if name == GRENZEN:
        if jetzt is None or abs(jetzt) < DEUTLICH_W:
            return NICHT_PRUEFBAR, "unter_grenze", m
        if abs(m) < GEFALLEN_W:
            return NICHT_PRUEFBAR, "gefallen", m
        return (FOLGT if abs(m) <= 1.2 * p + TOL_W else FOLGT_NICHT), None, m
    if name in (NETZLADEN, ENTLADE):
        vz = -1.0 if name == NETZLADEN else 1.0
        if not 0.5 * p <= vz * m <= 1.6 * p:
            return FOLGT_NICHT, None, m
        if jetzt is not None and abs(jetzt - vz * p) <= NAH_W:
            return NICHT_PRUEFBAR, "wie_vorher", m  # Befolgen sähe aus wie Nichtstun
        return FOLGT, None, m
    if name == ZURUECK:
        return _urteil_zurueck(m, jetzt, mitten)
    raise ValueError(name)


def _urteil_zurueck(m: float, jetzt: float | None, mitten: dict[str, float]) -> tuple[str, str | None, float | None]:
    """Regelt der Wechselrichter nach „Automatik offen“ wieder selbst?"""
    letzter = float(LEISTUNG_W) if ENTLADE in mitten else -float(LEISTUNG_W) if NETZLADEN in mitten else None
    if letzter is None:  # davor galt nur die Grenze von 500 W
        if abs(m) >= DEUTLICH_W:
            return FOLGT, None, m
        if jetzt is None or abs(jetzt) < DEUTLICH_W:
            return NICHT_PRUEFBAR, "unter_grenze", m
        return (FOLGT_NICHT, "haelt_noch", m) if abs(m) >= GEFALLEN_W else (NICHT_PRUEFBAR, "gefallen", m)
    if jetzt is None:
        return NICHT_PRUEFBAR, "keine_messung", m
    if abs(jetzt - letzter) <= NAH_W:
        return NICHT_PRUEFBAR, "gleich", m
    if abs(m - letzter) <= 3 * TOL_W:
        return FOLGT_NICHT, "haelt_noch", m
    if abs(m - jetzt) <= NAH_W:
        return FOLGT, None, m
    return NICHT_PRUEFBAR, "losgelassen", m


def rueckfall_pruefbar(mitten: dict[str, float]) -> bool:
    """Schritt 8 sperrt das Entladen: Er belegt nur etwas, wenn der Akku in Schritt 7 entlud."""
    return mitten.get(ZURUECK, 0.0) >= 2 * TOL_W


def rueckfall_zeit(messungen: Sequence[tuple[float, float | None]]) -> float | None:
    """Sekunden seit dem Schreiben, bis der Akku wieder entlud (drei Messungen hintereinander; vorher stand er in
    mindestens zwei). None = noch nicht."""
    gesperrt, folge = 0, []
    for t, w in messungen:
        if w is None:
            continue
        if w <= TOL_W:
            gesperrt, folge = gesperrt + 1, []
        elif gesperrt >= 2 and w >= 2 * TOL_W:
            folge.append(t)
            if len(folge) >= 3:
                return folge[0]
        else:
            folge = []
    return None


def sperre_wirkte(messungen: Sequence[tuple[float, float | None]]) -> bool:
    """Stand der Akku in ``SPERRE_S`` nach dem Schreiben?"""
    m = mitte([w for t, w in messungen if SPERRE_S[0] <= t <= SPERRE_S[1] and w is not None])
    return m is not None and m <= TOL_W


def urteil_rueckfall(messungen: Sequence[tuple[float, float | None]],
                     danach: Sequence[float] | None) -> tuple[str, str | None, float | None]:
    """Schritt 8 → (Ergebnis, Grund, gemessene Rückfallzeit in s). ``danach``: Akku-Leistung, nachdem 2.0 die Sperre am Ende
    selbst aufgehoben hat (None = nicht nötig gewesen oder nicht gemessen)."""
    if not any(w is not None for _t, w in messungen):
        return NICHT_PRUEFBAR, "keine_messung", None
    if (t := rueckfall_zeit(messungen)) is not None:
        return FOLGT, None, t
    if not sperre_wirkte(messungen):
        return NICHT_PRUEFBAR, "sperre_wirkte_nicht", None
    d = mitte(list(danach or []))
    if d is not None and d >= 2 * TOL_W:
        return FOLGT_NICHT, "kein_rueckfall", None  # Last war da, nur die Sperre hielt
    return NICHT_PRUEFBAR, "entlud_danach_nicht", None


def keiner_folgt(ergebnisse: dict[str, str]) -> bool:
    """Von den prüfbaren Befehlen (Schritte 2–6) folgte keiner: Hinweis auf ein zweites Programm."""
    e = [ergebnisse.get(n) for n in (ENTLADEN_SPERREN, LADEN_SPERREN, GRENZEN, NETZLADEN, ENTLADE)]
    return FOLGT_NICHT in e and FOLGT not in e


__all__ = ["ABBRUCH", "ABGEBROCHEN", "BEREIT", "FERTIG", "LAEUFT", "SCHRITT_MAX_S", "SCHRITT_MIN_S", "SCHRITT_S", "SOC_ABBRUCH",
           "VORLAUF_S", "abbrechen_wegen", "zweite_haelfte", "NACHSCHREIBEN_S"]
