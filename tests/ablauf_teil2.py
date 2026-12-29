"""Gerüst für die Ablauf-Tests des zweiten Gerätetests (Kostal, SMA) gegen die Nachbauten in ``dev/nachbau``.

Der echte Ablauf läuft mit seinen echten Zeiten, aber auf einer **Uhr, die springt** (``Uhr``): Gibt es gerade nichts zu tun,
ist sofort der nächste Zeitpunkt da. Ein Lauf von einer Viertelstunde dauert so eine Zehntelsekunde, und nichts hängt daran,
wie schnell oder ausgelastet der Rechner ist. Darum laufen auch die Verbindungen zum Nachbau nicht über das Netz, sondern im
Speicher: Auf Pakete müsste die Uhr sonst warten. Der Nachbau selbst ist unverändert und liest dieselbe Uhr.

Home Assistant ist durch das Nötigste ersetzt. Die Module liegen unter einem eigenen Paketnamen, damit andere Testdateien
im selben Lauf ihnen keine zweite Kopie unterschieben.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib
import importlib.util
import logging
import os
import re
from pathlib import Path
import selectors
import struct
import sys
import types
from typing import Any
import unittest
from unittest import mock

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
_PAKET = "fbm_teil2"
LOGBUCH: list[str] = []
NACHGESEHEN = re.compile(r"Grenzen (nicht )?geprüft: |Limits (not )?checked: ")
INTERN_AB = re.compile(r" (Stell den Kostal erst ab \d\d:\d\d Uhr wieder auf intern|"
                       r"Do not switch the Kostal back to internal control before \d\d:\d\d), [^.]*\.$")
LANG_S = 6 * 3600.0  # so lange darf ein Lauf höchstens dauern (auf der Uhr, die springt)


# ---- Uhr und Leitungen -----------------------------------------------------------------------------------------------


class _Springer(selectors.SelectSelector):
    """Wartet nie: Statt zu schlafen, stellt er die Uhr vor."""

    uhr: Uhr

    def select(self, timeout: float | None = None) -> list[Any]:
        if timeout is None:
            raise RuntimeError("Der Ablauf wartet auf etwas, das nie kommt")
        self.uhr.jetzt += max(0.0, timeout)
        return super().select(0)


class _Leitung(asyncio.Transport):
    """Ein Ende einer Verbindung im Speicher."""

    def __init__(self, loop: asyncio.AbstractEventLoop, protokoll: asyncio.Protocol) -> None:
        super().__init__()
        self._loop, self._protokoll, self._zu, self.andere = loop, protokoll, False, self

    def write(self, daten: bytes) -> None:
        if not self._zu:
            self._loop.call_soon(self.andere._kommt_an, bytes(daten))

    def _kommt_an(self, daten: bytes) -> None:
        if not self._zu:
            self._protokoll.data_received(daten)

    def _ende(self) -> None:
        if not self._zu and not self._protokoll.eof_received():
            self.close()

    def is_closing(self) -> bool:
        return self._zu

    def close(self) -> None:
        if not self._zu:
            self._zu = True
            self._loop.call_soon(self._protokoll.connection_lost, None)
            self._loop.call_soon(self.andere._ende)

    abort = close

    def pause_reading(self) -> None:
        pass

    resume_reading = pause_reading


class _Server:
    def __init__(self, uhr: Uhr, ziel: tuple[str, int]) -> None:
        self.uhr, self.ziel = uhr, ziel
        self.sockets = [types.SimpleNamespace(getsockname=lambda: ziel)]

    def close(self) -> None:
        self.uhr.server.pop(self.ziel, None)

    async def wait_closed(self) -> None:
        pass


class Uhr(asyncio.SelectorEventLoop):
    """Ereignisschleife mit springender Uhr und Verbindungen im Speicher."""

    jetzt = 1000.0

    def __init__(self) -> None:
        springer = _Springer()
        springer.uhr = self
        self.server: dict[tuple[str, int], Callable[[], asyncio.Protocol]] = {}
        super().__init__(springer)

    def time(self) -> float:
        return self.jetzt

    async def create_server(self, protocol_factory, host=None, port=None, **_kw):  # noqa: ANN001, ANN201
        ziel = (host, port or 5000 + len(self.server))
        self.server[ziel] = protocol_factory
        return _Server(self, ziel)

    async def create_connection(self, protocol_factory, host=None, port=None, **_kw):  # noqa: ANN001, ANN201
        if (host, port) not in self.server:
            raise ConnectionRefusedError(f"kein Nachbau auf Port {port}")
        hier, dort = (_Leitung(self, p()) for p in (protocol_factory, self.server[host, port]))
        hier.andere, dort.andere = dort, hier
        dort._protokoll.connection_made(dort)
        hier._protokoll.connection_made(hier)
        return hier, hier._protokoll


# ---- Module ----------------------------------------------------------------------------------------------------------


def _ersatz() -> dict[str, types.ModuleType]:
    """Nur, was der Gerätetest von Home Assistant braucht."""
    m = {n: types.ModuleType(n) for n in (
        "homeassistant", "homeassistant.components", "homeassistant.components.logbook", "homeassistant.config_entries",
        "homeassistant.core", "homeassistant.util", "homeassistant.util.dt")}
    m["homeassistant.components.logbook"].async_log_entry = lambda _h, _n, text, *_a: LOGBUCH.append(text)
    m["homeassistant.config_entries"].ConfigEntry = object
    m["homeassistant.core"].HomeAssistant = object
    m["homeassistant.core"].callback = lambda f: f
    m["homeassistant.util.dt"].now = lambda: datetime.now(timezone.utc)
    m["homeassistant.util.dt"].utcnow = m["homeassistant.util.dt"].now
    m["homeassistant.util"].dt = m["homeassistant.util.dt"]
    return m


def _modul(name: str) -> Any:
    """None nur, wenn das Modul Python 3.10 braucht (wie Home Assistant) und hier ein älteres läuft."""
    try:
        return importlib.import_module(f"{_PAKET}.{name}")
    except TypeError:
        if sys.version_info >= (3, 10):
            raise
        return None


_pkg = types.ModuleType(_PAKET)
_pkg.__path__ = [str(_ORDNER)]
_ERSATZ = _ersatz()
with mock.patch.dict(sys.modules, {**_ERSATZ, _PAKET: _pkg}):
    TE = _modul("testergebnisse")
    GK, KG, KL = _modul("geraetetest"), _modul("kostal_geraetetest"), _modul("kostal_lesen")
    GS, SG, SL = _modul("geraetetest_sma"), _modul("sma_geraetetest"), _modul("sma_lesen")
    K2, S2, G2 = _modul("kostal_teil2"), _modul("sma_teil2"), _modul("geraetetest_teil2")
    _MODULE = {n: m for n, m in sys.modules.items() if n == _PAKET or n.startswith(f"{_PAKET}.")}
sys.modules.update(_MODULE)  # was der Ablauf erst unterwegs einbindet, sind dieselben Module

nur_neu = unittest.skipIf(None in (GK, GS, K2, S2, G2), "braucht Python 3.10 (wie Home Assistant)")


# ---- Nachbau, der mitschreibt ----------------------------------------------------------------------------------------


@dataclass
class Runde:
    """Eine Verbindung zum Nachbau. ``zustand`` ist nicht mehr „laeuft“, wenn der Rückweg schreibt."""

    nr: int
    schritt: str | None
    zustand: str  # „nachsehen“: 2.0 liest nach dem Lauf 1038 und 1040 (Kostal, Z-214)
    zeit: float
    versuche: list[int] = field(default_factory=list)  # Register jeder Schreib-Anfrage, auch abgelehnte
    geschrieben: list[tuple[int, float]] = field(default_factory=list)  # angenommen, in Reihenfolge
    gelesen: list[int] = field(default_factory=list)


def nachbau(name: str) -> type:
    """Der Nachbau ``dev/nachbau/<name>``, der jede Verbindung mit dem laufenden Schritt merkt. ``bei``: (Schritt, wievielte
    Verbindung darin, was dann geschieht); ``nach_schreiben``: dasselbe, sobald dieses Register angenommen ist."""
    spec = importlib.util.spec_from_file_location(f"{name}_teil2", _WURZEL / "dev" / "nachbau" / name / "server.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    modul.time = types.SimpleNamespace(monotonic=lambda: asyncio.get_running_loop().time())

    class Merkend(modul.Nachbau):
        def __init__(self) -> None:
            self.gt: Any = None
            self.runden: list[Runde] = []  # ohne das Nachsehen danach
            self.alle_runden: list[Runde] = []
            self.bei: list[tuple[str, int, Callable[[], Any]]] = []
            self.nach_schreiben: list[tuple[str, int, Callable[[], Any]]] = []
            super().__init__()

        def setzen(self, **schalter: Any) -> dict[str, Any]:
            """Schalter jetzt umlegen. → die alten Werte"""
            alt = {k: getattr(self, k) for k in schalter}
            for k, v in schalter.items():
                setattr(self, k, v)
            return alt

        def nur_in(self, schritt: str, danach: str, **schalter: Any) -> None:
            """Schalter nur von ``schritt`` an, bis ``danach`` beginnt."""
            def an() -> None:
                alt = self.setzen(**schalter)
                self.bei.append((danach, 1, lambda: self.setzen(**alt)))
            self.bei.append((schritt, 1, an))

        def im_schritt(self, schritt: str) -> list[Runde]:
            return [r for r in self.runden if r.schritt == schritt and r.zustand == "laeuft"]

        def _runde(self) -> Runde:
            if not self.alle_runden or self.alle_runden[-1].nr != self.verbindungen:
                nachsehen = not self.gt.laeuft and self.gt.zustand != "bereit" and hasattr(self.gt, "_nachsehen_task")
                r = Runde(self.verbindungen, None if nachsehen else self.gt.schritt,
                          "nachsehen" if nachsehen else self.gt.zustand, asyncio.get_running_loop().time())
                self.alle_runden.append(r)
                if not nachsehen:
                    self.runden.append(r)
                n = len(self.im_schritt(r.schritt)) if r.zustand == "laeuft" else 0
                for schritt, ab, fn in self.bei:
                    if (schritt, ab) == (r.schritt, n):
                        fn()
            return self.alle_runden[-1]

        def _antwort(self, funktion: int, daten: bytes) -> bytes | None:
            r = self._runde()
            register = struct.unpack(">H", daten[:2])[0]
            (r.gelesen if funktion in (3, 4) else r.versuche).append(register)
            n = len(self.geschrieben_werte)
            antwort = super()._antwort(funktion, daten)
            for paar in self.geschrieben_werte[n:]:
                r.geschrieben.append(paar)
                for schritt, reg, fn in list(self.nach_schreiben):
                    if (schritt, reg, "laeuft") == (r.schritt, paar[0], r.zustand):
                        self.nach_schreiben.remove((schritt, reg, fn))
                        fn()
            return antwort
    return Merkend


# ---- Ablauf ----------------------------------------------------------------------------------------------------------


class Speicher:
    """Nachgestellter Speicher: trägt mit den echten Regeln ein und merkt sich jeden Aufruf."""

    nur_lesen = geloescht = False

    def __init__(self) -> None:
        self.daten: dict[str, Any] = {}
        self.aufrufe: list[tuple[Any, Any]] = []

    def uebernehmen(self, rahmen: Any, lauf: Any, jetzt: datetime) -> str:
        self.aufrufe.append((rahmen, lauf))
        if not rahmen.vollstaendig:
            return "unvollstaendig"
        neu = TE.uebernehmen(self.daten, rahmen, lauf, jetzt)
        if neu == self.daten:
            return "nichts"
        self.daten = neu
        return "gespeichert"

    def ausmustern(self, _rahmen: Any) -> bool:
        return False


class Wr:
    """So viel von ``WrLesen``, wie ein Gerätetest braucht. ``speicher`` und ``rahmen`` fehlen ohne Speicher ganz."""

    def __init__(self, typ: str, port: int, geraet: int, probe: dict[str, Any], speicher: Speicher | None,
                 rahmen: Any) -> None:
        self.typ, self.ziel, self.werte, self.zuletzt = typ, (typ, "127.0.0.1", port, geraet), {}, None
        self.probe, self.probe_zeit = {"zustand": "bestanden", **probe}, datetime.now(timezone.utc)
        self._sperre = asyncio.Lock()
        self.art = types.SimpleNamespace(dekoder=KL.Dekoder(False), funktionen={})
        self.art.dekoder.geprueft = True
        if speicher is not None:
            self.speicher, self.rahmen = speicher, lambda: rahmen

    def ist(self, typ: str) -> bool:
        return typ == self.typ

    def _melden(self) -> None:
        pass


@dataclass
class Lauf:
    """Was nach einem Lauf zu prüfen ist."""

    gt: Any
    nb: Any
    speicher: Speicher | None
    rahmen: Any
    gruende: list[str]  # warum er nicht startete
    dauer_s: float
    danach: int  # Schreib-Anfragen in der Viertelstunde nach dem Ende
    log: list[str]
    nachgesehen: list[str]  # Zeilen aus dem Logbuch, ob 1038 und 1040 danach wieder offen sind
    fehler: list[str]  # Fehler im Protokoll von Home Assistant oder in der Ereignisschleife

    def eintrag(self, schritt: str) -> dict[str, Any]:
        """Der eine Eintrag eines Schritts (ohne den Abbruch)."""
        e = [p for p in self.gt.protokoll if p["schritt"] == schritt and p["ergebnis"] != "abgebrochen"]
        assert len(e) == 1, f"{schritt}: {self.gt.protokoll}"
        return e[0]

    def rueckwege(self) -> list[Runde]:
        """Verbindungen, die nach dem Abbruch noch schreiben wollten."""
        return [r for r in self.nb.runden if r.zustand != "laeuft" and r.versuche]

    def dauer(self, schritt: str) -> float:
        r = self.nb.im_schritt(schritt)
        return r[-1].zeit - r[0].zeit

    def rueckfall_nach(self, schritt: str, ab_w: float) -> float:
        """Von der letzten Verbindung, die schrieb, bis zur ersten danach, in der der Akku wieder mit ``ab_w`` entlud."""
        e, still = self.eintrag(schritt), [r for r in self.nb.im_schritt(schritt) if not r.versuche]
        letzte = [r for r in self.nb.runden if r.versuche and r.zeit < still[0].zeit][-1]
        verlauf = e.get("verlauf_still_w") or e["verlauf_w"]
        return next(r.zeit for r, w in zip(still, verlauf) if w is not None and w >= ab_w) - letzte.zeit


class _Fehlersammler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.texte: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.texte.append(logging.Formatter().format(record))


def laufen(nachbau_klasse: type, klasse: type, typ: str, geraet: int, options: dict[str, Any], probe: dict[str, Any],
           rahmen: Any, stellen: Callable[[Any, Any, Wr], None], mit_speicher: bool, teil: int,
           danach: Callable[[Callable[[], Any]], Awaitable[None]] | None = None) -> Lauf:
    """Ein ganzer Gerätetest von „starten“ bis eine Viertelstunde nach dem Ende. ``stellen(nb, gt, wr)`` stellt vorher den
    Nachbau ein und hängt an, was unterwegs geschehen soll. ``danach(neu)`` läuft gleich nach dem Ende; ``neu()`` baut den
    Gerätetest noch einmal, wie nach dem Neuladen von 2.0."""
    async def los() -> Lauf:
        loop = asyncio.get_running_loop()
        nb = nachbau_klasse()
        nb.schreiben_erlaubt = True
        speicher = Speicher() if mit_speicher else None
        wr = Wr(typ, await nb.start("127.0.0.1"), geraet, probe, speicher, rahmen)
        aufgaben: list[tuple[str, asyncio.Future]] = []

        def aufgabe(_h: Any, coro: Any, name: str) -> asyncio.Future:
            aufgaben.append((name, asyncio.ensure_future(coro)))
            return aufgaben[-1][1]
        entry = types.SimpleNamespace(options=options, runtime_data=None, entry_id="test",
                                      async_create_background_task=aufgabe)
        hass = types.SimpleNamespace(loop=loop, config=types.SimpleNamespace(language="de"), data={})
        gt = nb.gt = klasse(hass, entry, wr)
        stellen(nb, gt, wr)
        t0 = loop.time()
        gruende = await gt.async_starten(teil=teil)
        if not gruende:
            await asyncio.wait([gt._task], timeout=LANG_S)
            assert not gt.laeuft, f"läuft nach {LANG_S:.0f} s immer noch: {gt.schritt}"
        dauer, n = loop.time() - t0, len(nb.schreiben)
        if danach is not None:
            await danach(lambda: klasse(hass, entry, wr))
        await asyncio.sleep(900)
        if warten := [a for name, a in aufgaben if name.endswith("_grenzen") and not a.done()]:
            await asyncio.wait(warten, timeout=1800)  # Nachsehen mit langer Wartezeit
        await nb.stop()
        nachgesehen = [z for z in LOGBUCH if NACHGESEHEN.match(z)]
        x = Lauf(gt, nb, speicher, rahmen, gruende, dauer, len(nb.schreiben) - n,
                 [z for z in LOGBUCH if z not in nachgesehen], nachgesehen, sammler.texte)
        if rest := [a for _name, a in aufgaben if not a.done()]:  # was ``danach`` startete: nicht in den nächsten Test
            for a in rest:
                a.cancel()
            await asyncio.wait(rest, timeout=300)
        return x

    LOGBUCH.clear()
    sammler, logger = _Fehlersammler(), logging.getLogger(_PAKET)
    logger.addHandler(sammler)
    logger.propagate = False
    uhr = Uhr()
    uhr.set_exception_handler(lambda _l, k: sammler.texte.append(f"{k.get('message')}: {k.get('exception')!r}"))
    try:
        with mock.patch.dict(sys.modules, _ERSATZ):
            return uhr.run_until_complete(los())
    finally:
        logger.removeHandler(sammler)
        uhr.close()


def obergrenzen(modul: Any, gt_von: Callable[[], Any], merken: dict[str, set[float]]) -> Any:
    """Merkt sich je Schritt, wie viel Ladeleistung der Ablauf dem Schreiber erlaubt. Als ``with`` um den Lauf legen."""
    echt = modul.Schreiber

    def schreiber(*a: Any, **kw: Any) -> Any:
        s = echt(*a, **kw)
        merken.setdefault(gt_von().schritt, set()).add(s.laden_max_w)
        return s
    return mock.patch.object(modul, "Schreiber", schreiber)


def knopf(gt: Any) -> Callable[[], Any]:
    """„abbrechen“ drücken."""
    return lambda: asyncio.ensure_future(gt.async_abbrechen())


def weg(s: float) -> None:
    """Von jetzt an ``s`` Sekunden lang kommt keine neue Verbindung zustande."""
    loop = asyncio.get_running_loop()
    alt = dict(loop.server)
    loop.server.clear()
    loop.call_later(s, loop.server.update, alt)


def gemerkt(rahmen: Any, *rueckfaelle: tuple[str, str], befunde: tuple[tuple[str, str], ...] = ()) -> dict[str, Any]:
    """Speicher, in dem ein früherer Lauf (Teil 2) das schon stehen hat."""
    lauf = TE.Lauf(2, (), tuple(TE.Rueckfall(*r) for r in rueckfaelle), tuple(TE.Befund(*b) for b in befunde))
    return TE.uebernehmen({}, rahmen, lauf, datetime.now(timezone.utc))


def ohne_intern(zeile: str) -> str:
    """Die letzte Zeile eines Kostal-Laufs ohne den Satz, ab wann er wieder auf „Intern“ darf. Der muss dort stehen."""
    kurz, n = INTERN_AB.subn("", zeile)
    assert n == 1, zeile
    return kurz


def folge(runden: list[Runde], sortiert: bool = False) -> list[tuple[str | None, list[tuple[int, float]]]]:
    """(Schritt, Satz) je Verbindung, die im Lauf schrieb; gleiche hintereinander zählen einmal."""
    aus: list[tuple[str | None, list[tuple[int, float]]]] = []
    for r in runden:
        if r.geschrieben and r.zustand == "laeuft":
            satz = (r.schritt, sorted(r.geschrieben) if sortiert else list(r.geschrieben))
            if not aus or aus[-1] != satz:
                aus.append(satz)
    return aus


def folge_bis_abbruch(runden: list[Runde], soll: list[tuple[str, list[tuple[int, float]]]],
                      sortiert: bool = False) -> list[tuple[str | None, list[tuple[int, float]]]]:
    """Wie ``folge``, ohne eine erst angefangene Wiederholung: Der Abbruch darf mitten im Satz kommen."""
    letzte = [r for r in runden if r.geschrieben and r.zustand == "laeuft"][-1:]
    ganze = [s for schritt, s in soll if letzte and schritt == letzte[0].schritt]
    angefangen = [r for r in letzte if not any(len(r.geschrieben) == len(s) for s in ganze)
                  and any(set(r.geschrieben) < set(s) for s in ganze)]
    return folge([r for r in runden if r not in angefangen], sortiert)


class Ablauf(unittest.TestCase):
    """Was für jeden Lauf gilt, egal wie er ausgeht."""

    maxDiff = None
    erlaubt: tuple[int, ...] = ()  # Register, die der Test überhaupt schreiben darf

    def immer(self, x: Lauf, fehler_erwartet: bool = False, danach: int = 0) -> Lauf:
        """``danach``: so viele Werte schreibt nach dem Ende noch „Grenzen zurückstellen“."""
        self.assertFalse(x.gt.laeuft)
        self.assertEqual(x.danach, danach, "schreibt nach dem Ende weiter")
        self.assertLessEqual({r for _f, r in x.nb.schreiben}, set(self.erlaubt))
        self.assertEqual(x.gt.anfragen, len(x.nb.schreiben) - danach)
        self.assertLessEqual(len(x.rueckwege()) - bool(danach), 1, "mehr als ein Rückweg")
        if not fehler_erwartet:
            self.assertEqual(x.fehler, [])
        return x

    def gespeichert(self, x: Lauf) -> None:
        """Genau ein Mal, mit dem Rahmen vom Start."""
        self.assertEqual([(r, lauf.teil) for r, lauf in x.speicher.aufrufe], [(x.rahmen, 2)])
        self.assertEqual(x.gt.gespeichert, "gespeichert")

    def abgebrochen(self, x: Lauf, schritt: str, grund: str, ausnahme: int | None = None) -> dict[str, Any]:
        """Der Abbruch steht als letzter Eintrag im Protokoll. → dieser Eintrag"""
        letzter = x.gt.protokoll[-1]
        self.assertEqual((x.gt.zustand, x.gt.gruende), ("abgebrochen", [grund]), x.gt.protokoll)
        self.assertEqual((letzter["schritt"], letzter["ergebnis"], letzter["grund"], letzter["ausnahme"]),
                         (schritt, "abgebrochen", grund, ausnahme))
        return letzter

    def codes(self, x: Lauf, soll: dict[str, tuple[str, Any]]) -> None:
        """Schritt → (Feld, Wert) aus dem Protokoll, alle auf einmal verglichen."""
        self.assertEqual({s: (feld, x.eintrag(s).get(feld)) for s, (feld, _w) in soll.items()}, soll)

    def abstaende(self, runden: list[Runde], hoechstens_s: float = 12.0) -> None:
        """Zwischen zwei Verbindungen, die schreiben, liegen rund 10 s – sonst griffe der Wechselrichter ein."""
        zeiten = [r.zeit for r in runden if r.geschrieben]
        for a, b in zip(zeiten, zeiten[1:]):
            self.assertLessEqual(b - a, hoechstens_s)
