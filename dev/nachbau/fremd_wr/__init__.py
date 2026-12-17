"""Nachbau eines anderen Wechselrichters für den Wegwerf-HA 2.0 (Z-064, nie in custom_components/ des Repositorys).

Zwei Geräte: „Nachbau Fremd-WR“ (Hersteller „Nachbau“) mit Notstromreserve (%), Leistung (W) und Ladestand, und
„Nachbau GW“ (Hersteller „GoodWe“) mit Notstromreserve (%). Jeder Schreibvorgang landet in der Liste des Sensors
„Fremd-WR Schreiben“ ([Schlüssel, Wert]).
Werte setzen: Aktion fremd_wr.nachbau_setzen {soc: 30.5, annehmen: false, liste_leeren: true}.
"""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

DOMAIN = "fremd_wr"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    z = hass.data.setdefault(DOMAIN, {"zahlen": {"reserve": 20, "leistung": 0, "gw_reserve": 20, "sg_reserve": 20}, "soc": 50.0,
                                      "annehmen": True, "liste": [], "entities": []})

    async def setzen(call: ServiceCall) -> None:
        if "soc" in call.data:
            z["soc"] = float(call.data["soc"])
        if "annehmen" in call.data:
            z["annehmen"] = bool(call.data["annehmen"])
        if call.data.get("liste_leeren"):
            z["liste"].clear()
        for e in z["entities"]:
            e.async_write_ha_state()

    hass.services.async_register(DOMAIN, "nachbau_setzen", setzen)
    await hass.config_entries.async_forward_entry_setups(entry, ["number", "sensor"])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data[DOMAIN]["entities"].clear()
    return await hass.config_entries.async_unload_platforms(entry, ["number", "sensor"])
