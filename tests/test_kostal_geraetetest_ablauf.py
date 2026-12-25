"""Kostal-Gerätetest: der ganze Ablauf (geraetetest) gegen den Nachbau dev/nachbau/kostal_wr/server.py, wenn die Verbindung
mitten in der Antwort abreißt (Z-099). Home Assistant ist durch das Nötigste ersetzt, die Zeiten sind verkürzt:

    python3 -m unittest discover -s tests -v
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
LOGBUCH: list[str] = []


def _ersatz() -> dict[str, types.ModuleType]:
    """Nur, was ``geraetetest`` und ``const`` von Home Assistant brauchen."""
    m = {n: types.ModuleType(n) for n in (
        "homeassistant", "homeassistant.components", "homeassistant.components.logbook", "homeassistant.config_entries",
        "homeassistant.core", "homeassistant.util", "homeassistant.util.dt")}
    m["homeassistant.components.logbook"].async_log_entry = lambda _h, _n, text, *_a: LOGBUCH.append(text)
    m["homeassistant.config_entries"].ConfigEntry = object
    m["homeassistant.core"].HomeAssistant = object
    m["homeassistant.core"].callback = lambda f: f
    m["homeassistant.util.dt"].now = lambda: datetime.now(timezone.utc)
    m["homeassistant.util"].dt = m["homeassistant.util.dt"]
    return m


with mock.patch.dict(sys.modules, _ersatz()):
    GT = importlib.import_module("fbm.geraetetest")
KG, KL = GT.KG, GT.kostal_lesen  # dieselben Module wie im Gerätetest (patch.dict nimmt alles danach wieder heraus)
_spec = importlib.util.spec_from_file_location("kostal_nachbau_a", _WURZEL / "dev" / "nachbau" / "kostal_wr" / "server.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)

ZEITEN = {"NACHSCHREIBEN_S": 0.1, "VORLAUF_S": 0.25, "NACHLAUF_S": 0.1, "MESSEN_S": 0.25, "SCHRITT_MIN_S": 0.6,
          "WARTEZEIT_MIN_S": 1}


class Wr:
    """So viel von ``WrLesen``, wie der Gerätetest braucht."""

    def __init__(self, port: int) -> None:
        self.ziel, self.werte, self.zuletzt = ("kostal", "127.0.0.1", port, 71), {}, None
        self.probe, self.probe_zeit = {"zustand": "bestanden"}, datetime.now(timezone.utc)
        self._sperre = asyncio.Lock()
        self.art = types.SimpleNamespace(dekoder=KL.Dekoder(False))
        self.art.dekoder.geprueft = True

    def ist(self, typ: str) -> bool:
        return typ == "kostal"

    def _melden(self) -> None:
        pass


class Abgerissen(unittest.TestCase):
    def lauf(self, waehrend, **nachbau):
        """Startet den Test, ruft ``waehrend(gt, nb)`` auf, wartet auf das Ende. → (Gerätetest, Nachbau)."""
        async def los():
            nb = N.Nachbau()
            port = await nb.start()
            nb.schreiben_erlaubt, nb.wartezeit_s = True, 1.0
            nb.werte[1080] = ("u16", 2)
            for k, v in nachbau.items():
                setattr(nb, k, v)
            entry = types.SimpleNamespace(
                options={GT.CONF_KT_ERLAUBT: True, GT.CONF_KT_BESTAETIGT: True, GT.CONF_KT_WARTEZEIT: 1,
                         GT.CONF_KT_NETZLADEN: True},
                runtime_data=None, async_create_background_task=lambda _h, coro, _n: asyncio.ensure_future(coro))
            hass = types.SimpleNamespace(loop=asyncio.get_running_loop(), config=types.SimpleNamespace(language="de"))
            gt = GT.Geraetetest(hass, entry, Wr(port))
            gt.schritt_s = 0.6
            LOGBUCH.clear()
            self.assertEqual(await gt.async_starten(), [])
            await waehrend(gt, nb)
            await asyncio.wait([gt._task], timeout=20)
            self.assertFalse(gt.laeuft)
            await nb.stop()
            return gt, nb
        with mock.patch.multiple(KG, **ZEITEN), mock.patch.object(KL, "ABSTAND_S", 0):
            return asyncio.run(asyncio.wait_for(los(), 30))

    @staticmethod
    async def _nichts(_gt, _nb):
        pass

    def test_ohne_stoerung_laeuft_durch(self):
        gt, _nb = self.lauf(self._nichts)
        self.assertEqual(gt.zustand, KG.FERTIG, gt.protokoll)
        self.assertEqual(len(gt.protokoll), len(KG.SCHRITTE))

    def test_einmal_abgerissen_laeuft_weiter(self):
        gt, nb = self.lauf(self._nichts, kappt_nach=2, kappt_noch=1)
        self.assertEqual(nb.kappt_noch, 0)  # ist wirklich einmal abgerissen
        self.assertEqual(gt.zustand, KG.FERTIG, gt.protokoll)

    def test_immer_abgerissen_lesefehler_mit_eintrag(self):
        gt, _nb = self.lauf(self._nichts, kappt_nach=2)
        self.assertEqual((gt.zustand, gt.gruende), (KG.ABBRUCH, ["lesefehler"]))
        letzter = gt.protokoll[-1]
        self.assertEqual((letzter["ergebnis"], letzter["grund"]), (KG.ABGEBROCHEN, "lesefehler"))
        self.assertEqual(letzter["rueckweg_fehler"], "IncompleteReadError")
        self.assertNotIn("rueckweg", letzter)
        self.assertIn("Rückweg nicht ganz geschrieben. Der Wechselrichter sollte nach seiner Wartezeit", LOGBUCH[-1])

    def test_knopf_und_rueckweg_abgerissen_mit_eintrag(self):
        async def stopp(gt, nb):
            while len(nb.geschrieben_werte) < 2 and gt.laeuft:
                await asyncio.sleep(0.02)
            nb.kappt_nach = 1
            await gt.async_abbrechen()
        gt, _nb = self.lauf(stopp)
        self.assertEqual((gt.zustand, gt.protokoll[-1]["grund"]), (KG.ABBRUCH, "knopf"), gt.protokoll)
        self.assertEqual(gt.protokoll[-1]["rueckweg_fehler"], "IncompleteReadError")

    def test_nach_dem_abbruch_wird_nichts_mehr_geschrieben(self):
        gt, nb = self.lauf(self._nichts, kappt_nach=2)
        self.assertEqual(gt.anfragen, len(nb.schreiben))  # jede Anfrage ist gezählt, danach kam keine


if __name__ == "__main__":
    unittest.main()
