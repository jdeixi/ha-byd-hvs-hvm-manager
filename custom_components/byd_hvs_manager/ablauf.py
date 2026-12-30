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
import math
from typing import Any, Protocol

from .sprachen import sprache  # noqa: F401 – die Treiber holen sie von hier

FEHLT = ("unavailable", "unknown")


class Welt(Protocol):
    """Was ein Ablauf lesen darf. Zustände wie ``states()`` in Vorlagen: ``unknown``, wenn es die Entität nicht gibt."""

    def jetzt(self) -> datetime: ...

    def zustand(self, entity_id: str | None) -> str: ...

    def gibt_es(self, entity_id: str | None) -> bool: ...

    def attribut(self, entity_id: str | None, name: str) -> Any: ...

    def geaendert(self, entity_id: str | None) -> datetime | None: ...

    def gemeldet(self, entity_id: str | None) -> datetime | None:
        """``last_reported``: zuletzt geschrieben, auch ohne Änderung (ein eingefrorener Sensor bleibt stehen)."""
        ...

    def aktualisiert(self, entity_id: str | None) -> datetime | None:
        """``last_updated``: zuletzt mit Änderung geschrieben (Zustand oder Attribut)."""
        ...

    def person(self, user_id: str | None) -> str | None: ...


@dataclass(frozen=True)
class Aufruf:
    dienst: str  # z. B. "select.select_option" oder "script.raten_zuruecksetzen"
    entity_id: str | None = None
    daten: dict = field(default_factory=dict)
    weiter: bool = False  # continue_on_error


# Helfer gleich sichern (1.x B-251, Paket 1.79.0): Home Assistant merkt sich ihre Werte sonst nur alle 15 Minuten und beim Beenden.
# Nach einem Absturz fehlte sonst der Merker eines laufenden Eingriffs, und niemand löste ihn. Beim Beobachten ohne Wirkung (treiber.py).
SICHERN = Aufruf("homeassistant.save_persistent_states", weiter=True)


@dataclass(frozen=True)
class Pause:
    sekunden: int


@dataclass(frozen=True)
class Warte:
    """``wait_template`` mit ``timeout``. Der Ablauf bekommt zurück, ob die Bedingung erfüllt wurde (``wait.completed``)."""

    bedingung: Callable[[], bool]
    timeout: int  # Sekunden


@dataclass(frozen=True)
class Meldung:
    anlass: str
    titel: str
    text: str
    # Knöpfe der Push-Meldung (Companion-App, ab Baustein 5): ({"action": "AKKU_…", "title": "…"}, {"action": "URI", …})
    knoepfe: tuple = ()
    link: str = ""  # Seite, die ein Tippen auf die Meldung öffnet (ab Baustein 5)
    # Titel und Text in der Sprache des Logbuchs („Nur beobachten – würde melden: …“); leer = wie oben
    log: tuple[str, str] | tuple[()] = ()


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
    eltern: str | None = None  # to_state.context.parent_id (gesetzt = von einer Automation geschaltet)
    daten: Any = None  # Schnappschuss beim Auslösen (oberste Variablen des Blueprints), je Ablauf eigene Form
    ereignis: dict | None = None  # Ereignis-Auslöser (ab Baustein 5): trigger.event.data; Benutzer in user_id
    gedacht: bool = False  # beim Auslösen galt „Nur beobachten“ – darf später nicht als echter Wechsel gelten
    alt_seit: datetime | None = None  # from_state.last_changed: seit wann der alte Zustand galt


Lauf = Generator[Any, Any, None]

# ---------------------------------------------------------------------------------------------------------------------
# Auslöser als Beschreibung (ab Laden & Halten): der Treiber hängt sie in Home Assistant ein, der Prüfstand rechnet sie
# sekundenweise. Reihenfolge = Reihenfolge im Blueprint.


@dataclass(frozen=True)
class AufZustand:
    """``trigger: state``. Ohne von/nach/nicht_nach löst auch eine Änderung nur der Attribute aus (wie in HA);
    ``nur_zustand`` steht für ``to: ~`` (jede Änderung des Zustands, aber nicht nur der Attribute).

    ``dauer`` (``for:``, ab der Lade-Grenze): erst, wenn die Entität so lange auf dem neuen Zustand blieb. Wechselt sie
    vorher den Zustand, verfällt es (Änderungen nur der Attribute nicht); eine neue passende Änderung beginnt von vorn
    (``async_track_same_state`` in HA)."""

    id: str
    entitaeten: tuple[str, ...]
    von: str | None = None
    nach: str | None = None
    nicht_nach: tuple[str, ...] = ()
    nur_zustand: bool = False
    dauer: int = 0  # Sekunden


@dataclass(frozen=True)
class AufVorlage:
    """``trigger: template`` – löst beim Wechsel von falsch auf wahr aus, mit ``dauer`` erst, wenn es so lange wahr
    blieb. Beim Einhängen (Start von HA) übernimmt sie den Wert, ohne auszulösen."""

    id: str
    bedingung: Callable[[Welt], bool]
    dauer: int = 0  # Sekunden (``for:``)
    minuetlich: bool = False  # nutzt die Uhrzeit (``now()``): HA rechnet sie zu jeder vollen Minute neu


@dataclass(frozen=True)
class AufUhrzeit:
    """``trigger: time`` mit ``at: input_datetime``: der Zeitstempel der Entität."""

    id: str
    entity_id: str


@dataclass(frozen=True)
class AufTageszeit:
    """``trigger: time`` mit ``at: "HH:MM:SS"`` – jeden Tag zu dieser Uhrzeit (Ortszeit)."""

    id: str
    zeit: str  # "HH:MM:SS"


@dataclass(frozen=True)
class AufEreignis:
    """``trigger: event`` mit ``event_type`` (ab Baustein 5) – z. B. ein Knopf in einer Push-Meldung
    (``mobile_app_notification_action``). Daten in ``Ausloeser.ereignis``, Benutzer des Kontexts in ``user_id``."""

    id: str
    typ: str


@dataclass(frozen=True)
class AufTakt:
    """``trigger: time_pattern`` mit ``minutes: "/n"`` (Sekunde 0) – oder mit ``sekunden``: ``seconds: "/n"`` (jede
    Minute, Ortszeit; ``minuten`` zählt dann nicht). ``versatz`` (ab der Lade-Grenze): zur Sekunde ``versatz``,
    ``versatz + n`` … – so stehen mehrere feste Sekunden (``seconds: "15"`` und ``"45"``) für einen Auslöser."""

    id: str
    minuten: int
    sekunden: int = 0
    versatz: int = 0


@dataclass(frozen=True)
class AufStart:
    """``trigger: homeassistant``, ``event: start``."""

    id: str = "start"


def passt_zustand(t: AufZustand, alt: str | None, neu: str | None, nur_attribute: bool) -> bool:
    """Ob ein Zustands-Auslöser zu einer Änderung passt (``homeassistant/triggers/state.py``)."""
    if t.von is None and t.nach is None and not t.nicht_nach and not t.nur_zustand:
        return True
    if nur_attribute:
        return False
    if t.von is not None and alt != t.von:
        return False
    if t.nach is not None and neu != t.nach:
        return False
    return neu not in t.nicht_nach

# ---------------------------------------------------------------------------------------------------------------------
# Werte wie die Filter in Vorlagen von Home Assistant


def zahl(wert: Any, sonst: float | None = None) -> float | None:
    """Filter ``float(sonst)``."""
    try:
        return float(wert)
    except (TypeError, ValueError):
        return sonst


_IN_WATT = {"kW": 1000, "MW": 1000000}


def watt_faktor(w: Welt, entity_id: str | None) -> int:
    """Faktor auf Watt nach der Einheit des Sensors (1.x B-196): kW und MW rechnen um, alles andere gilt als W."""
    einheit = w.attribut(entity_id, "unit_of_measurement") if entity_id else None
    return _IN_WATT.get(einheit, 1) if isinstance(einheit, str) else 1


def watt(w: Welt, entity_id: str | None, sonst: float | None = 0.0) -> float | None:
    """Leistung eines Sensors in W, auch wenn er kW oder MW liefert; ohne Zahl ``sonst`` (schon in W). Wie in den Vorlagen
    ``states(e) | float(0) * {'kW': 1000, 'MW': 1000000}.get(state_attr(e, 'unit_of_measurement'), 1)``."""
    wert = zahl(w.zustand(entity_id), None)
    return sonst if wert is None else wert * watt_faktor(w, entity_id)


# Kurze Ausfälle (1.x B-238, Paket 1.79.0): byd_hvs meldet nach einer gescheiterten Abfrage nichts bis zur nächsten, ab Werk also gut
# 10 Minuten lang. Bis 15 Minuten danach läuft weiter, was läuft, und nichts Neues beginnt. Danach gilt ein Wert als nicht lesbar.
KURZ_S = 900


def kurz_weg(w: Welt, entity_id: str | None) -> bool:
    """Keine Zahl, aber erst seit weniger als ``KURZ_S`` (nach ``last_changed``). Gibt es die Entität nicht, gilt das nicht."""
    seit = w.geaendert(entity_id) if entity_id else None
    return seit is not None and not ist_zahl(w.zustand(entity_id)) and (w.jetzt() - seit).total_seconds() < KURZ_S


def runden(wert: Any, sonst: Any = None) -> Any:
    """Filter ``round(0)`` (``forgiving_round``): ganze Zahl; ohne Zahl ``sonst``."""
    try:
        return int(round(float(wert), 0))
    except (TypeError, ValueError):
        return sonst


def ganz(wert: Any, sonst: int = 0) -> int:
    """Filter ``int(sonst)``: Zahl abschneiden (wie ``int(float(x))``), sonst ``sonst``."""
    try:
        return int(wert)
    except (TypeError, ValueError):
        try:
            return int(float(wert))
        except (TypeError, ValueError, OverflowError):
            return sonst


def ist_zahl(wert: Any) -> bool:
    """Test/Filter ``is_number`` von Home Assistant: als Zahl lesbar und endlich."""
    if isinstance(wert, bool):
        return False
    try:
        return math.isfinite(float(wert))
    except (TypeError, ValueError):
        return False


def zeit_text(w: Welt, ts: float, fmt: str) -> str:
    """Filter ``timestamp_custom(fmt)`` (Ortszeit wie ``now()``)."""
    return datetime.fromtimestamp(float(ts), w.jetzt().tzinfo).strftime(fmt)
