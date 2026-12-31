"""Kostal und SMA steuern (Stufe 5): der Schreib-Takt in Home Assistant.

Was wann zu tun ist, entscheidet ``steuern_kern.Takt`` nach den Regeln des Herstellers. Dieses Modul liest, schreibt,
meldet und merkt sich die Sperre. Außer den Gerätetests schreibt nur dieses Modul an einen Wechselrichter, und nur mit dem
Häkchen im Dialog „Kostal/SMA steuern“, mit bestandener Lese-Probe und mit Belegen aus dem Gerätetest (``Freigabe``).

**Ablauf.** ``async_modus`` und ``async_leistung`` ändern nur den Takt und kehren sofort zurück. Eine Hintergrund-Aufgabe je
Eintrag (``_schleife``) dreht die Runden. Jede Runde (``_runde``) ist eine eigene Aufgabe: Bricht Home Assistant die Schleife
ab, schreibt sie ihren Satz trotzdem zu Ende. Sie hält ``WrLesen._sperre`` und nutzt eine Verbindung: lesen, ``Takt.runde``,
schreiben, zurücklesen. Vor jedem Register eines Befehls prüft sie die Laufnummer, damit nie ein alter Befehl nach „auto“
geschrieben wird. Ein Beenden schreibt sie immer ganz.

**Jede Änderung am Takt läuft über ``_am_takt``.** Danach steht in ``_nachher``, was daraus folgt: Meldung, Logbuch,
Akku-Modus, Sperre speichern, Entitäten neu schreiben, die Schleife wecken.

**Aufhören.** Vor dem Neuladen und in der ersten Stufe des Herunterfahrens beendet ``async_beenden`` den Befehl und wartet
begrenzt darauf; danach nimmt es keinen Befehl mehr an. Home Assistant bricht Hintergrund-Aufgaben ab, **bevor** es
``EVENT_HOMEASSISTANT_STOP`` meldet. Steht dann noch etwas aus, versucht es ``_bei_stop`` einmal ohne die Schleife. Kommt das
Beenden vor dem Neuladen nicht an, bekommt der neu geladene Eintrag den Takt mit und führt es zu Ende.

**Sperren.** „Bis zur Freigabe“ steht in einer eigenen Datei und gilt nach einem Neustart weiter, „bis Automatik“ nur nach
dem Neuladen. Ohne Befehl gibt es keine Runden, darum prüft ein eigener Zeitgeber, ob sich „bis Automatik“ von selbst löst.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
import logging
import math
import os
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Context, HassJob, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import kostal_lesen, kostal_schreiben, kostal_steuern, sma_lesen, sma_schreiben, sma_steuern, steuern_kern as SK
from . import steuerung_kern as AK
from .const import CONF_STEUER_ZIEL, DOMAIN, STEUER_ROLLEN, STUFE_AKTIV, WARN_SEITENLEISTE, WR_TYP_KOSTAL, WR_TYP_SMA
from .push import FRIST_LAUF_S, async_push
from .sprachen import satz
from .vollladen_wr import WrVollladen

_LOGGER = logging.getLogger(__name__)

NEU_LADEN, HERUNTERFAHREN, ZURUECKSETZEN = "neu_laden", "herunterfahren", "zuruecksetzen"
STILL = ("automatik", NEU_LADEN, HERUNTERFAHREN, ZURUECKSETZEN)  # danach keine Meldung, und der Akku-Modus bleibt stehen
FRIST_S = {HERUNTERFAHREN: 15.0}  # so lange wartet ``async_beenden`` höchstens auf das letzte Schreiben, sonst …
FRIST_SONST_S = 20.0
ABBRUCH_S = 3.0  # … davon so viel, um eine Verbindung abzubrechen, die hängt
STOP_FRIST_S = 15.0  # der eine Versuch bei ``EVENT_HOMEASSISTANT_STOP``
AUFTRAG_GILT_S = 30.0  # danach geht der Rest eines Satzes nicht mehr hinaus; die nächste Runde entscheidet neu
PROBE_NEU_S = 300.0  # so oft höchstens noch eine Lese-Probe, wenn die letzte zum Steuern nicht genügt
TEST_WARTEN_S = 1.0  # solange der Gerätetest läuft, schreibt hier niemand
MELDEN_S = 1800.0  # je Grund höchstens eine Meldung in dieser Zeit
SPERRE_PRUEFEN_S = 60.0  # so oft, ob sich „bis Automatik“ löst; das erste Mal nach der Pause
SMA_ABSTAND_S = 1.0  # zwischen zwei Registern
ROLLE_MODUS = {"netz_laden": SK.LADEN, "netz_entladen": SK.ENTLADEN}
HELFER_MODUS = {SK.LADEN: AK.LADEN, SK.ENTLADEN: AK.ENTLADEN}

SPEICHER = f"{DOMAIN}_steuern"  # Datei der Sperren und hass.data: ``_Sperren``
_UEBERGABE = f"{DOMAIN}_steuern_uebergabe"  # hass.data: was ein Eintrag beim Neuladen an sich selbst weitergibt
_GEMELDET = f"{DOMAIN}_steuern_gemeldet"  # hass.data: (Eintrag, Grund) → wann zuletzt gemeldet

_VERBINDUNG = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, sma_lesen.ModbusFehler)


class _Veraltet(OSError):
    """Home Assistant stand mitten im Satz still. Wie eine Verbindung, die weg ist: Was noch gilt, zeigt erst neues Lesen."""


class _Ueberholt(Exception):
    """Es gilt schon ein neuerer Befehl: Von diesem kommt kein weiteres Register."""


# ---- Was je Hersteller anders ist --------------------------------------------------------------------------------------


class _KostalWeg:
    regelwerk: Any = kostal_steuern
    steuerung = "steuerung"  # hört er auf uns? Das kommt immer zuerst und genügt zum Beenden
    messen = ("soc", "min_soc", "akku_w")
    weitere = ("netz_w", "ac_w")  # nur für die Sensoren, einer je Runde
    kennung = ("produkt", "mc", "ioc")  # Modell und Firmware: Für etwas anderes gilt der Gerätetest nicht
    abcd: bool | None = None  # Wortfolge, wie eine Lese-Probe sie zuletzt bestätigt hat; übersteht das Neuladen

    def werte(self, options: dict[str, Any], daten: dict[str, Any]) -> SK.Werte:
        return self.regelwerk.werte(self.regelwerk.wartezeit(options), daten)

    def bereit(self, wr: Any) -> bool:
        """Mit falscher Wortfolge käme eine andere Zahl an: ohne bestätigte wird nichts gelesen und nichts geschrieben."""
        if wr.art.dekoder.geprueft is True:
            self.abcd = bool(wr.art.dekoder.abcd)
            return True
        return False

    def bereit_zum_beenden(self, wr: Any) -> bool:
        """Dafür genügt, was eine frühere Probe bestätigt hat: Besteht die neueste nicht, bliebe der Befehl sonst stehen."""
        return self.bereit(wr) or self.abcd is not None

    def verbindung(self, wr: Any) -> Any:
        _typ, host, port, geraet = wr.ziel
        return kostal_schreiben.Schreiber(host, port, geraet, abstand_s=kostal_lesen.ABSTAND_S)

    async def lesen(self, wr: Any, s: Any, name: str) -> Any:
        return await wr.art.dekoder(s, name, 3)

    def wie_in_der_probe(self, name: str, wert: Any) -> Any:
        """Ein Wert der Kennung in der Form, in der ihn die Lese-Probe aufhebt."""
        return wert

    def ergaenzen(self, wr: Any, gelesen: dict[str, Any]) -> None:
        """Was nicht aus dem Wechselrichter kommt."""

    async def satz(self, wr: Any, s: Any, auftrag: SK.Auftrag, vor_jedem: Callable[[], None]) -> None:
        s.laden_max_w = kostal_schreiben.laden_max_pruefen(auftrag.laden_max_w)
        satz = sorted((auftrag.satz or {}).items())
        for register, wert in satz:  # alles prüfen, bevor etwas gesendet wird
            kostal_schreiben.pruefen(register, wert, s.laden_max_w)
        abgelehnt: sma_lesen.Ausnahme | None = None
        for register, wert in satz:
            vor_jedem()
            try:
                await s.schreiben(register, wert, bool(self.abcd))
            except sma_lesen.Ausnahme as err:
                if auftrag.art != SK.BEENDEN:
                    raise
                abgelehnt = abgelehnt or err  # die übrigen Grenzen trotzdem öffnen
        if abgelehnt is not None:
            raise abgelehnt

    async def zurueck(self, wr: Any, s: Any, auftrag: SK.Auftrag, gilt: Callable[[], bool]) -> dict[int, float | None]:
        aus: dict[int, float | None] = dict.fromkeys(auftrag.satz or {})
        for register in aus:
            if not gilt():  # dann zählt das Urteil nicht mehr
                break
            try:
                aus[register] = kostal_schreiben.gelesen(await s.lesen(register, 2), bool(self.abcd))
            except sma_lesen.Ausnahme:
                pass
        return aus

    def beendet(self, wr: Any, auftrag: SK.Auftrag, werte: SK.Werte) -> str | None:
        """Das Beenden ist geschrieben: den Gerätetest nachsehen lassen, ob die Grenzen danach offen sind (Z-217). → was jemand
        wissen muss, der den Kostal jetzt auf „Intern“ stellen will."""
        offen = auftrag.satz[kostal_schreiben.LADE_MAX], auftrag.satz[kostal_schreiben.ENTLADE_MAX]
        return wr.geraetetest.nach_beenden(offen, werte.verloren_s)


class _SmaSchreiber(sma_schreiben.Schreiber):
    vor_jedem: Callable[[], None] | None = None

    async def _schreiben(self, register: int, wert: int) -> None:
        if self.vor_jedem is not None:
            self.vor_jedem()
        await super()._schreiben(register, wert)


class _SmaWeg(_KostalWeg):
    regelwerk = sma_steuern
    steuerung = "steuerung_verfuegbar"
    messen = ("soc", "laden_w", "entladen_w")
    weitere = ("ac_w",)
    kennung = ("geraetetyp", "firmware")

    def werte(self, options: dict[str, Any], daten: dict[str, Any]) -> SK.Werte:
        return self.regelwerk.werte(daten)

    def bereit(self, wr: Any) -> bool:
        return True

    bereit_zum_beenden = bereit

    def verbindung(self, wr: Any) -> Any:
        _typ, host, port, geraet = wr.ziel
        return _SmaSchreiber(host, port, geraet, abstand_s=SMA_ABSTAND_S)

    async def lesen(self, wr: Any, s: Any, name: str) -> Any:
        return await s.wert(name, funktion=wr.art.funktionen.get(name, 3))

    def wie_in_der_probe(self, name: str, wert: Any) -> Any:
        return f"0x{int(wert):08X}" if name == "firmware" else wert

    def ergaenzen(self, wr: Any, gelesen: dict[str, Any]) -> None:
        if (soc := wr._byd_soc()) is not None:
            gelesen["soc_byd"] = soc

    def beendet(self, wr: Any, auftrag: SK.Auftrag, werte: SK.Werte) -> str | None:
        return None  # eine andere Umschaltung gibt es hier nicht

    async def satz(self, wr: Any, s: Any, auftrag: SK.Auftrag, vor_jedem: Callable[[], None]) -> None:
        s.laden_max_w = sma_schreiben.laden_max_pruefen(auftrag.laden_max_w)
        s.vor_jedem = vor_jedem
        await s.satz_schreiben(auftrag.satz or {}, vorher=auftrag.vorher)

    async def zurueck(self, wr: Any, s: Any, auftrag: SK.Auftrag, gilt: Callable[[], bool]) -> dict[int, float | None]:
        return {}  # die Register sind nur zum Schreiben da


WEGE: dict[str, type[_KostalWeg]] = {WR_TYP_KOSTAL: _KostalWeg, WR_TYP_SMA: _SmaWeg}


# ---- Sperren „bis zur Freigabe“ in einer eigenen Datei -----------------------------------------------------------------


class _Sperren:
    """``{Eintrag: {"sperre", "code", "zeit"}}``. Nicht in der Datei der Testergebnisse: Die leert eine neue Firmware."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store: Store = Store(hass, 1, SPEICHER)
        self.daten: dict[str, Any] = {}
        self.unlesbar = False

    async def laden(self) -> None:
        try:
            # Eine kaputte Datei benennt Home Assistant beim Laden um und liefert None, als gäbe es keine
            pfad = getattr(self.store, "path", None)
            da = pfad is not None and await self.hass.async_add_executor_job(os.path.exists, pfad)
            daten = await self.store.async_load()
            self.unlesbar = not isinstance(daten, dict) and (da or daten is not None)
            self.daten = dict(daten) if isinstance(daten, dict) else {}
        except Exception as err:  # noqa: BLE001 – was auch immer daran nicht stimmt: im Zweifel gesperrt
            _LOGGER.warning("Gespeicherte Sperren nicht lesbar (%s)", type(err).__name__)
            self.unlesbar = True

    def lesen(self, entry_id: str) -> tuple[str, str] | None:
        e = self.daten.get(entry_id)
        if e is None:
            return (SK.BIS_FREIGABE, SK.FEHLER) if self.unlesbar else None
        code = e.get("code") if isinstance(e, dict) else None
        return SK.BIS_FREIGABE, code if isinstance(code, str) else SK.FEHLER

    def setzen(self, entry_id: str, code: str | None) -> bool:
        """→ Hat sich etwas geändert, das zu sichern ist?"""
        if code is None:
            return self.daten.pop(entry_id, None) is not None or self.unlesbar
        self.daten[entry_id] = {"sperre": SK.BIS_FREIGABE, "code": code, "zeit": dt_util.now().isoformat(timespec="seconds")}
        return True

    async def sichern(self) -> None:
        try:
            await self.store.async_save({k: dict(v) if isinstance(v, dict) else v for k, v in self.daten.items()})
            self.unlesbar = False
        except Exception as err:  # noqa: BLE001 – im laufenden Betrieb gilt die Sperre trotzdem
            _LOGGER.warning("Sperre nicht gespeichert (%s)", type(err).__name__)


async def _async_sperren(hass: HomeAssistant) -> _Sperren:
    s = hass.data.get(SPEICHER)
    if s is None:
        s = hass.data[SPEICHER] = _Sperren(hass)
        await s.laden()
    return s


async def async_entfernen(hass: HomeAssistant, entry_id: str) -> None:
    """Der Eintrag wird gelöscht: seine Sperre auch."""
    hass.data.get(_UEBERGABE, {}).pop(entry_id, None)
    sperren = await _async_sperren(hass)
    if sperren.setzen(entry_id, None):
        await sperren.sichern()


async def async_anlegen(hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> WrSteuern | None:
    """Für ``wr.steuern``: nur mit Kostal oder SMA. Ohne das Häkchen schläft es."""
    if wr.ziel is None or wr.typ not in WEGE:
        return None
    s = WrSteuern(hass, entry, wr)
    await s.async_laden()
    return s


# ---- Steuern -----------------------------------------------------------------------------------------------------------


class WrSteuern:
    """Steuert einen Kostal oder SMA. Kein anderer Ort ruft ``Takt`` oder schreibt außerhalb der Gerätetests."""

    bei_freigabe: Callable[[], None] | None = None  # 2.0 darf jetzt steuern, oder nicht mehr (setzt ``async_setup_entry``)

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> None:
        self.hass, self.entry, self.wr = hass, entry, wr
        self.weg = WEGE[wr.typ]()
        self._optionen = dict(entry.options)  # wie geladen: Ein geändertes Häkchen lädt den Eintrag neu
        self.erlaubt = self._optionen.get(SK.OPT_ERLAUBT) is True
        self.voll = WrVollladen(hass, entry, self)  # darf das Vollladen über 95/90 % laden? (Z-218)
        self.takt: SK.Takt  # aus ``async_laden``

        self._gemerkt = dict.fromkeys(ROLLE_MODUS, 0.0)  # Leistung, die gerade zu keinem Befehl gehört
        self._befehl_der_akku_steuerung = False  # den laufenden Befehl gab die Akku-Steuerung, nicht jemand von Hand
        self._seit: datetime | None = None
        self._letztes: tuple[datetime, dict[int, float]] | None = None
        self._weitere = list(self.weg.weitere)
        self._probe_t = -math.inf  # letzte Lese-Probe
        self._vorsprung = self._vorsprung_jetzt()  # um so viel ging die Uhrzeit der Uhr des Takts zuletzt voraus
        self._luecke = False  # die Verbindung war weg: Vielleicht bekam der Wechselrichter eine neue Firmware
        self._kennung_stumm = False  # ihretwegen scheiterte die letzte Runde
        self._ueberholt = False  # der letzte Satz brach nur ab, weil es schon einen neueren Befehl gibt

        self._zu: str | None = None  # NEU_LADEN oder HERUNTERFAHREN: Es kommt kein Befehl mehr dran
        self._task: asyncio.Task | None = None  # die Schleife
        self._innen: asyncio.Future | None = None  # die laufende Runde
        self._wach, self._ruhig = asyncio.Event(), asyncio.Event()
        self._aufgaben: set[asyncio.Future] = set()

        self._sperren: _Sperren | None = None
        self._sichern: asyncio.Future | None = None
        self._neu_bilden = False  # steht noch aus: Der Takt darf nicht wechseln, solange etwas läuft
        self._test_ende = self._test_stand()
        self._war_frei = False
        self._hoerer: list[Callable[[], None]] = []
        self._ab: list[Callable[[], None]] = []
        self._helfer_ab: Callable[[], None] | None = None
        self._zeitgeber: Callable[[], None] | None = None  # prüft „bis Automatik“
        self._log_eid: str | None = None

    # ---- Laden und Starten -------------------------------------------------------------------------------------------

    async def async_laden(self) -> None:
        """Vor den Entitäten: die gespeicherte Sperre, und nach dem Neuladen, was noch aussteht."""
        self._sperren = await _async_sperren(self.hass)
        sperre = self._sperren.lesen(self.entry.entry_id)
        if self._sperren.unlesbar and sperre is not None:  # beim nächsten Start gäbe es die kaputte Datei nicht mehr
            self._sperren.setzen(self.entry.entry_id, sperre[1])
            await self._sperren.sichern()
        ziel, takt, davor, abcd = self.hass.data.get(_UEBERGABE, {}).pop(self.entry.entry_id, (None, None, None, None))
        if takt is not None and ziel == self.wr.ziel:
            self.weg.abcd = abcd
            self.takt, self._neu_bilden = takt, True
            takt.freigabe_neu(self._freigabe(), self._uhr())
        else:
            self.takt = self._neuer_takt(sperre or davor)

    @callback
    def async_start(self) -> None:
        """Ohne das Häkchen läuft nichts, außer es steht nach dem Neuladen noch ein Beenden aus. Nur auf den Gerätetest hört
        2.0 auch dann: Sonst zeigte die Diagnose bis zur nächsten Lese-Probe die Gründe von vorher (Z-168)."""
        ab = self.wr.geraetetest.add_listener(self._test_gemeldet)
        if not self.erlaubt and not self.takt.beschaeftigt:
            self.entry.async_on_unload(ab)  # ``async_beenden`` räumt ohne das Häkchen nichts weg
            return
        self._ab.append(ab)
        if self.voll.erlaubt:  # nach jeder Lesung und jedem Wechsel des Befehls (Z-235)
            self._ab += [self.wr.add_listener(self.voll.nachsehen), self.add_listener(self.voll.nachsehen)]
        self._helfer_verfolgen()
        self.entry.async_on_unload(self.hass.async_add_shutdown_job(HassJob(self.async_beenden), HERUNTERFAHREN))
        self.entry.async_on_unload(self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._bei_stop))
        self._sperre_planen(neu=True)
        self._anstossen()

    def geaendert(self, options: dict[str, Any]) -> bool:
        """Wurde der Dialog „steuern“ geändert, seit dieser Eintrag geladen ist?"""
        return any(options.get(k) != self._optionen.get(k)
                   for k in (SK.OPT_ERLAUBT, SK.OPT_ALLEIN, SK.OPT_NETZ, SK.OPT_VOLL))

    @callback
    def async_optionen(self) -> None:
        """Andere Optionen sind neu: vielleicht ist der Akku-Modus jetzt eine andere Entität, oder die Akku-Steuerung ist
        nicht mehr „Aktiv“."""
        if self._helfer_ab is not None:
            self._helfer_verfolgen()
        self._akku_steuerung_pruefen()

    # ---- Anzeige -----------------------------------------------------------------------------------------------------

    @property
    def frei(self) -> bool:
        """2.0 darf steuern. Bis dahin sind die drei Steuer-Entitäten trocken."""
        return self.takt.freigabe.frei is True

    @property
    def laeuft(self) -> bool:
        """Ein Befehl läuft, ein Beenden steht aus, oder eine Runde hat die Verbindung: Sonst darf niemand an das Gerät."""
        return self.takt.beschaeftigt or (self._innen is not None and not self._innen.done())

    @property
    def beschaeftigt(self) -> bool:
        """Ein Befehl läuft oder ein Beenden steht aus."""
        return self.takt.beschaeftigt

    @property
    def zuletzt_geschrieben(self) -> datetime | None:
        """Wann der letzte Satz ganz hinausging, auch ein Beenden (fragt der Kostal-Gerätetest)."""
        return self._letztes[0] if self._letztes else None

    @property
    def liest_selbst(self) -> bool:
        """Lese-Takt und Lese-Probe ruhen. Fehlt noch eine brauchbare Probe, muss sie aber durch: Vielleicht wartet das
        Beenden auf sie, wegen der Wortfolge (Kostal) oder weil erst sie zeigt, ob der Knopf schreiben darf."""
        return self.laeuft and not self.probe_fehlt

    def probe_abgelehnt(self) -> ServiceValidationError | None:
        """Für den Knopf „Lese-Probe starten“, auch ohne das Häkchen: warum gerade keine geht."""
        code = "geraetetest_laeuft" if self.wr._test_laeuft() else "befehl_laeuft" if self.liest_selbst else None
        return self._fehler(self._text(code)) if code is not None else None

    @property
    def probe_fehlt(self) -> bool:
        return self.wr.probe is None or bool(SK.PROBE_FEHLT.intersection(self.takt.freigabe.gruende))

    @property
    def probe_faellig(self) -> bool:
        """Für den Lese-Takt: Die letzte Lese-Probe genügt nicht zum Steuern. Steht ein Beenden aus, gleich noch eine, sonst
        alle 5 Minuten."""
        return self.erlaubt and self.probe_fehlt and (
            self.takt.beschaeftigt or self._uhr() - self._probe_t >= PROBE_NEU_S)

    @property
    def kennung(self) -> tuple[str, ...]:
        """Für den Lese-Takt: Nach einer Lücke liest er auch Modell und Firmware. Ohne das Häkchen liest er wie immer."""
        return self.weg.kennung if self.erlaubt and self._luecke else ()

    @callback
    def luecke(self) -> None:
        self._luecke = True

    def anderes_geraet(self, werte: dict[str, Any]) -> bool | None:
        """Sind Modell und Firmware andere als in der letzten Lese-Probe? None = nicht lesbar, das heißt nie „anders“."""
        probe = (self.wr.probe or {}).get("werte") or {}
        soll = {n: probe[n] for n in self.weg.kennung if probe.get(n) is not None}
        ist = {n: self.weg.wie_in_der_probe(n, werte[n]) for n in soll if werte.get(n) is not None}
        if any(ist[n] != soll[n] for n in ist):
            return True
        if len(ist) < len(soll):
            return None
        self._luecke = False
        return False

    @property
    def modus(self) -> str:
        return self.takt.modus

    @property
    def zustand(self) -> str:
        z = self.takt.zustand
        if z == SK.GESTOERT and self._ueberholt:  # nichts ist gestört: Der neue Befehl kommt gleich
            return SK.WARTET if self.takt.modus != SK.AUTO else SK.BEREIT
        return z

    def leistung(self, rolle: str) -> float:
        return self.takt.leistung_w if self.takt.modus == ROLLE_MODUS[rolle] else self._gemerkt[rolle]

    def hoechstens(self, rolle: str) -> float:
        return float(self.takt.freigabe.befehle.get(ROLLE_MODUS[rolle], 0))

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(cb)
        return lambda: self._hoerer.remove(cb) if cb in self._hoerer else None

    def sensor(self, entity_id: str | None) -> None:
        self._log_eid = entity_id  # die Zeilen im Logbuch hängen an diesem Sensor

    def attribute(self) -> dict[str, Any]:
        """Texte in der Sprache von Home Assistant, daneben die Codes: Die Karte zeigt die Sprache des Benutzers."""
        t, f, text = self.takt, self.takt.freigabe, self._text
        return {"modus": t.modus, "leistung_w": t.leistung_w,
                "seit": self._seit.isoformat(timespec="seconds") if self._seit else None,
                "grund": text(t.grund, ende=True, nur_grund=t.sperre is None) or None,
                "grund_code": t.grund, "sperre": t.sperre,
                "gruende": [text(g) for g in f.gruende], "gruende_codes": list(f.gruende), "erlaubt": dict(f.befehle),
                "gesperrt": {m: text(g) for m, g in f.gesperrt.items()}, "gesperrt_codes": dict(f.gesperrt),
                "letztes_schreiben": self._letztes[0].isoformat(timespec="seconds") if self._letztes else None,
                "register": ", ".join(f"{r} = {w:g}" for r, w in self._letztes[1].items()) if self._letztes else None}

    def diagnose(self) -> dict[str, Any]:
        """Nur Codes und Zahlen, keine Adresse und keine Kennung der Anlage."""
        t, f = self.takt, self.takt.freigabe
        return {"erlaubt": self.erlaubt, "frei": f.frei, "gruende": list(f.gruende), "befehle": dict(f.befehle),
                "gesperrt": dict(f.gesperrt), "sperre_direkt": f.sperre_direkt, "offen": list(f.offen) if f.offen else None,
                "zustand": t.zustand, "modus": t.modus, "leistung_w": t.leistung_w, "grund": t.grund, "sperre": t.sperre,
                "sperr_code": t.sperr_code, "beschaeftigt": t.beschaeftigt, "vollladen": self.voll.diagnose(),
                "zeiten": {k: getattr(t.werte, k) for k in ("lesen_s", "schreiben_s", "verloren_s", "pause_s", "neu_ab_s")},
                "letztes_schreiben": self._letztes[0].isoformat(timespec="seconds") if self._letztes else None,
                "letzter_satz": {str(r): w for r, w in self._letztes[1].items()} if self._letztes else None}

    # ---- Befehle -----------------------------------------------------------------------------------------------------

    async def async_modus(self, modus: str, context: Context | None = None) -> None:
        """Modus wählen; „auto“ beendet. Abgelehnt → ``ServiceValidationError`` mit Grund, und alles bleibt, wie es war.
        Zwischen der Frage nach dem Gerätetest und dem Belegen steht kein ``await``: Sonst begännen beide."""
        if modus != SK.AUTO:
            self._annehmbar(context)
            if (soll := HELFER_MODUS.get(modus)) and self._von_akku_steuerung(context) and self._helfer_stand() != soll:
                # Ein späterer Versuch des Laufs, dessen ersten 2.0 schon abgelehnt hat: Der Akku-Modus steht nicht mehr dort
                self._steuerung().abgelehnt = True
                raise self._fehler(self._text("automatik"))
        try:
            with self._am_takt() as takt:
                takt.modus_waehlen(modus, self._uhr())
                self._befehl_der_akku_steuerung = self._von_akku_steuerung(context)
                if modus == SK.AUTO and self._mensch(context):
                    takt.automatik(self._uhr())
        except SK.Abgelehnt as err:
            raise self._abgelehnt(err, context) from None

    async def async_leistung(self, rolle: str, w: float, context: Context | None = None) -> None:
        """Leistung stellen. Sie wirkt nur, solange der Modus dazu gewählt ist, sonst ist sie nur gemerkt; 0 W beendet."""
        modus, w = ROLLE_MODUS[rolle], float(w)
        if w != 0:
            self._annehmbar(context)
        try:
            with self._am_takt() as takt:
                if w != 0:
                    self._frei_fuer(modus)
                takt.leistung_setzen(modus, w, self._uhr())
                if takt.modus != modus:
                    self._gemerkt[rolle] = w
        except SK.Abgelehnt as err:
            raise self._abgelehnt(err, context) from None

    async def async_freigeben(self) -> None:
        """Knopf „wieder freigeben“ (wer das darf, prüft der Knopf)."""
        with self._am_takt() as takt:
            takt.freigeben(self._uhr())
        if self._sichern is not None:  # sonst wäre nach einem Neustart gleich danach wieder gesperrt
            await asyncio.wait([self._sichern])

    async def async_beenden(self, code: str) -> None:
        """Beenden, was von uns noch stehen könnte, und höchstens ``FRIST_S`` darauf warten. Nach „neu laden“ und
        „herunterfahren“ kommt nichts mehr dran, und auch eine Verbindung, die hängt, ist zu."""
        if not self.erlaubt and not self.laeuft:
            return
        zu = code in (NEU_LADEN, HERUNTERFAHREN)
        if zu:
            self._zu = code
        with self._am_takt() as takt:
            takt.beenden(code, self._uhr())
        frist = FRIST_S.get(code, FRIST_SONST_S)
        await self._bis_ruhig(frist - ABBRUCH_S if zu else frist)
        if zu:
            await self._anhalten()
        if code == NEU_LADEN:
            t = self.takt
            self.hass.data.setdefault(_UEBERGABE, {})[self.entry.entry_id] = (
                self.wr.ziel, t if t.beschaeftigt else None, (t.sperre, t.sperr_code) if t.sperre else None, self.weg.abcd)

    def _annehmbar(self, context: Context | None) -> None:
        if self._zu is not None:  # der Lauf der Akku-Steuerung endet auch gleich: nichts melden, nichts umstellen
            raise self._fehler(self._text(self._zu))
        if self.wr._test_laeuft():
            raise self._abgelehnt(SK.Abgelehnt("geraetetest_laeuft"), context)

    def _frei_fuer(self, modus: str) -> None:
        """Der Takt prüft bei einer Leistung nur ihre Größe. Wer eine stellt, die nichts bewirken kann, soll es erfahren."""
        t = self.takt
        if not t.freigabe.frei:
            raise SK.Abgelehnt("nicht_frei", gruende=tuple(t.freigabe.gruende))
        if modus not in t.freigabe.befehle:
            raise SK.Abgelehnt("modus_gesperrt", modus=modus, grund=t.freigabe.gesperrt.get(modus, "nicht_belegt"))
        if t.sperre is not None:
            raise SK.Abgelehnt("gesperrt", sperre=t.sperre, grund=t.sperr_code)

    def _abgelehnt(self, err: SK.Abgelehnt, context: Context | None) -> ServiceValidationError:
        """Aus der Akku-Steuerung sieht niemand den Fehler, und sie versuchte es immer wieder: melden und den Akku-Modus
        zurückstellen."""
        a, saetze = err.angaben, [self._text(err.code)]
        if err.code == "gesperrt":
            sperre = self._text(a["sperre"])
            punkt = "." if a["sperre"] == SK.BIS_FREIGABE else ""  # dieser Text ist nur ein Satzteil
            saetze = [f"{sperre}{punkt}", self._text(a["grund"], ende=True)]
        elif err.code == "modus_gesperrt":
            saetze.append(self._text(a["grund"]))
        elif err.code == "nicht_frei":
            saetze += [self._text(g) for g in a["gruende"]]
        text = " ".join(s for s in saetze if s)
        if self._von_akku_steuerung(context) and not err.code.startswith("leistung_"):
            titel = satz(("{name}: Befehl nicht angenommen", "{name}: command not accepted"), __name__,
                         self.hass.config.language).format(name=self._name())
            # Ein eigener Schlüssel: Sonst schwiege die Ablehnung, wenn eben ein Befehl aus demselben Grund endete
            self._melden(f"abgelehnt: {a.get('grund') or err.code}", titel, text[:1].upper() + text[1:])
            self._steuerung().abgelehnt = True
            self._helfer_zurueck()
        return self._fehler(text)

    def _fehler(self, grund: str) -> ServiceValidationError:
        return ServiceValidationError(translation_domain=DOMAIN, translation_key="wr_steuern_abgelehnt",
                                      translation_placeholders={"grund": grund})

    # ---- Takt und Freigabe -------------------------------------------------------------------------------------------

    def _uhr(self) -> float:
        return self.hass.loop.time()

    def _daten(self) -> dict[str, Any]:
        return self.wr.speicher.daten if self.wr.speicher is not None else {}

    def _freigabe(self) -> SK.Freigabe:
        return self.weg.regelwerk.freigabe(self._optionen, self.wr.probe, self._daten(), self.wr.rahmen())

    def _neuer_takt(self, sperre: tuple[str, str] | None) -> SK.Takt:
        werte = self.weg.werte(self._optionen, self._daten())
        return SK.Takt(self.weg.regelwerk.Regeln(werte), self._freigabe(), jetzt=self._uhr(), sperre=sperre)

    @callback
    def async_probe_da(self) -> None:
        """Nach jeder Lese-Probe: Darf 2.0 (noch) steuern?"""
        self._probe_t, self._luecke = self._uhr(), False
        self._rechnen()

    @callback
    def _test_gemeldet(self) -> None:
        """Der Gerätetest hat sich gemeldet. Ist einer zu Ende, gelten neue Belege und vielleicht neue Zeiten, und am
        Wechselrichter steht womöglich etwas von ihm: Der Takt beginnt von vorn. Ebenso nach „Grenzen zurückstellen“."""
        stand = self._test_stand()
        if any(s is not None and s not in self._test_ende for s in stand):
            self._neu_bilden = True
            self._rechnen()
        self._test_ende = stand

    def _test_stand(self) -> tuple[datetime | None, datetime | None]:
        gt = self.wr.geraetetest
        return getattr(gt, "ende", None), getattr(gt, "zurueckgestellt", None)

    def _rechnen(self) -> None:
        if self.weg.werte(self._optionen, self._daten()) != self.takt.werte:
            self._neu_bilden = True
        with self._am_takt() as takt:
            if self._neu_bilden and not self.laeuft:
                self._neu_bilden = False
                self.takt = self._neuer_takt((takt.sperre, takt.sperr_code) if takt.sperre else None)
            else:
                takt.freigabe_neu(self._freigabe(), self._uhr())

    @contextmanager
    def _am_takt(self) -> Iterator[SK.Takt]:
        """Für jede Änderung am Takt. Auch nach einer Ablehnung wird geprüft, was sich geändert hat."""
        t = self.takt
        vorher = (t.modus, t.grund, t.sperre, t.sperr_code)
        try:
            yield t
        finally:
            self._nachher(*vorher)

    def _nachher(self, modus: str, grund: str | None, sperre: str | None, sperr_code: str | None) -> None:
        t = self.takt
        if t.modus != modus:
            self._gemerkt = dict.fromkeys(ROLLE_MODUS, 0.0)  # eine Leistung von vorher startet nie etwas
            self._seit = dt_util.now() if t.modus != SK.AUTO else None
            self._vorsprung = self._vorsprung_jetzt()  # was vor diesem Befehl war, geht ihn nichts an
        ende = modus != SK.AUTO and t.modus == SK.AUTO
        andere_sperre = (t.sperre, t.sperr_code) != (sperre, sperr_code)
        if andere_sperre:
            self._sperre_sichern()
        if ende or (andere_sperre and t.sperre is not None):
            self._geendet(t.grund if ende else t.sperr_code)
        elif t.grund != grund and t.grund in (SK.MISSLUNGEN, SK.AUFGEGEBEN, SK.BEENDEN_WEG, SK.KNOPF_NICHTS):
            self._berichten(t.grund)
        self._sperre_planen(neu=ende or andere_sperre)
        if self.frei != self._war_frei:
            self._war_frei = self.frei
            if not self.frei and modus == SK.AUTO:  # sonst meldet sich schon das Ende des Befehls
                self._freigabe_weg_melden()
            self.hass.loop.call_soon(self._freigabe_gewechselt)
        self._weiter()
        for cb in list(self._hoerer):
            cb()

    def _weiter(self) -> None:
        """Wer auf Ruhe wartet und die Schleife sehen neu nach; ist nichts mehr zu tun, kommt der neue Takt dran."""
        self._ruhig.set()
        self._anstossen()
        if self._neu_bilden and not self.laeuft and self._zu is None and not self.wr._test_laeuft():
            self._rechnen()

    @callback
    def _freigabe_gewechselt(self) -> None:
        """Die Akku-Steuerung war bis eben trocken, vielleicht mitten in einem gedachten Lauf: Der darf nicht mit echtem
        Schreiben weitergehen. Neu eingehängt, beginnt sie mit den echten Zuständen (und umgekehrt)."""
        if self._zu is not None or getattr(self.entry.runtime_data, "entladen", False) is True:
            return
        st = self._steuerung()
        if (getattr(st, "_an", False) is True and getattr(st, "kern", None) is not None and st.stufe == STUFE_AKTIV
                and self._gehoert_mir(st)):
            st.async_stop()
            st.async_start()
        if self.bei_freigabe is not None:
            self.bei_freigabe()

    # ---- Runden ------------------------------------------------------------------------------------------------------

    def _anstossen(self) -> None:
        self._wach.set()
        if self._task is None and self._zu is None and self.takt.beschaeftigt:
            self._task = self.entry.async_create_background_task(self.hass, self._schleife(), f"{DOMAIN}_steuern")

    async def _schleife(self) -> None:
        while True:
            self._wach.clear()
            rest = self.takt.naechste_s(self._uhr())
            if self.wr._test_laeuft():
                rest = max(rest, TEST_WARTEN_S)
            if rest <= 0:
                runde = self._runde_starten()
                await asyncio.wait([runde])  # wird die Schleife abgebrochen, läuft die Runde weiter
                if runde.cancelled() or runde.exception() is not None:  # sonst käme die nächste sofort, ohne Ende
                    await asyncio.sleep(SK.BEENDEN_ABSTAND_S)
                continue
            try:
                await asyncio.wait_for(self._wach.wait(), None if rest == math.inf else rest)
            except asyncio.TimeoutError:
                pass

    def _runde_starten(self) -> asyncio.Future:
        if self._innen is None or self._innen.done():
            self._innen = asyncio.ensure_future(self._runde())
            self._innen.add_done_callback(self._runde_fertig)
        return self._innen

    def _runde_fertig(self, runde: asyncio.Future) -> None:
        if not runde.cancelled() and (err := runde.exception()) is not None:
            _LOGGER.error("Steuern: Runde abgebrochen", exc_info=err)
        self._weiter()

    async def _runde(self) -> None:
        async with self.wr._sperre:
            if self.wr._test_laeuft() or not self.takt.beschaeftigt:  # hat sich beim Warten auf die Verbindung geändert
                return
            auftrag: SK.Auftrag | None = None
            self._akku_steuerung_pruefen()
            self._stillstand_pruefen()
            try:
                bereit = self.weg.bereit if self.takt.modus != SK.AUTO else self.weg.bereit_zum_beenden
                if not bereit(self.wr):
                    raise sma_lesen.ModbusFehler("Wortfolge nicht bestätigt")
                async with self.weg.verbindung(self.wr) as s:
                    gelesen = await self._lesen(s)
                    if self.takt.modus != SK.AUTO and (self._luecke or self.takt.beginnt(self._uhr())):
                        if not await self._kennung_pruefen(s):  # ohne Messwerte schreibt der Takt keinen Befehl
                            gelesen = {n: w for n, w in gelesen.items() if n == self.weg.steuerung}
                    self._stillstand_pruefen()  # noch einmal: Auch mitten im Lesen kann alles stehen bleiben
                    jetzt = self._uhr()
                    if self.voll.runde(gelesen, jetzt):  # Schluss: Alles Weitere geht wie bei „Jetzt beenden“
                        self._helfer_zurueck()
                    with self._am_takt() as takt:
                        auftrag = takt.runde(gelesen, jetzt)
                    if auftrag.art != SK.NICHTS:
                        await self._ausfuehren(s, auftrag)
                    await self._weiteren_lesen(s)
            except _VERBINDUNG as err:
                self._luecke = True
                if auftrag is None:
                    self._keine_antwort(err)
            except Exception as err:  # noqa: BLE001 – ohne Rückmeldung an den Takt käme gleich die nächste Runde, ohne Ende
                _LOGGER.exception("Steuern: unerwarteter Fehler")
                if auftrag is None:
                    self._keine_antwort(err)

    def _zeit(self) -> tuple[float, float]:
        """(Uhr des Takts, Uhrzeit)"""
        return self._uhr(), dt_util.utcnow().timestamp()

    def _vorsprung_jetzt(self) -> float:
        uhr, uhrzeit = self._zeit()
        return uhrzeit - uhr

    def _stillstand_pruefen(self) -> None:
        """Ist die virtuelle Maschine angehalten, steht auch die Uhr des Takts: Danach schriebe er einen Befehl von vor
        Stunden weiter. Nur die Uhrzeit zeigt es. Die Uhr des Takts bleibt trotzdem, wie sie ist: Wurde nur die Uhrzeit
        gestellt, gälte ein Beenden sonst als erledigt, das es nicht ist."""
        davor, self._vorsprung = self._vorsprung, self._vorsprung_jetzt()
        if self.takt.modus != SK.AUTO and self._vorsprung - davor > self.takt.werte.neu_ab_s:
            with self._am_takt() as takt:
                takt.beenden(SK.STILLSTAND, self._uhr())

    async def _lesen(self, s: Any) -> dict[str, Any]:
        """Zuerst, ob er auf uns hört, und nur für einen Befehl auch die Messwerte. Kommt beim Lesen einer dazu, liest
        dieselbe Runde weiter; kommt „auto“, geht es gleich ans Beenden."""
        gelesen: dict[str, Any] = {}
        namen = (self.weg.steuerung, *self.weg.messen)
        for i, name in enumerate(namen):
            if i and self.takt.modus == SK.AUTO:
                return gelesen
            wert = await self._wert(s, name)
            if wert is not None:
                gelesen[name] = wert
        self.wr.async_gelesen({n: gelesen.get(n) for n in self.weg.messen})
        self.weg.ergaenzen(self.wr, gelesen)
        return gelesen

    async def _kennung_pruefen(self, s: Any) -> bool:
        """Ist es noch das Gerät und die Firmware der letzten Lese-Probe? Sonst gilt sie nicht mehr: Der Befehl endet, in
        dieser Runde geht nur noch das Beenden hinaus, und der Lese-Takt macht eine neue. → Darf ein Befehl hinaus?"""
        if self._kennung_stumm:  # ein zweites Mal hielte das Lesen auch das Beenden des alten Befehls auf
            self._kennung_stumm = False
            return False
        werte = {}
        for name in self.weg.kennung:
            if self.takt.modus == SK.AUTO:
                return True
            try:
                werte[name] = await self._wert(s, name)
            except _VERBINDUNG:
                self._kennung_stumm = True
                raise
        anders = self.anderes_geraet(werte)
        if anders:
            self.wr.probe = None
            self._rechnen()
        return anders is False

    async def _wert(self, s: Any, name: str) -> Any:
        try:
            return await self.weg.lesen(self.wr, s, name)
        except sma_lesen.Ausnahme:  # nur dieses Register: Was daraus folgt, entscheidet der Takt
            return None

    async def _weiteren_lesen(self, s: Any) -> None:
        """Die übrigen Sensoren reihum, je Runde einer, und nur, wenn nichts eilt."""
        if self.takt.modus != SK.AUTO and self.takt.naechste_s(self._uhr()) > 0:
            self._weitere.append(name := self._weitere.pop(0))
            self.wr.async_gelesen({name: await self._wert(s, name)})

    def _keine_antwort(self, err: Exception) -> None:
        self._ueberholt = False
        if self.takt.modus != SK.AUTO:  # sonst liest der Lese-Takt bald wieder selbst
            code = ("zeitueberschreitung" if isinstance(err, asyncio.TimeoutError) else
                    "antwort_passt_nicht" if isinstance(err, sma_lesen.ModbusFehler) else "keine_verbindung")
            self.wr._uebernehmen({}, code, [])
        with self._am_takt() as takt:
            takt.runde(None, self._uhr())

    async def _ausfuehren(self, s: Any, auftrag: SK.Auftrag) -> None:
        """Den Satz schreiben und das Ergebnis melden. Ist auch nur ein Register gesendet, erfährt es der Takt immer."""
        gesendet, befehl, seit = False, auftrag.art == SK.BEFEHL, self._zeit()

        def gilt() -> bool:
            return self.takt.nummer == auftrag.nummer

        def vor_jedem() -> None:
            nonlocal gesendet
            if befehl and not gilt():
                raise _Ueberholt
            if max(b - a for a, b in zip(seit, self._zeit())) > AUFTRAG_GILT_S:
                raise _Veraltet
            gesendet = True

        def misslungen(ausnahme: int | None = None, ueberholt: bool = False, veraltet: bool = False) -> None:
            self._ueberholt = ueberholt
            with self._am_takt() as takt:
                takt.fehlgeschlagen(auftrag, ausnahme, self._uhr(), veraltet)

        try:
            await self.weg.satz(self.wr, s, auftrag, vor_jedem)
            self._letztes = (dt_util.now(), dict(auftrag.satz or {}))
            zurueck = await self.weg.zurueck(self.wr, s, auftrag, gilt) if befehl else {}
        except _Ueberholt:
            if gesendet:
                misslungen(ueberholt=True)
            return
        except asyncio.CancelledError:
            if gesendet:
                misslungen()
            raise
        except sma_lesen.Ausnahme as err:
            misslungen(err.code)
            return
        except _VERBINDUNG as err:
            misslungen(veraltet=isinstance(err, _Veraltet))
            raise
        except Exception:  # noqa: BLE001 – etwa die Prüfung des Schreibers: Diesen Satz darf 2.0 nicht senden
            _LOGGER.exception("Steuern: Satz nicht geschrieben")
            if gesendet or not befehl:
                misslungen()
            if befehl:
                with self._am_takt() as takt:
                    takt.beenden(SK.FEHLER, self._uhr())
            return
        self._ueberholt = False
        with self._am_takt() as takt:
            takt.geschrieben(auftrag, zurueck, self._uhr())
        if auftrag.art == SK.BEENDEN and self.takt.modus == SK.AUTO:
            hinweis = self.weg.beendet(self.wr, auftrag, self.takt.werte)
            if hinweis and self.takt.sperr_code == "knopf":  # wer ihn drückt, stellt den Kostal danach vielleicht zurück
                async_log_entry(self.hass, self._name(), hinweis, DOMAIN, self._log_eid)

    # ---- Aufhören ----------------------------------------------------------------------------------------------------

    async def _bis_ruhig(self, frist: float) -> None:
        ende = self._uhr() + frist
        while self.laeuft and (rest := ende - self._uhr()) > 0:
            self._ruhig.clear()
            try:
                await asyncio.wait_for(self._ruhig.wait(), rest)
            except asyncio.TimeoutError:
                return

    async def _anhalten(self) -> None:
        """Keine Runde mehr. Die laufende ist danach wirklich zu Ende, damit nie zwei Verbindungen offen sind."""
        if self._task is not None:
            self._task.cancel()
        if self._innen is not None and not self._innen.done():
            self._innen.cancel()
            await asyncio.wait([self._innen], timeout=ABBRUCH_S)
        if self._zu == NEU_LADEN:
            for ab in (*self._ab, self._helfer_ab, self._zeitgeber):
                if ab is not None:
                    ab()
            self._ab.clear()
            self._helfer_ab = self._zeitgeber = None

    async def _bei_stop(self, _event: Any) -> None:
        """Home Assistant ist beim Beenden, die Schleife gibt es nicht mehr. Steht noch etwas aus, ein letzter Versuch."""
        if not self.takt.beschaeftigt:
            return
        self._zu = HERUNTERFAHREN
        with self._am_takt() as takt:
            takt.beenden(HERUNTERFAHREN, self._uhr())
        ende = self._uhr() + STOP_FRIST_S
        for _ in range(2):  # was noch läuft, und dann das Beenden
            if self.laeuft:
                await asyncio.wait([self._runde_starten()], timeout=max(0.0, ende - self._uhr()))
        await self._anhalten()

    # ---- Sperre ------------------------------------------------------------------------------------------------------

    def _sperre_sichern(self) -> None:
        """Nur „bis zur Freigabe“ übersteht einen Neustart."""
        code = self.takt.sperr_code if self.takt.sperre == SK.BIS_FREIGABE else None
        if self._sperren is not None and self._sperren.setzen(self.entry.entry_id, code):
            self._sichern = self._nebenbei(self._sperren.sichern())

    def _sperre_planen(self, neu: bool, s: float | None = None) -> None:
        """Zeitgeber für „bis Automatik“: das erste Mal ``pause_s`` nach dem Ende, danach jede Minute."""
        gesperrt = self.erlaubt and self.takt.sperre == SK.BIS_AUTOMATIK and self._zu is None
        if self._zeitgeber is not None and (neu or not gesperrt):
            self._zeitgeber()
            self._zeitgeber = None
        if gesperrt and self._zeitgeber is None:
            self._zeitgeber = async_call_later(self.hass, self.takt.werte.pause_s + 0.1 if s is None else s,
                                               self._sperre_pruefen)

    @callback
    def _sperre_pruefen(self, _jetzt: datetime) -> None:
        self._zeitgeber = None
        self._sperre_planen(neu=False, s=SPERRE_PRUEFEN_S)
        if self._steht_auf_automatik():
            with self._am_takt() as takt:
                takt.steht_auf_automatik(self._uhr())

    def _steht_auf_automatik(self) -> bool:
        """Akku-Modus und Auswahl melden wirklich „Automatik“, nicht „unbekannt“ oder „nicht verfügbar“. Gibt es den Helfer
        nicht, zählt nur die Auswahl; ist er nur noch nicht geladen, wird gewartet."""
        auswahl = self.hass.states.get(self.wr.steuer_entitaeten().get("steuermodus") or "")
        if self.takt.modus != SK.AUTO or (auswahl is not None and auswahl.state != SK.AUTO):
            return False
        if (stand := self._helfer_stand()) is not None:
            return stand == AK.AUTOMATIK
        return self.hass.is_running and er.async_get(self.hass).async_get(self._helfer()) is None

    # ---- Akku-Modus und Akku-Steuerung -------------------------------------------------------------------------------

    def _steuerung(self) -> Any:
        return getattr(self.entry.runtime_data, "steuerung", None)

    def _helfer(self) -> str:
        return str(self.entry.options.get("st_modus") or STEUER_ROLLEN["st_modus"][1])

    def _helfer_stand(self) -> str | None:
        st = self.hass.states.get(self._helfer())
        return st.state if st is not None else None

    def _helfer_verfolgen(self) -> None:
        if self._helfer_ab is not None:
            self._helfer_ab()
        self._helfer_ab = async_track_state_change_event(self.hass, [self._helfer()], self._helfer_geaendert)

    @callback
    def _helfer_geaendert(self, event: Any) -> None:
        """Stellt ein Mensch den Akku-Modus auf „Automatik“, endet, was gerade läuft, egal, wer es wollte und wie die
        Akku-Steuerung steht. „Bis Automatik“ löst sich dann sofort, sonst erst nach der Pause."""
        alt, neu = event.data.get("old_state"), event.data.get("new_state")
        if neu is None or neu.state != AK.AUTOMATIK or (alt is not None and alt.state == neu.state):
            return
        if self._mensch(neu.context):
            with self._am_takt() as takt:
                if takt.modus != SK.AUTO:
                    takt.modus_waehlen(SK.AUTO, self._uhr())
                takt.automatik(self._uhr())

    def _mensch(self, context: Context | None) -> bool:
        """„Alles zurücksetzen“ stellt den Akku-Modus im Namen des Benutzers: Das zählt nicht."""
        zurueck = getattr(getattr(self.entry.runtime_data, "zuruecksetzen", None), "laeuft", False) is True
        return context is not None and bool(context.user_id) and not context.parent_id and not zurueck

    def _von_akku_steuerung(self, context: Context | None) -> bool:
        """Alle Funktionen von 2.0 rufen mit dieser ``parent_id``; nicht trocken ist davon nur die Akku-Steuerung."""
        kennung = getattr(getattr(self._steuerung(), "verbund", None), "kennung", None)
        return context is not None and kennung is not None and context.parent_id == kennung

    def _gehoert_mir(self, st: Any) -> bool:
        """Stellt die Akku-Steuerung unsere Auswahl (und nicht die einer anderen Integration)?"""
        sm = getattr(getattr(getattr(st, "kern", None), "r", None), "steuermodus", None)
        return sm is None or sm == self.wr.steuer_entitaeten().get("steuermodus")

    @property
    def akku_modus(self) -> str | None:
        return self._helfer_stand()

    @property
    def befehl_der_akku_steuerung(self) -> bool:
        return self._befehl_der_akku_steuerung

    def akku_steuerung_gilt(self) -> bool:
        """Steuert die Akku-Steuerung von 2.0 gerade diesen Wechselrichter?"""
        st = self._steuerung()
        return getattr(st, "kern", None) is not None and st.wirksam() == STUFE_AKTIV and self._gehoert_mir(st)

    def _akku_steuerung_pruefen(self) -> None:
        """Gab die Akku-Steuerung den laufenden Befehl und gilt sie nicht mehr (andere Stufe, angehalten, eine alte
        Automation ist an), beendet ihn niemand mehr: Dann endet er hier. Was jemand von Hand wählte, läuft weiter."""
        if self.takt.modus == SK.AUTO or not self._befehl_der_akku_steuerung or self.akku_steuerung_gilt():
            return
        with self._am_takt() as takt:
            takt.modus_waehlen(SK.AUTO, self._uhr())

    def _helfer_zurueck(self) -> None:
        """Ist die Akku-Steuerung „Aktiv“ und steht der Akku-Modus auf Laden oder Entladen, stellt 2.0 ihn auf „Automatik“
        und nie auf etwas anderes. Sonst versuchte ihre 5-Minuten-Prüfung es immer wieder."""
        st = self._steuerung()
        if getattr(st, "stufe", None) != STUFE_AKTIV or not self._gehoert_mir(st):
            return
        alte = getattr(st, "alte", list)()  # steuert eine alte Automation oder ist es nicht prüfbar, beobachtet 2.0 nur
        if alte is None or alte or self._helfer_stand() not in HELFER_MODUS.values():
            return
        self._nebenbei(self._helfer_stellen(self._helfer(), getattr(getattr(st, "verbund", None), "kennung", None)))

    async def _helfer_stellen(self, eid: str, kennung: str | None) -> None:
        await asyncio.sleep(0)  # nie noch in dem Aufruf, der gerade abgelehnt wird
        try:
            await self.hass.services.async_call(eid.split(".")[0], "select_option",
                                                {"entity_id": eid, "option": AK.AUTOMATIK}, blocking=True,
                                                context=Context(parent_id=kennung))
        except Exception as err:  # noqa: BLE001 – dann bleibt es bei der Sperre
            _LOGGER.warning("Akku-Modus ließ sich nicht auf „%s“ stellen (%s)", AK.AUTOMATIK, type(err).__name__)

    # ---- Meldungen ---------------------------------------------------------------------------------------------------

    def _text(self, code: str | None, ende: bool = False, nur_grund: bool = False) -> str:
        return self.weg.regelwerk.text(code, self.hass.config.language, ende=ende, nur_grund=nur_grund)

    def _name(self) -> str:
        return satz(("{wr}-Steuerung", "{wr} control"), __name__, self.hass.config.language).format(wr=self.wr.art.name)

    def _geendet(self, code: str | None) -> None:
        """Ein Befehl endete von selbst oder durch den Knopf."""
        if self._zu is None and code is not None and code not in STILL:
            self.voll.takt_endete(code)
            self._berichten(code)
            self._helfer_zurueck()

    def _berichten(self, code: str) -> None:
        if self._zu == HERUNTERFAHREN:
            return
        text = self._text(code, ende=True)
        if code == SK.KNOPF_NICHTS:
            text = " ".join((text, *(self._text(g) for g in self.takt.freigabe.gruende)))
        async_log_entry(self.hass, self._name(), text, DOMAIN, self._log_eid)
        self._melden(code, self._name(), text)

    def _freigabe_weg_melden(self) -> None:
        """2.0 darf nicht mehr, und die Akku-Steuerung verlässt sich darauf. Bis zu ihrem nächsten Befehl erführe es sonst
        niemand."""
        st = self._steuerung()
        if self._zu is not None or getattr(st, "stufe", None) != STUFE_AKTIV or not self._gehoert_mir(st):
            return
        kopf = satz(("2.0 steuert den {wr} nicht mehr:", "2.0 no longer controls the {wr}:"), __name__,
                    self.hass.config.language).format(wr=self.wr.art.name)
        text = " ".join((kopf, *(self._text(g) for g in self.takt.freigabe.gruende)))
        async_log_entry(self.hass, self._name(), text, DOMAIN, self._log_eid)
        self._melden("nicht mehr frei", self._name(), text)

    def _melden(self, grund: str, titel: str, text: str) -> None:
        """Auf demselben Weg wie die Akku-Steuerung, je Grund höchstens alle 30 Minuten."""
        gemeldet = self.hass.data.setdefault(_GEMELDET, {})
        zuletzt = gemeldet.get((self.entry.entry_id, grund))
        if zuletzt is not None and self._uhr() - zuletzt < MELDEN_S:
            return
        gemeldet[self.entry.entry_id, grund] = self._uhr()
        self._nebenbei(self._senden(titel, text))

    async def _senden(self, titel: str, text: str) -> None:
        await asyncio.sleep(0)
        ziel = str(self.entry.options.get(CONF_STEUER_ZIEL) or WARN_SEITENLEISTE)
        try:
            if ziel != WARN_SEITENLEISTE and self.hass.services.has_service("notify", ziel):
                if await async_push(self.hass, ziel, {"title": titel, "message": text}, FRIST_LAUF_S):
                    return
            await self.hass.services.async_call("persistent_notification", "create", {
                "title": titel, "message": text, "notification_id": f"{self.wr.typ}_steuerung"}, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Meldung ging nicht (%s)", type(err).__name__)

    def _nebenbei(self, coro: Any) -> asyncio.Future:
        aufgabe = self.hass.async_create_task(coro)
        self._aufgaben.add(aufgabe)
        aufgabe.add_done_callback(self._aufgaben.discard)
        return aufgabe
