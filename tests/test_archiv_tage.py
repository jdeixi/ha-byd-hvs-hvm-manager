"""Tagesarchiv wie 1.x mit Archiv-Skript 1.9.0: Module je Tag (B-250), Temperaturen in °F und K (B-241), „fast leer“ (B-300). Ohne Home
Assistant, alle Werte erfunden:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
from welt import kern_laden  # noqa: E402

A = kern_laden("archiv_core")
MT = sys.modules[A.Meldetext.__module__]
SPRACHEN = sys.modules[MT.texte.__module__]
TAG = 86400


def datenbank(sensoren):
    """{Sensor: [(Zeit, Zustand, Einheit) …]}"""
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
        CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
        CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, state TEXT, last_updated_ts REAL, attributes_id INTEGER);
    """)
    for i, (eid, zeilen) in enumerate(sensoren.items(), 1):
        con.execute("INSERT INTO states_meta VALUES (?, ?)", (i, eid))
        for ts, zustand, e in zeilen:
            aid = con.execute("INSERT INTO state_attributes (shared_attrs) VALUES (?)", (json.dumps({"unit_of_measurement": e}),)).lastrowid
            con.execute("INSERT INTO states (metadata_id, state, last_updated_ts, attributes_id) VALUES (?, ?, ?, ?)", (i, zustand, ts, aid))
    return con


def modul(t, m):
    return f"sensor.byd_tower_{t}_module_{m}"


class TemperaturTest(unittest.TestCase):
    def test_umrechnen(self):
        for wert, e, soll in (("70", "°F", "21"), ("69.80000000000001", "°F", "21"), ("294.15", "K", "21"), ("294", "K", "21"), ("32", "°F", "0"),
                              ("31.9", "°F", "-0.1"), ("31.99", "°F", "0"), ("14", "°F", "-10")):
            self.assertEqual(A.temperatur_c(wert, e), soll, (wert, e))

    def test_in_celsius_bleibt_der_text(self):
        for wert, e in (("21", "°C"), ("21.0", None), ("unavailable", "°F"), ("", "K"), (None, "°F")):
            self.assertEqual(A.temperatur_c(wert, e), wert, (wert, e))

    def test_einheit_je_zeile_und_nur_wo_noetig(self):
        con = datenbank({"sensor.byd_max_temperature": [(10, "21", "°C"), (20, "71.6", "°F"), (30, "296.15", "K")],
                         "sensor.byd_state_of_charge": [(10, "50", "°F")]})
        self.assertEqual([s for _, s, _ in A.value_rows(con, "tmax", "sensor.byd_max_temperature", 0, 100)], ["21", "22", "23"])
        self.assertEqual([s for _, s, _ in A.value_rows(con, "soc", "sensor.byd_state_of_charge", 0, 100)], ["50"])
        self.assertEqual(set(A.UNIT_FN), {"p", "tmin", "tmax", "tbatt"})


class ModuleJeTagTest(unittest.TestCase):
    ALLE = {1: [modul(1, 1), modul(1, 2), modul(1, 3)]}

    def tag(self, werte, i, layout=None):
        return A.layout_tag(datenbank({e: [(ts, s, None) for ts, s in z] for e, z in werte.items()}), layout or self.ALLE, i * TAG, (i + 1) * TAG)

    def test_ausgebaut(self):
        werte = {modul(1, 1): [(5, "3.3")], modul(1, 2): [(5, "3.3")], modul(1, 3): [(5, "3.3"), (TAG + 40, "3.4"), (TAG + 50, "unavailable")]}
        self.assertEqual(self.tag(werte, 0), self.ALLE)
        self.assertEqual(self.tag(werte, 1), self.ALLE)  # am Tag des Ausbaus gab es das Modul noch
        self.assertEqual(self.tag(werte, 2), {1: self.ALLE[1][:2]})

    def test_luecke_mittendrin_ist_ein_ausfall(self):
        werte = {modul(1, 1): [(5, "3.3")], modul(1, 2): [(5, "unavailable")], modul(1, 3): [(5, "3.3")]}
        self.assertEqual(self.tag(werte, 2), self.ALLE)

    def test_kein_modul_hat_werte(self):
        self.assertEqual(self.tag({e: [(5, "unavailable")] for e in self.ALLE[1]}, 2), self.ALLE)

    def test_letzter_turm(self):
        layout = {1: [modul(1, 1)], 2: [modul(2, 1)]}
        self.assertEqual(self.tag({modul(1, 1): [(5, "3.3")], modul(2, 1): [(5, "unknown")]}, 1, layout), {1: [modul(1, 1)]})

    def test_grund_je_tag_in_der_sprache(self):
        """1.x schneidet „Tageslogs: “ vorn ab; hier steht der Grund ohne diesen Vorsatz und behält seine Übersetzung."""
        grund, ids = A._logs_geht(datenbank({}), "byd", {1: ["a", "b"], 2: ["c"]})
        self.assertEqual(ids, {})
        notiz = A.verbinden(("2026-01-02", grund), ": ")
        ganz = A.Meldetext("logs", liste=A.verbinden([A.Meldetext("nichts_neues"), notiz]))
        self.assertEqual(str(ganz), "Tageslogs: nichts Neues; 2026-01-02: Türme mit verschieden vielen Modulen (2, 1) – dafür gibt es im Format des "
                                    "BYD-Loggers keinen Platz")
        p = mock.patch.dict(SPRACHEN._GELADEN)  # noqa: SLF001 – danach wieder weg: andere Tests rechnen mit „nicht geladen“
        p.start()
        self.addCleanup(p.stop)
        for sprache in SPRACHEN.SPRACHEN:
            SPRACHEN.laden(sprache)
            text, vorsatz = MT.in_sprache(ganz, sprache), MT.in_sprache(A.Meldetext("logs", liste=""), sprache).strip()
            self.assertEqual(text.count(vorsatz), 1, text)
            self.assertIn("2026-01-02: ", text)
            self.assertIn("(2, 1)", text)
            if sprache not in ("de", "en"):
                self.assertNotIn(MT.in_sprache(grund, "en"), text)

    def test_ganzer_lauf_geht_nicht(self):
        for lay, code in (({t: ["x"] for t in range(1, 5)}, "logs_max"), ({1: ["x"], 3: ["y"]}, "logs_luecke"), ({1: ["x"]}, "logs_sensoren")):
            self.assertEqual(A._logs_geht(datenbank({}), "byd", lay)[0].code, code)


def tag(nr, an=(), af=(), ein=0, eout=0, module=(5,), **mehr):
    return {"ix": A.IX, "ein": ein, "eout": eout, "ecv": 100, "gs": 0, "an": list(an), "af": list(af), "bm": [[0] * n for n in module], **mehr}


class FastLeerTest(unittest.TestCase):
    """Anker: [t, Art, geladen bis dahin, entnommen bis dahin, Ladestand]; fast leer: ohne Art."""

    def test_ungefaehre_messung_getrennt_von_der_genauen(self):
        idx = {"2026-01-01": tag(1, an=[[100, "v", 0, 0, 100]], af=[[900, 0, 9000, 7]], eout=9000)}
        self.assertTrue(A.capacity_pairs(idx))
        self.assertNotIn("km", idx["2026-01-01"])
        self.assertEqual(idx["2026-01-01"]["kf"], [{"a": 100, "b": 900, "k": "v", "e": 9000, "x": 0, "sa": 100, "sb": 7}])
        self.assertFalse(A.capacity_pairs(idx))  # ein zweiter Lauf ändert nichts

    def test_gibt_es_eine_genaue_zaehlt_nur_die(self):
        idx = {"2026-01-01": tag(1, an=[[100, "v", 0, 0, 100], [990, "l", 0, 9800, 1]], af=[[900, 0, 9000, 7]], eout=9800)}
        A.capacity_pairs(idx)
        self.assertEqual([m["e"] for m in idx["2026-01-01"]["km"]], [9800])
        self.assertNotIn("kf", idx["2026-01-01"])

    def test_nie_ueber_einen_ausbau(self):
        for module, soll in (((5,), True), ((4,), False)):
            idx = {"2026-01-01": tag(1, an=[[100, "v", 0, 0, 100]], eout=5000), "2026-01-02": tag(2, an=[[990, "l", 0, 4000, 1]], eout=4000, module=module)}
            A.capacity_pairs(idx)
            self.assertEqual("km" in idx["2026-01-02"], soll)

    def test_aelterer_tag_ohne_punkte_zaehlt_nicht_als_ungefaehre(self):
        idx = {"2026-01-01": tag(1, an=[[100, "v", 0, 0, 100]], eout=5000), "2026-01-02": tag(2, af=[[990, 0, 4000, 8]], eout=4000)}
        del idx["2026-01-01"]["af"]
        A.capacity_pairs(idx)
        self.assertNotIn("kf", idx["2026-01-02"])


if __name__ == "__main__":
    unittest.main()
