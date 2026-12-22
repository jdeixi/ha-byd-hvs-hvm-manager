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
- **Protokoll** im Sensor „Kostal-Gerätetest“ (Attribute), im Logbuch und in der Diagnose – ohne Adresse, ohne
  Seriennummer.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from . import funktionen_kern as FK
from . import kostal_geraetetest as KG
from . import kostal_lesen
from .ablauf import sprache
from .const import (CONF_KT_BESTAETIGT, CONF_KT_ERLAUBT, CONF_KT_NETZLADEN, CONF_KT_SCHRITT, CONF_KT_WARTEZEIT, DOMAIN,
                    WR_TYP_KOSTAL)
from .kostal_schreiben import ENTLADE_MAX, LADE_MAX, SOLLWERT, Schreiber, gelesen
from .sma_lesen import Ausnahme, ModbusFehler

_LOGGER = logging.getLogger(__name__)
UIDS = ("kostal_geraetetest", "kostal_geraetetest_start", "kostal_geraetetest_stopp")  # Sensor, Knöpfe (nach entry_id_)
# Verbindung weg oder Antwort passt nicht. IncompleteReadError (mitten in der Antwort geschlossen) ist kein OSError.
_VERBINDUNG = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ModbusFehler)
REG_NAME = {SOLLWERT: "sollwert_w", LADE_MAX: "lade_max_w", ENTLADE_MAX: "entlade_max_w"}


class _Abbruch(Exception):
    def __init__(self, grund: str, info: str | None = None) -> None:
        super().__init__(grund)
        self.grund, self.info = grund, info


def optionen(options: dict[str, Any]) -> tuple[bool, bool, int | None, int]:
    """(erlaubt, Netzladen erlaubt, Wartezeit s oder None, Dauer je Schritt s) aus dem Dialog „Kostal-Gerätetest“."""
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
    return erlaubt and warte is not None, bool(options.get(CONF_KT_NETZLADEN)), warte, schritt


class Geraetetest:
    """Ein Gerätetest je Eintrag; ``wr`` ist der ``WrLesen`` des Eintrags (Kostal)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> None:
        self.hass, self.entry, self.wr = hass, entry, wr
        self.erlaubt, self.netzladen, self.wartezeit_s, self.schritt_s = optionen(dict(entry.options))
        self.zustand = KG.BEREIT
        self.schritt: str | None = None
        self.schritt_nr = 0
        self.schritt_ende: datetime | None = None
        self.gruende: list[str] = []
        self.protokoll: list[dict[str, Any]] = []
        self.vorher: dict[str, Any] = {}
        self.start: datetime | None = None
        self.ende: datetime | None = None
        self.anfragen = 0  # Schreib-Anfragen dieses Tests
        self._task: asyncio.Task | None = None
        self._abbruch: str | None = None
        self._abweichend: dict[int, float | None] = {}  # 1038/1040 zurückgelesen ≠ geschrieben (im laufenden Schritt)
        self._gelesen: dict[int, list[float | None]] = {}  # alles Zurückgelesene im laufenden Schritt (Z-091)
        self._hoerer: list[Callable[[], None]] = []
        self._log_eid: str | None = None

    # ---- Zustand -----------------------------------------------------------------------------------------------------

    @property
    def laeuft(self) -> bool:
        return self._task is not None and not self._task.done()

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(cb)
        return lambda: self._hoerer.remove(cb) if cb in self._hoerer else None

    def sensor(self, entity_id: str | None) -> None:
        self._log_eid = entity_id

    def _melden(self) -> None:
        for cb in list(self._hoerer):
            cb()

    def _de(self) -> bool:
        return sprache(self.hass.config.language) == "de"

    def _log(self, text: str) -> None:
        de = self._de()
        async_log_entry(self.hass, "Kostal-Gerätetest" if de else "Kostal device test", text, DOMAIN, self._log_eid)

    def attribute(self) -> dict[str, Any]:
        de = self._de()
        return {"schritt": self.schritt, "schritt_nr": self.schritt_nr, "schritte": len(KG.SCHRITTE),
                "schritt_ende": self.schritt_ende.isoformat(timespec="seconds") if self.schritt_ende else None,
                "gruende": list(self.gruende), "gruende_text": [KG.text(g, de) for g in self.gruende],
                "start": self.start.isoformat(timespec="seconds") if self.start else None,
                "ende": self.ende.isoformat(timespec="seconds") if self.ende else None,
                "wartezeit_s": self.wartezeit_s, "schritt_s": self.schritt_s, "netzladen_erlaubt": self.netzladen,
                "leistung_w": KG.LEISTUNG_W, "vorher": dict(self.vorher), "schreib_anfragen": self.anfragen,
                "protokoll": [dict(p) for p in self.protokoll]}

    def diagnose(self) -> dict[str, Any]:
        return {"zustand": self.zustand, "erlaubt": self.erlaubt, **self.attribute()}

    # ---- Start und Abbruch -------------------------------------------------------------------------------------------

    def _aktiv(self) -> list[str]:
        """Funktionen der Akku-Steuerung auf „Aktiv“ (dann startet bzw. läuft der Test nicht)."""
        rt = self.entry.runtime_data
        return [k for k, (attr, _f) in FK.FUNKTIONEN.items()
                if getattr(getattr(rt, attr, None), "stufe", None) == FK.AKTIV]

    async def _verbindung_lesen(self, namen: tuple[str, ...]) -> tuple[dict[str, Any], list[str], str | None]:
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            return await kostal_lesen.lesen(host, port, geraet, namen, self.wr.art.dekoder)

    async def async_starten(self) -> list[str]:
        """Prüft die Vorbedingungen und startet. → Gründe, warum nicht (leer = gestartet)."""
        kostal = bool(self.wr is not None and self.wr.ist(WR_TYP_KOSTAL))
        if not kostal:
            gruende = ["nicht_kostal"]
        elif not self.erlaubt:
            gruende = ["nicht_erlaubt"]
        elif self.laeuft:
            gruende = ["laeuft_schon"]
        else:
            alter = (dt_util.now() - self.wr.probe_zeit).total_seconds() if self.wr.probe_zeit else None
            aktiv = self._aktiv()
            if not self.wr.art.dekoder.geprueft:  # ohne bestätigte Wortfolge keine Float32 lesen (nie eine falsche Zahl)
                gruende = KG.vorbedingungen(kostal=True, erlaubt=True, laeuft=False, probe=self.wr.probe,
                                            probe_alter_s=alter, frisch={}, fehler=None, aktiv=aktiv)
                gruende = [g for g in gruende if g not in ("nicht_lesbar",)]
                if "probe_alt" not in gruende:  # ohne frische Probe ist die Wortfolge nur noch nicht geprüft
                    gruende.append("wortfolge")
            else:
                try:
                    frisch, _fehlt, fehler = await self._verbindung_lesen(KG.VORHER)
                except _VERBINDUNG:
                    frisch, fehler = None, "keine_verbindung"
                gruende = KG.vorbedingungen(kostal=True, erlaubt=True, laeuft=self.laeuft, probe=self.wr.probe,
                                            probe_alter_s=alter, frisch=frisch, fehler=fehler, aktiv=aktiv)
                if frisch is not None and not gruende:
                    self.vorher = {k: frisch.get(k) for k in KG.VORHER}
        self.gruende = gruende
        if gruende:
            self._melden()
            return gruende
        self.zustand, self.start, self.ende = KG.LAEUFT, dt_util.now(), None
        self.protokoll, self.anfragen, self._abbruch = [], 0, None
        self._task = self.entry.async_create_background_task(self.hass, self._lauf(), f"{DOMAIN}_kostal_geraetetest")
        self._melden()
        return []

    async def async_abbrechen(self, grund: str = "knopf") -> None:
        """Sofort aufhören (der Lauf schreibt danach einmal den Rückweg). Wartet, bis der Lauf zu Ende ist."""
        t = self._task
        if t is None or t.done():
            return
        self._abbruch = grund
        t.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(t), 60)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass

    @callback
    def async_stop(self) -> None:
        """2.0 wird entladen: abbrechen; den Rückweg schreibt der Lauf noch (eigene Verbindung, ohne Entitäten)."""
        if self.laeuft:
            self._abbruch = self._abbruch or "neuladen"
            assert self._task is not None
            self._task.cancel()

    # ---- Ablauf ------------------------------------------------------------------------------------------------------

    def _abcd(self) -> bool:
        return bool(self.wr.art.dekoder.abcd)

    async def _runde(self, schreiben: dict[int, float]) -> dict[str, Any]:
        """Eine Verbindung: schreiben, zurücklesen, Ladestand und Akku-Leistung lesen. Abbruch über ``_Abbruch``."""
        _t, host, port, geraet = self.wr.ziel
        abcd = self._abcd()
        zurueck: dict[int, float | None] = {}
        werte: dict[str, Any] = {}
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet, abstand_s=kostal_lesen.ABSTAND_S) as s:
                for reg, wert in schreiben.items():
                    try:
                        self.anfragen += 1
                        await s.schreiben(reg, wert, abcd)
                    except Ausnahme as a:
                        raise _Abbruch("schreiben_abgelehnt", f"{reg}: Ausnahme {a.code}") from a
                    except ValueError as v:  # kostal_schreiben.pruefen: nie mehr als erlaubt (der Plan prüft es vorher)
                        raise _Abbruch("fehler", f"{reg}: {v}") from v
                for reg, wert in schreiben.items():
                    zurueck[reg] = gelesen(await s.lesen(reg, 2), abcd)
                    self._gelesen.setdefault(reg, []).append(zurueck[reg])
                    if not KG.zurueck_ok(reg, wert, zurueck[reg]):
                        if KG.zurueck_streng(reg):
                            raise _Abbruch("zurueckgelesen", f"{reg} = {zurueck[reg]} statt {wert:.0f}")
                        self._abweichend[reg] = zurueck[reg]  # 1038/1040: notieren, 582 entscheidet
                for name in ("soc", "akku_w"):
                    werte[name] = kostal_lesen.dekodieren(await s.lesen(kostal_lesen.REGISTER[name][0], 1),
                                                          kostal_lesen.REGISTER[name][1])
        werte["zurueck"] = {str(r): v for r, v in zurueck.items()}
        self._werte_uebernehmen(werte)
        return werte

    async def _messen(self) -> dict[str, Any]:
        """Nur lesen (Vorlauf, Warten): Ladestand und Akku-Leistung."""
        werte, _fehlt, fehler = await self._verbindung_lesen(("soc", "akku_w"))
        if fehler is not None and not werte:
            raise OSError(fehler)
        self._werte_uebernehmen(werte)
        return werte

    def _werte_uebernehmen(self, werte: dict[str, Any]) -> None:
        for k in ("soc", "akku_w"):
            if k in werte:
                self.wr.werte[k] = werte[k]
        self.wr.zuletzt = dt_util.now()
        self.wr._melden()

    async def _takt(self, fn: Callable[[], Any], dauer_s: float, schritt: str | None,
                    messungen: list[tuple[float, float | None]]) -> None:
        """``fn`` alle ``NACHSCHREIBEN_S`` Sekunden, ``dauer_s`` lang. Prüft je Runde die Abbruch-Gründe."""
        t0 = self.hass.loop.time()
        fehler_hinterher = 0
        while (jetzt := self.hass.loop.time() - t0) < dauer_s:
            try:
                w = await fn()
            except _VERBINDUNG as e:
                if isinstance(e, Ausnahme):  # beim Lesen (Schreiben wird in _runde zu _Abbruch)
                    raise _Abbruch("lesefehler", f"Ausnahme {e.code}") from e
                w = {}
            if self._abbruch is not None:  # Python vor 3.12 verschluckt den Abbruch, wenn gerade eine Antwort kommt
                raise asyncio.CancelledError
            if w.get("akku_w") is None:
                fehler_hinterher += 1
                if fehler_hinterher >= 2:
                    raise _Abbruch("lesefehler")
            else:
                fehler_hinterher = 0
            if (g := KG.abbrechen_wegen(w.get("soc"))) is not None:
                raise _Abbruch(g, f"{w.get('soc')} %")
            if self._aktiv():
                raise _Abbruch("aktiv")
            messungen.append((jetzt, w.get("akku_w")))
            rest = KG.NACHSCHREIBEN_S - ((self.hass.loop.time() - t0) - jetzt)
            await asyncio.sleep(max(0.0, min(rest, dauer_s - (self.hass.loop.time() - t0))))

    def _schritt_beginn(self, nr: int, name: str, dauer_s: float) -> None:
        self.schritt, self.schritt_nr = name, nr
        self.schritt_ende = dt_util.now() + timedelta(seconds=dauer_s)
        self._melden()

    def _eintrag(self, name: str, ergebnis: str, grund: str | None, **mehr: Any) -> None:
        de = self._de()
        e = {"schritt": name, "ergebnis": ergebnis, "grund": grund, "zeit": dt_util.now().isoformat(timespec="seconds"),
             **mehr}
        self.protokoll.append(e)
        t = f"{self.schritt_nr}/{len(KG.SCHRITTE)} „{KG.text(name, de)}“: {KG.text(ergebnis, de)}"
        if grund:
            t += f" ({KG.text(grund, de)})"
        if e.get("mittel_w") is not None:
            t += f", Akku {e['mittel_w']:.0f} W" if de else f", battery {e['mittel_w']:.0f} W"
        for r, v in (e.get("zurueck_abweichend") or {}).items():
            t += f"; {r} {KG.text('zurueck_abweichend', de)} {v if v is None else f'{v:.0f}'}"
        if e.get("zurueck_gelesen"):
            t += f"; {KG.text('zurueck_gelesen', de)} {KG.gelesen_text(e['zurueck_gelesen'])}"
        self._log(t)
        self._melden()

    def _nachpruefen(self, mitten: dict[str, float]) -> None:
        """Ein „folgt“ zurücknehmen, wenn der Akku nach dem Freigeben auch nicht lud bzw. entlud (Z-094)."""
        de = self._de()
        eintraege = {e["schritt"]: e for e in self.protokoll}
        for name, grund in KG.nachpruefen({k: e["ergebnis"] for k, e in eintraege.items()}, mitten):
            eintraege[name].update(ergebnis=KG.NICHT_PRUEFBAR, grund=grund, zuerst=KG.FOLGT)
            self._log(f"„{KG.text(name, de)}“ {KG.text('nachgeprueft', de)}: {KG.text(KG.NICHT_PRUEFBAR, de)} "
                      f"({KG.text(grund, de)})")
            self._melden()

    async def _lauf(self) -> None:
        de = self._de()
        letzter_sollwert: float | None = None
        try:
            self._log(("startet: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {s} s, höchstens {p:.0f} W, "
                       "Wartezeit {w} s" if de else
                       "starts: battery control stays on “Observe only”, {s} s per step, at most {p:.0f} W, "
                       "timeout {w} s").format(s=self.schritt_s, p=KG.LEISTUNG_W, w=self.wartezeit_s))
            vorlauf: list[tuple[float, float | None]] = []
            self._schritt_beginn(0, "vorlauf", KG.VORLAUF_S)
            await self._takt(self._messen, KG.VORLAUF_S, None, vorlauf)
            werte_vorher = [w for _t, w in vorlauf if w is not None]
            self.vorher["akku_w_vorlauf"] = KG._mitte(werte_vorher)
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
                self._log((f"{nr}/{len(KG.SCHRITTE)} „{KG.text(s.name, de)}“: " + ", ".join(
                    f"{r} = {w:.0f} W" for r, w in s.schreiben.items())))
                messungen: list[tuple[float, float | None]] = []
                self._abweichend = {}
                self._gelesen = {}
                await self._takt(lambda s=s: self._runde(s.schreiben), self.schritt_s, s.name, messungen)
                if SOLLWERT in s.schreiben:
                    letzter_sollwert = s.schreiben[SOLLWERT]
                erg, grund, mitte = KG.urteil(s.name, vorher_w, KG.zweite_haelfte(messungen, self.schritt_s), mitten)
                if mitte is not None:
                    mitten[s.name] = mitte
                mehr = {"zurueck_abweichend": {str(r): v for r, v in self._abweichend.items()}} if self._abweichend else {}
                if self._gelesen:
                    mehr["zurueck_gelesen"] = KG.gelesen_bereich(self._gelesen)
                self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.schreiben.items()},
                              vorher_w=vorher_w, mittel_w=mitte, messungen=len(messungen), **mehr)
                self._nachpruefen(mitten)
            # Zurück auf automatisch: nichts mehr schreiben, Wartezeit + Nachlauf abwarten, dann messen
            nr = len(KG.SCHRITTE)
            warten = float(self.wartezeit_s or 0) + KG.NACHLAUF_S
            self._schritt_beginn(nr, KG.ZURUECK, warten + KG.MESSEN_S)
            self._log(f"{nr}/{nr} „{KG.text(KG.ZURUECK, de)}“: " + (
                f"nichts mehr schreiben, {warten:.0f} s warten" if de else f"stop writing, wait {warten:.0f} s"))
            await self._takt(self._messen, warten, KG.ZURUECK, [])
            ende: list[tuple[float, float | None]] = []
            await self._takt(self._messen, KG.MESSEN_S, KG.ZURUECK, ende)
            erg, grund, mitte = KG.urteil_zurueck(vorher_w, letzter_sollwert, [w for _t, w in ende if w is not None])
            self._eintrag(KG.ZURUECK, erg, grund, vorher_w=vorher_w, mittel_w=mitte, letzter_sollwert=letzter_sollwert)
            self.zustand = KG.FERTIG
            self._log("fertig" if de else "finished")
        except asyncio.CancelledError:
            if (task := asyncio.current_task()) is not None and hasattr(task, "uncancel"):
                task.uncancel()  # den Rückweg noch schreiben dürfen (eigene, abgeschirmte Aufgabe)
            await self._abbrechen(self._abbruch or "neuladen", None)
            raise
        except _Abbruch as a:
            await self._abbrechen(a.grund, a.info)
        except Exception as e:  # noqa: BLE001 – jeder Fehler: aufhören zu schreiben
            _LOGGER.exception("Kostal-Gerätetest")
            await self._abbrechen("fehler", type(e).__name__)
        finally:
            self.schritt_ende = None
            self.ende = dt_util.now()
            self._melden()

    async def _abbrechen(self, grund: str, info: str | None) -> None:
        """Ab hier nichts mehr schreiben außer einmal dem Rückweg (nur, wenn schon etwas geschrieben wurde)."""
        de = self._de()
        self.zustand = KG.ABBRUCH
        self.gruende = [grund]
        eintrag = {"schritt": self.schritt, "ergebnis": KG.ABGEBROCHEN, "grund": grund, "info": info,
                   "zeit": dt_util.now().isoformat(timespec="seconds")}
        rueck = None
        if self.anfragen and self.vorher.get("lade_max_w") is not None:
            rueck = KG.rueckweg(self.vorher)
            try:
                abgelehnt = await asyncio.shield(self._rueckweg(rueck))
                eintrag["rueckweg"] = {str(r): w for r, w in rueck.items() if r not in abgelehnt}
                if abgelehnt:
                    eintrag["rueckweg_abgelehnt"] = [str(r) for r in abgelehnt]
            except (*_VERBINDUNG, asyncio.CancelledError) as e:
                eintrag["rueckweg_fehler"] = type(e).__name__
        self.protokoll.append(eintrag)
        t = (f"abgebrochen: {KG.text(grund, de)}" if de else f"aborted: {KG.text(grund, de)}") + (f" ({info})" if info else "")
        if eintrag.get("rueckweg") and not eintrag.get("rueckweg_abgelehnt"):
            t += (", einmal 1034 = 0, 1038/1040 wie vorher geschrieben, danach nichts mehr" if de else
                  ", wrote 1034 = 0 and 1038/1040 as before once, nothing after that")
        elif eintrag.get("rueckweg"):
            ok, nein = ", ".join(eintrag["rueckweg"]), ", ".join(eintrag["rueckweg_abgelehnt"])
            t += (f", Rückweg einmal geschrieben: {ok}; abgelehnt: {nein} – danach nichts mehr" if de else
                  f", way back written once: {ok}; refused: {nein} – nothing after that")
        elif rueck:
            t += (", Rückweg nicht geschrieben – der Kostal übernimmt nach seiner Wartezeit" if de else
                  ", could not write the way back – the Kostal takes over after its timeout")
        self._log(t)

    async def _rueckweg(self, rueck: dict[int, float]) -> list[int]:
        """Einmal schreiben, je Register; lehnt der Kostal eins ab, die anderen trotzdem. → abgelehnte Register."""
        _t, host, port, geraet = self.wr.ziel
        abcd = self._abcd()
        abgelehnt: list[int] = []
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet, abstand_s=kostal_lesen.ABSTAND_S) as s:
                for reg, wert in rueck.items():
                    self.anfragen += 1
                    try:
                        await s.schreiben(reg, wert, abcd)
                    except (Ausnahme, ValueError):  # die anderen trotzdem
                        abgelehnt.append(reg)
        return abgelehnt
