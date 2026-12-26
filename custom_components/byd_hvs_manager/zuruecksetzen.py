"""„Alles zurücksetzen“ in der Integration (Z-046; Vorbild der Knopf der Akku-Steuerungs-Karte von 1.x, B-084).

Der Knopf der Karte lief im Browser und nur, solange die Seite offen war. Hier läuft derselbe Ablauf in Home Assistant:

1. Logbuch „Zurücksetzen gestartet · lief: … · Stufen vorher: …“
2. „Handbetrieb bis“ auf jetzt (sonst stellt die Akku-Steuerung nicht zurück)
3. Stufen-Helfer „Aktiv“ → „Aus“ (``zuruecksetzen_kern.STUFEN``). Nie die Optionen: ein Options-Wechsel hängt den Treiber
   neu ein und bricht dessen Lauf ab – dann räumt niemand auf.
4. Laden & Halten aus – als Person (Context mit Benutzer, ohne parent_id): Das zählt immer, auch wenn gerade ein Ende läuft
5. Akku-Modus „Automatik“
6. Eigenverbrauch zurück auf „auto“ (vorher 20 W), wenn er ohne Grund auf „manual“ steht; eine übrig gebliebene Freigabe
   „Entladesperre nur für den nächsten Start“ (Schlüssel „e“ in den Feineinstellungen von Laden & Halten) kommt heraus
7. Endkontrolle alle 3 s bis 5 min, 60 s Karenz, einmal nachhelfen, 60 s danach „nicht alles“

In den Wechselrichter schreibt der Ablauf nur über den Treiber der Funktion (``Treiber.nachhelfen``): Steuermodus und
Skript über die Akku-Steuerung, Eigenverbrauch über „Spitzen kappen und Einspeisen“, und nur, wenn deren „Aktiv“ wirkt.
Sonst bleibt es im Ergebnis „offen“ (keine fremde Automation überschreiben, nichts bei nur lesenden Wechselrichtern).

Netzladen nach Strompreis (nur 2.0) hat keinen Stufen-Helfer: Seine Option „aktiv“ geht erst auf „aus“, wenn sein Merker
nicht mehr „an“ ist (nach dem Ende von Laden & Halten räumt es selbst auf; im selben Fenster startet es nicht neu).

Notstrom sperrt den Start und bricht ab. Ein zweiter Start während des Ablaufs wird abgelehnt. Nach einem Neustart von
Home Assistant ist ein laufender Ablauf weg (die Funktionen räumen trotzdem selbst auf).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import time
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from . import zuruecksetzen_kern as ZK
from .ablauf import Aufruf, sprache
from .const import (CONF_PREISLADEN_STUFE, CONF_STEUER_SKRIPT, DOMAIN, HALTEN_LISTEN, ROLLEN_TABELLEN, STUFE_AKTIV,
                    STUFE_AUS)
from .halten import _liste
from .sprachen import texte
from .treiber import Treiber

_LOGGER = logging.getLogger(__name__)


def _rolle(o: dict[str, Any], opt: str) -> str | None:
    """Entität einer Rolle: Option, sonst die Vorgabe (Helfer von 1.x) – wie die Treiber."""
    vorgabe = next((tab[opt][1] for tab in ROLLEN_TABELLEN if opt in tab), None)
    return str(o.get(opt) or vorgabe or "").strip() or None


def rollen(hass: HomeAssistant, entry: ConfigEntry) -> ZK.Rollen:
    o = entry.options
    from .preisladen import merker_id  # noqa: PLC0415 – vermeidet einen Kreis beim Laden

    # Eine trockene Auswahl (Kostal/SMA, Teststufe 3) schreibt nie: Steht sie von Hand nicht auf „auto“, weicht am
    # Wechselrichter nichts ab. Mitgezählt, endete der Ablauf immer mit „nicht alles zurückgesetzt: Wechselrichter“.
    steuermodus = _rolle(o, "st_steuermodus")
    wr = getattr(getattr(entry, "runtime_data", None), "wr", None)
    if wr is not None and wr.trocken(steuermodus):
        steuermodus = None
    return ZK.Rollen(
        modus=_rolle(o, "st_modus"), halten=_rolle(o, "st_halten"), handbetrieb=_rolle(o, "st_handbetrieb"),
        vorher=_rolle(o, "lh_vorher"), lh_werte=_rolle(o, "lh_werte"), st_merker=_rolle(o, "st_merker"), ls_merker=_rolle(o, "ls_merker"),
        steuermodus=steuermodus, bremse=_rolle(o, "st_bremse"), eb_eingriff=_rolle(o, "eb_eingriff"),
        vl_eingriff=_rolle(o, "vl_eingriff"), vl_merker=_rolle(o, "vl_merker"), kalib=_rolle(o, "eb_kalib"), zp_merker=_rolle(o, "zp_merker"),
        ws_merker=_rolle(o, "ws_merker"), ag_merker=_rolle(o, "ag_merker"), nz_merker=_rolle(o, "nz_merker"),
        lg_stufe=_rolle(o, "lg_stufe"), lg_merker=_rolle(o, "lg_merker"), optimierung=_rolle(o, "nz_optimierung"),
        preis_merker=merker_id(hass, entry.entry_id),
        stufen={k: _rolle(o, opt) for k, opt in ZK.STUFEN.items()},
        bleiben={k: _rolle(o, opt) for k, opt in ZK.BLEIBEN.items()},
        backup=list(_liste(o.get(next(k for k, v in HALTEN_LISTEN.items() if v == "backup")))),
        netzstatus=list(_liste(o.get(next(k for k, v in HALTEN_LISTEN.items() if v == "netzstatus")))),
    )


class Zuruecksetzen:
    """Ein Ablauf „Alles zurücksetzen“ je Eintrag. ``stand`` zeigt den letzten bzw. laufenden."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.stand = ZK.Stand()
        self._task: asyncio.Task | None = None
        self._zuhoerer: list[Callable[[], None]] = []
        self._log_eid: str | None = None  # Logbuch-Zeilen hängen am Knopf

    # ---- von außen ------------------------------------------------------------------------------------------------

    @property
    def laeuft(self) -> bool:
        return self._task is not None and not self._task.done()

    @callback
    def add_listener(self, fn: Callable[[], None]) -> Callable[[], None]:
        self._zuhoerer.append(fn)
        return lambda: self._zuhoerer.remove(fn) if fn in self._zuhoerer else None

    def knopf(self, entity_id: str | None) -> None:
        self._log_eid = entity_id

    @callback
    def starten(self, user_id: str | None) -> dict[str, Any]:
        """Prüft und startet; Fehler als ServiceValidationError (übersetzt). Antwort: der Stand."""
        if self.laeuft:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zuruecksetzen_laeuft")
        gt = getattr(getattr(self.entry.runtime_data, "wr", None), "geraetetest", None)
        if gt is not None and gt.laeuft:  # Gerätetest Kostal/SMA (Z-079): immer zuerst aufhören zu schreiben, auch bei Notstrom
            self.hass.async_create_task(gt.async_abbrechen("zuruecksetzen"))
        st = getattr(getattr(self.entry.runtime_data, "wr", None), "steuern", None)
        if getattr(st, "laeuft", False) is True:  # Kostal/SMA steuern (Stufe 5): ebenso
            self.hass.async_create_task(st.async_beenden("zuruecksetzen"))
        r = rollen(self.hass, self.entry)
        an, quelle = ZK.notstrom(self._z, r, self.hass.states.async_entity_ids("binary_sensor"))
        if an:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="zuruecksetzen_notstrom")
        self.stand = ZK.Stand(phase="laeuft", start=dt_util.now().isoformat(timespec="seconds"), notstrom_quelle=quelle)
        self._melden()
        self._task = self.entry.async_create_background_task(self.hass, self._ablauf(r, user_id),
                                                             f"{DOMAIN}_zuruecksetzen")
        return self.stand.als_dict()

    @callback
    def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None

    # ---- Hilfen ---------------------------------------------------------------------------------------------------

    def _z(self, eid: str) -> str | None:
        s = self.hass.states.get(eid)
        return s.state if s is not None else None

    def _a(self, eid: str, key: str) -> Any:
        s = self.hass.states.get(eid)
        return s.attributes.get(key) if s is not None else None

    def _sprache(self) -> str:
        return sprache(self.hass.config.language)

    def _t(self, key: str, **kw: Any) -> str:
        return texte(ZK.TEXTE, ZK.__name__, self._sprache())[key].format(**kw)

    def _log(self, text: str) -> None:
        async_log_entry(self.hass, self._t("titel"), text, DOMAIN, self._log_eid)

    @callback
    def _melden(self) -> None:
        for fn in list(self._zuhoerer):
            fn()

    async def _rufen(self, dienst: str, daten: dict[str, Any], ctx: Context) -> bool:
        domain, _, name = dienst.partition(".")
        try:
            await self.hass.services.async_call(domain, name, daten, blocking=True, context=ctx)
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.info("Alles zurücksetzen: %s ging nicht (%s)", dienst, err)
            return False
        return True

    def _treiber_von(self, name: str) -> Any:
        return getattr(self.entry.runtime_data, name, None)

    def _beschaeftigt(self, r: ZK.Rollen) -> bool:
        """Ein Treiber von 2.0 mitten im Lauf oder eine alte Automation, die gerade läuft (``current``)."""
        ohne = self._treiber_von("vollladen") if ZK.nur_meldung(self._z, r) else None
        for t in [v for v in vars(self.entry.runtime_data).values() if isinstance(v, Treiber) and v is not ohne]:
            if getattr(t, "beschaeftigt", False):
                return True
            try:
                alte = t.alte() or []
            except Exception:  # noqa: BLE001 – nur eine Auskunft
                alte = []
            if any(ZK._zahl(self._a(eid, "current")) > 0 for eid in alte):
                return True
        return False

    async def _eig_auto(self, r: ZK.Rollen) -> bool | None:
        """Eigenverbrauch zurück auf „auto“ über den Treiber „Spitzen kappen und Einspeisen“ (vorher 20 W)."""
        t = self._treiber_von("netzziel")
        if t is None or not r.optimierung:
            return None
        einsp = _rolle(self.entry.options, "nz_einspeisung")
        if einsp and self._z(einsp) not in (None, "unavailable"):
            if await t.nachhelfen(Aufruf("number.set_value", einsp, {"value": 20}, weiter=True)) is None:
                return None
        return await t.nachhelfen(Aufruf("select.select_option", r.optimierung, {"option": "auto"}, weiter=True))

    # ---- der Ablauf -----------------------------------------------------------------------------------------------

    async def _ablauf(self, r: ZK.Rollen, user_id: str | None) -> None:
        try:
            await self._ablauf_innen(r, user_id)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 – der Stand soll nicht auf „läuft“ hängen bleiben
            _LOGGER.exception("Alles zurücksetzen abgebrochen")
            self._ende("fehlgeschlagen", ["fehler"])

    async def _ablauf_innen(self, r: ZK.Rollen, user_id: str | None) -> None:  # noqa: C901 – folgt der Karte
        sp = self._sprache()
        ctx = Context(user_id=user_id)  # wie eine Person in der Karte: ohne parent_id
        modus = self._z(r.modus) if r.modus else None
        lief = ZK.laeuft(self._z, r)
        stufen = ZK.zu_stellen(self._z, self._a, r)
        preis_aktiv = self.entry.options.get(CONF_PREISLADEN_STUFE) == STUFE_AKTIV
        vorher = [self._t("stufe", name=ZK.name(k, sp), stufe=ZK.wert(self._z(eid), sp))
                  for k, eid in {**r.stufen, **r.bleiben}.items() if eid and self._z(eid) not in (None, "unavailable")]
        if preis_aktiv:
            vorher.append(self._t("stufe", name=ZK.name("preis", sp), stufe=ZK.wert(ZK.AKTIV, sp)))
        sperre = ZK.sperre(self._z, r)
        was = [ZK.name(k, sp, modus) for k in lief] + ([ZK.name("lock", sp)] if sperre and "hold" not in lief else [])
        if ZK.wr_weicht_ab(self._z, r):
            was.append(ZK.name("inv", sp))
        self.stand.lief = lief
        self._log(self._t("start", lief=", ".join(was) or self._t("nichts"), stufen=", ".join(vorher) or self._t("nichts")))

        geschrieben = False
        # Handbetrieb zuerst (B-118), sonst stellt die Akku-Steuerung nicht zurück
        if r.handbetrieb and ZK._zahl(self._a(r.handbetrieb, "timestamp")) > time.time():
            geschrieben = await self._rufen("input_datetime.set_datetime",
                                            {"entity_id": r.handbetrieb, "timestamp": int(time.time())}, ctx) or geschrieben
        # Stufen, dann Laden & Halten, dann der Modus: so sperrt die Akku-Steuerung beim Wechsel auf „Automatik“ nicht neu
        for k, eid in stufen:
            if await self._rufen("input_select.select_option", {"entity_id": eid, "option": ZK.AUS}, ctx):
                geschrieben = True
                self.stand.gestellt.append(k)
        if r.halten and self._z(r.halten) == "on":
            geschrieben = await self._rufen("input_boolean.turn_off", {"entity_id": r.halten}, ctx) or geschrieben
        if modus and modus != ZK.AUTOMATIK:
            geschrieben = await self._rufen("input_select.select_option",
                                            {"entity_id": r.modus, "option": ZK.AUTOMATIK}, ctx) or geschrieben
        if "eig" in lief and await self._eig_auto(r):
            geschrieben = True
        # Übrig, wenn die Karte beim Start abbrach (1.x B-206). Zählt nicht als umgestellt; sonst nimmt es der nächste Start heraus
        if r.lh_werte and (werte := ZK.ohne_e(self._z, r)) is not None:
            await self._rufen("input_text.set_value", {"entity_id": r.lh_werte, "value": werte}, ctx)
        self._melden()

        # Endkontrolle
        t0 = time.monotonic()
        karenz = ZK.KARENZ_S if geschrieben else 0
        ruhe_seit: float | None = None
        hilfe_t: float | None = None
        while True:
            jetzt = time.monotonic()
            if ZK.notstrom(self._z, r, self.hass.states.async_entity_ids("binary_sensor"))[0]:
                self._ende("notstrom", [])
                return
            # erst wenn es nicht mehr lädt und sein Treiber nicht mehr aufräumt: Die Option neu startet nur diesen Treiber
            if preis_aktiv and ZK.merker(self._z, r.preis_merker).get("s") != "an" \
                    and not getattr(self._treiber_von("preisladen"), "beschaeftigt", False):
                self.hass.config_entries.async_update_entry(
                    self.entry, options={**self.entry.options, CONF_PREISLADEN_STUFE: STUFE_AUS})
                self.stand.gestellt.append("preis")
                preis_aktiv = False
            f, i = ZK.offen(self._z, r)  # solange Netzladen nach Strompreis noch lädt, steht es als „preis“ darin
            besch = jetzt - t0 < ZK.MAX_S and self._beschaeftigt(r)
            ruhe_seit = None if (f or besch) else (ruhe_seit or jetzt)
            self.stand.offen = f + i
            schritt = ZK.entscheiden(jetzt, t0, ruhe_seit, karenz, hilfe_t, f, i, besch)
            if schritt == "fertig":
                self._ende("nachgeholfen" if self.stand.nachgeholfen else "fertig", [])
                return
            if schritt == "fehlgeschlagen":
                self._ende("fehlgeschlagen", f + i, self._z(r.modus) if r.modus else None)
                return
            if schritt == "nachhelfen":
                self.stand.nachgeholfen = await self._nachhelfen(r)
                hilfe_t = time.monotonic()
            self._melden()
            await asyncio.sleep(ZK.TAKT_S)

    async def _nachhelfen(self, r: ZK.Rollen) -> list[str]:
        """Einmal je Ablauf (wie _rsHelp): Merker aus; ohne Bremse und ohne begrenzende Lade-Grenze Steuermodus auf
        „auto“ und das Skript; Eigenverbrauch auf „auto“. Wechselrichter nur über die Treiber (Stufe „Aktiv“)."""
        sp, ctx, erledigt = self._sprache(), Context(), []
        if ZK.notstrom(self._z, r, self.hass.states.async_entity_ids("binary_sensor"))[0]:
            return erledigt
        for eid, k in ((r.vl_eingriff, "full"), (r.kalib, "cal"), (r.st_merker, "hold"), (r.ls_merker, "hold")):
            if eid and self._z(eid) == "on" and await self._rufen("input_boolean.turn_off", {"entity_id": eid}, ctx):
                erledigt.append(self._t("h_merker", name=ZK.name(k, sp)))
        steuerung = self._treiber_von("steuerung")
        if (r.steuermodus and not ZK.bremse_greift(self._z, r) and not ZK.lade_grenze_begrenzt(self._z, r)
                and self._z(r.steuermodus) not in (None, "auto", "unavailable", "unknown")):
            auto = str(self.entry.options.get("st_opt_auto") or "auto")
            ok = None if steuerung is None else await steuerung.nachhelfen(
                Aufruf("select.select_option", r.steuermodus, {"option": auto}, weiter=True))
            if ok:  # None: Akku-Steuerung nicht „Aktiv“ – nichts geschrieben, bleibt „offen“
                erledigt.append(self._t("h_modus"))
                skript = str(self.entry.options.get(CONF_STEUER_SKRIPT) or "").strip()
                if skript and self.hass.states.get(skript) is not None:
                    await asyncio.sleep(3)
                    if await steuerung.nachhelfen(Aufruf("script.turn_on", skript, weiter=True)):
                        erledigt.append(self._t("h_skript", name=skript))
        if r.optimierung and self._z(r.optimierung) == "manual":
            if await self._eig_auto(r):  # None: Netzziel nicht „Aktiv“ – bleibt „offen“
                erledigt.append(self._t("h_eig"))
        return erledigt

    @callback
    def _ende(self, phase: str, offen: list[str], modus: str | None = None) -> None:
        sp = self._sprache()
        self.stand.phase, self.stand.ende = phase, dt_util.now().isoformat(timespec="seconds")
        self.stand.offen = list(offen)
        if phase == "fertig":
            self._log(self._t("fertig"))
        elif phase == "nachgeholfen":
            self._log(self._t("nachgeholfen", liste=", ".join(self.stand.nachgeholfen)))
        elif phase == "notstrom":
            self._log(self._t("notstrom"))
        else:
            self._log(self._t("fehlgeschlagen", liste=ZK.liste(offen, sp, modus)))
        self._melden()
