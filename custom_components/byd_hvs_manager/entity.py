"""Gemeinsames Gerät und Entitäts-IDs für alle Entitäten der Integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.translation import async_get_cached_translations

from .const import DOMAIN, NAME


def device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=NAME,
                      manufacturer=NAME, entry_type=DeviceEntryType.SERVICE)


class IdMixin:
    """Neue Entitäts-IDs: auf einem deutschen System Deutsch wie bisher, sonst immer Englisch.

    Home Assistant bildet die ID aus dem Namen in der Sprache des Systems. Mit einer französischen Sprachdatei wäre sie
    französisch, aber Anleitungen, Hilfe im Forum und eigene Dashboards nennen feste IDs. Der angezeigte Name bleibt
    übersetzt. Vorhandene Entitäten behalten ihre ID, sie steht im Register.

    Immer die erste Basisklasse, sonst nimmt Python die Fassung von Home Assistant. Wer ``entity_id`` selbst setzt
    (Kennzahlen, Übersetzer), behält diese ID. Die englischen Texte lädt ``async_setup_entry`` vor den Plattformen.
    """

    @property
    def suggested_object_id(self) -> str | None:
        if self.hass.config.language != "de":
            en = async_get_cached_translations(self.hass, "en", "entity", DOMAIN)
            if name := en.get(f"component.{DOMAIN}.entity.{self.platform.domain}.{self.translation_key}.name"):
                return name
        return super().suggested_object_id
