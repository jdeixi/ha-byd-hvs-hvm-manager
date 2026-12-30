"""Lade-Grenze (höchste Ladeleistung aus PV) in Home Assistant – aus 1.x (B-102), Stand a2f6ff9 (Paket 1.79.0).

Hängt den Ablauf aus lade_grenze_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Bremsen“. Eine Option je Entität: Akku-Modus,
Speicher-Steuermodus, Ladestand, Merker „Bremse greift ein“ und die Optionen „auto“ / „Entladen sperren“ kommen aus der
Steuerung; PV-Ladebegrenzung, Akku-Leistung, Stufe und Grenze der Lade-Bremse und die Option „PV-Ladebegrenzung“ aus dem
Abschnitt Lade-Bremse; die Notstrom-Sensoren leer = die von Laden & Halten. Eigen: die drei Helfer (Stufe, Werte,
Merker) und ein Skript nach dem Lösen.

**Zwei Stufen:** Der Helfer „Stufe der Lade-Grenze“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Lade-Grenze an ist
(Z-031) – auch keine handgeschriebene, die den Merker oder die Stufe der Lade-Grenze nennt.

**Wie Home Assistant (mode: single):** Läuft ein Lauf (Lösen dauert bis gut 30 s), verfallen weitere Auslöser still.
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand
from . import lade_grenze_kern as LG
from . import tuerme
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_LADE_GRENZE_SKRIPT, CONF_LADE_GRENZE_STUFE, LADE_BREMSE_EINSTELLUNGEN, LADE_BREMSE_ROLLEN,
                    LADE_GRENZE_GEMEINSAM, LADE_GRENZE_LISTEN, LADE_GRENZE_PFLICHT_BREMSE, LADE_GRENZE_PFLICHT_GEMEINSAM,
                    LADE_GRENZE_ROLLEN, LADE_GRENZE_VON_BREMSE, STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)


def _liste(wert: Any) -> tuple[str, ...]:
    if isinstance(wert, str):
        wert = [wert]
    return tuple(str(x).strip() for x in (wert or []) if str(x or "").strip())


def lade_grenze_rollen(options: dict[str, Any]) -> LG.LadeGrenzeRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in LADE_GRENZE_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if opt in LADE_GRENZE_PFLICHT_GEMEINSAM and not wert:
            return None
        werte[feld] = wert
    for opt, feld in LADE_GRENZE_VON_BREMSE.items():
        wert = str(options.get(opt) or LADE_BREMSE_ROLLEN[opt][1] or "").strip() or None
        if opt in LADE_GRENZE_PFLICHT_BREMSE and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in LADE_GRENZE_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, ersatz) in LADE_GRENZE_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return LG.LadeGrenzeRollen(**werte)


def lade_grenze_einstellungen(options: dict[str, Any], sprache_code: str | None) -> LG.LadeGrenzeEinstellungen:
    return LG.LadeGrenzeEinstellungen(
        opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        opt_pv_grenze=str(options.get("lb_opt_pv") or LADE_BREMSE_EINSTELLUNGEN["lb_opt_pv"][1]),
        opt_sperren=str(options.get("st_opt_sperren") or STEUER_OPTIONEN["st_opt_sperren"][1]),
        skript=str(options.get(CONF_LADE_GRENZE_SKRIPT) or "").strip() or None, sprache=sprache(sprache_code))


class LadeGrenzeTreiber(AusloeserTreiber):
    """Lade-Grenze: begrenzt die Ladeleistung des Akkus aus PV ab einem Ladestand (oder immer)."""

    NAME = "Lade-Grenze"
    MELDUNG = "akku_lade_grenze"
    MELDEZIEL = "lade_grenze"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_LADE_GRENZE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_lade_grenze(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_LADE_GRENZE_STUFE, CONF_LADE_GRENZE_SKRIPT, "st_opt_auto", "st_opt_sperren", "lb_opt_pv", "lh_backup",
                "lh_netzstatus", *LADE_GRENZE_GEMEINSAM, *LADE_GRENZE_VON_BREMSE, *LADE_GRENZE_ROLLEN, *LADE_GRENZE_LISTEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = tuerme.mit_tuerme(self.hass, self.entry.options)  # Türme-Sensor wie die Karte finden
        r = lade_grenze_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Lade-Grenze: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        self._kern_setzen(LG.LadeGrenze(r, lade_grenze_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
