"""Vollladen über einen Kostal oder SMA in Home Assistant (Z-218). Die Regeln stehen in ``vollladen_wr_kern``.

Verbindet den Vollladen-Wächter (``vollladen``) mit dem Schreib-Takt (``wr_steuern``), der dieses Objekt als ``voll`` hält:

- Der Wächter fragt, was gerade dagegen spricht (``hindernisse``), und meldet, wann sein Eingriff beginnt und endet.
- Der Takt fragt in jeder Runde, ob er über 95/90 % laden darf (``runde``). Ein Helfer, den jeder stellen kann, genügt dafür nicht:
  Es zählt der ``Lauf``, den nur der Wächter beginnt.

Der ``Lauf`` steht in ``hass.data``: So übersteht er das Neuladen des Eintrags, einen Neustart nicht.
"""

from __future__ import annotations

from datetime import datetime
import logging
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_event_next
from homeassistant.util import dt as dt_util

from . import steuern_kern as SK
from . import steuerung_kern as AK
from . import testergebnisse as TE
from . import vollladen_wr_kern as VW
from .const import DOMAIN, STUFE_AKTIV

_LOGGER = logging.getLogger(__name__)
_LAUF = f"{DOMAIN}_vollladen_wr"  # hass.data: Eintrag → Lauf


def _zahl(x: Any) -> float | None:
    try:
        z = float(x)
    except (TypeError, ValueError):
        return None
    return z if math.isfinite(z) else None


class WrVollladen:
    """Eines je Eintrag mit Kostal oder SMA, auch ohne das Häkchen: Dann lehnt es alles ab."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, steuern: Any) -> None:
        self.hass, self.entry, self.steuern = hass, entry, steuern
        o = dict(entry.options)  # wie geladen: Ein geändertes Häkchen lädt den Eintrag neu
        self.erlaubt = steuern.erlaubt and o.get(SK.OPT_VOLL) is True
        self._gemeldet: bool | None = None  # ``laedt_selbst``, wie die Karte es zuletzt erfuhr

    # ---- Stand -------------------------------------------------------------------------------------------------------

    @property
    def lauf(self) -> VW.Lauf | None:
        return self.hass.data.get(_LAUF, {}).get(self.entry.entry_id)

    def _lauf_setzen(self, lauf: VW.Lauf | None) -> None:
        alle = self.hass.data.setdefault(_LAUF, {})
        if lauf is None:
            alle.pop(self.entry.entry_id, None)
        else:
            alle[self.entry.entry_id] = lauf

    @property
    def erster_lauf(self) -> dict[str, Any] | None:
        """Was vom letzten Vollladen gespeichert ist, das an diesem Gerät bis zum Ende ging."""
        wr = self.steuern.wr
        rahmen = wr.rahmen()
        return TE.voll(wr.speicher.daten, rahmen) if wr.speicher is not None and rahmen is not None else None

    @property
    def laedt_selbst(self) -> bool:
        """Zählt das Vollladen als Funktion, die steuert? Sonst erinnert es nur, und der Gerätetest darf laufen."""
        return self.erlaubt and (self.laedt or self.erster_lauf is not None)

    def nachsehen(self) -> None:
        """``laedt_selbst`` hängt am gespeicherten Lauf, an der Lese-Probe und daran, ob es gerade lädt. Wechselt es, soll die
        Karte das gleich zeigen (Z-235)."""
        if (neu := self.laedt_selbst) == self._gemeldet:
            return
        self._gemeldet = neu
        if self.steuern.bei_freigabe is not None:
            self.steuern.bei_freigabe()

    @property
    def laedt(self) -> bool:
        """Lädt gerade das Vollladen?"""
        return self.lauf is not None and not self.lauf.vorbei and self.steuern.takt.modus == SK.LADEN

    @property
    def hoechstens_w(self) -> float | None:
        """Höchste Leistung fürs Laden, die der Gerätetest gezeigt hat."""
        return self.steuern.takt.freigabe.befehle.get(SK.LADEN)

    def _treiber(self) -> Any:
        return getattr(self.entry.runtime_data, "vollladen", None)

    def _wert(self, eid: str | None) -> float | None:
        st = self.hass.states.get(eid) if eid else None
        return _zahl(st.state) if st is not None else None

    def _soc(self, r: Any) -> float | None:
        """Der größere Ladestand von BMS und Akku-Steuerung."""
        st = getattr(getattr(self.entry.runtime_data, "steuerung", None), "kern", None)
        werte = [self._wert(r.soc), self._wert(getattr(getattr(st, "r", None), "soc", None))]
        return max((w for w in werte if w is not None and 0 <= w <= 100), default=None)

    def _zelle(self, r: Any) -> tuple[float | None, float]:
        """(höchste Zelle in V, wie lange der Wert her ist). Der Sensor von 2.0 und eine Vorlage schreiben nur, wenn sich etwas ändert:
        Darum zählt auch, wann byd_hvs das Modul zuletzt gemeldet hat, das am längsten zurückliegt."""
        st = self.hass.states.get(r.zelle_max)
        if st is None or (v := _zahl(st.state)) is None or v <= 0:
            return None, math.inf
        jetzt = dt_util.utcnow()
        kennzahlen = getattr(self.entry.runtime_data, "kennzahlen", None)
        module = [self.hass.states.get(e) for e in kennzahlen.modul_sensoren()[1].values()] if kennzahlen is not None else []
        zeiten = [(jetzt - m.last_reported).total_seconds() for m in module if m is not None and m.attributes.get("cell_voltages")]
        return v, min((jetzt - st.last_reported).total_seconds(), max(zeiten, default=math.inf))

    # ---- Für den Wächter ---------------------------------------------------------------------------------------------

    def hindernisse(self, r: Any, *, ab: datetime, leistung_w: float, endleistung_w: float, kapazitaet: float,
                    pruefzeit: str | None) -> list[str]:
        """Warum das Vollladen gerade nicht selbst lädt; leer = es darf. ``r``: seine Rollen, ``ab``: wann es begänne,
        ``pruefzeit``: None = jemand startet es von Hand und bleibt dabei. Dann gelten Nacht und erster Lauf nicht."""
        if not self.erlaubt:  # „ohne“: 2.0 steuert diesen Wechselrichter gar nicht
            return ["haekchen" if self.steuern.erlaubt else "ohne"]
        aus, takt, hand = [], self.steuern.takt, pruefzeit is None
        if not takt.freigabe.frei or SK.LADEN not in takt.freigabe.befehle:
            aus.append("nicht_frei")
        elif takt.sperre is not None:
            aus.append("gesperrt")
        if self.steuern.wr._test_laeuft():
            aus.append("test")
        if not self.steuern.akku_steuerung_gilt():
            aus.append("steuerung")
        zelle, alter_s = self._zelle(r)
        if zelle is None or alter_s > VW.ZELLE_WEG_S:
            aus.append("zelle")
        if (soc := self._soc(r)) is None:
            aus.append("soc")
        if hand:
            if soc is not None and soc >= takt.werte.laden_ende_soc:
                aus.append("soc_hoch")
            return aus
        if "nicht_frei" not in aus and self.erster_lauf is None:
            aus.append("erster_lauf")
        if not VW.nachts(pruefzeit):
            aus.append("pruefzeit")
        elif not aus:  # sonst ist es zu früh, danach zu fragen
            leistung_w = min(leistung_w, takt.freigabe.befehle[SK.LADEN])
            braucht = VW.stunden(soc, kapazitaet, leistung_w, endleistung_w)
            sonne = self._sonnenaufgang(ab)
            if sonne is None or (sonne - ab).total_seconds() < braucht * 3600:
                aus.append("sonne")
        return aus

    def _sonnenaufgang(self, ab: datetime) -> datetime | None:
        try:
            return get_astral_event_next(self.hass, "sunrise", dt_util.as_utc(ab))
        except ValueError as err:  # weit im Norden gibt es vielleicht keinen
            _LOGGER.info("Sonnenaufgang nicht bekannt (%s)", err)
            return None

    def beginnt(self, hand: bool) -> None:
        """Der Wächter schaltet gleich seinen Eingriff ein."""
        self._lauf_setzen(VW.Lauf(self.hass.loop.time(), hand, None if hand else self._sonnenaufgang(dt_util.utcnow())))

    def verwerfen(self) -> None:
        """Der Eingriff ließ sich nicht einschalten."""
        self._lauf_setzen(None)

    def zelle_zu_hoch(self) -> None:
        """Der Wächter beendet, weil eine Zelle über der Abbruchspannung liegt."""
        if (lauf := self.lauf) is not None:
            lauf.grund = VW.ZELLE

    def nach_dem_laden(self, r: Any) -> None:
        """Der Wächter läuft wieder. Kam das Häkchen mitten im Laden heraus, endet das Laden gleich. Sonst stünde der Akku-Modus
        noch auf „Laden aus Netz“, und die Akku-Steuerung finge bei ihrer 5-Minuten-Prüfung noch einmal an."""
        if self.erlaubt or (lauf := self.lauf) is None or lauf.vorbei or not self.hass.states.is_state(r.eingriff, "on"):
            return
        lauf.grund, lauf.bis_voll = lauf.grund or VW.HAEKCHEN, False
        self.steuern._helfer_zurueck()

    def aufgeraeumt(self) -> None:
        """Der Eingriff des Wächters ist aus."""
        if (lauf := self.lauf) is not None:
            lauf.vorbei = True
            lauf.ende_t = lauf.ende_t or self.hass.loop.time()

    def abschliessen(self, r: Any) -> list[str]:
        """Der Lauf ist zu Ende und aufgeräumt, die Meldung kommt gleich. Ging er bis zum Schluss, wird er gespeichert.
        → Codes der Sätze, die an die Meldung gehören"""
        if (lauf := self.lauf) is None:
            return []
        self._lauf_setzen(None)
        aus = [f"ende_{lauf.grund}"] if lauf.grund is not None else []
        soc, erster, wr = self._soc(r), self.erster_lauf is None, self.steuern.wr
        if VW.gelungen(lauf, soc):
            hoechster = max(x for x in (lauf.hoch_soc, soc) if x is not None)
            dauer_s = (lauf.ende_t or self.hass.loop.time()) - lauf.begonnen_t
            if wr.speicher is not None and wr.speicher.voll_eintragen(wr.rahmen(), hoechster, lauf.hoch_zelle_v, dauer_s,
                                                                      dt_util.utcnow()) and erster:
                aus.append("gespeichert")
        elif lauf.hand and erster:
            aus.append("zaehlt_nicht")
        self.nachsehen()
        return aus

    # ---- Für den Takt ------------------------------------------------------------------------------------------------

    def runde(self, gelesen: dict[str, Any], jetzt: float) -> bool:
        """Vor ``Takt.runde``: ``gelesen["bis_voll"]`` setzen. → Soll das Laden jetzt enden?"""
        t = self._treiber()
        r = getattr(getattr(t, "kern", None), "r", None)
        lauf = self.lauf
        if self.steuern.takt.modus != SK.LADEN or (lauf is None and not self.erlaubt):
            return False
        gilt = r is not None and t.wirksam() == STUFE_AKTIV
        eingriff = gilt and self.hass.states.is_state(r.eingriff, "on")
        von_ihm = self.steuern.befehl_der_akku_steuerung and eingriff
        helfer = self.steuern.akku_modus
        if lauf is None:
            if not von_ihm or helfer != AK.LADEN:
                return False
            # Ein Vollladen von vor dem Neustart: Bis wann es laufen darf, weiß niemand mehr
            self._lauf_setzen(lauf := VW.Lauf(jetzt, grund=VW.NEUSTART))
        if not self.erlaubt and lauf.grund is None:
            lauf.grund, lauf.bis_voll = VW.HAEKCHEN, False
        soc = [x for x in (_zahl(gelesen.get("soc")), _zahl(gelesen.get("soc_byd")), self._wert(r.soc) if r else None)
               if x is not None and 0 <= x <= 100]
        zelle, alter_s = self._zelle(r) if r is not None else (None, math.inf)
        bis_voll, ende = VW.runde(lauf, VW.Stand(
            unser=von_ihm and self._wert(r.ziel) == 100,
            automatik=helfer == AK.AUTOMATIK, soc=max(soc, default=None),
            akku_w=self.steuern.takt.regeln.akku_w(gelesen), zelle_v=zelle, zelle_alter_s=alter_s,
            oben_ab=self.steuern.takt.werte.laden_ende_soc, zeit=dt_util.utcnow()), jetzt)
        if bis_voll:
            gelesen["bis_voll"] = True
        return ende is not None

    def takt_endete(self, code: str) -> None:
        """Der Schreib-Takt hat den Befehl selbst beendet, etwa weil der Akku nicht folgt."""
        if (lauf := self.lauf) is not None and lauf.takt_code is None:
            lauf.takt_code = code

    def diagnose(self) -> dict[str, Any]:
        lauf = self.lauf
        return {"erlaubt": self.erlaubt, "erster_lauf": self.erster_lauf, "lauf": lauf.als_dict() if lauf is not None else None}
