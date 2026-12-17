from homeassistant.components.number import NumberEntity
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN

WR = DeviceInfo(identifiers={(DOMAIN, "fremd")}, name="Nachbau Fremd-WR", manufacturer="Nachbau", model="Test")
GW = DeviceInfo(identifiers={(DOMAIN, "gw")}, name="Nachbau GW", manufacturer="GoodWe", model="Test")
# IDs fest: HA 2026.12 setzt sonst den Gerätenamen davor
ZAHLEN = {"reserve": ("Fremd-WR Notstromreserve", "%", 5, 100, WR, "number.fremd_wr_notstromreserve"),
          "leistung": ("Fremd-WR Leistung", "W", 0, 10000, WR, "number.fremd_wr_leistung"),
          "gw_reserve": ("GW Notstromreserve", "%", 5, 100, GW, "number.gw_notstromreserve"),
          "sg_reserve": ("Reserve Keller", "%", 5, 100, None, "number.sungrow_backup_reserve")}  # ohne Gerät


async def async_setup_entry(hass, entry, add):
    z = hass.data[DOMAIN]
    es = [Zahl(z, k, *v) for k, v in ZAHLEN.items()]
    z["entities"].extend(es)
    add(es)


class Zahl(NumberEntity):
    _attr_should_poll = False
    _attr_native_step = 1

    def __init__(self, z, key, name, unit, lo, hi, geraet, eid) -> None:
        self.z, self.key, self.entity_id = z, key, eid
        self._attr_name, self._attr_native_unit_of_measurement = name, unit
        self._attr_native_min_value, self._attr_native_max_value = lo, hi
        self._attr_unique_id, self._attr_device_info = f"fremd_wr_{key}", geraet

    @property
    def native_value(self):
        return self.z["zahlen"][self.key]

    async def async_set_native_value(self, value: float) -> None:
        self.z["liste"].append([self.key, value])
        if self.z["annehmen"]:
            self.z["zahlen"][self.key] = value
        for e in self.z["entities"]:
            e.async_write_ha_state()
