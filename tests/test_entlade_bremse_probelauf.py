"""Entlade-Bremse: Im Probelauf ruht die Zeile „Achtung: Der Akku entlädt trotz angehobener Notstromreserve“ (nur 2.0).

Im Probelauf hebt die Integration die Reserve nur in Gedanken. Entlädt der Akku dann weiter, ist das kein Leck, sondern
erwartet. Der Treiber setzt dafür ``kern.haelt_echt`` (Z-060). Ohne Probelauf bleibt alles wie im Blueprint (S-1).
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import entlade_bremse_s1 as S  # noqa: E402

ACHTUNG = ("Achtung: Der Akku entlädt trotz", "Warning: the battery keeps discharging")


def lauf(echt: bool, sprache: str, name: str = "12 "):
    def fabrik(e, spr):
        kern = S.fabrik(e, spr)
        kern.haelt_echt = lambda: echt
        return kern

    sz = next(x for x in S.szenarien() if x["name"].startswith(name))
    s = S.lauf(S.B.KernAusfuehrer(fabrik, sprache), sz)
    return s, S.logs(s, *ACHTUNG), S.reserven(s)


class Probelauf(unittest.TestCase):
    def test_aktiv_meldet_das_leck(self):
        for sprache in ("de", "en"):
            with self.subTest(sprache=sprache):
                _, achtung, res = lauf(True, sprache)
                self.assertTrue(achtung)
                self.assertEqual(res[:1], [12])

    def test_probelauf_schreibt_keine_falsche_zeile(self):
        for sprache in ("de", "en"):
            with self.subTest(sprache=sprache):
                _, achtung, res = lauf(False, sprache)
                self.assertEqual(achtung, [])
                self.assertEqual(res[:1], [12])  # sonst gleich: der Eingriff selbst läuft wie vorher

    def test_sonst_gleich(self):
        # Ohne Leck: Probelauf und Aktiv schreiben dasselbe Logbuch
        for sprache in ("de", "en"):
            with self.subTest(sprache=sprache):
                a, _, _ = lauf(True, sprache, "1 ")
                b, _, _ = lauf(False, sprache, "1 ")
                self.assertEqual(a.logbuch, b.logbuch)

    def test_umgestellte_reserve(self):
        # 1.x B-263: „Aktiv“ bremst neu. Im Probelauf fällt die nur gedachte Reserve bei jedem Aussetzer auf die echte zurück:
        # Das ist keine Umstellung, sonst stünde nach jedem Aussetzer wieder „würde bremsen“ da
        for sprache in ("de", "en"):
            with self.subTest(sprache=sprache):
                _, _, res = lauf(True, sprache, "50 ")
                self.assertEqual(res, [12, 12])
                s, _, res = lauf(False, sprache, "50 ")
                self.assertEqual(res, [12])
                self.assertEqual(S.logs(s, "im Eingriff umgestellt", "was changed while"), [])


if __name__ == "__main__":
    unittest.main()
