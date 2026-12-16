"""Sensoren des Nachbaus (siehe __init__.py)."""

from homeassistant.components.sensor import SensorDeviceClass as K, SensorEntity, SensorStateClass as S
from homeassistant.helpers.device_registry import DeviceInfo

DOMAIN = "fronius"
P = (K.POWER, "W", S.MEASUREMENT)
E = (K.ENERGY, "Wh", S.TOTAL_INCREASING)
# (Gerät, Schlüssel, Name, Klasse/Einheit, ab Werk an, Wert)
LISTE = [
    ("SolarNet", "power_photovoltaics", "Power photovoltaics", P, True, lambda w: w["pv"]),
    ("SolarNet", "power_grid_import", "Power grid import", P, True, lambda w: max(w["netz"], 0)),
    ("SolarNet", "power_grid_export", "Power grid export", P, True, lambda w: max(-w["netz"], 0)),
    ("SolarNet", "power_grid", "Power grid", P, False, lambda w: w["netz"]),
    ("SolarNet", "power_battery_charge", "Power battery charge", P, True, lambda w: max(-w["akku"], 0)),
    ("SolarNet", "power_battery_discharge", "Power battery discharge", P, True, lambda w: max(w["akku"], 0)),
    ("SolarNet", "power_battery", "Power battery", P, False, lambda w: w["akku"]),
    ("SolarNet", "power_load_consumed", "Power load consumed", P, True, lambda w: w["haus"]),
    ("SolarNet", "power_load", "Power load", P, False, lambda w: -w["haus"]),
    ("Gen24", "energy_total", "Total energy", E, True, lambda w: w.get("e_pv", 1000.0)),
    ("Gen24", "power_ac", "AC power", P, True, lambda w: w["haus"] - w["netz"]),
    ("Smart Meter", "energy_real_consumed", "Real energy consumed", E, True, lambda w: w.get("e_bezug", 1000.0)),
    ("Smart Meter", "energy_real_produced", "Real energy produced", E, True, lambda w: w.get("e_einsp", 1000.0)),
    ("Speicher", "state_of_charge", "State of charge", (K.BATTERY, "%", S.MEASUREMENT), True, lambda w: w["soc"]),
]


class Wert(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, z, nr, geraet, key, name, art, an, f):
        self._z, self._f = z, f
        self._attr_translation_key = key
        self._attr_name = name
        self._attr_unique_id = f"nachbau-{nr}-{geraet}-{key}"
        self._attr_device_class, self._attr_native_unit_of_measurement, self._attr_state_class = art
        self._attr_entity_registry_enabled_default = an
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{nr}-{geraet}")}, name=geraet if nr == 1 else f"{geraet} {nr}", manufacturer="Nachbau")

    @property
    def available(self):
        return not self._z["werte"]["weg"]

    @property
    def native_value(self):
        return round(self._f(self._z["werte"]), 1)


async def async_setup_entry(hass, entry, add):
    z = hass.data[DOMAIN]
    neu = [Wert(z, entry.data["nr"], *x) for x in LISTE]
    z["e"].extend(neu)
    add(neu)
