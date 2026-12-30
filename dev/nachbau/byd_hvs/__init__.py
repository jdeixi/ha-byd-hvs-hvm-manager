"""Nachbau von byd_hvs für den Wegwerf-HA 2.0 (nie in custom_components/ des Repositorys).

Ein Akku mit 1 Turm, 2 Modulen à 16 Zellen (3300 mV), Fehler 0, Ladestand 50 %. Kennungen wie das echte byd_hvs:
byd_TESTSERIAL_<name>, Module byd_TESTSERIAL_tower<t>_module<m> mit Attribut cell_voltages.
Der Ladestand des Turms (turm_soc, mit Zehnteln) ist unbekannt, bis man ihn setzt.
Werte setzen: Aktion byd_hvs.nachbau_setzen {werte: {error_number: "5", soc: 40, ...}, zellen: {"1.1": [..16..]}}.
Akku nicht erreichbar: {weg: true} – alle Sensoren sind „nicht verfügbar“ (wie byd_hvs ab 0.9.0), bis {weg: false}.
"""

import json
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

DOMAIN = "byd_hvs"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    datei = Path(hass.config.path("nachbau_byd_hvs.json"))  # Werte überstehen einen Neustart wie beim echten Akku
    gespeichert = await hass.async_add_executor_job(lambda: json.loads(datei.read_text()) if datei.exists() else {})
    daten = hass.data.setdefault(DOMAIN, {"werte": {"towers": 1, "modules": 2, "module_cell_count": 16, "soc": 50,
                                                    "error_number": "0", "error_string": "No error", "battery_type": "HVS"},
                                          "zellen": {"1.1": [3300] * 16, "1.2": [3300] * 16}, "entities": []})
    daten["werte"].update(gespeichert.get("werte") or {})
    daten["zellen"].update(gespeichert.get("zellen") or {})

    async def setzen(call: ServiceCall) -> None:
        daten["werte"].update(call.data.get("werte") or {})
        daten["zellen"].update(call.data.get("zellen") or {})
        if "weg" in call.data:
            daten["weg"] = bool(call.data["weg"])
        inhalt = json.dumps({"werte": daten["werte"], "zellen": daten["zellen"]})
        await hass.async_add_executor_job(datei.write_text, inhalt)
        for e in daten["entities"]:
            e.async_write_ha_state()  # wie eine Abfrage: alle in einem Zug

    hass.services.async_register(DOMAIN, "nachbau_setzen", setzen)
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data[DOMAIN]["entities"].clear()
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])
