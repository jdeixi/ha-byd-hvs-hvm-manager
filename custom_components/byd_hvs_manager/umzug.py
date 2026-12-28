"""Umzug von 1.x nach 2.0 (Z-005 im Backlog 2.0): Einstellungen, Zustand und Entitäten der Begleit-Integration aus
1.x (``byd_hvs_logger``) übernehmen.

Nur aus einem **deaktivierten** 1.x-Eintrag (dann ist keine seiner Entitäten geladen), nur wenn der Nutzer es im Dialog
so wählt, und nur einmal (Marke im Eintrag). Die bewusste Ausnahme von R9 („nichts Fremdes schreiben“): 1.x ist der
Vorgänger derselben Integration.

- **Einstellungen:** Optionen des 1.x-Eintrags (Abfrage, BMS-Log, Adresse, Akku-Zähler, Tageslogs, Quellen); gleiche
  Schlüssel, gleiche Fassung 1.2.
- **Zustand:** ``.storage/byd_hvs_logger.bmslog``, ``.archiv`` und ``.modul_soc`` (Rückstand je Modul, ab 1.x 1.3.0) →
  ``byd_hvs_manager.…``. Hat 2.0 dort schon etwas (z. B. nach einem Rückweg und zweitem Umzug), gilt der
  jüngere „letzte Lauf“. Damit liest das BMS-Log nicht
  sofort, und das Tagesarchiv läuft erst zur gewohnten Zeit.
- **Entitäten:** über ``async_update_entity_platform`` (öffentlich, „für den Umzug zwischen Integrationen“). Die
  Entitäts-ID bleibt, damit auch Verlauf, Statistik, Dashboards und Automationen. Neue unique_id ``<Eintrag 2.0>_<Schlüssel>``
  (gleiche Schlüssel wie in 1.x). Vom 1.x-Gerät gelöst: Bis HA 2024.x löscht das Entfernen eines Geräts alle
  Entitäten daran, auch fremde. „Deaktiviert, weil der Eintrag deaktiviert ist“ wird aufgehoben, „vom Nutzer
  deaktiviert“ bleibt.
- **Namen merken** (Z-199, ``namen.py``): Benennt HA die Sensoren gleich danach um, bietet 2.0 die alten Namen wieder an.
- **Warnungen** (Z-038, ``altbestand.py``): im Dialog aus den Blueprint-Automationen „Zellwarnung“/„Frühwarnung“ von
  1.x als Vorgaben; die Stufe bleibt „Nur beobachten“.

**Umstieg vom alten Namen** (Z-067): 2.0 hieß bis 2.0.0b10 „Fronius Battery Manager“ (``fronius_battery_manager``). Der
Dialog schaltet den alten Eintrag aus und legt den neuen mit ``QUELLE = "2.0"`` an. Beim ersten Start kommt dann alles
mit, ohne Ausnahme von R9 (es ist dieselbe Integration):
- **Einstellungen:** die Optionen 1:1 (Stufen, Funktionen, Adresse); dazu die Vorgaben aus dem 1.x-Umzug (``VORGABEN``).
- **Zustand:** ``.storage/fronius_battery_manager.bmslog``, ``.archiv``, ``.modul_soc``, ``.warnungen``. Der Datenordner
  ``/config/byd_hvs_logger`` (Archiv, BMS-Log, Tageslogs) hängt nicht am Namen und bleibt, wie er ist.
- **Entitäten:** wie oben; die IDs bleiben (``…fronius_battery_manager_…``), damit Verlauf, Statistik, Dashboards und
  Automationen weiterlaufen. „Vom Nutzer deaktiviert“, Namen, Symbole und Räume der Entitäten bleiben.
- **Gerät:** wird mitgenommen (neue Kennung, neuer Eintrag), damit Raum, Name und Geräte-Automationen bleiben. Erst die
  Entitäten, dann das Gerät: Sonst löscht HA die Entitäten, die noch am alten Eintrag hängen.
"""

from __future__ import annotations

import inspect
import logging
from datetime import UTC, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_RESTORED
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity import entity_sources
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import namen
from .const import ALT_DOMAIN, DOMAIN, LEGACY_DOMAIN

_LOGGER = logging.getLogger(__name__)

VON = "umzug_von"  # in entry.data: entry_id des 1.x-Eintrags
ERLEDIGT = "umzug_erledigt"  # in entry.data: Ergebnis (Zahlen), gesetzt nach dem ersten Start
WARN = "umzug_warnungen"  # in entry.data: was der Dialog aus den Warn-Automationen von 1.x übernommen hat (Z-038)
VORGABEN = "umzug_vorgaben"  # in entry.data: Eingaben der alten Steuer-Automationen je Funktion, für die Dialoge (Z-038)
QUELLE = "umzug_quelle"  # in entry.data: "2.0" = vom alten Namen (Z-067); fehlt = aus 1.x
STORES = ("bmslog", "archiv", "modul_soc")
STORES_2 = ("bmslog", "archiv", "modul_soc", "warnungen")  # alles, was 2.0 bis 2.0.0b10 unter dem alten Namen speicherte


def alt_eintrag(hass: HomeAssistant) -> ConfigEntry | None:
    """Der deaktivierte 1.x-Eintrag, aus dem 2.0 übernehmen kann (sonst None)."""
    return next((e for e in hass.config_entries.async_entries(LEGACY_DOMAIN) if e.disabled_by), None)


def alt2_eintrag(hass: HomeAssistant) -> ConfigEntry | None:
    """Der Eintrag unter dem alten Namen von 2.0 (bis 2.0.0b10), ob aus- oder eingeschaltet (sonst None)."""
    return next(iter(hass.config_entries.async_entries(ALT_DOMAIN)), None)


def einstellungen(alt: ConfigEntry) -> dict[str, Any]:
    """Optionen für den neuen Eintrag: die von 1.x (ab 1.2 steht dort alles, auch die Adresse)."""
    return {**alt.data, **alt.options}


def daten2(alt: ConfigEntry) -> dict[str, Any]:
    """Was vom alten 2.0-Eintrag in ``entry.data`` mitkommt: nur die gemerkten Vorgaben, keine Umzugs-Marken."""
    return {VORGABEN: alt.data[VORGABEN]} if isinstance(alt.data.get(VORGABEN), dict) else {}


def entitaeten(hass: HomeAssistant, alt_id: str, plattform: str = LEGACY_DOMAIN) -> list[er.RegistryEntry]:
    """Die Entitäten des alten Eintrags (1.x oder alter Name), die 2.0 übernehmen kann (auch deaktivierte)."""
    return [e for e in er.async_entries_for_config_entry(er.async_get(hass), alt_id)
            if e.platform == plattform and e.unique_id.startswith(f"{alt_id}_")]


def _zuletzt(data: Any) -> datetime:
    # „last“ (BMS-Log, Tagesarchiv) oder „letzter_lauf“ (Rückstand je Modul)
    t = dt_util.parse_datetime(data.get("last") or data.get("letzter_lauf") or "") if isinstance(data, dict) else None
    return t if t is not None and t.tzinfo is not None else datetime.min.replace(tzinfo=UTC)


async def _stores(hass: HomeAssistant, quelle: str = LEGACY_DOMAIN, namen: tuple[str, ...] = STORES) -> list[str]:
    out = []
    for name in namen:
        alt = await Store(hass, 1, f"{quelle}.{name}").async_load()
        if alt is None:
            continue
        ziel: Store = Store(hass, 1, f"{DOMAIN}.{name}")
        neu = await ziel.async_load()
        if neu is not None and _zuletzt(neu) >= _zuletzt(alt):
            continue  # 2.0 hat einen gleich alten oder jüngeren Stand
        await ziel.async_save(alt)
        out.append(name)
    return out


@callback
def _entitaeten(hass: HomeAssistant, entry: ConfigEntry, alt_id: str, plattform: str = LEGACY_DOMAIN,
                geraet: str | None = None) -> tuple[list[str], list[str]]:
    reg = er.async_get(hass)
    geladen = entity_sources(hass)
    uebernommen, uebersprungen = [], []
    for e in entitaeten(hass, alt_id, plattform):
        schluessel = e.unique_id[len(alt_id) + 1:]
        neu_uid = f"{entry.entry_id}_{schluessel}"
        if reg.async_get_entity_id(e.domain, DOMAIN, neu_uid) is not None:
            uebersprungen.append(f"{e.entity_id} (2.0 hat schon eine)")
            continue
        if e.entity_id in geladen:
            uebersprungen.append(f"{e.entity_id} (läuft noch)")
            continue
        alt_zustand = hass.states.get(e.entity_id)
        if alt_zustand is not None and alt_zustand.attributes.get(ATTR_RESTORED):
            # Platzhalter „nicht verfügbar“, den HA beim Entladen von 1.x schreibt. Bis HA 2024.x hält der Umzug ihn für
            # eine laufende Entität (Prüfung über den Zustand statt über die geladenen Entitäten). HA räumt solche
            # Platzhalter selbst genauso weg (entity_registry: cleanup_restored_states).
            hass.states.async_remove(e.entity_id)
        try:
            # 1.x: vom alten Gerät lösen (siehe oben). Alter Name: am Gerät lassen, das gleich mit umzieht.
            reg.async_update_entity_platform(e.entity_id, DOMAIN, new_config_entry_id=entry.entry_id,
                                             new_unique_id=neu_uid,
                                             new_device_id=geraet if geraet and e.device_id == geraet else None)
        except (ValueError, KeyError) as err:  # geladen (sollte bei deaktiviertem 1.x nicht sein) oder schon weg
            uebersprungen.append(f"{e.entity_id} ({err})")
            continue
        if e.disabled_by is er.RegistryEntryDisabler.CONFIG_ENTRY:
            reg.async_update_entity(e.entity_id, disabled_by=None)  # ab HA 2026.x leitet HA das selbst ab; schadet nicht
        uebernommen.append(e.entity_id)
    return uebernommen, uebersprungen


def _geraet_alt(hass: HomeAssistant, alt_id: str) -> dr.DeviceEntry | None:
    """Das Gerät des alten 2.0-Eintrags (``DeviceInfo(identifiers={(DOMAIN, entry_id)})`` wie in dieser Fassung)."""
    return dr.async_get(hass).async_get_device(identifiers={(ALT_DOMAIN, alt_id)})


@callback
def _geraet_umhaengen(hass: HomeAssistant, entry: ConfigEntry, geraet: dr.DeviceEntry, alt_id: str) -> str:
    """Das alte Gerät auf den neuen Eintrag umhängen: gleiche Geräte-ID, Raum, Name und Geräte-Automationen bleiben.

    Erst nach den Entitäten aufrufen. HA ab 2026.x: ``new_config_entry_id`` (ein Gerät gehört genau einem Eintrag, der
    Zustand „deaktiviert“ folgt dem neuen Eintrag). Ältere Fassungen: Eintrag hinzufügen und den alten entfernen.
    """
    reg = dr.async_get(hass)
    if reg.async_get_device(identifiers={(DOMAIN, entry.entry_id)}) is not None:
        return "2.0 hat schon ein Gerät"
    neu: dict[str, Any] = {"new_identifiers": {(DOMAIN, entry.entry_id)}}
    if "new_config_entry_id" in inspect.signature(reg.async_update_device).parameters:
        neu["new_config_entry_id"] = entry.entry_id
    else:
        neu.update(add_config_entry_id=entry.entry_id, remove_config_entry_id=alt_id)
        if geraet.disabled_by is dr.DeviceEntryDisabler.CONFIG_ENTRY:
            neu["disabled_by"] = None  # „vom Nutzer deaktiviert“ bleibt
    try:
        reg.async_update_device(geraet.id, **neu)
    except (ValueError, KeyError, HomeAssistantError) as err:
        return f"nicht umgehängt ({err})"
    return "umgehängt"


async def _ausfuehren2(hass: HomeAssistant, entry: ConfigEntry, alt_id: str) -> tuple[dict[str, Any], list[str]]:
    """Vom alten Namen (Z-067): Zustand, Entitäten, Gerät."""
    stores = await _stores(hass, ALT_DOMAIN, STORES_2)
    geraet = _geraet_alt(hass, alt_id)
    uebernommen, uebersprungen = _entitaeten(hass, entry, alt_id, ALT_DOMAIN, geraet.id if geraet else None)
    geraet_stand = _geraet_umhaengen(hass, entry, geraet, alt_id) if geraet else "keins"
    ergebnis = {"quelle": "2.0", "entitaeten": len(uebernommen), "uebersprungen": uebersprungen, "zustand": stores,
                "geraet": geraet_stand}
    _LOGGER.info("Umstieg vom alten Namen (%s): %s Entitäten übernommen (IDs bleiben), Zustand %s, Gerät %s, "
                 "übersprungen %s", ALT_DOMAIN, len(uebernommen), stores or "–", geraet_stand, uebersprungen or "–")
    return ergebnis, uebernommen


async def async_ausfuehren(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any] | None:
    """Beim ersten Start eines übernommenen Eintrags, vor dem Laden des Zustands und vor den Plattformen."""
    alt_id = entry.data.get(VON)
    if not alt_id or entry.data.get(ERLEDIGT):
        return None
    if entry.data.get(QUELLE) == "2.0":
        ergebnis, uebernommen = await _ausfuehren2(hass, entry, alt_id)
        hass.config_entries.async_update_entry(entry, data={**entry.data, ERLEDIGT: ergebnis,
                                                            namen.GEMERKT: namen.gemerkt(hass, entry, uebernommen)})
        return ergebnis
    stores = await _stores(hass)
    uebernommen, uebersprungen = _entitaeten(hass, entry, alt_id)
    ergebnis = {"entitaeten": len(uebernommen), "uebersprungen": uebersprungen, "zustand": stores}
    _LOGGER.info("Umzug von 1.x: %s Entitäten übernommen (IDs bleiben), Zustand %s, übersprungen %s",
                 len(uebernommen), stores or "–", uebersprungen or "–")
    if warn := entry.data.get(WARN):
        _LOGGER.info("Umzug von 1.x, Warnungen: aus %s übernommen %s; %s", warn.get("gefunden") or "–",
                     warn.get("uebernommen") or "–", "; ".join(warn.get("notizen") or []) or "–")
    if gemerkt := entry.data.get(VORGABEN):
        _LOGGER.info("Umzug von 1.x, Steuerung: Eingaben gemerkt für %s (Stufen bleiben „Aus“)",
                     ", ".join(f"{art} ({len(werte)})" for art, werte in sorted(gemerkt.items())))
    hass.config_entries.async_update_entry(entry, data={**entry.data, ERLEDIGT: ergebnis,
                                                        namen.GEMERKT: namen.gemerkt(hass, entry, uebernommen)})
    return ergebnis
