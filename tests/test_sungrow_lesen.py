"""Sungrow lesen (sungrow_lesen, Z-072) gegen den Nachbau dev/nachbau/sungrow_wr/server.py. Ohne Home Assistant, ohne
pytest:

    python3 -m unittest discover -s tests -v

Prüft: Dekodieren (U16/S16 mit Ungültig-Marke, S32 mit niedrigem Wort zuerst, Text), Registerliste (Adresse = Register
− 1 für die Kernwerte, keine Seriennummer, Funktion je Tabelle), die Probe bewertet richtig (V112, alte Firmware ohne
5213, falsche Wortfolge, EMS-Modus, Mindest-Ladestand über dem Ladestand, unbekanntes Gerät), nur Funktion 04/03, nie
eine Schreib-Anfrage, eine Verbindung je Durchgang, Fehler ohne Adresse. ``FBM_KOMPONENTE`` zeigt auf eine andere Kopie.
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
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
G = importlib.import_module("fbm.sungrow_lesen")
_spec = importlib.util.spec_from_file_location("sungrow_nachbau", _WURZEL / "dev" / "nachbau" / "sungrow_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

SCHNELL = {"abstand_s": 0, "zeit_s": 1.0}
ADR = "127.0.0.1"


class SungrowLesen(unittest.TestCase):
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

    def probe(self, einrichten=lambda nb: None, geraet=1, byd_soc=None, namen=None):
        async def tun(port):
            w, f, e = await G.lesen(ADR, port, geraet, namen or G.PROBE, **SCHNELL)
            return w, f, e, G.bewerten(w, f, e, byd_soc)
        return self.lauf(self._mit(einrichten, tun))

    def test_dekodieren(self):
        self.assertEqual(G.dekodieren([573], "u16", 0.1), 57.3)
        self.assertIsNone(G.dekodieren([0xFFFF], "u16", 0.1))
        self.assertEqual(G.dekodieren([0xFF29], "s16", 0.1), -21.5)
        self.assertIsNone(G.dekodieren([0x7FFF], "s16"))
        self.assertEqual(G.dekodieren([0xFCE0, 0xFFFF], "s32"), -800)  # niedriges Wort zuerst
        self.assertEqual(G.dekodieren([1830, 0], "s32"), 1830)
        self.assertEqual(G.dekodieren([0, 1830], "s32"), 1830 << 16)  # falsche Wortfolge gibt Unsinn
        self.assertEqual(G.dekodieren([0x5341, 0x5050, 0], "str"), "SAPP")
        self.assertIsNone(G.dekodieren([0, 0], "str"))
        with self.assertRaises(ValueError):
            G.dekodieren([1], "f32")

    def test_registerliste(self):
        groesse = {"u16": 1, "s16": 1, "s32": 2}
        for name, (adr, fc, typ, n, _f) in G.REGISTER.items():
            self.assertEqual(n, groesse.get(typ, n), name)
            self.assertIn(fc, (3, 4), name)
            for von, bis in G.NIE_LESEN:
                self.assertFalse(adr < bis and von < adr + n, f"{name} liest eine Seriennummer")
        self.assertEqual(tuple(G.NIE_LESEN), tuple(N.SERIEN))
        # Adresse = Registernummer − 1 (Sungrow-Doku zählt ab 1): Kernwerte fest geprüft
        self.assertEqual({k: G.REGISTER[k][:3] for k in ("typ", "soc", "akku_w", "netz_w")},
                         {"typ": (4999, 4, "u16"), "soc": (13022, 4, "u16"), "akku_w": (5213, 4, "s32"),
                          "netz_w": (5600, 4, "s32")})
        self.assertEqual(G.REGISTER["soh"][0], 13023)  # eins daneben wäre die Gesundheit statt des Ladestands
        self.assertEqual({k for k, r in G.REGISTER.items() if r[1] == 3}, {"ems_modus", "max_soc", "min_soc", "reserve_soc"})
        self.assertEqual(G.PROBE[:2], ("typ", "soc"))
        strs = [n for n, r in G.REGISTER.items() if r[2] == "str"]
        self.assertEqual(G.PROBE[-len(strs):], tuple(strs))  # Texte zuletzt
        self.assertTrue(set(G.MESSEN) <= set(G.REGISTER))
        self.assertEqual((G.PORT, G.GERAET), (502, 1))
        self.assertGreaterEqual(G.ABSTAND_S, 1.0)
        self.assertEqual(G.MODELLE[0x0E0F], "SH10RT-V112")

    def test_nur_lesen(self):
        async def tun(port):
            fehler = []
            async with G.Leser(ADR, port, 1, **SCHNELL) as l:
                for fc in (5, 6, 15, 16):
                    try:
                        await l.lesen(13049, 1, fc)
                    except ValueError:
                        fehler.append(fc)
            return fehler
        nb, fehler = self.lauf(self._mit(lambda nb: None, tun))
        self.assertEqual(fehler, [5, 6, 15, 16])
        self.assertEqual((nb.zustand()["anfragen"], nb.zustand()["schreiben"]), ({}, 0))

    def test_probe(self):
        nb, (w, f, e, erg) = self.probe(byd_soc=55)
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], G.BESTANDEN)
        self.assertEqual(erg["modell"], "SH10RT-V112")
        self.assertEqual(erg["firmware"], "SAPPHIRE-H_01011.95.12 · WINET-S_V200.00.01")
        self.assertEqual((w["soc"], w["akku_w"], w["netz_w"], w["ac_w"], w["haus_w"]), (57.3, -800, -350, 1830, 1300))
        self.assertEqual((w["soh"], w["spannung_v"], w["temperatur_c"], w["akku_roh"]), (98.0, 402.1, 21.5, 800))
        self.assertEqual((w["ems_modus"], w["max_soc"], w["min_soc"], w["reserve_soc"]), (0, 100.0, 5.0, 10))
        self.assertEqual((erg["hinweise"], f), ([], []))
        z = nb.zustand()
        self.assertEqual(set(z["anfragen"]), {"3", "4"})
        self.assertEqual((z["schreiben"], z["serien"], z["falsch"]), (0, 0, 0))
        self.assertEqual((z["verbindungen"], z["hoechstens_offen"], z["offen"]), (1, 1, 0))
        self.assertEqual(nb.gelesen, [(G.REGISTER[n][1], G.REGISTER[n][0]) for n in G.PROBE])
        self.assertEqual(G.veroeffentlichen(w), w)

    def test_alte_firmware(self):
        _nb, (w, f, _e, erg) = self.probe(lambda nb: nb.eingang.pop(5213))
        self.assertEqual(erg["zustand"], G.BESTANDEN)
        self.assertEqual(erg["hinweise"], ["akku_w_alte_firmware"])
        self.assertIn("akku_w: Ausnahme 2", f)
        self.assertNotIn("akku_w", G.veroeffentlichen(w))

    def test_falsche_wortfolge(self):
        _nb, (w, _f, _e, erg) = self.probe(lambda nb: setattr(nb, "abcd", True))
        self.assertEqual(erg["zustand"], G.BESTANDEN)  # hängt nur an Gerätekennung und Ladestand
        self.assertEqual(erg["hinweise"], ["byte_reihenfolge"])
        v = G.veroeffentlichen(w)
        self.assertEqual({k for k in G.S32 if k in v}, set())
        self.assertEqual(v["soc"], 57.3)

    def test_einzelne_leistung_unplausibel(self):
        _nb, (w, _f, _e, erg) = self.probe(lambda nb: nb.eingang.update({5600: ("s32", 0x7FFFFFFF)}))
        self.assertEqual(erg["hinweise"], ["leistung_unplausibel"])  # nicht „Wortfolge falsch“
        v = G.veroeffentlichen(w)
        self.assertNotIn("netz_w", v)
        self.assertEqual((v["akku_w"], v["ac_w"]), (-800, 1830))

    def test_ems_und_min_soc(self):
        def e(nb):
            nb.halte[13049] = ("u16", 2)
            nb.halte[13058] = ("u16", 700)
        _nb, (_w, _f, _e, erg) = self.probe(e)
        self.assertEqual(erg["hinweise"], ["ems_nicht_eigenverbrauch", "min_soc_ueber_ladestand"])

    def test_unbekannt_und_soc(self):
        _nb, (_w, _f, _e, erg) = self.probe(lambda nb: nb.eingang.update({4999: ("u16", 0x1234)}), byd_soc=80)
        self.assertEqual(erg["modell"], "0x1234")
        self.assertEqual(erg["hinweise"], ["geraetetyp_unbekannt", "soc_weicht_ab"])

    def test_ohne_ladestand(self):
        _nb, (_w, _f, _e, erg) = self.probe(lambda nb: nb.eingang.update({13022: ("u16", 0xFFFF)}))
        self.assertEqual(erg["zustand"], G.NICHT_BESTANDEN)
        _nb, (_w, _f, _e, erg) = self.probe(lambda nb: nb.eingang.pop(4999))
        self.assertEqual(erg["zustand"], G.NICHT_BESTANDEN)

    def test_falsches_geraet_und_stumm(self):
        nb, (w, _f, e, erg) = self.probe(geraet=3)
        self.assertEqual((w, e, erg["zustand"], erg["hinweise"]), ({}, "zeitueberschreitung", G.KEINE_VERBINDUNG, []))
        self.assertEqual(nb.zustand()["offen"], 0)
        _nb, (_w, _f, e, erg) = self.probe(lambda nb: setattr(nb, "stumm", True))
        self.assertEqual((e, erg["zustand"]), ("zeitueberschreitung", G.KEINE_VERBINDUNG))

    def test_stilles_register(self):
        _nb, (w, f, e, erg) = self.probe(lambda nb: nb.still.add(13019))
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], G.BESTANDEN)
        self.assertIn("spannung_v: keine Antwort", f)
        self.assertEqual(w["temperatur_c"], 21.5)

    def test_keine_verbindung(self):
        async def tun():
            nb = N.Nachbau()
            port = await nb.start()
            await nb.stop()
            return await G.lesen(ADR, port, 1, G.PROBE, **SCHNELL)
        w, f, e = self.lauf(tun())
        self.assertEqual((w, e), ({}, "keine_verbindung"))
        self.assertNotIn(ADR, repr(G.bewerten(w, f, e, None)) + repr(f))

    def test_laufend(self):
        async def tun(port):
            return await G.lesen(ADR, port, 1, G.MESSEN, **SCHNELL)
        nb, (w, f, e) = self.lauf(self._mit(lambda nb: None, tun))
        self.assertEqual((w, f, e), ({"soc": 57.3, "akku_w": -800, "netz_w": -350, "ac_w": 1830}, [], None))
        self.assertEqual(nb.zustand()["anfragen"], {"4": 4})


if __name__ == "__main__":
    unittest.main()
