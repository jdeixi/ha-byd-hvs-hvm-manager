"""Gemeinsames Gerät für alle Entitäten der Begleit-Integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DOMAIN, NAME


def device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=NAME,
                      manufacturer=NAME, entry_type=DeviceEntryType.SERVICE)
