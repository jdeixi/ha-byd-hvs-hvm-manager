"""Kostal Stufe 4: geführter Gerätetest (kostal_geraetetest, Z-079) – Plan, Vorbedingungen, Zurücklesen, Urteil. Ohne
Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib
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
KG = importlib.import_module("fbm.kostal_geraetetest")
KS = importlib.import_module("fbm.kostal_schreiben")

VORHER = {"soc": 57, "akku_w": -800, "steuerung": 2, "soc_genau": 57.4, "min_soc": 5.0, "lade_max_w": 5000.0,
          "entlade_max_w": 5000.0, "sollwert_w": 0.0}
PROBE = {"zustand": "bestanden"}


def vb(**kw):
    a = {"kostal": True, "erlaubt": True, "laeuft": False, "probe": PROBE, "probe_alter_s": 60.0, "frisch": dict(VORHER),
         "fehler": None, "aktiv": []}
    a.update(kw)
    return KG.vorbedingungen(**a)


class Plan(unittest.TestCase):
    def test_reihenfolge_und_register(self):
        p = KG.plan(VORHER, True)
        self.assertEqual([s.name for s in p], list(KG.SCHRITTE))
        self.assertEqual(p[0].schreiben, {1038: 0.0, 1040: 5000.0})
        self.assertEqual(p[1].schreiben, {1038: 5000.0, 1040: 0.0})
        self.assertEqual(p[2].schreiben, {1038: 500.0, 1040: 500.0})
        self.assertEqual(p[3].schreiben, {1034: -500.0, 1038: 5000.0, 1040: 5000.0})
        self.assertEqual(p[4].schreiben, {1034: 500.0, 1038: 5000.0, 1040: 5000.0})
        self.assertEqual(p[5].schreiben, {})
        self.assertTrue(all(s.ergebnis is None for s in p))

    def test_grenzen_vor_dem_sollwert(self):
        """Ein geschriebener Sollwert lebt weiter, solange Akku-Register geschrieben werden: erst die Grenzen."""
        p = KG.plan(VORHER, True)
        erster_sollwert = next(i for i, s in enumerate(p) if 1034 in s.schreiben)
        self.assertTrue(all(1034 not in s.schreiben for s in p[:erster_sollwert]))
        self.assertGreaterEqual(erster_sollwert, 3)

    def test_nie_1042_nie_mehr_als_500(self):
        for netz in (True, False):
            for s in KG.plan(VORHER, netz):
                self.assertTrue(set(s.schreiben) <= {1034, 1038, 1040}, s)
                self.assertLessEqual(abs(s.schreiben.get(1034, 0.0)), 500.0)

    def test_netzladen_nur_wenn_erlaubt(self):
        p = KG.plan(VORHER, False)
        self.assertEqual((p[3].ergebnis, p[3].grund), ("uebersprungen", "netzladen_nicht_erlaubt"))

    def test_entladen_nur_deutlich_ueber_1042(self):
        """Kostal G1 eines Testers: Ladestand 31 %, 1042 = 40 % → Entladen nicht prüfbar."""
        p = KG.plan({**VORHER, "soc": 31, "min_soc": 40.0}, True)
        self.assertEqual((p[4].ergebnis, p[4].grund), ("nicht_pruefbar", "ladestand_nahe_minimum"))
        p = KG.plan({**VORHER, "soc": 49, "min_soc": 40.0}, True)
        self.assertEqual(p[4].ergebnis, "nicht_pruefbar")
        p = KG.plan({**VORHER, "soc": 50, "min_soc": 40.0}, True)
        self.assertIsNone(p[4].ergebnis)
        p = KG.plan({**VORHER, "min_soc": None}, True)
        self.assertEqual(p[4].ergebnis, "nicht_pruefbar")

    def test_rueckweg(self):
        self.assertEqual(KG.rueckweg({**VORHER, "lade_max_w": 6848.57, "entlade_max_w": 6000.0}),
                         {1034: 0.0, 1038: 6848.57, 1040: 6000.0})


class Vorbedingungen(unittest.TestCase):
    def test_alles_da(self):
        self.assertEqual(vb(), [])

    def test_zuerst_kostal_erlaubt_laeuft(self):
        self.assertEqual(vb(kostal=False), ["nicht_kostal"])
        self.assertEqual(vb(erlaubt=False), ["nicht_erlaubt"])
        self.assertEqual(vb(laeuft=True), ["laeuft_schon"])

    def test_probe(self):
        self.assertIn("probe_alt", vb(probe=None))
        self.assertIn("probe_alt", vb(probe={"zustand": "nicht_bestanden"}))
        self.assertIn("probe_alt", vb(probe_alter_s=601))
        self.assertIn("probe_alt", vb(probe_alter_s=None))
        self.assertNotIn("probe_alt", vb(probe_alter_s=599))

    def test_aktiv(self):
        self.assertIn("aktiv", vb(aktiv=["fronius_akku_vollladen"]))

    def test_keine_verbindung(self):
        self.assertEqual(vb(frisch=None, fehler="keine_verbindung"), ["keine_verbindung"])
        self.assertIn("keine_verbindung", vb(fehler="zeit"))

    def test_1080(self):
        self.assertIn("nicht_modbus", vb(frisch={**VORHER, "steuerung": 0}))
        self.assertIn("nicht_lesbar", vb(frisch={**VORHER, "steuerung": None}))

    def test_wortfolge(self):
        self.assertIn("wortfolge", vb(frisch={**VORHER, "soc_genau": 3.1e-41}))

    def test_ladestand(self):
        for soc, ok in ((29, False), (30, True), (80, True), (81, False)):
            self.assertEqual("ladestand" not in vb(frisch={**VORHER, "soc": soc, "soc_genau": soc + 0.2}), ok, soc)

    def test_grenzen(self):
        self.assertIn("grenzen_klein", vb(frisch={**VORHER, "lade_max_w": 400.0}))
        self.assertIn("grenzen_klein", vb(frisch={**VORHER, "entlade_max_w": 0.0}))
        for k in ("lade_max_w", "entlade_max_w"):  # genau 500 W ließ vielleicht ein abgebrochener Lauf stehen
            self.assertEqual(vb(frisch={**VORHER, k: 500.0}), ["grenzen_klein"])
            self.assertEqual(vb(frisch={**VORHER, k: 500.5}), [])

    def test_ladestand_ueber_dem_minimum(self):
        """Wie bei einem Tester (28 % bei 40 % im Portal): unter dem Mindest-Ladestand lädt der Kostal selbst nach – nicht starten."""
        def mit(soc):  # 210 (Kommastelle) passend zu 514, sonst meldet die Wortfolge
            return {**VORHER, "soc": soc, "soc_genau": soc + 0.4, "min_soc": 40.0}
        self.assertEqual(vb(frisch=mit(44)), ["unter_minimum"])
        self.assertEqual(vb(frisch=mit(45)), [])
        self.assertEqual(vb(frisch=mit(28)), ["ladestand"])

    def test_minimum_zu_hoch(self):
        """Startet er bei keinem Ladestand, hilft Laden nicht: Dann nennt er nur den Mindest-Ladestand (Z-164)."""
        def mit(soc, minimum):
            return {**VORHER, "soc": soc, "soc_genau": soc + 0.4, "min_soc": minimum}
        self.assertEqual(vb(frisch=mit(80, 75.0)), [])
        self.assertEqual(vb(frisch=mit(79, 75.0)), ["unter_minimum"])
        for soc in (20, 79, 80, 95):
            self.assertEqual(vb(frisch=mit(soc, 76.0)), ["minimum_zu_hoch"], soc)

    def test_grenzen_zu_gross_oder_keine_zahl(self):
        """Was ``kostal_schreiben`` nicht schreiben würde, kann auch nicht der Rückweg „von vorher“ sein: nicht starten
        (sonst bliebe nach „Laden sperren“ 1038 = 0 stehen, weil der Rückweg dieselbe Grenze ablehnt)."""
        for v in (25000.0, float("nan"), float("inf"), -float("inf")):
            self.assertEqual(vb(frisch={**VORHER, "lade_max_w": v})[-1:], ["grenzen_gross"], v)
            self.assertEqual(vb(frisch={**VORHER, "entlade_max_w": v})[-1:], ["grenzen_gross"], v)
        self.assertEqual(vb(frisch={**VORHER, "lade_max_w": 20000.0}), [])

    def test_was_startet_kann_auch_zurueck(self):
        """Jede Grenze, die die Vorbedingungen durchlassen, nimmt ``kostal_schreiben.pruefen`` an (Plan und Rückweg)."""
        for v in (501.0, 6848.57, 20000.0):
            vorher = {**VORHER, "lade_max_w": v, "entlade_max_w": v}
            self.assertEqual(vb(frisch=vorher), [])
            for x in KG.plan(vorher, True):
                for r, w in x.schreiben.items():
                    KS.pruefen(r, w)
            for r, w in KG.rueckweg(vorher).items():
                KS.pruefen(r, w)

    def test_wartezeit_laenger_als_der_takt(self):
        self.assertGreaterEqual(KG.WARTEZEIT_MIN_S, 3 * KG.NACHSCHREIBEN_S)
        self.assertEqual(vb(frisch={**VORHER, "lade_max_w": 6848.57, "entlade_max_w": 6848.57}), [])

    def test_sollwert_darf_fehlen(self):
        """1034 ist ab Werk oft NaN (nicht lesbar) – das hindert den Test nicht."""
        self.assertEqual(vb(frisch={**VORHER, "sollwert_w": None}), [])

    def test_texte(self):
        for g in ("nicht_kostal", "nicht_erlaubt", "laeuft_schon", "probe_alt", "keine_verbindung", "nicht_lesbar",
                  "nicht_modbus", "wortfolge", "ladestand", "unter_minimum", "minimum_zu_hoch", "grenzen_klein", "grenzen_gross",
                  "aktiv", "knopf", "zuruecksetzen", "zurueck_abweichend",
                  "neuladen", "ladestand_abbruch", "lesefehler", "schreiben_abgelehnt", "zurueckgelesen", "fehler",
                  *KG.SCHRITTE, "vorlauf"):
            de, en = KG.TEXTE[g]
            self.assertTrue(de and en and de != en, g)


class Zuruecklesen(unittest.TestCase):
    def test_sollwert(self):
        self.assertTrue(KG.zurueck_ok(1034, -500.0, -500.0))
        self.assertTrue(KG.zurueck_ok(1034, -500.0, -480.0))
        self.assertFalse(KG.zurueck_ok(1034, -500.0, 500.0))  # anderes Vorzeichen
        self.assertFalse(KG.zurueck_ok(1034, -500.0, -600.0))  # mehr als geschrieben
        self.assertFalse(KG.zurueck_ok(1034, 500.0, None))
        self.assertTrue(KG.zurueck_ok(1034, 0.0, 0.0))
        self.assertFalse(KG.zurueck_ok(1034, 0.0, 500.0))

    def test_grenzen(self):
        self.assertTrue(KG.zurueck_ok(1038, 500.0, 500.0))
        self.assertTrue(KG.zurueck_ok(1038, 6848.57, 6848.57))
        self.assertTrue(KG.zurueck_ok(1040, 7000.0, 6848.57))  # G1: gültige Grenze ≈ 13 A × Spannung, darf kleiner sein
        self.assertFalse(KG.zurueck_ok(1038, 0.0, 6848.57))  # zeigt nicht den Befehl → notieren (nicht streng)
        self.assertTrue(KG.zurueck_ok(1038, 0.0, 0.0))
        self.assertFalse(KG.zurueck_ok(1040, 500.0, None))

    def test_nur_der_sollwert_bricht_ab(self):
        self.assertTrue(KG.zurueck_streng(1034))
        self.assertFalse(KG.zurueck_streng(1038))
        self.assertFalse(KG.zurueck_streng(1040))

    def test_falsche_wortfolge_waere_winzig_oder_riesig(self):
        self.assertFalse(KG.zurueck_ok(1038, 500.0, 1.0e30))


class GelesenImProtokoll(unittest.TestCase):
    """Z-091: Jeder Schritt notiert, was 1034/1038/1040 beim Zurücklesen zeigten (kleinster–größter Wert)."""

    def test_bereich(self):
        b = KG.gelesen_bereich({1040: [500.0, 500.04, None], 1038: [None, None], 1034: [-499.6, -500.2]})
        self.assertEqual(list(b), ["1034", "1038", "1040"])
        self.assertEqual(b, {"1034": [-500.2, -499.6], "1038": None, "1040": [500.0, 500.0]})

    def test_text(self):
        self.assertEqual(KG.gelesen_text({"1038": [500.0, 500.0], "1040": [498.2, 500.0], "1034": None}),
                         "1038 = 500, 1040 = 498–500, 1034 = –")
        self.assertEqual(KG.gelesen_text({}), "")

    def test_text_deutsch_englisch(self):
        self.assertEqual(KG.text("zurueck_gelesen", True), "zurückgelesen")
        self.assertEqual(KG.text("zurueck_gelesen", False), "read back")


class Urteil(unittest.TestCase):
    def test_netzladen_entladen(self):
        self.assertEqual(KG.urteil("netzladen", 0.0, [-490, -500, -510])[:2], ("folgt", None))
        self.assertEqual(KG.urteil("netzladen", 0.0, [0, 10, -5])[0], "folgt_nicht")
        self.assertEqual(KG.urteil("netzladen", -3000.0, [-2900, -3000])[0], "folgt_nicht")  # lädt weiter aus PV
        self.assertEqual(KG.urteil("entladen", 0.0, [480, 500, 520])[0], "folgt")
        self.assertEqual(KG.urteil("entladen", 0.0, [-500, -500])[0], "folgt_nicht")

    def test_wie_vorher(self):
        # nachts entlädt der Akku mit der Hauslast: bei 200–800 W sähe „Entladen +500“ befolgt aus, auch wenn nichts geschah
        self.assertEqual(KG.urteil("entladen", 400.0, [400, 410])[:2], ("nicht_pruefbar", "wie_vorher"))
        self.assertEqual(KG.urteil("entladen", 800.0, [500])[:2], ("nicht_pruefbar", "wie_vorher"))
        self.assertEqual(KG.urteil("entladen", 200.0, [500])[:2], ("nicht_pruefbar", "wie_vorher"))
        self.assertEqual(KG.urteil("entladen", 801.0, [500])[:2], ("folgt", None))
        self.assertEqual(KG.urteil("entladen", 1000.0, [500, 490])[:2], ("folgt", None))  # gleichmäßige Last 1 kW
        self.assertEqual(KG.urteil("entladen", 1000.0, [1000, 990])[0], "folgt_nicht")
        self.assertEqual(KG.urteil("entladen", None, [500])[:2], ("folgt", None))
        # tagsüber lädt der Akku aus PV mit 200–800 W: „Netzladen −500“ genauso
        self.assertEqual(KG.urteil("netzladen", -800.0, [-800])[:2], ("nicht_pruefbar", "wie_vorher"))
        self.assertEqual(KG.urteil("netzladen", -1500.0, [-500])[:2], ("folgt", None))
        self.assertEqual(KG.urteil("netzladen", 400.0, [-500])[:2], ("folgt", None))  # nachts: weit weg
        self.assertIn("wie_vorher", KG.TEXTE)

    def test_laden_sperren(self):
        self.assertEqual(KG.urteil("laden_sperren", -800.0, [0, -10, 5])[0], "folgt")
        self.assertEqual(KG.urteil("laden_sperren", -800.0, [-790, -800])[0], "folgt_nicht")
        self.assertEqual(KG.urteil("laden_sperren", 20.0, [0, 0])[:2], ("nicht_pruefbar", "lud_nicht"))

    def test_entladen_sperren(self):
        self.assertEqual(KG.urteil("entladen_sperren", 900.0, [0, 20])[0], "folgt")
        self.assertEqual(KG.urteil("entladen_sperren", 900.0, [880, 900])[0], "folgt_nicht")
        self.assertEqual(KG.urteil("entladen_sperren", -800.0, [-800])[:2], ("nicht_pruefbar", "entlud_nicht"))

    def test_grenzen(self):
        self.assertEqual(KG.urteil("grenzen", -800.0, [-500, -490])[0], "folgt")
        self.assertEqual(KG.urteil("grenzen", -800.0, [-800, -790])[0], "folgt_nicht")
        self.assertEqual(KG.urteil("grenzen", 1200.0, [500, 480])[0], "folgt")
        self.assertEqual(KG.urteil("grenzen", -300.0, [-300])[:2], ("nicht_pruefbar", "unter_grenze"))

    def lauf(self, vorher, mediane):
        """Ein ganzer Lauf aus Medianen je Schritt, wie im Treiber → {Schritt: (Ergebnis, Grund)}."""
        mitten, erg = {}, {}
        for name, m in mediane.items():
            e, g, mitte = KG.urteil(name, vorher, [m], mitten)
            mitten[name], erg[name] = mitte, (e, g)
            for n, grund in KG.nachpruefen({k: v[0] for k, v in erg.items()}, mitten):
                erg[n] = ("nicht_pruefbar", grund)
        return erg

    def test_lauf_abends(self):  # gleichmäßige Last, Akku entlädt
        self.assertEqual(self.lauf(1800.0, {"laden_sperren": 1750.0, "entladen_sperren": 20.0, "grenzen": 498.0,
                                            "netzladen": -498.0, "entladen": 498.0}),
                         {"laden_sperren": ("nicht_pruefbar", "lud_nicht"), "entladen_sperren": ("folgt", None),
                          "grenzen": ("folgt", None), "netzladen": ("folgt", None), "entladen": ("folgt", None)})

    def test_lauf_wolken(self):  # Akku lädt, PV-Überschuss fällt während des Tests
        self.assertEqual(self.lauf(-2850.0, {"laden_sperren": 20.0, "entladen_sperren": -880.0, "grenzen": -470.0,
                                             "netzladen": -498.0}),
                         {"laden_sperren": ("folgt", None), "entladen_sperren": ("nicht_pruefbar", "entlud_nicht"),
                          "grenzen": ("nicht_pruefbar", "gefallen"), "netzladen": ("folgt", None)})

    def test_lauf_sonne_weg(self):  # Überschuss schon beim ersten Schritt weg: Sperre nicht belegt, Grenze auch nicht
        e = self.lauf(-2850.0, {"laden_sperren": 0.0, "entladen_sperren": -20.0, "grenzen": -10.0, "netzladen": -10.0})
        self.assertEqual(e["laden_sperren"], ("nicht_pruefbar", "lud_danach_nicht"))
        self.assertEqual(e["grenzen"], ("nicht_pruefbar", "unter_grenze"))
        self.assertEqual(e["netzladen"], ("folgt_nicht", None))

    def test_lauf_last_weg(self):
        e = self.lauf(1500.0, {"laden_sperren": 1500.0, "entladen_sperren": 0.0, "grenzen": 10.0})
        self.assertEqual(e["entladen_sperren"], ("nicht_pruefbar", "entlud_danach_nicht"))

    def test_lauf_ignoriert(self):  # Kostal tut nichts: nie „folgt“
        for v in (-2850.0, 1800.0):
            e = self.lauf(v, dict.fromkeys(("laden_sperren", "entladen_sperren", "grenzen", "netzladen", "entladen"), v))
            self.assertNotIn("folgt", [x[0] for x in e.values()])
        # … und die PV fällt dabei auf rund 450 W: „Netzladen −500“ sähe befolgt aus
        e = self.lauf(-2850.0, {"laden_sperren": -2000.0, "entladen_sperren": -900.0, "grenzen": -460.0, "netzladen": -450.0})
        self.assertEqual(e, {"laden_sperren": ("folgt_nicht", None), "entladen_sperren": ("nicht_pruefbar", "entlud_nicht"),
                             "grenzen": ("nicht_pruefbar", "gefallen"), "netzladen": ("nicht_pruefbar", "wie_vorher")})

    def test_gruende_haben_texte(self):
        for g in ("gefallen", "lud_danach_nicht", "entlud_danach_nicht", "losgelassen", "nachgeprueft"):
            self.assertEqual(len(KG.TEXTE[g]), 2)

    def test_ohne_messung(self):
        self.assertEqual(KG.urteil("netzladen", 0.0, [])[:2], ("nicht_pruefbar", "keine_messung"))

    def test_zurueck(self):
        self.assertEqual(KG.urteil_zurueck(-800.0, 500.0, [-790, -800])[:2], ("folgt", None))
        self.assertEqual(KG.urteil_zurueck(-800.0, 500.0, [500, 490])[:2], ("folgt_nicht", "haelt_noch"))
        self.assertEqual(KG.urteil_zurueck(0.0, -500.0, [0, 5])[0], "folgt")  # Dezember: Akku stand vorher
        self.assertEqual(KG.urteil_zurueck(450.0, 500.0, [480])[:2], ("nicht_pruefbar", "gleich"))
        self.assertEqual(KG.urteil_zurueck(-800.0, 500.0, [-2500])[:2], ("nicht_pruefbar", "losgelassen"))
        self.assertEqual(KG.urteil_zurueck(-800.0, None, [-2500])[:2], ("nicht_pruefbar", "unklar"))
        self.assertEqual(KG.urteil_zurueck(-800.0, None, [-780])[0], "folgt")  # nur Grenzen liefen
        self.assertEqual(KG.urteil_zurueck(None, 500.0, [0])[:2], ("nicht_pruefbar", "keine_messung"))

    def test_zurueck_haelt_nur_wenn_jede_messung_passt(self):
        """Dieselbe Regel wie in Teil 2: In die Nähe des Befehls kommt der Verbrauch im Haus auch von selbst."""
        for vorher, soll in ((-800.0, 500.0), (1500.0, -500.0), (900.0, 500.0)):
            for messungen, grund in (([0, 0, 0], "haelt_noch"), ([49, -49, 0], "haelt_noch"), ([0, 50, 0], "unklar"),
                                     ([-50, -50, -50], "unklar"), ([0, 0, 900], "unklar"), ([140, 140, 140], "unklar"),
                                     ([0, None, 0], "haelt_noch")):
                erg = KG.urteil_zurueck(vorher, soll, [None if w is None else soll + w for w in messungen])[:2]
                self.assertEqual(erg, ("folgt_nicht" if grund == "haelt_noch" else "nicht_pruefbar", grund),
                                 (vorher, soll, messungen))

    def test_zurueck_aus_einer_grenze(self):
        """Lief kein Sollwert, zählt die Grenze, und zwar in beide Richtungen."""
        for vz in (1, -1):
            for vorher, messungen, soll in (
                    (1500, [500, 498, 510], ("folgt_nicht", "haelt_noch")),
                    (1500, [500, 498, 551], ("nicht_pruefbar", "unklar")),
                    (1500, [1450, 1500, 1510], ("folgt", None)), (1500, [2600] * 3, ("nicht_pruefbar", "losgelassen")),
                    (1500, [100] * 3, ("nicht_pruefbar", "unklar")),  # weniger Last: Die Grenze bremste dann ohnehin nicht
                    (700, [700] * 3, ("nicht_pruefbar", "gleich")), (100, [100] * 3, ("nicht_pruefbar", "gleich"))):
                self.assertEqual(KG.urteil_zurueck(vz * vorher, None, [vz * w for w in messungen], 500.0)[:2], soll,
                                 (vz, vorher, messungen))
        # lief danach ein Sollwert, zählt der
        self.assertEqual(KG.urteil_zurueck(-800.0, 500.0, [-790, -800], 500.0)[:2], ("folgt", None))

    def test_zweite_haelfte(self):
        self.assertEqual(KG.zweite_haelfte([(0, -10), (30, -200), (60, -480), (90, -500), (100, None)], 120), [-480, -500])

    def test_abbruch_ladestand(self):
        self.assertIsNone(KG.abbrechen_wegen(57))
        self.assertIsNone(KG.abbrechen_wegen(None))
        self.assertEqual(KG.abbrechen_wegen(24), "ladestand_abbruch")
        self.assertEqual(KG.abbrechen_wegen(86), "ladestand_abbruch")


if __name__ == "__main__":
    unittest.main()
