"""Akku-Steuerung in Home Assistant (Baustein 1, Z-030/Z-031/Z-032 im Backlog 2.0).

Hängt den Ablauf aus steuerung_kern.py an Home Assistant: dieselben Auslöser wie der Blueprint (Zustände, Vorlagen,
Uhrzeit des Endes, Start, alle 5 Minuten). Schlange, Schreiben, Stufen und Schatten: treiber.py.

**Aktiv** gilt nur, solange keine alte Automation „Akku-Steuerung“ an ist (Z-031) – sonst bleibt es bei „Nur
beobachten“, und ein Hinweis unter „Reparaturen“ nennt sie (pruefung.py, hinweise.py).
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_time_change
from homeassistant.util import dt as dt_util

from . import altbestand
from . import steuerung_kern as SK
from .ablauf import Ausloeser, sprache
from .const import (CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, CONF_STEUER_STUFE, CONF_STEUER_ZIEL, STEUER_OPTIONEN,
                    STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, STUFEN)
from .treiber import Treiber, Verbund

_LOGGER = logging.getLogger(__name__)


def rollen(options: dict[str, Any]) -> SK.SteuerRollen | None:
    """Rollen aus den Optionen (Vorgaben aus const.STEUER_ROLLEN). None, wenn eine Pflicht-Entität fehlt."""
    werte: dict[str, str | None] = {}
    for opt, (feld, vorgabe, pflicht) in STEUER_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return SK.SteuerRollen(**werte)


def optionen(options: dict[str, Any]) -> SK.SteuerOptionen:
    return SK.SteuerOptionen(**{feld: str(options.get(opt) or vorgabe) for opt, (feld, vorgabe) in STEUER_OPTIONEN.items()})


def stufe(options: dict[str, Any], schluessel: str = CONF_STEUER_STUFE) -> str:
    s = options.get(schluessel, STUFE_AUS)
    return s if s in STUFEN else STUFE_AUS


class Steuerung(Treiber):
    """Grundsteuerung (Modus, Leistung, Ziel, Ende)."""

    NAME = "Akku-Steuerung"
    MELDUNG = "akku_steuerung"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund | None = None) -> None:
        super().__init__(hass, entry, verbund or Verbund(hass))
        self._ende_ab = None

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options)

    def alte(self) -> list[str] | None:
        """Eingeschaltete alte Automationen „Akku-Steuerung“; None = nicht prüfbar."""
        return altbestand.alte_steuerung(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_STEUER_STUFE, CONF_STEUER_ZIEL, CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, *STEUER_ROLLEN, *STEUER_OPTIONEN)
        return tuple(str(o.get(k)) for k in keys)

    @callback
    def apply(self) -> None:
        """Wie beim Treiber. Ein Moduswechsel, der noch wartet oder gerade geschrieben wird, kommt nach dem neuen Einhängen
        gleich wieder dran: Der Lauf „start“ gleicht erst ab, wenn der Akku-Modus 2 Minuten steht. So lange lüde oder entlüde
        der Akku weiter, obwohl „Automatik“ dasteht (Z-119). Nur, wenn die Steuerung vorher und nachher wirklich schreibt."""
        vorher = self._gestartet_mit
        offen = next((a for a in (*reversed(self._schlange), self._aktuell) if a is not None and a.id == "modus"), None)
        super().apply()
        if (offen is not None and vorher is not self._gestartet_mit and vorher[:1] == (STUFE_AKTIV,) and self.kern is not None
                and self.kern.r.modus == offen.entity_id and self.wirksam() == STUFE_AKTIV):
            self.ausloesen(offen)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Akku-Steuerung: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        self.kern = SK.Grundsteuerung(r, optionen(o), SK.SteuerEinstellungen(
            erlaubt=SK.erlaubte(o.get(CONF_STEUER_ERLAUBT)), skript=(str(o.get(CONF_STEUER_SKRIPT) or "").strip() or None),
            sprache=sprache(self.hass.config.language)))
        self.beobachtet = {e for e in (*self.kern.beobachtet(), r.halten, r.merker, r.bremse) if e}
        return True

    def _einhaengen(self) -> None:
        self.kern.vorlagen_start(self.welt)
        self._ab.append(async_track_time_change(self.hass, self._pruefung, minute="/5", second=0))
        self._ende_planen()

    @callback
    def async_stop(self) -> None:
        if self._ende_ab:
            self._ende_ab()
            self._ende_ab = None
        super().async_stop()

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.t["name"], self.kern.r.modus) if self.kern else (self.NAME, None)

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def _ausloeser(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                   eltern: str | None, nur_attribute: bool) -> None:
        for a in self.kern.ausloeser_zustand(eid, alt, neu, name, user_id):
            if self.kern.wirkt(a):
                self.ausloesen(a)
        if eid == self.kern.r.ende:
            self._ende_planen()
        self._vorlagen()

    @callback
    def _vorlagen(self) -> None:
        for a in self.kern.ausloeser_vorlagen(self.welt):
            self.ausloesen(a)

    @callback
    def _pruefung(self, _now: datetime) -> None:
        self.ausloesen(Ausloeser("pruefung"))

    @callback
    def _ende_planen(self) -> None:
        if self._ende_ab:
            self._ende_ab()
            self._ende_ab = None
        ts = self.kern.ende_zeitpunkt(self.welt) if self.kern else None
        if ts is None:
            return
        zeit = dt_util.utc_from_timestamp(ts)
        if zeit > dt_util.utcnow():
            self._ende_ab = async_track_point_in_utc_time(self.hass, self._ende, zeit)

    @callback
    def _ende(self, now: datetime) -> None:
        self._ende_ab = None
        ts = self.kern.ende_zeitpunkt(self.welt) if self.kern else None
        if ts is None or abs(ts - now.timestamp()) >= 1:  # wie HA: gilt der Zeitpunkt, den der Helfer jetzt hat
            self._ende_planen()
            return
        self.ausloesen(Ausloeser("ende"))

    @callback
    def _neu_einplanen(self) -> None:
        self._ende_planen()
        self._vorlagen()
