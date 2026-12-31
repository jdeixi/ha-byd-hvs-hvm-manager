"""Zell- und Frühwarnung beim Umschalten von „Nur beobachten“ auf „Aktiv“ (Z-236, nur 2.0, darum ohne Blueprint-Vergleich).

Beim Beobachten schickt 2.0 nichts. Was es dabei bemerkt hat, hat also niemand gesehen und darf danach nichts sperren. Eine
wirklich geschickte Meldung sperrt weiter, auch über einen Neustart.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import importlib
import os
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace
from typing import Any
import unittest
from unittest import mock

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE")
               or Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager")
_PAKET = "fbm_warnungen_stufen"


class _Irgendwas(ModuleType):
    """Modul von Home Assistant, von dem hier nur die Namen gebraucht werden."""

    __path__: list = []

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (), {"__init_subclass__": classmethod(lambda cls, **k: None), "__class_getitem__": classmethod(lambda cls, x: cls)})


def _laden() -> Any:
    ha = {"homeassistant"}
    for f in _ORDNER.glob("*.py"):
        for m in re.findall(r"^\s*(?:from|import) (homeassistant[\w.]*)", f.read_text(encoding="utf-8"), re.M):
            teile = m.split(".")
            ha.update(".".join(teile[:i]) for i in range(1, len(teile) + 1))
    module: dict[str, ModuleType] = {n: _Irgendwas(n) for n in ha}
    module["homeassistant.core"].callback = lambda f: f
    paket = ModuleType(_PAKET)
    paket.__path__ = [str(_ORDNER)]
    # aus sensor.py braucht die Frühwarnung nur, was hier ohnehin vorgegeben wird
    sensor = _Irgendwas(f"{_PAKET}.sensor")
    with mock.patch.dict(sys.modules, {**module, _PAKET: paket, f"{_PAKET}.sensor": sensor}):
        return importlib.import_module(f"{_PAKET}.warnungen")


W = _laden()
K = W.K
T0 = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
BEFUND = ["Modul 1: tiefste Zelle -200 mV"]


def _zeit(wert: str | None) -> datetime | None:
    return datetime.fromisoformat(wert) if wert else None


class Anlage:
    """Die Warnungen eines Eintrags mit eigener Uhr. ``gesendet``: was wirklich hinausging."""

    def __init__(self, stufe: str, gespeichert: dict[str, Any] | None = None) -> None:
        self.jetzt = T0
        self.gesendet: list[str] = []
        self.fehler = "0"
        self.da: bool | None = True
        self.optionen = {W.CONF_ZELL_STUFE: stufe, W.CONF_FRUEH_STUFE: stufe}
        self.werte = {"tiefste_zellspannung": 3.3, "zellen_spreizung": 20}
        self.store = SimpleNamespace(daten=gespeichert)
        self.store.async_delay_save = lambda f, _s: setattr(self.store, "daten", f())
        eintrag = SimpleNamespace(options=self.optionen, runtime_data=SimpleNamespace(),
                                  async_create_background_task=lambda _h, coro, _n: coro.close())
        hass = SimpleNamespace(config=SimpleNamespace(language="de"), states=SimpleNamespace(get=self._zustand),
                               loop=SimpleNamespace(call_soon=lambda f, *a: f(*a)))
        kennzahlen = SimpleNamespace(werte=self.werte, zellen={}, tuerme=1, je_turm=1)
        with mock.patch.object(W, "Store", lambda *_a: self.store):
            self.w = W.Warnungen(hass, eintrag, kennzahlen, None, None)
        d = gespeichert or {}
        self.w._zell_zuletzt, self.w.frueh_zuletzt = _zeit(d.get("zell_zuletzt")), _zeit(d.get("frueh_zuletzt"))
        self.w.letzte = {W.ZELL: d.get("zell_letzte"), W.FRUEH: d.get("frueh_letzte")}
        self.w._senden_und_merken = self._senden
        self.w.async_senden = lambda titel, text, *_a, **_k: self._senden("ausfall", titel, text)
        self.w._ids = dict(W._BYD_ERSATZ)
        self.w._gestartet = True
        self.mit(self.w._zell_neu)

    def _zustand(self, eid: str) -> Any:
        return SimpleNamespace(state=self.fehler if eid.endswith("error_number") else "50")

    def _senden(self, art: str, _titel: str, _text: str) -> Any:
        self.gesendet.append(art)

        async def nichts() -> None:
            return None

        return nichts()

    def mit(self, f: Any, *a: Any) -> Any:
        with mock.patch.multiple(W, async_track_state_change_event=lambda *_a: lambda: None,
                                 async_track_point_in_time=lambda *_a: lambda: None,
                                 async_track_time_change=lambda *_a, **_k: lambda: None), \
                mock.patch.multiple(W, dt_util=SimpleNamespace(now=lambda: self.jetzt, utcnow=lambda: self.jetzt)), \
                mock.patch.object(W.pruefung, "akku_da", lambda _h: self.da), \
                mock.patch.object(K, "frueh_befunde", lambda *_a: BEFUND), \
                mock.patch.object(K, "zell_meldung", lambda grund, *_a, **_k: (grund, grund)):
            return f(*a)

    def stufe(self, neu: str) -> None:
        self.optionen.update({W.CONF_ZELL_STUFE: neu, W.CONF_FRUEH_STUFE: neu})
        self.mit(self.w.apply)

    def nach(self, **dauer: float) -> None:
        self.jetzt += timedelta(**dauer)
        self.mit(self.w._frist, self.jetzt)

    def zelle(self, volt: float) -> None:
        self.werte["tiefste_zellspannung"] = volt
        self.mit(self.w._kennzahlen_neu)

    def pruefen(self) -> None:
        """Prüfzeit der Frühwarnung."""
        self.w.frueh_quellen = lambda: None
        self.mit(lambda: asyncio.run(self.w._pruefen(self.jetzt)))

    def ausfall(self, minuten: int) -> None:
        for _ in range(minuten):
            self.jetzt += timedelta(minutes=1)
            self.mit(self.w._ausfall_pruefen, self.jetzt)


class Zellwarnung(unittest.TestCase):
    def test_beobachtet_sperrt_die_erste_echte_nicht(self) -> None:
        a = Anlage("beobachten")
        a.zelle(2.7)
        a.nach(minutes=2)
        self.assertEqual((a.gesendet, a.w.letzte[W.ZELL]["stufe"]), ([], "beobachten"))
        a.zelle(3.3)
        a.stufe("aktiv")
        a.nach(minutes=30)
        self.assertEqual(a.gesendet, [])  # nichts steht an, also kommt auch nichts nach
        a.zelle(2.7)
        a.nach(minutes=2)
        self.assertEqual(a.gesendet, [W.ZELL])

    def test_steht_beim_umschalten_noch_an(self) -> None:
        for vorher in ("beobachten", "aus"):
            with self.subTest(vorher=vorher):
                a = Anlage(vorher)
                a.zelle(2.7)
                a.nach(minutes=2)
                a.stufe("aktiv")
                self.assertEqual(a.gesendet, [])  # die Wartezeit gilt auch hier
                a.nach(minutes=2)
                self.assertEqual(a.gesendet, [W.ZELL])
                a.stufe("aktiv")  # ein anderer Dialog wird gespeichert: nicht noch einmal
                a.nach(minutes=30)
                self.assertEqual(a.gesendet, [W.ZELL])

    def test_geschickte_sperrt_weiter(self) -> None:
        a = Anlage("aktiv")
        a.zelle(2.7)
        a.nach(minutes=2)
        self.assertEqual(a.gesendet, [W.ZELL])
        a.stufe("beobachten")
        a.stufe("aktiv")
        a.nach(minutes=2)
        self.assertEqual(a.gesendet, [W.ZELL])

    def test_umgeschaltet_waehrend_ha_aus_war(self) -> None:
        for stufe, soll in (("beobachten", [W.ZELL]), ("aktiv", [])):
            with self.subTest(damals=stufe):
                a = Anlage(stufe)
                a.zelle(2.7)
                a.nach(minutes=2)
                b = Anlage("aktiv", a.store.daten)
                b.jetzt = a.jetzt
                b.zelle(3.3)
                b.zelle(2.7)
                b.nach(minutes=2)
                self.assertEqual(b.gesendet, soll)


class Fruehwarnung(unittest.TestCase):
    def test_wiederholzeit(self) -> None:
        a = Anlage("beobachten")
        a.pruefen()
        self.assertEqual((a.gesendet, a.w.frueh_zuletzt), ([], T0))
        a.stufe("aktiv")
        a.jetzt += timedelta(days=1)
        a.pruefen()
        self.assertEqual(a.gesendet, [W.FRUEH])  # nur beobachtet: zählt nicht
        for tag, soll in ((2, 1), (7, 1), (8, 2)):
            a.jetzt = T0 + timedelta(days=tag)
            a.pruefen()
            self.assertEqual(len(a.gesendet), soll, tag)


class Ausfall(unittest.TestCase):
    def test_mitten_im_ausfall_auf_aktiv(self) -> None:
        a = Anlage("beobachten")
        a.da = False
        a.ausfall(40)
        self.assertEqual(a.gesendet, [])
        a.stufe("aktiv")
        a.ausfall(5)
        self.assertEqual(a.gesendet, ["ausfall"])  # einmal, nicht jede Minute

    def test_aktiv_von_anfang_an(self) -> None:
        a = Anlage("aktiv")
        a.da = False
        a.ausfall(K.AUSFALL_MIN)
        self.assertEqual(a.gesendet, [])
        a.ausfall(60)
        self.assertEqual(a.gesendet, ["ausfall"])


if __name__ == "__main__":
    unittest.main()
