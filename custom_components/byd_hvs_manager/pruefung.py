"""Prüfung „gefunden / fehlt“ (ab 0.8.0) – eine Funktion für Einrichtungsdialog, Reparatur-Hinweise und Diagnose.

Nur lesen: Liste der Konfigurationseinträge, Entitäts-Register, Zustände. Die Einstellungen von byd_hvs werden dafür
nicht gelesen – die Antwort steht im Register: Welche Sensoren hat byd_hvs angelegt, welche sind deaktiviert, welche
leben. Erkannt wird über Plattform und ``unique_id`` (``byd_<Seriennummer>_tower1_module1``,
``byd_<Seriennummer>_balancing_status_1``), nicht über den Namen der Entität: der lässt sich umbenennen.

„Lebt“ heißt: byd_hvs hat die Entität in diesem Lauf wirklich angelegt. Ein Eintrag, den es nur noch im Register gibt
(Zustand mit ``restored``), zählt nicht – so bleibt nach dem Ausschalten von „Zelldaten pro Modul aggregieren“ kein
falsches „gefunden“ stehen. Lebt noch gar kein Sensor von byd_hvs (Start, Akku nicht erreichbar), wird nichts beurteilt.

Ab 0.9.0 dazu aus den **eigenen** Einstellungen: Fehlt die Adresse des Akkus, obwohl die Integration das BMS-Log selbst
lesen soll? (Liest das Skript des Pakets oder ist das Lesen aus, wird die Adresse nicht gebraucht und nicht beurteilt.)
Und: Gehört eine der vier festen IDs der Kennzahl-Sensoren einem Sensor, den es nur noch im Register gibt (verwaist)?

Ab 1.0.1 (B-055): Sind Kopf-Sensoren von byd_hvs deaktiviert („Modules“, „Module Cell Count“, bei mehreren Türmen auch
„Towers“) und lebt keiner mit derselben Kennung? Die Kennzahl-Sensoren der Integration rechnen dann trotzdem
(kennzahlen.py zählt an den Modul-Sensoren ab), aber Zell-Warnung, Akku-Steuerung (Nennkapazität) und die Vorlagen des
Pakets lesen diese Sensoren.

Ab 2.0 (Z-038): Steht die Zell- oder Frühwarnung von 2.0 auf „Aktiv“ und läuft noch eine alte Warn-Automation derselben
Art (``altbestand.alte_warnungen``), kommt jede Meldung doppelt → Hinweis mit der Liste. Ändert und löscht nichts.

Ab 2.0.0b26 dazu: Das Vollladen steht auf „Aktiv“, aber niemand lädt (Z-123); einer eingeschalteten Funktion fehlt ein
Helfer (Z-175, ``fehlende_helfer.py``); byd_hvs liefert seit längerem keine Werte (Z-181, die Zeit misst ``warnungen.py``).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from . import adresse as akku_adresse, altbestand, fehlende_helfer
from .meldetexte import Meldetext
from .recorder_lesen import dialekt
from .sprachen import logsprache
from .vollladen import ohne_steuerung
from .const import (BMS_DEFAULT, BMS_SERVICE, BYD_DOMAIN, CONF_BMS, CONF_BMS_SOURCE, CONF_FRUEH_STUFE, CONF_HALTEN_STUFE,
                    CONF_ENTLADE_BREMSE_STUFE, CONF_LADE_BREMSE_STUFE, CONF_LADESPERRE_STUFE, CONF_STEUER_STUFE,
                    CONF_LADE_GRENZE_STUFE, LADE_GRENZE_ROLLEN,
                    CONF_NETZZIEL_STUFE, CONF_LASTSPITZEN_STUFE, CONF_SPITZEN_MODBUS_STUFE, CONF_RESERVE_STUFE, CONF_SANFT_STUFE, CONF_WINTER_STUFE, CONF_KALIB_STUFE, CONF_AUSGLEICH_STUFE, CONF_KNOEPFE_STUFE, CONF_WOCHE_STUFE,
                    KALIB_ROLLEN, KALIB_TEXTE, AUSGLEICH_ROLLEN, AUSGLEICH_SUCHE, CONF_VOLLLADEN_STUFE, CONF_ZEITPLAN_STUFE, ENTLADE_BREMSE_ROLLEN, LADE_BREMSE_EINSTELLUNGEN, STEUER_ROLLEN, VOLLLADEN_ROLLEN,
                    CONF_ZELL_STUFE, DOMAIN, KENNZAHL_IDS, NETZZIEL_ROLLEN, LASTSPITZEN_ROLLEN, RESERVE_ROLLEN, WINTER_ROLLEN, STEUER_OPTIONEN, LINK_BYD, LINK_EIGEN, LINKS, STUFE_AKTIV, STUFE_AUS)

_MODUL = re.compile(r"_tower(\d+)_module\d+$")
_MONAT_SPITZE = re.compile(r"^[0-9]{4}:[0-9.]+:[0-9]{6}$")  # ein Eintrag im Helfer „Monatsspitzen“ (wie lastspitzen_kern)
_KOPF = re.compile(r"_(towers|modules|module_cell_count)$")
_BALANCING = re.compile(r"_balancing_status_\d+$")

# Kennungen der Hinweise unter „Reparaturen“ (Texte: strings.json → issues)
BYD_FEHLT = "byd_fehlt"
MODULE_FEHLEN = "module_fehlen"
BALANCING_AUS = "balancing_aus"
ADRESSE_FEHLT = "adresse_fehlt"  # ab 0.9.0
KENNZAHL_VERWAIST = "kennzahl_verwaist"  # ab 0.9.0
KOPF_AUS = "kopf_aus"  # ab 1.0.1
WARN_DOPPELT = "warn_doppelt"  # ab 2.0
STEUER_DOPPELT = "steuer_doppelt"  # ab 2.0, Baustein 1 (Z-031)
HALTEN_DOPPELT = "halten_doppelt"  # ab 2.0, Baustein 1 (Z-031)
HALTEN_OHNE_STEUERUNG = "halten_ohne_steuerung"  # ab 2.0, Baustein 1: niemand führt „Laden aus Netz“ aus
LADESPERRE_DOPPELT = "ladesperre_doppelt"  # ab 2.0, Baustein 2 (Z-031)
LADE_BREMSE_DOPPELT = "lade_bremse_doppelt"  # ab 2.0, Baustein 2 (Z-031)
LADE_BREMSE_HAENGT = "lade_bremse_haengt"  # ab 2.0, Baustein 2: die Bremse greift, aber niemand löst sie
ENTLADE_BREMSE_DOPPELT = "entlade_bremse_doppelt"  # ab 2.0, Baustein 2 (Z-031)
ENTLADE_BREMSE_HAENGT = "entlade_bremse_haengt"  # ab 2.0, Baustein 2: die Reserve ist angehoben, niemand stellt sie zurück
VOLLLADEN_DOPPELT = "vollladen_doppelt"  # ab 2.0, Baustein 2 (Z-031)
SANFT_DOPPELT = "sanft_doppelt"  # ab 2.0, Baustein 3 (Z-031)
ZEITPLAN_DOPPELT = "zeitplan_doppelt"  # ab 2.0, Baustein 3 (Z-031)
NETZZIEL_DOPPELT = "netzziel_doppelt"  # ab 2.0, Baustein 3 (Z-031)
NETZZIEL_HAENGT = "netzziel_haengt"  # ab 2.0, Baustein 3: der Wechselrichter steht auf einem Netzziel, niemand stellt zurück
LASTSPITZEN_DOPPELT = "lastspitzen_doppelt"  # ab 2.0, Baustein 4 (Z-031)
SPITZEN_MODBUS_DOPPELT = "spitzen_modbus_doppelt"  # ab 2.0.0b26 (Z-117)
SPITZEN_MODBUS_HAENGT = "spitzen_modbus_haengt"  # ab 2.0.0b26 (Z-117): Entladen gesperrt oder begrenzt, niemand löst
LASTSPITZEN_HAENGT = "lastspitzen_haengt"  # ab 2.0, Baustein 4: Netz-Ladeleistung begrenzt, Netzladen läuft, niemand führt nach
RESERVE_DOPPELT = "reserve_doppelt"  # ab 2.0, Baustein 4 (Z-031)
WINTER_DOPPELT = "winter_doppelt"  # ab 2.0, Baustein 4 (Z-031)
WINTER_HAENGT = "winter_haengt"  # ab 2.0, Baustein 4: Laden & Halten vorbei, Ziel noch erhöht (Merker „an“), niemand stellt zurück
KALIB_DOPPELT = "kalib_doppelt"  # ab 2.0, Baustein 5 (Z-031)
KALIB_HAENGT = "kalib_haengt"  # ab 2.0, Baustein 5: Entladen begrenzt (Merker an), niemand löst
AUSGLEICH_DOPPELT = "ausgleich_doppelt"  # ab 2.0, Baustein 5 (Z-031)
AUSGLEICH_HAENGT = "ausgleich_haengt"  # ab 2.0, Baustein 5: Durchgang läuft (Ziel verstellt), niemand führt ihn weiter
KNOEPFE_DOPPELT = "knoepfe_doppelt"  # ab 2.0, Baustein 5 (Z-031)
WOCHE_DOPPELT = "woche_doppelt"  # ab 2.0, Baustein 5 (Z-031)
LADE_GRENZE_DOPPELT = "lade_grenze_doppelt"  # ab 2.0 mit der Lade-Grenze aus 1.x 1.53.0 (Z-031)
LADE_GRENZE_HAENGT = "lade_grenze_haengt"  # … der Wechselrichter begrenzt (Merker „an“), niemand löst
RESERVE_HAENGT = "reserve_haengt"  # ab 2.0, Baustein 4: Reserve verstellt (Merker „Aktiv“), niemand führt nach
LASTSPITZEN_ZAEHLT_NICHT = "lastspitzen_zaehlt_nicht"  # ab 2.0, Baustein 4: Monatsspitzen da, aber niemand zählt
AUSGLEICH_SENSOR = "ausgleich_sensor"  # ab 2.0.0b22: „Ziel selbst suchen“ liest einen anderen Ladestand als die Steuerung
AUSGLEICH_SENSOR_FEST = "ausgleich_sensor_fest"  # ab 2.0.0b22: dasselbe ohne Suche (1.x B-226)
VOLLLADEN_HAENGT = "vollladen_haengt"  # ab 2.0, Baustein 2: Vollladen läuft (Eingriff an), niemand stellt die Werte zurück
VOLLLADEN_OHNE_STEUERUNG = "vollladen_ohne_steuerung"  # ab 2.0.0b26 (Z-123): niemand führt „Laden aus Netz“ aus
HELFER_FEHLEN = "helfer_fehlen"  # ab 2.0.0b26 (Z-175)
AKKU_WEG = "akku_weg"  # ab 2.0.0b26 (Z-181): seit AUSFALL_MIN Minuten keine Werte
HINWEISE = (BYD_FEHLT, MODULE_FEHLEN, BALANCING_AUS, ADRESSE_FEHLT, KENNZAHL_VERWAIST, KOPF_AUS, WARN_DOPPELT, STEUER_DOPPELT,
            HALTEN_DOPPELT, HALTEN_OHNE_STEUERUNG, LADESPERRE_DOPPELT, LADE_BREMSE_DOPPELT, LADE_BREMSE_HAENGT,
            ENTLADE_BREMSE_DOPPELT, ENTLADE_BREMSE_HAENGT, VOLLLADEN_DOPPELT, VOLLLADEN_HAENGT, SANFT_DOPPELT,
            ZEITPLAN_DOPPELT, NETZZIEL_DOPPELT, NETZZIEL_HAENGT, LASTSPITZEN_DOPPELT, LASTSPITZEN_HAENGT,
            LASTSPITZEN_ZAEHLT_NICHT, RESERVE_DOPPELT, RESERVE_HAENGT, WINTER_DOPPELT, WINTER_HAENGT, KALIB_DOPPELT,
            KALIB_HAENGT, AUSGLEICH_DOPPELT, AUSGLEICH_HAENGT, KNOEPFE_DOPPELT, WOCHE_DOPPELT, LADE_GRENZE_DOPPELT,
            LADE_GRENZE_HAENGT, AUSGLEICH_SENSOR, AUSGLEICH_SENSOR_FEST, VOLLLADEN_OHNE_STEUERUNG, HELFER_FEHLEN, AKKU_WEG,
            SPITZEN_MODBUS_DOPPELT, SPITZEN_MODBUS_HAENGT)

JA, NEIN, OFFEN = "✓", "✗", "–"


@dataclass(frozen=True)
class Befund:
    """Was gefunden wurde. Zahlen statt Namen – bis auf die deaktivierten Balancing-Sensoren (für den Hinweistext)."""

    byd: bool  # byd_hvs ist eingerichtet (Konfigurationseintrag vorhanden und nicht deaktiviert)
    geladen: bool  # … und geladen
    sensoren: int  # aktivierte Sensoren von byd_hvs im Register
    lebend: int  # davon in diesem Lauf von byd_hvs angelegt
    module: int | None  # lebende Modul-Sensoren; None = noch nicht prüfbar
    balancing: int | None  # aktivierte Balancing-Sensoren; None = byd_hvs fehlt
    balancing_aus: tuple[str, ...]  # deaktivierte Balancing-Sensoren (Entitäts-IDs)
    recorder: bool  # Tagesarchiv möglich: der Recorder von HA läuft (ab 1.0.0 mit jeder Datenbank, vorher nur SQLite)
    recorder_grund: str | None
    # Adresse des Akkus in den eigenen Einstellungen: True/False nur, wenn sie gebraucht wird (die Integration liest
    # das BMS-Log selbst und das Lesen ist an); sonst None. Auch None, solange die Integration nicht eingerichtet ist.
    adresse: bool | None = None
    # Kennzahl-Sensoren (ab 0.9.0), deren feste ID einem fremden Sensor gehört, den es nur noch im Register gibt
    kennzahlen_verwaist: tuple[str, ...] = ()
    # Art der Recorder-Datenbank (ab 1.0.0): sqlite, mysql, postgresql – nur die Art, nie die Adresse
    datenbank: str | None = None
    # deaktivierte Kopf-Sensoren von byd_hvs (ab 1.0.1): Entitäts-IDs; „Towers“ nur bei mehreren Türmen
    kopf_aus: tuple[str, ...] = ()
    # ab 2.0: eingeschaltete alte Warn-Automationen, deren Art in 2.0 auf „Aktiv“ steht (Entitäts-IDs, nur für den Hinweis)
    warn_doppelt: tuple[str, ...] = ()
    # ab 2.0: eingeschaltete alte Automationen „Akku-Steuerung“, während die Steuerung in 2.0 auf „Aktiv“ steht
    steuer_doppelt: tuple[str, ...] = ()
    # ab 2.0: eingeschaltete alte Automationen „Laden & Halten“, während Laden & Halten in 2.0 auf „Aktiv“ steht
    halten_doppelt: tuple[str, ...] = ()
    # ab 2.0: Laden & Halten steht auf „Aktiv“, aber weder die Steuerung von 2.0 („Aktiv“) noch eine alte Automation
    # „Akku-Steuerung“ führt „Laden aus Netz“ aus – das Laden vor dem Halten fände nie statt
    halten_ohne_steuerung: bool = False
    # ab 2.0: eingeschaltete alte Automationen „Ladesperre“, während die Ladesperre in 2.0 auf „Aktiv“ steht
    ladesperre_doppelt: tuple[str, ...] = ()
    # ab 2.0: eingeschaltete alte Lade-Bremsen (Blueprint oder handgeschrieben), während sie in 2.0 auf „Aktiv“ steht
    lade_bremse_doppelt: tuple[str, ...] = ()
    # ab 2.0: der Merker „Bremse greift ein“ ist an und der Wechselrichter begrenzt, aber weder 2.0 („Aktiv“) noch eine
    # alte Lade-Bremse läuft – die PV-Ladeleistung bliebe begrenzt
    lade_bremse_haengt: bool = False
    # ab 2.0: eingeschaltete alte Entlade-Bremsen (Blueprint oder handgeschrieben), während sie in 2.0 auf „Aktiv“ steht
    entlade_bremse_doppelt: tuple[str, ...] = ()
    # ab 2.0: der Merker „Entlade-Bremse Eingriff“ ist an (die Notstromreserve ist angehoben), aber weder 2.0 („Aktiv“)
    # noch eine alte Entlade-Bremse läuft – die Reserve bliebe oben
    entlade_bremse_haengt: bool = False
    # ab 2.0: eingeschaltete alte Vollladen-Wächter (Blueprint oder handgeschrieben), während er in 2.0 auf „Aktiv“ steht
    vollladen_doppelt: tuple[str, ...] = ()
    # ab 2.0: der Merker „Vollladen Eingriff“ ist an, aber weder 2.0 („Aktiv“) noch ein alter Wächter läuft – Ziel 100 %,
    # Leistung und Höchstdauer blieben verstellt
    vollladen_haengt: bool = False
    sanft_doppelt: tuple[str, ...] = ()
    zeitplan_doppelt: tuple[str, ...] = ()
    netzziel_doppelt: tuple[str, ...] = ()
    # ab 2.0: laut Merker steht die Eigenverbrauchs-Optimierung auf einem festen Wert, aber weder 2.0 („Aktiv“) noch eine
    # alte Automation läuft – der Wechselrichter behielte ihn (lädt weiter aus dem Netz oder speist bis zur Reserve ein)
    netzziel_haengt: bool = False
    lastspitzen_doppelt: tuple[str, ...] = ()
    # ab 2.0: laut Merker ist die Netz-Ladeleistung begrenzt und das Netzladen läuft, aber weder 2.0 („Aktiv“) noch eine
    # alte Automation „Lastspitzen“ läuft – die Ladung bliebe bis zu ihrem Ende begrenzt
    lastspitzen_haengt: bool = False
    # ab 2.0: im Helfer „Monatsspitzen“ stehen Werte, aber weder 2.0 („Aktiv“) noch eine alte Automation zählt weiter
    lastspitzen_zaehlt_nicht: bool = False
    reserve_doppelt: tuple[str, ...] = ()
    reserve_haengt: bool = False
    winter_doppelt: tuple[str, ...] = ()
    # ab 2.0: laut Merker hat die Winter-Schonung Laden & Halten gestartet, es ist vorbei und das Ziel steht noch auf
    # dem Winter-Wert – aber weder 2.0 („Aktiv“) noch eine alte Automation stellt es zurück
    winter_haengt: bool = False
    kalib_doppelt: tuple[str, ...] = ()
    # ab 2.0: die Kalibrierhilfe begrenzt das Entladen (Merker an, Steuermodus „Entladebegrenzung“), aber weder 2.0
    # („Aktiv“) noch eine alte Automation löst – der Akku bliebe begrenzt
    kalib_haengt: bool = False
    ausgleich_doppelt: tuple[str, ...] = ()
    # ab 2.0: laut Merker läuft ein Durchgang und das Ziel steht auf seinem Wert, aber weder 2.0 („Aktiv“) noch eine
    # alte Automation führt ihn weiter – das Ziel bliebe verstellt
    ausgleich_haengt: bool = False
    knoepfe_doppelt: tuple[str, ...] = ()
    woche_doppelt: tuple[str, ...] = ()
    # ab 2.0 mit der Lade-Grenze (1.x 1.53.0): eingeschaltete alte Lade-Grenzen, während sie in 2.0 auf „Aktiv“ steht
    lade_grenze_doppelt: tuple[str, ...] = ()
    # … ihr Merker steht auf „an“ und der Steuermodus auf „PV-Ladebegrenzung“, aber weder 2.0 („Aktiv“) noch eine alte
    # Lade-Grenze läuft – die Ladeleistung aus PV bliebe begrenzt (auch die Lade-Bremse gibt dann an niemanden zurück)
    lade_grenze_haengt: bool = False
    # ab 2.0.0b22: „Ziel selbst suchen“ ist an, aber das Ausgleichs-Halten liest einen anderen Ladestand als Steuerung und
    # Laden & Halten (die beiden Entitäts-IDs): Liegt seiner höher, kann das gesuchte Ziel über dem der Steuerung liegen –
    # dann lädt sie kurz aus dem Netz, und der Durchgang bricht ab
    ausgleich_sensor: tuple[str, ...] = ()
    ausgleich_sensor_fest: tuple[str, ...] = ()
    # ab 2.0.0b26 (Z-123): Vollladen steht im Dialog und in der Karte auf „Aktiv“, aber weder die Steuerung von 2.0 („Aktiv“)
    # noch eine alte Automation „Akku-Steuerung“ führt „Laden aus Netz“ aus
    vollladen_ohne_steuerung: bool = False
    # ab 2.0.0b26 (Z-175): (Option, Entitäts-ID) der Pflicht-Helfer, die einer eingeschalteten Funktion fehlen
    helfer_fehlen: tuple[tuple[str, str], ...] = ()
    akku_weg: bool = False  # ab 2.0.0b26 (Z-181)
    spitzen_modbus_doppelt: tuple[str, ...] = ()  # ab 2.0.0b26 (Z-117)
    # … ihr Merker steht auf „an“ und der Wechselrichter sperrt oder begrenzt das Entladen, aber weder 2.0 („Aktiv“) noch eine alte
    # Automation löst: Der Akku entlädt nicht mehr
    spitzen_modbus_haengt: bool = False

    def as_dict(self) -> dict:
        # Automationen nur als Zahl: ihre Namen gehören nicht in die Diagnose
        return {**asdict(self), "balancing_aus": list(self.balancing_aus), "kennzahlen_verwaist": list(self.kennzahlen_verwaist),
                "kopf_aus": list(self.kopf_aus), "warn_doppelt": len(self.warn_doppelt),
                "steuer_doppelt": len(self.steuer_doppelt), "halten_doppelt": len(self.halten_doppelt),
                "ladesperre_doppelt": len(self.ladesperre_doppelt), "lade_bremse_doppelt": len(self.lade_bremse_doppelt),
                "entlade_bremse_doppelt": len(self.entlade_bremse_doppelt), "vollladen_doppelt": len(self.vollladen_doppelt),
                "sanft_doppelt": len(self.sanft_doppelt), "zeitplan_doppelt": len(self.zeitplan_doppelt),
                "netzziel_doppelt": len(self.netzziel_doppelt), "lastspitzen_doppelt": len(self.lastspitzen_doppelt),
                "reserve_doppelt": len(self.reserve_doppelt), "winter_doppelt": len(self.winter_doppelt),
                "kalib_doppelt": len(self.kalib_doppelt), "ausgleich_doppelt": len(self.ausgleich_doppelt),
                "knoepfe_doppelt": len(self.knoepfe_doppelt), "woche_doppelt": len(self.woche_doppelt),
                "lade_grenze_doppelt": len(self.lade_grenze_doppelt), "ausgleich_sensor": bool(self.ausgleich_sensor),
                "ausgleich_sensor_fest": bool(self.ausgleich_sensor_fest),
                "spitzen_modbus_doppelt": len(self.spitzen_modbus_doppelt),
                "helfer_fehlen": [opt for opt, _eid in self.helfer_fehlen]}  # selbst gewählte IDs können Namen enthalten


def db_path(hass: HomeAssistant) -> tuple[str | None, str | None]:
    """Ort für das Tagesarchiv – oder der Grund, warum es nicht geht.

    Ab 1.0.0 liest die Integration nur über den Recorder von HA (recorder_lesen), mit SQLite, MariaDB/MySQL oder
    PostgreSQL. Der Pfad ist nur noch ein Ort im Konfigurationsordner (archiv_core prüft daran, dass Tageslogs nicht
    unter /config/www landen); geöffnet wird er nie. Grund nur, wenn der Recorder nicht läuft."""
    if "recorder" not in hass.config.components:
        return None, Meldetext("recorder_aus")
    return hass.config.path("home-assistant_v2.db"), None


@callback
def adresse_da(hass: HomeAssistant) -> bool | None:
    """Steht die Adresse des Akkus in den eigenen Einstellungen? None = wird nicht gebraucht (oder nicht eingerichtet)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return None
    o = eigen.options
    try:
        stunden = int(o.get(CONF_BMS, BMS_DEFAULT) or 0)
    except (TypeError, ValueError):
        stunden = 0
    quelle = o.get(CONF_BMS_SOURCE)
    if quelle not in ("intern", "skript"):  # wie BmsScheduler.source: ohne Einstellung liest das Skript, wenn es da ist
        quelle = "skript" if hass.services.has_service(*BMS_SERVICE) else "intern"
    if quelle != "intern" or stunden <= 0:
        return None
    return akku_adresse.aus_optionen(o)[0] is not None


@callback
def kennzahlen_verwaist(hass: HomeAssistant) -> tuple[str, ...]:
    """Feste IDs der Kennzahl-Sensoren, die einem fremden Sensor gehören, den es nur noch im Register gibt.

    So sieht es aus, wenn das YAML-Paket ``byd_akku_zellen.yaml`` entfernt wurde: Die Einträge (mit ``unique_id``)
    bleiben stehen, niemand liefert Werte, und die Integration belegt die ID nicht (kennzahlen.py). Ein deaktivierter
    Sensor zählt nicht – das war eine Entscheidung des Nutzers.
    """
    register = er.async_get(hass)
    out = []
    for eid in KENNZAHL_IDS.values():
        e = register.async_get(eid)
        if e is None or e.platform == DOMAIN or e.disabled_by:
            continue
        st = hass.states.get(eid)
        if st is not None and st.attributes.get("restored"):
            out.append(eid)
    return tuple(out)


@callback
def warn_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Warn-Automationen, die noch laufen, obwohl dieselbe Warnung in 2.0 auf „Aktiv“ steht."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return ()
    aktiv = {art for art, opt in ((altbestand.ZELL, CONF_ZELL_STUFE), (altbestand.FRUEH, CONF_FRUEH_STUFE))
             if eigen.options.get(opt) == STUFE_AKTIV}
    if not aktiv:
        return ()
    alt = altbestand.alte_warnungen(hass)
    return tuple(sorted({e for art in aktiv for e in alt.get(art, [])}))


@callback
def steuer_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Akku-Steuerung“, die noch laufen, obwohl die Steuerung in 2.0 auf „Aktiv“ steht (Z-031).
    Solange es sie gibt, arbeitet 2.0 nur als „Nur beobachten“ (steuerung.py)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_STEUER_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_steuerung(hass) or ())


@callback
def halten_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Laden & Halten“, die noch laufen, obwohl Laden & Halten in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_HALTEN_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_halten(hass) or ())


@callback
def ladesperre_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Ladesperre“, die noch laufen, obwohl die Ladesperre in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LADESPERRE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_ladesperre(hass) or ())


@callback
def lade_bremse_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Lade-Bremsen, die noch laufen, obwohl die Lade-Bremse in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LADE_BREMSE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_lade_bremse(hass, eigen.options) or ())


@callback
def lade_bremse_haengt(hass: HomeAssistant) -> bool:
    """Die Bremse greift (Merker an, Steuermodus „PV-Ladebegrenzung“), aber niemand kann sie lösen: 2.0 steht nicht auf
    „Aktiv“ (z. B. im Dialog ausgeschaltet, während sie bremste) und keine alte Lade-Bremse ist an. Unklar = kein
    Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LADE_BREMSE_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    merker = str(o.get("st_bremse") or STEUER_ROLLEN["st_bremse"][1] or "")
    steuermodus = str(o.get("st_steuermodus") or "")
    opt = str(o.get("lb_opt_pv") or LADE_BREMSE_EINSTELLUNGEN["lb_opt_pv"][1])
    m, s = hass.states.get(merker), hass.states.get(steuermodus) if steuermodus else None
    if m is None or m.state != "on" or s is None or s.state != opt:
        return False
    alte = altbestand.alte_lade_bremse(hass, o)
    return alte is not None and not alte



@callback
def lade_grenze_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Lade-Grenzen, die noch laufen, obwohl die Lade-Grenze in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LADE_GRENZE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_lade_grenze(hass, eigen.options) or ())


@callback
def lade_grenze_haengt(hass: HomeAssistant) -> bool:
    """Die Lade-Grenze begrenzt (Merker „an“, Steuermodus „PV-Ladebegrenzung“), aber niemand kann sie lösen: 2.0 steht
    nicht auf „Aktiv“ und keine alte Lade-Grenze ist an. Unklar (Merker kein JSON, Steuermodus unbekannt) = kein
    Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LADE_GRENZE_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    merker = str(o.get("lg_merker") or LADE_GRENZE_ROLLEN["lg_merker"][1] or "")
    steuermodus = str(o.get("st_steuermodus") or "")
    opt = str(o.get("lb_opt_pv") or LADE_BREMSE_EINSTELLUNGEN["lb_opt_pv"][1])
    m, s = hass.states.get(merker), hass.states.get(steuermodus) if steuermodus else None
    if m is None or s is None or s.state != opt or not m.state.startswith("{"):
        return False
    try:
        an = json.loads(m.state).get("s") == "an"
    except (ValueError, AttributeError):
        return False
    if not an:
        return False
    alte = altbestand.alte_lade_grenze(hass, o)
    return alte is not None and not alte


@callback
def entlade_bremse_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Entlade-Bremsen, die noch laufen, obwohl die Entlade-Bremse in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_ENTLADE_BREMSE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_entlade_bremse(hass, eigen.options) or ())


@callback
def entlade_bremse_haengt(hass: HomeAssistant) -> bool:
    """Die Entlade-Bremse hat die Notstromreserve angehoben (Merker „Eingriff“ an), aber niemand stellt sie zurück: 2.0
    steht nicht auf „Aktiv“ und keine alte Entlade-Bremse ist an. Unklar = kein Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_ENTLADE_BREMSE_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    m = hass.states.get(str(o.get("eb_eingriff") or ENTLADE_BREMSE_ROLLEN["eb_eingriff"][1]))
    if m is None or m.state != "on":
        return False
    alte = altbestand.alte_entlade_bremse(hass, o)
    return alte is not None and not alte


@callback
def vollladen_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Vollladen-Wächter, die noch laufen, obwohl der Wächter in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_VOLLLADEN_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_vollladen(hass, eigen.options) or ())


@callback
def vollladen_haengt(hass: HomeAssistant) -> bool:
    """Der Wächter lädt (Merker „Eingriff“ an), aber niemand beendet es und stellt Ziel, Leistung und Höchstdauer
    zurück: 2.0 steht nicht auf „Aktiv“ und keine alte Automation „Vollladen“ ist an. Unklar = kein Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_VOLLLADEN_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    m = hass.states.get(str(o.get("vl_eingriff") or VOLLLADEN_ROLLEN["vl_eingriff"][1]))
    if m is None or m.state != "on":
        return False
    alte = altbestand.alte_vollladen(hass, o)
    return alte is not None and not alte


@callback
def sanft_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Sanftes Netzladen“, die noch laufen, obwohl es in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_SANFT_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_sanft(hass, eigen.options) or ())


@callback
def zeitplan_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Zeitplan“, die noch laufen, obwohl er in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_ZEITPLAN_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_zeitplan(hass, eigen.options) or ())


@callback
def netzziel_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Spitzen kappen und Einspeisen“, die noch laufen, obwohl Netzziel in 2.0 auf „Aktiv“ steht."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_NETZZIEL_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_netzziel(hass, eigen.options) or ())


@callback
def netzziel_haengt(hass: HomeAssistant) -> bool:
    """Laut Merker „Netzziel“ ist ein Wert gesetzt (w ≠ 0), aber niemand stellt zurück: 2.0 steht nicht auf „Aktiv“ und
    keine alte Automation „Spitzen kappen und Einspeisen“ ist an. Unklar = kein Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_NETZZIEL_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("nz_merker") or NETZZIEL_ROLLEN["nz_merker"][1]))
    if st is None or not st.state.startswith("{"):
        return False
    try:
        m = json.loads(st.state)
        w = int(float(m.get("w", 0))) if isinstance(m, dict) else 0
    except (ValueError, TypeError):
        return False
    if w == 0:
        return False
    alte = altbestand.alte_netzziel(hass, o)
    return alte is not None and not alte


@callback
def lastspitzen_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Lastspitzen“, die noch laufen, obwohl Lastspitzen in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_LASTSPITZEN_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_lastspitzen(hass, eigen.options) or ())


def _niemand_lastspitzen(hass: HomeAssistant, o: dict) -> bool:
    """Weder 2.0 („Aktiv“) noch eine eingeschaltete alte Automation „Lastspitzen“. Nicht prüfbar = False."""
    if o.get(CONF_LASTSPITZEN_STUFE) == STUFE_AKTIV:
        return False
    alte = altbestand.alte_lastspitzen(hass, o)
    return alte is not None and not alte


@callback
def lastspitzen_haengt(hass: HomeAssistant) -> bool:
    """Laut Merker „Lastspitzen“ ist die Netz-Ladeleistung begrenzt (g > 0) und das Netzladen läuft gerade (Akku-Modus
    „Laden aus Netz“ und Speicher-Steuermodus auf der Option dafür), aber niemand führt nach. Ohne laufendes Netzladen
    kein Hinweis: dann bleibt g im Merker stehen, schadet aber nicht (die nächste Ladung setzt die Steuerung). Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("sp_merker") or LASTSPITZEN_ROLLEN["sp_merker"][1]))
    if st is None or not st.state.startswith("{"):
        return False
    try:
        m = json.loads(st.state)
        g = int(float(m.get("g", 0))) if isinstance(m, dict) else 0
    except (ValueError, TypeError):
        return False
    modus = hass.states.get(str(o.get("st_modus") or STEUER_ROLLEN["st_modus"][1]))
    steuer = hass.states.get(str(o.get("st_steuermodus") or ""))
    laden = str(o.get("st_opt_laden") or STEUER_OPTIONEN["st_opt_laden"][1])
    if g <= 0 or modus is None or modus.state != "Laden aus Netz" or steuer is None or steuer.state != laden:
        return False
    return _niemand_lastspitzen(hass, o)


@callback
def lastspitzen_zaehlt_nicht(hass: HomeAssistant) -> bool:
    """Im Helfer „Monatsspitzen“ steht mindestens ein Monat, aber niemand zählt weiter: 2.0 nicht „Aktiv“ (bei „Nur
    beobachten“ zählt es nur zum Schein) und keine alte Automation „Lastspitzen“ an. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("sp_monate") or LASTSPITZEN_ROLLEN["sp_monate"][1]))
    if st is None or not any(_MONAT_SPITZE.match(x) for x in st.state.split()):
        return False
    return _niemand_lastspitzen(hass, o)



@callback
def reserve_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Reserve nachführen“, die noch laufen, obwohl Reserve nachführen in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_RESERVE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_reserve(hass, eigen.options) or ())


@callback
def reserve_haengt(hass: HomeAssistant) -> bool:
    """Laut Merker „Reserve nachführen“ führt jemand die Reserve „Aktiv“ nach und sie steht nicht mehr auf dem Wert von
    vorher (g ≠ v) – aber niemand führt nach: 2.0 nicht „Aktiv“ und keine alte Automation an. Dann bleibt die Reserve
    stehen; „Aus“ stellt sie nicht zurück, PV bringt sie nicht auf den Startwert. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("rn_merker") or RESERVE_ROLLEN["rn_merker"][1]))
    if st is None or not st.state.startswith("{"):
        return False
    try:
        m = json.loads(st.state)
        if not isinstance(m, dict) or m.get("m") != "a" or int(float(m.get("g"))) == int(float(m.get("v"))):
            return False
    except (ValueError, TypeError):
        return False
    if o.get(CONF_RESERVE_STUFE) == STUFE_AKTIV:
        return False
    alte = altbestand.alte_reserve(hass, o)
    return alte is not None and not alte


@callback
def winter_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Winter-Schonung“, die noch laufen, obwohl die Winter-Schonung in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_WINTER_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_winter(hass, eigen.options) or ())


@callback
def winter_haengt(hass: HomeAssistant) -> bool:
    """Laut Merker „Winter-Schonung“ hat sie Laden & Halten gestartet (s = an), Laden & Halten ist aus und das Ziel steht
    noch auf dem Winter-Wert (g), der Wert von vorher (z) ist gemerkt – aber niemand stellt zurück: 2.0 nicht „Aktiv“ und
    keine alte Automation an. Dann bliebe das Ziel oben. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("ws_merker") or WINTER_ROLLEN["ws_merker"][1]))
    halten = hass.states.get(str(o.get("st_halten") or STEUER_ROLLEN["st_halten"][1]))
    ziel = hass.states.get(str(o.get("st_ziel") or STEUER_ROLLEN["st_ziel"][1]))
    if st is None or not st.state.startswith("{") or halten is None or halten.state != "off" or ziel is None:
        return False
    try:
        m = json.loads(st.state)
        if (not isinstance(m, dict) or m.get("s") != "an" or float(m.get("z")) < 10
                or float(ziel.state) != float(m.get("g"))):
            return False
    except (ValueError, TypeError):
        return False
    if o.get(CONF_WINTER_STUFE) == STUFE_AKTIV:
        return False
    alte = altbestand.alte_winter(hass, o)
    return alte is not None and not alte


@callback
def kalib_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Kalibrierhilfe“, die noch laufen, obwohl die Kalibrierhilfe in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_KALIB_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_kalib(hass, eigen.options) or ())


@callback
def kalib_haengt(hass: HomeAssistant) -> bool:
    """Die Kalibrierhilfe greift (Merker an, Steuermodus „Entladebegrenzung“), aber niemand kann lösen: 2.0 steht nicht
    auf „Aktiv“ und keine alte Kalibrierhilfe ist an. Unklar = kein Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_KALIB_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    merker = str(o.get("eb_kalib") or ENTLADE_BREMSE_ROLLEN["eb_kalib"][1] or "")
    steuermodus = str(o.get("st_steuermodus") or "")
    opt = str(o.get("kh_opt_grenze") or KALIB_TEXTE["kh_opt_grenze"][1])
    m, s = hass.states.get(merker), hass.states.get(steuermodus) if steuermodus else None
    if m is None or m.state != "on" or s is None or s.state != opt:
        return False
    alte = altbestand.alte_kalib(hass, o)
    return alte is not None and not alte


@callback
def spitzen_modbus_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Spitzen kappen ohne Web-Zugang“, die noch laufen, obwohl sie in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_SPITZEN_MODBUS_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_spitzen_modbus(hass, eigen.options) or ())


@callback
def spitzen_modbus_haengt(hass: HomeAssistant) -> bool:
    """„Spitzen kappen ohne Web-Zugang“ sperrt oder begrenzt das Entladen (ihr Merker, und der Steuermodus gehört keiner anderen
    Funktion), aber niemand kann lösen: 2.0 steht nicht auf „Aktiv“ und keine alte Automation ist an. Unklar = kein Hinweis. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_SPITZEN_MODBUS_STUFE) == STUFE_AKTIV:
        return False
    from . import zuruecksetzen, zuruecksetzen_kern as ZK  # noqa: PLC0415 – vermeidet einen Kreis beim Laden

    def zustand(eid: str) -> str | None:
        st = hass.states.get(eid)
        return st.state if st is not None else None

    r = zuruecksetzen.rollen(hass, eigen)
    if not ZK.sm_steht(zustand, r) or zustand(r.steuermodus or "") in (None, *ZK.FEHLT):
        return False
    alte = altbestand.alte_spitzen_modbus(hass, eigen.options)
    return alte is not None and not alte


@callback
def ausgleich_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Ausgleichs-Halten“, die noch laufen, obwohl es in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_AUSGLEICH_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_ausgleich(hass, eigen.options) or ())


@callback
def knoepfe_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Akku – Knöpfe in Meldungen“, die noch laufen, obwohl die Knöpfe in 2.0 auf „Aktiv“ stehen (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_KNOEPFE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_knoepfe(hass) or ())


@callback
def woche_doppelt(hass: HomeAssistant) -> tuple[str, ...]:
    """Alte Automationen „Akku – Wochenbericht“, die noch laufen, obwohl er in 2.0 auf „Aktiv“ steht (Z-031)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_WOCHE_STUFE) != STUFE_AKTIV:
        return ()
    return tuple(altbestand.alte_wochenbericht(hass, eigen.options) or ())


@callback
def ausgleich_haengt(hass: HomeAssistant) -> bool:
    """Laut Merker „Ausgleichs-Halten“ läuft ein Durchgang (laden/senken/fenster/ende), das Ziel steht auf seinem Wert (g)
    und der Wert von vorher (z) ist gemerkt – aber niemand führt ihn weiter: 2.0 nicht „Aktiv“ und keine alte
    Automation an. Dann bliebe das Ziel verstellt. Nur gelesen."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_AUSGLEICH_STUFE) == STUFE_AKTIV:
        return False
    o = eigen.options
    st = hass.states.get(str(o.get("ag_merker") or AUSGLEICH_ROLLEN["ag_merker"][1]))
    ziel = hass.states.get(str(o.get("st_ziel") or STEUER_ROLLEN["st_ziel"][1]))
    if st is None or not st.state.startswith("{") or ziel is None:
        return False
    try:
        m = json.loads(st.state)
        if (not isinstance(m, dict) or m.get("s") not in ("laden", "senken", "fenster", "ende") or float(m.get("z")) < 10
                or float(ziel.state) != float(m.get("g"))):
            return False
    except (ValueError, TypeError):
        return False
    alte = altbestand.alte_ausgleich(hass, o)
    return alte is not None and not alte


@callback
def ausgleich_sensor(hass: HomeAssistant, mit_suche: bool = True) -> tuple[str, ...]:
    """(Ladestand des Ausgleichs-Haltens, Ladestand der Steuerung), wenn sie verschieden sind und „Ziel selbst suchen“ an ist
    (der Feinwert ``a`` der Karte geht vor die Option, wie im Kern); sonst (). Nur wenn 2.0 beide Funktionen führt: Hält noch
    die alte Automation (oder ist das nicht prüfbar), zählt deren Ladestand, und der Rat „Feld leeren“ könnte falsch sein.
    ``mit_suche=False``: ebenso, wenn die Suche aus ist – dann genügt schon etwa 1 Punkt Unterschied, und der Durchgang kommt
    nicht ins Fenster oder bricht ab (1.x B-226, dort am Modell gerechnet). Steht die Stufe in der Karte auf „Aus“, beginnt
    kein Durchgang: dann (), wie in der Karte von 1.x."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or any(eigen.options.get(k) in (None, STUFE_AUS) for k in (CONF_AUSGLEICH_STUFE, CONF_HALTEN_STUFE)):
        return ()
    if altbestand.alte_halten(hass) != []:
        return ()
    o = eigen.options
    stufe = hass.states.get(str(o.get("ag_stufe") or AUSGLEICH_ROLLEN["ag_stufe"][1]))
    if stufe is not None and stufe.state == "Aus":
        return ()
    st = hass.states.get(str(o.get("ag_werte") or AUSGLEICH_ROLLEN["ag_werte"][1]))
    try:
        a = json.loads(st.state).get("a") if st is not None and st.state.startswith("{") else None
    except ValueError:
        a = None
    suche = True if a in [1, "1", "true", "on"] else False if a in [0, "0", "false", "off"] else o.get(AUSGLEICH_SUCHE) is True
    steuerung = str(o.get("st_soc") or STEUER_ROLLEN["st_soc"][1]).strip()
    eigener = str(o.get("ag_soc") or steuerung).strip()
    return (eigener, steuerung) if suche is mit_suche and eigener != steuerung else ()


@callback
def halten_ohne_steuerung(hass: HomeAssistant) -> bool:
    """Laden & Halten „Aktiv“, aber niemand stellt beim „Laden aus Netz“ den Wechselrichter um: weder die Steuerung von
    2.0 auf „Aktiv“ noch eine eingeschaltete alte Automation „Akku-Steuerung“. Unklar (nicht prüfbar) = kein Hinweis."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if eigen is None or eigen.options.get(CONF_HALTEN_STUFE) != STUFE_AKTIV:
        return False
    if eigen.options.get(CONF_STEUER_STUFE) == STUFE_AKTIV:
        return False
    alte = altbestand.alte_steuerung(hass)
    return alte is not None and not alte


@callback
def vollladen_ohne_steuerung(hass: HomeAssistant) -> bool:
    """Vollladen „Aktiv“ (im Dialog und in der Karte), aber niemand stellt beim „Laden aus Netz“ den Wechselrichter um – wie
    ``halten_ohne_steuerung``. Am eigenen Kostal oder SMA lädt der Wächter selbst oder erinnert nur (Z-218): kein Hinweis."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    if (eigen is None or eigen.options.get(CONF_VOLLLADEN_STUFE) != STUFE_AKTIV
            or eigen.options.get(CONF_STEUER_STUFE) == STUFE_AKTIV):
        return False
    o = eigen.options
    karte = hass.states.get(str(o.get("vl_stufe") or VOLLLADEN_ROLLEN["vl_stufe"][1]))
    if karte is None or karte.state != "Aktiv" or ohne_steuerung(hass, o):
        return False
    alte = altbestand.alte_steuerung(hass)
    return alte is not None and not alte


@callback
def helfer_fehlen(hass: HomeAssistant) -> tuple[tuple[str, str], ...]:
    """Pflicht-Helfer, die einer eingeschalteten und laufenden Funktion fehlen (Regeln: fehlende_helfer.py). Ein Helfer, den
    es nur noch im Register gibt (``restored``), fehlt auch."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    laufzeit = getattr(eigen, "runtime_data", None)
    if eigen is None or laufzeit is None:
        return ()

    def zustand(eid: str) -> str | None:
        st = hass.states.get(eid)
        return None if st is None or st.attributes.get("restored") else st.state

    an = [name for name in fehlende_helfer.FUNKTIONEN if (t := getattr(laufzeit, name, None)) is not None
          and t.stufe != STUFE_AUS and t.kern is not None]
    return fehlende_helfer.fehlende(dict(eigen.options), an, zustand)


@callback
def akku_da(hass: HomeAssistant) -> bool | None:
    """Liefert byd_hvs gerade Werte (Z-181)? False: Bei einem eingerichteten Eintrag gibt kein einziger aktiver Sensor etwas
    her, oder byd_hvs hat dort noch keine Sensoren und versucht den Start immer wieder. „Unbekannt“ zählt als Wert. None:
    byd_hvs ist nicht eingerichtet oder hat keinen aktiven Sensor. byd_hvs meldet Ausfälle erst ab 0.9.0."""
    register, erg = er.async_get(hass), None
    for eintrag in hass.config_entries.async_entries(BYD_DOMAIN):
        if eintrag.disabled_by:
            continue
        sensoren = [e.entity_id for e in er.async_entries_for_config_entry(register, eintrag.entry_id)
                    if e.domain == "sensor" and not e.disabled_by]
        if not sensoren:
            if eintrag.state is ConfigEntryState.SETUP_RETRY:
                return False
            continue
        zustaende = (hass.states.get(e) for e in sensoren)
        if not any(s is not None and s.state != "unavailable" and not s.attributes.get("restored") for s in zustaende):
            return False
        erg = True
    return erg


@callback
def akku_weg(hass: HomeAssistant) -> bool:
    """byd_hvs liefert schon länger keine Werte (die Zeit misst warnungen.py)."""
    eigen = next((e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by), None)
    warnungen = getattr(getattr(eigen, "runtime_data", None), "warnungen", None)
    return warnungen is not None and warnungen.ausfall.lange


@callback
def pruefen(hass: HomeAssistant) -> Befund:
    """Der Stand jetzt. Ändert nichts."""
    eintraege = [e for e in hass.config_entries.async_entries(BYD_DOMAIN) if not e.disabled_by]
    grund = db_path(hass)[1]
    adr = adresse_da(hass)
    verwaist = kennzahlen_verwaist(hass)
    doppelt = warn_doppelt(hass)
    steuer = steuer_doppelt(hass)
    halten = {"halten_doppelt": halten_doppelt(hass), "halten_ohne_steuerung": halten_ohne_steuerung(hass),
              "ladesperre_doppelt": ladesperre_doppelt(hass), "lade_bremse_doppelt": lade_bremse_doppelt(hass),
              "lade_bremse_haengt": lade_bremse_haengt(hass), "entlade_bremse_doppelt": entlade_bremse_doppelt(hass),
              "entlade_bremse_haengt": entlade_bremse_haengt(hass), "vollladen_doppelt": vollladen_doppelt(hass),
              "lade_grenze_doppelt": lade_grenze_doppelt(hass), "lade_grenze_haengt": lade_grenze_haengt(hass),
              "vollladen_haengt": vollladen_haengt(hass), "vollladen_ohne_steuerung": vollladen_ohne_steuerung(hass),
              "helfer_fehlen": helfer_fehlen(hass), "akku_weg": akku_weg(hass),
              "sanft_doppelt": sanft_doppelt(hass),
              "zeitplan_doppelt": zeitplan_doppelt(hass),
              "netzziel_doppelt": netzziel_doppelt(hass),
              "netzziel_haengt": netzziel_haengt(hass),
              "lastspitzen_doppelt": lastspitzen_doppelt(hass),
              "lastspitzen_haengt": lastspitzen_haengt(hass),
              "spitzen_modbus_doppelt": spitzen_modbus_doppelt(hass),
              "spitzen_modbus_haengt": spitzen_modbus_haengt(hass),
              "lastspitzen_zaehlt_nicht": lastspitzen_zaehlt_nicht(hass),
              "reserve_doppelt": reserve_doppelt(hass),
              "reserve_haengt": reserve_haengt(hass),
              "winter_doppelt": winter_doppelt(hass),
              "winter_haengt": winter_haengt(hass),
              "kalib_doppelt": kalib_doppelt(hass),
              "kalib_haengt": kalib_haengt(hass),
              "ausgleich_doppelt": ausgleich_doppelt(hass),
              "ausgleich_haengt": ausgleich_haengt(hass),
              "ausgleich_sensor": ausgleich_sensor(hass),
              "ausgleich_sensor_fest": ausgleich_sensor(hass, mit_suche=False),
              "knoepfe_doppelt": knoepfe_doppelt(hass),
              "woche_doppelt": woche_doppelt(hass)}
    if not eintraege:
        return Befund(False, False, 0, 0, None, None, (), grund is None, grund, adr, verwaist, dialekt(hass), (), doppelt, steuer,
                      **halten)
    sensoren = lebend = module = balancing = tuerme = 0
    aus: list[str] = []
    kopf_aus: dict[str, list[str]] = {}  # Kennung → deaktivierte Entitäten
    kopf_lebt: set[str] = set()
    for e in er.async_get(hass).entities.values():
        if e.platform != BYD_DOMAIN or e.domain != "sensor":
            continue
        uid = str(e.unique_id or "")
        m = _MODUL.search(uid)
        if m:  # Türme zählen auch an deaktivierten Modul-Sensoren
            tuerme = max(tuerme, int(m.group(1)))
        kopf = _KOPF.search(uid)
        if _BALANCING.search(uid):
            if e.disabled_by:
                aus.append(e.entity_id)
            else:
                balancing += 1
        if e.disabled_by:
            if kopf:
                kopf_aus.setdefault(kopf.group(1), []).append(e.entity_id)
            continue
        sensoren += 1
        st = hass.states.get(e.entity_id)
        if st is None or st.attributes.get("restored"):
            continue
        lebend += 1
        if m:
            module += 1
        if kopf:
            kopf_lebt.add(kopf.group(1))
    # nur beurteilen, wenn byd_hvs lebt; eine Kennung, die noch lebt (z. B. zweiter Eintrag), zählt nicht als aus;
    # „Towers“ fehlt bei einem Turm nicht (Vorgabe 1 überall)
    kopf_ids = tuple(sorted(eid for k, ids in kopf_aus.items() if k not in kopf_lebt and (k != "towers" or tuerme > 1)
                        for eid in ids)) if lebend else ()
    return Befund(True, any(e.state is ConfigEntryState.LOADED for e in eintraege), sensoren, lebend,
                  module if lebend else None, balancing, tuple(sorted(aus)), grund is None, grund, adr, verwaist, dialekt(hass),
                  kopf_ids, doppelt, steuer, **halten)


def hinweise(b: Befund) -> set[str]:
    """Welche Hinweise unter „Reparaturen“ zu diesem Befund gehören – nur was sicher ist."""
    doppelt = (({WARN_DOPPELT} if b.warn_doppelt else set()) | ({STEUER_DOPPELT} if b.steuer_doppelt else set())
               | ({HALTEN_DOPPELT} if b.halten_doppelt else set()) | ({HALTEN_OHNE_STEUERUNG} if b.halten_ohne_steuerung else set())
               | ({LADESPERRE_DOPPELT} if b.ladesperre_doppelt else set())
               | ({LADE_BREMSE_DOPPELT} if b.lade_bremse_doppelt else set()) | ({LADE_BREMSE_HAENGT} if b.lade_bremse_haengt else set())
               | ({ENTLADE_BREMSE_DOPPELT} if b.entlade_bremse_doppelt else set())
               | ({LADE_GRENZE_DOPPELT} if b.lade_grenze_doppelt else set()) | ({LADE_GRENZE_HAENGT} if b.lade_grenze_haengt else set())
               | ({ENTLADE_BREMSE_HAENGT} if b.entlade_bremse_haengt else set())
               | ({VOLLLADEN_DOPPELT} if b.vollladen_doppelt else set()) | ({VOLLLADEN_HAENGT} if b.vollladen_haengt else set())
               | ({SANFT_DOPPELT} if b.sanft_doppelt else set()) | ({ZEITPLAN_DOPPELT} if b.zeitplan_doppelt else set())
               | ({NETZZIEL_DOPPELT} if b.netzziel_doppelt else set()) | ({NETZZIEL_HAENGT} if b.netzziel_haengt else set())
               | ({LASTSPITZEN_DOPPELT} if b.lastspitzen_doppelt else set())
               | ({LASTSPITZEN_HAENGT} if b.lastspitzen_haengt else set())
               | ({SPITZEN_MODBUS_DOPPELT} if b.spitzen_modbus_doppelt else set())
               | ({SPITZEN_MODBUS_HAENGT} if b.spitzen_modbus_haengt else set())
               | ({LASTSPITZEN_ZAEHLT_NICHT} if b.lastspitzen_zaehlt_nicht else set())
               | ({RESERVE_DOPPELT} if b.reserve_doppelt else set()) | ({RESERVE_HAENGT} if b.reserve_haengt else set())
               | ({WINTER_DOPPELT} if b.winter_doppelt else set()) | ({WINTER_HAENGT} if b.winter_haengt else set())
               | ({KALIB_DOPPELT} if b.kalib_doppelt else set()) | ({KALIB_HAENGT} if b.kalib_haengt else set())
               | ({AUSGLEICH_DOPPELT} if b.ausgleich_doppelt else set())
               | ({AUSGLEICH_HAENGT} if b.ausgleich_haengt else set())
               | ({AUSGLEICH_SENSOR} if b.ausgleich_sensor else set())
               | ({AUSGLEICH_SENSOR_FEST} if b.ausgleich_sensor_fest else set())
               | ({KNOEPFE_DOPPELT} if b.knoepfe_doppelt else set())
               | ({WOCHE_DOPPELT} if b.woche_doppelt else set())
               | ({VOLLLADEN_OHNE_STEUERUNG} if b.vollladen_ohne_steuerung else set())
               | ({HELFER_FEHLEN} if b.helfer_fehlen else set()))
    if not b.byd:
        return {BYD_FEHLT} | doppelt
    out: set[str] = doppelt
    if b.akku_weg:
        out.add(AKKU_WEG)
    if b.module == 0:  # byd_hvs liefert Werte, aber keine Modul-Sensoren
        out.add(MODULE_FEHLEN)
    if b.balancing_aus:
        out.add(BALANCING_AUS)
    if b.adresse is False:  # erst, wenn byd_hvs da ist: vorher zählt nur „byd_hvs fehlt“ (und der Dialog schlägt sie dann vor)
        out.add(ADRESSE_FEHLT)
    if b.kennzahlen_verwaist:
        out.add(KENNZAHL_VERWAIST)
    if b.kopf_aus and b.module != 0:  # fehlen die Modul-Sensoren ganz, zählt erst „Modul-Sensoren fehlen“
        out.add(KOPF_AUS)
    return out


def zeichen(b: Befund) -> dict[str, str]:
    """Für die Dialoge: ✓ gefunden, ✗ fehlt, – noch nicht prüfbar. Die Beschriftung steht in den Übersetzungen."""
    return {
        "p_byd": JA if b.byd else NEIN,
        "p_werte": OFFEN if not b.lebend else JA,
        "p_module": OFFEN if b.module is None else (JA if b.module else NEIN),
        "p_balancing": NEIN if b.balancing_aus else (JA if b.balancing else OFFEN),
        "p_db": JA if b.recorder else NEIN,
    }


def links(hass: HomeAssistant) -> dict[str, str]:
    """Links für die Texte (Platzhalter l_…): Seite von byd_hvs, die eigene Seite und die Anleitung in der Sprache
    von Home Assistant. Die Anleitung gibt es auf Deutsch und Englisch, wie die Zeilen im Logbuch."""
    return {"l_byd": LINK_BYD, "l_eigen": LINK_EIGEN, **LINKS[logsprache(hass.config.language)]}
