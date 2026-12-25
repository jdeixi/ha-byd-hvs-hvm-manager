"""Eigene Karten und Neo 3 in zwölf Sprachen: startet den Test und die Prüfung des Werkzeugs mit Node."""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


@unittest.skipUnless(shutil.which("node"), "Node fehlt")
class KartenSprachen(unittest.TestCase):
    def _node(self, *aufruf: str) -> str:
        r = subprocess.run(["node", *aufruf], capture_output=True, text=True, timeout=120, cwd=WURZEL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_texte_und_karten(self) -> None:
        """Texte nach den Regeln, und jede Karte verhält sich in allen zehn weiteren Sprachen richtig."""
        aus = self._node("tests/karten_sprachen_test.mjs")
        m = re.search(r"(\d+) bestanden, 0 fehlgeschlagen", aus)
        self.assertIsNotNone(m, aus)
        self.assertGreater(int(m[1]), 500)  # nicht leer durchgelaufen

    def test_bloecke_auf_dem_stand(self) -> None:
        """Was in karten/*.i18n.json steht, steht auch in den Karten."""
        self.assertEqual(self._node("werkzeuge/karten_sprachen.mjs", "--pruefen").count("passt, "), 5)


if __name__ == "__main__":
    unittest.main()
