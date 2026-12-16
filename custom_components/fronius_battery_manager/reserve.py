"""Reserve nachführen (Mindest-Ladestand folgt der Selbstentladung) in Home Assistant (Baustein 4, Z-035 im Backlog 2.0).

Hängt den Ablauf aus reserve_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen und
Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Reserve nachführen“. Gemeinsam (nur gelesen, für die
Pausen): mit der Steuerung Akku-Modus und Schalter „Laden & Halten“, mit Laden & Halten die Reserve von vorher, mit der
Entlade-Bremse deren Merker und der Merker der Kalibrierhilfe. Notstromreserve, Ladestand und Notstrom-Sensoren sind
eigene Rollen; leer = die von Laden & Halten bzw. der Steuerung. Eigen: die Helfer Stufe, Startwert, Untergrenze, Merker
und Feineinstellungen.

**Zwei Stufen:** Der Helfer „Akku Reserve nachführen“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation „Reserve
nachführen“ an ist (Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Probelauf („Nur beobachten“):** Im Logbuch steht, was 2.0 an der Reserve getan hätte („würde … stellen“). Der Merker
geht still in den Schatten (er wird fast bei jedem Lauf geschrieben). Die Prüfung „entlädt trotz Reserve“ (Z-061) ruht
dann: Die Reserve steht nur im Schatten, der Akku entlädt ganz normal – sie würde jeden Abend falsch warnen.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import reserve_kern as RN
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_RESERVE_STUFE, ENTLADE_BREMSE_ROLLEN, HALTEN_ROLLEN, RESERVE_EINSTELLUNGEN, RESERVE_GEMEINSAM,
                    RESERVE_LISTEN, RESERVE_ROLLEN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS)
from .entlade_bremse import _liste
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört (Steuerung, Laden & Halten, Entlade-Bremse)."""
    for tabelle in (STEUER_ROLLEN, HALTEN_ROLLEN, ENTLADE_BREMSE_ROLLEN):
        if opt in tabelle:
            return tabelle[opt][1]
    return None


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> str | None:
    """Vorgabe einer eigenen Rolle; Notstromreserve und Ladestand: die von Laden & Halten bzw. der Steuerung."""
    if opt == "rn_reserve":
        return options.get("lh_reserve")
    if opt == "rn_soc":
        return options.get("st_soc") or STEUER_ROLLEN["st_soc"][1]
    return RESERVE_ROLLEN[opt][1]


def reserve_rollen(options: dict[str, Any]) -> RN.ReserveRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in RESERVE_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in RESERVE_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, ersatz) in RESERVE_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return RN.ReserveRollen(**werte)


def reserve_einstellungen(options: dict[str, Any], sprache_code: str | None) -> RN.ReserveEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in RESERVE_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) else x
    return RN.ReserveEinstellungen(**e, sprache=sprache(sprache_code))


class ReserveTreiber(AusloeserTreiber):
    """Reserve nachführen: senkt die Notstromreserve mit der Selbstentladung und stellt sie auf den Startwert zurück."""

    NAME = "Reserve nachführen"
    MELDUNG = "akku_reserve"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_RESERVE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_reserve(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_RESERVE_STUFE, "lh_reserve", "st_soc", "lh_backup", "lh_netzstatus", *RESERVE_GEMEINSAM,
                *RESERVE_ROLLEN, *RESERVE_LISTEN, *RESERVE_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = reserve_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Reserve nachführen: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        kern = RN.Reserve(r, reserve_einstellungen(o, self.hass.config.language))
        kern.haelt_echt = lambda: self.wirksam() == STUFE_AKTIV
        self._kern_setzen(kern)
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.t["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        # Probelauf: der Merker still in den Schatten (Buchhaltung, kein Eingriff)
        if (self.wirksam() != STUFE_AKTIV and self.kern is not None and s.dienst == "input_text.set_value"
                and s.entity_id == self.kern.r.merker):
            self.verbund.schatten_setzen(self, s)
            return True
        return await super()._aufruf(s, ctx)
