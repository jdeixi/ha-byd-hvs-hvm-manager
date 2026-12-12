"""Karten aus der Integration (Nr. 14, Z-006 im Backlog 2.0).

Die Karten liegen im Ordner ``frontend/`` der Integration (geholt mit ``werkzeuge/karten_holen.py`` aus einem festen
Commit des Karten-Pakets). Sie werden so geladen, wie es die Prüfer des Katalogs verlangen (#14721, R3):
- ein statischer Pfad ``/fronius_battery_manager/frontend/…`` über ``hass.http.async_register_static_paths``,
- der Lader ``ha-byd-hvs-hvm-logger.js`` über ``frontend.add_extra_js_url`` – nichts wird in die Ressourcen der
  Dashboards oder nach ``/config/www`` geschrieben (R4, R8).

``?v=`` am Lader trägt den Stempel aus ``frontend/stand.json``: Er ändert sich mit jedem Inhalt, auch wenn die Version
der Integration gleich bleibt. Die Karten selbst lädt der Lader mit ihrer eigenen Version. Ohne Zwischenspeicher-Kopf
(``cache_headers=False``): Der Browser fragt nach, statt einen Monat eine alte Fassung zu behalten.

Den statischen Pfad kann man nicht abmelden; den Lader schon. Wird der Eintrag entladen, kommt der Lader beim nächsten
Neuladen der Seite nicht mehr mit.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
ORDNER = Path(__file__).parent / "frontend"
URL_BASIS = f"/{DOMAIN}/frontend"
LADER = "ha-byd-hvs-hvm-logger.js"
_PFAD = f"{DOMAIN}_karten_pfad"


def _stempel() -> str:
    try:
        return str(json.loads((ORDNER / "stand.json").read_text(encoding="utf-8"))["stempel"])
    except (OSError, ValueError, KeyError):
        return "0"


def version() -> str | None:
    """Paketversion von 1.x, aus der die Karten-Kopie stammt (``stand.json``, z. B. "1.53.0"); None = unbekannt."""
    try:
        v = json.loads((ORDNER / "stand.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None
    return v if isinstance(v, str) and v else None


async def async_an(hass: HomeAssistant) -> str | None:
    """Pfad (einmal) anmelden und den Lader ins Frontend geben. Gibt die Adresse des Laders zurück."""
    if not await hass.async_add_executor_job((ORDNER / LADER).is_file):
        _LOGGER.warning("Karten fehlen im Ordner der Integration (%s) – sie werden nicht geladen", ORDNER)
        return None
    if not hass.data.get(_PFAD):
        await hass.http.async_register_static_paths([StaticPathConfig(URL_BASIS, str(ORDNER), False)])
        hass.data[_PFAD] = True
    url = f"{URL_BASIS}/{LADER}?v={await hass.async_add_executor_job(_stempel)}"
    add_extra_js_url(hass, url)
    return url


def aus(hass: HomeAssistant, url: str | None) -> None:
    """Lader wieder aus dem Frontend nehmen (wirkt beim nächsten Neuladen der Seite)."""
    if url:
        remove_extra_js_url(hass, url)
