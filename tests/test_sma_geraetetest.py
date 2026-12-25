"""SMA Stufe 4: geführter Gerätetest (sma_geraetetest) – Plan, Vorbedingungen, Urteil, Rückfall, Texte. Ohne Home
Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import ast
import importlib
import json
import os
from pathlib import Path
import re
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
SG = importlib.import_module("fbm.sma_geraetetest")
B = importlib.import_module("fbm.sma_befehle")

ART, LMIN, LMAX, EMIN, EMAX, NETZ = 41259, 40793, 40795, 40797, 40799, 40801
PROBE = {"zustand": "bestanden", "werte": {"steuerung_verfuegbar": 1129, "rueckfall_art": 2506}}
FRISCH = {"soc": 57, "laden_w": 0, "entladen_w": 1000, "ac_w": 900, "steuerung_verfuegbar": 1129}
REST = ("nicht_pruefbar", "folgt_nicht", "folgt")


def vb(**kw):
    a = {"sma": True, "erlaubt": True, "laeuft": False, "probe": PROBE, "probe_alter_s": 60.0, "frisch": dict(FRISCH),
         "fehler": None, "aktiv": []}
    a.update(kw)
    return SG.vorbedingungen(**a)


def werte(s):
    return tuple(s.satz[r] for r in (ART, LMIN, LMAX, EMIN, EMAX, NETZ))


class Plan(unittest.TestCase):
    def test_schritte(self):
        f = B.FREI_W
        p = SG.plan(True, True)
        self.assertEqual([s.name for s in p], list(SG.SCHRITTE))
        self.assertEqual([werte(s) for s in p], [
            (1438, 0, f, 0, f, 0), (1438, 0, f, 0, 0, 0), (1438, 0, 0, 0, f, 0), (1438, 0, 500, 0, 500, 0),
            (2289, 500, 500, 0, f, 0), (2290, 0, f, 500, 500, 0), (1438, 0, f, 0, f, 0), (1438, 0, f, 0, 0, 0)])
        self.assertEqual([s.einmal for s in p], [False] * 6 + [True] * 2)
        self.assertTrue(all(s.ergebnis is None for s in p))

    def test_wie_stufe_3(self):
        """Der Gerätetest belegt genau die Sätze, die „Nur beobachten“ ins Logbuch schreibt (sma_befehle, 41193 = 2506)."""
        def stufe3(modus, **watt):
            v = B.befehle(modus, watt, PROBE, None)
            return {r: w for r, _t, w in v.schreiben}
        p = {s.name: s.satz for s in SG.plan(True, True)}
        self.assertEqual(p["entladen_sperren"], stufe3("block_discharging"))
        self.assertEqual(p["laden_sperren"], stufe3("block_charging"))
        self.assertEqual(p["grenzen"], stufe3("charge_and_discharge_limit", pv_grenze=500, entladegrenze=500))
        self.assertEqual(p["netzladen"], stufe3("charge_from_grid", netz_laden=500))
        self.assertEqual(p["entladen"], stufe3("discharge_to_grid", netz_entladen=500))
        self.assertEqual(p["zurueck"], stufe3("auto"))

    def test_nur_wenn_erlaubt(self):
        p = SG.plan(False, False)
        self.assertEqual([(s.ergebnis, s.grund) for s in p[4:6]],
                         [("uebersprungen", "netzladen_nicht_erlaubt"), ("uebersprungen", "entladen_nicht_erlaubt")])
        self.assertTrue(all(s.ergebnis is None for i, s in enumerate(p) if i not in (4, 5)))
        self.assertIsNone(SG.plan(True, False)[4].ergebnis)
        self.assertIsNone(SG.plan(False, True)[5].ergebnis)

    def test_rueckfallzeit_laenger_als_der_takt(self):
        self.assertGreaterEqual(SG.RUECKFALL_MIN_S, 3 * SG.NACHSCHREIBEN_S)

    def test_satz_text(self):
        self.assertEqual(SG.satz_text(SG.plan(True, True)[4].satz),
                         f"41259 = 2289, 40793 = 500 W, 40795 = 500 W, 40797 = 0 W, 40799 = {B.FREI_W} W, 40801 = 0 W")


class Vorbedingungen(unittest.TestCase):
    def test_alles_da(self):
        self.assertEqual(vb(), [])
        self.assertEqual(vb(frisch={**FRISCH, "ac_w": None}), [])  # AC-Leistung nur fürs Protokoll

    def test_zuerst(self):
        self.assertEqual(vb(sma=False), ["nicht_sma"])
        self.assertEqual(vb(erlaubt=False), ["nicht_erlaubt"])
        self.assertEqual(vb(laeuft=True), ["laeuft_schon"])

    def test_probe(self):
        for kw in ({"probe": None}, {"probe": {"zustand": "nicht_bestanden"}}, {"probe_alter_s": 601}, {"probe_alter_s": None}):
            self.assertEqual(vb(**kw), ["probe_alt"], kw)
        self.assertEqual(vb(probe_alter_s=599), [])

    def test_steuerung(self):
        self.assertEqual(vb(frisch={**FRISCH, "steuerung_verfuegbar": 1130}), ["steuerung"])
        self.assertEqual(vb(frisch={**FRISCH, "steuerung_verfuegbar": None}), ["nicht_lesbar"])

    def test_nicht_lesbar(self):
        for k in ("soc", "laden_w", "entladen_w"):
            self.assertIn("nicht_lesbar", vb(frisch={**FRISCH, k: None}), k)

    def test_ladestand(self):
        for soc, ok in ((29, False), (30, True), (80, True), (81, False)):
            self.assertEqual(vb(frisch={**FRISCH, "soc": soc}) == [], ok, soc)

    def test_aktiv_und_verbindung(self):
        self.assertEqual(vb(aktiv=["x"]), ["aktiv"])
        self.assertEqual(vb(frisch=None), ["keine_verbindung"])
        self.assertEqual(vb(fehler="zeitueberschreitung"), ["keine_verbindung"])


class Werte(unittest.TestCase):
    def test_akku_w(self):
        self.assertEqual(SG.akku_w({"laden_w": 800, "entladen_w": 0}), -800)
        self.assertEqual(SG.akku_w({"laden_w": 0, "entladen_w": 650}), 650)
        self.assertIsNone(SG.akku_w({"laden_w": None, "entladen_w": 650}))
        self.assertIsNone(SG.akku_w({}))

    def test_spitze(self):
        self.assertEqual(SG.spitze([(2, -100), (12, 4900), (22, 500), (42, 9000)]), 4900)
        self.assertEqual(SG.spitze([(2, -5000), (12, 4900)]), -5000)
        self.assertIsNone(SG.spitze([(2, None)]))


class Urteil(unittest.TestCase):
    def lauf(self, vorher, **mediane):
        """Ein Lauf aus Medianen je Schritt, wie im Ablauf → {Schritt: (Ergebnis, Grund)}; endet bei „offen_…“."""
        mitten, erg = {}, {}
        for name in SG.SCHRITTE[:7]:
            if name not in mediane:
                continue
            e, g, m = SG.urteil(name, vorher, [mediane[name]] * 3, mitten)
            mitten[name], erg[name] = m, (e, g)
            if g in ("offen_null", "offen_klein"):
                break
            for n, grund in SG.nachpruefen({k: v[0] for k, v in erg.items()}, mitten):
                erg[n] = ("nicht_pruefbar", grund)
        return erg

    def test_abends_mit_last(self):  # Hauslast 1 kW, der SMA folgt
        self.assertEqual(self.lauf(1000, automatik=1010, entladen_sperren=0, laden_sperren=990, grenzen=498, netzladen=-505,
                                   entladen=495, zurueck=1005),
                         {"automatik": ("folgt", None), "entladen_sperren": ("folgt", None),
                          "laden_sperren": ("nicht_pruefbar", "lud_nicht"), "grenzen": ("folgt", None),
                          "netzladen": ("folgt", None), "entladen": ("folgt", None), "zurueck": ("folgt", None)})

    def test_mittags_mit_sonne(self):  # Akku lädt mit 2 kW
        e = self.lauf(-2000, automatik=-2000, entladen_sperren=-1990, laden_sperren=0, grenzen=-500, netzladen=-500,
                      entladen=500, zurueck=-2010)
        self.assertEqual(e.pop("entladen_sperren"), ("nicht_pruefbar", "entlud_nicht"))
        self.assertEqual(set(e.values()), {("folgt", None)})

    def test_ignoriert(self):
        """Der SMA nimmt alles an und tut nichts: nie „folgt“ bei einem Befehl, dafür der Hinweis."""
        for v in (1000.0, 2500.0, -1500.0, -3000.0):
            e = self.lauf(v, **dict.fromkeys(SG.SCHRITTE[1:7], v))
            self.assertNotIn("folgt", [x[0] for n, x in e.items() if n != "zurueck"], v)
            self.assertTrue(SG.keiner_folgt({n: x[0] for n, x in e.items()}), v)

    def test_offen_wirkt_nicht(self):
        self.assertEqual(self.lauf(1000, automatik=0), {"automatik": ("folgt_nicht", "offen_null")})
        self.assertEqual(self.lauf(300, automatik=0), {"automatik": ("folgt_nicht", "offen_null")})
        self.assertEqual(self.lauf(-1500, automatik=-20), {"automatik": ("folgt_nicht", "offen_null")})
        self.assertEqual(self.lauf(1000, automatik=500), {"automatik": ("folgt_nicht", "offen_klein")})
        self.assertEqual(self.lauf(1000, automatik=600)["automatik"], ("nicht_pruefbar", "gefallen"))
        self.assertEqual(self.lauf(300, automatik=290)["automatik"], ("nicht_pruefbar", "last_klein"))
        self.assertEqual(self.lauf(0, automatik=0)["automatik"], ("nicht_pruefbar", "last_klein"))
        self.assertEqual(self.lauf(0, automatik=1200)["automatik"], ("folgt", None))  # Last kam dazu

    def test_offen_klein_nur_wenn_er_dort_festliegt(self):
        """Sonst sperrte ein Backofen, der gerade abschaltet, ein gesundes Gerät bis zum nächsten Teil 1."""
        klein, gefallen = ("folgt_nicht", "offen_klein"), ("nicht_pruefbar", "gefallen")
        for alle, erwartet in (
                ([1000, 1000, 1000, *[440] * 9], klein),  # die ersten drei gehören noch zu vorher
                ([1000, 1000, 1000, 1000, *[440] * 8], gefallen),
                ([440] * 12, klein), ([430, 490] * 6, klein), ([430, 491] * 6, gefallen),
                ([440, 440, 440, 650, *[440] * 8], gefallen), ([429] * 12, gefallen), ([531] * 12, gefallen),
                ([1000, 440, 440], klein), ([1000, 440, 540], gefallen),  # 30 s je Schritt
                ([440, 440], klein), ([440], gefallen)):
            for vz in (1, -1):
                w = [float(vz * x) for x in alle]
                e = SG.urteil("automatik", vz * 1000.0, w[len(w) // 2:], {}, w)
                self.assertEqual(e, (*erwartet, SG.mitte(w[len(w) // 2:])), alle)

    def test_last_weg(self):  # Last fällt während „Entladen sperren“ weg
        e = self.lauf(1000, automatik=1000, entladen_sperren=0, laden_sperren=10, grenzen=5)
        self.assertEqual(e["entladen_sperren"], ("nicht_pruefbar", "entlud_danach_nicht"))
        self.assertEqual(e["grenzen"], ("nicht_pruefbar", "unter_grenze"))

    def test_sonne_weg(self):  # PV-Überschuss fällt während „Laden sperren“ weg
        e = self.lauf(-2000, automatik=-2000, entladen_sperren=-2000, laden_sperren=0, grenzen=-10)
        self.assertEqual(e["laden_sperren"], ("nicht_pruefbar", "lud_danach_nicht"))
        self.assertEqual(e["grenzen"], ("nicht_pruefbar", "gefallen"))

    def test_grenze_ungenau_erst_mit_schritt_7(self):
        """460 W statt 500 kann die Grenze sein (Verluste) oder weniger Last: Erst Schritt 7 ohne Grenze entscheidet."""
        basis = dict(automatik=1000, entladen_sperren=0, laden_sperren=1000, grenzen=460)
        self.assertEqual(self.lauf(1000, **basis)["grenzen"], ("folgt", None))
        self.assertEqual(self.lauf(1000, **basis, zurueck=1000)["grenzen"], ("folgt", None))
        self.assertEqual(self.lauf(1000, **basis, zurueck=460)["grenzen"], ("nicht_pruefbar", "danach_kleiner"))
        basis["grenzen"] = 505  # genau getroffen: gilt auch ohne Schritt 7
        self.assertEqual(self.lauf(1000, **basis, zurueck=300)["grenzen"], ("folgt", None))
        basis["grenzen"] = 1000
        self.assertEqual(self.lauf(1000, **basis)["grenzen"], ("folgt_nicht", None))

    def test_wie_vorher(self):  # Hauslast 600 W: „Entladen 500 W“ sähe befolgt aus
        e = self.lauf(600, automatik=600, entladen_sperren=0, laden_sperren=600, grenzen=498, netzladen=-500, entladen=505,
                      zurueck=600)
        self.assertEqual(e["entladen"], ("nicht_pruefbar", "wie_vorher"))
        self.assertEqual(e["netzladen"], ("folgt", None))
        self.assertEqual(e["zurueck"], ("nicht_pruefbar", "gleich"))

    def test_zurueck(self):
        basis = dict(automatik=1500, entladen_sperren=0, laden_sperren=1500, grenzen=500)
        self.assertEqual(self.lauf(1500, **basis, entladen=500, zurueck=520)["zurueck"], ("folgt_nicht", "haelt_noch"))
        self.assertEqual(self.lauf(1500, **basis, netzladen=-500, zurueck=-480)["zurueck"], ("folgt_nicht", "haelt_noch"))
        self.assertEqual(self.lauf(1500, **basis, entladen=500, zurueck=2500)["zurueck"], ("nicht_pruefbar", "losgelassen"))
        self.assertEqual(self.lauf(1500, **basis, zurueck=1500)["zurueck"], ("folgt", None))  # 5 und 6 übersprungen
        self.assertEqual(self.lauf(1500, **basis, zurueck=500)["zurueck"], ("folgt_nicht", "haelt_noch"))
        self.assertEqual(self.lauf(1500, **basis, zurueck=100)["zurueck"], ("nicht_pruefbar", "gefallen"))
        self.assertEqual(self.lauf(100, automatik=100, entladen_sperren=0, laden_sperren=100, grenzen=100,
                                   zurueck=100)["zurueck"], ("nicht_pruefbar", "unter_grenze"))

    def test_ohne_messung(self):
        for name in SG.SCHRITTE[:7]:
            self.assertEqual(SG.urteil(name, 1000, [], {}), ("nicht_pruefbar", "keine_messung", None), name)

    def test_keiner_folgt(self):
        self.assertFalse(SG.keiner_folgt({"grenzen": "folgt", "netzladen": "folgt_nicht"}))
        self.assertFalse(SG.keiner_folgt({"grenzen": "nicht_pruefbar", "netzladen": "uebersprungen"}))
        self.assertTrue(SG.keiner_folgt({"automatik": "folgt", "netzladen": "folgt_nicht"}))

    def test_zu_hoch(self):
        m = {"laden_sperren": 1000.0, "entladen_sperren": 0.0}
        self.assertTrue(SG.zu_hoch("entladen", 4900, 1000, m))
        self.assertFalse(SG.zu_hoch("entladen", 1400, 1000, m))  # folgt nicht, entlädt nur weiter mit der Hauslast
        self.assertFalse(SG.zu_hoch("entladen", 500, 1000, m))
        self.assertFalse(SG.zu_hoch("entladen", -4900, 1000, m))
        self.assertTrue(SG.zu_hoch("netzladen", -1100, 1000, m))
        self.assertFalse(SG.zu_hoch("netzladen", None, 1000, m))
        self.assertFalse(SG.zu_hoch("grenzen", 4900, 1000, m))


class Rueckfall(unittest.TestCase):
    @staticmethod
    def reihe(ab, bis=360, last=1000.0, sperrt=True):
        return [(t + 4.0, last if t >= ab or not sperrt else 0.0) for t in range(0, bis, 10)]

    def test_gemessen(self):
        m = self.reihe(300)
        self.assertEqual(SG.rueckfall_zeit(m), 304.0)
        self.assertEqual(SG.urteil_rueckfall(m, None), ("folgt", None, 304.0))
        self.assertIsNone(SG.rueckfall_zeit(m[:-4]))  # erst mit drei Messungen hintereinander

    def test_kurzer_ausreisser_zaehlt_nicht(self):
        m = self.reihe(300)
        m[5] = (54.0, 1000.0)
        m[6] = (64.0, 1000.0)
        self.assertEqual(SG.rueckfall_zeit(m), 304.0)

    def test_einmal_null_ist_keine_sperre(self):
        m = self.reihe(0)
        m[3] = (34.0, 0.0)
        self.assertIsNone(SG.rueckfall_zeit(m))
        self.assertEqual(SG.urteil_rueckfall(m, [1000.0]), ("nicht_pruefbar", "sperre_wirkte_nicht", None))

    def test_kein_rueckfall(self):
        m = self.reihe(9999)
        self.assertEqual(SG.urteil_rueckfall(m, [1000.0, 990.0]), ("folgt_nicht", "kein_rueckfall", None))
        self.assertEqual(SG.urteil_rueckfall(m, [0.0, 5.0]), ("nicht_pruefbar", "entlud_danach_nicht", None))
        self.assertEqual(SG.urteil_rueckfall(m, None), ("nicht_pruefbar", "entlud_danach_nicht", None))

    def test_ohne_messung(self):
        self.assertEqual(SG.urteil_rueckfall([(4.0, None)], None), ("nicht_pruefbar", "keine_messung", None))

    def test_pruefbar(self):
        self.assertTrue(SG.rueckfall_pruefbar({"zurueck": 1000.0}))
        self.assertFalse(SG.rueckfall_pruefbar({"zurueck": -1000.0}))
        self.assertFalse(SG.rueckfall_pruefbar({}))


class Texte(unittest.TestCase):
    def test_zwei_sprachen(self):
        for code, (de, en) in SG.TEXTE.items():
            self.assertTrue(de and en and de != en, code)

    def test_nichts_vom_kostal(self):
        for code, t in SG.TEXTE.items():
            self.assertNotRegex(" ".join(t), r"Kostal|10[34]\d\b|1080|\b582\b", code)

    def test_jeder_code_hat_einen_text(self):
        """Alle Gründe, die Plan, Urteil und Ablauf nennen, stehen in ``TEXTE`` (sonst sähe der Nutzer den Code)."""
        codes = set(SG.SCHRITTE)
        for datei in ("sma_geraetetest.py", "geraetetest_sma.py"):
            quelle = (_ORDNER / datei).read_text(encoding="utf-8")
            for k in ast.walk(ast.parse(quelle)):
                if isinstance(k, ast.Tuple) and len(k.elts) in (2, 3) and isinstance(k.elts[-1 if len(k.elts) == 2 else 1],
                                                                                     ast.Constant):
                    w = k.elts[-1 if len(k.elts) == 2 else 1].value
                    if isinstance(k.elts[0], ast.Name) and k.elts[0].id in ("FOLGT", "FOLGT_NICHT", "NICHT_PRUEFBAR",
                                                                             "GRENZEN", "LADEN_SPERREN", "ENTLADEN_SPERREN"):
                        codes.add(w)
            codes |= set(re.findall(r"_Abbruch\(\"(\w+)\"", quelle)) | set(re.findall(r"gruende\.append\(\"(\w+)\"\)", quelle))
            codes |= set(re.findall(r"return \[\"(\w+)\"\]", quelle))
        codes.discard(None)
        self.assertGreater(len(codes), 30)
        self.assertEqual({c for c in codes if c not in SG.TEXTE}, set())

    def test_dialog_nennt_jeden_geraetetest(self):
        """„Es schreibt nichts“ im Dialog „Wechselrichter“ nennt als Ausnahme jeden Hersteller mit Gerätetest."""
        quelle = (_ORDNER / "wr_lesen.py").read_text(encoding="utf-8")
        arten = re.findall(r"WR_TYP_(\w+): _Geraetetest\(", quelle)
        self.assertGreaterEqual(len(arten), 2)
        for datei, start in (("strings.json", "only exception"), ("translations/en.json", "only exception"),
                             ("translations/de.json", "einzige Ausnahme")):
            texte = json.loads((_ORDNER / datei).read_text(encoding="utf-8"))
            satz = re.search(rf"\({start}:([^)]*)\)", texte["options"]["step"]["wechselrichter"]["description"])
            self.assertIsNotNone(satz, datei)
            for art in arten:
                self.assertIn(art, satz.group(1).upper(), datei)


if __name__ == "__main__":
    unittest.main()
