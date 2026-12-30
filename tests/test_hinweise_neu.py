"""Drei Hinweise ab 2.0.0b26: „Vollladen: niemand lädt“ (Z-123), „Helfer fehlen“ (Z-175) und „Akku nicht erreichbar“ (Z-181).
Vor allem: wann sie **nicht** kommen dürfen. Ohne Home Assistant; mit ihm prüft es dev/test_hinweise_neu_ha.mjs.

    python3 -m unittest discover -s tests -p "test_hinweise_neu.py" -v
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any
import unittest
from unittest import mock

from ablauf_teil2 import nur_neu
import test_ladestand_rollen as TL

PR, C, FH, WK, HI = TL._module("pruefung", "const", "fehlende_helfer", "warnungen_kern", "hinweise") if TL.CF else [None] * 5  # noqa: SLF001
AKTIV, BEOB, AUS = "aktiv", "beobachten", "aus"
KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager"
STEUERUNG = "jdeixi/fronius_akku_steuerung.yaml"


def _zustand(z: Any) -> Any:
    return SimpleNamespace(state=z, attributes={}) if isinstance(z, str) else SimpleNamespace(state=z[0], attributes=z[1])


def _hass(optionen: dict[str, Any], zustaende: dict[str, Any], laufzeit: Any = None, byd: Any = ()) -> Any:
    eigen = SimpleNamespace(disabled_by=None, options=optionen, runtime_data=laufzeit)
    return SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda d: list(byd) if d == C.BYD_DOMAIN else [eigen]),
                           states=SimpleNamespace(get=lambda e: _zustand(z) if (z := zustaende.get(e)) is not None else None))


@nur_neu
class NiemandLaedt(unittest.TestCase):
    KARTE = "input_select.akku_vollladen"

    def _hinweis(self, alte: Any = (), karte: str | None = "Aktiv", **optionen: Any) -> bool:
        o = {C.CONF_VOLLLADEN_STUFE: AKTIV, C.CONF_STEUER_STUFE: BEOB, **optionen}
        with mock.patch.object(PR.altbestand, "alte_steuerung", lambda _h: None if alte is None else list(alte)):
            return PR.vollladen_ohne_steuerung(_hass(o, {self.KARTE: karte} if karte else {}))

    def test_niemand_steuert(self) -> None:
        for stufe in (BEOB, AUS):
            self.assertTrue(self._hinweis(**{C.CONF_STEUER_STUFE: stufe}))

    def test_jemand_steuert(self) -> None:
        self.assertFalse(self._hinweis(**{C.CONF_STEUER_STUFE: AKTIV}))
        self.assertFalse(self._hinweis(alte=["automation.akku_steuerung"]))
        self.assertFalse(self._hinweis(alte=None), "nicht prüfbar = kein Hinweis")

    def test_vollladen_laedt_gar_nicht(self) -> None:
        for stufe in (BEOB, AUS):
            self.assertFalse(self._hinweis(**{C.CONF_VOLLLADEN_STUFE: stufe}))
        for karte in ("Aus", "Nur erinnern", "unknown", None):
            self.assertFalse(self._hinweis(karte=karte), karte)

    def test_kostal_und_sma_laden_selbst_oder_erinnern(self) -> None:
        with mock.patch.object(PR, "ohne_steuerung", lambda _h, o: o.get(C.CONF_WR_TYP) in ("kostal", "sma")):
            self.assertFalse(self._hinweis(**{C.CONF_WR_TYP: "kostal"}))
            self.assertFalse(self._hinweis(**{C.CONF_WR_TYP: "sma"}))
            self.assertTrue(self._hinweis(**{C.CONF_WR_TYP: "fronius"}))


@nur_neu
class HelferFehlen(unittest.TestCase):
    """Rechnet mit allen Pflicht-Helfern; ``ohne`` nimmt einzelne weg."""

    def setUp(self) -> None:
        self.alle: dict[str, Any] = {}
        for eigene, andere, _s in FH.FUNKTIONEN.values():
            for opt in (*eigene, *andere):
                eid = FH._id({}, opt)  # noqa: SLF001
                if eid.startswith(FH.ARTEN):
                    self.alle[eid] = "Aktiv" if eid.startswith("input_select.") else "0"

    def _fehlt(self, an: Any, ohne: Any = (), optionen: dict[str, Any] | None = None, **setzen: Any) -> list[str]:
        z = {**{e: v for e, v in self.alle.items() if e not in ohne}, **setzen.get("z", {})}
        return [eid for _opt, eid in FH.fehlende(optionen or {}, an, z.get)]

    def test_alles_da(self) -> None:
        self.assertEqual(self._fehlt(FH.FUNKTIONEN), [])

    def test_merker_ohne_web(self) -> None:
        """Den Merker von „Spitzen kappen ohne Web-Zugang“ bietet die Karte bei „Lastspitzen“ an: Hier zählt er nicht, das sagt die Funktion selbst (Z-117)."""
        self.assertEqual(self._fehlt(["spitzen_modbus"], ["input_text.akku_spitzen_modbus_merker"]), [])
        self.assertEqual(self._fehlt(["spitzen_modbus"], ["input_select.akku_modus"]), ["input_select.akku_modus"])

    def test_jeder_treiber_hat_seine_zeile(self) -> None:
        """Eine neue Funktion darf hier nicht vergessen werden: Schlüssel = Attribute der Treiber in runtime_data."""
        text = (KOMPONENTE / "__init__.py").read_text(encoding="utf-8")
        treiber = set(re.findall(r"^    (\w+): (?:\w+Treiber|Steuerung) \| None", text, re.M))
        self.assertEqual(treiber, set(FH.FUNKTIONEN))

    def test_genannt_wird_jeder_nur_einmal(self) -> None:
        ende, modus = "input_datetime.akku_steuerung_ende", "input_select.akku_modus"
        self.assertEqual(self._fehlt(["steuerung"], ohne=(ende,)), [ende])
        self.assertEqual(self._fehlt(FH.FUNKTIONEN, ohne=(modus, ende)), [ende, modus])

    def test_nur_eingeschaltete_funktionen(self) -> None:
        self.assertEqual(self._fehlt(["steuerung"], ohne=("input_text.akku_vollladen_merker",)), [])
        self.assertEqual(self._fehlt([], ohne=tuple(self.alle)), [])

    def test_stufe_in_der_karte_aus(self) -> None:
        weg = "input_text.akku_vollladen_merker"
        self.assertEqual(self._fehlt(["vollladen"], ohne=(weg,)), [weg])
        self.assertEqual(self._fehlt(["vollladen"], ohne=(weg,), z={"input_select.akku_vollladen": "Aus"}), [])
        self.assertEqual(self._fehlt(["vollladen"], ohne=(weg, "input_select.akku_vollladen")), ["input_select.akku_vollladen", weg])

    def test_zwei_stufen(self) -> None:
        weg, k, f = "input_text.akku_netzziel_merker", "input_select.akku_lastspitzen", "input_select.akku_einspeisen"
        self.assertEqual(self._fehlt(["netzziel"], ohne=(weg,), z={k: "Aus"}), [weg])
        self.assertEqual(self._fehlt(["netzziel"], ohne=(weg,), z={k: "Aus", f: "Aus"}), [])

    def test_freiwillige_helfer_und_sensoren_zaehlen_nicht(self) -> None:
        frei = {FH._id({}, opt) for eigene, _a, _s in FH.FUNKTIONEN.values() for opt, t in eigene.items() if not t[2]}  # noqa: SLF001
        pflicht = {FH._id({}, o) for e, a, _s in FH.FUNKTIONEN.values() for o in (*(o for o, t in e.items() if t[2]), *a)}  # noqa: SLF001
        nur_frei = {e for e in frei - pflicht if e.startswith(FH.ARTEN)}
        self.assertIn("input_datetime.akku_handbetrieb_bis", nur_frei)
        self.assertEqual(self._fehlt(FH.FUNKTIONEN, ohne=tuple(nur_frei)), [])

    def test_eigener_helfer(self) -> None:
        o = {"st_modus": "input_select.mein_modus"}
        self.assertEqual(self._fehlt(["steuerung"], optionen=o), ["input_select.mein_modus"])
        self.assertEqual(self._fehlt(["steuerung"], ohne=("input_select.akku_modus",), optionen=o, z={"input_select.mein_modus": "x"}), [])

    def test_in_home_assistant(self) -> None:
        """Stufe und Kern kommen vom Treiber; ein Helfer, den es nur noch im Register gibt, fehlt auch."""
        ende = "input_datetime.akku_steuerung_ende"
        for stufe, kern, zustand, soll in ((AKTIV, 1, ("unavailable", {"restored": True}), [("st_ende", ende)]), (BEOB, 1, None, [("st_ende", ende)]),
                                           (AUS, 1, None, []), (AKTIV, None, None, []), (AKTIV, 1, "unknown", [])):
            with self.subTest(stufe=stufe, kern=kern, zustand=zustand):
                laufzeit = SimpleNamespace(steuerung=SimpleNamespace(stufe=stufe, kern=kern))
                self.assertEqual(list(PR.helfer_fehlen(_hass({}, {**self.alle, ende: zustand}, laufzeit))), soll)
        self.assertEqual(PR.helfer_fehlen(_hass({}, {})), (), "noch nicht geladen")

    def test_diagnose_nennt_die_rolle_nicht_die_entitaet(self) -> None:
        b = PR.Befund(True, True, 1, 1, 1, 1, (), True, None, helfer_fehlen=(("st_modus", "input_select.vorname_akku"),))
        self.assertEqual(b.as_dict()["helfer_fehlen"], ["st_modus"])
        self.assertNotIn("vorname", json.dumps(b.as_dict()))


@nur_neu
class AkkuWeg(unittest.TestCase):
    T0 = datetime(2026, 12, 30, 12, 0)

    def _lauf(self, *werte: Any) -> list[bool]:
        a = WK.Ausfall()
        return [a.werte(self.T0 + timedelta(minutes=m), da) for m, da in werte]

    def test_erst_nach_der_zeit_und_nur_einmal(self) -> None:
        self.assertEqual(self._lauf((0, False), (29, False), (30, False), (31, False), (600, False)), [False, False, True, False, False])

    def test_kurze_ausfaelle_zaehlen_nicht_zusammen(self) -> None:
        self.assertEqual(self._lauf((0, False), (20, True), (21, False), (45, False), (51, False)), [False, False, False, False, True])
        self.assertEqual(self._lauf((0, False), (20, None), (31, False)), [False] * 3)

    def test_naechster_ausfall_meldet_wieder(self) -> None:
        self.assertEqual(self._lauf((0, False), (30, False), (40, True), (50, False), (80, False)), [False, True, False, False, True])

    def _da(self, zustaende: dict[str, Any], *eintraege: Any) -> Any:
        """Eintrag: (deaktiviert, Zustand des Eintrags, {Entität: deaktiviert})."""
        liste = [SimpleNamespace(entry_id=str(i), disabled_by="user" if aus else None, state=st)
                 for i, (aus, st, _e) in enumerate(eintraege)]
        je = {str(i): [SimpleNamespace(entity_id=e, domain=e.partition(".")[0], disabled_by=a) for e, a in ents.items()]
              for i, (_a, _s, ents) in enumerate(eintraege)}
        with mock.patch.object(PR, "ConfigEntryState", SimpleNamespace(SETUP_RETRY="SETUP_RETRY")), \
                mock.patch.object(PR.er, "async_get", lambda _h: None), \
                mock.patch.object(PR.er, "async_entries_for_config_entry", lambda _r, i: je[i], create=True):
            return PR.akku_da(_hass({}, zustaende, byd=liste))

    def test_kommen_werte(self) -> None:
        zwei = {"sensor.a": None, "sensor.b": None}
        for z, soll in (({"sensor.a": "5", "sensor.b": "unavailable"}, True), ({"sensor.a": "unknown"}, True),
                        ({"sensor.a": "unavailable", "sensor.b": "unavailable"}, False), ({}, False),
                        ({"sensor.a": ("unavailable", {"restored": True})}, False)):
            with self.subTest(z):
                self.assertIs(self._da(z, (False, "LOADED", zwei)), soll)

    def test_nicht_pruefbar(self) -> None:
        self.assertIsNone(self._da({}))
        self.assertIsNone(self._da({}, (True, "NOT_LOADED", {"sensor.a": None})), "deaktiviert: dafür gibt es „byd_hvs fehlt“")
        self.assertIsNone(self._da({}, (False, "LOADED", {"sensor.a": "user", "button.b": None})), "kein aktiver Sensor")

    def test_nie_gestartet(self) -> None:
        self.assertIs(self._da({}, (False, "SETUP_RETRY", {})), False)

    def test_einer_von_zwei_akkus(self) -> None:
        self.assertIs(self._da({"sensor.a": "5"}, (False, "LOADED", {"sensor.a": None}), (False, "LOADED", {"sensor.b": None})), False)

    def test_hinweis_nur_mit_byd_hvs(self) -> None:
        b = PR.Befund(True, True, 5, 0, None, 1, (), True, None, akku_weg=True)
        self.assertEqual(PR.hinweise(b), {"akku_weg"})
        self.assertEqual(PR.hinweise(replace(b, byd=False)), {"byd_fehlt"})


@nur_neu
class Texte(unittest.TestCase):
    def test_jeder_hinweis_hat_text_und_seine_platzhalter(self) -> None:
        """Ein Platzhalter ohne Wert zeigt in Home Assistant nur einen Fehler statt des Textes."""
        quelle = (KOMPONENTE / "hinweise.py").read_text(encoding="utf-8")
        bekannt = set(re.findall(r'"(\w+)": ', quelle)) | {"l_byd", "l_eigen", *next(iter(C.LINKS.values()))}
        for sprache in ("de", "en"):
            texte = json.loads((KOMPONENTE / "translations" / f"{sprache}.json").read_text(encoding="utf-8"))["issues"]
            for key in PR.HINWEISE:
                with self.subTest(sprache=sprache, key=key):
                    self.assertIn(key, texte)
                    self.assertLessEqual(set(re.findall(r"\{(\w+)\}", texte[key]["description"] + texte[key]["title"])), bekannt)


if __name__ == "__main__":
    unittest.main()
