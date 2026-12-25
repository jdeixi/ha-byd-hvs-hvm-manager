"""SMA schreiben (sma_schreiben, Stufe 4) gegen den Nachbau dev/nachbau/sma_wr/server.py. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Prüft: nur 41259 und 40793–40801, nur 1438/2289/2290, erzwungen höchstens 500 W, nur der ganze Satz, Funktion 16 mit U32
(höheres Wort zuerst), nichts wird gesendet, wenn die Prüfung scheitert; die Reihenfolge lässt zwischen zwei Registern nie
mehr als 500 W Zwangsleistung zu; mit bekanntem ``vorher`` steht zwischen zwei Registern auch beim Senken nie kleinste >
größte da; nach einer Ablehnung folgt kein Register mehr; nur der Gerätetest schreibt mit dem Modul.
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import importlib.util
import itertools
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
SS = importlib.import_module("fbm.sma_schreiben")
SG = importlib.import_module("fbm.sma_geraetetest")
SL = importlib.import_module("fbm.sma_lesen")
B = importlib.import_module("fbm.sma_befehle")
_spec = importlib.util.spec_from_file_location("sma_nachbau_s", _WURZEL / "dev" / "nachbau" / "sma_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

ADR = "127.0.0.1"
SCHNELL = {"abstand_s": 0, "zeit_s": 1.0}
ART, LMIN, LMAX, EMIN, EMAX, NETZ = 41259, 40793, 40795, 40797, 40799, 40801
OFFEN = {ART: 1438, LMIN: 0, LMAX: B.FREI_W, EMIN: 0, EMAX: B.FREI_W, NETZ: 0}
NIE = (40149, 40151, 40236, 40210, 40723, 40073, 41193, 41195, 41215, 30845, 40792, 40794, 40802, 0, 1034)


def satz(**kw):
    s = dict(OFFEN)
    s.update({{"art": ART, "lmin": LMIN, "lmax": LMAX, "emin": EMIN, "emax": EMAX, "netz": NETZ}[k]: v for k, v in kw.items()})
    return s


LADEN = satz(art=2289, lmin=500, lmax=500)
ENTLADEN = satz(art=2290, emin=500, emax=500)


def alle_saetze():
    """Erlaubte Sätze: alles, was Gerätetest und Steuern schreiben, dazu Grenzen dazwischen und an den Rändern."""
    grenzen = (0, 100, 157, 500, 3000, B.FREI_W)
    return [*(satz(lmax=a, emax=b) for a, b in itertools.product(grenzen, repeat=2)),
            *(satz(art=2289, lmin=w, lmax=w, emax=b) for w in (1, 100, 500, 1500, 2999, 3000) for b in grenzen),
            *(satz(art=2290, emin=w, emax=w, lmax=a) for w in (1, 100, 300, 500) for a in grenzen)]


def erzwungen(s):
    """Leistung, mit der er in diesem Zustand laden/entladen könnte (die größte der eigenen Richtung), sonst 0."""
    return {2289: s[LMAX], 2290: s[EMAX]}.get(s[ART], 0)


def verstoesse(davor, neu, folge):
    """Was in einem Zwischenschritt nicht dastehen darf: {"kleinste > größte", "offene Grenze"}."""
    x, aus = dict(davor), set()
    for r, w in folge:
        x[r] = w
        if x[LMIN] > x[LMAX] or x[EMIN] > x[EMAX]:
            aus.add("kleinste > größte")
        if erzwungen(x) > max(erzwungen(davor), erzwungen(neu)):
            aus.add("offene Grenze")
    assert x == neu
    return aus


class Pruefen(unittest.TestCase):
    def test_nur_diese_register(self):
        self.assertEqual(set(SS.ERLAUBT), {ART, LMIN, LMAX, EMIN, EMAX, NETZ})
        for reg in NIE:
            with self.assertRaises(ValueError, msg=reg):
                SS.pruefen(reg, 0)

    def test_werte(self):
        for w in (1438, 2289, 2290):
            self.assertEqual(SS.pruefen(ART, w), w)
        for w in (303, 2424, 0, 1, 802, 1438.5):
            with self.assertRaises(ValueError, msg=w):
                SS.pruefen(ART, w)
        self.assertEqual(SS.pruefen(NETZ, 0), 0)
        for w in (1, -1, 500):
            with self.assertRaises(ValueError, msg=w):
                SS.pruefen(NETZ, w)
        for reg in (LMAX, EMAX):
            self.assertEqual(SS.pruefen(reg, B.FREI_W), B.FREI_W)
            for w in (-1, B.FREI_W + 1, float("nan"), float("inf"), 0.5, True):
                with self.assertRaises(ValueError, msg=w):
                    SS.pruefen(reg, w)

    def test_erzwungen_hoechstens_500(self):
        """40793 mit 2289 (bzw. 40797 mit 2290) ist die erzwungene Leistung: nie mehr als 500 W."""
        self.assertEqual(SS.ZWANG_MAX_W, 500)
        for reg in (LMIN, EMIN):
            self.assertEqual(SS.pruefen(reg, 500), 500)
            for w in (501, B.FREI_W):
                with self.assertRaises(ValueError, msg=w):
                    SS.pruefen(reg, w)

    def test_laden_darf_der_aufrufer_hoeher_zulassen(self):
        """Nur Laden, nur bis zum Deckel; Entladen bleibt bei 500 W."""
        self.assertEqual(SS.ZWANG_DECKEL_W, 3000)
        hoch = satz(art=2289, lmin=3000, lmax=3000)
        self.assertEqual(SS.satz_pruefen(hoch, laden_max_w=3000), hoch)
        self.assertEqual(SS.reihenfolge(hoch, laden_max_w=3000)[:3], [(LMAX, 3000), (LMIN, 3000), (ART, 2289)])
        for s, max_w in ((hoch, 500), (hoch, 2999), (satz(art=2289, lmin=501, lmax=501), 500),
                         (satz(art=2290, emin=501, emax=501), 3000), (satz(lmin=1500), 3000)):
            with self.assertRaises(ValueError, msg=(s, max_w)):
                SS.satz_pruefen(s, laden_max_w=max_w)
        for max_w in (3001, 0, -1, 1500.0, float("nan"), True, None, "3000"):
            with self.assertRaises(ValueError, msg=max_w):
                SS.pruefen(LMIN, 0, laden_max_w=max_w)
            with self.assertRaises(ValueError, msg=max_w):
                SS.Schreiber(ADR, 1, 3, laden_max_w=max_w)

    def test_satz(self):
        for s in (OFFEN, LADEN, ENTLADEN, satz(lmax=0), satz(emax=0), satz(lmax=500, emax=500)):
            self.assertEqual(SS.satz_pruefen(s), s)
        schlecht = {
            "Register fehlt": {k: v for k, v in OFFEN.items() if k != NETZ},
            "Register zu viel": {**OFFEN, 40151: 803},
            "laden mit offener Grenze": satz(art=2289),
            "laden, kleinste < größte": satz(art=2289, lmin=100, lmax=500),
            "laden, kleinste > größte": satz(art=2289, lmin=500, lmax=100),
            "laden mit 0": satz(art=2289, lmin=0, lmax=0),
            "laden, Gegenrichtung erzwungen": satz(art=2289, lmin=500, lmax=500, emin=100),
            "entladen mit offener Grenze": satz(art=2290, emin=500),
            "Automatik mit kleinster Leistung": satz(lmin=100),
        }
        for name, s in schlecht.items():
            with self.assertRaises(ValueError, msg=name):
                SS.satz_pruefen(s)
            with self.assertRaises(ValueError, msg=name):
                SS.reihenfolge(s)

    def test_plan_und_rueckweg_sind_erlaubt(self):
        for netz, ent in itertools.product((True, False), repeat=2):
            for s in SG.plan(netz, ent):
                self.assertEqual(SS.satz_pruefen(s.satz), s.satz, s.name)
        self.assertEqual(SG.AUTOMATIK_OFFEN, OFFEN)

    def test_anfrage(self):
        self.assertEqual(SS.anfrage(7, 3, ART, 2289),
                         struct.pack(">HHHB", 7, 0, 11, 3) + struct.pack(">BHHB2H", 16, ART, 2, 4, 0, 2289))
        with self.assertRaises(ValueError):
            SS.anfrage(7, 3, 40151, 802)


class Uebergaenge(unittest.TestCase):
    """Jeder Wechsel zwischen zwei erlaubten Sätzen, Register für Register, wenn bekannt ist, was gerade gilt."""

    def test_jeder_zwischenschritt(self):
        saetze = alle_saetze()
        for a, b in itertools.product(saetze, repeat=2):
            folge = SS.reihenfolge(b, 3000, vorher=a)
            self.assertEqual(sorted(r for r, _w in folge), sorted(SS.ERLAUBT))
            self.assertEqual(verstoesse(a, b, folge), set(), (a, b))

    def test_nur_beim_senken_anders_als_ohne_vorher(self):
        """Sonst bleibt die Reihenfolge, die am echten Gerät lief; genau diese Paare verletzten ohne ``vorher`` die Regel."""
        for a, b in itertools.product(alle_saetze(), repeat=2):
            ohne = SS.reihenfolge(b, 3000)
            senken = a[ART] == b[ART] != 1438 and erzwungen(b) < erzwungen(a)
            self.assertEqual(SS.reihenfolge(b, 3000, vorher=a) != ohne, senken, (a, b))
            self.assertEqual(verstoesse(a, b, ohne), {"kleinste > größte"} if senken else set(), (a, b))

    def test_senken(self):
        hoch, tief = satz(art=2289, lmin=3000, lmax=3000), satz(art=2289, lmin=1500, lmax=1500)
        self.assertEqual(SS.reihenfolge(tief, 3000, vorher=hoch)[:3], [(LMIN, 1500), (LMAX, 1500), (ART, 2289)])
        self.assertEqual(SS.reihenfolge(hoch, 3000, vorher=tief)[:3], [(LMAX, 3000), (LMIN, 3000), (ART, 2289)])
        self.assertEqual(SS.reihenfolge(satz(art=2290, emin=200, emax=200), vorher=ENTLADEN)[:3],
                         [(EMIN, 200), (EMAX, 200), (ART, 2290)])

    def test_vorher_darf_ueber_der_obergrenze_des_neuen_befehls_liegen(self):
        hoch = satz(art=2289, lmin=3000, lmax=3000)
        self.assertEqual(SS.reihenfolge(LADEN, 500, vorher=hoch)[:2], [(LMIN, 500), (LMAX, 500)])
        for neu in (OFFEN, satz(emax=0), ENTLADEN):
            self.assertEqual(SS.reihenfolge(neu, 500, vorher=hoch), SS.reihenfolge(neu, 500))

    def test_unbrauchbares_vorher_gilt_als_unbekannt(self):
        for vorher in (None, {}, {LMIN: 3000}, {**OFFEN, 40151: 803}, satz(art=2289), satz(art=2289, lmin=5000, lmax=5000),
                       satz(lmax=None), satz(lmax=float("nan")), satz(lmax=float("inf"))):
            self.assertEqual(SS.reihenfolge(LADEN, vorher=vorher), SS.reihenfolge(LADEN), vorher)

    def test_vorher_lockert_die_pruefung_nicht(self):
        hoch = satz(art=2289, lmin=3000, lmax=3000)
        for s in (hoch, satz(art=2289), satz(art=2290, emin=501, emax=501)):
            with self.assertRaises(ValueError, msg=s):
                SS.reihenfolge(s, 500, vorher=hoch)


class GegenNachbau(unittest.TestCase):
    def lauf(self, saetze, laden_max_w=500, mit_vorher=False, **schalter):
        """Sätze nacheinander über eine Verbindung → (Nachbau, Ergebnisse, gesendet)"""
        async def innen():
            nb = N.Nachbau()
            nb.schreiben_erlaubt = True
            for k, v in schalter.items():
                setattr(nb, k, v)
            port = await nb.start(ADR, 0)
            erg = []
            try:
                async with SS.Schreiber(ADR, port, 3, **SCHNELL, laden_max_w=laden_max_w) as s:
                    vorher = None
                    for x in saetze:
                        try:
                            await s.satz_schreiben(x, **({"vorher": vorher} if mit_vorher else {}))
                            erg.append("ok")
                            vorher = x
                        except SS.Abgelehnt as a:
                            erg.append((a.register, a.code))
                        except ValueError:
                            erg.append("geprueft")
                    gesendet = s.gesendet
            finally:
                await nb.stop()
            return nb, erg, gesendet
        return asyncio.run(innen())

    def test_ab_werk_schreibt_der_nachbau_nicht(self):
        nb, erg, gesendet = self.lauf([OFFEN], schreiben_erlaubt=False)
        self.assertEqual((erg, gesendet, nb.fenster), ([(ART, 1)], 1, {}))

    def test_satz_kommt_ganz_an(self):
        for s in (OFFEN, LADEN, ENTLADEN):
            nb, erg, gesendet = self.lauf([s])
            self.assertEqual((erg, gesendet, nb.fenster), (["ok"], 6, s))
            self.assertEqual({f for f, _r in nb.schreiben}, {16})

    def test_nichts_gesendet_wenn_die_pruefung_scheitert(self):
        nb, erg, gesendet = self.lauf([satz(art=2289), {**OFFEN, 40723: 10}])
        self.assertEqual((erg, gesendet, nb.schreiben), (["geprueft"] * 2, 0, []))

    def test_nach_einer_ablehnung_folgt_nichts(self):
        for ablehnen, s, erwartet in (({ART: [2290]}, ENTLADEN, [(EMAX, 500), (EMIN, 500)]),
                                      ({EMAX: [500]}, ENTLADEN, []),
                                      ({ART: [1438]}, OFFEN, [])):
            nb, erg, _ = self.lauf([s], ablehnen=ablehnen)
            self.assertEqual(erg, [(next(iter(ablehnen)), 3)])
            self.assertEqual(nb.geschrieben_werte, erwartet)

    def test_nie_mehr_als_500_erzwungen_auch_zwischendurch(self):
        """Jeder Wechsel zwischen zwei Sätzen des Plans, Register für Register."""
        saetze = [s.satz for s in SG.plan(True, True)]
        for a, b in itertools.product(saetze, repeat=2):
            nb, erg, _ = self.lauf([a, b, b])
            self.assertEqual(erg, ["ok"] * 3)
            self.assertLessEqual(nb.zwang_max_w, 500, (a, b))
            self.assertEqual(nb.fenster, b)

    def test_hoehere_ladeleistung_auch_zwischendurch_nie_darueber(self):
        hoch = {w: satz(art=2289, lmin=w, lmax=w) for w in (1500, 3000)}
        for a, b, hoechstens in ((OFFEN, hoch[1500], 1500), (hoch[1500], hoch[3000], 3000), (hoch[3000], OFFEN, 3000),
                                 (ENTLADEN, hoch[1500], 1500), (hoch[3000], ENTLADEN, 3000), (LADEN, hoch[1500], 1500)):
            nb, erg, _ = self.lauf([a, b, b], laden_max_w=hoechstens)
            self.assertEqual(erg, ["ok"] * 3, (a, b))
            self.assertLessEqual(nb.zwang_max_w, hoechstens, (a, b))
            self.assertEqual(nb.fenster, b)
        nb, erg, gesendet = self.lauf([hoch[1500]])
        self.assertEqual((erg, gesendet, nb.schreiben), (["geprueft"], 0, []))

    def test_senken_am_nachbau(self):
        """Die Reihenfolge kommt so am Gerät an; ohne ``vorher`` stünde kurz kleinste > größte da."""
        a, b = satz(art=2289, lmin=3000, lmax=3000), LADEN
        for mit_vorher, erwartet in ((True, set()), (False, {"kleinste > größte"})):
            nb, erg, _ = self.lauf([a, b], laden_max_w=3000, mit_vorher=mit_vorher)
            self.assertEqual((erg, nb.fenster), (["ok"] * 2, b))
            self.assertEqual(verstoesse(a, b, nb.geschrieben_werte[6:]), erwartet)

    def test_gegenprobe_betriebsart_zuerst_waere_volle_leistung(self):
        """Der Nachbau sieht den Fehler: 2290 vor der Grenze hieße kurz volle Leistung (Netzladen → Entladen)."""
        echt = SS.reihenfolge
        SS.reihenfolge = lambda s, *a, **k: sorted(echt(s, *a, **k), key=lambda x: x[0] != ART)
        try:
            nb, _erg, _ = self.lauf([LADEN, ENTLADEN])
        finally:
            SS.reihenfolge = echt
        self.assertEqual(nb.zwang_max_w, 5000)

    def test_nie_kleinste_ueber_groesster(self):
        saetze = [s.satz for s in SG.plan(True, True)]
        for a, b in itertools.product(saetze, repeat=2):
            stand = {}
            for r, w in [*SS.reihenfolge(a), *SS.reihenfolge(b)]:
                stand[r] = w
                for kleinste, groesste in ((LMIN, LMAX), (EMIN, EMAX)):
                    if kleinste in stand and groesste in stand:
                        self.assertLessEqual(stand[kleinste], stand[groesste], (a, b))

    def test_leser_kann_nicht_schreiben(self):
        self.assertFalse(hasattr(SL.Leser, "satz_schreiben") or hasattr(SL.Leser, "_schreiben"))
        self.assertEqual(SL.NUR_LESEN, (3, 4))


class NurDerGeraetetest(unittest.TestCase):
    def test_wer_schreibt(self):
        """Nur der SMA-Gerätetest und ``wr_steuern`` schreiben; der Plan des Tests nimmt nur die Prüfung, ``sma_steuern``
        nur Grenzwerte daraus."""
        nutzer, schreiber = set(), set()
        for p in _ORDNER.glob("*.py"):
            if p.name == "sma_schreiben.py":
                continue
            for k in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(k, ast.ImportFrom):
                    namen = {a.name for a in k.names}
                    modul = (k.module or "").split(".")[-1]
                    if modul == "sma_schreiben" or (k.module is None and "sma_schreiben" in namen):
                        nutzer.add(p.name)
                        if "Schreiber" in namen:
                            schreiber.add(p.name)
                elif isinstance(k, ast.Import) and any(a.name.split(".")[-1] == "sma_schreiben" for a in k.names):
                    nutzer.add(p.name)
                elif isinstance(k, ast.Attribute) and k.attr in ("satz_schreiben", "_schreiben"):
                    schreiber.add(p.name)
        self.assertEqual(nutzer, {"geraetetest_sma.py", "sma_geraetetest.py", "sma_steuern.py", "wr_steuern.py"})
        self.assertEqual(schreiber, {"geraetetest_sma.py", "wr_steuern.py"})


if __name__ == "__main__":
    unittest.main()
