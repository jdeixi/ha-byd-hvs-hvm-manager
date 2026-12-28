"""Namen der Sensoren nach dem Umzug (Z-199 im Backlog 2.0): merken, umbenannte melden, auf Wunsch zurückholen.

Der Umzug lässt die Entitäts-IDs, wie sie waren. Wählt man aber im letzten Fenster von Home Assistant („Gerät
hinzugefügt“) einen Raum oder ändert den Gerätenamen, erstellt neueres HA die Entitäts-IDs des Geräts neu
(``get_automatic_entity_ids``), ohne zu fragen: ``sensor.byd_hvs_hvm_logger_…`` → ``sensor.<raum>_byd_hvs_hvm_manager_…``.
Verlauf und Statistik ziehen mit, und die Karten finden die Sensoren über Plattform und Schlüssel. Automationen,
Vorlagen und Dashboards mit den alten Namen finden sie nicht mehr.

- **Merken:** ``umzug.py`` legt nach dem Übernehmen je Schlüssel den Namen in ``entry.data`` ab (``GEMERKT``).
- **Melden:** Heißen mindestens drei davon anders (bei weniger gemerkten: alle), entsteht ein Hinweis unter „Reparaturen“.
  Einen einzelnen Sensor benennt der Nutzer selbst um; dafür kommt keiner. Geprüft wird beim Laden und kurz nach jeder
  Umbenennung.
- **Zurückholen oder behalten:** im Hinweis (``repairs.py``). „Behalten“ löscht das Gemerkte, danach kommt nichts mehr.
  Ein Name, den inzwischen etwas anderes hat, bleibt aus.

Wer vor dieser Fassung umgezogen ist, hat nichts gemerkt: Dann passiert hier nichts.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
GEMERKT = "umzug_namen"  # in entry.data: {Schlüssel: Entitäts-ID gleich nach dem Umzug}
ISSUE = "namen_geaendert"
AB = 3  # ab so vielen umbenannten Sensoren kommt der Hinweis
WARTEN_S = 5  # HA benennt einen nach dem anderen um: erst danach zählen


@callback
def gemerkt(hass: HomeAssistant, entry: ConfigEntry, ids: list[str]) -> dict[str, str]:
    """Was der Umzug in ``entry.data`` ablegt: Schlüssel (Ende der unique_id) → Entitäts-ID."""
    reg, vorn = er.async_get(hass), f"{entry.entry_id}_"
    return {e.unique_id[len(vorn):]: e.entity_id for e in map(reg.async_get, ids) if e and e.unique_id.startswith(vorn)}


@callback
def umbenannte(hass: HomeAssistant, entry: ConfigEntry) -> list[tuple[str, str]]:
    """(heutiger Name, Name beim Umzug) je umbenanntem Sensor. Gelöschte zählen nicht."""
    alt, vorn = entry.data.get(GEMERKT), f"{entry.entry_id}_"
    if not isinstance(alt, dict) or not alt:
        return []
    jetzt = {e.unique_id[len(vorn):]: e.entity_id
             for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
             if e.platform == DOMAIN and e.unique_id.startswith(vorn)}
    return sorted((jetzt[k], eid) for k, eid in alt.items() if k in jetzt and jetzt[k] != eid)


@callback
def async_pruefen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Hinweis anlegen oder wegnehmen."""
    anders = umbenannte(hass, entry)
    if not anders or len(anders) < min(AB, len(entry.data[GEMERKT])):
        ir.async_delete_issue(hass, DOMAIN, ISSUE)
        return
    ir.async_create_issue(hass, DOMAIN, ISSUE, is_fixable=True, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                          translation_key=ISSUE, data={"entry_id": entry.entry_id})


@callback
def async_beobachten(hass: HomeAssistant, entry: ConfigEntry) -> CALLBACK_TYPE:
    """Jetzt prüfen und dann nach jeder Umbenennung. Gibt die Abmeldung zurück (der Hinweis bleibt beim Neuladen stehen)."""
    if not entry.data.get(GEMERKT):
        ir.async_delete_issue(hass, DOMAIN, ISSUE)
        return lambda: None
    timer: list[CALLBACK_TYPE] = []

    @callback
    def _faellig(_now) -> None:
        timer.clear()
        async_pruefen(hass, entry)

    @callback
    def _umbenannt(event_data) -> bool:
        return event_data.get("action") == "update" and "old_entity_id" in event_data

    @callback
    def _geaendert(_event: Event) -> None:
        if not timer:
            timer.append(async_call_later(hass, WARTEN_S, _faellig))

    ab = hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _geaendert, event_filter=_umbenannt)
    async_pruefen(hass, entry)

    @callback
    def _aus() -> None:
        ab()
        for t in timer:
            t()
        timer.clear()

    return _aus


@callback
def async_zurueckholen(hass: HomeAssistant, entry: ConfigEntry) -> list[tuple[str, str]]:
    """Alle auf den Namen beim Umzug. Gibt zurück, was nicht ging (heutiger Name, gewünschter Name)."""
    reg = er.async_get(hass)
    rest = []
    for jetzt, alt in umbenannte(hass, entry):
        try:
            reg.async_update_entity(jetzt, new_entity_id=alt)
        except ValueError as err:  # der Name ist inzwischen vergeben
            _LOGGER.warning("%s behält seinen Namen, %s ist nicht frei: %s", jetzt, alt, err)
            rest.append((jetzt, alt))
    async_pruefen(hass, entry)
    return rest


@callback
def async_behalten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Die heutigen Namen sind gewollt: nicht mehr nachfragen."""
    hass.config_entries.async_update_entry(entry, data={k: v for k, v in entry.data.items() if k != GEMERKT})
    ir.async_delete_issue(hass, DOMAIN, ISSUE)
