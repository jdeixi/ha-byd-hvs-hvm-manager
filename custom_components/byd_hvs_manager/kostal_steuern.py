"""Kostal Plenticore plus G1 steuern: Freigabe und Regeln einer Runde – ohne Home Assistant, **ohne Verbindung**.

``freigabe`` sagt, ob und welche Befehle 2.0 an diesem Gerät geben darf: nur, was der Gerätetest an ihm belegt hat.
``Regeln`` sagt der Zustandsmaschine (``steuern_kern.Takt``), was ein Befehl schreibt, wann er nicht beginnen darf oder enden
muss und ob der Akku folgt. Geschrieben wird hier nichts.

- **Laden/Entladen:** Sollwert 1034 (minus = laden) und beide Grenzen offen. **Sperren:** nur 1038/1040, nie 1034. 1042
  (Mindest-Ladestand) wird nur gelesen.
- **„Offen“** ist der Wert aus dem Gerätetest, nie ein eben gelesener: Mitten in einer Sperre läse 2.0 die eigene 0.
- **Sperren brauchen den Befund A4** (eine Grenze wirkt auch nach einem Sollwert). Wacht stattdessen der alte Sollwert auf,
  steht der Akku genauso bei 0 W, lädt dann aber auch nicht mehr aus der Sonne.
- **Vom Laden/Entladen direkt auf eine Sperre** (ohne Pause) nur, wenn der Sollwert dabei sofort weg ist (Befund A1).
  Läuft er erst nach der Wartezeit ab, lüde der Akku so lange weiter mit bis zu 3000 W aus dem Netz.
- **Widerspruch im Speicher:** Der neuere Eintrag zählt (``der_neuere``), bei gleichem Datum der ungünstigere. Sonst gäbe ein
  alter Befund frei, den ein neuer Lauf widerlegt, oder ein alter sperrte für immer.
- **Gründe:** „nie gemessen“ (``…unbelegt``, ``nicht_belegt…``) und „im Gerätetest anders getan“ (``…widerlegt``) sind zwei
  verschiedene. Jeder nennt den Teil des Gerätetests, der genau das misst: Einen anderen drückte man vergeblich.
- **Generation:** Ein G1 nennt sich „PLENTICORE plus“, mit oder ohne Leistungsklasse. Ob ein G2 denselben Text liefert, ist
  nicht bekannt; darum zählt auch die MC-Version (G1: 01.xx, G2: 02.xx).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import datetime
import math
import re
from typing import Any

from . import sprachen
from . import steuern_kern as SK
from . import testergebnisse as TE
from . import vollladen_wr_kern as VW
from .const import CONF_KT_WARTEZEIT
from .kostal_lesen import BESTANDEN, STEUERUNG_MODBUS, wortfolge_geprueft
from .kostal_schreiben import ENTLADE_MAX, GRENZE_MAX_W, LADE_MAX, SOLLWERT, SOLLWERT_DECKEL_W, SOLLWERT_MAX_W
from .wr_befehle import MODI

SPERREN = (SK.ENTLADEN_SPERREN, SK.LADEN_SPERREN)
BEFEHL = {SK.LADEN: TE.NETZLADEN, SK.ENTLADEN: TE.ENTLADEN, SK.ENTLADEN_SPERREN: TE.ENTLADEN_SPERREN,
          SK.LADEN_SPERREN: TE.LADEN_SPERREN}  # Modus → Befehl im Speicher der Testergebnisse
GRENZ_MODI = tuple(m for m in MODI if m != SK.AUTO and m not in BEFEHL)
NIE_GEMESSEN = {SK.LADEN: "nicht_belegt_laden", SK.ENTLADEN: "nicht_belegt_entladen", SK.ENTLADEN_SPERREN: "nicht_belegt",
                SK.LADEN_SPERREN: "nicht_belegt_laden_sperren"}  # der Grund nennt, was der Gerätetest dafür braucht

WARTEZEIT_S = (60, 900)  # darunter bräche schon eine verpasste Runde den Befehl ab
PAUSE_PUFFER_S = 60  # so viel länger als die Wartezeit wartet eine Sperre nach einem Sollwert
OFFEN_MIN_W = 3000.0
G1 = re.compile(r"PLENTICORE plus( \d+([.,]\d+)?)?", re.IGNORECASE)
MC_G1 = "01."

STEHT_W = 50.0  # bis hier steht der Akku
SPERRE_W = 300.0  # so viel in die gesperrte Richtung heißt: Die Sperre wirkt nicht
GLEICH_W = 1.0  # Toleranz beim Zurücklesen

TEXTE: dict[str, tuple[str, str]] = {
    # Freigabe
    "byte_reihenfolge": ("Die Lese-Probe konnte die Zahlen des Kostal nicht sicher lesen. Drücke „Kostal-Lese-Probe "
                         "starten“ noch einmal. Bleibt es so, melde es bitte.",
                         "The read probe could not reliably read the numbers of the Kostal. Press “Start Kostal read "
                         "probe” again. If this stays, please report it."),
    "modell": ("Steuern kann 2.0 nur den Plenticore plus der ersten Generation (G1). Lass das Häkchen „2.0 darf diesen "
               "Akku steuern“ weg, das Lesen geht trotzdem.",
               "2.0 can only control the first-generation Plenticore plus (G1). Leave “2.0 may control this battery” "
               "unticked, reading works anyway."),
    "steuerung_weg": ("Der Kostal lässt sich gerade nicht von außen steuern. Stelle im Web-Portal (meist nur mit "
                      "Installateur-Zugang) die Batteriesteuerung auf „Extern über Protokoll (Modbus TCP)“. Drücke dann "
                      "„Kostal-Lese-Probe starten“.",
                      "The Kostal cannot be controlled from outside right now. Set battery control in the web portal "
                      "(usually needs installer access) to “External via protocol (Modbus TCP)”. Then press “Start Kostal "
                      "read probe”."),
    "wartezeit": ("Die Wartezeit fehlt oder liegt nicht zwischen 60 und 900 Sekunden. Stelle im Web-Portal des Kostal einen "
                  "Wert in diesem Bereich ein. Trag denselben Wert im Dialog „Kostal-Gerätetest“ bei „Wartezeit der externen Steuerung“ ein.",
                  "The timeout is missing or not between 60 and 900 seconds. Set a value in this range in the web portal of "
                  "the Kostal. Enter the same value in the dialog “Kostal device test” at “Timeout of the external control”."),
    "ui_fehlt": ("Die UI-Version des Kostal fehlt. Trag sie im Dialog „Kostal-Gerätetest“ bei „Version der Oberfläche "
                 "(UI) aus dem Web-Portal“ ein.",
                 "The UI version of the Kostal is missing. Enter it in the dialog “Kostal device test” at “Version of the "
                 "user interface (UI) from the web portal”."),
    "beenden_unbelegt": ("Der Gerätetest hat nicht gezeigt, dass der Kostal nach dem Beenden den Akku wieder selbst "
                         "regelt. Drücke „Kostal-Gerätetest Teil 2 starten“.",
                         "The device test has not shown that the Kostal controls the battery by itself again after "
                         "control ends. Press “Start Kostal device test part 2”."),
    "beenden_widerlegt": ("Im Gerätetest hat der Kostal nach dem Beenden den Akku nicht wieder selbst geregelt. Willst du "
                          "es noch einmal prüfen, drücke „Kostal-Gerätetest Teil 2 starten“.",
                          "In the device test the Kostal did not control the battery by itself again after control ended. "
                          "If you want to check it again, press “Start Kostal device test part 2”."),
    "offen_fehlt": ("Aus dem Gerätetest fehlt, mit wie viel Leistung der Akku höchstens lädt und entlädt. Drücke "
                    "„Kostal-Gerätetest starten“.",
                    "The device test has not recorded how much power the battery charges and discharges with at most. "
                    "Press “Start Kostal device test”."),
    "offen_ausserhalb": ("Im Gerätetest lag die höchste Leistung des Akkus unter 3000 W oder über 20000 W. Damit kann 2.0 "
                         "den Kostal nicht steuern, bitte melde es.",
                         "In the device test the highest power of the battery was below 3000 W or above 20000 W. 2.0 cannot "
                         "control the Kostal with that, please report it."),
    # Gründe je Modus
    "netz_nicht_erlaubt": ("Das Häkchen „Netzladen und Entladen ins Netz sind bei mir erlaubt“ fehlt. Setze es im Dialog "
                           "„Kostal steuern“, wenn es stimmt.",
                           "The tick “Grid charging and discharging to the grid are allowed for me” is missing. Set it in "
                           "the dialog “Control Kostal” if it is true."),
    "grenze_unbelegt": ("Der Gerätetest hat nicht gezeigt, dass eine Sperre auch gleich nach dem Laden oder Entladen "
                        "wirkt. Drücke „Kostal-Gerätetest Teil 2 starten“.",
                        "The device test has not shown that a block also works right after charging or discharging. Press "
                        "“Start Kostal device test part 2”."),
    "grenze_widerlegt": ("Im Gerätetest hat eine Sperre gleich nach dem Laden oder Entladen nicht gewirkt. Willst du es "
                         "noch einmal prüfen, drücke „Kostal-Gerätetest Teil 2 starten“.",
                         "In the device test a block did not work right after charging or discharging. If you want to check "
                         "it again, press “Start Kostal device test part 2”."),
    "nicht_belegt_entladen": ("Der Gerätetest hat noch nicht gezeigt, dass dieser Befehl wirkt. Er prüft ihn nur, wenn der "
                              "Ladestand mindestens 10 Punkte über dem Mindest-Ladestand liegt. Drücke dann "
                              "„Kostal-Gerätetest starten“.",
                              "The device test has not shown yet that this command works. It only checks it if the state of "
                              "charge is at least 10 points above the minimum. Then press “Start Kostal device test”."),
    # Endgründe
    "steuerung_weg_ende": ("Der Kostal hört nicht mehr auf 2.0. Stelle im Web-Portal (meist nur mit Installateur-Zugang) "
                           "die Batteriesteuerung auf „Extern über Protokoll (Modbus TCP)“. Stelle danach in Home "
                           "Assistant „Akku-Modus“ und „Kostal Speicher-Steuermodus“ auf „Automatik“.",
                           "The Kostal no longer listens to 2.0. Set battery control in the web portal (usually needs "
                           "installer access) to “External via protocol (Modbus TCP)”. Then set “Battery mode” and “Kostal "
                           "storage control mode” to “Automatic” in Home Assistant."),
    "soc_unten": ("Der Ladestand ist zu nah am Mindest-Ladestand des Kostal. Stelle „Akku-Modus“ und „Kostal "
                  "Speicher-Steuermodus“ auf „Automatik“ und warte, bis der Akku voller ist.",
                  "The state of charge is too close to the minimum of the Kostal. Set “Battery mode” and “Kostal storage "
                  "control mode” to “Automatic” and wait until the battery is fuller."),
    # Dasselbe ohne Aufforderung (siehe ``steuern_kern.TEXTE``)
    "steuerung_weg_nur_grund": ("Der Kostal hörte nicht mehr auf 2.0.", "The Kostal no longer listened to 2.0."),
    "soc_unten_nur_grund": ("Der Ladestand war zu nah am Mindest-Ladestand des Kostal.",
                            "The state of charge was too close to the minimum of the Kostal."),
}


def text(code: str | None, sprache: str | bool | None = True, ende: bool = False, nur_grund: bool = False) -> str:
    """Grund oder Endcode als Text; was für alle Hersteller gilt, steht in ``steuern_kern``. ``sprache``: die von Home
    Assistant, True/False = Deutsch/Englisch. ``ende``: Der Code hat einen Befehl beendet (``Takt.grund``) und ist nicht der
    Grund, warum 2.0 nicht steuern darf. ``nur_grund``: ein Ende ohne die Aufforderung, was zu tun ist. So zeigt es der
    Sensor, sobald nichts mehr gesperrt ist: ``text(takt.grund, sprache, ende=True, nur_grund=takt.sperre is None)``. Ohne
    Code (noch kein Ende, oder ein Befehl läuft) ist er leer."""
    c = welcher_text(TEXTE, code, ende, nur_grund)
    return sprachen.satz(TEXTE[c], __name__, sprache) if c in TEXTE else SK.text(c, sprache, "Kostal")


def welcher_text(eigene: Mapping[str, Any], code: str | None, ende: bool, nur_grund: bool) -> str:
    """Für jeden Hersteller gleich: welcher Eintrag gilt. Er steht in seiner Tabelle (``eigene``) oder in der gemeinsamen."""
    if code is None:
        return ""
    if nur_grund and (f"{code}_nur_grund" in eigene or f"{code}_nur_grund" in SK.TEXTE):
        return f"{code}_nur_grund"
    return f"{code}_ende" if ende and f"{code}_ende" in eigene else code


def zahl(x: Any) -> bool:
    try:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    except OverflowError:  # eine ganze Zahl, die in keine Kommazahl passt
        return False


# ---- Freigabe --------------------------------------------------------------------------------------------------------


def wartezeit(options: Mapping[str, Any]) -> int | None:
    """Wartezeit des Kostal (s) aus dem Dialog des Gerätetests; None = fehlt oder zum Steuern ungeeignet."""
    try:
        s = int(options.get(CONF_KT_WARTEZEIT))
    except (TypeError, ValueError, OverflowError):
        return None
    return s if WARTEZEIT_S[0] <= s <= WARTEZEIT_S[1] else None


def _ist_g1(probe: Mapping[str, Any]) -> bool:
    """Ohne MC-Version entscheidet hier der Name; dann ist der Rahmen unvollständig und nichts freigegeben."""
    mc = (probe.get("werte") or {}).get("mc")
    return G1.fullmatch(str(probe.get("modell") or "").strip()) is not None and (mc is None or str(mc).startswith(MC_G1))


def _offen_ok(offen: tuple[float, float]) -> bool:
    """Sind sie wirklich offen, und nimmt der Schreiber sie an?"""
    return all(OFFEN_MIN_W <= x <= GRENZE_MAX_W for x in offen)


def _neuer(a: str, b: str) -> bool:
    try:
        return datetime.fromisoformat(a) > datetime.fromisoformat(b)
    except (TypeError, ValueError):  # kein Datum, oder nur eines mit Zeitzone
        return False


def der_neuere(eintraege: Iterable[tuple[str, bool]]) -> bool:
    """(Datum, günstig) je Eintrag → Zählt ein günstiger? Nur, wenn er neuer ist als jeder ungünstige."""
    eintraege = list(eintraege)
    dafuer = [datum for datum, guenstig in eintraege if guenstig]
    dagegen = [datum for datum, guenstig in eintraege if not guenstig]
    return any(all(_neuer(a, b) for b in dagegen) for a in dafuer)


def rueckfaelle(daten: dict[str, Any], rahmen: TE.Rahmen, befehle: Iterable[str]) -> list[tuple[str, bool, int | None]]:
    """Was der Gerätetest zum Rückfall aus diesen Befehlen gemessen hat: (Datum, fiel er zurück?, nach so vielen s)."""
    alle = ((b, TE.rueckfall_urteil(daten, rahmen, b)) for b in befehle)
    return [(TE.datum(daten, rahmen, b) or "", urteil == TE.FAELLT_ZURUECK, TE.rueckfall(daten, rahmen, b))
            for b, urteil in alle if urteil not in (None, TE.NICHT_GEMESSEN)]


def _rueckfall_belegt(daten: dict[str, Any], rahmen: TE.Rahmen) -> bool:
    """Übernimmt der Kostal nach einem Sollwert von selbst? Ob es Laden oder Entladen war, ist dafür gleich."""
    return der_neuere((datum, zurueck) for datum, zurueck, _s in rueckfaelle(daten, rahmen, TE.MIT_LEISTUNG))


def _rueckfall_widerlegt(daten: dict[str, Any], rahmen: TE.Rahmen) -> bool:
    """Das neueste Urteil lautet nein. Nie gemessen ist nicht widerlegt."""
    gemessen = rueckfaelle(daten, rahmen, TE.MIT_LEISTUNG)
    return bool(gemessen) and not _rueckfall_belegt(daten, rahmen)


def _beenden(daten: dict[str, Any], rahmen: TE.Rahmen) -> str | None:
    """Regelt der Kostal nach dem Beenden wieder selbst? None = ja, sonst der Grund. Belegt durch A3 (nach dem Loslassen)
    oder A2 (schon bei Sollwert 0; steht der Akku dabei, sagt das nichts dagegen)."""
    a3 = TE.befund(daten, rahmen, "A3")
    eintraege = []
    if TE.befund(daten, rahmen, "A2") == "regelt":
        eintraege.append((TE.datum(daten, rahmen, "A2") or "", True))
    if a3 is not None:
        eintraege.append((TE.datum(daten, rahmen, "A3") or "", a3 == "regelt_selbst"))
    if der_neuere(eintraege):
        return None
    return "beenden_widerlegt" if eintraege else "beenden_unbelegt"


def unbelegt(modus: str, daten: dict[str, Any], rahmen: TE.Rahmen, nur_teil_1: tuple[str, ...]) -> str:
    """Warum ein nicht belegter Befehl gesperrt ist. ``nur_teil_1``: Modi, die Teil 2 des Gerätetests nicht misst."""
    if TE.widerlegt(daten, rahmen, BEFEHL[modus]):
        return "test_widerlegt_teil_1" if modus in nur_teil_1 else "test_widerlegt"
    if modus == SK.LADEN and TE.unklar(daten, rahmen, TE.NETZLADEN):
        return "laden_unklar"
    return NIE_GEMESSEN[modus]


def _gesperrt(modus: str, options: Mapping[str, Any], daten: dict[str, Any], rahmen: TE.Rahmen | None) -> str | None:
    """Warum dieser Modus gesperrt ist. ``rahmen`` None: Über die Testergebnisse ist nichts bekannt."""
    if modus in GRENZ_MODI:
        return "nicht_in_dieser_fassung"
    if modus not in SPERREN and options.get(SK.OPT_NETZ) is not True:
        return "netz_nicht_erlaubt"
    if rahmen is None:
        return None
    zu_klein = modus not in SPERREN and _hoechstens(modus, daten, rahmen) < SK.LEISTUNG_MIN_W
    if zu_klein or not TE.belegt(daten, rahmen, BEFEHL[modus]):
        return unbelegt(modus, daten, rahmen, (SK.LADEN_SPERREN,))
    if modus in SPERREN:
        if _rueckfall_widerlegt(daten, rahmen):  # bliebe Home Assistant stehen, hielte er auch eine Sperre für immer
            return "rueckfall_unbelegt"
        a4 = TE.befund(daten, rahmen, "A4")
        return None if a4 == "grenze_wirkt" else "grenze_unbelegt" if a4 is None else "grenze_widerlegt"
    return None if _rueckfall_belegt(daten, rahmen) else "rueckfall_unbelegt"


def _hoechstens(modus: str, daten: dict[str, Any], rahmen: TE.Rahmen) -> int:
    """Höchste Leistung (W) eines belegten Befehls: was der Test zeigte, höchstens was der Schreiber zulässt."""
    if modus in SPERREN:
        return 0
    return min(TE.hoechste_leistung(daten, rahmen, BEFEHL[modus]) or 0,
               int(SOLLWERT_DECKEL_W if modus == SK.LADEN else SOLLWERT_MAX_W))


def zusammen(gruende: list[str], gesperrt: dict[str, str], befehle: dict[str, int], **mehr: Any) -> SK.Freigabe:
    """Für jeden Hersteller gleich: aus Gründen und Modi die Freigabe."""
    if "modell" in gruende:  # ein fremdes Gerät: Weder Häkchen noch Gerätetest helfen, also fordert auch niemand dazu auf
        gruende, gesperrt = ["modell"], {**gesperrt, **dict.fromkeys(BEFEHL, "modell")}
    if not gruende and not befehle:
        gruende = ["kein_befehl"]
    return SK.Freigabe(frei=not gruende, gruende=tuple(gruende), befehle={} if gruende else befehle, gesperrt=gesperrt,
                       **mehr)


def freigabe(options: Mapping[str, Any], probe: dict[str, Any] | None, daten: dict[str, Any],
             rahmen: TE.Rahmen | None) -> SK.Freigabe:
    """Darf 2.0 diesen Kostal steuern, und womit? ``probe``: Lese-Probe seit dem Start; ``daten``: Speicher der
    Testergebnisse; ``rahmen``: das Gerät, wie die Probe es zeigt. Fehlt daran nur die Kennung der Anlage, gab es noch keinen
    Gerätetest: Er legt sie an."""
    bestanden = probe is not None and probe.get("zustand") == BESTANDEN
    gelesen = (probe.get("werte") or {}) if bestanden else {}
    fehlt = rahmen.fehlt() if rahmen is not None else ("anlage",)
    bekannt = rahmen if not fehlt else None
    getestet = bekannt if bekannt and TE.passt(daten, bekannt) else None  # ohne Gerätetest fehlt sonst alles einzeln
    offen = TE.offen(daten, getestet) if getestet else None
    beenden = _beenden(daten, getestet) if getestet else None
    gruende = [code for code, zutreffend in (
        ("haekchen_fehlt", options.get(SK.OPT_ERLAUBT) is not True),
        ("allein_fehlt", options.get(SK.OPT_ALLEIN) is not True),
        ("probe_fehlt", not bestanden),
        ("byte_reihenfolge", bestanden and not wortfolge_geprueft(gelesen)),
        ("modell", bestanden and "modell" not in fehlt and not _ist_g1(probe)),
        ("steuerung_weg", bestanden and gelesen.get("steuerung") != STEUERUNG_MODBUS),
        ("wartezeit", wartezeit(options) is None),
        ("modell_fehlt", bestanden and "modell" in fehlt),
        ("firmware_fehlt", bestanden and "firmware" in fehlt),
        ("ui_fehlt", bestanden and "ui" in fehlt),
        ("test_fehlt", not getestet if bekannt else bestanden and fehlt == ("anlage",)),
        (beenden, beenden is not None),
        ("offen_fehlt", getestet and offen is None),
        ("offen_ausserhalb", offen is not None and not _offen_ok(offen)),
    ) if zutreffend]
    gesperrt = {m: grund for m in MODI if m != SK.AUTO and (grund := _gesperrt(m, options, daten, bekannt))}
    befehle = {m: _hoechstens(m, daten, bekannt) for m in BEFEHL if m not in gesperrt} if bekannt else {}
    return zusammen(gruende, gesperrt, befehle, offen=offen if offen is not None and _offen_ok(offen) else None,
                    sperre_direkt=bekannt is not None and TE.befund(daten, bekannt, "A1") == "sofort_weg")


# ---- Regeln einer Runde ----------------------------------------------------------------------------------------------


def werte(wartezeit_s: int | None, daten: dict[str, Any] | None = None) -> SK.Werte:
    """Zeiten und Grenzen für diesen Kostal. Kam seine Wartezeit lang kein Schreiben an, beginnt ein Befehl von vorn.
    ``wartezeit_s`` None: Im Dialog steht keine brauchbare, dann gilt der Startwert. Maß der Gerätetest je mehr, bis ein
    Sollwert ohne neues Schreiben wegfiel (Rückfall aus Laden und Entladen, A1 und A3), gilt zum Beenden und für die Pause
    das Gemessene. ``daten``: Speicher der Testergebnisse; nach einem Gerätetest neu zu rechnen."""
    gemessen = TE.laengste_zeit(daten, TE.KOSTAL, (*TE.MIT_LEISTUNG, "A1", "A3")) or 0
    neu_ab = SK.WERTE_KOSTAL.neu_ab_s if wartezeit_s is None else wartezeit_s
    laengste = max(neu_ab, gemessen)
    return replace(SK.WERTE_KOSTAL, neu_ab_s=neu_ab, verloren_s=laengste, pause_s=laengste + PAUSE_PUFFER_S)


class Regeln:
    """``gelesen``: ``steuerung`` (1080), ``soc`` (514), ``min_soc`` (1042), ``akku_w`` (582), dazu
    ``bis_voll`` (``vollladen_wr_kern``, darf fehlen). Alles außer ``lesbar`` und
    ``ende`` setzt voraus, dass ``lesbar`` wahr ist. Leistungen ``w`` sind Beträge."""

    def __init__(self, werte: SK.Werte) -> None:
        self.werte = werte

    def lesbar(self, gelesen: Mapping[str, Any]) -> bool:
        return (all(zahl(gelesen.get(k)) for k in ("steuerung", "soc", "min_soc", "akku_w"))
                and all(0 <= gelesen[k] <= 100 for k in ("soc", "min_soc")))

    def start(self, modus: str, gelesen: Mapping[str, Any]) -> str | None:
        """Warum der Befehl nicht beginnen darf (Endcode) oder None. Entladen braucht dafür mehr Abstand als zum
        Weiterlaufen."""
        if (grund := self.ende(modus, gelesen)) is not None:
            return grund
        zu_tief = modus == SK.ENTLADEN and gelesen["soc"] - gelesen["min_soc"] < self.werte.entladen_start_soc
        return "soc_unten" if zu_tief else None

    def ende(self, modus: str, gelesen: Mapping[str, Any]) -> str | None:
        """Warum der laufende Befehl enden muss (Endcode) oder None. „Steuerung weg“ gilt auch, wenn andere Werte fehlen;
        über den Ladestand sagt eine unvollständige Runde nichts."""
        steuerung = gelesen.get("steuerung")
        if zahl(steuerung) and steuerung != STEUERUNG_MODBUS:
            return "steuerung_weg"
        if not self.lesbar(gelesen):
            return None
        ueber_minimum = gelesen["soc"] - gelesen["min_soc"]
        if modus == SK.LADEN and gelesen["soc"] >= self.werte.laden_ende_soc and not VW.darf_ueber(gelesen):
            return "soc_oben"
        if modus == SK.ENTLADEN and ueber_minimum <= self.werte.entladen_ende_soc:
            return "soc_unten"
        if modus == SK.LADEN_SPERREN and ueber_minimum < self.werte.sperre_ende_soc:
            return "soc_unten_sperre"
        return None

    def akku_w(self, gelesen: Mapping[str, Any]) -> float | None:
        """Akku-Leistung, minus = laden (so liefert sie der Kostal)."""
        w = gelesen.get("akku_w")
        return float(w) if zahl(w) else None

    @staticmethod
    def _offen(freigabe: SK.Freigabe) -> tuple[float, float]:
        if freigabe.offen is None:
            raise ValueError("offene Grenzen unbekannt")
        return freigabe.offen

    def satz(self, modus: str, w: float, freigabe: SK.Freigabe) -> dict[int, float]:
        """Was dieser Befehl schreibt: Register → Wert."""
        laden_offen, entladen_offen = self._offen(freigabe)
        if modus == SK.LADEN_SPERREN:
            return {LADE_MAX: 0.0, ENTLADE_MAX: entladen_offen}
        if modus == SK.ENTLADEN_SPERREN:
            return {LADE_MAX: laden_offen, ENTLADE_MAX: 0.0}
        if modus not in BEFEHL or not w > 0:
            raise ValueError(f"kein Satz für {modus} mit {w} W")
        return {SOLLWERT: float(-w if modus == SK.LADEN else w), LADE_MAX: laden_offen, ENTLADE_MAX: entladen_offen}

    def beenden(self, modus: str | None, freigabe: SK.Freigabe) -> dict[int, float]:
        """Was das Ende schreibt, einmal. ``modus``: zuletzt geschrieben; None = unbekannt, ein Sollwert könnte stehen."""
        laden_offen, entladen_offen = self._offen(freigabe)
        grenzen = {LADE_MAX: laden_offen, ENTLADE_MAX: entladen_offen}
        return grenzen if modus in SPERREN else {SOLLWERT: 0.0, **grenzen}

    def zurueck_ok(self, satz: Mapping[int, float], zurueck: Mapping[int, float | None]) -> bool:
        """Steht da, was geschrieben wurde? Der Sollwert genau; eine Grenze darf niedriger sein, die kappt der Kostal selbst.
        Nicht lesbar zählt als falsch."""
        for register, soll in satz.items():
            ist = zurueck.get(register)
            if not zahl(ist) or ist > soll + GLEICH_W or (register == SOLLWERT and ist < soll - GLEICH_W):
                return False
        return True

    def folgt(self, modus: str, w: float, gelesen: Mapping[str, Any], zurueck: Mapping[int, float | None]) -> bool | None:
        """Folgt der Akku? None = zählt nicht. Weniger als befohlen in der richtigen Richtung ist kein Fehler."""
        akku = self.akku_w(gelesen)
        if akku is None:
            return None
        if modus in SPERREN:
            return not (-akku if modus == SK.LADEN_SPERREN else akku) > SPERRE_W
        grenze = zurueck.get(LADE_MAX if modus == SK.LADEN else ENTLADE_MAX)
        if (min(w, grenze) if zahl(grenze) else w) < self.werte.folgt_ab_w:  # kalt oder fast voll: der Kostal kappt selbst
            return None
        if modus == SK.LADEN and gelesen["soc"] >= self.werte.laden_ende_soc:  # Vollladen: Fast voll nimmt er immer weniger auf
            return False if akku > SPERRE_W else None
        return (-akku if modus == SK.LADEN else akku) > STEHT_W
