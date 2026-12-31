"""Vollladen-Wächter in Home Assistant (Baustein 2, Z-033 im Backlog 2.0).

Hängt den Ablauf aus vollladen_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Warten,
Stufen und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Vollladen“. Gemeinsam mit der Steuerung:
Akku-Modus, Ziel, Ladeleistung, Höchstdauer, Schalter „Laden & Halten“; die Meldung geht wie die der Steuerung.
Aus Laden & Halten (nur gelesen, keine eigene Einstellung): die gemerkte Notstromreserve und der Merker der Entladesperre – so
lange räumt es noch auf, und der Wächter wartet (1.x B-189, Z-142). Eigen: Ladestand des BMS (leer = der der Steuerung; Z-173),
höchste Zelle, die Helfer des Wächters (Stufe, Tage, „zuletzt voll“, Eingriff, Merker, Feineinstellungen, Aussetzen) und
„Sanftes Netzladen“.

**Zwei Stufen:** Der Helfer „Stufe Vollladen“ von 1.x bleibt der Schalter der Karte (Aus / Nur erinnern / Aktiv). Die
Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation „Vollladen“ an ist
(Z-031) – auch keine handgeschriebene, die den Merker oder den Eingriff des Wächters nennt.

**Kostal und SMA (Z-218):** Dort erinnert „Aktiv“ nur, bis der Besitzer es im Dialog erlaubt hat und ein erster Lauf mit dem Knopf
„Vollladen jetzt starten (dabeibleiben)“ bis zum Ende ging. Was dagegen spricht, fragt der Kern bei ``vollladen_wr`` nach; dort
steht auch, wann über 95/90 % geladen werden darf.

**Wie Home Assistant (mode: queued, max: 10).** Prüfzeit und Vorankündigung sind Vorlagen mit ``now()``: HA rechnet sie zu
jeder vollen Minute neu (ausloeser_treiber.py).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import logging
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from . import altbestand
from . import steuern_kern as SK
from . import vollladen_kern as VL
from . import vollladen_wr_kern as VW
from .ablauf import Aufruf, Ausloeser, Meldung, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_KNOEPFE_LINK, CONF_VOLLLADEN_PRUEFZEIT, CONF_VOLLLADEN_STUFE, CONF_WR_TYP, DOMAIN, HALTEN_ROLLEN,
                    STEUER_ROLLEN, STUFE_AKTIV, STUFE_AUS, VOLLLADEN_EINSTELLUNGEN, VOLLLADEN_GEMEINSAM, VOLLLADEN_PFLICHT_GEMEINSAM,
                    VOLLLADEN_PRUEFZEIT, VOLLLADEN_ROLLEN, WR_LESEN_TYPEN)
from .sprachen import logsprache
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)

# Was Laden & Halten noch zurückzustellen hat: Option → (Feld in vollladen_kern.VollladenRollen, Vorgabe) – dieselben Entitäten wie dort
_VON_HALTEN = {"lh_vorher": ("halten_vorher", HALTEN_ROLLEN["lh_vorher"][1]),
               "st_merker": ("halten_sperre", STEUER_ROLLEN["st_merker"][1])}


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> str | None:
    """Vorgabe einer eigenen Rolle; Ladestand: der der Steuerung."""
    if opt == "vl_soc":
        return options.get("st_soc") or STEUER_ROLLEN["st_soc"][1]
    return VOLLLADEN_ROLLEN[opt][1]


def vollladen_rollen(options: dict[str, Any]) -> VL.VollladenRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in VOLLLADEN_GEMEINSAM.items():
        wert = str(options.get(opt) or STEUER_ROLLEN[opt][1] or "").strip() or None
        if not wert and opt in VOLLLADEN_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in VOLLLADEN_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, vorgabe) in _VON_HALTEN.items():
        werte[feld] = str(options.get(opt) or vorgabe or "").strip() or None
    return VL.VollladenRollen(**werte)


def _zahl(x: Any) -> Any:
    """Wie eine Zahl aus der Oberfläche von HA (JavaScript): ganz, wenn sie ganz ist (so steht sie im Blueprint)."""
    return int(x) if x == int(x) else x


def pruefzeit(options: dict[str, Any]) -> str:
    """Prüfzeit „HH:MM:SS“ des Vollladen-Wächters aus den Optionen, sonst die Vorgabe (der Zeitplan liest sie auch)."""
    zeit = str(options.get(CONF_VOLLLADEN_PRUEFZEIT) or VOLLLADEN_PRUEFZEIT).strip()
    if len(zeit) == 5:
        zeit += ":00"
    if not VL.UHR.match(zeit[:5]) or len(zeit) != 8:
        zeit = VOLLLADEN_PRUEFZEIT
    return zeit


def neuer_versuch_tage(options: dict[str, Any]) -> Any:
    """„Neuer Versuch“ (Tage) des Wächters aus den Optionen, wie er ihn ohne Feinwert n der Karte nimmt (B-156: Zeitplan,
    Winter-Schonung, Ausgleichs-Halten und Netzladen nach Strompreis rechnen damit seine Sperre mit)."""
    return vollladen_einstellungen(options, None).neuer_versuch


def ohne_steuerung(hass: HomeAssistant, options: dict[str, Any]) -> bool:
    """Kostal, SMA oder Sungrow gewählt und kein anderer Speicher-Steuermodus eingetragen: 2.0 schreibt nichts an den
    Wechselrichter (Z-132). Mit einem fremden Steuermodus (z. B. fronius_modbus neben einem SMA) steuert 2.0 wie sonst."""
    if options.get(CONF_WR_TYP) not in WR_LESEN_TYPEN:
        return False
    sm = str(options.get("st_steuermodus") or "").strip()
    eintrag = er.async_get(hass).async_get(sm) if sm else None
    return not sm or (eintrag is not None and eintrag.platform == DOMAIN)


def vollladen_einstellungen(options: dict[str, Any], sprache_code: str | None, ohne: bool = False) -> VL.VollladenEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in VOLLLADEN_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = _zahl(x)
    return VL.VollladenEinstellungen(**e, pruefzeit=pruefzeit(options), sprache=sprache(sprache_code),
                                     link=str(options.get(CONF_KNOEPFE_LINK) or "").strip(), ohne_steuerung=ohne)


class VollladenTreiber(AusloeserTreiber):
    """Vollladen-Wächter: lädt den Akku alle paar Wochen einmal voll (oder erinnert daran)."""

    NAME = "Vollladen"
    MELDUNG = "akku_vollladen"
    MELDEZIEL = "vollladen"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_VOLLLADEN_STUFE)

    @property
    def nur_erinnern(self) -> bool:
        """Ohne steuerbaren Wechselrichter (Kostal, SMA, Sungrow) erinnert der Wächter nur, auch bei „Aktiv“ (Z-132). Das gilt auch,
        solange er aus ist: Die Karte fragt vor „Aktiv“ nach und soll dann kein Laden versprechen (Z-242)."""
        ohne = self.kern.e.ohne_steuerung if self.kern is not None else ohne_steuerung(self.hass, self.entry.options)
        voll = self._voll_am_wr() if ohne else None
        return ohne and not (voll is not None and voll.laedt_selbst)

    def _am_wr(self) -> Any:
        """``vollladen_wr.WrVollladen``, wenn das Laden über den eigenen Kostal oder SMA geht, sonst None."""
        if self.kern is None or not self.kern.e.ohne_steuerung:
            return None
        return self._voll_am_wr()

    def _voll_am_wr(self) -> Any:
        return getattr(getattr(self._wr(), "steuern", None), "voll", None)

    def alte(self) -> list[str] | None:
        return altbestand.alte_vollladen(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (SK.OPT_VOLL, CONF_VOLLLADEN_STUFE, CONF_VOLLLADEN_PRUEFZEIT, CONF_KNOEPFE_LINK, CONF_WR_TYP, "st_steuermodus", "st_soc",
                *VOLLLADEN_GEMEINSAM, *_VON_HALTEN, *VOLLLADEN_ROLLEN, *VOLLLADEN_EINSTELLUNGEN)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = vollladen_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Vollladen: Entitäten im Dialog unvollständig – der Wächter bleibt aus")
            return False
        ohne = ohne_steuerung(self.hass, o)
        if ohne:  # „Sanftes Netzladen“ kann hier nichts senken: Das macht der Wächter selbst
            r = replace(r, sanft=None)
        self._kern_setzen(VL.Vollladen(r, vollladen_einstellungen(o, self.hass.config.language, ohne)))
        if (voll := self._am_wr()) is not None:
            self.kern.hindernisse = lambda _w, ab: self._hindernisse(voll, ab)
            self.kern.hoechstens_w = lambda: voll.hoechstens_w
        return True

    # ---- Kostal und SMA (Z-218) -------------------------------------------------------------------------------------

    @callback
    def _beim_start(self, _hass: HomeAssistant) -> None:
        super()._beim_start(_hass)
        if (voll := self._am_wr()) is not None and self.wirksam() == STUFE_AKTIV:
            voll.nach_dem_laden(self.kern.r)

    def _hindernisse(self, voll: Any, ab: datetime, hand: bool = False) -> list[str]:
        k = self.kern
        s = k.schnappschuss(self.welt, Ausloeser(VL.KNOPF)).daten  # mit den Feineinstellungen der Karte
        return voll.hindernisse(k.r, ab=ab, leistung_w=float(s.charge_power), endleistung_w=float(s.taper_power),
                                kapazitaet=float(k.e.kapazitaet), pruefzeit=None if hand else s.check_time[:5])

    @callback
    def von_hand(self, user_id: str | None) -> list[str]:
        """Knopf „Vollladen jetzt starten (dabeibleiben)“. → was dagegen spricht (Codes aus ``vollladen_wr_kern``); leer = gestartet"""
        voll = self._am_wr()
        if voll is None or self.wirksam() != STUFE_AKTIV:
            return ["stufe"]
        aus = ["laeuft"] if self.beschaeftigt else self.kern.knopf_dagegen(self.welt)
        if "laeuft" not in aus:
            aus = self._hindernisse(voll, self.welt.jetzt(), hand=True) + aus
        if not aus:
            self.feuern(Ausloeser(VL.KNOPF, user_id=user_id))
        return aus

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        voll = self._am_wr() if self.wirksam() == STUFE_AKTIV else None
        if voll is None:
            return await super()._aufruf(s, ctx)
        r, lauf = self.kern.r, self._aktuell.id if self._aktuell is not None else None
        beginnt = (s.dienst, s.entity_id) == ("input_boolean.turn_on", r.eingriff)
        if beginnt:  # vor dem Schalten: Gleich danach kommt der Akku-Modus
            voll.beginnt(lauf == VL.KNOPF)
        elif s.entity_id == r.modus and s.daten.get("option") == VL.AUTOMATIK and lauf in ("grenze", "begonnen", "takt"):
            voll.zelle_zu_hoch()
        try:
            erg = await super()._aufruf(s, ctx)
        except BaseException:
            if beginnt:
                voll.verwerfen()
            raise
        if (s.dienst, s.entity_id) == ("input_boolean.turn_off", r.eingriff):
            voll.aufgeraeumt()
        return erg

    async def _melde(self, m: Meldung) -> None:
        voll = self._am_wr() if self.wirksam() == STUFE_AKTIV and m.anlass == "ende" else None
        if voll is not None and (codes := voll.abschliessen(self.kern.r)):
            def mit(text: str, sp: str) -> str:
                return " ".join([text, *(VW.text(c, sp) for c in codes)])

            sp = self.kern.e.sprache
            m = replace(m, text=mit(m.text, sp), log=(m.log[0], mit(m.log[1], logsprache(sp))) if m.log else m.log)
        await super()._melde(m)

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
