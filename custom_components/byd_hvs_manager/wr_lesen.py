"""Andere Wechselrichter nur lesen: SMA (Z-069), Kostal Plenticore (Z-071) und Sungrow (Z-072), Stufe 2 des Testplans.

Ist im Dialog „Wechselrichter“ SMA, Kostal oder Sungrow mit Adresse eingetragen, liest 2.0 nach dem Start von Home Assistant
einmal die Lese-Probe (alle Register des Herstellers) und danach alle ``WR_TAKT_S`` Sekunden Ladestand und Leistungen.
**Das Lesen schreibt nie** – ``sma_lesen``, ``kostal_lesen`` und ``sungrow_lesen`` kennen nur Lesen. Geschrieben wird nur
im Gerätetest (Stufe 4; Kostal: ``geraetetest`` über ``kostal_schreiben``, SMA: ``geraetetest_sma`` über
``sma_schreiben``; nur mit dem Häkchen im Dialog und nur per Knopf) und beim Steuern (Stufe 5: ``wr_steuern``, eigenes
Häkchen). Solange eines davon läuft, pausieren der Lese-Takt und die Lese-Probe (es liest selbst und füllt die Sensoren).
Was je Hersteller anders ist, steht in einer eigenen Klasse (``ARTEN``), damit eine neue Art nie still im Zweig einer
anderen landet. Die übrigen Funktionen von 2.0 bleiben, wie sie sind.

Nur eine Verbindung zugleich (Sperre), je Durchgang auf und wieder zu. Die Adresse steht nirgends in Ergebnis, Logbuch
oder Diagnose. Wechselt die Art, entfernt 2.0 die Lese-Entitäten der anderen Art (sie hat 2.0 selbst angelegt).

**Übersetzer, Stufe 3 („Nur beobachten“, Kostal und SMA):** Hat eine Art ``steuer_rollen``, legt 2.0 dafür trockene
Steuer-Entitäten an (Auswahl „Speicher-Steuermodus“, Zahlen Netz-Lade-/Entladeleistung, siehe select.py/number.py). Sie
halten nur ihren Zustand. ``uebersetzen`` macht daraus über ``befehle`` den Logbuch-Text, was der Übersetzer schreiben
würde. Solange eine Steuer-Entität trocken ist, bleibt jeder Treiber, der sie beobachtet, bei „Nur beobachten“ (treiber.py).
**Einen Schreib-Pfad bekommen sie erst mit dem Häkchen „steuern“ und der Freigabe** (``steuern``, siehe wr_steuern.py).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import (geraetetest, geraetetest_sma, kostal_befehle, kostal_lesen, sma_befehle, sma_lesen, sungrow_lesen,
               testergebnisse as TE, wr_befehle)
from .const import (CONF_KT_UI, CONF_WR_ANLAGE, CONF_WR_GERAET, CONF_WR_HOST, CONF_WR_PORT, CONF_WR_TYP, DOMAIN,
                    WR_LESEN_TYPEN, WR_TAKT_S, WR_TYP_KOSTAL, WR_TYP_SMA, WR_VORGABEN)
from .sprachen import satz
from .testspeicher import Testspeicher

_LOGGER = logging.getLogger(__name__)
SOC_VORGABE = "sensor.byd_state_of_charge"
STEUERN_UIDS = (("sensor", "steuerung"), ("button", "steuerung_beenden"), ("button", "steuerung_freigeben"))  # Stufe 5


class _Art:
    """Was je Hersteller anders ist. ``wiederholen_s``: blieb im letzten Durchgang (Probe oder laufendes Lesen) ein
    Register ohne Antwort oder kam keine Verbindung zustande, frühestens nach so vielen Sekunden wieder fragen
    (0 = bei jedem Takt). Der Knopf fragt immer."""

    name = ""
    modul: Any = None
    wiederholen_s = 0
    steuer_rollen: tuple[str, ...] = ()  # Übersetzer (Stufe 3): Rollen der trockenen Steuer-Entitäten, leer = keiner
    einheiten: dict[int, str] = {}

    async def lesen(self, ziel: tuple[str, str, int, int], namen: tuple[str, ...],
                    probe: bool) -> tuple[dict[str, Any], list[str], str | None]:
        raise NotImplementedError

    def bewerten(self, werte: dict[str, Any], fehlt: list[str], fehler: str | None,
                 byd_soc: float | None) -> dict[str, Any]:
        raise NotImplementedError

    def sensoren(self, werte: dict[str, Any]) -> dict[str, Any]:
        """Welche Werte in die Sensoren dürfen (Rest bleibt leer)."""
        return werte

    def attribute(self, probe: dict[str, Any]) -> dict[str, Any]:
        """Zusätzliche Attribute des Probe-Sensors."""
        return {}

    def befehle(self, modus: str, watt: dict[str, Any], probe: dict[str, Any] | None,
                jetzt: dict[str, Any] | None) -> wr_befehle.Vorgabe | None:
        """Was ein Übersetzer schreiben würde (nur Text, Stufe 3). None = diese Art hat keinen Übersetzer."""
        return None


class _Sma(_Art):
    name, modul = "SMA", sma_lesen

    def __init__(self) -> None:
        self.funktionen: dict[str, int] = {}  # Register, die das Gerät nur mit 04 liefert (aus der Probe)

    async def lesen(self, ziel, namen, probe):
        _t, host, port, geraet = ziel
        if probe:
            werte, fehlt, fehler, self.funktionen = await sma_lesen.durchgang(host, port, geraet, namen,
                                                                             funktion_04=True)
        else:
            werte, fehlt, fehler, _ = await sma_lesen.durchgang(host, port, geraet, namen, funktionen=self.funktionen)
        return werte, fehlt, fehler

    def bewerten(self, werte, fehlt, fehler, byd_soc):
        return sma_lesen.bewerten(werte, fehlt, fehler, byd_soc, self.funktionen)

    def attribute(self, probe):
        a = {"funktion_04": probe.get("funktion_04", [])}
        if probe.get("firmware"):
            a["firmware"] = probe["firmware"]  # entschlüsselt, z. B. 4.08.39.R (roh steht in wert_firmware)
        return a

    steuer_rollen = ("steuermodus", "netz_laden", "netz_entladen")
    einheiten = sma_befehle.EINHEITEN

    def befehle(self, modus, watt, probe, jetzt):
        return sma_befehle.befehle(modus, watt, probe, jetzt)


class _Kostal(_Art):
    name, modul = "Kostal", kostal_lesen

    def __init__(self) -> None:
        self.dekoder = kostal_lesen.Dekoder()  # merkt sich die Byte-Reihenfolge aus der Probe

    async def lesen(self, ziel, namen, probe):
        _t, host, port, geraet = ziel
        if probe:
            self.dekoder = kostal_lesen.Dekoder()
        elif not self.dekoder.geprueft:  # Wortfolge nicht bestätigt: keine Float32-Register lesen
            namen = tuple(n for n in namen if n not in kostal_lesen.F32)
        werte, fehlt, fehler = await kostal_lesen.lesen(host, port, geraet, namen, self.dekoder)
        if probe:
            self.dekoder.geprueft = kostal_lesen.wortfolge_geprueft(werte)
        return werte, fehlt, fehler

    def bewerten(self, werte, fehlt, fehler, byd_soc):
        return kostal_lesen.bewerten(werte, fehlt, fehler, byd_soc)

    def sensoren(self, werte):  # Float32 nur mit bestätigter Wortfolge, sonst leer
        return kostal_lesen.veroeffentlichen(werte, self.dekoder.geprueft)

    def attribute(self, probe):
        return {"firmware": probe.get("firmware"), "reihenfolge": probe.get("reihenfolge")}

    steuer_rollen = ("steuermodus", "netz_laden", "netz_entladen")
    einheiten = kostal_befehle.EINHEITEN

    def befehle(self, modus, watt, probe, jetzt):
        return kostal_befehle.befehle(modus, watt, probe, jetzt)


class _Sungrow(_Art):
    name, modul = "Sungrow", sungrow_lesen
    wiederholen_s = 120  # nach Überlast braucht der Sungrow etwa 90 s Ruhe

    async def lesen(self, ziel, namen, probe):
        _t, host, port, geraet = ziel
        return await sungrow_lesen.lesen(host, port, geraet, namen)

    def bewerten(self, werte, fehlt, fehler, byd_soc):
        return sungrow_lesen.bewerten(werte, fehlt, fehler, byd_soc)

    def sensoren(self, werte):  # unplausible 32-Bit-Leistungen leer statt einer falschen Zahl
        return sungrow_lesen.veroeffentlichen(werte)

    def attribute(self, probe):
        return {"firmware": probe.get("firmware")}


ARTEN: dict[str, type[_Art]] = {"sma": _Sma, "kostal": _Kostal, "sungrow": _Sungrow}
NAME = {t: a.name for t, a in ARTEN.items()}
MODUL = {t: a.modul for t, a in ARTEN.items()}


@dataclass(frozen=True)
class _Geraetetest:
    """Gerätetest einer Art (Stufe 4): Ablauf, Kennungen von Sensor und Knöpfen, Optionen (Dialog)."""

    klasse: Callable[..., Any]
    uids: tuple[str, ...]
    optionen: Callable[[dict[str, Any]], tuple[Any, ...]]


GERAETETESTS: dict[str, _Geraetetest] = {
    WR_TYP_KOSTAL: _Geraetetest(geraetetest.Geraetetest, geraetetest.UIDS, geraetetest.optionen),
    WR_TYP_SMA: _Geraetetest(geraetetest_sma.GeraetetestSma, geraetetest_sma.UIDS, geraetetest_sma.optionen),
}
ROLLE_DOMAIN = {"steuermodus": "select", "netz_laden": "number", "netz_entladen": "number"}
ROLLE_OPTION = {"steuermodus": "st_steuermodus", "netz_laden": "st_netz_laden", "netz_entladen": "st_netz_entladen"}


def ist_uebersetzer(unique_id: str | None) -> bool:
    """Ist das die Kennung einer trockenen Steuer-Entität (irgendeiner Art, irgendeines Eintrags)?"""
    return bool(unique_id) and any(str(unique_id).endswith(f"_{t}_{r}") for t, a in ARTEN.items() for r in a.steuer_rollen)


def einstellungen(options: dict[str, Any]) -> tuple[str, str, int, int] | None:
    """(Art, Adresse, Port, Gerät), wenn SMA oder Kostal gewählt und eine Adresse eingetragen ist; sonst None."""
    typ, host = options.get(CONF_WR_TYP), str(options.get(CONF_WR_HOST) or "").strip()
    if typ not in WR_LESEN_TYPEN or not host:
        return None
    port, geraet = WR_VORGABEN[typ]
    return typ, host, int(options.get(CONF_WR_PORT) or port), int(options.get(CONF_WR_GERAET) or geraet)


def anlage(alt: dict[str, Any], neu: dict[str, Any]) -> int | None:
    """``CONF_WR_ANLAGE`` für die neuen Optionen: Sie bleibt, solange Art, Adresse, Port und Gerät dieselben sind, sonst wird
    sie neu gewürfelt. None = keine (Fronius)."""
    if (ziel := einstellungen(neu)) is None:
        return None
    if ziel == einstellungen(alt) and alt.get(CONF_WR_ANLAGE) is not None:
        return alt[CONF_WR_ANLAGE]
    return geraetetest.neue_anlage()


def unique_ids(entry_id: str, typ: str) -> set[str]:
    """Alle Lese-Entitäten einer Art (Sensoren Probe und Werte, Knopf; Kostal und SMA: auch die des Gerätetests und die
    des Steuerns)."""
    return ({f"{entry_id}_{typ}_probe", f"{entry_id}_{typ}_probe_knopf"}
            | {f"{entry_id}_{typ}_{k}" for k in MODUL[typ].MESSEN}
            | {f"{entry_id}_{typ}_{r}" for r in ARTEN[typ].steuer_rollen}
            | ({f"{entry_id}_{u}" for u in GERAETETESTS[typ].uids} | {f"{entry_id}_{typ}_{u}" for _d, u in STEUERN_UIDS}
               if typ in GERAETETESTS else set()))


@callback
def async_andere_entfernen(hass: HomeAssistant, entry: ConfigEntry, typ: str | None) -> list[str]:
    """Lese-Entitäten der Arten entfernen, die gerade nicht gewählt sind. Nur die eigenen (2.0 hat sie angelegt)."""
    reg = er.async_get(hass)
    weg = set().union(*(unique_ids(entry.entry_id, t) for t in WR_LESEN_TYPEN if t != typ))
    entfernt = []
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        if e.platform == DOMAIN and e.unique_id in weg:
            reg.async_remove(e.entity_id)
            entfernt.append(e.entity_id)
    return entfernt


class WrLesen:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, speicher: Testspeicher | None = None) -> None:
        self.hass, self.entry, self.speicher = hass, entry, speicher
        self.ziel = einstellungen(dict(entry.options))
        self.typ: str | None = self.ziel[0] if self.ziel else None
        self.art: _Art | None = ARTEN[self.typ]() if self.typ else None
        self.modul = self.art.modul if self.art else None
        self.probe: dict[str, Any] | None = None
        self.probe_zeit: datetime | None = None
        self.werte: dict[str, Any] = {}
        self.fehler: str | None = None
        self.zuletzt: datetime | None = None
        self._sperre = asyncio.Lock()
        self._unsubs: list[Callable[[], None]] = []
        self._hoerer: list[Callable[[], None]] = []
        self._fehler_gemeldet: str | None = None
        self._stumm_seit: datetime | None = None  # letzter Durchgang mit Zeitüberschreitung oder ohne Verbindung
        self._gestoppt = False
        # Gerätetest (Stufe 4): nur mit Kostal oder SMA; Knöpfe und Sensor nur mit dem Häkchen im Dialog
        self._test_art = GERAETETESTS.get(self.typ or "")
        self._test_optionen = self._test_art.optionen(dict(entry.options)) if self._test_art else None
        self.geraetetest = self._test_art.klasse(hass, entry, self) if self._test_art else None
        self.steuern: Any = None  # Kostal/SMA steuern (Stufe 5): wr_steuern.WrSteuern, legt async_setup_entry an

    def geraetetest_geaendert(self, options: dict[str, Any]) -> bool:
        """Wurde der Dialog des Gerätetests geändert, seit dieser Eintrag geladen ist?"""
        return self._test_art is not None and self._test_art.optionen(options) != self._test_optionen

    def geraetetest_text(self, code: str, sprache: str | bool, teil: int = 1) -> str:
        return self.geraetetest.text(code, sprache, teil) if self.geraetetest is not None else code

    def rahmen(self) -> TE.Rahmen | None:
        """An welchem Gerät gerade gemessen würde, aus der letzten Lese-Probe; None ohne Gerätetest. ``modell`` ist beim SMA
        nur die Nummer des Gerätetyps – wo ein Mensch es liest, den Namen aus der Probe zeigen."""
        o = self.entry.options
        if self.typ == WR_TYP_KOSTAL:
            return TE.rahmen_kostal(self.probe, o.get(CONF_KT_UI), o.get(CONF_WR_ANLAGE))
        if self.typ == WR_TYP_SMA:
            return TE.rahmen_sma(self.probe, o.get(CONF_WR_ANLAGE))
        return None

    def _ausmustern(self) -> None:
        """Nach einer bestandenen Probe: Ergebnisse eines anderen Geräts oder einer anderen Firmware löschen. Fehlt im Rahmen
        etwas (gerade nicht lesbar, im Dialog leer), bleibt alles stehen."""
        rahmen = self.rahmen()
        if self.speicher is None or rahmen is None or not rahmen.vollstaendig or not self.speicher.ausmustern(rahmen):
            return
        sprache = self.hass.config.language
        name = satz(("{wr}-Lese-Probe", "{wr} read probe"), __name__, sprache).format(wr=NAME[self.typ])
        text = satz(("Wechselrichter, Firmware oder Adresse geändert: gespeicherte Testergebnisse gelöscht",
                     "inverter, firmware or address changed: stored test results deleted"), __name__, sprache)
        eid = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_{self.typ}_probe")
        async_log_entry(self.hass, name, text, DOMAIN, eid)
        if self.geraetetest is not None:
            self.geraetetest._melden()

    def _test_laeuft(self) -> bool:
        return self.geraetetest is not None and self.geraetetest.laeuft

    def _andere_lesen(self) -> bool:
        """Gerätetest oder Steuern haben den Wechselrichter und lesen selbst: Lese-Takt und Lese-Probe ruhen. Die Probe
        setzte auch die Wortfolge zurück, während sie schreiben."""
        return self._test_laeuft() or getattr(self.steuern, "liest_selbst", False) is True

    @property
    def aktiv(self) -> bool:
        return self.ziel is not None

    def ist(self, typ: str) -> bool:
        return self.aktiv and self.typ == typ

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(cb)
        return lambda: self._hoerer.remove(cb) if cb in self._hoerer else None

    def _melden(self) -> None:
        for cb in list(self._hoerer):
            cb()

    @callback
    def async_start(self) -> None:
        async_andere_entfernen(self.hass, self.entry, self.typ)
        if self._test_art is not None and not self.geraetetest.erlaubt:  # Häkchen heraus: Knöpfe und Sensor weg
            reg = er.async_get(self.hass)
            for u in self._test_art.uids:
                for dom in ("sensor", "button"):
                    if (eid := reg.async_get_entity_id(dom, DOMAIN, f"{self.entry.entry_id}_{u}")) is not None:
                        reg.async_remove(eid)
        if self._test_art is not None and getattr(self.steuern, "erlaubt", False) is not True:  # ebenso beim Steuern
            reg = er.async_get(self.hass)
            for dom, u in STEUERN_UIDS:
                if (eid := reg.async_get_entity_id(dom, DOMAIN, f"{self.entry.entry_id}_{self.typ}_{u}")) is not None:
                    reg.async_remove(eid)
        if getattr(getattr(self.steuern, "voll", None), "erlaubt", False) is not True:  # und beim Vollladen (Z-218)
            reg = er.async_get(self.hass)
            if (eid := reg.async_get_entity_id("button", DOMAIN, f"{self.entry.entry_id}_vollladen_start")) is not None:
                reg.async_remove(eid)
        if not self.aktiv:
            return
        if self.geraetetest is not None:
            self._unsubs.append(self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._bei_stop))

        async def _gestartet(_hass: HomeAssistant) -> None:
            await self.async_probe()
            if self._gestoppt:  # während der ersten Probe entladen: keinen Takt mehr anlegen
                return
            if self.geraetetest is not None:
                self.geraetetest.async_start()
            self._unsubs.append(async_track_time_interval(self.hass, self._takt, timedelta(seconds=WR_TAKT_S)))
        self._unsubs.append(async_at_started(self.hass, _gestartet))

    @callback
    def _bei_stop(self, _event: Any) -> None:
        """Home Assistant wird beendet: Der Gerätetest hört auf, auch wenn er nach dem Knopfdruck erst noch liest."""
        self.geraetetest.async_stop()

    @callback
    def async_stop(self) -> None:
        if self.geraetetest is not None:
            self.geraetetest.async_stop()  # hört auf zu schreiben; der Rückweg läuft noch über eine eigene Verbindung
        self._gestoppt = True
        for u in self._unsubs:
            u()
        self._unsubs.clear()

    def _byd_soc(self) -> float | None:
        st = self.hass.states.get(str(self.entry.options.get("st_soc") or SOC_VORGABE))
        try:
            return float(st.state) if st is not None else None
        except ValueError:
            return None

    async def _lesen(self, namen: tuple[str, ...], probe: bool) -> tuple[dict[str, Any], list[str], str | None]:
        assert self.ziel is not None and self.art is not None
        return await self.art.lesen(self.ziel, namen, probe)

    async def async_probe(self) -> dict[str, Any] | None:
        """Lese-Probe: alle Register einmal (SMA mit Versuch über Funktion 04). Ergebnis ohne Adresse."""
        if self.ziel is None or self.modul is None:
            return None
        if self._andere_lesen():
            return self.probe
        async with self._sperre:
            if self._andere_lesen():  # hat angefangen, während die Probe auf die Sperre wartete
                return self.probe
            werte, fehlt, fehler = await self._lesen(self.modul.PROBE, True)
        if self._gestoppt:
            return None
        assert self.art is not None
        self.probe = self.art.bewerten(werte, fehlt, fehler, self._byd_soc())
        self.probe_zeit = dt_util.now()
        _LOGGER.info("%s-Lese-Probe: %s, Hinweise %s, nicht lesbar %s", NAME[self.typ], self.probe["zustand"],
                     self.probe["hinweise"], self.probe["nicht_lesbar"])
        self._ausmustern()
        self._uebernehmen(werte, fehler, fehlt)
        if self.steuern is not None:
            self.steuern.async_probe_da()
        return self.probe

    async def _takt(self, _now: datetime) -> None:
        if self.ziel is None or self.art is None or self.modul is None or self._sperre.locked() or self._gestoppt:
            return
        if self._andere_lesen():
            return
        if (self.art.wiederholen_s and self._stumm_seit is not None
                and (dt_util.now() - self._stumm_seit).total_seconds() < self.art.wiederholen_s):
            return  # zuletzt gar keine Antwort: Pause je Art (Sungrow braucht nach Überlast Ruhe)
        if self.probe is None or self.probe["zustand"] == sma_lesen.KEINE_VERBINDUNG:
            await self.async_probe()  # Gerät war nicht erreichbar (etwa beim Start): Probe wiederholen, nicht nur Werte
            return
        if getattr(self.steuern, "probe_faellig", False) is True:
            await self.async_probe()
            return
        kennung = tuple(getattr(self.steuern, "kennung", ()))  # nach einer Lücke: noch dasselbe Gerät, dieselbe Firmware?
        async with self._sperre:
            werte, fehlt, fehler = await self._lesen((*self.modul.MESSEN, *kennung), False)
        if self._gestoppt:
            return
        self._uebernehmen(werte, fehler, fehlt)
        if kennung and self.steuern.anderes_geraet(werte):
            await self.async_probe()

    def _uebernehmen(self, werte: dict[str, Any], fehler: str | None, fehlt: list[sma_lesen.Unlesbar]) -> None:
        assert self.modul is not None and self.art is not None
        # auch wenn das Gerät erst antwortet und dann schweigt (der Durchgang endet dann ohne Fehler-Code)
        stumm = fehler is not None or any(f.stumm for f in fehlt)
        self._stumm_seit = dt_util.now() if stumm else None
        if stumm and self.steuern is not None:
            self.steuern.luecke()
        werte = self.art.sensoren(werte)
        for k in self.modul.MESSEN:  # nicht gelesen = unbekannt, nie der alte Wert
            self.werte[k] = werte.get(k)
        self.fehler = fehler
        self.zuletzt = dt_util.now()
        if fehler and fehler != self._fehler_gemeldet:
            _LOGGER.warning("%s-Wechselrichter: %s", NAME[self.typ], fehler)  # einmal je neuem Fehler, ohne Adresse
        self._fehler_gemeldet = fehler
        self._melden()

    @callback
    def async_gelesen(self, werte: dict[str, Any]) -> None:
        """Beim Steuern gelesene Werte, ``None`` = gab keine Antwort. Anders als bei einem Durchgang des Lese-Takts bleiben
        die übrigen Sensoren, wie sie sind: Jede Runde liest nur einen Teil."""
        assert self.modul is not None and self.art is not None
        darf = self.art.sensoren({k: v for k, v in werte.items() if v is not None})
        self.werte.update({k: darf.get(k) for k in werte if k in self.modul.MESSEN})
        self.fehler = self._fehler_gemeldet = self._stumm_seit = None
        self.zuletzt = dt_util.now()
        self._melden()

    # ---- Übersetzer, Stufe 3: nur Text, kein Schreiben ----------------------------------------------------------------

    def steuer_entitaeten(self) -> dict[str, str]:
        """Rolle → Entitäts-ID der trockenen Steuer-Entitäten dieser Art (leer ohne Übersetzer)."""
        if self.art is None or not self.art.steuer_rollen:
            return {}
        reg = er.async_get(self.hass)
        aus = {}
        for r in self.art.steuer_rollen:
            eid = reg.async_get_entity_id(ROLLE_DOMAIN[r], DOMAIN, f"{self.entry.entry_id}_{self.typ}_{r}")
            if eid:
                aus[r] = eid
        return aus

    def trocken(self, entity_id: str | None) -> bool:
        """Ist ``entity_id`` eine trockene Steuer-Entität (Stufe 3: schreibt nie)? Darf 2.0 steuern, ist es keine mehr."""
        if getattr(self.steuern, "frei", False) is True:
            return False
        return bool(entity_id) and entity_id in self.steuer_entitaeten().values()

    def uebersetzen(self, entity_id: str | None, daten: dict[str, Any],
                    zustand: Callable[[str], Any]) -> str | None:
        """Logbuch-Text, was der Übersetzer schreiben würde, wenn ``entity_id`` (eine trockene Steuer-Entität) den Wert
        aus ``daten`` (option/value) bekäme; die anderen Rollen aus ``zustand`` (Sicht des Treibers, mit Schatten).
        Immer Deutsch oder Englisch (``wr_befehle.beschreiben``). None, wenn ``entity_id`` keine trockene Steuer-Entität
        ist."""
        ents = self.steuer_entitaeten()
        if not entity_id or entity_id not in ents.values() or self.art is None:
            return None
        werte: dict[str, Any] = {}
        for r, eid in ents.items():
            werte[r] = daten.get("option", daten.get("value")) if eid == entity_id else zustand(eid)
        watt = {k: werte.get(k) for k in ("netz_laden", "netz_entladen")}
        v = self.art.befehle(str(werte.get("steuermodus")), watt, self.probe, dict(self.werte))
        if v is None:
            return None
        return wr_befehle.beschreiben(v, NAME[self.typ], self.art.einheiten, self.hass.config.language)

    def diagnose(self) -> dict[str, Any]:
        """Für die Diagnose: Port, Gerät, Probe und letzte Werte – ohne Adresse."""
        return {"port": self.ziel[2] if self.ziel else None, "geraet": self.ziel[3] if self.ziel else None,
                "probe": self.probe, "probe_zeit": self.probe_zeit.isoformat() if self.probe_zeit else None,
                "zuletzt": self.zuletzt.isoformat() if self.zuletzt else None, "fehler": self.fehler,
                "werte": dict(self.werte),
                **({"geraetetest": self.geraetetest.diagnose()} if self.geraetetest is not None else {}),
                **({"steuern": self.steuern.diagnose()} if self.steuern is not None else {})}
