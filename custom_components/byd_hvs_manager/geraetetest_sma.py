"""SMA-Gerätetest (Stufe 4 des Testplans) in Home Assistant: Knöpfe „starten“/„abbrechen“, Sensor mit Protokoll.

Den Plan, die Vorbedingungen und das Urteil macht ``sma_geraetetest`` (ohne HA), geschrieben wird nur über
``sma_schreiben``. Dieses Modul führt nur aus. Nach außen sieht es aus wie ``geraetetest.Geraetetest`` (Kostal), damit
Knöpfe, Sensor, „Alles zurücksetzen“ und Diagnose beide gleich behandeln.

- **Start** nur per Knopf (Admin), nur mit SMA und Adresse im Dialog „Wechselrichter“ und mit beiden Häkchen im Dialog
  „SMA-Gerätetest“. Vor dem Start liest 2.0 die nötigen Register frisch und prüft alle Vorbedingungen; fehlt eine,
  startet nichts, und der Knopf nennt die Gründe.
- **Je Runde** (alle ``NACHSCHREIBEN_S`` Sekunden) eine Verbindung: den ganzen Satz schreiben, dann Ladestand und
  Leistungen lesen. Solange der Test läuft, liest der Takt nicht selbst (der Test füllt die Sensoren).
- **Jeder Ausgang hört auf zu schreiben:** Knopf „abbrechen“, „Alles zurücksetzen“, Neuladen/Beenden von 2.0, eine
  Ausnahme, ein Abbruch-Grund. Danach höchstens einmal „Automatik offen“ (``_rueckweg_noetig``), dann nichts mehr.
- **Protokoll** im Sensor „SMA-Gerätetest“ (Attribute), im Logbuch und in der Diagnose – ohne Adresse, ohne Seriennummer.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from . import funktionen_kern as FK
from . import sma_geraetetest as SG
from . import sma_lesen
from .ablauf import sprache
from .const import (CONF_SMT_BESTAETIGT, CONF_SMT_ENTLADEN, CONF_SMT_ERLAUBT, CONF_SMT_NETZLADEN, CONF_SMT_RUECKFALL,
                    CONF_SMT_SCHRITT, DOMAIN, WR_TYP_SMA)
from .sma_lesen import Ausnahme, ModbusFehler
from .sma_schreiben import Abgelehnt, Schreiber

_LOGGER = logging.getLogger(__name__)
UIDS = ("sma_geraetetest", "sma_geraetetest_start", "sma_geraetetest_stopp")  # Sensor, Knöpfe (nach entry_id_)
_VERBINDUNG = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ModbusFehler)
Messungen = list[tuple[float, float | None]]


class _Abbruch(Exception):
    def __init__(self, grund: str, info: str | None = None) -> None:
        super().__init__(grund)
        self.grund, self.info = grund, info


def _zahl(options: dict[str, Any], name: str, vorgabe: int, von: int, bis: int) -> int:
    try:
        wert = int(options.get(name) or vorgabe)
    except (TypeError, ValueError):
        wert = vorgabe
    return min(bis, max(von, wert))


def optionen(options: dict[str, Any]) -> tuple[bool, bool, bool, int, int]:
    """(erlaubt, Netzladen, Entladen ins Netz, Rückfallzeit s, Dauer je Schritt s) aus dem Dialog „SMA-Gerätetest“."""
    return (bool(options.get(CONF_SMT_ERLAUBT)) and bool(options.get(CONF_SMT_BESTAETIGT)),
            bool(options.get(CONF_SMT_NETZLADEN)), bool(options.get(CONF_SMT_ENTLADEN)),
            _zahl(options, CONF_SMT_RUECKFALL, SG.RUECKFALL_S, SG.RUECKFALL_MIN_S, SG.RUECKFALL_MAX_S),
            _zahl(options, CONF_SMT_SCHRITT, SG.SCHRITT_S, SG.SCHRITT_MIN_S, SG.SCHRITT_MAX_S))


class GeraetetestSma:
    """Ein Gerätetest je Eintrag; ``wr`` ist der ``WrLesen`` des Eintrags (SMA)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> None:
        self.hass, self.entry, self.wr = hass, entry, wr
        self.erlaubt, self.netzladen, self.entladen, self.rueckfall_s, self.schritt_s = optionen(dict(entry.options))
        self.zustand = SG.BEREIT
        self.schritt: str | None = None
        self.schritt_nr = 0
        self.schritt_ende: datetime | None = None
        self.gruende: list[str] = []
        self.hinweis: str | None = None
        self.protokoll: list[dict[str, Any]] = []
        self.vorher: dict[str, Any] = {}
        self.start: datetime | None = None
        self.ende: datetime | None = None
        self.anfragen = 0  # Schreib-Anfragen dieses Tests
        self._satz: dict[int, int] | None = None  # zuletzt begonnener Satz
        self._satz_ganz = False  # … und er ging ganz durch
        self._satz_zeit = 0.0  # … um diese Zeit (loop.time)
        self._etwas_begrenzt = False  # schon ein anderer Satz als „Automatik offen“ begonnen
        self._schreibsperre = False  # ab hier schreibt dieser Test nichts mehr
        self._task: asyncio.Task | None = None
        self._abbruch: str | None = None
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
        async_log_entry(self.hass, "SMA-Gerätetest" if self._de() else "SMA device test", text, DOMAIN, self._log_eid)

    def attribute(self) -> dict[str, Any]:
        de = self._de()
        return {"schritt": self.schritt, "schritt_nr": self.schritt_nr, "schritte": len(SG.SCHRITTE),
                "schritt_ende": self.schritt_ende.isoformat(timespec="seconds") if self.schritt_ende else None,
                "gruende": list(self.gruende), "gruende_text": [SG.text(g, de) for g in self.gruende],
                "hinweis": SG.text(self.hinweis, de) if self.hinweis else None,
                "start": self.start.isoformat(timespec="seconds") if self.start else None,
                "ende": self.ende.isoformat(timespec="seconds") if self.ende else None,
                "rueckfall_s": self.rueckfall_s, "schritt_s": self.schritt_s, "netzladen_erlaubt": self.netzladen,
                "entladen_erlaubt": self.entladen, "leistung_w": SG.LEISTUNG_W, "vorher": dict(self.vorher),
                "schreib_anfragen": self.anfragen, "protokoll": [dict(p) for p in self.protokoll]}

    def diagnose(self) -> dict[str, Any]:
        return {"zustand": self.zustand, "erlaubt": self.erlaubt, **self.attribute()}

    # ---- Start und Abbruch -------------------------------------------------------------------------------------------

    def _aktiv(self) -> list[str]:
        """Funktionen der Akku-Steuerung auf „Aktiv“ (dann startet bzw. läuft der Test nicht)."""
        rt = self.entry.runtime_data
        return [k for k, (attr, _f) in FK.FUNKTIONEN.items()
                if getattr(getattr(rt, attr, None), "stufe", None) == FK.AKTIV]

    async def _lesen(self, namen: tuple[str, ...]) -> tuple[dict[str, Any], str | None]:
        """Nur lesen, eine Verbindung. → (Werte, Fehler-Code)"""
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            werte, _fehlt, fehler, _ = await sma_lesen.durchgang(host, port, geraet, namen,
                                                                 funktionen=self.wr.art.funktionen)
        return werte, fehler

    async def async_starten(self) -> list[str]:
        """Prüft die Vorbedingungen und startet. → Gründe, warum nicht (leer = gestartet)."""
        sma = bool(self.wr is not None and self.wr.ist(WR_TYP_SMA))
        frisch, fehler, alter = None, None, None
        if sma and self.erlaubt and not self.laeuft:
            if self.wr.probe_zeit:
                alter = (dt_util.now() - self.wr.probe_zeit).total_seconds()
            frisch, fehler = await self._lesen(SG.VORHER)
        # ``laeuft`` erst nach dem Lesen fragen: zweimal schnell gedrückt startet nur einmal
        gruende = SG.vorbedingungen(sma=sma, erlaubt=self.erlaubt, laeuft=self.laeuft, probe=self.wr.probe if sma else None,
                                    probe_alter_s=alter, frisch=frisch, fehler=fehler, aktiv=self._aktiv())
        if gruende:
            if not self.laeuft:
                self.gruende = gruende
                self._melden()
            return gruende
        probe = self.wr.probe or {}
        gelesen = probe.get("werte") or {}
        self.vorher = {**{k: (frisch or {}).get(k) for k in SG.VORHER}, "modell": probe.get("modell"),
                       "firmware": probe.get("firmware") or gelesen.get("firmware"),  # nicht entschlüsselbar: roh
                       "rueckfall_art": gelesen.get("rueckfall_art")}
        self.gruende, self.hinweis, self.protokoll = [], None, []
        self.zustand, self.start, self.ende = SG.LAEUFT, dt_util.now(), None
        self.anfragen, self._abbruch = 0, None
        self._satz, self._satz_ganz, self._etwas_begrenzt, self._schreibsperre = None, False, False, False
        self._task = self.entry.async_create_background_task(self.hass, self._lauf(), f"{DOMAIN}_sma_geraetetest")
        self._melden()
        return []

    async def async_abbrechen(self, grund: str = "knopf") -> None:
        """Sofort aufhören (der Lauf schreibt danach höchstens einmal den Rückweg). Wartet, bis der Lauf zu Ende ist."""
        t = self._task
        if t is None or t.done():
            return
        self._abbruch = self._abbruch or grund
        if self.zustand == SG.LAEUFT:  # sonst läuft schon der Rückweg: nur warten
            t.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(t), 60)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass

    @callback
    def async_stop(self) -> None:
        """2.0 wird entladen: abbrechen; den Rückweg schreibt der Lauf noch (eigene Verbindung, ohne Entitäten)."""
        if self.laeuft and self.zustand == SG.LAEUFT:
            self._abbruch = self._abbruch or "neuladen"
            assert self._task is not None
            self._task.cancel()

    # ---- eine Runde --------------------------------------------------------------------------------------------------

    async def _satz_schreiben(self, s: Schreiber, satz: dict[int, int], rueckweg: bool = False) -> None:
        """Einziger Weg zum Schreiber. Merkt sich, was am Wechselrichter stehen könnte (für den Rückweg)."""
        if self._schreibsperre and not rueckweg:
            raise _Abbruch("fehler", "Schreibsperre")
        self._satz, self._satz_ganz = dict(satz), False
        self._etwas_begrenzt = self._etwas_begrenzt or satz != SG.AUTOMATIK_OFFEN
        vor = s.gesendet
        try:
            await s.satz_schreiben(satz)
            self._satz_ganz, self._satz_zeit = True, self.hass.loop.time()
        finally:
            self.anfragen += s.gesendet - vor

    async def _runde(self, satz: dict[int, int] | None) -> dict[str, Any]:
        """Eine Verbindung: den Satz schreiben (falls angegeben), dann Ladestand und Leistungen lesen."""
        _t, host, port, geraet = self.wr.ziel
        funktionen = self.wr.art.funktionen
        werte: dict[str, Any] = {}
        async with self.wr._sperre:
            # Ohne Satz eine reine Lese-Verbindung (``Leser`` kann nicht schreiben)
            async with (sma_lesen.Leser if satz is None else Schreiber)(host, port, geraet) as s:
                if satz is not None:
                    try:
                        await self._satz_schreiben(s, satz)
                    except Abgelehnt as a:
                        raise _Abbruch("schreiben_abgelehnt", f"{a.register}: Ausnahme {a.code}") from a
                for name in SG.LESEN:
                    try:
                        werte[name] = await s.wert(name, funktion=funktionen.get(name, 3))
                    except Ausnahme:
                        werte[name] = None
        self._werte_uebernehmen(werte)
        return werte

    def _werte_uebernehmen(self, werte: dict[str, Any]) -> None:
        for k in SG.LESEN:  # nicht gelesen = unbekannt, nie der alte Wert
            self.wr.werte[k] = werte.get(k)
        self.wr.zuletzt = dt_util.now()
        self.wr._melden()

    async def _roh(self) -> dict[str, Any]:
        """Schreib-Register einmal roh lesen, nur fürs Protokoll (laut Berichten zeigen sie 0). Bricht nie ab."""
        _t, host, port, geraet = self.wr.ziel
        aus: dict[str, Any] = {}
        try:
            async with self.wr._sperre:
                async with sma_lesen.Leser(host, port, geraet) as l:
                    for reg in SG.ROH:
                        try:
                            hoch, tief = await l.lesen(reg)
                            aus[str(reg)] = (hoch << 16) | tief
                        except Ausnahme as a:
                            aus[str(reg)] = f"Ausnahme {a.code}"
        except _VERBINDUNG as e:
            aus["fehler"] = type(e).__name__
        return aus

    async def _takt(self, fn: Callable[[], Awaitable[dict[str, Any]]], dauer_s: float, name: str,
                    mitten: dict[str, float] | None = None,
                    genug: Callable[[Messungen], bool] | None = None) -> tuple[Messungen, dict[str, list[Any]]]:
        """``fn`` alle ``NACHSCHREIBEN_S`` Sekunden, ``dauer_s`` lang (früher zu Ende, wenn ``genug``). Prüft je Runde die
        Abbruch-Gründe. → ((Sekunden, Akku-Leistung), Rohwerte je Name)"""
        t0 = self.hass.loop.time()
        messungen: Messungen = []
        roh: dict[str, list[Any]] = {k: [] for k in SG.LESEN}
        stumm = hoch = 0
        while (jetzt := self.hass.loop.time() - t0) < dauer_s:
            try:
                w = await fn()
            except _VERBINDUNG:
                w = {}
            akku = SG.akku_w(w)
            stumm = stumm + 1 if akku is None else 0
            if stumm >= 2:
                raise _Abbruch("lesefehler")
            if (g := SG.abbrechen_wegen(w.get("soc"))) is not None:
                raise _Abbruch(g, f"{w.get('soc')} %")
            if self._aktiv():
                raise _Abbruch("aktiv")
            messungen.append((self.hass.loop.time() - t0, akku))
            for k in SG.LESEN:
                roh[k].append(w.get(k))
            hoch = hoch + 1 if SG.zu_hoch(name, akku, self.vorher.get("akku_w_vorlauf"), mitten or {}) else 0
            if hoch >= 2:
                raise _Abbruch("leistung_zu_hoch", f"{akku:.0f} W")
            if genug is not None and genug(messungen):
                break
            jetzt_ende = self.hass.loop.time() - t0
            await asyncio.sleep(max(0.0, min(SG.NACHSCHREIBEN_S - (jetzt_ende - jetzt), dauer_s - jetzt_ende)))
        return messungen, roh

    # ---- Ablauf ------------------------------------------------------------------------------------------------------

    def _schritt_beginn(self, nr: int, name: str, dauer_s: float) -> None:
        self.schritt, self.schritt_nr = name, nr
        self.schritt_ende = dt_util.now() + timedelta(seconds=dauer_s)
        self._melden()

    def _ankuendigen(self, s: SG.Schritt, zusatz: str = "") -> None:
        de = self._de()
        self._log(f"{self.schritt_nr}/{len(SG.SCHRITTE)} „{SG.text(s.name, de)}“: {SG.satz_text(s.satz)}"
                  + ((", einmal" if de else ", once") if s.einmal else "") + zusatz)

    def _eintrag(self, name: str, ergebnis: str, grund: str | None, **mehr: Any) -> None:
        de = self._de()
        self.protokoll.append({"schritt": name, "ergebnis": ergebnis, "grund": grund,
                               "zeit": dt_util.now().isoformat(timespec="seconds"), **mehr})
        t = f"{self.schritt_nr}/{len(SG.SCHRITTE)} „{SG.text(name, de)}“: {SG.text(ergebnis, de)}"
        if grund:
            t += f" ({SG.text(grund, de)})"
        if mehr.get("mittel_w") is not None:
            t += f", Akku {mehr['mittel_w']:.0f} W" if de else f", battery {mehr['mittel_w']:.0f} W"
        if mehr.get("rueckfall_gemessen_s") is not None:
            t += (f", nach {mehr['rueckfall_gemessen_s']:.0f} s" if de else f", after {mehr['rueckfall_gemessen_s']:.0f} s")
        self._log(t)
        self._melden()

    @staticmethod
    def _messwerte(messungen: Messungen, roh: dict[str, list[Any]], halb_s: float) -> dict[str, Any]:
        """Fürs Protokoll: Verlauf der Akku-Leistung, Spitze, dazu die Mediane der einzelnen Register."""
        def mittel(k: str) -> float | None:
            return SG.mitte([w for (t, _w), w in zip(messungen, roh[k], strict=True) if t >= halb_s and w is not None])
        return {"verlauf_w": [None if w is None else round(w) for _t, w in messungen], "spitze_w": SG.spitze(messungen),
                "laden_w": mittel("laden_w"), "entladen_w": mittel("entladen_w"), "ac_w": mittel("ac_w"),
                "soc": mittel("soc")}

    def _nachpruefen(self, mitten: dict[str, float]) -> None:
        de = self._de()
        eintraege = {e["schritt"]: e for e in self.protokoll}
        for name, grund in SG.nachpruefen({k: e["ergebnis"] for k, e in eintraege.items()}, mitten):
            eintraege[name].update(ergebnis=SG.NICHT_PRUEFBAR, grund=grund, zuerst=SG.FOLGT)
            self._log(f"„{SG.text(name, de)}“ {SG.text('nachgeprueft', de)}: {SG.text(SG.NICHT_PRUEFBAR, de)} "
                      f"({SG.text(grund, de)})")
            self._melden()

    async def _lauf(self) -> None:
        de = self._de()
        try:
            self._log((f"startet: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {self.schritt_s} s, höchstens "
                       f"{SG.LEISTUNG_W} W erzwungen" if de else
                       f"starts: battery control stays on “Observe only”, {self.schritt_s} s per step, at most "
                       f"{SG.LEISTUNG_W} W forced"))
            await self._schritte()
            if SG.keiner_folgt({e["schritt"]: e["ergebnis"] for e in self.protokoll}):
                self.hinweis = "keiner_folgt"
                self._log(SG.text(self.hinweis, de))
            self.zustand = SG.FERTIG
            self._log("fertig" if de else "finished")
        except asyncio.CancelledError:
            if (task := asyncio.current_task()) is not None and hasattr(task, "uncancel"):
                task.uncancel()  # den Rückweg noch schreiben dürfen (eigene, abgeschirmte Aufgabe)
            await self._abbrechen(self._abbruch or "neuladen", None)
            raise
        except _Abbruch as a:
            await self._abbrechen(a.grund, a.info)
        except Exception as e:  # noqa: BLE001 – jeder Fehler: aufhören zu schreiben
            _LOGGER.exception("SMA-Gerätetest")
            await self._abbrechen("fehler", type(e).__name__)
        finally:
            self._schreibsperre = True
            self.schritt_ende = None
            self.ende = dt_util.now()
            self._melden()

    async def _schritte(self) -> None:
        self._schritt_beginn(0, "vorlauf", SG.VORLAUF_S)
        self.vorher["roh"] = await self._roh()
        vorlauf, _ = await self._takt(lambda: self._runde(None), SG.VORLAUF_S, "vorlauf")
        vorher_w = self.vorher["akku_w_vorlauf"] = SG.mitte([w for _t, w in vorlauf if w is not None])
        mitten: dict[str, float] = {}  # Median je Schritt: was der Akku tut, wenn eine Richtung frei ist
        for nr, s in enumerate(SG.plan(self.netzladen, self.entladen), 1):
            self.schritt_nr = nr
            if s.name == SG.RUECKFALL:
                await self._rueckfall(s, mitten)
                break
            if s.ergebnis is not None:
                self.schritt = s.name
                self._eintrag(s.name, s.ergebnis, s.grund)
                continue
            self._schritt_beginn(nr, s.name, self.schritt_s)
            self._ankuendigen(s)
            messungen, roh = await self._takt(self._einmal(s) if s.einmal else lambda s=s: self._runde(s.satz),
                                              self.schritt_s, s.name, mitten)
            erg, grund, mitte = SG.urteil(s.name, vorher_w, SG.zweite_haelfte(messungen, self.schritt_s), mitten)
            if mitte is not None:
                mitten[s.name] = mitte
            self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.satz.items()}, vorher_w=vorher_w,
                          mittel_w=mitte, **self._messwerte(messungen, roh, self.schritt_s / 2))
            if grund in ("offen_null", "offen_klein"):  # „offen“ wirkt nicht: der Rückweg schriebe genau diesen Wert
                self._schreibsperre = True
                raise _Abbruch(grund)
            self._nachpruefen(mitten)

    def _einmal(self, s: SG.Schritt) -> Callable[[], Awaitable[dict[str, Any]]]:
        """Runde für „einmal schreiben, danach nur messen“. Kommt der Satz nicht ganz an, in der nächsten Runde noch einmal."""
        async def runde() -> dict[str, Any]:
            fertig = self._satz_ganz and self._satz == s.satz
            return await self._runde(None if fertig else s.satz)
        self._satz_ganz = False  # derselbe Satz aus einem Schritt davor zählt nicht
        return runde

    async def _rueckfall(self, s: SG.Schritt, mitten: dict[str, float]) -> None:
        """Schritt 8: Sperre einmal schreiben, dann nichts mehr und warten, bis der Akku von selbst wieder entlädt."""
        de = self._de()
        if not SG.rueckfall_pruefbar(mitten):
            self.schritt = s.name
            self._eintrag(s.name, SG.NICHT_PRUEFBAR, "entlud_nicht")
            return
        dauer = float(self.rueckfall_s + SG.NACHLAUF_S)
        self._schritt_beginn(self.schritt_nr, s.name, dauer)
        self._ankuendigen(s, f", dann höchstens {dauer:.0f} s warten" if de else f", then wait at most {dauer:.0f} s")
        beginn = self.hass.loop.time()
        messungen, roh = await self._takt(self._einmal(s), dauer, s.name, mitten,
                                          genug=lambda m: SG.rueckfall_zeit(m) is not None)
        ab = self._satz_zeit - beginn  # gemessen wird ab dem letzten Schreiben, nicht ab dem Schrittbeginn
        danach = None
        if SG.rueckfall_zeit(messungen) is None:  # kein Rückfall gesehen: die Sperre nicht stehen lassen
            self._log("kein Rückfall gemessen: einmal „Automatik offen“, danach nichts mehr" if de else
                      "no fallback measured: “automatic, open” once, nothing after that")
            offen = SG.Schritt(SG.ZURUECK, dict(SG.AUTOMATIK_OFFEN), einmal=True)
            m, _ = await self._takt(self._einmal(offen), 2 * SG.VORLAUF_S, s.name, mitten)
            danach = SG.zweite_haelfte(m, 2 * SG.VORLAUF_S)
        erg, grund, zeit = SG.urteil_rueckfall(messungen, danach)
        self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.satz.items()},
                      rueckfall_gemessen_s=None if zeit is None else round(zeit - ab), aufgehoben=danach is not None,
                      danach_w=SG.mitte(danach or []), **self._messwerte(messungen, roh, 0.0))

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def _rueckweg_noetig(self) -> bool:
        """Muss nach einem Abbruch noch einmal „Automatik offen“ hin? Nicht in Schritt 1 (dort stand nie etwas anderes), nicht
        nach einer Schreibsperre und nicht, wenn genau dieser Satz schon ganz geschrieben ist."""
        if self._schreibsperre or not self._etwas_begrenzt:
            return False
        return not (self._satz_ganz and self._satz == SG.AUTOMATIK_OFFEN)

    async def _abbrechen(self, grund: str, info: str | None) -> None:
        """Ab hier nichts mehr schreiben außer höchstens einmal dem Rückweg."""
        de = self._de()
        self.zustand = SG.ABBRUCH
        self.gruende = [grund]
        eintrag: dict[str, Any] = {"schritt": self.schritt, "ergebnis": SG.ABGEBROCHEN, "grund": grund, "info": info,
                                   "zeit": dt_util.now().isoformat(timespec="seconds"), "rueckweg": "nicht_noetig"}
        gesperrt, noetig = self._schreibsperre, self._rueckweg_noetig()
        self._schreibsperre = True  # ab jetzt schreibt nur noch der Rückweg
        if noetig:
            try:
                await asyncio.shield(self._rueckweg())
                eintrag["rueckweg"] = "geschrieben"
            except Abgelehnt as a:
                eintrag.update(rueckweg="abgelehnt", rueckweg_info=f"{a.register}: Ausnahme {a.code}")
            except (*_VERBINDUNG, asyncio.CancelledError) as e:
                eintrag.update(rueckweg="fehler", rueckweg_info=type(e).__name__)
        elif gesperrt:
            eintrag["rueckweg"] = "gesperrt"
        self.protokoll.append(eintrag)
        texte = {
            "geschrieben": (", einmal „Automatik offen“ geschrieben, danach nichts mehr",
                            ", wrote “automatic, open” once, nothing after that"),
            "nicht_noetig": (", danach nichts mehr geschrieben", ", nothing written after that"),
            "gesperrt": (", nichts mehr geschrieben – der Wechselrichter regelt nach seiner Rückfallzeit wieder selbst",
                         ", nothing more written – the inverter regulates by itself again after its fallback time"),
        }
        offen = (", „Automatik offen“ kam nicht ganz an – der Wechselrichter regelt nach seiner Rückfallzeit wieder selbst",
                 ", “automatic, open” did not get through completely – the inverter regulates by itself again after its "
                 "fallback time")
        t = ("abgebrochen: " if de else "aborted: ") + SG.text(grund, de) + (f" ({info})" if info else "")
        self._log(t + texte.get(eintrag["rueckweg"], offen)[0 if de else 1])

    async def _rueckweg(self) -> None:
        """Einmal „Automatik offen“. Lehnt der Wechselrichter einen Wert ab, folgt keiner mehr."""
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet) as s:
                await self._satz_schreiben(s, dict(SG.AUTOMATIK_OFFEN), rueckweg=True)
