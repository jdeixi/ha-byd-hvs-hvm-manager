"""„Ausgleich aufgeholt“ (health.balancing_gain, aus 1.x Begleit-Integration 1.2.0, B-095) mit von Hand gerechneten Fällen.
Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Je Tag: (Median der Ausgleichsminuten im Turm − Minuten des Moduls) × 66 mA / 60000 = Ah. 10 min weniger als der
Median an einem Tag = 0,011 Ah aufgeholt.
"""

from __future__ import annotations

from datetime import date, timedelta
import importlib.util
import math
import os
from pathlib import Path
import sys
import unittest

_PFAD = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
             / "fronius_battery_manager") / "health.py"
_spec = importlib.util.spec_from_file_location("health_ausgleich", _PFAD)
H = importlib.util.module_from_spec(_spec)
sys.modules["health_ausgleich"] = H
_spec.loader.exec_module(H)

ENDE = date(2026, 12, 10)


def tage(n: int, bm, **mehr) -> list[dict]:
    """n Tage bis ENDE, alle mit denselben Ausgleichsminuten ``bm`` (je Turm eine Liste je Modul)."""
    return [{"day": (ENDE - timedelta(days=i)).isoformat(), "bm": bm, **mehr} for i in range(n - 1, -1, -1)]


class AusgleichTest(unittest.TestCase):
    def test_ohne_ausgleichswerte_nichts(self):
        self.assertIsNone(H.balancing_gain([]))
        self.assertIsNone(H.balancing_gain([{"day": "2026-12-10"}, {"day": "2026-12-11", "bm": []}]))

    def test_ein_turm_zeitraeume_und_vorzeichen(self):
        b = H.balancing_gain(tage(40, [[10, 20, 30]]))
        self.assertEqual((b["value"], b["turm"], b["modul"], b["bis"], b["strom_ma"]), (0.33, 1, 1, "2026-12-10", 66))
        self.assertEqual(b["module_ah_7"], [[0.08, 0.0, -0.08]])  # 7 × 0,011 = 0,077
        self.assertEqual(b["module_ah_30"], [[0.33, 0.0, -0.33]])
        self.assertEqual(b["module_ah_90"], [[0.44, 0.0, -0.44]])  # nur 40 Tage da
        self.assertEqual((b["tage_7"], b["tage_30"], b["tage_90"], b["tage_unvollstaendig_30"]), ([7], [30], [40], [0]))
        self.assertEqual(math.copysign(1, b["module_ah_30"][0][1]), 1.0, "kein „-0.0“")

    def test_tag_mit_anderer_modulzahl_zaehlt_nicht(self):
        d = tage(30, [[10, 20, 30]])
        d[5] = {**d[5], "bm": [[10, 20]]}  # an diesem Tag nur zwei Module
        d[6] = {**d[6], "bm": [[10, "x", 30]]}  # unbrauchbar
        b = H.balancing_gain(d)
        self.assertEqual((b["tage_30"], b["tage_unvollstaendig_30"]), ([28], [2]))
        self.assertEqual(b["module_ah_30"][0][0], 0.31)  # 28 × 0,011 = 0,308

    def test_importierter_loggertag_mit_null_am_letzten_modul_zaehlt_nicht(self):
        d = tage(10, [[10, 20, 30]])
        d[0] = {**d[0], "bm": [[20, 20, 0]], "src": "logger"}  # ältere Logger-Datei: letztes Modul ohne Zeichen
        d[1] = {**d[1], "bm": [[20, 20, 0]]}  # dasselbe ohne Logger-Herkunft: zählt (0 min ist dann echt)
        b = H.balancing_gain(d)
        self.assertEqual((b["tage_30"], b["tage_unvollstaendig_30"]), ([9], [1]))
        # 8 normale Tage: +0,088 / 0 / −0,088; Tag d[1]: Median 20 → 0 / 0 / +0,022
        self.assertEqual(b["module_ah_30"], [[0.09, 0.0, -0.07]])

    def test_zwei_tuerme_groesster_wert_ueber_beide(self):
        b = H.balancing_gain(tage(30, [[10, 20, 30], [40, 0, 40, 40]]))
        self.assertEqual(b["module_ah_30"], [[0.33, 0.0, -0.33], [0.0, 1.32, 0.0, 0.0]])  # 40 min × 30 Tage
        self.assertEqual((b["value"], b["turm"], b["modul"]), (1.32, 2, 2))

    def test_turm_mit_einem_modul_zaehlt_nicht(self):
        b = H.balancing_gain(tage(30, [[10, 20, 30], [5]]))
        self.assertEqual((b["tage_30"], b["tage_unvollstaendig_30"]), ([30, 0], [0, 0]))
        self.assertEqual((b["turm"], b["modul"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
