"""Sensoren des Nachbaus: Kopf-Sensoren, Fehler, Ladestand, Module mit cell_voltages."""

from homeassistant.components.sensor import SensorEntity

DOMAIN = "byd_hvs"
KOPF = ("towers", "modules", "module_cell_count", "soc", "turm_soc", "error_number", "error_string", "battery_type")
# wie beim echten byd_hvs: unique_id …_soc, Entität sensor.byd_state_of_charge (ganze Prozent); der Turm kennt Zehntel (Z-109)
EIDS = {"soc": "state_of_charge", "turm_soc": "tower_1_soc_diagnosis"}
UIDS = {"turm_soc": "hvs_soc_diagnosis_1"}


class Wert(SensorEntity):
    _attr_should_poll = False
    available = property(lambda self: not self._d.get("weg"))

    def __init__(self, daten, key):
        self._d, self._k = daten, key
        self._attr_unique_id = f"byd_TESTSERIAL_{UIDS.get(key, key)}"
        self.entity_id = f"sensor.byd_{EIDS.get(key, key)}"
        self._attr_name = f"BYD {key}"
        if key in EIDS:
            self._attr_native_unit_of_measurement, self._attr_device_class = "%", "battery"

    @property
    def native_value(self):
        return self._d["werte"].get(self._k)


class Modul(SensorEntity):
    _attr_should_poll = False
    available = property(lambda self: not self._d.get("weg"))

    def __init__(self, daten, t, m):
        self._d, self._key = daten, f"{t}.{m}"
        self._attr_unique_id = f"byd_TESTSERIAL_tower{t}_module{m}"
        self.entity_id = f"sensor.byd_tower_{t}_module_{m}"
        self._attr_name = f"BYD Tower {t} Module {m}"

    @property
    def native_value(self):
        z = self._d["zellen"].get(self._key) or []
        return min(z) if z else None

    @property
    def extra_state_attributes(self):
        return {"cell_voltages": list(self._d["zellen"].get(self._key) or [])}


async def async_setup_entry(hass, entry, add):
    daten = hass.data[DOMAIN]
    ents = [Wert(daten, k) for k in KOPF] + [Modul(daten, 1, 1), Modul(daten, 1, 2)]
    daten["entities"].extend(ents)
    add(ents)
