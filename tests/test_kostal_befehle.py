"""Kostal-Übersetzer (kostal_befehle, wr_befehle) – Stufe 3 „Nur beobachten“. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Prüft: jeder der acht Modi gibt die richtigen Register und Vorzeichen (minus = laden), nur Register aus ``ERLAUBT``,
„auto“ = nichts schreiben, fehlende Grenze = nichts (nie 0), unbekannter Modus = nichts, Hinweis bei 1080 ≠ 2, Text fürs
Logbuch auf Deutsch und Englisch, Takt und offene Grenzen wie beim Steuern. ``FBM_KOMPONENTE`` zeigt auf eine andere Kopie
(Fehlerprobe).
"""

from __future__ import annotations

import importlib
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
KB = importlib.import_module("fbm.kostal_befehle")
SK = importlib.import_module("fbm.steuern_kern")
WB = importlib.import_module("fbm.wr_befehle")

W = {"netz_laden": 500, "netz_entladen": 700}
PROBE_EXTERN = {"werte": {"steuerung": 2}}
PROBE_INTERN = {"werte": {"steuerung": 0}}
# die Lese-Probe kennt auch beide Grenzen, der Ladestand mit Kommastelle bestätigt die Wortfolge
GELESEN = {"steuerung": 2, "soc": 57, "soc_genau": 57.3, "lade_max_w": 6900.4, "entlade_max_w": 6500.0}


class KostalBefehle(unittest.TestCase):
    def b(self, modus, watt=None, probe=PROBE_EXTERN):
        return KB.befehle(modus, W if watt is None else watt, probe, None)

    def test_netz_laden_entladen(self):
        v = self.b("charge_from_grid")
        self.assertEqual(v.schreiben, [(1034, "f32", -500.0)])  # minus = laden
        self.assertEqual((v.nachschreiben_s, v.hinweis), (15, None))
        self.assertEqual(self.b("discharge_to_grid").schreiben, [(1034, "f32", 700.0)])

    def test_sperren(self):
        self.assertEqual(self.b("block_charging").schreiben, [(1038, "f32", 0.0)])
        self.assertEqual(self.b("block_discharging").schreiben, [(1040, "f32", 0.0)])

    def test_takt_wie_beim_steuern(self):
        self.assertEqual(self.b("charge_from_grid").nachschreiben_s, SK.WERTE_KOSTAL.schreiben_s)

    def test_grenzen_offen_mitgeschrieben(self):
        """Wie beim Steuern (``test_texte_wechselrichter``): Zum Sollwert gehören immer beide Grenzen, bei einer Sperre die
        andere."""
        probe = {"werte": GELESEN}
        lade, entlade = (1038, "f32", 6900.0), (1040, "f32", 6500.0)
        soll = {"charge_from_grid": [(1034, "f32", -500.0), lade, entlade], "block_charging": [(1038, "f32", 0.0), entlade],
                "discharge_to_grid": [(1034, "f32", 700.0), lade, entlade], "block_discharging": [lade, (1040, "f32", 0.0)]}
        for modus, liste in soll.items():
            self.assertEqual(self.b(modus, probe=probe).schreiben, liste, modus)
        self.assertEqual(self.b("auto", probe=probe), WB.Vorgabe([], None, None))
        self.assertEqual(self.b("pv_charge_limit", {"pv_grenze": 1500}, probe).schreiben, [(1038, "f32", 1500.0)])

    def test_grenzen_unbekannt(self):
        """Was die Probe nicht sicher weiß, steht nicht im Text."""
        nur = [(1034, "f32", -500.0)]
        for aenderung in ({"soc_genau": 12.0}, {"soc_genau": None}, {"lade_max_w": 0.0}, {"entlade_max_w": None},
                          {"lade_max_w": float("nan")}, {"entlade_max_w": float("inf")}, {"lade_max_w": -1.0}):
            v = self.b("charge_from_grid", probe={"werte": {**GELESEN, **aenderung}})
            self.assertEqual((v.schreiben, v.nachschreiben_s), (nur, 15), aenderung)

    def test_grenzen(self):
        g = {"pv_grenze": 1500, "entladegrenze": 2000}
        self.assertEqual(self.b("pv_charge_limit", g).schreiben, [(1038, "f32", 1500.0)])
        self.assertEqual(self.b("discharge_limit", g).schreiben, [(1040, "f32", 2000.0)])
        self.assertEqual(self.b("charge_and_discharge_limit", g).schreiben, [(1038, "f32", 1500.0), (1040, "f32", 2000.0)])

    def test_grenze_fehlt_nie_null(self):
        for modus, g in (("pv_charge_limit", {}), ("discharge_limit", {"pv_grenze": 1}),
                         ("charge_and_discharge_limit", {"pv_grenze": 1500}), ("discharge_limit", {"entladegrenze": "x"})):
            v = self.b(modus, g)
            self.assertEqual((v.schreiben, v.nachschreiben_s, v.hinweis), ([], None, "grenze_fehlt"), modus)

    def test_auto_und_unbekannt(self):
        self.assertEqual(self.b("auto"), WB.Vorgabe([], None, None))
        self.assertEqual(self.b("irgendwas"), WB.Vorgabe([], None, "unbekannter_modus"))
        self.assertEqual(self.b("unknown"), WB.Vorgabe([], None, "unbekannter_modus"))

    def test_nur_erlaubte_register(self):
        g = {"netz_laden": 1, "netz_entladen": 1, "pv_grenze": 1, "entladegrenze": 1}
        for modus in WB.MODI:
            for reg, typ, _w in self.b(modus, g).schreiben:
                self.assertIn(reg, KB.ERLAUBT)
                self.assertEqual(typ, "f32")
        self.assertEqual(KB.ERLAUBT, (1034, 1038, 1040))

    def test_watt_runden_und_negativ(self):
        self.assertEqual(self.b("charge_from_grid", {"netz_laden": 499.6}).schreiben, [(1034, "f32", -500.0)])
        for g in ({"netz_laden": -300}, {}):
            v = self.b("charge_from_grid", g).schreiben
            self.assertEqual(v, [(1034, "f32", 0.0)])
            self.assertEqual(str(v[0][2]), "0.0")  # nie −0

    def test_hinweis_steuerung_intern(self):
        self.assertEqual(self.b("charge_from_grid", probe=PROBE_INTERN).hinweis, "steuerung_nicht_modbus")
        self.assertIsNone(self.b("auto", probe=PROBE_INTERN).hinweis)  # nichts geschrieben → nichts zu ignorieren
        self.assertIsNone(self.b("charge_from_grid", probe=None).hinweis)
        self.assertIsNone(self.b("charge_from_grid", probe={"werte": {}}).hinweis)  # 1080 nicht lesbar: kein Hinweis

    def test_text(self):
        t = lambda v, sp="de": WB.beschreiben(v, "Kostal", KB.EINHEITEN, sp)  # noqa: E731
        self.assertEqual(t(self.b("charge_from_grid")), "Kostal: würde 1034 = −500 W schreiben, alle 15 s neu")
        self.assertEqual(t(self.b("charge_from_grid"), "en"), "Kostal: would write 1034 = −500 W, every 15 s")
        v = self.b("charge_from_grid", probe={"werte": GELESEN})
        self.assertEqual(t(v), "Kostal: würde 1034 = −500 W, 1038 = 6900 W, 1040 = 6500 W schreiben, alle 15 s neu")
        self.assertEqual(t(v, "en"), "Kostal: would write 1034 = −500 W, 1038 = 6900 W, 1040 = 6500 W, every 15 s")
        self.assertEqual(t(self.b("discharge_to_grid")), "Kostal: würde 1034 = 700 W schreiben, alle 15 s neu")
        self.assertEqual(t(self.b("charge_from_grid", {})), "Kostal: würde 1034 = 0 W schreiben, alle 15 s neu")
        self.assertEqual(t(self.b("auto")),
                         "Kostal: würde nichts mehr schreiben, der Wechselrichter regelt nach seiner Wartezeit selbst")
        self.assertIn("„Extern über Protokoll (Modbus TCP)“", t(self.b("charge_from_grid", probe=PROBE_INTERN)))
        self.assertEqual(t(self.b("pv_charge_limit", {})),
                         "Kostal: würde nichts schreiben (dafür fehlt die Grenze in Watt, nichts geschrieben)")
        self.assertIn("would stop writing", t(self.b("auto"), "en"))


if __name__ == "__main__":
    unittest.main()
