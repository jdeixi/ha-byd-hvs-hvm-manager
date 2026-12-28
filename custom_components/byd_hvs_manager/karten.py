"""Karten aus der Integration (Nr. 14, Z-006 im Backlog 2.0).

Die Karten liegen im Ordner ``frontend/`` der Integration (geholt mit ``werkzeuge/karten_holen.py`` aus einem festen
Commit des Karten-Pakets). Sie werden so geladen, wie es die Prüfer des Katalogs verlangen (#14721, R3):
- ein statischer Pfad über ``hass.http.async_register_static_paths``,
- der Lader ``ha-byd-hvs-hvm-logger.js`` über ``frontend.add_extra_js_url`` – nichts wird in die Ressourcen der
  Dashboards oder nach ``/config/www`` geschrieben (R4, R8).

Der Pfad gehört zu genau einem Stand der Dateien (Z-134): ``/byd_hvs_manager/karten/<Kennung>/…``. Darum darf der Browser
sie behalten (``cache_headers=True``) und fragt nicht bei jedem Aufruf für jede Datei nach. Sonst kämen alte Kopien derselben
Karten aus ``/local`` oder dem Paket von 1.x, die er behalten darf, manchmal vor unseren dran, und die zuerst geladene gilt.
- Die Kennung kommt aus Größe und Zeiten der Dateien und des Ordners (``karten_packen.kennung``), nicht aus ihrem Inhalt: Nach einem Update liegen bis zum
  Neustart neue Dateien unter dem alten Pfad, und wer dann eine Seite öffnet, behält sie dort. Ginge man später auf die alte
  Version zurück, wäre ihr Inhalt wieder derselbe, der Pfad darf es aber nicht sein.
- Pfad und Adresse gelten bis zum Neustart von Home Assistant, auch wenn der Eintrag neu geladen wird: Karten und Python
  gehören zusammen.
- ``/byd_hvs_manager/frontend/…`` bleibt ohne Zwischenspeicher da. Dorthin geht auch jede Kennung von früher (``AlterStand``):
  Der Service Worker von Home Assistant zeigt nach einem Update manchmal noch einmal die alte Startseite. Fehlte der Lader
  dann, liefe keine einzige Karte. (Hat der Browser den alten Lader noch, laufen dieses eine Mal die vorigen Karten.)
``?v=`` am Lader trägt weiter den Stempel aus ``frontend/stand.json``, die Karten lädt er mit ihrer eigenen Version.

Den statischen Pfad kann man nicht abmelden; den Lader schon. Wird der Eintrag entladen, kommt der Lader beim nächsten
Neuladen der Seite nicht mehr mit.

Gepackt (Z-090, ``karten_packen.py``): Vor dem Anmelden des Pfads fliegt jede ``.gz`` raus, die nicht zu ihrer ``.js``
passt; danach legt ein Hintergrund-Job die fehlenden an. Schlägt das Aufräumen fehl, wird der Pfad nicht angemeldet
(lieber keine Karten als eine alte Fassung).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from aiohttp import web
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.core import HomeAssistant

from . import karten_packen
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
ORDNER = Path(__file__).parent / "frontend"
URL_BASIS = f"/{DOMAIN}/frontend"  # ohne Zwischenspeicher
URL_STAND = f"/{DOMAIN}/karten"  # darunter je Stand ein Pfad mit Zwischenspeicher
LADER = "ha-byd-hvs-hvm-logger.js"
_PFAD = f"{DOMAIN}_karten_pfad"  # hass.data: Adresse des Laders, sobald die Pfade angemeldet sind


class AlterStand(HomeAssistantView):
    """Adresse der Karten aus einem früheren Stand: weiter zur selben Datei ohne Zwischenspeicher.

    Den Pfad des laufenden Stands bedient der statische Pfad, er ist der genauere. Ohne Anmeldung wie jeder statische Pfad;
    weitergeleitet wird nur auf ``.js``-Namen im eigenen Ordner."""

    url = f"{URL_STAND}/{{stand}}/{{datei}}"
    name = f"{DOMAIN}:karten_alter_stand"
    requires_auth = False

    async def get(self, request: web.Request, stand: str, datei: str) -> web.Response:
        if not re.fullmatch(r"[0-9a-f]{12}", stand) or not re.fullmatch(r"[a-z0-9-]+\.js", datei):
            raise web.HTTPNotFound
        raise web.HTTPFound(f"{URL_BASIS}/{datei}")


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
        # Z-090: erst alte/kaputte .gz weg (aiohttp nähme sie ungeprüft), dann anmelden, dann im Hintergrund packen
        try:
            weg = await hass.async_add_executor_job(karten_packen.aufraeumen, ORDNER)
        except OSError as err:
            _LOGGER.error("Karten: alte gepackte Dateien in %s lassen sich nicht löschen (%s) – Karten werden nicht geladen",
                          ORDNER, err)
            return None
        if weg:
            _LOGGER.debug("Karten: %d gepackte Dateien passten nicht mehr und sind gelöscht: %s", len(weg), ", ".join(weg))
        pfade, basis = [StaticPathConfig(URL_BASIS, str(ORDNER), False)], URL_BASIS
        try:
            basis = f"{URL_STAND}/{await hass.async_add_executor_job(karten_packen.kennung, ORDNER)}"
            pfade.append(StaticPathConfig(basis, str(ORDNER), True))
        except OSError as err:
            _LOGGER.debug("Karten: Stand der Dateien nicht lesbar (%s), der Browser fragt bei jedem Aufruf nach", err)
        await hass.http.async_register_static_paths(pfade)
        hass.http.register_view(AlterStand())
        hass.data[_PFAD] = f"{basis}/{LADER}?v={await hass.async_add_executor_job(_stempel)}"
        hass.async_create_background_task(_packen(hass), f"{DOMAIN}_karten_packen")
    url = hass.data[_PFAD]
    add_extra_js_url(hass, url)
    return url


async def _packen(hass: HomeAssistant) -> None:
    neu = await hass.async_add_executor_job(karten_packen.packen, ORDNER)
    if neu:
        _LOGGER.debug("Karten: %d Dateien gepackt: %s", len(neu), ", ".join(neu))


def aus(hass: HomeAssistant, url: str | None) -> None:
    """Lader wieder aus dem Frontend nehmen (wirkt beim nächsten Neuladen der Seite)."""
    if url:
        remove_extra_js_url(hass, url)
