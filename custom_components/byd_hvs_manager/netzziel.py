"""Netzziel – Spitzen kappen und Einspeisen – in Home Assistant (Baustein 3, Z-034 im Backlog 2.0).

Hängt den Ablauf aus netzziel_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen und
Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Netzziel“. Gemeinsam mit der Steuerung: Speicher-
Steuermodus, Ladestand, Akku-Modus und Schalter „Laden & Halten“. Eigen: Eigenverbrauchs-Optimierung und Ziel-Einspeisung
(fronius_modbus mit Web-Zugang), die PV-Vorhersage (optional) und die Helfer Stufen, Einstellungen und Merker.

**Zwei Stufen:** Die Helfer „Stufe Lastspitzen“ und „Stufe Einspeisen“ von 1.x bleiben die Schalter der Karte (Aus / Nur
beobachten / Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation
„Spitzen kappen und Einspeisen“ an ist (Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Wie Home Assistant (mode: single).** Wie in 1.x behält der Wechselrichter einen gesetzten Wert, wenn Netzziel nicht mehr
schreibt – auch wenn die Stufe hier auf „Aus“ oder „Nur beobachten“ geht. Darum vorher beide Stufen-Helfer auf „Aus“
stellen und eine Minute warten (steht so im Dialog).

**Probelauf („Nur beobachten“):** Die Ziel-Einspeisung ist am Wechselrichter nur bei „manual“ lesbar. Damit ein Probelauf
trotzdem ganz durchläuft, zeigt der Schatten nach einem gedachten „manual“ den Wert, den Netzziel am Ende immer einstellt
(20 W) – und nach einem gedachten „auto“ wieder „nicht verfügbar“. An echte Entitäten geht dabei nichts.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import netzziel_kern as NZ
from .ablauf import Aufruf, ist_zahl, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_NETZZIEL_STUFE, CONF_NZ_PROGNOSE_MIN, NETZZIEL_GEMEINSAM, NETZZIEL_PFLICHT_GEMEINSAM, NETZZIEL_ROLLEN,
                    NZ_PROGNOSE_MIN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)
_VORGABEN = {k: v[1] for k, v in STEUER_ROLLEN.items()}
NACH_MANUAL = "20.0"  # was der Wechselrichter im Probelauf nach „manual“ zeigt: der Wert, den Netzziel am Ende einstellt


def netzziel_rollen(options: dict[str, Any]) -> NZ.NetzzielRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in NETZZIEL_GEMEINSAM.items():
        wert = str(options.get(opt) or _VORGABEN.get(opt) or "").strip() or None
        if not wert and opt in NETZZIEL_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in NETZZIEL_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return NZ.NetzzielRollen(**werte)


def prognose_min(options: dict[str, Any]) -> float:
    wert = options.get(CONF_NZ_PROGNOSE_MIN)
    return float(wert) if ist_zahl(wert) else NZ_PROGNOSE_MIN


class NetzzielTreiber(AusloeserTreiber):
    """Netzziel: stellt die Eigenverbrauchs-Optimierung für eine Zeit auf einen festen Wert am Netzanschluss."""

    NAME = "Netzziel"
    MELDUNG = "akku_netzziel"
    MELDEZIEL = "netzziel"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_NETZZIEL_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_netzziel(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_NETZZIEL_STUFE, CONF_NZ_PROGNOSE_MIN, *NETZZIEL_GEMEINSAM, *NETZZIEL_ROLLEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = netzziel_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Netzziel: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        self._kern_setzen(NZ.Netzziel(r, NZ.NetzzielEinstellungen(prognose_min=prognose_min(o),
                                                                  sprache=sprache(self.hass.config.language))))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.merker) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        ok = await super()._aufruf(s, ctx)
        if self.wirksam() != STUFE_AKTIV and self.kern is not None and s.entity_id == self.kern.r.optimierung:
            self._schatten_einspeisung(str(s.daten.get("option")))
        return ok

    def _schatten_einspeisung(self, option: str) -> None:
        """Probelauf: was die Ziel-Einspeisung nach dem gedachten Umschalten zeigen würde."""
        eid = self.kern.r.einspeisung
        sichtbar = self.verbund.sichtbar(self, eid)
        echt = self.hass.states.get(eid)
        jetzt = sichtbar.zustand if sichtbar is not None else (echt.state if echt is not None else None)
        if option == "manual" and not ist_zahl(jetzt):
            self.verbund.schatten_zustand(self, eid, NACH_MANUAL)
        elif option == "auto":
            self.verbund.schatten_zustand(self, eid, "unavailable")
