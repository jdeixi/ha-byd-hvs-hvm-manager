"""Reserve nachführen: Im Probelauf ruht die Prüfung „entlädt trotz Reserve“ (nur in 2.0, darum ohne Blueprint-Vergleich).

Der Treiber setzt dafür ``kern.haelt_echt``. Wechselt die Integration von „Aktiv“ in den Probelauf und zurück, bleibt der
echte Merker stehen; die Reserve steht dabei weiter im Wechselrichter, gezählt wird nach derselben Regel wie in 1.x nach
einer Pause der Automation.
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import reserve_s1 as S  # noqa: E402


def lauf(w, *, echt: bool, soc: str, minuten: int = 60, res: str = "36.0"):
    """Ein Lauf ``minuten`` nach Beginn des Haltens; gibt (w danach, Zeilen „Achtung“, Meldungen) zurück."""
    def fabrik(e, sprache):
        kern = S.fabrik(e, sprache)
        kern.haelt_echt = lambda: echt
        return kern

    welt = {"soc": soc, "res": res, "merker": S.mk(v=20, g=int(float(res)), s=S.T0S + 300 - minuten * 60, q=38.5, w=w)}
    s = S.lauf(S.B.KernAusfuehrer(fabrik, "de"), {"minuten": 7, "welt": welt})
    return S.merker(s).get("w"), S.achtung(s), len(S.pushs(s))


class Probelauf(unittest.TestCase):
    def test_aktiv_meldet(self):
        self.assertEqual(lauf([30, 36.9, 1], echt=True, soc="35.8"), ([60, 35.8, 2], 1, 1))

    def test_probelauf_meldet_nie(self):
        for w in (0, [30, 38.5, 0], [30, 36.9, 1], [30, 35.8, 2]):
            for soc in ("35.8", "33.0", "20.0"):
                with self.subTest(w=w, soc=soc):
                    self.assertEqual(lauf(w, echt=False, soc=soc), (0, 0, 0))

    def test_zurueck_aktiv_und_die_reserve_hat_gehalten(self):
        self.assertEqual(lauf([30, 36.9, 1], echt=True, soc="36.4"), (0, 0, 0))

    def test_zurueck_aktiv_nach_langer_pause_beginnt_neu(self):
        self.assertEqual(lauf([30, 36.9, 1], echt=True, soc="35.0", minuten=91), ([91, 35.0, 0], 0, 0))

    def test_zurueck_aktiv_nach_einer_meldung_bleibt_es_bei_einer(self):
        self.assertEqual(lauf([30, 35.8, 2], echt=True, soc="33.0"), ([30, 35.8, 2], 0, 0))


if __name__ == "__main__":
    unittest.main()
