"""Nachgebauter SMA-Wechselrichter (Modbus TCP) für Tests – ohne Home Assistant, nur asyncio.

Antwortet wie ein Sunny Tripower Smart Energy laut den Quellen in ``sma_lesen.py``: Gerät 3, Funktion 03 (und 04),
U32/S32 als zwei Worte, höheres zuerst. Register ohne Wert (die Steuer-Register 40149/40151 sind nur zum Schreiben)
antworten mit dem NaN-Muster. Unbekannte Register: Ausnahme 2. Schreib-Anfragen (05, 06, 15, 16) werden **nie**
ausgeführt, nur gezählt und mit Ausnahme 1 beantwortet – der Test prüft, dass keine kommt.

Einstellbar: ``versatz`` (−1 = das Gerät erwartet Register − 1, wie manche Quellen), ``geraet`` (Gerätenummer),
``nur_04`` (Register, die nur mit Funktion 04 antworten), ``still`` (Register ohne jede Antwort, wie ein Gerät,
das ein Register nicht kennt und schweigt), ``stumm`` (gar keine Antwort).
"""

from __future__ import annotations

import asyncio
import struct
from typing import Any

NAN_U32, NAN_S32, NAN_ENUM = 0xFFFFFFFF, 0x80000000, 0x00FFFFFD


def vorgaben() -> dict[int, int]:
    """Register → 32-Bit-Rohwert (Testwerte, keine echten Messwerte)."""
    return {30051: 8009, 30053: 19048, 30059: 0x03270052, 30775: 1234, 30845: 57, 30849: 215, 30851: 40210,
            31061: 1129, 31393: 800, 31395: 0, 41193: 2507, 41195: 600, 41215: 0,
            40149: NAN_S32, 40151: NAN_ENUM}


class Nachbau:
    def __init__(self, geraet: int = 3) -> None:
        self.werte: dict[int, int] = vorgaben()
        self.geraet = geraet
        self.versatz = 0
        self.nur_04: set[int] = set()
        self.still: set[int] = set()
        self.stumm = False
        self.anfragen: dict[int, int] = {}  # Funktion → Anzahl
        self.schreiben: list[tuple[int, int]] = []  # (Funktion, Adresse) jeder Schreib-Anfrage
        self.verbindungen = 0
        self.offen = 0
        self.hoechstens_offen = 0
        self._server: asyncio.base_events.Server | None = None

    def zustand(self) -> dict[str, Any]:
        return {"anfragen": {str(k): v for k, v in sorted(self.anfragen.items())}, "schreiben": len(self.schreiben),
                "verbindungen": self.verbindungen, "offen": self.offen, "hoechstens_offen": self.hoechstens_offen,
                "versatz": self.versatz, "geraet": self.geraet}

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
        register = adr - self.versatz  # versatz −1: das Gerät nimmt Adresse = Register − 1
        if register in self.still:
            return None
        if anzahl != 2 or register not in self.werte:
            return bytes([funktion | 0x80, 2])
        if (funktion == 3) == (register in self.nur_04):
            return bytes([funktion | 0x80, 1])
        roh = self.werte[register] & 0xFFFFFFFF
        return struct.pack(">BBHH", funktion, 4, roh >> 16, roh & 0xFFFF)

    async def _verbindung(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        self.verbindungen += 1
        self.offen += 1
        self.hoechstens_offen = max(self.hoechstens_offen, self.offen)
        try:
            while True:
                kopf = await r.readexactly(7)
                kennung, _p, laenge, geraet = struct.unpack(">HHHB", kopf)
                pdu = await r.readexactly(laenge - 1)
                if self.stumm:
                    continue
                if geraet != self.geraet:
                    continue  # falsches Gerät: keine Antwort, wie ein Gateway ohne dieses Gerät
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
