"""Knöpfe „BMS-Log jetzt lesen“, „Tagesarchiv jetzt schreiben“, „Tageslogs von heute schreiben“ und (2.0) „Test-Push“,
„Alles zurücksetzen“ (Z-046) und – nur mit Kostal oder SMA und dem Häkchen im Dialog – „Gerätetest starten/abbrechen“ und
„Gerätetest Teil 2 starten“ (Z-079), beim Kostal „Grenzen zurückstellen“ (Z-214), „Steuerung sofort beenden“ und „Steuerung
wieder freigeben“ (Stufe 5), mit einem weiteren Häkchen „Vollladen jetzt starten (dabeibleiben)“ (Z-218)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .ablauf import sprache
from .const import DOMAIN, WR_TYP_KOSTAL
from .entity import IdMixin, device_info
from .vollladen_wr_kern import text as vollladen_text


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BmsReadButton(entry), ArchivWriteButton(entry), LogsTodayButton(entry), TestPushButton(entry)])
    if entry.runtime_data.zuruecksetzen is not None:
        async_add_entities([ZuruecksetzenButton(entry)])
    wr = entry.runtime_data.wr
    if wr is not None and wr.aktiv:  # SMA bzw. Kostal nur lesen (Z-069, Z-071)
        async_add_entities([WrProbeButton(entry, wr.typ)])
    if wr is not None and wr.geraetetest is not None and wr.geraetetest.erlaubt:  # Stufe 4 (Z-079)
        async_add_entities([GeraetetestStartButton(entry, wr.typ), GeraetetestStartButton(entry, wr.typ, teil=2),
                            GeraetetestStoppButton(entry, wr.typ)])
        if wr.typ == WR_TYP_KOSTAL:
            async_add_entities([KostalGrenzenButton(entry)])
    if wr is not None and wr.steuern is not None and wr.steuern.erlaubt:  # Kostal/SMA steuern (Stufe 5)
        async_add_entities([WrSteuerungBeendenButton(entry, wr.typ), WrSteuerungFreigebenButton(entry, wr.typ)])
        if wr.steuern.voll.erlaubt:
            async_add_entities([VollladenStartButton(entry)])


class BmsReadButton(IdMixin, ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "bmslog_lesen"
    _attr_icon = "mdi:database-refresh-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_bmslog_lesen"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        bms = self._entry.runtime_data.bms
        why = bms.cannot_run()
        if why:
            raise HomeAssistantError(why)
        if bms.source == "skript":
            await bms.async_run()  # stößt nur die Aktion an – kehrt sofort zurück
            return
        # selbst lesen dauert Minuten (Pausen für byd_hvs): im Hintergrund, der Knopf kehrt sofort zurück
        self._entry.async_create_background_task(self.hass, bms.async_run(), f"{DOMAIN} BMS-Log lesen")


class ArchivWriteButton(IdMixin, ButtonEntity):
    """Fehlende Tage der letzten 9 Tage jetzt ins Tagesarchiv schreiben (selbst oder über die Aktion des Paketteils)."""

    _attr_has_entity_name = True
    _attr_translation_key = "archiv_schreiben"
    _attr_icon = "mdi:archive-arrow-down-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_archiv_schreiben"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        archiv = self._entry.runtime_data.archiv
        why = archiv.cannot_run()
        if why:
            raise HomeAssistantError(why)
        # dauert Sekunden bis eine Minute: im Hintergrund, der Knopf kehrt sofort zurück (Ergebnis im Sensor „Tagesarchiv“)
        self._entry.async_create_background_task(self.hass, archiv.async_run(), f"{DOMAIN} Tagesarchiv schreiben")


class LogsTodayButton(IdMixin, ButtonEntity):
    """Den laufenden Tag „bis jetzt“ als Dateien im Format des BYD-Loggers schreiben (der Nachtlauf ersetzt sie später
    durch den ganzen Tag). Nur verfügbar, wenn ein Ordner für die Tageslogs eingestellt ist und die Integration schreibt."""

    _attr_has_entity_name = True
    _attr_translation_key = "tageslogs_heute"
    _attr_icon = "mdi:file-clock-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_tageslogs_heute"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.archiv.add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        archiv = self._entry.runtime_data.archiv
        return bool(archiv.logs_dir) and archiv.source == "intern"

    async def async_press(self) -> None:
        # dauert Sekunden: abwarten, damit ein Fehler (Ordner fehlt, Sensoren fehlen) gleich am Knopf erscheint
        ok, result = await self._entry.runtime_data.archiv.async_logs_today()
        if not ok:
            raise HomeAssistantError(result)


class TestPushButton(IdMixin, ButtonEntity):
    """Eine Probemeldung auf demselben Weg wie die Warnungen (gewählter Dienst, sonst Meldung in HA)."""

    _attr_has_entity_name = True
    _attr_translation_key = "test_push"
    _attr_icon = "mdi:cellphone-message"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_test_push"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        await self._entry.runtime_data.warnungen.async_test()


class WrProbeButton(IdMixin, ButtonEntity):
    """Lese-Probe von SMA (Z-069) bzw. Kostal (Z-071) jetzt wiederholen. Liest nur; Ergebnis im Sensor „…-Lese-Probe“."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:clipboard-play-outline"

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_probe"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_probe_knopf"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        wr = self._entry.runtime_data.wr
        if wr.steuern is not None and (fehler := wr.steuern.probe_abgelehnt()) is not None:
            raise fehler
        await wr.async_probe()


class GeraetetestStartButton(IdMixin, ButtonEntity):
    """Gerätetest von Kostal oder SMA (Stufe 4, Z-079) starten, je Teil ein Knopf: prüft die Vorbedingungen, dann schreibt
    2.0 kurz an den Wechselrichter.
    Nur Admins; ohne Benutzer (Automation) nicht – der Tester soll dabei sein."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:play-circle-outline"
    _nur_admin, _nicht_moeglich = "geraetetest_nur_admin", "geraetetest_nicht_moeglich"

    def __init__(self, entry: ConfigEntry, typ: str, teil: int = 1) -> None:
        self._entry, self._teil = entry, teil
        self._attr_translation_key = f"{typ}_geraetetest_{'start' if teil == 1 else 'teil2'}"
        self._attr_unique_id = f"{entry.entry_id}_{self._attr_translation_key}"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        user = await self.hass.auth.async_get_user(user_id) if user_id is not None else None
        if user is None or not user.is_admin:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=self._nur_admin)
        if gruende := await self._druecken(self._entry.runtime_data.wr.geraetetest):
            sp, wr = sprache(self.hass.config.language), self._entry.runtime_data.wr
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=self._nicht_moeglich,
                                         translation_placeholders={"gruende": "; ".join(
                                             wr.geraetetest_text(g, sp, self._teil) for g in gruende)})

    async def _druecken(self, geraetetest: Any) -> list[str]:
        return await geraetetest.async_starten(teil=self._teil)


class KostalGrenzenButton(GeraetetestStartButton):
    """„Kostal-Grenzen zurückstellen“ (Z-214): Stehen 1038 oder 1040 nach einem Gerätetest auf 0, schreibt 2.0 sie einmal so,
    wie sie vorher waren. Nur Admins, wie beim Start."""

    _attr_icon = "mdi:arrow-expand-vertical"
    _nur_admin, _nicht_moeglich = "kostal_grenzen_nur_admin", "kostal_grenzen_nicht_moeglich"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry, WR_TYP_KOSTAL)
        self._attr_translation_key = "kostal_grenzen_zurueck"
        self._attr_unique_id = f"{entry.entry_id}_kostal_grenzen_zurueck"

    async def _druecken(self, geraetetest: Any) -> list[str]:
        return await geraetetest.async_grenzen_zurueck()


class GeraetetestStoppButton(IdMixin, ButtonEntity):
    """Gerätetest sofort abbrechen: 2.0 hört auf zu schreiben (danach höchstens einmal der Rückweg der Art).
    Jeder darf das, auch eine Automation."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:stop-circle-outline"

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_geraetetest_stopp"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_geraetetest_stopp"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        await self._entry.runtime_data.wr.geraetetest.async_abbrechen("knopf")


class WrSteuerungBeendenButton(IdMixin, ButtonEntity):
    """Kostal bzw. SMA: den Befehl sofort beenden und sperren, bis ein Admin wieder freigibt. Jeder darf das, auch eine
    Automation."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:stop-circle-outline"

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_steuerung_beenden"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_steuerung_beenden"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        await self._entry.runtime_data.wr.steuern.async_beenden("knopf")


class WrSteuerungFreigebenButton(IdMixin, ButtonEntity):
    """Kostal bzw. SMA: nach einer Sperre wieder steuern lassen. Nur Admins; ohne Benutzer (Automation) nicht – vorher soll
    jemand nachsehen, was war."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:lock-open-check-outline"

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_steuerung_freigeben"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_steuerung_freigeben"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        user = await self.hass.auth.async_get_user(user_id) if user_id is not None else None
        if user is None or not user.is_admin:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="wr_steuern_nur_admin")
        await self._entry.runtime_data.wr.steuern.async_freigeben()


class VollladenStartButton(IdMixin, ButtonEntity):
    """„Vollladen jetzt starten (dabeibleiben)“ (Z-218): lädt einen Kostal- oder SMA-Akku einmal bis 100 %, auch am Tag. Der
    erste Lauf, der bis zum Ende geht, wird gespeichert; erst danach darf der Wächter von selbst laden.
    Nur Admins; ohne Benutzer (Automation) nicht – es soll jemand dabei sein."""

    _attr_has_entity_name = True
    _attr_translation_key = "vollladen_start"
    _attr_icon = "mdi:battery-arrow-up-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_vollladen_start"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        user = await self.hass.auth.async_get_user(user_id) if user_id is not None else None
        if user is None or not user.is_admin:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="vollladen_nur_admin")
        if codes := self._entry.runtime_data.vollladen.von_hand(user_id):
            sp = sprache(self.hass.config.language)
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="vollladen_nicht_moeglich",
                                         translation_placeholders={"gruende": " ".join(
                                             vollladen_text(f"hindernis_{c}", sp) for c in codes)})


class ZuruecksetzenButton(IdMixin, ButtonEntity):
    """„Alles zurücksetzen“ (Z-046): beendet, was läuft, Stufen „Aktiv“ → „Aus“, Wechselrichter zurück auf Automatik.
    Bremsen und Lade-Grenze bleiben. Nur Admins (wie der Knopf der Karte von 1.x); ohne Benutzer (Automation) erlaubt.
    Der Stand steht in den Attributen."""

    _attr_has_entity_name = True
    _attr_translation_key = "zuruecksetzen"
    _attr_icon = "mdi:backup-restore"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_zuruecksetzen"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        z = self._entry.runtime_data.zuruecksetzen
        z.knopf(self.entity_id)
        self.async_on_remove(z.add_listener(self.async_write_ha_state))

    @property
    def extra_state_attributes(self) -> dict:
        return self._entry.runtime_data.zuruecksetzen.stand.als_dict()

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        if user_id is not None:
            user = await self.hass.auth.async_get_user(user_id)
            if user is None or not user.is_admin:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zuruecksetzen_nur_admin")
        self._entry.runtime_data.zuruecksetzen.starten(user_id)
