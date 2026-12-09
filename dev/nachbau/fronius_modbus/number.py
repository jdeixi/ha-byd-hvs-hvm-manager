from homeassistant.components.number import NumberEntity

from . import DOMAIN

ZAHLEN = {"netz_ladeleistung": ("Nachbau WR Netz-Ladeleistung", 0, 12800, 100, "W"),
          "netz_entladeleistung": ("Nachbau WR Netz-Entladeleistung", 0, 12800, 100, "W"),
          "notstromreserve": ("Nachbau WR Notstromreserve", 5, 100, 1, "%"),
          "pv_ladegrenze": ("Nachbau WR PV-Ladegrenze", 0, 12800, 100, "W")}


async def async_setup_platform(hass, config, add, discovery_info=None):
    z = hass.data[DOMAIN]
    es = [Zahl(z, k, *v) for k, v in ZAHLEN.items()]
    z.entitaeten.extend(es)
    add(es)


class Zahl(NumberEntity):
    _attr_should_poll = False

    def __init__(self, z, key, name, lo, hi, step, unit) -> None:
        self.z, self.key = z, key
        self._attr_name = name
        self._attr_unique_id = f"nachbau_wr_{key}"
        self._attr_native_min_value, self._attr_native_max_value, self._attr_native_step = lo, hi, step
        self._attr_native_unit_of_measurement = unit

    @property
    def available(self) -> bool:
        return not self.z.weg

    @property
    def native_value(self):
        return self.z.zahlen[self.key]

    async def async_set_native_value(self, value: float) -> None:
        self.z.schreiben(self.key, value)
        self.z.zahlen[self.key] = value
        self.async_write_ha_state()
