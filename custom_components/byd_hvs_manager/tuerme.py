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

Genauso sucht 2.0 die Akku-Leistung und die Akku-Spannung (``kopf``): im Ausgleichs-Halten ab 2.0.0b21, in Lade-Bremse,
Lade-Grenze, Entlade-Bremse, Laden & Halten, Ladesperre und Kalibrierhilfe ab 2.0.0b22 (Z-163). Ohne das lasen sie bei
anderen IDs still einen Sensor, den es nicht gibt. Diese beiden kommen nur aus dem Eintrag von byd_hvs, dessen Zellwerte 2.0
nimmt (``byd_eintrag``): Bei zwei Akkus gehörte die Leistung sonst vielleicht zum anderen.
"""

from __future__ import annotations

from dataclasses import replace
import re
from typing import Any, Mapping, TypeVar

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import BYD_DOMAIN

VORGABE = "sensor.byd_towers"
ROLLEN = ("lg_tuerme", "ns_tuerme", "kh_tuerme")  # Optionen mit dieser Vorgabe (Lade-Grenze, Sanft, Kalibrierhilfe)
_UID = re.compile(r"byd_[A-Za-z0-9]*_towers")  # wie die Karte: ^byd_[A-Za-z0-9]*_towers$
LEISTUNG, SPANNUNG = "sensor.byd_power", "sensor.byd_battery_voltage"
_UID_KOPF = {LEISTUNG: re.compile(r"byd_[A-Za-z0-9]*_power"), SPANNUNG: re.compile(r"byd_[A-Za-z0-9]*_battery_voltage")}
KOPF_ROLLEN = ("lh_leistung", "lb_leistung", "eb_leistung", "kh_leistung", "kh_spannung", "sm_leistung")  # Optionen mit diesen Vorgaben
_R = TypeVar("_R")


@callback
def byd_eintrag(hass: HomeAssistant) -> str | None:
    """Der Eintrag von byd_hvs, dessen Zellwerte 2.0 nimmt: der erste, der nicht deaktiviert ist."""
    return next((e.entry_id for e in hass.config_entries.async_entries(BYD_DOMAIN) if not e.disabled_by), None)


@callback
def finden(hass: HomeAssistant, vorgabe_id: str = VORGABE, uid: re.Pattern[str] = _UID, eintrag: str | None = None) -> str | None:
    """ID des Türme-Sensors von byd_hvs (oder eines anderen Kopf-Sensors), sonst None (keiner oder nicht eindeutig).
    ``eintrag``: nur Sensoren dieses Eintrags, auch die Vorgabe selbst darf keinem anderen Eintrag von byd_hvs gehören."""
    alle = er.async_get(hass).entities
    fremd = (eintrag is not None and (v := alle.get(vorgabe_id)) is not None and v.platform == BYD_DOMAIN
             and v.config_entry_id != eintrag)
    if hass.states.get(vorgabe_id) is not None and not fremd:
        return vorgabe_id
    treffer = [e.entity_id for e in alle.values()
               if e.platform == BYD_DOMAIN and e.domain == "sensor" and not e.disabled_by
               and uid.fullmatch(str(e.unique_id or "")) and (eintrag is None or e.config_entry_id == eintrag)]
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
def kopf(hass: HomeAssistant, eid: str | None) -> str | None:
    """Akku-Leistung oder -Spannung: Steht noch die Vorgabe da und gibt es sie nicht, der gefundene Sensor von byd_hvs."""
    uid = _UID_KOPF.get(eid or "")
    if uid is None or (eintrag := byd_eintrag(hass)) is None:
        return eid
    return finden(hass, eid, uid, eintrag) or eid


@callback
def mit_kopf(hass: HomeAssistant, rollen: _R, *felder: str) -> _R:
    """Die Rollen eines Kerns; in ``felder`` steht statt der fehlenden Vorgabe der gefundene Sensor."""
    return replace(rollen, **{f: kopf(hass, getattr(rollen, f)) for f in felder})


@callback
def gezeigt(hass: HomeAssistant, werte: Mapping[str, Any]) -> dict[str, Any]:
    """Für einen Dialog: gespeicherte oder vorgeschlagene Werte. Ist es noch die Vorgabe, die es nicht gibt (ein Dialog speichert
    auch unberührte Vorschläge), steht dort der gefundene Sensor, mit dem 2.0 ohnehin rechnet."""
    return {**werte, **{opt: kopf(hass, werte[opt]) for opt in KOPF_ROLLEN if werte.get(opt)}}


@callback
def vorgabe(hass: HomeAssistant) -> str:
    """Für den Dialog und das BMS-Log: der gefundene Sensor, sonst ``sensor.byd_towers``."""
    return finden(hass) or VORGABE
