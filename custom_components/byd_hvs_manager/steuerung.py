"""Akku-Steuerung in Home Assistant (Baustein 1, Z-030/Z-031/Z-032 im Backlog 2.0).

Hängt den Ablauf aus steuerung_kern.py an Home Assistant: dieselben Auslöser wie der Blueprint (Zustände, Vorlagen,
Uhrzeit des Endes, Start, alle 5 Minuten). Schlange, Schreiben, Stufen und Schatten: treiber.py. Was nebeneinander läuft
(``Zugleich``: Zusatz-Aktionen und Meldung, B-178/B-180), treibt dieser Treiber selbst.

**Aktiv** gilt nur, solange keine alte Automation „Akku-Steuerung“ an ist (Z-031) – sonst bleibt es bei „Nur
beobachten“, und ein Hinweis unter „Reparaturen“ nennt sie (pruefung.py, hinweise.py).
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import replace
from datetime import datetime
from functools import partial
import logging
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry
from homeassistant.util import dt as dt_util

from . import altbestand
from . import steuerung_kern as SK
from .ablauf import Aufruf, Ausloeser, Lauf, Logbuch, Meldung, Pause, Warte, sprache
from .const import (CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, CONF_STEUER_STUFE, CONF_STEUER_ZIEL, DOMAIN,
                    STEUER_OPTIONEN, STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, STUFEN)
from .treiber import HAWelt, Treiber, Verbund

_LOGGER = logging.getLogger(__name__)
_OFFEN = f"{DOMAIN}_offen"  # hass.data: was beim Aushängen noch offen war (übersteht das Neuladen des Eintrags)
OFFEN_S = 60  # so lange gilt es noch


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


def stufe(options: dict[str, Any], schluessel: str = CONF_STEUER_STUFE) -> str:
    s = options.get(schluessel, STUFE_AUS)
    return s if s in STUFEN else STUFE_AUS


class SteuerWelt(HAWelt):
    """Die Sicht auf Home Assistant, dazu ob jemand anderes gestellt hat (``steuerung_kern.SteuerWelt``, 1.x B-276)."""

    treiber: Steuerung

    def gestellt(self, entity_id: str | None, modus: str) -> bool:
        if (s := self.verbund.sichtbar(self.treiber, entity_id)) is not None:
            return s.wer is not self.treiber
        st = self._stand(entity_id)
        if st is None:
            return False
        c, wechsel = st.context, self._stand(modus)
        if c.user_id is not None or (wechsel is not None and c.parent_id == wechsel.context.id):
            return True
        if c.id in self.treiber.eigene or (wechsel is not None and c.id == wechsel.context.id):
            return False  # der Lauf, der den Modus beendet hat: Der Wechselrichter meldet danach vielleicht etwas anderes
        return (c.parent_id == self.verbund.kennung  # eine andere Funktion von 2.0
                or any(c.id == a.context.id for a in self.hass.states.async_all("automation")))


class Steuerung(Treiber):
    """Grundsteuerung (Modus, Leistung, Ziel, Ende)."""

    NAME = "Akku-Steuerung"
    MELDUNG = "akku_steuerung"
    WR_FREI = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, verbund: Verbund | None = None) -> None:
        super().__init__(hass, entry, verbund or Verbund(hass))
        self.welt = SteuerWelt(self.verbund, self)
        self.eigene: deque[str] = deque(maxlen=20)  # Kontexte der letzten eigenen Läufe
        self._ende_ab = None
        self._geprueft: int | None = None  # Minute der letzten 5-Minuten-Prüfung
        self._erreicht: Ausloeser | None = None  # der Lauf „modus“, in dem der Steuermodus schon gepasst hat
        self.abgelehnt = False  # den letzten Aufruf hat 2.0 selbst abgelehnt, und das meldet es auch; setzt ``wr_steuern``

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options)

    def alte(self) -> list[str] | None:
        """Eingeschaltete alte Automationen „Akku-Steuerung“; None = nicht prüfbar."""
        return altbestand.alte_steuerung(self.hass)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_STEUER_STUFE, CONF_STEUER_ZIEL, CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, *STEUER_ROLLEN, *STEUER_OPTIONEN)
        return tuple(str(o.get(k)) for k in keys)

    # ---- Neu einhängen, während ein Lauf offen ist -------------------------------------------------------------------
    # Wird der Dialog gespeichert oder der Eintrag neu geladen, endet der laufende Lauf, und die Schlange ist leer. „start“
    # gleicht erst ab, wenn der Akku-Modus 2 Minuten steht – so lange lüde oder entlüde der Akku weiter, obwohl „Automatik“
    # dasteht (Z-119). Darum kommt ein offener Wechsel gleich nach dem Einhängen wieder dran, vor „start“ (Z-126).

    def _offen(self) -> list[Ausloeser]:
        """Was noch nicht beim Wechselrichter ist: der letzte Moduswechsel, sonst die Leistung. Nur echte Auslöser."""
        if self.kern is None:
            return []
        r = self.kern.r
        alle = [a for a in (*reversed(self._schlange), self._aktuell) if a is not None and not a.gedacht]
        da = self._aktuell is not None and self._aktuell is self._erreicht  # der Steuermodus stand schon richtig
        for a in alle:
            if a.id == "modus" and not (da and a is self._aktuell):
                # hat der abgebrochene Lauf den Modus beendet, fehlen vielleicht „auto“ oder die Zusatz-Aktionen (B-178)
                return [replace(a, daten=SK.NACHHOLEN)]
        if (a := next((a for a in alle if a.id == "leistung"), None)) is not None:
            return [a]
        if da and not self._aktuell.gedacht:  # die Leistung kommt im selben Lauf erst nach dem Steuermodus
            return [Ausloeser("leistung", r.leistung)]
        return []

    def _offen_holen(self) -> list[Ausloeser]:
        zeit, modus, offen = self.hass.data.get(_OFFEN, {}).pop(self.entry.entry_id, (0.0, None, []))
        if (self.wirksam() != STUFE_AKTIV or self.kern.r.modus != modus or self.hass.loop.time() - zeit > OFFEN_S):
            return []
        return offen

    def _entfaellt(self, a: Ausloeser) -> bool:
        """Prüfung und Start entfallen, solange ein Moduswechsel wartet: Sie sähen den neuen Akku-Modus mit dem alten „Ende“ und
        stellten ihn mit „Höchstdauer abgelaufen“ gleich wieder zurück. Der Lauf „modus“ gleicht ohnehin ab. Bewusste
        Abweichung: Eine Automation sieht ihre Schlange nicht (Z-126)."""
        return a.id in ("start", "pruefung") and any(x.id == "modus" for x in self._schlange)

    @callback
    def ausloesen(self, a: Ausloeser) -> None:
        super().ausloesen(replace(a, gedacht=True) if self.kern is not None and self.wirksam() != STUFE_AKTIV else a)

    def _steht(self) -> None:
        """Im Lauf „modus“ merken, dass der Steuermodus einmal gepasst hat: Danach darf ihn eine andere Funktion stellen."""
        k, a = self.kern, self._aktuell
        if k is not None and a is not None and a.id == "modus" and k.passt(self.welt):
            self._erreicht = a

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        if isinstance(s, SK.Zugleich):
            return await self._zugleich(s, ctx)
        if ctx.id not in self.eigene:
            self.eigene.append(ctx.id)
        self.abgelehnt = False
        ok = await super()._aufruf(s, ctx)
        self._steht()
        return ok

    async def _zugleich(self, s: SK.Zugleich, ctx: Context) -> bool:
        """``parallel:`` (B-178, B-180) wie Home Assistant: alle Zweige zugleich, und erst, wenn alle fertig sind, beendet der erste
        Fehler den Lauf. So hält eine hängende Meldung die Zusatz-Aktionen nicht auf und umgekehrt. Wird der Lauf angehalten,
        enden auch die Zweige."""
        kern = self.kern
        for err in await asyncio.gather(*(self._zweig(z, kern, ctx) for z in s.zweige), return_exceptions=True):
            if isinstance(err, BaseException):
                raise err
        return True

    async def _zweig(self, gen: Lauf, kern: SK.Grundsteuerung | None, ctx: Context) -> None:
        """Einen Zweig treiben wie ``Treiber._lauf`` den ganzen Lauf."""
        wert: Any = None
        try:
            while self.kern is kern:  # sonst angehalten
                try:
                    schritt = gen.send(wert)
                except StopIteration:
                    return
                wert = None
                if isinstance(schritt, Aufruf):
                    wert = await self._aufruf(schritt, ctx)
                elif isinstance(schritt, Pause):
                    await asyncio.sleep(schritt.sekunden)
                elif isinstance(schritt, Warte):
                    wert = await self._warte(schritt.bedingung, schritt.timeout)
                elif isinstance(schritt, Meldung):
                    await self._melde(schritt)
                elif isinstance(schritt, Logbuch):
                    self._log(schritt.name, self._zeile(schritt.text), schritt.entity_id)
                else:
                    raise TypeError(f"unbekannter Schritt {type(schritt).__name__}")
        finally:
            gen.close()

    async def _melde(self, m: Meldung) -> None:
        """Nach einer Ablehnung durch 2.0 steht der Akku-Modus wieder auf „Automatik“: „versucht es alle 5 Minuten wieder“
        stimmte nicht, und warum es nicht ging, ist schon gemeldet."""
        if m.anlass == "fehler" and self.abgelehnt:
            return
        await super()._melde(m)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Akku-Steuerung: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        self.kern = SK.Grundsteuerung(r, optionen(o), SK.SteuerEinstellungen(
            erlaubt=SK.erlaubte(o.get(CONF_STEUER_ERLAUBT)), skript=(str(o.get(CONF_STEUER_SKRIPT) or "").strip() or None),
            sprache=sprache(self.hass.config.language)))
        self.beobachtet = {e for e in (*self.kern.beobachtet(), r.halten, r.merker, r.bremse) if e}
        return True

    def _einhaengen(self) -> None:
        self.kern.vorlagen_start(self.welt)
        self._zeitgeber(self._pruefung, minute="/5", second=0)
        self._ende_planen()

    @callback
    def async_stop(self) -> None:
        if self._ende_ab:
            self._ende_ab()
            self._ende_ab = None
        self._geprueft = None
        if offen := self._offen():
            self.hass.data.setdefault(_OFFEN, {})[self.entry.entry_id] = (self.hass.loop.time(), self.kern.r.modus, offen)
        self._erreicht = None
        super().async_stop()

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["name"], self.kern.r.modus) if self.kern else (self.NAME, None)

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    @callback
    def _ausloeser(self, eid: str, alt: str | None, neu: str | None, name: str | None, user_id: str | None,
                   eltern: str | None, nur_attribute: bool) -> None:
        self._steht()
        for a in self.kern.ausloeser_zustand(eid, alt, neu, name, user_id):
            if self.kern.wirkt(a):
                self.ausloesen(a)
        if eid == self.kern.r.ende:
            self._ende_planen()
        self._vorlagen()

    @callback
    def _vorlagen(self) -> None:
        for a in self.kern.ausloeser_vorlagen(self.welt):
            self.ausloesen(a)

    @callback
    def _pruefung(self, now: datetime) -> None:
        minute = int(now.timestamp() // 60)
        if self._geprueft != minute:  # neben der alten Automation kommt der Takt zweimal (_zeitgeber)
            self._geprueft = minute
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
            self._ende_ab = self._zum_zeitpunkt(zeit, partial(self._ende, zeit))

    @callback
    def _ende(self, geplant: datetime) -> None:
        self._ende_ab = None
        ts = self.kern.ende_zeitpunkt(self.welt) if self.kern else None
        if ts is None or abs(ts - geplant.timestamp()) >= 1:  # wie HA: gilt der Zeitpunkt, den der Helfer jetzt hat
            self._ende_planen()
            return
        self.ausloesen(Ausloeser("ende"))

    @callback
    def _neu_einplanen(self) -> None:
        self._ende_planen()
        self._vorlagen()
