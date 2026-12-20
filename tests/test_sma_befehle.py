"""SMA-Übersetzung (sma_befehle, Stufe 3): Modus + Watt → Register, die 2.0 schreiben würde. Ohne HA, ohne pytest:

    python3 -m unittest tests.test_sma_befehle -v

Prüft: nur Register aus ``ERLAUBT``, nie eine Einstellung (Reserve, Rückfall), Sollwert nur mit 41193 = Rückfallwert,
Netzladen sonst über das Fenster (2289/2290, kleinste = größte Leistung), Grenzen und Sperren in der Automatik (1438),
ohne bestandene Probe nichts, Watt begrenzt, auto schreibt einmal Automatik mit offenen Grenzen (und schaltet einen
Sollwert aus), Text fürs Logbuch (``wr_befehle.beschreiben``) mit Grund bei jedem „geht nicht“, auf Deutsch und Englisch.
"""

from __future__ import annotations

import importlib
import itertools
import os
from pathlib import Path
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
B = importlib.import_module("fbm.sma_befehle")
S = importlib.import_module("fbm.sma_lesen")
WB = importlib.import_module("fbm.wr_befehle")


def u(modus, watt, p):
    """→ (Liste, nachschreiben_s, Hinweis) wie vor dem Gerüst – liest sich in den Tests kürzer."""
    v = B.befehle(modus, watt, p, None)
    return v.schreiben, v.nachschreiben_s, v.hinweis

NIE = {40723, 40073, 41193, 41195, 41215, 40210}  # Einstellungen im Speicher des Wechselrichters


def probe(rueckfall=S.RUECKFALL_WERT, steuerung=S.JA, zustand=S.BESTANDEN):
    werte = {"soc": 57, "laden_w": 0, "entladen_w": 0}
    if rueckfall is not None:
        werte["rueckfall_art"] = rueckfall
    if steuerung is not None:
        werte["steuerung_verfuegbar"] = steuerung
    return {"zustand": zustand, "werte": werte, "hinweise": []}


WATT = {"netz_laden": 500, "netz_entladen": 500, "pv_grenze": 800, "entladegrenze": 700}


def register(liste):
    return [r for r, _t, _w in liste]


class TestSmaBefehle(unittest.TestCase):
    def test_nur_erlaubte_register(self):
        proben = [probe(), probe(rueckfall=S.RUECKFALL_BLEIBT), probe(rueckfall=None), probe(steuerung=None)]
        watten = [WATT, {}, {"netz_laden": 99999, "pv_grenze": -5, "entladegrenze": float("nan")}]
        for modus, p, w in itertools.product(WB.MODI + ("quatsch",), proben, watten):
            liste, _n, _h = u(modus, w, p)
            self.assertTrue(set(register(liste)) <= B.ERLAUBT, (modus, liste))
            self.assertFalse(set(register(liste)) & NIE, (modus, liste))
            for _r, typ, wert in liste:
                self.assertIn(typ, ("u32", "s32"))
                self.assertLessEqual(abs(wert), max(B.MAX_W, B.AUS, B.ENTLADEN))
            arten = [w for r, _t, w in liste if r == B.BETRIEBSART]
            self.assertTrue(set(arten) <= {B.AUTOMATIK, B.LADEN, B.ENTLADEN}, (modus, liste))  # nie 303/2424
        self.assertFalse(B.ERLAUBT & NIE)

    def test_ohne_bestandene_probe_nichts(self):
        for p in (None, {}, probe(zustand=S.NICHT_BESTANDEN), probe(zustand=S.KEINE_VERBINDUNG)):
            for modus in WB.MODI:
                self.assertEqual(u(modus, WATT, p), ([], None, "probe_nicht_bestanden"))

    def test_steuerung_nicht_verfuegbar(self):
        self.assertEqual(u("charge_from_grid", WATT, probe(steuerung=S.NEIN)),
                         ([], None, "steuerung_nicht_verfuegbar"))

    def test_netzladen_mit_sollwert(self):
        liste, n, h = u("charge_from_grid", WATT, probe())
        self.assertEqual(liste, [(40151, "u32", 802), (40149, "s32", -500)])
        self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
        liste, _n, _h = u("discharge_to_grid", WATT, probe())
        self.assertEqual(liste, [(40151, "u32", 802), (40149, "s32", 500)])

    def test_netzladen_ohne_rueckfallwert_ueber_fenster(self):
        """41193 ≠ 2507: kein Sollwert, sondern Betriebsart 2289/2290 mit kleinster = größter Leistung (wie beim Tester)."""
        for p in (probe(rueckfall=S.RUECKFALL_BLEIBT), probe(rueckfall=None)):
            liste, n, h = u("charge_from_grid", WATT, p)
            self.assertEqual(liste, [(41259, "u32", 2289), (40793, "u32", 500), (40795, "u32", 500), (40797, "u32", 0),
                                     (40799, "u32", B.FREI_W), (40801, "s32", 0)])
            self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
            liste, n, h = u("discharge_to_grid", WATT, p)
            self.assertEqual(liste, [(41259, "u32", 2290), (40793, "u32", 0), (40795, "u32", B.FREI_W), (40797, "u32", 500),
                                     (40799, "u32", 500), (40801, "s32", 0)])
            self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
            self.assertNotIn(40151, register(liste))  # Sollwert nie benutzt: nicht anfassen
            self.assertEqual(u("charge_from_grid", {}, p), ([], None, "leistung_fehlt"))

    def test_watt_begrenzt_und_geprueft(self):
        liste, _n, _h = u("charge_from_grid", {"netz_laden": 99999}, probe())
        self.assertEqual(liste[1], (40149, "s32", -B.MAX_W))
        for w in ({}, {"netz_laden": -1}, {"netz_laden": "x"}, {"netz_laden": None}, {"netz_laden": float("nan")}):
            self.assertEqual(u("charge_from_grid", w, probe()), ([], None, "leistung_fehlt"))

    def test_auto(self):
        frei = [(41259, "u32", 1438), (40793, "u32", 0), (40795, "u32", B.FREI_W), (40797, "u32", 0),
                (40799, "u32", B.FREI_W), (40801, "s32", 0)]
        self.assertEqual(u("auto", {}, probe()), ([(40151, "u32", 803)] + frei, None, None))  # einmal
        self.assertEqual(u("auto", {}, probe(rueckfall=S.RUECKFALL_BLEIBT)), (frei, None, None))

    def test_fenster(self):
        def satz(modus, p=None):
            liste, n, h = u(modus, WATT, p or probe())
            self.assertEqual((n, h), (B.NACHSCHREIBEN_S, None))
            return dict((r, w) for r, _t, w in liste)

        s = satz("block_charging")
        self.assertEqual((s[40151], s[40795], s[40799]), (803, 0, B.FREI_W))  # Sollwert zuerst aus
        s = satz("block_discharging", probe(rueckfall=S.RUECKFALL_BLEIBT))
        self.assertNotIn(40151, s)  # Sollwert nie benutzt: nicht anfassen
        self.assertEqual((s[40795], s[40799]), (B.FREI_W, 0))
        self.assertEqual((satz("pv_charge_limit")[40795], satz("pv_charge_limit")[40799]), (800, B.FREI_W))
        self.assertEqual(satz("discharge_limit")[40799], 700)
        s = satz("charge_and_discharge_limit")
        self.assertEqual((s[40793], s[40795], s[40797], s[40799], s[40801]), (0, 800, 0, 700, 0))
        self.assertEqual(s[41259], 1438)  # Grenzen und Sperren in der Automatik
        liste, _n, _h = u("block_charging", WATT, probe())
        self.assertEqual(register(liste)[:2], [40151, 41259])  # Reihenfolge: Sollwert aus, dann Betriebsart
        self.assertEqual(u("pv_charge_limit", {}, probe()), ([], None, "grenze_fehlt"))

    def test_unbekannter_modus(self):
        self.assertEqual(u("quatsch", WATT, probe()), ([], None, "unbekannter_modus"))

    def test_text(self):
        t = lambda modus, w=WATT, p=None, de=True: WB.beschreiben(  # noqa: E731
            B.befehle(modus, w, p or probe(), None), "SMA", B.EINHEITEN, de)
        self.assertEqual(t("charge_from_grid"), "SMA: würde 40151 = 802, 40149 = −500 W schreiben, alle 30 s neu")
        self.assertEqual(t("charge_from_grid", de=False), "SMA: would write 40151 = 802, 40149 = −500 W, every 30 s")
        self.assertEqual(t("discharge_to_grid"), "SMA: würde 40151 = 802, 40149 = 500 W schreiben, alle 30 s neu")
        self.assertEqual(t("auto"), f"SMA: würde 40151 = 803, 41259 = 1438, 40793 = 0 W, 40795 = {B.FREI_W} W, "
                                    f"40797 = 0 W, 40799 = {B.FREI_W} W, 40801 = 0 W schreiben")  # einmal
        self.assertEqual(t("auto", p=probe(rueckfall=S.RUECKFALL_BLEIBT)),
                         f"SMA: würde 41259 = 1438, 40793 = 0 W, 40795 = {B.FREI_W} W, 40797 = 0 W, "
                         f"40799 = {B.FREI_W} W, 40801 = 0 W schreiben")
        self.assertEqual(t("block_discharging"),
                         f"SMA: würde 40151 = 803, 41259 = 1438, 40793 = 0 W, 40795 = {B.FREI_W} W, "
                         "40797 = 0 W, 40799 = 0 W, 40801 = 0 W schreiben, alle 30 s neu")
        self.assertEqual(t("charge_from_grid", p=probe(rueckfall=S.RUECKFALL_BLEIBT)),
                         f"SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, 40797 = 0 W, 40799 = {B.FREI_W} W, "
                         "40801 = 0 W schreiben, alle 30 s neu")

    def test_text_geht_nicht_mit_grund(self):
        """Jedes „geht nicht“ heißt „würde nichts schreiben (Grund)“ – nie „regelt selbst“ ohne Grund."""
        faelle = {
            "probe_nicht_bestanden": ("charge_from_grid", WATT, probe(zustand=S.NICHT_BESTANDEN)),
            "steuerung_nicht_verfuegbar": ("charge_from_grid", WATT, probe(steuerung=S.NEIN)),
            "leistung_fehlt": ("charge_from_grid", {}, probe()),
            "grenze_fehlt": ("pv_charge_limit", {}, probe()),
            "unbekannter_modus": ("quatsch", WATT, probe()),
        }
        for code, (modus, w, p) in faelle.items():
            v = B.befehle(modus, w, p, None)
            self.assertEqual((v.schreiben, v.hinweis), ([], code))
            self.assertIn(code, WB.HINWEISE)
            for de, anfang in ((True, "SMA: würde nichts schreiben ("), (False, "SMA: would write nothing (")):
                text = WB.beschreiben(v, "SMA", B.EINHEITEN, de)
                self.assertTrue(text.startswith(anfang) and text.endswith(")"), text)
                self.assertIn(WB.HINWEISE[code][0 if de else 1], text)

    def test_kein_schreibcode(self):
        quelle = (_ORDNER / "sma_befehle.py").read_text(encoding="utf-8")
        for verboten in ("open_connection", "Leser", "write(", "pymodbus", "socket"):
            self.assertNotIn(verboten, quelle)


if __name__ == "__main__":
    unittest.main()
