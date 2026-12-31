"""„Alles zurücksetzen“ (zuruecksetzen_kern, Z-046). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Vorbild ist der Knopf der Akku-Steuerungs-Karte von 1.x (B-084): dieselben Regeln für „läuft“, „Stufen umstellen“,
„offen“ und den Takt der Endkontrolle (_running, _rsStages, _rsLeft, _rsInv, _rsStep).
"""

from __future__ import annotations

import importlib.util
import json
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
ZK = importlib.import_module("fbm.zuruecksetzen_kern")
S = importlib.import_module("fbm.sprachen")
_spec_c = importlib.util.spec_from_file_location("fbm_const_z", _ORDNER / "const.py")  # ohne Home Assistant
C = importlib.util.module_from_spec(_spec_c)
_spec_c.loader.exec_module(C)

STUFE_OPT = ["Aus", "Nur beobachten", "Aktiv"]


def rollen(**kw) -> ZK.Rollen:
    r = ZK.Rollen(modus="input_select.akku_modus", halten="input_boolean.akku_laden_halten",
                  vorher="input_number.akku_halten_reserve_vorher", st_merker="input_boolean.akku_halten_sperre_eingriff",
                  ls_merker="input_boolean.akku_ladesperre_eingriff", steuermodus="select.wr_steuermodus",
                  bremse="input_boolean.akku_bremse_eingriff", eb_eingriff="input_boolean.akku_entlade_bremse_eingriff",
                  vl_eingriff="input_boolean.akku_vollladen_eingriff", kalib="input_boolean.akku_kalibrierhilfe_eingriff",
                  zp_merker="input_text.akku_zeitplan_merker", ws_merker="input_text.akku_winter_schonung_merker",
                  ag_merker="input_text.akku_ausgleich_merker", nz_merker="input_text.akku_netzziel_merker",
                  lg_stufe="input_select.akku_lade_grenze", lg_merker="input_text.akku_lade_grenze_merker",
                  optimierung="select.wr_optimierung", preis_merker="text.preis_merker",
                  stufen={k: f"input_select.s_{k}" for k in ZK.STUFEN},
                  bleiben={k: f"input_select.b_{k}" for k in ZK.BLEIBEN})
    for k, v in kw.items():
        setattr(r, k, v)
    return r


class Welt:
    def __init__(self, **z: str) -> None:
        self.z = {"input_select.akku_modus": "Automatik", "input_boolean.akku_laden_halten": "off",
                  "select.wr_steuermodus": "auto", "select.wr_optimierung": "auto"}
        self.a: dict[str, dict] = {}
        for k in ZK.STUFEN:
            self.z[f"input_select.s_{k}"] = "Aus"
            self.a[f"input_select.s_{k}"] = {"options": STUFE_OPT}
        self.z.update(z)

    def zustand(self, eid: str):
        return self.z.get(eid)

    def attribut(self, eid: str, key: str):
        return self.a.get(eid, {}).get(key)


class Stufen(unittest.TestCase):
    def test_nur_aktiv_mit_aus(self) -> None:
        w = Welt(**{"input_select.s_zp": "Aktiv", "input_select.s_res": "Nur beobachten", "input_select.s_full": "Aktiv"})
        w.a["input_select.s_full"] = {"options": ["Nur erinnern", "Aktiv"]}  # kennt „Aus“ nicht → bleibt
        self.assertEqual(ZK.zu_stellen(w.zustand, w.attribut, rollen()), [("zp", "input_select.s_zp")])

    def test_bremsen_und_lade_grenze_bleiben(self) -> None:
        self.assertEqual(set(ZK.BLEIBEN), {"brk", "charge_cap", "dis"})
        self.assertFalse(set(ZK.BLEIBEN.values()) & set(ZK.STUFEN.values()))
        self.assertEqual(sorted(ZK.STUFEN), sorted(["zp", "full", "res", "gr", "cal", "peaks", "feed_in", "winter", "balance"]))

    def test_rollen_gibt_es(self) -> None:
        """Jede Option, die der Ablauf liest, steht in einer Rollen-Tabelle (sonst gäbe es keine Vorgabe)."""
        alle = {k for tab in C.ROLLEN_TABELLEN for k in tab}
        noetig = set(ZK.STUFEN.values()) | set(ZK.BLEIBEN.values()) | {
            "st_modus", "st_halten", "st_handbetrieb", "lh_vorher", "lh_werte", "st_merker", "ls_merker", "st_steuermodus",
            "st_bremse", "eb_eingriff", "vl_eingriff", "eb_kalib", "zp_merker", "ws_merker", "ag_merker", "nz_merker",
            "lg_stufe", "lg_merker", "nz_optimierung", "nz_einspeisung", "lh_ladesperre"}
        self.assertEqual(noetig - alle, set())
        self.assertEqual(set(C.HALTEN_LISTEN.values()), {"backup", "netzstatus"})


class Laeuft(unittest.TestCase):
    def test_modus_und_halten(self) -> None:
        w = Welt(**{"input_select.akku_modus": "Laden aus Netz", "input_boolean.akku_laden_halten": "on"})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["charge", "hold"])

    def test_zeitplan_nur_mit_halten(self) -> None:
        m = json.dumps({"s": "an"})
        w = Welt(**{"input_text.akku_zeitplan_merker": m})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), [])
        w.z["input_boolean.akku_laden_halten"] = "on"
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["hold", "zp"])

    def test_ausgleich_und_winter(self) -> None:
        w = Welt(**{"input_boolean.akku_laden_halten": "on", "input_text.akku_ausgleich_merker": json.dumps({"s": "senken"}),
                    "input_text.akku_winter_schonung_merker": json.dumps({"s": "an"})})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["hold", "winter", "balance"])
        w.z["input_text.akku_ausgleich_merker"] = json.dumps({"s": "ende"})  # wie die Karte: „ende“ läuft nicht mehr
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["hold", "winter"])

    def test_eigenverbrauch(self) -> None:
        w = Welt(**{"select.wr_optimierung": "manual"})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["eig"])
        w.z["input_text.akku_netzziel_merker"] = json.dumps({"s": "ok", "w": 300})  # Einspeisen erklärt „manual“
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["feed_in"])
        w.z["input_text.akku_netzziel_merker"] = json.dumps({"s": "weg", "w": -800})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["peaks"])
        w.z["input_text.akku_netzziel_merker"] = "kein json"
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["eig"])

    def test_merker_und_preis(self) -> None:
        w = Welt(**{"input_boolean.akku_vollladen_eingriff": "on", "input_boolean.akku_kalibrierhilfe_eingriff": "on",
                    "text.preis_merker": json.dumps({"s": "an"})})
        self.assertEqual(ZK.laeuft(w.zustand, rollen()), ["full", "cal", "preis"])

    def test_vollladen_wartet_nur_mit_der_meldung(self) -> None:
        r = rollen(vl_eingriff="input_boolean.vl", vl_merker="input_text.vl")
        for merker, eingriff, soll in (('{"t":1,"w":2,"s":98,"c":"3.5 V"}', "off", True), ('{"t":1,"w":2,"s":98,"c":"3.5 V"}', "on", False),
                                       ('{"t":1}', "off", False), ("", "off", False), ("w", "off", False)):
            with self.subTest(merker=merker, eingriff=eingriff):
                w = Welt(**{"input_boolean.vl": eingriff, "input_text.vl": merker})
                self.assertIs(ZK.nur_meldung(w.zustand, r), soll)
        self.assertIs(ZK.nur_meldung(Welt().zustand, ZK.Rollen()), False)

    def test_ohne_e(self) -> None:
        """Übrig gebliebenes „e“ in den Feineinstellungen (1.x B-206): heraus, der Rest bleibt; sonst nichts schreiben."""
        r = rollen(lh_werte="input_text.werte")
        for alt, neu in (('{"e":"2026-12-26 20:00:00"}', "{}"), ('{"s":0,"e":"x","o":90.5,"ä":"ö"}', '{"s":0,"o":90.5,"ä":"ö"}'), ('{"e":null}', "{}"),
                         ('{"s":1}', None), ("{}", None), ("", None), ("unknown", None), ("[1]", None), ('{"e":', None)):
            with self.subTest(alt):
                self.assertEqual(ZK.ohne_e(Welt(**{"input_text.werte": alt}).zustand, r), neu)
        self.assertIsNone(ZK.ohne_e(Welt().zustand, r))
        self.assertIsNone(ZK.ohne_e(Welt().zustand, rollen()))

    def test_ohne_rollen(self) -> None:
        w = Welt()
        r = ZK.Rollen()  # nichts eingerichtet: nichts läuft, nichts offen
        self.assertEqual(ZK.laeuft(w.zustand, r), [])
        self.assertEqual(ZK.offen(w.zustand, r), ([], []))


class Offen(unittest.TestCase):
    def test_modus_sperre_vorher(self) -> None:
        w = Welt(**{"input_select.akku_modus": "Entladen", "input_boolean.akku_halten_sperre_eingriff": "on",
                    "input_number.akku_halten_reserve_vorher": "30"})
        self.assertEqual(ZK.offen(w.zustand, rollen()), (["charge", "lock", "vorher"], []))
        w.z["input_boolean.akku_laden_halten"] = "on"  # solange Halten läuft, zählt es selbst (Sperre/Reserve gehören dazu)
        self.assertEqual(ZK.offen(w.zustand, rollen()), (["charge", "hold"], []))
        w.z["input_number.akku_halten_reserve_vorher"] = "0"
        w.z["input_boolean.akku_laden_halten"] = "off"
        w.z["input_select.akku_modus"] = "Automatik"
        w.z["input_boolean.akku_halten_sperre_eingriff"] = "off"
        self.assertEqual(ZK.offen(w.zustand, rollen()), ([], []))

    def test_wechselrichter(self) -> None:
        w = Welt(**{"select.wr_steuermodus": "block_discharging"})
        self.assertEqual(ZK.offen(w.zustand, rollen()), ([], ["inv"]))
        for eid, v in (("input_boolean.akku_bremse_eingriff", "on"), ("input_boolean.akku_kalibrierhilfe_eingriff", "on")):
            w2 = Welt(**{"select.wr_steuermodus": "block_charging", eid: v})
            self.assertFalse(ZK.wr_weicht_ab(w2.zustand, rollen()), eid)
        w3 = Welt(**{"select.wr_steuermodus": "block_charging", "input_select.akku_lade_grenze": "Aktiv",
                     "input_text.akku_lade_grenze_merker": json.dumps({"s": "an"})})
        self.assertFalse(ZK.wr_weicht_ab(w3.zustand, rollen()))
        self.assertTrue(ZK.lade_grenze_begrenzt(w3.zustand, rollen()))
        w3.z["input_select.akku_lade_grenze"] = "Nur beobachten"
        self.assertTrue(ZK.wr_weicht_ab(w3.zustand, rollen()))
        self.assertFalse(ZK.wr_weicht_ab(Welt(**{"select.wr_steuermodus": "unavailable"}).zustand, rollen()))

    def test_bremse_greift(self) -> None:
        self.assertTrue(ZK.bremse_greift(Welt(**{"input_boolean.akku_entlade_bremse_eingriff": "on"}).zustand, rollen()))
        self.assertFalse(ZK.bremse_greift(Welt().zustand, rollen()))


class Sperren(unittest.TestCase):
    """Merker der Sperren erst aus, wenn der Wechselrichter nicht mehr sperrt (Z-185, 1.x B-242)."""

    OPT = {"options": ["auto", "block_charging", "block_discharging", "charge_from_grid", "discharge_limit"]}

    def welt(self, wr, options=None, **z):
        w = Welt(**{**z, "select.wr_steuermodus": wr})
        w.a["select.wr_steuermodus"] = self.OPT if options is None else {"options": options}
        return w

    def test_sperrt(self) -> None:
        for wr, soll in (("block_charging", True), ("auto", False), ("block_discharging", False), ("charge_from_grid", False),
                         ("unavailable", None), ("unknown", None), ("none", None), ("", None)):
            with self.subTest(wr):
                w = self.welt(wr)
                self.assertIs(ZK.sperrt(w.zustand, w.attribut, rollen(), "block_charging"), soll)
        w = self.welt("Laden aus", options=["Automatik", "Laden aus"])  # heißt dort anders: nicht zu sagen
        self.assertIsNone(ZK.sperrt(w.zustand, w.attribut, rollen(), "block_charging"))
        self.assertIs(ZK.sperrt(w.zustand, w.attribut, rollen(opt_auto="Laden aus"), "block_charging"), False)
        w = self.welt("auto", options=[])  # „auto“ ist immer sicher
        self.assertIs(ZK.sperrt(w.zustand, w.attribut, rollen(), "block_charging"), False)

    def test_sperrt_ohne_auswahl(self) -> None:
        w = Welt()
        self.assertIsNone(ZK.sperrt(w.zustand, w.attribut, rollen(steuermodus=None), "block_charging"))
        self.assertIsNone(ZK.sperrt(w.zustand, w.attribut, rollen(steuermodus="select.weg"), "block_charging"))
        self.assertIs(ZK.sperrt(w.zustand, w.attribut, rollen(steuermodus=None, trocken=True), "block_charging"), False)

    def test_marken(self) -> None:
        w = Welt(**{"input_boolean.akku_kalibrierhilfe_eingriff": "on", "input_boolean.akku_ladesperre_eingriff": "on",
                    "input_boolean.akku_halten_sperre_eingriff": "on", "input_boolean.akku_vollladen_eingriff": "on"})
        self.assertEqual(ZK.marken(w.zustand, rollen()), [
            ("input_boolean.akku_kalibrierhilfe_eingriff", "cal", "discharge_limit"),
            ("input_boolean.akku_ladesperre_eingriff", "hold", "block_charging"),
            ("input_boolean.akku_halten_sperre_eingriff", "hold", "block_discharging")])
        self.assertEqual(ZK.marken(Welt().zustand, rollen()), [])
        self.assertEqual(ZK.marken(w.zustand, rollen(kalib=None, ls_merker=None, st_merker=None)), [])

    def test_halten_sperrt(self) -> None:
        r = rollen(ls_schalter="input_boolean.laden_sperren")
        an = {"input_boolean.akku_laden_halten": "on"}
        ls, st = {"input_boolean.akku_ladesperre_eingriff": "on"}, {"input_boolean.akku_halten_sperre_eingriff": "on"}
        s = {"input_boolean.laden_sperren": "on"}
        k = {"input_boolean.akku_kalibrierhilfe_eingriff": "on"}
        for wr, z, soll in (("block_charging", ls, False),  # Laden & Halten ist aus: gehört ihm nicht mehr
                            ("block_charging", {**an, **ls}, True), ("unavailable", {**an, **ls}, True), ("auto", {**an, **ls}, False),
                            ("block_discharging", {**an, **st}, True), ("block_discharging", {**an, **ls}, False), ("block_charging", an, False),
                            ("discharge_limit", {**an, **k}, False),
                            ("block_charging", {**an, **s}, True), ("auto", {**an, **s}, False), ("unavailable", {**an, **s}, True),
                            ("block_charging", s, False)):
            with self.subTest(wr=wr, z=z):
                w = self.welt(wr, **z)
                self.assertIs(ZK.halten_sperrt(w.zustand, w.attribut, r), soll)
        # Option heißt dort anders: Der Schalter allein zählt, außer es lädt gerade erzwungen
        for wr, soll in (("Laden aus", True), ("charge_from_grid", False)):
            w = self.welt(wr, options=["Laden aus", "charge_from_grid"], **an, **s)
            self.assertIs(ZK.halten_sperrt(w.zustand, w.attribut, r), soll)


class StufenOffen(unittest.TestCase):
    """Stufen, die sich nicht umstellen ließen (Z-191, 1.x B-255)."""

    def test_offen_bis_sie_einmal_anders_stand(self) -> None:
        z, seit = {"s.a": "Aktiv"}, {"s.a": 1}
        L = [ZK.Stufe("zp", "s.a", 1)]
        self.assertEqual(ZK.offene_stufen(z.get, seit.get, L), L)
        seit["s.a"] = 2  # war dazwischen anders, jetzt wieder „Aktiv“: Das hat jemand gewollt
        self.assertEqual(ZK.offene_stufen(z.get, seit.get, L), [])
        z["s.a"], seit["s.a"] = "Aus", 1
        self.assertEqual(ZK.offene_stufen(z.get, seit.get, L), [])

    def test_nicht_lesbar_bleibt_offen(self) -> None:
        for fehlt in ("unavailable", "unknown", None):
            z, seit = {"s.a": fehlt}, {"s.a": 5}
            L = ZK.offene_stufen(z.get, seit.get, [ZK.Stufe("zp", "s.a", 1)])
            self.assertEqual([s.k for s in L], ["zp"])
            z["s.a"], seit["s.a"] = "Aktiv", 7  # wieder da, immer noch „Aktiv“
            L = ZK.offene_stufen(z.get, seit.get, L)
            self.assertEqual([(s.k, s.seit) for s in L], [("zp", 7)])
            z["s.a"], seit["s.a"] = "Nur beobachten", 8
            self.assertEqual(ZK.offene_stufen(z.get, seit.get, L), [])

    def test_name_und_schluessel(self) -> None:
        keys = ["hold", "zp", "stufe:zp", "stufe:full"]
        self.assertEqual(ZK.schluessel(keys), ["hold", "zp", "full"])
        self.assertEqual(ZK.liste(keys[2:], "de"), "Stufe von Zeitplan noch „Aktiv“, Stufe von Vollladen noch „Aktiv“")
        self.assertEqual(ZK.liste(keys[3:], "en"), "stage of Full charge still “Active”")


class Notstrom(unittest.TestCase):
    def test_listen(self) -> None:
        r = rollen(backup=["binary_sensor.backup"], netzstatus=["sensor.netz"])
        self.assertEqual(ZK.notstrom(Welt(**{"binary_sensor.backup": "off", "sensor.netz": "on_grid"}).zustand, r, []),
                         (False, "listen"))
        self.assertEqual(ZK.notstrom(Welt(**{"sensor.netz": "off_grid_operating"}).zustand, r, [])[0], True)
        self.assertEqual(ZK.notstrom(Welt(**{"binary_sensor.backup": "on"}).zustand, r, [])[0], True)

    def test_suche_wie_die_karte(self) -> None:
        r = rollen()
        alle = ["binary_sensor.tuer", "binary_sensor.wr_backup_mode"]
        self.assertEqual(ZK.notstrom(Welt(**{"binary_sensor.wr_backup_mode": "on"}).zustand, r, alle),
                         (True, "binary_sensor.wr_backup_mode"))
        self.assertEqual(ZK.notstrom(Welt().zustand, r, ["binary_sensor.tuer"]), (False, "keine"))


class Takt(unittest.TestCase):
    def test_fertig(self) -> None:
        self.assertEqual(ZK.entscheiden(10, 0, 5, 60, None, [], [], False), "fertig")

    def test_beschaeftigt_wartet(self) -> None:
        self.assertEqual(ZK.entscheiden(10, 0, None, 60, None, [], [], True), "warten")

    def test_karenz_dann_nachhelfen(self) -> None:
        # nur der Wechselrichter weicht noch ab, nichts läuft: nach 60 s Ruhe nachhelfen
        self.assertEqual(ZK.entscheiden(30, 0, 10, 60, None, [], ["inv"], False), "warten")
        self.assertEqual(ZK.entscheiden(70, 0, 10, 60, None, [], ["inv"], False), "nachhelfen")
        # nichts geschrieben (Karenz 0): gleich
        self.assertEqual(ZK.entscheiden(0, 0, 0, 0, None, [], ["inv"], False), "nachhelfen")

    def test_spaetestens_nach_5_min(self) -> None:
        self.assertEqual(ZK.entscheiden(299, 0, None, 60, None, ["hold"], [], False), "warten")
        self.assertEqual(ZK.entscheiden(300, 0, None, 60, None, ["hold"], [], False), "nachhelfen")

    def test_nach_hilfe(self) -> None:
        self.assertEqual(ZK.entscheiden(330, 0, None, 60, 300, ["hold"], [], False), "warten")
        self.assertEqual(ZK.entscheiden(360, 0, None, 60, 300, ["hold"], [], False), "fehlgeschlagen")
        self.assertEqual(ZK.entscheiden(340, 0, 320, 60, 300, [], [], False), "fertig")
        # gerade ging noch ein Merker aus: vor „fehlgeschlagen“ noch einmal ansehen
        self.assertEqual(ZK.entscheiden(360, 0, None, 60, 300, ["hold"], [], False, True), "warten")


class NeuBegonnen(unittest.TestCase):
    """1.x B-257: Was erst nach dem Start wieder losging, bleibt und wird am Ende genannt."""

    MODUS, HALTEN, WR = "input_select.akku_modus", "input_boolean.akku_laden_halten", "select.wr_steuermodus"

    def neu(self, w, erledigt=(), lang=(), preis=False):
        p = ZK.Pausen()
        p.lang |= set(lang)
        return ZK.neu_begonnen(w.zustand, rollen(), lambda k: k in erledigt, p, preis)

    def test_pausen(self) -> None:
        w, r, p = Welt(), rollen(), ZK.Pausen()
        p.sehen(w.zustand, r, 0)
        for t, modus, halten, lang in ((5, "Laden aus Netz", "off", set()), (7, "Automatik", "off", set()), (9.9, "Automatik", "off", set()),
                                       (10, "Automatik", "on", {"hold"}), (16.9, "unavailable", "on", {"hold"}), (18, "Automatik", "on", {"hold"}),
                                       (27.9, "Automatik", "off", {"hold"}), (28, "Entladen", "off", {"hold", "charge"}), (29, "Automatik", "on", {"hold", "charge"})):
            w.z.update({self.MODUS: modus, self.HALTEN: halten})
            p.sehen(w.zustand, r, t)
            self.assertEqual((t, p.lang), (t, lang))
        p = ZK.Pausen()
        for t in (0, 20):  # ohne Helfer nichts
            p.sehen(w.zustand, rollen(modus=None, halten=None), t)
        self.assertEqual(p.lang, set())

    def test_modus_und_halten(self) -> None:
        w = Welt(**{self.MODUS: "Laden aus Netz", self.HALTEN: "on"})
        for lang, soll in (((), []), (("hold",), ["hold"]), (("charge",), ["charge"]), (("hold", "charge"), ["hold", "charge"])):
            self.assertEqual(self.neu(w, lang=lang), soll)
        self.assertEqual(self.neu(Welt(), lang=("hold", "charge")), [])  # läuft gar nicht

    def test_funktion_mit_stufe(self) -> None:
        w = Welt(**{self.HALTEN: "on", "input_text.akku_zeitplan_merker": '{"s":"an"}', "input_select.s_zp": "Aktiv"})
        self.assertEqual(self.neu(w), [])  # steht noch von vorher auf „Aktiv“
        self.assertEqual(self.neu(w, ["zp"]), ["zp", "hold"])  # sie führt Laden & Halten
        w.z["input_select.s_zp"] = "Aus"
        self.assertEqual(self.neu(w, ["zp"]), [])  # räumt noch auf
        w = Welt(**{"input_boolean.akku_kalibrierhilfe_eingriff": "on", "input_select.s_cal": "Aktiv", self.MODUS: "Entladen"})
        self.assertEqual(self.neu(w, ["cal"]), ["cal"])  # führt den Akku-Modus nicht

    def test_netzladen_nach_strompreis(self) -> None:
        w = Welt(**{"text.preis_merker": '{"s":"an"}', self.HALTEN: "on", self.MODUS: "Laden aus Netz"})
        self.assertEqual((self.neu(w), self.neu(w, preis=True)), ([], ["preis", "hold", "charge"]))

    def test_nennen(self) -> None:
        for neu, soll in (([], []), (["hold", "charge"], ["hold"]), (["charge"], ["charge"]), (["zp", "hold", "charge"], ["zp"]),
                          (["cal", "charge"], ["cal", "charge"]), (["preis", "hold", "charge"], ["preis"])):
            self.assertEqual(ZK.zu_nennen(neu), soll)

    def test_zaehlt_nicht_als_offen(self) -> None:
        w = Welt(**{self.MODUS: "Laden aus Netz", self.HALTEN: "on", self.WR: "charge_from_grid"})
        r = rollen()
        self.assertEqual(ZK.offen(w.zustand, r), (["charge", "hold"], ["inv"]))
        self.assertEqual(ZK.offen(w.zustand, r, w.attribut, ["hold", "charge"]), ([], []))
        self.assertEqual(ZK.offen(w.zustand, r, w.attribut, ["hold"]), (["charge"], ["inv"]))
        # Laden & Halten sperrt selbst: Der Wechselrichter weicht nicht ab. Ohne seine Sperre schon
        w = Welt(**{self.HALTEN: "on", self.WR: "block_discharging", "input_boolean.akku_halten_sperre_eingriff": "on"})
        self.assertEqual(ZK.offen(w.zustand, r, w.attribut, ["hold"]), ([], []))
        w.z["input_boolean.akku_halten_sperre_eingriff"] = "off"
        self.assertEqual(ZK.offen(w.zustand, r, w.attribut, ["hold"]), ([], ["inv"]))

    def test_stellt_selbst(self) -> None:
        w, r = Welt(**{"input_text.sm": '{"s":"an"}', self.WR: "discharge_limit"}), rollen(sm_merker="input_text.sm")
        for neu, soll in (([], False), (["hold"], False), (["feed_in"], False), (["charge"], True), (["cal"], True), (["peaks"], True)):
            self.assertEqual(ZK.stellen_neue(w.zustand, r, neu), soll)
        w.z["input_text.sm"] = ""
        self.assertFalse(ZK.stellen_neue(w.zustand, r, ["peaks"]))

    def test_treiber(self) -> None:
        """Die Namen gibt es wirklich in ``runtime_data``."""
        quelle = (Path(ZK.__file__).parent / "__init__.py").read_text(encoding="utf-8")
        self.assertEqual(set(ZK.TREIBER), {*ZK.STUFEN, "preis", "charge", "hold"})
        for name in {n for x in ZK.TREIBER.values() for n in x}:
            self.assertRegex(quelle, rf"(?m)^    {name}: \w+ \| None = None")


class Texte(unittest.TestCase):
    def test_gleiche_schluessel(self) -> None:
        self.assertEqual(set(ZK.TEXTE["de"]), set(ZK.TEXTE["en"]))
        self.assertEqual(set(ZK.NAMEN["de"]), set(ZK.NAMEN["en"]))
        for k in list(ZK.STUFEN) + list(ZK.BLEIBEN) + ["charge", "hold", "eig", "preis", "lock", "vorher", "inv"]:
            self.assertIn(k, ZK.NAMEN["de"])

    def test_liste(self) -> None:
        self.assertEqual(ZK.liste(["charge", "hold"], "de", "Entladen"), "Akku-Modus „Entladen“, Laden & Halten")
        self.assertEqual(ZK.liste([], "en"), "nothing")
        self.assertEqual(ZK.liste(["charge", "hold"], "en", "Entladen"), "Battery mode “Discharge”, Charge & hold")
        self.assertEqual(ZK.liste(["charge"], "en", "Laden aus Netz"), "Battery mode “Charge from grid”")

    def test_werte_heissen_wie_in_den_automatiken(self) -> None:
        """Akku-Modus und Stufe: Deutsch wie der Helfer, Englisch wie ``helferwert`` (Karte und 1.x); Fremdes bleibt."""
        self.assertEqual(ZK.WERTE["de"], {w: w for w in S._HELFER_EN})
        for w in S._HELFER_EN:
            self.assertEqual(ZK.wert(w, "de"), w)
            self.assertEqual(ZK.wert(w, "en"), S.helferwert(w, "en"))
        for sp in ("de", "en"):
            self.assertEqual((ZK.wert("Pause", sp), ZK.wert(None, sp)), ("Pause", ""))
        for w in (*ZK.MODI_LAUFEN, ZK.AUTOMATIK, ZK.AKTIV, ZK.AUS):
            self.assertIn(w, ZK.WERTE["en"])

    def test_werte_in_weiteren_sprachen(self) -> None:
        """Die Zeile kommt in der Sprache von Home Assistant: Modus und Stufe aus deren Datei (Schlüssel: der englische Name)."""
        vorher = S._GELADEN.get("it")
        S._GELADEN["it"] = {"zuruecksetzen_kern": {"Discharge": "Scarica", "Active": "Attivo", "Schedule": "Programma",
                                                   "Battery mode “{modus}”": "Modalità batteria «{modus}»"}}
        try:
            self.assertEqual(ZK.name("charge", "it", "Entladen"), "Modalità batteria «Scarica»")
            self.assertEqual(ZK.name("charge", "it", "Laden aus Netz"), "Modalità batteria «Charge from grid»")  # fehlt: englisch
            self.assertEqual(ZK.texte(ZK.TEXTE, ZK.__name__, "it")["stufe"].format(
                name=ZK.name("zp", "it"), stufe=ZK.wert("Aktiv", "it")), "Programma Attivo")
        finally:
            if vorher is None:
                del S._GELADEN["it"]
            else:
                S._GELADEN["it"] = vorher

    def test_nachgeholfen(self) -> None:
        """Wortlaut wie in der Karte (1.x B-208); der Schlüssel in den Daten bleibt „nachgeholfen“."""
        self.assertEqual((ZK.TEXTE["de"]["nachgeholfen"], ZK.TEXTE["en"]["nachgeholfen"]),
                         ("Zurückgesetzt · zusätzlich gestellt: {liste}", "Reset done · also set: {liste}"))
        self.assertIn("nachgeholfen", ZK.Stand().als_dict())
        self.assertEqual(ZK.Stand(neu=["hold"]).als_dict()["neu"], ["hold"])


if __name__ == "__main__":
    unittest.main()
