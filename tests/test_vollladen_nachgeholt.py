"""Vollladen, nachgeholte Meldung – was nur 2.0 betrifft (Z-174), darum ohne Blueprint-Vergleich.

Beobachtet 2.0, während die alte Automation von 1.x (ab Paket 1.78.1) lädt, sieht der 10-Minuten-Takt von 2.0 deren offenen
Text-Merker („w“) und wartet mit. Meldet die alte Automation inzwischen selbst, darf 2.0 nichts mehr melden – sonst stünde
„unterbrochen“ im Logbuch, und wer gerade umstellt, bekäme die Meldung doppelt.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import vollladen_s1 as S  # noqa: E402

T0 = int(S.B.T0.timestamp())
ENDE = T0 + 540  # eine Minute vor dem ersten Takt (600 s)
OFFEN = json.dumps({"t": T0 - 7200, "w": ENDE, "s": 98, "c": "3.512 V"})
OHNE_S = json.dumps({"t": T0 - 7200, "w": ENDE, "c": "3.512 V"})  # 1.x ab 1.79.0: Ladestand am Ende nicht lesbar (B-233)
FERTIG = json.dumps({"t": T0 - 7200})


def fahren(sprache: str = "de", ereignisse=(), merker: str = OFFEN):
    w = S.Welt(S.B.KernAusfuehrer(S.fabrik, sprache), soc=98, rate=0, steuerung=False, merker=merker,
               eingaben={"check_time": "03:00:00"}, ereignisse=list(ereignisse))
    for _ in range(22 * 60):
        w.step()
    return w, [x for x in w.spur if x[1] == "meldung"], [x for x in w.spur if x[1] == "dienst"]


class Nachgeholt(unittest.TestCase):
    def test_unterbrochen_meldet(self) -> None:
        for sprache, text in (("de", "Das Warten darauf wurde unterbrochen"), ("en", "waiting for it was interrupted")):
            with self.subTest(sprache=sprache):
                w, m, _ = fahren(sprache)
                self.assertEqual([x[0] for x in m], [780])
                self.assertIn(text, m[0][4])
                self.assertEqual(list(json.loads(w.st[S.MERKER])), ["t"])

    def test_alte_automation_hat_schon_gemeldet(self) -> None:
        for sek in (610, 720, 779):
            for merker in (FERTIG, ""):
                with self.subTest(sek=sek, merker=merker):
                    w, m, d = fahren(ereignisse=[(sek, S.MERKER, merker, None)])
                    self.assertEqual(m, [])
                    self.assertEqual([x for x in d if x[0] > sek], [], "danach nichts mehr stellen")
                    self.assertEqual(w.st[S.MERKER], merker)

    def test_auch_wenn_das_bms_inzwischen_voll_ist(self) -> None:
        _, m, _ = fahren(ereignisse=[(700, S.MERKER, FERTIG, None), (700, S.SOC, "100", None)])
        self.assertEqual(m, [])

    def test_ohne_ladestand_vom_ende(self) -> None:
        w, m, _ = fahren(merker=OHNE_S)
        self.assertEqual([x[0] for x in m], [780])
        self.assertIn("war dabei nicht lesbar, jetzt sind es 98 %", m[0][4])
        self.assertEqual(list(json.loads(w.st[S.MERKER])), ["t"])
        # die alte Automation hat inzwischen selbst gemeldet
        _, m, d = fahren(ereignisse=[(700, S.MERKER, FERTIG, None)], merker=OHNE_S)
        self.assertEqual((m, [x for x in d if x[0] > 700]), ([], []))


if __name__ == "__main__":
    unittest.main()
