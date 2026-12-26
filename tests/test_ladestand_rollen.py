"""Welchen Ladestand Vollladen und Ausgleichs-Halten lesen (Z-173): einen eigenen oder, wenn keiner eingetragen ist, den der
Akku-Steuerung. Ohne Home Assistant; mit ihm prüfen es dev/test_vollladen_ha.mjs und dev/test_ausgleich_ha.mjs.

    python3 -m unittest discover -s tests -p "test_ladestand_rollen.py" -v
"""

from __future__ import annotations

import asyncio
import importlib
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest import mock

from ablauf_teil2 import GK, nur_neu
import test_sprache_geraetetest as TG  # Dialog mit nachgestelltem Home Assistant

CF = TG.CF
BMS, WR, EIGEN = "sensor.byd_state_of_charge", "sensor.wr_ladestand", "sensor.mein_ladestand"


def _module(*namen: str) -> list[Any]:
    finder, paket = TG._Finder(), GK.__name__.partition(".")[0]  # noqa: SLF001
    with mock.patch.dict(sys.modules), mock.patch.object(sys, "meta_path", [finder, *sys.meta_path]):
        for name in [n for n in sys.modules if n.partition(".")[0] in ("homeassistant", "voluptuous")]:
            del sys.modules[name]
        return [importlib.import_module(f"{paket}.{n}") for n in namen]


VT, AT, AB, PR, AR, C = _module("vollladen", "ausgleich", "altbestand", "pruefung", "aufraeumen", "const") if CF else [None] * 6
RESERVE = {"lh_reserve": "number.reserve"}


def _auto(eid: str, datei: str, **eingaben: Any) -> Any:
    return SimpleNamespace(entity_id=eid, referenced_blueprint=f"jdeixi/{datei}",
                           raw_blueprint_inputs={"use_blueprint": {"path": f"jdeixi/{datei}", "input": eingaben}})


def _hass(*automationen: Any, optionen: dict[str, Any] | None = None, zustaende: dict[str, str] | None = None) -> Any:
    eintrag = SimpleNamespace(disabled_by=None, options=optionen or {})
    return SimpleNamespace(
        data={"automation": SimpleNamespace(entities=list(automationen))}, config=SimpleNamespace(language="de"),
        config_entries=SimpleNamespace(async_entries=lambda _d: [eintrag]),
        states=SimpleNamespace(get=lambda e: SimpleNamespace(state=z) if (z := (zustaende or {}).get(e)) is not None else None))


@nur_neu
class Rollen(unittest.TestCase):
    def test_leer_heisst_wie_die_steuerung(self) -> None:
        for optionen, soll in (({}, BMS), ({"st_soc": WR}, WR), ({"st_soc": ""}, BMS), ({"st_soc": WR, "vl_soc": BMS, "ag_soc": EIGEN}, None),
                               ({"vl_soc": "", "ag_soc": None, "st_soc": WR}, WR)):
            with self.subTest(optionen):
                v, a = VT.vollladen_rollen(optionen), AT.ausgleich_rollen({**RESERVE, **optionen})
                self.assertEqual((v.soc, a.soc), (soll, soll) if soll else (BMS, EIGEN))

    def test_ohne_eigenen_ladestand_bleibt_das_vollladen_wie_vorher(self) -> None:
        """Wer von einer älteren Vorabversion kommt, hat keinen: Alle anderen Rollen hängen nicht davon ab."""
        for o in ({}, {"st_soc": WR}, {"vl_stufe": "input_select.x", "st_ziel": "input_number.y"}):
            with self.subTest(o):
                r = VT.vollladen_rollen(o)
                self.assertIsNotNone(r)
                self.assertEqual({k: x for k, x in vars(VT.vollladen_rollen({**o, "vl_soc": EIGEN})).items() if k != "soc"},
                                 {k: x for k, x in vars(r).items() if k != "soc"})

    def test_neue_wahl_baut_neu(self) -> None:
        for treiber, opt in ((VT.VollladenTreiber, "vl_soc"), (AT.AusgleichTreiber, "ag_soc")):
            def stand(**o: Any) -> Any:
                return treiber._stand(SimpleNamespace(entry=SimpleNamespace(options=o)))  # noqa: B023, SLF001

            with self.subTest(opt):
                self.assertEqual(stand(), stand())
                self.assertNotEqual(stand(), stand(st_soc=WR))
                self.assertNotEqual(stand(), stand(**{opt: EIGEN}))


@nur_neu
class Dialog(unittest.TestCase):
    """Gespeichert wird ein eigener Ladestand nur, wenn er von dem der Steuerung abweicht."""

    def speichern(self, schritt: str, optionen: dict[str, Any], **felder: Any) -> dict[str, Any]:
        flow = CF.FroniusBatteryManagerOptionsFlow.__new__(CF.FroniusBatteryManagerOptionsFlow)
        flow.hass = _hass()
        flow._entry = SimpleNamespace(options=optionen, data={}, entry_id="x")  # noqa: SLF001
        flow.async_create_entry = lambda **kw: kw
        flow.async_show_form = lambda **kw: self.fail(kw.get("errors"))
        stufe = {"vollladen": "vollladen_stufe", "ausgleich": "ausgleich_stufe"}[schritt]
        with mock.patch.dict(sys.modules, {m.__name__: m for m in (VT, AT)}):  # der Dialog holt sie erst, wenn er sie braucht
            return asyncio.run(getattr(flow, f"async_step_{schritt}")({stufe: "aktiv", "entitaeten": felder}))["data"]

    def test_gleich_wird_nicht_gespeichert(self) -> None:
        for schritt, opt in (("vollladen", "vl_soc"), ("ausgleich", "ag_soc")):
            for optionen, feld, soll in (({}, BMS, None), ({}, WR, WR), ({"st_soc": WR}, WR, None), ({"st_soc": WR}, BMS, BMS),
                                         ({"st_soc": WR}, "", None), ({"st_soc": WR, opt: WR}, WR, None),
                                         ({"st_soc": WR, opt: BMS}, BMS, BMS), ({"st_soc": WR, opt: BMS}, "", None)):
                with self.subTest(schritt=schritt, optionen=optionen, feld=feld):
                    neu = self.speichern(schritt, {**RESERVE, **optionen}, **({opt: feld} if feld else {}))
                    self.assertEqual(neu.get(opt), soll)
                    self.assertEqual(neu.get("st_soc"), optionen.get("st_soc"))


@nur_neu
class AlteAutomation(unittest.TestCase):
    """Umzug von 1.x: Der Vollladen-Wächter dort liest ohne eigene Wahl den Ladestand des BMS."""

    def test_vorgabe_aus_der_alten(self) -> None:
        for datei in AB.VOLLLADEN_BLUEPRINTS:
            self.assertEqual(AB.vollladen_vorgaben(_hass(_auto("automation.x", datei, soc_entity=EIGEN)))["vl_soc"], EIGEN)
            self.assertEqual(AB.vollladen_vorgaben(_hass(_auto("automation.x", datei, check_time="02:00:00"))),
                             {"vl_soc": BMS, "vl_pruefzeit": "02:00:00"})
        self.assertEqual(AB.vollladen_vorgaben(_hass()), {})

    def urteil(self, optionen: dict[str, Any], **eingaben: Any) -> str:
        alt = _auto("automation.x", "fronius_akku_vollladen.yaml", **eingaben)
        return AB._eingaben_urteil(_hass(alt), "vollladen", optionen, {}, alt)[0]  # noqa: SLF001

    def test_aufraeum_liste(self) -> None:
        # nichts geht verloren, wenn 2.0 ohnehin denselben Ladestand liest – der Dialog speichert ihn dann nie
        self.assertEqual(self.urteil({}, soc_entity=BMS), AR.WEG)
        self.assertEqual(self.urteil({}), AR.WEG)
        self.assertEqual(self.urteil({"st_soc": WR}, soc_entity=WR), AR.WEG)
        self.assertEqual(self.urteil({"st_soc": WR, "vl_soc": BMS}), AR.WEG)
        # die alte liest das BMS, 2.0 noch den Wechselrichter: Speichern im Dialog übernimmt es
        self.assertEqual(self.urteil({"st_soc": WR}), AR.SPEICHERN)
        self.assertEqual(self.urteil({"st_soc": WR, "vl_soc": EIGEN}), AR.ANDERS)


@nur_neu
class Hinweis(unittest.TestCase):
    """„Zwei verschiedene Ladestand-Sensoren“: nur mit „Ziel selbst suchen“, und nur, wenn 2.0 beide Funktionen führt."""

    AN = {"ausgleich_stufe": "aktiv", "halten_stufe": "aktiv", "ag_suche": True, "st_soc": WR, "ag_soc": BMS}

    def hinweis(self, karte: str | None = None, **o: Any) -> tuple[str, ...]:
        return PR.ausgleich_sensor(_hass(optionen={**self.AN, **o}, zustaende={"input_text.akku_ausgleich_werte": karte} if karte else {}))

    def test_namen_der_optionen(self) -> None:
        self.assertLessEqual({k for k in self.AN if k.endswith("_stufe")}, {C.CONF_AUSGLEICH_STUFE, C.CONF_HALTEN_STUFE})
        self.assertEqual(C.AUSGLEICH_SUCHE, "ag_suche")

    def test_verschieden(self) -> None:
        self.assertEqual(self.hinweis(), (BMS, WR))
        self.assertEqual(self.hinweis(st_soc=None, ag_soc=EIGEN), (EIGEN, BMS))
        self.assertEqual(self.hinweis(ausgleich_stufe="beobachten"), (BMS, WR))

    def test_gleich(self) -> None:
        for o in ({"ag_soc": WR}, {"ag_soc": None}, {"ag_soc": ""}, {"st_soc": None}, {"st_soc": BMS}):
            with self.subTest(o):
                self.assertEqual(self.hinweis(**o), ())

    def test_funktion_aus(self) -> None:
        for o in ({"ausgleich_stufe": "aus"}, {"ausgleich_stufe": None}, {"halten_stufe": "aus"}, {"halten_stufe": None}):
            with self.subTest(o):
                self.assertEqual(self.hinweis(**o), ())

    def test_schalter_der_karte_geht_vor(self) -> None:
        for karte, option, an in (('{"a":0}', True, False), ('{"a":"off"}', True, False), ('{"a":1}', False, True), ('{"a":"on"}', None, True),
                                  ('{"f":70}', True, True), ('{"f":70}', False, False), ("unknown", True, True), ("{kaputt", True, True),
                                  ("{kaputt", False, False), (None, False, False)):
            with self.subTest(karte=karte, option=option):
                self.assertEqual(bool(self.hinweis(karte, ag_suche=option)), an)

    def test_in_der_diagnose_ohne_namen(self) -> None:
        b = PR.Befund(True, True, 1, 1, 5, 5, (), True, None, ausgleich_sensor=(BMS, WR))
        self.assertIs(b.as_dict()["ausgleich_sensor"], True)
        self.assertEqual(PR.hinweise(b), {PR.AUSGLEICH_SENSOR})
        self.assertIn(PR.AUSGLEICH_SENSOR, PR.HINWEISE)


if __name__ == "__main__":
    unittest.main()
