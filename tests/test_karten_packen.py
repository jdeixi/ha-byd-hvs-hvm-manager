"""Karten gepackt ausliefern (Z-090): nie eine .gz, die nicht genau ihre .js enthält."""

import gzip
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
KOMP = WURZEL / "custom_components/byd_hvs_manager"
_spec = importlib.util.spec_from_file_location("karten_packen", KOMP / "karten_packen.py")
KP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(KP)

GROSS = ("// Karte\n" + "console.log('Akku');\n" * 400).encode()


class Kennung(unittest.TestCase):
    """Z-134: gehört zu genau einem Stand der Dateien."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.o = Path(self._t.name) / "manager" / "frontend"  # wie echt: Der Ordner der Integration liegt darüber
        self.o.mkdir(parents=True)
        (self.o / "a.js").write_bytes(GROSS)
        (self.o / "b.js").write_bytes(b"//b")
        self.vorher = KP.kennung(self.o)

    def tearDown(self):
        self._t.cleanup()

    def test_bleibt_ohne_aenderung(self):
        self.assertRegex(self.vorher, r"^[0-9a-f]{12}$")
        self.assertEqual(KP.kennung(self.o), self.vorher)
        KP.packen(self.o)  # die .gz zählen nicht mit
        self.assertEqual(KP.kennung(self.o), self.vorher)
        (self.o / "stand.json").write_text("{}")
        self.assertEqual(KP.kennung(self.o), self.vorher)

    def test_inhalt_neue_und_fehlende_datei(self):
        (self.o / "a.js").write_bytes(GROSS + b"//2")
        zwei = KP.kennung(self.o)
        (self.o / "c.js").write_bytes(b"//c")
        drei = KP.kennung(self.o)
        (self.o / "b.js").unlink()
        self.assertEqual(len({self.vorher, zwei, drei, KP.kennung(self.o)}), 4)

    def test_gleicher_inhalt_zu_anderer_zeit(self):
        """Weg auf die neue Version und zurück: derselbe Inhalt, aber unter dem Pfad könnte der Browser schon Neues haben."""
        s = (self.o / "a.js").stat()
        os.utime(self.o / "a.js", ns=(s.st_atime_ns, s.st_mtime_ns + 10**9))
        self.assertNotEqual(KP.kennung(self.o), self.vorher)

    def test_ordner_weg_und_zurueck(self):
        """Der Rückweg per Umbenennen: An den Dateien ändert sich nichts, unter dem alten Pfad lag aber inzwischen etwas anderes."""
        da, weg = self.o.parent, self.o.parent.with_name("manager-b23")
        zeiten = [(p.stat().st_mtime_ns, p.stat().st_ctime_ns) for p in KP._js(self.o)]  # noqa: SLF001
        time.sleep(0.05)  # Linux misst die Zeiten nur auf einige Millisekunden genau
        os.rename(da, weg)
        os.rename(weg, da)
        self.assertEqual([(p.stat().st_mtime_ns, p.stat().st_ctime_ns) for p in KP._js(self.o)], zeiten)  # noqa: SLF001
        self.assertNotEqual(KP.kennung(self.o), self.vorher)

    def test_ordner_fehlt(self):
        with self.assertRaises(OSError):  # karten.async_an nimmt dann den Pfad ohne Zwischenspeicher
            KP.kennung(self.o / "gibt" / "es" / "nicht")


class Packen(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.o = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def namen(self):
        return sorted(p.name for p in self.o.iterdir())

    def test_legt_passende_gz_an(self):
        (self.o / "a.js").write_bytes(GROSS)
        (self.o / "b.js").write_bytes(GROSS + b"//b")
        self.assertEqual(KP.packen(self.o), ["a.js.gz", "b.js.gz"])
        for n in ("a.js", "b.js"):
            self.assertEqual(gzip.decompress((self.o / (n + ".gz")).read_bytes()), (self.o / n).read_bytes())
        self.assertEqual(self.namen(), ["a.js", "a.js.gz", "b.js", "b.js.gz"])  # keine Zwischendatei übrig
        self.assertEqual(KP.packen(self.o), [])  # zweiter Lauf: nichts mehr zu tun

    def test_gleich_bei_jedem_lauf(self):
        """mtime=0: gleiche .js → gleiche .gz (sonst ändert sich das ETag bei jedem Start)."""
        (self.o / "a.js").write_bytes(GROSS)
        KP.packen(self.o)
        erst = (self.o / "a.js.gz").read_bytes()
        (self.o / "a.js.gz").unlink()
        KP.packen(self.o)
        self.assertEqual((self.o / "a.js.gz").read_bytes(), erst)

    def test_klein_und_andere_dateien_bleiben(self):
        (self.o / "klein.js").write_bytes(b"x" * (KP.KLEINST - 1))
        (self.o / "stand.json").write_bytes(GROSS)
        (self.o / "bild.png").write_bytes(GROSS)
        self.assertEqual(KP.packen(self.o), [])
        self.assertEqual(self.namen(), ["bild.png", "klein.js", "stand.json"])

    def test_aufraeumen_alte_kaputte_verwaiste(self):
        (self.o / "a.js").write_bytes(GROSS)
        (self.o / "b.js").write_bytes(GROSS)
        (self.o / "c.js").write_bytes(GROSS)
        (self.o / "a.js.gz").write_bytes(gzip.compress(GROSS))                  # passt → bleibt
        (self.o / "b.js.gz").write_bytes(gzip.compress(GROSS + b"//alt"))       # alte Fassung → weg
        (self.o / "c.js.gz").write_bytes(b"\x1f\x8b kaputt")                     # kaputt → weg
        (self.o / "weg.js.gz").write_bytes(gzip.compress(GROSS))                # .js fehlt → weg
        (self.o / ".packen-x1.tmp").write_bytes(b"halb")                        # Zwischendatei → weg
        (self.o / "bild.png.gz").write_bytes(b"fremd")                          # .png fehlt → weg (nur .gz mit Partner)
        self.assertEqual(KP.aufraeumen(self.o), [".packen-x1.tmp", "b.js.gz", "bild.png.gz", "c.js.gz", "weg.js.gz"])
        self.assertEqual(self.namen(), ["a.js", "a.js.gz", "b.js", "c.js"])
        self.assertEqual(KP.packen(self.o), ["b.js.gz", "c.js.gz"])
        self.assertEqual(KP.aufraeumen(self.o), [])

    def test_update_ueber_den_ordner(self):
        """Neue .js über eine alte kopiert (Marketplace oder von Hand): beim nächsten Start fliegt die alte .gz raus."""
        (self.o / "a.js").write_bytes(GROSS)
        KP.packen(self.o)
        (self.o / "a.js").write_bytes(GROSS + b"//neu")
        self.assertEqual(KP.aufraeumen(self.o), ["a.js.gz"])
        KP.packen(self.o)
        self.assertEqual(gzip.decompress((self.o / "a.js.gz").read_bytes()), GROSS + b"//neu")

    def test_ordner_fehlt(self):
        self.assertEqual(KP.aufraeumen(self.o / "fehlt"), [])

    def test_schreiben_klappt_nicht(self):
        """Platte voll o. Ä.: keine .gz, keine Zwischendatei, kein Fehler nach oben."""
        (self.o / "a.js").write_bytes(GROSS)
        with mock.patch.object(KP.os, "replace", side_effect=OSError("voll")):
            self.assertEqual(KP.packen(self.o), [])
        self.assertEqual(self.namen(), ["a.js"])
        with mock.patch.object(KP.tempfile, "mkstemp", side_effect=PermissionError("nur lesen")):
            self.assertEqual(KP.packen(self.o), [])
        self.assertEqual(self.namen(), ["a.js"])

    def test_js_aendert_sich_beim_packen(self):
        """Update im laufenden Betrieb: Die .gz wird nur übernommen, wenn die .js beim Umbenennen noch dieselbe ist."""
        (self.o / "a.js").write_bytes(GROSS)
        echt = KP.gzip.compress

        def packen_und_aendern(daten, **kw):
            (self.o / "a.js").write_bytes(GROSS + b"//neu")
            return echt(daten, **kw)

        with mock.patch.object(KP.gzip, "compress", side_effect=packen_und_aendern):
            self.assertEqual(KP.packen(self.o), [])
        self.assertEqual(self.namen(), ["a.js"])

    def test_loeschen_klappt_nicht(self):
        """Lässt sich eine alte .gz nicht löschen, geht der Fehler nach oben (karten.async_an meldet dann den Pfad nicht an)."""
        (self.o / "a.js").write_bytes(GROSS)
        (self.o / "a.js.gz").write_bytes(gzip.compress(b"alt"))
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("nur lesen")):
            with self.assertRaises(OSError):
                KP.aufraeumen(self.o)

    def test_rechte(self):
        (self.o / "a.js").write_bytes(GROSS)
        KP.packen(self.o)
        self.assertEqual(os.stat(self.o / "a.js.gz").st_mode & 0o777, 0o644)


class Eingebaut(unittest.TestCase):
    def test_karten_ruft_auf(self):
        """karten.async_an räumt vor dem Anmelden des Pfads auf und packt danach im Hintergrund."""
        s = (KOMP / "karten.py").read_text(encoding="utf-8")
        s = s[s.index("async def async_an"):]
        a, r, p = s.index("karten_packen.aufraeumen"), s.index("async_register_static_paths"), s.index("_packen(hass)")
        self.assertLess(a, r)
        self.assertLess(r, p)
        self.assertIn("return None", s[a:r])

    def test_keine_gz_im_repository(self):
        """Die .gz entstehen erst in Home Assistant; im Repository wären sie eine zweite, ungeprüfte Fassung."""
        self.assertEqual(sorted(p.name for p in (KOMP / "frontend").glob("*.gz")), [])
        self.assertIn("*.js.gz", (WURZEL / ".gitignore").read_text(encoding="utf-8"))

    def test_echte_karten_werden_kleiner(self):
        js = [p for p in (KOMP / "frontend").glob("*.js") if p.stat().st_size >= KP.KLEINST]
        self.assertTrue(js)
        roh = sum(p.stat().st_size for p in js)
        with tempfile.TemporaryDirectory() as t:
            for p in js:
                (Path(t) / p.name).write_bytes(p.read_bytes())
            self.assertEqual(len(KP.packen(Path(t))), len(js))
            gepackt = sum(p.stat().st_size for p in Path(t).glob("*.gz"))
        self.assertLess(gepackt, roh * 0.4, (roh, gepackt))


if __name__ == "__main__":
    unittest.main()
