"""Lastspitzen – Monatsspitze zählen und Netzladen begrenzen – in Home Assistant (Baustein 4, Z-035 im Backlog 2.0).

Hängt den Ablauf aus lastspitzen_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen und
Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Lastspitzen“. Gemeinsam: mit der Steuerung Speicher-
Steuermodus, Netz-Ladeleistung, Akku-Modus, Ladeleistung und Option „Laden aus Netz“; mit Netzziel die Helfer „Stufe
Lastspitzen“ und „Einstellungen Lastspitzen“; mit Sanftes Netzladen dessen Stufe und Merker. Eigen: Bezugszähler,
Netzleistung und die Helfer „Monatsspitzen“ und „Merker Lastspitzen“.

**Zwei Stufen:** Der Helfer „Stufe Lastspitzen“ von 1.x bleibt der Schalter der Karte für das Begrenzen (Aus / Nur
beobachten / Aktiv; gezählt wird auch bei „Aus“). Die Stufe der Integration sagt nur, wer ausführt – und damit, wer zählt:
„Aktiv“ gilt nur, solange keine alte Automation „Lastspitzen“ an ist (Z-031) – auch keine handgeschriebene, die den Merker
nennt.

**Probelauf („Nur beobachten“):** Im Logbuch steht, was 2.0 am Wechselrichter getan hätte. Merker und Monatsspitzen gehen
still in den Schatten (sonst stünde alle 15 Minuten „würde Merker … stellen“ im Logbuch); gezählt ist damit nur zum Schein.
Die echte Netzleistung antwortet nicht auf eine gedachte Netz-Ladeleistung: Nach dem ersten „würde begrenzen“ sinkt der
Schatten darum Minute für Minute bis 100 W – nur der erste Eingriff ist aussagekräftig.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import lastspitzen_kern as LS
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_LASTSPITZEN_STUFE, LASTSPITZEN_GEMEINSAM, LASTSPITZEN_PFLICHT_GEMEINSAM, LASTSPITZEN_ROLLEN,
                    NETZZIEL_ROLLEN, SANFT_ROLLEN, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört (Steuerung, Netzziel, Sanftes Netzladen)."""
    for tabelle in (STEUER_ROLLEN, NETZZIEL_ROLLEN, SANFT_ROLLEN):
        if opt in tabelle:
            return tabelle[opt][1]
    return None


def lastspitzen_rollen(options: dict[str, Any]) -> LS.LastspitzenRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in LASTSPITZEN_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in LASTSPITZEN_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in LASTSPITZEN_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return LS.LastspitzenRollen(**werte)


def option_laden(options: dict[str, Any]) -> str:
    """Option „Laden aus Netz“ des Speicher-Steuermodus (Dialog „Akku-Steuerung“, erweitert)."""
    return str(options.get("st_opt_laden") or STEUER_OPTIONEN["st_opt_laden"][1])


class LastspitzenTreiber(AusloeserTreiber):
    """Lastspitzen: zählt die Monatsspitze und begrenzt beim Laden aus dem Netz die Netz-Ladeleistung."""

    NAME = "Lastspitzen"
    MELDUNG = "akku_lastspitzen"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_LASTSPITZEN_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_lastspitzen(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_LASTSPITZEN_STUFE, "st_opt_laden", *LASTSPITZEN_GEMEINSAM, *LASTSPITZEN_ROLLEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = lastspitzen_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Lastspitzen: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        self._kern_setzen(LS.Lastspitzen(r, LS.LastspitzenEinstellungen(option_laden=option_laden(o),
                                                                        sprache=sprache(self.hass.config.language))))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        # Probelauf: Merker und Monatsspitzen still in den Schatten (Buchhaltung, kein Eingriff)
        if (self.wirksam() != STUFE_AKTIV and self.kern is not None and s.dienst == "input_text.set_value"
                and s.entity_id in (self.kern.r.merker, self.kern.r.monate)):
            self.verbund.schatten_setzen(self, s)
            return True
        return await super()._aufruf(s, ctx)
