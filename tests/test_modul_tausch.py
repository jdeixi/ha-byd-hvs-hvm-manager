"""„Modul getauscht am“ (1.x Begleit-Integration 1.6.0, B-188): Nach dem Tausch gegen ein gleiches Modul zählt nur, was danach kam. Dazu der
Ausbau eines Moduls (1.6.3, B-297).
Rechenkerne health und modul_soc mit erfundenen Daten, ohne Home Assistant:

    python3 -m unittest discover -s tests -v

Datenbank: ein Durchgang mit dem alten Modul 1 (2 Ah zurück), drei Tage später einer mit dem neuen (dev/modul_soc_stand.py). Den Ablauf
mit Home Assistant (Option, Zeitzone, Sensoren) prüft dev/test_modul_tausch.py, den Dialog dev/test_einrichten.mjs.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest

_REPO = Path(__file__).resolve().parents[1]
_KOMPONENTE = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "byd_hvs_manager")


def _laden(name, pfad):
    spec = importlib.util.spec_from_file_location(name, pfad)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


D = _laden("modul_soc_stand", _REPO / "dev" / "modul_soc_stand.py")
M = D.kern(_KOMPONENTE)
H = _laden("health_tausch", _KOMPONENTE / "health.py")

JETZT, TAG = 1_797_000_000.0, 86400
ALT = (-2.0, -0.5, 0.3)  # Ladung der Module gegenüber dem neuen Modul 1, vor dem Tausch
TAUSCH = ("2026-12-08", JETZT - 1.5 * TAG)  # Tag und Mitternacht danach: zwischen den beiden Durchgängen


def json_rund(z):
    """Wie im Speicher von Home Assistant: einmal durch JSON."""
    return json.loads(json.dumps(z))


class RueckstandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = D.recorder(JETZT, con=D.recorder(JETZT - 3 * TAG, versatz=ALT))
        cls.nur_neu = json_rund(M.lauf(D.recorder(JETZT), "byd", None, JETZT))
        cls.ohne = json_rund(M.lauf(cls.con, "byd", None, JETZT))

    def lauf(self, z=None, tausch=None, jetzt=JETZT, stop=None):
        z = json_rund(M.lauf(self.con, "byd", copy.deepcopy(z), jetzt, stop, None, tausch))
        self.assertTrue(M.gueltig(z))
        return z

    def messungen(self, z):
        return [m["ah"] for m in z["towers"]["1"]["messungen"]]

    def werte(self, z):
        return [m["ah"] for m in M.ergebnis(z, JETZT)["tuerme"][0]["module"]]

    def test_ohne_datum_zaehlt_das_alte_modul_mit(self):
        self.assertEqual(len(self.messungen(self.ohne)), 2)
        self.assertGreater(self.messungen(self.ohne)[0][0], 1.0)  # Modul 1 lag vor dem Tausch zurück

    def test_mit_datum_wie_nur_die_tage_danach(self):
        z = self.lauf(tausch=TAUSCH)
        self.assertEqual(self.messungen(z), self.messungen(self.nur_neu))
        self.assertEqual(self.werte(z), self.werte(self.nur_neu))

    def test_nachtraeglich_eingetragen_faengt_einmal_neu_an(self):
        z = self.lauf(self.ohne, TAUSCH)
        self.assertEqual(self.messungen(z), self.messungen(self.nur_neu))
        self.assertEqual(z["towers"]["1"]["tausch"], TAUSCH[0])
        n = self.lauf(z, TAUSCH, JETZT + 3600)  # der nächste Lauf nicht noch einmal
        self.assertEqual(self.messungen(n), self.messungen(z))
        self.assertGreaterEqual(n["towers"]["1"]["lern"]["n"], z["towers"]["1"]["lern"]["n"])

    def test_datum_geleert_oder_frueher_loescht_nichts(self):
        z = self.lauf(self.ohne, TAUSCH)
        for tausch in (None, ("2026-12-01", JETZT - 9 * TAG)):
            n = self.lauf(z, tausch, JETZT + 3600)
            self.assertEqual(self.messungen(n), self.messungen(z), tausch)
            self.assertGreaterEqual(n["towers"]["1"]["lern"]["n"], z["towers"]["1"]["lern"]["n"], tausch)

    def test_heute_getauscht_ohne_wert_bis_genug_da_ist(self):
        z = self.lauf(self.ohne, ("2026-12-11", JETZT + 6 * 3600))
        self.assertEqual((self.messungen(z), z["towers"]["1"]["lern"]["n"]), ([], 0))
        t = M.ergebnis(z, JETZT)["tuerme"][0]
        self.assertEqual([(m["ah"], m["status"]) for m in t["module"]], [(None, "lernt")] * D.MODULE)

    def test_stand_vor_dem_update_bleibt(self):
        """Stand aus 2.0.0b21 oder 1.x bis 1.5.5: ohne „seit“ und „tausch“. Er gilt weiter und behält das Gelernte."""
        alt = json_rund(self.ohne)
        for k in ("seit", "tausch"):
            self.assertIn(k, alt["towers"]["1"])
            del alt["towers"]["1"][k]
        self.assertTrue(M.gueltig(alt))
        self.assertEqual(M.ergebnis(alt, JETZT), M.ergebnis(self.ohne, JETZT))
        n = self.lauf(alt, None, JETZT + 3600)
        self.assertEqual(self.messungen(n), self.messungen(self.ohne))
        self.assertGreaterEqual(n["towers"]["1"]["lern"]["n"], alt["towers"]["1"]["lern"]["n"])
        self.assertEqual(self.messungen(self.lauf(alt, TAUSCH)), self.messungen(self.nur_neu))  # mit Datum einmal von vorn


class AusbauTest(unittest.TestCase):
    """Ein Modul weniger (1.x Begleit-Integration 1.6.3, B-297): Home Assistant kennt den Sensor des letzten Moduls noch, byd_hvs zählt
    neu durch. Neu gelernt wird erst, wenn beides einen Tag lang gilt."""

    AB = JETZT - 2 * TAG  # Modul 3 ist weg

    def recorder(self, meldungen, ohne_ab=AB):
        con = D.recorder(JETZT, con=D.recorder(JETZT - 3 * TAG, versatz=ALT))
        mid = {eid: i for i, eid in con.execute("SELECT metadata_id, entity_id FROM states_meta")}
        letztes = mid["sensor.byd_tower_1_module_3"]
        con.execute("DELETE FROM states WHERE metadata_id = ? AND last_updated_ts >= ?", (letztes, ohne_ab))
        zahl = con.execute("INSERT INTO states_meta (entity_id) VALUES ('sensor.byd_modules')").lastrowid
        for eid, ts, wert in ((letztes, ohne_ab + 5, "unknown"), *((zahl, ts, n) for ts, n in meldungen)):
            con.execute("INSERT INTO states (metadata_id, state, last_updated_ts) VALUES (?, ?, ?)", (eid, wert, ts))
        return con

    def lauf(self, *meldungen, vorher=None, **kw):
        info = {}
        z = json_rund(M.lauf(self.recorder(meldungen, **kw), "byd", copy.deepcopy(vorher), JETZT, None, info))
        self.assertTrue(M.gueltig(z))
        return z["towers"].get("1"), info["ohne"]

    def test_lernt_mit_zwei_modulen_neu(self):
        turm, ohne = self.lauf((JETZT - 9 * TAG, "3"), (self.AB, "2"))
        self.assertEqual((ohne, turm["layout"]), ({}, [32, 32]))
        self.assertGreaterEqual(turm["seit"], self.AB)  # davor stand auf Platz 1 vielleicht ein anderes Modul
        self.assertEqual([len(m["ah"]) for m in turm["messungen"]], [2])

    def test_sonst_bleibt_das_gelernte(self):
        vorher = json_rund(M.lauf(D.recorder(JETZT - 3 * TAG, versatz=ALT), "byd", None, JETZT - 3 * TAG))
        for name, meldungen, kw in (("Akku meldet weiter 3", [(JETZT - 9 * TAG, "3")], {}), ("Modulzahl fehlt", [], {}),
                                    ("Modulzahl erst seit 2 Stunden", [(JETZT - 9 * TAG, "3"), (JETZT - 7200, "2")], {}),
                                    ("Zellwerte erst seit 3 Stunden weg", [(JETZT - 9 * TAG, "3"), (self.AB, "2")], {"ohne_ab": JETZT - 3 * 3600})):
            with self.subTest(name):
                turm, ohne = self.lauf(*meldungen, vorher=vorher, **kw)
                self.assertEqual((ohne, turm["layout"]), ({"1": "keine_zellen"}, [32] * 3))
                self.assertEqual(turm["messungen"], vorher["towers"]["1"]["messungen"])


class ArchivTest(unittest.TestCase):
    ENDE = date(2026, 12, 20)

    def tage(self, n, wechsel):
        """n Tage bis ENDE. Bis ``wechsel`` Tage vor dem Ende ist Modul 1 das schwächste, danach Modul 3."""
        aus = []
        for i in range(n - 1, -1, -1):
            alt = i >= wechsel
            aus.append({"day": (self.ENDE - timedelta(days=i)).isoformat(), "msoc": 8, "ml": [[-40, 0, -12] if alt else [0, 0, -12]],
                        "bm": [[10, 20, 30]] if alt else [[30, 20, 10]]})
        return aus

    def test_datum_lesen(self):
        self.assertEqual(H.tausch_tag("2026-12-10"), date(2026, 12, 10))
        for unbrauchbar in (None, "", "gestern", "2026-13-40", 20261210):
            self.assertIsNone(H.tausch_tag(unbrauchbar), unbrauchbar)

    def test_der_tag_selbst_zaehlt_nicht(self):
        tage = self.tage(10, 5)
        self.assertIs(H.nach_tausch(tage, None), tage)
        self.assertEqual([e["day"] for e in H.nach_tausch(tage, date(2026, 12, 18))], ["2026-12-19", "2026-12-20"])
        self.assertEqual(H.nach_tausch(tage, self.ENDE), [])

    def test_schwaechstes_modul_und_ausgleich(self):
        tage = self.tage(40, 3)
        self.assertEqual(H.weakest_module(tage)["modul"], 1)  # noch das alte Modul
        self.assertEqual(H.balancing_gain(tage)["modul"], 1)
        neu = H.nach_tausch(tage, self.ENDE - timedelta(days=3))
        w, b = H.weakest_module(neu), H.balancing_gain(neu)
        self.assertEqual((w["modul"], w["value"], w["tage"], w["vergleich_mv"]), (3, -12, 3, None))
        self.assertEqual((b["modul"], b["tage_7"], b["tage_30"]), (3, [3], [3]))

    def test_noch_kein_tag_danach(self):
        self.assertIsNone(H.weakest_module([]))
        self.assertIsNone(H.balancing_gain([]))


if __name__ == "__main__":
    unittest.main()
