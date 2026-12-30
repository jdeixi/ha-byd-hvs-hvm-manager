"""Vollladen über einen Kostal oder SMA (Z-218), die Regeln ohne Home Assistant: Wann darf über 95/90 % geladen werden, wann ist
Schluss, welcher Lauf zählt?

    python3 -m unittest discover -s tests -p "test_vollladen_wr_kern.py" -v
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import vollladen_s1 as S1  # noqa: E402

VW = S1.B.kern_laden("vollladen_wr_kern")
NACHT = datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc)
AUFGANG = NACHT + timedelta(hours=6)
STAND = VW.Stand(unser=True, automatik=False, soc=60.0, akku_w=-1500.0, zelle_v=3.35, zelle_alter_s=10.0, oben_ab=95, zeit=NACHT)


def lauf(**kw):
    return VW.Lauf(1000.0, **{"sonne": AUFGANG, **kw})


def runden(lf, stand, von, bis, schritt=15.0):
    """→ Ergebnis der letzten Runde; jede Runde ``schritt`` Sekunden nach der vorigen."""
    t, erg = von, None
    while t <= bis:
        erg = VW.runde(lf, stand, t)
        t += schritt
    return erg


class DarfUeber(unittest.TestCase):
    def test_nur_solange_alles_stimmt(self):
        for aenderung, erwartet, grund in (
                ({}, True, None), ({"soc": 99.0}, True, None), ({"unser": False}, False, VW.VERSTELLT),
                ({"zelle_alter_s": 180.0}, True, None), ({"zelle_alter_s": 181.0}, False, VW.ZELLEN),
                ({"akku_w": None}, True, None), ({"soc": None}, True, None)):
            with self.subTest(**aenderung):
                lf = lauf()
                self.assertEqual(VW.runde(lf, replace(STAND, **aenderung), 1015.0), (erwartet, None))
                self.assertEqual((lf.bis_voll, lf.grund), (erwartet, grund))

    def test_zelle_darf_kurz_fehlen(self):
        lf, ohne = lauf(), replace(STAND, soc=97.0, zelle_v=None, zelle_alter_s=float("inf"))
        self.assertEqual(VW.runde(lf, STAND, 1015.0), (True, None))
        for t, erwartet in ((1030.0, True), (1135.0, True), (1136.0, False), (1300.0, False)):
            self.assertEqual(VW.runde(lf, ohne, t), (erwartet, None), t)
        self.assertEqual(lf.grund, VW.ZELLEN)
        self.assertEqual(VW.runde(lf, STAND, 1315.0), (True, None))  # wieder da, bevor jemand beendet hat
        self.assertIsNone(lf.grund)

    def test_ohne_eine_einzige_zelle(self):
        lf, ohne = lauf(), replace(STAND, zelle_v=None, zelle_alter_s=float("inf"))
        self.assertEqual(VW.runde(lf, ohne, 1120.0), (True, None))  # zählt ab dem Beginn
        self.assertEqual(VW.runde(lf, ohne, 1121.0), (False, None))

    def test_beenden_ist_unterwegs(self):
        """Akku-Modus steht schon auf „Automatik“: Der Schreib-Takt soll nicht noch „voll genug“ melden und sperren."""
        lf, ende = lauf(), replace(STAND, soc=100.0, automatik=True, unser=False)
        self.assertEqual(VW.runde(lf, replace(STAND, soc=100.0), 1015.0), (True, None))
        for t, erwartet in ((1030.0, True), (1090.0, True), (1091.0, False)):
            self.assertEqual(VW.runde(lf, ende, t), (erwartet, None), t)
        self.assertIsNone(lf.grund)

    def test_beenden_hebt_nichts_auf(self):
        lf = lauf()  # durfte noch nie darüber
        self.assertEqual(VW.runde(lf, replace(STAND, automatik=True), 1015.0), (False, None))

    def test_danach_laedt_jemand_anderes(self):
        lf = lauf()
        VW.runde(lf, STAND, 1015.0)
        lf.vorbei = True
        self.assertEqual(VW.runde(lf, STAND, 1030.0), (False, None))

    def test_regeln_fragen_nur_das(self):
        for g, erwartet in (({}, False), ({"bis_voll": True}, True), ({"bis_voll": False}, False), ({"bis_voll": 1}, False)):
            self.assertIs(VW.darf_ueber(g), erwartet)


class Schluss(unittest.TestCase):
    def test_voll_genug_oder_steht(self):
        for soc, oben, erwartet in ((97.0, 95, VW.VOLL_GENUG), (99.0, 90, VW.VOLL_GENUG), (96.9, 95, VW.STEHT), (90.0, 90, VW.STEHT),
                                    (94.9, 95, None), (89.0, 90, None)):
            with self.subTest(soc=soc, oben=oben):
                s = replace(STAND, soc=soc, oben_ab=oben, akku_w=-99.0)
                lf = lauf()
                self.assertEqual(runden(lf, s, 1000.0, 1599.0), (True, None))
                self.assertEqual(VW.runde(lf, s, 1600.0), (True, erwartet))

    def test_wer_noch_laedt_steht_nicht(self):
        for akku_w, steht in ((-100.0, False), (-99.0, True), (0.0, True), (400.0, True), (None, False)):
            with self.subTest(akku_w=akku_w):
                erg = runden(lauf(), replace(STAND, soc=98.0, akku_w=akku_w), 1000.0, 1700.0)
                self.assertEqual(erg, (True, VW.VOLL_GENUG if steht else None))

    def test_eine_runde_mit_strom_zaehlt_von_vorn(self):
        lf, still = lauf(), replace(STAND, soc=98.0, akku_w=0.0)
        runden(lf, still, 1000.0, 1500.0)
        VW.runde(lf, replace(still, akku_w=-500.0), 1510.0)
        self.assertEqual(runden(lf, still, 1525.0, 2110.0), (True, None))
        self.assertEqual(VW.runde(lf, still, 2125.0), (True, VW.VOLL_GENUG))

    def test_nach_einer_luecke_zaehlt_es_von_vorn(self):
        for luecke, erwartet in ((120.0, VW.VOLL_GENUG), (121.0, None)):
            with self.subTest(luecke=luecke):
                lf, still = lauf(), replace(STAND, soc=98.0, akku_w=0.0)
                runden(lf, still, 1000.0, 1495.0)
                self.assertEqual(runden(lf, still, 1495.0 + luecke, 1700.0), (True, erwartet))

    def test_sonnenaufgang(self):
        for zeit, erwartet in ((AUFGANG - timedelta(seconds=1), None), (AUFGANG, VW.SONNE), (AUFGANG + timedelta(hours=1), VW.SONNE)):
            self.assertEqual(VW.runde(lauf(), replace(STAND, zeit=zeit), 1015.0), (True, erwartet))
            self.assertEqual(VW.runde(lauf(hand=True, sonne=None), replace(STAND, zeit=zeit), 1015.0), (True, None))

    def test_schluss_bleibt_schluss(self):
        """Auch wenn es ihn gerade nicht mehr gäbe: bis der Akku-Modus umgestellt ist."""
        lf = lauf()
        VW.runde(lf, replace(STAND, zeit=AUFGANG), 1015.0)
        self.assertEqual(VW.runde(lf, STAND, 1030.0), (True, VW.SONNE))
        self.assertEqual(VW.runde(lf, replace(STAND, unser=False), 1045.0), (True, None))  # den Befehl gab jemand anderes
        for grund in (VW.NEUSTART, VW.HAEKCHEN):
            self.assertEqual(VW.runde(lauf(grund=grund), STAND, 1015.0), (False, grund))

    def test_hoechstwerte(self):
        lf = lauf()
        for soc, zelle in ((60.0, 3.35), (100.0, 3.48), (99.0, 3.44), (None, None)):
            VW.runde(lf, replace(STAND, soc=soc, zelle_v=zelle), 1015.0)
        self.assertEqual((lf.hoch_soc, lf.hoch_zelle_v), (100.0, 3.48))


class Gelungen(unittest.TestCase):
    def test_welcher_lauf_zaehlt(self):
        for kw, soc, erwartet in (
                ({"hoch_soc": 100.0}, None, True), ({"hoch_soc": 99.0}, 100.0, True), ({"hoch_soc": 99.5}, 99.5, False),
                ({"hoch_soc": 98.0, "grund": VW.VOLL_GENUG}, 98.0, True), ({"hoch_soc": 96.0, "grund": VW.STEHT}, 96.0, False),
                ({"hoch_soc": 100.0, "takt_code": "folgt_nicht"}, 100.0, False), ({"hoch_soc": 100.0, "grund": VW.ZELLE}, 100.0, False),
                ({"hoch_soc": 100.0, "grund": VW.SONNE}, 100.0, False), ({}, None, False)):
            with self.subTest(soc=soc, **kw):
                self.assertIs(VW.gelungen(lauf(**kw), soc), erwartet)


class Nacht(unittest.TestCase):
    def test_pruefzeit(self):
        for uhr, erwartet in (("22:00", True), ("21:59", False), ("23:30", True), ("00:00", True), ("01:00", True), ("04:00", True),
                              ("04:01", False), ("12:00", False)):
            self.assertIs(VW.nachts(uhr), erwartet, uhr)

    def test_stunden(self):
        # 40 % von 10 kWh = 4 kWh: 3,5 kWh mit 1500 W, 0,5 kWh mit 500 W, 0,5 h Spielraum
        self.assertAlmostEqual(VW.stunden(60, 10, 1500, 500), 3500 / 1500 + 1 + 0.5)
        self.assertAlmostEqual(VW.stunden(97, 10, 1500, 500), 0.6 + 0.5)  # nur noch das Ende
        self.assertAlmostEqual(VW.stunden(60, 10, 300, 500), 4000 / 300 + 0.5)  # nie schneller als die Leistung selbst
        self.assertAlmostEqual(VW.stunden(100, 10, 1500, 500), 0.5)


class Texte(unittest.TestCase):
    def test_jeder_grund_hat_seinen_satz(self):
        for grund in (VW.VOLL_GENUG, VW.STEHT, VW.SONNE, VW.ZELLEN, VW.ZELLE, VW.VERSTELLT, VW.NEUSTART, VW.HAEKCHEN):
            for sprache in ("de", "en"):
                self.assertTrue(VW.text(f"ende_{grund}", sprache))


if __name__ == "__main__":
    unittest.main()
