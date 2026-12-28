"""Lade-Bremse (Zellschutz) in Home Assistant (Baustein 2, Z-033 im Backlog 2.0).

Hängt den Ablauf aus lade_bremse_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Bremsen“. Gemeinsam mit der Steuerung: Akku-Modus,
Speicher-Steuermodus, Ladestand, Merker „Bremse greift ein“ (den liest die Steuerung) und die Option „auto“. Eigen: die
Sensoren der Zellen und der Akku-Leistung, die Helfer der Bremse (Stufe, Start, Freigabe, Mindestleistung, Grenze), die
PV-Ladebegrenzung des Wechselrichters, Freigabeleistung, Option „PV-Ladebegrenzung“ und ein Skript nach dem Lösen. Ab
1.53.0 liest sie Stufe und Merker der Lade-Grenze (deren Optionen) und gibt beim Lösen an sie zurück.

**Zwei Stufen:** Der Helfer „Stufe der Lade-Bremse“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Lade-Bremse an ist
(Z-031) – auch keine handgeschriebene, die die Grenze oder die Stufe der Bremse nennt.

**Wie Home Assistant (mode: queued, max: 3, seit Paket 1.74.0):** Läuft ein Lauf (Lösen dauert gut 6 s), warten bis zu zwei
weitere.

**Grenze und Merker im Probelauf** liegen im Schatten: Nur beobachtende Funktionen sehen sie, auch die Lade-Grenze. Eine
aktive liest immer die echten Helfer. Ein Rest im Helfer „Grenze“ (Stufe in der Karte „Aktiv“) verschwindet darum erst,
wenn die Lade-Bremse auch hier auf „Aktiv“ steht.
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand, tuerme
from . import lade_bremse_kern as LB
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_LADE_BREMSE_SKRIPT, CONF_LADE_BREMSE_STUFE, LADE_BREMSE_EINSTELLUNGEN, LADE_BREMSE_GEMEINSAM,
                    LADE_BREMSE_PFLICHT_GEMEINSAM, LADE_BREMSE_ROLLEN, LADE_GRENZE_ROLLEN, STEUER_OPTIONEN, STEUER_ROLLEN,
                    STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)
LADE_BREMSE_LADE_GRENZE = {"lg_stufe": "lg_stufe", "lg_merker": "lg_merker"}  # Option der Lade-Grenze → Feld


def lade_bremse_rollen(options: dict[str, Any]) -> LB.LadeBremseRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in LADE_BREMSE_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if opt in LADE_BREMSE_PFLICHT_GEMEINSAM and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe, pflicht) in LADE_BREMSE_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    # ab 1.53.0: Stufe und Merker der Lade-Grenze (fehlen sie in HA, gibt die Bremse wie vor 1.53.0 frei)
    for opt, feld in LADE_BREMSE_LADE_GRENZE.items():
        werte[feld] = str(options.get(opt) or LADE_GRENZE_ROLLEN[opt][1] or "").strip() or None
    return LB.LadeBremseRollen(**werte)


def lade_bremse_einstellungen(options: dict[str, Any], sprache_code: str | None) -> LB.LadeBremseEinstellungen:
    e = {feld: options.get(opt, vorgabe) for opt, (feld, vorgabe) in LADE_BREMSE_EINSTELLUNGEN.items()}
    try:
        freigabe = float(e["freigabe"])
    except (TypeError, ValueError):
        freigabe = float(LADE_BREMSE_EINSTELLUNGEN["lb_freigabe"][1])
    skript = str(options.get(CONF_LADE_BREMSE_SKRIPT) or "").strip() or None
    return LB.LadeBremseEinstellungen(
        freigabe=int(freigabe) if freigabe == int(freigabe) else freigabe,
        opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        opt_pv_grenze=str(e["opt_pv_grenze"] or LADE_BREMSE_EINSTELLUNGEN["lb_opt_pv"][1]),
        skript=skript, sprache=sprache(sprache_code),
        umgestellt=tuple(str(options.get(k) or STEUER_OPTIONEN[k][1]) for k in ("st_opt_laden", "st_opt_entladen")))


class LadeBremseTreiber(AusloeserTreiber):
    """Lade-Bremse: begrenzt die PV-Ladeleistung, wenn die höchste Zelle zu hoch steigt."""

    NAME = "Lade-Bremse"
    MELDUNG = "akku_lade_bremse"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_LADE_BREMSE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_lade_bremse(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_LADE_BREMSE_STUFE, CONF_LADE_BREMSE_SKRIPT, "st_opt_auto", "st_opt_laden", "st_opt_entladen",
                *LADE_BREMSE_GEMEINSAM, *LADE_BREMSE_ROLLEN, *LADE_BREMSE_EINSTELLUNGEN, *LADE_BREMSE_LADE_GRENZE)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = lade_bremse_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Lade-Bremse: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung")  # auch bei anderen IDs von byd_hvs finden (Z-163)
        self._kern_setzen(LB.LadeBremse(r, lade_bremse_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
