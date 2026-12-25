"""Sanftes Netzladen in Home Assistant (Baustein 3, Z-034 im Backlog 2.0).

Hängt den Ablauf aus netzladen_sanft_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben,
Warten, Stufen und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Sanftes Netzladen“. Gemeinsam mit der
Steuerung: Akku-Modus, Ladeleistung, Ende, Speicher-Steuermodus, Netz-Ladeleistung und die Option „Laden aus Netz“.
Eigen: höchste Zelle (mit Nummer und Zellen je Modul für den Namen), die Helfer Stufe, Merker und Feineinstellungen.

**Zwei Stufen:** Der Helfer „Stufe Sanftes Netzladen“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv; der Vollladen-Wächter liest ihn auch). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange
keine alte Automation „Sanftes Netzladen“ an ist (Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Wie Home Assistant (mode: queued, max: 10).**
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand
from . import netzladen_sanft_kern as NS
from . import tuerme
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_NS_JE_TURM, CONF_SANFT_STUFE, SANFT_EINSTELLUNGEN, SANFT_GEMEINSAM, SANFT_PFLICHT_GEMEINSAM, SANFT_ROLLEN,
                    STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def sanft_rollen(options: dict[str, Any]) -> NS.SanftRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in SANFT_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if not wert and opt in SANFT_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in SANFT_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return NS.SanftRollen(**werte)


def _zahl(x: Any) -> Any:
    """Wie eine Zahl aus der Oberfläche von HA (JavaScript): ganz, wenn sie ganz ist (so steht sie im Blueprint)."""
    return int(x) if x == int(x) else x


def sanft_einstellungen(options: dict[str, Any], sprache_code: str | None) -> NS.SanftEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in SANFT_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = _zahl(x)
    opt_laden = str(options.get("st_opt_laden") or STEUER_OPTIONEN["st_opt_laden"][1]).strip()
    return NS.SanftEinstellungen(**e, opt_laden=opt_laden, je_turm=options.get(CONF_NS_JE_TURM) is True,
                                 sprache=sprache(sprache_code))


class SanftTreiber(AusloeserTreiber):
    """Sanftes Netzladen: senkt beim Laden aus dem Netz die Netz-Ladeleistung, kurz bevor die höchste Zelle steil steigt."""

    NAME = "Sanftes Netzladen"
    MELDUNG = "akku_netzladen_sanft"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_SANFT_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_sanft(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_SANFT_STUFE, "st_opt_laden", CONF_NS_JE_TURM, *SANFT_GEMEINSAM, *SANFT_ROLLEN, *SANFT_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = tuerme.mit_tuerme(self.hass, self.entry.options)  # Türme-Sensor wie die Karte finden
        r = sanft_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Sanftes Netzladen: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        self._kern_setzen(NS.NetzladenSanft(r, sanft_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
