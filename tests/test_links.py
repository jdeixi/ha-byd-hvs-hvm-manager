"""Links der Integration in die Anleitung (const.LINKS) und alle Verweise in README und docs/: Datei und Sprungziel da?
Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import unittest

_REPO = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "fronius_battery_manager")
_spec = importlib.util.spec_from_file_location("fbm_const", _ORDNER / "const.py")  # ohne Imports, ohne Home Assistant
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)
_BASIS = "https://github.com/jdeixi/ha-fronius-battery-manager/blob/main/"
SEITEN = [_REPO / "README.md", _REPO / "README.de.md", *sorted((_REPO / "docs").glob("*.md"))]


def sprungziele(seite: Path) -> set[str]:
    """Sprungziele einer Seite, gebildet wie auf GitHub (Überschrift klein, ohne Satzzeichen, Leerzeichen als „-“)."""
    ziele: set[str] = set()
    for titel in re.findall(r"^#{1,6} (.+)$", re.sub(r"(?ms)^```.*?^```$", "", seite.read_text("utf-8")), re.M):
        titel = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titel).strip().lower()
        ziel = re.sub(r"[^\w\- ]", "", titel).replace(" ", "-")
        n = 1
        while (frei := ziel if n == 1 else f"{ziel}-{n - 1}") in ziele:
            n += 1
        ziele.add(frei)
    return ziele


class Links(unittest.TestCase):
    def test_links_der_integration(self) -> None:
        for sprache, links in C.LINKS.items():
            for name, url in links.items():
                with self.subTest(sprache=sprache, link=name):
                    self.assertTrue(url.startswith(_BASIS), url)
                    datei, _, ziel = url[len(_BASIS):].partition("#")
                    self.assertIn(ziel, sprungziele(_REPO / datei))

    def test_verweise_in_den_seiten(self) -> None:
        for seite in SEITEN:
            text = re.sub(r"(?ms)^```.*?^```$", "", seite.read_text("utf-8"))
            for verweis in re.findall(r"\]\(([^)\s]+)\)", text):
                if re.match(r"[a-z]+:", verweis):
                    continue
                datei, _, ziel = verweis.partition("#")
                pfad = (seite.parent / datei).resolve() if datei else seite
                with self.subTest(seite=seite.name, verweis=verweis):
                    self.assertTrue(pfad.exists())
                    if ziel:
                        self.assertIn(ziel, sprungziele(pfad))


if __name__ == "__main__":
    unittest.main()
