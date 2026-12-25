"""SMA: die **einzige** Stelle, an der 2.0 an einen SMA-Wechselrichter schreibt. Ohne Home Assistant, damit die Unit-Tests
es ohne HA prüfen.

Zwei schreiben darüber: der Gerätetest (``geraetetest_sma``, auf Knopfdruck) und das Steuern (``wr_steuern``, nur mit den
Häkchen im Dialog und nur, was der Gerätetest belegt hat). Die Regeln fürs Steuern (``sma_steuern``, ohne Verbindung)
nehmen nur die Grenzwerte von hier. ``tests/test_sma_schreiben.py`` prüft, wer dieses Modul einbindet. Ohne die Häkchen
bleiben die Steuer-Entitäten trocken (``uebersetzer``).

**Was hier geht, und sonst nichts:** Funktion 16 („mehrere Register schreiben“) mit genau 2 Registern (U32, höheres Wort
zuerst), immer als **ganzer Satz** aus sechs Registern (``satz_schreiben``):

- 41259 Betriebsart: nur 1438 (Automatik), 2289 (laden), 2290 (entladen).
- 40793/40797 kleinste Lade-/Entladeleistung: höchstens ``ZWANG_MAX_W``. Sie ist beim Laden/Entladen die erzwungene
  Leistung, 10000 hieße 10 kW aus dem oder ins Netz. Zum Laden (40793) darf der Aufrufer mehr zulassen
  (``laden_max_w``), nie über ``ZWANG_DECKEL_W``; Entladen bleibt bei ``ZWANG_MAX_W``.
- 40795/40799 größte Lade-/Entladeleistung: 0 … ``FREI_W``. Beim Laden/Entladen in der eigenen Richtung gleich der
  kleinsten.
- 40801 Netz-Ziel: nur 0.

**Nie:** Sollwert (40149/40151), die zweite Adresse der Betriebsart (40236), Einstellungen im Speicher des Wechselrichters
(Reserve 40723/40073, Rückfall 41193/41195/41215, Betriebsart der Wirkleistung 40210) oder andere Register.

**Reihenfolge** (``reihenfolge``): Der Wechselrichter bekommt die sechs Werte einzeln, dazwischen liegt je rund eine halbe
Sekunde. Beim Laden/Entladen kommen darum zuerst die Leistung der eigenen Richtung und erst danach die Betriebsart, sonst
liefe er kurz mit der alten, vielleicht offenen Grenze. In der Automatik kommt die Betriebsart zuerst, dann die kleinsten
Leistungen (0), zuletzt die größten. So steht nie „laden/entladen“ mit offener Grenze da und nie kleinste > größte – mit
einer Ausnahme: Wird beim Laden oder Entladen die Leistung **gesenkt**, muss die kleinste vor der größten kommen. Das geht
nur, wenn der Aufrufer sagt, was gerade im Wechselrichter steht (``vorher``: der zuletzt ganz geschriebene Satz; lesen lässt
er sich nicht). Lehnt der Wechselrichter einen Wert ab, folgt keiner mehr.

Zurücklesen gibt es nicht: Die Register sind nur zum Schreiben da (laut Berichten lesen sie 0).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import math
import struct
from typing import Any

from .sma_befehle import (AUTOMATIK, BETRIEBSART, ENTLADEN, ENTLADEN_MAX, ENTLADEN_MIN, FREI_W, LADEN, LADEN_MAX, LADEN_MIN,
                          NETZ_ZIEL)
from .sma_lesen import Ausnahme, Leser, ModbusFehler

ERLAUBT = (BETRIEBSART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)
ARTEN = (AUTOMATIK, LADEN, ENTLADEN)
ZWANG_MAX_W = 500  # ohne weitere Angabe nie mehr als 500 W erzwingen, zum Entladen überhaupt nie
ZWANG_DECKEL_W = 3000  # so viel darf ein Aufrufer zum Laden höchstens zulassen (``laden_max_w``)
FUNKTION = 16
_EIGENE = {LADEN: (LADEN_MIN, LADEN_MAX), ENTLADEN: (ENTLADEN_MIN, ENTLADEN_MAX)}
_ANDERE = {LADEN: _EIGENE[ENTLADEN], ENTLADEN: _EIGENE[LADEN]}


class Abgelehnt(Ausnahme):
    """Der Wechselrichter lehnt das Schreiben eines Registers ab (Modbus-Ausnahme)."""

    def __init__(self, register: int, code: int) -> None:
        super().__init__(code)
        self.register = register


def laden_max_pruefen(laden_max_w: int) -> int:
    """Obergrenze des Aufrufers zum Laden: ganze Zahl über 0, höchstens ``ZWANG_DECKEL_W``; sonst ValueError."""
    if isinstance(laden_max_w, bool) or not isinstance(laden_max_w, int) or not 0 < laden_max_w <= ZWANG_DECKEL_W:
        raise ValueError(f"Obergrenze zum Laden nicht zwischen 0 und {ZWANG_DECKEL_W} W")
    return laden_max_w


def pruefen(register: int, wert: float, laden_max_w: int = ZWANG_MAX_W) -> int:
    """Darf dieser Wert in dieses Register? → ganze Zahl; sonst ValueError (nichts wird gesendet)."""
    laden_max_w = laden_max_pruefen(laden_max_w)
    if register not in ERLAUBT:
        raise ValueError(f"Register {register} darf nicht geschrieben werden")
    if isinstance(wert, bool) or not math.isfinite(float(wert)) or float(wert) != int(wert):
        raise ValueError("keine ganze Zahl")
    w = int(wert)
    if register == BETRIEBSART:
        if w not in ARTEN:
            raise ValueError(f"Betriebsart {w} schreibt 2.0 nicht")
    elif register == NETZ_ZIEL:
        if w != 0:
            raise ValueError("Netz-Ziel nur 0")
    else:
        hoechstens = {LADEN_MIN: laden_max_w, ENTLADEN_MIN: ZWANG_MAX_W}.get(register, FREI_W)
        if not 0 <= w <= hoechstens:
            raise ValueError(f"{register} außerhalb 0 … {hoechstens} W")
    return w


def satz_pruefen(satz: Mapping[int, float], laden_max_w: int = ZWANG_MAX_W) -> dict[int, int]:
    """Ist der ganze Satz erlaubt? → {Register: ganze Zahl}; sonst ValueError (nichts wird gesendet)."""
    if set(satz) != set(ERLAUBT):
        raise ValueError("nur der ganze Satz aus sechs Registern")
    s = {r: pruefen(r, w, laden_max_w) for r, w in satz.items()}
    art = s[BETRIEBSART]
    if art == AUTOMATIK:
        if s[LADEN_MIN] or s[ENTLADEN_MIN]:
            raise ValueError("Automatik nur mit kleinster Leistung 0")
        return s
    kleinste, groesste = _EIGENE[art]
    if not 0 < s[kleinste] == s[groesste]:  # damit ist auch die größte Leistung begrenzt
        raise ValueError("beim Laden/Entladen muss kleinste = größte Leistung sein")
    if s[_ANDERE[art][0]]:
        raise ValueError("kleinste Leistung der Gegenrichtung nur 0")
    return s


def _bekannt(vorher: Mapping[int, float] | None) -> dict[int, int] | None:
    """Der Satz, der gerade gilt, oder None (unbekannt). Gemessen am Deckel, nicht an der Obergrenze des neuen Befehls: Nach
    einem Netzladen mit 3000 W kommt vielleicht eine Sperre. Unbrauchbares gilt als unbekannt und hält kein Schreiben auf."""
    if vorher is None:
        return None
    try:
        return satz_pruefen(vorher, ZWANG_DECKEL_W)
    except (TypeError, ValueError, OverflowError):
        return None


def reihenfolge(satz: Mapping[int, float], laden_max_w: int = ZWANG_MAX_W, *,
                vorher: Mapping[int, float] | None = None) -> list[tuple[int, int]]:
    """Geprüfter Satz in der Reihenfolge, in der er gesendet wird (siehe oben). ``vorher``: der Satz, der gerade gilt."""
    s = satz_pruefen(satz, laden_max_w)
    davor = _bekannt(vorher)
    art = s[BETRIEBSART]
    if art == AUTOMATIK:
        regs = (BETRIEBSART, LADEN_MIN, ENTLADEN_MIN, LADEN_MAX, ENTLADEN_MAX, NETZ_ZIEL)
    else:
        (kleinste, groesste), (andere_min, andere_max) = _EIGENE[art], _ANDERE[art]
        senken = davor is not None and davor[kleinste] > s[groesste]
        regs = (*((kleinste, groesste) if senken else (groesste, kleinste)), BETRIEBSART, andere_min, andere_max, NETZ_ZIEL)
    return [(r, s[r]) for r in regs]


def anfrage(kennung: int, geraet: int, register: int, wert: float, laden_max_w: int = ZWANG_MAX_W) -> bytes:
    """Ganze Modbus-TCP-Anfrage (Kopf + PDU) für Funktion 16 mit 2 Registern (U32). Prüft vorher (``pruefen``)."""
    w = pruefen(register, wert, laden_max_w)
    pdu = struct.pack(">BHHBHH", FUNKTION, register, 2, 4, w >> 16, w & 0xFFFF)
    return struct.pack(">HHHB", kennung & 0xFFFF, 0, len(pdu) + 1, geraet) + pdu


class Schreiber(Leser):
    """Eine Verbindung zum SMA: lesen wie ``Leser`` (03/04) und den ganzen Satz schreiben, zum Laden höchstens
    ``laden_max_w``. ``gesendet``: Zahl der Schreib-Anfragen dieser Verbindung."""

    gesendet = 0

    def __init__(self, *args: Any, laden_max_w: int = ZWANG_MAX_W, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.laden_max_w = laden_max_pruefen(laden_max_w)

    async def satz_schreiben(self, satz: Mapping[int, float], *, vorher: Mapping[int, float] | None = None) -> None:
        """Den ganzen Satz schreiben, Register für Register. ``vorher``: der Satz, der gerade gilt (für die Reihenfolge beim
        Senken). Lehnt das Gerät eins ab → ``Abgelehnt``, der Rest folgt nicht; falsche Antwort → ``ModbusFehler``."""
        for register, wert in reihenfolge(satz, self.laden_max_w, vorher=vorher):  # prüft alles, bevor etwas gesendet wird
            await self._schreiben(register, wert)

    async def _schreiben(self, register: int, wert: int) -> None:
        assert self._r is not None and self._w is not None
        self._kennung = (self._kennung + 1) & 0xFFFF
        daten = anfrage(self._kennung, self.geraet, register, wert, self.laden_max_w)
        self.gesendet += 1
        self._w.write(daten)
        await self._w.drain()
        try:
            kopf = await asyncio.wait_for(self._r.readexactly(7), self.zeit_s)
            kennung, protokoll, laenge, geraet = struct.unpack(">HHHB", kopf)
            if protokoll != 0 or laenge < 2 or laenge > 260:
                raise ModbusFehler("Kopf passt nicht")
            rest = await asyncio.wait_for(self._r.readexactly(laenge - 1), self.zeit_s)
            if kennung != self._kennung or geraet != self.geraet:
                raise ModbusFehler("Kennung oder Gerät passt nicht")
            if rest[0] == FUNKTION | 0x80 and len(rest) >= 2:
                raise Abgelehnt(register, rest[1])
            if len(rest) != 5 or struct.unpack(">BHH", rest) != (FUNKTION, register, 2):
                raise ModbusFehler("Antwort passt nicht")
        finally:
            await asyncio.sleep(self.abstand_s)


__all__: list[Any] = ["ERLAUBT", "Schreiber", "Abgelehnt", "pruefen", "satz_pruefen", "reihenfolge", "anfrage"]
