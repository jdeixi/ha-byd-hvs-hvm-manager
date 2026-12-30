"""Spitzen kappen ohne Web-Zugang (Z-117): was der Treiber aus den Optionen macht, die Vorgaben aus 1.x, die zwei Hinweise und
„Alles zurücksetzen“. Den Ablauf selbst prüft dev/s1/spitzen_modbus_s1.py, mit Home Assistant dev/test_spitzen_modbus_ha.mjs.

    python3 -m unittest discover -s tests -p "test_spitzen_modbus.py" -v
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest import mock

from ablauf_teil2 import nur_neu
import test_ladestand_rollen as TL

# „zuruecksetzen“ und „preisladen“ lädt pruefung.py erst beim Aufruf
SM, AB, C, PR, ZK, FK, _ZR, PL = TL._module(  # noqa: SLF001
    "spitzen_modbus", "altbestand", "const", "pruefung", "zuruecksetzen_kern", "funktionen_kern", "zuruecksetzen", "preisladen") if TL.CF else [None] * 8
KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager"
AKTIV, BEOB, AUS = "aktiv", "beobachten", "aus"
WR, GRENZE, NETZ, MERKER = "select.wr", "number.entladegrenze", "sensor.netz", "input_text.akku_spitzen_modbus_merker"
VOLL = {"st_steuermodus": WR, "kh_entladegrenze": GRENZE, "sp_netzleistung": NETZ}
GESPERRT = '{"s":"an","m":"r","t":1000}'


@nur_neu
class Optionen(unittest.TestCase):
    def test_nimmt_die_angaben_der_anderen(self) -> None:
        r = SM.spitzen_modbus_rollen(VOLL)
        self.assertEqual((r.steuermodus, r.entladegrenze, r.netzleistung, r.merker, r.stufe),
                         (WR, GRENZE, NETZ, MERKER, "input_select.akku_lastspitzen"))
        eigen = SM.spitzen_modbus_rollen({**VOLL, "sm_entladegrenze": "number.x", "sm_netzleistung": "sensor.x"})
        self.assertEqual((eigen.entladegrenze, eigen.netzleistung), ("number.x", "sensor.x"))

    def test_ohne_pflicht_kein_ablauf(self) -> None:
        for fehlt in VOLL:
            self.assertIsNone(SM.spitzen_modbus_rollen({k: v for k, v in VOLL.items() if k != fehlt}), fehlt)

    def test_notstrom_listen(self) -> None:
        o = {**VOLL, "lh_backup": ["binary_sensor.a"], "lh_netzstatus": ["sensor.a"]}
        r = SM.spitzen_modbus_rollen(o)
        self.assertEqual((r.backup, r.netzstatus), (("binary_sensor.a",), ("sensor.a",)))
        self.assertEqual(SM.spitzen_modbus_rollen({**o, "sm_backup": ["binary_sensor.b"]}).backup, ("binary_sensor.b",))

    def test_einstellungen(self) -> None:
        e = SM.spitzen_modbus_einstellungen({}, "de")
        self.assertEqual((e.ein, e.vorrat, e.freigabe, e.opt_auto, e.opt_grenze, e.opt_sperren, e.skript),
                         (False, 20, 12800, "auto", "discharge_limit", "block_discharging", None))
        e = SM.spitzen_modbus_einstellungen({"sm_ein": True, "sm_vorrat": 30, "kh_freigabe": 9000, "kh_opt_grenze": "limit",
                                             "steuerung_skript": "script.x"}, "de-AT")
        self.assertEqual((e.ein, e.vorrat, e.freigabe, e.opt_grenze, e.skript), (True, 30, 9000, "limit", "script.x"))

    def test_schalter_ist_nie_offen(self) -> None:
        """Im Kern heißt None „wie im Helfer der Karte“ (nur für den Vergleich mit 1.x). Aus dem Dialog kommt immer Ja oder Nein –
        sonst liefe die Funktion, weil im Helfer noch „kd“ steht, obwohl hier kein Häkchen ist."""
        for wert in (None, "", "on", 1, False):
            self.assertIs(SM.spitzen_modbus_einstellungen({"sm_ein": wert}, "de").ein, False, wert)
        self.assertIsNotNone(SM.spitzen_modbus_einstellungen({}, "de").vorrat)

    def test_skript(self) -> None:
        self.assertEqual(SM.skript({"steuerung_skript": "script.x"}), "script.x")
        self.assertEqual(SM.skript({"steuerung_skript": "script.x", "sm_skript": "script.y"}), "script.y")
        self.assertIsNone(SM.skript({"steuerung_skript": "script.x", "sm_skript": ""}), "bewusst geleert bleibt leer")

    def test_merker(self) -> None:
        self.assertEqual((SM.merker({}), SM.merker({"st_spitzen": "input_text.x"})), (MERKER, "input_text.x"))

    def test_jede_option_baut_neu(self) -> None:
        """Was die Rollen und Einstellungen liest, steht in ``_stand`` – sonst wirkte eine Änderung erst nach einem Neustart."""
        t = SM.SpitzenModbusTreiber.__new__(SM.SpitzenModbusTreiber)

        def stand(o: dict[str, Any]) -> tuple:
            t.entry = SimpleNamespace(options=o)
            return t._stand()  # noqa: SLF001
        for opt in ("sm_ein", "sm_vorrat", "sm_freigabe", "sm_skript", "sm_backup", "sm_netzstatus", "sm_netzleistung", "sm_leistung",
                    "sm_entladegrenze", "sm_opt_grenze", "st_spitzen", "st_soc", "st_steuermodus", "st_opt_sperren", "st_opt_auto",
                    "steuerung_skript", "kh_entladegrenze", "kh_freigabe", "kh_opt_grenze", "sp_netzleistung", "lh_backup",
                    "lh_netzstatus", "nz_stufe_k", "nz_werte_k", "sp_monate", "spitzen_modbus_stufe"):
            self.assertNotEqual(stand({}), stand({opt: "x"}), opt)


@nur_neu
class Uebernahme(unittest.TestCase):
    WERTE = "input_text.akku_lastspitzen_werte"

    def test_schalter_und_vorrat_aus_dem_helfer(self) -> None:
        for text, soll in (('{"kd":1,"s":25,"p":4}', {"sm_ein": True, "sm_vorrat": 25}), ('{"kd":0,"s":60}', {"sm_vorrat": 50}),
                           ('{"s":3}', {"sm_vorrat": 10}), ('{"kd":1}', {"sm_ein": True}), ("", {}), ("unknown", {}), ("kaputt", {}), (None, {})):
            self.assertEqual(AB.spitzen_modbus_schalter(TL._hass(zustaende={self.WERTE: text} if text is not None else {}), None), soll, text)

    def test_vorgaben_aus_der_automation(self) -> None:
        a = TL._auto("automation.kd", "fronius_akku_spitzen_modbus.yaml", grid_power_entity=NETZ, discharge_limit_entity=GRENZE,
                     values_entity="input_text.werte", backup_entities=["binary_sensor.a"],
                     release_actions=[{"action": "script.reset"}])
        v = AB.spitzen_modbus_vorgaben(TL._hass(a, zustaende={"input_text.werte": '{"kd":1,"s":30}'}))
        for opt, wert in (("sm_ein", True), ("sm_vorrat", 30), ("sm_skript", "script.reset")):
            self.assertEqual(v.get(opt), wert, opt)
        self.assertIn(GRENZE, v.values())
        self.assertIn(NETZ, v.values())
        self.assertEqual(AB.spitzen_modbus_vorgaben(TL._hass()), {})

    def test_eingaben_gibt_es_im_blueprint(self) -> None:
        for opt in C.SPITZEN_MODBUS_BP_EINGABEN.values():
            self.assertTrue(any(opt in t for t in (C.SPITZEN_MODBUS_ROLLEN, C.SPITZEN_MODBUS_LISTEN, C.SPITZEN_MODBUS_EINSTELLUNGEN,
                                                   C.SPITZEN_MODBUS_TEXTE)), opt)

    def test_nur_der_blueprint_sperrt(self) -> None:
        """Die Akku-Steuerung von 1.x nennt den Merker auch, sie liest ihn nur: Sie darf „Aktiv“ hier nicht verhindern."""
        gefragt: list[Any] = []
        with mock.patch.object(AB, "_alte_bp", lambda _h, namen, merkmale, _t: gefragt.append((namen, merkmale)) or []):
            self.assertEqual(AB.alte_spitzen_modbus(None, {}), [])
        self.assertEqual(gefragt, [(("fronius_akku_spitzen_modbus.yaml", "fronius_akku_spitzen_modbus_en.yaml"), ())])


@nur_neu
class Hinweise(unittest.TestCase):
    ZU = {WR: "block_discharging", MERKER: GESPERRT, "input_select.akku_modus": "Automatik"}

    def _haengt(self, zustaende: dict[str, str], alte: list[str] | None = (), stufe: str = AUS) -> bool:
        h = TL._hass(optionen={**VOLL, C.CONF_SPITZEN_MODBUS_STUFE: stufe}, zustaende=zustaende)
        h.config_entries.async_entries(None)[0].runtime_data = None
        h.config_entries.async_entries(None)[0].entry_id = "e"
        with (mock.patch.object(PR.altbestand, "alte_spitzen_modbus", lambda _h, _o: None if alte is None else list(alte)),
              mock.patch.dict(sys.modules, {PL.__name__: PL}), mock.patch.object(PL, "merker_id", lambda _h, _e: None)):
            return PR.spitzen_modbus_haengt(h)

    def test_haengt(self) -> None:
        for stufe in (AUS, BEOB):
            self.assertTrue(self._haengt(self.ZU, stufe=stufe))
        self.assertTrue(self._haengt({**self.ZU, WR: "discharge_limit"}))

    def test_haengt_nicht(self) -> None:
        self.assertFalse(self._haengt(self.ZU, stufe=AKTIV), "2.0 löst selbst")
        self.assertFalse(self._haengt(self.ZU, alte=["automation.kd"]), "die alte Automation löst")
        self.assertFalse(self._haengt(self.ZU, alte=None), "nicht prüfbar")
        for zusatz in ({WR: "auto"}, {WR: "unavailable"}, {MERKER: ""}, {MERKER: '{"s":"aus","t":1}'}, {MERKER: "unavailable"},
                       {"input_select.akku_modus": "Laden aus Netz"}, {"input_boolean.akku_halten_sperre_eingriff": "on"}):
            self.assertFalse(self._haengt({**self.ZU, **zusatz}), zusatz)
        self.assertFalse(self._haengt({**self.ZU, WR: "discharge_limit", "input_boolean.akku_kalibrierhilfe_eingriff": "on"}),
                         "die Begrenzung gehört der Kalibrierhilfe")

    def test_doppelt(self) -> None:
        with mock.patch.object(PR.altbestand, "alte_spitzen_modbus", lambda _h, _o: ["automation.kd"]):
            for stufe, soll in ((AKTIV, ("automation.kd",)), (BEOB, ()), (AUS, ())):
                self.assertEqual(PR.spitzen_modbus_doppelt(TL._hass(optionen={C.CONF_SPITZEN_MODBUS_STUFE: stufe})), soll)

    def test_texte_sagen_wie_sie_heisst(self) -> None:
        """Dialog, Menü, Meldungen und Hinweise nennen die Funktion gleich; der Hinweis nennt das Häkchen, wie es im Dialog steht."""
        for sprache, name in (("de", "Spitzen kappen ohne Web-Zugang"), ("en", "Cap peaks without web access")):
            d = json.loads((KOMPONENTE / "translations" / f"{sprache}.json").read_text(encoding="utf-8"))
            s = d["options"]["step"]
            self.assertEqual((s["spitzen_modbus"]["title"], s["meldungen"]["data"]["meldeziel_spitzen_modbus"]), (name, name))
            self.assertTrue(s["init"]["menu_options"]["spitzen_modbus"].startswith(name))
            for art in ("doppelt", "haengt"):
                self.assertIn(name, d["issues"][f"spitzen_modbus_{art}"]["title"])
            self.assertIn(s["spitzen_modbus"]["data"]["sm_ein"], d["issues"]["spitzen_modbus_haengt"]["description"])


@nur_neu
class Zuruecksetzen(unittest.TestCase):
    R = dict(modus="m", halten="h", vorher="v", st_merker="st", ls_merker="ls", steuermodus="wr", kalib="kh", sm_merker="sm",
             stufen={"peaks": "s"})

    def _z(self, **z: str) -> Any:
        return {"m": "Automatik", "wr": "block_discharging", "sm": GESPERRT, "s": "Aus", **z}.get

    def test_steht(self) -> None:
        r = ZK.Rollen(**self.R)
        for z, soll in (({}, True), ({"wr": "discharge_limit"}, True), ({"wr": "unavailable"}, True), ({"m": "unavailable"}, True),
                        ({"wr": "auto"}, False), ({"sm": ""}, False), ({"st": "on"}, False), ({"kh": "on"}, True),
                        ({"wr": "discharge_limit", "kh": "on"}, False), ({"wr": "discharge_limit", "st": "on"}, True),
                        ({"m": "Entladen"}, False)):
            self.assertIs(ZK.sm_steht(self._z(**z), r), soll, z)
        self.assertFalse(ZK.sm_steht(self._z(), ZK.Rollen(**{**self.R, "sm_merker": None})))
        self.assertFalse(ZK.sm_steht(self._z(), ZK.Rollen(**self.R, trocken=True)), "trocken stellt 2.0 nichts")

    def test_laeuft_und_erklaert_den_wechselrichter(self) -> None:
        r = ZK.Rollen(**self.R)
        self.assertIn("peaks", ZK.laeuft(self._z(), r))
        self.assertFalse(ZK.wr_weicht_ab(self._z(), r))
        self.assertNotIn("peaks", ZK.laeuft(self._z(sm=""), r))
        self.assertTrue(ZK.wr_weicht_ab(self._z(sm=""), r), "ohne ihren Merker erklärt sie die Sperre nicht")

    def test_merker_erst_leeren_wenn_frei(self) -> None:
        r = ZK.Rollen(**self.R)
        frei = {"wr": "auto"}
        self.assertTrue(ZK.sm_frei(self._z(**frei), r, 1150))
        self.assertFalse(ZK.sm_frei(self._z(**frei), r, 1149), "ein Befehl kann noch unterwegs sein")
        self.assertFalse(ZK.sm_frei(self._z(**frei), r, 900))
        for wr in ("block_discharging", "discharge_limit", "unavailable", "unknown", ""):
            self.assertFalse(ZK.sm_frei(self._z(wr=wr), r, 5000), wr)
        self.assertFalse(ZK.sm_frei(self._z(**frei, sm='{"s":"aus","t":1000}'), r, 5000))

    def test_opt_spitzen_steht_in_beiden(self) -> None:
        text = (KOMPONENTE / "zuruecksetzen.py").read_text(encoding="utf-8")
        self.assertRegex(text, r'sm_merker=_rolle\(o, "st_spitzen"\), opt_spitzen=')


@nur_neu
class Karte(unittest.TestCase):
    def test_funktionen_stand(self) -> None:
        self.assertEqual(FK.einstellungen("fronius_akku_spitzen_modbus", {}), {"vorrat": 20, "ein": False})
        self.assertEqual(FK.einstellungen("fronius_akku_spitzen_modbus", {"sm_ein": True, "sm_vorrat": 35}), {"vorrat": 35, "ein": True})

    def test_jede_stelle_kennt_sie(self) -> None:
        """Wer eine Funktion einhängt, vergisst leicht eine Stelle."""
        init = (KOMPONENTE / "__init__.py").read_text(encoding="utf-8")
        for stelle in ("spitzen_modbus.async_start()", "spitzen_modbus.async_stop()", "spitzen_modbus.apply()", "spitzen_modbus=spitzen_modbus"):
            self.assertEqual(len(re.findall(re.escape(stelle), init)), 1, stelle)
        self.assertIn("rt.spitzen_modbus.diagnose()", (KOMPONENTE / "diagnostics.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
