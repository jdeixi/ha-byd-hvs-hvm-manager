"""SMA: die **einzige** Stelle, an der 2.0 an einen SMA-Wechselrichter schreibt – Stufe 4 des Testplans (geführter
Gerätetest, ``sma_geraetetest``). Ohne Home Assistant, damit die Unit-Tests es ohne HA prüfen.

Nur der Gerätetest nutzt dieses Modul (``tests/test_sma_schreiben.py`` prüft, dass niemand sonst es einbindet). Die
Akku-Steuerung schreibt weiter nie: Ihre Steuer-Entitäten bleiben trocken (Stufe 3).

**Was hier geht, und sonst nichts:** Funktion 16 („mehrere Register schreiben“) mit genau 2 Registern (U32, höheres Wort
zuerst), immer als **ganzer Satz** aus sechs Registern (``satz_schreiben``):

- 41259 Betriebsart: nur 1438 (Automatik), 2289 (laden), 2290 (entladen).
- 40793/40797 kleinste Lade-/Entladeleistung: höchstens ``ZWANG_MAX_W``. Sie ist beim Laden/Entladen die erzwungene
  Leistung, 10000 hieße 10 kW aus dem oder ins Netz.
- 40795/40799 größte Lade-/Entladeleistung: 0 … ``FREI_W``. Beim Laden/Entladen in der eigenen Richtung gleich der
  kleinsten.
- 40801 Netz-Ziel: nur 0.

**Nie:** Sollwert (40149/40151), die zweite Adresse der Betriebsart (40236), Einstellungen im Speicher des Wechselrichters
(Reserve 40723/40073, Rückfall 41193/41195/41215, Betriebsart der Wirkleistung 40210) oder andere Register.

**Reihenfolge** (``reihenfolge``): Der Wechselrichter bekommt die sechs Werte einzeln, dazwischen liegt je rund eine halbe
Sekunde. Beim Laden/Entladen kommen darum zuerst die Leistung der eigenen Richtung und erst danach die Betriebsart, sonst
liefe er kurz mit der alten, vielleicht offenen Grenze. In der Automatik kommt die Betriebsart zuerst, dann die kleinsten
Leistungen (0), zuletzt die größten. So steht nie kleinste > größte da und nie „laden/entladen“ mit offener Grenze. Lehnt
der Wechselrichter einen Wert ab, folgt keiner mehr.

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
ZWANG_MAX_W = 500  # Stufe 4: nie mehr als 500 W erzwingen
FUNKTION = 16
_EIGENE = {LADEN: (LADEN_MIN, LADEN_MAX), ENTLADEN: (ENTLADEN_MIN, ENTLADEN_MAX)}
_ANDERE = {LADEN: _EIGENE[ENTLADEN], ENTLADEN: _EIGENE[LADEN]}


class Abgelehnt(Ausnahme):
    """Der Wechselrichter lehnt das Schreiben eines Registers ab (Modbus-Ausnahme)."""

    def __init__(self, register: int, code: int) -> None:
        super().__init__(code)
        self.register = register


def pruefen(register: int, wert: float) -> int:
    """Darf dieser Wert in dieses Register? → ganze Zahl; sonst ValueError (nichts wird gesendet)."""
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
        hoechstens = ZWANG_MAX_W if register in (LADEN_MIN, ENTLADEN_MIN) else FREI_W
        if not 0 <= w <= hoechstens:
            raise ValueError(f"{register} außerhalb 0 … {hoechstens} W")
    return w


def satz_pruefen(satz: Mapping[int, float]) -> dict[int, int]:
    """Ist der ganze Satz erlaubt? → {Register: ganze Zahl}; sonst ValueError (nichts wird gesendet)."""
    if set(satz) != set(ERLAUBT):
        raise ValueError("nur der ganze Satz aus sechs Registern")
    s = {r: pruefen(r, w) for r, w in satz.items()}
    art = s[BETRIEBSART]
    if art == AUTOMATIK:
        if s[LADEN_MIN] or s[ENTLADEN_MIN]:
            raise ValueError("Automatik nur mit kleinster Leistung 0")
        return s
    kleinste, groesste = _EIGENE[art]
    if not 0 < s[kleinste] == s[groesste]:  # damit ist auch die größte Leistung höchstens ZWANG_MAX_W
        raise ValueError("beim Laden/Entladen muss kleinste = größte Leistung sein")
    if s[_ANDERE[art][0]]:
        raise ValueError("kleinste Leistung der Gegenrichtung nur 0")
    return s


def reihenfolge(satz: Mapping[int, float]) -> list[tuple[int, int]]:
    """Geprüfter Satz in der Reihenfolge, in der er gesendet wird (siehe oben)."""
    s = satz_pruefen(satz)
    art = s[BETRIEBSART]
    if art == AUTOMATIK:
        regs = (BETRIEBSART, LADEN_MIN, ENTLADEN_MIN, LADEN_MAX, ENTLADEN_MAX, NETZ_ZIEL)
    else:
        (kleinste, groesste), (andere_min, andere_max) = _EIGENE[art], _ANDERE[art]
        regs = (groesste, kleinste, BETRIEBSART, andere_min, andere_max, NETZ_ZIEL)
    return [(r, s[r]) for r in regs]


def anfrage(kennung: int, geraet: int, register: int, wert: float) -> bytes:
    """Ganze Modbus-TCP-Anfrage (Kopf + PDU) für Funktion 16 mit 2 Registern (U32). Prüft vorher (``pruefen``)."""
    w = pruefen(register, wert)
    pdu = struct.pack(">BHHBHH", FUNKTION, register, 2, 4, w >> 16, w & 0xFFFF)
    return struct.pack(">HHHB", kennung & 0xFFFF, 0, len(pdu) + 1, geraet) + pdu


class Schreiber(Leser):
    """Eine Verbindung zum SMA: lesen wie ``Leser`` (03/04) und den ganzen Satz schreiben. ``gesendet``: Zahl der
    Schreib-Anfragen dieser Verbindung."""

    gesendet = 0

    async def satz_schreiben(self, satz: Mapping[int, float]) -> None:
        """Den ganzen Satz schreiben, Register für Register. Lehnt das Gerät eins ab → ``Abgelehnt``, der Rest folgt nicht;
        falsche Antwort → ``ModbusFehler``."""
        for register, wert in reihenfolge(satz):  # prüft alles, bevor etwas gesendet wird
            await self._schreiben(register, wert)

    async def _schreiben(self, register: int, wert: int) -> None:
        assert self._r is not None and self._w is not None
        self._kennung = (self._kennung + 1) & 0xFFFF
        daten = anfrage(self._kennung, self.geraet, register, wert)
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
