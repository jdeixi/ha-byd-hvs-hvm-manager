"""Kostal-Gerätetest (Stufe 4 des Testplans) in Home Assistant: Knöpfe „starten“/„abbrechen“, Sensor mit Protokoll.

Den Plan, die Vorbedingungen und das Urteil macht ``kostal_geraetetest`` (ohne HA), geschrieben wird nur über
``kostal_schreiben``. Dieses Modul führt nur aus:

- **Start** nur per Knopf (Admin), nur mit Kostal und Adresse im Dialog „Wechselrichter“ und mit dem Häkchen im Dialog
  „Kostal-Gerätetest“. Vor dem Start liest 2.0 die nötigen Register frisch (1080, 514, 210, 582, 1034–1042) und prüft
  alle Vorbedingungen; fehlt eine, startet nichts, und der Knopf nennt die Gründe.
- **Je Runde** (alle ``NACHSCHREIBEN_S`` Sekunden) eine Verbindung: die Register des Schritts schreiben, jedes
  zurücklesen, Ladestand und Akku-Leistung lesen. Die Sperre des Lese-Takts gilt je Runde, nicht für den ganzen Schritt.
  Solange der Test läuft, liest der Takt nicht selbst (der Test füllt die Sensoren).
- **Jeder Ausgang hört auf zu schreiben:** Knopf „abbrechen“, „Alles zurücksetzen“, Neuladen/Beenden von 2.0, eine
  Ausnahme, ein Abbruch-Grund. Danach einmal ``rueckweg`` (1034 = 0, 1038/1040 wie vorher), dann nichts mehr.
- **Nach jedem Lauf, der etwas schrieb,** sagt das Logbuch, ab wann der Kostal wieder auf „Intern“ darf. Dann liest 2.0 1038
  und 1040 noch einmal und sagt, ob sie wieder offen sind (Z-214). Das geschieht nebenher: Der Lauf ist da schon zu Ende.
- **Knopf „Kostal-Grenzen zurückstellen“:** Stehen sie zu, schreibt er einmal den Rückweg, danach wird genauso nachgesehen.
- **Protokoll** im Sensor „Kostal-Gerätetest“ (Attribute), im Logbuch und in der Diagnose – ohne Adresse, ohne
  Seriennummer.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import random
from typing import Any, TypeVar

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from . import funktionen_kern as FK
from . import kostal_geraetetest as KG
from . import kostal_lesen
from . import kostal_teil2 as K2
from . import testergebnisse as TE
from . import geraetetest_teil2 as T2
from . import sprachen
from .const import (CONF_KT_BESTAETIGT, CONF_KT_ERLAUBT, CONF_KT_HOCH, CONF_KT_NETZLADEN, CONF_KT_SCHRITT, CONF_KT_UI,
                    CONF_KT_WARTEZEIT, CONF_WR_ANLAGE, DOMAIN, WR_TYP_KOSTAL)
from .kostal_schreiben import ENTLADE_MAX, LADE_MAX, SOLLWERT, SOLLWERT_MAX_W, Schreiber, gelesen
from .sma_lesen import Ausnahme, ModbusFehler

_LOGGER = logging.getLogger(__name__)
_T = TypeVar("_T")
# Sensor, Knöpfe (nach entry_id_)
UIDS = ("kostal_geraetetest", "kostal_geraetetest_start", "kostal_geraetetest_stopp", "kostal_geraetetest_teil2",
        "kostal_grenzen_zurueck")
# Verbindung weg oder Antwort passt nicht. IncompleteReadError (mitten in der Antwort geschlossen) ist kein OSError.
_VERBINDUNG = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ModbusFehler)
NACHLAUF = f"{DOMAIN}_geraetetest_nachlauf"  # hass.data: Wechselrichter → bis wann dort noch ein Befehl gelten kann
GRENZEN = f"{DOMAIN}_kostal_grenzen"  # hass.data: Wechselrichter → ``_Grenzen``
NACHSEHEN_VERSUCHE, NACHSEHEN_PAUSE_S = 3, 60  # so oft nachsehen, wenn der Kostal gerade nicht antwortet
OEFFNEN_VERSUCHE = 3  # so oft die Grenzen am Ende von Teil 1 schreiben, wenn die Verbindung fehlt
# Modbus-Ausnahmen „angenommen, dauert noch“ und „Gerät antwortet dem Gateway nicht“: Der Wert kann trotzdem angekommen sein
_OFFEN_GEBLIEBEN = (5, 11)
REG_NAME = {SOLLWERT: "sollwert_w", LADE_MAX: "lade_max_w", ENTLADE_MAX: "entlade_max_w"}


class _Abbruch(Exception):
    """Der Lauf hört auf zu schreiben. ``info``: Zusatz zum Grund; stehen Wörter darin, eine Funktion (Sprache → Text).
    ``ausnahme``: Modbus-Code, wenn der Wechselrichter selbst ablehnte."""

    def __init__(self, grund: str, info: str | Callable[[str], str] | None = None, ausnahme: int | None = None) -> None:
        super().__init__(grund)
        self.grund, self.info, self.ausnahme = grund, info, ausnahme


@dataclass
class _Grenzen:
    """Was das Neuladen von 2.0 überdauern muss: die Grenzen vor dem letzten Lauf (1038, 1040), und wann nachzusehen ist, ob
    sie wieder so stehen (loop.time; None = nicht)."""

    offen: tuple[float, float]
    faellig: float | None = None
    seit: datetime | None = None  # das letzte Schreiben, das ``faellig`` gilt
    still: bool = False  # nach einem Befehl von ``wr_steuern``: ins Logbuch nur, wenn sie zu klein sind


def info_text(info: str | Callable[[str], str] | None, sp: str) -> str | None:
    """Der Zusatz eines ``_Abbruch`` in dieser Sprache."""
    return info(sp) if callable(info) else info


def neue_anlage() -> int:
    """Zufallszahl für ``CONF_WR_ANLAGE``. Mehr als 63 Bit könnte Home Assistant nicht in die Speicher-Datei schreiben."""
    return random.randrange(1, 2**31)


class MitSpeicher:
    """Was die Gerätetests von Kostal und SMA gemeinsam haben: Start und Abbruch, welcher Teil läuft, dessen Texte, und die
    Ergebnisse im Speicher (``testspeicher``). Kein Fehler beim Speichern stört den Lauf."""

    KERNE: tuple[Any, Any]  # Plan, Urteile und Texte von Teil 1 und Teil 2 (ohne HA)
    Abbruch = _Abbruch
    FEHLT = {"ui": ("UI-Version fehlt im Dialog", "UI version is missing in the dialog"),
             "modell": ("Modell nicht lesbar", "model not readable"),
             "firmware": ("Firmware nicht lesbar", "firmware not readable"),
             "anlage": ("Kennung der Anlage fehlt", "system ID is missing")}
    FRIST: tuple[str, str]  # wie die Zeit heißt, nach der der Wechselrichter von selbst zurückfällt
    VON_HAND: tuple[str, str]  # was man sonst am Wechselrichter von Hand zurückstellt
    ZEIT_BEFUNDE: tuple[str, ...] = ()  # Befunde, deren Zeit auch sagt, wie lange ein Befehl weiter gilt
    # Was am Wechselrichter gilt, wenn ein Lauf dort vielleicht einen Befehl zurücklässt (``_faellt_zurueck``)
    BLEIBT = {
        True: ("Der Wechselrichter fällt nach seiner {frist} von selbst zurück, das ist gemessen: nur abwarten.",
               "The inverter falls back on its own after its {frist}, this has been measured: just wait."),
        None: ("Der Wechselrichter sollte nach seiner {frist} von selbst zurückfallen, gemessen ist das nicht: danach "
               "nachsehen, ob der Akku wieder selbst regelt. Tut er es nicht, {hand} am Wechselrichter von Hand "
               "zurückstellen.",
               "The inverter should fall back on its own after its {frist}, but this has not been measured: check "
               "afterwards whether the battery regulates itself again. If it does not, reset {hand} on the inverter by "
               "hand."),
        False: ("Der Wechselrichter fällt nicht von selbst zurück. Stelle {hand} am Wechselrichter von Hand zurück.",
                "The inverter does not fall back on its own. Reset {hand} on the inverter by hand."),
    }
    WARTEN = {  # Gründe mit Uhrzeit, ab der ein neuer Lauf starten darf
        "noch_im_nachlauf": ("am Wechselrichter gilt vielleicht noch ein Befehl des letzten Laufs: ab {uhr} Uhr neu starten",
                             "a command of the last run may still be in effect on the inverter: start again from {uhr}"),
        "steht_noch": ("der Akku steht nach dem letzten Lauf noch still, bis der Wechselrichter wieder selbst regelt: ab "
                       "{uhr} Uhr neu starten",
                       "the battery still stands still after the last run until the inverter regulates itself again: start "
                       "again from {uhr}"),
    }
    WARTEN_HAND = {  # dieselben, wenn gemessen ist, dass er nicht von selbst zurückfällt: Abwarten allein hilft dann nicht
        "noch_im_nachlauf": ("am Wechselrichter gilt vielleicht noch ein Befehl des letzten Laufs, und er fällt nicht von "
                             "selbst zurück: {hand} dort von Hand zurückstellen, dann ab {uhr} Uhr neu starten",
                             "a command of the last run may still be in effect on the inverter, and it does not fall back "
                             "on its own: reset {hand} there by hand, then start again from {uhr}"),
        "steht_noch": ("der Akku steht nach dem letzten Lauf noch still, und der Wechselrichter fällt nicht von selbst "
                       "zurück: {hand} dort von Hand zurückstellen, dann ab {uhr} Uhr neu starten",
                       "the battery still stands still after the last run, and the inverter does not fall back on its own: "
                       "reset {hand} there by hand, then start again from {uhr}"),
    }
    NICHTS_ANGENOMMEN = ("Der Wechselrichter hat keinen Wert angenommen: Von diesem Lauf gilt dort nichts.",
                         "The inverter accepted none of the values: nothing from this run is in effect there.")

    teil = 1  # der Teil, der läuft oder zuletzt lief
    gespeichert: str | None = None  # wie ``Testspeicher.uebernehmen``; None = noch nichts versucht
    _gruende_teil = 1  # der Teil, zu dem ``gruende`` gehört: Ein abgelehnter Start ändert ``teil`` nicht
    _speicher: Any = None
    _rahmen: TE.Rahmen | None = None
    _start: asyncio.Future | None = None  # vom Knopfdruck, bis der Lauf angelegt oder abgelehnt ist
    _task: asyncio.Task | None = None
    _abbruch: str | None = None  # Grund, sobald jemand abbricht
    _entladen = False
    zurueckgestellt: datetime | None = None  # wann „Grenzen zurückstellen“ zuletzt schrieb (nur Kostal; fragt WrSteuern)
    _frei_ab: datetime | None = None  # ab dann darf nach einem Grund aus ``WARTEN`` wieder einer starten
    _hand = False  # … und davor hilft nur Zurückstellen von Hand
    _gesendet_zeit = 0.0  # das letzte Mal, dass ein Wert ankam oder vielleicht ankam (loop.time)
    _messung_zeit = 0.0  # letzte Messung der Akku-Leistung (loop.time)
    _hielt_s = 0.0  # so lange nach dem letzten Schreiben lag der Akku in diesem Lauf noch beim Befehl
    _steht: dict[int, set[float]]  # Register → was dieser Lauf dort vielleicht hinterließ (fehlt: jeder Wert abgelehnt)

    # ---- Start und Abbruch -------------------------------------------------------------------------------------------

    @property
    def laeuft(self) -> bool:
        """Auch schon, solange 2.0 nach dem Knopfdruck erst liest: Takt und Probe lassen die Verbindung dann in Ruhe, und
        „Alles zurücksetzen“ findet den Lauf."""
        return self._start is not None or (self._task is not None and not self._task.done())

    async def async_starten(self, teil: int = 1) -> list[str]:
        """Prüft die Vorbedingungen und startet Teil 1 oder 2. → Gründe, warum nicht (leer = gestartet)."""
        if gruende := self._besetzt():
            return gruende
        if gruende := self._gilt_noch():
            self.gruende, self._gruende_teil = gruende, teil
            self._melden()
            return list(gruende)
        return await self._allein(self._starten(teil))

    def _besetzt(self) -> list[str]:
        """Grund, warum gerade niemand anderes an den Wechselrichter darf (leer = frei)."""
        if self.laeuft:
            return ["laeuft_schon"]
        if self._entladen:
            return ["neuladen"]
        if getattr(getattr(self.wr, "steuern", None), "laeuft", False) is True:  # umgekehrt fragt WrSteuern.async_modus
            return ["wird_gesteuert"]
        return []

    async def _allein(self, fn: Coroutine[Any, Any, list[str]]) -> list[str]:
        """Bis ``fn`` fertig ist, gilt der Gerätetest als laufend (``laeuft``)."""
        self._abbruch = None
        start = self._start = self.hass.loop.create_future()
        try:
            return await fn
        finally:
            self._start = None
            start.set_result(None)

    def _aufhoeren(self, grund: str) -> None:
        if self._start is not None:  # liest noch: ``_starten`` fragt danach selbst, ob es noch darf
            self._abbruch = self._abbruch or grund
        elif self.laeuft and self.zustand == KG.LAEUFT and self._abbruch is None:  # sonst läuft schon der Rückweg
            self._abbruch = grund
            self._task.cancel()

    async def async_abbrechen(self, grund: str = "knopf") -> None:
        """Sofort aufhören (der Lauf schreibt danach höchstens einmal den Rückweg). Wartet, bis der Lauf zu Ende ist."""
        if not self.laeuft:
            return
        self._aufhoeren(grund)
        await asyncio.wait([self._start or self._task], timeout=60)

    @callback
    def async_start(self) -> None:
        """Nach der ersten Lese-Probe: Was hat der Gerätetest vor dem Neuladen noch vorgehabt? (nur Kostal)"""

    @callback
    def async_stop(self) -> None:
        """2.0 wird entladen: abbrechen; den Rückweg schreibt der Lauf noch (eigene Verbindung, ohne Entitäten)."""
        self._entladen = True
        self._aufhoeren("neuladen")

    async def _zu_ende(self, rueckweg: Coroutine[Any, Any, _T]) -> _T:
        """Den Rückweg schreiben, egal wie oft noch jemand abbricht: Beim Entladen bricht Home Assistant alle Aufgaben des
        Eintrags von sich aus noch einmal ab. Wie lange er dauern kann, begrenzt die Verbindung selbst."""
        aufgabe = asyncio.ensure_future(rueckweg)
        while not aufgabe.done():
            try:
                await asyncio.wait([aufgabe])
            except asyncio.CancelledError:
                if (task := asyncio.current_task()) is not None and hasattr(task, "uncancel"):
                    task.uncancel()
        return aufgabe.result()

    # ---- Was am Wechselrichter noch gilt -----------------------------------------------------------------------------

    @property
    def frist_s(self) -> float:
        """Nach so vielen Sekunden ohne Schreiben sollte der Wechselrichter von selbst zurückfallen (aus dem Dialog)."""
        raise NotImplementedError

    def _was_gilt(self) -> list[tuple[str, ...]]:
        """Was von diesem Lauf am Wechselrichter noch gelten kann. Je Möglichkeit die Befehle (und Befunde), deren Rückfall
        auch für sie zählt; leer, wenn ihr Rückfall nie gemessen wird."""
        raise NotImplementedError

    def _gesendet(self, register: int, wert: float, angenommen: bool | None) -> None:
        """Merken, was jetzt in ``register`` stehen kann. ``angenommen`` None: keine Antwort, also vielleicht."""
        if angenommen:
            self._steht[register] = {wert}
        elif angenommen is None:
            self._steht[register] = {*self._steht.get(register, ()), wert}
        if angenommen is not False:
            self._gesendet_zeit = self.hass.loop.time()

    @staticmethod
    def _vielleicht(a: Ausnahme) -> bool | None:
        """``angenommen`` für ``_gesendet`` nach einer Modbus-Ausnahme."""
        return None if a.code in _OFFEN_GEBLIEBEN else False

    def _nachlauf(self) -> dict[Any, tuple[float, str, bool]]:
        """Wechselrichter → bis wann (loop.time), warum, und ob nur Zurückstellen von Hand hilft. In ``hass.data``, weil es
        das Neuladen von 2.0 überdauern muss."""
        return getattr(self.hass, "data", {}).setdefault(NACHLAUF, {})  # einfache Testaufbauten haben kein ``data``

    def _gilt_noch(self) -> list[str]:
        """Grund, warum noch kein neuer Lauf starten darf (leer = er darf)."""
        bis, grund, self._hand = self._nachlauf().get(self.wr.ziel, (0.0, "", False))
        if (rest := bis - self.hass.loop.time()) <= 0:
            return []
        self._frei_ab = dt_util.now() + timedelta(seconds=rest + 59)  # angezeigt wird die Minute, also auf die nächste
        return [grund]

    def _nach_dem_lesen(self, gruende: list[str]) -> list[str]:
        """Gleich vor dem Lauf noch einmal: Hat inzwischen jemand abgebrochen, oder hat ein früherer Lauf erst jetzt
        aufgehört und stellt gerade zurück? → die Gründe, die gelten"""
        return [self._abbruch] if self._abbruch is not None else gruende or self._gilt_noch()

    def _nachlauf_vormerken(self) -> None:
        """Schon vor dem Rückweg: Nach dem Neuladen gibt es gleich einen neuen Gerätetest. Rechnet nichts aus, damit den
        Rückweg nichts aufhält; ``_nachlauf_merken`` kommt danach."""
        self._nachlauf()[self.wr.ziel] = (self.hass.loop.time() + self.frist_s + KG.NACHLAUF_S, "noch_im_nachlauf", False)

    def _nachlauf_merken(self, grund: str | None, seit: float | None = None, hand: bool | None = None) -> None:
        """Gilt am Wechselrichter vielleicht noch ein Befehl dieses Laufs, oder steht der Akku seinetwegen still (``grund``
        aus ``WARTEN``)? Dann startet so lange kein neuer: Der hielte den Rest für die Werte von vorher. ``seit``:
        ``loop.time()`` des letzten Schreibens, sonst jetzt; ``hand``: Er fällt nicht von selbst zurück."""
        if grund is not None:
            seit = self.hass.loop.time() if seit is None else seit
            hand = self._faellt_zurueck() is False if hand is None else hand
            self._nachlauf()[self.wr.ziel] = (seit + max(self.frist_s, self._gemessen_s()) + KG.NACHLAUF_S, grund, hand)
        else:
            self._nachlauf().pop(self.wr.ziel, None)

    def _gemessen_s(self) -> float:
        """Die längste Zeit, nach der dieser Wechselrichter je von selbst zurückfiel: gespeichert oder aus diesem Lauf. Der
        Wert im Dialog kann kürzer sein."""
        lauf = self.kern.ergebnisse(self.protokoll, self.vorher)
        zeiten = [x.zeit_s for x in (*lauf.rueckfaelle, *(b for b in lauf.befunde if b.name in self.ZEIT_BEFUNDE))]
        if (speicher := self._speicher or getattr(self.wr, "speicher", None)) is not None:
            zeiten.append(TE.laengste_zeit(speicher.daten, self.wr.typ, (*TE.BEFEHLE, *self.ZEIT_BEFUNDE)))
        return float(max((z for z in zeiten if z is not None), default=0))

    def _faellt_zurueck(self, gilt: list[tuple[str, ...]] | None = None) -> bool | None:
        """Fällt der Wechselrichter von selbst zurück? None = nicht gemessen. Dieser Lauf zählt vor dem, was gespeichert ist.
        Ein Nein genügt, gleich aus welchem Befehl, auch eins, das dieser Lauf eben sah: Der Akku lag noch beim Befehl, als
        er nach jeder gemessenen Zeit und nach der aus dem Dialog (vielleicht ist sie inzwischen länger) längst hätte
        zurückfallen müssen. Ein Ja zählt nur aus dem, was dort noch gelten kann (``gilt``, sonst ``_was_gilt``): Mancher
        fällt aus einer Sperre zurück und aus dem Laden nicht."""
        gemessen_s = self._gemessen_s()
        if gemessen_s > 0 and self._hielt_s > max(self.frist_s, gemessen_s):
            return False
        gemessen: dict[str, str | None] = {"A3": self._befund("A3")}
        if self._speicher is not None and self._rahmen is not None:
            gemessen.update({b: TE.rueckfall_urteil(self._speicher.daten, self._rahmen, b) for b in TE.BEFEHLE})
        lauf = self.kern.ergebnisse(self.protokoll, self.vorher)
        gemessen.update({r.befehl: r.urteil for r in lauf.rueckfaelle if r.urteil != TE.NICHT_GEMESSEN})
        if {TE.FAELLT_NICHT_ZURUECK, "haelt"} & set(gemessen.values()):
            return False
        ja = {b for b, urteil in gemessen.items() if urteil in (TE.FAELLT_ZURUECK, "regelt_selbst")}
        gilt = self._was_gilt() if gilt is None else gilt
        return True if gilt and all(ja & set(g) for g in gilt) else None

    def _haelt_beim_abbruch(self, w: float | None, soll: Iterable[float], tol: float) -> None:
        """Vor dem Rückweg: Lag der Akku bei der letzten Messung (``w``) noch beim Befehl (``soll``, einer davon genügt)? Die
        Uhr allein sagt das nicht, er könnte eben zurückgefallen sein. Wo er im Vorlauf schon lag, zählt es nicht."""
        sonst = self.vorher.get("akku_w_vorlauf")
        if w is not None and sonst is not None and any(abs(w - s) <= tol and abs(sonst - s) > KG.NAH_W for s in soll):
            self._hielt_s = max(self._hielt_s, self._messung_zeit - self._gesendet_zeit)

    def _befund(self, name: str) -> str | None:
        """Was dieser Lauf dazu gemessen hat, sonst das Gespeicherte."""
        for b in self.kern.ergebnisse(self.protokoll, self.vorher).befunde:
            if b.name == name and b.code != TE.NICHT_PRUEFBAR:
                return b.code
        if self._speicher is None or self._rahmen is None:
            return None
        return TE.befund(self._speicher.daten, self._rahmen, name)

    def _bleibt_text(self, faellt: bool | None) -> str:
        """``faellt``: was ``_faellt_zurueck`` sagt."""
        sp = self._sprache()
        return sprachen.satz(self.BLEIBT[faellt], __name__, sp).format(
            frist=self._frist_text(genannt=faellt is True), hand=sprachen.satz(self.VON_HAND, __name__, sp))

    def _frist_text(self, genannt: bool = True) -> str:
        """„Wartezeit (180 s)“ aus dem Dialog, oder „Wartezeit (gemessen 189 s)“, wenn er schon einmal länger brauchte.
        ``genannt`` False: ohne „gemessen“, wenn der Satz sagt, dass es für diesen Befehl nicht gemessen ist."""
        sp, gemessen_s = self._sprache(), self._gemessen_s()
        wort = sprachen.satz(("gemessen ", "measured "), __name__, sp) if genannt and gemessen_s > self.frist_s else ""
        return f"{sprachen.satz(self.FRIST, __name__, sp)} ({wort}{max(self.frist_s, gemessen_s):.0f} s)"

    def _nichts_text(self) -> str:
        return sprachen.satz(self.NICHTS_ANGENOMMEN, __name__, self._sprache())

    def _sprache(self) -> str:
        """Für Logbuch und Attribute. Nur das Protokoll und die Diagnose bleiben Deutsch oder Englisch (``logsprache``):
        Die liest im Forum auch jemand, der die Sprache nicht kann."""
        return sprachen.sprache(self.hass.config.language)

    # ---- Teil und Speicher -------------------------------------------------------------------------------------------

    @property
    def kern(self) -> Any:
        return self.KERNE[self.teil - 1]

    @property
    def hoechstens_w(self) -> float:
        """Mehr erzwingt dieser Lauf nie."""
        return max(self.KERNE[1].HOCH_W) if self.teil == 2 and self.hoch else self.KERNE[0].LEISTUNG_W

    def _nachgeprueft(self, e: dict[str, Any]) -> None:
        """Ein späterer Schritt hat das Urteil in ``e`` geändert: Auch das steht im Logbuch."""
        sp = self._sprache()
        schritt = sprachen.zitat(self.text(e["schritt"], sp), sp)
        t = f"{schritt} {self.text('nachgeprueft', sp)}: {self.text(e['ergebnis'], sp)}"
        if e.get("grund"):
            t += f" ({self.text(e['grund'], sp)})"
        self._log(t + T2.gemessen_text(e, self.text, sp))
        self._melden()

    def text(self, code: str, sp: str | bool, teil: int | None = None) -> str:
        if code in self.WARTEN and self._frei_ab is not None:
            return sprachen.satz(self.WARTEN_HAND[code] if self._hand else self.WARTEN[code], __name__, sp).format(
                uhr=f"{self._frei_ab:%H:%M}", hand=sprachen.satz(self.VON_HAND, __name__, sp))
        return self.KERNE[(teil or self.teil) - 1].text(code, sp)

    def _speicher_holen(self) -> None:
        """Vor dem Lauf: Speicher und Rahmen festhalten. Erst am Ende geholt, wäre es vielleicht schon der einer neu
        angelegten Integration, oder der Rahmen eines anderen Wechselrichters."""
        self.gespeichert = self._speicher = self._rahmen = None
        if (speicher := getattr(self.wr, "speicher", None)) is None:
            return
        if self.entry.options.get(CONF_WR_ANLAGE) is None:  # eingerichtet, bevor es sie gab; lädt nicht neu
            try:
                self.hass.config_entries.async_update_entry(
                    self.entry, options={**self.entry.options, CONF_WR_ANLAGE: neue_anlage()})
            except Exception as e:  # noqa: BLE001 – dann fehlt sie im Rahmen, der Test läuft trotzdem
                _LOGGER.warning("Gerätetest: keine Kennung der Anlage gespeichert (%s)", type(e).__name__)
        self._speicher, self._rahmen = speicher, self.wr.rahmen()

    def _speichern(self) -> None:
        """Am Ende jedes Laufs, genau einmal: was er belegt hat, in den Speicher."""
        if self._speicher is None or self._rahmen is None:
            return
        try:
            self.gespeichert = self._speicher.uebernehmen(
                self._rahmen, self.kern.ergebnisse(self.protokoll, self.vorher), dt_util.now())
            if self.gespeichert == "unvollstaendig":
                sp = self._sprache()
                fehlt = ", ".join(sprachen.satz(self.FEHLT[f], __name__, sp) for f in self._rahmen.fehlt())
                self._log(sprachen.satz(("Ergebnis nicht gespeichert: {fehlt}", "Result not saved: {fehlt}"),
                                        __name__, sp).format(fehlt=fehlt))
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Gerätetest: Ergebnis nicht gespeichert")

    def _ergebnisse(self) -> list[dict[str, Any]]:
        """Alles Gespeicherte für diesen Hersteller, auch aus früheren Läufen."""
        speicher = getattr(self.wr, "speicher", None)
        return TE.uebersicht(speicher.daten, self.wr.typ) if speicher is not None else []

    def attribute_speicher(self) -> dict[str, Any]:
        erg = self._ergebnisse()
        return {"teil": self.teil, "gespeichert": self.gespeichert, **({"ergebnisse": erg} if erg else {})}

    def diagnose(self) -> dict[str, Any]:
        speicher = getattr(self.wr, "speicher", None)
        rahmen = self.wr.rahmen() if speicher is not None else None
        a = self.attribute(sprachen.logsprache(self.hass.config.language))
        a.pop("ergebnisse", None)
        return {"zustand": self.zustand, "erlaubt": self.erlaubt, **a, "gespeicherte_ergebnisse": self._ergebnisse(),
                "rahmen_passt": rahmen is not None and TE.passt(speicher.daten, rahmen)}


def optionen(options: dict[str, Any]) -> tuple[bool, bool, int | None, int, bool, str | None]:
    """(erlaubt, Netzladen erlaubt, Wartezeit s oder None, Dauer je Schritt s, 1500/3000 W erlaubt, Version der Oberfläche)
    aus dem Dialog „Kostal-Gerätetest“."""
    erlaubt = bool(options.get(CONF_KT_ERLAUBT)) and bool(options.get(CONF_KT_BESTAETIGT))
    try:
        warte = int(options.get(CONF_KT_WARTEZEIT)) if options.get(CONF_KT_WARTEZEIT) not in (None, "") else None
    except (TypeError, ValueError):
        warte = None
    if warte is not None:
        warte = min(KG.WARTEZEIT_MAX_S, max(KG.WARTEZEIT_MIN_S, warte))
    try:
        schritt = int(options.get(CONF_KT_SCHRITT) or KG.SCHRITT_S)
    except (TypeError, ValueError):
        schritt = KG.SCHRITT_S
    schritt = min(KG.SCHRITT_MAX_S, max(KG.SCHRITT_MIN_S, schritt))
    return (erlaubt and warte is not None, bool(options.get(CONF_KT_NETZLADEN)), warte, schritt,
            bool(options.get(CONF_KT_HOCH)), str(options.get(CONF_KT_UI) or "").strip() or None)


class Geraetetest(MitSpeicher):
    """Ein Gerätetest je Eintrag; ``wr`` ist der ``WrLesen`` des Eintrags (Kostal)."""

    KERNE = (KG, K2)
    FRIST = ("Wartezeit", "timeout")
    VON_HAND = ("die Batteriesteuerung", "battery control")
    ZEIT_BEFUNDE = ("A1", "A3")
    # Nach „fertig“ in Teil 1, wenn der Lauf nicht zeigt, ob der letzte Befehl noch gilt
    NICHT_GEPRUEFT = ("Ob der Wechselrichter wieder selbst regelt, ist damit nicht geprüft. Zum Nachsehen mindestens 1 kW "
                      "Verbrauch einschalten und im Web-Portal auf die Akku-Leistung achten: Bleibt sie bei rund 500 W, die "
                      "Batteriesteuerung am Wechselrichter von Hand zurückstellen.",
                      "This does not show whether the inverter regulates itself again. To find out, switch on at least 1 kW "
                      "of consumption and watch the battery power in the web portal: if it stays at about 500 W, reset "
                      "battery control on the inverter by hand.")

    _NOCH = {"grenzen_warten": ("der letzte Befehl an den Kostal läuft noch aus: ab {uhr} Uhr noch einmal drücken",
                                "the last command to the Kostal is still running out: press again from {uhr}")}
    WARTEN, WARTEN_HAND = {**MitSpeicher.WARTEN, **_NOCH}, {**MitSpeicher.WARTEN_HAND, **_NOCH}
    INTERN_AB = ("Stell den Kostal erst ab {uhr} Uhr wieder auf intern, sonst bleiben seine Grenzen für extern vielleicht "
                 "auf 0 stehen.",
                 "Do not switch the Kostal back to internal control before {uhr}, otherwise its limits for external control may "
                 "stay at 0.")
    NACHGESEHEN = {  # was 1038 und 1040 zeigen, wenn die Wartezeit vorbei ist (``KG.grenzen_urteil``)
        KG.STEHEN: ("Grenzen geprüft: 1038 = {laden_w}, 1040 = {entladen_w}, beide sind wieder offen. Der Kostal darf "
                    "jetzt wieder auf intern.",
                    "Limits checked: 1038 = {laden_w}, 1040 = {entladen_w}, both are open again. The Kostal may now go back to "
                    "internal control."),
        KG.KLEIN: ("Grenzen geprüft: 1038 = {laden_w}, 1040 = {entladen_w}. Das ist zu wenig, so lädt oder entlädt der "
                   "Akku auf extern kaum oder gar nicht. Lass den Kostal auf extern und drücke „Kostal-Grenzen "
                   "zurückstellen“. Hilft das nicht, stell ihn auf intern und melde es bitte.",
                   "Limits checked: 1038 = {laden_w}, 1040 = {entladen_w}. That is too low: with external control the battery "
                   "hardly charges or discharges, or not at all. Leave the Kostal on external control and press “Reset Kostal "
                   "limits”. If that does not help, switch it to internal control and please report it."),
        KG.NICHT_EXTERN: ("Grenzen nicht geprüft: Der Kostal steht nicht mehr auf „Extern über Protokoll (Modbus TCP)“. "
                          "Lädt oder entlädt der Akku nicht, wenn du ihn wieder darauf stellst, drücke „Kostal-Grenzen "
                          "zurückstellen“.",
                          "Limits not checked: the Kostal is no longer set to “External via protocol (Modbus TCP)”. If the "
                          "battery does not charge or discharge when you set it back to that, press “Reset Kostal limits”."),
        KG.NICHT_LESBAR: ("Grenzen nicht geprüft: Der Kostal hat nicht geantwortet, oder 1038, 1040 und 1080 waren nicht "
                          "lesbar. Die Wartezeit ist vorbei, er darf wieder auf intern.",
                          "Limits not checked: the Kostal did not answer, or 1038, 1040 and 1080 could not be read. The timeout "
                          "is over, it may go back to internal control."),
    }

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> None:
        self.hass, self.entry, self.wr = hass, entry, wr
        (self.erlaubt, self.netzladen, self.wartezeit_s, self.schritt_s, self.hoch,
         self.ui) = optionen(dict(entry.options))
        self.grenzen: dict[str, Any] = {}  # für den Sensor: ab wann „Intern“, und was beim Nachsehen herauskam
        self._nachsehen_task: asyncio.Task | None = None
        self.zustand = KG.BEREIT
        self.schritt: str | None = None
        self.schritt_nr = 0
        self.schritt_ende: datetime | None = None
        self.gruende: list[str] = []
        self.protokoll: list[dict[str, Any]] = []
        self.vorher: dict[str, Any] = {}
        self.start: datetime | None = None
        self.ende: datetime | None = None
        self.anfragen = 0  # Schreib-Anfragen seit dem letzten Start, mit denen von „Grenzen zurückstellen“ danach
        self._abweichend: dict[int, float | None] = {}  # 1038/1040 zurückgelesen ≠ geschrieben (im laufenden Schritt)
        self._gelesen: dict[int, list[float | None]] = {}  # alles Zurückgelesene im laufenden Schritt (Z-091)
        self._saetze = 0  # Runden, in denen alles Verlangte geschrieben wurde …
        self._satz_zeit = 0.0  # … die letzte um diese Zeit (loop.time)
        self._steht = {}
        self.rueckweg_ab: int | None = None  # ``_saetze``, als der Lauf seinen Rückweg selbst zu schreiben begann
        self._hoerer: list[Callable[[], None]] = []
        self._log_eid: str | None = None

    # ---- Zustand -----------------------------------------------------------------------------------------------------

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(cb)
        return lambda: self._hoerer.remove(cb) if cb in self._hoerer else None

    def sensor(self, entity_id: str | None) -> None:
        self._log_eid = entity_id

    def _melden(self) -> None:
        for cb in list(self._hoerer):
            cb()

    def _log(self, text: str) -> None:
        name = sprachen.satz(("Kostal-Gerätetest", "Kostal device test"), __name__, self._sprache())
        async_log_entry(self.hass, name, text, DOMAIN, self._log_eid)

    def attribute(self, sp: str | None = None) -> dict[str, Any]:
        sp = sp or self._sprache()
        return {"schritt": self.schritt, "schritt_nr": self.schritt_nr, "schritte": len(self.kern.SCHRITTE),
                "schritt_ende": self.schritt_ende.isoformat(timespec="seconds") if self.schritt_ende else None,
                "gruende": list(self.gruende),
                "gruende_text": [self.text(g, sp, self._gruende_teil) for g in self.gruende],
                "start": self.start.isoformat(timespec="seconds") if self.start else None,
                "ende": self.ende.isoformat(timespec="seconds") if self.ende else None,
                "wartezeit_s": self.wartezeit_s, "schritt_s": self.schritt_s, "netzladen_erlaubt": self.netzladen,
                "leistung_w": KG.LEISTUNG_W, "hoch_erlaubt": self.hoch, "vorher": dict(self.vorher),
                "schreib_anfragen": self.anfragen, **self.attribute_speicher(),
                **({"grenzen": dict(self.grenzen)} if self.grenzen else {}),
                "protokoll": [dict(p) for p in self.protokoll]}

    # ---- Start und Abbruch -------------------------------------------------------------------------------------------

    @property
    def frist_s(self) -> float:
        return float(self.wartezeit_s or 0)

    def _was_gilt(self) -> list[tuple[str, ...]]:
        """Laden, Entladen und Halten (A3) sind ein Register. Den Rückfall aus einer Grenze misst kein Teil."""
        offen = KG.rueckweg(self.vorher)
        grenze = any(w != offen[r] for r in (LADE_MAX, ENTLADE_MAX) for w in self._steht.get(r, ()))
        return [*([(TE.NETZLADEN, TE.ENTLADEN, "A3")] if SOLLWERT in self._steht else []), *([()] if grenze else [])]

    def _aktiv(self) -> list[str]:
        """Funktionen der Akku-Steuerung auf „Aktiv“ (dann startet bzw. läuft der Test nicht)."""
        return FK.aktive(self.entry.runtime_data)

    async def _verbindung_lesen(self, namen: tuple[str, ...]) -> tuple[dict[str, Any], list[str], str | None]:
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            return await kostal_lesen.lesen(host, port, geraet, namen, self.wr.art.dekoder)

    async def _starten(self, teil: int) -> list[str]:
        kostal = bool(self.wr is not None and self.wr.ist(WR_TYP_KOSTAL))
        if not kostal:
            gruende = ["nicht_kostal"]
        elif not self.erlaubt:
            gruende = ["nicht_erlaubt"]
        else:
            alter = (dt_util.now() - self.wr.probe_zeit).total_seconds() if self.wr.probe_zeit else None
            aktiv = self._aktiv()
            if not self.wr.art.dekoder.geprueft:  # ohne bestätigte Wortfolge keine Float32 lesen (nie eine falsche Zahl)
                gruende = KG.vorbedingungen(kostal=True, erlaubt=True, laeuft=False, probe=self.wr.probe,
                                            probe_alter_s=alter, frisch={}, fehler=None, aktiv=aktiv)
                gruende = [g for g in gruende if g not in ("nicht_lesbar",)]
                if "probe_alt" not in gruende:  # ohne frische Probe ist die Wortfolge nur noch nicht geprüft
                    gruende.append("wortfolge")
                frisch = None
            else:
                try:
                    frisch, _fehlt, fehler = await self._verbindung_lesen(KG.VORHER)
                except _VERBINDUNG:
                    frisch, fehler = None, "keine_verbindung"
                gruende = KG.vorbedingungen(kostal=True, erlaubt=True, laeuft=False, probe=self.wr.probe,
                                            probe_alter_s=alter, frisch=frisch, fehler=fehler, aktiv=aktiv)
            if teil == 2:
                gruende = K2.vorbedingungen(gruende, netzladen=self.netzladen, ui=self.ui, soc=(frisch or {}).get("soc"),
                                            min_soc=(frisch or {}).get("min_soc"), wartezeit_s=self.wartezeit_s,
                                            schritt_s=self.schritt_s)
        gruende = self._nach_dem_lesen(gruende)
        self.gruende, self._gruende_teil = gruende, teil
        if gruende:
            self._melden()
            return gruende
        self._speicher_holen()
        self.teil = teil
        self.vorher = {**{k: frisch.get(k) for k in KG.VORHER}, "schritt_s": self.schritt_s}
        self.zustand, self.start, self.ende = KG.LAEUFT, dt_util.now(), None
        self.protokoll, self.anfragen, self.rueckweg_ab, self._steht, self._hielt_s = [], 0, None, {}, 0.0
        self._grenzen_merken(_Grenzen(KG.offen_von(self.vorher)))  # noch vor dem ersten Schreiben
        self._task = self.entry.async_create_background_task(self.hass, self._lauf(), f"{DOMAIN}_kostal_geraetetest")
        self._melden()
        return []

    # ---- Ablauf ------------------------------------------------------------------------------------------------------

    def _abcd(self) -> bool:
        return bool(self.wr.art.dekoder.abcd)

    async def _register_schreiben(self, s: Schreiber, reg: int, wert: float, abcd: bool) -> None:
        """Ein Register schreiben und merken, ob der Wert dort jetzt stehen kann."""
        self.anfragen += 1
        kam_an: bool | None = None  # keine Antwort
        try:
            await s.schreiben(reg, wert, abcd)
            kam_an = True
        except Ausnahme as a:
            kam_an = self._vielleicht(a)
            raise
        except ValueError:  # gar nicht gesendet
            kam_an = False
            raise
        finally:
            self._gesendet(reg, wert, kam_an)

    async def _runde(self, schreiben: dict[int, float], *, laden_max_w: float = SOLLWERT_MAX_W,
                     mit_sollwert: bool = False) -> dict[str, Any]:
        """Eine Verbindung: schreiben, zurücklesen, Ladestand und Akku-Leistung lesen. Abbruch über ``_Abbruch``.
        ``laden_max_w``: mehr schreibt diese Verbindung nie zum Laden; ``mit_sollwert``: 1034 auch lesen, wenn es nicht
        geschrieben wurde (``sollwert_w``, None = nicht lesbar)."""
        _t, host, port, geraet = self.wr.ziel
        abcd = self._abcd()
        zurueck: dict[int, float | None] = {}
        werte: dict[str, Any] = {}
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet, abstand_s=kostal_lesen.ABSTAND_S, laden_max_w=laden_max_w) as s:
                for reg, wert in schreiben.items():
                    if self._abbruch is not None:  # wie in ``_takt``
                        raise asyncio.CancelledError
                    try:
                        await self._register_schreiben(s, reg, wert, abcd)
                    except Ausnahme as a:
                        raise _Abbruch("schreiben_abgelehnt", f"{reg}: Modbus {a.code}", a.code) from a
                    except ValueError as v:  # kostal_schreiben.pruefen: nie mehr als erlaubt (der Plan prüft es vorher)
                        raise _Abbruch("fehler", f"{reg}: {v}") from v
                self._saetze, self._satz_zeit = self._saetze + 1, self.hass.loop.time()
                for reg, wert in schreiben.items():
                    zurueck[reg] = gelesen(await s.lesen(reg, 2), abcd)
                    self._gelesen.setdefault(reg, []).append(zurueck[reg])
                    if not KG.zurueck_ok(reg, wert, zurueck[reg]):
                        if KG.zurueck_streng(reg):
                            raise _Abbruch("zurueckgelesen", lambda sp, reg=reg, soll=wert: sprachen.satz(
                                ("{register} = {gelesen} statt {soll:.0f}", "{register} = {gelesen} instead of {soll:.0f}"),
                                __name__, sp).format(register=reg, gelesen=zurueck[reg], soll=soll))
                        self._abweichend[reg] = zurueck[reg]  # 1038/1040: notieren, 582 entscheidet
                if mit_sollwert:
                    try:
                        werte["sollwert_w"] = (zurueck[SOLLWERT] if SOLLWERT in zurueck
                                               else gelesen(await s.lesen(SOLLWERT, 2), abcd))
                    except Ausnahme:
                        werte["sollwert_w"] = None
                for name in ("soc", "akku_w"):
                    werte[name] = kostal_lesen.dekodieren(await s.lesen(kostal_lesen.REGISTER[name][0], 1),
                                                          kostal_lesen.REGISTER[name][1])
        werte["zurueck"] = {str(r): v for r, v in zurueck.items()}
        self._werte_uebernehmen(werte)
        return werte

    async def _messen(self, *, mit_sollwert: bool = False) -> dict[str, Any]:
        """Nur lesen (Vorlauf, Warten): Ladestand und Akku-Leistung, auf Wunsch auch 1034 (``sollwert_w``)."""
        werte, _fehlt, fehler = await self._verbindung_lesen(("soc", "akku_w", *(("sollwert_w",) if mit_sollwert else ())))
        if fehler is not None and not werte:
            raise OSError(fehler)
        self._werte_uebernehmen(werte)
        return werte

    def _werte_uebernehmen(self, werte: dict[str, Any]) -> None:
        for k in ("soc", "akku_w"):
            if k in werte:
                self.wr.werte[k] = werte[k]
        if "akku_w" in werte:
            self._messung_zeit = self.hass.loop.time()
        self.wr.zuletzt = dt_util.now()
        self.wr._melden()

    async def _takt(self, fn: Callable[[], Any], dauer_s: float, schritt: str | None,
                    messungen: list[tuple[float, float | None]], *, soc_grenzen: tuple[float, float] | None = None,
                    zu_hoch: Callable[[float | None], bool] | None = None,
                    genug: Callable[[], bool] | None = None) -> None:
        """``fn`` alle ``NACHSCHREIBEN_S`` Sekunden, ``dauer_s`` lang (früher zu Ende, wenn ``genug``). Prüft je Runde die
        Abbruch-Gründe, dazu, wenn angegeben: Ladestand außerhalb ``soc_grenzen``, zweimal hintereinander ``zu_hoch``. Eine
        einzelne Modbus-Ausnahme beim Lesen zählt wie ein fehlender Messwert (beim Schreiben bricht ``_runde`` ab)."""
        t0 = self.hass.loop.time()
        fehler_hinterher = hoch = 0
        while (jetzt := self.hass.loop.time() - t0) < dauer_s:
            code: int | None = None
            try:
                w = await fn()
            except _VERBINDUNG as e:
                w, code = {}, e.code if isinstance(e, Ausnahme) else None
            if self._abbruch is not None:  # Python vor 3.12 verschluckt den Abbruch, wenn gerade eine Antwort kommt
                raise asyncio.CancelledError
            if w.get("akku_w") is None or (soc_grenzen is not None and w.get("soc") is None):
                fehler_hinterher += 1
                if fehler_hinterher >= 2:
                    raise _Abbruch("lesefehler", None if code is None else f"Modbus {code}", code)
            else:
                fehler_hinterher = 0
            soc, akku_w = w.get("soc"), w.get("akku_w")
            g = KG.abbrechen_wegen(soc)
            if soc_grenzen is not None and soc is not None and not soc_grenzen[0] <= soc <= soc_grenzen[1]:
                g = "ladestand_abbruch"
            if g is not None:
                raise _Abbruch(g, f"{soc} %")
            if self._aktiv():
                raise _Abbruch("aktiv")
            messungen.append((jetzt, akku_w))
            if akku_w is not None:  # eine Messung, die fehlt, entwarnt nicht
                hoch = hoch + 1 if zu_hoch is not None and zu_hoch(akku_w) else 0
            if hoch >= 2:
                raise _Abbruch("leistung_zu_hoch", f"{akku_w:.0f} W")
            if genug is not None and genug():
                return
            rest = KG.NACHSCHREIBEN_S - ((self.hass.loop.time() - t0) - jetzt)
            await asyncio.sleep(max(0.0, min(rest, dauer_s - (self.hass.loop.time() - t0))))

    def _schritt_beginn(self, nr: int, name: str, dauer_s: float) -> None:
        self.schritt, self.schritt_nr = name, nr
        self.schritt_ende = dt_util.now() + timedelta(seconds=dauer_s)
        self._melden()

    def _ankuendigen(self, name: str, schreiben: dict[int, float], zusatz: str = "") -> None:
        sp = self._sprache()
        self._log(f"{self.schritt_nr}/{len(self.kern.SCHRITTE)} {sprachen.zitat(self.text(name, sp), sp)}: " + ", ".join(
            f"{r} = {w:.0f} W" for r, w in schreiben.items()) + zusatz)

    def _eintrag(self, name: str, ergebnis: str, grund: str | None, **mehr: Any) -> None:
        self._eintragen({"schritt": name, "ergebnis": ergebnis, "grund": grund,
                         "zeit": dt_util.now().isoformat(timespec="seconds"), **mehr})

    def _eintragen(self, e: dict[str, Any]) -> None:
        """Einen fertigen Eintrag ins Protokoll und ins Logbuch."""
        sp = self._sprache()
        self.protokoll.append(e)
        schritt = sprachen.zitat(self.text(e["schritt"], sp), sp)
        t = f"{self.schritt_nr}/{len(self.kern.SCHRITTE)} {schritt}: {self.text(e['ergebnis'], sp)}"
        if e.get("grund"):
            t += f" ({self.text(e['grund'], sp)})"
        if e.get("mittel_w") is not None:
            t += sprachen.satz((", Akku {akku_w:.0f} W", ", battery {akku_w:.0f} W"), __name__, sp).format(
                akku_w=e["mittel_w"])
        t += T2.gemessen_text(e, self.text, sp)
        for r, v in (e.get("zurueck_abweichend") or {}).items():
            t += f"; {r} {KG.text('zurueck_abweichend', sp)} {v if v is None else f'{v:.0f}'}"
        if e.get("zurueck_gelesen"):
            t += f"; {KG.text('zurueck_gelesen', sp)} {KG.gelesen_text(e['zurueck_gelesen'])}"
        self._log(t)
        self._melden()

    def _nachpruefen(self, mitten: dict[str, float]) -> None:
        """Ein „folgt“ zurücknehmen, wenn der Akku nach dem Freigeben auch nicht lud bzw. entlud (Z-094)."""
        eintraege = {e["schritt"]: e for e in self.protokoll}
        for name, grund in KG.nachpruefen({k: e["ergebnis"] for k, e in eintraege.items()}, mitten):
            eintraege[name].update(ergebnis=KG.NICHT_PRUEFBAR, grund=grund, zuerst=KG.FOLGT)
            self._nachgeprueft(eintraege[name])

    def _zurueckgelesen(self) -> dict[str, Any]:
        """Fürs Protokoll: was die Register im laufenden Schritt beim Zurücklesen zeigten."""
        return {**({"zurueck_abweichend": {str(r): v for r, v in self._abweichend.items()}} if self._abweichend else {}),
                **({"zurueck_gelesen": KG.gelesen_bereich(self._gelesen)} if self._gelesen else {})}

    async def _lauf(self) -> None:
        sp = self._sprache()
        try:
            self._log(sprachen.satz(
                ("startet: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {schritt_s} s, höchstens {max_w:.0f} W, "
                 "Wartezeit {warte_s} s",
                 "starts: battery control stays on “Observe only”, {schritt_s} s per step, at most {max_w:.0f} W, timeout "
                 "{warte_s} s") if self.teil == 1 else
                ("startet Teil 2: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {schritt_s} s, höchstens "
                 "{max_w:.0f} W, Wartezeit {warte_s} s",
                 "starts part 2: battery control stays on “Observe only”, {schritt_s} s per step, at most {max_w:.0f} W, "
                 "timeout {warte_s} s"),
                __name__, sp).format(schritt_s=self.schritt_s, max_w=self.hoechstens_w, warte_s=self.wartezeit_s))
            vorlauf: list[tuple[float, float | None]] = []
            self._schritt_beginn(0, "vorlauf", KG.VORLAUF_S)
            await self._takt(self._messen, KG.VORLAUF_S, None, vorlauf)
            self.vorher["akku_w_vorlauf"] = KG._mitte([w for _t, w in vorlauf if w is not None])
            await (T2.kostal(self) if self.teil == 2 else self._teil1())
            self.zustand = KG.FERTIG
            self._log(". ".join((sprachen.satz(("fertig", "finished"), __name__, sp), *self._nachsehen_planen())))
        except asyncio.CancelledError:
            if (task := asyncio.current_task()) is not None and hasattr(task, "uncancel"):
                task.uncancel()  # den Rückweg noch schreiben dürfen (eigene, abgeschirmte Aufgabe)
            await self._abbrechen(self._abbruch or "neuladen", None)
            raise
        except _Abbruch as a:
            await self._abbrechen(a.grund, a.info, a.ausnahme)
        except Exception as e:  # noqa: BLE001 – jeder Fehler: aufhören zu schreiben
            _LOGGER.exception("Kostal-Gerätetest")
            await self._abbrechen("fehler", type(e).__name__)
        finally:
            self.schritt_ende = None
            self.ende = dt_util.now()
            self._speichern()
            self._melden()

    async def _teil1(self) -> None:
        """Teil 1 nach dem Vorlauf."""
        sp = self._sprache()
        letzter_sollwert: float | None = None
        letzte_grenze: float | None = None
        vorher_w = self.vorher["akku_w_vorlauf"]
        plan = KG.plan(self.vorher, self.netzladen)
        mitten: dict[str, float] = {}  # Median je Schritt: was der Akku tut, wenn eine Richtung frei ist (Z-094)
        for nr, s in enumerate(plan, 1):
            if s.name == KG.ZURUECK:
                break
            self.schritt_nr = nr
            if s.ergebnis is not None:
                self.schritt = s.name
                self._eintrag(s.name, s.ergebnis, s.grund)
                continue
            self._schritt_beginn(nr, s.name, self.schritt_s)
            self._ankuendigen(s.name, s.schreiben)
            messungen: list[tuple[float, float | None]] = []
            self._abweichend = {}
            self._gelesen = {}
            await self._takt(lambda s=s: self._runde(s.schreiben), self.schritt_s, s.name, messungen)
            if SOLLWERT in s.schreiben:
                letzter_sollwert = s.schreiben[SOLLWERT]
            elif s.name == KG.GRENZEN:
                letzte_grenze = KG.LEISTUNG_W
            erg, grund, mitte = KG.urteil(s.name, vorher_w, KG.zweite_haelfte(messungen, self.schritt_s), mitten)
            if mitte is not None:
                mitten[s.name] = mitte
            self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.schreiben.items()},
                          vorher_w=vorher_w, mittel_w=mitte, messungen=len(messungen), verlauf_w=T2.verlauf(messungen),
                          **self._zurueckgelesen())
            self._nachpruefen(mitten)
        # Zurück auf automatisch: nichts mehr schreiben, Wartezeit + Nachlauf abwarten, dann messen
        nr = len(KG.SCHRITTE)
        warten = float(self.wartezeit_s or 0) + KG.NACHLAUF_S
        self._schritt_beginn(nr, KG.ZURUECK, warten + KG.MESSEN_S)
        self._log(f"{nr}/{nr} {sprachen.zitat(KG.text(KG.ZURUECK, sp), sp)}: " + sprachen.satz(
            ("nichts mehr schreiben, {dauer_s:.0f} s warten", "stop writing, wait {dauer_s:.0f} s"),
            __name__, sp).format(dauer_s=warten))
        await self._takt(self._messen, warten, KG.ZURUECK, [])
        ende: list[tuple[float, float | None]] = []
        await self._takt(self._messen, KG.MESSEN_S, KG.ZURUECK, ende)
        erg, grund, mitte = KG.urteil_zurueck(vorher_w, letzter_sollwert, [w for _t, w in ende if w is not None],
                                              letzte_grenze)
        self._eintrag(KG.ZURUECK, erg, grund, vorher_w=vorher_w, mittel_w=mitte, letzter_sollwert=letzter_sollwert)
        if letzter_sollwert is None and letzte_grenze is not None and await self._oeffnen():
            return  # am Kostal gilt nichts mehr von diesem Lauf
        if grund == "haelt_noch":
            self._nachlauf_merken("noch_im_nachlauf", hand=True)
            self._log(self._bleibt_text(False))
        elif erg == KG.NICHT_PRUEFBAR and grund != "losgelassen":  # der letzte Befehl gilt vielleicht noch
            self._nachlauf_merken("noch_im_nachlauf")
            self._log(sprachen.satz(self.NICHT_GEPRUEFT, __name__, sp))

    async def _oeffnen(self) -> bool:
        """Schrieb der Lauf nur Grenzen, stehen sie jetzt auf 500 W, und nichts sonst stellte sie zurück: einmal die von vorher,
        ohne Sollwert. → angenommen? Beim Schreiben selbst bricht niemand mehr ab, dazwischen schon."""
        satz = {r: w for r, w in KG.rueckweg(self.vorher).items() if r != SOLLWERT}
        for versuch in range(OEFFNEN_VERSUCHE):
            if versuch:
                await asyncio.sleep(KG.NACHSCHREIBEN_S)
            try:
                if await self._zu_ende(self._rueckweg(satz)):
                    return False
            except _VERBINDUNG:
                continue
            self.protokoll[-1]["rueckweg"] = {str(r): w for r, w in satz.items()}
            self._log(sprachen.satz(("einmal 1038/1040 wie vorher geschrieben, danach nichts mehr",
                                     "wrote 1038/1040 as before once, nothing after that"), __name__, self._sprache()))
            return True
        return False

    @property
    def rueckweg_da(self) -> bool:
        """Hat der Lauf seinen Rückweg schon selbst ganz geschrieben (``geraetetest_teil2``)?"""
        return self.rueckweg_ab is not None and self._saetze > self.rueckweg_ab

    async def _abbrechen(self, grund: str, info: str | Callable[[str], str] | None, ausnahme: int | None = None) -> None:
        """Ab hier nichts mehr schreiben außer einmal dem Rückweg (nur, wenn schon etwas geschrieben wurde). Steht er schon
        am Wechselrichter, auch den nicht: Sonst finge die Wartezeit von vorn an."""
        self.zustand = KG.ABBRUCH
        self.gruende, self._gruende_teil = [grund], self.teil
        eintrag = {"schritt": self.schritt, "ergebnis": KG.ABGEBROCHEN, "grund": grund,
                   "info": info_text(info, sprachen.logsprache(self.hass.config.language)),
                   "ausnahme": ausnahme, "zeit": dt_util.now().isoformat(timespec="seconds")}
        self._haelt_beim_abbruch(self.wr.werte.get("akku_w"), self._steht.get(SOLLWERT, ()), KG.TOL_W)
        rueck = None
        if schon_da := self.rueckweg_da:
            eintrag.update(rueckweg={str(r): w for r, w in KG.rueckweg(self.vorher).items()}, rueckweg_schon_da=True)
        elif self.anfragen and self.vorher.get("lade_max_w") is not None:
            rueck = KG.rueckweg(self.vorher)
            self._nachlauf_vormerken()
            try:
                abgelehnt = await self._zu_ende(self._rueckweg(rueck))
                eintrag["rueckweg"] = {str(r): w for r, w in rueck.items() if r not in abgelehnt}
                if abgelehnt:
                    eintrag["rueckweg_abgelehnt"] = [str(r) for r in abgelehnt]
            except (*_VERBINDUNG, asyncio.CancelledError) as e:
                eintrag["rueckweg_fehler"] = type(e).__name__
        kam_nicht_an = ("rueckweg_fehler" in eintrag or "rueckweg_abgelehnt" in eintrag
                        or (schon_da and grund == "zurueckgelesen"))  # angenommen, aber 1034 zeigt etwas anderes
        nichts = bool(rueck) and not self._steht  # er lehnte jeden Wert ab
        if nichts:
            self._nachlauf_merken(None)
        elif rueck or schon_da:  # kam er an, hält 1034 = 0 den Akku noch fest, außer wenn der Kostal dabei selbst regelt
            steht = None if self._befund("A2") == "regelt" else "steht_noch"
            self._nachlauf_merken("noch_im_nachlauf" if kam_nicht_an else steht, self._satz_zeit if schon_da else None)
        self.protokoll.append(eintrag)
        sp = self._sprache()
        t = sprachen.satz(("abgebrochen: ", "aborted: "), __name__, sp) + self.text(grund, sp)
        t += f" ({info_text(info, sp)})" if info else ""
        if schon_da:
            t += sprachen.satz((", der Rückweg war schon geschrieben, danach nichts mehr",
                                ", the way back had already been written, nothing after that"), __name__, sp)
        elif eintrag.get("rueckweg") and not eintrag.get("rueckweg_abgelehnt"):
            t += sprachen.satz((", einmal 1034 = 0, 1038/1040 wie vorher geschrieben, danach nichts mehr",
                                ", wrote 1034 = 0 and 1038/1040 as before once, nothing after that"), __name__, sp)
        elif eintrag.get("rueckweg"):
            t += sprachen.satz((", Rückweg einmal geschrieben: {ok}; abgelehnt: {nein} – danach nichts mehr",
                                ", way back written once: {ok}; refused: {nein} – nothing after that"), __name__, sp).format(
                                    ok=", ".join(eintrag["rueckweg"]), nein=", ".join(eintrag["rueckweg_abgelehnt"]))
        elif rueck:
            t += sprachen.satz((", Rückweg nicht ganz geschrieben", ", could not write the whole way back"), __name__, sp)
        plan = self._nachsehen_planen()
        if nichts:
            t += f". {self._nichts_text()}"
        elif rueck or schon_da:
            t += self._danach_text(kam_nicht_an) or ("." if plan else "")
        self._log(" ".join((t, *plan)))

    def _danach_text(self, kam_nicht_an: bool) -> str:
        """Was nach dem Abbruch am Kostal gilt: Auch 1034 = 0 bleibt, bis er zurückfällt, und so lange steht der Akku."""
        if (faellt := self._faellt_zurueck()) is False or kam_nicht_an:
            return f". {self._bleibt_text(faellt)}"
        if self._befund("A2") == "regelt":
            return ""
        return sprachen.satz(
            (". Der Akku steht jetzt bis zum Ende der {frist} still. Regelt er danach nicht wieder selbst, die "
             "Batteriesteuerung am Wechselrichter von Hand zurückstellen.",
             ". The battery now stands still until the {frist} ends. If it does not regulate itself again after that, reset "
             "battery control on the inverter by hand."), __name__, self._sprache()).format(frist=self._frist_text())

    async def _rueckweg(self, rueck: dict[int, float]) -> list[int]:
        """Einmal schreiben, je Register; lehnt der Kostal eins ab, die anderen trotzdem. → abgelehnte Register."""
        _t, host, port, geraet = self.wr.ziel
        abcd = self._abcd()
        abgelehnt: list[int] = []
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet, abstand_s=kostal_lesen.ABSTAND_S) as s:
                for reg, wert in rueck.items():
                    try:
                        await self._register_schreiben(s, reg, wert, abcd)
                    except (Ausnahme, ValueError):  # die anderen trotzdem
                        abgelehnt.append(reg)
        return abgelehnt

    # ---- Grenzen danach (Z-214) --------------------------------------------------------------------------------------

    def _grenzen_merken(self, g: _Grenzen) -> None:
        """Was vorher noch nachzusehen war, gilt nicht mehr: Ab jetzt schreibt wieder jemand."""
        if self._nachsehen_task is not None:
            self._nachsehen_task.cancel()
            self._nachsehen_task = None
        self.grenzen = {}
        self._gemerkte()[self.wr.ziel] = g

    def _gemerkte(self) -> dict[Any, _Grenzen]:
        """Wechselrichter → Grenzen. In ``hass.data`` wie ``_nachlauf``."""
        return getattr(self.hass, "data", {}).setdefault(GRENZEN, {})

    def _offen(self) -> tuple[float, float] | None:
        """Die Grenzen ohne Befehl (1038, 1040): aus dem letzten Lauf, der zu Ende ging, sonst die vor dem letzten Start. Nie
        eben gelesene: Die sind vielleicht schon zu."""
        speicher, g = getattr(self.wr, "speicher", None), self._gemerkte().get(self.wr.ziel)
        belegt = TE.offen(speicher.daten, self.wr.rahmen()) if speicher is not None else None
        return belegt if belegt is not None else g.offen if g is not None else None

    def _nachsehen_planen(self) -> list[str]:
        """Schrieb dieser Lauf etwas, das ankam oder vielleicht ankam? Dann nachsehen, sobald es sicher abgelaufen ist. → der
        Satz fürs Logbuch, ab wann der Kostal wieder auf „Intern“ darf (keiner, wenn es schon so weit ist)."""
        g = self._gemerkte().get(self.wr.ziel)
        if g is None:
            return []
        if not self._steht:
            g.faellig = None
            return []
        jetzt = self.hass.loop.time()
        # nie früher als der nächste Start (``_nachlauf_merken``), sonst widersprächen sich die beiden Uhrzeiten
        g.faellig = max(self._gesendet_zeit + max(self.frist_s, self._gemessen_s()) + KG.NACHLAUF_S,
                        self._nachlauf().get(self.wr.ziel, (0.0,))[0])
        satz = self._intern_ab(g)
        return [satz] if g.faellig > jetzt else []

    def _intern_ab(self, g: _Grenzen) -> str:
        """Das Nachsehen beginnen. → der Satz, ab wann der Kostal wieder auf „Intern“ darf"""
        g.seit = dt_util.now()
        ab = g.seit + timedelta(seconds=max(0.0, g.faellig - self.hass.loop.time()) + 59)  # angezeigt wird die Minute, also auf die nächste
        self.grenzen = {"intern_ab": ab.replace(second=0, microsecond=0).isoformat(timespec="seconds")}
        if not self._entladen:  # sonst macht es der neue Gerätetest (``async_start``)
            self._nachsehen_starten()
        return sprachen.satz(self.INTERN_AB, __name__, self._sprache()).format(uhr=f"{ab:%H:%M}")

    def nach_beenden(self, offen: tuple[float, float], frist_s: float) -> str | None:
        """``wr_steuern`` hat einen Befehl beendet, der noch ``frist_s`` gelten kann (Z-217): danach still nachsehen, ob die
        Grenzen offen sind. → der Satz, ab wann der Kostal wieder auf „Intern“ darf; None = der Gerätetest schreibt gerade."""
        if self.laeuft:
            return None
        g = _Grenzen(offen, self.hass.loop.time() + frist_s + KG.NACHLAUF_S, still=True)
        self._grenzen_merken(g)
        satz = self._intern_ab(g)
        self._melden()
        return satz

    @callback
    def async_stop(self) -> None:
        """Der neue Gerätetest übernimmt das Nachsehen vielleicht schon, während dieser Lauf noch den Rückweg schreibt.
        ``_nachsehen_planen`` setzt danach die genaue Zeit."""
        g = self._gemerkte().get(self.wr.ziel)
        if self.laeuft and self._steht and g is not None and g.faellig is None:
            g.faellig = self.hass.loop.time() + max(self.frist_s, self._gemessen_s()) + KG.NACHLAUF_S
            g.seit = dt_util.now()
        super().async_stop()

    @callback
    def async_start(self) -> None:
        g = self._gemerkte().get(self.wr.ziel)
        if g is not None and g.faellig is not None and not self.laeuft and self._nachsehen_task is None:
            self._nachsehen_starten()

    def _nachsehen_starten(self) -> None:
        self._nachsehen_task = self.entry.async_create_background_task(
            self.hass, self._nachsehen(self._gemerkte()[self.wr.ziel]), f"{DOMAIN}_kostal_grenzen")

    async def _nachsehen(self, g: _Grenzen) -> None:
        """Warten, bis der letzte Befehl sicher abgelaufen ist, 1038 und 1040 lesen und sagen, ob sie wieder offen sind."""
        werte: dict[str, Any] = {}
        urteil = KG.NICHT_LESBAR
        for versuch in range(NACHSEHEN_VERSUCHE):
            if versuch:
                await asyncio.sleep(NACHSEHEN_PAUSE_S)
            while g.faellig is not None and (rest := g.faellig - self.hass.loop.time()) > 0:
                await asyncio.sleep(rest)
            if g.faellig is None:  # nach dem Neuladen: Der alte Lauf hinterließ doch nichts
                return
            werte = await self._grenzen_lesen() or {}
            if self.laeuft or self._gemerkte().get(self.wr.ziel) is not g or self._gesteuert_seit(g.seit):
                return  # inzwischen schreibt jemand anderes: Was da steht, ist nicht mehr von diesem Lauf
            if (urteil := KG.grenzen_urteil(g.offen, werte)) != KG.NICHT_LESBAR:
                break
        g.faellig = None
        laden_w, entladen_w = werte.get("lade_max_w"), werte.get("entlade_max_w")
        self.grenzen = {"urteil": urteil, "laden_w": laden_w, "entladen_w": entladen_w,
                        "zeit": dt_util.now().isoformat(timespec="seconds")}
        if not g.still or urteil == KG.KLEIN:
            self._log(sprachen.satz(self.NACHGESEHEN[urteil], __name__, self._sprache()).format(
                laden_w="–" if laden_w is None else f"{laden_w:.0f} W",
                entladen_w="–" if entladen_w is None else f"{entladen_w:.0f} W"))
        self._melden()

    def _gesteuert_seit(self, seit: datetime | None) -> bool:
        """Gab 2.0 inzwischen einen Befehl von Hand oder aus der Akku-Steuerung (``wr_steuern``)?"""
        steuern = getattr(self.wr, "steuern", None)
        zuletzt = getattr(steuern, "zuletzt_geschrieben", None)
        return getattr(steuern, "laeuft", False) is True or (
            isinstance(zuletzt, datetime) and seit is not None and zuletzt > seit)

    async def _grenzen_lesen(self) -> dict[str, Any] | None:
        """1038, 1040, 1080 und der Ladestand (für die Wortfolge) aus einer Verbindung. None = keine Verbindung."""
        _t, host, port, geraet = self.wr.ziel
        try:
            async with self.wr._sperre:
                if not self.wr.art.dekoder.geprueft:  # wie beim Start: ohne bestätigte Wortfolge keine Float32 lesen
                    return {}
                werte, _fehlt, fehler = await kostal_lesen.lesen(host, port, geraet, KG.GRENZEN_LESEN, self.wr.art.dekoder)
        except _VERBINDUNG:
            return None
        return None if fehler is not None else werte

    async def async_grenzen_zurueck(self) -> list[str]:
        """Knopf „Kostal-Grenzen zurückstellen“: Stehen 1038 oder 1040 zu, einmal den Rückweg schreiben. Kein Lauf: Protokoll
        und Ergebnis des letzten Gerätetests bleiben. → Gründe, warum nicht (leer = geschrieben)"""
        if gruende := self._besetzt():
            return gruende
        if self._gilt_noch():
            return ["grenzen_warten"]
        return await self._allein(self._grenzen_zurueck())

    async def _grenzen_zurueck(self) -> list[str]:
        if self.wr is None or not self.wr.ist(WR_TYP_KOSTAL):
            return ["nicht_kostal"]
        if not self.erlaubt:
            return ["nicht_erlaubt"]
        if self._aktiv():
            return ["aktiv"]
        if not self.wr.art.dekoder.geprueft:
            return ["wortfolge"]
        offen, frisch = self._offen(), await self._grenzen_lesen()
        if gruende := self._nach_dem_lesen(KG.grenzen_vorbedingungen(offen, frisch, None)):
            return ["grenzen_warten" if g in self.WARTEN else g for g in gruende]
        rueck = KG.rueckweg({"lade_max_w": offen[0], "entlade_max_w": offen[1]})
        self._grenzen_merken(_Grenzen(offen))
        self._steht = {}
        self._nachlauf_vormerken()
        gruende, abgelehnt = [], []
        try:
            if abgelehnt := await self._zu_ende(self._rueckweg(rueck)):
                gruende = ["schreiben_abgelehnt"]
        except _VERBINDUNG:
            gruende = ["keine_verbindung"]
        self._nachlauf_merken("steht_noch" if self._steht else None, hand=False)
        self.zurueckgestellt = dt_util.now()
        self._log(self._zurueckgestellt_text(rueck, abgelehnt, bool(gruende)))
        self._melden()
        return gruende

    def _zurueckgestellt_text(self, rueck: dict[int, float], abgelehnt: list[int], unvollstaendig: bool) -> str:
        sp = self._sprache()
        t = sprachen.satz(("Grenzen zurückstellen: ", "Reset limits: "), __name__, sp)
        if not self._steht:
            return t + self._nichts_text()
        if abgelehnt:
            t += sprachen.satz(("der Kostal lehnte {register} ab", "the Kostal refused {register}"), __name__, sp).format(
                register=", ".join(map(str, abgelehnt)))
        elif unvollstaendig:
            t += sprachen.satz(("nicht ganz geschrieben, die Verbindung war weg",
                                "not everything was written, the connection was lost"), __name__, sp)
        else:
            t += sprachen.satz(("einmal {satz} geschrieben", "wrote {satz} once"), __name__, sp).format(
                satz=", ".join(f"{r} = {w:.0f} W" for r, w in rueck.items()))
        speicher = getattr(self.wr, "speicher", None)
        regelt = speicher is not None and TE.befund(speicher.daten, self.wr.rahmen(), "A2") == "regelt"
        t += "." if regelt or SOLLWERT not in self._steht else sprachen.satz(
            (". Der Akku steht jetzt bis zum Ende der {frist} still.",
             ". The battery now stands still until the {frist} ends."), __name__, sp).format(frist=self._frist_text())
        return " ".join((t, *self._nachsehen_planen()))
