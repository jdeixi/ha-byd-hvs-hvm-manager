"""Spitzen kappen ohne Web-Zugang in Home Assistant (Z-117 im Backlog 2.0; in 1.x die Automation „Spitzen Modbus“, B-172).

Hängt den Ablauf aus spitzen_modbus_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen und
Schatten: treiber.py). Experimentell, an keinem Wechselrichter getestet. Eigene Stufe (Vorgabe „aus“) im Dialog „Spitzen kappen
ohne Web-Zugang“, dazu dort:

- **Schalter „Eingeschaltet“** (``sm_ein``): in 1.x „kd“ im Helfer „Einstellungen Lastspitzen“. Die Karte zeigt ihn mit 2.0 nicht.
  Er geht den Weg des Blueprints: Nimmt der Nutzer den Haken weg, löst der Ablauf seine Sperre („ausgeschaltet“). Ebenso die
  Stufe „Lastspitzen“ in der Karte auf „Aus“. Stellt er dagegen hier die Stufe auf „aus“, während gesperrt ist, löst niemand
  mehr: Das sagt der Hinweis „Entladen bleibt gesperrt“ (pruefung.py).
- **Vorrat** (``sm_vorrat``), in 1.x „s“ im selben Helfer.

**Zwei Stufen:** Der Helfer „Akku Lastspitzen“ von 1.x bleibt der Schalter der Karte und gilt für „Lastspitzen“ und diese Funktion
zugleich. Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation an ist (Z-031).

**Wie Home Assistant (mode: queued, max: 3).**
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import spitzen_modbus_kern as SM
from . import tuerme
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_SPITZEN_MODBUS_EIN, CONF_SPITZEN_MODBUS_SKRIPT, CONF_SPITZEN_MODBUS_STUFE, CONF_STEUER_SKRIPT,
                    ENTLADE_BREMSE_ROLLEN, LASTSPITZEN_ROLLEN, NETZZIEL_ROLLEN, SPITZEN_MODBUS_EINSTELLUNGEN, SPITZEN_MODBUS_ERSATZ,
                    SPITZEN_MODBUS_GEMEINSAM, SPITZEN_MODBUS_LISTEN, SPITZEN_MODBUS_PFLICHT_GEMEINSAM, SPITZEN_MODBUS_ROLLEN,
                    SPITZEN_MODBUS_TEXTE, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {k: v[1] for tabelle in (STEUER_ROLLEN, ENTLADE_BREMSE_ROLLEN, NETZZIEL_ROLLEN, LASTSPITZEN_ROLLEN) for k, v in tabelle.items()}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> Any:
    """Vorgabe einer eigenen Option: die gleiche Angabe einer anderen Funktion (Kalibrierhilfe, Lastspitzen), sonst die feste."""
    fest = next((tab[opt][1] for tab in (SPITZEN_MODBUS_ROLLEN, SPITZEN_MODBUS_EINSTELLUNGEN, SPITZEN_MODBUS_TEXTE) if opt in tab), None)
    return (opt in SPITZEN_MODBUS_ERSATZ and options.get(SPITZEN_MODBUS_ERSATZ[opt])) or fest


def skript(options: dict[str, Any]) -> str | None:
    """Skript nach dem Lösen; im Dialog nie gespeichert = das der Akku-Steuerung (bewusst geleert bleibt leer)."""
    wert = options[CONF_SPITZEN_MODBUS_SKRIPT] if CONF_SPITZEN_MODBUS_SKRIPT in options else options.get(CONF_STEUER_SKRIPT)
    return str(wert or "").strip() or None


def merker(options: dict[str, Any]) -> str:
    """Der Text-Helfer, in dem steht, ob die Sperre oder Begrenzung von dieser Funktion kommt."""
    return str(options.get("st_spitzen") or vorgabe_gemeinsam("st_spitzen") or "").strip()


def _liste(wert: Any) -> tuple[str, ...]:
    return tuple(str(x).strip() for x in ([wert] if isinstance(wert, str) else wert or []) if str(x or "").strip())


def spitzen_modbus_rollen(options: dict[str, Any]) -> SM.SpitzenModbusRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in SPITZEN_MODBUS_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in SPITZEN_MODBUS_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in SPITZEN_MODBUS_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, ersatz) in SPITZEN_MODBUS_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return SM.SpitzenModbusRollen(**werte)


def spitzen_modbus_einstellungen(options: dict[str, Any], sprache_code: str | None) -> SM.SpitzenModbusEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, fest) in SPITZEN_MODBUS_EINSTELLUNGEN.items():
        for wert in (options.get(opt), vorgabe_eigen(opt, options), fest):
            try:
                e[feld] = float(wert)
            except (TypeError, ValueError):
                continue
            break
    for opt, (feld, _fest) in SPITZEN_MODBUS_TEXTE.items():
        e[feld] = str(options.get(opt) or "").strip() or str(vorgabe_eigen(opt, options))
    return SM.SpitzenModbusEinstellungen(
        **e, ein=options.get(CONF_SPITZEN_MODBUS_EIN) is True, skript=skript(options), sprache=sprache(sprache_code),
        opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        opt_sperren=str(options.get("st_opt_sperren") or STEUER_OPTIONEN["st_opt_sperren"][1]))


class SpitzenModbusTreiber(AusloeserTreiber):
    """Hält unter dem Vorrat den Akku für Spitzen zurück und gibt nur so viel frei, wie über der Obergrenze liegt."""

    NAME = "Spitzen kappen ohne Web-Zugang"
    MELDUNG = "akku_spitzen_modbus"
    MELDEZIEL = "spitzen_modbus"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_SPITZEN_MODBUS_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_spitzen_modbus(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_SPITZEN_MODBUS_STUFE, CONF_SPITZEN_MODBUS_EIN, CONF_SPITZEN_MODBUS_SKRIPT, CONF_STEUER_SKRIPT, "st_opt_auto",
                "st_opt_sperren", *SPITZEN_MODBUS_GEMEINSAM, *SPITZEN_MODBUS_ROLLEN, *SPITZEN_MODBUS_ERSATZ.values(),
                *SPITZEN_MODBUS_LISTEN, *(e for _f, e in SPITZEN_MODBUS_LISTEN.values()), *SPITZEN_MODBUS_EINSTELLUNGEN,
                *SPITZEN_MODBUS_TEXTE)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = spitzen_modbus_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Spitzen kappen ohne Web-Zugang: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        self._kern_setzen(SM.SpitzenModbus(r, spitzen_modbus_einstellungen(o, self.hass.config.language)))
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
