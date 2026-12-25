"""Kostal schreiben (kostal_schreiben, Stufe 4 / Z-079) gegen den Nachbau dev/nachbau/kostal_wr/server.py. Ohne Home
Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Prüft: nur 1034/1038/1040, Funktion 16 mit 2 Registern, 1034 höchstens 500 W, keine NaN, beide Wortfolgen, Ausnahme des
Geräts, nichts wird gesendet, wenn die Prüfung scheitert – und dass nur der Gerätetest das Modul nutzt (die Akku-Steuerung
schreibt weiter nie).
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import importlib.util
import math
import os
from pathlib import Path
import re
import struct
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
KS = importlib.import_module("fbm.kostal_schreiben")
SL = importlib.import_module("fbm.sma_lesen")
_spec = importlib.util.spec_from_file_location("kostal_nachbau_s", _WURZEL / "dev" / "nachbau" / "kostal_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

ADR = "127.0.0.1"
SCHNELL = {"abstand_s": 0, "zeit_s": 1.0}


class Pruefen(unittest.TestCase):
    def test_nur_drei_register(self):
        self.assertEqual(KS.ERLAUBT, (1034, 1038, 1040))
        for reg in (1042, 1044, 1080, 5, 0, 1036, 1280, 14):
            with self.assertRaises(ValueError, msg=reg):
                KS.pruefen(reg, 0.0)

    def test_sollwert_hoechstens_500(self):
        self.assertEqual(KS.pruefen(1034, -500), -500.0)
        self.assertEqual(KS.pruefen(1034, 500), 500.0)
        for w in (500.1, -500.1, 5000, float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError, msg=w):
                KS.pruefen(1034, w)
        self.assertEqual(math.copysign(1.0, KS.pruefen(1034, -0.0)), 1.0)  # nie −0

    def test_laden_darf_der_aufrufer_hoeher_zulassen(self):
        """Nur Laden, nur bis zum Deckel; Entladen bleibt bei 500 W, die Grenzen (1038/1040) ändern sich nicht."""
        self.assertEqual((KS.SOLLWERT_MAX_W, KS.SOLLWERT_DECKEL_W), (500.0, 3000.0))
        self.assertEqual(KS.pruefen(1034, -1500, laden_max_w=1500), -1500.0)
        self.assertEqual(KS.pruefen(1034, -3000, laden_max_w=3000), -3000.0)
        self.assertEqual(KS.pruefen(1034, 500, laden_max_w=3000), 500.0)
        for w, hoch in ((-1500.1, 1500), (-3000.1, 3000), (500.1, 3000), (3000, 3000), (-300, 200)):
            with self.assertRaises(ValueError, msg=(w, hoch)):
                KS.pruefen(1034, w, laden_max_w=hoch)
        for hoch in (3000.1, 0, -500, float("nan"), float("inf"), True, None, "3000"):
            with self.assertRaises(ValueError, msg=hoch):
                KS.pruefen(1034, 0, laden_max_w=hoch)
            with self.assertRaises(ValueError, msg=hoch):
                KS.Schreiber(ADR, 1, 71, laden_max_w=hoch)

    def test_grenzen(self):
        self.assertEqual(KS.pruefen(1038, 0), 0.0)
        self.assertEqual(KS.pruefen(1040, 6848.57), 6848.57)
        for w in (-1, 20000.1, float("nan")):
            with self.assertRaises(ValueError, msg=w):
                KS.pruefen(1038, w)

    def test_anfrage(self):
        b = KS.anfrage(7, 71, 1034, -500.0, abcd=False)
        hoch, tief = struct.unpack(">HH", struct.pack(">f", -500.0))
        self.assertEqual(b, struct.pack(">HHHB", 7, 0, 11, 71) + struct.pack(">BHHB2H", 16, 1034, 2, 4, tief, hoch))
        b = KS.anfrage(7, 71, 1034, -500.0, abcd=True)
        self.assertEqual(b[-4:], struct.pack(">2H", hoch, tief))
        with self.assertRaises(ValueError):
            KS.anfrage(7, 71, 1042, 40.0, abcd=False)

    def test_leser_bleibt_nur_lesen(self):
        self.assertEqual(SL.NUR_LESEN, (3, 4))

        async def lauf():
            nb = N.Nachbau()
            port = await nb.start(ADR, 0)
            try:
                async with SL.Leser(ADR, port, 71, **SCHNELL) as l:
                    with self.assertRaises(ValueError):
                        await l.lesen(1034, 2, funktion=16)
            finally:
                await nb.stop()
            return nb
        self.assertEqual(asyncio.run(lauf()).anfragen.get(16, 0), 0)


class GegenNachbau(unittest.TestCase):
    def lauf(self, abcd_nb: bool, abcd: bool, erlaubt: bool, schritte, **mehr):
        async def innen():
            nb = N.Nachbau()
            nb.abcd, nb.schreiben_erlaubt = abcd_nb, erlaubt
            port = await nb.start(ADR, 0)
            erg = []
            try:
                async with KS.Schreiber(ADR, port, 71, **SCHNELL, **mehr) as s:
                    for reg, wert in schritte:
                        try:
                            await s.schreiben(reg, wert, abcd)
                            erg.append(("ok", KS.gelesen(await s.lesen(reg, 2), abcd)))
                        except SL.Ausnahme as a:
                            erg.append(("ausnahme", a.code))
                        except ValueError:
                            erg.append(("abgelehnt", None))
            finally:
                await nb.stop()
            return nb, erg
        return asyncio.run(innen())

    def test_schreiben_aus_ab_werk(self):
        nb, erg = self.lauf(False, False, False, [(1034, -500.0)])
        self.assertEqual(erg, [("ausnahme", 1)])
        self.assertEqual(nb.befehl, {})

    def test_cdab(self):
        nb, erg = self.lauf(False, False, True, [(1034, -500.0), (1038, 0.0), (1040, 500.0)])
        self.assertEqual(erg, [("ok", -500.0), ("ok", 0.0), ("ok", 500.0)])
        self.assertEqual(nb.befehl, {1034: -500.0, 1038: 0.0, 1040: 500.0})

    def test_abcd(self):
        nb, erg = self.lauf(True, True, True, [(1034, 500.0)])
        self.assertEqual(erg, [("ok", 500.0)])
        self.assertEqual(nb.befehl[1034], 500.0)

    def test_falsche_wortfolge_waere_fast_null(self):
        """Darum schreibt der Gerätetest erst nach bestätigter Wortfolge (210 passt zu 514)."""
        nb, _ = self.lauf(True, False, True, [(1034, -500.0)])
        self.assertLess(abs(nb.befehl[1034]), 1e-30)

    def test_nichts_gesendet_wenn_abgelehnt(self):
        nb, erg = self.lauf(False, False, True, [(1042, 40.0), (1034, 600.0)])
        self.assertEqual(erg, [("abgelehnt", None), ("abgelehnt", None)])
        self.assertEqual(nb.anfragen.get(16, 0), 0)

    def test_hoehere_ladeleistung(self):
        nb, erg = self.lauf(False, False, True, [(1034, -3000.0), (1034, 600.0)], laden_max_w=3000)
        self.assertEqual(erg, [("ok", -3000.0), ("abgelehnt", None)])
        self.assertEqual((nb.befehl[1034], nb.anfragen[16]), (-3000.0, 1))
        nb, erg = self.lauf(False, False, True, [(1034, -3000.0)], laden_max_w=1500)
        self.assertEqual((erg, nb.anfragen.get(16, 0)), ([("abgelehnt", None)], 0))


class NurDerGeraetetest(unittest.TestCase):
    def test_wer_schreibt(self):
        """Nur der Gerätetest und ``wr_steuern`` schreiben; der Plan des Tests und ``kostal_steuern`` nehmen nur
        Register-Nummern und Grenzwerte."""
        nutzer, schreiber = set(), set()
        for p in _ORDNER.glob("*.py"):
            if p.name == "kostal_schreiben.py":
                continue
            baum = ast.parse(p.read_text(encoding="utf-8"))
            for k in ast.walk(baum):  # echte Imports (auch mehrzeilig in Klammern und innerhalb von Funktionen)
                if isinstance(k, ast.ImportFrom):
                    namen = {a.name for a in k.names}
                    if (k.module or "").split(".")[-1] == "kostal_schreiben" or (
                            k.module is None and "kostal_schreiben" in namen):
                        nutzer.add(p.name)
                    if (k.module or "").split(".")[-1] == "kostal_schreiben" and "Schreiber" in namen:
                        schreiber.add(p.name)
                elif isinstance(k, ast.Import) and any(a.name.split(".")[-1] == "kostal_schreiben" for a in k.names):
                    nutzer.add(p.name)
                elif isinstance(k, ast.Attribute) and k.attr == "Schreiber":  # kostal_schreiben.Schreiber(…)
                    schreiber.add(p.name)
        self.assertEqual(nutzer, {"geraetetest.py", "kostal_geraetetest.py", "kostal_steuern.py", "wr_steuern.py"})
        self.assertEqual(schreiber, {"geraetetest.py", "wr_steuern.py"})

    def test_sonst_keine_schreibfunktion(self):
        """Kein anderes Modul baut eine Modbus-Schreib-Anfrage (Funktion 5, 6, 15 oder 16). ``sma_schreiben`` ist die eine
        Schreibstelle für SMA (Stufe 4), geprüft in ``test_sma_schreiben``."""
        for p in _ORDNER.glob("*.py"):
            if p.name in ("kostal_schreiben.py", "sma_schreiben.py"):
                continue
            t = p.read_text(encoding="utf-8")
            self.assertNotRegex(t, r"struct\.pack\(\s*\">B?HHB", p.name)
            self.assertNotRegex(t, r"write_(single_)?register", p.name)


if __name__ == "__main__":
    unittest.main()
