"""Laden & Halten in Home Assistant (Baustein 1, Z-032 im Backlog 2.0).

Hängt den Ablauf aus laden_halten_kern.py an Home Assistant – mit den Auslösern des Blueprints (Zustände, Vorlagen wie
der Stromausfall, Uhrzeit aus „Halten bis“, Takt alle 5 und 15 Minuten, Start), ausgewertet wie in Home Assistant:
ausloeser_treiber.py. Schlange, Schreiben, Stufen und Schatten: treiber.py. Fallen Uhrzeit und Takt in dieselbe Sekunde
(„Halten bis“ 18:00), kommen sie in der Reihenfolge des Blueprints in die Schlange.

**Eigenes Ausschalten** (B-187): Jeder Lauf schreibt mit einem eigenen Kontext, und der Treiber merkt sich dessen Kennung. So hält er
sein eigenes „aus“ und das einer anderen Funktion von 2.0 auseinander (dieselbe ``parent_id``), etwa des Knopfs „Jetzt beenden“.

**Entladesperre nur für einen Lauf** (Z-150 / 1.x B-206): Steuert noch die alte Automation und 2.0 beobachtet, nimmt sie den Schlüssel „e“
beim Start heraus – oft, bevor 2.0 den Start sieht. Darum gelten die Feineinstellungen von davor noch ein paar Sekunden (``verbraucht``).

**Aktiv** gilt nur, solange keine alte Automation „Laden & Halten“ an ist (Z-031).
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.util import dt as dt_util

from . import altbestand, tuerme
from . import laden_halten_kern as LH
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_HALTEN_STUFE, CONF_KNOEPFE_LINK, CONF_STEUER_SKRIPT, CONF_STEUER_ZIEL, HALTEN_EINSTELLUNGEN, HALTEN_GEMEINSAM,
                    HALTEN_LISTEN, HALTEN_PFLICHT_GEMEINSAM, HALTEN_ROLLEN, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe
from .treiber import HAWelt, Verbund

_LOGGER = logging.getLogger(__name__)
VERBRAUCHT_S = 3  # so lange gilt „e“ beim Beobachten noch, nachdem die alte Automation es herausgenommen hat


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
        skript=(str(options.get(CONF_STEUER_SKRIPT) or "").strip() or None), sprache=sprache(sprache_code),
        link=str(options.get(CONF_KNOEPFE_LINK) or "").strip())


def halten_felder(options: dict[str, Any]) -> dict[str, Any]:
    """Für die Rückfrage der Karte (``funktionen_kern``, Z-150 / 1.x B-206): gelesen wie vom Treiber."""
    e = halten_einstellungen(options, None)
    return {"reserve_max": LH.reserve_grenze(e.reserve_max), "sperre": e.sperre,
            "ausfall": any(_liste(options.get(opt)) for opt in HALTEN_LISTEN)}


class HaltenWelt(HAWelt):
    """Die Sicht auf Home Assistant, dazu wer geschaltet hat (``laden_halten_kern.HaltenWelt``)."""

    treiber: LadenHaltenTreiber

    def zustand(self, entity_id: str | None) -> str:
        if (t := self.treiber.verbraucht) and self.treiber.kern and entity_id == self.treiber.kern.r.werte \
                and self.treiber.sieht_schatten() and self.verbund.sichtbar(self.treiber, entity_id) is None:
            if (dt_util.utcnow() - t[1]).total_seconds() < VERBRAUCHT_S:
                return t[0]
        return super().zustand(entity_id)

    def kontext(self, entity_id: str | None) -> Any:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.wer  # Schatten: ohne Kontext, gleicher Treiber gilt als gleiche Herkunft
        st = self.hass.states.get(entity_id) if entity_id else None
        return st.context.id if st is not None else None

    def eigen(self, kontext: Any) -> bool:
        return kontext is self.treiber or kontext in self.treiber.eigene

    def laeuft(self) -> bool:
        return self.treiber.beschaeftigt


class LadenHaltenTreiber(AusloeserTreiber):
    """Laden & Halten (Notstromreserve oder Entladesperre)."""

    NAME = "Laden & Halten"
    MELDUNG = "akku_laden_halten"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund) -> None:
        super().__init__(hass, entry, verbund)
        self.welt = HaltenWelt(verbund, self)
        self.eigene: deque[str] = deque(maxlen=20)  # Kontexte der letzten eigenen Läufe
        self.verbraucht: tuple[str, datetime] | None = None  # Feineinstellungen mit „e“, das eben eine Automation herausnahm

    @callback
    def verarbeiten(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                    eltern: str | None, nur_attribute: bool) -> None:
        if self.kern is not None and eid == self.kern.r.werte:
            self.verbraucht = (alt, dt_util.utcnow()) if alt and '"e"' in alt and '"e"' not in (neu or "") and eltern else None
        super().verarbeiten(eid, alt, neu, name, user_id, eltern, nur_attribute)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        if ctx.id not in self.eigene:
            self.eigene.append(ctx.id)
        return await super()._aufruf(s, ctx)

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_HALTEN_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_halten(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_HALTEN_STUFE, CONF_STEUER_ZIEL, CONF_STEUER_SKRIPT, CONF_KNOEPFE_LINK, "st_opt_sperren", "st_opt_auto", *HALTEN_GEMEINSAM,
                *HALTEN_ROLLEN, *HALTEN_LISTEN, *HALTEN_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = halten_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Laden & Halten: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        self._kern_setzen(LH.LadenHalten(r, halten_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.halten) if self.kern else (self.NAME, None)
