"""Nachgebauter Sungrow SH-RT (Modbus TCP) für Tests – ohne Home Assistant, nur asyncio (Z-072).

Antwortet wie ein SH10RT-V112 laut den Quellen in ``sungrow_lesen.py``: Gerät 1, Funktion 04 auf die Messwerte
(``eingang``) und 03 auf die Einstellungen (``halte``) – zwei getrennte Tabellen, eine falsche Funktion gibt Ausnahme 2
und wird gezählt (``falsch``). Adressen wie im Protokoll minus 1. 32 Bit mit niedrigem Wort zuerst, umschaltbar auf
höheres zuerst (``abcd``, simuliert eine falsche Wortfolge). Ein Block muss genau einen Eintrag treffen, sonst Ausnahme 2.
Schreib-Anfragen (05, 06, 15, 16) werden **nie** ausgeführt, nur gezählt und mit Ausnahme 1 beantwortet. Lese-Anfragen
auf die Seriennummern (4989–4998, 10710–10719) werden gezählt (``serien``).

Einstellbar: ``abcd``, ``geraet``, ``still`` (Adressen ohne Antwort), ``stumm`` (gar keine Antwort), Werte in
``eingang``/``halte`` (Adresse → (Typ, Wert)); 5213 entfernen = alte Firmware.
"""

from __future__ import annotations

import asyncio
import struct
from typing import Any

SERIEN = ((4989, 4999), (10710, 10720))


def vorgaben() -> tuple[dict[int, tuple[str, Any]], dict[int, tuple[str, Any]]]:
    """(Eingang, Halte): Adresse → (Typ, Rohwert). Typen: u16, s16, s32, str:<Register>. Nur Testwerte."""
    eingang = {4989: ("str:10", "0000000000"), 4999: ("u16", 0x0E0F), 5213: ("s32", -800), 5600: ("s32", -350),
               13007: ("s32", 1300), 13019: ("u16", 4021), 13021: ("s16", 800), 13022: ("u16", 573),
               13023: ("u16", 980), 13024: ("s16", 215), 13033: ("s32", 1830),
               13249: ("str:15", "SAPPHIRE-H_01011.95.12"), 13264: ("str:15", "WINET-S_V200.00.01")}
    halte = {13049: ("u16", 0), 13057: ("u16", 1000), 13058: ("u16", 50), 13099: ("u16", 10)}
    return eingang, halte


def worte(typ: str, wert: Any, abcd: bool) -> list[int]:
    if typ in ("u16", "s16"):
        return [int(wert) & 0xFFFF]
    if typ == "s32":
        roh = int(wert) & 0xFFFFFFFF
        hoch, tief = roh >> 16, roh & 0xFFFF
        return [hoch, tief] if abcd else [tief, hoch]
    if typ.startswith("str:"):
        n = int(typ[4:])
        roh = str(wert).encode("ascii")[: 2 * n].ljust(2 * n, b"\0")
        return list(struct.unpack(f">{n}H", roh))
    raise ValueError(typ)


class Nachbau:
    def __init__(self, geraet: int = 1) -> None:
        self.eingang, self.halte = vorgaben()
        self.geraet = geraet
        self.abcd = False
        self.still: set[int] = set()
        self.stumm = False
        self.anfragen: dict[int, int] = {}
        self.schreiben: list[tuple[int, int]] = []
        self.serien = 0
        self.falsch = 0  # Funktion passt nicht zur Tabelle (03 auf Messwert oder 04 auf Einstellung)
        self.gelesen: list[tuple[int, int]] = []  # (Funktion, Adresse)
        self.verbindungen = 0
        self.offen = 0
        self.hoechstens_offen = 0
        self._server: asyncio.base_events.Server | None = None

    def zustand(self) -> dict[str, Any]:
        return {"anfragen": {str(k): v for k, v in sorted(self.anfragen.items())}, "schreiben": len(self.schreiben),
                "serien": self.serien, "falsch": self.falsch, "verbindungen": self.verbindungen, "offen": self.offen,
                "hoechstens_offen": self.hoechstens_offen, "abcd": self.abcd, "geraet": self.geraet}

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> int:
        self._server = await asyncio.start_server(self._verbindung, host, port)
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def _antwort(self, funktion: int, daten: bytes) -> bytes | None:
        self.anfragen[funktion] = self.anfragen.get(funktion, 0) + 1
        if funktion in (5, 6, 15, 16):
            adr = struct.unpack(">H", daten[:2])[0] if len(daten) >= 2 else -1
            self.schreiben.append((funktion, adr))
            return bytes([funktion | 0x80, 1])
        if funktion not in (3, 4) or len(daten) != 4:
            return bytes([funktion | 0x80, 1])
        adr, anzahl = struct.unpack(">HH", daten)
        self.gelesen.append((funktion, adr))
        if any(adr < bis and s < adr + anzahl for s, bis in SERIEN):
            self.serien += 1
        if adr in self.still:
            return None
        tabelle, andere = (self.eingang, self.halte) if funktion == 4 else (self.halte, self.eingang)
        e = tabelle.get(adr)
        if e is None:
            if adr in andere:
                self.falsch += 1
            return bytes([funktion | 0x80, 2])
        w = worte(e[0], e[1], self.abcd)
        if anzahl != len(w):
            return bytes([funktion | 0x80, 2])
        return struct.pack(f">BB{len(w)}H", funktion, 2 * len(w), *w)

    async def _verbindung(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        self.verbindungen += 1
        self.offen += 1
        self.hoechstens_offen = max(self.hoechstens_offen, self.offen)
        try:
            while True:
                kopf = await r.readexactly(7)
                kennung, _p, laenge, geraet = struct.unpack(">HHHB", kopf)
                pdu = await r.readexactly(laenge - 1)
                if self.stumm or geraet != self.geraet:
                    continue
                antwort = self._antwort(pdu[0], pdu[1:])
                if antwort is None:
                    continue
                w.write(struct.pack(">HHHB", kennung, 0, len(antwort) + 1, geraet) + antwort)
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.offen -= 1
            w.close()
