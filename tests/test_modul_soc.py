"""„Rückstand je Modul“ (modul_soc, aus 1.x Begleit-Integration 1.3.0/1.3.1, B-096/B-097) über einen erfundenen
Recorder in SQLite (dev/modul_soc_stand.py: lernen, Pause, 7,5 Ah laden, Ruhe). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Erwartet: Widerstand gelernt (Modul 3 rund 1 mΩ höher), Rückstand 0 / +0,5 / −0,3 Ah, „gemessen“, danach „gerechnet“
und nach 42 Tagen ohne Zahl; ein zweiter Lauf zählt nichts doppelt; ein fremder Speicherstand wird verworfen;
``info`` nennt Türme und Gründe ohne Ergebnis (nicht im Stand).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import unittest

_REPO = Path(__file__).resolve().parents[1]
_KOMPONENTE = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "fronius_battery_manager")
_spec = importlib.util.spec_from_file_location("modul_soc_stand", _REPO / "dev" / "modul_soc_stand.py")
D = importlib.util.module_from_spec(_spec)
sys.modules["modul_soc_stand"] = D
_spec.loader.exec_module(D)
M = D.kern(_KOMPONENTE)

JETZT = 1_797_000_000.0  # fester Zeitpunkt: gleiche Rechnung bei jedem Lauf
TAG = 86400


class LaufTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.z = M.lauf(D.recorder(JETZT), "byd", None, JETZT)

    def turm(self, z=None):
        return (z or self.z)["towers"]["1"]

    def test_turm_und_widerstand(self):
        tz = self.turm()
        self.assertEqual(tz["layout"], [D.ZELLEN] * D.MODULE)
        self.assertGreaterEqual(tz["lern"]["n"], M.R_MIN)
        r = M.widerstand(tz)
        self.assertIsNotNone(r)
        je_modul = [sum(r[m * D.ZELLEN:(m + 1) * D.ZELLEN]) / D.ZELLEN for m in range(D.MODULE)]
        for ist, soll in zip(je_modul, D.R_MODUL):
            self.assertAlmostEqual(ist, soll, delta=0.1)

    def test_rueckstand_gemessen(self):
        e = M.ergebnis(self.z, JETZT)
        t = e["tuerme"][0]
        self.assertEqual((t["turm"], t["ah_zelle"], t["r_bereit"], t["grund"]), (1, 25.0, True, None))
        self.assertEqual([m["status"] for m in t["module"]], ["gemessen"] * D.MODULE)
        for m, soll in zip(t["module"], D.ERWARTET_AH):
            self.assertAlmostEqual(m["ah"], soll, delta=0.02)
            self.assertAlmostEqual(m["messwert"], soll, delta=0.02)
            self.assertAlmostEqual(m["spanne"], M.SPANNE_START, delta=0.01)
        self.assertEqual(t["letzte_messung"]["strom"], D.STROM_A)
        self.assertEqual(t["letzte_messung"]["zellen"], D.MODULE * D.ZELLEN)
        self.assertEqual(len(self.turm()["messungen"]), 1)

    def test_ohne_ir_berichtigung_waere_modul_3_falsch(self):
        """Gegenprobe: Der Widerstand von Modul 3 ist doppelt so hoch – ohne Berichtigung käme es 0,6 Ah zu früh."""
        polls, _ = M.abfragen(M.lesen(D.recorder(JETZT), "byd", 1, [f"sensor.byd_tower_1_module_{m}" for m in (1, 2, 3)],
                                      JETZT - TAG, JETZT, "sensor.byd_tower_1_current"), JETZT - TAG, JETZT)
        laden = [p for p in polls if p["i"] < -1 and p["c"][0] > D.U_LERNEN + 5]
        res, why = M.messung(laden, [0.0] * (D.MODULE * D.ZELLEN), [D.ZELLEN] * D.MODULE)
        self.assertIsNone(why)
        self.assertAlmostEqual(res["ah"][2] - D.ERWARTET_AH[2], -0.6, delta=0.05)

    def test_zweiter_lauf_zaehlt_nichts_doppelt(self):
        z2 = M.lauf(D.recorder(JETZT), "byd", copy.deepcopy(self.z), JETZT + 3600)
        tz, tz2 = self.turm(), self.turm(z2)
        self.assertEqual(len(tz2["messungen"]), 1)
        self.assertAlmostEqual(tz2["lern"]["n"], tz["lern"]["n"], delta=0.01)
        self.assertEqual([m["ah"] for m in tz2["mods"]], [m["ah"] for m in tz["mods"]])

    def test_status_ueber_die_zeit(self):
        def status(dt):
            return [m["status"] for m in M.ergebnis(self.z, JETZT + dt)["tuerme"][0]["module"]]

        self.assertEqual(status(2 * TAG), ["gerechnet"] * D.MODULE)
        spaeter = M.ergebnis(self.z, JETZT + 2 * TAG)["tuerme"][0]["module"][1]
        self.assertAlmostEqual(spaeter["spanne"], M.SPANNE_START + 2 * M.SPANNE_TAG, delta=0.01)  # Spanne wächst
        alt = M.ergebnis(self.z, JETZT + (M.ZU_ALT_TAGE + 1) * TAG)["tuerme"][0]["module"]
        self.assertEqual([m["status"] for m in alt], ["zu_alt"] * D.MODULE)
        self.assertEqual([m["ah"] for m in alt], [None] * D.MODULE)

    def test_speicher_rundreise(self):
        """So wie HA ihn speichert (JSON) – danach gültig und dasselbe Ergebnis."""
        z = json.loads(json.dumps(self.z))
        self.assertTrue(M.gueltig(z))
        self.assertEqual(M.ergebnis(z, JETZT), M.ergebnis(self.z, JETZT))


class RandTest(unittest.TestCase):
    def test_leerer_recorder(self):
        z = M.lauf(D.recorder(JETZT - 30 * TAG), "anderer", None, JETZT)  # kein Turm mit diesem Präfix
        self.assertEqual(z, M.neu())
        self.assertIsNone(M.ergebnis(z, JETZT))
        self.assertIsNone(M.ergebnis(None, JETZT))

    def test_abbruch_vor_dem_lauf(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(M.lauf(D.recorder(JETZT), "byd", None, JETZT, stop), M.neu())

    def test_fremder_stand_wird_verworfen(self):
        gut = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        self.assertTrue(M.gueltig(gut))
        for kaputt in ({"v": M.VERSION + 1, "towers": {}}, {"v": M.VERSION, "towers": {"x": {}}},
                       {"v": M.VERSION, "towers": {"1": {**gut["towers"]["1"], "layout": []}}}, [], "x"):
            self.assertFalse(M.gueltig(kaputt), kaputt)
            self.assertIsNone(M.ergebnis(kaputt, JETZT))
        # ein kaputter Stand stört den Lauf nicht: neu angefangen, gleiches Ergebnis wie ohne Stand
        z = M.lauf(D.recorder(JETZT), "byd", {"v": M.VERSION + 1, "towers": {"1": None}}, JETZT)
        self.assertEqual(M.ergebnis(z, JETZT), M.ergebnis(gut, JETZT))


class InfoTest(unittest.TestCase):
    """B-097 (aus 1.x 1.3.1): ``lauf(info=…)`` nennt die gefundenen Türme und je Turm ohne Ergebnis den Grund – damit die
    Karte „kein Ergebnis“ begründen kann. Nur Laufzeit: nichts davon landet im gespeicherten Stand."""

    def test_voll(self):
        info = {"alt": 1}  # wird geleert
        z = M.lauf(D.recorder(JETZT), "byd", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [1], "ohne": {}})
        self.assertEqual(set(z), {"v", "towers"})

    def test_kein_turm(self):
        info = {}
        M.lauf(D.recorder(JETZT), "anderer", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [], "ohne": {}})

    def test_modul_ohne_zellwerte(self):
        con = D.recorder(JETZT)
        con.execute("UPDATE states SET attributes_id = NULL WHERE metadata_id = "
                    "(SELECT metadata_id FROM states_meta WHERE entity_id = 'sensor.byd_tower_1_module_3')")
        info = {}
        z = M.lauf(con, "byd", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [1], "ohne": {"1": "keine_zellen"}})
        self.assertEqual(z, M.neu())  # Turm übersprungen, nichts gespeichert

    def test_ohne_info_gleich(self):
        ohne = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        self.assertEqual(ohne, M.lauf(D.recorder(JETZT), "byd", None, JETZT, None, {}))


if __name__ == "__main__":
    unittest.main()
