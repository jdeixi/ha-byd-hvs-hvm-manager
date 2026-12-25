"""Auswahl „BMS-Log lesen alle“ – aus, 2, 3, 6, 12 oder 24 Stunden. Ab 2.0 dazu die Stufen der Zell- und Frühwarnung und
die Stufe von „Netzladen nach Strompreis“ (Z-047; die Karte kennt die neue Funktion nicht). Mit Kostal/SMA dazu der trockene
„Speicher-Steuermodus“ des Übersetzers (Stufe 3, schreibt nie; siehe uebersetzer.py)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import BMS_CHOICES, CONF_BMS, CONF_PREISLADEN_STUFE, DOMAIN, STUFE_AUS, STUFEN
from .entity import IdMixin, device_info
from .uebersetzer import TrockenerSteuermodus
from .warnungen import FRUEH, STUFE_OPTION, ZELL


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BmsIntervalSelect(entry), WarnStufeSelect(entry, ZELL), WarnStufeSelect(entry, FRUEH),
                        PreisladenStufeSelect(entry)])
    wr = entry.runtime_data.wr
    if wr is not None and wr.aktiv and wr.art is not None and "steuermodus" in wr.art.steuer_rollen:
        async_add_entities([TrockenerSteuermodus(entry, wr.typ)])


class BmsIntervalSelect(IdMixin, SelectEntity):
    """Optionen sind Stunden als Text ("0" = aus); angezeigt werden sie übersetzt („alle 3 h“)."""

    _attr_has_entity_name = True
    _attr_translation_key = "bmslog_intervall"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:database-clock-outline"
    _attr_options = [str(h) for h in BMS_CHOICES]

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{CONF_BMS}"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.bms.add_listener(self.async_write_ha_state))

    @property
    def current_option(self) -> str:
        return str(self._entry.runtime_data.bms.hours)

    async def async_select_option(self, option: str) -> None:
        h = int(option)
        self._entry.runtime_data.bms.apply(h)
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, CONF_BMS: h})


class WarnStufeSelect(IdMixin, SelectEntity):
    """Stufe einer Warnung: aus, beobachten (rechnet mit, meldet nicht), aktiv. Gespeichert in den Optionen."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(STUFEN)

    def __init__(self, entry: ConfigEntry, art: str) -> None:
        self._entry, self._art = entry, art
        self._attr_translation_key = f"{art}_stufe"
        self._attr_unique_id = f"{entry.entry_id}_{art}_stufe"
        self._attr_device_info = device_info(entry)
        self._attr_icon = "mdi:battery-alert" if art == ZELL else "mdi:battery-clock-outline"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.warnungen.add_listener(self.async_write_ha_state))

    @property
    def current_option(self) -> str:
        return self._entry.runtime_data.warnungen.stufe(self._art)

    async def async_select_option(self, option: str) -> None:
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, STUFE_OPTION[self._art]: option})


class PreisladenStufeSelect(IdMixin, SelectEntity):
    """Stufe von „Netzladen nach Strompreis“: aus, beobachten, aktiv – dieselbe Option wie im Dialog (Vorgabe aus)."""

    _attr_has_entity_name = True
    _attr_translation_key = "preisladen_stufe"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:cash-clock"
    _attr_options = list(STUFEN)

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{CONF_PREISLADEN_STUFE}"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        async def _neu(_hass: HomeAssistant, _entry: ConfigEntry) -> None:
            self.async_write_ha_state()

        self.async_on_remove(self._entry.add_update_listener(_neu))

    @property
    def current_option(self) -> str:
        s = self._entry.options.get(CONF_PREISLADEN_STUFE, STUFE_AUS)
        return s if s in STUFEN else STUFE_AUS

    async def async_select_option(self, option: str) -> None:
        from .preisladen import merker_id, preis_rollen  # noqa: PLC0415 – nur hier gebraucht

        if option != STUFE_AUS and preis_rollen(self._entry.options, merker_id(self.hass, self._entry.entry_id)) is None:
            # ohne Preis-Sensor und Prognose bliebe die Funktion stumm aus – lieber gleich sagen, warum
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="preisladen_unvollstaendig")
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options,
                                                                          CONF_PREISLADEN_STUFE: option})
