"""Ladesperre beim Halten in Home Assistant (Baustein 2, Z-033 im Backlog 2.0).

Hängt den Ablauf aus ladesperre_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“). Die Entitäten teilt sie mit der Steuerung (Schalter „Laden &
Halten“, Akku-Modus, Ziel-Ladestand, Speicher-Steuermodus, Merker der Entladesperre, Option „auto“) und mit Laden &
Halten (Schalter „Ladesperre“, Akku-Leistung und ihr Vorzeichen); eigen sind nur ihr Merker, „Ziel vorher“ und die
Option „Laden sperren“ (nicht dieselbe wie die Sperre der Steuerung: die sperrt das Entladen).

**Aktiv** gilt nur, solange keine alte Automation „Ladesperre“ an ist (Z-031).
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand, tuerme
from . import ladesperre_kern as LS
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_LADESPERRE_STUFE, CONF_STEUER_ZIEL, HALTEN_EINSTELLUNGEN, HALTEN_ROLLEN, LADESPERRE_GEMEINSAM, LADESPERRE_OPTIONEN,
                    LADESPERRE_PFLICHT_GEMEINSAM, LADESPERRE_ROLLEN, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def _vorgabe(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option (aus der Steuerung oder aus Laden & Halten)."""
    if opt in STEUER_ROLLEN:
        return STEUER_ROLLEN[opt][1]
    return HALTEN_ROLLEN[opt][1]


def ladesperre_rollen(options: dict[str, Any]) -> LS.LadesperreRollen | None:
    """Rollen aus den Optionen. None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in LADESPERRE_GEMEINSAM.items():
        wert = str(options.get(opt) or _vorgabe(opt) or "").strip() or None
        if opt in LADESPERRE_PFLICHT_GEMEINSAM and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in LADESPERRE_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return LS.LadesperreRollen(**werte)


def ladesperre_einstellungen(options: dict[str, Any], sprache_code: str | None) -> LS.LadesperreEinstellungen:
    vorzeichen = options.get("lh_vorzeichen", HALTEN_EINSTELLUNGEN["lh_vorzeichen"][1])
    return LS.LadesperreEinstellungen(
        vorzeichen="charge" if str(vorzeichen) == "charge" else "discharge",
        opt_sperren=str(options.get("ls_opt_sperren") or LADESPERRE_OPTIONEN["ls_opt_sperren"]),
        opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        sprache=sprache(sprache_code))


class LadesperreTreiber(AusloeserTreiber):
    """Ladesperre beim Halten (Steuermodus „Laden sperren“, solange Laden & Halten läuft)."""

    NAME = "Ladesperre"
    MELDUNG = "akku_ladesperre"
    MELDEZIEL = "ladesperre"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_LADESPERRE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_ladesperre(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_LADESPERRE_STUFE, "st_opt_auto", "lh_vorzeichen", CONF_STEUER_ZIEL, *LADESPERRE_GEMEINSAM,
                *LADESPERRE_ROLLEN, *LADESPERRE_OPTIONEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = ladesperre_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Ladesperre: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        self._kern_setzen(LS.Ladesperre(r, ladesperre_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.sperre) if self.kern else (self.NAME, None)
