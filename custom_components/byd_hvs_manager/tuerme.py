"""Anzahl Türme: den Sensor „Towers“ von byd_hvs finden, wie es die Karten tun (1.x B-109 B).

Lade-Grenze und Sanftes Netzladen („je Turm“) und die Kalibrierhilfe lesen die Anzahl Türme aus einer Rolle mit der
Vorgabe ``sensor.byd_towers``. Hängt byd_hvs die Seriennummer an die ID (``sensor.byd_battery_<Seriennummer>_…``),
gab es diesen Sensor nicht, und 2.0 rechnete still mit einem Turm, bis jemand den Sensor im Dialog eintrug.

Jetzt sucht 2.0 ihn wie die Karte: Plattform ``byd_hvs``, ``unique_id`` ``byd_<Seriennummer>_towers``, nicht
deaktiviert. Gibt es ``sensor.byd_towers``, bleibt es dabei. Passen mehrere Einträge (byd_hvs lässt verwaiste
``byd__…`` im Register stehen), gilt der, den byd_hvs in diesem Lauf angelegt hat; bleibt es mehrdeutig oder passt
keiner, bleibt die Vorgabe (ein Turm, wie bisher). Eine im Dialog eingetragene Rolle geht immer vor.

Die Treiber fragen beim Einhängen (nach dem Start von Home Assistant, das Register ist dann geladen). Kommt byd_hvs
erst danach dazu, gilt der gefundene Sensor nach dem nächsten Neustart oder Speichern eines Dialogs. Die gefundene ID
kann die Seriennummer enthalten: nie ins Log oder in die Diagnose schreiben.

Genauso sucht das Ausgleichs-Halten die Akku-Leistung (``leistung``, ab 2.0.0b21): Die Zellwerte der Module findet es über
das Register, ``sensor.byd_power`` gäbe es bei anderen IDs aber nicht, und die Suche nach dem Ziel sähe kein Laden.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import BYD_DOMAIN

VORGABE = "sensor.byd_towers"
ROLLEN = ("lg_tuerme", "ns_tuerme", "kh_tuerme")  # Optionen mit dieser Vorgabe (Lade-Grenze, Sanft, Kalibrierhilfe)
_UID = re.compile(r"byd_[A-Za-z0-9]*_towers")  # wie die Karte: ^byd_[A-Za-z0-9]*_towers$
LEISTUNG = "sensor.byd_power"
_UID_LEISTUNG = re.compile(r"byd_[A-Za-z0-9]*_power")


@callback
def finden(hass: HomeAssistant, vorgabe_id: str = VORGABE, uid: re.Pattern[str] = _UID) -> str | None:
    """ID des Türme-Sensors von byd_hvs (oder eines anderen Kopf-Sensors), sonst None (keiner oder nicht eindeutig)."""
    if hass.states.get(vorgabe_id) is not None:
        return vorgabe_id
    treffer = [e.entity_id for e in er.async_get(hass).entities.values()
               if e.platform == BYD_DOMAIN and e.domain == "sensor" and not e.disabled_by
               and uid.fullmatch(str(e.unique_id or ""))]
    if len(treffer) > 1:
        treffer = [eid for eid in treffer
                   if (st := hass.states.get(eid)) is not None and not st.attributes.get("restored")]
    return treffer[0] if len(treffer) == 1 else None


@callback
def mit_tuerme(hass: HomeAssistant, options: Mapping[str, Any]) -> Mapping[str, Any]:
    """Die Optionen; leere Türme-Rollen tragen den gefundenen Sensor (sonst unverändert)."""
    leer = [opt for opt in ROLLEN if not str(options.get(opt) or "").strip()]
    eid = finden(hass) if leer else None
    if not eid or eid == VORGABE:
        return options
    return {**options, **{opt: eid for opt in leer}}


@callback
def leistung(hass: HomeAssistant, eid: str | None) -> str | None:
    """Die Akku-Leistung: Steht noch die Vorgabe da und gibt es sie nicht, der gefundene Sensor von byd_hvs."""
    return finden(hass, LEISTUNG, _UID_LEISTUNG) or eid if eid == LEISTUNG else eid


@callback
def vorgabe(hass: HomeAssistant) -> str:
    """Für den Dialog und das BMS-Log: der gefundene Sensor, sonst ``sensor.byd_towers``."""
    return finden(hass) or VORGABE
