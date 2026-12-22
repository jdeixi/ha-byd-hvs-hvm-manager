"""Karten in frontend/: kein Uhrzeit- oder Datumsfeld des Browsers (1.x B-158 Teil 1 und 2, Z-082, Z-087)."""

import importlib.util
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
VORN = WURZEL / "custom_components/byd_hvs_manager/frontend"
_spec = importlib.util.spec_from_file_location("karten_holen", WURZEL / "werkzeuge/karten_holen.py")
KH = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(KH)


class KeinBrowserFeld(unittest.TestCase):
    def test_keine_uhrzeit_und_kein_datum(self):
        """<input type="time|date|datetime-local"> lässt die Home-Assistant-App am Mac abstürzen; die Karten nehmen
        <aks-zeit>, <aks-datum> und <az-datum>.

        werkzeuge/karten_holen.py bricht schon beim Holen ab – das hier fängt es auch in der CI, wo 1.x fehlt."""
        dateien = sorted(VORN.glob("*.js"))
        self.assertTrue(dateien)
        for p in dateien:
            self.assertFalse(KH.browser_feld(p.read_bytes()), p.name)

    def test_erkennung(self):
        for ja in (b'<input type="time">', b'<input type="datetime-local" class="hin">', b"<input class=x type='date'>",
                   b"<input type=date>", b'<INPUT TYPE="Time">', b'<input ${a} type="datetime-local">'):
            self.assertTrue(KH.browser_feld(ja), ja)
        for nein in (b'<aks-datum mode="datetime-local" echo>', b'<az-datum mode="date">', b'k === "datetime-local"',
                     b'<input type="number">', b'<input type="text" placeholder="time">', b'.type = "time"',
                     b'<input type="timer">'):
            self.assertFalse(KH.browser_feld(nein), nein)


class Baustein(unittest.TestCase):
    """Z-109: Die Regel für den Ladestand kommt aus der Akku-Steuerung desselben Commits in „PV-Energiefluss“."""

    KARTE = "pv-energiefluss-card.js"
    NEU = b"// >>> byd-ladestand (x)\nconst AKS_LST = ((B) => { neu })(AKS_BYD);\n// <<< byd-ladestand"
    ALT = b"a\n// >>> byd-ladestand (x)\nconst EFN_LST = ((B) => { alt })(EFN_BYD);\n// <<< byd-ladestand\nb"

    def test_nachgezogen(self):
        dazu = {self.KARTE: self.ALT, "andere.js": b"x"}
        neu = KH.mit_baustein(dazu, b"vorne\n" + self.NEU + b"\nhinten")
        self.assertEqual(neu, {self.KARTE: b"a\n" + self.NEU.replace(b"AKS_", b"EFN_") + b"\nb", "andere.js": b"x"})
        self.assertEqual(dazu[self.KARTE], self.ALT)

    def test_bricht_ab(self):
        for karte, steuerung in ((b"ohne", self.NEU), (self.ALT, b"ohne"), (self.ALT, self.NEU + self.NEU),
                                 (self.ALT, self.NEU.replace(b"(AKS_BYD)", b"(X)"))):
            with self.assertRaises(SystemExit):
                KH.mit_baustein({self.KARTE: karte}, steuerung)


if __name__ == "__main__":
    unittest.main()
