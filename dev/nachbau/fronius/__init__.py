"""Nachbau der Fronius-Integration von Home Assistant für den Wegwerf-HA 2.0 (nur Tests, nie in einem echten HA).

Ersetzt dort die eingebaute Integration. Geräte, Übersetzungsschlüssel, Klassen und „ab Werk an/aus“ wie in
homeassistant/components/fronius/sensor.py (2024.11.3 und 2026.12.0): SolarNet (Leistungen des Hauses), Wechselrichter,
Zähler und Speicher. power_grid, power_battery und power_load sind ab Werk aus.

Aktion ``fronius.nachbau_setzen`` (alles freiwillig, Watt): pv, netz (+ = Bezug), akku (+ = Entladen), haus, soc, weg: true
"""

from homeassistant.core import HomeAssistant, ServiceCall

DOMAIN = "fronius"


async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
    z = hass.data.setdefault(DOMAIN, {"werte": {"pv": 4200.0, "netz": -1000.0, "akku": -1500.0, "haus": 1700.0, "soc": 55.5, "weg": False}, "e": []})

    async def setzen(call: ServiceCall) -> None:
        z["werte"].update(dict(call.data))
        for e in z["e"]:
            if e.hass:
                e.async_write_ha_state()

    hass.services.async_register(DOMAIN, "nachbau_setzen", setzen)
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return True


async def async_unload_entry(hass: HomeAssistant, entry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])
