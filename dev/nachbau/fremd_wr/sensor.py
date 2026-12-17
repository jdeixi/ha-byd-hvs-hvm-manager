from homeassistant.components.sensor import SensorEntity

from . import DOMAIN
from .number import WR


async def async_setup_entry(hass, entry, add):
    z = hass.data[DOMAIN]
    es = [Ladestand(z), Schreiben(z)]
    z["entities"].extend(es)
    add(es)


class Ladestand(SensorEntity):
    _attr_should_poll = False
    _attr_name, _attr_unique_id, _attr_device_info = "Fremd-WR Ladestand", "fremd_wr_ladestand", WR
    _attr_native_unit_of_measurement, _attr_device_class = "%", "battery"

    def __init__(self, z) -> None:
        self.z, self.entity_id = z, "sensor.fremd_wr_ladestand"

    @property
    def native_value(self):
        return self.z["soc"]


class Schreiben(SensorEntity):
    _attr_should_poll = False
    _attr_name, _attr_unique_id, _attr_device_info = "Fremd-WR Schreiben", "fremd_wr_schreiben", WR

    def __init__(self, z) -> None:
        self.z, self.entity_id = z, "sensor.fremd_wr_schreiben"

    @property
    def native_value(self):
        return len(self.z["liste"])

    @property
    def extra_state_attributes(self):
        return {"liste": list(self.z["liste"])}
