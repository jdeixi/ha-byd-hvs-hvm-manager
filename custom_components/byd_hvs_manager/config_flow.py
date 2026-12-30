"""Einrichtung: eine Instanz, optional gleich das Abfrageintervall. Ab 0.8.0 zeigen beide Dialoge die Prüfung
„gefunden / fehlt“ (pruefung.py) – nur gelesen, als ✓ / ✗ / – vor festen Zeilen aus den Übersetzungen.

Ab 0.9.0 fragen beide Dialoge die Adresse des Akkus ab (für das BMS-Log). Vorgeschlagen wird die, die byd_hvs
abfragt (adresse.vorschlag); gespeichert wird sie in den eigenen Einstellungen, und nur dort sieht die Integration
im Betrieb nach. Geprüft wird nur die Form – verbunden wird im Dialog nicht."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (ConfigEntry, ConfigEntryDisabler, ConfigEntryState, ConfigFlow, ConfigFlowResult,
                                          OptionsFlow)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (BooleanSelector, DateSelector, EntitySelector, EntitySelectorConfig,
                                            NumberSelector, NumberSelectorConfig, NumberSelectorMode, SelectOptionDict,
                                            SelectSelector, SelectSelectorConfig, SelectSelectorMode, TextSelector,
                                            TimeSelector)
from homeassistant.util import dt as dt_util

from . import (adresse, altbestand, aufraeumen, befehle, health, karten, nebeneinander, pruefung, tuerme, umzug, warnungen_kern,
               wr_lesen)
from . import wochenbericht_kern as _WB
from .ablauf import sprache
from . import kostal_geraetetest as _KG
from . import kostal_steuern as _KS
from . import kostal_teil2 as _K2
from . import sma_geraetetest as _SG
from . import sma_steuern as _MS
from . import sprachen
from . import steuern_kern as _SK
from . import testergebnisse as _TE
from . import vollladen_kern as _VL
from .const import (MELDEZIEL_GLEICH, MELDEZIELE, CONF_KT_BESTAETIGT, CONF_KT_ERLAUBT, CONF_KT_HOCH, CONF_KT_NETZLADEN, CONF_KT_SCHRITT, CONF_KT_UI,
                    CONF_KT_WARTEZEIT)
from .const import (CONF_SMT_BESTAETIGT, CONF_SMT_ENTLADEN, CONF_SMT_ERLAUBT, CONF_SMT_HOCH, CONF_SMT_NETZLADEN,
                    CONF_SMT_RUECKFALL, CONF_SMT_SCHRITT)
from .const import (CONF_WR_ANLAGE, CONF_WR_GERAET, CONF_WR_HOST, CONF_WR_PORT, CONF_WR_TYP, WR_GERAET_DEFAULT,
                    WR_PORT_DEFAULT,
                    WR_LESEN_TYPEN, WR_TYP_FRONIUS, WR_TYP_KOSTAL, WR_TYP_SMA, WR_TYP_SUNGROW, WR_VORGABEN, CONF_PL_ATTRIBUT, CONF_PL_PREIS_MAX, CONF_PREISLADEN_STUFE, PREISLADEN_PFLICHT_GEMEINSAM,
                    PREISLADEN_ROLLEN, PREISLADEN_ZAHLEN, PREISLADEN_ZEITEN, ARCHIV_SOURCES, BMS_CHOICES, BMS_DEFAULT, BMS_SOURCES, CONF_ARCHIV_SOURCE, CONF_BMS,
                    CONF_BMS_SOURCE, CONF_ENERGY_IN, CONF_ENERGY_OUT, CONF_ENTLADE_BREMSE_STUFE, CONF_FRUEH_STUFE,
                    CONF_HALTEN_STUFE, CONF_HOST, CONF_MODUL_TAUSCH, CONF_TAUSCH_LOESCHEN, CONF_LADESPERRE_STUFE, CONF_LADE_BREMSE_SKRIPT,
                    CONF_LADE_BREMSE_STUFE, CONF_LADE_GRENZE_SKRIPT, CONF_LADE_GRENZE_STUFE, LADE_GRENZE_LISTEN,
                    LADE_GRENZE_PFLICHT_BREMSE, LADE_GRENZE_PFLICHT_GEMEINSAM, LADE_GRENZE_ROLLEN, CONF_LOGS_DIR, CONF_NETZZIEL_STUFE, CONF_LASTSPITZEN_STUFE, CONF_RESERVE_STUFE, CONF_WINTER_STUFE, CONF_NZ_PROGNOSE_MIN, CONF_SANFT_STUFE, CONF_ZEITPLAN_STUFE, CONF_POLL, CONF_PORT, CONF_STEUER_ERLAUBT,
                    CONF_STEUER_SKRIPT, CONF_STEUER_STUFE, CONF_STEUER_ZIEL, CONF_VOLLLADEN_PRUEFZEIT,
                    ALT_DOMAIN, ALT_NAME, CONF_VOLLLADEN_STUFE, CONF_WARN_LINK, CONF_WARN_ZIEL, CONF_ZELL_STUFE, DOMAIN, ENTLADE_BREMSE_EINSTELLUNGEN, ENTLADE_BREMSE_GEMEINSAM,
                    ENTLADE_BREMSE_LISTEN, ENTLADE_BREMSE_ROLLEN, FRUEH_OPTIONEN, HALTEN_EINSTELLUNGEN, HALTEN_LISTEN,
                    HALTEN_PFLICHT_GEMEINSAM, HALTEN_ROLLEN, LADESPERRE_OPTIONEN, LADESPERRE_PFLICHT_GEMEINSAM,
                    LADESPERRE_ROLLEN, LADE_BREMSE_EINSTELLUNGEN, LADE_BREMSE_PFLICHT_GEMEINSAM, LADE_BREMSE_ROLLEN,
                    NAME, POLL_DEFAULT, POLL_MAX, POLL_MIN, PORT_DEFAULT, SANFT_EINSTELLUNGEN, SANFT_PFLICHT_GEMEINSAM, SANFT_ROLLEN, CONF_NS_JE_TURM,
                    STEUER_OPTIONEN, STEUER_ROLLEN, STUFEN, STUFE_AKTIV, STUFE_AUS, STUFE_BEOBACHTEN,
                    STUFE_DEFAULT, VOLLLADEN_EINSTELLUNGEN, VOLLLADEN_PFLICHT_GEMEINSAM, VOLLLADEN_PRUEFZEIT,
                    VOLLLADEN_ROLLEN, WARN_SEITENLEISTE, WARN_ZAHLEN, ZEITPLAN_PFLICHT_GEMEINSAM, ZEITPLAN_ROLLEN,
                    NETZZIEL_PFLICHT_GEMEINSAM, NETZZIEL_ROLLEN, NZ_PROGNOSE_MIN, LASTSPITZEN_PFLICHT_GEMEINSAM,
                    LASTSPITZEN_ROLLEN, RESERVE_EINSTELLUNGEN, RESERVE_GEMEINSAM, RESERVE_LISTEN, RESERVE_ROLLEN,
                    WINTER_EINSTELLUNGEN, WINTER_LISTEN, WINTER_PFLICHT_GEMEINSAM, WINTER_ROLLEN,
                    ZELL_OPTIONEN, CONF_KALIB_SKRIPT, CONF_KALIB_STUFE, KALIB_EINSTELLUNGEN, KALIB_PFLICHT_GEMEINSAM,
                    KALIB_ROLLEN, KALIB_TEXTE, KALIB_ZEITEN, CONF_AUSGLEICH_STUFE, AUSGLEICH_EINSTELLUNGEN,
                    AUSGLEICH_LISTEN, AUSGLEICH_PFLICHT_GEMEINSAM, AUSGLEICH_ROLLEN, AUSGLEICH_SUCHE, AUSGLEICH_ZEITEN,
                    CONF_KNOEPFE_LINK, CONF_KNOEPFE_PERSONEN, CONF_KNOEPFE_STUFE, KNOEPFE_PFLICHT_GEMEINSAM,
                    CONF_WOCHE_STUFE, WOCHE_KAPAZITAET, WOCHE_LISTEN, WOCHE_PFLICHT_GEMEINSAM, WOCHE_ROLLEN, WOCHE_TAG,
                    WOCHE_TAG_VORGABE, WOCHE_UHRZEIT, WOCHE_UHRZEIT_VORGABE,
                    CONF_SPITZEN_MODBUS_EIN, CONF_SPITZEN_MODBUS_SKRIPT, CONF_SPITZEN_MODBUS_STUFE, SPITZEN_MODBUS_EINSTELLUNGEN,
                    SPITZEN_MODBUS_ERSATZ, SPITZEN_MODBUS_LISTEN, SPITZEN_MODBUS_PFLICHT_GEMEINSAM, SPITZEN_MODBUS_ROLLEN, SPITZEN_MODBUS_TEXTE)

_LOGGER = logging.getLogger(__name__)
_ENERGY = (CONF_ENERGY_IN, CONF_ENERGY_OUT)
_KT_UI_MAX = 40  # Zeichen
_WR_STEUERN = {WR_TYP_KOSTAL: ("Kostal", _KS), WR_TYP_SMA: ("SMA", _MS)}  # Hersteller, die 2.0 steuern kann
_WR_BEFEHLE = {_SK.LADEN: ("Laden aus Netz", "Charge from grid"), _SK.ENTLADEN: ("Entladen ins Netz", "Discharge to grid"),
               _SK.ENTLADEN_SPERREN: ("Entladen sperren", "Block discharging"),
               _SK.LADEN_SPERREN: ("Laden sperren", "Block charging")}  # wie die Auswahl „Speicher-Steuermodus“


def _schema(poll: int, bms: int, akku: tuple[str | None, int], source: str | None = None, archiv: str | None = None,
            energy: dict | None = None, logs: str | None = None, tausch: str | None = None,
            loeschen: bool = False) -> vol.Schema:
    fields = {
        vol.Required(CONF_POLL, default=poll): vol.All(vol.Coerce(int), vol.Range(min=0, max=POLL_MAX)),
        # Auswahl mit Texten („aus“, „alle 3 h“): als Zahlenliste zeigte das Formular 0 = aus als leeres Feld (Z-060)
        vol.Required(CONF_BMS, default=str(bms)): SelectSelector(SelectSelectorConfig(
            options=[str(x) for x in BMS_CHOICES], translation_key=CONF_BMS, mode=SelectSelectorMode.DROPDOWN)),
    }
    if source is not None:  # nur in den Optionen: wer liest das BMS-Log
        fields[vol.Required(CONF_BMS_SOURCE, default=source)] = SelectSelector(SelectSelectorConfig(
            options=BMS_SOURCES, translation_key=CONF_BMS_SOURCE, mode=SelectSelectorMode.LIST))
    # Adresse des Akkus (ab 0.9.0): leer = keine. Nur ein Vorschlag im Feld – gespeichert wird, was abgeschickt wird.
    fields[vol.Optional(CONF_HOST, description={"suggested_value": akku[0] or ""})] = TextSelector()
    fields[vol.Required(CONF_PORT, default=akku[1])] = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))
    if archiv is not None:  # nur in den Optionen: wer schreibt das Tagesarchiv
        fields[vol.Required(CONF_ARCHIV_SOURCE, default=archiv)] = SelectSelector(SelectSelectorConfig(
            options=ARCHIV_SOURCES, translation_key=CONF_ARCHIV_SOURCE, mode=SelectSelectorMode.LIST))
    if energy is not None:  # nur in den Optionen: Akku-Energiezähler des Wechselrichters (beide oder keiner)
        for key in _ENERGY:
            fields[vol.Optional(key, description={"suggested_value": energy.get(key)})] = EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="energy"))
        # nur in den Optionen: Ordner für die Tageslogs im Format des BYD-Loggers (leer = aus)
        fields[vol.Optional(CONF_LOGS_DIR, description={"suggested_value": logs or ""})] = TextSelector()
        # nur in den Optionen (1.x 1.6.0): Tag des letzten Modul-Tauschs (leer = nie). Das Datumsfeld von HA hat nichts zum
        # Leeren – darum ein Haken dafür, sobald ein Datum drinsteht
        fields[vol.Optional(CONF_MODUL_TAUSCH, description={"suggested_value": tausch})] = DateSelector()
        if tausch:
            fields[vol.Optional(CONF_TAUSCH_LOESCHEN, default=loeschen)] = bool
    return vol.Schema(fields)


# Schwellen der Warnungen: (min, max, Schritt, Einheit) wie in den Blueprints
_ZAHLEN = WARN_ZAHLEN


def _ziele(hass, gewaehlt: str) -> list[SelectOptionDict]:
    """Wohin: Meldung in HA oder ein Dienst notify.<…> (Handys zuerst). Ein gewählter, der fehlt, bleibt in der Liste."""
    dienste = [d for d in hass.services.async_services().get("notify", {}) if d not in ("notify", "send_message", "persistent_notification")]
    dienste.sort(key=lambda d: (not d.startswith("mobile_app_"), d))
    if gewaehlt and gewaehlt != WARN_SEITENLEISTE and gewaehlt not in dienste:
        dienste.insert(0, gewaehlt)
    return [SelectOptionDict(value=WARN_SEITENLEISTE, label=WARN_SEITENLEISTE)] + [
        SelectOptionDict(value=d, label=f"notify.{d}") for d in dienste]


def _meldeziel_schema(hass, o: dict[str, Any], alte: dict[str, str]) -> vol.Schema:
    """Menü „Meldungen“ (Z-114). ``alte``: Ziele der alten Automationen – vorgeschlagen nur, solange hier noch nie gespeichert
    wurde und das Ziel ein anderes ist als das der Akku-Steuerung."""
    haupt = str(o.get(CONF_STEUER_ZIEL) or WARN_SEITENLEISTE)
    felder = {}
    for opt in MELDEZIELE.values():
        wert = str(o.get(opt) or "")
        if not wert:
            wert = alte[opt] if alte.get(opt, haupt) != haupt else MELDEZIEL_GLEICH
        felder[vol.Required(opt, default=wert)] = SelectSelector(SelectSelectorConfig(
            options=[SelectOptionDict(value=MELDEZIEL_GLEICH, label=MELDEZIEL_GLEICH),
                     *_ziele(hass, "" if wert == MELDEZIEL_GLEICH else wert)],
            translation_key="meldeziel", mode=SelectSelectorMode.DROPDOWN))
    return vol.Schema(felder)


def _warn_schema(hass, o: dict[str, Any]) -> vol.Schema:
    ze, fe = warnungen_kern.ZellEinstellungen(), warnungen_kern.FruehEinstellungen()

    def zahl(opt: str, feld: str, vorgabe_von) -> tuple:
        lo, hi, step, unit = _ZAHLEN[opt]
        return (vol.Required(opt, default=o.get(opt, getattr(vorgabe_von, feld))),
                NumberSelector(NumberSelectorConfig(min=lo, max=hi, step=step, unit_of_measurement=unit, mode=NumberSelectorMode.BOX)))

    zell = dict(zahl(opt, feld, ze) for opt, feld in ZELL_OPTIONEN.items())
    frueh = {}
    for opt, feld in FRUEH_OPTIONEN.items():
        if opt == "frueh_zeit":
            frueh[vol.Required(opt, default=o.get(opt, fe.check_time))] = TimeSelector()
        else:
            k, v = zahl(opt, feld, fe)
            frueh[k] = v
    stufe = SelectSelector(SelectSelectorConfig(options=list(STUFEN), translation_key="stufe", mode=SelectSelectorMode.LIST))
    ziel = str(o.get(CONF_WARN_ZIEL) or WARN_SEITENLEISTE)
    return vol.Schema({
        vol.Required(CONF_ZELL_STUFE, default=o.get(CONF_ZELL_STUFE, STUFE_DEFAULT)): stufe,
        vol.Required(CONF_FRUEH_STUFE, default=o.get(CONF_FRUEH_STUFE, STUFE_DEFAULT)): stufe,
        vol.Required(CONF_WARN_ZIEL, default=ziel): SelectSelector(SelectSelectorConfig(
            options=_ziele(hass, ziel), translation_key=CONF_WARN_ZIEL, mode=SelectSelectorMode.DROPDOWN)),
        vol.Optional(CONF_WARN_LINK, description={"suggested_value": o.get(CONF_WARN_LINK, "")}): TextSelector(),
        vol.Required("zellwarnung"): section(vol.Schema(zell), {"collapsed": True}),
        vol.Required("fruehwarnung"): section(vol.Schema(frueh), {"collapsed": True}),
    })


# Akku-Steuerung (Baustein 1): welche Entität in welchem Abschnitt, mit welchem Filter. Gibt es die trockenen Entitäten
# eines Übersetzers von 2.0 (Kostal/SMA; uebersetzer.py), bietet die Auswahl nur sie an.
_ST_WR = {"st_steuermodus": ("select", "fronius_modbus"), "st_netz_laden": ("number", "fronius_modbus"),
          "st_netz_entladen": ("number", "fronius_modbus"), "st_soc": ("sensor", None)}
_ST_ROLLE = {opt: r for r, opt in wr_lesen.ROLLE_OPTION.items()}  # st_steuermodus → steuermodus …


def _trockene(hass, entry: ConfigEntry) -> dict[str, str]:
    """Option (st_steuermodus …) → trockene Steuer-Entität des gewählten Übersetzers (leer ohne)."""
    wr = getattr(getattr(entry, "runtime_data", None), "wr", None)
    ents = wr.steuer_entitaeten() if wr is not None else {}
    return {wr_lesen.ROLLE_OPTION[r]: eid for r, eid in ents.items()}


def _steuer_eigene(hass, entry: ConfigEntry, neu: dict[str, Any]) -> tuple[str | None, bool]:
    """Prüft die Steuer-Entitäten aus 2.0: (Fehler oder None, zeigt auf eine trockene). Erlaubt sind von 2.0 nur die
    trockenen Entitäten des gewählten Übersetzers in ihrer Rolle (nicht etwa „BMS-Log lesen“ oder die Abfrage)."""
    reg = er.async_get(hass)
    trocken = False
    for opt in _ST_ROLLE:
        eid = str(neu.get(opt) or "")
        e = reg.async_get(eid) if eid else None
        if e is None or e.platform != DOMAIN:
            continue
        if not str(e.unique_id).endswith(f"_{_ST_ROLLE[opt]}") or not wr_lesen.ist_uebersetzer(e.unique_id) \
                or e.config_entry_id != entry.entry_id:
            return "steuer_fremd", trocken
        trocken = True
    return None, trocken


def _alle_eigen(hass, entry: ConfigEntry, neu: dict[str, Any]) -> bool:
    """Zeigen alle drei Steuer-Entitäten auf die von 2.0? Nur dann schreibt die Akku-Steuerung."""
    eigene = _trockene(hass, entry)
    return all(eigene.get(opt) and neu.get(opt) == eigene[opt] for opt in _ST_ROLLE)


def _nur_beobachten(data: dict[str, Any]) -> None:
    """Eine gespeicherte Stufe „Aktiv“ der Akku-Steuerung soll nicht von allein zu echtem Steuern werden."""
    if data.get(CONF_STEUER_STUFE) == STUFE_AKTIV:
        data[CONF_STEUER_STUFE] = STUFE_BEOBACHTEN


_ST_HELFER = {"st_modus": "input_select", "st_leistung": "input_number", "st_ziel": "input_number", "st_dauer": "input_number",
              "st_ende": "input_datetime", "st_halten": "input_boolean", "st_merker": "input_boolean", "st_bremse": "input_boolean",
              "st_handbetrieb": "input_datetime", "st_spitzen": "input_text"}


def _steuer_schema(hass, o: dict[str, Any], vorgaben: dict[str, Any], trockene: dict[str, str] | None = None) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Akku-Steuerung“, sonst Vorgabe des Blueprints.
    ``trockene``: vorgeschlagen, wenn nichts eingetragen ist (Übersetzer, Stufe 3)."""
    trockene = trockene or {}

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    def entitaet(opt: str, domain: str, integration: str | None = None, vorgabe: Any = None) -> tuple:
        if vorgabe:  # trockene Entität des Übersetzers: nur sie (nicht „BMS-Log lesen“ oder die Abfrage von 2.0)
            cfg = EntitySelectorConfig(domain=domain, include_entities=[vorgabe])
        elif integration:
            cfg = EntitySelectorConfig(domain=domain, integration=integration)
        else:
            cfg = EntitySelectorConfig(domain=domain)
        return (vol.Optional(opt, description={"suggested_value": wert(opt, vorgabe or STEUER_ROLLEN[opt][1])}),
                EntitySelector(cfg))

    wr = dict(entitaet(opt, dom, integ, trockene.get(opt)) for opt, (dom, integ) in _ST_WR.items())
    helfer = dict(entitaet(opt, dom) for opt, dom in _ST_HELFER.items())
    erweitert = {vol.Required(opt, default=str(wert(opt, vorgabe))): TextSelector() for opt, (_f, vorgabe) in STEUER_OPTIONEN.items()}
    erweitert[vol.Optional(CONF_STEUER_ERLAUBT, description={"suggested_value": wert(CONF_STEUER_ERLAUBT, "")})] = TextSelector()
    # Leeres Skript ohne Vorschlag: sonst schickt die Oberfläche "" zurück und der EntitySelector lehnt ab (400, „Entity
    # is neither a valid entity ID …“) – „Akku-Steuerung“ ließ sich dann in der Oberfläche nicht speichern
    skript = wert(CONF_STEUER_SKRIPT, "")
    erweitert[vol.Optional(CONF_STEUER_SKRIPT, description={"suggested_value": skript} if skript else None)] = \
        EntitySelector(EntitySelectorConfig(domain="script"))
    ziel = str(wert(CONF_STEUER_ZIEL, WARN_SEITENLEISTE))
    return vol.Schema({
        vol.Required(CONF_STEUER_STUFE, default=o.get(CONF_STEUER_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required(CONF_STEUER_ZIEL, default=ziel): SelectSelector(SelectSelectorConfig(
            options=_ziele(hass, ziel), translation_key=CONF_WARN_ZIEL, mode=SelectSelectorMode.DROPDOWN)),
        vol.Required("wechselrichter"): section(vol.Schema(wr), {"collapsed": False}),
        vol.Required("helfer"): section(vol.Schema(helfer), {"collapsed": True}),
        vol.Required("erweitert"): section(vol.Schema(erweitert), {"collapsed": True}),
    })


# Laden & Halten (Baustein 1): eigene Entitäten; die gemeinsamen (Akku-Modus, Ziel, Ladestand, Schalter …) stehen im
# Dialog „Akku-Steuerung“
_LH_ENT = {"lh_reserve": ("number", "fronius_modbus"), "lh_bis": ("input_datetime", None), "lh_vorher": ("input_number", None),
           "lh_ladesperre": ("input_boolean", None), "lh_werte": ("input_text", None), "lh_leistung": ("sensor", None)}
_LH_LISTEN = {"lh_backup": "binary_sensor", "lh_netzstatus": "sensor"}
# Ladesperre (Baustein 2): eigener Abschnitt im selben Dialog, eigene Stufe
_LS_ENT = {"ls_merker": "input_boolean", "ls_ziel_vorher": "input_number"}


def _gemeinsam_vorgabe(opt: str) -> str | None:
    """Vorgabe einer Entität, die die Ladesperre mit der Steuerung oder mit Laden & Halten teilt."""
    return STEUER_ROLLEN[opt][1] if opt in STEUER_ROLLEN else HALTEN_ROLLEN[opt][1]


def _halten_schema(o: dict[str, Any], vorgaben: dict[str, Any], alte_ls: list[str] | None = None) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Laden & Halten“, sonst Vorgabe des Blueprints.
    ``alte_ls``: eingeschaltete alte Ladesperren. Steht die eigene dann noch auf „Aus“, ist ihr Abschnitt aufgeklappt –
    sonst übersieht man ihre Stufe beim Umzug (Z-200)."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    def entitaet(opt: str, domain: str, integration: str | None) -> tuple:
        cfg = EntitySelectorConfig(domain=domain, integration=integration) if integration else EntitySelectorConfig(domain=domain)
        return vol.Optional(opt, description={"suggested_value": wert(opt, HALTEN_ROLLEN[opt][1])}), EntitySelector(cfg)

    ent = dict(entitaet(opt, dom, integ) for opt, (dom, integ) in _LH_ENT.items())
    notstrom = {vol.Optional(opt, default=list(wert(opt, []) or [])): EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
                for opt, dom in _LH_LISTEN.items()}
    e = {opt: wert(opt, vorgabe) for opt, (_f, vorgabe) in HALTEN_EINSTELLUNGEN.items()}
    erweitert = {
        vol.Required("lh_netzladen", default=bool(e["lh_netzladen"])): BooleanSelector(),
        vol.Required("lh_sperre", default=bool(e["lh_sperre"])): BooleanSelector(),
        vol.Required("lh_max_tage", default=e["lh_max_tage"]): NumberSelector(NumberSelectorConfig(
            min=1, max=14, step=1, unit_of_measurement="d", mode=NumberSelectorMode.BOX)),
        vol.Required("lh_reserve_max", default=e["lh_reserve_max"]): NumberSelector(NumberSelectorConfig(
            min=50, max=100, step=1, unit_of_measurement="%", mode=NumberSelectorMode.BOX)),
        vol.Required("lh_vorzeichen", default=str(e["lh_vorzeichen"])): SelectSelector(SelectSelectorConfig(
            options=["discharge", "charge"], translation_key="lh_vorzeichen", mode=SelectSelectorMode.DROPDOWN)),
    }
    ls = {vol.Required(CONF_LADESPERRE_STUFE, default=o.get(CONF_LADESPERRE_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
        options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST))}
    for opt, dom in _LS_ENT.items():
        ls[vol.Optional(opt, description={"suggested_value": wert(opt, LADESPERRE_ROLLEN[opt][1])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom))
    for opt, vorgabe in LADESPERRE_OPTIONEN.items():
        ls[vol.Required(opt, default=str(wert(opt, vorgabe)))] = TextSelector()
    return vol.Schema({
        vol.Required(CONF_HALTEN_STUFE, default=o.get(CONF_HALTEN_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": False}),
        vol.Required("notstrom"): section(vol.Schema(notstrom), {"collapsed": True}),
        vol.Required("erweitert"): section(vol.Schema(erweitert), {"collapsed": True}),
        vol.Required("ladesperre"): section(vol.Schema(ls), {
            "collapsed": not alte_ls or o.get(CONF_LADESPERRE_STUFE, STUFE_AUS) != STUFE_AUS}),
    })


# Lade-Bremse (Baustein 2): Dialog „Bremsen“, eigener Abschnitt, eigene Stufe
_LB_ENT = {"lb_pv_grenze": ("number", "fronius_modbus"), "lb_zelle_max": ("sensor", None), "lb_leistung": ("sensor", None),
           "lb_zelle_nr": ("sensor", None), "lb_zellen": ("sensor", None), "lb_stufe": ("input_select", None),
           "lb_start": ("input_number", None), "lb_frei": ("input_number", None), "lb_mindest": ("input_number", None),
           "lb_grenze": ("input_number", None)}


# Entlade-Bremse (Baustein 2): Dialog „Bremsen“, zweiter Abschnitt, eigene Stufe
_EB_ENT = {"eb_zelle_min": ("sensor", None), "eb_leistung": ("sensor", None), "eb_reserve": ("number", "fronius_modbus"),
           "eb_zelle_nr": ("sensor", None), "eb_zellen": ("sensor", None), "eb_leer": ("sensor", None),
           "eb_stufe": ("input_select", None), "eb_eingriff": ("input_boolean", None), "eb_merker": ("input_text", None),
           "eb_werte": ("input_text", None), "eb_kalib": ("input_boolean", None)}
_EB_LISTEN = {"eb_backup": "binary_sensor", "eb_netzstatus": "sensor"}
_EB_ZAHLEN = {"eb_schwelle": (2.9, 3.2, 0.01, "V"), "eb_max_soc": (5, 50, 1, "%"), "eb_ausnahme_tage": (0, 90, 1, "d")}  # Einheit nie None (sonst ungültig: 400)

# Lade-Grenze (aus 1.x 1.53.0): Dialog „Bremsen“, dritter Abschnitt, eigene Stufe. PV-Ladebegrenzung, Akku-Leistung, Stufe und
# Grenze der Bremse und die Option „PV-Ladebegrenzung“ stehen im Abschnitt Lade-Bremse (eine Option je Entität).
_LG_ENT = {"lg_stufe": "input_select", "lg_werte": "input_text", "lg_merker": "input_text", "lg_tuerme": "sensor"}
_LG_LISTEN = {"lg_backup": "binary_sensor", "lg_netzstatus": "sensor"}


def bremsen_vorgaben(lb_eigen: dict[str, Any], lg_eigen: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(Vorgaben Lade-Bremse, Vorgaben Lade-Grenze) für den Dialog „Bremsen“ aus den Vorgaben der beiden alten
    Automationen. Eine Option je Entität: PV-Ladebegrenzung, Akku-Leistung, Stufe und Grenze der Bremse aus der alten
    Lade-Grenze, wenn die alte Lade-Bremse sie nicht nennt; Stufe und Merker der Lade-Grenze aus der alten Lade-Bremse,
    wenn die alte Lade-Grenze sie nicht nennt. Nennen beide denselben Wert, gilt der der eigenen Funktion."""
    vorgaben = {**{k: v for k, v in lg_eigen.items() if k.startswith("lb_")},
                **{k: v for k, v in lb_eigen.items() if not k.startswith("lg_")}}
    vorgaben_lg = {**{k: v for k, v in lb_eigen.items() if k.startswith("lg_")},
                   **{k: v for k, v in lg_eigen.items() if not k.startswith("lb_")}}
    return vorgaben, vorgaben_lg


def _bremsen_schema(o: dict[str, Any], vorgaben: dict[str, Any], vorgaben_eb: dict[str, Any] | None = None,
                    vorgaben_lg: dict[str, Any] | None = None) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation (aus dem Blueprint), sonst Vorgabe."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    eb_vorgaben = vorgaben_eb or {}

    def wert_eb(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, eb_vorgaben.get(opt, vorgabe))

    lb: dict[Any, Any] = {vol.Required(CONF_LADE_BREMSE_STUFE, default=o.get(CONF_LADE_BREMSE_STUFE, STUFE_AUS)): SelectSelector(
        SelectSelectorConfig(options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST))}
    for opt, (dom, integ) in _LB_ENT.items():
        cfg = EntitySelectorConfig(domain=dom, integration=integ) if integ else EntitySelectorConfig(domain=dom)
        lb[vol.Optional(opt, description={"suggested_value": wert(opt, LADE_BREMSE_ROLLEN[opt][1])})] = EntitySelector(cfg)
    e = {opt: wert(opt, vorgabe) for opt, (_f, vorgabe) in LADE_BREMSE_EINSTELLUNGEN.items()}
    lb[vol.Required("lb_freigabe", default=e["lb_freigabe"])] = NumberSelector(NumberSelectorConfig(
        min=0, max=30000, step=100, unit_of_measurement="W", mode=NumberSelectorMode.BOX))
    lb[vol.Required("lb_opt_pv", default=str(e["lb_opt_pv"]))] = TextSelector()
    lb[vol.Optional(CONF_LADE_BREMSE_SKRIPT, description={"suggested_value": wert(CONF_LADE_BREMSE_SKRIPT)})] = \
        EntitySelector(EntitySelectorConfig(domain="script"))
    eb: dict[Any, Any] = {vol.Required(CONF_ENTLADE_BREMSE_STUFE, default=o.get(CONF_ENTLADE_BREMSE_STUFE, STUFE_AUS)):
                          SelectSelector(SelectSelectorConfig(options=list(STUFEN), translation_key="steuer_stufe",
                                                              mode=SelectSelectorMode.LIST))}
    for opt, (dom, integ) in _EB_ENT.items():
        cfg = EntitySelectorConfig(domain=dom, integration=integ) if integ else EntitySelectorConfig(domain=dom)
        vorgabe = o.get("lh_reserve") if opt == "eb_reserve" else ENTLADE_BREMSE_ROLLEN[opt][1]
        eb[vol.Optional(opt, description={"suggested_value": wert_eb(opt, vorgabe)})] = EntitySelector(cfg)
    for opt, dom in _EB_LISTEN.items():
        ersatz = ENTLADE_BREMSE_LISTEN[opt][1]
        eb[vol.Optional(opt, description={"suggested_value": wert_eb(opt, o.get(ersatz) or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    for opt, (lo, hi, schritt, einheit) in _EB_ZAHLEN.items():
        eb[vol.Required(opt, default=wert_eb(opt, ENTLADE_BREMSE_EINSTELLUNGEN[opt][1]))] = NumberSelector(NumberSelectorConfig(
            min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
    lg_vorgaben = vorgaben_lg or {}

    def wert_lg(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, lg_vorgaben.get(opt, vorgabe))

    lg: dict[Any, Any] = {vol.Required(CONF_LADE_GRENZE_STUFE, default=o.get(CONF_LADE_GRENZE_STUFE, STUFE_AUS)): SelectSelector(
        SelectSelectorConfig(options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST))}
    for opt, dom in _LG_ENT.items():
        lg[vol.Optional(opt, description={"suggested_value": wert_lg(opt, LADE_GRENZE_ROLLEN[opt][1])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom))
    for opt, dom in _LG_LISTEN.items():
        ersatz = LADE_GRENZE_LISTEN[opt][1]
        lg[vol.Optional(opt, description={"suggested_value": wert_lg(opt, o.get(ersatz) or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    lg[vol.Optional(CONF_LADE_GRENZE_SKRIPT, description={"suggested_value": wert_lg(CONF_LADE_GRENZE_SKRIPT)})] = \
        EntitySelector(EntitySelectorConfig(domain="script"))
    return vol.Schema({vol.Required("lade_bremse"): section(vol.Schema(lb), {"collapsed": False}),
                       vol.Required("entlade_bremse"): section(vol.Schema(eb), {"collapsed": False}),
                       vol.Required("lade_grenze"): section(vol.Schema(lg), {"collapsed": False})})


# Vollladen-Wächter (Baustein 2): eigener Dialog, eigene Stufe
_VL_ENT = {"vl_soc": "sensor", "vl_zelle_max": "sensor", "vl_stufe": "input_select", "vl_tage": "input_number", "vl_zuletzt": "input_datetime",
           "vl_eingriff": "input_boolean", "vl_merker": "input_text", "vl_sanft": "input_select", "vl_werte": "input_text",
           "vl_aussetzen": "input_datetime"}
_VL_ZAHLEN = {"vl_ladeleistung": (300, 12800, 100, "W"), "vl_hoechstdauer": (1, 12, 0.5, "h"),
              "vl_end_spannung": (3.35, 3.6, 0.005, "V"), "vl_endleistung": (100, 5000, 100, "W"),
              "vl_abbruch": (3.5, 3.75, 0.005, "V"), "vl_neuer_versuch": (1, 14, 1, "d"), "vl_ankuendigen": (0, 12, 0.5, "h"),
              "vl_voll_soc": (95, 100, 0.5, "%"), "vl_kapazitaet": (2, 100, 0.1, "kWh")}


# Sanftes Netzladen (Baustein 3): eigener Dialog, eigene Stufe
_NS_ENT = {"ns_zelle_max": "sensor", "ns_zelle_nr": "sensor", "ns_zellen": "sensor", "ns_stufe": "input_select",
           "ns_merker": "input_text", "ns_werte": "input_text", "ns_tuerme": "sensor"}
_NS_ZAHLEN = {"ns_stufe1_spannung": (3.35, 3.5, 0.005, "V"), "ns_stufe1_leistung": (100, 12800, 50, "W"),
              "ns_stufe2_spannung": (3.35, 3.55, 0.005, "V"), "ns_stufe2_leistung": (100, 12800, 50, "W"),
              "ns_hinweis": (0, 180, 5, "min")}


def _sanft_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Sanftes Netzladen“ (aus dem Blueprint), sonst Vorgabe."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    zahlen: dict[Any, Any] = {vol.Required(opt, default=wert(opt, SANFT_EINSTELLUNGEN[opt][1])): NumberSelector(NumberSelectorConfig(
        min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
        for opt, (lo, hi, schritt, einheit) in _NS_ZAHLEN.items()}
    zahlen[vol.Required(CONF_NS_JE_TURM, default=wert(CONF_NS_JE_TURM, False) is True)] = BooleanSelector()
    ent = {vol.Optional(opt, description={"suggested_value": wert(opt, SANFT_ROLLEN[opt][1])}):
           EntitySelector(EntitySelectorConfig(domain=dom)) for opt, dom in _NS_ENT.items()}
    return vol.Schema({
        vol.Required(CONF_SANFT_STUFE, default=o.get(CONF_SANFT_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("einstellungen"): section(vol.Schema(zahlen), {"collapsed": False}),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": True}),
    })


# Zeitplan (Baustein 3): eigener Dialog, eigene Stufe; nur die eigenen Helfer (alles andere aus den anderen Dialogen)
_ZP_ENT = {"zp_stufe": "input_select", "zp_plan": "input_text", "zp_merker": "input_text"}


def _zeitplan_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Zeitplan“ (aus dem Blueprint), sonst Vorgabe."""
    ent = {vol.Optional(opt, description={"suggested_value": o.get(opt, vorgaben.get(opt, ZEITPLAN_ROLLEN[opt][1]))}):
           EntitySelector(EntitySelectorConfig(domain=dom)) for opt, dom in _ZP_ENT.items()}
    return vol.Schema({
        vol.Required(CONF_ZEITPLAN_STUFE, default=o.get(CONF_ZEITPLAN_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": True}),
    })


# Netzziel – Spitzen kappen und Einspeisen (Baustein 3): eigener Dialog, eigene Stufe
_NZ_WR = {"nz_optimierung": "select", "nz_einspeisung": "number"}
_NZ_ENT = {"nz_stufe_k": "input_select", "nz_werte_k": "input_text", "nz_stufe_f": "input_select", "nz_werte_f": "input_text",
           "nz_merker": "input_text"}


def _netzziel_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Spitzen kappen und Einspeisen“, sonst Vorgabe."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    wr = {vol.Optional(opt, description={"suggested_value": wert(opt)}): EntitySelector(EntitySelectorConfig(
          domain=dom, integration="fronius_modbus")) for opt, dom in _NZ_WR.items()}
    ent = {vol.Optional(opt, description={"suggested_value": wert(opt, NETZZIEL_ROLLEN[opt][1])}):
           EntitySelector(EntitySelectorConfig(domain=dom)) for opt, dom in _NZ_ENT.items()}
    sonne = {vol.Optional("nz_prognose", description={"suggested_value": wert("nz_prognose")}):
             EntitySelector(EntitySelectorConfig(domain="sensor")),
             vol.Required(CONF_NZ_PROGNOSE_MIN, default=wert(CONF_NZ_PROGNOSE_MIN, NZ_PROGNOSE_MIN)): NumberSelector(
                 NumberSelectorConfig(min=0, max=200, step=1, unit_of_measurement="kWh", mode=NumberSelectorMode.BOX))}
    return vol.Schema({
        vol.Required(CONF_NETZZIEL_STUFE, default=o.get(CONF_NETZZIEL_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("wechselrichter"): section(vol.Schema(wr), {"collapsed": False}),
        vol.Required("sonne"): section(vol.Schema(sonne), {"collapsed": True}),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": True}),
    })


# Lastspitzen – Monatsspitze und Netzladen begrenzen (Baustein 4): eigener Dialog, eigene Stufe
_SP_NETZ = {"sp_zaehler": "energy", "sp_netzleistung": "power"}
_SP_ENT = {"sp_monate": "input_text", "sp_merker": "input_text"}


def _lastspitzen_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Lastspitzen“, sonst Vorgabe."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    netz = {vol.Optional(opt, description={"suggested_value": wert(opt)}): EntitySelector(EntitySelectorConfig(
            domain="sensor", device_class=art)) for opt, art in _SP_NETZ.items()}
    ent = {vol.Optional(opt, description={"suggested_value": wert(opt, LASTSPITZEN_ROLLEN[opt][1])}):
           EntitySelector(EntitySelectorConfig(domain=dom)) for opt, dom in _SP_ENT.items()}
    return vol.Schema({
        vol.Required(CONF_LASTSPITZEN_STUFE, default=o.get(CONF_LASTSPITZEN_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("netz"): section(vol.Schema(netz), {"collapsed": False}),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": True}),
    })



# Reserve nachführen (Baustein 4): eigener Dialog, eigene Stufe. Notstromreserve: jede Zahl (Z-064, wie 1.x), außer
# fronius_modbus nur in % und nur mit Warnung (siehe reserve.py)
CONF_RN_ANDERER_WR = "rn_anderer_wr"
_RN_ENT = {"rn_reserve": ("number", None), "rn_soc": ("sensor", None), "rn_stufe": ("input_select", None),
           "rn_start": ("input_number", None), "rn_untergrenze": ("input_number", None), "rn_merker": ("input_text", None),
           "rn_werte": ("input_text", None)}
_RN_LISTEN = {"rn_backup": "binary_sensor", "rn_netzstatus": "sensor"}
_RN_ZAHLEN = {"rn_abstand": (1, 1.5, 0.5, "%"), "rn_bestaetigung": (0, 60, 5, "min"), "rn_reserve_max": (50, 100, 1, "%")}


def _reserve_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Reserve nachführen“, sonst Vorgabe. Notstromreserve,
    Ladestand und Notstrom-Sensoren leer: die von Laden & Halten bzw. der Steuerung."""
    from .reserve import vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    ent: dict[Any, Any] = {}
    for opt, (dom, integ) in _RN_ENT.items():
        cfg = EntitySelectorConfig(domain=dom, integration=integ) if integ else EntitySelectorConfig(domain=dom)
        ent[vol.Optional(opt, description={"suggested_value": wert(opt, vorgabe_eigen(opt, o))})] = EntitySelector(cfg)
    notstrom: dict[Any, Any] = {}
    for opt, dom in _RN_LISTEN.items():
        ersatz = RESERVE_LISTEN[opt][1]
        notstrom[vol.Optional(opt, description={"suggested_value": wert(opt, o.get(ersatz) or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    einst: dict[Any, Any] = {}
    for opt, (lo, hi, schritt, einheit) in _RN_ZAHLEN.items():
        einst[vol.Required(opt, default=wert(opt, RESERVE_EINSTELLUNGEN[opt][1]))] = NumberSelector(NumberSelectorConfig(
            min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
    return vol.Schema({
        vol.Required(CONF_RESERVE_STUFE, default=o.get(CONF_RESERVE_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": False}),
        vol.Required(CONF_RN_ANDERER_WR, default=bool(o.get(CONF_RN_ANDERER_WR, False))): BooleanSelector(),
        vol.Required("notstrom"): section(vol.Schema(notstrom), {"collapsed": True}),
        vol.Required("einstellungen"): section(vol.Schema(einst), {"collapsed": True}),
    })


# Winter-Schonung (Baustein 4): eigener Dialog, eigene Stufe
_WS_ENT = {"ws_zelle_min": ("sensor", None), "ws_soc": ("sensor", None), "ws_reserve": ("number", "fronius_modbus"),
           "ws_stufe": ("input_select", None), "ws_merker": ("input_text", None), "ws_werte": ("input_text", None)}
_WS_LISTEN = {"ws_backup": "binary_sensor", "ws_netzstatus": "sensor"}
_WS_ZAHLEN = {"ws_spannung": (2.9, 3.2, 0.01, "V"), "ws_max_soc": (3, 15, 1, "%"), "ws_stunden": (1, 48, 1, "h"),
              "ws_ziel": (10, 30, 1, "%"), "ws_halten": (2, 72, 1, "h")}


def _winter_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Winter-Schonung“, sonst Vorgabe. Tiefste Zelle,
    Ladestand, Notstromreserve und Notstrom-Sensoren leer: die der Entlade-Bremse, der Steuerung bzw. von Laden & Halten."""
    from .winter_schonung import vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    ent: dict[Any, Any] = {}
    for opt, (dom, integ) in _WS_ENT.items():
        cfg = EntitySelectorConfig(domain=dom, integration=integ) if integ else EntitySelectorConfig(domain=dom)
        ent[vol.Optional(opt, description={"suggested_value": wert(opt, vorgabe_eigen(opt, o))})] = EntitySelector(cfg)
    notstrom: dict[Any, Any] = {}
    for opt, dom in _WS_LISTEN.items():
        ersatz = WINTER_LISTEN[opt][1]
        notstrom[vol.Optional(opt, description={"suggested_value": wert(opt, o.get(ersatz) or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    einst: dict[Any, Any] = {}
    for opt, (lo, hi, schritt, einheit) in _WS_ZAHLEN.items():
        einst[vol.Required(opt, default=wert(opt, WINTER_EINSTELLUNGEN[opt][1]))] = NumberSelector(NumberSelectorConfig(
            min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
    return vol.Schema({
        vol.Required(CONF_WINTER_STUFE, default=o.get(CONF_WINTER_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": False}),
        vol.Required("notstrom"): section(vol.Schema(notstrom), {"collapsed": True}),
        vol.Required("einstellungen"): section(vol.Schema(einst), {"collapsed": True}),
    })


# Netzladen nach Strompreis (Z-047, neu in 2.0): eigener Dialog, eigene Stufe, keine Helfer (Merker = eigene Entität)
_PL_ZAHLEN = {"pl_stunden": (0.25, 12, 0.25, "h"), "pl_ziel": (10, 100, 5, "%"), "pl_prognose_max": (0, 500, 0.5, "kWh"),
              "pl_abstand": (0, 90, 1, "%")}


def _preisladen_schema(o: dict[str, Any]) -> vol.Schema:
    quellen: dict[Any, Any] = {
        vol.Optional(opt, description={"suggested_value": o.get(opt)}): EntitySelector(EntitySelectorConfig(domain="sensor"))
        for opt in PREISLADEN_ROLLEN}
    quellen[vol.Optional(CONF_PL_ATTRIBUT, description={"suggested_value": o.get(CONF_PL_ATTRIBUT, "")})] = TextSelector()
    einst: dict[Any, Any] = {}
    for opt, (_feld, vorgabe) in PREISLADEN_ZEITEN.items():
        einst[vol.Required(opt, default=str(o.get(opt, vorgabe + ":00")))] = TimeSelector()
    for opt, (lo, hi, schritt, einheit) in _PL_ZAHLEN.items():
        einst[vol.Required(opt, default=o.get(opt, PREISLADEN_ZAHLEN[opt][1]))] = NumberSelector(NumberSelectorConfig(
            min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
    einst[vol.Optional(CONF_PL_PREIS_MAX, description={"suggested_value": o.get(CONF_PL_PREIS_MAX)})] = NumberSelector(
        NumberSelectorConfig(min=-1000, max=1000, step="any", mode=NumberSelectorMode.BOX))
    return vol.Schema({
        vol.Required(CONF_PREISLADEN_STUFE, default=o.get(CONF_PREISLADEN_STUFE, STUFE_AUS)): SelectSelector(
            SelectSelectorConfig(options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("quellen"): section(vol.Schema(quellen), {"collapsed": False}),
        vol.Required("einstellungen"): section(vol.Schema(einst), {"collapsed": False}),
    })


# Kalibrierhilfe und Ausgleichs-Halten (Baustein 5): je ein eigener Dialog, eigene Stufe
_KH_ENT = {"kh_leistung": ("sensor", None), "kh_zelle_min": ("sensor", None), "kh_spannung": ("sensor", None),
           "kh_tuerme": ("sensor", None), "kh_entladegrenze": ("number", "fronius_modbus"), "kh_stufe": ("input_select", None),
           "kh_zuletzt": ("input_datetime", None), "kh_werte": ("input_text", None)}
_KH_ZAHLEN = {"kh_start_soc": (5, 60, 1, "%"), "kh_strom": (0.5, 1.9, 0.1, "A"), "kh_stopp": (3.0, 3.25, 0.005, "V"),
              "kh_tage": (0, 30, 1, "d"), "kh_freigabe": (1000, 40000, 100, "W")}
_AG_ENT = {"ag_zelle_min": ("sensor", None), "ag_zelle_max": ("sensor", None), "ag_spreizung": ("sensor", None),
           "ag_soc": ("sensor", None), "ag_reserve": ("number", "fronius_modbus"), "ag_stufe": ("input_select", None),
           "ag_merker": ("input_text", None), "ag_werte": ("input_text", None)}
_AG_SUCHE_ENT = {"ag_gelernt": ("input_text", None), "ag_kal": ("sensor", None)}
_AG_LISTEN = {"ag_backup": "binary_sensor", "ag_netzstatus": "sensor"}
_AG_ZAHLEN = {"ag_start_soc_max": (10, 60, 1, "%"), "ag_oben": (60, 85, 1, "%"), "ag_fenster": (50, 80, 1, "%"),
              "ag_fenster_zelle": (3.15, 3.3, 0.01, "V"), "ag_fenster_spreizung": (15, 60, 1, "mV"),
              "ag_ende_spreizung": (10, 40, 1, "mV"), "ag_ende_minuten": (15, 180, 1, "min"),
              "ag_pruef_minuten": (5, 60, 1, "min"), "ag_halte_zelle": (3.1, 3.3, 0.01, "V"),
              "ag_zelle_abbruch": (3.45, 3.65, 0.01, "V"), "ag_soc_abbruch": (70, 95, 1, "%"), "ag_oben_stunden": (1, 12, 1, "h")}
_AG_SUCHE_ZAHLEN = {"ag_such_mv": (10, 60, 1, "mV"), "ag_such_minuten": (1, 30, 1, "min"), "ag_such_unten": (50, 75, 1, "%")}


def _stufe_feld(o: dict[str, Any], opt: str) -> dict[Any, Any]:
    return {vol.Required(opt, default=o.get(opt, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
        options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST))}


def _entitaeten(tabelle: dict[str, tuple[str, str | None]], wert: Any, vorgabe: Any) -> dict[Any, Any]:
    ent: dict[Any, Any] = {}
    for opt, (dom, integ) in tabelle.items():
        cfg = EntitySelectorConfig(domain=dom, integration=integ) if integ else EntitySelectorConfig(domain=dom)
        ent[vol.Optional(opt, description={"suggested_value": wert(opt, vorgabe(opt))})] = EntitySelector(cfg)
    return ent


def _zahlen(tabelle: dict[str, tuple[float, float, float, str]], einst: dict[str, tuple[str, Any]], wert: Any) -> dict[Any, Any]:
    return {vol.Required(opt, default=wert(opt, einst[opt][1])): NumberSelector(NumberSelectorConfig(
        min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
        for opt, (lo, hi, schritt, einheit) in tabelle.items()}


def _kalib_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Kalibrierhilfe“, sonst Vorgabe. Tiefste Zelle leer:
    die der Entlade-Bremse."""
    from .kalibrierhilfe import vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    einst = {opt: (f, v) for opt, (f, v) in KALIB_EINSTELLUNGEN.items()}
    zeiten: dict[Any, Any] = {vol.Required(opt, default=str(wert(opt, v))): TimeSelector() for opt, (_f, v) in KALIB_ZEITEN.items()}
    mehr: dict[Any, Any] = {vol.Required(opt, default=str(wert(opt, v))): TextSelector() for opt, (_f, v) in KALIB_TEXTE.items()}
    mehr[vol.Optional(CONF_KALIB_SKRIPT, description={"suggested_value": wert(CONF_KALIB_SKRIPT)})] = \
        EntitySelector(EntitySelectorConfig(domain="script"))
    return vol.Schema({
        **_stufe_feld(o, CONF_KALIB_STUFE),
        vol.Required("entitaeten"): section(vol.Schema(_entitaeten(_KH_ENT, wert, lambda x: vorgabe_eigen(x, o))),
                                            {"collapsed": False}),
        vol.Required("einstellungen"): section(vol.Schema({**zeiten, **_zahlen(_KH_ZAHLEN, einst, wert), **mehr}),
                                               {"collapsed": True}),
    })


_SM_ENT = {"sm_netzleistung": ("sensor", None), "sm_leistung": ("sensor", None), "sm_entladegrenze": ("number", "fronius_modbus")}
_SM_LISTEN = {"sm_backup": "binary_sensor", "sm_netzstatus": "sensor"}
_SM_VORRAT = {"sm_vorrat": (10, 50, 1, "%")}
_SM_ZAHLEN = {"sm_freigabe": (1000, 40000, 100, "W")}


def _spitzen_modbus_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst die der alten Automation (Schalter und Vorrat: Helfer der Karte), sonst die gleiche Angabe von
    Kalibrierhilfe, Lastspitzen, Akku-Steuerung und Laden & Halten, sonst Vorgabe (Z-117)."""
    from .spitzen_modbus import skript, vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    einst = {opt: (f, vorgabe_eigen(opt, o)) for opt, (f, _v) in SPITZEN_MODBUS_EINSTELLUNGEN.items()}
    notstrom = {vol.Optional(opt, description={"suggested_value": wert(opt, o.get(SPITZEN_MODBUS_LISTEN[opt][1]) or [])}):
                EntitySelector(EntitySelectorConfig(domain=dom, multiple=True)) for opt, dom in _SM_LISTEN.items()}
    mehr: dict[Any, Any] = {vol.Required(opt, default=str(wert(opt, vorgabe_eigen(opt, o)))): TextSelector() for opt in SPITZEN_MODBUS_TEXTE}
    mehr[vol.Optional(CONF_SPITZEN_MODBUS_SKRIPT, description={"suggested_value": wert(CONF_SPITZEN_MODBUS_SKRIPT, skript(o))})] = \
        EntitySelector(EntitySelectorConfig(domain="script"))
    return vol.Schema({
        **_stufe_feld(o, CONF_SPITZEN_MODBUS_STUFE),
        vol.Required(CONF_SPITZEN_MODBUS_EIN, default=wert(CONF_SPITZEN_MODBUS_EIN, False) is True): BooleanSelector(),
        **_zahlen(_SM_VORRAT, einst, wert),
        vol.Required("entitaeten"): section(vol.Schema(_entitaeten(_SM_ENT, wert, lambda x: vorgabe_eigen(x, o))), {"collapsed": False}),
        vol.Required("notstrom"): section(vol.Schema(notstrom), {"collapsed": True}),
        vol.Required("einstellungen"): section(vol.Schema({**_zahlen(_SM_ZAHLEN, einst, wert), **mehr}), {"collapsed": True}),
    })


def _ausgleich_schema(o: dict[str, Any], vorgaben: dict[str, Any], hass: Any, entry_id: str) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Ausgleichs-Halten“, sonst Vorgabe. Zellen,
    Ladestand, Notstromreserve und Notstrom-Sensoren leer: die der Bremsen, der Steuerung bzw. von Laden & Halten. „Ziel
    selbst suchen“ (experimentell) ist ein eigener Abschnitt; letzte Kalibrierung leer: der eigene Sensor."""
    from .ausgleich import eigene_kalibrierung, vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    notstrom: dict[Any, Any] = {}
    for opt, dom in _AG_LISTEN.items():
        ersatz = AUSGLEICH_LISTEN[opt][1]
        notstrom[vol.Optional(opt, description={"suggested_value": wert(opt, o.get(ersatz) or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    zeiten = {vol.Required(opt, default=str(wert(opt, v))): TimeSelector() for opt, (_f, v) in AUSGLEICH_ZEITEN.items()}
    suche: dict[Any, Any] = {vol.Required(AUSGLEICH_SUCHE, default=wert(AUSGLEICH_SUCHE, False) is True): BooleanSelector()}
    suche.update(_zahlen(_AG_SUCHE_ZAHLEN, AUSGLEICH_EINSTELLUNGEN, wert))
    suche.update(_entitaeten(_AG_SUCHE_ENT, wert, lambda x: eigene_kalibrierung(hass, entry_id) if x == "ag_kal"
                             else vorgabe_eigen(x, o)))
    return vol.Schema({
        **_stufe_feld(o, CONF_AUSGLEICH_STUFE),
        vol.Required("entitaeten"): section(vol.Schema(_entitaeten(_AG_ENT, wert, lambda x: vorgabe_eigen(x, o))),
                                            {"collapsed": False}),
        vol.Required("notstrom"): section(vol.Schema(notstrom), {"collapsed": True}),
        vol.Required("einstellungen"): section(vol.Schema({**zeiten, **_zahlen(_AG_ZAHLEN, AUSGLEICH_EINSTELLUNGEN, wert)}),
                                               {"collapsed": True}),
        vol.Required("suche"): section(vol.Schema(suche), {"collapsed": True}),
    })


def _knoepfe_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst aus den alten Automationen (Personen: „Knöpfe in Meldungen“, Link: „Laden &
    Halten“, „Vollladen“ oder „Wochenbericht“)."""

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    return vol.Schema({
        **_stufe_feld(o, CONF_KNOEPFE_STUFE),
        vol.Optional(CONF_KNOEPFE_PERSONEN, default=list(wert(CONF_KNOEPFE_PERSONEN, []) or [])):
            EntitySelector(EntitySelectorConfig(domain="person", multiple=True)),
        vol.Optional(CONF_KNOEPFE_LINK, description={"suggested_value": wert(CONF_KNOEPFE_LINK, "")}): TextSelector(),
    })


_WB_ENT = {"wb_merker": ("input_text", None), "wb_kal": ("sensor", None)}
_WB_LISTEN = {"wb_stufen": "input_select", "wb_pv": "sensor", "wb_preis": "sensor"}

_WB_STUFEN_VORGABE = (_WB.STUFEN_1X, _WB.STUFEN_1X_ALT)  # die Vorgabe von 1.x, heute und vor 1.53.0


def _woche_schema(o: dict[str, Any], vorgaben: dict[str, Any], hass: Any, entry_id: str) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Akku – Wochenbericht“, sonst Vorgabe. Letzte
    Kalibrierung leer: der eigene Sensor; Stufen leer: die zwölf Helfer von 1.x; Nennkapazität leer: die des Vollladens."""
    from . import wochenbericht_kern as WB  # noqa: PLC0415 – nur hier gebraucht
    from .wochenbericht import kapazitaet, vorgabe_eigen  # noqa: PLC0415

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    listen: dict[Any, Any] = {}
    for opt, dom in _WB_LISTEN.items():
        start = wert(opt, list(WB.STUFEN_1X) if opt == "wb_stufen" else [])
        listen[vol.Optional(opt, description={"suggested_value": list(start or [])})] = \
            EntitySelector(EntitySelectorConfig(domain=dom, multiple=True))
    tag = str(wert(WOCHE_TAG, WOCHE_TAG_VORGABE))
    return vol.Schema({
        **_stufe_feld(o, CONF_WOCHE_STUFE),
        vol.Required("entitaeten"): section(vol.Schema({**_entitaeten(_WB_ENT, wert, lambda x: vorgabe_eigen(x, hass, entry_id)),
                                                        **listen}), {"collapsed": False}),
        vol.Required("einstellungen"): section(vol.Schema({
            vol.Required(WOCHE_TAG, default=tag if tag in {str(i) for i in range(7)} else WOCHE_TAG_VORGABE): SelectSelector(
                SelectSelectorConfig(options=[str(i) for i in range(7)], translation_key="wochentag",
                                     mode=SelectSelectorMode.DROPDOWN)),
            vol.Required(WOCHE_UHRZEIT, default=str(wert(WOCHE_UHRZEIT, WOCHE_UHRZEIT_VORGABE))): TimeSelector(),
            vol.Required(WOCHE_KAPAZITAET, default=wert(WOCHE_KAPAZITAET, kapazitaet(o))): NumberSelector(NumberSelectorConfig(
                min=1, max=200, step=0.1, unit_of_measurement="kWh", mode=NumberSelectorMode.BOX)),
        }), {"collapsed": True}),
    })


def _zahl_sauber(wert: Any) -> Any:
    x = round(float(wert), 3)
    return int(x) if x == int(x) else x


def _zeitplan_vorgabe(opt: str) -> str | None:
    for tabelle in (STEUER_ROLLEN, HALTEN_ROLLEN, VOLLLADEN_ROLLEN):
        if opt in tabelle:
            return tabelle[opt][1]
    return None


def _vollladen_schema(o: dict[str, Any], vorgaben: dict[str, Any]) -> vol.Schema:
    """Werte: eigene Einstellung, sonst Eingabe der alten Automation „Vollladen“ (aus dem Blueprint), sonst Vorgabe.
    Ladestand leer: der der Steuerung."""
    from .vollladen import vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht

    def wert(opt: str, vorgabe: Any = None) -> Any:
        return o.get(opt, vorgaben.get(opt, vorgabe))

    zahlen: dict[Any, Any] = {vol.Required(CONF_VOLLLADEN_PRUEFZEIT, default=str(wert(CONF_VOLLLADEN_PRUEFZEIT,
                                                                                    VOLLLADEN_PRUEFZEIT))): TimeSelector()}
    for opt, (lo, hi, schritt, einheit) in _VL_ZAHLEN.items():
        zahlen[vol.Required(opt, default=wert(opt, VOLLLADEN_EINSTELLUNGEN[opt][1]))] = NumberSelector(NumberSelectorConfig(
            min=lo, max=hi, step=schritt, unit_of_measurement=einheit, mode=NumberSelectorMode.BOX))
    ent = {vol.Optional(opt, description={"suggested_value": wert(opt, vorgabe_eigen(opt, o))}):
           EntitySelector(EntitySelectorConfig(domain=dom)) for opt, dom in _VL_ENT.items()}
    return vol.Schema({
        vol.Required(CONF_VOLLLADEN_STUFE, default=o.get(CONF_VOLLLADEN_STUFE, STUFE_AUS)): SelectSelector(SelectSelectorConfig(
            options=list(STUFEN), translation_key="steuer_stufe", mode=SelectSelectorMode.LIST)),
        vol.Required("einstellungen"): section(vol.Schema(zahlen), {"collapsed": False}),
        vol.Required("entitaeten"): section(vol.Schema(ent), {"collapsed": True}),
    })


def _soc_wie_steuerung(data: dict[str, Any], opt: str, genannt: bool) -> None:
    """Eigener Ladestand gleich dem der Steuerung: nicht speichern. So folgt er, wenn man dort einen anderen wählt. Ist die
    Steuerung noch nicht eingerichtet, bleibt er stehen, wenn ihn die alte Automation nennt oder er schon gespeichert war
    (``genannt``): Sonst ginge er still verloren, sobald man dort einen anderen wählt."""
    steuerung = str(data.get("st_soc") or "").strip()
    if data.get(opt) == (steuerung or STEUER_ROLLEN["st_soc"][1]) and (steuerung or not genannt):
        data.pop(opt)


def _flach(user_input: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, wert in user_input.items():
        if isinstance(wert, dict):  # Abschnitte
            out.update(wert)
        else:
            out[key] = wert
    return out


def _bms_zahl(user_input: dict[str, Any]) -> dict[str, Any]:
    """Die Auswahl liefert Text („3“); gespeichert wird wie bisher die Zahl."""
    try:
        h = int(user_input.get(CONF_BMS, BMS_DEFAULT))
    except (TypeError, ValueError):
        h = BMS_DEFAULT
    return {**user_input, CONF_BMS: h if h in BMS_CHOICES else BMS_DEFAULT}


def _check(user_input: dict[str, Any]) -> dict[str, str]:
    errors = {CONF_POLL: "too_low"} if 0 < user_input[CONF_POLL] < POLL_MIN else {}
    host = adresse.sauber(user_input.get(CONF_HOST))
    if host and not adresse.gueltig(host):
        errors[CONF_HOST] = "adresse_bad"
    return errors


def _akku(hass, options: dict[str, Any], user_input: dict[str, Any] | None) -> tuple[str | None, int]:
    """Was im Feld steht: die Eingabe von eben, sonst die eigene Einstellung, sonst der Vorschlag aus byd_hvs."""
    if user_input is not None:
        return adresse.sauber(user_input.get(CONF_HOST)) or None, adresse.port_zahl(user_input.get(CONF_PORT))
    if adresse.sauber(options.get(CONF_HOST)):
        return adresse.sauber(options.get(CONF_HOST)), adresse.port_zahl(options.get(CONF_PORT))
    return adresse.vorschlag(hass)


def _mit_adresse(data: dict[str, Any], user_input: dict[str, Any]) -> dict[str, Any]:
    """Adresse ohne Leerzeichen speichern; ein geleertes Feld heißt: keine Adresse."""
    host = adresse.sauber(user_input.get(CONF_HOST))
    data[CONF_PORT] = adresse.port_zahl(user_input.get(CONF_PORT, PORT_DEFAULT))
    if host:
        data[CONF_HOST] = host
    else:
        data.pop(CONF_HOST, None)
    return data


class FroniusBatteryManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtungsdialog."""

    VERSION = 1
    MINOR_VERSION = 2  # 1.2 (ab 0.9.0): Adresse des Akkus in den eigenen Optionen – Umstieg in async_migrate_entry

    _ohne_umzug = False  # im Schritt „umzug“ abgewählt: neu einrichten

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if nebeneinander.alt_aktiv(self.hass):  # 1.x läuft noch: nicht einrichten (Z-005)
            return self.async_abort(reason="alt_aktiv")
        if umzug.alt2_eintrag(self.hass) is not None:  # 2.0 unter dem alten Namen: nur übernehmen, nie daneben (Z-067)
            return await self.async_step_umzug2()
        if user_input is None and not self._ohne_umzug and umzug.alt_eintrag(self.hass) is not None:
            return await self.async_step_umzug()
        await self.hass.async_add_executor_job(sprachen.laden, self.hass.config.language)  # lädt sonst erst der Eintrag
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _bms_zahl(user_input)
            errors = _check(user_input)
            if not errors:
                return self.async_create_entry(title=NAME, data={}, options=_mit_adresse(
                    {CONF_POLL: user_input[CONF_POLL], CONF_BMS: user_input[CONF_BMS]}, user_input))
        cur = user_input or {}
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=_schema(int(cur.get(CONF_POLL, POLL_DEFAULT)), int(cur.get(CONF_BMS, BMS_DEFAULT)),
                                                        _akku(self.hass, {}, user_input)),
                                    description_placeholders={**pruefung.zeichen(pruefung.pruefen(self.hass)),
                                                              **pruefung.links(self.hass)})

    async def async_step_umzug(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """1.x ist deaktiviert: Einstellungen, Zustand und Entitäten übernehmen (Vorgabe) oder neu anfangen (Z-005)."""
        alt = umzug.alt_eintrag(self.hass)
        if alt is None or nebeneinander.alt_aktiv(self.hass):
            return await self.async_step_user()
        if user_input is not None:
            if user_input.get("uebernehmen", True):
                # Warnungen: Vorgaben aus den Blueprint-Automationen von 1.x (Z-038); die Stufe bleibt „Nur beobachten“
                warn, notizen, gefunden = altbestand.fuer_umzug(self.hass)
                # Steuerung: Eingaben der alten Blueprint-Automationen nur merken (Vorgaben der Dialoge), Stufen bleiben „Aus“
                gemerkt = altbestand.steuer_fuer_umzug(self.hass)
                return self.async_create_entry(
                    title=NAME, data={umzug.VON: alt.entry_id,
                                      umzug.WARN: {"gefunden": gefunden, "uebernommen": sorted(warn), "notizen": notizen},
                                      **({umzug.VORGABEN: gemerkt} if gemerkt else {})},
                    options={**umzug.einstellungen(alt), **warn})
            self._ohne_umzug = True
            return await self.async_step_user()
        return self.async_show_form(step_id="umzug", data_schema=vol.Schema({vol.Required("uebernehmen", default=True): bool}),
                                    description_placeholders={"anzahl": str(len(umzug.entitaeten(self.hass, alt.entry_id))),
                                                              "titel": alt.title})

    async def async_step_umzug2(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """2.0 unter dem alten Namen „Fronius Battery Manager“ (bis 2.0.0b10): ausschalten und alles übernehmen (Z-067).

        Nur mit Bestätigung. Der alte Eintrag wird nur ausgeschaltet, nicht gelöscht: Bis zum ersten Start der neuen
        Fassung liegen seine Daten unverändert da. Löschen bietet danach die Reparatur „alter Name“ an (repairs.py).
        """
        alt = umzug.alt2_eintrag(self.hass)
        if alt is None:
            return await self.async_step_user()
        if user_input is not None:
            if not alt.disabled_by:
                await self.hass.config_entries.async_set_disabled_by(alt.entry_id, ConfigEntryDisabler.USER)
                await asyncio.sleep(2)  # verzögertes Speichern der alten Fassung (Warnungen: 1 s) abwarten, dann erst kopieren
            if alt.state not in (ConfigEntryState.NOT_LOADED, ConfigEntryState.MIGRATION_ERROR,
                                 ConfigEntryState.SETUP_ERROR):
                return self.async_abort(reason="alt2_laeuft")  # ließ sich nicht entladen: erst HA neu starten
            return self.async_create_entry(
                title=NAME, data={umzug.VON: alt.entry_id, umzug.QUELLE: "2.0", **umzug.daten2(alt)},
                options=dict(alt.options))
        return self.async_show_form(step_id="umzug2", data_schema=vol.Schema({}),
                                    description_placeholders={
                                        "anzahl": str(len(umzug.entitaeten(self.hass, alt.entry_id, ALT_DOMAIN))),
                                        "titel": alt.title, "alt": ALT_NAME})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FroniusBatteryManagerOptionsFlow(config_entry)


class FroniusBatteryManagerOptionsFlow(OptionsFlow):
    """Zwei Seiten (ab 2.0): „Allgemein“ (Abfrageintervall, BMS-Log, Tagesarchiv) und „Warnungen“ (Zell- und
    Frühwarnung: Stufen, wohin, Schwellen)."""

    def __init__(self, entry: ConfigEntry) -> None:
        # eigener Name: `self.config_entry` stellt Home Assistant erst ab 2024.12 selbst bereit (2024.11 kennt es nicht)
        self._entry = entry

    def _vorgaben(self, art: str) -> dict[str, Any]:
        """Vorgaben aus der alten Automation, sonst aus dem beim Umzug Gemerkten (Z-038)."""
        return altbestand.dialog_vorgaben(self.hass, self._entry.data.get(umzug.VORGABEN), art, dict(self._entry.options))

    def _kopf(self, opt: str, vorgabe: str = tuerme.LEISTUNG) -> dict[str, Any]:
        """Akku-Leistung oder -Spannung von byd_hvs als Vorgabe – nur, wenn der Sensor anders heißt (Z-163)."""
        eid = tuerme.kopf(self.hass, vorgabe)
        return {opt: eid} if eid != vorgabe else {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        # Texte aus dem Code: Läuft der Eintrag nicht (Fehler beim Einrichten), hat sie noch niemand geladen
        await self.hass.async_add_executor_job(sprachen.laden, self.hass.config.language)
        menue = ["allgemein", "warnungen", "steuerung", "laden_halten", "bremsen", "vollladen", "netzladen_sanft",
                 "zeitplan", "preisladen", "netzziel", "lastspitzen", "spitzen_modbus", "reserve", "winter", "kalibrierhilfe",
                 "ausgleich", "meldungen", "knoepfe", "wochenbericht", "wechselrichter", "aufraeumen"]
        if self._wr_typ() in _WR_STEUERN:  # kommt nach dem Gerätetest: Ohne ihn darf 2.0 nichts
            menue.insert(menue.index("wechselrichter") + 1, "wr_steuern")
        if self._kostal():  # Kostal-Gerätetest (Stufe 4, Z-079) nur mit Kostal und Adresse
            menue.insert(menue.index("wechselrichter") + 1, "kostal_geraetetest")
        elif self._wr_typ() == WR_TYP_SMA:  # SMA-Gerätetest (Stufe 4) nur mit SMA und Adresse
            menue.insert(menue.index("wechselrichter") + 1, "sma_geraetetest")
        return self.async_show_menu(step_id="init", menu_options=menue, description_placeholders={"wr": self._wr_name()})

    def _wr_typ(self) -> str | None:
        """Art des Wechselrichters, wenn eine Adresse eingetragen ist (SMA, Kostal, Sungrow), sonst None."""
        e = wr_lesen.einstellungen(dict(self._entry.options))
        return e[0] if e is not None else None

    def _kostal(self) -> bool:
        return self._wr_typ() == WR_TYP_KOSTAL

    def _wr_name(self) -> str:
        return _WR_STEUERN.get(self._wr_typ(), ("–",))[0]

    def _steuer_freigabe(self, options: dict[str, Any]) -> _SK.Freigabe | None:
        """Was 2.0 mit diesen Einstellungen am Wechselrichter dürfte; None ohne Kostal oder SMA mit Adresse."""
        if (typ := self._wr_typ()) not in _WR_STEUERN:
            return None
        wr = getattr(getattr(self._entry, "runtime_data", None), "wr", None)
        if wr is None or not wr.ist(typ):  # lädt gerade: wie ohne Lese-Probe
            return _WR_STEUERN[typ][1].freigabe(options, None, {}, None)
        return _WR_STEUERN[typ][1].freigabe(options, wr.probe, wr.speicher.daten if wr.speicher else {}, wr.rahmen())

    def _steuern_stand(self) -> dict[str, str]:
        """Platzhalter des Dialogs „{wr} steuern“. Gerechnet, als wären alle Häkchen gesetzt: Die sieht man dort selbst, und
        ein fehlendes verdeckte, was der Gerätetest noch zeigen muss."""
        sp = sprache(self.hass.config.language)
        nichts = sprachen.satz(("nichts", "nothing"), __name__, sp)
        voll = self._voll_stand(sp)
        frei = self._steuer_freigabe({**self._entry.options,
                                      **dict.fromkeys((_SK.OPT_ERLAUBT, _SK.OPT_ALLEIN, _SK.OPT_NETZ), True)})
        if frei is None:
            return {"wr": self._wr_name(), "belegt": nichts, "hoechstens": "–", "fehlt": nichts, "voll": voll}
        kern = _WR_STEUERN[self._wr_typ()][1]
        fehlt = [kern.text(g, sp) for g in frei.gruende if g != "kein_befehl"]  # der verweist nur hierher
        if not {"modell", "test_fehlt"} & set(frei.gruende):  # sonst sagt der eine Grund alles
            je_grund: dict[str, list[str]] = {}
            for modus in _WR_BEFEHLE:
                if modus in frei.gesperrt:
                    je_grund.setdefault(frei.gesperrt[modus], []).append(sprachen.satz(_WR_BEFEHLE[modus], __name__, sp))
            fehlt += [f"**{', '.join(namen)}:** {kern.text(g, sp)}" for g, namen in je_grund.items()]
        erlaubt = [(sprachen.satz(_WR_BEFEHLE[m], __name__, sp), frei.befehle[m]) for m in _WR_BEFEHLE if m in frei.befehle]
        return {"wr": self._wr_name(), "belegt": ", ".join(name for name, _ in erlaubt) or nichts,
                "hoechstens": ", ".join(f"{name} {w} W" for name, w in erlaubt if w) or "–",
                "fehlt": "\n".join(f"- {x}" for x in fehlt) or nichts, "voll": voll}

    def _voll_stand(self, sp: str) -> str:
        """Ging an diesem Gerät schon ein Vollladen bis zum Ende?"""
        steuern = getattr(getattr(getattr(self._entry, "runtime_data", None), "wr", None), "steuern", None)
        lauf = steuern.voll.erster_lauf if steuern is not None else None
        if lauf is None or (tag := dt_util.parse_datetime(lauf["datum"])) is None:
            return sprachen.satz(("noch keiner", "none yet"), __name__, sp)
        return f"{dt_util.as_local(tag):%d.%m.%Y}, {lauf['soc']:g} %"

    async def async_step_wr_steuern(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Darf 2.0 diesen Kostal oder SMA steuern? Speichern geht auch, solange der Gerätetest fehlt; dann lehnt 2.0 jeden
        Befehl ab, und der Sensor sagt, warum."""
        o = self._entry.options
        typ = self._wr_typ()
        felder = (_SK.OPT_ERLAUBT, _SK.OPT_ALLEIN, *((_SK.OPT_NETZ,) if typ == WR_TYP_KOSTAL else ()), _SK.OPT_VOLL)
        errors: dict[str, str] = {}
        if user_input is not None:
            neu = {k: bool(user_input.get(k)) for k in felder}
            if typ not in _WR_STEUERN:
                errors["base"] = "wr_steuern_nur"
            elif neu[_SK.OPT_ERLAUBT] != neu[_SK.OPT_ALLEIN]:
                errors["base"] = "beide_haekchen"
            elif neu[_SK.OPT_VOLL] and not all(neu.values()):
                errors["base"] = "voll_alle_haekchen"
            elif neu[_SK.OPT_VOLL] and o.get(_SK.OPT_VOLL) is not True and not await self._voll_nur_erinnern():
                errors["base"] = "voll_stufe"
            else:
                data = {**o, **neu}
                if neu[_SK.OPT_ERLAUBT] != (o.get(_SK.OPT_ERLAUBT) is True):
                    _nur_beobachten(data)
                return self.async_create_entry(data=data)
        cur = user_input if user_input is not None else o
        return self.async_show_form(
            step_id="wr_steuern", errors=errors, description_placeholders=self._steuern_stand(),
            data_schema=vol.Schema({vol.Required(k, default=bool(cur.get(k))): BooleanSelector() for k in felder}))

    async def _voll_nur_erinnern(self) -> bool:
        """Steht das Vollladen in der Karte schon auf „Aktiv“, soll das neue Häkchen allein nichts starten: auf „Nur erinnern“.
        → Hat es geklappt?"""
        eid = str(self._entry.options.get("vl_stufe") or VOLLLADEN_ROLLEN["vl_stufe"][1])
        if self.hass.states.is_state(eid, _VL.AKTIV):
            try:
                await self.hass.services.async_call("input_select", "select_option",
                                                    {"entity_id": eid, "option": _VL.ERINNERN}, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Stufe Vollladen ließ sich nicht umstellen (%s)", err)
        return not self.hass.states.is_state(eid, _VL.AKTIV)

    async def async_step_kostal_geraetetest(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kostal-Gerätetest (Stufe 4 des Testplans, Z-079): erlauben, bestätigen, Version der Oberfläche, Wartezeit,
        Netzladen, Dauer je Schritt. Erst mit beiden Häkchen und der Wartezeit legt 2.0 die Knöpfe „starten“/„abbrechen“ und
        den Sensor an. Geschrieben wird nur, wenn jemand „starten“ drückt."""
        o = self._entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            erlaubt = bool(user_input.get(CONF_KT_ERLAUBT))
            warte = user_input.get(CONF_KT_WARTEZEIT)
            ui = str(user_input.get(CONF_KT_UI) or "").strip()
            if not self._kostal():
                errors["base"] = "kt_nicht_kostal"
            elif erlaubt and not user_input.get(CONF_KT_BESTAETIGT):
                errors[CONF_KT_BESTAETIGT] = "kt_bestaetigen"
            elif erlaubt and warte in (None, ""):
                errors[CONF_KT_WARTEZEIT] = "kt_wartezeit"
            elif len(ui) > _KT_UI_MAX or (erlaubt and _TE.rahmen_kostal(None, ui, None).ui is None):  # keine Ziffer darin
                errors[CONF_KT_UI] = "kt_ui"
            else:
                data = {**o, CONF_KT_ERLAUBT: erlaubt, CONF_KT_BESTAETIGT: bool(user_input.get(CONF_KT_BESTAETIGT)),
                        CONF_KT_NETZLADEN: bool(user_input.get(CONF_KT_NETZLADEN)),
                        CONF_KT_HOCH: bool(user_input.get(CONF_KT_HOCH)),
                        CONF_KT_SCHRITT: int(user_input.get(CONF_KT_SCHRITT) or _KG.SCHRITT_S)}
                if warte in (None, ""):
                    data.pop(CONF_KT_WARTEZEIT, None)
                else:
                    data[CONF_KT_WARTEZEIT] = int(warte)
                if ui:
                    data[CONF_KT_UI] = ui
                else:
                    data.pop(CONF_KT_UI, None)
                return self.async_create_entry(data=data)
        cur = user_input if user_input is not None else o
        warte_vorschlag = cur.get(CONF_KT_WARTEZEIT)
        schema = vol.Schema({
            vol.Required(CONF_KT_ERLAUBT, default=bool(cur.get(CONF_KT_ERLAUBT))): BooleanSelector(),
            vol.Required(CONF_KT_BESTAETIGT, default=bool(cur.get(CONF_KT_BESTAETIGT))): BooleanSelector(),
            vol.Optional(CONF_KT_UI, description={"suggested_value": str(cur.get(CONF_KT_UI) or "")}): TextSelector(),
            vol.Optional(CONF_KT_WARTEZEIT, description={"suggested_value": warte_vorschlag}
                         if warte_vorschlag not in (None, "") else {}): NumberSelector(NumberSelectorConfig(
                             min=_KG.WARTEZEIT_MIN_S, max=_KG.WARTEZEIT_MAX_S, step=1, unit_of_measurement="s",
                             mode=NumberSelectorMode.BOX)),
            vol.Required(CONF_KT_NETZLADEN, default=bool(cur.get(CONF_KT_NETZLADEN))): BooleanSelector(),
            vol.Required(CONF_KT_HOCH, default=bool(cur.get(CONF_KT_HOCH))): BooleanSelector(),
            vol.Required(CONF_KT_SCHRITT, default=int(cur.get(CONF_KT_SCHRITT) or _KG.SCHRITT_S)): NumberSelector(
                NumberSelectorConfig(min=_KG.SCHRITT_MIN_S, max=_KG.SCHRITT_MAX_S, step=10, unit_of_measurement="s",
                                     mode=NumberSelectorMode.BOX)),
        })
        return self.async_show_form(step_id="kostal_geraetetest", data_schema=schema, errors=errors,
                                    description_placeholders=self._kostal_ladestand())

    def _kostal_ladestand(self) -> dict[str, str]:
        """Ladestand, den Teil 2 braucht: Mindest-Ladestand (1042) aus der letzten Lese-Probe + 10, mit der Rechnung. Lässt
        der Mindest-Ladestand keinen Platz mehr bis zum höchsten Ladestand beim Start, steht dabei, was dann hilft."""
        sp, abstand = sprache(self.hass.config.language), _K2.START_ABSTAND
        wr = getattr(getattr(self._entry, "runtime_data", None), "wr", None)
        min_soc = None  # leer auch, solange die Wortfolge nicht bestätigt ist
        if wr is not None and wr.probe and wr.ist(WR_TYP_KOSTAL):
            min_soc = wr.art.sensoren(wr.probe["werte"]).get("min_soc")
        if min_soc is None:
            return {"soc_min": sprachen.satz(("**Mindest-Ladestand + {abstand} %**",
                                              "**minimum state of charge + {abstand} %**"), __name__, sp).format(
                                                  abstand=abstand), "soc_hinweis": ""}
        eng = min_soc + abstand >= _KG.SOC_START[1]
        return {
            "soc_min": sprachen.satz(("**{noetig} %** (Mindest-Ladestand {minimum} % + {abstand})",
                                      "**{noetig} %** (minimum state of charge {minimum} % + {abstand})"), __name__,
                                     sp).format(noetig=f"{min_soc + abstand:g}", minimum=f"{min_soc:g}", abstand=abstand),
            "soc_hinweis": " " + sprachen.satz(
                ("**Dein Mindest-Ladestand ist für Teil 2 zu hoch:** Stell ihn für den Test im Web-Portal tiefer und "
                 "starte die Lese-Probe noch einmal. Nach dem Test stellst du ihn wieder zurück.",
                 "**Your minimum state of charge is too high for part 2:** lower it in the web portal for the test and "
                 "start the read probe again. Set it back after the test."), __name__, sp) if eng else ""}

    async def async_step_sma_geraetetest(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """SMA-Gerätetest (Stufe 4 des Testplans): erlauben, bestätigen, Netzladen, Entladen ins Netz, Rückfallzeit, Dauer je
        Schritt. Erst mit beiden Häkchen legt 2.0 die Knöpfe „starten“/„abbrechen“ und den Sensor an. Geschrieben wird
        nur, wenn jemand „starten“ drückt."""
        o = self._entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            erlaubt = bool(user_input.get(CONF_SMT_ERLAUBT))
            if self._wr_typ() != WR_TYP_SMA:
                errors["base"] = "smt_nicht_sma"
            elif erlaubt and not user_input.get(CONF_SMT_BESTAETIGT):
                errors[CONF_SMT_BESTAETIGT] = "smt_bestaetigen"
            else:
                return self.async_create_entry(data={
                    # Erlaubnis heraus: auch die Bestätigung weg, vor dem nächsten Test gibt man sie neu
                    **o, CONF_SMT_ERLAUBT: erlaubt, CONF_SMT_BESTAETIGT: erlaubt,
                    CONF_SMT_NETZLADEN: bool(user_input.get(CONF_SMT_NETZLADEN)),
                    CONF_SMT_ENTLADEN: bool(user_input.get(CONF_SMT_ENTLADEN)),
                    CONF_SMT_HOCH: bool(user_input.get(CONF_SMT_HOCH)),
                    CONF_SMT_RUECKFALL: int(user_input.get(CONF_SMT_RUECKFALL) or _SG.RUECKFALL_S),
                    CONF_SMT_SCHRITT: int(user_input.get(CONF_SMT_SCHRITT) or _SG.SCHRITT_S)})
        cur = user_input if user_input is not None else o

        def sekunden(von: int, bis: int) -> NumberSelector:
            return NumberSelector(NumberSelectorConfig(min=von, max=bis, step=10, unit_of_measurement="s",
                                                       mode=NumberSelectorMode.BOX))
        schema = vol.Schema({
            **{vol.Required(k, default=bool(cur.get(k))): BooleanSelector()
               for k in (CONF_SMT_ERLAUBT, CONF_SMT_BESTAETIGT, CONF_SMT_NETZLADEN, CONF_SMT_HOCH, CONF_SMT_ENTLADEN)},
            vol.Required(CONF_SMT_RUECKFALL, default=int(cur.get(CONF_SMT_RUECKFALL) or _SG.RUECKFALL_S)):
                sekunden(_SG.RUECKFALL_MIN_S, _SG.RUECKFALL_MAX_S),
            vol.Required(CONF_SMT_SCHRITT, default=int(cur.get(CONF_SMT_SCHRITT) or _SG.SCHRITT_S)):
                sekunden(_SG.SCHRITT_MIN_S, _SG.SCHRITT_MAX_S),
        })
        return self.async_show_form(step_id="sma_geraetetest", data_schema=schema, errors=errors)

    async def async_step_wechselrichter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wechselrichter (Z-069, Z-071, Z-072): Fronius wie bisher, oder SMA, Kostal bzw. Sungrow lesen (Probe und Werte).
        Schreiben erlauben erst eigene Dialoge (Gerätetest, Steuern). Port und Gerät: steht in einem Feld der Standardwert
        eines anderen Herstellers (etwa 502 oder 3 nach der Wahl „Kostal“), nimmt 2.0 den des gewählten (Kostal 1502 bzw.
        71) – sonst stünde nach dem Speichern „keine Verbindung“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            typ = user_input.get(CONF_WR_TYP) or WR_TYP_FRONIUS
            host = adresse.sauber(user_input.get(CONF_WR_HOST))
            port = min(65535, max(1, int(user_input.get(CONF_WR_PORT) or WR_PORT_DEFAULT)))
            geraet = min(247, max(1, int(user_input.get(CONF_WR_GERAET) or WR_GERAET_DEFAULT)))
            if typ in WR_VORGABEN:  # je Feld: Standardwert eines anderen Herstellers → der des gewählten
                andere = [v for t, v in WR_VORGABEN.items() if t != typ]
                if any(port == v[0] for v in andere):
                    port = WR_VORGABEN[typ][0]
                if any(geraet == v[1] for v in andere):
                    geraet = WR_VORGABEN[typ][1]
            if typ in WR_LESEN_TYPEN and not adresse.gueltig(host):
                errors[CONF_WR_HOST] = "wr_host"
            else:
                data = {**o, CONF_WR_TYP: typ, CONF_WR_HOST: host, CONF_WR_PORT: port, CONF_WR_GERAET: geraet}
                if not host:
                    data.pop(CONF_WR_HOST, None)
                if (anlage := wr_lesen.anlage(dict(o), data)) is None:
                    data.pop(CONF_WR_ANLAGE, None)
                else:
                    data[CONF_WR_ANLAGE] = anlage
                # Trockene Steuer-Entitäten einer anderen Art fallen beim Neustart weg: dann auch aus der Akku-Steuerung
                neu_typ = typ if typ in WR_LESEN_TYPEN and host else None
                if neu_typ != WR_TYP_KOSTAL:  # Gerätetest (Z-079) gilt nur für diesen Kostal: neu erlauben, wenn er wiederkommt
                    data.pop(CONF_KT_ERLAUBT, None)
                    data.pop(CONF_KT_BESTAETIGT, None)
                if neu_typ != WR_TYP_SMA:  # genauso beim SMA
                    data.pop(CONF_SMT_ERLAUBT, None)
                    data.pop(CONF_SMT_BESTAETIGT, None)
                if wr_lesen.einstellungen(data) != wr_lesen.einstellungen(dict(o)):  # Steuern gilt nur für dieses Gerät
                    if data.pop(_SK.OPT_ERLAUBT, None):
                        _nur_beobachten(data)
                    data.pop(_SK.OPT_ALLEIN, None)
                    data.pop(_SK.OPT_NETZ, None)
                    data.pop(_SK.OPT_VOLL, None)
                bleiben = wr_lesen.unique_ids(self._entry.entry_id, neu_typ) if neu_typ else set()
                reg = er.async_get(self.hass)
                for opt in _ST_ROLLE:
                    e = reg.async_get(str(data.get(opt) or ""))
                    if e is not None and e.platform == DOMAIN and wr_lesen.ist_uebersetzer(e.unique_id) \
                            and e.unique_id not in bleiben:
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        cur = user_input if user_input is not None else o
        schema = vol.Schema({
            vol.Required(CONF_WR_TYP, default=cur.get(CONF_WR_TYP) or WR_TYP_FRONIUS): SelectSelector(SelectSelectorConfig(
                options=[WR_TYP_FRONIUS, WR_TYP_SMA, WR_TYP_KOSTAL, WR_TYP_SUNGROW], translation_key=CONF_WR_TYP,
                mode=SelectSelectorMode.LIST)),
            vol.Optional(CONF_WR_HOST, description={"suggested_value": str(cur.get(CONF_WR_HOST) or "")}): TextSelector(),
            vol.Required(CONF_WR_PORT, default=int(cur.get(CONF_WR_PORT) or WR_PORT_DEFAULT)): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)),
            vol.Required(CONF_WR_GERAET, default=int(cur.get(CONF_WR_GERAET) or WR_GERAET_DEFAULT)): NumberSelector(
                NumberSelectorConfig(min=1, max=247, step=1, mode=NumberSelectorMode.BOX)),
        })
        return self.async_show_form(step_id="wechselrichter", data_schema=schema, errors=errors)

    async def async_step_aufraeumen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Aufräum-Liste nach dem Umzug (Z-038): alte Automationen und Blueprint-Dateien von 1.x mit Urteil. Nur lesend –
        ein Menü mit „Zurück“, nie ein Speichern (die Optionen und der Eintrag bleiben, wie sie sind)."""
        dateien = await self.hass.async_add_executor_job(
            altbestand.blueprint_dateien, self.hass.config.path("blueprints", "automation"))
        funktionen, liste = altbestand.aufraeum_daten(self.hass, dict(self._entry.options),
                                                      self._entry.data.get(umzug.VORGABEN), dateien)
        sp = sprache(self.hass.config.language)
        k1 = befehle.karten_1x(self.hass)  # Lader von 1.x im Browser gesehen (Z-007)
        if k1:
            k1 = (k1["paket"], dt_util.as_local(k1["zeit"]).strftime(
                sprachen.satz(("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"), __name__, sp)))
        kopie = await self.hass.async_add_executor_job(karten.version)
        text = aufraeumen.text(funktionen, liste, sp, k1, kopie)
        return self.async_show_menu(step_id="aufraeumen", menu_options=["init"], description_placeholders={"liste": text})

    async def async_step_laden_halten(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Laden & Halten (Baustein 1): Stufe, eigene Entitäten, Einstellungen. Vorgaben aus der alten Automation
        „Laden & Halten“. Akku-Modus, Ziel, Ladestand, Schalter und Meldung kommen aus dem Dialog „Akku-Steuerung“.
        Dazu die Ladesperre (Baustein 2) in einem eigenen Abschnitt mit eigener Stufe; Vorgaben aus der alten Automation
        „Ladesperre“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = {**self._kopf("lh_leistung"), **self._vorgaben("halten"), **self._vorgaben("ladesperre")}
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*HALTEN_ROLLEN, *LADESPERRE_ROLLEN):
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt, vorgabe in LADESPERRE_OPTIONEN.items():
                neu[opt] = str(neu.get(opt) or "").strip() or vorgabe
            for opt in HALTEN_LISTEN:
                neu[opt] = [str(e) for e in (neu.get(opt) or []) if str(e).strip()]
            for opt in ("lh_max_tage", "lh_reserve_max"):
                if opt in neu:
                    neu[opt] = int(neu[opt])
            gemeinsam = {**o}
            if neu.get(CONF_HALTEN_STUFE) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in HALTEN_ROLLEN.items())
                    or any(not (gemeinsam.get(opt) or STEUER_ROLLEN[opt][1]) for opt in HALTEN_PFLICHT_GEMEINSAM)):
                errors["base"] = "halten_unvollstaendig"
            elif neu.get(CONF_LADESPERRE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in LADESPERRE_ROLLEN.items())
                    or any(not ({**o, **neu}.get(opt) or _gemeinsam_vorgabe(opt)) for opt in LADESPERRE_PFLICHT_GEMEINSAM)):
                errors["base"] = "ladesperre_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (*HALTEN_ROLLEN, *LADESPERRE_ROLLEN):
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        alte = altbestand.alte_halten(self.hass) or []
        alte_ls = altbestand.alte_ladesperre(self.hass) or []
        return self.async_show_form(
            step_id="laden_halten", data_schema=_halten_schema(
                tuerme.gezeigt(self.hass, {**o, **_flach(user_input)} if user_input else o), tuerme.gezeigt(self.hass, vorgaben), alte_ls),
            errors=errors, description_placeholders={"alte": ", ".join(alte) if alte else "–",
                                                     "alte_ls": ", ".join(alte_ls) if alte_ls else "–"})

    async def async_step_bremsen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Bremsen (Baustein 2): Lade-Bremse und Entlade-Bremse, je mit eigener Stufe. Akku-Modus, Steuermodus,
        Ladestand, Merker „Bremse greift ein“, Schalter „Laden & Halten“ und die Option „auto“ kommen aus dem Dialog
        „Akku-Steuerung“, die Notstromreserve (leer) aus „Laden & Halten“. Vorgaben aus den alten Automationen."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben, vorgaben_lg = bremsen_vorgaben(self._vorgaben("lade_bremse"), self._vorgaben("lade_grenze"))
        vorgaben = {**self._kopf("lb_leistung"), **vorgaben}
        vorgaben_lg = {"lg_tuerme": tuerme.vorgabe(self.hass), **vorgaben_lg}  # Türme-Sensor wie die Karte finden
        vorgaben_eb = {**self._kopf("eb_leistung"), **self._vorgaben("entlade_bremse")}
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*LADE_BREMSE_ROLLEN, CONF_LADE_BREMSE_SKRIPT, *ENTLADE_BREMSE_ROLLEN, *LADE_GRENZE_ROLLEN,
                        CONF_LADE_GRENZE_SKRIPT):
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in (*ENTLADE_BREMSE_LISTEN, *LADE_GRENZE_LISTEN):
                if opt in neu:
                    neu[opt] = [str(x).strip() for x in (neu[opt] or []) if str(x or "").strip()]
            neu["lb_opt_pv"] = str(neu.get("lb_opt_pv") or "").strip() or LADE_BREMSE_EINSTELLUNGEN["lb_opt_pv"][1]
            if "lb_freigabe" in neu:
                neu["lb_freigabe"] = int(neu["lb_freigabe"])
            for opt in ("eb_max_soc", "eb_ausnahme_tage"):
                if opt in neu:
                    neu[opt] = int(neu[opt])
            if "eb_schwelle" in neu:
                neu["eb_schwelle"] = round(float(neu["eb_schwelle"]), 3)
            if neu.get(CONF_LADE_BREMSE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in LADE_BREMSE_ROLLEN.items())
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in LADE_BREMSE_PFLICHT_GEMEINSAM)):
                errors["base"] = "lade_bremse_unvollstaendig"
            elif neu.get(CONF_ENTLADE_BREMSE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or (o.get("lh_reserve") if opt == "eb_reserve" else vorgabe))
                        for opt, (_f, vorgabe, pflicht) in ENTLADE_BREMSE_ROLLEN.items())
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in ENTLADE_BREMSE_GEMEINSAM)):
                errors["base"] = "entlade_bremse_unvollstaendig"
            elif neu.get(CONF_LADE_GRENZE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in LADE_GRENZE_ROLLEN.items())
                    or any(not (neu.get(opt) or LADE_BREMSE_ROLLEN[opt][1]) for opt in LADE_GRENZE_PFLICHT_BREMSE)
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in LADE_GRENZE_PFLICHT_GEMEINSAM)):
                errors["base"] = "lade_grenze_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (*LADE_BREMSE_ROLLEN, CONF_LADE_BREMSE_SKRIPT, *ENTLADE_BREMSE_ROLLEN, *LADE_GRENZE_ROLLEN,
                            CONF_LADE_GRENZE_SKRIPT):
                    if not data.get(opt):
                        data.pop(opt, None)
                for opt in (*ENTLADE_BREMSE_LISTEN, *LADE_GRENZE_LISTEN):  # leer = wie Laden & Halten
                    if opt in neu and not neu[opt]:
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_lade_bremse(self.hass, jetzt) or []
        alte_eb = altbestand.alte_entlade_bremse(self.hass, jetzt) or []
        alte_lg = altbestand.alte_lade_grenze(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="bremsen", data_schema=_bremsen_schema(
                tuerme.gezeigt(self.hass, {**o, **_flach(user_input)} if user_input else o), tuerme.gezeigt(self.hass, vorgaben),
                tuerme.gezeigt(self.hass, vorgaben_eb), vorgaben_lg),
            errors=errors, description_placeholders={"alte_lb": ", ".join(alte) if alte else "–",
                                                     "alte_eb": ", ".join(alte_eb) if alte_eb else "–",
                                                     "alte_lg": ", ".join(alte_lg) if alte_lg else "–"})

    async def async_step_vollladen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Vollladen-Wächter (Baustein 2): Stufe, Einstellungen, eigene Entitäten. Akku-Modus, Ziel, Ladeleistung,
        Höchstdauer, Schalter „Laden & Halten“ und die Meldung kommen aus dem Dialog „Akku-Steuerung“, der Ladestand auch,
        wenn hier keiner steht. Vorgaben aus der alten Automation „Vollladen“."""
        from .vollladen import vorgabe_eigen  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("vollladen")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in VOLLLADEN_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in _VL_ZAHLEN:
                if opt in neu:
                    x = round(float(neu[opt]), 3)
                    neu[opt] = int(x) if x == int(x) else x
            if neu.get(CONF_VOLLLADEN_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o))
                        for opt, (_f, _v, pflicht) in VOLLLADEN_ROLLEN.items())
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in VOLLLADEN_PFLICHT_GEMEINSAM)):
                errors["base"] = "vollladen_unvollstaendig"
            else:
                data = {**o, **neu}
                _soc_wie_steuerung(data, "vl_soc", "vl_soc" in o or "vl_soc" in vorgaben)
                for opt in VOLLLADEN_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_vollladen(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="vollladen", data_schema=_vollladen_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_vl": ", ".join(alte) if alte else "–"})

    async def async_step_netzladen_sanft(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Sanftes Netzladen (Baustein 3): Stufe, Einstellungen, eigene Entitäten. Akku-Modus, Ladeleistung, Ende,
        Speicher-Steuermodus und Netz-Ladeleistung kommen aus dem Dialog „Akku-Steuerung“. Vorgaben aus der alten
        Automation „Sanftes Netzladen“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = {"ns_tuerme": tuerme.vorgabe(self.hass), **self._vorgaben("sanft")}  # Türme-Sensor wie die Karte
        if user_input is not None:
            neu = _flach(user_input)
            for opt in SANFT_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in _NS_ZAHLEN:
                if opt in neu:
                    x = round(float(neu[opt]), 3)
                    neu[opt] = int(x) if x == int(x) else x
            if neu.get(CONF_SANFT_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in SANFT_ROLLEN.items())
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in SANFT_PFLICHT_GEMEINSAM)):
                errors["base"] = "sanft_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in SANFT_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_sanft(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="netzladen_sanft", data_schema=_sanft_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_ns": ", ".join(alte) if alte else "–"})

    async def async_step_zeitplan(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Zeitplan (Baustein 3): Stufe und die eigenen Helfer. Akku-Modus, Ziel, Ladestand, Laden & Halten, die
        Notstromreserve und das Vollladen kommen aus den anderen Dialogen. Vorgaben aus der alten Automation „Zeitplan“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("zeitplan")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in ZEITPLAN_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            if neu.get(CONF_ZEITPLAN_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in ZEITPLAN_ROLLEN.items())
                    or any(not (o.get(opt) or _zeitplan_vorgabe(opt)) for opt in ZEITPLAN_PFLICHT_GEMEINSAM)):
                errors["base"] = "zeitplan_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in ZEITPLAN_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_zeitplan(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="zeitplan", data_schema=_zeitplan_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_zp": ", ".join(alte) if alte else "–"})

    async def async_step_preisladen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Netzladen nach Strompreis (Z-047, neu in 2.0): Stufe, Preis-Sensor, PV-Prognose, Fenster und Grenzen. Akku-Modus,
        Ziel, Ladestand, Laden & Halten, Notstromreserve, Notstrom-Sensoren, Vollladen und Zeitplan kommen aus den anderen
        Dialogen. Keine Vorgaben aus 1.x (dort gibt es die Funktion nicht)."""
        from .preisladen import vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*PREISLADEN_ROLLEN, CONF_PL_ATTRIBUT):
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in PREISLADEN_ZAHLEN:
                if opt in neu:
                    neu[opt] = _zahl_sauber(neu[opt])
            # leer gelassen = kein Schlüssel: dann gilt „egal“ (nicht der alte Wert)
            neu[CONF_PL_PREIS_MAX] = (_zahl_sauber(neu[CONF_PL_PREIS_MAX]) if neu.get(CONF_PL_PREIS_MAX) is not None
                                      else None)
            if neu.get(CONF_PREISLADEN_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not neu[opt] for opt, (_f, pflicht) in PREISLADEN_ROLLEN.items())
                    or not (neu["pl_prognose_heute"] or neu["pl_prognose_morgen"])
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in PREISLADEN_PFLICHT_GEMEINSAM)):
                errors["base"] = "preisladen_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (*PREISLADEN_ROLLEN, CONF_PL_ATTRIBUT, CONF_PL_PREIS_MAX):
                    if data.get(opt) in (None, ""):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        return self.async_show_form(step_id="preisladen", data_schema=_preisladen_schema(jetzt), errors=errors)

    async def async_step_netzziel(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Netzziel – Spitzen kappen und Einspeisen (Baustein 3): Stufe, Eigenverbrauchs-Optimierung und Ziel-Einspeisung,
        Vorhersage, eigene Helfer. Speicher-Steuermodus, Ladestand, Akku-Modus und Laden & Halten kommen aus dem Dialog
        „Akku-Steuerung“. Vorgaben aus der alten Automation „Spitzen kappen und Einspeisen“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("netzziel")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in NETZZIEL_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            if CONF_NZ_PROGNOSE_MIN in neu:
                x = round(float(neu[CONF_NZ_PROGNOSE_MIN]), 3)
                neu[CONF_NZ_PROGNOSE_MIN] = int(x) if x == int(x) else x
            if neu.get(CONF_NETZZIEL_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in NETZZIEL_ROLLEN.items())
                    or any(not (o.get(opt) or STEUER_ROLLEN[opt][1]) for opt in NETZZIEL_PFLICHT_GEMEINSAM)):
                errors["base"] = "netzziel_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in NETZZIEL_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_netzziel(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="netzziel", data_schema=_netzziel_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_nz": ", ".join(alte) if alte else "–"})

    async def async_step_lastspitzen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Lastspitzen – Monatsspitze und Netzladen begrenzen (Baustein 4): Stufe, Bezugszähler und Netzleistung, eigene
        Helfer. Gemeinsames kommt aus den Dialogen „Akku-Steuerung“, „Netzziel“ und „Sanftes Netzladen“. Vorgaben aus der
        alten Automation „Lastspitzen“."""
        from .lastspitzen import vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("lastspitzen")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in LASTSPITZEN_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            if neu.get(CONF_LASTSPITZEN_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in LASTSPITZEN_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in LASTSPITZEN_PFLICHT_GEMEINSAM)):
                errors["base"] = "lastspitzen_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in LASTSPITZEN_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_lastspitzen(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="lastspitzen", data_schema=_lastspitzen_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_ls": ", ".join(alte) if alte else "–"})

    async def async_step_spitzen_modbus(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Spitzen kappen ohne Web-Zugang (Z-117): Stufe, Schalter und Vorrat (in 1.x im Helfer der Karte), eigene Entitäten,
        Notstrom-Sensoren, Einstellungen. Gemeinsames kommt aus „Akku-Steuerung“, „Bremsen“, „Netzziel“ und „Lastspitzen“. Ohne
        ihren Text-Helfer beginnt die Funktion nie, darum verlangt ihn schon der Dialog. Anlegen kann ihn die Karte (ab Paket 1.79.7)."""
        from .spitzen_modbus import merker, vorgabe_eigen, vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = {**self._kopf("sm_leistung"), **altbestand.spitzen_modbus_schalter(self.hass, o.get("nz_werte_k")),
                    **self._vorgaben("spitzen_modbus")}
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*SPITZEN_MODBUS_ROLLEN, CONF_SPITZEN_MODBUS_SKRIPT, *SPITZEN_MODBUS_TEXTE):
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in SPITZEN_MODBUS_LISTEN:
                neu[opt] = [str(x).strip() for x in (neu.get(opt) or []) if str(x or "").strip()]
            for opt in SPITZEN_MODBUS_EINSTELLUNGEN:
                if opt in neu:
                    neu[opt] = _zahl_sauber(neu[opt])
            an = neu.get(CONF_SPITZEN_MODBUS_STUFE, STUFE_AUS) != STUFE_AUS
            if an and (any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o)) for opt, (_f, _v, pflicht) in SPITZEN_MODBUS_ROLLEN.items())
                       or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in SPITZEN_MODBUS_PFLICHT_GEMEINSAM)):
                errors["base"] = "spitzen_modbus_unvollstaendig"
            elif an and self.hass.states.get(merker(dict(o))) is None:
                errors["base"] = "spitzen_modbus_helfer"
            else:
                data = {**o, **neu}
                # leer oder dasselbe wie dort: nichts Eigenes, sie folgt der anderen Funktion (Kalibrierhilfe, Lastspitzen). Den Wert der
                # alten Automation schlüge der Dialog sonst bei jedem Öffnen wieder vor
                for opt in (*SPITZEN_MODBUS_ERSATZ, "sm_leistung"):
                    if not data.get(opt) or (opt not in vorgaben and data[opt] == vorgabe_eigen(opt, o)):
                        data.pop(opt, None)
                for opt in SPITZEN_MODBUS_LISTEN:  # leer = wie Laden & Halten
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        # nach einem Fehler: Ein geleertes Feld fehlt in der Eingabe und soll leer bleiben, nicht den alten Wert wieder zeigen
        jetzt = {**o, **({**dict.fromkeys(SPITZEN_MODBUS_ROLLEN), **_flach(user_input)} if user_input else {})}
        alte = altbestand.alte_spitzen_modbus(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="spitzen_modbus", data_schema=_spitzen_modbus_schema(
                tuerme.gezeigt(self.hass, jetzt), tuerme.gezeigt(self.hass, vorgaben)), errors=errors,
            description_placeholders={"alte_sm": ", ".join(alte) if alte else "–", "merker": merker(dict(o))})

    async def async_step_reserve(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Reserve nachführen (Baustein 4): Stufe, eigene Entitäten, Notstrom-Sensoren, Einstellungen. Akku-Modus und
        Schalter „Laden & Halten“ kommen aus „Akku-Steuerung“, die Reserve von vorher aus „Laden & Halten“, die Merker
        von Entlade-Bremse und Kalibrierhilfe aus „Bremsen“. Vorgaben aus der alten Automation „Reserve nachführen“."""
        from .reserve import WR_ANDERS, WR_FRONIUS, WR_GEFAHR, einheit, vorgabe_eigen, vorgabe_gemeinsam, wr_art  # noqa: PLC0415
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("reserve")
        wr_name = "–"
        if user_input is not None:
            neu = _flach(user_input)
            for opt in RESERVE_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in RESERVE_LISTEN:
                if opt in neu:
                    neu[opt] = [str(x).strip() for x in (neu[opt] or []) if str(x or "").strip()]
            for opt in RESERVE_EINSTELLUNGEN:
                if opt in neu:
                    x = round(float(neu[opt]), 1)
                    neu[opt] = int(x) if x == int(x) else x
            # Z-064: andere Wechselrichter – nur Zahlen in %, bei Sungrow/SMA/GoodWe nie „Aktiv“, sonst nur mit Häkchen
            res = neu.get("rn_reserve") or vorgabe_eigen("rn_reserve", o)
            art, wr = wr_art(self.hass, res)
            neu[CONF_RN_ANDERER_WR] = bool(neu.get(CONF_RN_ANDERER_WR))
            if art != WR_FRONIUS and res and einheit(self.hass, res) != "%":
                errors["base"] = "reserve_einheit"
            elif neu.get(CONF_RESERVE_STUFE) == STUFE_AKTIV and art == WR_GEFAHR:
                errors["base"] = "reserve_wr_gefahr"
                wr_name = wr or "–"
            elif neu.get(CONF_RESERVE_STUFE) == STUFE_AKTIV and art == WR_ANDERS and not neu[CONF_RN_ANDERER_WR]:
                errors["base"] = "reserve_anderer_wr"
            elif neu.get(CONF_RESERVE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o))
                        for opt, (_f, _v, pflicht) in RESERVE_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in RESERVE_GEMEINSAM)):
                errors["base"] = "reserve_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in RESERVE_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                for opt in RESERVE_LISTEN:  # leer = wie Laden & Halten
                    if opt in neu and not neu[opt]:
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_reserve(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="reserve", data_schema=_reserve_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_rn": ", ".join(alte) if alte else "–", "wr": wr_name})

    async def async_step_winter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Winter-Schonung (Baustein 4): Stufe, eigene Entitäten, Notstrom-Sensoren, Einstellungen. Akku-Modus, Ziel und
        Schalter „Laden & Halten“ kommen aus „Akku-Steuerung“, „Halten bis“ und die Reserve von vorher aus „Laden &
        Halten“, der Merker der Kalibrierhilfe aus „Bremsen“, Helfer und Prüfzeit des Vollladens aus „Vollladen“. Vorgaben
        aus der alten Automation „Winter-Schonung“."""
        from .winter_schonung import vorgabe_eigen, vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("winter")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in WINTER_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in WINTER_LISTEN:
                if opt in neu:
                    neu[opt] = [str(x).strip() for x in (neu[opt] or []) if str(x or "").strip()]
            for opt in WINTER_EINSTELLUNGEN:
                if opt in neu:
                    x = round(float(neu[opt]), 2)
                    neu[opt] = int(x) if x == int(x) else x
            if neu.get(CONF_WINTER_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o))
                        for opt, (_f, _v, pflicht) in WINTER_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in WINTER_PFLICHT_GEMEINSAM)):
                errors["base"] = "winter_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in WINTER_ROLLEN:
                    if not data.get(opt):
                        data.pop(opt, None)
                for opt in WINTER_LISTEN:  # leer = wie Laden & Halten
                    if opt in neu and not neu[opt]:
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_winter(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="winter", data_schema=_winter_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_ws": ", ".join(alte) if alte else "–"})

    async def async_step_kalibrierhilfe(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kalibrierhilfe (Baustein 5): Stufe, eigene Entitäten, Einstellungen. Akku-Modus, Ladestand, Speicher-Steuermodus,
        Merker der Bremse, Schalter „Laden & Halten“ und Option „auto“ kommen aus „Akku-Steuerung“, der Merker
        „Kalibrierhilfe greift ein“ aus „Bremsen“. Vorgaben aus der alten Automation „Kalibrierhilfe“."""
        from .kalibrierhilfe import vorgabe_eigen, vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = {"kh_tuerme": tuerme.vorgabe(self.hass), **self._kopf("kh_leistung"),  # Sensoren wie die Karte finden
                    **self._kopf("kh_spannung", tuerme.SPANNUNG), **self._vorgaben("kalib")}
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*KALIB_ROLLEN, CONF_KALIB_SKRIPT):
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in KALIB_EINSTELLUNGEN:
                if opt in neu:
                    neu[opt] = _zahl_sauber(neu[opt])
            for opt in (*KALIB_ZEITEN, *KALIB_TEXTE):
                if opt in neu:
                    neu[opt] = str(neu[opt] or "").strip()
            if neu.get(CONF_KALIB_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o)) for opt, (_f, _v, pflicht) in KALIB_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in KALIB_PFLICHT_GEMEINSAM)):
                errors["base"] = "kalib_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (*KALIB_ROLLEN, CONF_KALIB_SKRIPT, *KALIB_ZEITEN, *KALIB_TEXTE):
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_kalib(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="kalibrierhilfe", data_schema=_kalib_schema(
                tuerme.gezeigt(self.hass, jetzt if user_input else o), tuerme.gezeigt(self.hass, vorgaben)), errors=errors,
            description_placeholders={"alte_kh": ", ".join(alte) if alte else "–"})

    async def async_step_ausgleich(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ausgleichs-Halten (Baustein 5): Stufe, eigene Entitäten, Notstrom-Sensoren, Einstellungen. Akku-Modus, Ziel,
        Schalter und Merker von „Laden & Halten“ kommen aus „Akku-Steuerung“, „Halten bis“ und Feinwerte aus „Laden &
        Halten“, der Merker der Kalibrierhilfe aus „Bremsen“, Helfer und Prüfzeit des Vollladens aus „Vollladen“.
        Vorgaben aus der alten Automation „Ausgleichs-Halten“."""
        from .ausgleich import vorgabe_eigen, vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("ausgleich")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in AUSGLEICH_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in AUSGLEICH_LISTEN:
                if opt in neu:
                    neu[opt] = [str(x).strip() for x in (neu[opt] or []) if str(x or "").strip()]
            for opt in AUSGLEICH_EINSTELLUNGEN:
                if opt in neu:
                    neu[opt] = _zahl_sauber(neu[opt])
            for opt in AUSGLEICH_ZEITEN:
                if opt in neu:
                    neu[opt] = str(neu[opt] or "").strip()
            if neu.get(CONF_AUSGLEICH_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, o))
                        for opt, (_f, _v, pflicht) in AUSGLEICH_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in AUSGLEICH_PFLICHT_GEMEINSAM)):
                errors["base"] = "ausgleich_unvollstaendig"
            else:
                data = {**o, **neu}
                _soc_wie_steuerung(data, "ag_soc", "ag_soc" in o or "ag_soc" in vorgaben)
                for opt in (*AUSGLEICH_ROLLEN, *AUSGLEICH_ZEITEN):
                    if not data.get(opt):
                        data.pop(opt, None)
                for opt in AUSGLEICH_LISTEN:  # leer = wie Laden & Halten
                    if opt in neu and not neu[opt]:
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        # nach einem Fehler: Ein geleertes Feld fehlt in der Eingabe und soll leer bleiben, nicht den alten Wert wieder zeigen
        jetzt = {**o, **({**dict.fromkeys(AUSGLEICH_ROLLEN), **_flach(user_input)} if user_input else {})}
        alte = altbestand.alte_ausgleich(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="ausgleich",
            data_schema=_ausgleich_schema(jetzt if user_input else dict(o), vorgaben, self.hass, self._entry.entry_id),
            errors=errors, description_placeholders={"alte_ag": ", ".join(alte) if alte else "–"})

    async def async_step_knoepfe(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Knöpfe in Meldungen (Baustein 5): Stufe, Personen, Link in den Meldungen von Vollladen und Laden & Halten.
        Schalter „Laden & Halten“ kommt aus „Akku-Steuerung“, „Vollladen aussetzen bis“ aus „Vollladen“. Vorgaben aus
        den alten Automationen."""
        from .knoepfe import vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("knoepfe")
        if user_input is not None:
            neu = dict(user_input)
            neu[CONF_KNOEPFE_PERSONEN] = [str(x).strip() for x in (neu.get(CONF_KNOEPFE_PERSONEN) or []) if str(x or "").strip()]
            neu[CONF_KNOEPFE_LINK] = str(neu.get(CONF_KNOEPFE_LINK) or "").strip()
            if neu.get(CONF_KNOEPFE_STUFE, STUFE_AUS) != STUFE_AUS and any(
                    not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in KNOEPFE_PFLICHT_GEMEINSAM):
                errors["base"] = "knoepfe_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (CONF_KNOEPFE_PERSONEN, CONF_KNOEPFE_LINK):
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(dict(user_input) if user_input else {})}
        alte = altbestand.alte_knoepfe(self.hass) or []
        return self.async_show_form(
            step_id="knoepfe", data_schema=_knoepfe_schema(jetzt if user_input else dict(o), vorgaben), errors=errors,
            description_placeholders={"alte_kn": ", ".join(alte) if alte else "–"})

    async def async_step_wochenbericht(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wochenbericht (Baustein 5): Stufe, Merker, Sensoren, Stufen der Automatiken, Wochentag, Uhrzeit, Nennkapazität.
        Akku-Modus und Ladestand kommen aus „Akku-Steuerung“, der Link aus „Knöpfe in Meldungen“. Vorgaben aus der alten
        Automation „Akku – Wochenbericht“."""
        from .wochenbericht import vorgabe_eigen, vorgabe_gemeinsam  # noqa: PLC0415 – nur hier gebraucht
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("woche")
        if user_input is not None:
            neu = _flach(user_input)
            for opt in WOCHE_ROLLEN:
                neu[opt] = str(neu.get(opt) or "").strip()
            for opt in WOCHE_LISTEN:
                neu[opt] = [str(x).strip() for x in (neu.get(opt) or []) if str(x or "").strip()]
            if tuple(neu.get("wb_stufen") or ()) in _WB_STUFEN_VORGABE:  # = Vorgabe: leer speichern (ab 1.53.0 zwölf)
                neu["wb_stufen"] = []
            if WOCHE_KAPAZITAET in neu:
                neu[WOCHE_KAPAZITAET] = _zahl_sauber(neu[WOCHE_KAPAZITAET])
            for opt in (WOCHE_TAG, WOCHE_UHRZEIT):
                if opt in neu:
                    neu[opt] = str(neu[opt] or "").strip()
            if neu.get(CONF_WOCHE_STUFE, STUFE_AUS) != STUFE_AUS and (
                    any(pflicht and not (neu[opt] or vorgabe_eigen(opt, self.hass, self._entry.entry_id))
                        for opt, (_f, _v, pflicht) in WOCHE_ROLLEN.items())
                    or any(not (o.get(opt) or vorgabe_gemeinsam(opt)) for opt in WOCHE_PFLICHT_GEMEINSAM)):
                errors["base"] = "woche_unvollstaendig"
            else:
                data = {**o, **neu}
                for opt in (*WOCHE_ROLLEN, *WOCHE_LISTEN, WOCHE_UHRZEIT):  # leer = Vorgabe
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        jetzt = {**o, **(_flach(user_input) if user_input else {})}
        alte = altbestand.alte_wochenbericht(self.hass, jetzt) or []
        return self.async_show_form(
            step_id="wochenbericht",
            data_schema=_woche_schema(jetzt if user_input else dict(o), vorgaben, self.hass, self._entry.entry_id),
            errors=errors, description_placeholders={"alte_wb": ", ".join(alte) if alte else "–",
                                                     "link": str(o.get(CONF_KNOEPFE_LINK) or "–")})

    async def async_step_steuerung(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Akku-Steuerung (Baustein 1): Stufe, Meldung, Entitäten. Vorgaben aus der alten Automation „Akku-Steuerung“."""
        o = self._entry.options
        errors: dict[str, str] = {}
        vorgaben = self._vorgaben("steuerung")
        frei = self._steuer_freigabe(dict(o))
        if user_input is not None:
            neu = _flach(user_input)
            for opt in (*STEUER_ROLLEN, CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT):
                neu[opt] = str(neu.get(opt) or "").strip()
            fremd, trocken = _steuer_eigene(self.hass, self._entry, neu)
            eigene_aktiv = trocken and neu.get(CONF_STEUER_STUFE) == STUFE_AKTIV
            if neu.get(CONF_STEUER_STUFE) != STUFE_AUS and any(  # wie steuerung.rollen(): leer = Vorgabe
                    pflicht and not (neu[opt] or vorgabe) for opt, (_f, vorgabe, pflicht) in STEUER_ROLLEN.items()):
                errors["base"] = "steuer_unvollstaendig"
            elif fremd:
                errors["base"] = fremd
            elif eigene_aktiv and not (frei and frei.frei):
                errors["base"] = "steuer_trocken_aktiv"
            elif eigene_aktiv and not _alle_eigen(self.hass, self._entry, neu):
                errors["base"] = "steuer_gemischt"  # die Steuerung bliebe beim Beobachten
            else:
                data = {**o, **neu}
                for opt in (*STEUER_ROLLEN, CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT):
                    if not data.get(opt):
                        data.pop(opt, None)
                return self.async_create_entry(data=data)
        alte = altbestand.alte_steuerung(self.hass) or []
        return self.async_show_form(
            step_id="steuerung", data_schema=_steuer_schema(self.hass, {**o, **_flach(user_input)} if user_input else dict(o),
                                                            vorgaben, _trockene(self.hass, self._entry)),
            errors=errors, description_placeholders={
                "alte": ", ".join(alte) if alte else "–", "gruende": self._steuer_gruende(frei)})

    def _steuer_gruende(self, frei: _SK.Freigabe | None) -> str:
        if frei is None or frei.frei:
            return ""
        sp = sprache(self.hass.config.language)
        return " ".join(_WR_STEUERN[self._wr_typ()][1].text(g, sp) for g in frei.gruende)

    async def async_step_warnungen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        o = self._entry.options
        if user_input is not None:
            data = dict(o)
            for key, wert in user_input.items():
                if isinstance(wert, dict):  # Abschnitte „Zellwarnung“ / „Frühwarnung“
                    data.update(wert)
                else:
                    data[key] = wert
            link = str(data.get(CONF_WARN_LINK) or "").strip()
            if link:
                data[CONF_WARN_LINK] = link
            else:
                data.pop(CONF_WARN_LINK, None)
            return self.async_create_entry(data=data)
        return self.async_show_form(step_id="warnungen", data_schema=_warn_schema(self.hass, dict(o)))

    async def async_step_meldungen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Eigenes Meldeziel je Funktion (Z-114)."""
        o = dict(self._entry.options)
        if user_input is not None:
            return self.async_create_entry(data={**o, **user_input})
        return self.async_show_form(step_id="meldungen", data_schema=_meldeziel_schema(self.hass, o, altbestand.meldeziele(self.hass)))

    async def async_step_allgemein(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        ph: dict[str, str] = {"ein": "–", "eout": "–", "falsch": "–", "tage": "0", "fehler": "", "typ": "–", "max": "–", "n": "–",
                              **pruefung.zeichen(pruefung.pruefen(self.hass)), **pruefung.links(self.hass)}
        o = self._entry.options
        rt = getattr(self._entry, "runtime_data", None)
        if user_input is not None:
            user_input = _bms_zahl(user_input)
            errors = _check(user_input)
            roh = None if user_input.get(CONF_TAUSCH_LOESCHEN) else user_input.get(CONF_MODUL_TAUSCH)
            tausch = health.tausch_tag(roh)
            if roh and (tausch is None or tausch > dt_util.now().date()):
                errors[CONF_MODUL_TAUSCH] = "tausch_bad"
            ein, eout = user_input.get(CONF_ENERGY_IN), user_input.get(CONF_ENERGY_OUT)
            if not errors and bool(ein) != bool(eout):
                errors["base"] = "energy_both"
            elif not errors and ein and (ein, eout) != (o.get(CONF_ENERGY_IN), o.get(CONF_ENERGY_OUT)) and rt is not None:
                if ein == eout:
                    errors["base"] = "energy_both"
                else:
                    c = await rt.archiv.async_check_energy((ein, eout))
                    if c.get("fehler"):
                        errors["base"], ph["fehler"] = "energy_error", c["fehler"]
                    elif not c.get("ok"):
                        punkt = "," if sprachen.komma(self.hass.config.language) else "."
                        fmt = lambda x: "–" if x is None else f"{x:.2f}".replace(".", punkt)  # noqa: E731
                        errors["base"] = "energy_bad"
                        ph.update(ein=fmt(c["in"]), eout=fmt(c["out"]), tage=str(c["tage"]),
                                  falsch=" / ".join(fmt(x) for x in c["falsch"]))
            logs = str(user_input.get(CONF_LOGS_DIR) or "").strip()
            if not errors and logs and logs != str(o.get(CONF_LOGS_DIR) or "") and rt is not None:
                g = await rt.archiv.async_logs_grund(logs)
                if g:
                    errors["base"] = g[0]
                    ph.update(g[1])
            if not errors:
                data = _mit_adresse({**o, **user_input, CONF_LOGS_DIR: logs}, user_input)
                for key in _ENERGY:  # geleertes Feld = ohne Zähler
                    if not user_input.get(key):
                        data.pop(key, None)
                if not logs:  # geleertes Feld = ohne Tageslogs
                    data.pop(CONF_LOGS_DIR, None)
                data.pop(CONF_TAUSCH_LOESCHEN, None)
                if tausch:
                    data[CONF_MODUL_TAUSCH] = tausch.isoformat()
                else:  # Haken gesetzt oder Feld leer = nie getauscht
                    data.pop(CONF_MODUL_TAUSCH, None)
                return self.async_create_entry(data=data)
        src = o.get(CONF_BMS_SOURCE) or (rt.bms.source if rt else "intern")
        arc = o.get(CONF_ARCHIV_SOURCE) or (rt.archiv.source if rt else "intern")
        cur = user_input if user_input is not None else o
        return self.async_show_form(step_id="allgemein", data_schema=_schema(int(o.get(CONF_POLL, 0)), int(o.get(CONF_BMS, BMS_DEFAULT)),
                                                                        _akku(self.hass, dict(o), user_input), src, arc,
                                                                        {k: cur.get(k) for k in _ENERGY}, str(cur.get(CONF_LOGS_DIR) or ""),
                                                                        cur.get(CONF_MODUL_TAUSCH) or None,
                                                                        bool(cur.get(CONF_TAUSCH_LOESCHEN))),
                                    errors=errors, description_placeholders=ph)
