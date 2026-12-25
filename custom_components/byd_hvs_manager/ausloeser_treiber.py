"""Treiber für Abläufe, die ihre Auslöser beschreiben (Baustein 1 und 2, Z-032/Z-033 im Backlog 2.0).

Der Kern liefert ``ausloeser()`` (``AufZustand``, ``AufVorlage``, ``AufUhrzeit``, ``AufTakt``, ``AufStart`` aus
ablauf.py), ``schnappschuss`` und ``lauf``. Hier werden die Auslöser so ausgewertet, wie Home Assistant die eines
Blueprints auswertet (gelesen in 2024.11.3 und 2026.12.0):

- **Zustand:** von/nach/nicht_nach; ohne alle drei löst auch eine Änderung nur der Attribute aus. Mit Dauer (``for:``)
  erst, wenn die Entität so lange auf dem neuen Zustand blieb; ein anderer Zustand vorher lässt es verfallen.
- **Vorlage:** löst beim Wechsel auf wahr aus – aber nur, wenn sie vorher falsch war („scharf“). Beim Einhängen ist sie
  nur scharf, wenn sie falsch ist (was beim Start schon wahr ist, löst also nicht aus). Mit Dauer (``for:``) erst nach
  Ablauf; wird sie vorher falsch, verfällt das.
- **Uhrzeit** aus einem ``input_datetime`` oder fest (``AufTageszeit``), **Takt** alle n Minuten (Sekunde 0, Ortszeit)
  oder alle n Sekunden (auch mit Versatz, z. B. Sekunde 15 und 45), **Start**.
- **Ereignis** (``AufEreignis``, ab Baustein 5): jedes Ereignis dieses Typs auf dem Bus, mit seinen Daten und dem
  Benutzer seines Kontexts (z. B. ein Knopf in einer Push-Meldung).

Die obersten Variablen und die Bedingung rechnet der Kern beim Auslösen (``schnappschuss``), noch im Rückruf – ein
Auslöser, den die Bedingung verwirft, belegt keinen Platz in der Schlange. Fallen Uhrzeit und Takt in dieselbe Sekunde,
kommen sie in der Reihenfolge des Blueprints in die Schlange, nicht in der der Zeitgeber.

Unterklassen (je Ablauf) liefern Stufe, alte Automationen, Optionen und den Kern (siehe ``Treiber``).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from functools import partial
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time, async_track_time_change
from homeassistant.util import dt as dt_util

from .ablauf import AufEreignis, AufStart, AufTageszeit, AufTakt, AufUhrzeit, AufVorlage, AufZustand, Ausloeser, passt_zustand
from .treiber import Treiber, Verbund

_LOGGER = logging.getLogger(__name__)


class AusloeserTreiber(Treiber):
    """Auslöser aus der Beschreibung des Kerns; Schlange (``MODUS``/``MAX`` des Kerns), Schreiben usw. aus ``Treiber``."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund) -> None:
        super().__init__(hass, entry, verbund)
        self.specs: list = []
        self._scharf: dict[int, bool] = {}
        self._zuletzt: dict[int, bool] = {}
        self._dauer_ab: dict[int, CALLBACK_TYPE] = {}
        self._uhr: dict[int, float] = {}
        self._uhr_ab: dict[int, CALLBACK_TYPE] = {}
        self._takt_zuletzt: dict[int, datetime] = {}
        self._zustand_ab: dict[tuple[int, str], tuple[str | None, CALLBACK_TYPE]] = {}  # (Auslöser, Entität) → (Zustand, ab)

    def _kern_setzen(self, kern: Any) -> None:
        """Für ``_bauen`` der Unterklassen: Kern, Auslöser, beobachtete Entitäten, Schlange."""
        self.kern = kern
        self.specs = kern.ausloeser()
        self.beobachtet = set(kern.beobachtet())
        self.modus = getattr(kern, "MODUS", "queued")
        self.max_laeufe = int(getattr(kern, "MAX", 10))

    @callback
    def _einhaengen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufVorlage):
                v = self._wert(t)
                self._zuletzt[i] = v
                self._scharf[i] = not v
            elif isinstance(t, AufUhrzeit):
                self._uhr_planen(i, t)
        if any(isinstance(t, AufVorlage) and t.minuetlich for t in self.specs):
            # Vorlagen mit Uhrzeit wie HA zu jeder vollen Minute neu; der Takt derselben Minute danach (Reihenfolge wie im
            # Blueprint: dort stehen diese Vorlagen vor dem Takt)
            self._ab.append(async_track_time_change(self.hass, self._jede_minute, second=0))
        else:
            for n in sorted({t.minuten for t in self.specs if isinstance(t, AufTakt) and not t.sekunden}):
                self._ab.append(async_track_time_change(self.hass, self._takt, minute=f"/{n}", second=0))
        for n, v in sorted({(t.sekunden, t.versatz) for t in self.specs if isinstance(t, AufTakt) and t.sekunden}):
            # wie time_pattern mit nur „seconds“: Stunde und Minute beliebig (mit Versatz: die festen Sekunden als Liste)
            sekunde: str | list[int] = f"/{n}" if not v else [x for x in range(60) if x % n == v]
            self._ab.append(async_track_time_change(self.hass, self._takt_sekunden, second=sekunde))
        for z in sorted({t.zeit for t in self.specs if isinstance(t, AufTageszeit)}):
            # wie ``trigger: time`` mit fester Uhrzeit; fällt sie auf einen Takt, kommen beide in einem Aufruf von _zeit
            h, m, s = (int(x) for x in z.split(":"))
            self._ab.append(async_track_time_change(self.hass, partial(self._tageszeit, (h, m, s)), hour=h, minute=m, second=s))
        for typ in sorted({t.typ for t in self.specs if isinstance(t, AufEreignis)}):
            self._ab.append(self.hass.bus.async_listen(typ, self._ereignis))

    @callback
    def async_stop(self) -> None:
        for ab in (*self._dauer_ab.values(), *self._uhr_ab.values(), *(x[1] for x in self._zustand_ab.values())):
            ab()
        self._dauer_ab.clear()
        self._zustand_ab.clear()
        self._uhr_ab.clear()
        self._uhr.clear()
        self._scharf.clear()
        self._zuletzt.clear()
        self._takt_zuletzt.clear()
        super().async_stop()

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def feuern(self, a: Ausloeser) -> None:
        """Schnappschuss und Bedingung jetzt, dann in die Schlange."""
        if self.kern is None:
            return
        try:
            x = self.kern.schnappschuss(self.welt, a)
        except Exception:  # noqa: BLE001 – wie HA: eine Vorlage, die nicht geht, startet keinen Lauf
            _LOGGER.exception("%s: Variablen für „%s“ nicht berechenbar", self.NAME, a.id)
            return
        if x is not None:
            self.ausloesen(x)

    @callback
    def _ereignis(self, event: Event) -> None:
        """Ein Ereignis auf dem Bus: Auslöser in der Reihenfolge des Blueprints."""
        daten = self._ereignis_daten(event)
        for t in self.specs:
            if isinstance(t, AufEreignis) and t.typ == event.event_type:
                self.feuern(Ausloeser(t.id, user_id=event.context.user_id, ereignis=dict(daten)))

    def _ereignis_daten(self, event: Event) -> dict[str, Any]:
        """Die Daten des Ereignisses für den Kern (Unterklassen dürfen ergänzen, z. B. der Wochenbericht)."""
        return dict(event.data)

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        if not self._bauen():
            return
        self.verbund.anmelden(self)
        self._einhaengen()
        if any(isinstance(t, AufStart) for t in self.specs):
            self.feuern(Ausloeser(next(t.id for t in self.specs if isinstance(t, AufStart))))
        _LOGGER.info("%s läuft (Stufe %s, wirksam %s)", self.NAME, self.stufe, self.wirksam())

    @callback
    def _ausloeser(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                   eltern: str | None, nur_attribute: bool) -> None:
        """In der Reihenfolge des Blueprints (so hängt HA die Zuhörer an)."""
        for i, t in enumerate(self.specs):
            if isinstance(t, AufZustand) and t.dauer:
                if eid in t.entitaeten:
                    self._zustand_dauer(i, t, Ausloeser(t.id, eid, alt, neu, name, user_id, eltern), nur_attribute)
            elif isinstance(t, AufZustand):
                if eid in t.entitaeten and passt_zustand(t, alt, neu, nur_attribute):
                    self.feuern(Ausloeser(t.id, eid, alt, neu, name, user_id, eltern))
            elif isinstance(t, AufVorlage):
                self._vorlage(i, t)
            elif isinstance(t, AufUhrzeit) and eid == t.entity_id:
                self._uhr_planen(i, t)

    @callback
    def _zustand_dauer(self, i: int, t: AufZustand, a: Ausloeser, nur_attribute: bool) -> None:
        """Zustands-Auslöser mit ``for:`` wie ``async_track_same_state``: Ein anderer Zustand lässt den wartenden verfallen,
        eine passende Änderung beginnt von vorn."""
        key = (i, str(a.entity_id))
        if (x := self._zustand_ab.get(key)) is not None and x[0] != a.neu:
            self._zustand_ab.pop(key)[1]()
        if not passt_zustand(t, a.alt, a.neu, nur_attribute):
            return
        if (x := self._zustand_ab.pop(key, None)) is not None:
            x[1]()

        @callback
        def nach_dauer(_now: datetime) -> None:
            self._zustand_ab.pop(key, None)
            self.feuern(a)

        self._zustand_ab[key] = (a.neu, async_call_later(self.hass, t.dauer, nach_dauer))

    @callback
    def _vorlagen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufVorlage):
                self._vorlage(i, t)

    def _wert(self, t: AufVorlage) -> bool:
        try:
            return bool(t.bedingung(self.welt))
        except Exception:  # noqa: BLE001
            _LOGGER.exception("%s: Vorlage „%s“ nicht auswertbar", self.NAME, t.id)
            return False

    @callback
    def _vorlage(self, i: int, t: AufVorlage) -> None:
        v = self._wert(t)
        if v == self._zuletzt.get(i):
            return  # HA meldet nur geänderte Ergebnisse
        self._zuletzt[i] = v
        if ab := self._dauer_ab.pop(i, None):
            ab()
        if not v:
            self._scharf[i] = True
            return
        if not self._scharf.get(i):
            return
        self._scharf[i] = False
        if not t.dauer:
            self.feuern(Ausloeser(t.id))
            return

        @callback
        def nach_dauer(_now: datetime) -> None:
            self._dauer_ab.pop(i, None)
            self.feuern(Ausloeser(t.id))

        self._dauer_ab[i] = async_call_later(self.hass, t.dauer, nach_dauer)

    @callback
    def _uhr_planen(self, i: int, t: AufUhrzeit) -> None:
        if ab := self._uhr_ab.pop(i, None):
            ab()
        self._uhr.pop(i, None)
        try:
            ts = float(self.welt.attribut(t.entity_id, "timestamp"))
        except (TypeError, ValueError):
            return
        if ts <= dt_util.utcnow().timestamp():
            return
        self._uhr[i] = ts
        self._uhr_ab[i] = async_track_point_in_utc_time(self.hass, self._uhrzeit, dt_util.utc_from_timestamp(ts))

    @callback
    def _takt(self, now: datetime) -> None:
        """Zeitgeber „alle n Minuten“ (HA gibt die Uhrzeit des Aufrufs mit, nicht die geplante)."""
        self._zeit(dt_util.as_local(now).replace(second=0, microsecond=0))

    @callback
    def _jede_minute(self, now: datetime) -> None:
        """Volle Minute: erst die Vorlagen mit Uhrzeit, dann der Takt (falls diese Minute dran ist)."""
        for i, t in enumerate(self.specs):
            if isinstance(t, AufVorlage) and t.minuetlich:
                self._vorlage(i, t)
        self._zeit(dt_util.as_local(now).replace(second=0, microsecond=0))

    @callback
    def _takt_sekunden(self, now: datetime) -> None:
        """Zeitgeber „alle n Sekunden“."""
        self._zeit(dt_util.as_local(now).replace(microsecond=0))

    @callback
    def _tageszeit(self, hms: tuple[int, int, int], now: datetime) -> None:
        """Zeitgeber einer festen Uhrzeit. HA gibt die Uhrzeit des Aufrufs mit: War HA gerade beschäftigt und kommt er zu
        spät, gilt trotzdem die geplante, sonst fiele der Lauf für diesen Tag (Wochenbericht: für diese Woche) aus."""
        lokal = dt_util.as_local(now)
        soll = lokal.replace(hour=hms[0], minute=hms[1], second=hms[2], microsecond=0)
        self._zeit(soll if soll <= lokal else soll - timedelta(days=1))

    @callback
    def _uhrzeit(self, now: datetime) -> None:
        """Zeitgeber aus einem input_datetime (HA gibt den geplanten Zeitpunkt mit)."""
        self._zeit(dt_util.as_local(now))

    @callback
    def _zeit(self, lokal: datetime) -> None:
        """Uhrzeit und Takt einer Sekunde – in der Reihenfolge des Blueprints, jeder höchstens einmal."""
        minute = lokal.replace(second=0, microsecond=0)
        faellig = []
        for i, t in enumerate(self.specs):
            if isinstance(t, AufUhrzeit):
                ts = self._uhr.get(i)
                if ts is None or ts > lokal.timestamp() + 0.5:
                    continue
                self._uhr.pop(i, None)
                if ab := self._uhr_ab.pop(i, None):
                    ab()
                try:  # wie HA: gilt der Zeitpunkt, den die Entität jetzt hat (geplant evtl. nach einem Schatten)
                    aktuell = float(self.welt.attribut(t.entity_id, "timestamp"))
                except (TypeError, ValueError):
                    continue
                if abs(aktuell - ts) < 1:
                    faellig.append(t)
                else:
                    self._uhr_planen(i, t)
            elif isinstance(t, AufTageszeit):
                sekunde = lokal.replace(microsecond=0)
                if sekunde.strftime("%H:%M:%S") == t.zeit and self._takt_zuletzt.get(i) != sekunde:
                    self._takt_zuletzt[i] = sekunde
                    faellig.append(t)
            elif isinstance(t, AufTakt) and t.sekunden:
                sekunde = lokal.replace(microsecond=0)
                if lokal.second % t.sekunden == t.versatz and self._takt_zuletzt.get(i) != sekunde:
                    self._takt_zuletzt[i] = sekunde
                    faellig.append(t)
            elif isinstance(t, AufTakt):
                if lokal.second == 0 and lokal.minute % t.minuten == 0 and self._takt_zuletzt.get(i) != minute:
                    self._takt_zuletzt[i] = minute
                    faellig.append(t)
        for t in faellig:
            self.feuern(Ausloeser(t.id))

    @callback
    def _neu_einplanen(self) -> None:
        for i, t in enumerate(self.specs):
            if isinstance(t, AufUhrzeit):
                self._uhr_planen(i, t)
        self._vorlagen()

    def diagnose(self) -> dict[str, Any]:
        d = super().diagnose()
        d["vorlagen_scharf"] = sum(1 for v in self._scharf.values() if v)
        d["uhrzeit_geplant"] = bool(self._uhr)
        return d
