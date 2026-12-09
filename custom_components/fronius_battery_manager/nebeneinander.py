"""Nebeneinander mit 1.x (Z-005 im Backlog 2.0).

Läuft die Begleit-Integration aus 1.x (``byd_hvs_logger``), startet 2.0 nicht. Beide würden sonst den Akku abfragen
(das Steuergerät nimmt meist nur eine Verbindung an) und in denselben Datenordner schreiben (Archiv, BMS-Log,
Sperrdatei). Geprüft wird nur über die öffentliche Liste der Einträge; am Eintrag von 1.x ändert 2.0 nichts (R9).

Vorläufig. Für die erste Vorabversion soll 2.0 neben 1.x „nur lesen“ können (siehe Backlog, Z-005).
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .const import LEGACY_DOMAIN


def alt_aktiv(hass: HomeAssistant) -> bool:
    """Ist die Begleit-Integration aus 1.x eingerichtet und nicht deaktiviert?"""
    return any(not e.disabled_by for e in hass.config_entries.async_entries(LEGACY_DOMAIN))
