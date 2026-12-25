"""BMS-Log aus Be Connect einlesen: Nur Zeilen mit den 23 Datenbytes zählen, und bei einer falschen Datei wird nichts
gespeichert (1.x-Integration 1.5.1, B-173). Die Werte hier sind erfunden."""

from __future__ import annotations

import argparse
from datetime import timezone
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
from welt import kern_laden  # noqa: E402

bmslog = kern_laden("bmslog_core")

GUT = " ".join(f"{i:02X}" for i in range(23))


def datei(ordner, name, *zeilen):
    p = Path(ordner) / name
    p.write_text("Time\tCode\tEvent\tData\n" + "".join("\t".join(z) + "\n" for z in zeilen), encoding="latin-1")
    return str(p)


class Export(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.o = self._t.name

    def test_rohe_datei(self):
        rows, bad = bmslog.read_export(datei(self.o, "roh.xls", ("2026-01-02 03:04:05", "17", "Test", GUT)))
        self.assertEqual((len(rows), bad, rows[0][1], len(rows[0][4])), (1, 0, 17, 23))

    def test_kurze_und_leere_zeilen_zaehlen_als_unlesbar(self):
        rows, bad = bmslog.read_export(datei(
            self.o, "gemischt.xls", ("2026-01-02 03:04:05", "17", "Test", GUT), ("2026-01-02 03:05:05", "17", "Test", "01 02 03"),
            ("2026-01-02 03:06:05", "17", "Test", ""), ("2026-01-02 03:07:05", "17", "Test", GUT + " 17"),
            ("2026-01-02 03:08:05", "17", "Test", "Text")))
        self.assertEqual((len(rows), bad), (1, 4))

    def test_uebersetzte_datei_wird_abgelehnt(self):
        with self.assertRaises(SystemExit) as e:
            bmslog.read_export(datei(self.o, "info.xls", ("2026-01-02 03:04:05", "17", "Test", "")))
        self.assertIn("Historical Data", str(e.exception))

    def test_leere_datei_ist_kein_fehler(self):
        self.assertEqual(bmslog.read_export(datei(self.o, "leer.xls")), ([], 0))

    def test_eine_falsche_datei_speichert_auch_die_gute_nicht(self):
        gut = datei(self.o, "roh.xls", ("2026-01-02 03:04:05", "17", "Test", GUT))
        falsch = datei(self.o, "info.xls", ("2026-01-02 03:04:05", "17", "Test", ""))
        gespeichert = []
        alt = bmslog.store
        bmslog.store = lambda *a, **k: gespeichert.append(a) or 1
        self.addCleanup(setattr, bmslog, "store", alt)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with self.assertRaises(SystemExit):
            bmslog.cmd_import(argparse.Namespace(files=[gut, falsch]), db, timezone.utc)
        self.assertEqual(gespeichert, [])
        self.assertEqual(bmslog.cmd_import(argparse.Namespace(files=[gut]), db, timezone.utc), 1)


if __name__ == "__main__":
    unittest.main()
