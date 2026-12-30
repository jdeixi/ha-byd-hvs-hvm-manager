"""Speicher der Gerätetest-Ergebnisse, der Teil mit Home Assistant (testspeicher). Home Assistant ist durch das Nötigste
ersetzt; der ``Store`` verhält sich beim Laden, verzögerten Speichern und Löschen wie der echte. Alles läuft zweimal: Bei
einer Datei aus einer neueren Fassung wirft Home Assistant 2024.11 etwas anderes als 2026.12.

    python3 -m unittest discover -s tests -p "test_testspeicher.py" -v
"""

from __future__ import annotations

import ast
import asyncio
import builtins
import copy
from datetime import datetime, timedelta, timezone
import importlib
import inspect
import json
import logging
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg

DATEI = "byd_hvs_manager.geraetetest"
JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)


class HomeAssistantError(Exception):
    pass


class UnsupportedStorageVersionError(HomeAssistantError):
    def __init__(self, storage_key, found_version, max_supported_version):
        super().__init__(f"{storage_key}: {found_version} > {max_supported_version}")
        self.storage_key, self.found_version, self.max_supported_version = storage_key, found_version, max_supported_version


class Hass:
    """So viel von ``hass``, wie der Speicher braucht. ``platte`` sind die Dateien, ``tor``/``tor_loeschen``/
    ``tor_schreiben`` halten Laden, Löschen bzw. Schreiben an, ``ladefehler`` lässt das Laden scheitern."""

    def __init__(self, **platte):
        self.data, self.platte = {}, {DATEI: v for v in platte.values()}
        self.stores, self.geladen, self.entfernt = [], 0, 0
        self.tor = self.tor_loeschen = self.tor_schreiben = self.ladefehler = None

    @property
    def loop(self):
        return asyncio.get_running_loop()

    def async_create_task(self, coro, *_a, **_k):
        return asyncio.ensure_future(coro)


def _store(neu: bool) -> type:
    class Store:
        """``homeassistant.helpers.storage.Store``, nur mit den Angaben, die es schon in 2024.11 gibt."""

        def __init__(self, hass, version, key, private=False, *, atomic_writes=False, encoder=None, minor_version=1,
                     read_only=False):
            self.hass, self.version, self.key, self.offen, self.gemerkt = hass, version, key, None, []
            self.sperre = asyncio.Lock()
            hass.stores.append(self)

        async def async_load(self):
            self.hass.geladen += 1
            await asyncio.sleep(0)
            if self.hass.tor is not None:
                await self.hass.tor.wait()
            if self.hass.ladefehler is not None:
                raise self.hass.ladefehler
            if self.key not in self.hass.platte:
                return None  # keine Datei – oder kaputtes JSON: Das benennt Home Assistant selbst um
            datei = copy.deepcopy(self.hass.platte[self.key])
            if datei["version"] == self.version:
                return datei["data"]
            if neu and datei["version"] > self.version:
                raise UnsupportedStorageVersionError(self.key, datei["version"], self.version)
            return await self._async_migrate_func(datei["version"], datei.get("minor_version", 1), datei["data"])

        async def _async_migrate_func(self, _haupt, _neben, _daten):
            raise NotImplementedError

        def async_delay_save(self, data_func, delay=0):
            self.offen = data_func
            self.gemerkt.append((data_func, delay))

        def ablaufen(self):
            """Die Wartezeit von ``async_delay_save`` ist um: schreiben, falls noch etwas aussteht."""
            if self.offen is not None:
                self._auf_die_platte(self._inhalt())

        def _inhalt(self):
            daten, self.offen = json.loads(json.dumps(self.offen(), allow_nan=False)), None
            return {"version": self.version, "minor_version": 1, "key": self.key, "data": daten}

        def _auf_die_platte(self, inhalt):
            self.hass.platte[self.key] = inhalt

        async def async_schreiben(self):
            """Wie ``ablaufen``, aber es dauert: Der Inhalt steht fest, die Datei kommt erst mit ``tor_schreiben``."""
            async with self.sperre:
                if self.offen is None:
                    return
                inhalt = self._inhalt()
                await asyncio.sleep(0)
                if self.hass.tor_schreiben is not None:
                    await self.hass.tor_schreiben.wait()
                self._auf_die_platte(inhalt)

        async def async_save(self, data):
            self.offen = lambda: data
            await self.async_schreiben()

        async def async_remove(self):
            self.offen = None
            self.hass.entfernt += 1
            if neu:
                async with self.sperre:
                    await self._entfernen()
            else:  # 2024.11 wartet nicht auf ein Schreiben, das gerade läuft
                await self._entfernen()

        async def _entfernen(self):
            await asyncio.sleep(0)
            if self.hass.tor_loeschen is not None:
                await self.hass.tor_loeschen.wait()
            self.hass.platte.pop(self.key, None)

    return Store


def _callback(f):
    f._hass_callback = True
    return f


def _ersatz(neu: bool) -> dict[str, types.ModuleType]:
    m = {n: types.ModuleType(n) for n in (
        "homeassistant", "homeassistant.core", "homeassistant.exceptions", "homeassistant.helpers",
        "homeassistant.helpers.storage")}
    m["homeassistant.core"].HomeAssistant = object
    m["homeassistant.core"].callback = _callback
    m["homeassistant.exceptions"].HomeAssistantError = HomeAssistantError
    if neu:
        m["homeassistant.exceptions"].UnsupportedStorageVersionError = UnsupportedStorageVersionError
    m["homeassistant.helpers.storage"].Store = _store(neu)
    m["homeassistant.helpers"].storage = m["homeassistant.helpers.storage"]
    for n in ("core", "exceptions", "helpers"):
        setattr(m["homeassistant"], n, m[f"homeassistant.{n}"])
    return m


class _Faelle:
    NEU: bool

    def setUp(self):
        # der Ersatz bleibt während des Tests stehen, falls erst in einer Funktion importiert wird
        p = mock.patch.dict(sys.modules, _ersatz(self.NEU))
        p.start()
        self.addCleanup(p.stop)
        for n in ("testergebnisse", "testspeicher"):
            sys.modules.pop(f"fbm.{n}", None)
        self.TE = importlib.import_module("fbm.testergebnisse")  # zuerst: Der Speicher nimmt dann genau dieses Modul
        self.TS = importlib.import_module("fbm.testspeicher")
        self.K = self.TE.Rahmen("kostal", "Modell K", "MC 01.50 · IOC 01.40", 1234, "01.30")
        self.S = self.TE.Rahmen("sma", "Modell S", "0x04082704", 5678)

    def los(self, pruefung, hass=None):
        hass = hass or Hass()
        asyncio.run(asyncio.wait_for(pruefung(hass), 10))
        return hass

    def lauf(self, befehl="laden_sperren", urteil="folgt", w=0):
        return self.TE.Lauf(teil=1, ergebnisse=(self.TE.Ergebnis(befehl, urteil, befohlen_w=w),))

    def voll(self, rahmen=None):
        """Eine Datei mit einem belegten Befehl."""
        return {"version": 1, "minor_version": 1, "key": DATEI,
                "data": self.TE.uebernehmen({}, rahmen or self.K, self.lauf(), JETZT)}

    def stumm(self):
        """Meldungen, um die es im Test nicht geht, nicht ausgeben."""
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    @staticmethod
    def gemerkt(hass):
        return [g for s in hass.stores for g in s.gemerkt]

    def test_voll(self):
        """Z-218: Ein Vollladen ging bis zum Ende."""
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertIs(s.voll_eintragen(None, 100.0, 3.48, 60.0, JETZT), False)
            self.assertIs(s.voll_eintragen(self.S, 100.0, 3.48, 60.0, JETZT), False)  # kein Gerätetest an diesem Gerät
            self.assertEqual(self.gemerkt(hass), [])
            self.assertIs(s.voll_eintragen(self.K, 100.0, 3.48, 60.0, JETZT), True)
            self.assertEqual(self.TE.voll(s.daten, self.K)["soc"], 100.0)
            self.assertEqual(len(self.gemerkt(hass)), 1)
            s.nur_lesen = True
            self.assertIs(s.voll_eintragen(self.K, 99.0, 3.48, 60.0, JETZT), False)
        self.los(pruefung, Hass(datei=self.voll()))

    # ---- ein Objekt, einmal geladen ----

    def test_ein_objekt_einmal_geladen(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertIsInstance(s, self.TS.Testspeicher)
            self.assertTrue(self.TE.belegt(s.daten, self.K, "laden_sperren"))
            for _ in range(3):
                self.assertIs(await self.TS.async_testspeicher(hass), s)
            self.assertEqual((s.nur_lesen, s.geloescht), (False, False))
        self.assertEqual(self.TS.SPEICHER, "byd_hvs_manager_testspeicher")
        hass = self.los(pruefung, Hass(datei=self.voll()))
        self.assertIn(self.TS.SPEICHER, hass.data)
        self.assertEqual((hass.geladen, [(s.version, s.key) for s in hass.stores]), (1, [(1, DATEI)]))
        self.assertEqual(self.gemerkt(hass), [])  # Laden allein schreibt nichts

    def test_gleichzeitig_laden(self):
        async def pruefung(hass):
            hass.tor = asyncio.Event()
            rufe = [asyncio.ensure_future(self.TS.async_testspeicher(hass)) for _ in range(4)]
            for _ in range(5):
                await asyncio.sleep(0)
            self.assertEqual([r.done() for r in rufe], [False] * 4)  # keiner bekommt ein halb geladenes Objekt
            hass.tor.set()
            alle = await asyncio.gather(*rufe)
            self.assertEqual(len({id(s) for s in alle}), 1)
            self.assertTrue(self.TE.belegt(alle[-1].daten, self.K, "laden_sperren"))
        hass = self.los(pruefung, Hass(datei=self.voll()))
        self.assertEqual((hass.geladen, len(hass.stores)), (1, 1))

    def test_ohne_datei(self):
        """Noch nie gespeichert oder kaputtes JSON (von Home Assistant umbenannt): leer, danach wird normal gespeichert."""
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertEqual((s.daten, s.nur_lesen), ({}, False))
            self.assertEqual(s.uebernehmen(self.K, self.lauf(), JETZT), "gespeichert")
            hass.stores[0].ablaufen()
            self.assertEqual(hass.platte[DATEI], self.voll())
        self.los(pruefung)

    def test_geladenes_wird_geprueft(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertEqual(s.daten, self.voll()["data"])
        datei = self.voll()
        datei["data"]["fronius"] = {"x": 1}
        datei["data"]["kostal"]["befehle"]["netzladen"] = {"abc": {"urteil": []}}
        self.los(pruefung, Hass(datei=datei))

    def test_geladenes_ist_kein_dict(self):
        async def pruefung(hass):
            self.assertEqual((await self.TS.async_testspeicher(hass)).daten, {})
        for data in ([], [1], "x", 5, None):
            self.los(pruefung, Hass(datei={"version": 1, "data": data}))

    # ---- Laden scheitert ----

    def test_laden_scheitert(self):
        async def pruefung(hass):
            hass.tor = asyncio.Event()
            rufe = [asyncio.ensure_future(self.TS.async_testspeicher(hass)) for _ in range(3)]
            await asyncio.sleep(0)
            hass.tor.set()
            alle = await asyncio.gather(*rufe)  # wirft bei keinem
            self.assertEqual((len({id(s) for s in alle}), alle[0].daten), (1, {}))
            self.assertIs(await self.TS.async_testspeicher(hass), alle[0])
            # bis zum nächsten Start nichts speichern: Die Datei ist vielleicht noch gut
            self.assertEqual((alle[0].nur_lesen, alle[0].uebernehmen(self.S, self.lauf(), JETZT)), (True, "aus"))
            hass.stores[0].ablaufen()
            self.assertEqual(hass.platte[DATEI], self.voll())
        self.stumm()
        for fehler in (OSError("x"), ValueError("x"), KeyError("version"), HomeAssistantError("x"), RuntimeError("x")):
            with self.subTest(repr(fehler)):
                hass = Hass(datei=self.voll())
                hass.ladefehler = fehler
                self.los(pruefung, hass)
                self.assertEqual(hass.geladen, 1)

    def test_abgebrochenes_laden(self):
        """Wird der erste Aufruf mitten im Laden abgebrochen, lädt der nächste – sonst gälte ein leerer Speicher."""
        async def pruefung(hass):
            hass.tor = asyncio.Event()
            erster = asyncio.ensure_future(self.TS.async_testspeicher(hass))
            for _ in range(3):
                await asyncio.sleep(0)
            erster.cancel()
            await asyncio.gather(erster, return_exceptions=True)
            self.assertTrue(erster.cancelled())
            hass.tor.set()
            s = await self.TS.async_testspeicher(hass)
            self.assertTrue(self.TE.belegt(s.daten, self.K, "laden_sperren"))
        self.los(pruefung, Hass(datei=self.voll()))

    def test_meldung_beim_laden(self):
        for fehler, text in ((OSError(5, "E/A"), "nicht lesbar"), (NotImplementedError(), "anderen Fassung"),
                             (UnsupportedStorageVersionError(DATEI, 2, 1), "anderen Fassung")):
            async def pruefung(hass):
                with self.assertLogs(level="WARNING") as log:
                    await self.TS.async_testspeicher(hass)
                self.assertEqual(len(log.output), 1)
                self.assertIn(text, log.output[0])
            hass = Hass()
            hass.ladefehler = fehler
            self.los(pruefung, hass)

    def test_datei_einer_neueren_fassung_bleibt_unberuehrt(self):
        datei = {"version": 2, "minor_version": 1, "key": DATEI, "data": {"ganz": "anders"}}

        async def pruefung(hass):
            with self.assertLogs(level="WARNING") as log:
                s = await self.TS.async_testspeicher(hass)
            self.assertEqual([r.levelname for r in log.records], ["WARNING"])
            self.assertEqual((s.daten, s.nur_lesen), ({}, True))
            self.assertEqual(s.uebernehmen(self.K, self.lauf(), JETZT), "aus")
            self.assertEqual(s.uebernehmen(self.TE.Rahmen("kostal", None, None, None), self.lauf(), JETZT), "aus")
            self.assertIs(s.ausmustern(self.K), False)
            self.assertEqual(s.daten, {})
        hass = self.los(pruefung, Hass(datei=copy.deepcopy(datei)))
        self.assertEqual((self.gemerkt(hass), hass.platte), ([], {DATEI: datei}))

    # ---- lesen, ändern, merken ----

    def test_uebernehmen(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertEqual(s.uebernehmen(self.K, self.lauf(), JETZT), "gespeichert")
            self.assertEqual(s.daten, self.voll()["data"])
            self.assertEqual([d for _f, d in self.gemerkt(hass)], [1])
            hass.stores[0].ablaufen()
            self.assertEqual(hass.platte[DATEI]["data"], s.daten)
        self.los(pruefung)

    def test_uebernehmen_unvollstaendig(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            for r in (self.TE.Rahmen("kostal", None, self.K.firmware, 1234, "01.30"),
                      self.TE.Rahmen("kostal", "Modell X", self.K.firmware, 1234),
                      self.TE.Rahmen("sma", "Modell S", None, 5678)):
                self.assertEqual(s.uebernehmen(r, self.lauf(), JETZT), "unvollstaendig")
            self.assertEqual(s.daten, self.voll()["data"])
        self.assertEqual(self.gemerkt(self.los(pruefung, Hass(datei=self.voll()))), [])

    def test_uebernehmen_nichts(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertEqual(s.uebernehmen(self.K, self.TE.Lauf(teil=1), JETZT), "nichts")
            self.assertEqual(s.uebernehmen(self.S, self.TE.Lauf(teil=1), JETZT), "nichts")
            self.assertEqual(s.daten, self.voll()["data"])
        self.assertEqual(self.gemerkt(self.los(pruefung, Hass(datei=self.voll()))), [])

    def test_ausmustern(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            for r in (self.K, self.S, self.TE.Rahmen("kostal", None, "MC 9 · IOC 9", 1234, "01.30")):
                self.assertIs(s.ausmustern(r), False)
            self.assertEqual((s.daten, self.gemerkt(hass)), (self.voll()["data"], []))
            self.assertIs(s.ausmustern(self.TE.Rahmen("kostal", "Modell K", self.K.firmware, 9999, "01.30")), True)
            self.assertEqual(self.TE.uebersicht(s.daten, "kostal"), [])
            self.assertEqual([d for _f, d in self.gemerkt(hass)], [1])
            hass.stores[0].ablaufen()
            self.assertEqual(self.TE.uebersicht(hass.platte[DATEI]["data"], "kostal"), [])
        self.los(pruefung, Hass(datei=self.voll()))

    def test_kein_warten_zwischen_lesen_und_merken(self):
        for name in ("uebernehmen", "ausmustern"):
            f = getattr(self.TS.Testspeicher, name)
            self.assertFalse(inspect.iscoroutinefunction(f) or inspect.isgeneratorfunction(f), name)
            self.assertTrue(getattr(f, "_hass_callback", False), name)

        async def pruefung(hass):
            alt, neu = await self.TS.async_testspeicher(hass), await self.TS.async_testspeicher(hass)
            vorher = alt.daten
            # zwei Läufe im selben Augenblick, dazwischen kommt die Schleife nicht dran
            alt.uebernehmen(self.K, self.lauf("laden_sperren"), JETZT)
            mitte = alt.daten
            neu.uebernehmen(self.S, self.lauf("netzladen", w=500), JETZT + timedelta(seconds=1))
            self.assertEqual((vorher, set(mitte), set(alt.daten)), ({}, {"kostal"}, {"kostal", "sma"}))  # je ein neues dict
            self.assertEqual(self.TE.hoechste_leistung(alt.daten, self.S, "netzladen"), 500)
            self.assertTrue(self.TE.belegt(alt.daten, self.K, "laden_sperren"))
            erste, _verzug = self.gemerkt(hass)[0]
            self.assertEqual(erste(), alt.daten)  # geschrieben wird der Stand beim Schreiben, nicht der beim Merken
        self.los(pruefung)

    # ---- löschen ----

    def test_loeschen_waehrend_ein_alter_lauf_noch_speichert(self):
        async def pruefung(hass):
            alt = await self.TS.async_testspeicher(hass)
            alt.uebernehmen(self.K, self.lauf(), JETZT)  # steht noch aus
            await alt.async_loeschen()
            self.assertEqual((alt.geloescht, alt.daten, hass.entfernt), (True, {}, 1))
            self.assertNotIn(self.TS.SPEICHER, hass.data)
            merker = len(self.gemerkt(hass))
            self.assertEqual(alt.uebernehmen(self.K, self.lauf(), JETZT), "aus")
            self.assertEqual(alt.uebernehmen(self.TE.Rahmen("kostal", None, None, None), self.lauf(), JETZT), "aus")
            self.assertIs(alt.ausmustern(self.TE.Rahmen("kostal", "Modell X", "MC 9 · IOC 9", 1, "9")), False)
            self.assertEqual((alt.daten, len(self.gemerkt(hass))), ({}, merker))
            hass.stores[0].ablaufen()
            self.assertEqual(hass.platte, {})  # die Datei ist und bleibt weg
            neu = await self.TS.async_testspeicher(hass)  # ein neuer Eintrag beginnt neu
            self.assertIsNot(neu, alt)
            self.assertEqual((neu.daten, neu.geloescht), ({}, False))
            self.assertEqual(neu.uebernehmen(self.S, self.lauf(), JETZT), "gespeichert")
            self.assertEqual(alt.uebernehmen(self.K, self.lauf(), JETZT), "aus")
            self.assertEqual(set(neu.daten), {"sma"})
            hass.stores[-1].ablaufen()
            await alt.async_loeschen()  # noch einmal am alten Objekt: Die Datei gehört jetzt dem neuen
            self.assertEqual(set(hass.platte[DATEI]["data"]), {"sma"})
        self.los(pruefung, Hass(datei=self.voll()))

    def test_lauf_endet_mitten_im_loeschen(self):
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            hass.tor_loeschen = asyncio.Event()
            weg = asyncio.ensure_future(s.async_loeschen())
            for _ in range(5):
                await asyncio.sleep(0)
            self.assertFalse(weg.done())
            self.assertEqual(s.uebernehmen(self.K, self.lauf(), JETZT), "aus")
            hass.tor_loeschen.set()
            await weg
            hass.stores[0].ablaufen()
        hass = self.los(pruefung, Hass(datei=self.voll()))
        self.assertEqual((self.gemerkt(hass), hass.platte), ([], {}))

    def test_loeschen_waehrend_die_datei_geschrieben_wird(self):
        """Das verzögerte Speichern ist schon unterwegs, wenn die Integration gelöscht wird: Die Datei bleibt weg."""
        async def pruefung(hass):
            s = await self.TS.async_testspeicher(hass)
            self.assertEqual(s.uebernehmen(self.K, self.lauf(), JETZT), "gespeichert")
            hass.tor_schreiben = asyncio.Event()
            schreiben = asyncio.ensure_future(hass.stores[0].async_schreiben())
            await asyncio.sleep(0)
            weg = asyncio.ensure_future(s.async_loeschen())
            for _ in range(5):
                await asyncio.sleep(0)
            self.assertFalse(schreiben.done())
            hass.tor_schreiben.set()
            await asyncio.gather(schreiben, weg)
        hass = self.los(pruefung)
        self.assertEqual((hass.platte, hass.entfernt), ({}, 1))

    def test_neuer_eintrag_waehrend_des_loeschens(self):
        """Er bekommt ein neues Objekt, und das lädt erst, wenn die alte Datei weg ist."""
        async def pruefung(hass):
            alt = await self.TS.async_testspeicher(hass)
            hass.tor_loeschen = asyncio.Event()
            weg = asyncio.ensure_future(alt.async_loeschen())
            await asyncio.sleep(0)
            neu = asyncio.ensure_future(self.TS.async_testspeicher(hass))
            for _ in range(5):
                await asyncio.sleep(0)
            self.assertEqual((weg.done(), neu.done()), (False, False))
            hass.tor_loeschen.set()
            await weg
            neu = await neu
            self.assertIsNot(neu, alt)
            self.assertEqual((neu.daten, neu.geloescht), ({}, False))  # nichts aus der gelöschten Datei
            self.assertIs(await self.TS.async_testspeicher(hass), neu)
        self.los(pruefung, Hass(datei=self.voll()))

    def test_geloeschtes_objekt_wird_nicht_herausgegeben(self):
        """Löschen und ein neuer Eintrag warten beide auf dasselbe Laden: Der neue bekommt trotzdem ein neues Objekt."""
        async def pruefung(hass):
            async def loeschen():
                await (await self.TS.async_testspeicher(hass)).async_loeschen()

            hass.tor = asyncio.Event()
            alt = asyncio.ensure_future(self.TS.async_testspeicher(hass))
            await asyncio.sleep(0)
            weg = asyncio.ensure_future(loeschen())
            await asyncio.sleep(0)
            neu = asyncio.ensure_future(self.TS.async_testspeicher(hass))
            await asyncio.sleep(0)
            hass.tor.set()
            alt, neu, _weg = await asyncio.gather(alt, neu, weg)
            self.assertIsNot(neu, alt)
            self.assertEqual((alt.geloescht, neu.geloescht, neu.daten), (True, False, {}))
            self.assertEqual(neu.uebernehmen(self.S, self.lauf(), JETZT), "gespeichert")
        self.los(pruefung, Hass(datei=self.voll()))

    def test_eintrag_loeschen_nimmt_die_datei_mit(self):
        """``async_remove_entry`` aus ``__init__.py``, allein herausgelöst: Der Rest braucht ganz Home Assistant."""
        async def pruefung(hass):
            f, namen = self.remove_entry()
            await f(hass, types.SimpleNamespace(entry_id="x"))
            namen["alle_entfernen"].assert_called_once_with(hass)  # wie bisher
            weg = [ruf.args[2] for ruf in namen["ir"].async_delete_issue.call_args_list]  # Gerätetest und umbenannte Sensoren
            self.assertEqual(weg, [namen["repairs"].ISSUE, namen["namen"].ISSUE])
            self.assertNotIn(self.TS.SPEICHER, hass.data)
        self.stumm()
        for ladefehler, datei in ((None, self.voll()), (OSError("x"), self.voll()), (None, {"version": 2, "data": {}})):
            with self.subTest(ladefehler=ladefehler, version=datei["version"]):
                hass = Hass(datei=datei)
                hass.ladefehler = ladefehler
                self.los(pruefung, hass)
                self.assertEqual((hass.platte, hass.entfernt), ({}, 1))

        async def schon_geladen(hass):
            s = await self.TS.async_testspeicher(hass)
            await self.remove_entry()[0](hass, types.SimpleNamespace(entry_id="x"))
            self.assertEqual((s.geloescht, s.uebernehmen(self.K, self.lauf(), JETZT)), (True, "aus"))
        self.assertEqual(self.los(schon_geladen, Hass(datei=self.voll())).platte, {})

    def remove_entry(self):
        baum = ast.parse((_ORDNER / "__init__.py").read_text(encoding="utf-8"))
        f = next(k for k in baum.body if isinstance(k, ast.AsyncFunctionDef) and k.name == "async_remove_entry")
        namen = {n.id: mock.MagicMock(name=n.id) for n in ast.walk(f)
                 if isinstance(n, ast.Name) and not hasattr(builtins, n.id)}
        namen.update(alle_entfernen=mock.MagicMock(), ir=mock.MagicMock(), __name__="fbm", __package__="fbm",
                     wr_steuern=mock.MagicMock(async_entfernen=mock.AsyncMock()))
        for k in baum.body:  # nur der Speicher ist echt
            if isinstance(k, ast.ImportFrom) and k.level == 1:
                for a in k.names:
                    if k.module == "testspeicher":
                        namen[a.asname or a.name] = getattr(self.TS, a.name)
                    elif k.module is None and a.name == "testspeicher":
                        namen[a.asname or a.name] = self.TS
        flags = __import__("__future__").annotations.compiler_flag
        exec(compile(ast.Module([f], []), "__init__.py", "exec", flags), namen)  # noqa: S102
        return namen["async_remove_entry"], namen


class Wie202612(_Faelle, unittest.TestCase):
    NEU = True


class Wie202411(_Faelle, unittest.TestCase):
    NEU = False


if __name__ == "__main__":
    unittest.main()
