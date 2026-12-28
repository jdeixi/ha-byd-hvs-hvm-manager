"""Akku-Steuerung: Das Sichern der Helfer dauert, und inzwischen ändert sich der Steuermodus (1.x B-274). Ohne Home Assistant.

2.0 sichert, *während* es auf den neuen Modus wartet; das Blueprint sichert davor. Den Rest vergleicht ``dev/s1/steuerung_s1.py``.
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import steuerung_s1 as S  # noqa: E402
import welt as W  # noqa: E402

M, SM, at = S.M, W.E["steuermodus"], S.at
ENDE = S.START + [(at(20), M, "Automatik", S.ADMIN)]


def lauf(**welt):
    w = S.lauf(W.KernAusfuehrer(sprache="de"), {"name": "t", "minuten": 24, "welt": {"user_events": ENDE, **welt}})
    return [x[0] - at(20) for x in w.spur if x[1] == "dienst" and x[2] == "select.select_option" and x[0] >= at(20)], w


class Sichern(unittest.TestCase):
    def test_auto_kommt_und_geht_waehrend_des_sicherns(self):
        """Der Wechselrichter meldet „auto“ nach 2 s, die Lade-Bremse begrenzt nach 3 s, das Sichern dauert 5 s: kein zweites „auto“."""
        zeiten, w = lauf(sichern_s=5, spaet_s=2, extern=[(at(20, 3), SM, "pv_charge_limit", None)])
        self.assertEqual(zeiten, [0])
        self.assertEqual(w.st[SM], "pv_charge_limit")

    def test_verlorener_befehl_wird_wiederholt(self):
        """Der erste Befehl ging verloren: nach 10 s Warten und 10 s Pause noch einmal, auch wenn das Sichern dauert."""
        for s in (0, 3, 9):
            zeiten, w = lauf(sichern_s=s, fail=[(at(19, 58), at(20, 5))])
            self.assertEqual(zeiten, [0, 20], s)
            self.assertEqual(w.st[SM], "auto")

    def test_langes_sichern_haelt_nur_den_lauf_auf(self):
        zeiten, w = lauf(sichern_s=40)
        self.assertEqual(zeiten, [0])
        self.assertEqual(w.st[SM], "auto")


if __name__ == "__main__":
    unittest.main()
