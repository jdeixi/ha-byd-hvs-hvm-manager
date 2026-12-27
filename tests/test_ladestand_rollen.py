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
    """Gespeichert wird ein eigener Ladestand nur, wenn er von dem der Steuerung abweicht. Die alte Automation (oder was
    beim Umzug gemerkt wurde) schlägt ihren nur vor, bis der Dialog in 2.0 das erste Mal gespeichert ist."""

    FALL = (("vollladen", "vl_soc", "fronius_akku_vollladen.yaml"), ("ausgleich", "ag_soc", "fronius_akku_ausgleich.yaml"))

    def _flow(self, optionen: dict[str, Any], alte: tuple[Any, ...], gemerkt: dict[str, Any] | None) -> Any:
        flow = CF.FroniusBatteryManagerOptionsFlow.__new__(CF.FroniusBatteryManagerOptionsFlow)
        flow.hass = _hass(*alte, zustaende={BMS: "57", WR: "58"})
        flow._entry = SimpleNamespace(options=optionen, data={CF.umzug.VORGABEN: gemerkt or {}}, entry_id="x")  # noqa: SLF001
        flow.async_create_entry = lambda **kw: kw
        return flow

    def _schritt(self, flow: Any, schritt: str, eingabe: dict[str, Any] | None) -> Any:
        with mock.patch.dict(sys.modules, {m.__name__: m for m in (VT, AT)}):  # der Dialog holt sie erst, wenn er sie braucht
            return asyncio.run(getattr(flow, f"async_step_{schritt}")(eingabe))

    def speichern(self, schritt: str, optionen: dict[str, Any], *alte: Any, gemerkt: dict[str, Any] | None = None,
                  **felder: Any) -> dict[str, Any]:
        flow = self._flow(optionen, alte, gemerkt)
        flow.async_show_form = lambda **kw: self.fail(kw.get("errors"))
        return self._schritt(flow, schritt, {f"{schritt}_stufe": "aktiv", "entitaeten": felder})["data"]

    def zeigt(self, schritt: str, optionen: dict[str, Any], *alte: Any, gemerkt: dict[str, Any] | None = None) -> dict[str, Any]:
        """Was beim Öffnen in den Feldern steht."""
        flow = self._flow(optionen, alte, gemerkt)
        flow.async_show_form = lambda **kw: None
        with mock.patch.object(CF, f"_{schritt}_schema") as schema, mock.patch.object(CF.altbestand, f"alte_{schritt}", return_value=[]):
            self._schritt(flow, schritt, None)
        o, vorgaben = schema.call_args.args[:2]
        eigen = {"vollladen": VT, "ausgleich": AT}[schritt].vorgabe_eigen
        return {opt: o.get(opt, vorgaben.get(opt, eigen(opt, o) if opt.endswith("_soc") else None))
                for opt in ("vl_soc", "ag_soc", "vl_kapazitaet") if opt.startswith(schritt[0]) or schritt == "ausgleich" and opt == "ag_soc"}

    def test_oeffnen_und_speichern_dreht_nichts_um(self) -> None:
        """Zweimal öffnen und speichern: Wer den Ladestand der Steuerung will, behält ihn, auch wenn die alte Automation
        (oder das Gemerkte) einen anderen nennt."""
        for schritt, opt, datei in self.FALL:
            alt = _auto("automation.alt", datei, soc_entity=BMS)
            for alte, gemerkt in (((alt,), None), ((), {schritt: {opt: BMS}})):
                for start in ({opt: WR}, {}):  # b21 speicherte ihn beim Ausgleichs-Halten immer, beim Vollladen nie
                    o = {**RESERVE, "st_soc": WR, f"{schritt}_stufe": "aktiv", **start}
                    for _ in range(2):
                        with self.subTest(schritt=schritt, gemerkt=bool(gemerkt), start=start):
                            feld = self.zeigt(schritt, o, *alte, gemerkt=gemerkt)[opt]
                            self.assertEqual(feld, WR)
                            o = self.speichern(schritt, o, *alte, gemerkt=gemerkt, **{opt: feld})
                            self.assertNotIn(opt, o)
                with self.subTest("geleert", schritt=schritt, gemerkt=bool(gemerkt)):
                    o = self.speichern(schritt, {**RESERVE, "st_soc": WR, opt: BMS}, *alte, gemerkt=gemerkt)
                    self.assertEqual(self.zeigt(schritt, o, *alte, gemerkt=gemerkt)[opt], WR)

    def test_vorschlag_beim_ersten_mal(self) -> None:
        for schritt, opt, datei in self.FALL:
            alt = _auto("automation.alt", datei, soc_entity=BMS)
            with self.subTest(schritt):
                o = {**RESERVE, "st_soc": WR}
                self.assertEqual(self.zeigt(schritt, o, alt)[opt], BMS)
                o = self.speichern(schritt, o, alt, **{opt: BMS})
                self.assertEqual((o[opt], self.zeigt(schritt, o, alt)[opt]), (BMS, BMS))

    def test_vor_der_steuerung_eingerichtet(self) -> None:
        """Die Akku-Steuerung kommt erst danach und nimmt den Wechselrichter: Der Ladestand der alten Automation bleibt."""
        for schritt, opt, datei in self.FALL:
            alt = _auto("automation.alt", datei, soc_entity=BMS)
            with self.subTest(schritt):
                o = {**RESERVE}
                for _ in range(2):  # auch wenn man den Dialog davor noch einmal speichert
                    o = self.speichern(schritt, o, alt, **{opt: self.zeigt(schritt, o, alt)[opt]})
                self.assertEqual(self.zeigt(schritt, {**o, "st_soc": WR}, alt)[opt], BMS)
                self.assertNotIn(opt, self.speichern(schritt, {**RESERVE}, **{opt: BMS}))  # ohne alte Automation folgt er

    def test_geleert_bleibt_nach_einem_fehler_leer(self) -> None:
        """Ausgleichs-Halten ohne Notstromreserve: Der Dialog kommt mit „Eine Entität fehlt“ wieder, das geleerte Feld bleibt leer."""
        alt = _auto("automation.alt", "fronius_akku_ausgleich.yaml", soc_entity=BMS)
        for o in ({"st_soc": WR}, {"st_soc": WR, "ag_soc": BMS, "ausgleich_stufe": "aus"}):
            with self.subTest(o), mock.patch.object(CF, "_ausgleich_schema") as schema, mock.patch.object(CF.altbestand, "alte_ausgleich", return_value=[]):
                flow = self._flow(o, (alt,), None)
                flow.async_show_form = lambda **kw: kw["errors"]
                fehler = self._schritt(flow, "ausgleich", {"ausgleich_stufe": "aktiv", "entitaeten": {"ag_stufe": "input_select.x"}})
                self.assertEqual(fehler, {"base": "ausgleich_unvollstaendig"})
                gezeigt, vorgaben = schema.call_args.args[:2]
                self.assertIsNone(gezeigt.get("ag_soc", vorgaben.get("ag_soc")))
                self.assertEqual(gezeigt["ag_stufe"], "input_select.x")

    def test_nicht_verfuegbare_alte_verdeckt_nichts(self) -> None:
        """Die Blueprint-Datei fehlt, die alte Automation steht noch da: Der Dialog zeigt, was beim Umzug gemerkt wurde."""
        alt = SimpleNamespace(entity_id="automation.alt", referenced_blueprint="jdeixi/fronius_akku_vollladen.yaml", raw_blueprint_inputs=None)
        gemerkt = {"vollladen": {"vl_kapazitaet": 7.7, "vl_soc": EIGEN}}
        self.assertEqual(self.zeigt("vollladen", {"st_soc": WR}, alt, gemerkt=gemerkt), {"vl_soc": EIGEN, "vl_kapazitaet": 7.7})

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
            ohne = _auto("automation.x", datei, check_time="02:00:00")
            self.assertEqual(AB.vollladen_vorgaben(_hass(ohne, zustaende={BMS: "57"})), {"vl_soc": BMS, "vl_pruefzeit": "02:00:00"})
            self.assertEqual(AB.vollladen_vorgaben(_hass(ohne)), {"vl_pruefzeit": "02:00:00"})  # den Sensor gibt es hier nicht
        self.assertEqual(AB.vollladen_vorgaben(_hass()), {})

    def urteil(self, optionen: dict[str, Any], gemerkt: dict[str, Any] | None = None, /, **eingaben: Any) -> str:
        alt = _auto("automation.x", "fronius_akku_vollladen.yaml", **eingaben)
        return AB._eingaben_urteil(_hass(alt, zustaende={BMS: "57"}), "vollladen", optionen, gemerkt or {}, alt)[0]  # noqa: SLF001

    def test_aufraeum_liste(self) -> None:
        da = {"vollladen_stufe": "aktiv"}  # der Dialog wurde in 2.0 schon gespeichert
        # nichts geht verloren, wenn 2.0 ohnehin denselben Ladestand liest – der Dialog speichert ihn dann nie
        for o in ({"st_soc": WR}, {"st_soc": WR, **da}):
            self.assertEqual(self.urteil(o, soc_entity=WR), AR.WEG)
            self.assertEqual(self.urteil({**o, "vl_soc": BMS}), AR.WEG)
            self.assertEqual(self.urteil({**o, "vl_soc": EIGEN}), AR.ANDERS)
        self.assertEqual(self.urteil(da), AR.WEG)
        # die alte liest das BMS, 2.0 den Wechselrichter: Beim ersten Speichern übernimmt der Dialog es, danach nicht mehr
        self.assertEqual(self.urteil({"st_soc": WR}), AR.SPEICHERN)
        self.assertEqual(self.urteil({"st_soc": WR, **da}), AR.ANDERS)
        self.assertEqual(self.urteil({"st_soc": WR, **da}, {"vollladen": {"vl_soc": BMS}}), AR.ANDERS)
        # die Steuerung ist noch nicht eingerichtet: erst speichern, dann bleibt er auch, wenn man dort einen anderen wählt
        self.assertEqual(self.urteil({}, soc_entity=BMS), AR.SPEICHERN)
        self.assertEqual(self.urteil({}, {"vollladen": {"vl_soc": BMS}}), AR.WEG)
        # beim Umzug wurde ein anderer gemerkt: Ohne die alte zeigte der Dialog den, also erst speichern
        gemerkt = {"vollladen": {"vl_soc": BMS}}
        self.assertEqual(self.urteil({"st_soc": WR}, gemerkt, soc_entity=WR), AR.SPEICHERN)
        self.assertEqual(self.urteil({"st_soc": WR, **da}, gemerkt, soc_entity=WR), AR.WEG)


@nur_neu
class Hinweis(unittest.TestCase):
    """„Zwei verschiedene Ladestand-Sensoren“: ein Text mit, einer ohne „Ziel selbst suchen“; nur, wenn 2.0 beide Funktionen führt."""

    AN = {"ausgleich_stufe": "aktiv", "halten_stufe": "aktiv", "ag_suche": True, "st_soc": WR, "ag_soc": BMS}

    def hinweis(self, karte: str | None = None, alte: list[str] | None = (), fest: bool = False, **o: Any) -> tuple[str, ...]:
        with mock.patch.object(AB, "alte_halten", return_value=None if alte is None else list(alte)):
            return PR.ausgleich_sensor(_hass(optionen={**self.AN, **o}, zustaende={"input_text.akku_ausgleich_werte": karte} if karte else {}),
                                       mit_suche=not fest)

    def test_ohne_suche(self) -> None:
        """1.x B-226: Ohne Suche derselbe Vergleich, aber der andere Text. Nie beide zugleich."""
        for suche in (True, False, None):
            for o in ({}, {"ag_soc": WR}, {"ag_soc": ""}, {"halten_stufe": "aus"}, {"ausgleich_stufe": "aus"}):
                with self.subTest(suche=suche, o=o):
                    mit, ohne = (self.hinweis(ag_suche=suche, fest=f, **o) for f in (False, True))
                    self.assertEqual((mit, ohne), ((), ()) if o else (((BMS, WR), ()) if suche else ((), (BMS, WR))))
        self.assertEqual(self.hinweis('{"a":0}', fest=True), (BMS, WR))
        self.assertEqual(self.hinweis('{"a":1}', fest=True, ag_suche=False), ())
        self.assertEqual(self.hinweis(fest=True, ag_suche=False, alte=["automation.alt_halten"]), ())

    def test_die_alte_automation_haelt_noch(self) -> None:
        """Dann zählt deren Ladestand: Der Rat „Feld leeren“ könnte die zwei erst verschieden machen."""
        self.assertIs(PR.altbestand, AB)
        for alte in (["automation.alt_halten"], None):  # None = nicht prüfbar
            for stufe in ("beobachten", "aktiv"):
                with self.subTest(alte=alte, stufe=stufe):
                    self.assertEqual(self.hinweis(alte=alte, halten_stufe=stufe), ())

    def test_namen_der_optionen(self) -> None:
        self.assertLessEqual({k for k in self.AN if k.endswith("_stufe")}, {C.CONF_AUSGLEICH_STUFE, C.CONF_HALTEN_STUFE})
        self.assertEqual(C.AUSGLEICH_SUCHE, "ag_suche")

    def test_verschieden(self) -> None:
        self.assertEqual(self.hinweis(), (BMS, WR))
        self.assertEqual(self.hinweis(st_soc=None, ag_soc=EIGEN), (EIGEN, BMS))
        self.assertEqual(self.hinweis(ausgleich_stufe="beobachten"), (BMS, WR))

    def test_stufe_der_karte(self) -> None:
        """„Aus“ in der Karte: Es beginnt kein Durchgang, also kein Hinweis. Ohne Helfer oder ohne Wert zählt der Dialog."""
        helfer = "input_select.akku_ausgleich"
        self.assertEqual(C.AUSGLEICH_ROLLEN["ag_stufe"][1], helfer)
        for wert, da in (("Aus", False), ("Nur beobachten", True), ("Aktiv", True), ("unavailable", True)):
            for suche in (True, False):
                for o, eid in (({}, helfer), ({"ag_stufe": "input_select.eigen"}, "input_select.eigen")):
                    with self.subTest(wert=wert, suche=suche, eid=eid), mock.patch.object(AB, "alte_halten", return_value=[]):
                        h = _hass(optionen={**self.AN, "ag_suche": suche, **o}, zustaende={eid: wert})
                        self.assertEqual(PR.ausgleich_sensor(h, mit_suche=suche), (BMS, WR) if da else ())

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
        b = PR.Befund(True, True, 1, 1, 5, 5, (), True, None, ausgleich_sensor_fest=(BMS, WR))
        self.assertIs(b.as_dict()["ausgleich_sensor_fest"], True)
        self.assertIs(b.as_dict()["ausgleich_sensor"], False)
        self.assertEqual(PR.hinweise(b), {PR.AUSGLEICH_SENSOR_FEST})
        self.assertIn(PR.AUSGLEICH_SENSOR_FEST, PR.HINWEISE)


if __name__ == "__main__":
    unittest.main()
