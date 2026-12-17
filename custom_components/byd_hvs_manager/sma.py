"""SMA-Wechselrichter nur lesen (Z-069, Stufe 2 des Testplans für andere Wechselrichter).

Ist im Dialog „Wechselrichter“ SMA mit Adresse eingetragen, liest 2.0 nach dem Start von Home Assistant einmal die
Lese-Probe (alle Register aus ``sma_lesen.REGISTER``) und danach alle ``SMA_TAKT_S`` Sekunden Ladestand und Leistungen.
**Es schreibt nie** – ``sma_lesen`` kennt nur Lesen. Die übrigen Funktionen von 2.0 bleiben, wie sie sind.

Nur eine Verbindung zugleich (Sperre), je Durchgang auf und wieder zu. Die Adresse steht nirgends in Ergebnis, Logbuch
oder Diagnose.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import sma_lesen
from .const import (CONF_WR_GERAET, CONF_WR_HOST, CONF_WR_PORT, CONF_WR_TYP, SMA_TAKT_S, WR_GERAET_DEFAULT,
                    WR_PORT_DEFAULT, WR_TYP_SMA)

_LOGGER = logging.getLogger(__name__)
SOC_VORGABE = "sensor.byd_state_of_charge"


def einstellungen(options: dict[str, Any]) -> tuple[str, int, int] | None:
    """(Adresse, Port, Gerät), wenn SMA gewählt und eine Adresse eingetragen ist; sonst None."""
    host = str(options.get(CONF_WR_HOST) or "").strip()
    if options.get(CONF_WR_TYP) != WR_TYP_SMA or not host:
        return None
    return host, int(options.get(CONF_WR_PORT) or WR_PORT_DEFAULT), int(options.get(CONF_WR_GERAET) or WR_GERAET_DEFAULT)


class SmaLesen:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.ziel = einstellungen(dict(entry.options))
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
        self.funktionen: dict[str, int] = {}  # Register, die das Gerät nur mit 04 liefert (aus der Probe)

    @property
    def aktiv(self) -> bool:
        return self.ziel is not None

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(cb)
        return lambda: self._hoerer.remove(cb) if cb in self._hoerer else None

    def _melden(self) -> None:
        for cb in list(self._hoerer):
            cb()

    @callback
    def async_start(self) -> None:
        if not self.aktiv:
            return

        async def _gestartet(_hass: HomeAssistant) -> None:
            await self.async_probe()
            if self._gestoppt:  # während der ersten Probe entladen: keinen Takt mehr anlegen
                return
            self._unsubs.append(async_track_time_interval(self.hass, self._takt, timedelta(seconds=SMA_TAKT_S)))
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

    async def async_probe(self) -> dict[str, Any] | None:
        """Lese-Probe: alle Register einmal, mit Versuch über Funktion 04. Ergebnis ohne Adresse."""
        if self.ziel is None:
            return None
        host, port, geraet = self.ziel
        async with self._sperre:
            werte, fehlt, fehler, mit_04 = await sma_lesen.durchgang(host, port, geraet, sma_lesen.PROBE,
                                                                     funktion_04=True)
        if self._gestoppt:
            return None
        self.funktionen = mit_04
        self.probe = sma_lesen.bewerten(werte, fehlt, fehler, self._byd_soc(), mit_04)
        self.probe_zeit = dt_util.now()
        _LOGGER.info("SMA-Lese-Probe: %s, Hinweise %s, nicht lesbar %s", self.probe["zustand"], self.probe["hinweise"],
                     self.probe["nicht_lesbar"])
        self._uebernehmen(werte, fehler)
        return self.probe

    async def _takt(self, _now: datetime) -> None:
        if self.ziel is None or self._sperre.locked() or self._gestoppt:
            return
        host, port, geraet = self.ziel
        async with self._sperre:
            werte, _fehlt, fehler, _04 = await sma_lesen.durchgang(host, port, geraet, sma_lesen.MESSEN,
                                                                   funktionen=self.funktionen)
        if not self._gestoppt:
            self._uebernehmen(werte, fehler)

    def _uebernehmen(self, werte: dict[str, Any], fehler: str | None) -> None:
        for k in sma_lesen.MESSEN:  # nicht gelesen = unbekannt, nie der alte Wert
            self.werte[k] = werte.get(k)
        self.fehler = fehler
        self.zuletzt = dt_util.now()
        if fehler and fehler != self._fehler_gemeldet:
            _LOGGER.warning("SMA-Wechselrichter: %s", fehler)  # einmal je neuem Fehler, ohne Adresse
        self._fehler_gemeldet = fehler
        self._melden()

    def diagnose(self) -> dict[str, Any]:
        """Für die Diagnose: Port, Gerät, Probe und letzte Werte – ohne Adresse."""
        return {"port": self.ziel[1] if self.ziel else None, "geraet": self.ziel[2] if self.ziel else None,
                "probe": self.probe, "probe_zeit": self.probe_zeit.isoformat() if self.probe_zeit else None,
                "zuletzt": self.zuletzt.isoformat() if self.zuletzt else None, "fehler": self.fehler,
                "werte": dict(self.werte)}
