"""Steuer-Entitäten eines Übersetzers (Kostal, SMA): trocken (Stufe 3 des Testplans) oder mit dem Häkchen „steuern“.

Die Akku-Steuerung von 2.0 kennt nur die Entitäten von fronius_modbus: Auswahl „Speicher-Steuermodus“ und Zahlen
„Netz-Ladeleistung“ / „Netz-Entladeleistung“. Für einen anderen Wechselrichter legt 2.0 gleich gebaute Entitäten an.

**Ohne das Häkchen sind sie trocken:** Sie merken sich nur ihren Wert und schreiben ins Logbuch, was der Übersetzer an den
Wechselrichter schreiben würde (``wr_lesen.WrLesen.uebersetzen``).

- Solange die Akku-Steuerung auf eine trockene Entität zeigt, bleibt jeder Treiber bei „Nur beobachten“ (treiber.py,
  ``Treiber.wirksam``). Die Steuerung ruft sie dann nie auf, ihr Logbuch-Text nennt die Register.
- Wer sie von Hand stellt (Entwicklerwerkzeuge, Karte), bekommt dieselbe Zeile im Logbuch, wie dort auf Deutsch oder
  Englisch.
- Zustand und Attribute ändern sich nur, wenn jemand sie stellt: Eine echte Änderung lässt die beobachtenden Treiber
  den Schatten fallen lassen (treiber.py, ``Verbund._zustand``). Deshalb gibt es keinen Hörer auf den Lese-Takt und ein
  festes Höchstmaß.
- Nach einem Neustart stehen sie wieder auf „auto“ und 0 W, wie ein Wechselrichter, der nichts mehr bekommt.
- Feste Entitäts-IDs (``select.kostal_speicher_steuermodus``, ``number.kostal_netz_ladeleistung`` …): Sie enden wie bei
  fronius_modbus, so finden die Karten (Reiter „Steuerung“, Einrichtung) sie über den Namen.

**Mit dem Häkchen (Stufe 5)** zeigen sie den Stand von ``wr_steuern.WrSteuern`` und geben jeden Wunsch dorthin. Der prüft
ihn, kehrt sofort zurück oder lehnt mit Grund ab. **Auch dann gibt es hier keinen Schreib-Pfad.** Sie heißen dann ohne den
Zusatz „nur beobachten“, behalten aber Kennung und Entitäts-ID; darf 2.0 steuern, ist das Höchstmaß die Leistung, die der
Gerätetest belegt.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .entity import IdMixin, device_info
from .sprachen import logsprache, satz
from .wr_befehle import MODI

LEISTUNG_MAX_W = 10000  # fest (siehe oben); die Steuerung kappt die Leistung an „max“
OBJEKT = {"steuermodus": "speicher_steuermodus", "netz_laden": "netz_ladeleistung", "netz_entladen": "netz_entladeleistung"}


def _steuern(entry: ConfigEntry) -> Any:
    """``WrSteuern``, wenn das Häkchen „steuern“ gesetzt ist; sonst None, die Entität ist trocken."""
    s = getattr(getattr(getattr(entry, "runtime_data", None), "wr", None), "steuern", None)
    return s if getattr(s, "erlaubt", False) is True else None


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
    sp = hass.config.language
    zeile = satz(("{text} – Stufe 3, nichts geschrieben", "{text} – stage 3, nothing written"), __name__, logsprache(sp))
    async_log_entry(hass, satz(("Übersetzer", "Translator"), __name__, logsprache(sp)), zeile.format(text=text), DOMAIN,
                    entity_id)


class TrockenerSteuermodus(IdMixin, SelectEntity):
    """Wie „Speicher-Steuermodus“ von fronius_modbus (dieselben acht Werte)."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:battery-sync-outline"
    _attr_options = list(MODI)
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._steuern = _steuern(entry)
        self._attr_translation_key = f"{typ}_steuermodus" + ("_frei" if self._steuern else "")
        self._attr_unique_id = f"{entry.entry_id}_{typ}_steuermodus"
        self.entity_id = f"select.{typ}_{OBJEKT['steuermodus']}"  # Vorschlag; steht sie schon im Register, gilt die dort
        self._attr_device_info = device_info(entry)
        self._attr_current_option = "auto"

    async def async_added_to_hass(self) -> None:
        if self._steuern is not None:
            self._attr_current_option = self._steuern.modus
            self.async_on_remove(self._steuern.add_listener(self._nachsehen))

    @callback
    def _nachsehen(self) -> None:
        if self._attr_current_option != self._steuern.modus:
            self._attr_current_option = self._steuern.modus
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        if self._steuern is not None:
            await self._steuern.async_modus(option, self._context)
            return
        self._attr_current_option = option
        self.async_write_ha_state()
        _melden(self.hass, self._entry, self.entity_id, {"option": option})


class TrockeneLeistung(IdMixin, NumberEntity):
    """Wie „Netz-Ladeleistung“ / „Netz-Entladeleistung“ von fronius_modbus, in W."""

    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = LEISTUNG_MAX_W
    _attr_native_step = 100
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = NumberDeviceClass.POWER
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, typ: str, rolle: str) -> None:
        self._entry, self._rolle = entry, rolle
        self._steuern = _steuern(entry)
        self._attr_translation_key = f"{typ}_{rolle}" + ("_frei" if self._steuern else "")
        self._attr_unique_id = f"{entry.entry_id}_{typ}_{rolle}"
        self.entity_id = f"number.{typ}_{OBJEKT[rolle]}"
        self._attr_icon = "mdi:transmission-tower-import" if rolle == "netz_laden" else "mdi:transmission-tower-export"
        self._attr_device_info = device_info(entry)
        self._attr_native_value = 0.0

    def _stand(self) -> tuple[float, float]:
        """Leistung und Höchstmaß. Solange 2.0 nicht steuern darf, bleibt das Höchstmaß wie bei der trockenen Zahl: Sonst
        lehnte Home Assistant ab, ohne zu sagen, was fehlt, und die Akku-Steuerung beobachtete mit 0 W."""
        hoechstens = self._steuern.hoechstens(self._rolle) if self._steuern.frei else LEISTUNG_MAX_W
        return float(self._steuern.leistung(self._rolle)), float(hoechstens)

    async def async_added_to_hass(self) -> None:
        if self._steuern is not None:
            self._attr_native_value, self._attr_native_max_value = self._stand()
            self.async_on_remove(self._steuern.add_listener(self._nachsehen))

    @callback
    def _nachsehen(self) -> None:
        if (stand := self._stand()) != (self._attr_native_value, self._attr_native_max_value):
            self._attr_native_value, self._attr_native_max_value = stand
            self.async_write_ha_state()

    async def async_set_native_value(self, value: float) -> None:
        if self._steuern is not None:
            await self._steuern.async_leistung(self._rolle, value, self._context)
            return
        self._attr_native_value = float(value)
        self.async_write_ha_state()
        _melden(self.hass, self._entry, self.entity_id, {"value": float(value)})
