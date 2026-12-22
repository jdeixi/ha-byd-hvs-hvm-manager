"""Eine Meldung an einen Meldedienst (``notify.…``) schicken, mit Frist.

Home Assistant wartet bei ``blocking=True`` ohne Ende. Hängt der Dienst (Server nicht erreichbar, Skript ohne Ausgang), käme
die Meldung nie an, und bei der Steuerung stünden alle weiteren Läufe still (Z-119).

Nach der Frist läuft der Dienst weiter, nur gewartet wird nicht mehr: Abgebrochen bekäme in einer Notify-Gruppe ein langsames
Mitglied nichts. Die Meldung kann darum doppelt kommen, einmal dort und einmal in Home Assistant. Solange ein Ziel so hängt,
gehen weitere Meldungen gleich an Home Assistant, sonst sammelten sich hängende Aufrufe an.

**Die Companion-App** (und in neueren Versionen auch eine Notify-Gruppe) meldet einen Fehlschlag nicht zurück: Sie gibt nach 10 s
auf, schreibt ihn ins Protokoll und tut so, als wäre alles gut. „True“ heißt darum nur „kein Fehler bekannt“.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
FRIST_LAUF_S = 15  # in einem Lauf der Steuerung; die Companion-App gibt selbst nach 10 s auf
FRIST_WARNUNG_S = 60  # Warnungen halten nichts auf
_HAENGT = f"{DOMAIN}_push_haengt"  # hass.data: Ziel → Aufruf, der über die Frist hinaus noch läuft


async def async_push(hass: HomeAssistant, ziel: str, daten: dict[str, Any], frist: float,
                     doch: Callable[[], None] | None = None) -> bool:
    """False, wenn der Dienst einen Fehler gemeldet oder nicht rechtzeitig geantwortet hat – dann muss der Aufrufer die Meldung
    anders zeigen. ``doch`` wird gerufen, wenn sie nach der Frist doch noch durchging."""
    haengt: dict[str, asyncio.Task] = hass.data.setdefault(_HAENGT, {})
    if ziel in haengt:
        grund = "dort hängt noch eine frühere Meldung"
    else:
        # eigene Aufgabe: Wird der Lauf angehalten (Dialog gespeichert), geht die Meldung trotzdem noch hinaus
        task = hass.async_create_background_task(hass.services.async_call("notify", ziel, daten, blocking=True), f"{DOMAIN}_push")
        try:
            await asyncio.wait({task}, timeout=frist)
        except asyncio.CancelledError:
            task.add_done_callback(lambda t: t.cancelled() or t.exception())  # niemand wartet mehr, Fehler nur abholen
            raise
        if task.done():
            if task.cancelled():  # der Dienst selbst wurde abgebrochen, etwa ein Skript, das jemand anhält
                grund = "abgebrochen"
            elif (err := task.exception()) is None:
                return True
            else:  # eine Meldung darf nie verloren gehen
                grund = str(err) or type(err).__name__
        else:
            grund = f"keine Antwort nach {frist:g} s"
            haengt[ziel] = task

            def fertig(t: asyncio.Task) -> None:
                haengt.pop(ziel, None)
                if t.cancelled():
                    return
                if (spaet := t.exception()) is not None:
                    _LOGGER.warning("Push an notify.%s ging auch später nicht (%s)", ziel, spaet)
                elif doch is not None:
                    doch()

            task.add_done_callback(fertig)
    _LOGGER.warning("Push an notify.%s ging nicht (%s) – Meldung kommt in Home Assistant", ziel, grund)
    return False
