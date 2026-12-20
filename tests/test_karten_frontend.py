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


if __name__ == "__main__":
    unittest.main()
