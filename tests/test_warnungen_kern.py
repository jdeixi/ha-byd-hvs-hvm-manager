"""Regeln der beiden Warn-Blueprints als Testfälle (Z-020). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Die Texte selbst prüft zusätzlich ``dev/test_warnungen_vorlagen.mjs`` gegen die Vorlagen der Blueprints im Wegwerf-HA.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import importlib
import os
from pathlib import Path
import sys
import types
import unittest

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
               / "byd_hvs_manager")
if "fbm" not in sys.modules:  # die Integration ohne ihr __init__ (das Home Assistant braucht)
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
K = importlib.import_module("fbm.warnungen_kern")

T0 = datetime(2026, 12, 9, 12, 0, 0)


def m(minuten: float) -> datetime:
    return T0 + timedelta(minutes=minuten)


class ZahlAusloeserTest(unittest.TestCase):
    def test_scharf_nur_ausserhalb_beim_start(self):
        a = K.ZahlAusloeser(below=2.8, dauer=timedelta(minutes=1))
        a.start("2.7")  # schon drunter: nicht scharf
        self.assertFalse(a.neu("2.6", m(0)))
        self.assertIsNone(a.frist)
        a.neu("2.9", m(1))  # raus → scharf
        a.neu("2.7", m(2))
        self.assertEqual(a.frist, m(3))

    def test_streng_kleiner(self):
        a = K.ZahlAusloeser(below=2.8)
        a.start("3.0")
        self.assertFalse(a.neu("2.8", m(0)))
        self.assertTrue(a.neu("2.79", m(1)))

    def test_streng_groesser(self):
        a = K.ZahlAusloeser(above=350)
        a.start("100")
        self.assertFalse(a.neu("350", m(0)))
        self.assertTrue(a.neu("351", m(1)))

    def test_wartezeit_und_abbruch(self):
        a = K.ZahlAusloeser(below=2.8, dauer=timedelta(minutes=1))
        a.start("3.0")
        a.neu("2.7", m(0))
        a.neu("2.75", m(0.5))  # bleibt drin: Frist bleibt
        self.assertFalse(a.faellig(m(0.9)))
        self.assertTrue(a.faellig(m(1)))
        self.assertFalse(a.faellig(m(5)))  # nur einmal
        a.neu("2.6", m(6))  # nicht wieder scharf
        self.assertIsNone(a.frist)

    def test_verlassen_hebt_auf(self):
        a = K.ZahlAusloeser(below=2.8, dauer=timedelta(minutes=1))
        a.start("3.0")
        a.neu("2.7", m(0))
        a.neu("2.9", m(0.5))
        self.assertFalse(a.faellig(m(2)))
        a.neu("2.7", m(3))  # war draußen → wieder scharf
        self.assertTrue(a.faellig(m(4)))

    def test_nicht_verfuegbar_macht_scharf(self):
        a = K.ZahlAusloeser(below=2.8)
        a.start("2.7")
        self.assertFalse(a.neu("unavailable", m(0)))
        self.assertTrue(a.neu("2.7", m(1)))
        a.start("2.7")
        a.neu(None, m(2))  # None = Kennzahl nicht verfügbar
        self.assertTrue(a.neu("2.7", m(3)))

    def test_text_ohne_zahl_hebt_frist_auf_macht_aber_nicht_scharf(self):
        a = K.ZahlAusloeser(below=2.8, dauer=timedelta(minutes=1))
        a.start("3.0")
        a.neu("2.7", m(0))
        a.neu("kaputt", m(0.5))
        self.assertFalse(a.faellig(m(2)))
        self.assertFalse(a.neu("2.7", m(3)))  # nicht scharf geworden
        self.assertIsNone(a.frist)

    def test_ohne_wartezeit_sofort(self):
        a = K.ZahlAusloeser(below=2.8, dauer=timedelta(0))
        a.start(None)
        self.assertTrue(a.neu("2.7", m(0)))


class ZustandAusloeserTest(unittest.TestCase):
    def test_fehler_nach_wartezeit(self):
        a = K.ZustandAusloeser(("0", "unavailable", "unknown"), timedelta(minutes=2))
        self.assertFalse(a.neu("0", m(0)))
        a.neu("5", m(1))
        self.assertFalse(a.faellig(m(2.9)))
        self.assertTrue(a.faellig(m(3)))

    def test_gleicher_wert_startet_nicht_neu(self):
        a = K.ZustandAusloeser(("0",), timedelta(minutes=2))
        a.neu("5", m(0))
        a.neu("5", m(1))  # nur Attribute
        self.assertTrue(a.faellig(m(2)))

    def test_anderer_fehler_startet_neu(self):
        a = K.ZustandAusloeser(("0",), timedelta(minutes=2))
        a.neu("5", m(0))
        a.neu("7", m(1))
        self.assertFalse(a.faellig(m(2)))
        self.assertTrue(a.faellig(m(3)))

    def test_zurueck_auf_null_hebt_auf(self):
        a = K.ZustandAusloeser(("0", "unavailable", "unknown"), timedelta(minutes=2))
        a.neu("5", m(0))
        a.neu("0", m(1))
        self.assertFalse(a.faellig(m(5)))
        a.neu("unavailable", m(6))
        self.assertIsNone(a.frist)


class ZellwarnungTest(unittest.TestCase):
    def test_vorgaben_wie_blueprint(self):
        e = K.ZellEinstellungen()
        self.assertEqual((e.min_cell_v, e.min_cell_minutes, e.spread_mv, e.spread_minutes, e.error_minutes, e.cooldown_hours),
                         (2.8, 1, 350, 10, 2, 6))

    def test_start_mit_tiefer_zelle_meldet_nach_wartezeit(self):
        z = K.Zellwarnung(K.ZellEinstellungen())
        self.assertEqual(z.start(m(0), "2.7", "100", "0"), [])
        self.assertEqual(z.naechste(), m(1))
        self.assertEqual(z.faellig(m(1)), [K.TIEF])

    def test_sperrzeit_gemeinsam(self):
        z = K.Zellwarnung(K.ZellEinstellungen())
        z.start(m(0), "3.2", "100", "0")
        z.werte(m(1), "2.7", "100")
        [g] = z.faellig(m(2))
        self.assertTrue(z.ausloesen(g, m(2)))
        z.werte(m(3), "3.2", "400")
        [g] = z.faellig(m(13))
        self.assertEqual(g, K.SPREIZUNG)
        self.assertFalse(z.ausloesen(g, m(13)))  # Sperrzeit 6 h
        self.assertEqual(z.zuletzt, m(2))  # nicht gemeldet → Zeit bleibt

    def test_sperrzeit_strikt_groesser(self):
        z = K.Zellwarnung(K.ZellEinstellungen(), zuletzt=m(0))
        self.assertFalse(z.darf(K.TIEF, m(6 * 60)))
        self.assertTrue(z.darf(K.TIEF, m(6 * 60 + 0.01)))

    def test_fehler_immer_und_setzt_sperrzeit(self):
        z = K.Zellwarnung(K.ZellEinstellungen(), zuletzt=m(0))
        self.assertTrue(z.ausloesen(K.FEHLER, m(1)))
        self.assertEqual(z.zuletzt, m(1))
        self.assertFalse(z.darf(K.TIEF, m(5 * 60)))  # Fehler-Meldung sperrt auch Zelle/Spreizung

    def test_fehler_beim_start(self):
        z = K.Zellwarnung(K.ZellEinstellungen())
        z.start(m(0), "3.2", "100", "12")
        self.assertEqual(z.faellig(m(2)), [K.FEHLER])

    def test_sperrzeit_null(self):
        z = K.Zellwarnung(K.ZellEinstellungen(cooldown_hours=0), zuletzt=m(0))
        self.assertTrue(z.darf(K.TIEF, m(0.01)))


class ZelleBenennenTest(unittest.TestCase):
    def test_ein_turm(self):
        self.assertEqual(K.schwaechste_zelle({(1, 1): [3300, 3290], (1, 2): [3310, 3280, 3280]}, 1, 2), "M2.2")

    def test_mehrere_tuerme(self):
        self.assertEqual(K.schwaechste_zelle({(1, 1): [3300], (2, 1): [3200]}, 2, 1), "T2.M1.1")

    def test_ohne_module(self):
        self.assertEqual(K.schwaechste_zelle({}, 1, 0), "?")


class ZellTextTest(unittest.TestCase):
    def test_de(self):
        self.assertEqual(K.zell_meldung(K.TIEF, "de", zelle="M1.15", tief="2.79", spreizung="", abweichung="", soc="8",
                                        fehler="", fehler_text=""),
                         ("Akku: Zelle schwach", "Zelle M1.15 bei 2,79 V (Ladestand 8 %)."))

    def test_komma_je_sprache(self):
        for lang, soll in (("de", "2,79"), ("en", "2.79"), ("es-419", "2.79"), ("ja", "2.79")):
            self.assertEqual(K.mit_komma("2.79", lang), soll, lang)
        for wert in ("unknown", "–", "", "8", "M1.15", "2026-12-01", "29.12."):
            self.assertEqual(K.mit_komma(wert, "de"), wert)

    def test_en_fehler(self):
        self.assertEqual(K.zell_meldung(K.FEHLER, "en-GB", zelle="", tief="", spreizung="", abweichung="", soc="",
                                        fehler="5", fehler_text="Cells voltage error"),
                         ("Battery: BMS error", "BMS reports error 5: Cells voltage error."))


class ZustandTextTest(unittest.TestCase):
    def test_wie_ha(self):
        self.assertEqual(K.zustand(2.79), "2.79")
        self.assertEqual(K.zustand(100.0), "100.0")
        self.assertEqual(K.zustand(0.1 + 0.2), "0.3")
        self.assertEqual(K.zustand(-12), "-12")
        self.assertEqual(K.zustand(None), "unknown")
        self.assertEqual(K._FLOAT_PRECISION, 15)
        self.assertEqual(K.zustand(1 / 3), "0.333333333333333")


HEUTE = datetime(2026, 12, 9, 9, 0, 0)


def quellen(**k):
    q = K.FruehQuellen(
        modul_zustand="-160", modul={"modul": 1, "turm": 1, "letzter_tag": "2026-12-01", "aenderung_mv": -45.5,
                                     "vergleich_mv": -110, "module_mv": [[-160], [-10]]},
        sprung={"mittel_letzte_5": 12.4, "zeit": "2026-12-05T06:10:00", "soc_vorher": 9, "ziel": 1},
        kapazitaet_zustand="8.9", kapazitaet={"anteil_nenn_prozent": 66, "gemessen_am": "2026-12-04", "nenn_kwh": 13.8,
                                              "richtung": "entladen", "geladen_kwh": 0})
    for n, v in k.items():
        setattr(q, n, v)
    return q


class FruehwarnungTest(unittest.TestCase):
    def test_vorgaben_wie_blueprint(self):
        e = K.FruehEinstellungen()
        self.assertEqual((e.module_limit_mv, e.module_change_mv, e.jump_limit, e.capacity_limit_pct, e.check_time,
                          e.max_age_days, e.repeat_days), (-150, 40, 10, 70, "09:00:00", 45, 7))

    def test_alle_vier_de(self):
        b = K.frueh_befunde(quellen(), K.FruehEinstellungen(), HEUTE, "de")
        self.assertEqual(b, [
            "Modul 1 (Turm 1): tiefste Zelle -160 mV zum Turm-Median beim tiefsten Ladestand (Grenze -150 mV, Stand 2026-12-01).",
            "Modul 1 (Turm 1): in 30 Tagen um 45 mV schlechter geworden (vorher -110 mV, Stand 2026-12-01).",
            "Ladestand unten: Bei „leer“ lag das BMS im Schnitt der letzten fünf Mal 12,4 Prozentpunkte zu hoch "
            "(zuletzt 9 → 1 % am 2026-12-05).",
            "Nutzbar zuletzt 8,9 kWh = 66 % von 13,8 kWh Nennkapazität (entladen am 2026-12-04; geladen leer → voll "
            "zuletzt – kWh).",
        ])

    def test_abschalten_mit_null(self):
        e = K.FruehEinstellungen(module_limit_mv=0, module_change_mv=0, jump_limit=0, capacity_limit_pct=0)
        self.assertEqual(K.frueh_befunde(quellen(), e, HEUTE, "de"), [])

    def test_zu_alt(self):
        e = K.FruehEinstellungen(max_age_days=7)
        b = K.frueh_befunde(quellen(), e, HEUTE, "de")  # Modul vom 01.12. ist 8 Tage alt
        self.assertEqual(len(b), 2)
        self.assertTrue(b[0].startswith("Ladestand unten"))

    def test_ein_modul_ohne_turm(self):
        q = quellen(modul={"modul": 2, "turm": 1, "letzter_tag": "2026-12-01", "module_mv": [[-160]]})
        b = K.frueh_befunde(q, K.FruehEinstellungen(module_change_mv=0, jump_limit=0, capacity_limit_pct=0), HEUTE, "de")
        self.assertEqual(b, ["Modul 2: tiefste Zelle -160 mV zum Turm-Median beim tiefsten Ladestand (Grenze -150 mV, "
                             "Stand 2026-12-01)."])

    def test_modul_unbekannt(self):
        q = quellen(modul_zustand="unknown")
        b = K.frueh_befunde(q, K.FruehEinstellungen(jump_limit=0, capacity_limit_pct=0), HEUTE, "de")
        self.assertEqual(len(b), 1)  # nur die Verschlechterung

    def test_en_richtung(self):
        b = K.frueh_befunde(quellen(), K.FruehEinstellungen(module_limit_mv=0, module_change_mv=0, jump_limit=0), HEUTE, "en")
        self.assertEqual(b, ["Last usable 8.9 kWh = 66 % of 13.8 kWh nominal capacity (discharged on 2026-12-04; last "
                             "charged empty → full – kWh)."])

    def test_meldung(self):
        self.assertEqual(K.frueh_meldung(["a", "b"], "/akku", "de"),
                         ("BYD-Akku: Frühwarnung", "a\nb\n\nVerlauf: Akku-Zellen-Karte → Akku-Info → Verlauf & Bericht – /akku"))

    def test_wiederholzeit(self):
        self.assertTrue(K.frueh_darf(None, HEUTE, 7))
        self.assertFalse(K.frueh_darf(HEUTE - timedelta(days=6), HEUTE, 7))
        self.assertTrue(K.frueh_darf(HEUTE - timedelta(days=7), HEUTE, 7))  # gleiche Prüfzeit, 10 min Spiel
        self.assertFalse(K.frueh_darf(HEUTE - timedelta(days=7) + timedelta(minutes=10), HEUTE, 7))

    def test_nur_beobachtet_sperrt_nicht(self):
        """Z-236"""
        self.assertTrue(K.nur_beobachtet({"stufe": "beobachten"}, True))
        self.assertFalse(K.nur_beobachtet({"stufe": "beobachten"}, False))  # beim Beobachten zählt es wie sonst
        self.assertFalse(K.nur_beobachtet({"stufe": "aktiv"}, True))
        self.assertFalse(K.nur_beobachtet({}, True))  # alte Speicher ohne Stufe
        self.assertFalse(K.nur_beobachtet(None, True))


if __name__ == "__main__":
    unittest.main()
