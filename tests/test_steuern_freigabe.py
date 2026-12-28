"""Freigabe zum Steuern (kostal_steuern.freigabe, sma_steuern.freigabe): Was muss belegt sein, bevor 2.0 schreiben darf?

Ausgangspunkt ist ein Speicher, in dem alles belegt ist, gefüllt über ``testergebnisse.uebernehmen`` wie nach echten Läufen.
Dann fehlt jede Bedingung einzeln, und genau ihr Code muss erscheinen. Dazu das Wichtigste: Was nur Teil 1 des Gerätetests
ergab, gibt nichts frei.

    python3 -m unittest discover -s tests -p "test_steuern_freigabe.py" -v
"""

from __future__ import annotations

import ast
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import importlib
import itertools
import json
import os
from pathlib import Path
import re
import sys
import types
import unittest
from unittest import mock

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
SK = importlib.import_module("fbm.steuern_kern")
KS = importlib.import_module("fbm.kostal_steuern")
MS = importlib.import_module("fbm.sma_steuern")
KL = importlib.import_module("fbm.kostal_lesen")
SL = importlib.import_module("fbm.sma_lesen")
KW = importlib.import_module("fbm.kostal_schreiben")
SW = importlib.import_module("fbm.sma_schreiben")
TE = importlib.import_module("fbm.testergebnisse")
KG = importlib.import_module("fbm.kostal_geraetetest")
MODI = importlib.import_module("fbm.wr_befehle").MODI

LADEN, ENTLADEN = "charge_from_grid", "discharge_to_grid"
KEIN_ENTLADEN, KEIN_LADEN = "block_discharging", "block_charging"
GRENZEN = {m: "nicht_in_dieser_fassung" for m in ("pv_charge_limit", "discharge_limit", "charge_and_discharge_limit")}
ALLE = (LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN)
JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)
ANLAGE = 1234

FOLGT, NICHT = TE.FOLGT, TE.FOLGT_NICHT
VOLL_BEFEHLE = {(TE.NETZLADEN, 500): FOLGT, (TE.NETZLADEN, 1500): FOLGT, (TE.NETZLADEN, 3000): FOLGT,
                (TE.ENTLADEN, 500): FOLGT, (TE.LADEN_SPERREN, 0): FOLGT, (TE.ENTLADEN_SPERREN, 0): FOLGT}


def lauf(befehle=(), rueckfall=(), befunde=(), offen=None, teil=2):
    """``befehle``: {(Befehl, W): Urteil}, ``rueckfall``: {Befehl: (Urteil, Sekunden)}, ``befunde``: {Name: Code oder (Code,
    Sekunden)}."""
    return TE.Lauf(teil=teil, offen=offen,
                   ergebnisse=tuple(TE.Ergebnis(b, u, befohlen_w=w) for (b, w), u in dict(befehle).items() if u is not None),
                   rueckfaelle=tuple(TE.Rueckfall(b, *x) for b, x in dict(rueckfall).items() if x is not None),
                   befunde=tuple(TE.Befund(n, *(c if isinstance(c, tuple) else (c,))) for n, c in dict(befunde).items()
                                 if c is not None))


def ohne_none(d):
    return {k: v for k, v in d.items() if v is not None}


class Fall:
    """Optionen, Lese-Probe, Rahmen und Speicher einer Anlage; ``None`` nimmt etwas heraus."""

    def _fuellen(self, laeufe, gespeichert):
        self.daten = {}
        for i, lf in enumerate(laeufe):
            self.daten = TE.uebernehmen(self.daten, gespeichert, lf, JETZT + timedelta(hours=i))
        self.daten = TE.sauber(json.loads(json.dumps(self.daten)))  # wie nach einem Neustart

    def freigabe(self):
        return self.modul.freigabe(self.options, self.probe, self.daten, self.rahmen)


class Kostal(Fall):
    modul = KS
    OPTIONEN = {"wr_steuern_erlaubt": True, "wr_steuern_allein": True, "wr_steuern_netz": True, "kt_wartezeit": 180}
    WERTE = {"soc": 62, "akku_w": 900, "reihenfolge": 0, "steuerung": 2, "soc_genau": 61.7, "min_soc": 40.0,
             "max_soc": 100.0, "lade_max_w": 6900.0, "entlade_max_w": 6800.0, "sollwert_w": 0.0,
             "produkt": "PLENTICORE plus", "mc": "01.80", "ioc": "01.80"}
    RUECKFALL = {TE.ENTLADEN: (TE.FAELLT_ZURUECK, 185)}
    BEFUNDE = {"A1": "sofort_weg", "A2": "steht", "A3": "regelt_selbst", "A4": "grenze_wirkt"}

    def __init__(self, *, options=None, werte=None, ui="01.30.12092", anlage=ANLAGE, befehle=None, rueckfall=None,
                 befunde=None, offen=(6900.0, 6800.0), laeufe=None, frueher=None):
        self.options = ohne_none({**self.OPTIONEN, **(options or {})})
        self.probe = KL.bewerten(ohne_none({**self.WERTE, **(werte or {})}), [], None, None)
        self.rahmen = TE.rahmen_kostal(self.probe, ui, anlage)
        gespeichert = self.rahmen if frueher is None else TE.rahmen_kostal(
            KL.bewerten({**self.WERTE, **frueher}, [], None, None), "01.30.12092", ANLAGE)
        self._fuellen(laeufe if laeufe is not None else [lauf(
            {**VOLL_BEFEHLE, **(befehle or {})}, {**self.RUECKFALL, **(rueckfall or {})},
            {**self.BEFUNDE, **(befunde or {})}, offen)], gespeichert)


class Sma(Fall):
    modul = MS
    OPTIONEN = {"wr_steuern_erlaubt": True, "wr_steuern_allein": True}
    WERTE = {"soc": 62, "laden_w": 0, "entladen_w": 900, "ac_w": 880, "steuerung_verfuegbar": 1129, "geraeteklasse": 8009,
             "geraetetyp": 19048, "rueckfall_art": 2506, "rueckfall_zeit_s": 300, "firmware": 0x04082704}
    RUECKFALL = {TE.NETZLADEN: (TE.FAELLT_ZURUECK, 309), TE.ENTLADEN: (TE.FAELLT_ZURUECK, 311),
                 TE.ENTLADEN_SPERREN: (TE.FAELLT_ZURUECK, 309)}
    BEFUNDE = {"T1": "wirkt_sofort"}

    def __init__(self, *, options=None, werte=None, anlage=ANLAGE, befehle=None, rueckfall=None, befunde=None, laeufe=None,
                 frueher=None):
        self.options = ohne_none({**self.OPTIONEN, **(options or {})})
        self.probe = SL.bewerten(ohne_none({**self.WERTE, **(werte or {})}), [], None, None)
        self.rahmen = TE.rahmen_sma(self.probe, anlage)
        gespeichert = self.rahmen if frueher is None else TE.rahmen_sma(
            SL.bewerten({**self.WERTE, **frueher}, [], None, None), ANLAGE)
        self._fuellen(laeufe if laeufe is not None else [lauf(
            {**VOLL_BEFEHLE, **(befehle or {})}, {**self.RUECKFALL, **(rueckfall or {})},
            {**self.BEFUNDE, **(befunde or {})})], gespeichert)


# Was Teil 1 an je einem echten Gerät ergab: abends ohne Sonne bzw. tagsüber mit Sonne
KOSTAL_TEIL1_ABEND = lauf(
    {(TE.LADEN_SPERREN, 0): TE.NICHT_PRUEFBAR, (TE.ENTLADEN_SPERREN, 0): FOLGT, (TE.ENTLADEGRENZE, 0): FOLGT,
     (TE.NETZLADEN, 500): FOLGT, (TE.ENTLADEN, 500): FOLGT}, {TE.ENTLADEN: (TE.FAELLT_ZURUECK, None)},
    offen=(6848.57, 6848.57), teil=1)
KOSTAL_TEIL1_SONNE = lauf(
    {(TE.LADEN_SPERREN, 0): FOLGT, (TE.ENTLADEN_SPERREN, 0): TE.NICHT_PRUEFBAR, (TE.LADEGRENZE, 0): FOLGT,
     (TE.NETZLADEN, 500): FOLGT, (TE.ENTLADEN, 500): FOLGT}, {TE.ENTLADEN: (TE.FAELLT_ZURUECK, None)},
    offen=(6954.0, 6954.0), teil=1)
KOSTAL_TEIL2 = lauf(
    {(TE.NETZLADEN, 500): FOLGT, (TE.NETZLADEN, 1500): FOLGT, (TE.NETZLADEN, 3000): FOLGT, (TE.ENTLADEGRENZE, 0): FOLGT,
     (TE.ENTLADEN, 500): FOLGT, (TE.ENTLADEN_SPERREN, 0): FOLGT}, Kostal.RUECKFALL, Kostal.BEFUNDE, (6900.0, 6900.0))


def sma_teil1(entladen, sonne=False):
    return lauf({(TE.FREI_LADEN if sonne else TE.FREI_ENTLADEN, 0): FOLGT, (TE.ENTLADEN_SPERREN, 0): FOLGT,
                 (TE.LADEN_SPERREN, 0): FOLGT if sonne else TE.NICHT_PRUEFBAR, (TE.ENTLADEGRENZE, 0): FOLGT,
                 (TE.NETZLADEN, 500): FOLGT, (TE.ENTLADEN, 500): entladen},
                {TE.ENTLADEN_SPERREN: (TE.FAELLT_ZURUECK, 309)}, teil=1)


class Basis(unittest.TestCase):
    def texte_da(self, fall, f):
        for code in (*f.gruende, *f.gesperrt.values()):
            self.assertIn(code, Texte.codes(fall.modul))

    def zu(self, fall, *gruende):
        """Nicht frei, aus genau diesen Gründen, und kein Befehl geht."""
        f = fall.freigabe()
        self.assertEqual(tuple(f.gruende), gruende)
        self.texte_da(fall, f)
        self.nichts_geht(f)

    def nichts_geht(self, f):
        self.assertFalse(f.frei)
        self.assertEqual(f.befehle, {})
        self.assertEqual({m: f.gesperrt.get(m) for m in GRENZEN}, GRENZEN)
        takt = SK.Takt(mock.Mock(werte=KS.werte(180)), f, jetzt=0.0)
        self.assertEqual(takt.zustand, "aus")
        for modus in MODI[1:]:
            with self.assertRaises(SK.Abgelehnt) as fehler:
                takt.modus_waehlen(modus, 1000.0)
            self.assertEqual(fehler.exception.code, "nicht_frei")

    def auf(self, fall, befehle, gesperrt):
        """Frei für genau diese Befehle, die übrigen aus genau diesen Gründen gesperrt."""
        f = fall.freigabe()
        self.assertEqual((f.frei, tuple(f.gruende)), (True, ()))
        self.assertEqual(f.befehle, befehle)
        self.assertEqual(f.gesperrt, {**GRENZEN, **gesperrt})
        self.texte_da(fall, f)
        return f

    def faellt_nicht_zurueck(self, fall):
        """Dann geht auch keine Sperre: Bliebe Home Assistant stehen, hielte sie der Kostal für immer."""
        f = fall.freigabe()
        self.assertEqual((f.frei, tuple(f.gruende), f.befehle), (False, ("kein_befehl",), {}))
        self.assertEqual(f.gesperrt, {**GRENZEN, **dict.fromkeys((LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN),
                                                                 "rueckfall_unbelegt")})


class Vorlagen(Basis):
    """Der Speicher, mit dem die anderen Tests arbeiten, enthält wirklich, was sie annehmen."""

    def test_voll(self):
        for fall, befunde in ((Kostal(), Kostal.BEFUNDE), (Sma(), Sma.BEFUNDE)):
            d, r = fall.daten, fall.rahmen
            self.assertTrue(TE.passt(d, r))
            self.assertEqual(fall.probe["zustand"], "bestanden")
            for b in (TE.NETZLADEN, TE.ENTLADEN, TE.LADEN_SPERREN, TE.ENTLADEN_SPERREN):
                self.assertTrue(TE.belegt(d, r, b), b)
            self.assertEqual(TE.hoechste_leistung(d, r, TE.NETZLADEN), 3000)
            self.assertEqual({n: TE.befund(d, r, n) for n in befunde}, befunde)
            self.assertIsNotNone(TE.rueckfall(d, r, TE.ENTLADEN))
        self.assertEqual(TE.offen(Kostal().daten, Kostal().rahmen), (6900.0, 6800.0))

    def test_teil_1_belegt_teil_2_nicht(self):
        for laeufe in ([KOSTAL_TEIL1_ABEND], [KOSTAL_TEIL1_ABEND, KOSTAL_TEIL1_SONNE]):
            f = Kostal(laeufe=laeufe)
            self.assertTrue(TE.passt(f.daten, f.rahmen))
            self.assertEqual([TE.befund(f.daten, f.rahmen, n) for n in Kostal.BEFUNDE], [None] * 4)
            self.assertEqual(TE.hoechste_leistung(f.daten, f.rahmen, TE.NETZLADEN), 500)
        f = Sma(laeufe=[sma_teil1(FOLGT)])
        self.assertIsNone(TE.befund(f.daten, f.rahmen, "T1"))
        self.assertIsNone(TE.rueckfall(f.daten, f.rahmen, TE.NETZLADEN))
        self.assertEqual(TE.rueckfall(f.daten, f.rahmen, TE.ENTLADEN_SPERREN), 309)


class KostalFrei(Basis):
    ALLES = {LADEN: 3000, ENTLADEN: 500, KEIN_ENTLADEN: 0, KEIN_LADEN: 0}

    def ohne(self, gesperrt):
        return {m: w for m, w in self.ALLES.items() if m not in gesperrt}

    def test_alles_belegt(self):
        f = self.auf(Kostal(), self.ALLES, {})
        self.assertTrue(f.sperre_direkt)
        self.assertEqual(f.offen, (6900.0, 6800.0))

    def test_jede_bedingung_einzeln(self):
        for name, fall, code in (
                ("Häkchen fehlt", Kostal(options={"wr_steuern_erlaubt": None}), "haekchen_fehlt"),
                ("Häkchen aus", Kostal(options={"wr_steuern_erlaubt": False}), "haekchen_fehlt"),
                ("allein fehlt", Kostal(options={"wr_steuern_allein": None}), "allein_fehlt"),
                ("allein aus", Kostal(options={"wr_steuern_allein": False}), "allein_fehlt"),
                ("210 weit weg", Kostal(werte={"soc_genau": 12.0}), "byte_reihenfolge"),
                ("210 nicht lesbar", Kostal(werte={"soc_genau": None}), "byte_reihenfolge"),
                ("anderes Gerät", Kostal(werte={"produkt": "PIKO IQ 10"}), "modell"),
                ("andere Generation", Kostal(werte={"produkt": "PLENTICORE G3 L"}), "modell"),
                ("ohne „plus“", Kostal(werte={"produkt": "PLENTICORE 10"}), "modell"),
                ("Zusatz hinter dem Namen", Kostal(werte={"produkt": "PLENTICORE plus 10 G2"}), "modell"),
                ("G2 mit demselben Namen", Kostal(werte={"mc": "02.10"}), "modell"),
                ("1080 = 0", Kostal(werte={"steuerung": 0}), "steuerung_weg"),
                ("1080 = 1", Kostal(werte={"steuerung": 1}), "steuerung_weg"),
                ("1080 nicht lesbar", Kostal(werte={"steuerung": None}), "steuerung_weg"),
                ("ohne Wartezeit", Kostal(options={"kt_wartezeit": None}), "wartezeit"),
                ("Wartezeit zu kurz", Kostal(options={"kt_wartezeit": 59}), "wartezeit"),
                ("Wartezeit zu lang", Kostal(options={"kt_wartezeit": 901}), "wartezeit"),
                ("ohne Modell", Kostal(werte={"produkt": None}), "modell_fehlt"),
                ("ohne Firmware", Kostal(werte={"ioc": None}), "firmware_fehlt"),
                ("ohne UI-Version", Kostal(ui=None), "ui_fehlt"),
                ("noch nie getestet, darum ohne Kennung der Anlage", Kostal(anlage=None), "test_fehlt"),
                ("Beenden: A3 hält", Kostal(befunde={"A3": "haelt"}), "beenden_widerlegt"),
                ("Beenden: A3 fehlt", Kostal(befunde={"A3": None}), "beenden_unbelegt"),
                ("Beenden: A3 unklar", Kostal(befunde={"A3": TE.NICHT_PRUEFBAR}), "beenden_unbelegt"),
                ("offen fehlt", Kostal(offen=None), "offen_fehlt"),
                ("offen: Laden zu klein", Kostal(offen=(2999.0, 6800.0)), "offen_ausserhalb"),
                ("offen: Entladen zu klein", Kostal(offen=(6900.0, 2999.0)), "offen_ausserhalb"),
                ("offen: mehr als der Schreiber annimmt", Kostal(offen=(20001.0, 6800.0)), "offen_ausserhalb")):
            with self.subTest(name):
                self.zu(fall, code)
                if code.startswith("offen"):
                    self.assertIsNone(fall.freigabe().offen)

    def test_ohne_bestandene_probe(self):
        """Was man ohne sie nicht weiß, wird nicht als falsch gemeldet."""
        fall = Kostal()
        for probe in (None, KL.bewerten({}, [], "keine_verbindung", None), KL.bewerten({"akku_w": 5}, [], None, None)):
            fall.probe, fall.rahmen = probe, TE.rahmen_kostal(probe, "01.30.12092", ANLAGE)
            self.zu(fall, "probe_fehlt")

    def test_fuer_diesen_rahmen_ist_nichts_gespeichert(self):
        """Dass dann auch jeder Befund fehlt, ist nur die Folge davon."""
        for fall in (Kostal(laeufe=[]), Kostal(frueher={"mc": "01.79"}), Kostal(frueher={"ioc": "01.79"}),
                     Kostal(ui="01.31.00000", frueher={}), Kostal(anlage=77, frueher={})):
            self.zu(fall, "test_fehlt")
        self.zu(Kostal(laeufe=[], options={"kt_wartezeit": None}), "wartezeit", "test_fehlt")

    def test_ein_fremdes_geraet_hat_nur_diesen_grund(self):
        """Weder Häkchen noch Gerätetest helfen dort: Niemand soll dazu aufgefordert werden, auch nicht bei einem Befehl."""
        nichts = {"wr_steuern_erlaubt": None, "wr_steuern_allein": None, "wr_steuern_netz": None, "kt_wartezeit": None}
        for fall in (Kostal(options=nichts, ui=None, werte={"soc_genau": 12.0, "produkt": "PIKO IQ 10", "steuerung": 0}),
                     Kostal(options=nichts, laeufe=[], werte={"mc": "02.10"}), Kostal(werte={"produkt": "PIKO IQ 10"})):
            self.zu(fall, "modell")
            self.assertEqual(fall.freigabe().gesperrt, {**GRENZEN, **dict.fromkeys(ALLE, "modell")})

    def test_reihenfolge_der_gruende(self):
        nichts = {"wr_steuern_erlaubt": None, "wr_steuern_allein": None, "wr_steuern_netz": None, "kt_wartezeit": None}
        self.zu(Kostal(options=nichts, ui=None, werte={"soc_genau": 12.0, "steuerung": 0}),
                "haekchen_fehlt", "allein_fehlt", "byte_reihenfolge", "steuerung_weg", "wartezeit", "ui_fehlt")
        self.zu(Kostal(options=nichts, ui=None, anlage=None, werte={"produkt": None, "mc": None}),
                "haekchen_fehlt", "allein_fehlt", "wartezeit", "modell_fehlt", "firmware_fehlt", "ui_fehlt")
        self.zu(Kostal(befunde={"A3": None}, offen=None), "beenden_unbelegt", "offen_fehlt")
        fall = Kostal(options=nichts)
        fall.probe, fall.rahmen = None, TE.rahmen_kostal(None, "01.30.12092", ANLAGE)
        self.zu(fall, "haekchen_fehlt", "allein_fehlt", "probe_fehlt", "wartezeit")

    def test_grenzen_die_noch_reichen(self):
        for fall in (Kostal(options={"kt_wartezeit": 60}), Kostal(options={"kt_wartezeit": 900}),
                     Kostal(werte={"soc_genau": 60.0}), Kostal(offen=(3000.0, 6800.0)), Kostal(offen=(6900.0, 3000.0)),
                     Kostal(offen=(20000.0, 20000.0))):
            self.auf(fall, self.ALLES, {})

    def test_namen_eines_g1(self):
        for name in ("PLENTICORE plus", "PLENTICORE plus 10", "PLENTICORE plus 5.5", "PLENTICORE plus 8,5",
                     "Plenticore Plus 7"):
            self.auf(Kostal(werte={"produkt": name}), self.ALLES, {})
        fall = Kostal()
        fall.probe = {**fall.probe, "modell": " PLENTICORE plus "}
        self.auf(fall, self.ALLES, {})

    def test_ohne_mc_version_fehlt_die_firmware_nicht_das_modell(self):
        self.zu(Kostal(werte={"mc": None}), "firmware_fehlt")

    def test_was_am_rahmen_fehlt_steht_einzeln_da(self):
        """Die Kennung der Anlage entsteht erst beim ersten Gerätetest: Fehlt nur sie, gab es noch keinen."""
        self.zu(Kostal(werte={"ioc": None}, ui=None), "firmware_fehlt", "ui_fehlt")
        self.zu(Kostal(werte={"ioc": None}, anlage=None), "firmware_fehlt")
        self.zu(Kostal(ui=None, anlage=None), "ui_fehlt")
        self.zu(Kostal(ui="neu"), "ui_fehlt")  # ohne Ziffern ist es keine Version
        fall = Kostal()
        fall.rahmen = None
        self.zu(fall, "test_fehlt")
        fall.probe = None
        self.zu(fall, "probe_fehlt")

    def test_ein_haekchen_ist_wahr_oder_keins(self):
        for wert in (1, "true", "off"):
            self.zu(Kostal(options={"wr_steuern_erlaubt": wert}), "haekchen_fehlt")
            self.zu(Kostal(options={"wr_steuern_allein": wert}), "allein_fehlt")
            netz = {LADEN: "netz_nicht_erlaubt", ENTLADEN: "netz_nicht_erlaubt"}
            self.auf(Kostal(options={"wr_steuern_netz": wert}), self.ohne(netz), netz)

    def test_beenden_belegt_auch_a2(self):
        self.auf(Kostal(befunde={"A2": "regelt", "A3": TE.NICHT_PRUEFBAR}), self.ALLES, {})
        self.auf(Kostal(befunde={"A2": None, "A3": "regelt_selbst"}), self.ALLES, {})

    def test_beenden_der_neuere_befund_zaehlt(self):
        """A3 „hält“ sperrt, außer A2 „regelt“ ist neuer. „Nicht prüfbar“ lässt den alten Befund mit seinem Datum stehen."""
        unklar = TE.NICHT_PRUEFBAR
        for name, spaeter, frei in (
                ("A3 hält danach", [{"A2": "regelt", "A3": unklar}, {"A2": unklar, "A3": "haelt"}], False),
                ("A2 regelt danach", [{"A2": unklar, "A3": "haelt"}, {"A2": "regelt", "A3": unklar}], True),
                ("beides aus einem Lauf", [{"A2": "regelt", "A3": "haelt"}], False),
                ("A2 regelte davor und danach", [{"A2": "regelt"}, {"A3": "haelt"}, {"A2": "regelt"}], True),
                ("ein leerer Lauf macht nichts neuer", [{"A2": "regelt"}, {"A3": "haelt"}, {"A2": unklar}], False),
                ("A3 regelt selbst danach", [{"A3": "haelt"}, {"A3": "regelt_selbst"}], True),
                ("A3 hält zuletzt", [{"A3": "regelt_selbst"}, {"A3": "haelt"}], False),
                ("dass der Akku beim Halten steht, widerspricht nichts", [{"A3": "regelt_selbst"}, {"A2": "steht"}], True)):
            with self.subTest(name):
                fall = Kostal(laeufe=[lauf(VOLL_BEFEHLE, Kostal.RUECKFALL, {"A1": "sofort_weg", "A4": "grenze_wirkt"},
                                           (6900.0, 6800.0)), *(lauf(befunde=b) for b in spaeter)])
                if frei:
                    self.auf(fall, self.ALLES, {})
                else:
                    self.zu(fall, "beenden_widerlegt")

    def test_a1_entscheidet_nur_ueber_die_pause(self):
        """Direkt nur, wenn der Sollwert sofort weg ist: Bis zum Ablauf der Wartezeit lüde der Akku sonst weiter."""
        for code, direkt in (("sofort_weg", True), ("nach_wartezeit_weg", False), ("lebt_weiter", False), (None, False),
                             (TE.NICHT_PRUEFBAR, False)):
            with self.subTest(code):
                self.assertEqual(self.auf(Kostal(befunde={"A1": code}), self.ALLES, {}).sperre_direkt, direkt)

    def test_a4_sperrt_beide_sperren(self):
        """„Entladen sperren folgt“ allein reicht nie."""
        for code, grund in ((None, "grenze_unbelegt"), (TE.NICHT_PRUEFBAR, "grenze_unbelegt"),
                            ("sollwert_wacht_auf", "grenze_widerlegt"), ("nichts_wirkt", "grenze_widerlegt")):
            with self.subTest(code):
                self.auf(Kostal(befunde={"A4": code}), {LADEN: 3000, ENTLADEN: 500},
                         {KEIN_ENTLADEN: grund, KEIN_LADEN: grund})

    def test_jeder_befehl_einzeln_unbelegt(self):
        """Nie gemessen oder widerlegt: Das sind zwei Gründe, und jeder nennt den Test, der es (noch einmal) prüft."""
        netz = {(TE.NETZLADEN, w): None for w in (500, 1500, 3000)}
        unklar = TE.NICHT_PRUEFBAR
        for modus, weg, grund in (
                (LADEN, netz, "nicht_belegt_laden"), (LADEN, {**netz, (TE.NETZLADEN, 500): unklar}, "laden_unklar"),
                (LADEN, {**netz, (TE.NETZLADEN, 500): TE.UEBERSPRUNGEN}, "nicht_belegt_laden"),  # ohne Häkchen
                (LADEN, {**netz, (TE.NETZLADEN, 500): NICHT}, "test_widerlegt"),
                (LADEN, {**netz, (TE.NETZLADEN, 500): unklar, (TE.NETZLADEN, 3000): NICHT}, "test_widerlegt"),
                (ENTLADEN, {(TE.ENTLADEN, 500): None}, "nicht_belegt_entladen"),
                (ENTLADEN, {(TE.ENTLADEN, 500): TE.UEBERSPRUNGEN}, "nicht_belegt_entladen"),
                (ENTLADEN, {(TE.ENTLADEN, 500): NICHT}, "test_widerlegt"),
                (KEIN_ENTLADEN, {(TE.ENTLADEN_SPERREN, 0): None}, "nicht_belegt"),
                (KEIN_ENTLADEN, {(TE.ENTLADEN_SPERREN, 0): NICHT}, "test_widerlegt"),
                (KEIN_LADEN, {(TE.LADEN_SPERREN, 0): None}, "nicht_belegt_laden_sperren"),
                (KEIN_LADEN, {(TE.LADEN_SPERREN, 0): unklar}, "nicht_belegt_laden_sperren"),
                (KEIN_LADEN, {(TE.LADEN_SPERREN, 0): NICHT}, "test_widerlegt_teil_1")):
            with self.subTest(modus=modus, weg=weg):
                self.auf(Kostal(befehle=weg), self.ohne((modus,)), {modus: grund})

    def test_rueckfall_nach_einem_sollwert(self):
        """Nie gemessen hält die Sperren nicht auf, widerlegt schon."""
        beide = {LADEN: "rueckfall_unbelegt", ENTLADEN: "rueckfall_unbelegt"}
        for rf in (None, (TE.NICHT_GEMESSEN, None)):
            with self.subTest(rf):
                self.auf(Kostal(rueckfall={TE.ENTLADEN: rf}), self.ohne(beide), beide)
        self.faellt_nicht_zurueck(Kostal(rueckfall={TE.ENTLADEN: (TE.FAELLT_NICHT_ZURUECK, None)}))
        nur_sperre = {TE.ENTLADEN: None, TE.ENTLADEN_SPERREN: (TE.FAELLT_ZURUECK, 185)}
        self.auf(Kostal(rueckfall=nur_sperre), self.ohne(beide), beide)
        self.auf(Kostal(rueckfall={TE.ENTLADEN: None, TE.NETZLADEN: (TE.FAELLT_ZURUECK, 185)}), self.ALLES, {})

    def test_rueckfall_der_neuere_zaehlt(self):
        """Netzladen misst nur Teil 1, und nur, wenn er nicht entladen kann. Bliebe ein altes „fällt nicht zurück“ davon für
        immer stehen, half kein weiterer Lauf."""
        ja, nein, leer = (TE.FAELLT_ZURUECK, 185), (TE.FAELLT_NICHT_ZURUECK, None), (TE.NICHT_GEMESSEN, None)
        for a, b in ((TE.NETZLADEN, TE.ENTLADEN), (TE.ENTLADEN, TE.NETZLADEN)):
            for name, spaeter, frei in (
                    ("erst nicht, dann doch", [{a: nein}, {b: ja}], True),
                    ("erst ja, dann nicht", [{a: ja}, {b: nein}], False),
                    ("beides aus einem Lauf", [{a: nein, b: ja}], False),
                    ("nicht gemessen macht nichts neuer", [{a: ja}, {b: nein}, {a: leer}], False),
                    ("nicht gemessen widerspricht nicht", [{a: ja}, {b: leer}], True),
                    ("nicht gemessen nimmt nichts weg", [{a: nein}, {b: ja}, {a: leer, b: leer}], True),
                    ("derselbe Befehl zweimal", [{a: nein}, {a: ja}], True)):
                with self.subTest(name, a=a):
                    fall = Kostal(laeufe=[lauf(VOLL_BEFEHLE, {}, Kostal.BEFUNDE, (6900.0, 6800.0)),
                                          *(lauf(rueckfall=r) for r in spaeter)])
                    if frei:
                        self.auf(fall, self.ALLES, {})
                    else:
                        self.faellt_nicht_zurueck(fall)

    def test_ohne_brauchbares_datum_zaehlt_der_unguenstigere(self):
        """Geschrieben wird immer die Zeit in UTC. Steht etwas anderes da, sagt es nicht, was neuer ist."""
        spaeter, frueher = "2026-12-23T20:00:00+00:00", "2026-12-23T18:00:00+00:00"
        for ja, nein, frei in ((spaeter, frueher, True), (frueher, spaeter, False), (spaeter, spaeter, False),
                               ("", frueher, False), ("zuletzt", frueher, False), (spaeter, "", False),
                               (spaeter, "gestern", False), ("2026-12-23T20:00:00", frueher, False),
                               ("2026-12-23T19:30:00+02:00", frueher, False)):
            with self.subTest(ja=ja, nein=nein):
                fall = Kostal(rueckfall={TE.NETZLADEN: (TE.FAELLT_NICHT_ZURUECK, None)},
                              befunde={"A2": "regelt", "A3": "regelt_selbst"})
                eintraege = fall.daten["kostal"]["rueckfall"]
                eintraege[TE.ENTLADEN]["datum"], eintraege[TE.NETZLADEN]["datum"] = ja, nein
                if frei:
                    self.auf(fall, self.ALLES, {})
                else:
                    self.faellt_nicht_zurueck(fall)
                fall = Kostal(befunde={"A2": "regelt", "A3": "haelt"})
                eintraege = fall.daten["kostal"]["befunde"]
                eintraege["A2"]["datum"], eintraege["A3"]["datum"] = ja, nein
                if frei:
                    self.auf(fall, self.ALLES, {})
                else:
                    self.zu(fall, "beenden_widerlegt")

    def test_ohne_haekchen_netz_bleiben_die_sperren(self):
        netz = {LADEN: "netz_nicht_erlaubt", ENTLADEN: "netz_nicht_erlaubt"}
        for wert in (None, False):
            self.auf(Kostal(options={"wr_steuern_netz": wert}), self.ohne(netz), netz)

    def test_der_erste_grund_zaehlt(self):
        weg = {"befehle": {(TE.ENTLADEN, 500): None}, "rueckfall": {TE.ENTLADEN: None}}
        self.auf(Kostal(options={"wr_steuern_netz": None}, **weg), {KEIN_ENTLADEN: 0, KEIN_LADEN: 0},
                 {LADEN: "netz_nicht_erlaubt", ENTLADEN: "netz_nicht_erlaubt"})
        self.auf(Kostal(**weg), {KEIN_ENTLADEN: 0, KEIN_LADEN: 0},
                 {LADEN: "rueckfall_unbelegt", ENTLADEN: "nicht_belegt_entladen"})
        self.auf(Kostal(befehle={(TE.LADEN_SPERREN, 0): None}, befunde={"A4": None}), {LADEN: 3000, ENTLADEN: 500},
                 {KEIN_LADEN: "nicht_belegt_laden_sperren", KEIN_ENTLADEN: "grenze_unbelegt"})

    def test_hoechste_leistung(self):
        for befehle, laden in (({(TE.NETZLADEN, 1500): None, (TE.NETZLADEN, 3000): None}, 500),
                               ({(TE.NETZLADEN, 3000): None}, 1500), ({(TE.NETZLADEN, 3000): NICHT}, 1500),
                               ({(TE.NETZLADEN, 5000): FOLGT}, 3000)):
            with self.subTest(befehle):
                self.auf(Kostal(befehle=befehle), {**self.ALLES, LADEN: laden}, {})
        netz = {(TE.NETZLADEN, w): None for w in (500, 1500, 3000)}
        self.auf(Kostal(befehle={**netz, (TE.NETZLADEN, 100): FOLGT}), {**self.ALLES, LADEN: 100}, {})
        self.auf(Kostal(befehle={**netz, (TE.NETZLADEN, 99): FOLGT}), self.ohne((LADEN,)), {LADEN: "nicht_belegt_laden"})
        self.auf(Kostal(befehle={(TE.ENTLADEN, 1500): FOLGT}), self.ALLES, {})  # Entladen nie über 500 W

    def test_kein_befehl(self):
        self.zu(Kostal(options={"wr_steuern_netz": None}, befunde={"A4": None}), "kein_befehl")
        self.zu(Kostal(laeufe=[lauf({(TE.ENTLADEGRENZE, 0): FOLGT}, {}, Kostal.BEFUNDE, (6900.0, 6800.0))]), "kein_befehl")

    def test_aeltere_fassung_belegt_nichts(self):
        for name, erwartet in (("A3", ("beenden_unbelegt",)), ("A4", ())):
            fall = Kostal()
            with mock.patch.dict(TE.FASSUNG["kostal"], {name: 2}):
                f = fall.freigabe()
            self.assertEqual(tuple(f.gruende), erwartet)
        self.assertEqual({m: f.gesperrt.get(m) for m in (KEIN_ENTLADEN, KEIN_LADEN)},
                         {KEIN_ENTLADEN: "grenze_unbelegt", KEIN_LADEN: "grenze_unbelegt"})

    def test_nur_teil_1_gibt_nichts_frei(self):
        for laeufe in ([KOSTAL_TEIL1_ABEND], [KOSTAL_TEIL1_SONNE], [KOSTAL_TEIL1_ABEND, KOSTAL_TEIL1_SONNE]):
            self.zu(Kostal(laeufe=laeufe), "beenden_unbelegt")

    def test_teil_2_allein_gibt_alles_ausser_laden_sperren(self):
        self.auf(Kostal(laeufe=[KOSTAL_TEIL2]), self.ohne((KEIN_LADEN,)), {KEIN_LADEN: "nicht_belegt_laden_sperren"})

    def test_teil_1_danach_nimmt_nichts_weg(self):
        """Teil 1 misst den Rückfall ohne Sekunden; belegt bleibt er trotzdem."""
        self.auf(Kostal(laeufe=[KOSTAL_TEIL1_ABEND, KOSTAL_TEIL2, KOSTAL_TEIL1_SONNE]), self.ALLES, {})


class KostalZeiten(Basis):
    """Wie lange ein alter Sollwert noch gelten kann: die Wartezeit im Dialog oder was der Gerätetest maß, das Größere. Ab
    wann er vielleicht schon weg ist: immer die Wartezeit im Dialog."""

    def zeiten(self, dialog, erwartet, *laeufe):
        w = KS.werte(dialog, Kostal(laeufe=laeufe).daten)
        self.assertEqual((w.verloren_s, w.pause_s, w.neu_ab_s), (erwartet, erwartet + 60, dialog))
        self.assertEqual(w, replace(KS.werte(erwartet), neu_ab_s=dialog))  # sonst ändert sich nichts

    def test_der_groessere_wert_zaehlt(self):
        ja, alles = TE.FAELLT_ZURUECK, [KOSTAL_TEIL1_ABEND, KOSTAL_TEIL2]
        for dialog, erwartet, laeufe in (
                (60, 185, alles), (180, 185, alles), (185, 185, alles), (300, 300, alles),
                (60, 190, [lauf(rueckfall={TE.NETZLADEN: (ja, 190)})]),
                (60, 190, [lauf(rueckfall={TE.ENTLADEN: (ja, 190)})]),
                (60, 183, [lauf(befunde={"A1": ("nach_wartezeit_weg", 183)})]),
                (60, 187, [lauf(befunde={"A3": ("regelt_selbst", 187)})]),
                (60, 191, [lauf(rueckfall={TE.NETZLADEN: (ja, 191), TE.ENTLADEN: (ja, 185)},
                                befunde={"A1": ("nach_wartezeit_weg", 183), "A3": ("regelt_selbst", 187)})]),
                (60, 187, [lauf(rueckfall={TE.ENTLADEN: (ja, 185)}, befunde={"A3": ("regelt_selbst", 187)})])):
            with self.subTest(dialog=dialog, erwartet=erwartet):
                self.zeiten(dialog, erwartet, *laeufe)

    def test_ohne_gemessene_zeit_gilt_der_dialog(self):
        for laeufe in ([], [KOSTAL_TEIL1_ABEND], [lauf(rueckfall={TE.ENTLADEN: (TE.FAELLT_NICHT_ZURUECK, None)})]):
            self.zeiten(180, 180, *laeufe)
        for daten in (None, {}, {"kostal": "kaputt"}):
            self.assertEqual(KS.werte(180, daten), KS.werte(180))

    def test_ohne_wartezeit_gilt_der_startwert(self):
        """Fehlt sie oder liegt sie unter 60 s, ist nichts frei – der Teil mit Home Assistant braucht trotzdem Werte."""
        self.assertIsNone(KS.wartezeit({"kt_wartezeit": 30}))
        self.assertEqual(KS.werte(None), SK.WERTE_KOSTAL)
        self.assertEqual(KS.werte(None, None).verloren_s, 180)
        for gemessen, erwartet in ((90, 180), (185, 185)):
            daten = Kostal(laeufe=[lauf(rueckfall={TE.ENTLADEN: (TE.FAELLT_ZURUECK, gemessen)})]).daten
            w = KS.werte(None, daten)
            self.assertEqual((w.verloren_s, w.pause_s, w.neu_ab_s), (erwartet, erwartet + 60, 180))

    def test_neu_ab_ist_nie_groesser_als_verloren(self):
        for gemessen, dialog in itertools.product((None, 30, 60, 185, 905), (None, *range(60, 901, 30))):
            rueckfall = {} if gemessen is None else {TE.ENTLADEN: (TE.FAELLT_ZURUECK, gemessen)}
            w = KS.werte(dialog, Kostal(laeufe=[lauf(rueckfall=rueckfall)]).daten)
            self.assertLessEqual(w.neu_ab_s, w.verloren_s)
            self.assertEqual(w.neu_ab_s, dialog or 180)

    def test_eine_gemessene_zeit_geht_nie_verloren(self):
        """Teil 1 misst ohne Sekunden, und ein späterer Lauf kann anders urteilen: So lange, wie es schon einmal dauerte,
        könnte es wieder dauern."""
        def entladen(urteil, s):
            return lauf(rueckfall={TE.ENTLADEN: (urteil, s)})

        ja, nein, erst = TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK, entladen(TE.FAELLT_ZURUECK, 185)
        for name, erwartet, laeufe in (
                ("Teil 1 danach", 185, [erst, KOSTAL_TEIL1_ABEND]),
                ("fällt nicht zurück", 185, [erst, entladen(nein, None)]),
                ("kürzer gemessen", 185, [erst, entladen(ja, 61)]),
                ("A1 lebt weiter", 183, [lauf(befunde={"A1": ("nach_wartezeit_weg", 183)}),
                                         lauf(befunde={"A1": "lebt_weiter"})]),
                ("A3 hält", 187, [lauf(befunde={"A3": ("regelt_selbst", 187)}), lauf(befunde={"A3": "haelt"})])):
            with self.subTest(name):
                self.zeiten(60, erwartet, *laeufe)

    def test_eine_alte_zeit_gibt_nichts_frei(self):
        nein = lauf(rueckfall={TE.ENTLADEN: (TE.FAELLT_NICHT_ZURUECK, None)})
        fall = Kostal(laeufe=[KOSTAL_TEIL1_SONNE, KOSTAL_TEIL2, nein])
        self.faellt_nicht_zurueck(fall)
        self.assertEqual(KS.werte(60, fall.daten).verloren_s, 185)

    def test_anderes_zaehlt_nicht(self):
        """Eine Sperre hinterlässt keinen Sollwert, und wie lange der Akku beim Halten stand, ist kein Rückfall."""
        self.zeiten(60, 60, lauf(rueckfall={TE.ENTLADEN_SPERREN: (TE.FAELLT_ZURUECK, 300)},
                                 befunde={"A2": ("regelt", 300), "A4": ("grenze_wirkt", 300)}))
        self.assertEqual(KS.werte(60, Sma().daten), KS.werte(60))

    def test_aeltere_fassung_zaehlt_nicht(self):
        for name, laeufe in ((TE.ENTLADEN, [lauf(rueckfall={TE.ENTLADEN: (TE.FAELLT_ZURUECK, 185)})]),
                             ("A3", [lauf(befunde={"A3": ("regelt_selbst", 185)})])):
            with mock.patch.dict(TE.FASSUNG["kostal"], {name: 2}):
                daten = Kostal(laeufe=laeufe).daten
                self.assertEqual(KS.werte(60, daten).verloren_s, 185)
            self.assertEqual(KS.werte(60, daten).verloren_s, 60)

    def test_nach_dem_start_wartet_eine_sperre_so_lange(self):
        """Im Dialog stehen 60 s, gemessen waren 185 s: Bis 185 s nach dem Start könnte noch ein alter Sollwert gelten. Die
        Lese-Probe ist da noch nicht gelaufen, der Rahmen also unbekannt."""
        fall = Kostal(options={"kt_wartezeit": 60}, befunde={"A1": "nach_wartezeit_weg"})
        takt = SK.Takt(KS.Regeln(KS.werte(60, fall.daten)), fall.freigabe(), jetzt=1000.0)
        takt.modus_waehlen(KEIN_ENTLADEN, 1000.0)
        gelesen = {"steuerung": 2, "soc": 60, "min_soc": 40.0, "akku_w": 0}
        arten = {}
        for t in range(1000, 1300, 15):
            a = takt.runde(gelesen, float(t))
            arten[t - 1000] = a.art
            if a.art != "nichts":
                takt.geschrieben(a, a.satz, float(t))
        self.assertEqual({a for s, a in arten.items() if s < 245}, {"nichts"})
        self.assertEqual({a for s, a in arten.items() if s >= 245}, {"befehl"})


class SmaFrei(Basis):
    ALLES = KostalFrei.ALLES
    ohne = KostalFrei.ohne

    def test_alles_belegt(self):
        for typ in (19048, 19049, 19050, 19051):
            self.assertTrue(self.auf(Sma(werte={"geraetetyp": typ}), self.ALLES, {}).sperre_direkt)

    def test_kennt_die_kostal_haekchen_nicht(self):
        """„Netzladen ist bei mir erlaubt“ und die Wartezeit gibt es nur beim Kostal."""
        self.assertEqual(set(Sma().options), {"wr_steuern_erlaubt", "wr_steuern_allein"})
        self.auf(Sma(options={"wr_steuern_netz": False, "kt_wartezeit": 10}), self.ALLES, {})

    def test_jede_bedingung_einzeln(self):
        for name, fall, code in (
                ("Häkchen fehlt", Sma(options={"wr_steuern_erlaubt": None}), "haekchen_fehlt"),
                ("Häkchen aus", Sma(options={"wr_steuern_erlaubt": False}), "haekchen_fehlt"),
                ("allein fehlt", Sma(options={"wr_steuern_allein": None}), "allein_fehlt"),
                ("allein aus", Sma(options={"wr_steuern_allein": False}), "allein_fehlt"),
                ("anderer Typ", Sma(werte={"geraetetyp": 9999}), "modell"),
                ("31061 = 1130", Sma(werte={"steuerung_verfuegbar": 1130}), "steuerung_weg"),
                ("31061 nicht lesbar", Sma(werte={"steuerung_verfuegbar": None}), "steuerung_weg"),
                ("ohne Modell", Sma(werte={"geraetetyp": None}), "modell_fehlt"),
                ("ohne Firmware", Sma(werte={"firmware": None}), "firmware_fehlt"),
                ("noch nie getestet, darum ohne Kennung der Anlage", Sma(anlage=None), "test_fehlt"),
                ("T1 fehlt", Sma(befunde={"T1": None}), "sperre_unbelegt"),
                ("T1 unklar", Sma(befunde={"T1": TE.NICHT_PRUEFBAR}), "sperre_unbelegt"),
                ("T1 entlädt", Sma(befunde={"T1": "entlaedt"}), "sperre_widerlegt")):
            with self.subTest(name):
                self.zu(fall, code)

    def test_modell_aus_typ_und_name(self):
        """Einer von beiden genügt; widersprechen sie sich, ist es keiner."""
        name = Sma().probe["modell"]
        for typ, modell, ok in ((19048, None, True), (None, name, True), (None, None, False), (None, "SB3.6", False),
                                (19048, "SB3.6", False), (9999, name, False)):
            with self.subTest(typ=typ, modell=modell):
                fall = Sma()  # der Rahmen ist da, es geht nur um die Probe
                fall.probe = {**fall.probe, "modell": modell, "werte": {**fall.probe["werte"], "geraetetyp": typ}}
                if ok:
                    self.auf(fall, self.ALLES, {})
                else:
                    self.zu(fall, "modell")

    def test_ein_haekchen_ist_wahr_oder_keins(self):
        for wert in (1, "true", "off"):
            self.zu(Sma(options={"wr_steuern_erlaubt": wert}), "haekchen_fehlt")
            self.zu(Sma(options={"wr_steuern_allein": wert}), "allein_fehlt")

    def test_ohne_bestandene_probe(self):
        fall = Sma()
        for probe in (None, SL.bewerten({}, [], "keine_verbindung", None), SL.bewerten({"soc": 50}, [], None, None)):
            fall.probe, fall.rahmen = probe, TE.rahmen_sma(probe, ANLAGE)
            self.zu(fall, "probe_fehlt")

    def test_fuer_diesen_rahmen_ist_nichts_gespeichert(self):
        for fall in (Sma(laeufe=[]), Sma(frueher={"firmware": 0x04082604}), Sma(frueher={"geraetetyp": 19051}),
                     Sma(anlage=77, frueher={})):
            self.zu(fall, "test_fehlt")

    def test_ein_fremdes_geraet_hat_nur_diesen_grund(self):
        nichts = {"wr_steuern_erlaubt": None, "wr_steuern_allein": None}
        fremd = {"geraetetyp": 9999, "steuerung_verfuegbar": 1130}
        for fall in (Sma(options=nichts, anlage=None, werte=fremd), Sma(options=nichts, laeufe=[], werte=fremd),
                     Sma(werte={"geraetetyp": 9999})):
            self.zu(fall, "modell")
            self.assertEqual(fall.freigabe().gesperrt, {**GRENZEN, **dict.fromkeys(ALLE, "modell")})

    def test_reihenfolge_der_gruende(self):
        nichts = {"wr_steuern_erlaubt": None, "wr_steuern_allein": None}
        self.zu(Sma(options=nichts, anlage=None, werte={"steuerung_verfuegbar": 1130}),
                "haekchen_fehlt", "allein_fehlt", "steuerung_weg", "test_fehlt")
        self.zu(Sma(options=nichts, anlage=None, werte={"geraetetyp": None, "firmware": None}),
                "haekchen_fehlt", "allein_fehlt", "modell_fehlt", "firmware_fehlt")
        fall = Sma(options=nichts)
        fall.probe, fall.rahmen = None, TE.rahmen_sma(None, ANLAGE)
        self.zu(fall, "haekchen_fehlt", "allein_fehlt", "probe_fehlt")
        fall = Sma()
        fall.rahmen = None
        self.zu(fall, "test_fehlt")
        fall.probe = None
        self.zu(fall, "probe_fehlt")

    def test_t1_entscheidet_ueber_die_pause(self):
        for code, direkt in (("wirkt_sofort", True), ("laedt_weiter", False)):
            self.assertEqual(self.auf(Sma(befunde={"T1": code}), self.ALLES, {}).sperre_direkt, direkt)

    def test_jeder_befehl_einzeln_unbelegt(self):
        netz = {(TE.NETZLADEN, w): None for w in (500, 1500, 3000)}
        for modus, weg, grund in (
                (LADEN, netz, "nicht_belegt_laden"), (LADEN, {**netz, (TE.NETZLADEN, 500): NICHT}, "test_widerlegt"),
                (LADEN, {**netz, (TE.NETZLADEN, 500): TE.UEBERSPRUNGEN}, "nicht_belegt_laden"),  # ohne Häkchen
                (LADEN, {**netz, (TE.NETZLADEN, 500): TE.NICHT_PRUEFBAR}, "laden_unklar"),
                (ENTLADEN, {(TE.ENTLADEN, 500): None}, "nicht_belegt_entladen"),
                (ENTLADEN, {(TE.ENTLADEN, 500): TE.UEBERSPRUNGEN}, "nicht_belegt_entladen"),  # ohne Häkchen
                (ENTLADEN, {(TE.ENTLADEN, 500): TE.NICHT_PRUEFBAR}, "entladen_unklar"),  # lief, aber wie eine bloße Grenze
                (ENTLADEN, {(TE.ENTLADEN, 500): NICHT}, "test_widerlegt_entladen"),
                (KEIN_LADEN, {(TE.LADEN_SPERREN, 0): None}, "nicht_belegt_laden_sperren"),
                (KEIN_LADEN, {(TE.LADEN_SPERREN, 0): NICHT}, "test_widerlegt_teil_1"),
                (KEIN_ENTLADEN, {(TE.ENTLADEN_SPERREN, 0): None}, "nicht_belegt"),
                (KEIN_ENTLADEN, {(TE.ENTLADEN_SPERREN, 0): NICHT}, "test_widerlegt_teil_1")):  # misst nur Teil 1
            with self.subTest(modus=modus, weg=weg):
                self.auf(Sma(befehle=weg), self.ohne((modus,)), {modus: grund})
        mehrere = {**netz, (TE.ENTLADEN, 500): NICHT, (TE.LADEN_SPERREN, 0): NICHT}
        self.auf(Sma(befehle=mehrere), {KEIN_ENTLADEN: 0}, {
            LADEN: "nicht_belegt_laden", ENTLADEN: "test_widerlegt_entladen", KEIN_LADEN: "test_widerlegt_teil_1"})

    def test_rueckfall_je_befehl(self):
        """Gemessen und unter 420 s, jeder für sich."""
        for modus, befehl in ((LADEN, TE.NETZLADEN), (ENTLADEN, TE.ENTLADEN)):
            with self.subTest(modus):
                self.auf(Sma(rueckfall={befehl: (TE.FAELLT_ZURUECK, 419)}), self.ALLES, {})
                for rf in ((TE.FAELLT_ZURUECK, 420), (TE.FAELLT_ZURUECK, None), (TE.NICHT_GEMESSEN, None), None):
                    grund = "rueckfall_zu_lang" if rf == (TE.FAELLT_ZURUECK, 420) else "rueckfall_unbelegt"
                    self.auf(Sma(rueckfall={befehl: rf}), self.ohne((modus,)), {modus: grund})
                self.auf(Sma(rueckfall={befehl: (TE.FAELLT_NICHT_ZURUECK, None)}), self.ohne((LADEN, ENTLADEN)),
                         {LADEN: "rueckfall_unbelegt", ENTLADEN: "rueckfall_unbelegt"})  # ein Widerspruch: beide zu
        self.auf(Sma(befehle={(TE.ENTLADEN, 500): None}, rueckfall={TE.ENTLADEN: None}), self.ohne((ENTLADEN,)),
                 {ENTLADEN: "nicht_belegt_entladen"})

    def test_rueckfall_einer_sperre(self):
        """Der erste gemessene zählt: ihr eigener, der der anderen Sperre, der von Laden oder Entladen. Gehen die letzten
        zwei auseinander und sind gleich alt, zählt der ungünstigere."""
        gut, lang, nie, ungemessen = ((TE.FAELLT_ZURUECK, 309), (TE.FAELLT_ZURUECK, 500), (TE.FAELLT_NICHT_ZURUECK, None),
                                      (TE.NICHT_GEMESSEN, None))
        zu_lang, teil_1, teil_2 = "rueckfall_zu_lang", "rueckfall_unbelegt_teil_1", "rueckfall_unbelegt"
        ohne_zeit = (TE.FAELLT_ZURUECK, None)
        # Entladen sperren, Laden sperren, Laden, Entladen → Grund (None = frei) für Entladen sperren, Laden sperren.
        # Den einer Sperre misst nur Teil 1. Ab 420 s hilft kein Test mehr
        for rf, gruende in (((gut, None, lang, lang), (None, None)), ((gut, lang, gut, gut), (None, zu_lang)),
                            ((lang, gut, gut, gut), (zu_lang, None)), ((nie, None, gut, gut), (teil_1, teil_1)),
                            ((ohne_zeit, None, gut, gut), (teil_1, teil_1)), ((lang, None, gut, gut), (zu_lang, zu_lang)),
                            ((None, None, gut, lang), (zu_lang, zu_lang)), ((None, None, lang, gut), (zu_lang, zu_lang)),
                            ((None, None, gut, nie), (teil_2, teil_2)), ((None, None, None, nie), (teil_2, teil_2)),
                            ((ungemessen, ungemessen, gut, gut), (None, None)), ((None, None, None, gut), (None, None)),
                            ((None, None, None, lang), (zu_lang, zu_lang)), ((None, None, None, None), (teil_2, teil_2))):
            with self.subTest(rf):
                befehle = (TE.ENTLADEN_SPERREN, TE.LADEN_SPERREN, TE.NETZLADEN, TE.ENTLADEN)
                fall = Sma(rueckfall=dict(zip(befehle, rf)))
                f = fall.freigabe()
                self.texte_da(fall, f)
                for modus, grund in zip((KEIN_ENTLADEN, KEIN_LADEN), gruende):
                    self.assertEqual((modus in f.befehle, f.gesperrt.get(modus)), (grund is None, grund))

    def test_rueckfall_einer_sperre_der_neuere_von_laden_und_entladen(self):
        """Nur wenn keine Sperre selbst gemessen ist. Für Laden und Entladen zählt immer der eigene."""
        gut, lang, nie = (TE.FAELLT_ZURUECK, 309), (TE.FAELLT_ZURUECK, 500), (TE.FAELLT_NICHT_ZURUECK, None)
        sperren = {KEIN_ENTLADEN: "rueckfall_zu_lang", KEIN_LADEN: "rueckfall_zu_lang"}
        for modus, a, b in ((LADEN, TE.NETZLADEN, TE.ENTLADEN), (ENTLADEN, TE.ENTLADEN, TE.NETZLADEN)):
            eigener = {modus: "rueckfall_zu_lang"}
            for spaeter, zu in (([{a: lang}, {b: gut}], eigener), ([{b: gut}, {a: lang}], {**eigener, **sperren})):
                with self.subTest(modus=modus, spaeter=spaeter):
                    fall = Sma(laeufe=[lauf(VOLL_BEFEHLE, {}, Sma.BEFUNDE), *(lauf(rueckfall=r) for r in spaeter)])
                    self.auf(fall, self.ohne(zu), zu)
            # Einmal zurück, einmal nicht: Das ist ein Widerspruch, dann geht gar nichts, egal was zuerst kam
            for spaeter in ([{a: nie}, {b: gut}], [{b: gut}, {a: nie}]):
                with self.subTest(modus=modus, spaeter=spaeter):
                    self.zu(Sma(laeufe=[lauf(VOLL_BEFEHLE, {}, Sma.BEFUNDE), *(lauf(rueckfall=r) for r in spaeter)]),
                            "kein_befehl")

    def test_hoechste_leistung(self):
        for befehle, laden in (({(TE.NETZLADEN, 1500): None, (TE.NETZLADEN, 3000): None}, 500),
                               ({(TE.NETZLADEN, 3000): NICHT}, 1500), ({(TE.NETZLADEN, 5000): FOLGT}, 3000)):
            with self.subTest(befehle):
                self.auf(Sma(befehle=befehle), {**self.ALLES, LADEN: laden}, {})
        netz = {(TE.NETZLADEN, w): None for w in (500, 1500, 3000)}
        self.auf(Sma(befehle={**netz, (TE.NETZLADEN, 100): FOLGT}), {**self.ALLES, LADEN: 100}, {})
        self.auf(Sma(befehle={**netz, (TE.NETZLADEN, 99): FOLGT}), self.ohne((LADEN,)), {LADEN: "nicht_belegt_laden"})
        self.auf(Sma(befehle={(TE.ENTLADEN, 1500): FOLGT}), self.ALLES, {})

    def test_kein_befehl(self):
        self.zu(Sma(laeufe=[lauf({(TE.ENTLADEGRENZE, 0): FOLGT}, Sma.RUECKFALL, Sma.BEFUNDE)]), "kein_befehl")

    def test_aeltere_fassung_belegt_nichts(self):
        fall = Sma()
        with mock.patch.dict(TE.FASSUNG["sma"], {"T1": 2}):
            self.assertEqual(tuple(fall.freigabe().gruende), ("sperre_unbelegt",))
        with mock.patch.dict(TE.FASSUNG["sma"], {TE.NETZLADEN: 2}):
            self.auf(fall, self.ohne((LADEN,)), {LADEN: "nicht_belegt_laden"})

    def test_nur_teil_1_gibt_nichts_frei(self):
        """Mit und ohne Sonne, und egal, ob „Entladen“ dort als belegt galt."""
        for entladen in (FOLGT, TE.NICHT_PRUEFBAR):
            abend, sonne = sma_teil1(entladen), sma_teil1(entladen, sonne=True)
            for laeufe in ([abend], [sonne], [abend, sonne]):
                self.zu(Sma(laeufe=laeufe), "sperre_unbelegt")

    def test_teil_1_mit_t1_gibt_nur_die_sperre(self):
        """Ohne gemessenen Rückfall aus dem Laden bzw. Entladen bleiben beide zu."""
        self.auf(Sma(laeufe=[sma_teil1(FOLGT), lauf(befunde=Sma.BEFUNDE)]), {KEIN_ENTLADEN: 0},
                 {LADEN: "rueckfall_unbelegt", ENTLADEN: "rueckfall_unbelegt", KEIN_LADEN: "nicht_belegt_laden_sperren"})


class SmaZeiten(Basis):
    """So lange wird das Beenden versucht: mindestens das, was als Rückfall noch durchgeht, oder die längste Messung.
    Von vorn beginnt ein Befehl nach 300 s oder, wenn der SMA schneller zurückfällt, nach der kürzesten Messung."""

    def test_420_s_oder_laenger_gemessen(self):
        ja, nein = TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK
        for name, erwartet, laeufe in (
                ("nichts gemessen", 420, []), ("wie am echten Gerät", 420, [sma_teil1(FOLGT)]),
                ("Laden", 500, [lauf(rueckfall={TE.NETZLADEN: (ja, 500), TE.ENTLADEN: (ja, 309)})]),
                ("Entladen", 500, [lauf(rueckfall={TE.ENTLADEN: (ja, 500)})]),
                ("Sperre", 500, [lauf(rueckfall={TE.ENTLADEN_SPERREN: (ja, 500)})]),
                ("die andere Sperre", 500, [lauf(rueckfall={TE.LADEN_SPERREN: (ja, 500)})]),
                ("danach kürzer", 500, [lauf(rueckfall={TE.ENTLADEN: (ja, 500)}), lauf(rueckfall={TE.ENTLADEN: (ja, 309)})]),
                ("danach gar nicht", 500, [lauf(rueckfall={TE.ENTLADEN: (ja, 500)}),
                                           lauf(rueckfall={TE.ENTLADEN: (nein, None)})])):
            with self.subTest(name):
                w = MS.werte(Sma(laeufe=laeufe).daten)
                self.assertEqual((w.verloren_s, w.pause_s, w.neu_ab_s), (erwartet, 60, 300))
        for name, neu_ab, laeufe in (
                ("viel kürzer", 200, [lauf(rueckfall={TE.ENTLADEN: (ja, 200)})]),
                ("höchstens 300 s", 300, [lauf(rueckfall={TE.ENTLADEN: (ja, 301)})]),
                ("mindestens zwei Sätze und eine Runde", 150, [lauf(rueckfall={TE.ENTLADEN: (ja, 120)})]),
                ("die kürzeste zählt", 180, [lauf(rueckfall={TE.NETZLADEN: (ja, 250), TE.ENTLADEN: (ja, 180)})]),
                ("auch aus einer Sperre", 180, [lauf(rueckfall={TE.LADEN_SPERREN: (ja, 180), TE.ENTLADEN: (ja, 309)})]),
                ("die letzte Messung", 300, [lauf(rueckfall={TE.ENTLADEN: (ja, 200)}),
                                             lauf(rueckfall={TE.ENTLADEN: (ja, 309)})]),
                ("fiel nicht zurück", 300, [lauf(rueckfall={TE.ENTLADEN: (nein, 200)})])):
            with self.subTest(name):
                w = MS.werte(Sma(laeufe=laeufe).daten)
                self.assertEqual((w.verloren_s, w.pause_s, w.neu_ab_s), (420, 60, neu_ab))
        for daten in (None, {}, {"sma": "kaputt"}, Kostal(rueckfall={TE.ENTLADEN: (ja, 200)}).daten,
                      Kostal(rueckfall={TE.ENTLADEN: (ja, 900)}).daten):
            self.assertEqual(MS.werte(daten), SK.WERTE_SMA)
        self.assertEqual(MS.werte(), SK.WERTE_SMA)

    def test_nie_kuerzer_als_ein_rueckfall_mit_dem_etwas_frei_ist(self):
        for s in range(300, 700, 7):
            for befehl in (TE.NETZLADEN, TE.ENTLADEN, TE.ENTLADEN_SPERREN):
                fall = Sma(rueckfall={befehl: (TE.FAELLT_ZURUECK, s)})
                self.assertGreaterEqual(MS.werte(fall.daten).verloren_s, s)
                if s >= MS.werte().verloren_s:
                    self.assertNotEqual(set(fall.freigabe().befehle), set(ALLE), "frei, obwohl er so lange braucht")


class Texte(unittest.TestCase):
    """Jeder Grund und jedes Ende sagt in einem Satz, was los ist, und in einem zweiten, was zu tun ist. Ist nichts mehr
    gesperrt, bleibt vom Ende nur, was war. Knöpfe und Felder heißen dabei wie in den Übersetzungen."""

    GEMEINSAM = ("haekchen_fehlt", "allein_fehlt", "probe_fehlt", "modell", "steuerung_weg", "modell_fehlt",
                 "firmware_fehlt", "test_fehlt", "kein_befehl", "nicht_in_dieser_fassung", "nicht_belegt",
                 "nicht_belegt_laden", "nicht_belegt_entladen", "nicht_belegt_laden_sperren", "laden_unklar",
                 "test_widerlegt", "test_widerlegt_teil_1", "rueckfall_unbelegt")
    AUFRUFER = ("geraetetest_laeuft", "befehl_laeuft")  # lehnt ``wr_steuern`` selbst ab
    EIGENE = {KS: ("byte_reihenfolge", "wartezeit", "ui_fehlt", "beenden_unbelegt", "beenden_widerlegt", "offen_fehlt",
                   "offen_ausserhalb", "netz_nicht_erlaubt", "grenze_unbelegt", "grenze_widerlegt"),
              MS: ("sperre_unbelegt", "sperre_widerlegt", "entladen_unklar", "test_widerlegt_entladen", "rueckfall_unbelegt_teil_1",
                   "rueckfall_zu_lang")}
    HERSTELLER = {KS: "Kostal", MS: "SMA"}
    KURZ = (SK.AUS, SK.BEREIT, SK.STEUERT, SK.WARTET, SK.GESTOERT, SK.GESPERRT, SK.BIS_AUTOMATIK, SK.BIS_FREIGABE)
    FREIGEBEN = ("{wr}-Steuerung wieder freigeben", "Re-enable {wr} control")
    # Namen, die es noch nicht gibt. Steht einer in den Übersetzungen, hier streichen: Dann prüft der Test ihn dort.
    KOMMT_NOCH = (
        FREIGEBEN, ("{wr}-Steuerung sofort beenden", "Stop {wr} control now"), ("{wr} steuern", "Control {wr}"),
        ("2.0 darf diesen Akku steuern", "2.0 may control this battery"),
        ("Nichts anderes steuert den Akku", "Nothing else controls the battery"),
        ("Netzladen und Entladen ins Netz sind bei mir erlaubt",
         "Grid charging and discharging to the grid are allowed for me"),
        ("{wr}-Gerätetest Teil 2 starten", "Start {wr} device test part 2"),
        ("Version der Oberfläche (UI) aus dem Web-Portal", "Version of the user interface (UI) from the web portal"))
    VON_HOME_ASSISTANT = ("Diagnosedaten herunterladen", "Download diagnostics")

    @staticmethod
    @lru_cache(maxsize=None)
    def enden():
        """Alles, was der Takt als Grund nennen kann, aus seinem Quelltext: So fällt ein neuer Code ohne Text auf."""
        baum = ast.parse(Path(SK.__file__).read_text(encoding="utf-8"))
        codes = set(SK.ENDEN)
        for n in ast.walk(baum):
            if isinstance(n, ast.Assign) and any(getattr(z, "attr", None) == "grund" for z in n.targets):
                wert = n.value
            elif isinstance(n, ast.Call) and getattr(n.func, "attr", None) == "_enden":
                wert = n.args[0]
            else:
                continue
            codes |= {x.value for x in ast.walk(wert) if isinstance(x, ast.Constant) and isinstance(x.value, str)}
            codes |= {getattr(SK, x.id) for x in ast.walk(wert) if isinstance(x, ast.Name) and x.id.isupper()}
        return codes

    @classmethod
    @lru_cache(maxsize=None)
    def codes(cls, modul):
        abgelehnt = re.findall(r'Abgelehnt\("(\w+)"', Path(SK.__file__).read_text(encoding="utf-8"))
        return ({*cls.enden(), *abgelehnt, *cls.AUFRUFER, *cls.GEMEINSAM, *cls.EIGENE[modul]}
                - {SK.GESPERRT})  # „gesperrt“ sagt nur der Zustand; bis wann und warum, sagen Sperr-Art und Grund

    def jeder(self, pruefen, kurz=False):
        for modul in self.HERSTELLER:
            for code in sorted({*self.codes(modul), *(self.KURZ if kurz else ())}):
                for de, ende in ((de, ende) for de in (True, False) for ende in (False, True)):
                    with self.subTest(modul=modul.__name__, code=code, de=de, ende=ende):
                        pruefen(modul, code, de, modul.text(code, de, ende=ende))

    def test_der_satz_passt_zum_ende(self):
        """Vertauschte Sätze sind alle für sich richtig; darum hier je ein Wort, das nur zu diesem Ende gehört."""
        for modul in self.HERSTELLER:
            for code, wort in (("verbindung", "geantwortet"), ("abgelehnt", "abgelehnt"), ("freigabe_weg", "durfte"),
                               ("keine_leistung", "keine Leistung"), ("soc_oben", "voll genug"),
                               ("soc_unten_sperre", "fast leer"), ("neu_laden", "neu geladen"),
                               ("herunterfahren", "beendet"), (SK.STILLSTAND, "eine Zeit lang"),
                               (SK.AUFGEGEBEN, "kam beim"), (SK.BEENDEN_WEG, "nahm")):
                with self.subTest(modul=modul.__name__, code=code):
                    self.assertIn(wort, modul.text(code, ende=True, nur_grund=True))
        self.assertIn("zu leer", MS.text("soc_unten", ende=True, nur_grund=True))

    def jedes_ende(self, pruefen):
        """Jedes Ende ohne die Aufforderung: So steht es da, sobald nichts mehr gesperrt ist. „Kam noch nicht an“ ist kein
        Ende: Da ist noch etwas zu tun."""
        for modul in self.HERSTELLER:
            for code in sorted(self.enden() - {SK.MISSLUNGEN}):
                for de in (True, False):
                    with self.subTest(modul=modul.__name__, code=code, de=de):
                        pruefen(modul, code, de, modul.text(code, de, ende=True, nur_grund=True))

    @staticmethod
    def namen(t, de):
        return re.findall("„([^“]+)“" if de else "“([^”]+)”", t)

    def test_enden_kennt_die_ausnahmen(self):
        self.assertLessEqual({"automatik", "steuerung_weg", SK.MISSLUNGEN, SK.FEHLER}, self.enden())

    def test_jeder_code_hat_einen_text(self):
        def pruefen(modul, code, de, t):
            self.assertNotIn(t.strip(), ("", code) if code not in self.KURZ else ("",))
            self.assertNotIn(t, (modul.text(code, not de), modul.text(code, not de, ende=True)))
            if de:
                self.assertIn(t, (modul.text(code), modul.text(code, ende=True)))

        self.jeder(pruefen, kurz=True)
        for modul in self.HERSTELLER:
            self.assertEqual(modul.text("neuer_code"), "neuer_code")
            self.assertEqual(modul.text("neuer_code", ende=True), "neuer_code")

    def test_am_ende_ein_eigener_text_nur_bei_steuerung_weg(self):
        """Als Grund, warum 2.0 nicht darf, führte „stelle auf „Automatik““ in die Irre: Da läuft noch gar nichts."""
        for modul in self.HERSTELLER:
            anders = {c for c in self.codes(modul) if modul.text(c) != modul.text(c, ende=True)}
            self.assertEqual(anders, {"steuerung_weg"})
            self.assertNotIn("Automatik", self.namen(modul.text("steuerung_weg"), True))
            self.assertNotIn("Automatic", self.namen(modul.text("steuerung_weg", False), False))
        for ende in (False, True):  # sonst sucht jemand die Einstellung vergeblich
            self.assertIn("(meist nur mit Installateur-Zugang)", KS.text("steuerung_weg", ende=ende))
            self.assertIn("(usually needs installer access)", KS.text("steuerung_weg", False, ende=ende))

    def test_kein_text_ohne_code(self):
        gemeinsam = self.codes(KS) & self.codes(MS)
        nur_grund = {f"{c}_nur_grund" for c in self.enden() - {SK.MISSLUNGEN}}
        self.assertEqual({c for c in SK.TEXTE if c not in (*gemeinsam, *self.KURZ, *nur_grund)}, set())
        self.assertEqual({c for c in SK.TEXTE if c in KS.TEXTE and c in MS.TEXTE}, set())
        for modul in self.HERSTELLER:
            self.assertLessEqual(set(modul.TEXTE), {*self.codes(modul), "steuerung_weg_ende", *nur_grund})

    def test_zwei_kurze_saetze(self):
        def pruefen(modul, code, de, t):
            saetze = re.split(r"(?<=[.?]) ", t)
            self.assertIn(len(saetze), (2, 3), t)
            for satz in saetze:
                self.assertRegex(satz, r"^[A-ZÄÖÜ„“2].*[.?]$")
            zwei_orte = code == "steuerung_weg" and "Home Assistant" in t  # nennt Web-Portal und Home Assistant
            self.assertLessEqual(len(t), 255 if zwei_orte else 230, t)

        self.jeder(pruefen)

    def test_der_hersteller_steht_da(self):
        def pruefen(modul, code, de, t):
            self.assertNotRegex(t, r"[{}]")
            for anderer, name in self.HERSTELLER.items():
                if anderer is not modul:
                    self.assertNotIn(name, t)

        self.jeder(pruefen, kurz=True)

    def test_keine_registernummern_keine_fachwoerter(self):
        nummern = {n for r in (KL.REGISTER, SL.REGISTER) for n, *_ in r.values()} | {*KW.ERLAUBT, *SW.ERLAUBT, SL.JA}

        def pruefen(modul, code, de, t):
            self.assertEqual({int(n) for n in re.findall(r"\d{3,}(?!\d| W)", t)} & nummern, set(), t)
            self.assertNotRegex(t, r"(?i)register|sollwert|setpoint|rückfall|fallback|belegt|proven|„auto“|“auto”|≠|byte")
            self.assertNotRegex(re.sub("[„“][^“”]*[“”]", "", t), "(?i)modbus")  # nur im Namen einer Einstellung

        self.jeder(pruefen, kurz=True)

    def test_namen_wie_in_den_uebersetzungen(self):
        def zeichenketten(x):
            return [s for v in x.values() for s in zeichenketten(v)] if isinstance(x, dict) else [x]

        ordner = _WURZEL / "custom_components" / "byd_hvs_manager" / "translations"
        texte = {de: zeichenketten(json.loads((ordner / datei).read_text(encoding="utf-8")))
                 for de, datei in ((True, "de.json"), (False, "en.json"))}

        def pruefen(modul, code, de, t):
            stelle = 0 if de else 1
            erlaubt = {n[stelle].replace("{wr}", self.HERSTELLER[modul]) for n in self.KOMMT_NOCH}
            for name in self.namen(t, de):
                zitiert = f"„{name}“" if de else f"“{name}”"
                self.assertTrue(name in erlaubt or name == self.VON_HOME_ASSISTANT[stelle] or any(
                    x == name or x.startswith(f"{name} (") or zitiert in x for x in texte[de]), name)

        self.jeder(pruefen, kurz=True)

    def test_beide_sprachen_nennen_gleich_viele_namen(self):
        for modul in self.HERSTELLER:
            for code in {*self.codes(modul), *self.KURZ}:
                for ende in (False, True):
                    de, en = (len(self.namen(modul.text(code, x, ende=ende), x)) for x in (True, False))
                    self.assertEqual(de, en, code)

    def test_das_ende_sagt_womit_es_weitergeht(self):
        """Bis „Automatik“ gesperrt: Akku-Modus und Auswahl. Bis zur Freigabe: der Knopf. Gar nicht gesperrt: nichts zu tun.

        Ohne Leistung war es die Auswahl von Hand; „Alles zurücksetzen“ stellt beides selbst auf „Automatik“."""
        nur = {"keine_leistung": (1,), "zuruecksetzen": ()}
        for modul, wr in self.HERSTELLER.items():
            for code in {*SK.ENDEN, SK.FEHLER}:
                art = SK.ENDEN.get(code, SK.BIS_FREIGABE)
                for de in (True, False):
                    with self.subTest(modul=modul.__name__, code=code, de=de):
                        t = modul.text(code, de, ende=True)
                        namen = self.namen(t, de)
                        self.assertEqual(self.FREIGEBEN[0 if de else 1].replace("{wr}", wr) in namen, art == SK.BIS_FREIGABE)
                        if art == SK.BIS_AUTOMATIK:
                            welche = nur.get(code, (0, 1))
                            self.assertEqual([x in namen for x in self.wege(wr, de)], [i in welche for i in (0, 1)])
                            self.assertEqual(("Automatik" if de else "Automatic") in namen, bool(welche))
                        self.assertEqual(("Es ist nichts zu tun" if de else "There is nothing to do") in t, art is None)

    def test_jedes_ende_auch_ohne_aufforderung(self):
        """Ist die Sperre weg, stünde „Drücke …“ sonst weiter da, obwohl nichts mehr zu tun ist."""
        aussage = {True: r"^(Das Beenden|Der (Akku|Befehl|Kostal|Ladestand|Modus|SMA)|Es war|Home Assistant wurde|Im "
                         r"(Kostal|SMA) stand|In 2\.0 ist|Jemand hat|Spätestens einige Minuten danach regelt er|"
                         r"2\.0 (durfte|wurde))\b",
                   False: r"^(An unexpected error|At most a few minutes later, it|Home Assistant was|No power was|"
                          r"Someone pressed|Stopping did not|The (battery|command|Kostal|mode|SMA|state of charge)|"
                          r"2\.0 was)\b"}

        def pruefen(modul, code, de, t):
            self.assertNotEqual(t, code)
            self.assertNotIn("nur_grund", t)
            self.assertNotEqual(t, modul.text(code, de, ende=True))
            saetze = re.split(r"(?<=[.?]) ", t)
            self.assertLessEqual(len(saetze), 2, t)
            for satz in saetze:  # er erzählt, was war; eine Aufforderung begänne mit dem Tätigkeitswort
                self.assertRegex(satz, aussage[de])
                self.assertRegex(satz, r"\.$")
            self.assertNotRegex(t, r"(?i)\b(dann|bitte|prüfe|warte|drücke|stelle|versuche|nichts zu tun|"
                                   r"please|then|check|wait|press|set “|try again|nothing to do)\b", t)
            self.assertLessEqual(len(t), 110, t)

        self.jedes_ende(pruefen)

    def test_eigener_text_auch_ohne_aufforderung(self):
        """Hat ein Hersteller für ein Ende einen eigenen Text, sagt er auch ohne Aufforderung dasselbe wie dieser."""
        def pruefen(modul, code, de, t):
            if code in modul.TEXTE:
                self.assertEqual(t, modul.TEXTE[f"{code}_nur_grund"][0 if de else 1])

        self.jedes_ende(pruefen)
        self.assertEqual(KS.text("soc_unten", ende=True, nur_grund=True),
                         "Der Ladestand war zu nah am Mindest-Ladestand des Kostal.")

    def test_ohne_aufforderung_nennt_nur_was_jemand_tat(self):
        """Ein Knopf im Text liest sich sonst wie „drück ihn“."""
        def pruefen(modul, code, de, t):
            wr = self.HERSTELLER[modul]
            erwartet = {"automatik": ("Automatik", "Automatic"), "zuruecksetzen": ("Alles zurücksetzen", "Reset everything"),
                        **dict.fromkeys(("knopf", SK.KNOPF_NICHTS), (f"{wr}-Steuerung sofort beenden",
                                                                     f"Stop {wr} control now"))}
            self.assertEqual(self.namen(t, de), [erwartet[code][0 if de else 1]] if code in erwartet else [])

        self.jedes_ende(pruefen)

    def test_ohne_aufforderung_dieselben_regeln_wie_sonst(self):
        def pruefen(modul, code, de, t):
            self.assertNotRegex(t, r"[{}]|\d{3,}")
            self.assertNotRegex(t, r"(?i)register|sollwert|setpoint|rückfall|fallback|belegt|proven|modbus|byte")
            self.assertNotIn({KS: "SMA", MS: "Kostal"}[modul], t)
            self.assertNotEqual(t, modul.text(code, not de, ende=True, nur_grund=True))

        self.jedes_ende(pruefen)
        for modul in self.HERSTELLER:
            self.assertIn(" 12 ", modul.text("hoechstdauer", ende=True, nur_grund=True))
            self.assertEqual(modul.text("neuer_code", ende=True, nur_grund=True), "neuer_code")
            # was kein Ende ist, bleibt wie es ist: Dort muss dastehen, was fehlt
            for code in self.codes(modul) - self.enden():
                self.assertEqual(modul.text(code, nur_grund=True), modul.text(code), code)

    def test_nach_der_sperre_steht_nur_noch_der_grund_da(self):
        """Der Weg des Sensors: Solange gesperrt ist, was zu tun ist, danach nur, was war."""
        for modul in self.HERSTELLER:
            takt = SK.Takt(modul.Regeln(modul.werte(180) if modul is KS else modul.werte()), None, jetzt=0.0,
                           sperre=(SK.BIS_FREIGABE, "folgt_nicht"))

            def zeigt():
                return modul.text(takt.grund, ende=True, nur_grund=takt.sperre is None)

            self.assertEqual(self.namen(zeigt(), True)[-1:], [f"{self.HERSTELLER[modul]}-Steuerung wieder freigeben"])
            takt.freigeben(1.0)
            self.assertEqual((takt.sperre, takt.grund), (None, "folgt_nicht"))
            self.assertEqual(zeigt(), "Der Akku tat nicht, was 2.0 verlangt hat.")

    def sensor(self, modul, takt, de=True):
        return modul.text(takt.grund, de, ende=True, nur_grund=takt.sperre is None)

    def bei_auto(self, modul, gelesen):
        """Eine Sperre läuft, dann „auto“; ab da liest er nur noch dies. (Takt, Uhrzeit nach zwei Minuten)"""
        werte = modul.werte(180) if modul is KS else modul.werte()
        fg = SK.Freigabe(True, befehle={SK.LADEN_SPERREN: 0}, sperre_direkt=True, offen=(6900.0, 6900.0))
        takt = SK.Takt(modul.Regeln(werte), fg, jetzt=0.0)
        takt.modus_waehlen(SK.LADEN_SPERREN, 1000.0)
        gut = ({"steuerung": 2, "soc": 50, "min_soc": 10, "akku_w": 0} if modul is KS else
               {"steuerung_verfuegbar": 1129, "soc": 50, "laden_w": 0, "entladen_w": 0})
        a = takt.runde(gut, 1000.0)
        takt.geschrieben(a, dict(a.satz), 1000.0)
        self.assertEqual((a.art, self.sensor(modul, takt)), ("befehl", ""))
        takt.modus_waehlen(SK.AUTO, 1010.0)
        t = 1010.0
        while (t := t + takt.naechste_s(t)) < 1130.0:
            self.assertEqual(takt.runde(gelesen, t).art, "nichts")
        return takt, gut, t

    def test_solange_das_beenden_aussteht_steht_da_was_zu_tun_ist(self):
        """Wer selbst „auto“ wählt, ist nie gesperrt. Der Akku führt den alten Befehl aber noch aus."""
        for modul, wr in self.HERSTELLER.items():
            for de, satz in ((True, f"Prüfe die Verbindung zum {wr}."), (False, f"Check the connection to the {wr}.")):
                with self.subTest(wr=wr, de=de):
                    takt, gut, t = self.bei_auto(modul, None)
                    self.assertEqual((takt.zustand, takt.sperre, takt.grund), (SK.GESTOERT, None, SK.MISSLUNGEN))
                    self.assertIn(satz, self.sensor(modul, takt, de))
                    a = takt.runde(gut, t)
                    takt.geschrieben(a, dict(a.satz), t)
                    self.assertEqual((a.art, takt.zustand, takt.grund), ("beenden", SK.BEREIT, "automatik"))
                    self.assertNotIn(satz, self.sensor(modul, takt, de))

    def test_kam_das_beenden_nie_an_steht_da_dass_er_selbst_uebernimmt(self):
        """Beide Gründe bleiben bis zum nächsten Befehl stehen: Der Satz muss gleich danach und viel später stimmen."""
        satz = {True: "Spätestens einige Minuten danach regelt er den Akku wieder selbst.",
                False: "At most a few minutes later, it controls the battery by itself again."}
        for modul in self.HERSTELLER:
            for code in (SK.AUFGEGEBEN, SK.BEENDEN_WEG):
                for de in (True, False):
                    self.assertTrue(modul.text(code, de, ende=True, nur_grund=True).endswith(f". {satz[de]}"))
            takt, _gut, _t = self.bei_auto(modul, {"steuerung": 0, "steuerung_verfuegbar": 1130})
            self.assertEqual((takt.zustand, takt.grund), (SK.BEREIT, SK.BEENDEN_WEG))
            self.assertIn(satz[True], self.sensor(modul, takt))

    def test_ohne_code_kein_text(self):
        """Vor dem ersten Ende und während jedes Befehls gibt es keinen Grund."""
        for modul in self.HERSTELLER:
            for de, ende, nur_grund in itertools.product((True, False), repeat=3):
                self.assertEqual(modul.text(None, de, ende=ende, nur_grund=nur_grund), "")

    @staticmethod
    def wege(wr, de):
        return ("Akku-Modus", f"{wr} Speicher-Steuermodus") if de else ("Battery mode", f"{wr} storage control mode")

    def test_die_leichte_sperre_nennt_alle_wege(self):
        for modul, wr in self.HERSTELLER.items():
            for de in (True, False):
                self.assertEqual(self.namen(modul.text(SK.BIS_AUTOMATIK, de), de), [
                    *self.wege(wr, de), "Automatik" if de else "Automatic",
                    self.FREIGEBEN[0 if de else 1].replace("{wr}", wr)])

    def test_nur_die_leichte_sperre_loest_sich_von_selbst(self):
        """Steht beides längst auf „Automatik“, wüsste sonst niemand, was er noch tun soll."""
        for modul in self.HERSTELLER:
            for de, satz in ((True, "Stehen beide schon dort, löst sich die Sperre nach einigen Minuten von selbst."),
                             (False, "If both are already set to it, the lock releases by itself after a few minutes.")):
                self.assertTrue(modul.text(SK.BIS_AUTOMATIK, de).endswith(f". {satz}"))
                self.assertNotRegex(modul.text(SK.BIS_FREIGABE, de), "von selbst|by itself")

    def test_genannt_wird_der_teil_der_es_misst(self):
        """Sonst drückt jemand denselben Knopf immer wieder. Wo kein Test hilft, steht auch keiner."""
        teil_1 = {"nicht_belegt", "nicht_belegt_laden", "nicht_belegt_entladen", "nicht_belegt_laden_sperren",
                  "test_widerlegt_teil_1", "test_widerlegt_entladen", "entladen_unklar", "laden_unklar", "rueckfall_unbelegt_teil_1",
                  "offen_fehlt", "test_fehlt"}
        teil_2 = {"test_widerlegt", "beenden_unbelegt", "beenden_widerlegt", "grenze_unbelegt", "grenze_widerlegt",
                  "sperre_unbelegt", "sperre_widerlegt", "rueckfall_unbelegt"}
        for modul, wr in self.HERSTELLER.items():
            for code in self.codes(modul):
                for de, namen in ((True, (f"{wr}-Gerätetest starten", f"{wr}-Gerätetest Teil 2 starten")),
                                  (False, (f"Start {wr} device test", f"Start {wr} device test part 2"))):
                    with self.subTest(code=code, wr=wr, de=de):
                        da = self.namen(modul.text(code, de), de)
                        self.assertEqual([n in da for n in namen], [code in teil_1, code in teil_2])

    def test_das_haekchen_fuer_den_schritt(self):
        """Ohne Häkchen lässt der Gerätetest „Netzladen“ aus, beim SMA auch „Entladen“."""
        laden = ("Netzladen ist bei mir erlaubt", "Grid charging is allowed for me")
        entladen = ("Entladen mit 500 W ist bei mir erlaubt, auch ins Netz",
                    "Discharging at 500 W is allowed for me, also into the grid")
        for modul, wr in self.HERSTELLER.items():
            for code in self.codes(modul):
                for i, de in enumerate((True, False)):
                    namen = self.namen(modul.text(code, de), de)
                    self.assertEqual(laden[i] in namen, code == "nicht_belegt_laden", code)
                    self.assertEqual(entladen[i] in namen, code == "nicht_belegt_entladen" and modul is MS, code)

    def test_entladen_beim_sma_nur_bei_sonne(self):
        """Entlädt der Akku ohnehin, sähe „Entladen 500 W“ aus wie eine Grenze von 500 W: Man drückte wieder vergeblich."""
        for modul in self.HERSTELLER:
            for code in self.codes(modul):
                for de, satz in ((True, "Der Akku muss dabei aus der Sonne laden."),
                                 (False, "The battery must be charging from the sun during the test.")):
                    self.assertEqual(satz in modul.text(code, de), code == "test_widerlegt_entladen", code)

    def test_zahlen_stimmen(self):
        minuten = MS.RUECKFALL_HOECHSTENS_S // 60
        for de in (True, False):
            for modul, w in ((KS, KS.werte(180)), (MS, MS.werte())):
                self.assertIn(f" {w.hoechstdauer_s // 3600} ", modul.text("hoechstdauer", de))
                self.assertIn(f" {SK.LEISTUNG_MIN_W} W", modul.text("leistung_klein", de))
            for code in ("rueckfall_unbelegt", "rueckfall_unbelegt_teil_1", "rueckfall_zu_lang"):
                self.assertIn(f" {minuten} ", MS.text(code, de))
            self.assertIn(f" {KG.LEISTUNG_W - KG.NAH_W:.0f} W", MS.text("entladen_unklar", de))  # ``wie_grenze``
            for w in (KS.OFFEN_MIN_W, KW.GRENZE_MAX_W):
                self.assertIn(f" {w:.0f} ", KS.text("offen_ausserhalb", de))
            self.assertIn(f" {KG.ENTLADEN_ABSTAND} ", KS.text("nicht_belegt_entladen", de))
            for s in KS.WARTEZEIT_S:
                self.assertIn(f" {s} ", KS.text("wartezeit", de))


if __name__ == "__main__":
    unittest.main()
