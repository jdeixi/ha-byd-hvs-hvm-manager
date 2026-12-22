"""Vollladen mit Kostal, SMA oder Sungrow (Z-132, nur 2.0, darum ohne Blueprint-Vergleich).

2.0 schreibt dort nichts an den Wechselrichter. Stellte der Wächter bei „Aktiv“ den Akku-Modus um und meldete „Lädt jetzt
aus dem Netz“, lüde trotzdem niemand. Darum erinnert er dann nur.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import vollladen_s1 as S  # noqa: E402

FK = S.B.kern_laden("funktionen_kern")


def lauf(sprache: str = "de", ohne: bool = True, minuten: int = 6, **welt):
    def fabrik(e, spr):
        k = S.fabrik(e, spr)
        return S.VL.Vollladen(k.r, replace(k.e, ohne_steuerung=ohne))

    return S.lauf(S.B.KernAusfuehrer(fabrik, sprache), {"minuten": minuten, "welt": welt})


class OhneSteuerung(unittest.TestCase):
    def test_aktiv_erinnert_nur(self):
        for sprache, satz in (("de", "kann deinen Wechselrichter noch nicht steuern"), ("en", "cannot control your inverter yet")):
            with self.subTest(sprache=sprache):
                w = lauf(sprache)
                self.assertEqual(S.anlaesse(w), ["erinnerung"])
                self.assertIn(satz, S.meldung(w, "erinnerung"))
                self.assertEqual((w.st[S.MODUS], w.st[S.EINGRIFF], w.st[S.ZIEL], w.st[S.MERKER]), ("Automatik", "off", "80.0", ""))

    def test_mit_steuerung_laedt_er(self):
        self.assertEqual(S.anlaesse(lauf(ohne=False))[0], "start")

    def test_nur_erinnern_nennt_keinen_weg_der_nicht_geht(self):
        for sprache, falsch in (("de", ("Laden aus Netz", "„Aktiv“")), ("en", ("Charge from grid", "“Aktiv”"))):
            text = S.meldung(lauf(sprache, stufe="Nur erinnern"), "erinnerung")
            self.assertTrue(text)
            for f in falsch:
                self.assertNotIn(f, text)

    def test_keine_vorankuendigung(self):
        # Prüfzeit 18:31, 3 h vorher ist 15:31: mit Steuerung kündigt er an, ohne nicht
        welt = {"eingaben": {"check_time": "18:31:00", "announce_hours": 3}}
        self.assertEqual(S.anlaesse(lauf(ohne=False, **welt)), ["vorschau"])
        self.assertEqual(S.anlaesse(lauf(**welt)), [])

    def test_aus_bleibt_aus_und_noch_nicht_faellig_ist_still(self):
        self.assertEqual(S.anlaesse(lauf(stufe="Aus")), [])
        self.assertEqual(S.anlaesse(lauf(zuletzt=5)), [])

    def test_voll_merkt_er_sich_weiter(self):
        w = lauf(soc=100, zuletzt=20, eingaben={"check_time": "15:35:00"})  # erst 2 min voll, dann die Prüfzeit
        self.assertEqual(len(S.schreib(w, S.ZULETZT)), 1)
        self.assertEqual(S.anlaesse(w), [])


class Geraetetest(unittest.TestCase):
    """Was den Gerätetest von Kostal und SMA sperrt: jede Funktion auf „Aktiv“, aber nicht die bloße Erinnerung."""

    def aktive(self, **treiber):
        return FK.aktive(SimpleNamespace(**{k: SimpleNamespace(**v) for k, v in treiber.items()}))

    def test_erinnerung_sperrt_nicht(self):
        attr = FK.FUNKTIONEN["fronius_akku_vollladen"][0]
        self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv", "nur_erinnern": True}}), [])
        self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv", "nur_erinnern": False}}), ["fronius_akku_vollladen"])

    def test_jede_andere_funktion_sperrt(self):
        for schluessel, (attr, _f) in FK.FUNKTIONEN.items():
            with self.subTest(schluessel):
                self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv"}}), [schluessel])
                self.assertEqual(self.aktive(**{attr: {"stufe": "beobachten"}}), [])
        self.assertEqual(FK.aktive(None), [])


if __name__ == "__main__":
    unittest.main()
