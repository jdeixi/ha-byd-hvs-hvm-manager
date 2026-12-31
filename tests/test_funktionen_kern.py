"""Stand der Funktionen für die Akku-Steuerungs-Karte (funktionen_kern, Z-008 Punkt 2 / 1.x B-101 Teil 2).
Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import unittest

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
               / "byd_hvs_manager")
_spec = importlib.util.spec_from_file_location("funktionen_kern", _ORDNER / "funktionen_kern.py")
FK = importlib.util.module_from_spec(_spec)
sys.modules["funktionen_kern"] = FK
_spec.loader.exec_module(FK)
_spec_c = importlib.util.spec_from_file_location("fbm_const", _ORDNER / "const.py")  # ohne Imports, ohne Home Assistant
C = importlib.util.module_from_spec(_spec_c)
_spec_c.loader.exec_module(C)

# Die zwölf Schlüssel aus AKS_AUTO_BP der Akku-Steuerungs-Karte (1.x, Stand 0.40.0 = fa55ba9) – abgestimmt mit
# „Entwicklung“ (Lade-Grenze unter dem Blueprint-Namen, so sucht die Karte)
KARTE = {"fronius_akku_zeitplan", "fronius_akku_vollladen", "akku_reserve_nachfuehren", "fronius_akku_lade_bremse",
         "fronius_akku_netzladen_sanft", "fronius_akku_entlade_bremse", "fronius_akku_kalibrierhilfe",
         "fronius_akku_lastspitzen", "fronius_akku_netzziel", "fronius_akku_winter_schonung", "fronius_akku_ausgleich",
         "fronius_akku_lade_grenze"}

# Attribut in runtime_data → (Datei des Treibers, Datei des Kerns)
DATEIEN = {"steuerung": ("steuerung", "steuerung_kern"), "halten": ("halten", "laden_halten_kern"),
           "zeitplan": ("zeitplan", "zeitplan_kern"), "vollladen": ("vollladen", "vollladen_kern"),
           "reserve": ("reserve", "reserve_kern"), "lade_bremse": ("lade_bremse", "lade_bremse_kern"),
           "sanft": ("netzladen_sanft", "netzladen_sanft_kern"), "entlade_bremse": ("entlade_bremse", "entlade_bremse_kern"),
           "kalib": ("kalibrierhilfe", "kalibrierhilfe_kern"), "lastspitzen": ("lastspitzen", "lastspitzen_kern"),
           "netzziel": ("netzziel", "netzziel_kern"), "winter": ("winter_schonung", "winter_schonung_kern"),
           "ausgleich": ("ausgleich", "ausgleich_kern"), "lade_grenze": ("lade_grenze", "lade_grenze_kern"),
           "spitzen_modbus": ("spitzen_modbus", "spitzen_modbus_kern")}


class Eintrag(unittest.TestCase):
    def test_aus(self):
        e = FK.eintrag("aus", True, "aktiv", ["automation.alt"], ["input_select.akku_vollladen"])
        self.assertEqual(e, {"an": False, "stufe": "aus", "wirksam": "aus", "grund": None,
                             "alte": ["automation.alt"], "helfer": ["input_select.akku_vollladen"]})

    def test_aktiv(self):
        e = FK.eintrag("aktiv", True, "aktiv", [], ["input_select.akku_vollladen"])
        self.assertEqual((e["an"], e["wirksam"], e["grund"], e["alte"]), (True, "aktiv", None, []))

    def test_alte_automation(self):
        e = FK.eintrag("aktiv", True, "beobachten", ["automation.b", "automation.a"], [])
        self.assertEqual((e["wirksam"], e["grund"], e["alte"]), ("beobachten", "alte_automation", ["automation.a", "automation.b"]))

    def test_nicht_pruefbar(self):
        e = FK.eintrag("aktiv", True, "beobachten", None, [])
        self.assertEqual((e["wirksam"], e["grund"], e["alte"]), ("beobachten", "nicht_pruefbar", []))

    def test_beobachten_mit_alter_kein_grund(self):
        e = FK.eintrag("beobachten", True, "beobachten", ["automation.a"], [])
        self.assertEqual((e["an"], e["wirksam"], e["grund"], e["alte"]), (True, "beobachten", None, ["automation.a"]))

    def test_nicht_bereit(self):
        e = FK.eintrag("aktiv", False, "aktiv", [], [])
        self.assertEqual((e["an"], e["wirksam"], e["grund"]), (True, "aus", "nicht_bereit"))
        e = FK.eintrag("beobachten", False, "beobachten", [], [])
        self.assertEqual((e["wirksam"], e["grund"]), ("aus", "nicht_bereit"))

    def test_unbekannte_werte(self):
        e = FK.eintrag("komisch", True, "aktiv", [], [])
        self.assertEqual((e["an"], e["stufe"], e["wirksam"], e["grund"]), (False, "aus", "aus", None))
        e = FK.eintrag("aktiv", True, "komisch", [], [])
        self.assertEqual((e["wirksam"], e["grund"]), ("beobachten", "alte_automation"))

    def test_helfer_ohne_leere(self):
        self.assertEqual(FK.eintrag("aktiv", True, "aktiv", [], ["input_select.a", None, "", "input_select.b"])["helfer"],
                         ["input_select.a", "input_select.b"])

    def test_nur_feste_codes(self):
        for s in ("aus", "beobachten", "aktiv"):
            for b in (True, False):
                for w in ("aus", "beobachten", "aktiv"):
                    for alte in (None, [], ["automation.x"]):
                        e = FK.eintrag(s, b, w, alte, [])
                        self.assertIn(e["stufe"], {"aus", "beobachten", "aktiv"})
                        self.assertIn(e["wirksam"], {"aus", "beobachten", "aktiv"})
                        self.assertIn(e["grund"], {None, "alte_automation", "nicht_pruefbar", "nicht_bereit"})
                        self.assertEqual(e["grund"] is None, e["wirksam"] == e["stufe"] or e["stufe"] == "aus")
                        json.dumps(e)


    def test_zusatz_handbetrieb(self):
        """Z-048: „handbetrieb“ nur, wenn gesetzt und die Steuerung läuft (Stufe nicht aus, bereit)."""
        hb = {"handbetrieb": "input_datetime.akku_handbetrieb_bis"}
        self.assertEqual(FK.eintrag("aktiv", True, "aktiv", [], [], hb)["handbetrieb"], "input_datetime.akku_handbetrieb_bis")
        self.assertEqual(FK.eintrag("beobachten", True, "beobachten", [], [], hb)["handbetrieb"], "input_datetime.akku_handbetrieb_bis")
        self.assertNotIn("handbetrieb", FK.eintrag("aus", True, "aus", [], [], hb))
        self.assertNotIn("handbetrieb", FK.eintrag("aktiv", False, "aus", [], [], hb))
        self.assertNotIn("handbetrieb", FK.eintrag("aktiv", True, "aktiv", [], [], {"handbetrieb": None}))
        self.assertNotIn("handbetrieb", FK.eintrag("aktiv", True, "aktiv", [], [], {"handbetrieb": ""}))
        self.assertNotIn("handbetrieb", FK.eintrag("aktiv", True, "aktiv", [], []))
        self.assertEqual(FK.ZUSATZ, {"fronius_akku_steuerung": ("handbetrieb",), "fronius_akku_spitzen_modbus": ("merker",)})


class SteuerFelder(unittest.TestCase):
    def test_immer_beide_felder(self):
        """Z-118: Entitäts-ID aus dem Dialog, sonst None – nie ein fehlendes Feld."""
        self.assertEqual(FK.steuer_felder({}), {"steuermodus": None, "skript": None})
        self.assertEqual(FK.steuer_felder({"st_steuermodus": " select.x ", "steuerung_skript": "script.y"}), {"steuermodus": "select.x", "skript": "script.y"})
        self.assertEqual(FK.steuer_felder({"st_steuermodus": "", "steuerung_skript": None}), {"steuermodus": None, "skript": None})

    def test_namen_der_optionen(self):
        text = (Path(FK.__file__).parent / "const.py").read_text(encoding="utf-8")
        self.assertIn('CONF_STEUER_SKRIPT = "steuerung_skript"', text)
        self.assertIn('"st_steuermodus": ("steuermodus"', text)


class Einstellungen(unittest.TestCase):
    def test_neuer_versuch(self):
        """Z-089 / 1.x B-159: „neuer_versuch“ (ganze Tage 1–14) aus dem Dialog, sonst 3; nur beim Vollladen."""
        e = lambda o: FK.einstellungen("fronius_akku_vollladen", o)  # noqa: E731
        self.assertEqual(e({}), {"neuer_versuch": 3})
        self.assertEqual(e({"vl_neuer_versuch": 5}), {"neuer_versuch": 5})
        self.assertEqual(e({"vl_neuer_versuch": 7.0}), {"neuer_versuch": 7})
        self.assertEqual(e({"vl_neuer_versuch": "4"}), {"neuer_versuch": 4})
        self.assertEqual(e({"vl_neuer_versuch": 0}), {"neuer_versuch": 1})
        self.assertEqual(e({"vl_neuer_versuch": 30}), {"neuer_versuch": 14})
        for kaputt in (None, "", "x", float("nan"), float("inf")):
            self.assertEqual(e({"vl_neuer_versuch": kaputt}), {"neuer_versuch": 3}, kaputt)
        self.assertIsInstance(e({"vl_neuer_versuch": 2.0})["neuer_versuch"], int)
        self.assertEqual(FK.einstellungen("fronius_akku_zeitplan", {"vl_neuer_versuch": 5}), {})
        self.assertEqual(FK.einstellungen("fronius_akku_steuerung", {}), {})

    def test_ausgleich_kann_und_suche(self):
        """Z-158 / 1.x B-213: „kann“ und „suche“ immer da, „suche“ nur bei echtem ``True`` (wie ausgleich_einstellungen)."""
        for wert, an in ((True, True), (False, False), (None, False), ("true", False), (1, False)):
            with self.subTest(wert):
                self.assertEqual(FK.einstellungen("fronius_akku_ausgleich", {"ag_suche": wert}), {"kann": ["werte", "suche"], "suche": an})
        self.assertEqual(FK.einstellungen("fronius_akku_ausgleich", {}), {"kann": ["werte", "suche"], "suche": False})
        self.assertEqual(list(FK.SCHALTER["fronius_akku_ausgleich"]), [C.AUSGLEICH_SUCHE])
        self.assertEqual([k for k in FK.FUNKTIONEN if "suche" in FK.einstellungen(k, {})], ["fronius_akku_ausgleich"])
        eines = FK.einstellungen("fronius_akku_ausgleich", {})
        eines["kann"].append("x")
        self.assertEqual(FK.KANN["fronius_akku_ausgleich"], ("werte", "suche"))

    def test_kann_halten_e(self):
        """Z-150 / 1.x B-206: Laden & Halten versteht „e“ – unabhängig von Optionen und Stufe; sonst hat keine Funktion „kann“."""
        self.assertEqual(FK.einstellungen("fronius_akku_laden_halten", {}), {"kann": ["halten_e"]})
        self.assertEqual([k for k in FK.FUNKTIONEN if "kann" in FK.einstellungen(k, {})], ["fronius_akku_laden_halten", "fronius_akku_ausgleich"])

    def test_passt_zu_const_und_dialog(self):
        """Option, Vorgabe und Grenzen wie in const.py und im Dialog (config_flow, z. B. 1–14 d)."""
        tabellen = {"fronius_akku_vollladen": (C.VOLLLADEN_EINSTELLUNGEN, "d"), "fronius_akku_spitzen_modbus": (C.SPITZEN_MODBUS_EINSTELLUNGEN, "%")}
        self.assertEqual(set(tabellen), set(FK.EINSTELLUNGEN))
        for schluessel, felder in FK.EINSTELLUNGEN.items():
            self.assertIn(schluessel, FK.FUNKTIONEN)
            for opt, (feld, vorgabe, lo, hi) in felder.items():
                tabelle, einheit = tabellen[schluessel]
                self.assertEqual(tabelle[opt], (feld, vorgabe))
                flow = (_ORDNER / "config_flow.py").read_text(encoding="utf-8")
                self.assertIn(f'"{opt}": ({lo}, {hi}, 1, "{einheit}")', flow)

    def test_befehle_haengt_sie_an(self):
        quelle = (_ORDNER / "befehle.py").read_text(encoding="utf-8")
        self.assertIn("f[schluessel].update(FK.einstellungen(schluessel, options))", quelle)
        self.assertIn('if schluessel == "fronius_akku_laden_halten":\n            f[schluessel].update(halten_felder(options))', quelle)


class Wechselrichter(unittest.TestCase):
    """1.x B-153 (abgestimmt mit „Entwicklung“ 19.12.): grund „wechselrichter“ mit SMA, Kostal oder Sungrow."""

    def test_fehlende_entitaet_auch_bei_stufe_aus(self):
        for stufe in ("aus", "beobachten", "aktiv"):
            for bereit in (True, False):
                e = FK.eintrag(stufe, bereit, "aus", [], [], wr_kann_nicht=True)
                self.assertEqual((e["stufe"], e["wirksam"], e["grund"]), (stufe, "aus", "wechselrichter"))
                self.assertEqual(e["an"], stufe != "aus")

    def test_wr_kann_nicht_mit_uebersetzer(self):
        """Kostal/SMA: nur ohne gebauten Kern und nur die eigenen Fronius-Rollen (z. B. eine Zahl in % als Reserve geht)."""
        da = {"number.reserve", "select.kostal_speicher_steuermodus"}.__contains__
        self.assertTrue(FK.wr_kann_nicht("fronius_akku_laden_halten", {}, da, False, True))
        self.assertFalse(FK.wr_kann_nicht("fronius_akku_laden_halten", {}, da, True, True))  # Kern gebaut
        self.assertFalse(FK.wr_kann_nicht("fronius_akku_laden_halten", {"lh_reserve": "number.reserve"}, da, False, True))
        # ohne eigene Fronius-Rollen nie (fehlt der Steuermodus, ist das „nicht bereit“: die trockene Entität eintragen)
        for k in ("fronius_akku_steuerung", "fronius_akku_vollladen", "fronius_akku_netzladen_sanft"):
            self.assertFalse(FK.wr_kann_nicht(k, {}, da, False, True), k)

    def test_wr_kann_nicht_ohne_uebersetzer(self):
        """Sungrow: ohne Speicher-Steuermodus kann keine Funktion etwas – auch mit gebautem Kern (Weg über die Steuerung)."""
        nichts = set().__contains__
        for k in FK.FUNKTIONEN:
            self.assertTrue(FK.wr_kann_nicht(k, {}, nichts, True, False), k)
            self.assertTrue(FK.wr_kann_nicht(k, {}, nichts, False, False), k)
        # eine eingetragene, vorhandene Entität: dann nur noch die eigenen Fronius-Rollen
        da = {"select.irgendwas", "number.reserve"}.__contains__
        o = {"st_steuermodus": "select.irgendwas"}
        self.assertFalse(FK.wr_kann_nicht("fronius_akku_vollladen", o, da, True, False))
        self.assertTrue(FK.wr_kann_nicht("fronius_akku_laden_halten", o, da, False, False))
        self.assertFalse(FK.wr_kann_nicht("fronius_akku_laden_halten", {**o, "lh_reserve": "number.reserve"}, da, False, False))

    def test_vollladen_erinnert_immer(self):
        """Z-235: Die Erinnerung braucht keinen steuerbaren Wechselrichter, auch nicht beim Sungrow oder bei Stufe „aus“."""
        nichts = set().__contains__
        for bereit in (True, False):
            for uebersetzer in (True, False):
                self.assertFalse(FK.wr_kann_nicht("fronius_akku_vollladen", {}, nichts, bereit, uebersetzer, True))
        quelle = (_ORDNER / "befehle.py").read_text(encoding="utf-8")
        self.assertIn('erinnert = schluessel == "fronius_akku_vollladen" and ohne_steuerung(hass, options)', quelle)
        self.assertIn('f[schluessel]["nur_erinnern"] = t.nur_erinnern', quelle)

    def test_trocken_statt_alte_automation(self):
        e = FK.eintrag("aktiv", True, "beobachten", [], [], trocken=True)
        self.assertEqual((e["wirksam"], e["grund"]), ("beobachten", "wechselrichter"))
        e = FK.eintrag("aktiv", True, "beobachten", None, [], trocken=True)
        self.assertEqual(e["grund"], "wechselrichter")
        # Stufe „beobachten“: kein Grund (wirksam = Stufe), auch wenn trocken
        self.assertIsNone(FK.eintrag("beobachten", True, "beobachten", [], [], trocken=True)["grund"])

    def test_wr_fehlt(self):
        da = {"number.reserve", "number.pv_grenze"}.__contains__
        self.assertTrue(FK.wr_fehlt("fronius_akku_laden_halten", {}, da))
        self.assertTrue(FK.wr_fehlt("fronius_akku_laden_halten", {"lh_reserve": "number.weg"}, da))
        self.assertFalse(FK.wr_fehlt("fronius_akku_laden_halten", {"lh_reserve": "number.reserve"}, da))
        # Kette: leer = die von Laden & Halten
        self.assertFalse(FK.wr_fehlt("akku_reserve_nachfuehren", {"rn_reserve": "", "lh_reserve": "number.reserve"}, da))
        self.assertTrue(FK.wr_fehlt("akku_reserve_nachfuehren", {"rn_reserve": "number.weg", "lh_reserve": "number.reserve"}, da))
        self.assertFalse(FK.wr_fehlt("fronius_akku_lade_bremse", {"lb_pv_grenze": "number.pv_grenze"}, da))
        # Netzziel braucht beide
        self.assertTrue(FK.wr_fehlt("fronius_akku_netzziel", {"nz_optimierung": "number.reserve"}, da))
        # Funktionen ohne solche Entitäten fehlt nie etwas
        self.assertTrue(FK.wr_fehlt("fronius_akku_zeitplan", {}, da))
        for k in ("fronius_akku_steuerung", "fronius_akku_vollladen", "fronius_akku_netzladen_sanft",
                  "fronius_akku_lastspitzen", "fronius_akku_lade_grenze"):
            self.assertFalse(FK.wr_fehlt(k, {}, da), k)

    def test_wr_rollen_passen_zu_den_tabellen(self):
        """Jede Option in WR_ROLLEN ist eine Pflicht-Rolle ohne feste Vorgabe (oder die Ersatz-Option lh_reserve)."""
        tabellen = {}
        for t in C.ROLLEN_TABELLEN:
            tabellen.update(t)
        self.assertTrue(set(FK.WR_ROLLEN) <= set(FK.FUNKTIONEN))
        for k, rollen in FK.WR_ROLLEN.items():
            for kette in rollen:
                for opt in kette:
                    self.assertIn(opt, tabellen, (k, opt))
                    eintrag = tabellen[opt]
                    self.assertIsNone(eintrag[1], (k, opt))
                    self.assertTrue(eintrag[2], (k, opt))

    def test_wr_in_der_huelle(self):
        self.assertEqual(FK.stand(True, {}, None, "sma")["wr"], "sma")
        self.assertNotIn("wr", FK.stand(False, {}, None, "sma"))
        self.assertNotIn("wr", FK.stand(True, {}))


class Stand(unittest.TestCase):
    def test_huelle(self):
        self.assertEqual(FK.stand(True, {"x": {"an": True}}),
                         {"v": 1, "geladen": True, "funktionen": {"x": {"an": True}}, "ids": {}, "ids_konflikt": []})
        self.assertEqual(FK.stand(True, {}, ({"input_number.a": "input_number.b"}, ["sensor.c"])),
                         {"v": 1, "geladen": True, "funktionen": {}, "ids": {"input_number.a": "input_number.b"},
                          "ids_konflikt": ["sensor.c"]})

    def test_nicht_geladen(self):
        leer = {"v": 1, "geladen": False, "funktionen": {}, "ids": {}, "ids_konflikt": []}
        self.assertEqual(FK.stand(False, {"x": {}}), leer)
        self.assertEqual(FK.stand(False), leer)
        self.assertEqual(FK.stand(False, {}, ({"input_number.a": "input_number.b"}, ["sensor.c"])), leer)

    def test_schluessel_der_karte(self):
        self.assertTrue(KARTE <= set(FK.FUNKTIONEN), KARTE - set(FK.FUNKTIONEN))
        self.assertIn("fronius_akku_laden_halten", FK.FUNKTIONEN)
        self.assertIn("fronius_akku_steuerung", FK.FUNKTIONEN)

    def test_schluessel_passen_zu_altbestand(self):
        """Jeder Schlüssel ist der Basisname eines Blueprints, den altbestand.py als alte Automation derselben Funktion
        kennt (gelesen als Text, altbestand braucht Home Assistant)."""
        alt = (_ORDNER / "altbestand.py").read_text(encoding="utf-8")
        namen = set(re.findall(r'"((?:fronius_)?akku_\w+?)(?:_en)?\.yaml"', alt))
        self.assertTrue(set(FK.FUNKTIONEN) <= namen, set(FK.FUNKTIONEN) - namen)

    def test_stufen_und_helferfelder_der_treiber(self):
        """Je Funktion: Der Treiber nimmt seine Stufe aus steuerung.stufe() (nur aus/beobachten/aktiv), baut seinen Kern
        aus dem passenden *_kern.py, der Kern hält die Rollen in ``self.r``, und die Rollen haben die Helferfelder.
        (funktionen_stand liest sie mit getattr – ein falscher Name gäbe still eine leere Liste.)"""
        for schluessel, (attr, felder) in FK.FUNKTIONEN.items():
            with self.subTest(schluessel):
                treiber_datei, kern_datei = DATEIEN[attr]
                tr = (_ORDNER / f"{treiber_datei}.py").read_text(encoding="utf-8")
                self.assertRegex(tr, r"def stufe\(self\) -> str:\n\s+return stufe\(self\.entry\.options[,)]")
                self.assertTrue(re.search(rf"^from \. import {kern_datei} as \w+$", tr, re.M), f"{treiber_datei}.py importiert {kern_datei} nicht")
                kern = (_ORDNER / f"{kern_datei}.py").read_text(encoding="utf-8")
                self.assertIn("self.r = rollen", kern)
                m = re.search(r"^class \w*Rollen\b.*?(?=^class |^def |\Z)", kern, re.M | re.S)
                self.assertIsNotNone(m)
                for feld in (*felder, *FK.ZUSATZ.get(schluessel, ())):
                    self.assertRegex(m.group(0), rf"(?m)^\s+{feld}: ")

    def test_attribute_gibt_es_im_runtime(self):
        init = (_ORDNER / "__init__.py").read_text(encoding="utf-8")
        for attr, _ in FK.FUNKTIONEN.values():
            self.assertRegex(init, rf"\b{attr}={attr}\b|\b{attr}: ")


class Ids(unittest.TestCase):
    """Feld „ids“ (Z-049 / 1.x B-072 Teil 2): Rollen mit fester Vorgabe, die 2.0 auf eine andere Entität stellt."""
    T = ({"a": ("f", "input_number.akku_a", True), "b": ("f", "input_select.akku_b", False),
          "kein": ("f", None, True), "preis": ("f", True)},
         {"b2": ("f", "input_select.akku_b", True), "a": ("f", "input_number.akku_a", True)})

    def test_ohne_optionen_leer(self):
        self.assertEqual(FK.ids({}, self.T), ({}, []))
        self.assertEqual(FK.ids({"a": "", "b": None, "b2": "  "}, self.T), ({}, []))  # leer = Vorgabe (wie die Treiber)

    def test_abweichung(self):
        self.assertEqual(FK.ids({"a": "input_number.mein_a"}, self.T), ({"input_number.akku_a": "input_number.mein_a"}, []))

    def test_ohne_feste_vorgabe_nicht_dabei(self):
        self.assertEqual(FK.ids({"kein": "sensor.x", "preis": "sensor.y"}, self.T), ({}, []))

    def test_gleiche_vorgabe_gleiches_ziel(self):
        self.assertEqual(FK.ids({"b": "input_select.x", "b2": "input_select.x"}, self.T),
                         ({"input_select.akku_b": "input_select.x"}, []))

    def test_konflikt(self):
        """Eine Rolle auf der Vorgabe zählt mit: b eigen, b2 Vorgabe → Konflikt, kein Schlüssel."""
        self.assertEqual(FK.ids({"b": "input_select.x"}, self.T), ({}, ["input_select.akku_b"]))
        self.assertEqual(FK.ids({"b": "input_select.x", "b2": "input_select.y", "a": "input_number.z"}, self.T),
                         ({"input_number.akku_a": "input_number.z"}, ["input_select.akku_b"]))

    def test_echte_tabellen(self):
        """Mit const.ROLLEN_TABELLEN: der Fall beim Nutzer (Ladeleistung) und die heute möglichen Konflikte."""
        self.assertEqual(FK.ids({}, C.ROLLEN_TABELLEN), ({}, []))
        self.assertEqual(FK.ids({"st_leistung": "input_number.charging_power"}, C.ROLLEN_TABELLEN),
                         ({"input_number.akku_ladeleistung": "input_number.charging_power"}, []))
        self.assertEqual(FK.ids({"ns_stufe": "input_select.x"}, C.ROLLEN_TABELLEN)[1], ["input_select.akku_netzladen_sanft"])
        self.assertEqual(FK.ids({o: "sensor.x" for o in ("lb_zelle_max", "vl_zelle_max", "ns_zelle_max")}, C.ROLLEN_TABELLEN),
                         ({"sensor.akku_hochste_zellspannung": "sensor.x"}, []))

    def test_alle_rollen_tabellen(self):
        """Jede *_ROLLEN-Tabelle in const.py steht in ROLLEN_TABELLEN (sonst fehlten ihre Rollen still in „ids“)."""
        text = (_ORDNER / "const.py").read_text(encoding="utf-8")
        namen = set(re.findall(r"^([A-Z_]+_ROLLEN) = \{", text, re.M))
        self.assertTrue(namen)
        self.assertEqual({id(getattr(C, n)) for n in namen}, {id(t) for t in C.ROLLEN_TABELLEN})

    def test_treiber_nehmen_leer_als_vorgabe(self):
        """Die Rechnung von ids() setzt voraus, dass jeder Treiber eine leere Rolle durch ihre Vorgabe ersetzt
        (``options.get(opt) or …``) – „null“ gibt es deshalb nicht."""
        for datei in ("steuerung", "halten", "ladesperre", "lade_bremse", "lade_grenze", "entlade_bremse", "vollladen",
                      "netzladen_sanft", "zeitplan", "netzziel", "lastspitzen", "reserve", "winter_schonung",
                      "kalibrierhilfe", "ausgleich", "wochenbericht"):
            with self.subTest(datei):
                self.assertRegex((_ORDNER / f"{datei}.py").read_text(encoding="utf-8"), r"str\(options\.get\(opt\) or ")


if __name__ == "__main__":
    unittest.main()
