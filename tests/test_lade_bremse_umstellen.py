"""Lade-Bremse am Ende von „Laden aus Netz“: erst „auto“ der Akku-Steuerung, dann ihre Begrenzung (1.x B-269). Ohne Home Assistant.

Das Zusammenspiel der beiden Treiber mit einem langsamen Wechselrichter misst ``dev/test_ende_und_bremse.py``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib
import os
from pathlib import Path
import sys
import types
import unittest

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
               / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
A = importlib.import_module("fbm.ablauf")
LB = importlib.import_module("fbm.lade_bremse_kern")

JETZT = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
NAMEN = {f: f"sensor.{f}" for f in LB.LadeBremseRollen.__dataclass_fields__}


class Welt:
    def __init__(self, seit: float, **werte: str) -> None:
        self.w = {f"sensor.{k}": v for k, v in {
            "stufe": "Aktiv", "modus": "Automatik", "steuermodus": "charge_from_grid", "zelle_max": "3.46", "leistung": "-6000",
            "soc": "90", "start": "3.45", "frei": "3.37", "mindest": "1800", "grenze": "0", "eingriff": "off", "pv_grenze": "12800",
            **werte}.items()}
        self.seit = seit

    def jetzt(self):
        return JETZT

    def zustand(self, e):
        return self.w.get(e, "unknown")

    def attribut(self, e, k):
        return None

    def geaendert(self, e):
        return JETZT - timedelta(seconds=self.seit if e == "sensor.modus" else 3600) if e in self.w else None


def erster(w, umgestellt=("charge_from_grid", "discharge_to_grid"), a="einstellung"):
    kern = LB.LadeBremse(LB.LadeBremseRollen(**NAMEN), LB.LadeBremseEinstellungen(umgestellt=umgestellt))
    gen = kern.lauf(w, A.Ausloeser(a, "sensor.modus", "Laden aus Netz", "Automatik"))
    return next(gen, None), gen


class Umstellen(unittest.TestCase):
    def test_wartet_auf_auto_und_bremst_dann(self):
        for modus in ("charge_from_grid", "discharge_to_grid"):
            w = Welt(0, steuermodus=modus)
            s, gen = erster(w)
            self.assertIsInstance(s, A.Warte)
            self.assertEqual(s.timeout, 10)
            self.assertFalse(s.bedingung())
            w.w["sensor.steuermodus"] = "auto"
            self.assertTrue(s.bedingung())
            self.assertEqual(gen.send(True), A.Aufruf("input_number.set_value", "sensor.grenze", {"value": 4800}))
            self.assertEqual(gen.send(True), A.Aufruf("select.select_option", "sensor.steuermodus", {"option": "pv_charge_limit"}))

    def test_auch_der_takt_wartet_den_rest(self):
        s, _ = erster(Welt(4), a="takt")
        self.assertIsInstance(s, A.Warte)
        self.assertEqual(s.timeout, 6)
        self.assertEqual(erster(Welt(9.8), a="takt")[0].timeout, 1)

    def test_neuer_modus_beendet_das_warten(self):
        w = Welt(0)
        s, _ = erster(w)
        w.w["sensor.modus"] = "Laden aus Netz"
        self.assertTrue(s.bedingung())

    def test_kommt_auto_nicht_bremst_sie_trotzdem(self):
        s, gen = erster(Welt(0))
        self.assertIsInstance(s, A.Warte)
        self.assertEqual(gen.send(False).dienst, "input_number.set_value")

    def test_wartet_sonst_nie(self):
        for w in (Welt(0, steuermodus="auto"), Welt(0, steuermodus="block_discharging"), Welt(10), Welt(500)):
            self.assertEqual(erster(w)[0].dienst, "input_number.set_value")
        self.assertIsNone(erster(Welt(0, modus="Laden aus Netz"))[0])
        self.assertEqual(erster(Welt(0), umgestellt=())[0].dienst, "input_number.set_value")


if __name__ == "__main__":
    unittest.main()
