"""Treiber für die Abläufe der Akku-Steuerung in Home Assistant (Baustein 1, Z-032 im Backlog 2.0).

Ein Treiber je Ablauf (Grundsteuerung, Laden & Halten, Ladesperre …): eigene Schlange wie „mode“/„max“, eine
Stelle, die schreibt (``_aufruf``), Warten auf Zustände, Meldungen. So wartet Laden & Halten auf die Steuerung, wie zwei
Automationen aufeinander warten. Gemeinsam ist nur der **Verbund**: ein Zuhörer für Zustandsänderungen und der Schatten.

**Stufen** (je Treiber):

- **Aus:** Nichts hängt sich an, nichts läuft.
- **Nur beobachten:** Kein Dienst wird aufgerufen, keine Meldung verschickt. Ins Logbuch kommt, was 2.0 getan hätte
  („würde …“). Was ein beobachtender Treiber schreiben würde, gilt für **alle beobachtenden** Treiber als geschrieben
  (Schatten), bis sich die echte Entität ändert – so läuft ein Probelauf ganz durch, und Laden & Halten sieht im Probelauf
  das „Laden aus Netz“, das die beobachtende Steuerung weiterführt. Ein **aktiver** Treiber sieht nur echte Zustände:
  Was ein anderer nur gedacht hat, darf nie zu einem echten Schreiben führen.
- **Aktiv:** wie der Blueprint – aber nur, solange keine alte Automation derselben Art aus 1.x an ist und sich das prüfen
  lässt (Z-031); sonst gilt „Nur beobachten“.

**Beobachten neben der alten Automation** (``neben_alter``, Z-177): Beide rechnen zur selben Zeit. Kommt die alte zuerst dran, hat sie
schon gestellt, und 2.0 fände nichts mehr zu tun oder schriebe etwas Falsches. Darum kommt 2.0 ihr dann bei Takt, Uhrzeit und
Dauer (``for:``) um einen Augenblick zuvor (``_zeitgeber``, ``_zum_zeitpunkt``, ``_nach_dauer``). Bei Zustandsänderungen geht das
nicht; dort zählt der zuletzt **gemeldete** Stand, also der vor der Antwort der alten (``Verbund.gemeldeter_stand``). Mit „Aktiv“ und
beim Beobachten ohne alte Automation bleibt alles beim Zeitplan von Home Assistant, und es zählt, was dasteht.

Geht ein Treiber auf „Aktiv“ oder hört er auf, fällt **sein** Schatten weg. Die anderen beobachtenden Treiber sehen dann
wieder den echten Wert; dabei lösen keine Zustands-Auslöser aus, nur Wartende und Vorlagen prüfen neu.

**Eigene Schreibvorgänge tragen immer eine ``parent_id``** (Kennung des Verbunds), auch im Schatten. In Home Assistant
fehlt sie bei Automationen, die über die Uhrzeit ausgelöst wurden – bewusste Abweichung (wie Laden & Halten
sein eigenes Ausschalten erkennt: halten.py).

**Fehler wie in einer Automation:** Ein Dienst, der fehlt, oder falsche Daten beenden den Lauf immer. Andere Fehler von
Home Assistant (z. B. „Writing to the inverter failed“) beenden ihn nur, wo der Blueprint kein ``continue_on_error``
hat. Eine nicht verfügbare Entität überspringt Home Assistant selbst ohne Fehler (gelesen in 2024.11.3 und 2026.12.0).
Eine Meldung, die nicht ankommt, beendet keinen Lauf (sie geht dann in Home Assistant, wie bei den Warnungen). Antwortet
der Meldedienst nicht, gilt das nach ``push.FRIST_LAUF_S`` Sekunden ebenso – bewusste Abweichung: Eine Automation wartet ohne Ende,
und alle weiteren Läufe mit ihr (Z-119). Für alle anderen Dienste gibt es ebenfalls eine Frist (``_dienst``, Z-126).
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from contextvars import copy_context
from dataclasses import dataclass, fields, is_dataclass, replace
from datetime import datetime, timedelta
import logging
import re
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_LOGBOOK_ENTRY, EVENT_STATE_CHANGED, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, State, callback
from homeassistant.exceptions import (HomeAssistantError, InvalidEntityFormatError, NoEntitySpecifiedError,
                                      ServiceNotFound, TemplateError)
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time, async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_now

from . import logbuch_kern as LK
from .ablauf import SICHERN, Aufruf, Ausloeser, Logbuch, Meldung, Pause, Warte
from .const import CONF_KNOEPFE_STUFE, CONF_STEUER_ZIEL, DOMAIN, MELDEZIEL_GLEICH, MELDEZIELE, STUFE_AKTIV, STUFE_AUS, STUFE_BEOBACHTEN, WARN_SEITENLEISTE
from .push import FRIST_LAUF_S, async_push
from .sprachen import logsprache, satz
from .wochenbericht_kern import DID_RE, WOULD_RE

_LOGGER = logging.getLogger(__name__)
MAX_SCHLANGE = 10
_SAGT_ES = re.compile(r"^(Nur beobachten|Observe only)\b")  # Zeilen, die es schon selbst sagen
FRIST_DIENST_S = 45  # so lange darf ein Dienst brauchen, etwa ein Schreiben am Wechselrichter
VORSPRUNG_US = 10_000  # Takt neben der alten Automation: so kurz nach der vollen Sekunde (HA selbst: zufällig 50 000 bis 500 000)
SPAETESTENS_US = 500_000  # … und so spät rechnet HA selbst am Takt: Bis dahin gilt eine Dauer in vollen Minuten als erreicht
VORSPRUNG_S = 0.1  # Uhrzeit aus einem Helfer und Dauer (``for:``) neben der alten Automation: so viel früher
FRIST_ALTE_S = 120  # so viel später stellt eine alte Automation noch, was 2.0 schon gedacht hat (sie wartet auf den Wechselrichter)
FRIST_SKRIPT_S = 60  # so lange wartet ein Ablauf auf das eigene Skript („Raten zurücksetzen“ ist in Sekunden fertig)
try:  # voluptuous heißt ab 2026 intern probatio; beide Namen fangen
    import voluptuous as _vol
    _UNGUELTIG: tuple[type[BaseException], ...] = (_vol.Invalid,)
except ImportError:  # pragma: no cover
    _UNGUELTIG = ()
_KONFIGURATIONSFEHLER = (ServiceNotFound, InvalidEntityFormatError, NoEntitySpecifiedError, TemplateError, *_UNGUELTIG)


class _Abbruch(Exception):
    pass


@dataclass
class _Schatten:
    zustand: str
    attrs: dict[str, Any]
    seit: datetime
    wer: Treiber
    gedacht: datetime  # zuletzt gedacht, auch wenn sich nichts geändert hat


class Verbund:
    """Ein Zuhörer für alle Treiber eines Eintrags und der gemeinsame Schatten der beobachtenden Treiber."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.kennung = ulid_now()  # parent_id der eigenen Schreibvorgänge
        self.schatten: dict[str, _Schatten] = {}
        self.gemeldet: dict[str, State | None] = {}  # was die Treiber lesen → Zustand laut dem letzten Ereignis (gemeldeter_stand)
        self.treiber: list[Treiber] = []
        self._ab: CALLBACK_TYPE | None = None

    @callback
    def anmelden(self, t: Treiber) -> None:
        if t not in self.treiber:
            self.treiber.append(t)
        if self._ab is None:
            self._ab = self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._zustand, event_filter=self._filter)
        for eid in t.beobachtet:  # schon jetzt: Beim ersten Lesen wäre das Ereignis vielleicht gerade unterwegs
            self.gemeldet.setdefault(eid, self.hass.states.get(eid))

    @callback
    def abmelden(self, t: Treiber) -> None:
        self.schatten_weg(t)
        if t in self.treiber:
            self.treiber.remove(t)
        if not self.treiber and self._ab is not None:
            self._ab()
            self._ab = None
            self.gemeldet.clear()

    @callback
    def _filter(self, data: Any) -> bool:
        eid = data.get("entity_id")
        return eid in self.gemeldet or eid in self.schatten or any(eid in t.beobachtet for t in self.treiber)

    def gemeldeter_stand(self, t: Treiber, entity_id: str) -> State | None:
        """Neben einer alten Automation der Zustand, den das letzte Ereignis gemeldet hat, sonst immer der in Home Assistant.

        Die beiden unterscheiden sich nur, solange das Ereignis dazu noch unterwegs ist: Neuere Home Assistant (2026.12 ja, 2024.11
        nein) stellen Ereignisse, die ein Zuhörer auslöst, hinten an. Was die alte Automation auf ein Ereignis hin stellt, steht
        deshalb schon da, bevor 2.0 von diesem Ereignis erfährt."""
        st = self.hass.states.get(entity_id)
        if self._ab is None:
            return st  # der Verbund hört nicht zu
        zuletzt = self.gemeldet.setdefault(entity_id, st)
        if zuletzt is st or zuletzt is None or st is None:
            return st
        return zuletzt if t.neben_alter() else st

    def sichtbar(self, t: Treiber, entity_id: str | None) -> _Schatten | None:
        return self.schatten.get(entity_id) if entity_id and self.schatten and t.sieht_schatten() else None

    @callback
    def _zustand(self, event: Event) -> None:
        """Eine echte Änderung: Der Schatten dieser Entität fällt (die echte gilt wieder), dann sieht jeder Treiber die
        Änderung aus seiner Sicht (beobachtende vom Schattenwert aus). Tritt neben einer alten Automation ein, was sie eben
        erst gedacht haben, hat die alte dasselbe gestellt: Das ist für sie keine Änderung. Hat es ein Mensch gestellt oder ist der
        Gedanke älter (``FRIST_ALTE_S``), zählt es wie immer."""
        eid = event.data["entity_id"]
        alt, neu = event.data.get("old_state"), event.data.get("new_state")
        if eid in self.gemeldet:
            self.gemeldet[eid] = neu
        if not any(eid in t.beobachtet for t in self.treiber):
            # Z-179: Ein Merker, auf den niemand wartet. Der echte neue Wert gilt; nur kurz nicht verfügbar ist keiner.
            if (eid in self.schatten and alt is not None and neu is not None and alt.state != neu.state
                    and not {alt.state, neu.state} & {STATE_UNAVAILABLE, STATE_UNKNOWN}):
                del self.schatten[eid]
            return
        sichten = {id(t): ((s.zustand, s.seit) if (s := self.sichtbar(t, eid)) is not None else (None, None)) for t in self.treiber}
        s = self.schatten.pop(eid, None)
        eben_gedacht = (s is not None and (dt_util.utcnow() - s.gedacht).total_seconds() < FRIST_ALTE_S
                        and (neu is None or neu.context.user_id is None))
        neu_zustand = neu.state if neu is not None else None
        for t in list(self.treiber):
            if eid not in t.beobachtet or t.kern is None:
                continue
            alt_t, seit = sichten.get(id(t), (None, None))
            if eben_gedacht and alt_t == neu_zustand and (alt is None or alt.state != neu_zustand) and t.neben_alter():
                t.neu_pruefen()  # sonst liefe alles doppelt
                continue
            if alt_t is None and alt is not None:
                alt_t, seit = alt.state, alt.last_changed
            t.alt_seit = seit
            t.verarbeiten(eid, alt_t, neu_zustand, neu.name if neu is not None else None,
                          neu.context.user_id if neu is not None else None, neu.context.parent_id if neu is not None else None,
                          alt_t is not None and neu_zustand is not None and alt_t == neu_zustand)

    @callback
    def schatten_setzen(self, t: Treiber, s: Aufruf) -> None:
        """Was der Aufruf schreiben würde, in den Schatten legen und den beobachtenden Treibern als Änderung zeigen.

        Ändert der Dienst auch in Home Assistant nichts, bleibt es dabei: Die Entität gibt es nicht, oder der Text ist zu lang für den
        Helfer. Sonst sähe der Ablauf seinen Merker als gespeichert an und schriebe Eingriffe auf, die es mit „Aktiv“ nicht gäbe (Z-212)."""
        eid = s.entity_id
        if not eid:
            return
        st = self.hass.states.get(eid)
        vorher = self.schatten.get(eid)
        if st is None and vorher is None:
            return
        attrs = dict(vorher.attrs) if vorher else (dict(st.attributes) if st is not None else {})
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
        elif s.dienst in ("input_text.set_value", "text.set_value"):  # Merker (JSON): sonst fände der Probelauf nie zum Lösen
            neu = str(d["value"])
            if isinstance(laenge := attrs.get("max"), (int, float)) and len(neu) > laenge:
                return
        else:
            return
        self.schatten_zustand(t, eid, neu, attrs)

    @callback
    def schatten_zustand(self, t: Treiber, eid: str, neu: str, attrs: dict[str, Any] | None = None) -> None:
        """Einen Zustand in den Schatten legen (ohne Dienst), z. B. was ein Gerät nach einem gedachten Umschalten zeigen
        würde. Die beobachtenden Treiber sehen es als Änderung.

        Vorher ist, was zuletzt gemeldet wurde (``gemeldeter_stand``): Hat die alte Automation gerade dasselbe gestellt und ist ihr
        Ereignis noch unterwegs, wäre es sonst hier keine Änderung und beim Ereignis auch keine mehr. Niemand erführe davon."""
        st = self.gemeldeter_stand(t, eid)
        vorher = self.schatten.get(eid)
        if attrs is None:
            attrs = dict(vorher.attrs) if vorher else (dict(st.attributes) if st is not None else {})
        alt = vorher.zustand if vorher else (st.state if st is not None else None)
        seit = vorher.seit if vorher else (st.last_changed if st is not None else dt_util.utcnow())
        jetzt = dt_util.utcnow()
        self.schatten[eid] = _Schatten(neu, attrs, jetzt if alt != neu else seit, t, jetzt)
        name = st.name if st is not None else eid
        for b in list(self.treiber):
            if (b is t or eid in b.beobachtet) and b.kern is not None and b.sieht_schatten():
                b.alt_seit = seit if alt is not None else None
                b.verarbeiten(eid, alt, neu, name, None, self.kennung, alt == neu)

    @callback
    def schatten_weg(self, t: Treiber) -> None:
        weg = [eid for eid, s in self.schatten.items() if s.wer is t]
        for eid in weg:
            del self.schatten[eid]
        if weg:
            for b in list(self.treiber):
                if b is not t and b.kern is not None and b.sieht_schatten():
                    b.neu_pruefen()


class HAWelt:
    """Die Sicht eines Treibers auf Home Assistant (Protokoll ``ablauf.Welt``); beobachtend mit dem Schatten."""

    def __init__(self, verbund: Verbund, treiber: Treiber) -> None:
        self.hass = verbund.hass
        self.verbund = verbund
        self.treiber = treiber

    def jetzt(self) -> datetime:
        n = dt_util.now()  # Ortszeit wie now() in Vorlagen (zählt für „volle und halbe Stunde“)
        v = self.treiber.vorgriff
        return n if v is None or v <= n else dt_util.as_local(v)

    def _stand(self, entity_id: str | None) -> State | None:
        return self.verbund.gemeldeter_stand(self.treiber, entity_id) if entity_id else None

    def zustand(self, entity_id: str | None) -> str:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.zustand
        st = self._stand(entity_id)
        return st.state if st is not None else "unknown"

    def gibt_es(self, entity_id: str | None) -> bool:
        return bool(entity_id) and (self.verbund.sichtbar(self.treiber, entity_id) is not None
                                    or self.hass.states.get(entity_id) is not None)

    def attribut(self, entity_id: str | None, name: str) -> Any:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.attrs.get(name)
        st = self._stand(entity_id)
        return st.attributes.get(name) if st is not None else None

    def geaendert(self, entity_id: str | None) -> datetime | None:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.seit
        st = self._stand(entity_id)
        return st.last_changed if st is not None else None

    def gemeldet(self, entity_id: str | None) -> datetime | None:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.seit
        st = self._stand(entity_id)
        return st.last_reported if st is not None else None

    def aktualisiert(self, entity_id: str | None) -> datetime | None:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.seit
        st = self._stand(entity_id)
        return st.last_updated if st is not None else None

    def person(self, user_id: str | None) -> str | None:
        if not user_id:
            return None
        return next((st.name for st in self.hass.states.async_all("person") if st.attributes.get("user_id") == user_id), None)


class Treiber:
    """Schlange, Schreiber, Warten und Meldungen für einen Ablauf. Unterklassen bauen den Kern und hängen die Auslöser an."""

    NAME = "Akku-Steuerung"  # für das Protokoll
    MELDUNG = "akku_steuerung"  # Kennung der Meldung in der Seitenleiste; Fehler: …_fehler
    MELDEZIEL = ""  # Schlüssel in const.MELDEZIELE; leer = meldet wie die Akku-Steuerung
    WR_FREI = False  # darf dieser Ablauf Kostal/SMA steuern, sobald 2.0 dort freigegeben ist (wr_steuern)?

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund) -> None:
        self.hass = hass
        self.entry = entry
        self.verbund = verbund
        self.welt = HAWelt(verbund, self)
        self.kern: Any = None
        self.alt_seit: datetime | None = None  # während ``_ausloeser``: seit wann der alte Zustand galt (from_state.last_changed)
        self.vorgriff: datetime | None = None  # der alten Automation zuvorgekommen: bis dahin gilt diese Zeit (HAWelt.jetzt)
        self.beobachtet: set[str] = set()
        self._ab: list[CALLBACK_TYPE] = []
        self._schlange: deque[Ausloeser] = deque()
        self._task: asyncio.Task | None = None
        self._marke: object | None = None  # der eine Arbeiter, der die Schlange abarbeitet
        self._aktuell: Ausloeser | None = None  # sein laufender Lauf
        self._wach: set[Callable[[], None]] = set()  # ``_warte``: prüft bei jeder Änderung, ob es so weit ist
        self._gestartet_mit: tuple = ()
        self._an = False  # zwischen async_start und async_stop
        self.letzte: dict[str, Any] = {}  # für die Diagnose: letzter Lauf, letzter Fehler
        self.verworfen = 0
        self.modus = "queued"  # wie „mode“ des Blueprints (queued oder single)
        self.max_laeufe = MAX_SCHLANGE  # wie „max“: laufender Lauf und wartende zusammen
        self._im_lauf = False

    # ---- von den Unterklassen ---------------------------------------------------------------------------------------

    @property
    def stufe(self) -> str:
        raise NotImplementedError

    def alte(self) -> list[str] | None:
        """Eingeschaltete alte Automationen derselben Art; None = nicht prüfbar."""
        return []

    def _stand(self) -> tuple:
        """Die Optionen, die diesen Treiber betreffen (ändern sie sich, hängt er sich neu an)."""
        raise NotImplementedError

    def _bauen(self) -> bool:
        """Kern und ``beobachtet`` aus den Optionen. False = bleibt aus."""
        raise NotImplementedError

    def _einhaengen(self) -> None:
        """Zeit-Auslöser anmelden (Zustände kommen über den Verbund)."""

    def _ausloeser(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                   eltern: str | None, nur_attribute: bool) -> None:
        """Zustands- und Vorlagen-Auslöser zu einer Änderung. Seit wann der alte Zustand galt, steht in ``self.alt_seit``."""

    def _vorlagen(self) -> None:
        """Nur die Vorlagen-Auslöser neu prüfen."""

    def _log_ziel(self) -> tuple[str, str | None]:
        """(Name, Entität) für das Logbuch."""
        return self.NAME, None

    def _offen_holen(self) -> list[Ausloeser]:
        """Auslöser, die beim letzten Aushängen noch offen waren und vor „start“ drankommen."""
        return []

    def _entfaellt(self, a: Ausloeser) -> bool:
        """Braucht es diesen Lauf nicht mehr, wenn er an der Reihe ist? (Die wartenden stehen in ``_schlange``.)"""
        return False

    def _neu_einplanen(self) -> None:
        """Der eigene Schatten ist weg: Zeit-Auslöser nach den echten Zuständen planen, Vorlagen neu prüfen."""

    # ---- Stufe ------------------------------------------------------------------------------------------------------

    def wirksam(self) -> str:
        """Stufe, die gerade gilt: „Aktiv“ nur ohne eingeschaltete alte Automation (Z-031) – und nur, wenn sich das
        prüfen lässt. Arbeitet der Treiber mit trockenen Steuer-Entitäten eines Übersetzers (Kostal/SMA, Stufe 3), bleibt er
        bei „Nur beobachten“ – sie schreiben nichts an den Wechselrichter."""
        s = self.stufe
        if s == STUFE_AKTIV:
            if self._trocken():
                return STUFE_BEOBACHTEN
            alte = self.alte()
            if alte is None or alte:
                return STUFE_BEOBACHTEN
        return s

    def neben_alter(self) -> bool:
        """Beobachtet dieser Treiber neben einer eingeschalteten alten Automation derselben Art?"""
        return self.kern is not None and self.wirksam() == STUFE_BEOBACHTEN and bool(self.alte())

    def _wr(self) -> Any:
        return getattr(getattr(self.entry, "runtime_data", None), "wr", None)

    def trocken(self) -> bool:
        """Für den Stand der Funktionen (1.x B-153): arbeitet der Treiber mit trockenen Steuer-Entitäten?"""
        return self._trocken()

    def _trocken(self) -> bool:
        """Arbeitet dieser Treiber mit einer trockenen Steuer-Entität (Rolle oder beobachtet)? Nur dann bleibt er bei
        „Nur beobachten“ – Treiber ohne sie (Wochenbericht, Knöpfe …) laufen wie eingestellt. Für die Akku-Steuerung
        (``WR_FREI``) sind sie nicht mehr trocken, sobald 2.0 diesen Wechselrichter steuern darf und alle drei Rollen auf
        ihn zeigen; für alle anderen bleiben sie es."""
        wr = self._wr()
        if not self._eigene_rollen():
            return False
        r = getattr(self.kern, "r", None)
        return not (self.WR_FREI and getattr(getattr(wr, "steuern", None), "frei", False) is True
                    and {k: getattr(r, k, None) for k in ("steuermodus", "netz_laden", "netz_entladen")}
                    == wr.steuer_entitaeten())

    def sieht_schatten(self) -> bool:
        return self.kern is not None and self.wirksam() != STUFE_AKTIV

    # ---- Ein- und Aushängen -----------------------------------------------------------------------------------------

    @callback
    def async_start(self) -> None:
        """Nach dem Start von Home Assistant einhängen (sofort, wenn er schon läuft)."""
        self._an = True
        self._gestartet_mit = self._stand()
        self._ab.append(async_at_started(self.hass, self._beim_start))

    @callback
    def async_stop(self) -> None:
        self._an = False
        for ab in self._ab:
            ab()
        self._ab.clear()
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None
        self._marke = None
        self._aktuell = None
        self._schlange.clear()
        self._im_lauf = False
        self.vorgriff = None
        # erst den Kern weg, dann abmelden: Dabei fällt der eigene Schatten, andere beobachtende Treiber rechnen neu und
        # legen vielleicht einen neuen hin – der darf hier keinen Lauf mehr auslösen
        self.kern = None
        self.beobachtet = set()
        self.verbund.abmelden(self)

    @callback
    def apply(self) -> None:
        """Optionen geändert: neu einhängen, wenn sie diesen Treiber betreffen (ein laufender Lauf endet; der Abgleich
        holt nach). Andere Optionen lassen ihn in Ruhe. Vor async_start gibt es nichts neu einzuhängen (es liest die
        Optionen selbst), nach async_stop nie mehr."""
        if not self._an or self._stand() == self._gestartet_mit:
            return
        self.async_stop()
        self.async_start()

    @callback
    def umbenannt(self, alte: set[str]) -> None:
        """Eigene Entitäten heißen anders (namen.py): neu einhängen, wenn der Kern eine davon noch beim alten Namen kennt – auch
        solche, die nicht in den Optionen stehen (der eigene Sensor als Vorgabe)."""
        if not self._an or self.kern is None:
            return
        rollen = [getattr(self.kern.r, f.name) for f in fields(self.kern.r)]
        if any(x in alte for v in rollen for x in (v if isinstance(v, (list, tuple)) else (v,)) if isinstance(x, str)):
            self.async_stop()
            self.async_start()

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        if not self._bauen():
            return
        self.verbund.anmelden(self)
        self._einhaengen()
        for a in self._offen_holen():
            self.ausloesen(a)
        self.ausloesen(Ausloeser("start"))
        _LOGGER.info("%s läuft (Stufe %s, wirksam %s)", self.NAME, self.stufe, self.wirksam())

    # ---- Zeitgeber --------------------------------------------------------------------------------------------------

    @callback
    def _zeitgeber(self, rueckruf: Callable[[datetime], None], **muster: Any) -> None:
        """Takt oder feste Uhrzeit wie ``async_track_time_change``. Neben einer alten Automation kommt der Rückruf zusätzlich schon
        ``VORSPRUNG_US`` nach der vollen Sekunde; der zweite Aufruf derselben Sekunde muss dann ohne Wirkung bleiben."""
        self._ab.append(async_track_time_change(self.hass, rueckruf, **muster))
        sekunden, minuten, stunden = (dt_util.parse_time_expression(muster.get(k), 0, ende)
                                      for k, ende in (("second", 59), ("minute", 59), ("hour", 23)))
        ab: list[CALLBACK_TYPE] = []
        # die Treiber untereinander immer in derselben Reihenfolge, wie die Zeitgeber von Home Assistant auch
        mikro = VORSPRUNG_US + 100 * self.verbund.treiber.index(self)

        @callback
        def planen(ab_wann: datetime) -> None:
            zeit = dt_util.find_next_time_expression_time(dt_util.as_local(ab_wann), sekunden, minuten, stunden)
            ab[:] = [async_track_point_in_utc_time(self.hass, frueh, zeit.replace(microsecond=mikro))]

        @callback
        def frueh(geplant: datetime) -> None:
            planen(dt_util.utcnow() + timedelta(seconds=1))
            if self.neben_alter():
                # „seit 5 Minuten“ zählt ab dem Takt, an dem eine alte Automation geschaltet hat, und die rechnet etwas später als 2.0
                self.vorgriff = geplant.replace(microsecond=SPAETESTENS_US)
                rueckruf(dt_util.as_local(geplant))

        planen(dt_util.utcnow())
        self._ab.append(lambda: ab[0]())

    @callback
    def _nach_dauer(self, dauer: float, rueckruf: Callable[[], None]) -> CALLBACK_TYPE:
        """``for:`` – nach ``dauer`` Sekunden einmal ``rueckruf``. Gibt das Abbestellen zurück."""
        return self._einmal(lambda f, frueher: async_call_later(self.hass, max(dauer - frueher, 0), f),
                            dt_util.utcnow() + timedelta(seconds=dauer), rueckruf)

    @callback
    def _zum_zeitpunkt(self, zeit: datetime, rueckruf: Callable[[], None]) -> CALLBACK_TYPE:
        """Uhrzeit aus einem Helfer – dann einmal ``rueckruf``. Gibt das Abbestellen zurück."""
        return self._einmal(lambda f, frueher: async_track_point_in_utc_time(self.hass, f, zeit - timedelta(seconds=frueher)),
                            zeit, rueckruf)

    def _einmal(self, bestellen: Callable[[Callable[[datetime], None], float], CALLBACK_TYPE], zeit: datetime,
                rueckruf: Callable[[], None]) -> CALLBACK_TYPE:
        """Neben einer alten Automation ``VORSPRUNG_S`` früher; für den Ablauf ist es dann schon ``zeit`` (``HAWelt.jetzt``)."""
        ab: list[CALLBACK_TYPE] = []

        @callback
        def um(_now: datetime) -> None:
            abbestellen()
            rueckruf()

        @callback
        def kurz_davor(now: datetime) -> None:
            if self.neben_alter():
                self.vorgriff = zeit
                um(now)

        @callback
        def abbestellen() -> None:
            for x in ab:
                x()

        ab.append(bestellen(um, 0))
        ab.append(bestellen(kurz_davor, VORSPRUNG_S))
        return abbestellen

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def verarbeiten(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                    eltern: str | None, nur_attribute: bool) -> None:
        """Eine Änderung (echt oder im Schatten): Wartende wecken, Auslöser prüfen."""
        if self.kern is None:
            return
        self._wecken()
        self._ausloeser(eid, alt, neu, name, user_id, eltern, nur_attribute)

    @callback
    def neu_pruefen(self) -> None:
        """Der Schatten eines anderen Treibers ist weg: Wartende und Vorlagen prüfen neu, keine Zustands-Auslöser."""
        if self.kern is None:
            return
        self._wecken()
        self._vorlagen()

    def _wecken(self) -> None:
        for pruefen in list(self._wach):
            pruefen()

    @property
    def beschaeftigt(self) -> bool:
        """Mitten in einem Lauf oder Läufe in der Schlange (für „Alles zurücksetzen“, Z-046: räumt noch auf)."""
        return self._im_lauf or bool(self._schlange)

    async def nachhelfen(self, s: Aufruf) -> bool | None:
        """Ein Aufruf von außen („Alles zurücksetzen“, Z-046) durch dieselbe Stelle, die schreibt – nur wenn „Aktiv“ wirkt
        und der Kern steht. Sonst None: nichts geschrieben, auch nichts im Schatten."""
        if self.kern is None or self.wirksam() != STUFE_AKTIV:
            return None
        try:
            return await self._aufruf(s, Context(parent_id=self.verbund.kennung))
        except _Abbruch:
            return False

    @callback
    def ausloesen(self, a: Ausloeser) -> None:
        if self.kern is None:
            return
        laufend = len(self._schlange) + (1 if self._im_lauf else 0)
        if laufend and (self.modus == "single" or laufend >= self.max_laeufe):
            # wie HA: „single“ verwirft, solange einer läuft; „queued, max: n“ zählt den laufenden mit
            self.verworfen += 1
            if self.modus != "single":
                _LOGGER.warning("%s: schon %s Läufe – Auslöser „%s“ verfällt", self.NAME, laufend, a.id)
            return
        self._schlange.append(a)
        if self._marke is not None:
            return  # der laufende Arbeiter nimmt ihn danach dran
        # Home Assistant führt den neuen Task noch in diesem Aufruf bis zum ersten echten Warten aus. Stellt der Lauf dabei
        # selbst etwas um, kommt dessen Ereignis hier wieder herein: Die Marke muss darum VOR dem Start stehen, sonst liefen
        # zwei Läufe nebeneinander (Z-119).
        self._marke = marke = object()
        try:
            task = self.entry.async_create_background_task(self.hass, self._abarbeiten(marke),
                                                           f"{DOMAIN}_{type(self).__name__.lower()}")
        except BaseException:  # sonst bliebe die Marke stehen und die Funktion liefe nie mehr
            if self._marke is marke:
                self._marke = None
            if a in self._schlange:  # sonst gälte er bei „single“ als laufend, und jeder weitere verfiele
                self._schlange.remove(a)
            raise
        if self._marke is marke:
            self._task = task
        elif not task.done():  # währenddessen angehalten (async_stop kannte den Task noch nicht)
            task.cancel()

    async def _abarbeiten(self, marke: object) -> None:
        try:
            while self._schlange and self.kern is not None and self._marke is marke:
                a = self._schlange.popleft()
                if self._entfaellt(a):
                    continue
                self._aktuell = a
                self._im_lauf = True
                try:
                    await self._lauf(a)
                except asyncio.CancelledError:
                    task = asyncio.current_task()
                    if self._marke is not marke or task is None or task.cancelling():
                        raise
                    # Niemand hat diesen Lauf abgebrochen: Ein Dienst reicht den Abbruch durch, etwa ein Skript, das jemand
                    # anhält. Nur dieser Lauf endet, die wartenden kommen dran.
                    _LOGGER.warning("%s: Lauf „%s“ beendet – ein aufgerufener Dienst wurde abgebrochen", self.NAME, a.id)
                except Exception:  # noqa: BLE001 – ein Fehler im Ablauf darf die Schlange nicht anhalten
                    _LOGGER.exception("%s: Lauf „%s“ abgebrochen", self.NAME, a.id)
                    self.letzte["fehler"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "lauf": a.id}
        finally:
            if self._marke is marke:  # sonst hat async_stop aufgeräumt, vielleicht läuft schon ein neuer Arbeiter
                self._im_lauf = False
                self._aktuell = None
                self._marke = None

    # ---- Einen Lauf treiben -----------------------------------------------------------------------------------------

    async def _lauf(self, a: Ausloeser) -> None:
        kern = self.kern
        if kern is None:
            return
        self.letzte["lauf"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "id": a.id}
        self._schatten_pruefen()
        ctx = Context(parent_id=self.verbund.kennung)
        gen = kern.lauf(self.welt, a)
        wert: Any = None
        while True:
            if self.kern is not kern:  # angehalten, der Abbruch kam aber nicht durch (ein Dienst kann ihn verschlucken)
                gen.close()
                return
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
                wert = await self._warte(schritt.bedingung, schritt.timeout)
            elif isinstance(schritt, Meldung):
                await self._melde(schritt)
            elif isinstance(schritt, Logbuch):
                self._log(schritt.name, self._zeile(schritt.text), schritt.entity_id, schritt.text)

    @callback
    def _schatten_pruefen(self) -> None:
        """Wirksam aktiv (z. B. die alte Automation ist jetzt aus): was dieser Treiber nur gedacht hat, fällt weg – und was
        er danach geplant hatte (Uhrzeit, Vorlage mit Dauer), richtet sich wieder nach den echten Zuständen."""
        if self.wirksam() == STUFE_AKTIV and any(s.wer is self for s in self.verbund.schatten.values()):
            self.verbund.schatten_weg(self)
            self._wecken()
            self._neu_einplanen()

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        """Die eine Stelle, die schreibt."""
        if s.dienst == SICHERN.dienst and self.wirksam() != STUFE_AKTIV:
            return True  # nur gedacht: Es gibt nichts zu sichern, und ins Logbuch gehört es nicht
        if self.wirksam() != STUFE_AKTIV:
            name, ent = self._log_ziel()
            self._log(name, self._wuerde(s), ent)
            self.verbund.schatten_setzen(self, s)
            return True
        self._schatten_pruefen()
        domain, _, dienst = s.dienst.partition(".")
        daten = dict(s.daten)
        if s.entity_id:
            daten["entity_id"] = s.entity_id
        try:
            await self._dienst(domain, dienst, daten, ctx)
        except _KONFIGURATIONSFEHLER as err:
            _LOGGER.error("%s: %s (%s) – Lauf beendet", self.NAME, s.dienst, err)
            raise _Abbruch from err
        except HomeAssistantError as err:
            self.letzte["fehler"] = {"zeit": dt_util.now().isoformat(timespec="seconds"), "dienst": s.dienst, "text": str(err)}
            if not s.weiter:
                _LOGGER.warning("%s: %s ging nicht (%s) – Lauf beendet", self.NAME, s.dienst, err)
                raise _Abbruch from err
            _LOGGER.info("%s: %s ging nicht (%s)", self.NAME, s.dienst, err)
            return False
        except Exception as err:  # noqa: BLE001 – wie Home Assistant: andere Fehler beenden den Lauf
            _LOGGER.exception("%s: %s – Lauf beendet", self.NAME, s.dienst)
            raise _Abbruch from err
        return True

    async def _dienst(self, domain: str, dienst: str, daten: dict[str, Any], ctx: Context) -> None:
        """Einen Dienst rufen und auf ihn warten, aber nicht ohne Ende – sonst stünden alle weiteren Läufe (Z-126). Bewusste
        Abweichung: Eine Automation wartet ohne Ende.

        - Antwortet der Wechselrichter nicht, gilt der Aufruf nach ``FRIST_DIENST_S`` als gescheitert, und Wiederholung und
          Warnung des Ablaufs greifen.
        - Ein Skript läuft nach ``FRIST_SKRIPT_S`` weiter, nur der Ablauf wartet nicht mehr darauf."""
        if domain != "script":
            frist = asyncio.timeout(FRIST_DIENST_S)
            try:
                async with frist:
                    await self.hass.services.async_call(domain, dienst, daten, blocking=True, context=ctx)
            except TimeoutError as err:
                if not frist.expired():
                    raise
                raise HomeAssistantError(f"keine Antwort nach {FRIST_DIENST_S:g} s") from err
            return
        task = self.hass.async_create_background_task(
            self.hass.services.async_call(domain, dienst, daten, blocking=True, context=ctx), f"{DOMAIN}_skript")
        try:
            await asyncio.wait({task}, timeout=FRIST_SKRIPT_S)
        except asyncio.CancelledError:  # der Lauf wird angehalten: das Skript auch, wie bisher
            task.cancel()
            raise
        if task.done():
            task.result()
            return
        _LOGGER.info("%s: %s.%s läuft nach %s s noch – es geht ohne Warten weiter", self.NAME, domain, dienst, FRIST_SKRIPT_S)

        def fertig(t: asyncio.Task) -> None:
            if not t.cancelled() and (err := t.exception()) is not None:
                _LOGGER.warning("%s: %s.%s endete mit einem Fehler (%s)", self.NAME, domain, dienst, err)

        task.add_done_callback(fertig)

    def _eigener_name(self, text: str) -> str:
        """Bei Kostal und SMA steuert 2.0 selbst, „fronius_modbus“ gibt es dort nicht (Z-225). Die Kerne nennen es trotzdem,
        sie bleiben wortgleich zu 1.x: Hier wird es ersetzt, in Meldungen und Zeilen, nachdem ``logbuch_kern`` den Satz des
        Ablaufs gesehen hat. Nur wenn dieser Treiber mit den Steuer-Entitäten von 2.0 arbeitet; sonst bleibt der Text."""
        if "fronius_modbus" not in text or not self._eigene_rollen():
            return text
        return text.replace("fronius_modbus", "BYD HVS/HVM Manager")

    def _eigene_rollen(self) -> bool:
        """Arbeitet dieser Treiber mit einer Steuer-Entität, die 2.0 für Kostal oder SMA selbst anlegt?"""
        wr = self._wr()
        eigene = set(wr.steuer_entitaeten().values()) if wr is not None and self.kern is not None else set()
        r = getattr(self.kern, "r", None)
        rollen = ({getattr(r, f.name, None) for f in fields(r)} if r is not None and is_dataclass(r) else set())
        return bool(eigene & (set(self.beobachtet) | rollen))

    def _zeile(self, text: str) -> str:
        """Logbuch-Zeile eines Ablaufs. Beobachtet 2.0 nur, steht es dabei (Z-166): Der Ablauf schreibt „bremst: …“ auch
        dann, wenn eine alte Automation schaltet. „(nur beobachtet)“ zählen Prüfstand und Wochenbericht als „hätte
        eingegriffen“, auch der alte von 1.x. Darum steht es nur an Zeilen, die sie sonst als Eingriff zählten, an den
        anderen ein Zusatz, den sie nicht kennen."""
        if self.wirksam() == STUFE_AKTIV or WOULD_RE.search(text) or _SAGT_ES.search(text):
            return text
        sprache = self.hass.config.language
        if DID_RE.search(text):
            return text + satz((" (nur beobachtet)", " (observed only)"), __name__, logsprache(sprache))
        return text + satz((" (2.0 beobachtet)", " (2.0 is observing)"), __name__, logsprache(sprache))

    def _wuerde(self, s: Aufruf) -> str:
        sp = logsprache(self.hass.config.language)  # Logbuch: Deutsch oder Englisch, nie die ganze Sprache
        name = self._name(s.entity_id) if s.entity_id else s.dienst
        wert = s.daten.get("option", s.daten.get("value"))
        if s.dienst == "input_datetime.set_datetime":
            wert = dt_util.as_local(dt_util.utc_from_timestamp(float(s.daten["timestamp"]))).strftime("%d.%m. %H:%M:%S")
        elif s.dienst in ("input_boolean.turn_on", "input_boolean.turn_off"):
            wert = satz(("an", "on") if s.dienst.endswith("_on") else ("aus", "off"), __name__, sp)
        if s.dienst.startswith("script."):
            return satz(("Nur beobachten – würde {name} ausführen", "Observe only – would run {name}"),
                        __name__, sp).format(name=name)
        text = satz(("Nur beobachten – würde {name} auf „{wert}“ stellen", "Observe only – would set {name} to “{wert}”"),
                    __name__, sp).format(name=name, wert=wert)
        # Übersetzer (Kostal/SMA, Stufe 3): was er an den Wechselrichter schreiben würde – aus der Sicht dieses Treibers
        if (wr := self._wr()) is not None and (u := wr.uebersetzen(s.entity_id, s.daten, self.welt.zustand)):
            text += f" – {u}"
        return text

    def _name(self, entity_id: str) -> str:
        st = self.hass.states.get(entity_id)
        return st.name if st is not None else entity_id

    async def _warte(self, bedingung: Callable[[], bool], timeout: float) -> bool:
        """Wie ``wait_template``: sofort prüfen, dann bei jeder Änderung einer beobachteten Entität, höchstens ``timeout``.
        True = erfüllt (``wait.completed``), False = Zeit abgelaufen.

        Geprüft wird noch im Ereignis selbst, und einmal erfüllt bleibt erfüllt, wie in Home Assistant (Z-237): Bis der Lauf wieder
        drankommt, kann eine andere Funktion schon weitergestellt haben. Die Lade-Bremse wartet zum Beispiel auf dasselbe „auto“ wie
        die Akku-Steuerung; die sah es dann nicht mehr und schrieb es 10 Sekunden später noch einmal, über die Bremse."""
        if bedingung():
            return True
        fertig: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        umgebung = copy_context()  # die Bedingung sieht, was dieser Lauf sieht (halten._START), auch wenn das Ereignis sie prüft

        @callback
        def pruefen() -> None:
            if fertig.done():
                return
            try:
                if umgebung.run(bedingung):
                    fertig.set_result(None)
            except Exception as err:  # noqa: BLE001 – gehört in den Lauf, nicht in das Ereignis
                fertig.set_exception(err)

        self._wach.add(pruefen)
        try:
            async with asyncio.timeout(timeout):
                await fertig
            return True
        except TimeoutError:
            return False
        finally:
            self._wach.discard(pruefen)

    def meldeziel(self) -> str:
        """Wohin diese Funktion meldet: das eigene Ziel aus dem Menü „Meldungen“ (Z-114), sonst das der Akku-Steuerung."""
        o = self.entry.options
        eigen = str(o.get(MELDEZIELE.get(self.MELDEZIEL, "")) or MELDEZIEL_GLEICH)
        return str(o.get(CONF_STEUER_ZIEL) or WARN_SEITENLEISTE) if eigen == MELDEZIEL_GLEICH else eigen

    async def _melde(self, m: Meldung) -> None:
        m = replace(m, titel=self._eigener_name(m.titel), text=self._eigener_name(m.text),
                    log=tuple(self._eigener_name(x) for x in m.log) if m.log else m.log)
        if self.wirksam() != STUFE_AKTIV:
            name, ent = self._log_ziel()
            titel, text = m.log or (m.titel, m.text)  # die Meldung in der Sprache des Logbuchs
            zeile = satz(("Nur beobachten – würde melden: {titel}: {text}", "Observe only – would notify: {titel}: {text}"),
                         __name__, logsprache(self.hass.config.language))
            self._log(name, zeile.format(titel=titel, text=text), ent, anlass=m.anlass)
            return
        ziel = self.meldeziel()
        if ziel != WARN_SEITENLEISTE and self.hass.services.has_service("notify", ziel):
            daten: dict[str, Any] = {"title": m.titel, "message": m.text}
            m = self._ohne_tote_knoepfe(m)
            if ziel.startswith("mobile_app_") and (m.knoepfe or m.link):
                # Knöpfe und Link nur an die Companion-App (andere Dienste kennen „data.actions“ nicht); „url“ öffnet die
                # Seite unter iOS beim Tippen, „clickAction“ unter Android (Baustein 5)
                extra: dict[str, Any] = {}
                if m.knoepfe:
                    extra["actions"] = [dict(k) for k in m.knoepfe]
                if m.link:
                    extra["url"] = extra["clickAction"] = m.link
                daten["data"] = extra
            if await async_push(self.hass, ziel, daten, FRIST_LAUF_S):  # hinge der Dienst, stünden sonst alle weiteren Läufe
                return
        elif ziel != WARN_SEITENLEISTE:
            _LOGGER.warning("Dienst notify.%s fehlt – Meldung kommt in Home Assistant", ziel)
        try:
            await self.hass.services.async_call("persistent_notification", "create", {
                "title": m.titel, "message": m.text,
                "notification_id": self.MELDUNG + ("_fehler" if m.anlass == "fehler" else "")}, blocking=True)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("%s: Meldung ging nicht", self.NAME)

    def _ohne_tote_knoepfe(self, m: Meldung) -> Meldung:
        """„Heute nicht“ und „Jetzt beenden“ nur, wenn jemand sie annimmt: „Knöpfe in Meldungen“ von 2.0 nicht auf „Aus“
        oder eine alte Automation dafür an (1.x schickte sie immer). Der Knopf zur Seite bleibt (Baustein 5)."""
        if not any(k.get("action") != "URI" for k in m.knoepfe):
            return m
        if self.entry.options.get(CONF_KNOEPFE_STUFE, STUFE_AUS) != STUFE_AUS:
            return m
        from . import altbestand  # noqa: PLC0415 – erst hier gebraucht
        if altbestand.alte_knoepfe(self.hass):
            return m
        return replace(m, knoepfe=tuple(k for k in m.knoepfe if k.get("action") == "URI"))

    @callback
    def _log(self, name: str, text: str, entity_id: str | None, zeile: str | None = None, anlass: str | None = None) -> None:
        """Ins Logbuch, mit Kennung für die Karte (logbuch_kern.py). ``zeile``: Text des Ablaufs, ohne ihn ist es eine eigene
        Zeile des Treibers, mit ``anlass`` statt einer Meldung."""
        felder = LK.kennung(self.kern, entity_id, zeile, self.wirksam() == STUFE_AKTIV, anlass)
        text = self._eigener_name(text)
        if not felder:
            async_log_entry(self.hass, name, text, DOMAIN, entity_id)
            return
        # dasselbe Ereignis wie von async_log_entry, das keine weiteren Felder annimmt
        self.hass.bus.async_fire(EVENT_LOGBOOK_ENTRY, {"name": name, "message": text, "domain": DOMAIN,
                                                       "entity_id": entity_id, **felder})

    def diagnose(self) -> dict[str, Any]:
        return {"stufe": self.stufe, "wirksam": self.wirksam() if self.kern else STUFE_AUS, "laeuft": self.kern is not None,
                "alte_an": (lambda a: -1 if a is None else len(a))(self.alte()), "schlange": len(self._schlange),
                "verworfen": self.verworfen, "letzte": dict(self.letzte)}
