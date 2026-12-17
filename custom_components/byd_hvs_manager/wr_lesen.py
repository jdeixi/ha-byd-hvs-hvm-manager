"""Andere Wechselrichter nur lesen: SMA (Z-069) und Kostal Plenticore (Z-071), Stufe 2 des Testplans.

Ist im Dialog „Wechselrichter“ SMA oder Kostal mit Adresse eingetragen, liest 2.0 nach dem Start von Home Assistant
einmal die Lese-Probe (alle Register des Herstellers) und danach alle ``WR_TAKT_S`` Sekunden Ladestand und Leistungen.
**Es schreibt nie** – ``sma_lesen`` und ``kostal_lesen`` kennen nur Lesen. Die übrigen Funktionen von 2.0 bleiben, wie
sie sind.

Nur eine Verbindung zugleich (Sperre), je Durchgang auf und wieder zu. Die Adresse steht nirgends in Ergebnis, Logbuch
oder Diagnose. Wechselt die Art, entfernt 2.0 die Lese-Entitäten der anderen Art (sie hat 2.0 selbst angelegt).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import kostal_lesen, sma_lesen
from .const import (CONF_WR_GERAET, CONF_WR_HOST, CONF_WR_PORT, CONF_WR_TYP, DOMAIN, WR_LESEN_TYPEN, WR_TAKT_S,
                    WR_VORGABEN)

_LOGGER = logging.getLogger(__name__)
SOC_VORGABE = "sensor.byd_state_of_charge"
NAME = {"sma": "SMA", "kostal": "Kostal"}
MODUL = {"sma": sma_lesen, "kostal": kostal_lesen}


def einstellungen(options: dict[str, Any]) -> tuple[str, str, int, int] | None:
    """(Art, Adresse, Port, Gerät), wenn SMA oder Kostal gewählt und eine Adresse eingetragen ist; sonst None."""
    typ, host = options.get(CONF_WR_TYP), str(options.get(CONF_WR_HOST) or "").strip()
    if typ not in WR_LESEN_TYPEN or not host:
        return None
    port, geraet = WR_VORGABEN[typ]
    return typ, host, int(options.get(CONF_WR_PORT) or port), int(options.get(CONF_WR_GERAET) or geraet)


def unique_ids(entry_id: str, typ: str) -> set[str]:
    """Alle Lese-Entitäten einer Art (Sensoren Probe und Werte, Knopf)."""
    return ({f"{entry_id}_{typ}_probe", f"{entry_id}_{typ}_probe_knopf"}
            | {f"{entry_id}_{typ}_{k}" for k in MODUL[typ].MESSEN})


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
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.ziel = einstellungen(dict(entry.options))
        self.typ: str | None = self.ziel[0] if self.ziel else None
        self.modul = MODUL[self.typ] if self.typ else None
        self.probe: dict[str, Any] | None = None
        self.probe_zeit: datetime | None = None
        self.werte: dict[str, Any] = {}
        self.fehler: str | None = None
        self.zuletzt: datetime | None = None
        self._sperre = asyncio.Lock()
        self._unsubs: list[Callable[[], None]] = []
        self._hoerer: list[Callable[[], None]] = []
        self._fehler_gemeldet: str | None = None
        self._gestoppt = False
        self.funktionen: dict[str, int] = {}  # SMA: Register, die das Gerät nur mit 04 liefert (aus der Probe)
        self.dekoder = kostal_lesen.Dekoder()  # Kostal: merkt sich die Byte-Reihenfolge aus der Probe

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
        if not self.aktiv:
            return

        async def _gestartet(_hass: HomeAssistant) -> None:
            await self.async_probe()
            if self._gestoppt:  # während der ersten Probe entladen: keinen Takt mehr anlegen
                return
            self._unsubs.append(async_track_time_interval(self.hass, self._takt, timedelta(seconds=WR_TAKT_S)))
        self._unsubs.append(async_at_started(self.hass, _gestartet))

    @callback
    def async_stop(self) -> None:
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
        assert self.ziel is not None
        _typ, host, port, geraet = self.ziel
        if self.typ == "kostal":
            if probe:
                self.dekoder = kostal_lesen.Dekoder()
            elif not self.dekoder.geprueft:  # Wortfolge nicht bestätigt: keine Float32-Register lesen
                namen = tuple(n for n in namen if n not in kostal_lesen.F32)
            werte, fehlt, fehler = await kostal_lesen.lesen(host, port, geraet, namen, self.dekoder)
            if probe:
                self.dekoder.geprueft = kostal_lesen.wortfolge_geprueft(werte)
            return werte, fehlt, fehler
        if probe:
            werte, fehlt, fehler, mit_04 = await sma_lesen.durchgang(host, port, geraet, namen, funktion_04=True)
            self.funktionen = mit_04
        else:
            werte, fehlt, fehler, _ = await sma_lesen.durchgang(host, port, geraet, namen, funktionen=self.funktionen)
        return werte, fehlt, fehler

    async def async_probe(self) -> dict[str, Any] | None:
        """Lese-Probe: alle Register einmal (SMA mit Versuch über Funktion 04). Ergebnis ohne Adresse."""
        if self.ziel is None or self.modul is None:
            return None
        async with self._sperre:
            werte, fehlt, fehler = await self._lesen(self.modul.PROBE, True)
        if self._gestoppt:
            return None
        if self.typ == "kostal":
            self.probe = kostal_lesen.bewerten(werte, fehlt, fehler, self._byd_soc())
        else:
            self.probe = sma_lesen.bewerten(werte, fehlt, fehler, self._byd_soc(), self.funktionen)
        self.probe_zeit = dt_util.now()
        _LOGGER.info("%s-Lese-Probe: %s, Hinweise %s, nicht lesbar %s", NAME[self.typ], self.probe["zustand"],
                     self.probe["hinweise"], self.probe["nicht_lesbar"])
        self._uebernehmen(werte, fehler)
        return self.probe

    async def _takt(self, _now: datetime) -> None:
        if self.ziel is None or self.modul is None or self._sperre.locked() or self._gestoppt:
            return
        if self.probe is None or self.probe["zustand"] == sma_lesen.KEINE_VERBINDUNG:
            await self.async_probe()  # Gerät war nicht erreichbar (etwa beim Start): Probe wiederholen, nicht nur Werte
            return
        async with self._sperre:
            werte, _fehlt, fehler = await self._lesen(self.modul.MESSEN, False)
        if not self._gestoppt:
            self._uebernehmen(werte, fehler)

    def _uebernehmen(self, werte: dict[str, Any], fehler: str | None) -> None:
        assert self.modul is not None
        if self.typ == "kostal":  # Float32 nur mit bestätigter Wortfolge, sonst leer
            werte = kostal_lesen.veroeffentlichen(werte, self.dekoder.geprueft)
        for k in self.modul.MESSEN:  # nicht gelesen = unbekannt, nie der alte Wert
            self.werte[k] = werte.get(k)
        self.fehler = fehler
        self.zuletzt = dt_util.now()
        if fehler and fehler != self._fehler_gemeldet:
            _LOGGER.warning("%s-Wechselrichter: %s", NAME[self.typ], fehler)  # einmal je neuem Fehler, ohne Adresse
        self._fehler_gemeldet = fehler
        self._melden()

    def diagnose(self) -> dict[str, Any]:
        """Für die Diagnose: Port, Gerät, Probe und letzte Werte – ohne Adresse."""
        return {"port": self.ziel[2] if self.ziel else None, "geraet": self.ziel[3] if self.ziel else None,
                "probe": self.probe, "probe_zeit": self.probe_zeit.isoformat() if self.probe_zeit else None,
                "zuletzt": self.zuletzt.isoformat() if self.zuletzt else None, "fehler": self.fehler,
                "werte": dict(self.werte)}
