"""Was der erste Gerätetest (Teil 1) von Kostal und SMA an den Wechselrichter schreibt, Runde für Runde – festgehalten vor
Teil 2 (Stufe 5). Alles Weitere darf daran nichts ändern: Beide Geräte haben genau diese Folge schon gesehen.

Läuft der ganze Ablauf gegen die Nachbauten in ``dev/nachbau``; Home Assistant ist durch das Nötigste ersetzt, die Zeiten sind
verkürzt. Eine Runde ist eine Verbindung; gleiche Runden hintereinander zählen einmal.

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
    spec = importlib.util.spec_from_file_location(f"{name}_folge", _WURZEL / "dev" / "nachbau" / name / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NK, NS = _nachbau("kostal_wr"), _nachbau("sma_wr")
KURZ = {"NACHSCHREIBEN_S": 0.1, "VORLAUF_S": 0.25}
AUTO_OFFEN = [(41259, 1438), (40793, 0), (40797, 0), (40795, 10000), (40799, 10000), (40801, 0)]

KOSTAL_GANZ = [
    [(1038, 0.0), (1040, 5000.0)],
    [(1038, 5000.0), (1040, 0.0)],
    [(1038, 500.0), (1040, 500.0)],
    [(1034, -500.0), (1038, 5000.0), (1040, 5000.0)],
    [(1034, 500.0), (1038, 5000.0), (1040, 5000.0)],
]
KOSTAL_RUECKWEG = [(1034, 0.0), (1038, 5000.0), (1040, 5000.0)]
SMA_GANZ = [
    AUTO_OFFEN,
    [(41259, 1438), (40793, 0), (40797, 0), (40795, 10000), (40799, 0), (40801, 0)],
    [(41259, 1438), (40793, 0), (40797, 0), (40795, 0), (40799, 10000), (40801, 0)],
    [(41259, 1438), (40793, 0), (40797, 0), (40795, 500), (40799, 500), (40801, 0)],
    [(40795, 500), (40793, 500), (41259, 2289), (40797, 0), (40799, 10000), (40801, 0)],
    [(40799, 500), (40797, 500), (41259, 2290), (40793, 0), (40795, 10000), (40801, 0)],
    AUTO_OFFEN,
    [(41259, 1438), (40793, 0), (40797, 0), (40795, 10000), (40799, 0), (40801, 0)],
]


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


def _merkend(basis: type) -> type:
    """Nachbau, der jede angenommene Schreib-Anfrage mit der Nummer der Verbindung merkt."""
    class Merkend(basis):
        def __init__(self) -> None:
            self.je_runde: dict[int, list] = {}
            super().__init__()

        def _schreiben(self, daten: bytes) -> bytes:
            n = len(self.geschrieben_werte)
            antwort = super()._schreiben(daten)
            for r, w in self.geschrieben_werte[n:]:
                self.je_runde.setdefault(self.verbindungen, []).append((r, w))
            return antwort

        def runden(self) -> list:
            """Ohne Wiederholungen, auch ohne eine erst angefangene (sonst bricht ``abbruch_nach`` einen Schritt zu früh ab)."""
            aus: list = []
            for _v, r in sorted(self.je_runde.items()):
                if not aus or aus[-1][:len(r)] != r:
                    aus.append(r)
            return aus
    return Merkend


class Teil1(unittest.TestCase):
    async def _los(self, nb, port_typ, klasse, options, schritt_s, abbruch_nach):
        typ, geraet = port_typ
        port = await nb.start()
        entry = types.SimpleNamespace(options=options, runtime_data=None,
                                      async_create_background_task=lambda _h, coro, _n: asyncio.ensure_future(coro))
        hass = types.SimpleNamespace(loop=asyncio.get_running_loop(), config=types.SimpleNamespace(language="de"))
        gt = klasse(hass, entry, Wr(typ, port, geraet))
        gt.schritt_s = schritt_s
        self.assertEqual(await gt.async_starten(), [])
        if abbruch_nach is not None:
            while len(nb.runden()) < abbruch_nach and gt.laeuft:
                await asyncio.sleep(0.01)
            await gt.async_abbrechen()
        await asyncio.wait([gt._task], timeout=25)
        self.assertFalse(gt.laeuft)
        await nb.stop()
        return gt, nb.runden()

    def kostal(self, netzladen=True, abbruch_nach=None):
        async def los():
            nb = _merkend(NK.Nachbau)()
            nb.schreiben_erlaubt, nb.wartezeit_s = True, 1.0
            nb.werte[1080] = ("u16", 2)
            options = {GK.CONF_KT_ERLAUBT: True, GK.CONF_KT_BESTAETIGT: True, GK.CONF_KT_WARTEZEIT: 1,
                       GK.CONF_KT_NETZLADEN: netzladen}
            return await self._los(nb, ("kostal", 71), GK.Geraetetest, options, 0.4, abbruch_nach)
        zeiten = {**KURZ, "NACHLAUF_S": 0.1, "MESSEN_S": 0.25, "SCHRITT_MIN_S": 0.4, "WARTEZEIT_MIN_S": 1}
        with mock.patch.multiple(GK.KG, **zeiten), mock.patch.object(GK.kostal_lesen, "ABSTAND_S", 0):
            return asyncio.run(asyncio.wait_for(los(), 30))

    def sma(self, netzladen=True, entladen=True, abbruch_nach=None):
        async def los():
            nb = _merkend(NS.Nachbau)()
            nb.schreiben_erlaubt, nb.rueckfall_s = True, 1.0
            nb.werte.update({31393: 0, 31395: 2000})
            options = {GS.CONF_SMT_ERLAUBT: True, GS.CONF_SMT_BESTAETIGT: True, GS.CONF_SMT_NETZLADEN: netzladen,
                       GS.CONF_SMT_ENTLADEN: entladen}
            return await self._los(nb, ("sma", 3), GS.GeraetetestSma, options, 0.4, abbruch_nach)
        original = GS.sma_lesen.Leser.__init__  # der Schreiber erbt ihn

        def schnell(selbst, *a, **kw):
            original(selbst, *a, **{**kw, "abstand_s": 0})
        with (mock.patch.multiple(GS.SG, **KURZ, NACHLAUF_S=1.5, SPERRE_S=(0.1, 0.8)),
              mock.patch.object(GS.sma_lesen.Leser, "__init__", schnell)):
            return asyncio.run(asyncio.wait_for(los(), 40))

    def test_kostal_ganz(self):
        gt, runden = self.kostal()
        self.assertEqual(gt.zustand, "fertig", gt.protokoll)
        self.assertEqual(runden, KOSTAL_GANZ)

    def test_kostal_ohne_netzladen(self):
        gt, runden = self.kostal(netzladen=False)
        self.assertEqual(gt.zustand, "fertig", gt.protokoll)
        self.assertEqual(runden, KOSTAL_GANZ[:3] + KOSTAL_GANZ[4:])

    def test_kostal_abbruch_je_schritt(self):
        for n in range(1, len(KOSTAL_GANZ) + 1):
            gt, runden = self.kostal(abbruch_nach=n)
            self.assertEqual(gt.gruende, ["knopf"], gt.protokoll)
            self.assertEqual(runden[-1], KOSTAL_RUECKWEG)
            voll = [r for r in runden[:-1] if len(r) == len(KOSTAL_GANZ[min(n, 5) - 1]) or r in KOSTAL_GANZ]
            self.assertEqual(voll[:n - 1], KOSTAL_GANZ[:n - 1])

    @unittest.skipIf(GS is None, "braucht Python 3.10 (wie Home Assistant)")
    def test_sma_ganz(self):
        gt, runden = self.sma()
        self.assertEqual(gt.zustand, "fertig", gt.protokoll)
        self.assertEqual(runden, SMA_GANZ)

    @unittest.skipIf(GS is None, "braucht Python 3.10 (wie Home Assistant)")
    def test_sma_ohne_netzladen_und_entladen(self):
        gt, runden = self.sma(netzladen=False, entladen=False)
        self.assertEqual(gt.zustand, "fertig", gt.protokoll)
        self.assertEqual(runden, SMA_GANZ[:4] + SMA_GANZ[6:])

    @unittest.skipIf(GS is None, "braucht Python 3.10 (wie Home Assistant)")
    def test_sma_abbruch(self):
        for n in range(2, 7):  # in Schritt 1 gibt es keinen Rückweg, dort steht ohnehin nur dieser Satz
            gt, runden = self.sma(abbruch_nach=n)
            self.assertEqual(gt.gruende, ["knopf"], gt.protokoll)
            self.assertEqual(runden[-1], AUTO_OFFEN)
            self.assertEqual(runden[:n - 1], SMA_GANZ[:n - 1])


if __name__ == "__main__":
    unittest.main()
