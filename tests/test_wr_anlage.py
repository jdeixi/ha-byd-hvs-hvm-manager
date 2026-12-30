"""Kennzahl der Anlage (``wr_lesen.anlage``) und was nach einer Lese-Probe mit gespeicherten Testergebnissen geschieht
(``WrLesen._ausmustern``). Home Assistant ist durch das Nötigste ersetzt.

    python3 -m unittest discover -s tests -p "test_wr_anlage.py" -v
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE")
               or Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager")
_PAKET = "fbm_anlage"
LOGBUCH: list[str] = []


def _laden():
    """``wr_lesen`` unter eigenem Paketnamen; None unter Python vor 3.10 (die Gerätetests brauchen es wie Home Assistant)."""
    m = {n: types.ModuleType(n) for n in (
        "homeassistant", "homeassistant.components", "homeassistant.components.logbook", "homeassistant.config_entries",
        "homeassistant.const", "homeassistant.core", "homeassistant.helpers", "homeassistant.helpers.entity_registry",
        "homeassistant.helpers.event", "homeassistant.helpers.start", "homeassistant.helpers.storage", "homeassistant.util",
        "homeassistant.util.dt")}
    m["homeassistant.components.logbook"].async_log_entry = lambda _h, _n, text, *_a: LOGBUCH.append(text)
    m["homeassistant.config_entries"].ConfigEntry = m["homeassistant.core"].HomeAssistant = object
    m["homeassistant.core"].callback = lambda f: setattr(f, "_hass_callback", True) or f
    m["homeassistant.const"].EVENT_HOMEASSISTANT_STOP = "homeassistant_stop"
    m["homeassistant.helpers"].entity_registry = m["homeassistant.helpers.entity_registry"]
    m["homeassistant.helpers.entity_registry"].async_get = lambda _h: types.SimpleNamespace(
        async_get_entity_id=lambda *_a: None)
    m["homeassistant.helpers.event"].async_track_time_interval = m["homeassistant.helpers.start"].async_at_started = None
    m["homeassistant.helpers.storage"].Store = object
    m["homeassistant.util"].dt = m["homeassistant.util.dt"]
    pkg = types.ModuleType(_PAKET)
    pkg.__path__ = [str(_ORDNER)]
    with mock.patch.dict(sys.modules, {**m, _PAKET: pkg}):
        try:
            return importlib.import_module(f"{_PAKET}.wr_lesen")
        except TypeError:
            if sys.version_info >= (3, 10):
                raise
            return None


WL = _laden()
KOSTAL = {"wr_typ": "kostal", "wr_host": "wr.test", "wr_port": 1502, "wr_geraet": 71, "wr_anlage": 4711}


@unittest.skipIf(WL is None, "braucht Python 3.10 (wie Home Assistant)")
class Kennzahl(unittest.TestCase):
    def test_bleibt(self):
        ohne = {k: v for k, v in KOSTAL.items() if k not in ("wr_port", "wr_geraet")}
        for alt, neu in ((KOSTAL, KOSTAL), (KOSTAL, {**KOSTAL, "kt_ui": "1.30"}),
                         (ohne, KOSTAL), (KOSTAL, ohne)):  # fehlende Zahlen zählen als Vorgabe des Herstellers
            self.assertEqual(WL.anlage(alt, neu), 4711, (alt, neu))

    def test_neu_gewuerfelt(self):
        for anders in ({"wr_host": "wr2.test"}, {"wr_port": 502}, {"wr_geraet": 1}, {"wr_typ": "sma"},
                       {"wr_typ": "sungrow"}):
            with mock.patch.object(WL.geraetetest, "neue_anlage", return_value=99):
                self.assertEqual(WL.anlage(KOSTAL, {**KOSTAL, **anders}), 99, anders)

    def test_fehlte_noch(self):
        alt = {k: v for k, v in KOSTAL.items() if k != "wr_anlage"}
        for typ in ("kostal", "sma", "sungrow"):
            neu = WL.anlage({**alt, "wr_typ": typ}, {**alt, "wr_typ": typ})
            self.assertIsInstance(neu, int)
            self.assertTrue(1 <= neu < 2**31, neu)

    def test_ohne_wechselrichter(self):
        self.assertIsNone(WL.anlage(KOSTAL, {**KOSTAL, "wr_typ": "fronius"}))
        self.assertIsNone(WL.anlage(KOSTAL, {**KOSTAL, "wr_host": ""}))


@unittest.skipIf(WL is None, "braucht Python 3.10 (wie Home Assistant)")
class NachDerProbe(unittest.TestCase):
    """Gelöscht wird nur, wenn sicher ist, dass es ein anderes Gerät ist."""

    PROBE = {"zustand": "bestanden", "modell": "PLENTICORE plus 5.5", "werte": {"mc": "01.52", "ioc": "05.11"}}

    def probe(self, probe, **options):
        """Ergebnisse für ``PROBE`` und UI 1.30 liegen im Speicher, dann kommt diese Probe. → noch da?"""
        TE, jetzt = WL.TE, datetime(2026, 12, 23, 18, 0, tzinfo=timezone.utc)
        daten = TE.uebernehmen({}, TE.rahmen_kostal(self.PROBE, "1.30", 4711),
                               TE.Lauf(1, (TE.Ergebnis("laden_sperren", "folgt"),)), jetzt)

        class Speicher:
            def ausmustern(self, rahmen):
                self.daten, weg = TE.ausmustern(self.daten, rahmen)
                return weg
        speicher = Speicher()
        speicher.daten = daten
        wr = WL.WrLesen.__new__(WL.WrLesen)
        wr.hass = types.SimpleNamespace(config=types.SimpleNamespace(language="de"))
        wr.entry = types.SimpleNamespace(entry_id="test", options={
            k: v for k, v in {**KOSTAL, "kt_ui": "V01.30.00", **options}.items() if v is not None})
        wr.typ, wr.probe, wr.speicher, wr.geraetetest = options.get("wr_typ", "kostal"), probe, speicher, None
        LOGBUCH.clear()
        wr._ausmustern()
        da = speicher.daten == daten
        self.assertEqual(bool(LOGBUCH), not da)
        return da

    def test_dasselbe_geraet(self):
        self.assertTrue(self.probe(self.PROBE))

    def test_anderes_geraet(self):
        self.assertFalse(self.probe({**self.PROBE, "modell": "PLENTICORE plus 8.5"}))
        self.assertFalse(self.probe({**self.PROBE, "werte": {"mc": "01.53", "ioc": "05.11"}}))
        self.assertFalse(self.probe(self.PROBE, kt_ui="01.31"))
        self.assertFalse(self.probe(self.PROBE, wr_anlage=4712))

    def test_unvollstaendig_loescht_nie(self):
        for probe, options in ((None, {}), ({**self.PROBE, "zustand": "nicht_bestanden"}, {}),
                               ({**self.PROBE, "modell": None}, {}), ({**self.PROBE, "werte": {"mc": "09.99"}}, {}),
                               (self.PROBE, {"kt_ui": None}), (self.PROBE, {"kt_ui": "neu"}),
                               (self.PROBE, {"wr_anlage": None})):
            self.assertTrue(self.probe(probe, **options), (probe, options))

    def test_ohne_rahmen_oder_speicher(self):
        self.assertTrue(self.probe(self.PROBE, wr_typ="sungrow"))  # kein Gerätetest: ``rahmen()`` ist None
        wr = WL.WrLesen.__new__(WL.WrLesen)
        wr.entry, wr.typ, wr.probe, wr.speicher = types.SimpleNamespace(options=KOSTAL), "kostal", self.PROBE, None
        wr._ausmustern()


@unittest.skipIf(WL is None, "braucht Python 3.10 (wie Home Assistant)")
class HomeAssistantWirdBeendet(unittest.TestCase):
    """Ein Gerätetest hört dann sofort auf, auch wenn er nach dem Knopfdruck erst noch liest."""

    def starten(self, geraetetest, steuern=None):
        """``async_start`` mit Adresse im Dialog. → (WrLesen, {Ereignis: Zuhörer})"""
        hoerer = {}

        def zuhoeren(ereignis, fn):
            hoerer[ereignis] = fn
            return lambda: hoerer.pop(ereignis)
        wr = WL.WrLesen.__new__(WL.WrLesen)
        wr.hass = types.SimpleNamespace(bus=types.SimpleNamespace(async_listen=zuhoeren))
        wr.steuern, self.register = steuern, mock.Mock()
        self.register.async_get_entity_id = lambda *x: ".".join(x)
        wr.entry, wr.typ, wr.ziel, wr._test_art = types.SimpleNamespace(entry_id="e"), "kostal", ("kostal", "wr.test", 1502, 71), None
        wr.geraetetest, wr._unsubs, wr._gestoppt = geraetetest, [], False
        with mock.patch.multiple(WL, async_andere_entfernen=mock.Mock(), async_at_started=lambda *_a: lambda: None,
                                 er=types.SimpleNamespace(async_get=lambda _h: self.register)):
            wr.async_start()
        return wr, hoerer

    def test_geraetetest_hoert_auf(self):
        gt = mock.Mock(erlaubt=True)
        wr, hoerer = self.starten(gt)
        self.assertTrue(hoerer["homeassistant_stop"]._hass_callback)  # sonst liefe er in einem anderen Thread
        hoerer["homeassistant_stop"](None)
        gt.async_stop.assert_called_once_with()
        wr.async_stop()
        self.assertEqual(hoerer, {})

    def test_ohne_geraetetest(self):
        wr, hoerer = self.starten(None)
        for fn in list(hoerer.values()):
            fn(None)
        wr.async_stop()
        self.assertEqual(hoerer, {})

    def test_knopf_vollladen_nur_mit_haekchen(self):
        """Ohne das Häkchen (Z-218) gibt es den Knopf nicht, auch nicht als alten Eintrag. Mit einem Fronius gibt es kein ``steuern``."""
        def mit(voll):
            return types.SimpleNamespace(erlaubt=True, voll=types.SimpleNamespace(erlaubt=voll))
        for name, steuern, weg in (("Häkchen", mit(True), 0), ("kein Häkchen", mit(False), 1), ("steuert nicht", None, 1)):
            with self.subTest(name):
                self.starten(None, steuern)
                self.assertEqual([x.args for x in self.register.async_remove.mock_calls],
                                 [(f"button.{WL.DOMAIN}.e_vollladen_start",)] * weg)


if __name__ == "__main__":
    unittest.main()
