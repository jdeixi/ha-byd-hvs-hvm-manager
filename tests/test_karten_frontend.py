"""Karten in frontend/: kein Uhrzeitfeld des Browsers (1.x B-158, Z-082)."""

import unittest
from pathlib import Path

VORN = Path(__file__).resolve().parent.parent / "custom_components/byd_hvs_manager/frontend"


class KeinUhrzeitfeld(unittest.TestCase):
    def test_kein_type_time(self):
        """<input type="time"> lässt die Home-Assistant-App am Mac abstürzen; die Karten nehmen <aks-zeit>.

        werkzeuge/karten_holen.py bricht schon beim Holen ab – das hier fängt es auch in der CI, wo 1.x fehlt."""
        dateien = sorted(VORN.glob("*.js"))
        self.assertTrue(dateien)
        for p in dateien:
            self.assertNotIn(b'type="time"', p.read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
