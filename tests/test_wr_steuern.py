"""Schreib-Takt mit Home Assistant (``wr_steuern.WrSteuern``) gegen die Nachbauten in ``dev/nachbau``: Was kommt wann am
Wechselrichter an, was steht danach im Speicher der Sperren, was geschieht mit dem Akku-Modus?

Echt sind ``WrLesen``, der Speicher der Testergebnisse, der Gerätetest, der ``Takt`` und die Schreiber; ersetzt ist nur Home
Assistant. Die Uhr ist echt. Verkürzt wird je Test nur das Feld der ``Werte``, auf das er wartet, alles andere behält seine
Zeit. Geprüft wird, was am Nachbau ankommt, und der Zustand des ``Takt`` (jeder neue wird mitgeschrieben).

Was die Schnittstelle offen lässt (wie ``WrSteuern`` geladen und gestartet wird), steht nur in ``Anlage._starten``.

    python3 -m unittest discover -s tests -p "test_wr_steuern.py" -v
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
from contextvars import ContextVar
import copy
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
import enum
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import itertools
import json
import logging
import os
from pathlib import Path
import sys
import types
from typing import Any
import unittest
from unittest import mock

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
_PAKET = "fbm_wrs"
logging.getLogger(_PAKET).addHandler(logging.NullHandler())
logging.getLogger(_PAKET).propagate = False

AUTO, LADEN, ENTLADEN = "auto", "charge_from_grid", "discharge_to_grid"
KEIN_ENTLADEN, KEIN_LADEN = "block_discharging", "block_charging"
ROLLE = {LADEN: "netz_laden", ENTLADEN: "netz_entladen"}
HELFER, SOC = "input_select.akku_modus", "sensor.byd_state_of_charge"
H_AUTO, H_LADEN, H_ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"
SPERREN_DATEI = "byd_hvs_manager_steuern"
EINTRAG = "eintrag1"
AKKU_STEUERUNG = "akku-steuerung"  # damit ruft sie, siehe ``Verbund.kennung``


# ---- Home Assistant, so viel davon nötig ist -------------------------------------------------------------------------

@dataclass
class Umfeld:
    """Was für eine Anlage gilt: verkürzte Zeiten und jeder ``Takt``, der gebildet wird."""

    werte: dict[str, Any] = field(default_factory=dict)
    abstand_s: float = 0.0
    zeit_s: float | None = None
    takte: list[Any] = field(default_factory=list)
    zu_frueh: list[str] = field(default_factory=list)  # neu gebildet, solange der alte noch beschäftigt war


UMFELD: ContextVar[Umfeld | None] = ContextVar("umfeld", default=None)
VORGESTELLT = [0.0]  # so viele Sekunden geht die Uhr von Home Assistant vor


class Context:
    def __init__(self, user_id=None, parent_id=None, id=None):  # noqa: A002 – heißt in Home Assistant so
        self.user_id, self.parent_id, self.id = user_id, parent_id, id or os.urandom(8).hex()


class Event:
    def __init__(self, event_type, data=None, context=None):
        self.event_type, self.data, self.context = event_type, data or {}, context or Context()
        self.time_fired = _jetzt()


class State:
    def __init__(self, entity_id, state, attributes=None, context=None):
        self.entity_id, self.state, self.attributes = entity_id, state, attributes or {}
        self.context, self.name = context or Context(), entity_id
        self.domain, self.object_id = entity_id.split(".", 1)
        self.last_changed = self.last_updated = self.last_reported = _jetzt()


class HassJob:
    def __init__(self, target, name=None, *, cancel_on_shutdown=None, job_type=None):
        self.target, self.name, self.cancel_on_shutdown, self.job_type = target, name, cancel_on_shutdown, job_type


class CoreState(enum.Enum):
    not_running, starting, running, stopping, final_write, stopped = (
        "NOT_RUNNING", "STARTING", "RUNNING", "STOPPING", "FINAL_WRITE", "STOPPED")


class HomeAssistantError(Exception):
    def __init__(self, *args, translation_domain=None, translation_key=None, translation_placeholders=None):
        super().__init__(*args)
        self.translation_domain, self.translation_key = translation_domain, translation_key
        self.translation_placeholders = translation_placeholders


class ServiceValidationError(HomeAssistantError):
    pass


def _jetzt() -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=VORGESTELLT[0])


class Store:
    """Wie ``homeassistant.helpers.storage.Store``; die Datei liegt in ``hass.platte``, sie übersteht einen Neustart."""

    def __init__(self, hass, version, key, *_a, **_kw):
        self.hass, self.version, self.key = hass, version, key

    async def async_load(self):
        await asyncio.sleep(0)
        if (fehler := self.hass.ladefehler.get(self.key)) is not None:
            raise fehler
        datei = self.hass.platte.get(self.key)
        return None if datei is None else copy.deepcopy(datei["data"])

    async def async_save(self, data):
        await asyncio.sleep(0)
        self._schreiben(data)

    def _schreiben(self, data):
        self.hass.platte[self.key] = {"version": self.version, "data": copy.deepcopy(data)}

    def async_delay_save(self, data_func, delay=0):
        self.hass.verzoegert.append((self.key, delay))
        self.hass.spaeter(delay, lambda _t: self._schreiben(data_func()))

    async def async_remove(self):
        self.hass.platte.pop(self.key, None)


class Staende:
    def __init__(self, hass):
        self.hass, self.fest, self.folgt = hass, {}, {}

    def get(self, eid):
        if eid not in self.fest and eid in self.folgt:
            return State(eid, self.folgt[eid]())
        return self.fest.get(eid)

    def is_state(self, eid, wert):
        return (s := self.get(eid)) is not None and s.state == wert

    def async_all(self, _domain=None):
        return list(self.fest.values())

    def async_set(self, eid, wert, attributes=None, force_update=False, context=None):
        alt, neu = self.get(eid), State(eid, wert, attributes, context)
        self.fest[eid] = neu
        if alt is None or alt.state != wert:
            daten = {"entity_id": eid, "old_state": alt, "new_state": neu}
            self.hass.bus.async_fire("state_changed", daten, context=neu.context)


class Bus:
    def __init__(self, hass):
        self.hass, self.hoerer = hass, []

    def async_listen(self, art, fn, *_a, **_kw):
        eintrag = (art, fn)
        self.hoerer.append(eintrag)
        return lambda: self.hoerer.remove(eintrag) if eintrag in self.hoerer else None

    def async_listen_once(self, art, fn, *_a, **_kw):
        def einmal(event):
            weg()
            return _ziel(fn)(event)
        weg = self.async_listen(art, einmal)
        return weg

    def async_fire(self, art, daten=None, origin=None, context=None, time_fired=None):
        event = Event(art, daten, context)
        return [t for a, fn in list(self.hoerer) if a == art and (t := self.hass.rufen(fn, event)) is not None]


class Dienste:
    """Stellt Auswahlen und Zahlen wirklich um und zählt Meldungen."""

    def __init__(self, hass):
        self.hass, self.rufe = hass, []

    def has_service(self, _domain, _dienst):
        return True

    async def async_call(self, domain, dienst, daten=None, blocking=False, context=None, target=None, **_kw):
        daten = {**(daten or {}), **(target or {})}
        self.rufe.append((domain, dienst, daten))
        if domain == "notify" or (domain, dienst) == ("persistent_notification", "create"):
            self.hass.meldungen.append((daten.get("title"), daten.get("message")))
        eids = daten.get("entity_id") or []
        for eid in [eids] if isinstance(eids, str) else eids:
            if dienst == "select_option":
                self.hass.states.async_set(eid, daten["option"], context=context)


class Uhr:
    """``hass.loop``, wenn ein Test die Uhr vorstellt: sonst die echte Schleife."""

    def __init__(self, loop):
        self._loop = loop

    def time(self):
        return self._loop.time() + VORGESTELLT[0]

    def call_at(self, when, *a, **kw):
        return self._loop.call_at(when - VORGESTELLT[0], *a, **kw)

    def __getattr__(self, name):
        return getattr(self._loop, name)


def _ziel(fn):
    return getattr(fn, "target", fn)


class Hass:
    def __init__(self, platte, uhr=False):
        loop = asyncio.get_running_loop()
        self.loop = Uhr(loop) if uhr else loop
        self.platte, self.ladefehler, self.verzoegert = platte, {}, []
        self.data: dict[str, Any] = {}
        self.config = types.SimpleNamespace(language="de")
        self.config_entries = types.SimpleNamespace(async_update_entry=lambda *_a, **_kw: None, async_entries=lambda *_a: [])
        self.state = CoreState.running
        self.states, self.bus, self.services = Staende(self), Bus(self), Dienste(self)
        self.kennungen: dict[tuple[str, str], str] = {}  # (Domain, unique_id) → Entitäts-ID
        self.meldungen: list[tuple[str | None, str | None]] = []
        self.logbuch: list[str] = []
        self.hintergrund: set[asyncio.Task] = set()
        self.aufgaben: set[asyncio.Task] = set()
        self.fehler: list[BaseException] = []
        self.stopp_jobs: list[tuple[Any, tuple]] = []
        self._zeitgeber: set[asyncio.TimerHandle] = set()

    is_running = property(lambda self: self.state in (CoreState.starting, CoreState.running))
    is_stopping = property(lambda self: self.state in (CoreState.stopping, CoreState.final_write))

    def _aufgabe(self, coro, menge):
        t = asyncio.ensure_future(coro)
        menge.add(t)

        def fertig(t):
            menge.discard(t)
            if not t.cancelled() and t.exception() is not None:
                self.fehler.append(t.exception())
        t.add_done_callback(fertig)
        return t

    def async_create_task(self, coro, name=None, eager_start=True):
        return self._aufgabe(coro, self.aufgaben)

    def async_create_background_task(self, coro, name=None, eager_start=True):
        return self._aufgabe(coro, self.hintergrund)

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)

    def rufen(self, fn, *args):
        """Wie ``async_run_hass_job``: eine Aufgabe, falls etwas zu erwarten ist, sonst None."""
        r = _ziel(fn)(*args)
        return self.async_create_task(r) if inspect.iscoroutine(r) else None

    async_run_hass_job = async_run_job = async_add_job = rufen

    def async_add_shutdown_job(self, job, *args):
        eintrag = (job, args)
        self.stopp_jobs.append(eintrag)
        return lambda: self.stopp_jobs.remove(eintrag) if eintrag in self.stopp_jobs else None

    def spaeter(self, s, fn):
        s = s.total_seconds() if isinstance(s, timedelta) else float(s)

        def ablaufen():
            self._zeitgeber.discard(h)
            self.rufen(fn, _jetzt())
        h = asyncio.get_running_loop().call_later(max(0.0, s), ablaufen)
        self._zeitgeber.add(h)
        return h.cancel

    def immer_wieder(self, abstand, fn):
        weg: list[Any] = [None]

        def ablaufen(t):
            weg[0] = self.spaeter(abstand, ablaufen)
            return _ziel(fn)(t)
        weg[0] = self.spaeter(abstand, ablaufen)
        return lambda: weg[0]()

    async def stufe_1(self):
        """Home Assistant wird beendet, erster Schritt: die Stopp-Aufgaben, höchstens 20 s (``core.async_stop``)."""
        self.state = CoreState.stopping
        if laufend := [t for job, args in list(self.stopp_jobs) if (t := self.rufen(job, *args)) is not None]:
            await asyncio.wait(laufend, timeout=20)

    async def stufe_2(self):
        """Danach: Hintergrund-Aufgaben abbrechen und erst dann ``homeassistant_stop`` melden."""
        self.hintergrund_abbrechen()
        await asyncio.sleep(0)
        if laufend := self.bus.async_fire("homeassistant_stop"):
            await asyncio.wait(laufend, timeout=20)

    def hintergrund_abbrechen(self):
        for t in list(self.hintergrund):
            t.cancel()

    async def ende(self):
        for h in self._zeitgeber:
            h.cancel()
        rest = [*self.hintergrund, *self.aufgaben]
        for t in rest:
            t.cancel()
        if rest:
            await asyncio.wait(rest, timeout=5)


class Register:
    def __init__(self, hass):
        self.hass = hass

    def async_get_entity_id(self, domain, _plattform, unique_id):
        return self.hass.kennungen.get((domain, unique_id))

    def async_get(self, eid):
        return next((types.SimpleNamespace(entity_id=e, unique_id=u, platform="byd_hvs_manager", domain=d)
                     for (d, u), e in self.hass.kennungen.items() if e == eid), None)

    def async_remove(self, eid):
        self.hass.kennungen = {k: e for k, e in self.hass.kennungen.items() if e != eid}


def _zustaende_verfolgen(hass, eids, fn, *_a, **_kw):
    eids = {eids} if isinstance(eids, str) else set(eids)
    return hass.bus.async_listen("state_changed", lambda ev: _ziel(fn)(ev) if ev.data["entity_id"] in eids else None)


def _nach_dem_start(hass, fn):
    hass.rufen(fn, hass)
    return lambda: None


class _Irgendwas(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return name.lower()


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Jedes ``homeassistant.…``: Was hier nachgestellt ist, bekommt der Import so, alles andere als Platzhalter."""

    def __init__(self):
        eine_meldung = lambda hass, message, title=None, *_a, **_kw: hass.meldungen.append((title, message))  # noqa: E731
        ein_eintrag = lambda hass, _name, text, *_a, **_kw: hass.logbuch.append(text)  # noqa: E731
        self.echt: dict[str, dict[str, Any]] = {
            "core": {"callback": lambda f: setattr(f, "_hass_callback", True) or f, "Context": Context, "Event": Event,
                     "State": State, "HassJob": HassJob, "CoreState": CoreState, "HomeAssistant": Hass},
            "exceptions": {"HomeAssistantError": HomeAssistantError, "ServiceValidationError": ServiceValidationError},
            "helpers.storage": {"Store": Store},
            "helpers.start": {"async_at_started": _nach_dem_start, "async_at_start": _nach_dem_start},
            "helpers.event": {
                "async_call_later": lambda hass, s, fn: hass.spaeter(s, fn),
                "async_track_time_interval": lambda hass, fn, abstand, **_kw: hass.immer_wieder(abstand, fn),
                "async_track_point_in_time": lambda hass, fn, zeit: hass.spaeter(zeit - _jetzt(), fn),
                "async_track_point_in_utc_time": lambda hass, fn, zeit: hass.spaeter(zeit - _jetzt(), fn),
                "async_track_time_change": lambda *_a, **_kw: lambda: None,
                "async_track_state_change_event": _zustaende_verfolgen},
            "helpers.entity_registry": {"async_get": Register,
                                        "async_entries_for_config_entry": lambda reg, _id: [
                                            reg.async_get(e) for e in reg.hass.kennungen.values()]},
            "util.dt": {"now": _jetzt, "utcnow": _jetzt, "as_local": lambda d: d, "as_utc": lambda d: d, "UTC": timezone.utc,
                        "utc_from_timestamp": lambda s: datetime.fromtimestamp(s, timezone.utc),
                        "parse_datetime": lambda s: datetime.fromisoformat(s)},
            "components.logbook": {"async_log_entry": ein_eintrag, "log_entry": ein_eintrag},
            "components.persistent_notification": {"async_create": eine_meldung, "create": eine_meldung,
                                                   "async_dismiss": lambda *_a, **_kw: None},
        }

    def find_spec(self, name, _path=None, _target=None):
        if name != "homeassistant" and not name.startswith("homeassistant."):
            return None
        return importlib.machinery.ModuleSpec(name, self, is_package=True)

    def create_module(self, _spec):
        return None

    def exec_module(self, modul):
        kurz = modul.__name__.partition(".")[2]
        modul.__dict__.update(self.echt.get(kurz, {}))

        def fehlt(name):
            if name.startswith("__"):
                raise AttributeError(name)
            if kurz == "const" and name.isupper():
                wert: Any = name.partition("_")[2].lower() or name.lower()
            elif name[0].islower() and kurz in ("", "helpers", "util", "components"):  # ein Untermodul
                return importlib.import_module(f"{modul.__name__}.{name}")
            elif kurz == "exceptions":
                wert = type(name, (HomeAssistantError,), {})
            else:
                wert = _Irgendwas(name, (), {"__init__": lambda *_a, **_kw: None,
                                             "__class_getitem__": classmethod(lambda cls, _x: cls)})
            setattr(modul, name, wert)
            return wert
        modul.__getattr__ = fehlt


@contextlib.contextmanager
def ersatz():
    """Home Assistant ist ersetzt, auch wenn das Image eines mitbringt. Gilt auch während der Tests: Manches importiert erst
    dort."""
    with mock.patch.dict(sys.modules, _MODULE):
        for name in [n for n in sys.modules if n.partition(".")[0] == "homeassistant" and n not in _MODULE]:
            del sys.modules[name]
        sys.meta_path.insert(0, _FINDER)
        try:
            yield
        finally:
            sys.meta_path.remove(_FINDER)
            _MODULE.update({n: m for n, m in sys.modules.items() if n.partition(".")[0] in ("homeassistant", _PAKET)})


_FINDER = _Finder()
_MODULE: dict[str, types.ModuleType] = {}


def _umhuellen(modul):
    """``werte`` mit den Verkürzungen der Anlage."""
    original = modul.werte

    def werte(*a, **kw):
        u = UMFELD.get()
        return replace(original(*a, **kw), **(u.werte if u is not None else {}))
    modul.werte = werte


def _laden():
    """Das Paket unter eigenem Namen; None vor Python 3.10 (``wr_lesen`` braucht es wie Home Assistant)."""
    if sys.version_info < (3, 10):
        return None
    pkg = types.ModuleType(_PAKET)
    pkg.__path__ = [str(_ORDNER)]
    _MODULE[_PAKET] = pkg
    with ersatz():
        m = {k: importlib.import_module(f"{_PAKET}.{n}") for k, n in (
            ("SK", "steuern_kern"), ("KS", "kostal_steuern"), ("MS", "sma_steuern"), ("SL", "sma_lesen"),
            ("KL", "kostal_lesen"), ("TE", "testergebnisse"), ("TS", "testspeicher"))}
        _umhuellen(m["KS"])  # vor wr_steuern: Es holt sich vielleicht nur die Funktion
        _umhuellen(m["MS"])
        takt_init, leser_init = m["SK"].Takt.__init__, m["SL"].Leser.__init__

        def takt(selbst, *a, **kw):
            u = UMFELD.get()
            if u is not None and u.takte and u.takte[-1].beschaeftigt:
                u.zu_frueh.append(f"{u.takte[-1].modus}, {u.takte[-1].grund}")
            takt_init(selbst, *a, **kw)
            selbst.mitgegeben, selbst.gebildet = kw.get("sperre"), asyncio.get_running_loop().time()
            if u is not None:
                u.takte.append(selbst)

        def leser(selbst, *a, **kw):
            leser_init(selbst, *a, **kw)
            if (u := UMFELD.get()) is not None:
                selbst.abstand_s = u.abstand_s
                selbst.zeit_s = selbst.zeit_s if u.zeit_s is None else u.zeit_s
        m["SK"].Takt.__init__, m["SL"].Leser.__init__ = takt, leser
        m["WL"] = importlib.import_module(f"{_PAKET}.wr_lesen")
        m["WS"] = importlib.import_module(f"{_PAKET}.wr_steuern")
        m["BT"] = importlib.import_module(f"{_PAKET}.button")
        m["ST"] = importlib.import_module(f"{_PAKET}.steuerung")
    return types.SimpleNamespace(**m)


M = _laden()


def _nachbau(name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_steuern", _WURZEL / "dev" / "nachbau" / name / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NK, NS = _nachbau("kostal_wr"), _nachbau("sma_wr")


def _merkend(basis: type) -> type:
    class Merkend(basis):
        """Nachbau, der jedes angenommene Schreiben mit Zeit festhält und bei einem bestimmten etwas tun kann."""

        def __init__(self) -> None:
            self.folge: list[tuple[int, float]] = []
            self.zeiten: list[float] = []
            self.weg = False  # nimmt Verbindungen an und schließt sie gleich wieder
            self.beim_schreiben: dict[int, Any] = {}  # n → Funktion, sobald das n-te Register angenommen ist
            self.beim_lesen: list[Any] = [None, 0]  # Funktion, nach so vielen Lese-Anfragen
            self.beim_register: dict[int, Any] = {}  # Register → Funktion, wenn es das nächste Mal gelesen wird
            self.reisst: set[int] = set()  # wer eines davon liest, dem bricht die Verbindung ab
            super().__init__()

        def _schreiben(self, daten: bytes) -> bytes:
            antwort = super()._schreiben(daten)
            if antwort[0] == 16:
                self.folge.append(self.geschrieben_werte[-1])
                self.zeiten.append(asyncio.get_running_loop().time())
                if (fn := self.beim_schreiben.pop(len(self.folge), None)) is not None:
                    fn()
            return antwort

        def _antwort(self, funktion: int, daten: bytes) -> bytes | None:
            if funktion in (3, 4) and self.beim_lesen[0] is not None:
                self.beim_lesen[1] -= 1
                if self.beim_lesen[1] <= 0:
                    fn, self.beim_lesen[0] = self.beim_lesen[0], None
                    fn()
            register = int.from_bytes(daten[:2], "big") if funktion in (3, 4) else None
            if register in self.reisst:
                raise ConnectionResetError
            if (fn := self.beim_register.pop(register, None)) is not None:
                fn()
            return super()._antwort(funktion, daten)

        async def _verbindung(self, r, w) -> None:
            if self.weg:
                self.verbindungen += 1
                w.close()
                return
            await super()._verbindung(r, w)
    return Merkend


class NachbauSma(NS.Nachbau):
    """Merkt sich wie der Nachbau des Kostal, welche Register gelesen wurden."""

    def __init__(self) -> None:
        self.gelesen: list[int] = []
        super().__init__()

    def _antwort(self, funktion: int, daten: bytes) -> bytes | None:
        if funktion in (3, 4) and len(daten) == 4:
            self.gelesen.append(int.from_bytes(daten[:2], "big"))
        return super()._antwort(funktion, daten)


# ---- Eine Anlage: Nachbau, Eintrag und WrSteuern ---------------------------------------------------------------------

OFFEN = (6900.0, 6800.0)  # was der Gerätetest beim Kostal an offenen Grenzen gefunden hat
OPTIONEN = {
    "kostal": {"wr_geraet": 71, "kt_ui": "01.30.12092", "kt_wartezeit": 180, "wr_steuern_netz": True, "kt_erlaubt": True,
               "kt_bestaetigt": True},
    "sma": {"wr_geraet": 3, "smt_erlaubt": True, "smt_bestaetigt": True},
}
BEFUNDE = {"kostal": {"A1": "sofort_weg", "A2": "steht", "A3": "regelt_selbst", "A4": "grenze_wirkt"},
           "sma": {"T1": "wirkt_sofort"}}
MIT_PAUSE = {"kostal": {"A2": "steht", "A3": "regelt_selbst", "A4": "grenze_wirkt"}, "sma": {"T1": "laedt_weiter"}}
PAUSE = {"pause_s": 0.4, "lesen_s": 0.05}  # nach der Pause beginnt die Sperre mit der nächsten Runde
SCHNELL = {"lesen_s": 0.1, "schreiben_s": 0.1}  # Runde um Runde, wie sonst alle 15 bzw. 30 s


def belegt(typ, befunde):
    """Ein Lauf des Gerätetests, in dem alles folgte."""
    TE = M.TE
    if typ == "kostal":
        rueckfall = (TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185),)
    else:
        rueckfall = tuple(TE.Rueckfall(b, TE.FAELLT_ZURUECK, s) for b, s in (
            (TE.NETZLADEN, 309), (TE.ENTLADEN, 311), (TE.ENTLADEN_SPERREN, 309)))
    ergebnisse = [(TE.NETZLADEN, 500), (TE.NETZLADEN, 1500), (TE.NETZLADEN, 3000), (TE.ENTLADEN, 500),
                  (TE.LADEN_SPERREN, 0), (TE.ENTLADEN_SPERREN, 0)]
    return TE.Lauf(teil=2, offen=OFFEN if typ == "kostal" else None, rueckfaelle=rueckfall,
                   ergebnisse=tuple(TE.Ergebnis(b, TE.FOLGT, befohlen_w=w) for b, w in ergebnisse),
                   befunde=tuple(TE.Befund(n, c) for n, c in befunde.items()))


class Anlage:
    """``async with Anlage("kostal") as a``: Nachbau läuft, alles ist belegt, ``WrSteuern`` ist bereit.

    ``stufe``: Stufe der Akku-Steuerung, ``helfer``: Stand des Akku-Modus (None = es gibt ihn nicht), ``werte``: verkürzte
    Felder der ``Werte``. ``vorher``: dieselbe Anlage vor einem Neustart (gleicher Nachbau, gleiche Dateien); sie muss dafür
    ``bleibt`` gesetzt haben. ``frei``: Auf die Freigabe warten.

    Steht die Akku-Steuerung auf „Aktiv“, muss der Akku-Modus zum Befehl passen: Lassen sich Hand und Akku-Steuerung nicht
    unterscheiden, darf ``WrSteuern`` sonst ablehnen."""

    def __init__(self, typ, *, stufe="beobachten", helfer=H_AUTO, befunde=None, options=None, werte=None, abstand_s=0.0,
                 vorher=None, ladefehler=None, uhr=False, frei=True):
        self.typ, self.stufe, self.helfer, self.ladefehler, self.uhr = typ, stufe, helfer, ladefehler or {}, uhr
        self.frei, self.bleibt = frei, False
        self.befunde = BEFUNDE[typ] if befunde is None else befunde
        self.u, self.abstand_s = Umfeld(werte or {}), abstand_s  # der Abstand zwischen zwei Anfragen gilt ab der Freigabe
        self.nb = vorher.nb if vorher else _merkend(NK.Nachbau if typ == "kostal" else NachbauSma)()
        self.port, self.platte = (vorher.port, vorher.platte) if vorher else (None, {})
        self.neustart = vorher is not None
        self.options = {"wr_typ": typ, "wr_host": "127.0.0.1", "wr_anlage": 1234, "wr_steuern_erlaubt": True,
                        "wr_steuern_allein": True, "steuerung_stufe": stufe, "steuerung_ziel": "seitenleiste",
                        "st_modus": HELFER, "st_soc": SOC, **OPTIONEN[typ], **(options or {})}

    async def __aenter__(self):
        self._marke = UMFELD.set(self.u)
        try:
            await self._auf()
        except BaseException:
            await self.zu()
            raise
        return self

    async def __aexit__(self, art, *_):
        await self.zu()
        if art is None:
            if self.u.zu_frueh:
                raise AssertionError(f"Takt neu gebildet, während noch ein Befehl oder Beenden ausstand: {self.u.zu_frueh}")
            if self.hass.fehler:
                raise AssertionError("eine Aufgabe endete mit einem Fehler") from self.hass.fehler[0]

    async def _auf(self):
        nb = self.nb
        if not self.neustart:
            nb.schreiben_erlaubt = True
            if self.typ == "kostal":
                nb.g1, nb.wartezeit_s = True, 180.0
                nb.werte[1080] = ("u16", 2)
            self.port = await nb.start()
        self.options["wr_port"] = self.port
        hass = self.hass = Hass(self.platte, self.uhr)
        hass.ladefehler = self.ladefehler
        hass.states.async_set(SOC, "57")
        if self.helfer is not None:
            hass.states.async_set(HELFER, self.helfer)
        self.entladen: list[Any] = []
        steuerung = types.SimpleNamespace(
            stufe=self.stufe, trocken=lambda: False, nur_erinnern=False, beschaeftigt=False,
            nachhelfen=self._nachhelfen, kern=types.SimpleNamespace(r=types.SimpleNamespace(modus=HELFER)), _an=True,
            verbund=types.SimpleNamespace(kennung=AKKU_STEUERUNG), alte=list, async_start=lambda: None,
            async_stop=lambda: None)
        steuerung.wirksam = lambda: "beobachten" if steuerung.alte() and steuerung.stufe == "aktiv" else steuerung.stufe
        self.entry = types.SimpleNamespace(
            entry_id=EINTRAG, options=self.options, data={}, title="BYD", state="loaded",
            async_on_unload=self.entladen.append,
            async_create_background_task=lambda h, coro, name=None, **_kw: h.async_create_background_task(coro, name),
            async_create_task=lambda h, coro, name=None, **_kw: h.async_create_task(coro, name))
        if not self.neustart:
            vorab = M.WL.WrLesen(hass, self.entry)
            await vorab.async_probe()
            daten = M.TE.uebernehmen({}, vorab.rahmen(), belegt(self.typ, self.befunde), _jetzt())
            self.platte["byd_hvs_manager.geraetetest"] = {"version": M.TE.VERSION, "data": daten}
        wr = self.wr = M.WL.WrLesen(hass, self.entry, await M.TS.async_testspeicher(hass))
        self.entry.runtime_data = types.SimpleNamespace(wr=wr, steuerung=steuerung, zuruecksetzen=None)
        for rolle, domain in (("steuermodus", "select"), ("netz_laden", "number"), ("netz_entladen", "number")):
            hass.kennungen[domain, f"{EINTRAG}_{self.typ}_{rolle}"] = f"{domain}.wr_{rolle}"
        self.auswahl = "select.wr_steuermodus"
        hass.states.folgt[self.auswahl] = lambda: self.takt.modus
        await self._starten()
        await bis(lambda: wr.probe is not None and (not self.frei or self.u.takte and self.takt.zustand != "aus"),
                  "die Freigabe ist da", self)
        self.u.abstand_s = self.abstand_s

    async def _starten(self):
        """Laden, dann starten. Die Vorgabe nennt keine Namen dafür: Heißen sie anders, gehören sie nur hier eingetragen."""
        wr = self.wr
        self.steuern = getattr(wr, "steuern", None)
        if self.steuern is None:
            self.steuern = wr.steuern = M.WS.WrSteuern(self.hass, self.entry, wr)
        self.gerufen = [await self._rufen(("async_laden", "async_load"))]
        wr.async_start()
        self.gerufen.append(await self._rufen(("async_start", "async_starten", "start")))
        if not any(self.gerufen):
            bekannt = [n for n in dir(self.steuern) if not n.startswith("_")]
            raise AssertionError(f"Wie WrSteuern geladen und gestartet wird, ist hier nicht bekannt; es gibt {bekannt}")

    async def _rufen(self, namen):
        for name in namen:
            if (fn := getattr(self.steuern, name, None)) is not None:
                if inspect.isawaitable(r := fn()):
                    await r
                return name
        return None

    async def neu_laden(self, **options):
        """Der Eintrag wird mit diesen Optionen neu geladen: gleiche ``hass.data``, neues ``WrLesen`` und ``WrSteuern``."""
        await self.steuern.async_beenden("neu_laden")
        self.wr.async_stop()
        self.options.update(options)
        self.wr = M.WL.WrLesen(self.hass, self.entry, await M.TS.async_testspeicher(self.hass))
        self.entry.runtime_data.wr = self.wr
        await self._starten()

    async def _nachhelfen(self, s):
        if self.stufe != "aktiv":
            return None
        domain, _, dienst = s.dienst.partition(".")
        await self.hass.services.async_call(domain, dienst, {**dict(s.daten), "entity_id": s.entity_id})
        return True

    async def zu(self):
        """Eintrag entladen, dann erst den Nachbau schließen: Eine Runde, die sich gerade verbindet, während der Server
        zugeht, stört auf macOS auch die Verbindungen der anderen Anlagen in derselben Schleife. Vor einem Neustart
        (``bleibt``) bleibt der Server offen; dann endet alles hart."""
        if hasattr(self, "steuern") and not (self.nb.stumm or self.nb.weg or self.bleibt):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.steuern.async_beenden("neu_laden"), 5)
        if hasattr(self, "_marke"):
            UMFELD.reset(self._marke)
            del self._marke
        if hasattr(self, "wr"):
            self.wr.async_stop()
        if hasattr(self, "hass"):
            await self.hass.ende()
        if not self.bleibt:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.nb.stop(), 2)

    # ---- bedienen ----

    @property
    def takt(self):
        if not self.u.takte:
            raise AssertionError("WrSteuern hat keinen Takt gebildet")
        return self.u.takte[-1]

    async def befehl(self, modus, w=None, zwischen=()):
        """Modus wählen und, bei Laden und Entladen, die Leistung erst nachreichen, wenn ``zwischen`` angekommen ist."""
        await self.steuern.async_modus(modus)
        if w is not None:
            if zwischen:
                await self.bis_folge(*zwischen)
            await self.steuern.async_leistung(ROLLE[modus], w)

    async def laeuft_schon(self, modus=LADEN, w=1500, context=None):
        """Der erste Befehl steht am Gerät. Danach zählt ``folge`` erst ab hier (``ab``)."""
        await self.steuern.async_modus(modus, context)
        if modus in ROLLE:
            await self.steuern.async_leistung(ROLLE[modus], w, context)
        soll = [befehl(self.typ, modus, w)] if self.typ == "kostal" else [BEENDEN_SMA, befehl("sma", modus, w)]
        await self.bis_folge(*soll)
        self.ab = len(self.nb.folge)

    def neue_firmware(self):
        self.nb.werte.update({46: ("str:8", "02.31")} if self.typ == "kostal" else {30059: 0x04090052})

    def kennung_gelesen(self):
        """So oft hat 2.0 Modell und Firmware gelesen."""
        return [self.nb.gelesen.count(r) for r in ((768, 38, 46) if self.typ == "kostal" else (30053, 30059))]

    def ohne_ladestand(self):
        """So besteht die Lese-Probe nicht. → Funktion, die den Ladestand zurückbringt"""
        nr = 514 if self.typ == "kostal" else 30845
        wert = self.nb.werte.pop(nr)
        return lambda: self.nb.werte.update({nr: wert})

    def ladestand(self, prozent):
        self.nb.werte.update({514: ("u16", prozent), 210: ("f32", float(prozent))} if self.typ == "kostal" else {30845: prozent})
        self.hass.states.async_set(SOC, str(prozent))

    def steuerung_da(self, da):
        self.nb.werte.update({1080: ("u16", 2 if da else 0)} if self.typ == "kostal" else {31061: 1129 if da else 1130})

    async def ende_von_selbst(self, code="soc_oben"):
        """Mit ``SCHNELL``: Der Akku ist voll (beim Laden) oder leer (beim Entladen), danach wieder in der Mitte."""
        self.ladestand({"soc_oben": 97, "soc_unten": 41 if self.typ == "kostal" else 15}[code])
        await bis(lambda: self.takt.sperr_code == code, f"Ende {code}", self)
        self.ladestand(57)

    # ---- was ankam ----

    ab = 0

    def rest(self, *soll):
        """→ (was von ``soll`` noch fehlt, was nicht passt). Derselbe Satz noch einmal hintereinander zählt nicht: Der Befehl
        wird laufend erneuert. Beim Kostal ist die Reihenfolge der Register im Satz nicht festgelegt."""
        ist, i, davor = self.nb.folge[self.ab:], 0, None
        offen = [list(s) for s in soll]

        def passt(satz):
            stueck = ist[i:i + len(satz)]
            if self.typ == "sma":
                return stueck == satz[:len(stueck)]
            return set(stueck) <= set(satz) and len({r for r, _w in stueck}) == len(stueck)
        while i < len(ist):
            if davor is not None and passt(davor) and not (offen and passt(offen[0]) and len(ist) - i >= len(offen[0])):
                i += len(davor)
            elif offen and passt(offen[0]):
                if i + len(offen[0]) > len(ist):  # kommt gerade an
                    return offen, None
                davor = offen.pop(0)
                i += len(davor)
            else:
                return offen, ist[i:]
        return offen, None

    async def bis_folge(self, *soll):
        def da():
            fehlt, falsch = self.rest(*soll)
            if falsch:
                raise AssertionError(f"{self.typ}: falsch ab {falsch[:6]}, es fehlte {fehlt[:1]}\n"
                                     f"kam an: {self.nb.folge[self.ab:]}")
            return not fehlt
        await bis(da, f"Schreibfolge {soll}", self)

    def folge(self, test, *soll):
        """Genau das kam an, nicht mehr und nicht weniger."""
        test.assertEqual(self.rest(*soll), ([], None), self.nb.folge[self.ab:])

    def sperre_auf_platte(self):
        return ((self.platte.get(SPERREN_DATEI) or {}).get("data") or {}).get(EINTRAG)

    def helfer_gestellt(self):
        return [d["option"] for _dom, dienst, d in self.hass.services.rufe
                if dienst == "select_option" and d["entity_id"] in (HELFER, [HELFER])]

    def stand(self):
        t = self.u.takte[-1] if self.u.takte else None
        return (f"{self.typ}: Takt {t and (t.zustand, t.modus, t.leistung_w, t.sperre, t.grund, t.sperr_code)}, "
                f"kam an {self.nb.folge[self.ab:][-12:]}, Meldungen {self.hass.meldungen}, Fehler {self.hass.fehler}")


async def bis(bedingung, was, anlage=None, s=20.0):
    """Warten, bis etwas eintritt. Die Frist ist reichlich: Sie zählt nur, wenn es gar nicht kommt."""
    ende = asyncio.get_running_loop().time() + s
    while not bedingung():
        if asyncio.get_running_loop().time() > ende:
            raise AssertionError(f"kam nicht: {was}\n{anlage.stand() if anlage else ''}")
        await asyncio.sleep(0.005)


def kostal(sollwert=None, laden=OFFEN[0], entladen=OFFEN[1]):
    return [*([(1034, float(sollwert))] if sollwert is not None else []), (1038, laden), (1040, entladen)]


def sma_automatik(laden=10000, entladen=10000):
    return [(41259, 1438), (40793, 0), (40797, 0), (40795, laden), (40799, entladen), (40801, 0)]


BEENDEN_KOSTAL, GRENZEN_OFFEN, BEENDEN_SMA = kostal(0), kostal(), sma_automatik()
BEENDEN = {"kostal": BEENDEN_KOSTAL, "sma": BEENDEN_SMA}


def befehl(typ, modus, w=None, gesenkt=False):
    """Der Satz eines Befehls. SMA: in genau dieser Reihenfolge, beim Senken der Leistung die kleinste zuerst."""
    w = w or 0
    if typ == "kostal":
        return {LADEN: kostal(-w), ENTLADEN: kostal(w), KEIN_ENTLADEN: kostal(entladen=0.0),
                KEIN_LADEN: kostal(laden=0.0)}[modus]
    if modus in (KEIN_ENTLADEN, KEIN_LADEN):
        return sma_automatik(entladen=0) if modus == KEIN_ENTLADEN else sma_automatik(laden=0)
    kleinste, groesste, art, andere = ((40793, 40795, 2289, (40797, 40799)) if modus == LADEN
                                       else (40797, 40799, 2290, (40793, 40795)))
    eigene = [(kleinste, w), (groesste, w)] if gesenkt else [(groesste, w), (kleinste, w)]
    return [*eigene, (41259, art), (andere[0], 0), (andere[1], 10000), (40801, 0)]


def lauf(coro, s=60):
    """Ein Test: eigene Schleife, Home Assistant ersetzt."""
    with ersatz():
        return asyncio.run(asyncio.wait_for(coro, s))


TYPEN = ("kostal", "sma")


def faelle(**achsen):
    """Jede Kombination, z. B. ``faelle(typ=TYPEN, n=(1, 3))``."""
    return [dict(zip(achsen, werte)) for werte in itertools.product(*achsen.values())]


@unittest.skipIf(M is None, "braucht Python 3.10 (wie Home Assistant)")
class Fall(unittest.TestCase):
    def je(self, los, wie):
        """Alle Fälle nebeneinander, jeder an seiner eigenen Anlage (die Wartezeiten zählen so nur einmal)."""
        async def alle():
            return await asyncio.gather(*(los(**f) for f in wie), return_exceptions=True)
        for f, r in zip(wie, lauf(alle())):
            with self.subTest(**f):
                if isinstance(r, BaseException):
                    raise r

    async def abgelehnt(self, a, modus, w=None):
        """Der Befehl wird mit Grund abgelehnt. → Grund"""
        with self.assertRaises(ServiceValidationError) as c:
            await a.steuern.async_modus(modus)
            if w is not None:
                await a.steuern.async_leistung(ROLLE[modus], w)
        self.assertEqual(c.exception.translation_key, "wr_steuern_abgelehnt")
        grund = (c.exception.translation_placeholders or {}).get("grund")
        self.assertTrue(grund and str(grund).strip(), "ohne Grund")
        return str(grund)


# ---- Schreibfolgen ---------------------------------------------------------------------------------------------------

L, E, S, P = (LADEN, 3000), (ENTLADEN, 500), (KEIN_ENTLADEN, None), (KEIN_LADEN, None)
L2 = (LADEN, 1500)
JEDER_WECHSEL = [L, E, L2, S, E, S, L, P, E, P, S, P, L2]  # jeder der 12 Wechsel zwischen den vier Befehlen einmal


class Wechsel(Fall):
    def test_vorbereitung(self):
        paare = {(a[0], b[0]) for a, b in itertools.pairwise(JEDER_WECHSEL)}
        self.assertEqual(paare, set(itertools.permutations((LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN), 2)))

    async def _kette(self, typ, direkt):
        """Alle Wechsel hintereinander; der alte Befehl endet sofort, nicht erst mit der neuen Leistung."""
        async with Anlage(typ, befunde=None if direkt else MIT_PAUSE[typ], werte={} if direkt else PAUSE) as a:
            soll, davor, pausen = [], None, []
            for modus, w in JEDER_WECHSEL:
                # Beim Kostal läuft eine Sperre, die ohne Pause auf einen Sollwert folgte, mit 1034 = 0 aus: Der alte
                # Sollwert könnte noch gelten.
                nach_sperre = typ == "kostal" and davor in (KEIN_ENTLADEN, KEIN_LADEN)
                ende = GRENZEN_OFFEN if nach_sperre and not direkt else BEENDEN[typ]
                if davor is None:  # nach dem Start ist der Satz am SMA nicht bekannt; er beendet erst mit der Leistung
                    zwischen, soll = [], [BEENDEN_SMA] if typ == "sma" else []
                elif w is not None:
                    zwischen = [ende]
                else:
                    zwischen = [ende] if not direkt and davor in ROLLE else []
                if w is None and zwischen:
                    pausen.append(sum(len(s) for s in soll) + len(zwischen[0]))
                await a.befehl(modus, w, [*soll, *zwischen] if davor else ())
                soll += [*zwischen, befehl(typ, modus, w)]
                await a.bis_folge(*soll)
                self.assertEqual((a.takt.modus, a.takt.zustand), (modus, "steuert"))
                davor = modus
            await a.steuern.async_modus(AUTO)
            soll.append(BEENDEN[typ])
            await a.bis_folge(*soll)
            await bis(lambda: a.takt.zustand == "bereit", "danach bereit", a)
            a.folge(self, *soll)
            self.assertEqual(len(a.nb.schreiben), len(a.nb.folge))  # nichts ging in ein anderes Register
            self.assertEqual(a.nb.hoechstens_offen, 1)
            self.assertEqual(a.hass.meldungen, [])
            if typ == "sma":
                self.assertLessEqual(a.nb.zwang_max_w, 3000)  # auch zwischen zwei Registern nie mehr als befohlen
            self.assertEqual(len(pausen), 0 if direkt else 4)
            for n in pausen:
                self.assertGreaterEqual(a.nb.zeiten[n] - a.nb.zeiten[n - 1], 0.39)

    def test_kostal_direkt(self):
        lauf(self._kette("kostal", True))

    def test_kostal_mit_pause(self):
        lauf(self._kette("kostal", False))

    def test_sma_direkt(self):
        lauf(self._kette("sma", True))

    def test_sma_mit_pause(self):
        lauf(self._kette("sma", False))

    def test_erster_befehl_ist_eine_sperre(self):
        """Ohne belegten direkten Wechsel wartet der Kostal nach dem Start nur, der SMA schreibt vorher einmal Automatik."""
        async def los(typ, direkt):
            async with Anlage(typ, befunde=None if direkt else MIT_PAUSE[typ], werte={} if direkt else PAUSE) as a:
                await a.befehl(KEIN_ENTLADEN)
                soll = [BEENDEN_SMA] if typ == "sma" and not direkt else []
                await a.bis_folge(*soll, befehl(typ, KEIN_ENTLADEN))
                a.folge(self, *soll, befehl(typ, KEIN_ENTLADEN))
                if not direkt:  # SMA: ab dem Beenden, Kostal: ab dem Start
                    pause = a.nb.zeiten[-6] - a.nb.zeiten[5] if soll else a.nb.zeiten[0] - a.takt.gebildet
                    self.assertGreaterEqual(pause, 0.39)
        self.je(los, faelle(typ=TYPEN, direkt=(True, False)))

    def test_nur_eine_verbindung(self):
        """Ein Befehl während einer Lese-Probe wartet, bis sie ihre Verbindung geschlossen hat."""
        async def los(typ):
            async with Anlage(typ, abstand_s=0.01) as a:
                probe = asyncio.ensure_future(a.wr.async_probe())
                await bis(lambda: a.nb.offen, "die Probe liest", a)
                await a.befehl(KEIN_ENTLADEN)
                await a.bis_folge(befehl(typ, KEIN_ENTLADEN))
                await probe
                self.assertEqual(a.nb.hoechstens_offen, 1)
        self.je(los, faelle(typ=TYPEN))

    def test_neue_leistung(self):
        """Sofort eine Runde mit der neuen Leistung; dieselbe noch einmal ändert nichts, 0 W beendet."""
        async def los(typ):
            async with Anlage(typ) as a:
                await a.laeuft_schon(LADEN, 1500)
                soll = [befehl(typ, LADEN, 3000), befehl(typ, LADEN, 1000, gesenkt=True), BEENDEN[typ]]
                await a.steuern.async_leistung("netz_laden", 3000)
                await a.bis_folge(*soll[:1])
                await a.steuern.async_modus(LADEN)
                await a.steuern.async_leistung("netz_laden", 3000)
                with self.assertRaises(ServiceValidationError):
                    await a.steuern.async_leistung("netz_laden", 50)
                await a.steuern.async_leistung("netz_laden", 1000)
                await a.bis_folge(*soll[:2])
                await a.steuern.async_leistung("netz_laden", 0)
                await a.bis_folge(*soll)
                self.assertEqual(a.takt.modus, AUTO)
                await bis(lambda: a.takt.zustand == "bereit", "danach bereit", a)
                a.folge(self, *soll)
        self.je(los, faelle(typ=TYPEN))


class Wettlauf(Fall):
    """Ein neuer Wunsch kommt, während gerade gelesen oder geschrieben wird."""

    async def _auto_beim_register(self, typ, n):
        neu = befehl(typ, LADEN, 3000)
        async with Anlage(typ, abstand_s=0.02) as a:
            await a.laeuft_schon(LADEN, 1500)
            danach = asyncio.get_running_loop().create_future()

            async def auto():
                await a.steuern.async_modus(AUTO)
                danach.set_result(len(a.nb.folge))
            a.nb.beim_schreiben[a.ab + n] = lambda: a.hass.async_create_task(auto())
            await a.steuern.async_leistung("netz_laden", 3000)
            await bis(danach.done, f"Register {n} des neuen Satzes", a)
            vom_alten = danach.result() - a.ab
            if n < len(neu):
                self.assertLess(vom_alten, len(neu), "der Satz lief trotz „auto“ zu Ende")
            a.ab = danach.result()  # ab hier nur noch das Beenden, ganz und genau einmal
            await a.bis_folge(BEENDEN[typ])
            await bis(lambda: a.takt.zustand == "bereit", "danach bereit", a)
            a.folge(self, BEENDEN[typ])

    def test_auto_zwischen_zwei_registern(self):
        self.je(self._auto_beim_register, faelle(typ=("kostal",), n=(1, 2, 3)) + faelle(typ=("sma",), n=(1, 3, 5, 6)))

    def test_auto_waehrend_gelesen_wird(self):
        """Der neue Satz ist noch nicht begonnen: Er kommt gar nicht mehr."""
        async def los(typ, n):
            async with Anlage(typ, abstand_s=0.02) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.nb.beim_lesen = [lambda: a.hass.async_create_task(a.steuern.async_modus(AUTO)), n]
                await a.steuern.async_leistung("netz_laden", 3000)
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: a.takt.zustand == "bereit", "danach bereit", a)
                a.folge(self, BEENDEN[typ])
        self.je(los, faelle(typ=TYPEN, n=(1, 3)))

    def test_beenden_nie_mittendrin(self):
        """Kommt während des Beendens ein neuer Befehl, wird es zu Ende geschrieben, dann beginnt der neue."""
        async def los(typ, n):
            async with Anlage(typ, abstand_s=0.02) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.nb.beim_schreiben[a.ab + n] = lambda: a.hass.async_create_task(a.steuern.async_modus(KEIN_ENTLADEN))
                await a.steuern.async_modus(AUTO)
                await a.bis_folge(BEENDEN[typ], befehl(typ, KEIN_ENTLADEN))
                a.folge(self, BEENDEN[typ], befehl(typ, KEIN_ENTLADEN))
        self.je(los, faelle(typ=TYPEN, n=(1, 2)))


class Verbindung(Fall):
    async def _kurz_weg(self, typ, art, mitten):
        """``art``: keine Antwort mehr (``stumm``) oder die Verbindung geht gleich zu (``weg``); ``mitten``: nach so vielen
        Registern eines Satzes."""
        satz = befehl(typ, LADEN, 1500)
        async with Anlage(typ, werte=SCHNELL) as a:
            await a.laeuft_schon(LADEN, 1500)

            def weg(ja):
                a.u.zeit_s = 0.2 if ja else None
                setattr(a.nb, art, ja)
            ganze = -(-(len(a.nb.folge) - a.ab) // len(satz)) + 1
            a.nb.beim_schreiben[a.ab + ganze * len(satz) + mitten] = lambda: weg(True)
            await bis(lambda: getattr(a.nb, art), "die Verbindung ist weg", a)
            n = a.nb.verbindungen
            await bis(lambda: a.takt.zustand == "gestoert" and a.nb.verbindungen >= n + 3, "gestört, versucht weiter", a)
            self.assertEqual(a.takt.modus, LADEN)
            a.ab = len(a.nb.folge)
            weg(False)
            await bis(lambda: len(a.nb.folge) >= a.ab + 2 * len(satz), "schreibt wieder", a)
            await bis(lambda: a.takt.zustand == "steuert", "steuert wieder", a)
            a.folge(self, satz)  # derselbe Befehl, ganz, ohne Beenden dazwischen
            await a.steuern.async_modus(AUTO)
            await a.bis_folge(satz, BEENDEN[typ])
            self.assertEqual((a.hass.meldungen, a.takt.sperre), ([], None))

    def test_kurz_weg(self):
        self.je(self._kurz_weg, faelle(typ=TYPEN, art=("stumm",), mitten=(0, 1))
                + faelle(typ=TYPEN, art=("weg",), mitten=(0,)))

    def test_zu_lange_weg(self):
        """Der Befehl endet; ist der Wechselrichter wieder da, kommt noch das Beenden und nichts sonst."""
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, werte={**SCHNELL, "verbindung_ende_s": 1.0}) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.nb.weg = True
                await bis(lambda: a.takt.sperr_code == "verbindung", "Ende „verbindung“", a)
                self.assertEqual((a.takt.modus, a.takt.sperre), (AUTO, "bis_automatik"))
                await bis(lambda: a.helfer_gestellt() == [H_AUTO] and a.hass.meldungen, "Akku-Modus und Meldung", a)
                await asyncio.sleep(0.1)  # was noch unterwegs war, ist angekommen
                a.ab = len(a.nb.folge)
                a.nb.weg = False
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "das Beenden ist durch", a)
                a.folge(self, BEENDEN[typ])
                self.assertEqual(len(a.hass.meldungen), len(set(a.hass.meldungen)))
                self.assertIsNone(a.sperre_auf_platte())  # nur „bis Freigabe“ übersteht einen Neustart
        with mock.patch.multiple(M.SK, BEENDEN_ABSTAND_S=0.1, BEENDEN_DANACH_S=0.1):
            self.je(los, faelle(typ=TYPEN))

    def test_haengt_beim_beenden(self):
        """Die Verbindung steht, aber es kommt keine Antwort: Neu laden wartet höchstens 20 s, das Herunterfahren 15 s."""
        async def los(typ, code, hoechstens):
            async with Anlage(typ) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.u.zeit_s, a.nb.stumm = 60, True
                ab = asyncio.get_running_loop().time()
                await (a.steuern.async_beenden(code) if code == "neu_laden" else a.hass.stufe_1())
                self.assertLess(asyncio.get_running_loop().time() - ab, hoechstens + 2)
        self.je(los, faelle(typ=TYPEN, code=("neu_laden",), hoechstens=(20,))
                + faelle(typ=TYPEN, code=("herunterfahren",), hoechstens=(15,)))


class NeueFirmware(Fall):
    """Der Gerätetest gilt nur für das Gerät und die Firmware, mit denen er lief. Ein Update kommt im Betrieb, ohne dass 2.0
    neu startet."""

    KURZ = {"BEENDEN_ABSTAND_S": 0.1, "BEENDEN_DANACH_S": 0.1}

    async def _ausgemustert(self, a):
        """Die volle Lese-Probe läuft mit dem nächsten Lese-Takt von selbst, danach gilt der Gerätetest nicht mehr."""
        self.assertIsNone(a.wr.probe)
        self.assertEqual((a.takt.sperre, a.takt.sperr_code, a.steuern.frei), ("bis_automatik", "freigabe_weg", False))
        await bis(lambda: not a.wr._sperre.locked(), "Ende der Runde", a)
        await a.wr._takt(None)
        self.assertEqual(a.takt.freigabe.gruende, ("test_fehlt",))
        self.assertFalse(M.TE.passt(a.wr.speicher.daten, a.wr.rahmen()))

    def test_vor_dem_ersten_schreiben(self):
        """Die Verbindung ist nie aufgefallen: Gleich vor dem ersten Schreiben sieht 2.0 nach."""
        async def los(typ, modus):
            async with Anlage(typ) as a:
                a.neue_firmware()
                await a.steuern.async_modus(modus)
                if modus in ROLLE:
                    await a.steuern.async_leistung(ROLLE[modus], 500)
                await bis(lambda: not a.takt.beschaeftigt, "zu Ende", a)
                self.assertEqual((a.nb.schreiben, a.takt.grund), ([], "freigabe_weg"))
                await self._ausgemustert(a)
                await self.abgelehnt(a, modus)
        self.je(los, faelle(typ=TYPEN, modus=(LADEN, KEIN_ENTLADEN)))

    def test_waehrend_die_verbindung_weg_war(self):
        """Der Befehl kommt danach nicht wieder, aber das Beenden, in derselben Runde."""
        async def los(typ, wie):
            async with Anlage(typ, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.u.zeit_s = 0.2

                def wieder_da():
                    a.neue_firmware()
                    a.ab, a.u.zeit_s, a.nb.weg, a.nb.stumm = len(a.nb.folge), None, False, False
                if wie == "mitten im Satz":  # gleich die nächste Runde hat wieder eine Verbindung
                    melden = a.takt.fehlgeschlagen

                    def fehlgeschlagen(*x):
                        melden(*x)
                        wieder_da()
                    a.takt.fehlgeschlagen = fehlgeschlagen
                    a.nb.beim_schreiben[len(a.nb.folge) + 1] = lambda: setattr(a.nb, "stumm", True)
                    await bis(lambda: a.u.zeit_s is None, "der Satz ist gescheitert", a)
                else:
                    setattr(a.nb, wie, True)
                    await bis(lambda: a.takt.zustand == "gestoert", "gestört", a)
                    await asyncio.sleep(0.3)
                    wieder_da()
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                a.folge(self, BEENDEN[typ])
                self.assertEqual(a.takt.grund, "freigabe_weg")
                await self._ausgemustert(a)
        with mock.patch.multiple(M.SK, **self.KURZ):
            self.je(los, faelle(typ=TYPEN, wie=("weg", "stumm", "mitten im Satz")))

    def test_dasselbe_geraet_steuert_weiter(self):
        """Gelesen wird die Kennung nur vor dem ersten Schreiben und nach einer Lücke, nicht in jeder Runde. Beim SMA sind
        es am Anfang zwei: Vor dem ersten Befehl stellt 2.0 dort alles auf offen."""
        async def los(typ):
            async with Anlage(typ, werte=SCHNELL) as a:
                davor, probe, erste = a.kennung_gelesen(), a.wr.probe, 1 if typ == "kostal" else 2

                def seither():
                    return {n - m for n, m in zip(a.kennung_gelesen(), davor)}
                await a.laeuft_schon(LADEN, 1500)
                await bis(lambda: len(a.nb.folge) >= a.ab + 12, "schreibt laufend", a)
                self.assertEqual(seither(), {erste})
                await a.steuern.async_leistung("netz_laden", 1000)
                await bis(lambda: len(a.nb.folge) >= a.ab + 24, "andere Leistung", a)
                self.assertEqual(seither(), {erste})
                a.nb.weg = True
                await bis(lambda: a.takt.zustand == "gestoert", "gestört", a)
                self.assertIs(a.wr.probe, probe, "eine gescheiterte Verbindung allein nimmt die Probe nicht weg")
                a.nb.weg = False
                n = len(a.nb.folge)
                await bis(lambda: len(a.nb.folge) >= n + 12, "schreibt wieder", a)
                self.assertEqual((seither(), a.takt.modus, a.takt.zustand), ({erste + 1}, LADEN, "steuert"))
                await a.steuern.async_modus(KEIN_ENTLADEN)
                n = len(a.nb.folge)
                await bis(lambda: len(a.nb.folge) >= n + 24, "der nächste Befehl", a)
                self.assertEqual(seither(), {erste + 2})
        self.je(los, faelle(typ=TYPEN))

    def test_nicht_lesbar(self):
        """Dann schreibt 2.0 keinen Befehl. Den alten beendet es trotzdem, spätestens in der zweiten Runde, auch wenn die
        Kennung ohne Antwort bleibt oder die Verbindung daran abreißt, und wieder lesbar geht es weiter."""
        async def los(typ, wie):
            async with Anlage(typ, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                nr, a.u.zeit_s = 768 if typ == "kostal" else 30053, 0.3
                wert = a.nb.werte[nr]
                if wie == "Ausnahme":
                    del a.nb.werte[nr]
                else:
                    (a.nb.still if wie == "stumm" else a.nb.reisst).add(nr)
                a.ab, runden, davor = len(a.nb.folge), [], a.nb.verbindungen
                a.nb.beim_schreiben[a.ab + 1] = lambda: runden.append(a.nb.verbindungen - davor)
                await a.befehl(ENTLADEN, 500)
                await a.bis_folge(BEENDEN[typ])
                self.assertLessEqual(runden[0], 1 if wie == "Ausnahme" else 2)
                await asyncio.sleep(0.8)
                a.folge(self, BEENDEN[typ])
                self.assertEqual((a.takt.modus, a.takt.zustand), (ENTLADEN, "gestoert"))
                a.nb.still.discard(nr)
                a.nb.reisst.discard(nr)
                a.nb.werte[nr] = wert
                await a.bis_folge(BEENDEN[typ], befehl(typ, ENTLADEN, 500))
                self.assertIsNotNone(a.wr.probe)
        self.je(los, faelle(typ=TYPEN, wie=("Ausnahme", "stumm", "reißt ab")))

    def test_das_beenden_wartet_nicht_darauf(self):
        """Nach „auto“ liest 2.0 keine Kennung mehr, auch nicht, wenn sie anders oder nicht lesbar ist."""
        async def los(typ, wie):
            async with Anlage(typ, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.nb.weg = True
                await bis(lambda: a.takt.zustand == "gestoert", "gestört", a)
                await a.steuern.async_modus(AUTO)
                if wie == "anders":
                    a.neue_firmware()
                else:
                    a.nb.still |= {768, 38, 46, 30053, 30059}
                n = a.kennung_gelesen()
                await asyncio.sleep(0.2)
                a.ab, a.nb.weg = len(a.nb.folge), False
                await a.bis_folge(BEENDEN[typ])
                self.assertEqual((a.kennung_gelesen(), a.takt.grund), (n, "automatik"))
        with mock.patch.multiple(M.SK, **self.KURZ):
            self.je(los, faelle(typ=TYPEN, wie=("anders", "nicht lesbar")))

    def test_der_lese_takt_sieht_nach_einer_luecke_nach(self):
        """Nur mit dem Häkchen; ohne liest 2.0 genau dasselbe wie immer."""
        async def los(typ, haekchen, neu):
            messen = {"kostal": [514, 582, 252, 172], "sma": [30845, 31393, 31395, 30775]}[typ]
            async with Anlage(typ, options={"wr_steuern_erlaubt": haekchen}, frei=False) as a:
                async def takt():
                    n = len(a.nb.gelesen)
                    await a.wr._takt(None)
                    return a.nb.gelesen[n:]
                self.assertEqual(await takt(), messen)
                a.nb.weg = True
                self.assertEqual(await takt(), [])
                a.nb.weg = False
                if neu:
                    a.neue_firmware()
                danach = await takt()
                if not haekchen:
                    self.assertEqual(danach, messen)
                    self.assertTrue(M.TE.passt(a.wr.speicher.daten, a.wr.rahmen()))
                    return
                kennung = [768, 38, 46] if typ == "kostal" else [30053, 30059]
                self.assertEqual(danach[:len(messen) + len(kennung)], [*messen, *kennung])
                self.assertEqual(len(danach) > len(messen) + len(kennung), neu, "nur dann die volle Probe")
                self.assertEqual(a.takt.freigabe.gruende, ("test_fehlt",) if neu else ())
                self.assertEqual(await takt(), messen)
        self.je(los, faelle(typ=TYPEN, haekchen=(True, False), neu=(True, False)))


class NachDemNeuladen(Fall):
    """Das Beenden kam vor dem Neuladen nicht mehr an: Der neu geladene Eintrag führt es zu Ende."""

    KURZ = {"BEENDEN_ABSTAND_S": 0.2, "BEENDEN_DANACH_S": 0.2}

    async def _steht_noch(self, a):
        """Ein Befehl steht am Gerät, und es antwortet beim Neuladen nicht."""
        await a.laeuft_schon(LADEN, 1500)
        a.u.zeit_s, a.nb.stumm = 0.1, True

    def test_auch_ohne_bestandene_probe(self):
        """Der Kostal antwortet wieder, die neue Lese-Probe besteht aber nicht. Die Wortfolge ist trotzdem bekannt."""
        async def los(typ, abcd):
            async with Anlage(typ) as a:
                if abcd:
                    a.nb.abcd, a.nb.werte[5] = True, ("u16", 1)
                    await a.wr.async_probe()
                await self._steht_noch(a)
                a.ohne_ladestand()
                await a.neu_laden()
                a.ab = len(a.nb.folge)
                a.u.zeit_s, a.nb.stumm = None, False
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                a.folge(self, BEENDEN[typ])
        with mock.patch.multiple(M.SK, **self.KURZ), mock.patch.multiple(M.WS, FRIST_SONST_S=4.0):
            self.je(los, [*faelle(typ=TYPEN, abcd=(False,)), {"typ": "kostal", "abcd": True}])

    def test_nicht_bei_anderer_adresse(self):
        """Dort steht vielleicht ein anderes Gerät: Es bekommt nichts, und auch die Wortfolge gilt dort nicht."""
        async def los(typ):
            async with Anlage(typ) as a:
                await self._steht_noch(a)
                a.ohne_ladestand()
                await a.neu_laden(wr_geraet=a.options["wr_geraet"] + 1)
                a.u.zu_frueh.clear()  # hier soll es so sein: An der alten Adresse kann niemand mehr beenden
                a.ab, a.nb.geraet = len(a.nb.folge), a.options["wr_geraet"]
                a.u.zeit_s, a.nb.stumm = None, False
                await a.wr.async_probe()
                await asyncio.sleep(0.5)
                self.assertEqual((a.nb.folge[a.ab:], a.takt.beschaeftigt), ([], False))
                self.assertEqual(a.steuern.weg.bereit(a.wr), typ == "sma")
        with mock.patch.multiple(M.SK, **self.KURZ), mock.patch.multiple(M.WS, FRIST_SONST_S=4.0):
            self.je(los, faelle(typ=TYPEN))

    async def _proben(self, a):
        """Zählt jede Lese-Probe."""
        a.proben, probe = 0, a.wr.async_probe

        async def zaehlen():
            a.proben += 1
            return await probe()
        a.wr.async_probe = zaehlen

    def test_der_lese_takt_wiederholt_eine_probe_die_nicht_bestanden_ist(self):
        """Bei jedem Takt, solange ein Beenden aussteht, sonst alle 5 Minuten. Ohne das Häkchen gar nicht, wie bisher."""
        async def los(typ, fall):
            async with Anlage(typ, uhr=True, options={"wr_steuern_erlaubt": fall != "ohne Haekchen"}, frei=False) as a:
                a.ohne_ladestand()
                await a.wr.async_probe()
                self.assertEqual(a.wr.probe["zustand"], "nicht_bestanden")
                await self._proben(a)
                if fall == "Beenden":
                    a.takt.beenden("knopf", a.hass.loop.time())
                for soll in ((1, 2, 3) if fall == "Beenden" else (0, 0, 0)):
                    await a.wr._takt(None)
                    self.assertEqual(a.proben, soll)
                VORGESTELLT[0] += 301
                await a.wr._takt(None)
                self.assertEqual(a.proben, {"Beenden": 4, "ohne Haekchen": 0, "sonst": 1}[fall])
                await a.wr._takt(None)
                self.assertEqual(a.proben, {"Beenden": 5, "ohne Haekchen": 0, "sonst": 1}[fall])
        self.addCleanup(VORGESTELLT.__setitem__, 0, 0.0)
        for f in faelle(typ=TYPEN, fall=("Beenden", "sonst", "ohne Haekchen")):
            VORGESTELLT[0] = 0.0
            with self.subTest(**f):
                lauf(los(**f))

    def test_eine_bestandene_probe_wird_nicht_wiederholt(self):
        async def los(typ):
            async with Anlage(typ, uhr=True) as a:
                await self._proben(a)
                VORGESTELLT[0] += 3000
                await a.wr._takt(None)
                self.assertEqual(a.proben, 0)
        self.addCleanup(VORGESTELLT.__setitem__, 0, 0.0)
        for typ in TYPEN:
            VORGESTELLT[0] = 0.0
            with self.subTest(typ=typ):
                lauf(los(typ))


class HomeAssistantStoppt(Fall):
    def test_beenden_in_stufe_1(self):
        """Das Beenden ist geschrieben, bevor Home Assistant die Hintergrund-Aufgaben abbricht; danach beginnt nichts."""
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, abstand_s=0.01) as a:
                await a.laeuft_schon(LADEN, 1500)
                self.assertTrue(a.hass.stopp_jobs, "keine Aufgabe für das Herunterfahren angemeldet")
                await a.hass.stufe_1()
                a.folge(self, BEENDEN[typ])
                for modus in (LADEN, KEIN_ENTLADEN):
                    with contextlib.suppress(ServiceValidationError):
                        await a.steuern.async_modus(modus)
                    with contextlib.suppress(ServiceValidationError):
                        await a.steuern.async_leistung("netz_laden", 1500)
                await asyncio.sleep(0.2)
                await a.hass.stufe_2()
                a.folge(self, BEENDEN[typ])
                self.assertEqual((a.helfer_gestellt(), a.hass.meldungen, a.sperre_auf_platte()), ([], [], None))
        self.je(los, faelle(typ=TYPEN))

    def test_aufgabe_abgebrochen_beim_schreiben(self):
        """Ohne Stufe 1: Die Runde wird beim Schreiben abgebrochen. Der Satz ist danach ganz, und das Beenden schreibt der
        Zuhörer auf ``homeassistant_stop`` ohne die Aufgabe."""
        async def los(typ, n):
            async with Anlage(typ, abstand_s=0.02) as a:
                await a.laeuft_schon(LADEN, 1500)
                self.assertTrue(a.hass.hintergrund, "keine Hintergrund-Aufgabe für die Runden")
                abgebrochen = asyncio.Event()

                def abbrechen():
                    a.hass.hintergrund_abbrechen()
                    abgebrochen.set()
                a.nb.beim_schreiben[a.ab + n] = abbrechen
                await a.steuern.async_leistung("netz_laden", 3000)
                await bis(abgebrochen.is_set, "abgebrochen", a)
                await a.bis_folge(befehl(typ, LADEN, 3000))
                a.hass.state = CoreState.stopping
                await a.hass.stufe_2()
                await a.bis_folge(befehl(typ, LADEN, 3000), BEENDEN[typ])
                a.folge(self, befehl(typ, LADEN, 3000), BEENDEN[typ])
        self.je(los, faelle(typ=("kostal",), n=(1,)) + faelle(typ=("sma",), n=(1, 4)))

    def test_neu_laden(self):
        """Wenn ``async_beenden`` zurückkommt, ist alles geschrieben. Nichts ist gesperrt, der Akku-Modus bleibt stehen."""
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, abstand_s=0.01) as a:
                await a.laeuft_schon(LADEN, 1500)
                await a.steuern.async_beenden("neu_laden")
                a.folge(self, BEENDEN[typ])
                self.assertEqual((a.takt.sperre, a.helfer_gestellt(), a.hass.meldungen), (None, [], []))
        self.je(los, faelle(typ=TYPEN))


class GrenzenDanach(Fall):
    """Z-217: Nach „Beenden“ sieht der Gerätetest am Kostal still nach, ob 1038 und 1040 wieder offen sind."""

    def _nachgesehen(self, a):
        return a.wr.geraetetest.grenzen.get("urteil")

    def setUp(self):
        kg = M.WL.geraetetest.KG
        kuerzer = mock.patch.object(kg, "NACHLAUF_S", 0.3)  # für alle Fälle zugleich: Sie laufen nebeneinander
        kuerzer.start()
        self.addCleanup(kuerzer.stop)

    async def _ende(self, a, wie, klein=False):
        await a.laeuft_schon(LADEN, 1500)
        if wie == "knopf":
            await a.steuern.async_beenden("knopf")
        else:
            await a.steuern.async_modus(AUTO)
        await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
        a.nb.extern_bis = 0.0  # seine Wartezeit ist um
        if klein:
            a.nb.werte.update({1038: ("f32", 0.0), 1040: ("f32", 0.0)})

    def test_offen_steht_nichts_im_logbuch(self):
        async def los(wie):
            async with Anlage("kostal", werte={"verloren_s": 1.0}) as a:
                a.nb.werte.update({1038: ("f32", OFFEN[0]), 1040: ("f32", OFFEN[1])})
                await self._ende(a, wie)
                self.assertIn("intern_ab", a.wr.geraetetest.grenzen)
                zeit = [t for t in a.hass.logbuch if "wieder auf intern" in t]
                self.assertEqual(len(zeit), 1 if wie == "knopf" else 0, a.hass.logbuch)
                await bis(lambda: self._nachgesehen(a), "nachgesehen", a)
                self.assertEqual(self._nachgesehen(a), "stehen")
                self.assertFalse([t for t in a.hass.logbuch if "Grenzen geprüft" in t], a.hass.logbuch)
        self.je(los, faelle(wie=("knopf", "auto")))

    def test_zu_klein_steht_es_im_logbuch(self):
        async def los(wie):
            async with Anlage("kostal", werte={"verloren_s": 1.0}) as a:
                await self._ende(a, wie, klein=True)
                await bis(lambda: self._nachgesehen(a), "nachgesehen", a)
                self.assertEqual(self._nachgesehen(a), "klein")
                [zeile] = [t for t in a.hass.logbuch if "Grenzen geprüft" in t]
                self.assertIn("1038 = 0 W", zeile)
        self.je(los, faelle(wie=("knopf", "auto")))

    def test_ein_neuer_befehl_geht_vor(self):
        async def los():
            async with Anlage("kostal", werte={"verloren_s": 1.0}) as a:
                await self._ende(a, "auto", klein=True)
                await a.befehl(LADEN, 1500)
                await asyncio.sleep(1.8)
                self.assertIsNone(self._nachgesehen(a))
                self.assertFalse([t for t in a.hass.logbuch if "Grenzen geprüft" in t], a.hass.logbuch)
        self.je(los, [{}])

    def test_der_sma_hat_nichts_nachzusehen(self):
        async def los():
            async with Anlage("sma") as a:
                await a.laeuft_schon(LADEN, 1500)
                await a.steuern.async_beenden("knopf")
                self.assertFalse([t for t in a.hass.logbuch if "intern" in t], a.hass.logbuch)
        self.je(los, [{}])


class Sperren(Fall):
    """Was gesperrt ist, was davon einen Neustart übersteht und was es wieder löst."""

    def test_ueber_einen_neustart(self):
        """Gespeichert wird, warum gesperrt ist, nicht, dass gerade das Beenden nicht ankommt."""
        async def los(typ):
            async with Anlage(typ) as a:
                a.bleibt = True
                await a.laeuft_schon(LADEN, 1500)
                a.u.zeit_s, a.nb.stumm = 0.1, True
                knopf = asyncio.ensure_future(a.steuern.async_beenden("knopf"))
                await bis(lambda: a.takt.grund == "beenden_misslungen", "drei Versuche gescheitert", a)
                await bis(a.sperre_auf_platte, "die Sperre ist gespeichert", a)
                await asyncio.sleep(0.3)  # auch später schreibt es niemand um
                self.assertEqual(a.sperre_auf_platte()["code"], "knopf")
                spaeter = [s for datei, s in a.hass.verzoegert if datei == SPERREN_DATEI and s > 0]
                self.assertEqual(spaeter, [], "nicht sofort gespeichert")
                a.u.zeit_s, a.nb.stumm = None, False
                await bis(lambda: not a.takt.beschaeftigt, "das Beenden kommt an", a)
                await knopf
                eintrag = a.sperre_auf_platte()
                self.assertEqual((eintrag["sperre"], eintrag["code"]), ("bis_freigabe", "knopf"))
                self.assertTrue(eintrag["zeit"])
                self.assertEqual(a.platte[SPERREN_DATEI]["version"], 1)
            async with Anlage(typ, vorher=a) as b:
                b.bleibt, b.ab = True, len(b.nb.folge)
                self.assertEqual((b.takt.mitgegeben, b.takt.zustand), (("bis_freigabe", "knopf"), "gesperrt"))
                await self.abgelehnt(b, LADEN)
                await b.steuern.async_modus(AUTO)
                b.hass.states.async_set(HELFER, H_LADEN)
                b.hass.states.async_set(HELFER, H_AUTO, context=Context(user_id="mensch"))
                await asyncio.sleep(0.05)
                await self.abgelehnt(b, KEIN_ENTLADEN)  # „Automatik“ löst sie nicht
                await b.steuern.async_freigeben()
                self.assertFalse(b.sperre_auf_platte())
                self.assertEqual(b.takt.zustand, "bereit")
                b.folge(self)
            async with Anlage(typ, vorher=b) as c:
                self.assertEqual((c.takt.mitgegeben, c.takt.zustand), (None, "bereit"))
        with mock.patch.multiple(M.SK, BEENDEN_ABSTAND_S=0.05, BEENDEN_DANACH_S=0.05):
            self.je(los, faelle(typ=TYPEN))

    def test_bis_automatik_uebersteht_ihn_nicht(self):
        async def los(typ):
            async with Anlage(typ, werte=SCHNELL) as a:
                a.bleibt = True
                await a.laeuft_schon(LADEN, 1500)
                await a.ende_von_selbst()
                self.assertEqual(a.takt.sperre, "bis_automatik")
                await self.abgelehnt(a, LADEN, 1500)
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                self.assertFalse(a.sperre_auf_platte())
            async with Anlage(typ, vorher=a) as b:
                self.assertEqual((b.takt.mitgegeben, b.takt.zustand), (None, "bereit"))
        self.je(los, faelle(typ=TYPEN))

    def test_datei_nicht_lesbar(self):
        """Im Zweifel gesperrt; der Knopf löst es."""
        async def los(typ, fehler):
            async with Anlage(typ, ladefehler={SPERREN_DATEI: fehler}) as a:
                self.assertEqual((a.takt.sperre, a.takt.zustand), ("bis_freigabe", "gesperrt"))
                await self.abgelehnt(a, KEIN_ENTLADEN)
                self.assertEqual(a.nb.folge, [])
                await a.steuern.async_freigeben()
                await a.befehl(KEIN_ENTLADEN)
                await a.bis_folge(befehl(typ, KEIN_ENTLADEN))
        self.je(los, faelle(typ=TYPEN, fehler=(HomeAssistantError("kaputt"), NotImplementedError())))

    def test_loest_sich_von_selbst(self):
        """``pause_s`` nach dem Ende, wenn Akku-Modus und Auswahl beide wirklich „Automatik“ melden, sonst nicht."""
        geloest = {}  # (Typ, Fall)

        async def los(typ, name):
            aktiv = name == "von 2.0 gestellt"
            helfer = {"Helfer nicht verfügbar": "unavailable", "Helfer unbekannt": "unknown",
                      "kein Helfer": None}.get(name, H_AUTO)
            async with Anlage(typ, stufe="aktiv" if aktiv else "beobachten", helfer=H_LADEN if aktiv else helfer,
                              werte={**SCHNELL, "pause_s": 1.0}) as a:
                await a.laeuft_schon(LADEN, 1500)
                if name.startswith("Auswahl"):
                    a.hass.states.async_set(a.auswahl, "unavailable" if name.endswith("verfügbar") else "unknown")
                ab = asyncio.get_running_loop().time()
                await a.ende_von_selbst()
                if name in LOEST_SICH:
                    await bis(lambda: a.takt.sperre is None, f"{name}: löst sich", a)
                    self.assertGreaterEqual(asyncio.get_running_loop().time() - ab, 1.0, name)
                    geloest[typ, name] = True
                    await a.steuern.async_modus(KEIN_ENTLADEN)
                else:
                    await bis(lambda: len(geloest) == len(LOEST_SICH) * 2, f"{name}: die anderen haben sich gelöst", a)
                    await asyncio.sleep(1.0)
                    self.assertEqual(a.takt.sperre, "bis_automatik", name)
        self.je(los, faelle(typ=TYPEN, name=(*LOEST_SICH, *LOEST_SICH_NICHT)))

    def test_ein_mensch_loest_sofort(self):
        """Stellt ein Mensch den Akku-Modus auf „Automatik“, ist sie gleich weg. Tut es eine Automation, bleibt die Pause."""
        async def los(typ):
            async with Anlage(typ, helfer=H_LADEN, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                await a.ende_von_selbst()
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                for ctx in (Context(), Context(parent_id="automation")):
                    a.hass.states.async_set(HELFER, H_AUTO, context=ctx)
                    await asyncio.sleep(0.1)
                    self.assertEqual(a.takt.sperre, "bis_automatik")
                    a.hass.states.async_set(HELFER, H_LADEN, context=ctx)
                a.hass.states.async_set(HELFER, H_AUTO, context=Context(user_id="mensch"))
                await bis(lambda: a.takt.sperre is None, "gelöst", a, 5)
        self.je(los, faelle(typ=TYPEN))


class KnopfOhneEigenenBefehl(Fall):
    """„Sofort beenden“ gleich nach dem Start: 2.0 weiß nicht, ob von ihm noch etwas läuft."""

    def test_ohne_beleg_wird_nichts_geschrieben(self):
        """Neue Firmware, ein fehlendes Häkchen oder kein Beleg fürs Beenden: nur sperren und sagen, warum."""
        async def los(typ, fall):
            async with Anlage(typ) as davor:
                davor.bleibt = True
            alt = {38: davor.nb.werte[38]} if typ == "kostal" else {30059: davor.nb.werte[30059]}
            code = "folgt_nicht" if fall == "schon gesperrt" else "knopf_nichts_geschrieben"
            if fall == "schon gesperrt":
                davor.platte[SPERREN_DATEI] = {"version": 1, "data": {EINTRAG: {
                    "sperre": "bis_freigabe", "code": code, "zeit": _jetzt().isoformat()}}}
            if fall != "haekchen":
                davor.nb.werte.update({38: ("str:8", "01.99")} if typ == "kostal" else {30059: 0x04090052})
            async with Anlage(typ, vorher=davor, frei=False,
                              options={"wr_steuern_allein": False} if fall == "haekchen" else None) as a:
                a.nb.werte.update(alt if fall == "haekchen" else {})
                grund = "allein_fehlt" if fall == "haekchen" else "test_fehlt"
                self.assertEqual(a.takt.freigabe.gruende, (grund,))
                await a.steuern.async_beenden("knopf")
                await bis(lambda: a.hass.meldungen and a.sperre_auf_platte(), "gemeldet und gesperrt", a)
                await asyncio.sleep(0.1)
                self.assertEqual((a.nb.schreiben, a.steuern.laeuft), ([], False))
                self.assertEqual(a.sperre_auf_platte()["code"], code)
                [(_titel, text)] = a.hass.meldungen
                self.assertIn("2.0 hat nichts an den", text)
                self.assertIn(a.steuern.weg.regelwerk.text(grund), text)
        self.je(los, faelle(typ=TYPEN, fall=("firmware", "haekchen", "schon gesperrt")))

    def test_ist_kein_befehl_frei_schreibt_er_nichts(self):
        """Dann steht dort auch keiner von 2.0. Fällt der Wechselrichter nie von selbst zurück, bliebe er sonst für immer
        bei dem stehen, was das Beenden schreibt."""
        async def los(typ):
            async with Anlage(typ) as davor:
                davor.bleibt = True
            datei, nein = davor.platte["byd_hvs_manager.geraetetest"], M.TE.FAELLT_NICHT_ZURUECK
            datei["data"] = M.TE.uebernehmen(datei["data"], davor.wr.rahmen(), M.TE.Lauf(teil=2, rueckfaelle=tuple(
                M.TE.Rueckfall(b, nein, None) for b in (M.TE.NETZLADEN, M.TE.ENTLADEN, M.TE.ENTLADEN_SPERREN))), _jetzt())
            async with Anlage(typ, vorher=davor, frei=False) as a:
                self.assertEqual(a.takt.freigabe.gruende, ("kein_befehl",))
                await a.steuern.async_beenden("knopf")
                await bis(lambda: a.hass.meldungen and a.sperre_auf_platte(), "gemeldet und gesperrt", a)
                await asyncio.sleep(0.1)
                self.assertEqual((a.nb.schreiben, a.steuern.laeuft), ([], False))
                self.assertEqual(a.sperre_auf_platte()["code"], "knopf_nichts_geschrieben")
                [(_titel, text)] = a.hass.meldungen
                self.assertIn("2.0 hat nichts an den", text)
                self.assertIn("Gerade ist kein Befehl erlaubt.", text)
        self.je(los, faelle(typ=TYPEN))

    def test_die_codes_fuer_die_karte(self):
        """Neben jedem Text steht sein Code, in derselben Reihenfolge: Die Karte zeigt die Sprache des Benutzers."""
        async def los(typ):
            async with Anlage(typ) as davor:
                davor.bleibt = True
            async with Anlage(typ, vorher=davor, frei=False, options={"wr_steuern_allein": False}) as a:
                await a.steuern.async_beenden("knopf")
                x, f, text = a.steuern.attribute(), a.takt.freigabe, a.steuern.weg.regelwerk.text
                self.assertEqual((x["grund_code"], x["gruende_codes"]), ("knopf_nichts_geschrieben", ["allein_fehlt"]))
                self.assertEqual((x["gruende"], x["gesperrt_codes"]), ([text("allein_fehlt")], f.gesperrt))
                self.assertEqual(x["gesperrt"], {m: text(c) for m, c in f.gesperrt.items()})
                self.assertIsNot(x["gesperrt_codes"], f.gesperrt)
                json.dumps(x)
        self.je(los, faelle(typ=TYPEN))

    def test_die_wartezeit_ist_zu_kurz_und_kein_befehl_frei(self):
        """Der Dialog nimmt beim Kostal schon ab 30 s an. Dann lautet der Grund „wartezeit“ und nicht „kein_befehl“."""
        async def los():
            async with Anlage("kostal") as davor:
                davor.bleibt = True
            datei, nein = davor.platte["byd_hvs_manager.geraetetest"], M.TE.FAELLT_NICHT_ZURUECK
            datei["data"] = M.TE.uebernehmen(datei["data"], davor.wr.rahmen(), M.TE.Lauf(teil=2, rueckfaelle=tuple(
                M.TE.Rueckfall(b, nein, None) for b in (M.TE.NETZLADEN, M.TE.ENTLADEN, M.TE.ENTLADEN_SPERREN))), _jetzt())
            async with Anlage("kostal", vorher=davor, frei=False, options={"kt_wartezeit": 45}) as a:
                self.assertEqual(a.takt.freigabe.gruende, ("wartezeit",))
                await a.steuern.async_beenden("knopf")
                await bis(lambda: a.hass.meldungen and a.sperre_auf_platte(), "gemeldet und gesperrt", a)
                await asyncio.sleep(0.1)
                self.assertEqual((a.nb.schreiben, a.steuern.laeuft), ([], False))
        self.je(los, [{}])

    def test_er_wartet_auf_die_lese_probe(self):
        """Solange sie nicht bestanden ist, schreibt er nichts; mit ihr beendet er, was belegt ist, und sonst nichts."""
        async def los(typ, belegt_):
            async with Anlage(typ) as davor:
                davor.bleibt = True
            wieder_da = davor.ohne_ladestand()
            if not belegt_:
                davor.platte.pop("byd_hvs_manager.geraetetest")
            async with Anlage(typ, vorher=davor, frei=False, werte=SCHNELL) as a:
                self.assertEqual(a.wr.probe["zustand"], "nicht_bestanden")
                knopf = asyncio.ensure_future(a.steuern.async_beenden("knopf"))
                await asyncio.sleep(0.5)
                self.assertEqual((a.nb.schreiben, a.takt.beschaeftigt), ([], True))
                wieder_da()
                await a.wr.async_probe()  # der Knopf „Lese-Probe starten“
                self.assertEqual(a.wr.probe["zustand"], "bestanden")
                if belegt_:
                    await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "entschieden", a)
                await knopf
                await asyncio.sleep(0.2)
                a.folge(self, *([BEENDEN[typ]] if belegt_ else []))
                self.assertEqual(a.takt.sperr_code, "knopf" if belegt_ else "knopf_nichts_geschrieben")
        for belegt_ in (True, False):
            self.je(los, faelle(typ=TYPEN, belegt_=(belegt_,)))

    def test_mit_beleg_beendet_er_wie_bisher(self):
        async def los(typ):
            async with Anlage(typ) as a:
                await a.steuern.async_beenden("knopf")
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                a.folge(self, BEENDEN[typ])
                self.assertEqual(a.takt.sperr_code, "knopf")
        self.je(los, faelle(typ=TYPEN))


class ProbeKnopf(Fall):
    """„Lese-Probe starten“: Hat gerade ein anderer den Wechselrichter, geschah bisher nichts, und niemand erfuhr es."""

    def setUp(self):
        self.addCleanup(mock.patch.stopall)
        mock.patch.multiple(M.WL.geraetetest.KG, NACHSCHREIBEN_S=0.1, VORLAUF_S=0.1).start()
        mock.patch.multiple(M.WL.geraetetest_sma.SG, NACHSCHREIBEN_S=0.1, VORLAUF_S=0.1).start()

    async def druecken(self, a, grund=None):
        """Er liest, oder er sagt, warum nicht."""
        davor = a.wr.probe
        knopf = M.BT.WrProbeButton(a.entry, a.typ).async_press()
        if grund is None:
            await knopf
            self.assertIsNot(a.wr.probe, davor)
            return
        with self.assertRaises(ServiceValidationError) as c:
            await knopf
        self.assertEqual((c.exception.translation_key, c.exception.translation_placeholders),
                         ("wr_steuern_abgelehnt", {"grund": a.steuern.weg.regelwerk.text(grund)}))
        self.assertIs(a.wr.probe, davor)

    def test_solange_ein_befehl_laeuft(self):
        async def los(typ):
            async with Anlage(typ, werte=SCHNELL) as a:
                await self.druecken(a)
                await a.laeuft_schon(LADEN, 1500)
                await self.druecken(a, "befehl_laeuft")
                a.nb.weg = True
                await a.steuern.async_modus(AUTO)
                await self.druecken(a, "befehl_laeuft")  # das Beenden kam noch nicht an
                a.nb.weg = False
                await bis(lambda: not a.steuern.laeuft, "beendet", a)
                await self.druecken(a)
        self.je(los, faelle(typ=TYPEN))

    def test_solange_der_geraetetest_laeuft(self):
        """Auch ohne das Häkchen zum Steuern."""
        async def los(typ, erlaubt):
            async with Anlage(typ, frei=False, options={"wr_steuern_erlaubt": erlaubt}) as a:
                a.wr.geraetetest.schritt_s = 0.4
                self.assertEqual(await a.wr.geraetetest.async_starten(), [])
                await self.druecken(a, "geraetetest_laeuft")
                await a.wr.geraetetest.async_abbrechen()
                await bis(lambda: not a.wr.geraetetest.laeuft, "zu Ende", a)
                await self.druecken(a)
        self.je(los, faelle(typ=TYPEN, erlaubt=(True, False)))

    def test_solange_ein_beenden_auf_die_probe_wartet(self):
        """Dann ist er gerade das, was fehlt."""
        async def los(typ):
            async with Anlage(typ) as davor:
                davor.bleibt = True
            wieder_da = davor.ohne_ladestand()
            async with Anlage(typ, vorher=davor, frei=False, werte=SCHNELL) as a:
                knopf = asyncio.ensure_future(a.steuern.async_beenden("knopf"))
                await bis(lambda: a.takt.beschaeftigt, "wartet", a)
                await self.druecken(a)
                wieder_da()
                await self.druecken(a)
                await a.bis_folge(BEENDEN[typ])
                await knopf
        self.je(los, faelle(typ=TYPEN))

    def test_wer_nicht_steuern_kann(self):
        """Der Sungrow hat weder Steuern noch Gerätetest."""
        async def los():
            wr = types.SimpleNamespace(async_probe=mock.AsyncMock(), steuern=None, geraetetest=None)
            knopf = M.BT.WrProbeButton(types.SimpleNamespace(
                entry_id=EINTRAG, runtime_data=types.SimpleNamespace(wr=wr)), "sungrow")
            await knopf.async_press()
            wr.async_probe.assert_awaited_once_with()
        lauf(los())


class Stillstand(Fall):
    """Home Assistant oder die ganze virtuelle Maschine stand still. Am Wechselrichter lief die Zeit weiter."""

    def setUp(self):
        self.addCleanup(VORGESTELLT.__setitem__, 0, 0.0)

    def nacheinander(self, los, wie):
        for f in wie:  # ``VORGESTELLT`` gilt für alle
            VORGESTELLT[0] = 0.0
            with self.subTest(**f):
                lauf(los(**f))

    def test_mitten_im_satz(self):
        """Nach 30 s ist ein Auftrag überholt: Der Rest geht nicht mehr hinaus, die nächste Runde entscheidet neu. Das gilt
        auch fürs Beenden, und auch, wenn nur die Uhrzeit zeigt, dass Zeit verging."""
        async def los(typ, beendet, s, uhr):
            async with Anlage(typ, uhr=uhr, werte={} if uhr else {"neu_ab_s": 100}) as a:
                await a.laeuft_schon(LADEN, 1500)
                satz = BEENDEN[typ] if beendet else befehl(typ, LADEN, 1000, gesenkt=True)
                still, veraltet, melden = [], [], a.takt.fehlgeschlagen

                def fehlgeschlagen(*x):
                    veraltet.append(x[-1])
                    melden(*x)
                a.takt.fehlgeschlagen = fehlgeschlagen

                def steht_still():
                    VORGESTELLT[0] += s
                    still.append(1)
                a.nb.beim_schreiben[a.ab + 2] = steht_still
                if beendet:
                    await a.steuern.async_modus(AUTO)
                else:
                    await a.steuern.async_leistung("netz_laden", 1000)
                await bis(lambda: still and not a.wr._sperre.locked(), "Ende der Runde", a)
                self.assertEqual(veraltet, [True] if s > 30 else [])
                if not uhr:  # die nächste Runde kommt erst in 10 bis 30 s
                    self.assertEqual(len(a.nb.folge) - a.ab, 2 if s > 30 else len(satz), a.nb.folge[a.ab:])
                    self.assertEqual(a.takt.zustand == "gestoert", s > 30)
                    return
                await bis(lambda: len(a.nb.folge) >= a.ab + 2 + (len(satz) if s > 30 else 1), "die nächste Runde", a)
                rest = a.nb.folge[a.ab + 2:][:len(satz)]
                self.assertEqual(rest[0][0] == satz[2][0], s <= 30, a.nb.folge[a.ab:])
                if s > 30:
                    self.assertEqual(dict(rest), dict(satz), "von vorn und ganz")
                self.assertEqual(a.takt.modus, AUTO if beendet else LADEN)
        self.nacheinander(los, faelle(typ=TYPEN, beendet=(False, True), s=(31, 28), uhr=(True, False)))

    def test_die_virtuelle_maschine_war_angehalten(self):
        """Dann blieb auch die Uhr stehen, nach der 2.0 rechnet. Der Befehl von vorher ist längst vorbei und kommt nicht
        wieder."""
        async def los(typ, stufe):
            async with Anlage(typ, stufe=stufe, helfer=H_LADEN, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                VORGESTELLT[0] += 8 * 3600
                await bis(lambda: not a.takt.beschaeftigt, "zu Ende", a, 5)
                self.assertEqual(a.nb.folge[-len(BEENDEN[typ]):], BEENDEN[typ])
                self.assertEqual((a.takt.grund, a.takt.sperre), ("stillstand", "bis_automatik"))
                await bis(lambda: a.hass.meldungen, "gemeldet", a)
                [(_titel, text)] = a.hass.meldungen
                self.assertIn("stand eine Zeit lang still", text)
                await asyncio.sleep(0.1)
                self.assertEqual(a.helfer_gestellt(), [H_AUTO] if stufe == "aktiv" else [])
                await a.steuern.async_freigeben()
                await a.steuern.async_modus(KEIN_ENTLADEN)
                await asyncio.sleep(0.5)
                self.assertEqual(a.takt.modus, KEIN_ENTLADEN, "der nächste Befehl hat damit nichts zu tun")
        self.nacheinander(los, faelle(typ=TYPEN, stufe=("aktiv", "beobachten")))

    def test_mitten_im_lesen(self):
        """Die Runde hatte schon begonnen: Auch dann geht kein Satz des alten Befehls mehr hinaus, nur noch das Beenden.
        Springt die Uhr nur kurz oder rückwärts, läuft er weiter."""
        async def los(typ, wo, s):
            async with Anlage(typ, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                soll = [BEENDEN[typ]] if s == "8 Stunden" else [befehl(typ, LADEN, 1500)]
                um = {"8 Stunden": 8 * 3600, "kurz": a.takt.werte.neu_ab_s - 5, "rückwärts": -7200}[s]

                def springt():
                    VORGESTELLT[0] += um
                    a.ab = len(a.nb.folge)
                if wo == "Messwert":
                    a.nb.beim_register[514 if typ == "kostal" else 30845] = springt
                else:  # Modell und Firmware: gelesen vor dem ersten Satz des nächsten Befehls
                    a.nb.beim_register[46 if typ == "kostal" else 30059] = springt
                    await a.befehl(ENTLADEN, 500)
                    soll = soll if s == "8 Stunden" else [befehl(typ, ENTLADEN, 500)]
                await bis(lambda: not a.nb.beim_register, "die Uhr sprang", a)
                await a.bis_folge(*soll)
                if s != "8 Stunden":
                    await bis(lambda: len(a.nb.folge) >= a.ab + 12, "schreibt weiter", a)
                    self.assertEqual((a.takt.zustand, a.takt.sperre), ("steuert", None))
                else:
                    await bis(lambda: not a.takt.beschaeftigt, "zu Ende", a)
                    await asyncio.sleep(0.3)
                    self.assertEqual((a.takt.grund, a.takt.sperre), ("stillstand", "bis_automatik"))
                a.folge(self, *soll)
        self.nacheinander(los, faelle(typ=TYPEN, wo=("Messwert", "Kennung"), s=("8 Stunden", "kurz", "rückwärts")))

    def test_das_beenden_steht_noch_aus(self):
        """Dann endet kein Befehl mehr: Es gibt nichts zu sperren und nichts zu melden, nur das Beenden kommt noch."""
        async def los(typ):
            async with Anlage(typ, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.nb.weg = True
                await a.steuern.async_modus(AUTO)
                n = a.nb.verbindungen
                VORGESTELLT[0] += 9000
                await bis(lambda: a.nb.verbindungen >= n + 3, "versucht es weiter", a)
                a.ab, a.nb.weg = len(a.nb.folge), False
                await a.bis_folge(BEENDEN[typ])
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                self.assertEqual((a.takt.grund, a.takt.sperre), ("automatik", None))
                self.assertNotIn("Zeit lang still", str(a.hass.meldungen))
        with mock.patch.multiple(M.SK, BEENDEN_ABSTAND_S=0.05, BEENDEN_DANACH_S=0.05):
            self.nacheinander(los, faelle(typ=TYPEN))

    def test_andere_spruenge_der_uhr(self):
        """Rückwärts, kürzer, als der Wechselrichter wartet, bis er selbst übernimmt, oder ohne Befehl: Das zählt nicht."""
        async def los(typ):
            async with Anlage(typ, werte=SCHNELL) as a:
                VORGESTELLT[0] += 9000
                await a.laeuft_schon(LADEN, 1500)
                neu_ab = a.takt.werte.neu_ab_s
                for s in (neu_ab - 5, neu_ab - 5, neu_ab - 5, -7200):
                    VORGESTELLT[0] += s
                    n = len(a.nb.folge)
                    await bis(lambda n=n: len(a.nb.folge) >= n + 12, "schreibt weiter", a)
                    self.assertEqual((a.takt.modus, a.takt.zustand), (LADEN, "steuert"), s)
                await a.steuern.async_modus(AUTO)
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                VORGESTELLT[0] += 9000
                await a.steuern.async_modus(LADEN)
                await a.steuern.async_leistung("netz_laden", 1500)
                await asyncio.sleep(0.5)
                self.assertEqual((a.takt.modus, a.takt.sperre), (LADEN, None))
                VORGESTELLT[0] += 9000
                await a.steuern.async_modus(ENTLADEN)  # wählt jemand danach einen anderen, gilt der
                await a.steuern.async_leistung("netz_entladen", 500)
                await asyncio.sleep(0.5)
                self.assertEqual((a.takt.modus, a.takt.sperre), (ENTLADEN, None))
        self.nacheinander(los, faelle(typ=TYPEN))


class WerIhnGab(Fall):
    """Wer den Befehl gab, entscheidet, wann er endet: Gilt die Akku-Steuerung nicht mehr, dann auch ihr Befehl nicht."""

    SCHLUSS = {
        "nur beobachten": lambda st: setattr(st, "stufe", "beobachten"),
        "aus": lambda st: (setattr(st, "stufe", "aus"), setattr(st, "kern", None)),
        "angehalten": lambda st: setattr(st, "kern", None),
        "alte Automation eingeschaltet": lambda st: setattr(st, "alte", lambda: ["automation.alt"]),
        "stellt eine andere Auswahl": lambda st: setattr(st.kern.r, "steuermodus", "select.andere"),
    }

    def test_akku_steuerung_gilt_nicht_mehr(self):
        """Ihr Befehl endet mit der nächsten Runde, einer von Hand läuft weiter. Gesperrt und gemeldet wird nichts."""
        async def los(typ, wie, hand):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500, Context(user_id="mensch") if hand else Context(parent_id=AKKU_STEUERUNG))
                await asyncio.sleep(0.3)
                self.assertEqual(a.takt.modus, LADEN)
                self.SCHLUSS[wie](a.entry.runtime_data.steuerung)
                if hand:
                    n = len(a.nb.folge)
                    await bis(lambda: len(a.nb.folge) >= n + 18, "lädt weiter", a)
                    await a.bis_folge(befehl(typ, LADEN, 1500))
                    return
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a, 5)
                a.folge(self, befehl(typ, LADEN, 1500), BEENDEN[typ])
                self.assertEqual((a.takt.grund, a.takt.sperre, a.hass.meldungen), ("automatik", None, []))
                await a.steuern.async_modus(KEIN_ENTLADEN)  # und von Hand geht der nächste gleich
        self.je(los, faelle(typ=TYPEN, wie=self.SCHLUSS, hand=(False, True)))

    def test_ueber_die_optionen_sofort(self):
        """Die Stufe ändert sich ohne Neuladen: nicht erst nach der nächsten Runde."""
        async def los(typ, stufe):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN) as a:
                await a.laeuft_schon(LADEN, 1500, Context(parent_id=AKKU_STEUERUNG))
                a.steuern.async_optionen()  # etwas anderes wurde geändert
                self.assertEqual(a.takt.modus, LADEN)
                a.entry.runtime_data.steuerung.stufe = stufe
                a.steuern.async_optionen()
                self.assertEqual((a.takt.modus, a.takt.grund), (AUTO, "automatik"))
                await a.bis_folge(BEENDEN[typ])
        self.je(los, faelle(typ=TYPEN, stufe=("beobachten", "aus")))

    def test_der_letzte_zaehlt(self):
        """Wer die Auswahl zuletzt stellte, dem gehört der Befehl, auch wenn es derselbe ist."""
        async def los(typ, zuletzt_hand):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, werte=SCHNELL) as a:
                wer = [Context(parent_id=AKKU_STEUERUNG), Context(user_id="mensch")]
                await a.laeuft_schon(LADEN, 1500, wer[not zuletzt_hand])
                await a.steuern.async_modus(LADEN, wer[zuletzt_hand])
                a.entry.runtime_data.steuerung.stufe = "beobachten"
                await asyncio.sleep(0.5)
                self.assertEqual(a.takt.modus, LADEN if zuletzt_hand else AUTO)
        self.je(los, faelle(typ=TYPEN, zuletzt_hand=(True, False)))

    def test_ein_mensch_stellt_den_akku_modus_auf_automatik(self):
        """Dann endet jeder Befehl, in jeder Stufe. Stellt ihn etwas anderes, entscheidet wie bisher die Akku-Steuerung."""
        async def los(typ, stufe, wer):
            async with Anlage(typ, stufe=stufe, helfer=H_LADEN) as a:
                await a.laeuft_schon(LADEN, 1500)
                a.hass.states.async_set(HELFER, H_AUTO, context={
                    "Mensch": Context(user_id="mensch"), "Automation": Context(parent_id="automation"),
                    "von selbst": Context()}[wer])
                if wer != "Mensch":
                    await asyncio.sleep(0.3)
                    self.assertEqual(a.takt.modus, LADEN)
                    return
                self.assertEqual((a.takt.modus, a.takt.grund, a.takt.sperre), (AUTO, "automatik", None))
                await a.bis_folge(BEENDEN[typ])
                self.assertEqual(a.hass.meldungen, [])
        self.je(los, faelle(typ=TYPEN, stufe=("aktiv", "beobachten", "aus"), wer=("Mensch", "Automation", "von selbst")))


LOEST_SICH = ("steht schon dort", "von 2.0 gestellt", "kein Helfer")
LOEST_SICH_NICHT = ("Helfer nicht verfügbar", "Helfer unbekannt", "Auswahl nicht verfügbar", "Auswahl unbekannt")


class EndeUndAblehnung(Fall):
    def test_akku_modus(self):
        """Nach einem Ende von selbst stellt 2.0 den Akku-Modus auf „Automatik“, aber nur bei „Aktiv“ und nie anders."""
        enden = [("aktiv", LADEN, "soc_oben", [H_AUTO]), ("aktiv", ENTLADEN, "soc_unten", [H_AUTO]),
                 ("aktiv", LADEN, "knopf", [H_AUTO]), ("beobachten", LADEN, "soc_oben", []),
                 ("beobachten", LADEN, "knopf", []),
                 ("aus", LADEN, "soc_oben", []), ("aktiv", LADEN, "zuruecksetzen", []), ("aktiv", LADEN, "auto", [])]

        async def los(typ, ende):
            stufe, modus, code, soll = ende
            async with Anlage(typ, stufe=stufe, helfer=H_LADEN if modus == LADEN else H_ENTLADEN, werte=SCHNELL) as a:
                await a.laeuft_schon(modus, 500)
                if code.startswith("soc"):
                    await a.ende_von_selbst(code)
                else:
                    await (a.steuern.async_modus(AUTO) if code == "auto" else a.steuern.async_beenden(code))
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                if soll:
                    await bis(a.helfer_gestellt, f"{code}: Akku-Modus auf Automatik", a)
                await asyncio.sleep(0.5)
                self.assertEqual(a.helfer_gestellt(), soll, (typ, stufe, code))
                self.assertEqual((a.takt.modus, a.takt.leistung_w), (AUTO, 0))
        self.je(los, faelle(typ=TYPEN, ende=enden))

    def test_meldung_je_grund_hoechstens_alle_30_minuten(self):
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, werte=SCHNELL, uhr=True) as a:
                async def einmal(code):
                    a.hass.states.async_set(HELFER, H_LADEN)
                    await a.steuern.async_modus(LADEN)
                    await a.steuern.async_leistung("netz_laden", 1500)
                    await bis(lambda: a.takt.zustand == "steuert" and not a.rest(satz)[0], "lädt", a)
                    vorher = len(a.hass.meldungen)
                    if code == "steuerung_weg":
                        a.steuerung_da(False)
                        await bis(lambda: a.takt.sperr_code == code, "Ende", a)
                    else:
                        await a.ende_von_selbst(code)
                    await bis(lambda: not a.takt.beschaeftigt and a.hass.states.is_state(HELFER, H_AUTO), "zu Ende", a)
                    await asyncio.sleep(0.2)
                    a.steuerung_da(True)
                    await a.steuern.async_freigeben()
                    a.ab = len(a.nb.folge)
                    return len(a.hass.meldungen) - vorher
                satz = befehl(typ, LADEN, 1500)
                if typ == "sma":
                    await a.befehl(KEIN_ENTLADEN)  # das Beenden nach dem Start ist damit erledigt oder entfällt
                    await a.bis_folge(befehl(typ, KEIN_ENTLADEN))
                    await a.steuern.async_modus(AUTO)
                    await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                    a.ab = len(a.nb.folge)
                self.assertEqual(await einmal("soc_oben"), 1)
                self.assertTrue(all((a.hass.meldungen[-1][1], a.hass.meldungen[-1][0])))
                self.assertEqual(await einmal("soc_oben"), 0)
                self.assertGreaterEqual(await einmal("steuerung_weg"), 1)  # ein anderer Grund
                VORGESTELLT[0] += 31 * 60
                self.assertEqual(await einmal("soc_oben"), 1)
        self.addCleanup(VORGESTELLT.__setitem__, 0, 0.0)
        with mock.patch.multiple(M.SK, BEENDEN_ABSTAND_S=0.05):
            for typ in ("kostal", "sma"):
                VORGESTELLT[0] = 0.0
                with self.subTest(typ=typ):
                    lauf(los(typ))

    def test_ende_und_ablehnung_melden_sich_beide(self):
        """Der Befehl endet, und gleich danach lehnt 2.0 aus demselben Grund den nächsten ab: Das sind zwei Meldungen."""
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, werte=SCHNELL) as a:
                await a.laeuft_schon(LADEN, 1500, Context(parent_id=AKKU_STEUERUNG))
                await a.ende_von_selbst("soc_oben")
                await bis(lambda: a.hass.meldungen, "das Ende gemeldet", a)
                for _ in range(3):
                    a.hass.states.async_set(HELFER, H_LADEN)
                    with self.assertRaises(ServiceValidationError):
                        await a.steuern.async_modus(LADEN, Context(parent_id=AKKU_STEUERUNG))
                    await asyncio.sleep(0.1)
                titel = [t for t, _text in a.hass.meldungen]
                self.assertEqual(len(titel), 2, a.hass.meldungen)
                self.assertNotIn("nicht angenommen", titel[0])
                self.assertIn("nicht angenommen", titel[1])
        self.je(los, faelle(typ=TYPEN))

    def test_wer_die_ablehnung_meldet(self):
        """Lehnt 2.0 der Akku-Steuerung einen Befehl ab, sagt es das selbst; die weiteren Versuche desselben Laufs gehören
        dazu. Die Leistung meldet weiter die Akku-Steuerung, und eine Ablehnung für die Hand geht sie nichts an."""
        async def los(typ, wer, code):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN) as a:
                st = a.entry.runtime_data.steuerung
                if code != "leistung_gross":
                    await a.steuern.async_beenden("knopf")
                    a.hass.states.async_set(HELFER, H_LADEN if code == "gesperrt" else H_AUTO)
                st.abgelehnt = False
                context = Context(parent_id=AKKU_STEUERUNG) if wer == "Akku-Steuerung" else Context(user_id="ich")
                with self.assertRaises(ServiceValidationError):
                    if code == "leistung_gross":
                        await a.steuern.async_leistung(ROLLE[LADEN], 99999, context)
                    else:
                        await a.steuern.async_modus(LADEN, context)
                self.assertIs(st.abgelehnt, wer == "Akku-Steuerung" and code != "leistung_gross")
        self.je(los, faelle(typ=TYPEN, wer=("Akku-Steuerung", "Hand"), code=("gesperrt", "noch ein Versuch",
                                                                             "leistung_gross")))

    def test_die_akku_steuerung_meldet_es_nicht_noch_einmal(self):
        """„… ließ sich nicht stellen. Die Automation versucht es alle 5 Minuten wieder“ stimmt dann nicht: Der Akku-Modus
        steht schon wieder auf „Automatik“."""
        basis, gemeldet = M.ST.Treiber, []

        async def melde(_selbst, m):
            gemeldet.append(m)

        async def los():
            st = object.__new__(M.ST.Steuerung)
            st.kern, st._aktuell, st.abgelehnt, st.eigene = None, None, False, collections.deque()

            async def aufruf(ergebnis):
                async def ruft(selbst, _s, _ctx):
                    if ergebnis == "abgelehnt":
                        selbst.abgelehnt = True
                    return ergebnis == "gut"
                with mock.patch.object(basis, "_aufruf", ruft):
                    self.assertIs(await st._aufruf(None, types.SimpleNamespace(id="lauf")), ergebnis == "gut")

            async def kommt_an(anlass):
                gemeldet.clear()
                m = types.SimpleNamespace(anlass=anlass)
                await st._melde(m)
                return gemeldet == [m]
            with mock.patch.object(basis, "_melde", melde):
                for letzter, soll in (("abgelehnt", False), ("fehler", True), ("gut", True)):
                    await aufruf("abgelehnt")
                    await aufruf(letzter)
                    self.assertEqual([await kommt_an(x) for x in ("fehler", "ende", "korrektur")], [soll, True, True],
                                     letzter)
        lauf(los())

    def test_freigabe_weg_ohne_befehl(self):
        """Die Akku-Steuerung steht auf „Aktiv“, und 2.0 darf nicht mehr: Das erführe sonst niemand, bis sie es wieder
        versucht. Lief ein Befehl, meldet sich schon dessen Ende."""
        async def los(typ, fall):
            async with Anlage(typ, stufe="beobachten" if fall == "beobachten" else "aktiv", helfer=H_LADEN,
                              werte=SCHNELL) as a:
                if fall == "ein Befehl lief":
                    await a.laeuft_schon(LADEN, 1500)
                if fall == "andere Auswahl":
                    a.entry.runtime_data.steuerung.kern.r.steuermodus = "select.andere"
                a.neue_firmware()
                if fall == "ein Befehl lief":
                    a.nb.weg = True
                    await bis(lambda: a.takt.zustand == "gestoert", "gestört", a)
                    a.nb.weg = False
                    await bis(lambda: not a.takt.beschaeftigt, "zu Ende", a)
                if fall == "neu geladen":
                    await a.neu_laden()
                    await bis(lambda: a.wr.probe is not None, "die Probe", a)
                elif fall == "Home Assistant wird beendet":
                    await a.hass.stufe_1()
                for _ in range(2):
                    await a.wr.async_probe()
                await asyncio.sleep(0.1)
                self.assertEqual(a.takt.freigabe.gruende, ("test_fehlt",))
                titel = "Kostal-Steuerung" if typ == "kostal" else "SMA-Steuerung"
                text = a.steuern.weg.regelwerk.text
                soll = {"aktiv": [(titel, f"2.0 steuert den {titel.split('-')[0]} nicht mehr: {text('test_fehlt')}")],
                        "ein Befehl lief": [(titel, text("freigabe_weg", ende=True))]}.get(fall, [])
                self.assertEqual(a.hass.meldungen, soll)
        self.je(los, faelle(typ=TYPEN, fall=("aktiv", "beobachten", "andere Auswahl", "ein Befehl lief", "neu geladen",
                                             "Home Assistant wird beendet")))

    def test_abgelehnt_mit_grund(self):
        """Jede Ablehnung nennt ihren Grund, ändert nichts am Wechselrichter und meldet sich höchstens einmal."""
        async def los(typ):
            async with Anlage(typ, stufe="aktiv", helfer=H_LADEN, befunde={**BEFUNDE[typ]}) as a:
                gruende = {await self.abgelehnt(a, "pv_charge_limit")}
                await a.steuern.async_beenden("zuruecksetzen")
                gruende.add(await self.abgelehnt(a, LADEN))
                n = len(a.hass.meldungen)
                for _ in range(3):
                    a.hass.states.async_set(HELFER, H_LADEN)
                    gruende.add(await self.abgelehnt(a, LADEN))
                await asyncio.sleep(0.1)
                self.assertEqual(len(gruende), 2, gruende)
                self.assertLessEqual(len(a.hass.meldungen) - n, 1)
                self.assertLessEqual(set(a.helfer_gestellt()), {H_AUTO})
                self.assertEqual((a.nb.folge, a.takt.modus), ([], AUTO))
        self.je(los, faelle(typ=TYPEN))

    def test_ohne_haekchen_und_ohne_freigabe(self):
        """Kein einziges Schreiben, auch nicht beim Herunterfahren."""
        async def los(typ, mehr):
            async with Anlage(typ, frei=False, **mehr) as a:
                for modus in (LADEN, KEIN_ENTLADEN, AUTO):
                    if modus != AUTO and "befunde" in mehr:
                        await self.abgelehnt(a, modus)
                    with contextlib.suppress(ServiceValidationError):
                        await a.steuern.async_modus(modus)
                    with contextlib.suppress(ServiceValidationError):
                        await a.steuern.async_leistung("netz_laden", 500)
                self.assertFalse(a.steuern.laeuft)
                await a.steuern.async_beenden("neu_laden")
                await a.hass.stufe_1()
                await a.hass.stufe_2()
                self.assertEqual((a.nb.schreiben, a.hass.meldungen, a.helfer_gestellt()), ([], [], []))
        self.je(los, faelle(typ=TYPEN, mehr=(
            {"options": {"wr_steuern_erlaubt": False, "wr_steuern_allein": False}}, {"befunde": {}})))


class MitGeraetetest(Fall):
    """Gerätetest und Steuern schließen sich aus; nach einem Gerätetest gelten die neuen Zeiten."""

    def setUp(self):
        KG, SG, TE = M.WL.geraetetest.KG, M.WL.geraetetest_sma.SG, M.TE
        kurz = {"NACHSCHREIBEN_S": 0.1, "VORLAUF_S": 0.1}
        rueckfall = {KG: TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 300),
                     SG: TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, 200)}
        for kern, r in rueckfall.items():  # was der Lauf ergeben hat; den Ablauf selbst prüfen andere Tests
            for p in (mock.patch.multiple(kern, **kurz),
                      mock.patch.object(kern, "ergebnisse", lambda *_a, r=r: TE.Lauf(teil=1, rueckfaelle=(r,)))):
                p.start()
                self.addCleanup(p.stop)

    @staticmethod
    def neu(a):
        """Rechnet der Takt schon mit den neuen Zeiten? Kostal: 300 s Rückfall, SMA: 200 s."""
        w = a.takt.werte
        return (w.pause_s, w.verloren_s) == (360, 300) if a.typ == "kostal" else w.neu_ab_s == 200

    async def _testen(self, a):
        """Ein Gerätetest läuft und hat schon geschrieben."""
        a.wr.geraetetest.schritt_s = 0.4
        self.assertFalse(self.neu(a))
        n = len(a.nb.folge)
        self.assertEqual(await a.wr.geraetetest.async_starten(), [])
        await bis(lambda: len(a.nb.folge) > n, "der Gerätetest schreibt", a)

    def test_ohne_haekchen_zeigt_es_den_neuen_stand(self):
        """Z-168: Gleich nach dem Gerätetest gelten die neuen Belege auch in Attributen und Diagnose, nicht erst nach der
        nächsten Lese-Probe. Gesteuert wird trotzdem nichts, und nach dem Entladen hört niemand mehr zu."""
        async def los(typ):
            async with Anlage(typ, frei=False, options={"wr_steuern_erlaubt": False}) as a:
                gt, gemeldet = a.wr.geraetetest, []
                a.steuern.add_listener(lambda: gemeldet.append(a.steuern.attribute()["gruende_codes"]))
                await self._testen(a)
                proben = a.steuern._probe_t  # noqa: SLF001
                await gt.async_abbrechen()
                await bis(lambda: not gt.laeuft, "der Gerätetest ist zu Ende", a)
                await bis(lambda: self.neu(a), "die neuen Zeiten gelten", a)
                self.assertEqual(a.steuern._probe_t, proben, "eine Lese-Probe kam dazwischen")  # noqa: SLF001
                self.assertTrue(gemeldet)
                self.assertEqual(gemeldet[-1], a.steuern.diagnose()["gruende"])
                self.assertIn("haekchen_fehlt", gemeldet[-1])
                self.assertFalse(a.steuern.frei or a.steuern.laeuft or a.steuern._task)  # noqa: SLF001
                n = len(a.nb.folge)
                await self.abgelehnt(a, KEIN_ENTLADEN)
                await asyncio.sleep(0.5)
                self.assertEqual((len(a.nb.folge), a.hass.meldungen), (n, []))
                self.assertIn(a.steuern._test_gemeldet, gt._hoerer)  # noqa: SLF001
                for ab in a.entladen:
                    if asyncio.iscoroutine(r := ab()):
                        r.close()
                self.assertNotIn(a.steuern._test_gemeldet, gt._hoerer)  # noqa: SLF001
        self.je(los, faelle(typ=TYPEN))

    def test_schliessen_sich_aus(self):
        async def los(typ):
            async with Anlage(typ) as a:
                gt = a.wr.geraetetest
                await a.laeuft_schon(LADEN, 1500)
                self.assertTrue(a.steuern.laeuft)
                self.assertEqual(await gt.async_starten(), ["wird_gesteuert"])
                self.assertFalse(gt.laeuft)
                a.folge(self)
                await a.steuern.async_modus(AUTO)
                await bis(lambda: not a.takt.beschaeftigt, "beendet", a)
                self.assertFalse(a.steuern.laeuft)
                await self._testen(a)
                await self.abgelehnt(a, LADEN)
                await self.abgelehnt(a, KEIN_ENTLADEN)
                self.assertEqual(a.takt.modus, AUTO)
                await gt.async_abbrechen()
                await bis(lambda: not gt.laeuft, "der Gerätetest ist zu Ende", a)
                a.ab = len(a.nb.folge)
                await a.befehl(KEIN_ENTLADEN)
                await a.bis_folge(befehl(typ, KEIN_ENTLADEN))
        self.je(los, faelle(typ=TYPEN))

    def test_nach_grenzen_zurueckstellen_von_vorn(self):
        """Danach steht am Kostal ein Satz, der nicht von der Steuerung ist: Der Takt beginnt neu wie nach einem Gerätetest."""
        async def los():
            async with Anlage("kostal") as a:
                gt, alt = a.wr.geraetetest, a.takt
                gt._melden()  # noqa: SLF001
                self.assertIs(a.takt, alt)
                for _ in range(2):
                    gt.zurueckgestellt, davor = datetime.now(timezone.utc), a.takt
                    gt._melden()  # noqa: SLF001
                    self.assertIsNot(a.takt, davor)
                    davor = a.takt
                    gt._melden()  # noqa: SLF001
                    self.assertIs(a.takt, davor)
                await a.befehl(KEIN_ENTLADEN)
                self.assertEqual(await gt.async_grenzen_zurueck(), ["wird_gesteuert"])
        asyncio.run(los())

    def test_gleichzeitig(self):
        """Beide im selben Augenblick: Genau einer bekommt den Wechselrichter."""
        async def los(typ, steuern_zuerst):
            async with Anlage(typ) as a:
                beide = [a.wr.geraetetest.async_starten(), a.steuern.async_modus(KEIN_ENTLADEN)]
                r = await asyncio.gather(*(beide[::-1] if steuern_zuerst else beide), return_exceptions=True)
                test, befehl_ = r[::-1] if steuern_zuerst else r
                self.assertTrue(befehl_ is None or isinstance(befehl_, ServiceValidationError), befehl_)
                self.assertNotEqual(test == [], befehl_ is None, (test, befehl_))
                await a.wr.geraetetest.async_abbrechen()
        self.je(los, faelle(typ=TYPEN, steuern_zuerst=(True, False)))

    def test_neue_zeiten_und_die_sperre_bleibt(self):
        async def los(typ, sperre):
            code, art = sperre
            async with Anlage(typ) as a:
                if code:
                    await a.steuern.async_beenden(code)
                    self.assertEqual((a.takt.sperre, a.takt.sperr_code), (art, code))
                await self._testen(a)
                await a.wr.geraetetest.async_abbrechen()
                await bis(lambda: self.neu(a), "neue Zeiten", a)
                self.assertEqual(a.takt.mitgegeben, (art, code) if code else None)
                if code:
                    await self.abgelehnt(a, KEIN_ENTLADEN)
                else:
                    await a.steuern.async_modus(KEIN_ENTLADEN)
                self.assertEqual(bool(a.sperre_auf_platte()), art == "bis_freigabe")
        self.je(los, faelle(typ=TYPEN, sperre=((None, None), ("knopf", "bis_freigabe"), ("zuruecksetzen", "bis_automatik"))))

    def test_nie_solange_etwas_aussteht(self):
        """Endet der Gerätetest, während am ``Takt`` ein Befehl oder ein Beenden aussteht, kommen die neuen Zeiten danach.
        (Dass er nicht zu früh neu gebildet wird, prüft ``Anlage`` in jedem Test.)"""
        async def los(typ, art):
            async with Anlage(typ) as a:
                await self._testen(a)
                alt = a.takt
                if art == "befehl":
                    alt.modus_waehlen(KEIN_ENTLADEN, a.hass.loop.time())
                else:  # nach dem Start könnte noch etwas stehen
                    alt.beenden("knopf", a.hass.loop.time())
                self.assertTrue(alt.beschaeftigt)
                await a.wr.geraetetest.async_abbrechen()
                await asyncio.sleep(0.3)
                if alt.beschaeftigt:
                    self.assertIs(a.takt, alt)
                await a.steuern.async_modus(AUTO)
                await bis(lambda: self.neu(a) and not a.takt.beschaeftigt, "nachgeholt", a)
                self.assertEqual(a.takt.mitgegeben, None if art == "befehl" else ("bis_freigabe", "knopf"))
        self.je(los, faelle(typ=TYPEN, art=("befehl", "beenden")))

    def test_befehl_gleich_nach_dem_geraetetest(self):
        """Der Befehl geht nicht verloren, auch wenn die neuen Zeiten noch nicht gerechnet sind."""
        async def los(typ):
            async with Anlage(typ) as a:
                await self._testen(a)
                ende = asyncio.ensure_future(a.wr.geraetetest.async_abbrechen())
                while a.wr.geraetetest.laeuft:
                    await asyncio.sleep(0)
                a.ab = len(a.nb.folge)
                await a.befehl(LADEN, 1500)
                await ende
                soll = [*([BEENDEN_SMA] if typ == "sma" else []), befehl(typ, LADEN, 1500)]
                await a.bis_folge(*soll)
                await a.steuern.async_modus(AUTO)
                await a.bis_folge(*soll, BEENDEN[typ])
                await bis(lambda: self.neu(a), "neue Zeiten", a)
                a.folge(self, *soll, BEENDEN[typ])
        self.je(los, faelle(typ=TYPEN))


if __name__ == "__main__":
    unittest.main()
