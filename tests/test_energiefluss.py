"""Karte „PV-Energiefluss“ und der Reiter im Dashboard (Z-057): startet tests/energiefluss_test.mjs mit Node."""

import shutil
import subprocess
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent


class Energiefluss(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node fehlt")
    def test_karte(self) -> None:
        r = subprocess.run(["node", str(HIER / "energiefluss_test.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\b0 fehlgeschlagen")

    def test_frontend_ist_aktuell(self) -> None:
        """Wer karten/ ändert, muss werkzeuge/karten_holen.py laufen lassen – sonst bekäme der Nutzer die alte Karte."""
        vorn = HIER.parent / "custom_components/fronius_battery_manager/frontend"
        for p in sorted((HIER.parent / "karten").glob("*.js")):
            self.assertEqual(p.read_bytes(), (vorn / p.name).read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
