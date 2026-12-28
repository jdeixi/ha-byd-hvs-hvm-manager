"""Entlade-Bremse (Schutz der schwächsten Zelle) in Home Assistant (Baustein 2, Z-033 im Backlog 2.0).

Hängt den Ablauf aus entlade_bremse_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben,
Stufen und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Bremsen“. Gemeinsam mit der Steuerung:
Akku-Modus, Ladestand, Schalter „Laden & Halten“ und dessen gemerkte Reserve. Die Notstromreserve und die Notstrom-Sensoren sind eigene Rollen; leer
= die von Laden & Halten. Eigen: tiefste Zelle, Akku-Leistung, die Helfer der Bremse (Stufe, Eingriff, Merker,
Feineinstellungen), der Merker der Kalibrierhilfe und der Sensor „SOC-Sprung unten“ (für die Ausnahme alle N Tage).

**Zwei Stufen:** Der Helfer „Stufe der Entlade-Bremse“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Entlade-Bremse an ist
(Z-031) – auch keine handgeschriebene, die den Merker oder die Stufe der Bremse nennt.

**Wie Home Assistant (mode: queued, max: 10).**
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.helpers import entity_registry as er

from . import altbestand, tuerme
from . import entlade_bremse_kern as EB
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_ENTLADE_BREMSE_STUFE, DOMAIN, ENTLADE_BREMSE_EINSTELLUNGEN, ENTLADE_BREMSE_GEMEINSAM,
                    ENTLADE_BREMSE_LISTEN, ENTLADE_BREMSE_ROLLEN, HALTEN_ROLLEN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def _liste(wert: Any) -> tuple[str, ...]:
    if isinstance(wert, str):
        wert = [wert]
    return tuple(str(x).strip() for x in (wert or []) if str(x or "").strip())


def entlade_bremse_rollen(options: dict[str, Any], leer_sensor: str | None = None) -> EB.EntladeBremseRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt. ``leer_sensor``: der eigene Sensor
    „SOC-Sprung unten“, falls im Dialog keiner gewählt ist."""
    werte: dict[str, Any] = {}
    for opt, feld in ENTLADE_BREMSE_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in ENTLADE_BREMSE_ROLLEN.items():
        if opt == "eb_reserve":
            vorgabe = options.get("lh_reserve")
        elif opt == "eb_leer":
            vorgabe = leer_sensor
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    werte["halten_vorher"] = str(options.get("lh_vorher") or HALTEN_ROLLEN["lh_vorher"][1]).strip() or None
    for opt, (feld, ersatz) in ENTLADE_BREMSE_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return EB.EntladeBremseRollen(**werte)


def entlade_bremse_einstellungen(options: dict[str, Any], sprache_code: str | None) -> EB.EntladeBremseEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in ENTLADE_BREMSE_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) and isinstance(vorgabe, int) else x
    return EB.EntladeBremseEinstellungen(**e, sprache=sprache(sprache_code))


class EntladeBremseTreiber(AusloeserTreiber):
    """Entlade-Bremse: hebt die Notstromreserve, wenn die tiefste Zelle beim Entladen zu tief fällt."""

    NAME = "Entlade-Bremse"
    MELDUNG = "akku_entlade_bremse"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_ENTLADE_BREMSE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_entlade_bremse(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_ENTLADE_BREMSE_STUFE, "lh_reserve", "lh_vorher", "lh_backup", "lh_netzstatus", *ENTLADE_BREMSE_GEMEINSAM,
                *ENTLADE_BREMSE_ROLLEN, *ENTLADE_BREMSE_LISTEN, *ENTLADE_BREMSE_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _leer_sensor(self) -> str | None:
        """Der eigene Sensor „SOC-Sprung unten“ (Attribut „zeit“ = letzte Leer-Kalibrierung)."""
        try:
            return er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_soc_sprung_unten")
        except Exception:  # noqa: BLE001
            return None

    def _bauen(self) -> bool:
        o = self.entry.options
        r = entlade_bremse_rollen(o, self._leer_sensor())
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Entlade-Bremse: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        kern = EB.EntladeBremse(r, entlade_bremse_einstellungen(o, self.hass.config.language))
        kern.haelt_echt = lambda: self.wirksam() == STUFE_AKTIV
        self._kern_setzen(kern)
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
