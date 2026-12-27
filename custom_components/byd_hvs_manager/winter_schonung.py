"""Winter-Schonung (schwache Zelle nicht lange fast leer liegen lassen) in Home Assistant (Baustein 4, Z-035 im Backlog 2.0).

Hängt den Ablauf aus winter_schonung_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Winter-Schonung“. Gemeinsam: Akku-Modus, Ziel,
Schalter „Laden & Halten“ und Merker der Entladesperre (Akku-Steuerung), „Halten bis“ und gemerkte Reserve (Laden &
Halten), Merker der Kalibrierhilfe (Bremsen), die Helfer und die Prüfzeit des Vollladen-Wächters (Vollladen). Eigen:
tiefste Zelle, Ladestand, Notstromreserve und Notstrom-Sensoren (leer = die der Entlade-Bremse, der Steuerung bzw. von
Laden & Halten), die Helfer Stufe, Merker und Feineinstellungen.

Die Winter-Schonung schreibt nie in den Wechselrichter: Sie setzt Ziel und „Halten bis“ und schaltet „Laden & Halten“ ein;
laden und halten übernehmen die Steuerung und Laden & Halten.

**Zwei Stufen:** Der Helfer „Akku Winter-Schonung“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten / Aktiv).
Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation „Winter-Schonung“ an ist
(Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Probelauf („Nur beobachten“):** Im Logbuch steht, was 2.0 gestellt hätte („würde … stellen“). Der Merker geht still in
den Schatten (er wird bei jeder Zählung geschrieben).
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import winter_schonung_kern as WS
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_VOLLLADEN_PRUEFZEIT, CONF_WINTER_STUFE, ENTLADE_BREMSE_ROLLEN, HALTEN_ROLLEN, KENNZAHL_IDS,
                    STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, VOLLLADEN_ROLLEN, WINTER_EINSTELLUNGEN, WINTER_GEMEINSAM,
                    WINTER_LISTEN, WINTER_PFLICHT_GEMEINSAM, WINTER_ROLLEN)
from .entlade_bremse import _liste
from .steuerung import stufe
from .vollladen import neuer_versuch_tage, pruefzeit

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {k: v[1] for tabelle in (STEUER_ROLLEN, HALTEN_ROLLEN, ENTLADE_BREMSE_ROLLEN, VOLLLADEN_ROLLEN)
             for k, v in tabelle.items()}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> str | None:
    """Vorgabe einer eigenen Rolle; tiefste Zelle, Ladestand und Notstromreserve: die der Entlade-Bremse, der Steuerung bzw.
    von Laden & Halten."""
    if opt == "ws_zelle_min":
        return options.get("eb_zelle_min") or KENNZAHL_IDS["tiefste_zellspannung"]
    if opt == "ws_soc":
        return options.get("st_soc") or STEUER_ROLLEN["st_soc"][1]
    if opt == "ws_reserve":
        return options.get("lh_reserve")
    return WINTER_ROLLEN[opt][1]


def winter_rollen(options: dict[str, Any]) -> WS.WinterRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in WINTER_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in WINTER_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in WINTER_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, ersatz) in WINTER_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return WS.WinterRollen(**werte)


def winter_einstellungen(options: dict[str, Any], sprache_code: str | None) -> WS.WinterEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in WINTER_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) else x
    return WS.WinterEinstellungen(**e, pruefzeit=pruefzeit(options), neuer_versuch=neuer_versuch_tage(options),
                                  sprache=sprache(sprache_code))


class WinterTreiber(AusloeserTreiber):
    """Winter-Schonung: liegt der Akku lange fast leer und die tiefste Zelle tief, startet sie Laden & Halten."""

    NAME = "Winter-Schonung"
    MELDUNG = "akku_winter_schonung"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_WINTER_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_winter(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_WINTER_STUFE, CONF_VOLLLADEN_PRUEFZEIT, "vl_neuer_versuch", "eb_zelle_min", "st_soc", "lh_reserve",
                "lh_backup", "lh_netzstatus", *WINTER_GEMEINSAM, *WINTER_ROLLEN, *WINTER_LISTEN, *WINTER_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = winter_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Winter-Schonung: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        self._kern_setzen(WS.WinterSchonung(r, winter_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        # Probelauf: der Merker still in den Schatten (Buchhaltung, kein Eingriff)
        if (self.wirksam() != STUFE_AKTIV and self.kern is not None and s.dienst == "input_text.set_value"
                and s.entity_id == self.kern.r.merker):
            self.verbund.schatten_setzen(self, s)
            return True
        return await super()._aufruf(s, ctx)
