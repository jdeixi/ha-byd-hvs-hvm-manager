"""Gerätetest von Kostal und SMA: „abbrechen“, „Alles zurücksetzen“ und Neuladen, während 2.0 nach dem Druck auf „starten“
erst noch liest. Bis zum ersten Schreiben muss das den Lauf beenden, und am Wechselrichter darf nichts ankommen.

Der Ablauf läuft gegen die Nachbauten in ``dev/nachbau``; Home Assistant ist durch das Nötigste ersetzt, die Zeiten sind
verkürzt. Das Lesen beim Start wartet auf die Sperre der Verbindung: Solange der Test sie hält, ist der Start mittendrin.

    python3 -m unittest discover -s tests -p "test_geraetetest_start_abbrechen.py" -v
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import importlib
import importlib.util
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


def _ersatz() -> dict[str, types.ModuleType]:
    m = {n: types.ModuleType(n) for n in (
        "homeassistant", "homeassistant.components", "homeassistant.components.logbook", "homeassistant.config_entries",
        "homeassistant.core", "homeassistant.util", "homeassistant.util.dt")}
    m["homeassistant.components.logbook"].async_log_entry = lambda *_a: None
    m["homeassistant.config_entries"].ConfigEntry = object
    m["homeassistant.core"].HomeAssistant = object
    m["homeassistant.core"].callback = lambda f: f
    m["homeassistant.util.dt"].now = lambda: datetime.now(timezone.utc)
    m["homeassistant.util"].dt = m["homeassistant.util.dt"]
    return m


with mock.patch.dict(sys.modules, _ersatz()):
    GK = importlib.import_module("fbm.geraetetest")
    GS = importlib.import_module("fbm.geraetetest_sma") if sys.version_info >= (3, 10) else None


def _nachbau(name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_start", _WURZEL / "dev" / "nachbau" / name / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


KURZ = {"NACHSCHREIBEN_S": 0.05, "VORLAUF_S": 0.15}


class Wr:
    """So viel von ``WrLesen``, wie ein Gerätetest braucht."""

    def __init__(self, typ: str, port: int, geraet: int) -> None:
        self.typ, self.ziel, self.werte, self.zuletzt = typ, (typ, "127.0.0.1", port, geraet), {}, None
        self.probe = {"zustand": "bestanden", "werte": {"rueckfall_art": 2507}}
        self.probe_zeit = datetime.now(timezone.utc)
        self._sperre = asyncio.Lock()
        self.art = types.SimpleNamespace(dekoder=GK.kostal_lesen.Dekoder(False), funktionen={})
        self.art.dekoder.geprueft = True

    def ist(self, typ: str) -> bool:
        return typ == self.typ

    def _melden(self) -> None:
        pass


class Faelle:
    """Dieselben Fälle für beide Hersteller. ``los(fall)`` ruft ``fall(gt, nb)`` mit einem fertig gebauten Gerätetest auf."""

    async def _start_haengt(self, gt) -> asyncio.Task:
        """„starten“ gedrückt, 2.0 liest gerade: Die Sperre ist zu, bis der Test sie öffnet."""
        await gt.wr._sperre.acquire()
        start = asyncio.ensure_future(gt.async_starten())
        await asyncio.sleep(0.02)
        self.assertFalse(start.done())
        return start

    async def _nichts_geschrieben(self, gt, nb) -> None:
        await asyncio.sleep(0.5)  # Vorlauf und die ersten Runden wären längst vorbei
        self.assertEqual((nb.schreiben, gt.anfragen, gt.laeuft), ([], 0, False))

    def _beendet(self, abbrechen, grund: str) -> None:
        async def fall(gt, nb):
            start = await self._start_haengt(gt)
            ende = abbrechen(gt)
            await asyncio.sleep(0.02)
            gt.wr._sperre.release()
            self.assertEqual(await start, [grund])
            if ende is not None:
                await asyncio.wait_for(ende, 5)
            self.assertEqual(gt.gruende, [grund])
            await self._nichts_geschrieben(gt, nb)
        self.los(fall)

    def test_knopf_waehrend_des_starts(self):
        self._beendet(lambda gt: asyncio.ensure_future(gt.async_abbrechen("knopf")), "knopf")

    def test_zuruecksetzen_waehrend_des_starts(self):
        self._beendet(lambda gt: asyncio.ensure_future(gt.async_abbrechen("zuruecksetzen")), "zuruecksetzen")

    def test_neuladen_waehrend_des_starts(self):
        self._beendet(lambda gt: gt.async_stop(), "neuladen")

    def test_starten_auf_schon_entladenem_eintrag(self):
        async def fall(gt, nb):
            gt.async_stop()
            self.assertEqual(await gt.async_starten(), ["neuladen"])
            await self._nichts_geschrieben(gt, nb)
        self.los(fall)

    def test_laeuft_schon_waehrend_des_starts(self):
        """So lassen Takt und Probe die Verbindung in Ruhe, und „Alles zurücksetzen“ findet den Lauf."""
        async def fall(gt, _nb):
            self.assertFalse(gt.laeuft)
            start = await self._start_haengt(gt)
            self.assertTrue(gt.laeuft)
            self.assertEqual(await asyncio.wait_for(gt.async_starten(), 1), ["laeuft_schon"])
            self.assertTrue(gt.laeuft)
            gt.wr._sperre.release()
            self.assertEqual(await start, [])
            self.assertTrue(gt.laeuft)
            self.assertEqual(self.auftraege, 1)
            await gt.async_abbrechen()
            self.assertFalse(gt.laeuft)
        self.los(fall)

    def test_abbrechen_wartet_auf_das_ende_des_starts(self):
        async def fall(gt, _nb):
            start = await self._start_haengt(gt)
            ende = asyncio.ensure_future(gt.async_abbrechen())
            await asyncio.sleep(0.05)
            self.assertFalse(ende.done())
            gt.wr._sperre.release()
            await asyncio.wait_for(ende, 5)
            self.assertFalse(gt.laeuft)
            self.assertEqual(await start, ["knopf"])
        self.los(fall)

    def test_abgelehnt_laeuft_nicht_mehr(self):
        async def fall(gt, _nb):
            gt.wr.probe = {"zustand": "nicht_bestanden"}
            self.assertNotEqual(await gt.async_starten(), [])
            self.assertFalse(gt.laeuft)
        self.los(fall)

    def test_fehler_beim_lesen_laeuft_nicht_mehr(self):
        """Sonst ruhten Takt und Probe für immer."""
        async def fall(gt, _nb):
            async def kaputt(*_a):
                raise RuntimeError("unerwartet")
            with mock.patch.object(gt, self.lesen, kaputt):
                with self.assertRaises(RuntimeError):
                    await gt.async_starten()
            self.assertFalse(gt.laeuft)
        self.los(fall)

    def test_danach_geht_ein_neuer_start(self):
        async def fall(gt, nb):
            start = await self._start_haengt(gt)
            ende = asyncio.ensure_future(gt.async_abbrechen())
            await asyncio.sleep(0.02)
            gt.wr._sperre.release()
            self.assertEqual(await start, ["knopf"])
            await ende
            self.assertEqual(await gt.async_starten(), [])
            for _ in range(500):
                if nb.schreiben:
                    break
                await asyncio.sleep(0.01)
            self.assertNotEqual(nb.schreiben, [])
            await gt.async_abbrechen()
            self.assertEqual(gt.gruende, ["knopf"])
        self.los(fall)

    def test_verschluckter_abbruch_im_vorlauf(self):
        """Python vor 3.12 verschluckt einen Abbruch, wenn gerade eine Antwort kommt. Der Grund steht dann schon da, und vor
        dem ersten Schreiben wird er gefragt."""
        async def fall(gt, nb):
            self.assertEqual(await gt.async_starten(), [])
            gt._abbruch = "knopf"
            await asyncio.wait([gt._task], timeout=10)
            self.assertEqual((gt.zustand, gt.gruende), ("abgebrochen", ["knopf"]))
            await self._nichts_geschrieben(gt, nb)
        self.los(fall)

    async def _fall(self, nb, klasse, typ: str, geraet: int, options: dict, fall) -> None:
        port = await nb.start()
        nb.schreiben_erlaubt = True
        self.auftraege = 0

        def auftrag(_hass, coro, _name):
            self.auftraege += 1
            return asyncio.ensure_future(coro)
        entry = types.SimpleNamespace(options=options, runtime_data=None, async_create_background_task=auftrag)
        hass = types.SimpleNamespace(loop=asyncio.get_running_loop(), config=types.SimpleNamespace(language="de"))
        gt = klasse(hass, entry, Wr(typ, port, geraet))
        gt.schritt_s = 0.4
        try:
            await fall(gt, nb)
        finally:
            if gt._task is not None and not gt._task.done():
                gt._task.cancel()
                await asyncio.wait([gt._task], timeout=5)
            await nb.stop()


class Kostal(Faelle, unittest.TestCase):
    lesen = "_verbindung_lesen"

    def los(self, fall):
        nb = _nachbau("kostal_wr").Nachbau()
        nb.werte[1080] = ("u16", 2)
        options = {GK.CONF_KT_ERLAUBT: True, GK.CONF_KT_BESTAETIGT: True, GK.CONF_KT_WARTEZEIT: 1}
        zeiten = {**KURZ, "NACHLAUF_S": 0.1, "MESSEN_S": 0.2, "SCHRITT_MIN_S": 0.4, "WARTEZEIT_MIN_S": 1}
        with mock.patch.multiple(GK.KG, **zeiten), mock.patch.object(GK.kostal_lesen, "ABSTAND_S", 0):
            asyncio.run(asyncio.wait_for(self._fall(nb, GK.Geraetetest, "kostal", 71, options, fall), 20))


@unittest.skipIf(GS is None, "braucht Python 3.10 (wie Home Assistant)")
class Sma(Faelle, unittest.TestCase):
    lesen = "_lesen"

    def los(self, fall):
        nb = _nachbau("sma_wr").Nachbau()
        nb.werte.update({31393: 0, 31395: 2000})
        options = {GS.CONF_SMT_ERLAUBT: True, GS.CONF_SMT_BESTAETIGT: True}
        original = GS.sma_lesen.Leser.__init__  # der Schreiber erbt ihn

        def schnell(selbst, *a, **kw):
            original(selbst, *a, **{**kw, "abstand_s": 0})
        with (mock.patch.multiple(GS.SG, **KURZ, NACHLAUF_S=0.5),
              mock.patch.object(GS.sma_lesen.Leser, "__init__", schnell)):
            asyncio.run(asyncio.wait_for(self._fall(nb, GS.GeraetetestSma, "sma", 3, options, fall), 20))


if __name__ == "__main__":
    unittest.main()
