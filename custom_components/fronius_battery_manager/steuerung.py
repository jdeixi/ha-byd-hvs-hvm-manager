"""Akku-Steuerung in Home Assistant (Baustein 1, Z-030/Z-031/Z-032 im Backlog 2.0).

Hängt den Ablauf aus steuerung_kern.py an Home Assistant: dieselben Auslöser wie der Blueprint (Zustände, Vorlagen,
Uhrzeit des Endes, Start, alle 5 Minuten), Läufe nacheinander (höchstens 10 in der Schlange), Wartezeiten echt.

**Eine Stelle schreibt:** Jeder Dienstaufruf eines Ablaufs geht durch ``_aufruf``. Dort gilt die Stufe:

- **Aus:** Nichts hängt sich an, nichts läuft.
- **Nur beobachten:** Kein Dienst wird aufgerufen, keine Meldung verschickt. Ins Logbuch kommt, was 2.0 getan hätte
  („würde …“). Was 2.0 schreiben würde, gilt für 2.0 selbst als geschrieben (Schatten), bis sich die echte Entität
  ändert – so läuft ein Probelauf ganz durch (Ende, zurück auf Automatik, Abgleich), statt fünfmal vergeblich auf den
  Wechselrichter zu warten. Läuft die alte Automation „Akku-Steuerung“ aus 1.x noch, überschreibt ihr echtes Schreiben
  den Schatten sofort; im Logbuch steht dann neben ihren Taten, was 2.0 daraus gemacht hätte. Sobald „Aktiv“ gilt, ist
  der Schatten weg.
- **Aktiv:** wie der Blueprint. Aber nur, solange keine alte Automation „Akku-Steuerung“ an ist (Z-031) – sonst
  bleibt es bei „Nur beobachten“, und ein Hinweis unter „Reparaturen“ nennt sie (pruefung.py, hinweise.py).

**Fehler wie in einer Automation:** Ein Dienst, der fehlt, oder falsche Daten beenden den Lauf immer. Andere Fehler von
Home Assistant (z. B. „Writing to the inverter failed“) beenden ihn nur, wo der Blueprint kein ``continue_on_error``
hat. Eine nicht verfügbare Entität überspringt Home Assistant selbst ohne Fehler (gelesen in 2024.11.3 und 2026.12.0).
Eine Meldung, die nicht ankommt, beendet keinen Lauf (sie geht dann in Home Assistant, wie bei den Warnungen).
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, callback
from homeassistant.exceptions import (HomeAssistantError, InvalidEntityFormatError, NoEntitySpecifiedError,
                                      ServiceNotFound, TemplateError)
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import altbestand
from . import steuerung_kern as SK
from .ablauf import Aufruf, Ausloeser, Logbuch, Meldung, Pause, Warte, sprache
from .const import (CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, CONF_STEUER_STUFE, CONF_STEUER_ZIEL, DOMAIN, STEUER_OPTIONEN,
                    STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, STUFE_BEOBACHTEN, STUFEN, WARN_SEITENLEISTE)

_LOGGER = logging.getLogger(__name__)
MAX_SCHLANGE = 10
MELDUNG_ID = {"fehler": "akku_steuerung_fehler"}  # sonst "akku_steuerung" (wie die Vorgabe des Blueprints, 1.30.0)
try:  # voluptuous heißt ab 2026 intern probatio; beide Namen fangen
    import voluptuous as _vol
    _UNGUELTIG: tuple[type[BaseException], ...] = (_vol.Invalid,)
except ImportError:  # pragma: no cover
    _UNGUELTIG = ()
_KONFIGURATIONSFEHLER = (ServiceNotFound, InvalidEntityFormatError, NoEntitySpecifiedError, TemplateError, *_UNGUELTIG)


class _Abbruch(Exception):
    pass


def rollen(options: dict[str, Any]) -> SK.SteuerRollen | None:
    """Rollen aus den Optionen (Vorgaben aus const.STEUER_ROLLEN). None, wenn eine Pflicht-Entität fehlt."""
    werte: dict[str, str | None] = {}
    for opt, (feld, vorgabe, pflicht) in STEUER_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return SK.SteuerRollen(**werte)


def optionen(options: dict[str, Any]) -> SK.SteuerOptionen:
    return SK.SteuerOptionen(**{feld: str(options.get(opt) or vorgabe) for opt, (feld, vorgabe) in STEUER_OPTIONEN.items()})


def stufe(options: dict[str, Any]) -> str:
    s = options.get(CONF_STEUER_STUFE, STUFE_AUS)
    return s if s in STUFEN else STUFE_AUS


class HAWelt:
    """Die Sicht der Abläufe auf Home Assistant (Protokoll ``ablauf.Welt``), bei „Nur beobachten“ mit Schatten:
    {entity_id: (Zustand, Attribute, seit)} für das, was 2.0 geschrieben hätte."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.schatten: dict[str, tuple[str, dict[str, Any], datetime]] = {}

    def jetzt(self) -> datetime:
        return dt_util.now()  # Ortszeit wie now() in Vorlagen (zählt für „volle und halbe Stunde“)

    def zustand(self, entity_id: str | None) -> str:
        if entity_id in self.schatten:
            return self.schatten[entity_id][0]
        st = self.hass.states.get(entity_id) if entity_id else None
        return st.state if st is not None else "unknown"

    def gibt_es(self, entity_id: str | None) -> bool:
        return bool(entity_id) and (entity_id in self.schatten or self.hass.states.get(entity_id) is not None)

    def attribut(self, entity_id: str | None, name: str) -> Any:
        if entity_id in self.schatten:
            return self.schatten[entity_id][1].get(name)
        st = self.hass.states.get(entity_id) if entity_id else None
        return st.attributes.get(name) if st is not None else None

    def geaendert(self, entity_id: str | None) -> datetime | None:
        if entity_id in self.schatten:
            return self.schatten[entity_id][2]
        st = self.hass.states.get(entity_id) if entity_id else None
        return st.last_changed if st is not None else None

    def schatten_setzen(self, s: Aufruf) -> tuple[str | None, str | None]:
        """Was der Aufruf schreiben würde, in den Schatten legen. (alter Zustand, neuer Zustand) oder (None, None)."""
        eid = s.entity_id
        if not eid:
            return None, None
        st = self.hass.states.get(eid)
        attrs = dict(self.schatten[eid][1]) if eid in self.schatten else (dict(st.attributes) if st is not None else {})
        d = s.daten
        if s.dienst in ("select.select_option", "input_select.select_option"):
            neu = str(d["option"])
        elif s.dienst in ("number.set_value", "input_number.set_value"):
            neu = str(float(d["value"]))
        elif s.dienst == "input_datetime.set_datetime" and "timestamp" in d:
            ts = float(d["timestamp"])
            neu = dt_util.as_local(dt_util.utc_from_timestamp(ts)).strftime("%Y-%m-%d %H:%M:%S")
            attrs["timestamp"] = ts
        elif s.dienst in ("input_boolean.turn_on", "input_boolean.turn_off"):
            neu = "on" if s.dienst.endswith("_on") else "off"
        else:
            return None, None
        alt = self.zustand(eid)
        self.schatten[eid] = (neu, attrs, dt_util.utcnow() if alt != neu else (self.geaendert(eid) or dt_util.utcnow()))
        return alt, neu

    def person(self, user_id: str | None) -> str | None:
        if not user_id:
            return None
        return next((st.name for st in self.hass.states.async_all("person") if st.attributes.get("user_id") == user_id), None)


class Steuerung:
    """Grundsteuerung (Modus, Leistung, Ziel, Ende). Weitere Abläufe (Laden & Halten …) hängen sich später gleich an."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.welt = HAWelt(hass)
        self.kern: SK.Grundsteuerung | None = None
        self._ab: list[CALLBACK_TYPE] = []
        self._ende_ab: CALLBACK_TYPE | None = None
        self._schlange: deque[Ausloeser] = deque()
        self._task: asyncio.Task | None = None
        self._wach: set[asyncio.Event] = set()
        self._beobachtet: set[str] = set()
        self._gestartet_mit: tuple = ()
        self.letzte: dict[str, Any] = {}  # für die Diagnose: letzter Lauf, letzter Fehler, verworfene Auslöser
        self.verworfen = 0

    # ---- Stufe ------------------------------------------------------------------------------------------------------

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options)

    def alte(self) -> list[str] | None:
        """Eingeschaltete alte Automationen „Akku-Steuerung“; None = nicht prüfbar."""
        return altbestand.alte_steuerung(self.hass)

    def wirksam(self) -> str:
        """Stufe, die gerade gilt: „Aktiv“ nur ohne eingeschaltete alte Automation (Z-031) – und nur, wenn sich das
        prüfen lässt."""
        s = self.stufe
        if s == STUFE_AKTIV:
            alte = self.alte()
            if alte is None or alte:
                return STUFE_BEOBACHTEN
        return s

    # ---- Ein- und Aushängen -----------------------------------------------------------------------------------------

    @callback
    def async_start(self) -> None:
        """Nach dem Start von Home Assistant einhängen (sofort, wenn er schon läuft)."""
        self._gestartet_mit = self._stand()
        self._ab.append(async_at_started(self.hass, self._beim_start))

    @callback
    def async_stop(self) -> None:
        for ab in self._ab:
            ab()
        self._ab.clear()
        if self._ende_ab:
            self._ende_ab()
            self._ende_ab = None
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None
        self._schlange.clear()
        self.welt.schatten.clear()
        self.kern = None

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_STEUER_STUFE, CONF_STEUER_ZIEL, CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, *STEUER_ROLLEN, *STEUER_OPTIONEN)
        return tuple(str(o.get(k)) for k in keys)

    @callback
    def apply(self) -> None:
        """Optionen der Steuerung geändert: neu einhängen (ein laufender Lauf endet; der Abgleich alle 5 min holt nach).
        Andere Optionen (Warnungen, Abfrage …) lassen sie in Ruhe."""
        if self._stand() == self._gestartet_mit:
            return
        self.async_stop()
        self.async_start()

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        o = self.entry.options
        r = rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Akku-Steuerung: Entitäten im Dialog unvollständig – sie bleibt aus")
            return
        self.kern = SK.Grundsteuerung(r, optionen(o), SK.SteuerEinstellungen(
            erlaubt=SK.erlaubte(o.get(CONF_STEUER_ERLAUBT)), skript=(str(o.get(CONF_STEUER_SKRIPT) or "").strip() or None),
            sprache=sprache(self.hass.config.language)))
        self._beobachtet = {e for e in (*self.kern.beobachtet(), r.halten, r.merker, r.bremse) if e}
        self.kern.vorlagen_start(self.welt)
        self._ab.append(self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._zustand, event_filter=self._filter))
        self._ab.append(async_track_time_change(self.hass, self._pruefung, minute="/5", second=0))
        self._ende_planen()
        self.ausloesen(Ausloeser("start"))
        _LOGGER.info("Akku-Steuerung läuft (Stufe %s, wirksam %s)", self.stufe, self.wirksam())

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def _filter(self, data: Any) -> bool:
        return data.get("entity_id") in self._beobachtet

    @callback
    def _zustand(self, event: Event) -> None:
        if self.kern is None:
            return
        eid = event.data["entity_id"]
        alt, neu = event.data.get("old_state"), event.data.get("new_state")
        alt_zustand = self.welt.zustand(eid) if eid in self.welt.schatten else (alt.state if alt else None)
        self.welt.schatten.pop(eid, None)  # die echte Entität hat sich geändert: sie gilt wieder
        self._verarbeiten(eid, alt_zustand, neu.state if neu else None, neu.name if neu else None,
                          neu.context.user_id if neu else None)

    @callback
    def _verarbeiten(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None) -> None:
        """Eine Änderung (echt oder im Schatten): Wartende wecken, Auslöser prüfen."""
        if self.kern is None:
            return
        for w in list(self._wach):  # wartende Läufe prüfen ihre Bedingung neu
            w.set()
        for a in self.kern.ausloeser_zustand(eid, alt, neu, name, user_id):
            self.ausloesen(a)
        if eid == self.kern.r.ende:
            self._ende_planen()
        for a in self.kern.ausloeser_vorlagen(self.welt):
            self.ausloesen(a)

    @callback
    def _pruefung(self, _now: datetime) -> None:
        self.ausloesen(Ausloeser("pruefung"))

    @callback
    def _ende_planen(self) -> None:
        if self._ende_ab:
            self._ende_ab()
            self._ende_ab = None
        ts = self.kern.ende_zeitpunkt(self.welt) if self.kern else None
        if ts is None:
            return
        zeit = dt_util.utc_from_timestamp(ts)
        if zeit > dt_util.utcnow():
            self._ende_ab = async_track_point_in_utc_time(self.hass, self._ende, zeit)

    @callback
    def _ende(self, _now: datetime) -> None:
        self._ende_ab = None
        self.ausloesen(Ausloeser("ende"))

    @callback
    def ausloesen(self, a: Ausloeser) -> None:
        if self.kern is None:
            return
        if len(self._schlange) >= MAX_SCHLANGE:  # wie „queued, max: 10“: weitere verfallen
            self.verworfen += 1
            _LOGGER.warning("Akku-Steuerung: schon %s Läufe in der Schlange – Auslöser „%s“ verfällt", MAX_SCHLANGE, a.id)
            return
        self._schlange.append(a)
        if self._task is None or self._task.done():
            self._task = self.entry.async_create_background_task(self.hass, self._abarbeiten(), "fronius_battery_manager_steuerung")

    async def _abarbeiten(self) -> None:
        while self._schlange and self.kern is not None:
            a = self._schlange.popleft()
            try:
                await self._lauf(a)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 – ein Fehler im Ablauf darf die Schlange nicht anhalten
                _LOGGER.exception("Akku-Steuerung: Lauf „%s“ abgebrochen", a.id)
                self.letzte["fehler"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "lauf": a.id}

    # ---- Einen Lauf treiben -----------------------------------------------------------------------------------------

    async def _lauf(self, a: Ausloeser) -> None:
        kern = self.kern
        if kern is None:
            return
        self.letzte["lauf"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "id": a.id}
        self._schatten_pruefen()
        ctx = Context()
        gen = kern.lauf(self.welt, a)
        wert: Any = None
        while True:
            try:
                schritt = gen.send(wert)
            except StopIteration:
                return
            wert = None
            if isinstance(schritt, Aufruf):
                try:
                    wert = await self._aufruf(schritt, ctx)
                except _Abbruch:
                    gen.close()
                    return
            elif isinstance(schritt, Pause):
                await asyncio.sleep(schritt.sekunden)
            elif isinstance(schritt, Warte):
                await self._warte(schritt.bedingung, schritt.timeout)
            elif isinstance(schritt, Meldung):
                await self._melde(schritt)
            elif isinstance(schritt, Logbuch):
                self._log(schritt.name, schritt.text, schritt.entity_id)

    @callback
    def _schatten_pruefen(self) -> None:
        if self.welt.schatten and self.wirksam() == STUFE_AKTIV:
            self.welt.schatten.clear()
            for w in list(self._wach):
                w.set()

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        """Die eine Stelle, die schreibt."""
        if self.wirksam() != STUFE_AKTIV:
            self._log(self.kern.t["name"] if self.kern else "Akku-Steuerung", self._wuerde(s), self.kern.r.modus if self.kern else None)
            alt, neu = self.welt.schatten_setzen(s)
            if neu is not None and s.entity_id:
                self._verarbeiten(s.entity_id, alt, neu, self._name(s.entity_id), None)
            return True
        self._schatten_pruefen()
        domain, _, dienst = s.dienst.partition(".")
        daten = dict(s.daten)
        if s.entity_id:
            daten["entity_id"] = s.entity_id
        try:
            await self.hass.services.async_call(domain, dienst, daten, blocking=True, context=ctx)
        except _KONFIGURATIONSFEHLER as err:
            _LOGGER.error("Akku-Steuerung: %s (%s) – Lauf beendet", s.dienst, err)
            raise _Abbruch from err
        except HomeAssistantError as err:
            self.letzte["fehler"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "dienst": s.dienst, "text": str(err)}
            if not s.weiter:
                _LOGGER.warning("Akku-Steuerung: %s ging nicht (%s) – Lauf beendet", s.dienst, err)
                raise _Abbruch from err
            _LOGGER.info("Akku-Steuerung: %s ging nicht (%s)", s.dienst, err)
            return False
        except Exception as err:  # noqa: BLE001 – wie Home Assistant: andere Fehler beenden den Lauf
            _LOGGER.exception("Akku-Steuerung: %s – Lauf beendet", s.dienst)
            raise _Abbruch from err
        return True

    def _wuerde(self, s: Aufruf) -> str:
        de = sprache(self.hass.config.language) == "de"
        name = self._name(s.entity_id) if s.entity_id else s.dienst
        wert = s.daten.get("option", s.daten.get("value"))
        if s.dienst == "input_datetime.set_datetime":
            wert = dt_util.as_local(dt_util.utc_from_timestamp(float(s.daten["timestamp"]))).strftime("%d.%m. %H:%M:%S")
        if s.dienst.startswith("script."):
            return f"Nur beobachten – würde {name} ausführen" if de else f"Observe only – would run {name}"
        return (f"Nur beobachten – würde {name} auf „{wert}“ stellen" if de
                else f"Observe only – would set {name} to “{wert}”")

    def _name(self, entity_id: str) -> str:
        st = self.hass.states.get(entity_id)
        return st.name if st is not None else entity_id

    async def _warte(self, bedingung: Callable[[], bool], timeout: float) -> None:
        """Wie ``wait_template``: sofort prüfen, dann bei jeder Änderung einer beobachteten Entität, höchstens ``timeout``."""
        if bedingung():
            return
        wach = asyncio.Event()
        self._wach.add(wach)
        ende = self.hass.loop.time() + timeout
        try:
            while not bedingung():
                rest = ende - self.hass.loop.time()
                if rest <= 0:
                    return
                wach.clear()
                try:
                    await asyncio.wait_for(wach.wait(), rest)
                except asyncio.TimeoutError:
                    return
        finally:
            self._wach.discard(wach)

    async def _melde(self, m: Meldung) -> None:
        if self.wirksam() != STUFE_AKTIV:
            de = sprache(self.hass.config.language) == "de"
            self._log(self.kern.t["name"] if self.kern else "Akku-Steuerung",
                      (f"Nur beobachten – würde melden: {m.titel}: {m.text}" if de
                       else f"Observe only – would notify: {m.titel}: {m.text}"), self.kern.r.modus if self.kern else None)
            return
        ziel = str(self.entry.options.get(CONF_STEUER_ZIEL) or WARN_SEITENLEISTE)
        if ziel != WARN_SEITENLEISTE and self.hass.services.has_service("notify", ziel):
            try:
                await self.hass.services.async_call("notify", ziel, {"title": m.titel, "message": m.text}, blocking=True)
                return
            except Exception as err:  # noqa: BLE001 – eine Meldung darf nie verloren gehen
                _LOGGER.warning("Push an notify.%s ging nicht (%s) – Meldung kommt in Home Assistant", ziel, err)
        elif ziel != WARN_SEITENLEISTE:
            _LOGGER.warning("Dienst notify.%s fehlt – Meldung kommt in Home Assistant", ziel)
        try:
            await self.hass.services.async_call("persistent_notification", "create", {
                "title": m.titel, "message": m.text, "notification_id": MELDUNG_ID.get(m.anlass, "akku_steuerung")}, blocking=True)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Akku-Steuerung: Meldung ging nicht")

    @callback
    def _log(self, name: str, text: str, entity_id: str | None) -> None:
        async_log_entry(self.hass, name, text, DOMAIN, entity_id)

    def diagnose(self) -> dict[str, Any]:
        return {"stufe": self.stufe, "wirksam": self.wirksam() if self.kern else STUFE_AUS, "laeuft": self.kern is not None,
                "alte_an": (lambda a: -1 if a is None else len(a))(self.alte()), "schlange": len(self._schlange), "verworfen": self.verworfen,
                "letzte": dict(self.letzte)}
