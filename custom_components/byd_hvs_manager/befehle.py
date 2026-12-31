"""WebSocket-Befehle der Integration (Z-007 und Z-008 Punkt 2 im Backlog 2.0). Angemeldet in ``async_setup``: Es gibt sie,
sobald HA die Integration einrichtet – auch wenn der Eintrag danach scheitert (1.x läuft noch), neu versucht wird oder im
Betrieb deaktiviert/entladen wird (dann meldet ``funktionen`` „geladen“: false). War der Eintrag schon beim Start von HA
deaktiviert (oder gibt es keinen), richtet HA die Integration gar nicht ein: dann gibt es die Befehle nicht
(``unknown_command``), bis der Eintrag wieder aktiviert wird.

``byd_hvs_manager/karten_1x`` – der Lader von 2.0 im Browser meldet, dass dort zusätzlich der Lader des
Karten-Pakets von 1.x gelaufen ist (ab 1.x v1.49.0 meldet der seine Paketversion, B-089; der Lader von 2.0 fängt das ab,
siehe ``werkzeuge/karten_holen.py``). Die Aufräum-Liste zeigt es dann. Woher die Karten kommen, sagt also der Browser,
nicht die Ressourcen der Dashboards (R4: nie in ``hass.data["lovelace"]`` greifen).

Nur positiv: Ein Lader von 1.x vor v1.49.0 oder einzeln eingetragene Karten melden nichts. Gemerkt wird nur im Speicher
(keine Datei in ``.storage``): nach einem Neustart erst wieder, wenn ein Browser eine Seite öffnet. Die Eingabe kommt aus
einem Browser, auch von Nicht-Admins – angenommen wird darum nur eine Versionsnummer, keine Adresse.

``byd_hvs_manager/zuruecksetzen`` (nur Admins, Z-046) – „Alles zurücksetzen“ starten (``starten: true``) oder nur den
Stand lesen. Antwort: der Stand (``zuruecksetzen_kern.Stand``); Fehler „laeuft“, „notstrom“ oder „nicht_geladen“. Der
Stand steht auch in den Attributen des Knopfs „Alles zurücksetzen“ (für eine Karte: dort ändert er sich mit).

``byd_hvs_manager/funktionen`` (nur Admins, als Abo) – welche Funktion 2.0 ausführt, für die
Akku-Steuerungs-Karte (1.x B-101 Teil 2; Form in ``funktionen_kern.py``). Der ganze Stand kommt sofort und danach bei
jeder Änderung (1 s Ruhe, nur wenn anders): Optionen, Eintrag geladen/entladen (Signal), an/aus oder Register einer
``automation.*`` (alte Automationen), Home Assistant fertig gestartet.

``byd_hvs_manager/logbuch`` (Z-183, 1.x B-201) – was die Logbuch-Zeilen der Automatiken sind (Felder in ``logbuch_kern.py``),
für Prüfstand und Rückblick der Akku-Steuerungs-Karte. ``logbook/get_events`` gibt nur Name, Text und Entität weiter. Offen für
alle Benutzer wie dieser Befehl: Es gibt nur Kennungen von Zeilen, die dort zu lesen sind. Einträge ohne Kennung fehlen (1.x, andere
Integrationen, vor dem Update), ohne lesbaren Recorder kommt der Fehler „recorder“. In beiden Fällen nimmt die Karte den Wortlaut.
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_LOGBOOK_ENTRY, EVENT_STATE_CHANGED
from homeassistant.core import CALLBACK_TYPE, CoreState, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import funktionen_kern as FK, logbuch_kern as LK, recorder_lesen, wr_lesen
from .const import CONF_WR_TYP, DOMAIN, ROLLEN_TABELLEN, WR_LESEN_TYPEN
from .halten import halten_felder
from .vollladen import ohne_steuerung, pruefzeit

_LOGGER = logging.getLogger(__name__)

KARTEN_1X = f"{DOMAIN}_karten_1x"  # hass.data: {"paket": "1.50.0", "zeit": datetime (UTC)}
_ANGEMELDET = f"{DOMAIN}_befehle"
_VERSION = r"^\d{1,3}\.\d{1,3}\.\d{1,3}$"


@callback
def async_anmelden(hass: HomeAssistant) -> None:
    """Befehle einmal je Lauf von HA anmelden (abmelden geht nicht; ohne Eintrag bleiben sie harmlos)."""
    if hass.data.get(_ANGEMELDET):
        return
    websocket_api.async_register_command(hass, ws_karten_1x)
    websocket_api.async_register_command(hass, ws_funktionen)
    websocket_api.async_register_command(hass, ws_zuruecksetzen)
    websocket_api.async_register_command(hass, ws_logbuch)
    hass.data[_ANGEMELDET] = True


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/karten_1x",
                                  vol.Required("paket"): vol.All(str, vol.Match(_VERSION))})
@callback
def ws_karten_1x(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    hass.data[KARTEN_1X] = {"paket": msg["paket"], "zeit": dt_util.utcnow()}
    connection.send_result(msg["id"])


def karten_1x(hass: HomeAssistant) -> dict[str, Any] | None:
    """Zuletzt gemeldeter Lader von 1.x: {"paket", "zeit"} oder None."""
    x = hass.data.get(KARTEN_1X)
    return x if isinstance(x, dict) and isinstance(x.get("zeit"), datetime) else None


# ---- byd_hvs_manager/funktionen (Z-008 Punkt 2, 1.x B-101 Teil 2) ----------------------------------------------

SIGNAL_FUNKTIONEN = f"{DOMAIN}_funktionen"  # Optionen geändert, Eintrag geladen/entladen: Abos neu rechnen


@callback
def funktionen_geaendert(hass: HomeAssistant) -> None:
    """Aus __init__.py: Optionen geändert, Eintrag geladen oder entladen."""
    async_dispatcher_send(hass, SIGNAL_FUNKTIONEN)


@callback
def _automation(daten: Any) -> bool:
    return str((daten or {}).get("entity_id", "")).startswith("automation.")


@callback
def _automation_an_aus(daten: Any) -> bool:
    """Nur an/aus/verschwunden – nicht jedes „last_triggered“ (eine Automation, die oft läuft, löst sonst ständig aus)."""
    if not _automation(daten):
        return False
    alt, neu = daten.get("old_state"), daten.get("new_state")
    return alt is None or neu is None or alt.state != neu.state


def funktionen_stand(hass: HomeAssistant) -> dict[str, Any]:
    """Stand aller Funktionen (Form in funktionen_kern.py)."""
    entry = next((e for e in hass.config_entries.async_entries(DOMAIN)
                  if e.state is ConfigEntryState.LOADED and getattr(e, "runtime_data", None) is not None), None)
    if entry is None:
        return FK.stand(False)
    f: dict[str, dict[str, Any]] = {}
    options = dict(entry.options)
    wr = str(options.get(CONF_WR_TYP) or FK.WR_FRONIUS)
    fremd = wr in WR_LESEN_TYPEN  # SMA, Kostal oder Sungrow (1.x B-153: grund „wechselrichter“)
    art = wr_lesen.ARTEN.get(wr)
    uebersetzer = bool(art and art.steuer_rollen)  # Kostal, SMA: trockene Steuer-Entitäten; Sungrow: keine
    for schluessel, (attr, felder) in FK.FUNKTIONEN.items():
        t = getattr(entry.runtime_data, attr, None)
        if t is None:
            continue
        kern = t.kern
        r = getattr(kern, "r", None) if kern is not None else None
        # Vor dem fertigen Start baut kein Treiber seinen Kern – das ist noch kein „nicht bereit“
        bereit = kern is not None or hass.state is not CoreState.running
        erinnert = schluessel == "fronius_akku_vollladen" and ohne_steuerung(hass, options)  # Z-235: das geht auch ohne Steuerung
        kann_nicht = (fremd and hass.state is CoreState.running
                      and FK.wr_kann_nicht(schluessel, options, lambda e: hass.states.get(e) is not None, kern is not None,
                                           uebersetzer, erinnert))
        f[schluessel] = FK.eintrag(t.stufe, bereit, t.wirksam(), t.alte(),
                                   [getattr(r, x, None) for x in felder] if r is not None else [],
                                   {x: getattr(r, x, None) for x in FK.ZUSATZ.get(schluessel, ())} if r is not None else None,
                                   wr_kann_nicht=kann_nicht, trocken=fremd and bool(getattr(t, "trocken", lambda: False)()))
        f[schluessel].update(FK.einstellungen(schluessel, options))  # Z-089: z. B. „neuer_versuch“ des Vollladens, „kann“ des Ausgleichs-Haltens
        if schluessel == "fronius_akku_steuerung":
            f[schluessel].update(FK.steuer_felder(options))  # Z-118: Speicher-Steuermodus und Skript aus dem Dialog
        if schluessel == "fronius_akku_laden_halten":
            f[schluessel].update(halten_felder(options))  # Z-150 / 1.x B-206: für die Rückfrage „Doch bei 100 % halten?“
        if schluessel == "fronius_akku_vollladen":
            f[schluessel]["pruefzeit"] = pruefzeit(options)[:5]  # Z-115 / 1.x B-157: „HH:MM“, wie der Wächter sie liest
            f[schluessel]["nur_erinnern"] = t.nur_erinnern  # Z-235: lädt auch bei „Aktiv“ nicht
    return FK.stand(True, f, FK.ids(options, ROLLEN_TABELLEN), wr)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/funktionen"})
@callback
def ws_funktionen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Abo: den ganzen Stand sofort, dann bei jeder Änderung (1 s Ruhe, nur wenn anders)."""
    letzter: dict[str, Any] | None = None
    warten: CALLBACK_TYPE | None = None

    @callback
    def senden(_jetzt: Any = None) -> None:
        nonlocal letzter, warten
        if warten is not None:  # direkt gerufen, während ein Zeitgeber wartet: der ist damit erledigt
            warten()
            warten = None
        try:
            s = funktionen_stand(hass)
        except Exception:  # noqa: BLE001 – ein Fehler beim Rechnen darf das Abo nicht beenden
            _LOGGER.exception("Stand der Funktionen für die Karte")
            return
        if s != letzter:
            letzter = s
            connection.send_message(websocket_api.event_message(msg["id"], s))

    @callback
    def anstossen(*_: Any) -> None:
        nonlocal warten
        if warten is None:
            warten = async_call_later(hass, 1, senden)

    ab = [
        hass.bus.async_listen(EVENT_STATE_CHANGED, anstossen, event_filter=_automation_an_aus),
        hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, anstossen, event_filter=_automation),
        async_dispatcher_connect(hass, SIGNAL_FUNKTIONEN, anstossen),
    ]
    if hass.state is not CoreState.running:  # Abo vor dem fertigen Start: dann bauen die Treiber ihre Kerne
        ab.append(async_at_started(hass, anstossen))

    @callback
    def ende() -> None:
        for a in ab:
            a()
        if warten is not None:
            warten()

    connection.subscriptions[msg["id"]] = ende
    connection.send_result(msg["id"])
    senden()


# ---- byd_hvs_manager/zuruecksetzen (Z-046) ------------------------------------------------------------------------


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/zuruecksetzen", vol.Optional("starten", default=False): bool})
@callback
def ws_zuruecksetzen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = next((e for e in hass.config_entries.async_entries(DOMAIN)
                  if e.state is ConfigEntryState.LOADED and getattr(e, "runtime_data", None) is not None), None)
    z = getattr(entry.runtime_data, "zuruecksetzen", None) if entry is not None else None
    if z is None:
        connection.send_error(msg["id"], "nicht_geladen", "BYD HVS/HVM Manager is not loaded")
        return
    if msg["starten"]:
        try:
            z.starten(connection.user.id if connection.user else None)
        except ServiceValidationError as err:
            connection.send_error(msg["id"], str(err.translation_key or "fehler").removeprefix("zuruecksetzen_"), str(err))
            return
    connection.send_result(msg["id"], z.stand.als_dict())


# ---- byd_hvs_manager/logbuch (Z-183, 1.x B-201) --------------------------------------------------------------------

@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/logbuch", vol.Required("start_time"): str,
                                  vol.Required("entity_ids"): [str]})
@websocket_api.async_response
async def ws_logbuch(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    von = dt_util.parse_datetime(msg["start_time"])
    if von is None:
        connection.send_error(msg["id"], "invalid_start_time", "Invalid start_time")
        return
    ids = set(msg["entity_ids"])
    zeilen: list[tuple] = []
    if ids:
        try:
            zeilen = await recorder_lesen.async_zeilen(hass, LK.SQL, {"typ": EVENT_LOGBOOK_ENTRY,
                                                                      "von": dt_util.as_utc(von).timestamp()})
        except Exception as err:  # noqa: BLE001 – kein Recorder, Datenbank nicht bereit: die Karte nimmt den Wortlaut
            _LOGGER.debug("Kennungen der Logbuch-Zeilen nicht lesbar: %s", type(err).__name__)
            connection.send_error(msg["id"], "recorder", "Recorder not readable")
            return
    connection.send_result(msg["id"], {"eintraege": LK.eintraege(zeilen, ids, DOMAIN)})
