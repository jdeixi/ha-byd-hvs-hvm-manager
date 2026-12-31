"""Vollladen mit Kostal, SMA oder Sungrow (Z-132, nur 2.0, darum ohne Blueprint-Vergleich).

Steuert 2.0 den Wechselrichter nicht, schreibt es dort nichts. Stellte der Wächter bei „Aktiv“ den Akku-Modus um und meldete
„Lädt jetzt aus dem Netz“, lüde trotzdem niemand. Darum erinnert er dann nur. Steuert 2.0 einen Kostal oder SMA (Z-218), lädt er
selbst, sobald nichts mehr dagegen spricht; was dagegen spricht, liefert hier der Test (sonst ``vollladen_wr``).

Dazu, woher der Wächter weiß, dass Laden & Halten noch aufräumt (1.x B-189, Z-142): aus dessen Entitäten in den Optionen.
"""

from __future__ import annotations

from dataclasses import replace
import importlib
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import vollladen_s1 as S  # noqa: E402

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE")
               or Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager")
_PAKET = "fbm_vollladen"
FK = S.B.kern_laden("funktionen_kern")


class _Irgendwas(ModuleType):
    """Modul von Home Assistant, von dem hier nur die Namen gebraucht werden."""

    __path__: list = []

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


def _treiber(*namen: str) -> list[ModuleType]:
    """Treiber unter eigenem Paketnamen, ohne Home Assistant."""
    ha = {f"homeassistant{n}": _Irgendwas(f"homeassistant{n}") for n in (
        "", ".components", ".components.logbook", ".config_entries", ".const", ".core", ".exceptions", ".helpers",
        ".helpers.device_registry", ".helpers.entity_registry", ".helpers.event", ".helpers.start", ".util", ".util.dt",
        ".util.ulid")}
    ha["homeassistant.core"].callback = lambda f: f
    paket = ModuleType(_PAKET)
    paket.__path__ = [str(_ORDNER)]
    with mock.patch.dict(sys.modules, {**ha, _PAKET: paket}):
        return [importlib.import_module(f"{_PAKET}.{n}") for n in namen]


VT, HT = _treiber("vollladen", "halten")


def lauf(sprache: str = "de", ohne: bool = True, minuten: int = 6, **welt):
    def fabrik(e, spr):
        k = S.fabrik(e, spr)
        return S.VL.Vollladen(k.r, replace(k.e, ohne_steuerung=ohne))

    return S.lauf(S.B.KernAusfuehrer(fabrik, sprache), {"minuten": minuten, "welt": welt})


class OhneSteuerung(unittest.TestCase):
    def test_aktiv_erinnert_nur(self):
        for sprache, satz in (("de", "kann deinen Wechselrichter noch nicht steuern"), ("en", "cannot control your inverter yet")):
            with self.subTest(sprache=sprache):
                w = lauf(sprache)
                self.assertEqual(S.anlaesse(w), ["erinnerung"])
                self.assertIn(satz, S.meldung(w, "erinnerung"))
                self.assertEqual((w.st[S.MODUS], w.st[S.EINGRIFF], w.st[S.ZIEL], w.st[S.MERKER]), ("Automatik", "off", "80.0", ""))

    def test_mit_steuerung_laedt_er(self):
        self.assertEqual(S.anlaesse(lauf(ohne=False))[0], "start")

    def test_nur_erinnern_nennt_keinen_weg_der_nicht_geht(self):
        for sprache, falsch in (("de", ("Laden aus Netz", "„Aktiv“")), ("en", ("Charge from grid", "“Active”"))):
            text = S.meldung(lauf(sprache, stufe="Nur erinnern"), "erinnerung")
            self.assertTrue(text)
            for f in falsch:
                self.assertNotIn(f, text)

    def test_keine_vorankuendigung(self):
        # Prüfzeit 18:31, 3 h vorher ist 15:31: mit Steuerung kündigt er an, ohne nicht
        welt = {"eingaben": {"check_time": "18:31:00", "announce_hours": 3}}
        self.assertEqual(S.anlaesse(lauf(ohne=False, **welt)), ["vorschau"])
        self.assertEqual(S.anlaesse(lauf(**welt)), [])
        # auch nicht mit Vorbehalt (1.x B-194)
        self.assertEqual(S.anlaesse(lauf(ohne=False, halten="on", **welt)), ["vorschau"])
        self.assertEqual(S.anlaesse(lauf(halten="on", **welt)), [])

    def test_wartet_nicht_auf_laden_und_halten(self):
        # mit Steuerung wartet er auf das Ende (Sekunde 122 + 6 s), ohne erinnert er wie bisher zur Prüfzeit (Sekunde 120)
        for rest in ({"halten": "on"}, {"vorher": "20.0"}, {"sperre": "on"}):
            with self.subTest(rest):
                ent, frei = {"halten": (S.HALTEN, "off"), "vorher": (S.VORHER, "0.0"), "sperre": (S.SPERRE, "off")}[next(iter(rest))]
                welt = {**rest, "ereignisse": [(122, ent, frei, None)]}
                w = lauf(**welt)
                self.assertEqual([(x[0], *x[1:3]) for x in w.spur], [(120, "meldung", "erinnerung")])
                m = lauf(ohne=False, **welt)
                self.assertEqual((m.spur[0][0], S.anlaesse(m)[0]), (128, "start"))

    def test_nach_dem_warten_gilt_dieselbe_stufe(self):
        # „Aktiv“ wird nach dem Warten neu gelesen: Ohne Steuerung heißt das weiter „nur erinnern“, nie laden
        for modus in ("Automatik", "Laden aus Netz", "Entladen"):
            with self.subTest(modus):
                w = lauf(minuten=8, halten="on", modus=modus, soc=60, rate=0)
                self.assertEqual((S.anlaesse(w), S.schreib(w, S.MODUS), S.schreib(w, S.MERKER)), (["erinnerung"], [], []))

    def test_aus_bleibt_aus_und_noch_nicht_faellig_ist_still(self):
        self.assertEqual(S.anlaesse(lauf(stufe="Aus")), [])
        self.assertEqual(S.anlaesse(lauf(zuletzt=5)), [])

    def test_voll_merkt_er_sich_weiter(self):
        w = lauf(soc=100, zuletzt=20, eingaben={"check_time": "15:35:00"})  # erst 2 min voll, dann die Prüfzeit
        self.assertEqual(len(S.schreib(w, S.ZULETZT)), 1)
        self.assertEqual(S.anlaesse(w), [])


class _MitKnopf(S.B.KernAusfuehrer):
    """Drückt zu dieser Sekunde „Vollladen jetzt starten (dabeibleiben)“."""

    knopf_s: int | None = None
    sekunde = 0

    def takt(self, prev):
        self.sekunde += 1
        return super().takt(prev) + (self._fire(S.VL.Ausloeser(S.VL.KNOPF)) if self.sekunde == self.knopf_s else [])


def am_wr(codes=(), sprache: str = "de", minuten: int = 6, hoechstens_w=3000.0, knopf_s=None, **welt):
    """Der Wächter am eigenen Kostal oder SMA. ``codes``: was dagegen spricht, auch als Funktion der Sekunde."""
    ab = []

    def fabrik(e, spr):
        k = S.fabrik(e, spr)
        k = S.VL.Vollladen(replace(k.r, sanft=None), replace(k.e, ohne_steuerung=True))

        def hindernisse(_w, wann):
            ab.append(wann)
            return list(codes(aus.sekunde) if callable(codes) else codes)
        k.hindernisse, k.hoechstens_w = hindernisse, lambda: hoechstens_w
        return k

    aus = _MitKnopf(fabrik, sprache)
    aus.knopf_s = knopf_s
    w = S.lauf(aus, {"minuten": minuten, "welt": welt})
    w.ab, w.kern = ab, aus
    return w


class AmWechselrichter(unittest.TestCase):
    """Z-218: Der Wächter lädt über den Kostal oder SMA."""

    def text(self, code, sprache="de"):
        return S.VL.VW.text(f"hindernis_{code}", sprache)

    def test_nichts_dagegen_er_laedt(self):
        w = am_wr()
        self.assertEqual(S.anlaesse(w)[0], "start")
        self.assertEqual([x[2] for x in w.spur if x[1] == "dienst" and x[3] == S.EINGRIFF][:1], ["input_boolean.turn_on"])
        self.assertEqual((S.schreib(w, S.MODUS)[0], S.schreib(w, S.ZIEL)[0]), ("Laden aus Netz", 100))

    def test_nicht_mit_mehr_als_belegt(self):
        self.assertEqual(S.schreib(am_wr(hoechstens_w=1500.0), S.LEISTUNG)[0], 1500)
        mehr = S.schreib(am_wr(hoechstens_w=99999.0), S.LEISTUNG)
        self.assertEqual(mehr, S.schreib(lauf(ohne=False), S.LEISTUNG))  # sonst wie am Fronius
        self.assertEqual(S.schreib(am_wr(hoechstens_w=None), S.LEISTUNG), mehr)

    def test_etwas_dagegen_er_erinnert_und_sagt_warum(self):
        for sprache in ("de", "en"):
            for codes in (["erster_lauf"], ["haekchen"], ["steuerung", "pruefzeit"]):
                with self.subTest(sprache=sprache, codes=codes):
                    w = am_wr(codes, sprache)
                    self.assertEqual((S.anlaesse(w), S.schreib(w, S.MODUS), S.schreib(w, S.MERKER)), (["erinnerung"], [], []))
                    self.assertTrue(S.meldung(w, "erinnerung").endswith(" ".join(self.text(c, sprache) for c in codes)))

    def test_ohne_steuerung_bleibt_der_alte_satz(self):
        for stufe in ("Aktiv", "Nur erinnern"):
            self.assertEqual(S.meldung(am_wr(["ohne"], stufe=stufe), "erinnerung"), S.meldung(lauf(stufe=stufe), "erinnerung"))

    def test_nur_erinnern(self):
        """Ohne das Häkchen steht es dabei, sonst nennt der Satz die zwei Wege."""
        self.assertIn(self.text("haekchen"), S.meldung(am_wr(["haekchen"], stufe="Nur erinnern"), "erinnerung"))
        for codes in ([], ["erster_lauf"], ["pruefzeit"]):
            text = S.meldung(am_wr(codes, stufe="Nur erinnern"), "erinnerung")
            self.assertIn("„Vollladen jetzt starten (dabeibleiben)“", text)
            self.assertIn("„Aktiv“", text)

    def test_wartet_kurz_auf_zellwerte(self):
        """Liest 2.0 zur Prüfzeit gerade das BMS-Log, kommen minutenlang keine Zellwerte."""
        w = am_wr(lambda s: ["zelle"] if s < 400 else [], minuten=9)
        self.assertEqual(S.anlaesse(w)[0], "start")
        self.assertGreaterEqual(w.spur[0][0], 400)
        w = am_wr(["zelle"], minuten=15)
        self.assertEqual(S.anlaesse(w), ["erinnerung"])
        self.assertGreaterEqual(w.spur[0][0], 700)  # Prüfzeit nach 120 s, dazu 10 Minuten
        self.assertLess(am_wr(["zelle", "erster_lauf"]).spur[0][0], 130)  # darauf zu warten hilft nicht

    def test_vorankuendigung_nur_wenn_er_dann_laedt(self):
        welt = {"eingaben": {"check_time": "18:31:00", "announce_hours": 3}}
        w = am_wr(**welt)
        self.assertEqual(S.anlaesse(w), ["vorschau"])
        self.assertIn("18:31", {f"{x:%H:%M}" for x in w.ab})  # gefragt ist, was zur Prüfzeit gilt, nicht jetzt
        self.assertEqual(S.anlaesse(am_wr(["erster_lauf"], **welt)), [])

    def test_knopf(self):
        """Er startet auch, wenn nichts fällig ist, die Stufe auf „Nur erinnern“ steht oder der Tag ausgesetzt ist."""
        for sprache, dabei in (("de", "Bleib dabei"), ("en", "Stay with it")):
            for welt in ({"zuletzt": 2}, {"stufe": "Nur erinnern", "zuletzt": 2}, {"stufe": "Aus"}, {"aussetzen": 86400}):
                with self.subTest(sprache=sprache, **welt):
                    w = am_wr(["erster_lauf"], sprache, knopf_s=10, minuten=1, **welt)
                    self.assertEqual((S.anlaesse(w)[:1], S.schreib(w, S.MODUS)[:1]), (["start"], ["Laden aus Netz"]))
                    self.assertIn(dabei, S.meldung(w, "start"))

    def test_knopf_dagegen(self):
        for welt, soll in (({}, []), ({"eingriff": "on"}, ["laeuft"]), ({"modus": "Entladen", "rate": 0}, ["modus"]),
                           ({"halten": "on"}, ["halten"]), ({"modus": "Entladen", "rate": 0, "sperre": "on"}, ["modus", "halten"])):
            with self.subTest(**welt):
                w = am_wr(["erster_lauf"], minuten=1, stufe="Aus", **welt)
                self.assertEqual(w.kern.kern.knopf_dagegen(w.kern.kw), soll)

    def test_knopf_wenn_inzwischen_etwas_dazwischenkam(self):
        w = am_wr(knopf_s=10, minuten=1, zuletzt=2, modus="Entladen", rate=0)
        self.assertEqual((S.anlaesse(w), S.schreib(w, S.MODUS)), ([], []))
        self.assertTrue([x for x in S.logs(w) if x.startswith("nicht gestartet: ")], S.logs(w))


class LadenHalten(unittest.TestCase):
    """Gemerkte Notstromreserve und Merker der Entladesperre: dieselben Entitäten wie bei Laden & Halten, keine eigene Option."""

    PFLICHT = {"st_soc": "sensor.soc", "st_steuermodus": "select.sm", "st_netz_laden": "number.nl", "lh_reserve": "number.res"}

    def rollen(self, **o):
        o = {**self.PFLICHT, **o}
        return VT.vollladen_rollen(o), HT.halten_rollen(o)

    def test_vorgabe_und_eigene_entitaet_wie_bei_laden_und_halten(self):
        for o in ({}, {"lh_vorher": "input_number.eigen", "st_merker": "input_boolean.eigen"}, {"lh_vorher": "", "st_merker": None}):
            with self.subTest(o):
                v, h = self.rollen(**o)
                self.assertEqual((v.halten, v.halten_vorher, v.halten_sperre), (h.halten, h.vorher, h.merker))
                self.assertTrue(v.halten_vorher.startswith("input_number.") and v.halten_sperre.startswith("input_boolean."), v)
        self.assertEqual(self.rollen()[0].halten_vorher, S.VORHER)
        self.assertEqual(self.rollen()[0].halten_sperre, S.SPERRE)

    def test_kern_beobachtet_sie(self):
        # In Home Assistant wacht das Warten nur bei beobachteten Entitäten auf (der Prüfstand fragt jede Sekunde)
        ids = VT.VL.Vollladen(self.rollen()[0]).beobachtet()
        self.assertTrue({S.HALTEN, S.VORHER, S.SPERRE, S.MODUS} <= set(ids), ids)

    def test_neue_wahl_baut_den_waechter_neu(self):
        def stand(**o):
            return VT.VollladenTreiber._stand(SimpleNamespace(entry=SimpleNamespace(options={**self.PFLICHT, **o})))

        self.assertEqual(stand(), stand())
        self.assertNotEqual(stand(), stand(lh_vorher="input_number.eigen"))
        self.assertNotEqual(stand(), stand(st_merker="input_boolean.eigen"))


class NachDemNeuladen(unittest.TestCase):
    """Kam das Häkchen mitten im Laden heraus, räumt der Wächter gleich auf, wenn er wieder läuft: Er fragt dann ``vollladen_wr``."""

    def test_fragt_nur_wenn_er_steuert(self):
        for wirksam, am_wr, gefragt in (("aktiv", True, 1), ("beobachten", True, 0), ("aktiv", False, 0)):
            with self.subTest(wirksam=wirksam, am_wr=am_wr):
                folge, voll = [], mock.Mock()
                voll.nach_dem_laden.side_effect = lambda r: folge.append(r)
                t = VT.VollladenTreiber.__new__(VT.VollladenTreiber)
                t.kern = SimpleNamespace(r="Rollen")
                with mock.patch.object(VT.AusloeserTreiber, "_beim_start", lambda _s, _h: folge.append("läuft")), \
                        mock.patch.multiple(VT.VollladenTreiber, wirksam=lambda _s: wirksam, _am_wr=lambda _s: voll if am_wr else None):
                    t._beim_start(None)
                self.assertEqual(folge, ["läuft"] + ["Rollen"] * gefragt)


class NurErinnernFuerDieKarte(unittest.TestCase):
    """``nur_erinnern`` gilt unabhängig von der Stufe: Auch bei „Aus“, ohne gebauten Ablauf, weiß die Karte vor „Aktiv“ Bescheid (Z-242)."""

    def treiber(self, typ, kern, voll=None, steuermodus=""):
        t = VT.VollladenTreiber.__new__(VT.VollladenTreiber)
        t.hass, t.entry = object(), SimpleNamespace(options={VT.CONF_WR_TYP: typ, "st_steuermodus": steuermodus})
        t._wr = lambda: SimpleNamespace(steuern=SimpleNamespace(voll=voll))
        t.kern = SimpleNamespace(e=SimpleNamespace(ohne_steuerung=VT.ohne_steuerung(t.hass, t.entry.options))) if kern else None
        return t

    def setUp(self):
        eintraege = {"select.eigen": SimpleNamespace(platform=VT.DOMAIN), "select.fremd": SimpleNamespace(platform="fronius_modbus")}
        p = mock.patch.object(VT, "er", SimpleNamespace(async_get=lambda _h: SimpleNamespace(async_get=eintraege.get)))
        p.start()
        self.addCleanup(p.stop)

    def test_aus_wie_an(self):
        laedt, noch_nicht = SimpleNamespace(laedt_selbst=True), SimpleNamespace(laedt_selbst=False)
        for typ, sm, voll, soll in ((None, "", None, False), ("kostal", "", None, True), ("sma", "", None, True), ("sungrow", "", None, True),
                                    ("kostal", "select.eigen", noch_nicht, True), ("kostal", "select.eigen", laedt, False), ("sma", "", laedt, False),
                                    ("sma", "select.fremd", None, False), ("sma", "select.fremd", laedt, False)):
            for kern in (False, True):
                with self.subTest(typ=typ, steuermodus=sm, laedt=voll is laedt, gebaut=kern):
                    self.assertIs(self.treiber(typ, kern, voll, sm).nur_erinnern, soll)

    def test_am_wechselrichter_nur_mit_ablauf(self):
        """Laden kann er erst, wenn der Ablauf läuft."""
        voll = SimpleNamespace(laedt_selbst=True)
        self.assertIsNone(self.treiber("kostal", False, voll)._am_wr())
        self.assertIs(self.treiber("kostal", True, voll)._am_wr(), voll)
        self.assertIsNone(self.treiber("sma", True, voll, "select.fremd")._am_wr())


class Geraetetest(unittest.TestCase):
    """Was den Gerätetest von Kostal und SMA sperrt: jede Funktion auf „Aktiv“, aber nicht die bloße Erinnerung."""

    def aktive(self, **treiber):
        return FK.aktive(SimpleNamespace(**{k: SimpleNamespace(**v) for k, v in treiber.items()}))

    def test_erinnerung_sperrt_nicht(self):
        attr = FK.FUNKTIONEN["fronius_akku_vollladen"][0]
        self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv", "nur_erinnern": True}}), [])
        self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv", "nur_erinnern": False}}), ["fronius_akku_vollladen"])

    def test_jede_andere_funktion_sperrt(self):
        for schluessel, (attr, _f) in FK.FUNKTIONEN.items():
            with self.subTest(schluessel):
                self.assertEqual(self.aktive(**{attr: {"stufe": "aktiv"}}), [schluessel])
                self.assertEqual(self.aktive(**{attr: {"stufe": "beobachten"}}), [])
        self.assertEqual(FK.aktive(None), [])


if __name__ == "__main__":
    unittest.main()
