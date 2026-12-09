"""Nebeneinander mit 1.x (Z-005 im Backlog 2.0).

Läuft die Begleit-Integration aus 1.x (``byd_hvs_logger``), startet 2.0 nicht. Beide würden sonst den Akku abfragen
(das Steuergerät nimmt meist nur eine Verbindung an) und in denselben Datenordner schreiben (Archiv, BMS-Log,
Sperrdatei). Geprüft wird nur über die öffentliche Liste der Einträge; am Eintrag von 1.x ändert 2.0 nichts (R9).
Wird 1.x eingeschaltet, während 2.0 läuft, lädt 2.0 sich neu und bleibt dann stehen (``async_beobachten``).

Der Weg von 1.x nach 2.0: 1.x deaktivieren (nicht löschen), 2.0 hinzufügen, im Dialog „übernehmen“ (``umzug.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import LEGACY_DOMAIN


def alt_aktiv(hass: HomeAssistant) -> bool:
    """Ist die Begleit-Integration aus 1.x eingerichtet und nicht deaktiviert?"""
    return any(not e.disabled_by for e in hass.config_entries.async_entries(LEGACY_DOMAIN))


@callback
def async_beobachten(hass: HomeAssistant, entry: ConfigEntry) -> Callable[[], None]:
    """Ändert sich ein 1.x-Eintrag so, dass er läuft (eingeschaltet, neu eingerichtet), wird 2.0 neu geladen."""

    @callback
    def _geaendert(change: ConfigEntryChange, geaendert: ConfigEntry) -> None:
        if geaendert.domain != LEGACY_DOMAIN or change == ConfigEntryChange.REMOVED or not alt_aktiv(hass):
            return
        if entry.state is ConfigEntryState.LOADED:  # nur einmal: läuft das Neuladen schon, nicht noch einmal anstoßen
            hass.config_entries.async_schedule_reload(entry.entry_id)

    return async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _geaendert)
