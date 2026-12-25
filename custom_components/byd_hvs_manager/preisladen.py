"""Netzladen nach Strompreis in Home Assistant (Z-047 im Backlog 2.0) – neu in 2.0, ohne Blueprint in 1.x.

Hängt den Ablauf aus preisladen_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) und Einstellungen im Dialog „Netzladen nach Strompreis“; es gibt
keinen Stufen-Helfer und keine alte Automation (``alte`` ist immer leer). Der Merker ist die eigene text-Entität
(text.py, versteckt); im Probelauf geht er still in den Schatten (wie bei der Winter-Schonung), sonst stünde jede
Minute JSON im Logbuch.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context
from homeassistant.helpers import entity_registry as er

from . import preisladen_kern as PL
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_PL_ATTRIBUT, CONF_PL_PREIS_MAX, CONF_PREISLADEN_STUFE, CONF_VOLLLADEN_PRUEFZEIT, DOMAIN,
                    ENTLADE_BREMSE_ROLLEN, HALTEN_ROLLEN, PREISLADEN_GEMEINSAM, PREISLADEN_LISTEN, PREISLADEN_MERKER_ID,
                    PREISLADEN_PFLICHT_GEMEINSAM, PREISLADEN_ROLLEN, PREISLADEN_ZAHLEN, PREISLADEN_ZEITEN, STEUER_ROLLEN,
                    STUFE_AKTIV, STUFE_AUS, STUFE_BEOBACHTEN, VOLLLADEN_ROLLEN, ZEITPLAN_ROLLEN)
from .entlade_bremse import _liste
from .steuerung import stufe
from .vollladen import neuer_versuch_tage, pruefzeit

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {**{k: v[1] for tabelle in (STEUER_ROLLEN, HALTEN_ROLLEN, ENTLADE_BREMSE_ROLLEN, VOLLLADEN_ROLLEN)
                for k, v in tabelle.items()},
             "zp_stufe": ZEITPLAN_ROLLEN["zp_stufe"][1], "zp_plan": ZEITPLAN_ROLLEN["zp_plan"][1]}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def merker_id(hass: Any, entry_id: str) -> str | None:
    """entity_id der eigenen text-Entität „Merker“ (aus dem Entitäten-Register)."""
    return er.async_get(hass).async_get_entity_id("text", DOMAIN, f"{entry_id}_{PREISLADEN_MERKER_ID}")


def preis_rollen(options: dict[str, Any], merker: str | None) -> PL.PreisRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    if not merker:
        return None
    werte: dict[str, Any] = {"merker": merker}
    for opt, feld in PREISLADEN_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in PREISLADEN_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, pflicht) in PREISLADEN_ROLLEN.items():
        wert = str(options.get(opt) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    if not (werte["prognose_heute"] or werte["prognose_morgen"]):
        return None
    for feld, opt in PREISLADEN_LISTEN.items():
        werte[feld] = _liste(options.get(opt))
    return PL.PreisRollen(**werte)


def preis_einstellungen(options: dict[str, Any], sprache_code: str | None, beobachten: bool) -> PL.PreisEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in PREISLADEN_ZEITEN.items():
        wert = str(options.get(opt) or vorgabe)[:5]
        e[feld] = wert if PL.UHR.match(wert) else vorgabe
    for opt, (feld, vorgabe) in PREISLADEN_ZAHLEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) else x
    try:
        e["preis_max"] = float(options[CONF_PL_PREIS_MAX]) if options.get(CONF_PL_PREIS_MAX) not in (None, "") else None
    except (TypeError, ValueError):
        e["preis_max"] = None
    e["attribut"] = str(options.get(CONF_PL_ATTRIBUT) or "").strip() or None
    return PL.PreisEinstellungen(**e, pruefzeit=pruefzeit(options), neuer_versuch=neuer_versuch_tage(options),
                                 beobachten=beobachten, sprache=sprache(sprache_code))


class PreisladenTreiber(AusloeserTreiber):
    """Netzladen nach Strompreis: bei schwacher PV-Prognose im günstigsten Block der Nacht über Laden & Halten laden."""

    NAME = "Netzladen nach Strompreis"
    MELDUNG = "akku_preisladen"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_PREISLADEN_STUFE)

    def alte(self) -> list[str] | None:
        return []  # neu in 2.0: keine alte Automation derselben Art

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_PREISLADEN_STUFE, CONF_VOLLLADEN_PRUEFZEIT, "vl_neuer_versuch", CONF_PL_PREIS_MAX, CONF_PL_ATTRIBUT,
                *PREISLADEN_GEMEINSAM, *PREISLADEN_ROLLEN, *PREISLADEN_LISTEN.values(), *PREISLADEN_ZEITEN,
                *PREISLADEN_ZAHLEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        if self.stufe == STUFE_AUS:
            return False
        r = preis_rollen(o, merker_id(self.hass, self.entry.entry_id))
        if r is None:
            _LOGGER.warning("Netzladen nach Strompreis: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        self._kern_setzen(PL.Preisladen(r, preis_einstellungen(o, self.hass.config.language,
                                                               self.stufe == STUFE_BEOBACHTEN)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.merker) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        if self.wirksam() != STUFE_AKTIV and self.kern is not None:
            # Probelauf: der Merker still in den Schatten (Buchhaltung, kein Eingriff)
            if s.dienst == "text.set_value" and s.entity_id == self.kern.r.merker:
                self.verbund.schatten_setzen(self, s)
                return True
            # Probelauf am Blockende: den eigenen Schatten „Laden & Halten an“ still wieder aus – das echte Laden & Halten
            # beendet am „Halten bis“ selbst, eine Zeile „würde ausschalten“ wäre falsch. Ein fremder oder echter Stand
            # bleibt unberührt.
            if s.dienst == "input_boolean.turn_off" and s.entity_id == self.kern.r.halten:
                vorher = self.verbund.schatten.get(s.entity_id)
                if vorher is not None and vorher.wer is self:
                    self.verbund.schatten_setzen(self, s)
                return True
        return await super()._aufruf(s, ctx)
