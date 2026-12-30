"""Wochenbericht in Home Assistant (Baustein 5, Z-036 im Backlog 2.0).

Hängt den Ablauf aus wochenbericht_kern.py an Home Assistant (Auslöser: jeder Logbuch-Eintrag, Ladestand, letzte
Kalibrierung, Akku-Modus, Uhrzeit – über ausloeser_treiber.py; Schlange, Schreiben, Stufen und Schatten: treiber.py).
Eigene Stufe (Vorgabe „aus“) im Dialog „Wochenbericht“. Gemeinsam: Akku-Modus und Ladestand (Akku-Steuerung), der Link
(Knöpfe in Meldungen), die Nennkapazität (Vollladen, solange keine eigene). Eigen: Merker, letzte Kalibrierung, Stufen
der Automatiken, PV-Leistung, Strompreis, Wochentag und Uhrzeit.

**Einträge der eigenen Automatiken:** Ein Eintrag von 2.0 (Domain der Integration) zur Stufe einer Automatik, die gerade
nur beobachtet, bekommt die Marke ``beobachtet`` (siehe wochenbericht_kern.py). Der Treiber, der ihn schreibt, ruft das
Logbuch im selben Zug auf – seine Stufe ist beim Eintrag noch dieselbe.

**Zwei Stufen:** Die Stufe der Integration sagt, wer zählt und meldet: „Aktiv“ gilt nur, solange keine alte Automation
„Akku – Wochenbericht“ an ist (Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Probelauf („Nur beobachten“):** Der Merker geht still in den Schatten (er wird bei jedem Eintrag geschrieben); statt der
Meldung steht im Logbuch „würde melden: …“.

**Wie Home Assistant (mode: queued, max: 20).**
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context, Event, HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import altbestand
from . import wochenbericht_kern as WB
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_KNOEPFE_LINK, CONF_WOCHE_STUFE, DOMAIN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, VOLLLADEN_EINSTELLUNGEN,
                    WOCHE_GEMEINSAM, WOCHE_KAPAZITAET, WOCHE_LISTEN, WOCHE_PFLICHT_GEMEINSAM, WOCHE_ROLLEN, WOCHE_TAG,
                    WOCHE_TAG_VORGABE, WOCHE_UHRZEIT, WOCHE_UHRZEIT_VORGABE)
from .entlade_bremse import _liste
from .kalibrierhilfe import _zeit
from .sprachen import logsprache
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)

_LOG = {"de": "Akku Wochenbericht", "en": "Battery weekly report"}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option (alle aus der Akku-Steuerung)."""
    return STEUER_ROLLEN[opt][1] if opt in STEUER_ROLLEN else None


def eigene_kalibrierung(hass: HomeAssistant, entry_id: str) -> str | None:
    """Der Sensor „BMS letzte Kalibrierung“ dieser Integration (None, wenn es ihn nicht gibt)."""
    try:
        return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry_id}_letzte_kalibrierung")
    except Exception:  # noqa: BLE001 – eine Vorgabe darf nie scheitern
        return None


def vorgabe_eigen(opt: str, hass: HomeAssistant, entry_id: str) -> str | None:
    """Vorgabe einer eigenen Rolle; letzte Kalibrierung: der eigene Sensor."""
    if opt == "wb_kal":
        return eigene_kalibrierung(hass, entry_id)
    return WOCHE_ROLLEN[opt][1]


def kapazitaet(options: dict[str, Any]) -> float:
    """Nennkapazität in kWh: die eigene, sonst die des Vollladens, sonst 12,8."""
    for opt in (WOCHE_KAPAZITAET, "vl_kapazitaet"):
        try:
            x = float(options[opt])
        except (KeyError, TypeError, ValueError):
            continue
        if x > 0:
            return x
    return float(VOLLLADEN_EINSTELLUNGEN["vl_kapazitaet"][1])


def wochentag(options: dict[str, Any]) -> str:
    """Wochentag des Berichts als Text "0" … "6" (Montag = 0), wie die Eingabe des Blueprints."""
    t = str(options.get(WOCHE_TAG, WOCHE_TAG_VORGABE)).strip()
    return t if t in {str(i) for i in range(7)} else WOCHE_TAG_VORGABE


def woche_rollen(options: dict[str, Any], hass: HomeAssistant, entry_id: str) -> WB.WochenberichtRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in WOCHE_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in WOCHE_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in WOCHE_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, hass, entry_id) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, feld in WOCHE_LISTEN.items():
        liste = _liste(options.get(opt))
        if opt == "wb_stufen":
            # leer = die zwölf Helfer von 1.x; die alte Vorgabe (elf, vor 1.53.0) ebenso – die Stellen bleiben gleich
            liste = WB.STUFEN_1X if not liste or tuple(liste) == WB.STUFEN_1X_ALT else liste
        werte[feld] = liste
    return WB.WochenberichtRollen(**werte)


def woche_einstellungen(options: dict[str, Any], sprache_code: str | None) -> WB.WochenberichtEinstellungen:
    return WB.WochenberichtEinstellungen(
        kapazitaet=kapazitaet(options), tag=wochentag(options),
        uhrzeit=_zeit(options.get(WOCHE_UHRZEIT), WOCHE_UHRZEIT_VORGABE),
        link=str(options.get(CONF_KNOEPFE_LINK) or "").strip(), sprache=sprache(sprache_code))


class WochenberichtTreiber(AusloeserTreiber):
    """Wochenbericht: zählt Eingriffe, Kalibrierungen und Netzladen, meldet einmal pro Woche."""

    NAME = "Wochenbericht"
    MELDUNG = "akku_wochenbericht"
    MELDEZIEL = "woche"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_WOCHE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_wochenbericht(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_WOCHE_STUFE, CONF_KNOEPFE_LINK, "vl_kapazitaet", *WOCHE_GEMEINSAM, *WOCHE_ROLLEN, *WOCHE_LISTEN,
                WOCHE_KAPAZITAET, WOCHE_TAG, WOCHE_UHRZEIT)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = woche_rollen(o, self.hass, self.entry.entry_id)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Wochenbericht: Entitäten im Dialog unvollständig – er bleibt aus")
            return False
        self._kern_setzen(WB.Wochenbericht(r, woche_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        name = _LOG[logsprache(self.hass.config.language)]
        return (name, self.kern.r.merker) if self.kern else (name, None)

    def _ereignis_daten(self, event: Event) -> dict[str, Any]:
        daten = dict(event.data)
        if event.event_type == WB.EREIGNIS and daten.get("domain") == DOMAIN and self._beobachtend(daten.get("entity_id")):
            daten["beobachtet"] = True
        return daten

    def _beobachtend(self, entity_id: Any) -> bool:
        """Schreibt gerade eine Automatik von 2.0 ins Logbuch dieser Entität, die nur beobachtet?"""
        if not entity_id:
            return False
        for t in list(self.verbund.treiber):
            if t is self or t.kern is None:
                continue
            try:
                if t._log_ziel()[1] == entity_id:  # noqa: SLF001 – der Verbund kennt seine Treiber
                    return t.wirksam() != STUFE_AKTIV
            except Exception:  # noqa: BLE001 – im Zweifel zählt der Eintrag wie in 1.x
                _LOGGER.debug("Wochenbericht: Stufe von %s nicht lesbar", t.NAME, exc_info=True)
        return False

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        # Probelauf: der Merker still in den Schatten (Buchhaltung, kein Eingriff)
        if (self.wirksam() != STUFE_AKTIV and self.kern is not None and s.dienst == "input_text.set_value"
                and s.entity_id == self.kern.r.merker):
            self.verbund.schatten_setzen(self, s)
            return True
        return await super()._aufruf(s, ctx)
