"""Trockene Steuer-Entitäten eines Übersetzers (bisher Kostal) – Stufe 3 des Testplans: „Nur beobachten“.

Die Akku-Steuerung von 2.0 kennt nur die Entitäten von fronius_modbus: Auswahl „Speicher-Steuermodus“ und Zahlen
„Netz-Ladeleistung“ / „Netz-Entladeleistung“. Für einen anderen Wechselrichter legt 2.0 gleich gebaute Entitäten an. In
Stufe 3 sind sie **trocken**: Sie merken sich nur ihren Wert und schreiben ins Logbuch, was der Übersetzer an den
Wechselrichter schreiben würde (``wr_lesen.WrLesen.uebersetzen``). **Hier gibt es keinen Schreib-Pfad.**

- Solange die Akku-Steuerung auf eine trockene Entität zeigt, bleibt jeder Treiber bei „Nur beobachten“ (treiber.py,
  ``Treiber.wirksam``). Die Steuerung ruft sie dann nie auf, ihr Logbuch-Text nennt die Register.
- Wer sie von Hand stellt (Entwicklerwerkzeuge, Karte), bekommt dieselbe Zeile im Logbuch.
- Zustand und Attribute ändern sich nur, wenn jemand sie stellt: Eine echte Änderung lässt die beobachtenden Treiber
  den Schatten fallen lassen (treiber.py, ``Verbund._zustand``). Deshalb gibt es keinen Hörer auf den Lese-Takt und ein
  festes Höchstmaß.
- Nach einem Neustart stehen sie wieder auf „auto“ und 0 W, wie ein Wechselrichter, der nichts mehr bekommt.
- Feste Entitäts-IDs (``select.kostal_speicher_steuermodus``, ``number.kostal_netz_ladeleistung`` …): Sie enden wie bei
  fronius_modbus, so finden die Karten (Reiter „Steuerung“, Einrichtung) sie über den Namen.
"""

from __future__ import annotations

from homeassistant.components.logbook import async_log_entry
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant

from .ablauf import sprache
from .const import DOMAIN
from .entity import device_info
from .wr_befehle import MODI

LEISTUNG_MAX_W = 10000  # fest (siehe oben); die Steuerung kappt die Leistung an „max“
OBJEKT = {"steuermodus": "speicher_steuermodus", "netz_laden": "netz_ladeleistung", "netz_entladen": "netz_entladeleistung"}


def _melden(hass: HomeAssistant, entry: ConfigEntry, entity_id: str | None, daten: dict) -> None:
    wr = entry.runtime_data.wr
    if wr is None or entity_id is None:
        return

    def zustand(eid: str) -> str | None:
        st = hass.states.get(eid)
        return st.state if st is not None else None

    text = wr.uebersetzen(entity_id, daten, zustand)
    if not text:
        return
    de = sprache(hass.config.language) == "de"
    async_log_entry(hass, "Übersetzer" if de else "Translator",
                    f"{text} – Stufe 3, nichts geschrieben" if de else f"{text} – stage 3, nothing written",
                    DOMAIN, entity_id)


class TrockenerSteuermodus(SelectEntity):
    """Wie „Speicher-Steuermodus“ von fronius_modbus (dieselben acht Werte), schreibt nie."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:battery-sync-outline"
    _attr_options = list(MODI)
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_steuermodus"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_steuermodus"
        self.entity_id = f"select.{typ}_{OBJEKT['steuermodus']}"  # Vorschlag; steht sie schon im Register, gilt die dort
        self._attr_device_info = device_info(entry)
        self._attr_current_option = "auto"

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.async_write_ha_state()
        _melden(self.hass, self._entry, self.entity_id, {"option": option})


class TrockeneLeistung(NumberEntity):
    """Wie „Netz-Ladeleistung“ / „Netz-Entladeleistung“ von fronius_modbus, in W; schreibt nie."""

    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = LEISTUNG_MAX_W
    _attr_native_step = 100
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = NumberDeviceClass.POWER
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, typ: str, rolle: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_{rolle}"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_{rolle}"
        self.entity_id = f"number.{typ}_{OBJEKT[rolle]}"
        self._attr_icon = "mdi:transmission-tower-import" if rolle == "netz_laden" else "mdi:transmission-tower-export"
        self._attr_device_info = device_info(entry)
        self._attr_native_value = 0.0

    async def async_set_native_value(self, value: float) -> None:
        self._attr_native_value = float(value)
        self.async_write_ha_state()
        _melden(self.hass, self._entry, self.entity_id, {"value": float(value)})
