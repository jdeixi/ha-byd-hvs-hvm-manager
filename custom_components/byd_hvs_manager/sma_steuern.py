"""SMA Sunny Tripower Smart Energy steuern: Freigabe und Regeln einer Runde – ohne Home Assistant, **ohne Verbindung**.

Gegenstück zu ``kostal_steuern``, mit denselben Namen. Was beim SMA anders ist:

- Jeder Befehl ist der **ganze Satz** aus sechs Registern (``sma_schreiben``), er ersetzt den vorigen ganz. Beenden heißt:
  einmal Automatik mit offenen Grenzen. Zurücklesen lassen sich die Register nicht, es zählt nur die Akku-Leistung.
- Diese liegt gleichbleibend rund 60 W Richtung Laden neben dem Befehl. „Steht“ beginnt darum erst unter ``STEHT_W``.
- **Rückfall:** Hört 2.0 auf zu schreiben, muss der SMA von selbst wieder regeln, sonst bliebe ein Befehl bei einem Ausfall
  von Home Assistant stehen. Laden und Entladen brauchen dafür die eigene Messung. Für eine Sperre zählt ihre eigene, sonst
  die der anderen Sperre (dieselbe Betriebsart), sonst die neuere von Laden und Entladen: „Laden sperren“ misst der
  Gerätetest nie.
- Zwei Ladestände (SMA und BYD): unten zählt der kleinere, oben der größere.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from . import sprachen
from . import steuern_kern as SK
from . import testergebnisse as TE
from . import vollladen_wr_kern as VW
from .kostal_steuern import (BEFEHL, GRENZ_MODI, SPERRE_W, SPERREN, der_neuere, rueckfaelle, unbelegt, welcher_text, zahl,
                             zusammen)
from .sma_befehle import (AUTOMATIK, BETRIEBSART, ENTLADEN as ZWANG_ENTLADEN, ENTLADEN_MAX, ENTLADEN_MIN, FREI_W,
                          LADEN as ZWANG_LADEN, LADEN_MAX, LADEN_MIN, NETZ_ZIEL)
from .sma_lesen import BESTANDEN, GERAETETYPEN, JA
from .sma_schreiben import ZWANG_DECKEL_W, ZWANG_MAX_W
from .wr_befehle import MODI

RUECKFALL_HOECHSTENS_S = 420  # ab hier dauert es zu lang; gemessen waren am echten Gerät 309 s
NEU_AB_MINDESTENS_S = 150  # zwei Sätze und eine Runde: Sonst begänne ein Befehl bei jedem verpassten Satz von vorn
STEHT_W = 100.0  # darunter steht der Akku (wie beim Befund T1)

TEXTE: dict[str, tuple[str, str]] = {
    # Freigabe
    "modell": ("Steuern kann 2.0 nur den Sunny Tripower Smart Energy (STP5.0 bis STP10.0-3SE-40). Lass das Häkchen „2.0 "
               "darf diesen Akku steuern“ weg, das Lesen geht trotzdem.",
               "2.0 can only control the Sunny Tripower Smart Energy (STP5.0 to STP10.0-3SE-40). Leave “2.0 may control "
               "this battery” unticked, reading works anyway."),
    "steuerung_weg": ("Der SMA nimmt gerade keine Befehle von außen an. Drücke später noch einmal „SMA-Lese-Probe "
                      "starten“. Bleibt es so, frag deinen Installateur.",
                      "The SMA does not accept commands from outside right now. Press “Start SMA read probe” again later. "
                      "If this stays, ask your installer."),
    "sperre_unbelegt": ("Der Gerätetest hat nicht gezeigt, dass eine Sperre auch mitten im Netzladen wirkt. Drücke "
                        "„SMA-Gerätetest Teil 2 starten“.",
                        "The device test has not shown that a block also works in the middle of grid charging. Press "
                        "“Start SMA device test part 2”."),
    "sperre_widerlegt": ("Im Gerätetest hat eine Sperre mitten im Netzladen nicht gewirkt. Willst du es noch einmal prüfen, "
                         "drücke „SMA-Gerätetest Teil 2 starten“.",
                         "In the device test a block did not work in the middle of grid charging. If you want to check it "
                         "again, press “Start SMA device test part 2”."),
    # Gründe je Modus
    "nicht_belegt_entladen": ("Der Gerätetest hat noch nicht gezeigt, dass dieser Befehl wirkt. Er prüft ihn nur mit dem "
                              "Häkchen „Entladen mit 500 W ist bei mir erlaubt, auch ins Netz“ im Dialog „SMA-Gerätetest“. "
                              "Drücke dann „SMA-Gerätetest starten“.",
                              "The device test has not shown yet that this command works. It needs the tick “Discharging at "
                              "500 W is allowed for me, also into the grid” in the dialog “SMA device test”. Then press "
                              "“Start SMA device test”."),
    # Der Schritt lief, das Häkchen ist also gesetzt; abends geht er immer so aus (``sma_geraetetest.wie_grenze``)
    "entladen_unklar": ("Der Gerätetest konnte das noch nicht zeigen, meist weil der Akku schon von selbst fürs Haus entlud. "
                        "Drücke „SMA-Gerätetest starten“ noch einmal, wenn der Akku mit Sonne lädt oder das Haus weniger als "
                        "200 W braucht.",
                        "The device test could not show this yet, usually because the battery was already discharging for the "
                        "house. Press “Start SMA device test” again while the sun is charging the battery or the house needs "
                        "less than 200 W."),
    "test_widerlegt_entladen": ("Im Gerätetest hat der SMA das nicht getan. Willst du es noch einmal prüfen, drücke "
                                "„SMA-Gerätetest starten“. Der Akku muss dabei aus der Sonne laden.",
                                "In the device test the SMA did not do this. If you want to check it again, press “Start "
                                "SMA device test”. The battery must be charging from the sun during the test."),
    "rueckfall_unbelegt": ("Der Gerätetest hat nicht gezeigt, dass der SMA den Akku danach innerhalb von 7 Minuten von "
                           "selbst wieder regelt. Drücke „SMA-Gerätetest Teil 2 starten“.",
                           "The device test has not shown that the SMA controls the battery by itself again within 7 "
                           "minutes afterwards. Press “Start SMA device test part 2”."),
    "rueckfall_unbelegt_teil_1": ("Der Gerätetest hat nicht gezeigt, dass der SMA den Akku nach einer Sperre innerhalb von "
                                  "7 Minuten von selbst wieder regelt. Drücke „SMA-Gerätetest starten“.",
                                  "The device test has not shown that the SMA controls the battery by itself again within 7 "
                                  "minutes after a block. Press “Start SMA device test”."),
    "rueckfall_zu_lang": ("Im Gerätetest hat der SMA 7 Minuten oder länger gebraucht, bis er den Akku danach von selbst "
                          "wieder geregelt hat. Das ist zu lang, darum bleibt dieser Befehl gesperrt.",
                          "In the device test the SMA took 7 minutes or longer to control the battery by itself again "
                          "afterwards. That is too long, so this command stays locked."),
    # Endgründe
    "steuerung_weg_ende": ("Der SMA nimmt keine Befehle von außen mehr an. Stelle „Akku-Modus“ und „SMA "
                           "Speicher-Steuermodus“ auf „Automatik“ und versuche es später noch einmal. Bleibt es so, frag "
                           "deinen Installateur.",
                           "The SMA no longer accepts commands from outside. Set “Battery mode” and “SMA storage control "
                           "mode” to “Automatic” and try again later. If this stays, ask your installer."),
    # Dasselbe ohne Aufforderung (siehe ``steuern_kern.TEXTE``)
    "steuerung_weg_nur_grund": ("Der SMA nahm keine Befehle von außen mehr an.",
                                "The SMA no longer accepted commands from outside."),
}


def text(code: str | None, sprache: str | bool | None = True, ende: bool = False, nur_grund: bool = False) -> str:
    """Grund oder Endcode als Text (siehe ``kostal_steuern.text``)."""
    c = welcher_text(TEXTE, code, ende, nur_grund)
    return sprachen.satz(TEXTE[c], __name__, sprache) if c in TEXTE else SK.text(c, sprache, "SMA")


# ---- Freigabe --------------------------------------------------------------------------------------------------------


def _modell_ok(probe: Mapping[str, Any]) -> bool:
    modell, typ = probe.get("modell"), (probe.get("werte") or {}).get("geraetetyp")
    if typ is None:
        return modell in GERAETETYPEN.values()
    return typ in GERAETETYPEN and (modell is None or modell in GERAETETYPEN.values())


def _rueckfall(modus: str, daten: dict[str, Any], rahmen: TE.Rahmen) -> str | None:
    """Übernimmt der SMA danach schnell genug von selbst? None = ja, sonst der Grund. Die erste Stufe mit einer Messung zählt
    (siehe oben)."""
    fuer_sperren = ((TE.ENTLADEN_SPERREN, TE.LADEN_SPERREN), TE.MIT_LEISTUNG) if modus in SPERREN else ()
    for stufe in ((BEFEHL[modus],), *fuer_sperren):
        if gemessen := rueckfaelle(daten, rahmen, stufe):
            if der_neuere((datum, s is not None and s < RUECKFALL_HOECHSTENS_S) for datum, _zurueck, s in gemessen):
                return None
            if any(s is not None and s >= RUECKFALL_HOECHSTENS_S for _datum, _zurueck, s in gemessen):
                return "rueckfall_zu_lang"  # noch einmal zu messen ändert daran nichts
            return "rueckfall_unbelegt" if stufe == TE.MIT_LEISTUNG or modus not in SPERREN else "rueckfall_unbelegt_teil_1"
    return "rueckfall_unbelegt"


def _gesperrt(modus: str, daten: dict[str, Any], rahmen: TE.Rahmen | None) -> str | None:
    """Warum dieser Modus gesperrt ist. ``rahmen`` None: Über die Testergebnisse ist nichts bekannt."""
    if modus in GRENZ_MODI:
        return "nicht_in_dieser_fassung"
    if rahmen is None:
        return None
    zu_klein = modus not in SPERREN and _hoechstens(modus, daten, rahmen) < SK.LEISTUNG_MIN_W
    if zu_klein or not TE.belegt(daten, rahmen, BEFEHL[modus]):
        if modus == SK.ENTLADEN and TE.widerlegt(daten, rahmen, TE.ENTLADEN):
            return "test_widerlegt_entladen"  # Teil 2 läuft ohne Sonne: Da sähe es aus wie eine bloße Grenze
        if modus == SK.ENTLADEN and TE.unklar(daten, rahmen, TE.ENTLADEN):
            return "entladen_unklar"
        return unbelegt(modus, daten, rahmen, SPERREN)
    return _rueckfall(modus, daten, rahmen)


def _hoechstens(modus: str, daten: dict[str, Any], rahmen: TE.Rahmen) -> int:
    """Höchste Leistung (W) eines belegten Befehls: was der Test zeigte, höchstens was der Schreiber zulässt."""
    if modus in SPERREN:
        return 0
    return min(TE.hoechste_leistung(daten, rahmen, BEFEHL[modus]) or 0,
               ZWANG_DECKEL_W if modus == SK.LADEN else ZWANG_MAX_W)


def freigabe(options: Mapping[str, Any], probe: dict[str, Any] | None, daten: dict[str, Any],
             rahmen: TE.Rahmen | None) -> SK.Freigabe:
    """Darf 2.0 diesen SMA steuern, und womit? ``probe``: Lese-Probe seit dem Start; ``daten``: Speicher der Testergebnisse;
    ``rahmen``: das Gerät, wie die Probe es zeigt. Fehlt daran nur die Kennung der Anlage, gab es noch keinen Gerätetest."""
    bestanden = probe is not None and probe.get("zustand") == BESTANDEN
    gelesen = (probe.get("werte") or {}) if bestanden else {}
    fehlt = rahmen.fehlt() if rahmen is not None else ("anlage",)
    bekannt = rahmen if not fehlt else None
    getestet = bekannt is not None and TE.passt(daten, bekannt)
    t1 = TE.befund(daten, bekannt, "T1") if bekannt else None
    gruende = [code for code, zutreffend in (
        ("haekchen_fehlt", options.get(SK.OPT_ERLAUBT) is not True),
        ("allein_fehlt", options.get(SK.OPT_ALLEIN) is not True),
        ("probe_fehlt", not bestanden),
        ("modell", bestanden and "modell" not in fehlt and not _modell_ok(probe)),
        ("steuerung_weg", bestanden and gelesen.get("steuerung_verfuegbar") != JA),
        ("modell_fehlt", bestanden and "modell" in fehlt),
        ("firmware_fehlt", bestanden and "firmware" in fehlt),
        ("test_fehlt", not getestet if bekannt else bestanden and fehlt == ("anlage",)),
        ("sperre_unbelegt", getestet and t1 is None),
        ("sperre_widerlegt", t1 not in (None, "wirkt_sofort", "laedt_weiter")),
    ) if zutreffend]
    gesperrt = {m: grund for m in MODI if m != SK.AUTO and (grund := _gesperrt(m, daten, bekannt))}
    befehle = {m: _hoechstens(m, daten, bekannt) for m in BEFEHL if m not in gesperrt} if bekannt else {}
    return zusammen(gruende, gesperrt, befehle, offen=(float(FREI_W), float(FREI_W)), sperre_direkt=t1 == "wirkt_sofort")


# ---- Regeln einer Runde ----------------------------------------------------------------------------------------------


def werte(daten: dict[str, Any] | None = None) -> SK.Werte:
    """Zeiten und Grenzen für diesen SMA. So lange nach dem letzten Befehl versucht 2.0 zu beenden: wie ein Rückfall
    höchstens dauern darf, oder länger, wenn der Gerätetest je mehr maß. Von vorn beginnt ein Befehl dagegen früher, wenn
    der SMA schneller zurückfällt: Sonst mäße 2.0 ihn an einem Befehl, der nicht mehr gilt. ``daten``: Speicher der
    Testergebnisse; nach einem Gerätetest neu zu rechnen."""
    w, befehle = SK.WERTE_SMA, tuple(BEFEHL.values())
    laengste = TE.laengste_zeit(daten, TE.SMA, befehle) or 0
    kuerzeste = TE.kuerzeste_zeit(daten, TE.SMA, befehle) or w.neu_ab_s
    return replace(w, verloren_s=max(w.verloren_s, laengste), neu_ab_s=min(w.neu_ab_s, max(NEU_AB_MINDESTENS_S, kuerzeste)))


def _satz(art: int, laden: tuple[int, int], entladen: tuple[int, int]) -> dict[int, float]:
    """(kleinste, größte) je Richtung → ganzer Satz."""
    return {BETRIEBSART: art, LADEN_MIN: laden[0], LADEN_MAX: laden[1], ENTLADEN_MIN: entladen[0], ENTLADEN_MAX: entladen[1],
            NETZ_ZIEL: 0}


class Regeln:
    """``gelesen``: ``steuerung_verfuegbar`` (31061), ``soc`` (30845), ``laden_w`` (31393), ``entladen_w`` (31395), dazu
    ``soc_byd`` und ``bis_voll`` (``vollladen_wr_kern``; dürfen fehlen). Alles außer ``lesbar`` und ``ende`` setzt voraus, dass ``lesbar`` wahr ist. ``w`` ist immer
    ein Betrag."""

    def __init__(self, werte: SK.Werte) -> None:
        self.werte = werte

    def lesbar(self, gelesen: Mapping[str, Any]) -> bool:
        return (all(zahl(gelesen.get(k)) for k in ("steuerung_verfuegbar", "soc", "laden_w", "entladen_w"))
                and 0 <= gelesen["soc"] <= 100)

    @staticmethod
    def _soc(gelesen: Mapping[str, Any]) -> tuple[float, float]:
        """(kleinerer, größerer) Ladestand von SMA und BYD."""
        soc, byd = gelesen["soc"], gelesen.get("soc_byd")
        return (min(soc, byd), max(soc, byd)) if zahl(byd) and 0 <= byd <= 100 else (soc, soc)

    def start(self, modus: str, gelesen: Mapping[str, Any]) -> str | None:
        """Warum der Befehl nicht beginnen darf (Endcode) oder None. Entladen braucht dafür mehr Ladestand als zum
        Weiterlaufen."""
        if (grund := self.ende(modus, gelesen)) is not None:
            return grund
        zu_tief = modus == SK.ENTLADEN and self._soc(gelesen)[0] < self.werte.entladen_start_soc
        return "soc_unten" if zu_tief else None

    def ende(self, modus: str, gelesen: Mapping[str, Any]) -> str | None:
        """Warum der laufende Befehl enden muss (Endcode) oder None. „Steuerung weg“ gilt auch, wenn andere Werte fehlen;
        über den Ladestand sagt eine unvollständige Runde nichts."""
        steuerung = gelesen.get("steuerung_verfuegbar")
        if zahl(steuerung) and steuerung != JA:
            return "steuerung_weg"
        if not self.lesbar(gelesen):
            return None
        unten, oben = self._soc(gelesen)
        if modus == SK.LADEN and oben >= self.werte.laden_ende_soc and not VW.darf_ueber(gelesen):
            return "soc_oben"
        if modus == SK.ENTLADEN and unten < self.werte.entladen_ende_soc:
            return "soc_unten"
        if modus == SK.LADEN_SPERREN and unten < self.werte.sperre_ende_soc:
            return "soc_unten_sperre"
        return None

    def akku_w(self, gelesen: Mapping[str, Any]) -> float | None:
        """Akku-Leistung, minus = laden."""
        laden, entladen = gelesen.get("laden_w"), gelesen.get("entladen_w")
        return float(entladen - laden) if zahl(laden) and zahl(entladen) else None

    def satz(self, modus: str, w: float, freigabe: SK.Freigabe) -> dict[int, float]:
        """Was dieser Befehl schreibt: immer der ganze Satz, Register → Wert."""
        frei = (0, FREI_W)
        if modus == SK.ENTLADEN_SPERREN:
            return _satz(AUTOMATIK, frei, (0, 0))
        if modus == SK.LADEN_SPERREN:
            return _satz(AUTOMATIK, (0, 0), frei)
        if modus not in BEFEHL or not w > 0:
            raise ValueError(f"kein Satz für {modus} mit {w} W")
        zwang = (int(round(w)),) * 2  # kleinste = größte
        return _satz(ZWANG_LADEN, zwang, frei) if modus == SK.LADEN else _satz(ZWANG_ENTLADEN, frei, zwang)

    def beenden(self, modus: str | None, freigabe: SK.Freigabe) -> dict[int, float]:
        """Was das Ende schreibt, einmal: Automatik mit offenen Grenzen, egal was vorher galt."""
        return _satz(AUTOMATIK, (0, FREI_W), (0, FREI_W))

    def zurueck_ok(self, satz: Mapping[int, float], zurueck: Mapping[int, float | None]) -> bool:
        return True  # die Register lassen sich nicht zurücklesen

    def folgt(self, modus: str, w: float, gelesen: Mapping[str, Any], zurueck: Mapping[int, float | None]) -> bool | None:
        """Folgt der Akku? None = zählt nicht. Weniger als befohlen in der richtigen Richtung ist kein Fehler."""
        akku = self.akku_w(gelesen)
        if akku is None:
            return None
        if modus in SPERREN:
            return not (-akku if modus == SK.LADEN_SPERREN else akku) > SPERRE_W
        if w < self.werte.folgt_ab_w:
            return None
        if modus == SK.LADEN and self._soc(gelesen)[1] >= self.werte.laden_ende_soc:  # Vollladen: Fast voll nimmt er immer weniger auf
            return False if akku > SPERRE_W else None
        return (-akku if modus == SK.LADEN else akku) >= STEHT_W
