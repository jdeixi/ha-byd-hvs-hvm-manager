"""Karten „Verbraucher“, „Grundlast“ und „PV-Ertrag gegen Einstrahlung“ (Z-106): startet ihre Tests mit Node."""

import shutil
import subprocess
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("node"), "Node fehlt")
class Hauskarten(unittest.TestCase):
    def _lauf(self, datei: str) -> None:
        r = subprocess.run(["node", str(HIER / datei)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\b0 fehlgeschlagen")

    def test_verbraucher(self) -> None:
        self._lauf("haus_verbraucher_test.mjs")

    def test_grundlast(self) -> None:
        self._lauf("haus_grundlast_test.mjs")

    def test_ertrag(self) -> None:
        self._lauf("pv_ertrag_test.mjs")


if __name__ == "__main__":
    unittest.main()
