"""SMA lesen (sma_lesen, Z-069) gegen den Nachbau dev/nachbau/sma_wr/server.py. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Prüft: Werte und NaN richtig, Probe bewertet richtig, nie eine Schreib-Anfrage, eine Verbindung je Durchgang und danach
zu, Fehler ohne Adresse, falsche Gerätenummer/Versatz/stummes Gerät enden sauber. ``FBM_KOMPONENTE`` zeigt auf eine
andere Kopie (Fehlerprobe).
"""

from __future__ import annotations

import asyncio
import copy
import importlib
import importlib.util
import os
from pathlib import Path
import re
import sys
import time
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
S = importlib.import_module("fbm.sma_lesen")
_spec = importlib.util.spec_from_file_location("sma_nachbau", _WURZEL / "dev" / "nachbau" / "sma_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

SCHNELL = {"abstand_s": 0, "zeit_s": 1.0}


class SmaLesen(unittest.TestCase):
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

    def probe(self, einrichten=lambda nb: None, geraet=3, funktion_04=True, byd_soc=None):
        async def tun(port):
            w, f, e, m = await S.durchgang("127.0.0.1", port, geraet, S.PROBE, funktion_04=funktion_04, **SCHNELL)
            return w, f, e, S.bewerten(w, f, e, byd_soc, m)
        return self.lauf(self._mit(einrichten, tun))

    def test_dekodieren(self):
        self.assertEqual(S.dekodieren([0, 57], "u32"), 57)
        self.assertIsNone(S.dekodieren([0xFFFF, 0xFFFF], "u32"))
        self.assertIsNone(S.dekodieren([0x00FF, 0xFFFD], "enum"))
        self.assertIsNone(S.dekodieren([0x8000, 0], "s32"))
        self.assertEqual(S.dekodieren([0xFFFF, 0xFC18], "s32"), -1000)
        self.assertEqual(S.dekodieren([0, 40210], "u32", 0.01), 402.1)
        self.assertEqual(S.dekodieren([0, 215], "s32", 0.1), 21.5)
        self.assertEqual(S.dekodieren([0x0327, 0x0052], "roh"), 0x03270052)
        self.assertEqual(S.dekodieren([0xFFFF, 0xFFFF], "s32"), -1)  # S32-NaN ist nur 0x80000000

    def test_firmware_text(self):
        self.assertEqual(S.firmware_text(0x04082704), "4.08.39.R")  # am Gerät bestätigt (STP5.0-3SE-40)
        self.assertEqual(S.firmware_text(0x03270052), None)  # Art 0x52: unbekannt
        self.assertEqual(S.firmware_text(0x04082703), None)  # Art 3: nicht bestätigt
        self.assertEqual(S.firmware_text(0x0A082704), None)  # 0x0A ist kein BCD
        self.assertEqual(S.firmware_text(0x12010504), "12.01.05.R")
        erg = S.bewerten({"soc": 50, "laden_w": 0, "entladen_w": 0, "firmware": 0x04082704}, [], None, None)
        self.assertEqual((erg["firmware"], erg["werte"]["firmware"]), ("4.08.39.R", "0x04082704"))

    def test_probe_bestanden(self):
        nb, (w, f, e, erg) = self.probe(byd_soc=55.0)
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], S.BESTANDEN)
        self.assertEqual(w["soc"], 57)
        self.assertEqual(w["laden_w"], 800)
        self.assertEqual(w["entladen_w"], 0)
        self.assertEqual(w["ac_w"], 1234)
        self.assertEqual(w["spannung_v"], 402.1)
        self.assertEqual(w["temperatur_c"], 21.5)
        self.assertEqual(erg["modell"], "STP5.0-3SE-40")
        self.assertEqual(erg["werte"]["firmware"], "0x03270052")
        self.assertNotIn("firmware", erg)  # Art 0x52 ist nicht 4 (R): nur der Rohwert
        self.assertEqual(erg["hinweise"], [])
        self.assertEqual(f, [])
        self.assertEqual(nb.schreiben, [])
        self.assertEqual(set(nb.anfragen), {3})
        self.assertEqual(nb.anfragen[3], len(S.PROBE))
        self.assertEqual(nb.verbindungen, 1)
        self.assertEqual(nb.offen, 0, "Verbindung danach zu")

    def test_nan_und_fehlende_register(self):
        def ein(nb):
            nb.werte[31393] = N.NAN_U32
            nb.werte[30849] = N.NAN_S32
            del nb.werte[41193], nb.werte[41195], nb.werte[30059]
        nb, (w, f, e, erg) = self.probe(ein)
        self.assertNotIn("laden_w", w)
        self.assertNotIn("temperatur_c", w)
        self.assertIn("laden_w: NaN", f)
        self.assertIn("temperatur_c: NaN", f)
        self.assertIn("rueckfall_art: Ausnahme 2/2", f)
        self.assertEqual(erg["zustand"], S.NICHT_BESTANDEN, "ohne Ladeleistung nicht bestanden")
        self.assertIn("rueckfall_unbekannt", erg["hinweise"])
        self.assertEqual(nb.schreiben, [])

    def test_hinweise(self):
        def ein(nb):
            nb.werte[31061] = S.NEIN
            nb.werte[41193] = S.RUECKFALL_BLEIBT
            nb.werte[30053] = 9999
        _nb, (_w, _f, _e, erg) = self.probe(ein, byd_soc=80.0)
        self.assertEqual(erg["zustand"], S.BESTANDEN)
        self.assertEqual(sorted(erg["hinweise"]), ["geraetetyp_unbekannt", "rueckfall_bleibt", "soc_weicht_ab",
                                                   "steuerung_nicht_verfuegbar"])
        self.assertNotIn("modell", erg)

    def test_funktion_04(self):
        nb, (w, f, _e, erg) = self.probe(lambda nb: nb.nur_04.update({30845, 31393}))
        self.assertEqual(w["soc"], 57)
        self.assertEqual(f, [])
        self.assertEqual(erg["funktion_04"], ["laden_w", "soc"])
        self.assertEqual(erg["zustand"], S.BESTANDEN)
        self.assertEqual(set(nb.anfragen), {3, 4})
        self.assertEqual(nb.schreiben, [])
        # ohne Versuch über 04 fehlt der Wert
        nb2, (w2, f2, _e2, _erg2) = self.probe(lambda nb: nb.nur_04.add(30845), funktion_04=False)
        self.assertNotIn("soc", w2)
        self.assertIn("soc: Ausnahme 1", f2)
        self.assertEqual(set(nb2.anfragen), {3})

        # laufendes Messen mit den Funktionen aus der Probe: gleich mit 04, kein abgelehntes 03 vorher
        async def tun(port):
            return await S.durchgang("127.0.0.1", port, 3, S.MESSEN, funktionen={"soc": 4, "laden_w": 4}, **SCHNELL)
        nb3, (w3, f3, e3, m3) = self.lauf(self._mit(lambda nb: nb.nur_04.update({30845, 31393}), tun))
        self.assertEqual((w3["soc"], w3["laden_w"], f3, e3), (57, 800, [], None))
        self.assertEqual(m3, {"soc": 4, "laden_w": 4})
        self.assertEqual(nb3.anfragen, {4: 2, 3: 2})

    def test_stilles_register(self):
        # ein Register ohne jede Antwort bricht die Probe nicht ab: neu verbinden, weiterlesen
        nb, (w, f, e, erg) = self.probe(lambda nb: nb.still.update({30059, 41193}), byd_soc=57.0)
        self.assertIsNone(e)
        self.assertEqual(erg["zustand"], S.BESTANDEN)
        self.assertIn("firmware: keine Antwort", f)
        self.assertIn("rueckfall_art: keine Antwort", f)
        for liste in (f, copy.deepcopy(erg["nicht_lesbar"])):  # wer schwieg, steht nicht nur im Text
            self.assertEqual([(x.name, x.stumm) for x in liste], [("rueckfall_art", True), ("firmware", True)])
        self.assertEqual(w["rueckfall_zeit_s"], 600, "nach dem stillen Register weitergelesen")
        self.assertEqual(nb.verbindungen, 3, "nach rueckfall_art und nach firmware neu verbunden")
        self.assertEqual(nb.offen, 0)
        # die ersten drei still: Gerät gilt als stumm
        _nb, (w2, _f2, e2, erg2) = self.probe(lambda nb: nb.still.update({30845, 31393, 31395}))
        self.assertEqual((w2, e2, erg2["zustand"]), ({}, "zeitueberschreitung", S.KEINE_VERBINDUNG))
        # still mitten in der Probe, ohne Ladestand: nicht bestanden, aber der Rest ist gelesen
        _nb, (w3, _f3, e3, erg3) = self.probe(lambda nb: nb.still.add(30845))
        self.assertIsNone(e3)
        self.assertEqual(erg3["zustand"], S.NICHT_BESTANDEN)
        self.assertEqual(w3["laden_w"], 800)

    def test_nachbau_ac_leistung(self):
        """Beim Netzladen bezieht der Nachbau aus dem Netz (30775 negativ), außer ``sonne_w`` deckt es."""
        fenster = {41259: 2289, 40793: 500, 40795: 500, 40797: 0, 40799: 5000}

        def ac(einrichten, zuletzt=0.0):
            def alles(nb):
                nb.fenster, nb.geschrieben_zeit = dict(fenster), [time.monotonic() - zuletzt]
                einrichten(nb)
            _nb, (w, f, _e, _erg) = self.probe(alles)
            return w.get("ac_w"), w["entladen_w"] - w["laden_w"], [x for x in f if x.startswith("ac_w")]
        self.assertEqual(ac(lambda nb: None), (-500, -500, []))
        self.assertEqual(ac(lambda nb: setattr(nb, "sonne_w", 900.0)), (400, -500, []))
        self.assertEqual(ac(lambda nb: None, zuletzt=301), (1234, -800, []))  # ohne Fenster wie ab Werk
        self.assertEqual(ac(lambda nb: nb.werte.update({30775: N.NAN_S32})), (None, -500, ["ac_w: NaN"]))
        self.assertEqual(N.Nachbau().sonne_w, 0.0)

    def test_zusatz(self):
        self.assertEqual([S.REGISTER[n] for n in S.ZUSATZ], [(40073, "u32", 1), (40723, "u32", 1), (30217, "enum", 1)])
        self.assertEqual(S.PROBE[-3:], S.ZUSATZ, "ganz hinten")
        self.assertFalse(set(S.ZUSATZ) & set(S.MESSEN), "nur in der Probe, nie im Takt")
        _nb, (w, f, _e, erg) = self.probe()
        self.assertEqual([w[n] for n in S.ZUSATZ], [10, 15, 51])
        self.assertEqual((erg["zustand"], f, erg["hinweise"]), (S.BESTANDEN, [], []))

    def test_zusatz_aendert_nie_das_ergebnis(self):
        _nb, (_w, _f, _e, ganz) = self.probe()
        rest = {k: v for k, v in ganz["werte"].items() if k not in S.ZUSATZ}
        for name in S.ZUSATZ:
            reg, typ, _faktor = S.REGISTER[name]
            nan = N.NAN_ENUM if typ == "enum" else N.NAN_U32
            for art, einrichten, grund in (
                    ("fehlt", lambda nb, reg=reg: nb.werte.pop(reg), "Ausnahme 2/2"),
                    ("NaN", lambda nb, reg=reg, nan=nan: nb.werte.update({reg: nan}), "NaN"),
                    ("still", lambda nb, reg=reg: nb.still.add(reg), "keine Antwort")):
                nb, (w, f, e, erg) = self.probe(einrichten)
                self.assertEqual((f, e), ([f"{name}: {grund}"], None), art)
                self.assertEqual([(x.name, x.stumm) for x in f], [(name, art == "still")])
                self.assertEqual({**erg, "werte": rest, "nicht_lesbar": []}, {**ganz, "werte": rest}, art)
                self.assertEqual({k: v for k, v in erg["werte"].items() if k not in S.ZUSATZ}, rest, art)
                self.assertEqual(set(w), set(S.PROBE) - {name}, art)
                self.assertEqual(nb.schreiben, [])

    def test_verbindung_bricht_erst_beim_zusatz_ab(self):
        """Manche Geräte beenden bei einem unbekannten Register die Verbindung oder antworten Unsinn, statt abzulehnen."""
        original = S.Leser
        self.addCleanup(setattr, S, "Leser", original)

        def abbrechend(ab, fehler):
            class Leser(original):
                async def lesen(self, register, anzahl=2, funktion=3):
                    if register == ab:
                        raise fehler
                    return await super().lesen(register, anzahl, funktion)
            return Leser
        for fehler, code in ((asyncio.IncompleteReadError(b"", 7), "keine_verbindung"),
                             (ConnectionResetError(), "keine_verbindung"), (S.ModbusFehler("x"), "antwort_passt_nicht")):
            for i, name in enumerate(S.ZUSATZ):
                S.Leser = abbrechend(S.REGISTER[name][0], fehler)
                _nb, (_w, f, e, erg) = self.probe()
                rest = [f"{n}: {code}" for n in S.ZUSATZ[i:]]
                self.assertEqual((erg["zustand"], e, f), (S.BESTANDEN, None, rest), name)
            S.Leser = abbrechend(S.REGISTER["reserve"][0], fehler)  # was schon dasteht, kommt nicht noch einmal dazu
            _nb, (_w, f, _e, _erg) = self.probe(lambda nb: nb.werte.pop(S.REGISTER["untergrenze"][0]))
            self.assertEqual(f, ["untergrenze: Ausnahme 2/2", f"reserve: {code}", f"netzrelais: {code}"])
            S.Leser = abbrechend(30059, fehler)  # vor dem Zusatz bleibt es ein Fehler
            _nb, (_w, f, e, erg) = self.probe()
            self.assertEqual((erg["zustand"], e, f), (S.NICHT_BESTANDEN, code, []))

    def test_versatz(self):
        # Gerät erwartet Register − 1: jedes Register liest das falsche Wort → Ausnahmen oder Unsinn, nie „bestanden“ mit Unsinn
        _nb, (_w, _f, _e, erg) = self.probe(lambda nb: setattr(nb, "versatz", -1))
        self.assertNotEqual(erg["zustand"], S.BESTANDEN)

    def test_falsches_geraet_und_stumm(self):
        nb, (w, _f, e, erg) = self.probe(geraet=1)
        self.assertEqual(e, "zeitueberschreitung")
        self.assertEqual(nb.verbindungen, S.MAX_STUMM)
        self.assertEqual(erg["zustand"], S.KEINE_VERBINDUNG)
        self.assertEqual(w, {})
        _nb, (_w, _f, e, erg) = self.probe(lambda nb: setattr(nb, "stumm", True))
        self.assertEqual(e, "zeitueberschreitung")

    def test_keine_verbindung_ohne_adresse(self):
        async def tun():
            return await S.durchgang("127.0.0.1", 1, 3, S.MESSEN, **SCHNELL)
        w, _f, e, _m = self.lauf(tun())
        self.assertEqual((w, e), ({}, "keine_verbindung"))
        erg = S.bewerten(w, [], e, None)
        self.assertNotIn("127.0.0.1", repr(erg))

    def test_nur_lesen(self):
        async def tun(port):
            async with S.Leser("127.0.0.1", port, 3, **SCHNELL) as leser:
                for fc in (5, 6, 15, 16, 0x17):
                    with self.assertRaises(ValueError):
                        await leser.lesen(40151, funktion=fc)
        nb, _ = self.lauf(self._mit(lambda nb: None, tun))
        self.assertEqual((nb.anfragen, nb.schreiben), ({}, []))
        quelle = (_ORDNER / "sma_lesen.py").read_text(encoding="utf-8")
        self.assertEqual(S.NUR_LESEN, (3, 4))
        self.assertEqual(re.findall(r"struct\.pack\(\">BHH\", (\w+)", quelle), ["funktion"], "nur eine Stelle baut Anfragen")
        klein = quelle.lower()
        for wort in ("write_register", "write_coil", "0x05", "0x06", "0x0f", "0x10"):
            self.assertFalse(wort in klein, f"{wort} in sma_lesen.py")
        self.assertEqual(set(r for r, _t, _f in S.REGISTER.values()) & {40149, 40151, 40236, 41259}, set())
        for name in ("sma_schreiben", "sma_befehle"):  # diese Einstellungen liest nur die Probe, geschrieben werden sie nie
            self.assertFalse({40723, 40073} & set(importlib.import_module(f"fbm.{name}").ERLAUBT), name)


if __name__ == "__main__":
    unittest.main()
