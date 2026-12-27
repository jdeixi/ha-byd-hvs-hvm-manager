"""Leistungssensor in kW oder MW (1.x Archiv-Skript 1.8.1, B-197): Tagesarchiv und Tageslogs rechnen immer in W. Die Einheit gilt je
Zeile, sie lässt sich in Home Assistant mitten am Tag umstellen. Ohne Home Assistant:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import unittest

_REPO = Path(__file__).resolve().parents[1]
_KOMPONENTE = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "byd_hvs_manager")
_spec = importlib.util.spec_from_file_location("modul_soc_stand", _REPO / "dev" / "modul_soc_stand.py")
D = importlib.util.module_from_spec(_spec)
sys.modules["modul_soc_stand"] = D
_spec.loader.exec_module(D)
A = D.kern(_KOMPONENTE).ac  # archiv_core, wie es modul_soc benutzt

EID = "sensor.byd_power"


def datenbank(zeilen):
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
        CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
        CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, state TEXT, last_updated_ts REAL, attributes_id INTEGER);
    """)
    con.execute("INSERT INTO states_meta VALUES (1, ?)", (EID,))
    for ts, zustand, attribute in zeilen:
        aid = None
        if attribute is not None:
            aid = con.execute("INSERT INTO state_attributes (shared_attrs) VALUES (?)", (attribute,)).lastrowid
        con.execute("INSERT INTO states (metadata_id, state, last_updated_ts, attributes_id) VALUES (1, ?, ?, ?)", (zustand, ts, aid))
    return con


def einheit(e):
    return json.dumps({"unit_of_measurement": e, "device_class": "power"})


class LeistungTest(unittest.TestCase):
    def test_umrechnen(self):
        for wert, e, soll in (("1.0015", "kW", 1001.5), ("-2.5", "kW", -2500), ("0.0032", "MW", 3200), ("0", "kW", 0)):
            self.assertEqual(float(A.leistung_w(wert, e)), soll, (wert, e))

    def test_in_watt_bleibt_der_text(self):
        for wert, e in (("207.40", "W"), ("207.40", None), ("207.40", "VA"), ("unavailable", "kW"), ("", "MW"), (None, "kW")):
            self.assertEqual(A.leistung_w(wert, e), wert, (wert, e))

    def test_einheit_je_zeile(self):
        con = datenbank([(50, "100.0", einheit("W")), (110, "200.0", einheit("W")), (120, "0.3", einheit("kW")), (130, "unavailable", einheit("kW")),
                         (140, "0.0004", einheit("MW")), (150, "500.0", None), (160, "600.0", "kein JSON"), (170, "700.0", "[1]")])
        self.assertEqual([(ts, A.num(s)) for ts, s, _ in A.power_rows(con, EID, 100, 200)],
                         [(50, 100.0), (110, 200.0), (120, 300.0), (130, None), (140, 400.0), (150, 500.0), (160, 600.0), (170, 700.0)])


if __name__ == "__main__":
    unittest.main()
