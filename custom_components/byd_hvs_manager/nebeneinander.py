"""Nebeneinander mit 1.x (Z-005 im Backlog 2.0).

Läuft die Begleit-Integration aus 1.x (``byd_hvs_logger``), startet 2.0 nicht. Beide würden sonst den Akku abfragen
(das Steuergerät nimmt meist nur eine Verbindung an) und in denselben Datenordner schreiben (Archiv, BMS-Log,
Sperrdatei). Geprüft wird nur über die öffentliche Liste der Einträge; am Eintrag von 1.x ändert 2.0 nichts (R9).
Wird 1.x eingeschaltet, während 2.0 läuft, lädt 2.0 sich neu und bleibt dann stehen (``async_beobachten``).

Der Weg von 1.x nach 2.0: 1.x deaktivieren (nicht löschen), 2.0 hinzufügen, im Dialog „übernehmen“ (``umzug.py``).

Genauso mit 2.0 unter dem alten Namen „Fronius Battery Manager“ (``fronius_battery_manager``, bis 2.0.0b10, Z-067):
Läuft er, startet diese Fassung nicht. Den alten Eintrag schaltet nur der Dialog aus, nach Bestätigung.
"""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import repairs
from .const import ALT_DOMAIN, LEGACY_DOMAIN


def alt_aktiv(hass: HomeAssistant) -> bool:
    """Ist die Begleit-Integration aus 1.x eingerichtet und nicht deaktiviert?"""
    return any(not e.disabled_by for e in hass.config_entries.async_entries(LEGACY_DOMAIN))


def alt2_aktiv(hass: HomeAssistant) -> bool:
    """Ist 2.0 unter dem alten Namen eingerichtet und nicht deaktiviert?"""
    return any(not e.disabled_by for e in hass.config_entries.async_entries(ALT_DOMAIN))


@callback
def async_beobachten(hass: HomeAssistant, entry: ConfigEntry) -> Callable[[], None]:
    """Ändert sich ein 1.x-Eintrag (oder einer unter dem alten Namen) so, dass er läuft, wird 2.0 neu geladen."""

    @callback
    def _geaendert(change: ConfigEntryChange, geaendert: ConfigEntry) -> None:
        if change == ConfigEntryChange.REMOVED:
            if geaendert.domain == ALT_DOMAIN:  # von Hand gelöscht: Hinweis „alte Fassung entfernen“ neu prüfen
                hass.async_create_task(repairs.async_pruefen(hass))
            return
        if not ((geaendert.domain == LEGACY_DOMAIN and alt_aktiv(hass))
                or (geaendert.domain == ALT_DOMAIN and alt2_aktiv(hass))):
            return
        if entry.state is ConfigEntryState.LOADED:  # nur einmal: läuft das Neuladen schon, nicht noch einmal anstoßen
            hass.config_entries.async_schedule_reload(entry.entry_id)

    return async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _geaendert)
