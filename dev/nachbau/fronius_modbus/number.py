from homeassistant.components.number import NumberEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later

from . import DOMAIN

ZAHLEN = {"netz_ladeleistung": ("Nachbau WR Netz-Ladeleistung", 0, 12800, 100, "W"),
          "netz_entladeleistung": ("Nachbau WR Netz-Entladeleistung", 0, 12800, 100, "W"),
          "notstromreserve": ("Nachbau WR Notstromreserve", 5, 100, 1, "%"),
          "pv_ladegrenze": ("Nachbau WR PV-Ladegrenze", 0, 12800, 100, "W"),
          "entladegrenze": ("Nachbau WR Entladegrenze", 0, 12800, 100, "W")}


async def async_setup_platform(hass, config, add, discovery_info=None):
    z = hass.data[DOMAIN]
    es = [Zahl(z, k, *v) for k, v in ZAHLEN.items()] + [ZielEinspeisung(z)]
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
        return not self.z.weg and (self.key != "pv_ladegrenze" or self.z.pv_da())

    @property
    def native_value(self):
        return self.z.zahlen[self.key]

    async def async_set_native_value(self, value: float) -> None:
        self.z.schreiben(self.key, value)
        sek = self.z.verzoegern.get(self.key, 0)
        if sek > 0:  # angenommen, wirkt erst nach sek Sekunden (B-085)
            @callback
            def wirken(_jetzt) -> None:  # im Event-Loop
                self.z.zahlen[self.key] = value
                self.async_write_ha_state()
            async_call_later(self.hass, sek, wirken)
            return
        self.z.zahlen[self.key] = value
        self.async_write_ha_state()


class ZielEinspeisung(NumberEntity):
    """Ziel-Einspeisung (fronius_modbus mit Web-Zugang): nur bei „manual“ lesbar, behält ihren Wert."""

    _attr_name = "Nachbau WR Ziel-Einspeisung"
    _attr_unique_id = "nachbau_wr_ziel_einspeisung"
    _attr_native_min_value, _attr_native_max_value, _attr_native_step = -1000000, 1000000, 10
    _attr_native_unit_of_measurement = "W"
    _attr_should_poll = False

    def __init__(self, z) -> None:
        self.z = z

    @property
    def available(self) -> bool:
        return not self.z.weg and self.z.optimierung == "manual" and self.z.lesbar

    @property
    def native_value(self):
        return self.z.einspeisung

    async def async_set_native_value(self, value: float) -> None:
        if self.z.ziel_verlieren > 0 and not self.z.web_fehler:  # geht still verloren (B-082)
            self.z.ziel_verlieren -= 1
            self.z.eintragen("ziel_einspeisung verloren", value)
        elif self.z.web_schreiben("ziel_einspeisung", value):
            v = float(round(float(value) / 10) * 10)  # Schritt 10 W, als Kommazahl wie fronius_modbus
            if self.z.ziel_max > 0:
                v = max(-self.z.ziel_max, min(self.z.ziel_max, v))
            self.z.einspeisung = v
        self.z.aktualisieren()
