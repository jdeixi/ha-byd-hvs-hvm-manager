"""Kostal Plenticore: die **einzige** Stelle, an der 2.0 an einen Kostal schreibt. Ohne Home Assistant, damit die
Unit-Tests es ohne HA prüfen.

Zwei schreiben darüber: der Gerätetest (``geraetetest``, auf Knopfdruck) und das Steuern (``wr_steuern``, nur mit den
Häkchen im Dialog und nur, was der Gerätetest belegt hat). Die Regeln fürs Steuern (``kostal_steuern``, ohne Verbindung)
nehmen nur die Grenzwerte von hier. ``tests/test_kostal_schreiben.py`` prüft, wer dieses Modul einbindet. Ohne die Häkchen
bleiben die Steuer-Entitäten trocken (``uebersetzer``).

**Was hier geht, und sonst nichts:**

- Funktion 16 („mehrere Register schreiben“) mit genau 2 Registern (Float32), nur an ``ERLAUBT``: 1034 Sollwert der
  Akku-Gleichstromleistung (W, minus = laden, plus = entladen), 1038 höchste Ladeleistung, 1040 höchste Entladeleistung.
  Nie 1042/1044 (Ladestand-Grenzen), nie Einstellungen, nie andere Register.
- 1034 höchstens ``SOLLWERT_MAX_W`` (500 W) in jede Richtung; 1038/1040 zwischen 0 und ``GRENZE_MAX_W``. Keine NaN. Zum
  Laden darf der Aufrufer mehr zulassen (``laden_max_w``), nie über ``SOLLWERT_DECKEL_W``; Entladen bleibt bei 500 W.
- Wortfolge wie beim Lesen (Register 5: CDAB ab Werk, ABCD umschaltbar). Der Aufrufer gibt sie an – er darf erst
  schreiben, wenn die Lese-Probe sie bestätigt hat (210 passt zu 514).
- Kostal empfiehlt mindestens 1 s zwischen zwei Anfragen (``kostal_lesen.ABSTAND_S``), auch beim Schreiben.

Lesen (Zurücklesen nach dem Schreiben) geht über ``sma_lesen.Leser.lesen`` (nur 03/04).
"""

from __future__ import annotations

import asyncio
import math
import struct
from typing import Any

from .sma_lesen import Ausnahme, Leser, ModbusFehler

SOLLWERT, LADE_MAX, ENTLADE_MAX = 1034, 1038, 1040
ERLAUBT = (SOLLWERT, LADE_MAX, ENTLADE_MAX)
SOLLWERT_MAX_W = 500.0  # ohne weitere Angabe nie mehr als 500 W Sollwert, zum Entladen überhaupt nie
SOLLWERT_DECKEL_W = 3000.0  # so viel darf ein Aufrufer zum Laden höchstens zulassen (``laden_max_w``)
GRENZE_MAX_W = 20000.0  # 1038/1040: die Werte von vorher zurückschreiben (am G1 ≈ 13 A × Akkuspannung ≈ 6,8 kW)
FUNKTION = 16


def laden_max_pruefen(laden_max_w: float) -> float:
    """Obergrenze des Aufrufers zum Laden: eine Zahl über 0, höchstens ``SOLLWERT_DECKEL_W``; sonst ValueError."""
    ist_zahl = isinstance(laden_max_w, (int, float)) and not isinstance(laden_max_w, bool)
    if not ist_zahl or not 0 < laden_max_w <= SOLLWERT_DECKEL_W:
        raise ValueError(f"Obergrenze zum Laden nicht zwischen 0 und {SOLLWERT_DECKEL_W:.0f} W")
    return float(laden_max_w)


def pruefen(register: int, wert: float, laden_max_w: float = SOLLWERT_MAX_W) -> float:
    """Ist das Schreiben erlaubt? → der Wert als float; sonst ValueError (nichts wird gesendet)."""
    laden_max_w = laden_max_pruefen(laden_max_w)
    if register not in ERLAUBT:
        raise ValueError(f"Register {register} darf nicht geschrieben werden")
    w = float(wert)
    if not math.isfinite(w):
        raise ValueError("kein endlicher Wert")
    if register == SOLLWERT and not -laden_max_w <= w <= SOLLWERT_MAX_W:
        raise ValueError(f"Sollwert außerhalb −{laden_max_w:.0f} … {SOLLWERT_MAX_W:.0f} W")
    if register != SOLLWERT and not 0.0 <= w <= GRENZE_MAX_W:
        raise ValueError("Grenze außerhalb 0 … 20000 W")
    return w + 0.0  # nie −0


def worte(wert: float, abcd: bool) -> tuple[int, int]:
    """Float32 → zwei Register-Worte in der Wortfolge des Geräts (CDAB: niedriges Wort zuerst)."""
    hoch, tief = struct.unpack(">HH", struct.pack(">f", float(wert)))
    return (hoch, tief) if abcd else (tief, hoch)


def anfrage(kennung: int, geraet: int, register: int, wert: float, abcd: bool,
            laden_max_w: float = SOLLWERT_MAX_W) -> bytes:
    """Ganze Modbus-TCP-Anfrage (Kopf + PDU) für Funktion 16 mit 2 Registern. Prüft vorher (``pruefen``)."""
    w = pruefen(register, wert, laden_max_w)
    pdu = struct.pack(">BHHB2H", FUNKTION, register, 2, 4, *worte(w, abcd))
    return struct.pack(">HHHB", kennung & 0xFFFF, 0, len(pdu) + 1, geraet) + pdu


class Schreiber(Leser):
    """Eine Verbindung zum Kostal: lesen wie ``Leser`` (03/04) und – nur für ``ERLAUBT`` – Float32 schreiben, zum Laden
    höchstens ``laden_max_w``."""

    def __init__(self, *args: Any, laden_max_w: float = SOLLWERT_MAX_W, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.laden_max_w = laden_max_pruefen(laden_max_w)

    async def schreiben(self, register: int, wert: float, abcd: bool) -> None:
        """Ein Register (Float32) schreiben. Ausnahme des Geräts → ``Ausnahme``; falsche Antwort → ``ModbusFehler``."""
        assert self._r is not None and self._w is not None
        self._kennung = (self._kennung + 1) & 0xFFFF
        daten = anfrage(self._kennung, self.geraet, register, wert, abcd, self.laden_max_w)  # prüft vor dem Senden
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
                raise Ausnahme(rest[1])
            if len(rest) != 5 or struct.unpack(">BHH", rest) != (FUNKTION, register, 2):
                raise ModbusFehler("Antwort passt nicht")
        finally:
            await asyncio.sleep(self.abstand_s)


def gelesen(worte_: list[int], abcd: bool) -> float | None:
    """Zwei gelesene Worte → Float32 (None bei NaN/unendlich), wie ``kostal_lesen.dekodieren``."""
    hoch, tief = (worte_[0], worte_[1]) if abcd else (worte_[1], worte_[0])
    f = struct.unpack(">f", struct.pack(">HH", hoch, tief))[0]
    return round(f, 2) if math.isfinite(f) else None


__all__: list[Any] = ["ERLAUBT", "Schreiber", "pruefen", "anfrage", "worte", "gelesen", "Ausnahme", "ModbusFehler"]
