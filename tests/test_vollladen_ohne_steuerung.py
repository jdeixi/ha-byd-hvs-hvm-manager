"""Vollladen mit Kostal, SMA oder Sungrow (Z-132, nur 2.0, darum ohne Blueprint-Vergleich).

2.0 schreibt dort nichts an den Wechselrichter. Stellte der Wächter bei „Aktiv“ den Akku-Modus um und meldete „Lädt jetzt
aus dem Netz“, lüde trotzdem niemand. Darum erinnert er dann nur.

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
