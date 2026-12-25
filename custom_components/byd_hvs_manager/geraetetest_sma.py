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
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import funktionen_kern as FK
from . import geraetetest_teil2 as T2
from . import sma_geraetetest as SG
from . import sma_lesen
from . import sma_teil2 as S2
from . import testergebnisse as TE
from . import sprachen
from .const import (CONF_SMT_BESTAETIGT, CONF_SMT_ENTLADEN, CONF_SMT_ERLAUBT, CONF_SMT_HOCH, CONF_SMT_NETZLADEN,
                    CONF_SMT_RUECKFALL, CONF_SMT_SCHRITT, DOMAIN, WR_TYP_SMA)
from .geraetetest import MitSpeicher, _Abbruch, info_text
from .sma_befehle import AUTOMATIK, BETRIEBSART, ENTLADEN, ENTLADEN_MAX, ENTLADEN_MIN, LADEN, LADEN_MIN
from .sma_lesen import Ausnahme, ModbusFehler
from .sma_schreiben import ZWANG_MAX_W, Abgelehnt, Schreiber, reihenfolge

_LOGGER = logging.getLogger(__name__)
# Sensor, Knöpfe (nach entry_id_)
UIDS = ("sma_geraetetest", "sma_geraetetest_start", "sma_geraetetest_stopp", "sma_geraetetest_teil2")
_VERBINDUNG = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ModbusFehler)
Messungen = list[tuple[float, float | None]]
# Betriebsart → Befehle, deren Rückfall auch für sie zählt. Mancher fällt aus der Automatik zurück und aus dem Laden nicht.
RUECKFALL_AUS = {LADEN: (TE.NETZLADEN,), ENTLADEN: (TE.ENTLADEN,),
                 AUTOMATIK: tuple(b for b in TE.BEFEHLE if b not in TE.MIT_LEISTUNG)}


def _zahl(options: dict[str, Any], name: str, vorgabe: int, von: int, bis: int) -> int:
    try:
        wert = int(options.get(name) or vorgabe)
    except (TypeError, ValueError):
        wert = vorgabe
    return min(bis, max(von, wert))


def optionen(options: dict[str, Any]) -> tuple[bool, bool, bool, int, int, bool]:
    """(erlaubt, Netzladen, Entladen ins Netz, Rückfallzeit s, Dauer je Schritt s, 1500/3000 W erlaubt) aus dem Dialog
    „SMA-Gerätetest“."""
    return (bool(options.get(CONF_SMT_ERLAUBT)) and bool(options.get(CONF_SMT_BESTAETIGT)),
            bool(options.get(CONF_SMT_NETZLADEN)), bool(options.get(CONF_SMT_ENTLADEN)),
            _zahl(options, CONF_SMT_RUECKFALL, SG.RUECKFALL_S, SG.RUECKFALL_MIN_S, SG.RUECKFALL_MAX_S),
            _zahl(options, CONF_SMT_SCHRITT, SG.SCHRITT_S, SG.SCHRITT_MIN_S, SG.SCHRITT_MAX_S),
            bool(options.get(CONF_SMT_HOCH)))


class GeraetetestSma(MitSpeicher):
    """Ein Gerätetest je Eintrag; ``wr`` ist der ``WrLesen`` des Eintrags (SMA)."""

    KERNE = (SG, S2)
    FRIST = ("Rückfallzeit", "fallback time")
    VON_HAND = ("die Betriebsart des Akkus", "the battery operating mode")

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, wr: Any) -> None:
        self.hass, self.entry, self.wr = hass, entry, wr
        (self.erlaubt, self.netzladen, self.entladen, self.rueckfall_s, self.schritt_s,
         self.hoch) = optionen(dict(entry.options))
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
        self._steht = {}
        self._hielt: tuple[int, float] | None = None  # (Betriebsart, Akku W), wo er trotz „Automatik offen“ blieb
        self._etwas_begrenzt = False  # schon ein anderer Satz als „Automatik offen“ begonnen
        self._schreibsperre = False  # ab hier schreibt dieser Test nichts mehr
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
        name = sprachen.satz(("SMA-Gerätetest", "SMA device test"), __name__, self._sprache())
        async_log_entry(self.hass, name, text, DOMAIN, self._log_eid)

    def attribute(self, sp: str | None = None) -> dict[str, Any]:
        sp = sp or self._sprache()
        return {"schritt": self.schritt, "schritt_nr": self.schritt_nr, "schritte": len(self.kern.SCHRITTE),
                "schritt_ende": self.schritt_ende.isoformat(timespec="seconds") if self.schritt_ende else None,
                "gruende": list(self.gruende),
                "gruende_text": [self.text(g, sp, self._gruende_teil) for g in self.gruende],
                "hinweis": SG.text(self.hinweis, sp) if self.hinweis else None,
                "start": self.start.isoformat(timespec="seconds") if self.start else None,
                "ende": self.ende.isoformat(timespec="seconds") if self.ende else None,
                "rueckfall_s": self.rueckfall_s, "schritt_s": self.schritt_s, "netzladen_erlaubt": self.netzladen,
                "entladen_erlaubt": self.entladen, "leistung_w": SG.LEISTUNG_W, "hoch_erlaubt": self.hoch,
                "vorher": dict(self.vorher), "schreib_anfragen": self.anfragen, **self.attribute_speicher(),
                "protokoll": [dict(p) for p in self.protokoll]}

    # ---- Start und Abbruch -------------------------------------------------------------------------------------------

    @property
    def frist_s(self) -> float:
        return float(self.rueckfall_s)

    def _was_gilt(self) -> list[tuple[str, ...]]:
        """Blieb er schon einmal beim Befehl davor, gilt der vielleicht auch nach einem neueren Satz noch."""
        davor = () if self._hielt is None else self._hielt[:1]
        return [RUECKFALL_AUS[art] for art in {*self._steht.get(BETRIEBSART, ()), *davor}]

    def _soll_w(self) -> list[float]:
        """Akku-Leistung bei dem, was am Wechselrichter gerade gelten kann (eine Grenze wirkt nur, wenn er sie erreicht)."""
        art = self._steht.get(BETRIEBSART, ())
        return [*(-w for w in self._steht.get(LADEN_MIN, ()) if LADEN in art),
                *(w for w in self._steht.get(ENTLADEN_MIN, ()) if ENTLADEN in art),
                *(w for w in self._steht.get(ENTLADEN_MAX, ()) if AUTOMATIK in art)]

    def _offen_frei(self) -> bool:
        """Belegt dieser Lauf oder der Speicher, dass „Automatik offen“ nichts begrenzt? Bei manchem Gerät sperrt es."""
        frei, lauf = (TE.FREI_LADEN, TE.FREI_ENTLADEN), self.kern.ergebnisse(self.protokoll, self.vorher)
        return any(e.befehl in frei and e.urteil == SG.FOLGT for e in lauf.ergebnisse) or (
            self._speicher is not None and self._rahmen is not None
            and any(TE.belegt(self._speicher.daten, self._rahmen, b) for b in frei))

    def _hielt_merken(self, art: int, w: float, messungen: Messungen, beginn: float) -> None:
        """Der Akku blieb nach „Automatik offen“ bei ``w``, dem Befehl davor (``art``). ``beginn``: ``loop.time()``, ab der
        die Zeiten in ``messungen`` zählen."""
        self._hielt = (art, w)
        for t, akku in messungen:
            self._hielt_weiter(akku, beginn + t)

    def _hielt_weiter(self, w: float | None, zeit: float) -> None:
        """Eine Messung um ``zeit``. Nur die Messung zeigt, ob er noch hält: Die Uhr allein zählte einen mit, der eben
        zurückgefallen ist."""
        if self._hielt is not None and w is not None and abs(w - self._hielt[1]) <= 3 * SG.TOL_W:
            self._hielt_s = max(self._hielt_s, zeit - self._gesendet_zeit)

    def _haelt_noch(self) -> None:
        """Der Lauf ist zu Ende, und der Befehl aus ``_hielt`` gilt noch: Was jetzt zu tun ist, gehört ins Logbuch, und ein
        neuer Lauf hielte ihn für die Werte von vorher."""
        self._nachlauf_merken("noch_im_nachlauf")
        self._log(self._bleibt_text(self._faellt_zurueck([RUECKFALL_AUS[self._hielt[0]]])))

    def _aktiv(self) -> list[str]:
        """Funktionen der Akku-Steuerung auf „Aktiv“ (dann startet bzw. läuft der Test nicht)."""
        return FK.aktive(self.entry.runtime_data)

    async def _lesen(self, namen: tuple[str, ...]) -> tuple[dict[str, Any], str | None]:
        """Nur lesen, eine Verbindung. → (Werte, Fehler-Code)"""
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            werte, _fehlt, fehler, _ = await sma_lesen.durchgang(host, port, geraet, namen,
                                                                 funktionen=self.wr.art.funktionen)
        return werte, fehler

    async def _starten(self, teil: int) -> list[str]:
        sma = bool(self.wr is not None and self.wr.ist(WR_TYP_SMA))
        frisch, fehler, alter = None, None, None
        if sma and self.erlaubt:
            if self.wr.probe_zeit:
                alter = (dt_util.now() - self.wr.probe_zeit).total_seconds()
            frisch, fehler = await self._lesen(SG.VORHER)
        gruende = SG.vorbedingungen(sma=sma, erlaubt=self.erlaubt, laeuft=False, probe=self.wr.probe if sma else None,
                                    probe_alter_s=alter, frisch=frisch, fehler=fehler, aktiv=self._aktiv())
        if teil == 2 and sma and self.erlaubt:
            speicher = getattr(self.wr, "speicher", None)
            gruende = S2.vorbedingungen(
                gruende, netzladen=self.netzladen, schritt_s=self.schritt_s,
                offen_sperrt=speicher is not None and S2.offen_sperrt(speicher.daten, self.wr.rahmen()))
        gruende = self._nach_dem_lesen(gruende)
        if gruende:
            self.gruende, self._gruende_teil = gruende, teil
            self._melden()
            return gruende
        self._speicher_holen()
        self.teil = teil
        probe = self.wr.probe or {}
        gelesen = probe.get("werte") or {}
        self.vorher = {**{k: (frisch or {}).get(k) for k in SG.VORHER}, "modell": probe.get("modell"),
                       "firmware": probe.get("firmware") or gelesen.get("firmware"),  # nicht entschlüsselbar: roh
                       "rueckfall_art": gelesen.get("rueckfall_art"), "rueckfall_s": self.rueckfall_s,
                       "schritt_s": self.schritt_s}
        self.gruende, self.hinweis, self.protokoll = [], None, []
        self.zustand, self.start, self.ende = SG.LAEUFT, dt_util.now(), None
        self.anfragen, self._steht, self._hielt, self._hielt_s = 0, {}, None, 0.0
        self._satz, self._satz_ganz, self._etwas_begrenzt, self._schreibsperre = None, False, False, False
        self._task = self.entry.async_create_background_task(self.hass, self._lauf(), f"{DOMAIN}_sma_geraetetest")
        self._melden()
        return []

    # ---- eine Runde --------------------------------------------------------------------------------------------------

    async def _satz_schreiben(self, s: Schreiber, satz: dict[int, int], rueckweg: bool = False) -> None:
        """Einziger Weg zum Schreiber. Merkt sich, was am Wechselrichter stehen könnte (für den Rückweg)."""
        if not rueckweg:
            if self._abbruch is not None:  # Python vor 3.12 verschluckt den Abbruch, wenn gerade eine Antwort kommt
                raise asyncio.CancelledError
            if self._schreibsperre:
                raise _Abbruch("fehler", lambda sp: sprachen.satz(("Schreibsperre", "write lock"), __name__, sp))
        self._satz, self._satz_ganz = dict(satz), False
        self._etwas_begrenzt = self._etwas_begrenzt or satz != SG.AUTOMATIK_OFFEN
        vor = s.gesendet
        zuletzt: bool | None = None  # nahm er den letzten Wert an, den 2.0 sandte? None = keine Antwort
        try:
            await s.satz_schreiben(satz)
            zuletzt = self._satz_ganz = True
            self._satz_zeit = self.hass.loop.time()
        except Abgelehnt as a:
            zuletzt = self._vielleicht(a)
            raise
        finally:
            n = s.gesendet - vor
            self.anfragen += n
            for i, (reg, wert) in enumerate(reihenfolge(satz, s.laden_max_w)[:n] if n else (), 1):
                self._gesendet(reg, wert, True if i < n else zuletzt)

    async def _runde(self, satz: dict[int, int] | None, *, laden_max_w: int = ZWANG_MAX_W) -> dict[str, Any]:
        """Eine Verbindung: den Satz schreiben (falls angegeben), dann Ladestand und Leistungen lesen. ``laden_max_w``: mehr
        schreibt diese Verbindung nie zum Laden."""
        _t, host, port, geraet = self.wr.ziel
        funktionen = self.wr.art.funktionen
        werte: dict[str, Any] = {}
        async with self.wr._sperre:
            # Ohne Satz eine reine Lese-Verbindung (``Leser`` kann nicht schreiben)
            async with (sma_lesen.Leser(host, port, geraet) if satz is None else
                        Schreiber(host, port, geraet, laden_max_w=laden_max_w)) as s:
                if satz is not None:
                    try:
                        await self._satz_schreiben(s, satz)
                    except Abgelehnt as a:
                        raise _Abbruch("schreiben_abgelehnt", f"{a.register}: Modbus {a.code}", a.code) from a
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
        self._messung_zeit = self.hass.loop.time()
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
                            aus[str(reg)] = f"Modbus {a.code}"
        except _VERBINDUNG as e:
            aus["fehler"] = type(e).__name__
        return aus

    async def _fein(self, t0: float, dauer_s: float, takt_s: float) -> Messungen:
        """Alle ``takt_s`` Sekunden nur die Akku-Leistung, über eine Verbindung, bis ``dauer_s`` nach ``t0`` (loop.time).
        Reißt die Verbindung ab, bleibt es bei dem, was da ist; der Lauf misst danach ohnehin weiter."""
        _t, host, port, geraet = self.wr.ziel
        funktionen = self.wr.art.funktionen
        messungen: Messungen = []
        try:
            async with self.wr._sperre:
                async with sma_lesen.Leser(host, port, geraet) as l:
                    while (jetzt := self.hass.loop.time() - t0) < dauer_s:
                        w: dict[str, Any] = {}
                        for name in ("laden_w", "entladen_w"):
                            try:
                                w[name] = await l.wert(name, funktion=funktionen.get(name, 3))
                            except Ausnahme:
                                w[name] = None
                            if self._abbruch is not None:  # wie in ``_takt``
                                raise asyncio.CancelledError
                        if self._aktiv():
                            raise _Abbruch("aktiv")
                        ende = self.hass.loop.time() - t0
                        messungen.append((ende, SG.akku_w(w)))
                        await asyncio.sleep(max(0.0, min(takt_s - (ende - jetzt), dauer_s - ende)))
        except _VERBINDUNG:
            if self._abbruch is not None:
                raise asyncio.CancelledError from None
        return messungen

    async def _takt(self, fn: Callable[[], Awaitable[dict[str, Any]]], dauer_s: float, name: str,
                    mitten: dict[str, float] | None = None, genug: Callable[[Messungen], bool] | None = None, *,
                    zu_hoch: Callable[[float | None], bool] | None = None) -> tuple[Messungen, dict[str, list[Any]]]:
        """``fn`` alle ``NACHSCHREIBEN_S`` Sekunden, ``dauer_s`` lang (früher zu Ende, wenn ``genug``). Prüft je Runde die
        Abbruch-Gründe (``zu_hoch``: Vorgabe wie in Teil 1). → ((Sekunden, Akku-Leistung), Rohwerte je Name)"""
        if zu_hoch is None:
            def zu_hoch(w: float | None) -> bool:
                return SG.zu_hoch(name, w, self.vorher.get("akku_w_vorlauf"), mitten or {})
        t0 = self.hass.loop.time()
        messungen: Messungen = []
        roh: dict[str, list[Any]] = {k: [] for k in SG.LESEN}
        stumm = hoch = 0
        while (jetzt := self.hass.loop.time() - t0) < dauer_s:
            try:
                w = await fn()
            except _VERBINDUNG:
                w = {}
            if self._abbruch is not None:  # Python vor 3.12 verschluckt den Abbruch, wenn gerade eine Antwort kommt
                raise asyncio.CancelledError
            akku = SG.akku_w(w)
            stumm = stumm + 1 if akku is None or w.get("soc") is None else 0  # ohne Ladestand keine Untergrenze
            if stumm >= 2:
                raise _Abbruch("lesefehler")
            if (g := SG.abbrechen_wegen(w.get("soc"))) is not None:
                raise _Abbruch(g, f"{w.get('soc')} %")
            if self._aktiv():
                raise _Abbruch("aktiv")
            messungen.append((self.hass.loop.time() - t0, akku))
            self._hielt_weiter(akku, self.hass.loop.time())
            for k in SG.LESEN:
                roh[k].append(w.get(k))
            if akku is not None:  # eine Messung, die fehlt, entwarnt nicht
                hoch = hoch + 1 if zu_hoch(akku) else 0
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
        sp = self._sprache()
        schritt = sprachen.zitat(self.text(s.name, sp), sp)
        self._log(f"{self.schritt_nr}/{len(self.kern.SCHRITTE)} {schritt}: {SG.satz_text(s.satz)}"
                  + (sprachen.satz((", einmal", ", once"), __name__, sp) if s.einmal else "") + zusatz)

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
        if e.get("rueckfall_gemessen_s") is not None:
            t += sprachen.satz((", nach {dauer_s:.0f} s", ", after {dauer_s:.0f} s"), __name__, sp).format(
                dauer_s=e["rueckfall_gemessen_s"])
        t += T2.gemessen_text(e, self.text, sp)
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
        eintraege = {e["schritt"]: e for e in self.protokoll}
        for name, grund in SG.nachpruefen({k: e["ergebnis"] for k, e in eintraege.items()}, mitten):
            eintraege[name].update(ergebnis=SG.NICHT_PRUEFBAR, grund=grund, zuerst=SG.FOLGT)
            self._nachgeprueft(eintraege[name])

    async def _lauf(self) -> None:
        sp = self._sprache()
        try:
            self._log(sprachen.satz(
                ("startet: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {schritt_s} s, höchstens {max_w} W "
                 "erzwungen",
                 "starts: battery control stays on “Observe only”, {schritt_s} s per step, at most {max_w} W forced")
                if self.teil == 1 else
                ("startet Teil 2: Akku-Steuerung bleibt bei „Nur beobachten“, je Schritt {schritt_s} s, höchstens {max_w} W "
                 "erzwungen",
                 "starts part 2: battery control stays on “Observe only”, {schritt_s} s per step, at most {max_w} W forced"),
                __name__, sp).format(schritt_s=self.schritt_s, max_w=self.hoechstens_w))
            await self._vorlauf()
            await (T2.sma(self) if self.teil == 2 else self._schritte())
            if self.teil == 1 and SG.keiner_folgt({e["schritt"]: e["ergebnis"] for e in self.protokoll}):
                self.hinweis = "keiner_folgt"
                self._log(SG.text(self.hinweis, sp))
            self.zustand = SG.FERTIG
            self._log(sprachen.satz(("fertig", "finished"), __name__, sp))
        except asyncio.CancelledError:
            if (task := asyncio.current_task()) is not None and hasattr(task, "uncancel"):
                task.uncancel()  # den Rückweg noch schreiben dürfen (eigene, abgeschirmte Aufgabe)
            await self._abbrechen(self._abbruch or "neuladen", None)
            raise
        except _Abbruch as a:
            await self._abbrechen(a.grund, a.info, a.ausnahme)
        except Exception as e:  # noqa: BLE001 – jeder Fehler: aufhören zu schreiben
            _LOGGER.exception("SMA-Gerätetest")
            await self._abbrechen("fehler", type(e).__name__)
        finally:
            self._schreibsperre = True
            self.schritt_ende = None
            self.ende = dt_util.now()
            self._speichern()
            self._melden()

    async def _vorlauf(self) -> None:
        self._schritt_beginn(0, "vorlauf", SG.VORLAUF_S)
        self.vorher["roh"] = await self._roh()
        vorlauf, _ = await self._takt(lambda: self._runde(None), SG.VORLAUF_S, "vorlauf")
        self.vorher["akku_w_vorlauf"] = SG.mitte([w for _t, w in vorlauf if w is not None])

    async def _schritte(self) -> None:
        """Teil 1 nach dem Vorlauf."""
        vorher_w = self.vorher["akku_w_vorlauf"]
        mitten: dict[str, float] = {}  # Median je Schritt: was der Akku tut, wenn eine Richtung frei ist
        art = AUTOMATIK  # Betriebsart des letzten Befehls
        for nr, s in enumerate(SG.plan(self.netzladen, self.entladen), 1):
            self.schritt_nr = nr
            if s.name == SG.RUECKFALL:
                await self._rueckfall(s, mitten)
                if self._hielt is not None and self.protokoll[-1]["ergebnis"] != SG.FOLGT:  # sonst regelt er jetzt selbst
                    self._haelt_noch()
                break
            if s.ergebnis is not None:
                self.schritt = s.name
                self._eintrag(s.name, s.ergebnis, s.grund)
                continue
            self._schritt_beginn(nr, s.name, self.schritt_s)
            self._ankuendigen(s)
            beginn = self.hass.loop.time()
            messungen, roh = await self._takt(self._einmal(s) if s.einmal else lambda s=s: self._runde(s.satz),
                                              self.schritt_s, s.name, mitten)
            erg, grund, mitte = SG.urteil(s.name, vorher_w, SG.zweite_haelfte(messungen, self.schritt_s), mitten,
                                          [w for _t, w in messungen if w is not None])
            if mitte is not None:
                mitten[s.name] = mitte
            self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.satz.items()}, vorher_w=vorher_w,
                          mittel_w=mitte, **self._messwerte(messungen, roh, self.schritt_s / 2))
            if grund in ("offen_null", "offen_klein"):  # „offen“ wirkt nicht: der Rückweg schriebe genau diesen Wert
                self._schreibsperre = True
                raise _Abbruch(grund)
            if s.name != SG.ZURUECK:
                art = s.satz[BETRIEBSART]
            elif grund == "haelt_noch":
                self._hielt_merken(art, mitte, messungen, beginn)
            self._nachpruefen(mitten)

    def _einmal(self, s: SG.Schritt) -> Callable[[], Awaitable[dict[str, Any]]]:
        """Runde für „einmal schreiben, danach nur messen“. Kommt der Satz nicht ganz an, in der nächsten Runde noch
        einmal."""
        async def runde() -> dict[str, Any]:
            fertig = self._satz_ganz and self._satz == s.satz
            return await self._runde(None if fertig else s.satz)
        self._satz_ganz = False  # derselbe Satz aus einem Schritt davor zählt nicht
        return runde

    async def _rueckfall(self, s: SG.Schritt, mitten: dict[str, float]) -> None:
        """Schritt 8: Sperre einmal schreiben, dann nichts mehr und warten, bis der Akku von selbst wieder entlädt."""
        sp = self._sprache()
        if not SG.rueckfall_pruefbar(mitten):
            self.schritt = s.name
            self._eintrag(s.name, SG.NICHT_PRUEFBAR, "entlud_nicht")
            return
        dauer = float(self.rueckfall_s + SG.NACHLAUF_S)
        self._schritt_beginn(self.schritt_nr, s.name, dauer)
        self._ankuendigen(s, sprachen.satz(
            (", dann höchstens {dauer_s:.0f} s warten", ", then wait at most {dauer_s:.0f} s"),
            __name__, sp).format(dauer_s=dauer))
        beginn = self.hass.loop.time()
        messungen, roh = await self._takt(self._einmal(s), dauer, s.name, mitten,
                                          genug=lambda m: SG.rueckfall_zeit(m) is not None)
        ab = self._satz_zeit - beginn  # gemessen wird ab dem letzten Schreiben, nicht ab dem Schrittbeginn
        danach = None
        if SG.rueckfall_zeit(messungen) is None:  # kein Rückfall gesehen: die Sperre nicht stehen lassen
            self._log(sprachen.satz(("kein Rückfall gemessen: einmal „Automatik mit offenen Grenzen“, danach nichts mehr",
                                     "no fallback measured: “Automatic with open limits” once, nothing after that"),
                                    __name__, sp))
            offen = SG.Schritt(SG.ZURUECK, dict(SG.AUTOMATIK_OFFEN), einmal=True)
            m, _ = await self._takt(self._einmal(offen), 2 * SG.VORLAUF_S, s.name, mitten)
            danach = SG.zweite_haelfte(m, 2 * SG.VORLAUF_S)
        erg, grund, zeit = SG.urteil_rueckfall(messungen, danach)
        self._eintrag(s.name, erg, grund, geschrieben={str(r): w for r, w in s.satz.items()},
                      rueckfall_gemessen_s=None if zeit is None else round(zeit - ab), aufgehoben=danach is not None,
                      danach_w=SG.mitte(danach or []), **self._messwerte(messungen, roh, 0.0))

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def _rueckweg_noetig(self) -> bool:
        """Muss nach einem Abbruch noch einmal „Automatik offen“ hin? Nicht in Schritt 1 (dort stand nie etwas anderes),
        nicht nach einer Schreibsperre und nicht, wenn genau dieser Satz schon ganz geschrieben ist."""
        if self._schreibsperre or not self._etwas_begrenzt:
            return False
        return not (self._satz_ganz and self._satz == SG.AUTOMATIK_OFFEN)

    async def _abbrechen(self, grund: str, info: str | Callable[[str], str] | None, ausnahme: int | None = None) -> None:
        """Ab hier nichts mehr schreiben außer höchstens einmal dem Rückweg."""
        self.zustand = SG.ABBRUCH
        self.gruende, self._gruende_teil = [grund], self.teil
        eintrag: dict[str, Any] = {"schritt": self.schritt, "ergebnis": SG.ABGEBROCHEN, "grund": grund,
                                   "info": info_text(info, sprachen.logsprache(self.hass.config.language)),
                                   "ausnahme": ausnahme, "zeit": dt_util.now().isoformat(timespec="seconds"),
                                   "rueckweg": "nicht_noetig"}
        self._haelt_beim_abbruch(SG.akku_w(self.wr.werte), self._soll_w(), 3 * SG.TOL_W)
        gesperrt, noetig = self._schreibsperre, self._rueckweg_noetig()
        self._schreibsperre = True  # ab jetzt schreibt nur noch der Rückweg
        if noetig:
            self._nachlauf_vormerken()
            try:
                await self._zu_ende(self._rueckweg())
                eintrag["rueckweg"] = "geschrieben"
            except Abgelehnt as a:
                eintrag.update(rueckweg="abgelehnt", rueckweg_info=f"{a.register}: Modbus {a.code}")
            except (*_VERBINDUNG, asyncio.CancelledError) as e:
                eintrag.update(rueckweg="fehler", rueckweg_info=type(e).__name__)
            gilt = self._steht and (eintrag["rueckweg"] != "geschrieben" or self._hielt is not None)
            self._nachlauf_merken("noch_im_nachlauf" if gilt else None)
        else:
            if gesperrt:
                eintrag["rueckweg"] = "gesperrt"
            # „Automatik offen“ gilt noch, vielleicht als Sperre, oder es wirkte schon vorher nicht
            if self._steht and (gesperrt or self._hielt is not None or not self._offen_frei()):
                self._nachlauf_merken("noch_im_nachlauf", self._gesendet_zeit)
        self.protokoll.append(eintrag)
        texte = {
            "geschrieben": (", einmal „Automatik mit offenen Grenzen“ geschrieben, danach nichts mehr",
                            ", wrote “Automatic with open limits” once, nothing after that"),
            "nicht_noetig": (", danach nichts mehr geschrieben", ", nothing written after that"),
            "gesperrt": (", nichts mehr geschrieben", ", nothing more written"),
        }
        sp, weg = self._sprache(), eintrag["rueckweg"]
        t = sprachen.satz(("abgebrochen: ", "aborted: "), __name__, sp) + self.text(grund, sp)
        t += f" ({info_text(info, sp)})" if info else ""
        t += sprachen.satz(texte[weg] if weg in texte else
                           (", „Automatik mit offenen Grenzen“ kam nicht ganz an",
                            ", “Automatic with open limits” did not get through completely"),
                           __name__, sp)
        if self._hielt is not None or weg not in ("geschrieben", "nicht_noetig"):
            t += ". " + (self._bleibt_text(self._faellt_zurueck()) if self._steht else self._nichts_text())
        self._log(t)

    async def _rueckweg(self) -> None:
        """Einmal „Automatik offen“. Lehnt der Wechselrichter einen Wert ab, folgt keiner mehr."""
        _t, host, port, geraet = self.wr.ziel
        async with self.wr._sperre:
            async with Schreiber(host, port, geraet) as s:
                await self._satz_schreiben(s, dict(SG.AUTOMATIK_OFFEN), rueckweg=True)
