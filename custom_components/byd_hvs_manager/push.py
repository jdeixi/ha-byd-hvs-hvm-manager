"""Eine Meldung an einen Meldedienst (``notify.…``) schicken, mit Frist.

Home Assistant wartet bei ``blocking=True`` ohne Ende. Hängt der Dienst (Server nicht erreichbar, Skript ohne Ausgang), käme
die Meldung nie an, und bei der Steuerung stünden alle weiteren Läufe still (Z-119).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
FRIST_LAUF_S = 15  # in einem Lauf der Steuerung; die Companion-App gibt selbst nach 10 s auf
FRIST_WARNUNG_S = 60  # Warnungen halten nichts auf


async def async_push(hass: HomeAssistant, ziel: str, daten: dict[str, Any], frist: float) -> bool:
    """True, wenn der Dienst die Meldung angenommen hat. Sonst muss sie der Aufrufer anders zeigen."""
    try:
        async with asyncio.timeout(frist):
            await hass.services.async_call("notify", ziel, daten, blocking=True)
        return True
    except asyncio.CancelledError:
        task = asyncio.current_task()
        if task is None or task.cancelling():
            raise  # wir sollen aufhören
        grund = "abgebrochen"  # der Dienst selbst wurde abgebrochen, etwa ein Skript, das jemand anhält
    except TimeoutError as err:
        grund = str(err) or f"keine Antwort nach {frist:g} s"
    except Exception as err:  # noqa: BLE001 – eine Meldung darf nie verloren gehen
        grund = str(err) or type(err).__name__
    _LOGGER.warning("Push an notify.%s ging nicht (%s) – Meldung kommt in Home Assistant", ziel, grund)
    return False
