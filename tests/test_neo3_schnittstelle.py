"""Wächter für „Neo 3“: Gibt es alles, was die Karte von den bisherigen Karten benutzt, dort noch, und zeichnet sie damit? Startet die Tests mit Node."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent


class Schnittstelle(unittest.TestCase):
    def test_liste_ist_lesbar(self) -> None:
        """Auch ohne Node: Die Liste ist gültiges JSON und jedes Kürzel meint eine Karte, die darin steht."""
        liste = json.loads((HIER / "neo3_schnittstelle.json").read_text(encoding="utf-8"))
        karten = set(liste["motoren"])
        ziele = [z for k in liste["kuerzel"].values() for x in k.values() for z in (x if isinstance(x, list) else [x])]
        self.assertTrue(ziele)
        for z in [*ziele, *liste["ueber"].values(), liste["kopiertes_markup"]["karte"]]:
            self.assertIn(z.split(":")[0], karten)
        # Selektoren stehen so da, wie der Wächter sie vergleicht: ohne Anführungszeichen, ein Leerzeichen, keins um „>“
        for tag, karte in liste["motoren"].items():
            for s in karte.get("selektoren", []):
                self.assertEqual(s, re.sub(r"\s*>\s*", ">", re.sub(r"\s+", " ", re.sub(r"[\"']", "", s))), tag)

    def _node(self, datei: str, mindestens: int) -> str:
        r = subprocess.run(["node", str(HIER / datei)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\b0 fehlgeschlagen")
        # nicht leer durchgelaufen
        m = re.search(r"(\d+) (?:geprüft|bestanden)", r.stdout)
        self.assertIsNotNone(m, r.stdout)
        self.assertGreater(int(m[1]), mindestens)
        return r.stdout

    @unittest.skipUnless(shutil.which("node"), "Node fehlt")
    def test_waechter(self) -> None:
        """Namen, in beide Richtungen: Karten → Liste und Neo 3 → Liste."""
        aus = self._node("neo3_schnittstelle_test.mjs", 300)
        # Karten, die hier nicht liegen, bleiben ungeprüft: Das muss ohne -v in der letzten Zeile stehen
        liste = json.loads((HIER / "neo3_schnittstelle.json").read_text(encoding="utf-8"))["motoren"]
        for tag in (t for t, karte in liste.items() if karte.get("nur_wenn_da")):
            liegt_da = (HIER.parent / "custom_components/byd_hvs_manager/frontend" / f"{tag}.js").exists()
            self.assertEqual(tag in aus.strip().splitlines()[-1], not liegt_da, aus)

    @unittest.skipUnless(shutil.which("node"), "Node fehlt")
    def test_zeichnen(self) -> None:
        """Neo 3 findet in den gezeichneten Karten, was es sucht, und zeigt es."""
        self._node("neo3_zeichnen_test.mjs", 100)

    @unittest.skipUnless(shutil.which("node"), "Node fehlt")
    def test_einstrahlung(self) -> None:
        """Das Urteil je Dachfläche, und die Ansicht „Einstrahlung“ mit der Karte pv-ertrag-card."""
        self._node("neo3_urteil_test.mjs", 15)
        self._node("neo3_ertrag_test.mjs", 80)


if __name__ == "__main__":
    unittest.main()
