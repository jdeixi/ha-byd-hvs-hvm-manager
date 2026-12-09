from homeassistant.components.sensor import SensorEntity

from . import DOMAIN


async def async_setup_platform(hass, config, add, discovery_info=None):
    z = hass.data[DOMAIN]
    e = Ladestand(z)
    z.entitaeten.append(e)
    add([e])


class Ladestand(SensorEntity):
    _attr_name = "Nachbau WR Ladestand"
    _attr_unique_id = "nachbau_wr_ladestand"
    _attr_native_unit_of_measurement = "%"
    _attr_should_poll = False

    def __init__(self, z) -> None:
        self.z = z

    @property
    def available(self) -> bool:
        return not self.z.weg

    @property
    def native_value(self):
        return self.z.soc
