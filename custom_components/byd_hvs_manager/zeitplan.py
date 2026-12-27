"""Zeitplan in Home Assistant (Baustein 3, Z-034 im Backlog 2.0).

Hängt den Ablauf aus zeitplan_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen und
Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Zeitplan“. Gemeinsam: Akku-Modus, Ziel, Ladestand,
Schalter „Laden & Halten“ und Merker der Entladesperre (Akku-Steuerung), „Halten bis“, gemerkte Reserve und
Notstromreserve (Laden & Halten), die Helfer und die Prüfzeit des Vollladen-Wächters (Vollladen). Eigen: die Helfer
Stufe, Zeiten und Merker.

**Zwei Stufen:** Der Helfer „Stufe Zeitplan“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten / Aktiv). Die
Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation „Zeitplan“ an ist (Z-031) –
auch keine handgeschriebene, die den Merker nennt.

**Wie Home Assistant (mode: queued, max: 10).**
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand
from . import zeitplan_kern as ZP
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_VOLLLADEN_PRUEFZEIT, CONF_ZEITPLAN_STUFE, HALTEN_ROLLEN, STEUER_ROLLEN, STUFE_AUS, VOLLLADEN_ROLLEN,
                    ZEITPLAN_GEMEINSAM, ZEITPLAN_PFLICHT_GEMEINSAM, ZEITPLAN_ROLLEN)
from .steuerung import stufe
from .vollladen import neuer_versuch_tage, pruefzeit

_LOGGER = logging.getLogger(__name__)
_VORGABEN = {**{k: v[1] for k, v in STEUER_ROLLEN.items()}, **{k: v[1] for k, v in HALTEN_ROLLEN.items()},
             **{k: v[1] for k, v in VOLLLADEN_ROLLEN.items()}}


def zeitplan_rollen(options: dict[str, Any]) -> ZP.ZeitplanRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in ZEITPLAN_GEMEINSAM.items():
        wert = str(options.get(opt) or _VORGABEN.get(opt) or "").strip() or None
        if not wert and opt in ZEITPLAN_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in ZEITPLAN_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return ZP.ZeitplanRollen(**werte)


class ZeitplanTreiber(AusloeserTreiber):
    """Zeitplan: startet Laden & Halten zu festen Uhrzeiten (die Zeiten schreibt die Karte)."""

    NAME = "Zeitplan"
    MELDUNG = "akku_zeitplan"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_ZEITPLAN_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_zeitplan(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_ZEITPLAN_STUFE, CONF_VOLLLADEN_PRUEFZEIT, "vl_neuer_versuch", *ZEITPLAN_GEMEINSAM, *ZEITPLAN_ROLLEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = zeitplan_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Zeitplan: Entitäten im Dialog unvollständig – er bleibt aus")
            return False
        self._kern_setzen(ZP.Zeitplan(r, ZP.ZeitplanEinstellungen(pruefzeit=pruefzeit(o), neuer_versuch=neuer_versuch_tage(o),
                                                                   sprache=sprache(self.hass.config.language))))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
