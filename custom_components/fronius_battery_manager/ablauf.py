"""Bausteine für Steuer-Abläufe ohne Home Assistant (Baustein 1, Z-030/Z-032 im Backlog 2.0).

Ein Ablauf ist ein Python-Generator. Er liest den Zustand über eine ``Welt`` und **meldet jeden Schritt nach außen**,
statt ihn selbst zu tun:

- ``Aufruf`` – einen Dienst aufrufen (Wechselrichter, Helfer, Skript). Der Treiber schickt ``True`` zurück, wenn er
  geklappt hat. Scheitert er und ``weiter`` ist gesetzt (``continue_on_error`` im Blueprint), kommt ``False`` zurück.
  Sonst wirft der Treiber ``Abbruch`` in den Ablauf, und der Lauf endet wie in Home Assistant.
- ``Pause`` – warten (``delay``).
- ``Warte`` – warten, bis eine Bedingung stimmt, höchstens ``timeout`` Sekunden (``wait_template`` mit
  ``continue_on_timeout``).
- ``Meldung`` und ``Logbuch`` – melden. Ob und wohin, entscheidet der Treiber (Stufe, Ziel).

So treiben dieselben Abläufe zwei Welten: Home Assistant (steuerung.py) und den Prüfstand für S-1 (dev/s1/), der den
alten Blueprint und den neuen Ablauf sekundengenau vergleicht. Die Stufe „Nur beobachten“ ist ein Treiber, der keinen
Dienst aufruft.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

FEHLT = ("unavailable", "unknown")


class Welt(Protocol):
    """Was ein Ablauf lesen darf. Zustände wie ``states()`` in Vorlagen: ``unknown``, wenn es die Entität nicht gibt."""

    def jetzt(self) -> datetime: ...

    def zustand(self, entity_id: str | None) -> str: ...

    def gibt_es(self, entity_id: str | None) -> bool: ...

    def attribut(self, entity_id: str | None, name: str) -> Any: ...

    def geaendert(self, entity_id: str | None) -> datetime | None: ...

    def person(self, user_id: str | None) -> str | None: ...


@dataclass(frozen=True)
class Aufruf:
    dienst: str  # z. B. "select.select_option" oder "script.raten_zuruecksetzen"
    entity_id: str | None = None
    daten: dict = field(default_factory=dict)
    weiter: bool = False  # continue_on_error


@dataclass(frozen=True)
class Pause:
    sekunden: int


@dataclass(frozen=True)
class Warte:
    bedingung: Callable[[], bool]
    timeout: int  # Sekunden


@dataclass(frozen=True)
class Meldung:
    anlass: str
    titel: str
    text: str


@dataclass(frozen=True)
class Logbuch:
    name: str
    text: str
    entity_id: str | None = None


class Abbruch(Exception):
    """Ein Aufruf ohne ``weiter`` ist gescheitert: Der Lauf endet (wie eine Automation in Home Assistant)."""


@dataclass(frozen=True)
class Ausloeser:
    """Was einen Lauf startet. Für Zustands-Auslöser dazu der alte und neue Zustand und wer ihn geändert hat."""

    id: str
    entity_id: str | None = None
    alt: str | None = None  # from_state.state; None = es gab keinen alten Zustand
    neu: str | None = None  # to_state.state; None = kein neuer Zustand (Entität entfernt)
    name: str | None = None  # to_state.name (Anzeigename)
    user_id: str | None = None  # to_state.context.user_id


Lauf = Generator[Any, Any, None]

# ---------------------------------------------------------------------------------------------------------------------
# Werte wie die Filter in Vorlagen von Home Assistant


def zahl(wert: Any, sonst: float | None = None) -> float | None:
    """Filter ``float(sonst)``."""
    try:
        return float(wert)
    except (TypeError, ValueError):
        return sonst


def runden(wert: Any, sonst: Any = None) -> Any:
    """Filter ``round(0)`` (``forgiving_round``): ganze Zahl; ohne Zahl ``sonst``."""
    try:
        return int(round(float(wert), 0))
    except (TypeError, ValueError):
        return sonst


def sprache(code: str | None) -> str:
    return "de" if str(code or "").lower().startswith("de") else "en"
