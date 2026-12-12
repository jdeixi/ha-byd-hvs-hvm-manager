"""WebSocket-Befehle der Integration (Z-007 im Backlog 2.0; später auch Z-008 „funktionen“).

``fronius_battery_manager/karten_1x`` – der Lader von 2.0 im Browser meldet, dass dort zusätzlich der Lader des
Karten-Pakets von 1.x gelaufen ist (ab 1.x v1.49.0 meldet der seine Paketversion, B-089; der Lader von 2.0 fängt das ab,
siehe ``werkzeuge/karten_holen.py``). Die Aufräum-Liste zeigt es dann. Woher die Karten kommen, sagt also der Browser,
nicht die Ressourcen der Dashboards (R4: nie in ``hass.data["lovelace"]`` greifen).

Nur positiv: Ein Lader von 1.x vor v1.49.0 oder einzeln eingetragene Karten melden nichts. Gemerkt wird nur im Speicher
(keine Datei in ``.storage``): nach einem Neustart erst wieder, wenn ein Browser eine Seite öffnet. Die Eingabe kommt aus
einem Browser, auch von Nicht-Admins – angenommen wird darum nur eine Versionsnummer, keine Adresse.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN

KARTEN_1X = f"{DOMAIN}_karten_1x"  # hass.data: {"paket": "1.50.0", "zeit": datetime (UTC)}
_ANGEMELDET = f"{DOMAIN}_befehle"
_VERSION = r"^\d{1,3}\.\d{1,3}\.\d{1,3}$"


@callback
def async_anmelden(hass: HomeAssistant) -> None:
    """Befehle einmal je Lauf von HA anmelden (abmelden geht nicht; ohne Eintrag bleiben sie harmlos)."""
    if hass.data.get(_ANGEMELDET):
        return
    websocket_api.async_register_command(hass, ws_karten_1x)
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
