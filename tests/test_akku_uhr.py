"""BMS-Log: Wird die Uhr des Akkus gestellt, stimmen auch die Einträge von davor (1.x-Integration 1.6.2, B-302). Gelesen wird von neu
nach alt; ohne Akku, alle Einträge erfunden:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
from welt import kern_laden  # noqa: E402

B = kern_laden("bmslog_core")
JETZT = datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc)


def zeit(minuten, versatz):
    return (JETZT - timedelta(minutes=minuten) + timedelta(seconds=versatz)).strftime("%Y-%m-%d %H:%M:%S")


def eintrag(minuten, versatz):
    return zeit(minuten, versatz), 4, bytes(23)


def gestellt(minuten, alt, neu):
    t = JETZT - timedelta(minutes=minuten) + timedelta(seconds=neu)
    return zeit(minuten, alt), 111, bytes([t.year - 2000, t.month, t.day, t.hour, t.minute, t.second]) + bytes([255] * 17)


def uhr(versatz, alt=None):
    return B.Uhr(versatz, JETZT + timedelta(seconds=versatz), alt)


class Sprung(unittest.TestCase):
    def test_nur_gestellte_uhren(self):
        for alt, neu, soll in ((3600, 0, 3600), (0, 3600, -3600), (13, 0, 0), (0, -13, 0), (59, 0, 0), (60, 0, 60), (2 * 86400, 0, 0)):
            self.assertEqual(B.uhr_sprung(*gestellt(10, alt, neu)), soll, (alt, neu))

    def test_anderer_code_oder_unsinn(self):
        ts, _, b = gestellt(10, 3600, 0)
        self.assertEqual(B.uhr_sprung(ts, 4, b), 0)
        self.assertEqual(B.uhr_sprung(ts, 111, bytes([26, 13, 40, 0, 0, 0])), 0)
        self.assertEqual(B.uhr_sprung(ts, 111, bytes([255] * 23)), 0)


class Versatz(unittest.TestCase):
    def test_zurueckgestellt(self):
        self.assertEqual(uhr(0).seite([eintrag(5, 0), gestellt(10, 3600, 0), eintrag(15, 3600), eintrag(90, 3600)]), [0, 3600, 3600, 3600])

    def test_vorgestellt(self):
        self.assertEqual(uhr(0).seite([eintrag(9, 0), gestellt(10, -3600, 0), eintrag(15, -3600)]), [0, -3600, -3600])

    def test_vorgestellt_mit_dem_versatz_vom_letzten_lauf(self):
        self.assertEqual(uhr(0, alt=-3600).seite([eintrag(5, 0), gestellt(300, -3600, 0), eintrag(400, -3600)]), [0, -3600, -3600])

    def test_taeglicher_abgleich_ist_kein_sprung(self):
        self.assertEqual(uhr(0).seite([eintrag(5, 0), gestellt(10, 13, 0), eintrag(15, 13)]), [0, 0, 0])

    def test_ohne_beleg_bleibt_es(self):
        """Ein Akku, der in 111 Ortszeit statt seiner Uhr einträgt, verschiebt nichts."""
        ts, code, b = gestellt(10, 0, 3600)
        self.assertEqual(uhr(0, alt=0).seite([eintrag(5, 0), (ts, code, b), eintrag(15, 0)]), [0, 0, 0])

    def test_seite_doppelt_und_wieder_vorn(self):
        u = uhr(0)
        seite = [gestellt(10, 3600, 0), eintrag(15, 3600)]
        self.assertEqual(u.seite([eintrag(5, 0)]), [0])
        self.assertEqual(u.seite(seite), [3600, 3600])
        self.assertEqual(u.seite(seite), [3600, 3600])
        self.assertEqual(u.seite([eintrag(200, 3600)]), [3600])
        self.assertEqual(u.seite([eintrag(2, 0), eintrag(5, 0)]), [0, 0])  # der Lesezeiger steht wieder vorn

    def test_leere_seite(self):
        self.assertEqual(uhr(0).seite([]), [])


if __name__ == "__main__":
    unittest.main()
