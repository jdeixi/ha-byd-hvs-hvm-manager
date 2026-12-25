"""SMA Sunny Tripower Smart Energy: **Teil 2 des geführten Gerätetests** – Plan, Bedingungen je Schritt, Urteile und Texte,
ohne Home Assistant (die Unit-Tests prüfen es ohne HA). Den Ablauf in Home Assistant macht ``geraetetest_teil2``.

Teil 1 zeigt, welchen Befehlen der Wechselrichter folgt. Teil 2 klärt, ob er auch mitten im erzwungenen Laden und Entladen
von selbst aufhört und ob er mit mehr als 500 W lädt, abends ohne Sonne und mit mindestens ``LAST_MIN_W`` Verbrauch.
Geschrieben wird wie in Teil 1 nur das Fenster, immer als ganzer Satz:

1. ``netzladen``: 500 W laden
2. ``sperre_direkt``: ohne Pause Entladen sperren → **T1**: Steht der Akku sofort?
3. ``rueckfall_laden``: noch einmal 500 W laden, dann nichts mehr schreiben. Hört er von selbst auf?
4. ``rueckfall_entladen``: dasselbe mit 500 W entladen, nur mit dem Häkchen „Entladen“
5. ``netzladen_1500``, 6. ``netzladen_3000``: nur mit eigenem Häkchen und nicht, wenn er in Schritt 3 oder 4 weiterlief
7. ``automatik``: einmal „Automatik offen“, gleich danach alle ``FEIN_TAKT_S`` Sekunden nach einer Leistungsspitze sehen

Kommt in 3 oder 4 kein Rückfall, schreibt 2.0 einmal „Automatik offen“ und misst ``DANACH_S`` Sekunden weiter: Erst wenn der
Akku dann wieder entlädt, ist belegt, dass nur die alte Vorgabe ihn hielt.

Geurteilt wird wie in Teil 1 aus der Akku-Leistung (minus = laden, plus = entladen), beim Laden dazu aus der AC-Leistung des
Wechselrichters (30775, minus = Bezug aus dem Netz).

**Belegt ist nur, was kein Zufall erklärt** (Sonne, Last, voller Akku, ein anderes Programm); sonst „nicht prüfbar“:

- Netzladen: Der Wechselrichter muss dabei mindestens die halbe Leistung aus dem Netz holen. Und folgt er 1500 W nicht, waren
  auch die 500 W davor vielleicht nur die Sonne.
- „Der Akku steht sofort“ (T1) gilt nur, wenn er spätestens bei der dritten Messung nicht mehr lädt und später noch einmal
  auf Befehl lud. War er nur voll, sähe es sonst genauso aus.
- Ein Rückfall lange vor der eingestellten Zeit (``SG.ZU_FRUEH``) ist keiner, und einer, dem der andere Schritt (3 oder 4)
  widerspricht, auch nicht: Schrieb ein anderes Programm einmal „offen“, sieht das genauso aus.
- Gewertet wird erst ab ``WERTUNG_MIN`` Messungen.

„Fällt nicht zurück“ ist davon ausgenommen: Lief der Akku in Schritt 3 oder 4 weiter, bis 2.0 es aufhob, gibt es keine
1500 W, auch wenn der Schritt selbst nichts belegt.

Was spätere Schritte an früheren Urteilen ändern, sagt ``_nachtraege``; das gilt für die Anzeige und für den Speicher.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from . import sma_geraetetest as SG
from . import testergebnisse as TE
from . import sprachen
from .kostal_geraetetest import FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, TOL_W, UEBERSPRUNGEN
from .kostal_teil2 import GEMESSEN, HOCH_W, LAST_MIN_W, REGELT_W, last_reicht, regelt_seit
from .sma_befehle import AUTOMATIK as ART_AUTOMATIK, ENTLADEN as ART_ENTLADEN, FREI_W, LADEN as ART_LADEN
from .sma_geraetetest import _satz as satz_bauen

Messungen = List[Tuple[float, Optional[float]]]  # (Sekunden seit Beginn der Phase, Akku-Leistung in W)

(NETZLADEN, SPERRE_DIREKT, RUECKFALL_LADEN, RUECKFALL_ENTLADEN, NETZLADEN_1500, NETZLADEN_3000, AUTOMATIK) = SCHRITTE = (
    "netzladen", "sperre_direkt", "rueckfall_laden", "rueckfall_entladen", "netzladen_1500", "netzladen_3000", "automatik")

LADEN_MAX_W = 3000  # Obergrenze für den Schreiber (ganze Zahl)
assert max(HOCH_W) <= LADEN_MAX_W
ZWANG_S = 60  # so lange 500 W laden bzw. entladen (Schritte 1, 3 und 4), höchstens die Dauer aus dem Dialog
HOCH_S = 90  # so lange 1500 und 3000 W, höchstens die Dauer aus dem Dialog
FEIN_S, FEIN_TAKT_S = 20, 2  # Schritt 7: so lange, so oft nur die Leistung lesen
SCHRITT_MIN_S = 60  # darunter liegen keine drei Messungen in der zweiten Hälfte
WERTUNG_MIN = 3  # so viele Messungen braucht ein Urteil
DANACH_S = 60  # so lange messen, nachdem „Automatik offen“ eine stehengebliebene Vorgabe aufhob
ZU_VIEL_W = 500.0  # Sicherung: so viel mehr als befohlen (oder als ohne Befehl) ist zu viel
LAEUFT_W = 100.0  # ab hier lädt bzw. entlädt der Akku erkennbar
GEFOLGT_W = 0.5 * SG.LEISTUNG_W  # ab hier lädt bzw. entlädt er erkennbar auf Befehl
HAELT_STREUT_W = 100.0  # so viel streut „Entladen 500 W“ höchstens über Minuten
BEZUG = 0.5  # Netzladen: mindestens so viel vom Befehl muss aus dem Netz kommen
WIRKT_SOFORT, LAEDT_WEITER, NICHT_GEGENGEPRUEFT = "wirkt_sofort", "laedt_weiter", "nicht_gegengeprueft"
MEHR_FOLGTE_NICHT = "mehr_folgte_nicht"

BEFOHLEN_W: dict[str, int] = {  # minus = laden, plus = entladen
    NETZLADEN: -SG.LEISTUNG_W, RUECKFALL_LADEN: -SG.LEISTUNG_W, RUECKFALL_ENTLADEN: SG.LEISTUNG_W,
    NETZLADEN_1500: -HOCH_W[0], NETZLADEN_3000: -HOCH_W[1]}
# Schritt → was er im Speicher belegt: Befehl, Rückfall aus einem Befehl, Befund
BEFEHLE = {NETZLADEN: TE.NETZLADEN, RUECKFALL_ENTLADEN: TE.ENTLADEN, NETZLADEN_1500: TE.NETZLADEN,
           NETZLADEN_3000: TE.NETZLADEN, AUTOMATIK: TE.FREI_ENTLADEN}
RUECKFAELLE = {RUECKFALL_LADEN: TE.NETZLADEN, RUECKFALL_ENTLADEN: TE.ENTLADEN}
BEFUNDE = {SPERRE_DIREKT: "T1"}
LADESCHRITTE_DANACH = (RUECKFALL_LADEN, NETZLADEN_1500, NETZLADEN_3000)  # zeigen, dass der Akku nach T1 noch laden konnte

TEXTE: dict[str, tuple[str, str]] = {
    # Schritte (die übrigen heißen wie in Teil 1)
    SPERRE_DIREKT: ("Entladen sperren direkt nach dem Laden", "Block discharging right after charging"),
    RUECKFALL_LADEN: ("Netzladen 500 W, dann nicht mehr schreiben", "Grid charging 500 W, then no more writing"),
    RUECKFALL_ENTLADEN: ("Entladen 500 W, dann nicht mehr schreiben", "Discharging 500 W, then no more writing"),
    NETZLADEN_1500: ("Netzladen 1500 W", "Grid charging 1500 W"),
    NETZLADEN_3000: ("Netzladen 3000 W", "Grid charging 3000 W"),
    GEMESSEN: ("gemessen", "measured"),
    # Befund T1
    WIRKT_SOFORT: ("der Akku steht sofort", "the battery stops at once"),
    LAEDT_WEITER: ("der Akku lädt trotz des neuen Befehls weiter", "the battery keeps charging despite the new command"),
    "entlaedt": ("der Akku entlädt trotz Sperre", "the battery discharges despite the block"),
    # Gründe, ab hier immer „was war: was zu tun ist“. Vorbedingungen (was hier fehlt, steht in Teil 1):
    "netzladen_noetig": ("Teil 2 braucht das Häkchen „Netzladen ist bei mir erlaubt“: im Dialog „SMA-Gerätetest“ "
                         "setzen, wenn es bei dir erlaubt ist",
                         "part 2 needs the checkbox “Grid charging is allowed for me”: tick it in the “SMA device test” "
                         "dialog if it is allowed for you"),
    "schritt_zu_kurz": ("Teil 2 braucht mindestens 60 s je Schritt: „Dauer je Schritt“ im Dialog „SMA-Gerätetest“ erhöhen",
                        "part 2 needs at least 60 s per step: raise “Duration per step” in the “SMA device test” dialog"),
    "offen_sperrt": ("in Teil 1 stand der Akku mit offenen Grenzen still oder lief höchstens mit 500 W, Teil 2 ließe ihn am "
                     "Ende so zurück: erst Teil 1 wiederholen, und wenn es dabei bleibt, das Protokoll bitte melden",
                     "in part 1 the battery stood still or ran at 500 W at most with open limits, and part 2 would leave it "
                     "like that at the end: repeat part 1 first, and if it stays that way, please report the log"),
    # Übersprungen
    "hoch_nicht_erlaubt": ("Netzladen mit 1500 und 3000 W ist nicht erlaubt: im Dialog das Häkchen dafür setzen, wenn es "
                           "bei dir erlaubt ist",
                           "grid charging with 1500 and 3000 W is not allowed: tick the box for it in the dialog if it is "
                           "allowed for you"),
    "entladen_nicht_erlaubt": ("Entladen ins Netz ist nicht erlaubt: im Dialog das Häkchen dafür setzen, wenn es bei dir "
                               "erlaubt ist",
                               "discharging to the grid is not allowed: tick the box for it in the dialog if it is allowed "
                               "for you"),
    "kein_rueckfall": ("in Schritt 3 oder 4 galt der Befehl weiter, bis 2.0 ihn aufhob, mehr als 500 W Laden wären dann "
                       "nicht sicher: die Rückfallzeit am Gerät prüfen und Teil 2 wiederholen",
                       "in step 3 or 4 the command stayed in effect until 2.0 ended it, so charging with more than 500 W "
                       "would not be safe: check the fallback time on the device and repeat part 2"),
    "vorher_nicht_gefolgt": ("der Wechselrichter folgte dem Netzladen davor nicht eindeutig: dort nachsehen und Teil 2 "
                             "wiederholen",
                             "the inverter did not clearly follow the grid charging before: look there and repeat part 2"),
    # Nicht prüfbar
    "keine_messung": ("in der gewerteten Zeit kam keine Messung an: Netzwerk zum Wechselrichter prüfen und Teil 2 "
                      "wiederholen",
                      "no reading arrived in the time that counts: check the network to the inverter and repeat part 2"),
    "zu_wenig_messungen": ("weniger als drei Messungen in der gewerteten Zeit: Netzwerk zum Wechselrichter prüfen und Teil "
                           "2 wiederholen",
                           "fewer than three readings in the time that counts: check the network to the inverter and repeat "
                           "part 2"),
    "lud_nicht": ("der Akku lud vorher nicht wie befohlen: beim Schritt „Netzladen 500 W“ nachsehen und Teil 2 wiederholen",
                  "the battery was not charging as commanded before: look at the step “Grid charging 500 W” and repeat part "
                  "2"),
    "akku_begrenzt": ("der Akku lud, aber mit weniger als befohlen, vielleicht begrenzt er selbst: Teil 2 mit wärmerem Akku "
                      "oder bei 30 bis 60 % Ladestand wiederholen",
                      "the battery was charging, but with less than commanded, maybe it is limiting itself: repeat part 2 "
                      "with a warmer battery or at 30 to 60 % state of charge"),
    "kein_bezug": ("der Akku lud, aber der Wechselrichter bezog dafür zu wenig aus dem Netz, das war wohl die Sonne: Teil 2 "
                   "abends ohne Sonne wiederholen",
                   "the battery was charging, but the inverter took too little from the grid for that, so it was probably "
                   "the sun: repeat part 2 in the evening without sun"),
    MEHR_FOLGTE_NICHT: ("der Wechselrichter folgte 1500 W nicht, dann war das Laden mit 500 W vielleicht nur die Sonne: "
                        "Teil 2 abends ohne Sonne wiederholen",
                        "the inverter did not follow 1500 W, so charging with 500 W may just have been the sun: repeat "
                        "part 2 in the evening without sun"),
    NICHT_GEGENGEPRUEFT: ("der Akku lud danach nicht noch einmal auf Befehl, er kann auch von sich aus aufgehört haben: "
                          "Teil 2 bei 30 bis 60 % Ladestand ganz durchlaufen lassen",
                          "the battery did not charge on command again afterwards, so it may have stopped on its own: let "
                          "part 2 run to the end at 30 to 60 % state of charge"),
    "wechsel_zu_spaet": ("der Akku hörte erst später auf zu laden, nicht gleich nach dem Schreiben, vielleicht aus einem "
                         "anderen Grund: Teil 2 bei 30 bis 60 % Ladestand wiederholen",
                         "the battery stopped charging only later, not right after the write, maybe for another reason: "
                         "repeat part 2 at 30 to 60 % state of charge"),
    "zu_frueh": ("der Akku regelte schon lange vor der eingestellten Rückfallzeit wieder selbst, das kann auch an der Last "
                 "oder einem anderen Programm liegen: die Rückfallzeit im Dialog mit der am Gerät vergleichen und Teil 2 "
                 "wiederholen",
                 "the battery was regulating itself again long before the fallback time that is set, which may also be due "
                 "to the load or another program: compare the fallback time in the dialog with the one on the device and "
                 "repeat part 2"),
    "regelte_sofort": ("der Akku regelte gleich nach dem letzten Schreiben wieder selbst, die 500 W davor waren dann "
                       "vielleicht nur der Verbrauch im Haus: Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch "
                       "wiederholen",
                       "the battery was regulating itself right after the last write, so the 500 W before may have been "
                       "just the consumption in the house: repeat part 2 with a steady consumption of at least 1 kW"),
    "widerspricht_sich": ("nach dem Laden und nach dem Entladen verhielt sich der Wechselrichter verschieden, vielleicht "
                          "schrieb ein anderes Programm: es abschalten und Teil 2 wiederholen",
                          "after charging and after discharging the inverter behaved differently, maybe another program was "
                          "writing: switch it off and repeat part 2"),
    "wie_grenze": ("der Akku entlud auch ohne Befehl, eine bloße Grenze von 500 W sähe genauso aus (in Teil 2 ist das immer "
                   "so): Teil 1 tagsüber bei Sonne oder mit weniger als 200 W Verbrauch wiederholen",
                   "the battery discharged without a command too, a mere 500 W limit would look the same (this is always "
                   "the case in part 2): repeat part 1 during the day with sun or with less than 200 W of consumption"),
    "neben_befehl": ("die Akku-Leistung lag nur in der Nähe von 500 W, das kann auch der Verbrauch im Haus gewesen sein: "
                     "Teil 2 mit gleichmäßig mindestens 1 kW Verbrauch wiederholen",
                     "battery power was only near 500 W, which may also have been the consumption in the house: repeat part "
                     "2 with a steady consumption of at least 1 kW"),
    "gefallen": ("die Akku-Leistung blieb unter 650 W, vielleicht fehlte nur die Last: Teil 2 mit gleichmäßig mindestens 1 "
                 "kW Verbrauch wiederholen",
                 "battery power stayed below 650 W, maybe there was just no load: repeat part 2 with a steady consumption "
                 "of at least 1 kW"),
    "laedt": ("der Akku lud im Schritt, das war die Sonne und nicht der Befehl: Teil 2 abends ohne Sonne wiederholen",
              "the battery was charging during the step, which was the sun and not the command: repeat part 2 in the "
              "evening without sun"),
    "haelt_noch": ("der Wechselrichter hält noch den letzten Ladebefehl: im Portal nachsehen, ob der Akku nach der "
                   "Rückfallzeit aufhört zu laden, und das Protokoll bitte melden",
                   "the inverter still holds the last charging command: check in the portal whether the battery stops "
                   "charging after the fallback time, and please report the log"),
    "unklar": ("die Akku-Leistung lässt keinen klaren Schluss zu: Teil 2 abends mit gleichmäßig mindestens 1 kW Verbrauch "
               "wiederholen",
               "battery power does not allow a clear conclusion: repeat part 2 in the evening with a steady consumption of "
               "at least 1 kW"),
    "ohne_ac": ("die AC-Leistung (30775) war nicht lesbar, das Urteil kommt nur aus der Akku-Leistung: Teil 2 abends ohne "
                "Sonne laufen lassen",
                "the AC power (30775) could not be read, the verdict comes from battery power alone: run part 2 in the "
                "evening without sun"),
    # Abbruch
    "last_klein": ("der Akku entlud vor dem Test mit weniger als 800 W: abends ohne Sonne einen Verbraucher mit mindestens "
                   "1 kW einschalten, der durchläuft, z. B. einen Heizlüfter ohne Thermostat (Backofen und Kochfeld "
                   "schalten sich zwischendurch ab), und neu starten",
                   "the battery was discharging with less than 800 W before the test: in the evening without sun, switch on "
                   "an appliance of at least 1 kW that runs without a break, e.g. a fan heater without a thermostat (an "
                   "oven or a hob switches itself off in between), and start again"),
    "leistung_zu_hoch": ("die Akku-Leistung lag zweimal hintereinander mehr als 500 W über dem Erwarteten: das Protokoll "
                         "bitte melden",
                         "battery power was more than 500 W above what was expected twice in a row: please report the log"),
    # Ob Abwarten genügt oder nur Zurückstellen von Hand hilft, sagt der Schlusssatz im Logbuch (``MitSpeicher.BLEIBT``)
}


def text(code: str, sp: str | bool = True) -> str:
    return sprachen.satz(TEXTE[code], __name__, sp) if code in TEXTE else SG.text(code, sp)


# ---- Vor dem Lauf und währenddessen ----------------------------------------------------------------------------------


def vorbedingungen(gruende: list[str], *, netzladen: bool, schritt_s: float | None = None,
                   offen_sperrt: bool = False) -> list[str]:
    """Gründe von Teil 1 und dazu die von Teil 2 (leer = darf starten). ``offen_sperrt``: siehe die Funktion."""
    return [*gruende, *([] if netzladen else ["netzladen_noetig"]),
            *(["schritt_zu_kurz"] if schritt_s is not None and schritt_s < SCHRITT_MIN_S else []),
            *(["offen_sperrt"] if offen_sperrt else [])]


def offen_sperrt(daten: dict[str, Any], rahmen: TE.Rahmen | None) -> bool:
    """Stand der Akku in Teil 1 mit offenen Grenzen? Dann ließe Teil 2 ihn am Ende gesperrt zurück und darf nicht starten.

    Es zählt das jüngste Urteil über „offen“, egal in welche Richtung. Was Teil 2 selbst so maß, sperrt nicht: Ein „folgt“
    aus Teil 1 ersetzt es nicht, und so käme niemand mehr heraus."""
    if rahmen is None or not TE.passt(daten, rahmen):
        return False
    urteile = [(z["datum"], z["urteil"] == FOLGT_NICHT and z["grund"] in ("offen_null", "offen_klein") and z["teil"] == 1)
               for z in TE.uebersicht(daten, rahmen.hersteller)
               if z.get("befehl") in (TE.FREI_LADEN, TE.FREI_ENTLADEN) and z["gilt"] and z["urteil"] in (FOLGT, FOLGT_NICHT)]
    return max(urteile, default=("", False))[1]


def zu_hoch(schritt: str, w: float | None, vorlauf_w: float | None) -> bool:
    """Eine Messung, die der Befehl nicht erklärt: in seiner Richtung um mehr als ``ZU_VIEL_W`` über dem Befehl und über
    der Leistung ohne Befehl (Vorlauf). So bricht ein Wechselrichter, der gar nicht folgt, den Lauf nicht ab.

    In der stillen Zeit von Schritt 4 gilt das nicht: Nach dem Rückfall entlädt der Akku, was das Haus braucht."""
    befohlen = BEFOHLEN_W.get(schritt, 0)
    if w is None or not befohlen:
        return False
    richtung = 1 if befohlen > 0 else -1
    return richtung * w > max(abs(befohlen), richtung * (vorlauf_w or 0.0)) + ZU_VIEL_W


def _regelte_sofort(still: Messungen) -> bool:
    """Drei Messungen hintereinander ab ``REGELT_W``, bevor zwei nahe am Befehl lagen: „Entladen 500 W“ galt da schon nicht
    mehr, und ein späterer Sprung auf diese Leistung ist kein Rückfall."""
    gehalten = folge = 0
    for _t, w in still:
        if w is None:
            continue
        folge = folge + 1 if w >= REGELT_W else 0
        gehalten += GEFOLGT_W <= w < REGELT_W
        if folge == 3 or gehalten >= 2:
            return gehalten < 2
    return False


def _rueckfall_aus_entladen(still: Messungen) -> float | None:
    """Wie ``SG.rueckfall_zeit``, aber aus „Entladen 500 W“ heraus: erst mindestens zwei Messungen nahe am Befehl, dann drei
    hintereinander ab ``REGELT_W``."""
    if _regelte_sofort(still):
        return None
    gehalten, folge = 0, []
    for t, w in still:
        if w is None:
            continue
        if gehalten >= 2 and w >= REGELT_W:
            folge.append(t)
            if len(folge) == 3:
                return folge[0]
        else:
            gehalten, folge = gehalten + (GEFOLGT_W <= w < REGELT_W), []
    return None


# ---- Plan und Urteile ------------------------------------------------------------------------------------------------


@dataclass
class Schritt:
    """Was ein Schritt tut. ``satz``: Register → Wert, ``dauer_s`` lang in jeder Runde geschrieben (``einmal``: nur in der
    ersten); ``still_s``: danach höchstens so lange nichts schreiben, bis ``Ablauf.zurueckgefallen`` etwas liefert;
    ``fein_s``: am Anfang so lange alle ``FEIN_TAKT_S`` nur die Leistung lesen (zählt zu ``dauer_s``).
    ``ergebnis``/``grund`` gesetzt: Er läuft nicht."""

    name: str
    satz: dict[int, int]
    dauer_s: float
    einmal: bool = False
    still_s: float = 0.0
    fein_s: float = 0.0
    ergebnis: str | None = None
    grund: str | None = None


def _satz(name: str) -> dict[int, int]:
    frei, p = (0, FREI_W), BEFOHLEN_W.get(name, 0)
    if name == AUTOMATIK:
        return dict(SG.AUTOMATIK_OFFEN)
    if name == SPERRE_DIREKT:
        return satz_bauen(ART_AUTOMATIK, frei, (0, 0))
    if p > 0:
        return satz_bauen(ART_ENTLADEN, frei, (p, p))
    return satz_bauen(ART_LADEN, (-p, -p), frei, LADEN_MAX_W)


def _urteil_laden(p: float, m: float) -> tuple[str, str | None]:
    """Laden mit ``p`` W (Betrag); ``m`` = gemessen, minus = laden."""
    unten, oben = (0.5 * p, 1.6 * p) if p <= SG.LEISTUNG_W else (0.7 * p, 1.2 * p + TOL_W)
    if unten <= -m <= oben:
        return FOLGT, None
    if -m > oben or -m < 0.2 * p:
        return FOLGT_NICHT, None
    return NICHT_PRUEFBAR, "akku_begrenzt"


def _werte(messungen: Messungen, ab_s: float = 0.0) -> list[float]:
    """Was ab ``ab_s`` gemessen wurde."""
    return [w for t, w in messungen if t >= ab_s and w is not None]


def _nachtraege(eintraege: Mapping[str, Mapping[str, Any]], zu_ende: bool) -> dict[str, dict[str, Any]]:
    """Was spätere Schritte an früheren Urteilen ändern: Schritt → neue Felder. ``zu_ende``: Es kommt kein Schritt mehr."""
    def ist(name: str, feld: str, wert: str) -> bool:
        return eintraege.get(name, {}).get(feld) == wert

    aus: dict[str, dict[str, Any]] = {}
    if ist(NETZLADEN_1500, "ergebnis", FOLGT_NICHT):
        aus = {n: {"ergebnis": NICHT_PRUEFBAR, "grund": MEHR_FOLGTE_NICHT, "zuerst": FOLGT}
               for n in (NETZLADEN, RUECKFALL_LADEN) if ist(n, "ergebnis", FOLGT)}
        if ist(RUECKFALL_LADEN, "rueckfall", TE.FAELLT_ZURUECK):
            aus.setdefault(RUECKFALL_LADEN, {})["rueckfall"] = TE.NICHT_GEMESSEN
        if ist(SPERRE_DIREKT, "code", LAEDT_WEITER):
            aus[SPERRE_DIREKT] = {"ergebnis": NICHT_PRUEFBAR, "grund": MEHR_FOLGTE_NICHT, "code": None,
                                  "zuerst": LAEDT_WEITER}
    if ist(SPERRE_DIREKT, "code", WIRKT_SOFORT) and (aus or zu_ende):
        danach = [n for n in LADESCHRITTE_DANACH if eintraege.get(n, {}).get("mittel_w") is not None]
        lud = any(ist(n, "ergebnis", FOLGT) for n in danach if n not in aus)
        if not lud and (danach or not ist(AUTOMATIK, "ergebnis", FOLGT)):
            aus[SPERRE_DIREKT] = {"ergebnis": NICHT_PRUEFBAR, "grund": NICHT_GEGENGEPRUEFT, "code": None,
                                  "zuerst": WIRKT_SOFORT}
    for n, anderer in ((RUECKFALL_LADEN, RUECKFALL_ENTLADEN), (RUECKFALL_ENTLADEN, RUECKFALL_LADEN)):
        if ist(n, "rueckfall", TE.FAELLT_ZURUECK) and ist(anderer, "rueckfall", TE.FAELLT_NICHT_ZURUECK):
            aus.setdefault(n, {}).update(rueckfall=TE.NICHT_GEMESSEN, grund="widerspricht_sich")
    return aus


class Ablauf:
    """Ein Lauf von Teil 2: Was der nächste Schritt schreibt, hängt davon ab, was die Schritte davor ergaben."""

    def __init__(self, vorlauf_w: float, *, schritt_s: float, rueckfall_s: float, hoch: bool, entladen: bool) -> None:
        self.vorlauf_w, self.schritt_s, self.rueckfall_s = vorlauf_w, schritt_s, rueckfall_s
        self.hoch, self.entladen = hoch, entladen
        self.eintraege: dict[str, dict[str, Any]] = {}

    def _folgte(self, name: str) -> bool:
        return self.eintraege.get(name, {}).get("ergebnis") == FOLGT

    def _plan(self, name: str) -> Schritt:
        """Der Schritt, falls er läuft."""
        if name not in SCHRITTE:
            raise ValueError(name)
        s = Schritt(name, _satz(name), float(self.schritt_s))
        if name in (NETZLADEN, *RUECKFAELLE):
            s.dauer_s = float(min(ZWANG_S, self.schritt_s))
        if name in RUECKFAELLE:
            s.still_s = float(self.rueckfall_s + SG.NACHLAUF_S)
        if name in (NETZLADEN_1500, NETZLADEN_3000):
            s.dauer_s = float(min(HOCH_S, self.schritt_s))
        if name == AUTOMATIK:
            s.einmal, s.fein_s = True, float(min(FEIN_S, self.schritt_s))
        return s

    def _hindernis(self, name: str) -> tuple[str, str] | None:
        """Warum der Schritt nicht läuft → (Ergebnis, Grund)."""
        if name == SPERRE_DIREKT and not self._folgte(NETZLADEN):
            return NICHT_PRUEFBAR, "lud_nicht"
        if name == RUECKFALL_ENTLADEN and not self.entladen:
            return UEBERSPRUNGEN, "entladen_nicht_erlaubt"
        if name in (NETZLADEN_1500, NETZLADEN_3000):
            if not self.hoch:
                return UEBERSPRUNGEN, "hoch_nicht_erlaubt"
            if any(self.eintraege.get(n, {}).get("rueckfall") == TE.FAELLT_NICHT_ZURUECK for n in RUECKFAELLE):
                return UEBERSPRUNGEN, "kein_rueckfall"
            if not self._folgte(NETZLADEN) or (name == NETZLADEN_3000 and not self._folgte(NETZLADEN_1500)):
                return UEBERSPRUNGEN, "vorher_nicht_gefolgt"
        return None

    def schritt(self, name: str) -> Schritt:
        """Der nächste Schritt nach dem Stand der bisherigen Einträge."""
        if (h := self._hindernis(name)) is not None:
            return Schritt(name, {}, 0.0, ergebnis=h[0], grund=h[1])
        return self._plan(name)

    def _eintrag(self, name: str, ergebnis: str, grund: str | None, **mehr: Any) -> dict[str, Any]:
        e: dict[str, Any] = {"schritt": name, "ergebnis": ergebnis, "grund": grund}
        if name in BEFEHLE:
            e["befehl"] = BEFEHLE[name]
        if name in BEFOHLEN_W:
            e["befohlen_w"] = BEFOHLEN_W[name]
        if name in BEFUNDE:
            e["befund"] = BEFUNDE[name]
        if name in RUECKFAELLE:
            e["rueckfall"] = TE.NICHT_GEMESSEN
        e.update(mehr)
        self.eintraege[name] = e
        return e

    def ohne(self, s: Schritt) -> dict[str, Any]:
        """Eintrag eines Schritts, der nicht läuft."""
        return self._eintrag(s.name, s.ergebnis or NICHT_PRUEFBAR, s.grund)

    def zurueckgefallen(self, name: str, still: Messungen) -> float | None:
        """Schritte 3 und 4: Sekunden seit Beginn der stillen Zeit, bis der Akku wieder entlud, wie das Haus es braucht."""
        return SG.rueckfall_zeit(still) if name == RUECKFALL_LADEN else _rueckfall_aus_entladen(still)

    def regelte_sofort(self, name: str, still: Messungen) -> bool:
        """Schritt 4: Er regelte schon am Anfang der stillen Zeit selbst. Auf einen Rückfall zu warten bringt dann nichts."""
        return name == RUECKFALL_ENTLADEN and _regelte_sofort(still)

    def nachtrag(self) -> list[str]:
        """Nach jedem Schritt fragen: Einträge, deren Urteil jetzt nicht mehr gilt, sind danach geändert (``zuerst`` = was
        vorher da stand). → ihre Namen."""
        neu = _nachtraege(self.eintraege, zu_ende=AUTOMATIK in self.eintraege)
        for name, felder in neu.items():
            self.eintraege[name].update(felder)
        return list(neu)

    def auswerten(self, name: str, messungen: Messungen, *, still: Messungen | None = None, seit_s: float = 0.0,
                  danach: Messungen | None = None, fein: Messungen | None = None,
                  ac_w: Sequence[float | None] | None = None) -> dict[str, Any]:
        """Eintrag eines Schritts, der lief. Zeiten je Liste ab ihrem eigenen Beginn, bei Schritt 7 ab dem Beginn des
        Schritts. ``messungen``: solange er schrieb; ``still``: danach ohne Schreiben; ``seit_s``: Sekunden zwischen dem Ende
        des letzten Schreibens und dem Beginn von ``still``; ``danach``: nachdem „Automatik offen“ die stehengebliebene
        Vorgabe aufhob (None = nicht nötig); ``fein``: die ersten Sekunden von Schritt 7; ``ac_w``: AC-Leistung zu jeder
        Zeile von ``messungen`` (minus = Bezug), nur beim Laden gebraucht. Fehlt sie, steht das als ``vermerk`` dabei."""
        s = self._plan(name)
        mehr: dict[str, Any] = {"geschrieben": {str(r): w for r, w in s.satz.items()}, "davor_w": self.vorlauf_w,
                                "messungen": len(messungen)}
        if name == AUTOMATIK:
            anfang = [w for t, w in messungen if t <= FEIN_S] if fein is None else [w for _t, w in fein]
            anfang = [w for w in anfang if w is not None]
            if anfang:
                mehr["spitze_w"] = max(anfang, key=abs)
            werte = _werte(messungen, FEIN_S)
            if not werte and fein is not None:  # beginnt ``messungen`` erst nach ``fein`` bei 0, zählt alles
                werte = _werte(messungen)
        else:
            werte = _werte(messungen, s.dauer_s / 2)
        m = SG.mitte(werte)
        if len(werte) < WERTUNG_MIN:
            if name in RUECKFAELLE:
                mehr.update(self._rueckfall(name, m, False, still or [], seit_s, danach or []))
            return self._eintrag(name, NICHT_PRUEFBAR, "zu_wenig_messungen" if werte else "keine_messung", **mehr)
        ergebnis, grund = self._urteil(name, m, messungen, mehr, werte)
        if BEFOHLEN_W.get(name, 0) < 0:
            ac = SG.mitte([w for (t, _w), w in zip(messungen, ac_w or ()) if t >= s.dauer_s / 2 and w is not None])
            if ac is None:
                mehr["vermerk"] = "ohne_ac"
            else:
                mehr["ac_w"] = ac
                if ergebnis == FOLGT and ac > BEZUG * BEFOHLEN_W[name]:
                    ergebnis, grund = NICHT_PRUEFBAR, "kein_bezug"
            genug = 0.8 * -BEFOHLEN_W[name]
            if (anlauf := next((t for t, w in messungen if w is not None and -w >= genug), None)) is not None:
                mehr["anlauf_s"] = int(round(anlauf))
        if name in RUECKFAELLE:
            folgte = ergebnis == FOLGT or grund == "wie_grenze"
            mehr.update(self._rueckfall(name, m, folgte, still or [], seit_s, danach or []))
            if mehr.get("zeit_s") is not None and mehr["rueckfall"] == TE.NICHT_GEMESSEN:
                grund = "zu_frueh"
            elif folgte and self.regelte_sofort(name, still or []):
                grund = "regelte_sofort"
        return self._eintrag(name, ergebnis, grund, mittel_w=m, **mehr)

    def _urteil(self, name: str, m: float, messungen: Messungen, mehr: dict[str, Any],
                werte: list[float]) -> tuple[str, str | None]:
        """Median der gewerteten ``werte`` → (Ergebnis, Grund); der Code eines Befunds kommt in ``mehr``."""
        if name == SPERRE_DIREKT:
            return self._urteil_sperre(m, messungen, mehr)
        if name == RUECKFALL_ENTLADEN:
            if not GEFOLGT_W <= m <= 1.6 * SG.LEISTUNG_W:
                return FOLGT_NICHT, None
            if not SG.BELEGT_W[0] <= m <= SG.BELEGT_W[1]:
                return NICHT_PRUEFBAR, "neben_befehl"
            return (NICHT_PRUEFBAR, "wie_grenze") if SG.wie_grenze(self.vorlauf_w) else (FOLGT, None)
        if name == AUTOMATIK:
            if m < -TOL_W:
                lief = [n for n in (NETZLADEN_1500, NETZLADEN_3000) if "geschrieben" in self.eintraege.get(n, {})]
                haelt = bool(lief) and abs(m - BEFOHLEN_W[lief[-1]]) <= 3 * TOL_W
                return (FOLGT_NICHT, "haelt_noch") if haelt else (NICHT_PRUEFBAR, "laedt")
            return SG.urteil(SG.AUTO, self.vorlauf_w, [m], {}, werte)[:2]
        return _urteil_laden(float(-BEFOHLEN_W[name]), m)

    @staticmethod
    def _urteil_sperre(m: float, messungen: Messungen, mehr: dict[str, Any]) -> tuple[str, str | None]:
        """T1: Entladen sperren direkt nach dem Laden."""
        code = (WIRKT_SOFORT if abs(m) <= TOL_W else "entlaedt" if m >= LAEUFT_W
                else LAEDT_WEITER if m <= -GEFOLGT_W else None)
        if code is None:
            return NICHT_PRUEFBAR, "unklar"
        if code == WIRKT_SOFORT and not any(w is not None and w > -LAEUFT_W for _t, w in messungen[:SG.WECHSEL_MESSUNGEN]):
            return NICHT_PRUEFBAR, "wechsel_zu_spaet"
        mehr["code"] = code
        return GEMESSEN, None

    def _rueckfall(self, name: str, m: float | None, folgte: bool, still: Messungen, seit_s: float,
                   danach: Messungen) -> dict[str, Any]:
        """Hörte der Wechselrichter von selbst auf? Das ist nur gemessen, wenn er dem Befehl davor folgte. Zu früh heißt
        „nicht gemessen“, die Zeit steht trotzdem dabei.

        Dass er **nicht** aufhörte, gilt auch ohne „folgt“: beim Laden, sobald er beim Schreiben oder danach lud. Beim
        Entladen muss er bis zum Schluss fest auf rund 500 W liegen, denn wenig Verbrauch im Haus sieht ähnlich aus."""
        if (t := self.zurueckgefallen(name, still)) is not None:
            if not folgte:
                return {}
            t += seit_s
            return {"rueckfall": TE.NICHT_GEMESSEN if t < SG.ZU_FRUEH * self.rueckfall_s else TE.FAELLT_ZURUECK,
                    "zeit_s": int(round(t))}
        if self.regelte_sofort(name, still):
            return {}
        werte, d = _werte(still), SG.mitte(_werte(danach, DANACH_S / 2))
        if not werte or d is None:
            return {}
        ende = werte[len(werte) // 2:]
        if name == RUECKFALL_LADEN:
            bleibt = d >= LAEUFT_W and min(m or 0.0, SG.mitte(werte)) <= -GEFOLGT_W
        else:
            bleibt = d >= REGELT_W and len(ende) >= WERTUNG_MIN and SG.liegt_fest(ende, HAELT_STREUT_W)
        return {"rueckfall": TE.FAELLT_NICHT_ZURUECK} if bleibt else {}


# ---- Vom Protokoll zum Speicher --------------------------------------------------------------------------------------


def ergebnisse(protokoll: Sequence[dict[str, Any]], vorher: dict[str, Any]) -> TE.Lauf:
    """Protokoll eines Laufs → was davon in den Speicher geht. Bei einem Abbruch zählt der laufende Schritt, wenn er noch
    keinen eigenen Eintrag hat; sein Rückfall ist dann immer „nicht gemessen“ und sein Befund „nicht prüfbar“.

    Schritt 3 belegt nur den Rückfall, „Netzladen 500 W“ kommt aus Schritt 1. Einzige Ausnahme: Er endet, weil das Gerät
    500 W ablehnt oder mit viel mehr lädt. Sonst bliebe das „folgt“ aus Schritt 1 stehen.

    ``_nachtraege`` gelten auch hier: Endete der Lauf vorher, stehen sie noch nicht im Protokoll."""
    eigene = {e["schritt"]: e for e in protokoll if e.get("schritt") in SCHRITTE and e.get("ergebnis") != SG.ABGEBROCHEN}
    letzter = protokoll[-1] if protokoll else {}
    if letzter.get("grund") == "leistung_zu_hoch" and letzter.get("schritt") == NETZLADEN_1500:  # auch das ist „folgt nicht“
        eigene.setdefault(NETZLADEN_1500, {"ergebnis": FOLGT_NICHT})
    neu = _nachtraege(eigene, zu_ende=True)
    protokoll = [{**e, **neu.get(e.get("schritt"), {})} if e.get("ergebnis") != SG.ABGEBROCHEN else e for e in protokoll]
    aus: list[TE.Ergebnis] = []
    rueckfaelle: list[TE.Rueckfall] = []
    befunde: list[TE.Befund] = []
    da = {e.get("schritt") for e in protokoll if e.get("ergebnis") != SG.ABGEBROCHEN}
    for e in protokoll:
        name, urteil, grund = e.get("schritt"), e.get("ergebnis"), e.get("grund")
        if abbruch := urteil == SG.ABGEBROCHEN:
            if name in da:
                continue
            urteil = TE.abbruch_urteil(str(grund), e.get("ausnahme"))
        if name in BEFUNDE:
            code = e.get("code") if urteil == GEMESSEN else None
            befunde.append(TE.Befund(BEFUNDE[name], code or TE.NICHT_PRUEFBAR))
        if name in RUECKFAELLE:
            gemessen = (None if abbruch else e.get("rueckfall")) or TE.NICHT_GEMESSEN
            rueckfaelle.append(TE.Rueckfall(RUECKFAELLE[name], gemessen,
                                            e.get("zeit_s") if gemessen == TE.FAELLT_ZURUECK else None))
        befehl = BEFEHLE.get(name)
        if abbruch and name == RUECKFALL_LADEN and urteil == FOLGT_NICHT:
            befehl = TE.NETZLADEN
        if befehl is not None:
            aus.append(TE.Ergebnis(befehl, urteil, grund, abs(BEFOHLEN_W.get(name, 0)), e.get("mittel_w")))
    return TE.Lauf(2, tuple(aus), tuple(rueckfaelle), tuple(befunde))


__all__ = ["LAST_MIN_W", "last_reicht", "regelt_seit"]  # für den Ablauf in Home Assistant weitergereicht
