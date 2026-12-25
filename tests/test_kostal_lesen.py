"""Kostal lesen (kostal_lesen, Z-071) gegen den Nachbau dev/nachbau/kostal_wr/server.py. Ohne Home Assistant, ohne
pytest:

    python3 -m unittest discover -s tests -v

Prüft: Dekodieren (U16, S16, U8, Float32 in beiden Wortfolgen, NaN, Text), die Probe bewertet richtig (G1, alte
Firmware, falsche Wortfolge, externe Steuerung nicht über Modbus), nur Funktion 03, nie eine Schreib-Anfrage, nie ein Register mit der
Seriennummer, eine Verbindung je Durchgang und danach zu, Fehler ohne Adresse. ``FBM_KOMPONENTE`` zeigt auf eine
andere Kopie (Fehlerprobe).
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import math
import os
from pathlib import Path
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
K = importlib.import_module("fbm.kostal_lesen")
_spec = importlib.util.spec_from_file_location("kostal_nachbau", _WURZEL / "dev" / "nachbau" / "kostal_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

SCHNELL = {"abstand_s": 0, "zeit_s": 1.0}
ADR = "127.0.0.1"


def f32(x: float, abcd: bool = False) -> list[int]:
    hoch, tief = struct.unpack(">HH", struct.pack(">f", x))
    return [hoch, tief] if abcd else [tief, hoch]


class KostalLesen(unittest.TestCase):
    def lauf(self, coro):
        return asyncio.run(coro)

    async def _mit(self, einrichten, tun):
        nb = N.Nachbau()
        einrichten(nb)
        port = await nb.start()
        try:
            return nb, await tun(port)
        finally:
            await nb.stop()

    def probe(self, einrichten=lambda nb: None, geraet=71, byd_soc=None, namen=None):
        async def tun(port):
            d = K.Dekoder()
            w, f, e = await K.lesen(ADR, port, geraet, namen or K.PROBE, d, **SCHNELL)
            return w, f, e, K.bewerten(w, f, e, byd_soc), d
        return self.lauf(self._mit(einrichten, tun))

    # ---- Dekodieren ----
    def test_dekodieren(self):
        self.assertEqual(K.dekodieren([57], "u16"), 57)
        self.assertEqual(K.dekodieren([0xFCE0], "s16"), -800)
        self.assertEqual(K.dekodieren([800], "s16"), 800)
        self.assertEqual(K.dekodieren([0x0102], "u8"), 2)
        self.assertEqual(K.dekodieren(f32(57.4), "f32"), 57.4)
        self.assertEqual(K.dekodieren(f32(57.4, True), "f32", abcd=True), 57.4)
        self.assertNotEqual(K.dekodieren(f32(57.4, True), "f32"), 57.4)  # falsche Wortfolge gibt Unsinn
        self.assertIsNone(K.dekodieren(f32(float("nan")), "f32"))
        self.assertIsNone(K.dekodieren(f32(float("inf")), "f32"))
        self.assertEqual(K.dekodieren(list(struct.unpack(">4H", b"01.52\0\0\0")), "str"), "01.52")
        self.assertIsNone(K.dekodieren([0, 0, 0], "str"))
        with self.assertRaises(ValueError):
            K.dekodieren([1], "u32")

    def test_registerliste(self):
        groesse = {"u16": 1, "s16": 1, "u8": 1, "f32": 2}
        for name, (reg, typ, n) in K.REGISTER.items():
            self.assertEqual(n, groesse.get(typ, n), name)
            for s in K.NIE_LESEN:
                self.assertFalse(reg <= s < reg + n, f"{name} liest Seriennummer {s}")
        self.assertEqual(set(K.NIE_LESEN), set(N.SERIEN))
        self.assertTrue(set(K.MESSEN) <= set(K.REGISTER))
        self.assertEqual(K.PROBE[:2], ("soc", "akku_w"))  # was für „bestanden“ zählt, zuerst
        f32_namen = [n for n, (_r, t, _c) in K.REGISTER.items() if t == "f32"]
        self.assertLess(K.PROBE.index("reihenfolge"), min(K.PROBE.index(n) for n in f32_namen))
        self.assertGreater(min(K.PROBE.index(n) for n, (_r, t, _c) in K.REGISTER.items() if t == "str"),
                           max(K.PROBE.index(n) for n in f32_namen))  # Texte zuletzt
        self.assertEqual((K.PORT, K.GERAET), (1502, 71))
        self.assertGreaterEqual(K.ABSTAND_S, 1.0)

    def test_nur_lesen(self):
        async def tun(port):
            fehler = []
            async with K.Leser(ADR, port, 71, **SCHNELL) as l:
                for fc in (5, 6, 15, 16, 4 + 2):
                    try:
                        await l.lesen(1034, 2, fc)
                    except ValueError:
                        fehler.append(fc)
            return fehler
        nb, fehler = self.lauf(self._mit(lambda nb: None, tun))
        self.assertEqual(fehler, [5, 6, 15, 16, 6])  # der Leser kennt keine Schreib-Funktion
        self.assertEqual((nb.zustand()["anfragen"], nb.zustand()["schreiben"]), ({}, 0))  # nichts kam an

    def test_float32_erst_mit_gepruefter_wortfolge(self):
        self.assertEqual(set(K.F32), {"soc_genau", "netz_w", "ac_w", "haus_aus_akku_w", "strom_a", "spannung_v",
                                      "temperatur_c", "min_soc", "max_soc", "lade_max_w", "entlade_max_w", "sollwert_w"})
        self.assertTrue(K.wortfolge_geprueft({"soc": 57, "soc_genau": 57.4}))
        self.assertTrue(K.wortfolge_geprueft({"soc": 57, "soc_genau": 59.0}))
        self.assertFalse(K.wortfolge_geprueft({"soc": 57, "soc_genau": -0.0}))
        self.assertFalse(K.wortfolge_geprueft({"soc": 57}))  # 210 nicht lesbar: nicht bestätigt
        self.assertFalse(K.wortfolge_geprueft({"soc_genau": 57.4}))
        self.assertFalse(K.wortfolge_geprueft({"soc": 10**400, "soc_genau": 57.4}))  # passt in keine Kommazahl
        self.assertFalse(K.wortfolge_geprueft({"soc": 57, "soc_genau": math.nan}))
        w = {"soc": 57, "akku_w": -800, "netz_w": 2.1, "ac_w": 1.0}
        self.assertEqual(K.veroeffentlichen(w, False), {"soc": 57, "akku_w": -800})
        self.assertEqual(K.veroeffentlichen(w, True), w)
        self.assertIsNot(K.veroeffentlichen(w, True), w)

    # ---- Probe ----
    def test_probe_cdab(self):
        nb, (w, f, e, erg, d) = self.probe()
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)
        self.assertEqual((w["soc"], w["akku_w"], w["steuerung"], w["soc_genau"]), (57, -800, 2, 57.4))
        self.assertEqual((w["netz_w"], w["ac_w"], w["spannung_v"], w["temperatur_c"]), (-350.0, 1830.5, 402.1, 21.5))
        self.assertEqual((w["min_soc"], w["max_soc"], w["lade_max_w"]), (5.0, 100.0, 5000.0))
        self.assertEqual(erg["modell"], "PLENTICORE plus 5.5")
        self.assertEqual(erg["firmware"], "MC 01.52 · IOC 05.11")
        self.assertEqual(erg["reihenfolge"], "CDAB")
        self.assertEqual(erg["hinweise"], [])
        self.assertEqual(erg["nicht_lesbar"], ["sollwert_w: NaN"])
        self.assertIs(d.abcd, False)
        z = nb.zustand()
        self.assertEqual(z["anfragen"], {"3": len(K.PROBE)})
        self.assertEqual((z["schreiben"], z["serien"]), (0, 0))
        self.assertEqual((z["verbindungen"], z["hoechstens_offen"], z["offen"]), (1, 1, 0))
        self.assertEqual(nb.gelesen, [K.REGISTER[n][0] for n in K.PROBE])

    def test_probe_abcd(self):
        def e(nb):
            nb.abcd = True
            nb.werte[5] = ("u16", 1)
        _nb, (w, _f, _e, erg, d) = self.probe(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)
        self.assertEqual((w["soc_genau"], w["netz_w"], w["ac_w"]), (57.4, -350.0, 1830.5))
        self.assertEqual(erg["reihenfolge"], "ABCD")
        self.assertIs(d.abcd, True)
        self.assertEqual(erg["hinweise"], [])

    def test_falsche_wortfolge(self):
        def e(nb):
            nb.abcd = True  # Gerät liefert ABCD, Register 5 sagt aber 0
        _nb, (w, _f, _e, erg, _d) = self.probe(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)  # hängt nur an 514 und 582
        self.assertIn("byte_reihenfolge", erg["hinweise"])
        self.assertNotEqual(w.get("soc_genau"), 57.4)
        self.assertFalse(K.wortfolge_geprueft(w))
        self.assertNotIn("netz_w", K.veroeffentlichen(w, K.wortfolge_geprueft(w)))

    def test_g1(self):
        """Wie ein echter G1 mit UI 01.30.12092 / MC 01.80 (18.12.2026, nur gelesen): alles lesbar, auch 5, 1080 und
        1034–1044; 1080 = 0 (interne Batteriesteuerung)."""
        nb, (w, f, e, erg, d) = self.probe(lambda nb: setattr(nb, "g1", True))
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)
        self.assertEqual(f, [])
        self.assertEqual(erg["hinweise"], ["steuerung_nicht_modbus"])
        self.assertEqual((erg["reihenfolge"], d.abcd), ("CDAB", False))
        self.assertTrue(K.wortfolge_geprueft(w))
        self.assertEqual((erg["modell"], erg["firmware"]), ("PLENTICORE plus", "MC 01.80 · IOC 01.80"))
        self.assertEqual((w["sollwert_w"], w["min_soc"], w["steuerung"]), (0.0, 40.0, 0))
        self.assertAlmostEqual(w["lade_max_w"], 13.0 * w["spannung_v"], delta=0.1)  # 13 A × Akkuspannung
        self.assertEqual(w["entlade_max_w"], w["lade_max_w"])
        self.assertEqual(nb.serien, 0)
        # vom Test gesetzte Werte bleiben auch im G1-Modus
        _nb, (w, _f, _e, erg, _d) = self.probe(lambda nb: (setattr(nb, "g1", True), nb.werte.update({1080: ("u16", 2)})))
        self.assertEqual((w["steuerung"], erg["hinweise"]), (2, []))

    def test_g1_ohne_g3_register(self):
        nb = N.Nachbau()
        nb.g1 = True
        self.assertIsNone(nb._eintrag(58))
        self.assertIsNone(nb._eintrag(1024))
        self.assertIsNone(nb._eintrag(1280))
        self.assertIsNotNone(nb._eintrag(1080))

    def test_alte_firmware(self):
        """Firmware unter UI 01.30.12092 (Annahme): ohne Register 5 und ohne alles ab 1024."""
        _nb, (w, f, e, erg, d) = self.probe(lambda nb: setattr(nb, "alte_fw", True))
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)
        self.assertIn("reihenfolge: Ausnahme 2", f)
        self.assertIn("steuerung: Ausnahme 2", f)
        self.assertEqual(erg["hinweise"], ["steuerung_unbekannt"])
        self.assertNotIn("reihenfolge", erg)
        self.assertIsNone(d.abcd)
        self.assertEqual(w["soc_genau"], 57.4)  # ab Werk CDAB

    def test_steuerung(self):
        _nb, (_w, _f, _e, erg, _d) = self.probe(lambda nb: nb.werte.update({1080: ("u16", 0)}))
        self.assertEqual(erg["hinweise"], ["steuerung_nicht_modbus"])
        _nb, (w, _f, _e, erg, _d) = self.probe(lambda nb: nb.werte.update({1080: ("u16", 0x0302)}))
        self.assertEqual((w["steuerung"], erg["hinweise"]), (2, []))  # nur das niedrige Byte zählt

    def test_soc_weicht_ab(self):
        _nb, (_w, _f, _e, erg, _d) = self.probe(byd_soc=80.0)
        self.assertEqual(erg["hinweise"], ["soc_weicht_ab"])
        self.assertEqual(erg["byd_soc"], 80.0)
        _nb, (_w, _f, _e, erg, _d) = self.probe(byd_soc=60.0)
        self.assertEqual(erg["hinweise"], [])

    def test_ohne_ladestand(self):
        _nb, (_w, f, _e, erg, _d) = self.probe(lambda nb: nb.werte.pop(514))
        self.assertEqual(erg["zustand"], K.NICHT_BESTANDEN)
        self.assertIn("soc: Ausnahme 2", f)
        _nb, (_w, _f, _e, erg, _d) = self.probe(lambda nb: nb.werte.update({514: ("u16", 250)}))
        self.assertEqual(erg["zustand"], K.NICHT_BESTANDEN)

    def test_stilles_register(self):
        _nb, (w, f, e, erg, _d) = self.probe(lambda nb: nb.still.add(216))
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], K.BESTANDEN)
        self.assertIn("spannung_v: keine Antwort", f)
        self.assertEqual(w["temperatur_c"], 21.5)  # nach neuer Verbindung weitergelesen

    def test_falsches_geraet(self):
        nb, (w, f, e, erg, _d) = self.probe(geraet=3)
        self.assertEqual((e, erg["zustand"], erg["hinweise"]), ("zeitueberschreitung", K.KEINE_VERBINDUNG, []))
        self.assertEqual(w, {})
        self.assertEqual(nb.zustand()["offen"], 0)

    def test_stumm(self):
        _nb, (_w, _f, e, erg, _d) = self.probe(lambda nb: setattr(nb, "stumm", True))
        self.assertEqual((e, erg["zustand"]), ("zeitueberschreitung", K.KEINE_VERBINDUNG))

    def test_keine_verbindung(self):
        async def tun():
            nb = N.Nachbau()
            port = await nb.start()
            await nb.stop()
            return await K.lesen(ADR, port, 71, K.PROBE, K.Dekoder(), **SCHNELL)
        w, f, e = self.lauf(tun())
        self.assertEqual((w, e), ({}, "keine_verbindung"))
        self.assertEqual(K.bewerten(w, f, e, None)["zustand"], K.KEINE_VERBINDUNG)

    def test_laufend_mit_wortfolge_aus_probe(self):
        async def tun(port):
            d = K.Dekoder()
            await K.lesen(ADR, port, 71, K.PROBE, d, **SCHNELL)
            return await K.lesen(ADR, port, 71, K.MESSEN, d, **SCHNELL), d
        def e(nb):
            nb.abcd = True
            nb.werte[5] = ("u16", 1)
        nb, ((w, f, fehler), d) = self.lauf(self._mit(e, tun))
        self.assertIsNone(fehler)
        self.assertEqual(w, {"soc": 57, "akku_w": -800, "netz_w": -350.0, "ac_w": 1830.5})
        self.assertEqual(f, [])
        self.assertEqual(nb.zustand()["verbindungen"], 2)
        self.assertEqual((nb.zustand()["schreiben"], nb.zustand()["serien"]), (0, 0))

    def test_ohne_adresse(self):
        for einrichten, g in ((lambda nb: None, 71), (lambda nb: setattr(nb, "stumm", True), 71), (lambda nb: None, 9)):
            _nb, (w, f, e, erg, _d) = self.probe(einrichten, geraet=g)
            self.assertNotIn(ADR, repr(erg) + repr(f) + repr(e))


if __name__ == "__main__":
    unittest.main()
