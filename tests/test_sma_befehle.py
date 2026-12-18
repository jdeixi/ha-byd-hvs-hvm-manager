"""SMA-Übersetzung (sma_befehle, Stufe 3): Modus + Watt → Register, die 2.0 schreiben würde. Ohne HA, ohne pytest:

    python3 -m unittest tests.test_sma_befehle -v

Prüft: nur Register aus ``ERLAUBT``, nie eine Einstellung (Reserve, Rückfall), Sollwert nur mit 41193 = Rückfallwert,
Netzladen ohne Sollwert geht nicht, ohne bestandene Probe nichts, Watt begrenzt, auto schaltet den Sollwert einmal aus.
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
B = importlib.import_module("fbm.sma_befehle")
S = importlib.import_module("fbm.sma_lesen")

NIE = {40723, 40073, 41193, 41195, 41215, 40210}  # Einstellungen im Speicher des Wechselrichters


def probe(rueckfall=S.RUECKFALL_WERT, steuerung=S.JA, zustand=S.BESTANDEN):
    werte = {"soc": 57, "laden_w": 0, "entladen_w": 0}
    if rueckfall is not None:
        werte["rueckfall_art"] = rueckfall
    if steuerung is not None:
        werte["steuerung_verfuegbar"] = steuerung
    return {"zustand": zustand, "werte": werte, "hinweise": []}


WATT = {"netz_laden": 500, "netz_entladen": 500, "pv_grenze": 800, "entladegrenze": 700}


def register(liste):
    return [r for r, _t, _w in liste]


class TestSmaBefehle(unittest.TestCase):
    def test_nur_erlaubte_register(self):
        proben = [probe(), probe(rueckfall=S.RUECKFALL_BLEIBT), probe(rueckfall=None), probe(steuerung=None)]
        watten = [WATT, {}, {"netz_laden": 99999, "pv_grenze": -5, "entladegrenze": float("nan")}]
        for modus, p, w in itertools.product(B.MODI + ("quatsch",), proben, watten):
            liste, _n, _h = B.uebersetzen(modus, w, p)
            self.assertTrue(set(register(liste)) <= B.ERLAUBT, (modus, liste))
            self.assertFalse(set(register(liste)) & NIE, (modus, liste))
            for _r, typ, wert in liste:
                self.assertIn(typ, ("u32", "s32"))
                self.assertLessEqual(abs(wert), max(B.MAX_W, B.AUS, B.BETRIEBSART[1]))
        self.assertFalse(B.ERLAUBT & NIE)

    def test_ohne_bestandene_probe_nichts(self):
        for p in (None, {}, probe(zustand=S.NICHT_BESTANDEN), probe(zustand=S.KEINE_VERBINDUNG)):
            for modus in B.MODI:
                self.assertEqual(B.uebersetzen(modus, WATT, p), ([], None, "probe_nicht_bestanden"))

    def test_steuerung_nicht_verfuegbar(self):
        self.assertEqual(B.uebersetzen("charge_from_grid", WATT, probe(steuerung=S.NEIN)),
                         ([], None, "steuerung_nicht_verfuegbar"))

    def test_netzladen_mit_sollwert(self):
        liste, n, h = B.uebersetzen("charge_from_grid", WATT, probe())
        self.assertEqual(liste, [(40151, "u32", 802), (40149, "s32", -500)])
        self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
        liste, _n, _h = B.uebersetzen("discharge_to_grid", WATT, probe())
        self.assertEqual(liste, [(40151, "u32", 802), (40149, "s32", 500)])

    def test_netzladen_ohne_rueckfallwert_geht_nicht(self):
        for p in (probe(rueckfall=S.RUECKFALL_BLEIBT), probe(rueckfall=None)):
            self.assertEqual(B.uebersetzen("charge_from_grid", WATT, p), ([], None, "netzladen_braucht_rueckfallwert"))
            self.assertEqual(B.uebersetzen("discharge_to_grid", WATT, p), ([], None, "entladen_braucht_rueckfallwert"))

    def test_watt_begrenzt_und_geprueft(self):
        liste, _n, _h = B.uebersetzen("charge_from_grid", {"netz_laden": 99999}, probe())
        self.assertEqual(liste[1], (40149, "s32", -B.MAX_W))
        for w in ({}, {"netz_laden": -1}, {"netz_laden": "x"}, {"netz_laden": None}, {"netz_laden": float("nan")}):
            self.assertEqual(B.uebersetzen("charge_from_grid", w, probe()), ([], None, "leistung_fehlt"))

    def test_auto(self):
        self.assertEqual(B.uebersetzen("auto", {}, probe()), ([(40151, "u32", 803)], None, None))  # einmal
        self.assertEqual(B.uebersetzen("auto", {}, probe(rueckfall=S.RUECKFALL_BLEIBT)), ([], None, None))

    def test_fenster(self):
        def satz(modus, p=None):
            liste, n, h = B.uebersetzen(modus, WATT, p or probe())
            self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
            return dict((r, w) for r, _t, w in liste)

        s = satz("block_charging")
        self.assertEqual((s[40151], s[40795], s[40799]), (803, 0, B.FREI_W))  # Sollwert zuerst aus
        s = satz("block_discharging", probe(rueckfall=S.RUECKFALL_BLEIBT))
        self.assertNotIn(40151, s)  # Sollwert nie benutzt: nicht anfassen
        self.assertEqual((s[40795], s[40799]), (B.FREI_W, 0))
        self.assertEqual((satz("pv_charge_limit")[40795], satz("pv_charge_limit")[40799]), (800, B.FREI_W))
        self.assertEqual(satz("discharge_limit")[40799], 700)
        s = satz("charge_and_discharge_limit")
        self.assertEqual((s[40793], s[40795], s[40797], s[40799], s[40801]), (0, 800, 0, 700, 0))
        self.assertEqual(s[B.BETRIEBSART[0]], B.BETRIEBSART[1])
        liste, _n, _h = B.uebersetzen("block_charging", WATT, probe())
        self.assertEqual(liste[0], (40151, "u32", 803))  # Reihenfolge: aus vor dem Fenster
        self.assertEqual(B.uebersetzen("pv_charge_limit", {}, probe()), ([], None, "leistung_fehlt"))

    def test_kein_schreibcode(self):
        quelle = (_ORDNER / "sma_befehle.py").read_text(encoding="utf-8")
        for verboten in ("open_connection", "Leser", "write(", "pymodbus", "socket"):
            self.assertNotIn(verboten, quelle)


if __name__ == "__main__":
    unittest.main()
