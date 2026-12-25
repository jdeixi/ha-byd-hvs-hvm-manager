"""Knöpfe in Push-Meldungen in Home Assistant (Baustein 5, Z-036 im Backlog 2.0).

Hängt den Ablauf aus knoepfe_kern.py an Home Assistant (Auslöser: das Ereignis ``mobile_app_notification_action`` über
ausloeser_treiber.py; Schlange, Schreiben, Stufen und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog
„Knöpfe in Meldungen“. Gemeinsam: Schalter „Laden & Halten“ (Steuerung) und „Vollladen aussetzen bis“ (Vollladen).
Eigen: die Personen, deren Benutzer die Knöpfe benutzen dürfen.

Die Knöpfe selbst hängen Vollladen und Laden & Halten an ihre Meldungen (``Meldung.knoepfe``); der Treiber gibt sie nur
an die Companion-App weiter (treiber.py, ``_melde``). Der Link in den Meldungen steht im selben Dialog.

**Zwei Stufen:** In 1.x gibt es für die Knöpfe keinen Helfer – die Automation „Akku – Knöpfe in Meldungen“ ist an oder
nicht. „Aktiv“ gilt nur, solange keine solche Automation an ist (Z-031).

**Wie Home Assistant (mode: queued, max: 5).**
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand
from . import knoepfe_kern as KN
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_KNOEPFE_PERSONEN, CONF_KNOEPFE_STUFE, KNOEPFE_GEMEINSAM, KNOEPFE_PFLICHT_GEMEINSAM, STEUER_ROLLEN,
                    STUFE_AUS, VOLLLADEN_ROLLEN)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {k: v[1] for tabelle in (STEUER_ROLLEN, VOLLLADEN_ROLLEN) for k, v in tabelle.items()}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def personen(options: dict[str, Any]) -> tuple[str, ...]:
    """Die eingetragenen Personen (``person.<…>``), Reihenfolge wie im Dialog."""
    wert = options.get(CONF_KNOEPFE_PERSONEN) or []
    if isinstance(wert, str):
        wert = [wert]
    return tuple(str(p).strip() for p in wert if str(p).strip().startswith("person."))


def knoepfe_rollen(options: dict[str, Any]) -> KN.KnoepfeRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in KNOEPFE_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in KNOEPFE_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    return KN.KnoepfeRollen(**werte, personen=personen(options))


class KnoepfeTreiber(AusloeserTreiber):
    """Knöpfe „Heute nicht“ (Vollladen) und „Jetzt beenden“ (Laden & Halten) in Push-Meldungen."""

    NAME = "Knöpfe in Meldungen"
    MELDUNG = "akku_knoepfe"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_KNOEPFE_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_knoepfe(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_KNOEPFE_STUFE, CONF_KNOEPFE_PERSONEN, *KNOEPFE_GEMEINSAM)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = knoepfe_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Knöpfe in Meldungen: Entitäten im Dialog unvollständig – sie bleiben aus")
            return False
        if not r.personen:
            _LOGGER.info("Knöpfe in Meldungen: niemand eingetragen – die Knöpfe wirken für niemanden")
        self._kern_setzen(KN.Knoepfe(r, KN.KnoepfeEinstellungen(sprache=sprache(self.hass.config.language))))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.halten) if self.kern else (self.NAME, None)
