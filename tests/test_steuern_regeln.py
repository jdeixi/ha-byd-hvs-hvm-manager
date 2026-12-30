"""Regeln beider Hersteller fürs Steuern (kostal_steuern.Regeln, sma_steuern.Regeln): Grenzwerte, Sätze, „folgt er?“.

Jeder Satz, den die Regeln liefern, geht hier durch die Prüfung der Schreiber (``kostal_schreiben.pruefen``,
``sma_schreiben.satz_pruefen``). Am Ende laufen beide Regeln mit dem echten ``Takt`` durch alle Wechsel, und beim SMA wird
nach jedem einzelnen Register nachgesehen, was dann im Wechselrichter steht.

    python3 -m unittest discover -s tests -p "test_steuern_regeln.py" -v
"""

from __future__ import annotations

import importlib
import itertools
import os
from pathlib import Path
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
if str(_WURZEL / "tests") not in sys.path:
    sys.path.insert(0, str(_WURZEL / "tests"))
SK = importlib.import_module("fbm.steuern_kern")
KS = importlib.import_module("fbm.kostal_steuern")
MS = importlib.import_module("fbm.sma_steuern")
KW = importlib.import_module("fbm.kostal_schreiben")
SW = importlib.import_module("fbm.sma_schreiben")
TK = importlib.import_module("test_steuern_kern")  # Fahrt: der Takt mit gestellter Uhr

LADEN, ENTLADEN = "charge_from_grid", "discharge_to_grid"
KEIN_ENTLADEN, KEIN_LADEN = "block_discharging", "block_charging"
ALLE = (LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN)
ZWANG = (LADEN, ENTLADEN)

SOLL, LADE_MAX, ENTLADE_MAX = 1034, 1038, 1040
ART, LMIN, LMAX, EMIN, EMAX, NETZ = 41259, 40793, 40795, 40797, 40799, 40801
AUTOMATIK, ART_LADEN, ART_ENTLADEN = 1438, 2289, 2290
FREI_W = 10000
NIE = {1042, 1044, 40723, 40073, 40149, 40151, 40236, 40210, 41193, 41195, 41215}
OFFEN_K = (6900.0, 6800.0)

K, S = KS.Regeln(KS.werte(180)), MS.Regeln(MS.werte())
FG_K = TK.frei(offen=OFFEN_K)
FG_S = TK.frei(offen=(float(FREI_W), float(FREI_W)))
LEISTUNGEN = {LADEN: (100, 500, 1234, 1500, 3000), ENTLADEN: (100, 333, 500), KEIN_ENTLADEN: (0,), KEIN_LADEN: (0,)}


def kostal(**kw):
    return {"steuerung": 2, "soc": 60, "min_soc": 40.0, "akku_w": 0, **kw}


def sma(**kw):
    return {"steuerung_verfuegbar": 1129, "soc": 60, "laden_w": 0, "entladen_w": 0, **kw}


def sma_satz(art=AUTOMATIK, lmin=0, lmax=FREI_W, emin=0, emax=FREI_W):
    return {ART: art, LMIN: lmin, LMAX: lmax, EMIN: emin, EMAX: emax, NETZ: 0}


OFFEN_S = sma_satz()


class Werte(unittest.TestCase):
    def felder(self, werte, **erwartet):
        self.assertIsInstance(werte, SK.Werte)
        self.assertEqual({k: getattr(werte, k) for k in erwartet}, erwartet)

    GEMEINSAM = {"hoechstdauer_s": 43200, "leistung_warten_s": 60, "einschwingen_s": 60, "verbindung_ende_s": 900}

    def test_kostal(self):
        for wartezeit in (60, 180, 900):
            self.felder(KS.werte(wartezeit), lesen_s=15, verloren_s=wartezeit, pause_s=wartezeit + 60, neu_ab_s=wartezeit,
                        start_beenden=False, laden_ende_soc=95, entladen_start_soc=10, entladen_ende_soc=5,
                        sperre_ende_soc=5, **self.GEMEINSAM)

    def test_sma(self):
        self.felder(MS.werte(), lesen_s=30, schreiben_s=60, verloren_s=420, pause_s=60, neu_ab_s=300, start_beenden=True,
                    laden_ende_soc=90, entladen_start_soc=25, entladen_ende_soc=20, sperre_ende_soc=10, fenster_anzahl=4,
                    fenster_s=1200, **self.GEMEINSAM)

    def test_vorlage_kostal(self):
        self.assertEqual(SK.WERTE_KOSTAL, KS.werte(180))
        self.assertEqual(SK.WERTE_KOSTAL, KS.werte(None))  # ohne brauchbare Wartezeit im Dialog

    def test_sma_versucht_so_lange_wie_ein_rueckfall_dauern_darf(self):
        """Gäbe 2.0 früher auf, hielte der SMA den Befehl vielleicht noch."""
        self.assertEqual(SK.WERTE_SMA.verloren_s, MS.RUECKFALL_HOECHSTENS_S)

    def test_sma_beginnt_von_vorn_bevor_er_selbst_regelt(self):
        """Am echten Gerät waren es 309 s. Danach sagt die Akku-Leistung nichts mehr über den Befehl."""
        self.assertLess(SK.WERTE_SMA.neu_ab_s, 309)
        self.assertGreater(SK.WERTE_SMA.neu_ab_s, 2 * SK.WERTE_SMA.schreiben_s)  # ein verpasster Satz ist noch keine Lücke

    def test_regeln_tragen_sie(self):
        self.assertEqual((K.werte, S.werte), (KS.werte(180), MS.werte()))


class Lesbar(unittest.TestCase):
    def test_alles_da(self):
        for g in (kostal(), kostal(soc=0, min_soc=0.0, steuerung=0)):
            self.assertIs(K.lesbar(g), True)
        for g in (sma(), sma(soc=0), sma(soc_byd=50), sma(soc_byd=None)):
            self.assertIs(S.lesbar(g), True)

    def test_einer_fehlt(self):
        for r, g in ((K, kostal()), (S, sma())):
            for name in g:
                with self.subTest(name):
                    self.assertIs(r.lesbar({**g, name: None}), False)
                    self.assertIs(r.lesbar({k: v for k, v in g.items() if k != name}), False)

    def test_keine_brauchbare_zahl(self):
        for r, g, prozent in ((K, kostal(), ("soc", "min_soc")), (S, sma(), ("soc",))):
            for name in g:
                for wert in (True, float("nan"), float("inf"), "50"):
                    self.assertIs(r.lesbar({**g, name: wert}), False, (name, wert))
            for name in prozent:
                for wert, ok in ((-1, False), (0, True), (100, True), (101, False)):
                    self.assertIs(r.lesbar({**g, name: wert}), ok, (name, wert))

    def test_unmoeglich_grosse_zahl_ist_nicht_lesbar(self):
        """Ganze Zahlen haben in Python keine Grenze: 10^400 passt in keine Kommazahl, ``math.isfinite`` wirft dabei."""
        for riesig in (10 ** 400, -10 ** 400):
            for r, g in ((K, kostal()), (S, sma())):
                for name in g:
                    self.assertIs(r.lesbar({**g, name: riesig}), False, name)
                    for modus in ALLE:
                        self.assertIsNone(r.ende(modus, {**g, name: riesig}), (modus, name))
            for r, g in ((K, kostal(akku_w=riesig)), (S, sma(laden_w=riesig)), (S, sma(entladen_w=riesig))):
                self.assertIsNone(r.akku_w(g))
                self.assertIsNone(r.folgt(LADEN, 500, g, {}))
            self.assertIs(S.lesbar(sma(soc_byd=riesig)), True)  # der zweite Ladestand darf fehlen
            self.assertEqual(S.start(ENTLADEN, sma(soc=24, soc_byd=riesig)), "soc_unten")
            self.assertIsNone(S.start(LADEN, sma(soc=89, soc_byd=riesig)))
            satz = K.satz(LADEN, 500, FG_K)
            for register in satz:
                self.assertIs(K.zurueck_ok(satz, {**satz, register: riesig}), False)
            self.assertIs(K.folgt(LADEN, 500, kostal(), {LADE_MAX: riesig}), False)  # dann zählt der Befehl


class StartUndEnde(unittest.TestCase):
    def pruefen(self, r, modus, g, start, ende):
        with self.subTest(modus=modus, g=g):
            self.assertEqual(r.start(modus, g), start)
            self.assertEqual(r.ende(modus, g), ende)

    def ende(self, r, modus, g, ende):
        with self.subTest(modus=modus, g=g):
            self.assertEqual(r.ende(modus, g), ende)

    def test_kostal_entladen(self):
        for soc, start, ende in ((51, None, None), (50, None, None), (49, "soc_unten", None), (46, "soc_unten", None),
                                 (45, "soc_unten", "soc_unten"), (0, "soc_unten", "soc_unten")):
            self.pruefen(K, ENTLADEN, kostal(soc=soc), start, ende)
        self.pruefen(K, ENTLADEN, kostal(soc=50, min_soc=41.0), "soc_unten", None)
        self.pruefen(K, ENTLADEN, kostal(soc=15, min_soc=5.0), None, None)

    def test_sma_entladen(self):
        for soc, start, ende in ((26, None, None), (25, None, None), (24, "soc_unten", None), (20, "soc_unten", None),
                                 (19, "soc_unten", "soc_unten"), (0, "soc_unten", "soc_unten")):
            self.pruefen(S, ENTLADEN, sma(soc=soc), start, ende)

    def test_laden(self):
        for r, g, voll in ((K, kostal, 95), (S, sma, 90)):
            self.pruefen(r, LADEN, g(soc=voll - 1), None, None)
            self.pruefen(r, LADEN, g(soc=0), None, None)
            for soc in (voll, 100):
                self.pruefen(r, LADEN, g(soc=soc), "soc_oben", "soc_oben")

    def test_laden_sperren(self):
        for soc, ende in ((45, None), (44, "soc_unten_sperre"), (0, "soc_unten_sperre"), (100, None)):
            self.ende(K, KEIN_LADEN, kostal(soc=soc), ende)
        for soc, ende in ((10, None), (9, "soc_unten_sperre"), (0, "soc_unten_sperre"), (100, None)):
            self.ende(S, KEIN_LADEN, sma(soc=soc), ende)

    def test_entladen_sperren_geht_bei_jedem_ladestand(self):
        for soc in (0, 5, 50, 100):
            self.pruefen(K, KEIN_ENTLADEN, kostal(soc=soc), None, None)
            self.pruefen(S, KEIN_ENTLADEN, sma(soc=soc), None, None)

    def test_steuerung_weg(self):
        for modus in ALLE:
            for x in (0, 1, 3):
                self.ende(K, modus, kostal(steuerung=x), "steuerung_weg")
            for x in (1130, 0):
                self.ende(S, modus, sma(steuerung_verfuegbar=x), "steuerung_weg")

    def test_steuerung_weg_auch_wenn_etwas_fehlt(self):
        """Sie steht in jeder Runde fest, in der ihr Register lesbar war. Über den Ladestand sagt eine unvollständige Runde
        nichts, und ein nicht lesbares Register heißt nicht „weg“."""
        for r, g, name, da, weg in ((K, kostal(soc=0), "steuerung", 2, 0),
                                    (S, sma(soc=0), "steuerung_verfuegbar", 1129, 1130)):
            for modus, fehlt in itertools.product(ALLE, g):
                for ohne in ({**g, fehlt: None}, {k: v for k, v in g.items() if k != fehlt}):
                    self.ende(r, modus, ohne, None)
                    if fehlt != name:
                        self.ende(r, modus, {**ohne, name: weg}, "steuerung_weg")
                        self.ende(r, modus, {**ohne, name: da}, None)

    def test_sma_unten_zaehlt_der_kleinere_ladestand(self):
        for a, b in ((19, 60), (60, 19)):
            self.pruefen(S, ENTLADEN, sma(soc=a, soc_byd=b), "soc_unten", "soc_unten")
        for a, b in ((24, 60), (60, 24)):
            self.pruefen(S, ENTLADEN, sma(soc=a, soc_byd=b), "soc_unten", None)
        for a, b in ((9, 60), (60, 9)):
            self.ende(S, KEIN_LADEN, sma(soc=a, soc_byd=b), "soc_unten_sperre")

    def test_sma_oben_zaehlt_der_groessere(self):
        for a, b in ((90, 60), (60, 90)):
            self.ende(S, LADEN, sma(soc=a, soc_byd=b), "soc_oben")
        self.ende(S, LADEN, sma(soc=89, soc_byd=5), None)

    def test_sma_unmoeglicher_ladestand_des_byd_zaehlt_nicht(self):
        for byd, laden, entladen in ((101, None, None), (100, "soc_oben", None), (0, None, "soc_unten"), (-1, None, None),
                                     (float("nan"), None, None), (True, None, None)):
            self.ende(S, LADEN, sma(soc_byd=byd), laden)
            self.ende(S, ENTLADEN, sma(soc_byd=byd), entladen)

    def test_sma_ohne_byd(self):
        for g in (sma(soc=24), sma(soc=24, soc_byd=None)):
            self.pruefen(S, ENTLADEN, g, "soc_unten", None)
        for g in (sma(soc=89), sma(soc=89, soc_byd=None)):
            self.pruefen(S, LADEN, g, None, None)


class Leistung(unittest.TestCase):
    def test_minus_ist_laden(self):
        for w in (-2865, -1, 0, 498):
            self.assertEqual(K.akku_w(kostal(akku_w=w)), w)
        self.assertEqual(S.akku_w(sma(laden_w=563)), -563)
        self.assertEqual(S.akku_w(sma(entladen_w=440)), 440)
        self.assertEqual(S.akku_w(sma()), 0)

    def test_unbekannt(self):
        self.assertIsNone(K.akku_w(kostal(akku_w=None)))
        self.assertIsNone(S.akku_w(sma(laden_w=None)))
        self.assertIsNone(S.akku_w(sma(entladen_w=None)))


class Saetze(unittest.TestCase):
    def test_kostal(self):
        laden, entladen = OFFEN_K
        for w in LEISTUNGEN[LADEN]:
            self.assertEqual(K.satz(LADEN, w, FG_K), {SOLL: -w, LADE_MAX: laden, ENTLADE_MAX: entladen})
        for w in LEISTUNGEN[ENTLADEN]:
            self.assertEqual(K.satz(ENTLADEN, w, FG_K), {SOLL: w, LADE_MAX: laden, ENTLADE_MAX: entladen})
        self.assertEqual(K.satz(KEIN_ENTLADEN, 0, FG_K), {LADE_MAX: laden, ENTLADE_MAX: 0})
        self.assertEqual(K.satz(KEIN_LADEN, 0, FG_K), {LADE_MAX: 0, ENTLADE_MAX: entladen})

    def test_kostal_beenden(self):
        offen = {LADE_MAX: OFFEN_K[0], ENTLADE_MAX: OFFEN_K[1]}
        for modus in (KEIN_ENTLADEN, KEIN_LADEN):
            self.assertEqual(K.beenden(modus, FG_K), offen)
        for modus in (LADEN, ENTLADEN, None):  # None: Es könnte ein Sollwert stehen
            self.assertEqual(K.beenden(modus, FG_K), {SOLL: 0, **offen})

    def test_sma(self):
        for w in LEISTUNGEN[LADEN]:
            self.assertEqual(S.satz(LADEN, w, FG_S), sma_satz(ART_LADEN, lmin=w, lmax=w))
        for w in LEISTUNGEN[ENTLADEN]:
            self.assertEqual(S.satz(ENTLADEN, w, FG_S), sma_satz(ART_ENTLADEN, emin=w, emax=w))
        self.assertEqual(S.satz(KEIN_ENTLADEN, 0, FG_S), sma_satz(emax=0))
        self.assertEqual(S.satz(KEIN_LADEN, 0, FG_S), sma_satz(lmax=0))
        for modus in (*ALLE, None):
            self.assertEqual(S.beenden(modus, FG_S), OFFEN_S)

    def test_sma_ganze_watt(self):
        self.assertEqual(S.satz(LADEN, 499.6, FG_S), sma_satz(ART_LADEN, lmin=500, lmax=500))

    def test_kein_satz(self):
        """Ohne Leistung, für andere Modi und (Kostal) ohne offene Grenzen lieber ein Fehler als ein falscher Satz."""
        for r, fg in ((K, FG_K), (S, FG_S)):
            for modus, w in ((LADEN, 0), (ENTLADEN, 0), (LADEN, -500), (LADEN, float("nan")), ("auto", 500),
                             ("pv_charge_limit", 500)):
                with self.subTest(modus=modus, w=w), self.assertRaises(ValueError):
                    r.satz(modus, w, fg)
        ohne = TK.frei(offen=None)
        for modus in ALLE:
            for tun in (lambda: K.satz(modus, 500, ohne), lambda: K.beenden(modus, ohne)):
                with self.assertRaises(ValueError):
                    tun()

    def test_jeder_satz_geht_durch_den_schreiber(self):
        for modus in ALLE:
            for w in (*LEISTUNGEN[modus], *((250.4, 499.6) if modus in ZWANG else ())):
                hoechstens = 3000 if modus == LADEN else 500
                with self.subTest(modus=modus, w=w):
                    k, s = K.satz(modus, w, FG_K), S.satz(modus, w, FG_S)
                    for register, wert in k.items():
                        KW.pruefen(register, wert, hoechstens)
                    s = SW.satz_pruefen(s, hoechstens)
                    self.assertFalse(NIE & (set(k) | set(s)))
                    if modus in ZWANG:
                        self.assertAlmostEqual(abs(k[SOLL]), w, delta=1)
                        self.assertAlmostEqual(s[LMIN if modus == LADEN else EMIN], w, delta=1)
        for modus in (*ALLE, None):
            for register, wert in K.beenden(modus, FG_K).items():
                KW.pruefen(register, wert)
            SW.satz_pruefen(S.beenden(modus, FG_S))


class Zurueck(unittest.TestCase):
    def test_kostal_sollwert(self):
        for modus, w in ((LADEN, 1500), (ENTLADEN, 500)):
            satz = K.satz(modus, w, FG_K)
            for um, ok in ((0, True), (1, True), (-1, True), (1.5, False), (-1.5, False), (300, False)):
                with self.subTest(modus=modus, um=um):
                    self.assertIs(K.zurueck_ok(satz, {**satz, SOLL: satz[SOLL] + um}), ok)

    def test_kostal_grenzen(self):
        """Niedriger ist in Ordnung (er zeigt die gerade gültige Grenze), höher nicht."""
        for modus in ALLE:
            satz = K.satz(modus, 500 if modus in ZWANG else 0, FG_K)
            for register in (LADE_MAX, ENTLADE_MAX):
                for um, ok in ((0, True), (1, True), (1.5, False), (4000, False)):
                    with self.subTest(modus=modus, register=register, um=um):
                        self.assertIs(K.zurueck_ok(satz, {**satz, register: satz[register] + um}), ok)
                self.assertIs(K.zurueck_ok(satz, {**satz, register: 0.0}), True)

    def test_kostal_nicht_lesbar_ist_falsch(self):
        for modus in ALLE:
            satz = K.satz(modus, 500 if modus in ZWANG else 0, FG_K)
            for register in satz:
                self.assertIs(K.zurueck_ok(satz, {**satz, register: None}), False)
                self.assertIs(K.zurueck_ok(satz, {r: w for r, w in satz.items() if r != register}), False)

    def test_sma_immer(self):
        for modus in ALLE:
            self.assertIs(S.zurueck_ok(S.satz(modus, 500 if modus in ZWANG else 0, FG_S), {}), True)


class Vollladen(unittest.TestCase):
    """Z-218: Nur solange das Vollladen selbst lädt (``bis_voll``), endet das Laden nicht bei 95 bzw. 90 %."""

    def test_ende(self):
        for r, g, oben in ((K, kostal, 95), (S, sma, 90)):
            for soc in (oben, 99, 100):
                with self.subTest(oben=oben, soc=soc):
                    self.assertEqual(r.ende(LADEN, g(soc=soc)), "soc_oben")
                    self.assertEqual(r.ende(LADEN, {**g(soc=soc), "bis_voll": False}), "soc_oben")
                    self.assertIsNone(r.ende(LADEN, {**g(soc=soc), "bis_voll": True}))
                    self.assertIsNone(r.start(LADEN, {**g(soc=soc), "bis_voll": True}))
        self.assertIsNone(S.ende(LADEN, {**sma(soc=57, soc_byd=100), "bis_voll": True}))

    def test_alles_andere_endet_wie_sonst(self):
        weg = ((K, kostal(steuerung=0)), (S, sma(steuerung_verfuegbar=1130)))
        for r, g in weg:
            self.assertEqual(r.ende(LADEN, {**g, "bis_voll": True}), "steuerung_weg")
        for r, g in ((K, kostal(soc=5)), (S, sma(soc=5))):
            self.assertEqual(r.ende(ENTLADEN, {**g, "bis_voll": True}), r.ende(ENTLADEN, g))
            self.assertIsNotNone(r.ende(ENTLADEN, g))

    def test_folgt(self):
        """Fast voll nimmt der Akku immer weniger auf: Das ist kein „folgt nicht“. Entlädt er stattdessen, schon."""
        satz = K.satz(LADEN, 500, FG_K)
        for akku_w, erwartet in ((-500, None), (0, None), (300, None), (301, False)):
            with self.subTest(akku_w=akku_w):
                self.assertIs(K.folgt(LADEN, 500, {**kostal(soc=95, akku_w=akku_w), "bis_voll": True}, satz), erwartet)
                g = sma(soc=90, laden_w=max(0, -akku_w), entladen_w=max(0, akku_w))
                self.assertIs(S.folgt(LADEN, 500, {**g, "bis_voll": True}, {}), erwartet)
        self.assertIs(K.folgt(LADEN, 500, {**kostal(soc=94, akku_w=0), "bis_voll": True}, satz), False)
        self.assertIs(S.folgt(LADEN, 500, {**sma(soc=89, laden_w=0, entladen_w=0), "bis_voll": True}, {}), False)


class Folgt(unittest.TestCase):
    def kostal(self, modus, w, akku_w, erwartet, **grenzen):
        zurueck = {LADE_MAX: grenzen.get("laden", OFFEN_K[0]), ENTLADE_MAX: grenzen.get("entladen", OFFEN_K[1])}
        with self.subTest(modus=modus, w=w, akku_w=akku_w, **grenzen):
            self.assertIs(K.folgt(modus, w, kostal(akku_w=akku_w), zurueck), erwartet)

    def sma(self, modus, w, akku_w, erwartet, **kw):
        g = sma(laden_w=max(0, -akku_w), entladen_w=max(0, akku_w), **kw)
        with self.subTest(modus=modus, w=w, akku_w=akku_w, **kw):
            self.assertIs(S.folgt(modus, w, g, {}), erwartet)

    def test_kostal_laden_und_entladen(self):
        for modus, richtung in ((LADEN, -1), (ENTLADEN, 1)):
            for akku_w, erwartet in ((498, True), (51, True), (50, False), (0, False), (-50, False), (-51, False),
                                     (-2000, False)):
                self.kostal(modus, 500, richtung * akku_w, erwartet)

    def test_weniger_in_der_richtigen_richtung_ist_nie_ein_fehler(self):
        self.kostal(LADEN, 3000, -200, True)
        self.sma(LADEN, 3000, -300, True)
        self.sma(ENTLADEN, 500, 200, True)

    def test_kleine_befehle_zaehlen_nicht(self):
        for modus in ZWANG:
            for w, erwartet in ((199, None), (200, False)):
                self.kostal(modus, w, 0, erwartet)
                self.sma(modus, w, 0, erwartet)

    def test_kostal_massstab_ist_die_kleinere_grenze(self):
        """Kalter oder fast voller Akku: Die zurückgelesene Grenze dieser Richtung liegt unter dem Befehl."""
        self.kostal(LADEN, 1500, 0, None, laden=199.0)
        self.kostal(LADEN, 1500, 0, False, laden=200.0)
        self.kostal(LADEN, 1500, 0, False, entladen=0.0)
        self.kostal(ENTLADEN, 500, 0, None, entladen=199.0)
        self.kostal(ENTLADEN, 500, 0, False, entladen=200.0)
        self.kostal(ENTLADEN, 500, 0, False, laden=0.0)
        for modus in ZWANG:  # nicht zurückgelesen: dann ist es der Befehl
            self.kostal(modus, 500, 0, False, laden=None, entladen=None)

    def test_sperren(self):
        for pruefen in (self.kostal, self.sma):
            for modus, richtung in ((KEIN_ENTLADEN, 1), (KEIN_LADEN, -1)):
                for akku_w, erwartet in ((301, False), (2000, False), (300, True), (0, True), (-3000, True)):
                    pruefen(modus, 0, richtung * akku_w, erwartet)

    def test_sma_laden_und_entladen(self):
        for modus, richtung in ((LADEN, -1), (ENTLADEN, 1)):
            for akku_w, erwartet in ((560, True), (440, True), (100, True), (99, False), (0, False), (-400, False)):
                self.sma(modus, 500, richtung * akku_w, erwartet)

    def test_sma_laden_nicht_ab_90(self):
        self.sma(LADEN, 500, 0, False, soc=89)
        self.sma(LADEN, 500, 0, None, soc=90)
        self.sma(LADEN, 500, 0, None, soc=60, soc_byd=90)
        self.sma(ENTLADEN, 500, 0, False, soc=95)

    def test_ohne_messwert(self):
        for modus in ALLE:
            w = 500 if modus in ZWANG else 0
            self.assertIsNone(K.folgt(modus, w, kostal(akku_w=None), K.satz(modus, w, FG_K)))
            self.assertIsNone(S.folgt(modus, w, sma(laden_w=None), {}))


# ---- Reihenfolge beim SMA --------------------------------------------------------------------------------------------


def schrittweise(tc, davor, folge):
    """Register für Register anwenden; nach jedem muss stimmen, was im Wechselrichter steht. → Endstand"""
    da, neu = dict(davor), dict(folge)
    for register, wert in folge:
        da[register] = wert
        tc.assertLessEqual(da[LMIN], da[LMAX], folge)
        tc.assertLessEqual(da[EMIN], da[EMAX], folge)
        if da[ART] != AUTOMATIK:  # die größte Leistung ist die alte oder die neue, nie eine offene Grenze
            kleinste, groesste = (LMIN, LMAX) if da[ART] == ART_LADEN else (EMIN, EMAX)
            tc.assertLessEqual(da[groesste], max(davor[kleinste], neu[kleinste]), "laden/entladen mit offener Grenze")
    return da


class Reihenfolge(unittest.TestCase):
    SAETZE = [OFFEN_S, sma_satz(emax=0), sma_satz(lmax=0),
              *(sma_satz(ART_LADEN, lmin=w, lmax=w) for w in LEISTUNGEN[LADEN]),
              *(sma_satz(ART_ENTLADEN, emin=w, emax=w) for w in LEISTUNGEN[ENTLADEN])]

    def test_alle_paare(self):
        for davor, satz in itertools.product(self.SAETZE, repeat=2):
            with self.subTest(davor=davor, satz=satz):
                folge = SW.reihenfolge(satz, laden_max_w=3000, vorher=davor)
                self.assertEqual(sorted(r for r, _w in folge), sorted(SW.ERLAUBT), "jedes Register genau einmal")
                self.assertEqual(schrittweise(self, davor, folge), satz)

    def test_beim_senken_kleinste_vor_groesster(self):
        for art, kleinste, groesste, paare in ((ART_LADEN, "lmin", "lmax", ((3000, 500), (1500, 1234), (500, 100))),
                                               (ART_ENTLADEN, "emin", "emax", ((500, 100), (333, 100)))):
            register = {"lmin": LMIN, "lmax": LMAX, "emin": EMIN, "emax": EMAX}
            for hoch, tief in paare:
                davor, satz = (sma_satz(art, **{kleinste: w, groesste: w}) for w in (hoch, tief))
                regs = [r for r, _w in SW.reihenfolge(satz, laden_max_w=3000, vorher=davor)]
                self.assertLess(regs.index(register[kleinste]), regs.index(register[groesste]))
                regs = [r for r, _w in SW.reihenfolge(davor, laden_max_w=3000, vorher=satz)]
                self.assertLess(regs.index(register[groesste]), regs.index(register[kleinste]))

    def test_ohne_vorher_wie_im_geraetetest(self):
        for satz in self.SAETZE:
            regs = {AUTOMATIK: [ART, LMIN, EMIN, LMAX, EMAX, NETZ], ART_LADEN: [LMAX, LMIN, ART, EMIN, EMAX, NETZ],
                    ART_ENTLADEN: [EMAX, EMIN, ART, LMIN, LMAX, NETZ]}[satz[ART]]
            for folge in (SW.reihenfolge(satz, laden_max_w=3000), SW.reihenfolge(satz, laden_max_w=3000, vorher=None)):
                self.assertEqual(folge, [(r, satz[r]) for r in regs])


# ---- Regeln und Takt zusammen ----------------------------------------------------------------------------------------


class MitTakt(unittest.TestCase):
    """Echte Regeln im echten Takt. ``Fahrt`` prüft in jeder Runde Laufnummer, Satz, ``laden_max_w`` und ``vorher``."""

    WEGE = [(a, b) for a in (LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN, "auto")
            for b in (LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN, "auto") if a != b]

    def passend(self, h, f):
        """Der Akku tut, was befohlen ist."""
        w = {LADEN: -f.takt.leistung_w, ENTLADEN: f.takt.leistung_w}.get(f.takt.modus, 0)
        return kostal(akku_w=w) if h == "kostal" else sma(laden_w=max(0, -w), entladen_w=max(0, w))

    def fahrt(self, h, direkt=False, start=0.0):
        steht = {"da": sma_satz(ART_LADEN, lmin=3000, lmax=3000)}  # ein Rest von vor dem Start

        def schreiben(a):
            self.assertFalse(NIE & set(a.satz))
            if h == "kostal":
                for register, wert in a.satz.items():
                    KW.pruefen(register, wert, a.laden_max_w)
            else:
                folge = SW.reihenfolge(a.satz, laden_max_w=a.laden_max_w, vorher=a.vorher)
                steht["da"] = schrittweise(self, steht["da"], folge)

        f = TK.Fahrt(h, regeln=K if h == "kostal" else S, freigabe=TK.frei(direkt, offen=OFFEN_K if h == "kostal" else
                                                                           (float(FREI_W), float(FREI_W))),
                     start=start, beim_schreiben=schreiben)
        f.steht = steht
        return f

    def runden(self, h, f, dauer):
        bis = f.t + dauer
        while f.t + f.takt.naechste_s(f.t) <= bis:
            f.runde(f.t + f.takt.naechste_s(f.t), **self.passend(h, f))
        f.t = bis

    def test_alle_wechsel_und_leistungen(self):
        for h, direkt in itertools.product(("kostal", "sma"), (False, True)):
            f = self.fahrt(h, direkt)
            for von, nach in self.WEGE:
                for modus in (von, nach):
                    with self.subTest(h=h, direkt=direkt, von=von, nach=nach, modus=modus):
                        f.modus(modus)
                        self.runden(h, f, 5)
                        for w in {LADEN: (500, 3000, 1500, 100, 1234), ENTLADEN: (500, 100, 333)}.get(modus, ()):
                            f.leistung(w)
                            self.runden(h, f, 40)
                            self.assertEqual(f.buch[-1][1:], ("befehl", f.regeln.satz(modus, w, f.fg)))
                        self.runden(h, f, 300)
                        self.assertIsNone(f.takt.sperre, f.takt.grund)
                        self.assertEqual(f.takt.modus, modus)
                        self.assertEqual(f.takt.zustand, "bereit" if modus == "auto" else "steuert")
                        if h == "sma":
                            erwartet = OFFEN_S if modus == "auto" else S.satz(modus, f.takt.leistung_w, f.fg)
                            self.assertEqual(f.steht["da"], erwartet)

    def bereit(self, h):
        f = self.fahrt(h)
        f.modus(LADEN, 10)
        f.leistung(500)
        self.runden(h, f, 100)
        f.modus("auto")
        self.runden(h, f, 800)
        f.ruhig()
        return f

    def test_startregeln_vor_dem_ersten_schreiben(self):
        for h, modus, g, code in (
                ("kostal", ENTLADEN, kostal(soc=49), "soc_unten"), ("kostal", LADEN, kostal(soc=95), "soc_oben"),
                ("kostal", KEIN_LADEN, kostal(soc=44), "soc_unten_sperre"),
                *(("kostal", m, kostal(steuerung=0), "steuerung_weg") for m in ALLE),
                ("sma", ENTLADEN, sma(soc=24), "soc_unten"), ("sma", LADEN, sma(soc=60, soc_byd=90), "soc_oben"),
                ("sma", KEIN_LADEN, sma(soc=60, soc_byd=9), "soc_unten_sperre"),
                *(("sma", m, sma(steuerung_verfuegbar=1130), "steuerung_weg") for m in ALLE)):
            with self.subTest(h=h, modus=modus, code=code):
                f = self.bereit(h)
                n = len(f.buch)
                f.modus(modus)
                if modus in ZWANG:
                    f.leistung(500)
                f.laufen(f.t + 50, **g)
                self.assertEqual((f.seit(n), f.takt.sperre, f.takt.grund), ([], "bis_automatik", code))
                f.ruhig("gesperrt")

    def test_entladen_laeuft_zwischen_start_und_ende_weiter(self):
        """Beginnen darf es erst ab dem höheren Ladestand, einmal begonnen läuft es bis zum niedrigeren."""
        for h, g, laeuft, ende in (("kostal", kostal, 46, 45), ("sma", sma, 20, 19)):
            f = self.bereit(h)
            f.modus(ENTLADEN)
            f.leistung(500)
            w = {"akku_w": 500} if h == "kostal" else {"entladen_w": 440}
            f.runde(**g(soc=60, **w))
            f.runde(f.t + 61, **g(soc=laeuft, **w))
            self.assertEqual((f.takt.modus, f.buch[-1][1]), (ENTLADEN, "befehl"))
            f.runde(f.t + 30, **g(soc=ende, **w))
            f.laufen(f.t + 20, **g(soc=ende, **w))
            self.assertEqual(f.buch[-1][1:], ("beenden", f.regeln.beenden(ENTLADEN, f.fg)))
            self.assertEqual((f.takt.modus, f.takt.grund), ("auto", "soc_unten"))

    def test_sma_weniger_leistung_nach_einer_luecke(self):
        """Nach 330 s hält er den alten Satz vielleicht noch (hier immer): Beim Senken steht auch dann nie kleinste über
        größter Leistung."""
        for modus, hoch, tief in ((LADEN, 3000, 500), (ENTLADEN, 500, 100)):
            with self.subTest(modus=modus):
                f = self.bereit("sma")
                f.modus(modus)
                f.leistung(hoch)
                f.runde(**self.passend("sma", f))
                t0 = f.t
                f.runde(t0 + 300, netz=False)
                f.leistung(tief)
                f.runde(t0 + 330, **self.passend("sma", f))  # ``schrittweise`` sieht nach jedem Register nach
                self.assertEqual(f.steht["da"], S.satz(modus, tief, f.fg))

    def test_folgt_nicht_am_echten_urteil(self):
        for h, modus, steht in (("kostal", LADEN, kostal()), ("sma", LADEN, sma()),
                                ("kostal", KEIN_ENTLADEN, kostal(akku_w=900)), ("sma", KEIN_ENTLADEN, sma(entladen_w=900))):
            with self.subTest(h=h, modus=modus):
                f = self.bereit(h)
                f.modus(modus)
                if modus in ZWANG:
                    f.leistung(500)
                t0 = f.t
                f.laufen(t0 + 60, **steht)
                self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
                f.laufen(t0 + 200, **steht)
                self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), ("auto", "bis_freigabe", "folgt_nicht"))


if __name__ == "__main__":
    unittest.main()
