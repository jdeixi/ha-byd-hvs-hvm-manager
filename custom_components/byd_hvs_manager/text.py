"""Merker „Netzladen nach Strompreis“ (Z-047): die erste eigene Merker-Entität von 2.0.

Die übertragenen Funktionen merken sich ihren Stand in Text-Helfern von 1.x. Die neue Funktion hat keinen Helfer und
legt auch keinen an; ihr Merker ist diese Entität. Geschrieben wird sie wie ein Helfer über ``text.set_value`` – so laufen
Schatten und „Nur beobachten“ unverändert. Versteckt, Kategorie Diagnose; der Wert übersteht einen Neustart. Die
Attribute zeigen den Plan lesbar (Beginn, Ende, Ziel, Preis, Grund).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import PREISLADEN_MERKER_ID
from .entity import IdMixin, device_info
from .preisladen_kern import merker_lesen


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([PreisladenMerker(entry)])


def _zeit(ts: Any) -> str | None:
    try:
        x = int(ts)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(x, timezone.utc).isoformat() if x > 0 else None


class PreisladenMerker(IdMixin, TextEntity, RestoreEntity):
    """Stand von „Netzladen nach Strompreis“ als JSON (schreibt nur der Ablauf)."""

    _attr_has_entity_name = True
    _attr_translation_key = "preisladen_merker"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_visible_default = False
    _attr_icon = "mdi:cash-clock"
    _attr_mode = TextMode.TEXT
    _attr_native_min = 0
    _attr_native_max = 255

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}_{PREISLADEN_MERKER_ID}"
        self._attr_device_info = device_info(entry)
        self._attr_native_value = ""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        alt = await self.async_get_last_state()
        if alt is not None and alt.state not in ("unknown", "unavailable"):
            self._attr_native_value = alt.state

    async def async_set_value(self, value: str) -> None:
        self._attr_native_value = value
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = merker_lesen(self._attr_native_value or "")
        if not m:
            return {}
        return {"status": m.get("s"), "fenster": _zeit(m.get("f")), "beginn": _zeit(m.get("a")), "ende": _zeit(m.get("e")),
                "ziel": m.get("g"), "preis": m.get("p"), "grund": m.get("w")}
