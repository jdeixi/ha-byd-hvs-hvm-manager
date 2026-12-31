"""Zellwarnung und Frühwarnung in der Integration (2.0, Baustein 0, Z-020 im Backlog 2.0; D2, B-067).

Ersetzt die Blueprints „BYD-Akku – Zellwarnung“ und „– Frühwarnung“ aus 1.x. Die Regeln stehen in warnungen_kern.py
(ohne Home Assistant, mit Tests); hier wird nur verbunden:

- **Werte:** tiefste Zelle und Spreizung direkt aus den Kennzahlen (kennzahlen.py), nicht aus Entitäten. Fehlernummer,
  Fehlertext und Ladestand aus den Sensoren von byd_hvs, gefunden über ``unique_id`` (…_error_number, …_error_string,
  …_soc), sonst ``sensor.byd_…``. Die Frühwarnung nimmt die Werte und Attribute der drei eigenen Sensoren über dieselben
  Funktionen wie die Sensoren (sensor.py), liest also nie ihre eigenen Zustände.
- **Stufen** je Warnung: „aus“, „beobachten“ (rechnet mit, merkt sich, was es gemeldet hätte, schickt nichts) und
  „aktiv“. Vorgabe „beobachten“, damit neben laufenden Blueprints nichts doppelt kommt.
- **Wohin:** an den gewählten Dienst ``notify.<…>`` (meist das Handy), sonst als Meldung in HA (wie die Vorgabe der
  Blueprints). Fehlt der Dienst oder schlägt er fehl, kommt die Meldung in HA, dazu ein Hinweis unter „Reparaturen“ –
  eine Warnung geht nie verloren. In Home Assistant steht sie ab 2.0.0b18 immer, denn die Companion-App meldet einen
  Fehlschlag nicht zurück. Der Knopf „Test-Push“ nimmt denselben Weg, nur ohne diese zweite Meldung.
- **Akku nicht erreichbar** (Z-181): Liefert byd_hvs 30 Minuten lang keinen einzigen Wert, steht es unter „Reparaturen“
  (pruefung.py). Steht die Zellwarnung auf „Aktiv“, kommt dazu einmal je Ausfall eine Meldung an dasselbe Ziel: So lange
  kann es keine Zellwarnung geben. Sind die Werte wieder da, verschwinden Hinweis und Meldung in Home Assistant von selbst.
- **Sperrzeit und Wiederholzeit** liegen im Speicher (``.storage/byd_hvs_manager.warnungen``) und überstehen
  einen Neustart, wie ``last_triggered`` einer Automation. Was nur beobachtet wurde, sperrt auf „aktiv“ nichts (Z-236).
"""

from __future__ import annotations

from dataclasses import fields
from datetime import datetime, timedelta
from functools import partial
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import (async_track_point_in_time, async_track_state_change_event, async_track_time_change,
                                         async_track_time_interval)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import pruefung, warnungen_kern as K
from .const import (BYD_DOMAIN, CONF_FRUEH_STUFE, CONF_WARN_LINK, CONF_WARN_ZIEL, CONF_ZELL_STUFE, DOMAIN, FRUEH_OPTIONEN,
                    STUFE_AKTIV, STUFE_AUS, STUFE_DEFAULT, STUFEN, WARN_SEITENLEISTE, ZELL_OPTIONEN)
from .push import FRIST_WARNUNG_S, async_push
from .sensor import kapazitaet_attribute, kapazitaet_wert, modul_attribute, modul_wert, sprung_attribute
from .sprachen import sprache, texte

_LOGGER = logging.getLogger(__name__)

ZELL, FRUEH = "zellwarnung", "fruehwarnung"
STUFE_OPTION = {ZELL: CONF_ZELL_STUFE, FRUEH: CONF_FRUEH_STUFE}
MELDUNG_ID = {ZELL: f"{DOMAIN}_zellwarnung", FRUEH: f"{DOMAIN}_fruehwarnung", "test": f"{DOMAIN}_test",
              "ausfall": f"{DOMAIN}_ausfall"}
AUSFALL_TAKT = timedelta(minutes=1)
ISSUE_PUSH = "push_fehlt"
# Sensoren von byd_hvs: unique_id byd_<Seriennummer>_<Name>
_BYD_UID = {"fehler": "error_number", "fehler_text": "error_string", "soc": "soc"}
_BYD_ERSATZ = {"fehler": "sensor.byd_error_number", "fehler_text": "sensor.byd_error_string", "soc": "sensor.byd_state_of_charge"}
TEST_TEXT = {"de": ("BYD HVS/HVM Manager: Test", "Test-Push – so kommen Zellwarnung und Frühwarnung an."),
             "en": ("BYD HVS/HVM Manager: test", "Test push – this is how cell warning and early warning arrive.")}


def _zeit(wert: Any) -> datetime | None:
    return dt_util.parse_datetime(wert) if isinstance(wert, str) else None


def einstellungen(options: dict[str, Any]) -> tuple[K.ZellEinstellungen, K.FruehEinstellungen]:
    """Schwellen aus den Optionen; was fehlt, bleibt auf der Vorgabe des Blueprints."""
    z = {feld: options[opt] for opt, feld in ZELL_OPTIONEN.items() if options.get(opt) is not None}
    f = {feld: options[opt] for opt, feld in FRUEH_OPTIONEN.items() if options.get(opt) is not None}
    return K.ZellEinstellungen(**z), K.FruehEinstellungen(**f)


class Warnungen:
    """Beide Warnungen eines Eintrags."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, kennzahlen, health, bms) -> None:
        self.hass, self.entry = hass, entry
        self.kennzahlen, self.health, self.bms = kennzahlen, health, bms
        self._store: Store = Store(hass, 1, f"{DOMAIN}.warnungen")
        self.zell: K.Zellwarnung | None = None
        self.frueh_zuletzt: datetime | None = None
        # was zuletzt gemeldet wurde (bzw. bei „beobachten“ gemeldet worden wäre) – für die Sensoren
        self.letzte: dict[str, dict[str, Any] | None] = {ZELL: None, FRUEH: None}
        self.frueh_pruefung: dict[str, Any] | None = None
        self.ausfall = K.Ausfall()
        self._ausfall_gemeldet = False  # gespeichert: Nach einem Neustart mitten im Ausfall kommt die Meldung nicht noch einmal
        self._zell_zuletzt: datetime | None = None
        self._ids: dict[str, str] = {}
        self._listeners: list = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._unsub_fehler: CALLBACK_TYPE | None = None
        self._unsub_frist: CALLBACK_TYPE | None = None
        self._unsub_pruefzeit: CALLBACK_TYPE | None = None
        self._gestartet = False
        self._ze, self._fe = einstellungen(entry.options)
        self._zell_aktiv = self.stufe(ZELL) == STUFE_AKTIV

    # --- Anmelden der Entitäten ---

    @callback
    def add_listener(self, cb):
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def _melden(self) -> None:
        for cb in list(self._listeners):
            cb()

    # --- Speicher ---

    async def async_load(self) -> None:
        d = await self._store.async_load() or {}
        self._zell_zuletzt = _zeit(d.get("zell_zuletzt"))
        self.frueh_zuletzt = _zeit(d.get("frueh_zuletzt"))
        self.letzte = {ZELL: d.get("zell_letzte"), FRUEH: d.get("frueh_letzte")}
        self.frueh_pruefung = d.get("frueh_pruefung")
        self._ausfall_gemeldet = d.get("ausfall_gemeldet") is True

    @callback
    def _speichern(self) -> None:
        z = self.zell.zuletzt if self.zell else self._zell_zuletzt
        self._store.async_delay_save(lambda: {
            "zell_zuletzt": z.isoformat() if z else None, "frueh_zuletzt": self.frueh_zuletzt.isoformat() if self.frueh_zuletzt else None,
            "zell_letzte": self.letzte[ZELL], "frueh_letzte": self.letzte[FRUEH], "frueh_pruefung": self.frueh_pruefung,
            "ausfall_gemeldet": self._ausfall_gemeldet}, 1)

    # --- Einstellungen ---

    def stufe(self, art: str) -> str:
        s = self.entry.options.get(STUFE_OPTION[art])
        return s if s in STUFEN else STUFE_DEFAULT

    @property
    def lang(self) -> str:
        return sprache(self.hass.config.language)

    @callback
    def apply(self) -> None:
        """Optionen geändert: Schwellen neu (die Auslöser beginnen von vorn, wie beim Neuladen einer Automation). Ebenso, wenn die
        Zellwarnung auf „aktiv“ geht: Ist da schon eine Zelle zu tief, soll die Meldung noch kommen (Z-236)."""
        ze, fe = einstellungen(self.entry.options)
        aktiv = self.stufe(ZELL) == STUFE_AKTIV
        neu_zell, neu_zeit = ze != self._ze or (aktiv and not self._zell_aktiv), fe.check_time != self._fe.check_time
        self._ze, self._fe, self._zell_aktiv = ze, fe, aktiv
        if self._gestartet and neu_zell:
            self._zell_neu()
        if self._gestartet and neu_zeit:
            self._pruefzeit_planen()
        self._melden()

    # --- Start und Ende ---

    @callback
    def async_start(self) -> None:
        self._unsubs.append(async_at_started(self.hass, self._beim_start))

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        self._gestartet = True
        self._ids = self._byd_ids()
        self._zell_neu()
        self._unsubs.append(self.kennzahlen.add_listener(self._kennzahlen_neu))
        self._unsubs.append(self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._register_geaendert))
        self._pruefzeit_planen()
        self._unsubs.append(async_track_time_interval(self.hass, self._ausfall_pruefen, AUSFALL_TAKT))

    @callback
    def async_stop(self) -> None:
        for u in (*self._unsubs, self._unsub_fehler, self._unsub_frist, self._unsub_pruefzeit):
            if u:
                u()
        self._unsubs.clear()
        self._unsub_fehler = self._unsub_frist = self._unsub_pruefzeit = None
        self._gestartet = False

    # --- Zellwarnung ---

    def _byd_ids(self) -> dict[str, str]:
        """Sensoren von byd_hvs über die unique_id (byd_<Seriennummer>_<Name>), sonst die üblichen IDs."""
        ids = dict(_BYD_ERSATZ)
        muster = {k: re.compile(r"[^_]+_[^_]+_" + re.escape(name)) for k, name in _BYD_UID.items()}
        for e in er.async_get(self.hass).entities.values():
            if e.platform != BYD_DOMAIN or e.domain != "sensor" or e.disabled_by:
                continue
            for k, m in muster.items():
                if m.fullmatch(str(e.unique_id or "")):
                    ids[k] = e.entity_id
        return ids

    def _zustand(self, key: str) -> str:
        """Wie ``states('sensor.…')`` in der Vorlage: Text, „unknown“, wenn es die Entität nicht gibt."""
        st = self.hass.states.get(self._ids.get(key, _BYD_ERSATZ[key]))
        return st.state if st is not None else "unknown"

    def _kennzahl(self, key: str) -> Any:
        w = self.kennzahlen.werte
        return w.get(key) if w else None

    @callback
    def _zell_neu(self) -> None:
        zuletzt = self.zell.zuletzt if self.zell else self._zell_zuletzt
        self.zell = K.Zellwarnung(self._ze, zuletzt)
        jetzt = dt_util.now()
        gruende = self.zell.start(jetzt, self._kennzahl("tiefste_zellspannung"), self._kennzahl("zellen_spreizung"),
                                  self._zustand("fehler"))
        self._fehler_verfolgen()
        self._spaeter(gruende, jetzt)

    @callback
    def _fehler_verfolgen(self) -> None:
        if self._unsub_fehler:
            self._unsub_fehler()
        self._unsub_fehler = async_track_state_change_event(self.hass, [self._ids["fehler"]], self._fehler_neu)

    @callback
    def _register_geaendert(self, event: Event) -> None:
        e = er.async_get(self.hass).async_get(event.data.get("entity_id") or "")
        if e is None or e.platform != BYD_DOMAIN:
            return
        ids = self._byd_ids()
        if ids != self._ids:
            alt = self._ids.get("fehler")
            self._ids = ids
            if ids["fehler"] != alt:
                self._fehler_verfolgen()

    @callback
    def _kennzahlen_neu(self) -> None:
        if self.zell is None:
            return
        jetzt = dt_util.now()
        self._spaeter(self.zell.werte(jetzt, self._kennzahl("tiefste_zellspannung"), self._kennzahl("zellen_spreizung")), jetzt)

    @callback
    def _fehler_neu(self, event: Event) -> None:
        neu = event.data.get("new_state")
        if self.zell is None or neu is None:  # Entität entfernt: nichts (wie ein Zustand ohne Wechsel)
            return
        jetzt = dt_util.now()
        self._spaeter(self.zell.bms(jetzt, neu.state), jetzt)

    @callback
    def _frist(self, _now: datetime) -> None:
        self._unsub_frist = None
        if self.zell is None:
            return
        jetzt = dt_util.now()
        self._spaeter(self.zell.faellig(jetzt), jetzt)

    @callback
    def _spaeter(self, gruende: list[str], jetzt: datetime) -> None:
        """Auslöser sofort weiterschalten, Bedingung und Meldung erst im nächsten Durchgang der Schleife – wie eine
        Automation, deren Aktion als eigene Aufgabe läuft. Sonst stünde z. B. der Fehlertext noch auf dem alten Wert,
        weil byd_hvs alle Sensoren einer Abfrage nacheinander schreibt (im Wegwerf-HA gesehen: „Fehler 5: No error“)."""
        if gruende:
            self.hass.loop.call_soon(self._verarbeiten, gruende, jetzt)
        else:
            self._frist_planen()

    @callback
    def _verarbeiten(self, gruende: list[str], jetzt: datetime) -> None:
        stufe = self.stufe(ZELL)
        for grund in gruende:
            if stufe == STUFE_AUS:
                continue
            if K.nur_beobachtet(self.letzte[ZELL], stufe == STUFE_AKTIV):
                self.zell.zuletzt = None
            if not self.zell.ausloesen(grund, jetzt):
                _LOGGER.debug("Zellwarnung %s: in der Sperrzeit (zuletzt %s)", grund, self.zell.zuletzt)
                continue
            tief = self._kennzahl("tiefste_zellspannung")
            titel, text = K.zell_meldung(
                grund, self.lang, zelle=K.schwaechste_zelle(self.kennzahlen.zellen, self.kennzahlen.tuerme, self.kennzahlen.je_turm),
                tief=K.zustand(tief) if self.kennzahlen.werte else "unavailable",
                spreizung=K.zustand(self._kennzahl("zellen_spreizung")) if self.kennzahlen.werte else "unavailable",
                abweichung=K.zustand(self._kennzahl("schwaechste_zelle_abweichung")) if self.kennzahlen.werte else "unavailable",
                soc=self._zustand("soc"), fehler=self._zustand("fehler"), fehler_text=self._zustand("fehler_text"))
            self.letzte[ZELL] = {"zeit": jetzt.isoformat(), "grund": grund, "titel": titel, "text": text, "stufe": stufe,
                                 "gesendet_an": None}
            if stufe == STUFE_AKTIV:
                self.entry.async_create_background_task(self.hass, self._senden_und_merken(ZELL, titel, text), f"{DOMAIN} Zellwarnung")
        self._frist_planen()
        if gruende:  # sonst bei jeder Abfrage von byd_hvs gespeichert
            self._speichern()
            self._melden()

    @callback
    def _frist_planen(self) -> None:
        if self._unsub_frist:
            self._unsub_frist()
            self._unsub_frist = None
        n = self.zell.naechste() if self.zell else None
        if n is not None:
            self._unsub_frist = async_track_point_in_time(self.hass, self._frist, n)

    # --- Akku nicht erreichbar (Z-181) ---

    @callback
    def _ausfall_pruefen(self, _now: datetime) -> None:
        da = pruefung.akku_da(self.hass)
        war_lange = self.ausfall.lange
        if self.ausfall.werte(dt_util.utcnow(), da):
            _LOGGER.warning("Akku nicht erreichbar: seit %d Minuten keine Werte von byd_hvs", K.AUSFALL_MIN)
        if self.ausfall.lange and not self._ausfall_gemeldet and self.stufe(ZELL) == STUFE_AKTIV:
            # nicht nur in dem Moment, in dem die Zeit um ist: Die Stufe kann mitten im Ausfall auf „aktiv“ gehen (Z-236)
            self._ausfall_gemeldet = True
            self._speichern()
            self.entry.async_create_background_task(
                self.hass, self.async_senden(*K.ausfall_meldung(self.lang), MELDUNG_ID["ausfall"], auch_hier=True), f"{DOMAIN} Ausfall")
        elif da and self._ausfall_gemeldet:  # wieder da: Die Meldung in Home Assistant gilt nicht mehr
            self._ausfall_gemeldet = False
            self._speichern()
            self.entry.async_create_background_task(self.hass, self.hass.services.async_call(
                "persistent_notification", "dismiss", {"notification_id": MELDUNG_ID["ausfall"]}), f"{DOMAIN} Ausfall vorbei")
        if self.ausfall.lange is not war_lange and (h := getattr(self.entry.runtime_data, "hinweise", None)) is not None:
            h.anstossen()

    # --- Frühwarnung ---

    @callback
    def _pruefzeit_planen(self) -> None:
        if self._unsub_pruefzeit:
            self._unsub_pruefzeit()
        h, m, s = (int(x) for x in (str(self._fe.check_time) + ":0:0").split(":")[:3])
        self._unsub_pruefzeit = async_track_time_change(self.hass, self._pruefen, hour=h, minute=m, second=s)

    def frueh_quellen(self) -> K.FruehQuellen:
        return K.FruehQuellen(modul_zustand=K.zustand(modul_wert(self.health)), modul=modul_attribute(self.health),
                              sprung=sprung_attribute(self.bms), kapazitaet_zustand=K.zustand(kapazitaet_wert(self.health)),
                              kapazitaet=kapazitaet_attribute(self.hass, self.health))

    async def _pruefen(self, _now: datetime) -> None:
        stufe = self.stufe(FRUEH)
        if stufe == STUFE_AUS:
            return
        jetzt = dt_util.now()
        befunde = K.frueh_befunde(self.frueh_quellen(), self._fe, jetzt, self.lang)
        self.frueh_pruefung = {"zeit": jetzt.isoformat(), "befunde": befunde}
        zuletzt = None if K.nur_beobachtet(self.letzte[FRUEH], stufe == STUFE_AKTIV) else self.frueh_zuletzt
        if befunde and K.frueh_darf(zuletzt, jetzt, self._fe.repeat_days):
            self.frueh_zuletzt = jetzt
            titel, text = K.frueh_meldung(befunde, str(self.entry.options.get(CONF_WARN_LINK) or ""), self.lang)
            self.letzte[FRUEH] = {"zeit": jetzt.isoformat(), "befunde": befunde, "titel": titel, "text": text, "stufe": stufe,
                                  "gesendet_an": None}
            if stufe == STUFE_AKTIV:
                await self._senden_und_merken(FRUEH, titel, text)
        self._speichern()
        self._melden()

    # --- Senden ---

    async def _senden_und_merken(self, art: str, titel: str, text: str) -> None:
        wohin = await self.async_senden(titel, text, MELDUNG_ID[art], auch_hier=True)
        if self.letzte[art] is not None:
            self.letzte[art]["gesendet_an"] = wohin
        self._speichern()
        self._melden()

    async def async_senden(self, titel: str, text: str, meldung_id: str, auch_hier: bool = False) -> str:
        """An den gewählten Dienst, sonst als Meldung in HA. Gibt zurück, wohin es ging.

        ``auch_hier``: immer auch als Meldung in HA. Die Companion-App meldet einen Fehlschlag nicht zurück (kein Internet, Server
        antwortet nicht) – eine Warnung wäre sonst still verloren (Z-126)."""
        async def hier() -> None:
            await self.hass.services.async_call("persistent_notification", "create",
                                                {"title": titel, "message": text, "notification_id": meldung_id}, blocking=True)

        if auch_hier:
            await hier()
        ziel = str(self.entry.options.get(CONF_WARN_ZIEL) or WARN_SEITENLEISTE)
        if ziel != WARN_SEITENLEISTE:
            if self.hass.services.has_service("notify", ziel):
                daten: dict[str, Any] = {"title": titel, "message": text}
                link = str(self.entry.options.get(CONF_WARN_LINK) or "")
                if link:
                    daten["data"] = {"url": link, "clickAction": link}
                hinweis_weg = partial(ir.async_delete_issue, self.hass, DOMAIN, ISSUE_PUSH)
                if await async_push(self.hass, ziel, daten, FRIST_WARNUNG_S, hinweis_weg):
                    hinweis_weg()
                    return f"notify.{ziel}"
            else:
                _LOGGER.warning("Dienst notify.%s fehlt – Meldung kommt in Home Assistant", ziel)
            ir.async_create_issue(self.hass, DOMAIN, ISSUE_PUSH, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key=ISSUE_PUSH, translation_placeholders={"ziel": f"notify.{ziel}"})
        if not auch_hier:
            await hier()
        return "persistent_notification"

    async def async_test(self) -> str:
        titel, text = texte(TEST_TEXT, __name__, self.lang)
        return await self.async_senden(titel, text, MELDUNG_ID["test"])

    # --- Diagnose ---

    def diagnose(self) -> dict[str, Any]:
        return {"stufen": {a: self.stufe(a) for a in (ZELL, FRUEH)}, "gestartet": self._gestartet,
                "zell_zuletzt": self.zell.zuletzt.isoformat() if self.zell and self.zell.zuletzt else None,
                "frueh_zuletzt": self.frueh_zuletzt.isoformat() if self.frueh_zuletzt else None,
                "ausfall": {"seit": self.ausfall.seit.isoformat() if self.ausfall.seit else None, "lange": self.ausfall.lange,
                            "gemeldet": self._ausfall_gemeldet},
                "naechste_frist": (n.isoformat() if self.zell and (n := self.zell.naechste()) else None),
                "einstellungen": {"zell": {f.name: getattr(self._ze, f.name) for f in fields(self._ze)},
                                  "frueh": {f.name: getattr(self._fe, f.name) for f in fields(self._fe)}},
                "byd_quellen": dict(self._ids)}
