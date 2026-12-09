"""Laden & Halten in Home Assistant (Baustein 1, Z-032 im Backlog 2.0).

Hängt den Ablauf aus laden_halten_kern.py an Home Assistant – mit den Auslösern des Blueprints, nachgebaut wie Home
Assistant sie auswertet (gelesen in 2024.11.3 und 2026.12.0):

- **Zustand:** von/nach/nicht_nach; ohne alle drei löst auch eine Änderung nur der Attribute aus.
- **Vorlage:** löst beim Wechsel auf wahr aus – aber nur, wenn sie vorher falsch war („scharf“). Beim Einhängen ist sie
  nur scharf, wenn sie falsch ist (ein Stromausfall, der beim Start schon besteht, löst also nicht aus). Mit Dauer
  (``for:``) erst nach Ablauf; wird sie vorher falsch, verfällt das.
- **Uhrzeit** aus „Halten bis“, **Takt** alle 5 und 15 Minuten (Sekunde 0, Ortszeit), **Start**.

Die obersten Variablen und die Bedingung rechnet der Kern beim Auslösen (``schnappschuss``), noch im Rückruf – ein
Auslöser, den die Bedingung verwirft, belegt keinen Platz in der Schlange. Fallen Uhrzeit und Takt in dieselbe Sekunde
(„Halten bis“ 18:00), kommen sie in der Reihenfolge des Blueprints in die Schlange, nicht in der der Zeitgeber.

**Aktiv** gilt nur, solange keine alte Automation „Laden & Halten“ an ist (Z-031).
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time, async_track_time_change
from homeassistant.util import dt as dt_util

from . import altbestand
from . import laden_halten_kern as LH
from .ablauf import AufStart, AufTakt, AufUhrzeit, AufVorlage, AufZustand, Ausloeser, passt_zustand, sprache
from .const import (CONF_HALTEN_STUFE, CONF_STEUER_SKRIPT, CONF_STEUER_ZIEL, HALTEN_EINSTELLUNGEN, HALTEN_GEMEINSAM,
                    HALTEN_LISTEN, HALTEN_PFLICHT_GEMEINSAM, HALTEN_ROLLEN, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe
from .treiber import Treiber, Verbund

_LOGGER = logging.getLogger(__name__)


def _liste(wert: Any) -> tuple[str, ...]:
    if isinstance(wert, str):
        wert = [w for w in wert.replace(";", ",").split(",")]
    return tuple(str(w).strip() for w in (wert or []) if str(w).strip())


def _wahr(wert: Any, vorgabe: bool) -> bool:
    if wert is None or wert == "":
        return vorgabe
    if isinstance(wert, str):
        return wert.strip().lower() in ("1", "true", "on", "ja", "yes")
    return bool(wert)


def _zahl(wert: Any, vorgabe: float) -> float:
    try:
        return float(wert)
    except (TypeError, ValueError):
        return vorgabe


def halten_rollen(options: dict[str, Any]) -> LH.HaltenRollen | None:
    """Rollen aus den Optionen: gemeinsame aus der Steuerung, eigene aus HALTEN_ROLLEN. None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in HALTEN_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if opt in HALTEN_PFLICHT_GEMEINSAM and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in HALTEN_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, feld in HALTEN_LISTEN.items():
        werte[feld] = _liste(options.get(opt))
    return LH.HaltenRollen(**werte)


def halten_einstellungen(options: dict[str, Any], sprache_code: str | None) -> LH.HaltenEinstellungen:
    e = {feld: options.get(opt, vorgabe) for opt, (feld, vorgabe) in HALTEN_EINSTELLUNGEN.items()}
    return LH.HaltenEinstellungen(
        netzladen=_wahr(e["netzladen"], True), sperre=_wahr(e["sperre"], False),
        max_tage=_zahl(e["max_tage"], 3), reserve_max=int(_zahl(e["reserve_max"], 95)),
        vorzeichen="charge" if str(e["vorzeichen"]) == "charge" else "discharge",
        opt_sperren=str(options.get("st_opt_sperren") or STEUER_OPTIONEN["st_opt_sperren"][1]),
        opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        skript=(str(options.get(CONF_STEUER_SKRIPT) or "").strip() or None), sprache=sprache(sprache_code))


class LadenHaltenTreiber(Treiber):
    """Laden & Halten (Notstromreserve oder Entladesperre)."""

    NAME = "Laden & Halten"
    MELDUNG = "akku_laden_halten"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund) -> None:
        super().__init__(hass, entry, verbund)
        self.specs: list = []
        self._scharf: dict[int, bool] = {}
        self._zuletzt: dict[int, bool] = {}
        self._dauer_ab: dict[int, CALLBACK_TYPE] = {}
        self._uhr: dict[int, float] = {}
        self._uhr_ab: dict[int, CALLBACK_TYPE] = {}
        self._takt_zuletzt: dict[int, datetime] = {}

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_HALTEN_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_halten(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_HALTEN_STUFE, CONF_STEUER_ZIEL, CONF_STEUER_SKRIPT, "st_opt_sperren", "st_opt_auto", *HALTEN_GEMEINSAM,
                *HALTEN_ROLLEN, *HALTEN_LISTEN, *HALTEN_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = halten_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Laden & Halten: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        self.kern = LH.LadenHalten(r, halten_einstellungen(o, self.hass.config.language))
        self.specs = self.kern.ausloeser()
        self.beobachtet = set(self.kern.beobachtet())
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.t["log"], self.kern.r.halten) if self.kern else (self.NAME, None)

    @callback
    def _einhaengen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufVorlage):
                v = self._wert(t)
                self._zuletzt[i] = v
                self._scharf[i] = not v
            elif isinstance(t, AufUhrzeit):
                self._uhr_planen(i, t)
        for n in sorted({t.minuten for t in self.specs if isinstance(t, AufTakt)}):
            self._ab.append(async_track_time_change(self.hass, self._takt, minute=f"/{n}", second=0))

    @callback
    def async_stop(self) -> None:
        for ab in (*self._dauer_ab.values(), *self._uhr_ab.values()):
            ab()
        self._dauer_ab.clear()
        self._uhr_ab.clear()
        self._uhr.clear()
        self._scharf.clear()
        self._zuletzt.clear()
        self._takt_zuletzt.clear()
        super().async_stop()

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def feuern(self, a: Ausloeser) -> None:
        """Schnappschuss und Bedingung jetzt, dann in die Schlange."""
        if self.kern is None:
            return
        try:
            x = self.kern.schnappschuss(self.welt, a)
        except Exception:  # noqa: BLE001 – wie HA: eine Vorlage, die nicht geht, startet keinen Lauf
            _LOGGER.exception("Laden & Halten: Variablen für „%s“ nicht berechenbar", a.id)
            return
        if x is not None:
            self.ausloesen(x)

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        if not self._bauen():
            return
        self.verbund.anmelden(self)
        self._einhaengen()
        if any(isinstance(t, AufStart) for t in self.specs):
            self.feuern(Ausloeser("start"))
        _LOGGER.info("%s läuft (Stufe %s, wirksam %s)", self.NAME, self.stufe, self.wirksam())

    @callback
    def _ausloeser(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                   eltern: str | None, nur_attribute: bool) -> None:
        """In der Reihenfolge des Blueprints (so hängt HA die Zuhörer an)."""
        for i, t in enumerate(self.specs):
            if isinstance(t, AufZustand):
                if eid in t.entitaeten and passt_zustand(t, alt, neu, nur_attribute):
                    self.feuern(Ausloeser(t.id, eid, alt, neu, name, user_id, eltern))
            elif isinstance(t, AufVorlage):
                self._vorlage(i, t)
            elif isinstance(t, AufUhrzeit) and eid == t.entity_id:
                self._uhr_planen(i, t)

    @callback
    def _vorlagen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufVorlage):
                self._vorlage(i, t)

    def _wert(self, t: AufVorlage) -> bool:
        try:
            return bool(t.bedingung(self.welt))
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Laden & Halten: Vorlage „%s“ nicht auswertbar", t.id)
            return False

    @callback
    def _vorlage(self, i: int, t: AufVorlage) -> None:
        v = self._wert(t)
        if v == self._zuletzt.get(i):
            return  # HA meldet nur geänderte Ergebnisse
        self._zuletzt[i] = v
        if ab := self._dauer_ab.pop(i, None):
            ab()
        if not v:
            self._scharf[i] = True
            return
        if not self._scharf.get(i):
            return
        self._scharf[i] = False
        if not t.dauer:
            self.feuern(Ausloeser(t.id))
            return

        @callback
        def nach_dauer(_now: datetime) -> None:
            self._dauer_ab.pop(i, None)
            self.feuern(Ausloeser(t.id))

        self._dauer_ab[i] = async_call_later(self.hass, t.dauer, nach_dauer)

    @callback
    def _uhr_planen(self, i: int, t: AufUhrzeit) -> None:
        if ab := self._uhr_ab.pop(i, None):
            ab()
        self._uhr.pop(i, None)
        try:
            ts = float(self.welt.attribut(t.entity_id, "timestamp"))
        except (TypeError, ValueError):
            return
        if ts <= dt_util.utcnow().timestamp():
            return
        self._uhr[i] = ts
        self._uhr_ab[i] = async_track_point_in_utc_time(self.hass, self._uhrzeit, dt_util.utc_from_timestamp(ts))

    @callback
    def _takt(self, now: datetime) -> None:
        """Zeitgeber „alle n Minuten“ (HA gibt die Uhrzeit des Aufrufs mit, nicht die geplante)."""
        self._zeit(dt_util.as_local(now).replace(second=0, microsecond=0))

    @callback
    def _uhrzeit(self, now: datetime) -> None:
        """Zeitgeber „Halten bis“ (HA gibt den geplanten Zeitpunkt mit)."""
        self._zeit(dt_util.as_local(now))

    @callback
    def _zeit(self, lokal: datetime) -> None:
        """Uhrzeit und Takt einer Sekunde – in der Reihenfolge des Blueprints, jeder höchstens einmal."""
        minute = lokal.replace(second=0, microsecond=0)
        faellig = []
        for i, t in enumerate(self.specs):
            if isinstance(t, AufUhrzeit):
                ts = self._uhr.get(i)
                if ts is None or ts > lokal.timestamp() + 0.5:
                    continue
                self._uhr.pop(i, None)
                if ab := self._uhr_ab.pop(i, None):
                    ab()
                try:  # wie HA: gilt der Zeitpunkt, den die Entität jetzt hat (geplant evtl. nach einem Schatten)
                    aktuell = float(self.welt.attribut(t.entity_id, "timestamp"))
                except (TypeError, ValueError):
                    continue
                if abs(aktuell - ts) < 1:
                    faellig.append(t)
                else:
                    self._uhr_planen(i, t)
            elif isinstance(t, AufTakt):
                if lokal.second == 0 and lokal.minute % t.minuten == 0 and self._takt_zuletzt.get(i) != minute:
                    self._takt_zuletzt[i] = minute
                    faellig.append(t)
        for t in faellig:
            self.feuern(Ausloeser(t.id))

    @callback
    def _neu_einplanen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufUhrzeit):
                self._uhr_planen(i, t)
        self._vorlagen()

    def diagnose(self) -> dict[str, Any]:
        d = super().diagnose()
        d["vorlagen_scharf"] = sum(1 for v in self._scharf.values() if v)
        d["uhrzeit_geplant"] = bool(self._uhr)
        return d
