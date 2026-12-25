"""Nachbau eines Wechselrichters als eigener Prozess auf diesem Rechner, für dev/steuern_ha.mjs.

    python3 dev/nachbau_aussen.py kostal|sma

Der Nachbau im Wegwerf-HA (dev/nachbau/kostal_wr, sma_wr) lebt in Home Assistant und stirbt mit ihm. Was 2.0 beim Neustart
als Letztes schreibt und was nach einem harten Ende am Gerät steht, lässt sich damit nicht sehen. Hier läuft derselbe
``server.py`` unverändert außerhalb des Containers, nur auf 127.0.0.1 und auf einem freien Port.

Je Zeile ein Auftrag als JSON auf der Eingabe, je Zeile eine Antwort. Die erste Zeile der Ausgabe nennt den Port. Endet die
Eingabe, endet der Prozess. Aufträge (``{"nr": 1, "tu": …, "daten": …}``):

- ``setzen``: ``werte`` und Schalter wie bei ``kostal_wr.setzen`` bzw. ``sma_wr.setzen``
- ``zustand``: wie ``….zustand``, dazu ``akku_w`` und ``log``: jedes angenommene Schreiben als
  [Zeit in ms, Register, Wert, vom zweiten Programm?]
- ``zuruecksetzen``: alles ab Werk, Zähler und ``log`` leer
- ``zweites_programm``: ``satz`` [[Register, Wert], …] alle ``alle_s`` Sekunden schreiben; ohne ``satz`` Schluss
- ``stoppen``: trennt alle Verbindungen und nimmt keine mehr an, wie ein Gerät, das gerade eine neue Firmware einspielt
- ``starten``: danach am selben Port wieder da, mit den Werten wie bei ``setzen``. Einen Befehl von vorher kennt er nicht
  mehr, Zähler und ``log`` laufen weiter

Nur Testdaten.
"""

from __future__ import annotations

import asyncio
from copy import copy
import importlib.util
import json
from pathlib import Path
import struct
import sys
import time
from typing import Any


def server_laden(typ: str) -> Any:
    """``server.py`` allein: Das Paket daneben braucht Home Assistant."""
    datei = Path(__file__).resolve().parent / "nachbau" / f"{typ}_wr" / "server.py"
    spec = importlib.util.spec_from_file_location(f"nachbau_{typ}", datei)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modul
    spec.loader.exec_module(modul)
    return modul


# Was ein Gerät beim Neustart vergisst: der Befehl, der gerade gilt
VERGISST: dict[str, dict[str, Any]] = {
    "kostal": {"befehl": {}, "wirkt": {}, "extern_bis": None, "rueckfaelle": 0},
    "sma": {"fenster": {}, "_laedt_noch": 0.0, "_stoss_bis": 0.0}}


class Aussen:
    def __init__(self, typ: str) -> None:
        self.typ = typ
        self.modul = server_laden(typ)
        self.nb = self.modul.Nachbau()
        self.log: list[list[Any]] = []
        self._fremd = False
        self._zweites: asyncio.Task | None = None
        self._echt = self.nb._schreiben
        self.nb._schreiben = self._schreiben
        self.port = 0
        self._offen: set[asyncio.StreamWriter] = set()
        self._echte_verbindung = self.nb._verbindung
        self.nb._verbindung = self._verbindung

    def _schreiben(self, daten: bytes) -> bytes:
        n = len(self.nb.geschrieben_werte)
        antwort = self._echt(daten)
        zeit = int(time.time() * 1000)
        self.log += [[zeit, r, w, self._fremd] for r, w in self.nb.geschrieben_werte[n:]]
        return antwort

    async def _verbindung(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        self._offen.add(w)
        try:
            await self._echte_verbindung(r, w)
        finally:
            self._offen.discard(w)

    async def stoppen(self, _daten: dict[str, Any]) -> None:
        self.nb._server.close()  # ohne ``wait_closed``: Das wartet je nach Python auf die offenen Verbindungen
        self.nb._server = None
        for w in list(self._offen):
            w.close()

    async def starten(self, daten: dict[str, Any]) -> None:
        for name, wert in VERGISST[self.typ].items():
            setattr(self.nb, name, copy(wert))
        self.setzen(daten)
        self.port = await self.nb.start("127.0.0.1", self.port)

    def setzen(self, daten: dict[str, Any]) -> None:
        for register, wert in (daten.pop("werte", None) or {}).items():
            self.nb.werte[int(register)] = ((str(wert[0]), wert[1]) if self.typ == "kostal" else int(wert) & 0xFFFFFFFF)
        for name, wert in daten.items():
            setattr(self.nb, name, type(getattr(self.nb, name))(wert))  # unbekannter Name: Fehler

    def zustand(self, _daten: dict[str, Any]) -> dict[str, Any]:
        nb = self.nb
        akku_w = nb._akku_w(float(nb.werte[582][1])) if self.typ == "kostal" else nb.akku_w()
        return {**nb.zustand(), "akku_w": akku_w, "log": self.log}

    def zuruecksetzen(self, _daten: dict[str, Any]) -> None:
        self.zweites_programm({})
        for name, wert in vars(self.modul.Nachbau()).items():
            if name not in ("_server", "offen", "hoechstens_offen"):
                setattr(self.nb, name, wert)
        self.log.clear()

    def zweites_programm(self, daten: dict[str, Any]) -> None:
        if self._zweites is not None:
            self._zweites.cancel()
            self._zweites = None
        if daten.get("satz"):
            self._zweites = asyncio.get_running_loop().create_task(self._immer_wieder(daten["satz"], float(daten["alle_s"])))

    async def _immer_wieder(self, satz: list[list[float]], alle_s: float) -> None:
        while True:
            for register, wert in satz:
                roh = (struct.pack(">2H", *self.modul.worte("f32", wert, self.nb.abcd)) if self.typ == "kostal"
                       else struct.pack(">I", int(wert)))
                self._fremd = True
                try:
                    self.nb._schreiben(struct.pack(">HHB", int(register), 2, 4) + roh)
                finally:
                    self._fremd = False
            await asyncio.sleep(alle_s)


async def main(typ: str) -> None:
    aussen = Aussen(typ)
    tun = {f.__name__: f for f in (aussen.setzen, aussen.zustand, aussen.zuruecksetzen, aussen.zweites_programm,
                                   aussen.stoppen, aussen.starten)}
    await aussen.starten({})
    print(json.dumps({"port": aussen.port}), flush=True)
    while zeile := await asyncio.get_running_loop().run_in_executor(None, sys.stdin.readline):
        auftrag = json.loads(zeile)
        antwort: dict[str, Any] = {"nr": auftrag["nr"]}
        try:
            ergebnis = tun[auftrag["tu"]](auftrag.get("daten") or {})
            antwort["antwort"] = await ergebnis if asyncio.iscoroutine(ergebnis) else ergebnis
        except Exception as err:  # noqa: BLE001 – der Test soll den Fehler sehen, der Nachbau weiterlaufen
            antwort["fehler"] = f"{type(err).__name__}: {err}"
        print(json.dumps(antwort), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("kostal", "sma"):
        sys.exit("Aufruf: python3 dev/nachbau_aussen.py kostal|sma")
    asyncio.run(main(sys.argv[1]))
