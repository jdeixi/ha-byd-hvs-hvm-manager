"""Nachgebauter Kostal Plenticore (Modbus TCP) für Tests – ohne Home Assistant, nur asyncio (Z-071).

Antwortet wie ein Plenticore laut den Quellen in ``kostal_lesen.py``: Gerät 71, nur Funktion 03, Adresse =
Registernummer. Float32 als zwei Worte, ab Werk niedriges Wort zuerst (CDAB, Register 5 = 0), umschaltbar auf ABCD
(``abcd``). Ein Block muss ganz in einem Register-Eintrag liegen (Anfang und Länge passen), sonst Ausnahme 2 – wie das
Gerät bei Lücken. Unbekannte Register: Ausnahme 2. Schreib-Anfragen (05, 06, 15, 16) werden **nie** ausgeführt, nur
gezählt und mit Ausnahme 1 beantwortet. Lese-Anfragen auf die Register mit der Seriennummer (14, 527, 559, 1070)
werden gezählt (``serien``) – der Test prüft, dass keine kommt.

Einstellbar: ``abcd`` (Wortfolge), ``g1``, ``alte_fw``, ``geraet``, ``still`` (Register ohne jede Antwort), ``stumm``
(gar keine Antwort), ``werte`` (Testwerte).

- ``g1``: Plenticore plus G1 wie an einem echten G1 mit UI 01.30.12092 / MC 01.80 gelesen (18.12.2026, nur gelesen):
  alle Register der Probe lesbar, auch 5 (CDAB), 1080 (0 = interne Batteriesteuerung) und 1034–1044; Modell ohne
  Leistungsklasse, MC und IOC „01.80“, 1034 = 0, 1042 = 40 %, 1038/1040 = 13 A × Akkuspannung (216). 58 und die
  G3-Register (1024/1025, ab 1280) gibt es nicht. Werte, die ein Test selbst gesetzt hat, bleiben.
- ``alte_fw``: Firmware unter UI 01.30.12092 (Annahme, nicht am Gerät gesehen): kein Register 5, kein 58, nichts ab 1024.
"""

from __future__ import annotations

import asyncio
import struct
from typing import Any

SERIEN = (14, 527, 559, 1070)
G1_STROM_A = 13.0  # G1: 1038/1040 zeigten 13 A × Akkuspannung


def g1_werte(spannung_v: float) -> dict[int, tuple[str, Any]]:
    """Was ein G1 (UI 01.30.12092) anders liefert als die Vorgaben. Nur Testwerte, keine echten Messwerte."""
    grenze = round(G1_STROM_A * spannung_v, 2)
    return {38: ("str:8", "01.80"), 46: ("str:8", "01.80"), 768: ("str:32", "PLENTICORE plus"),
            1034: ("f32", 0.0), 1038: ("f32", grenze), 1040: ("f32", grenze), 1042: ("f32", 40.0), 1080: ("u16", 0)}


def g1_fehlt(register: int) -> bool:
    return register in (58, 1024, 1025) or register >= 1280


def vorgaben() -> dict[int, tuple[str, Any]]:
    """Register → (Typ, Wert). Typen: u16, s16, u8, f32, str:<Register>. Nur Testwerte, keine echten Messwerte."""
    return {4: ("u16", 71), 5: ("u16", 0), 6: ("str:8", "00000000"), 38: ("str:8", "01.52"), 46: ("str:8", "05.11"),
            58: ("str:13", "01.17.09454"),
            106: ("f32", 640.0), 172: ("f32", 1830.5), 200: ("f32", -2.4), 210: ("f32", 57.4), 214: ("f32", 21.5),
            # 252 Zähler: minus = Einspeisung (plus = Bezug, am echten G1 bestätigt); 582 Akku: minus = laden
            216: ("f32", 402.1), 252: ("f32", -350.0), 514: ("u16", 57), 582: ("s16", -800),
            768: ("str:32", "PLENTICORE plus 5.5"),
            1034: ("f32", float("nan")), 1038: ("f32", 5000.0), 1040: ("f32", 5000.0), 1042: ("f32", 5.0),
            1044: ("f32", 100.0), 1080: ("u16", 2)}


def worte(typ: str, wert: Any, abcd: bool) -> list[int]:
    if typ == "u16":
        return [int(wert) & 0xFFFF]
    if typ == "s16":
        return [int(wert) & 0xFFFF]
    if typ == "f32":
        hoch, tief = struct.unpack(">HH", struct.pack(">f", float(wert)))
        return [hoch, tief] if abcd else [tief, hoch]
    if typ.startswith("str:"):
        n = int(typ[4:])
        roh = str(wert).encode("ascii")[: 2 * n].ljust(2 * n, b"\0")
        return list(struct.unpack(f">{n}H", roh))
    raise ValueError(typ)


class Nachbau:
    def __init__(self, geraet: int = 71) -> None:
        self.werte = vorgaben()
        self._ab_werk = dict(self.werte)  # dieselben Objekte: ein Eintrag ist unverändert, solange er `is` gleich ist
        self.geraet = geraet
        self.abcd = False
        self.g1 = False
        self.alte_fw = False
        self.still: set[int] = set()
        self.stumm = False
        self.anfragen: dict[int, int] = {}  # Funktion → Anzahl
        self.schreiben: list[tuple[int, int]] = []
        self.serien = 0  # Lese-Anfragen auf Seriennummer-Register
        self.gelesen: list[int] = []  # Startregister jeder Lese-Anfrage, in Reihenfolge
        self.verbindungen = 0
        self.offen = 0
        self.hoechstens_offen = 0
        self._server: asyncio.base_events.Server | None = None

    def zustand(self) -> dict[str, Any]:
        return {"anfragen": {str(k): v for k, v in sorted(self.anfragen.items())}, "schreiben": len(self.schreiben),
                "serien": self.serien, "verbindungen": self.verbindungen, "offen": self.offen,
                "hoechstens_offen": self.hoechstens_offen, "abcd": self.abcd, "g1": self.g1, "alte_fw": self.alte_fw,
                "geraet": self.geraet}

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> int:
        self._server = await asyncio.start_server(self._verbindung, host, port)
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def zuruecksetzen_werte(self) -> None:
        self.werte = vorgaben()
        self._ab_werk = dict(self.werte)

    def _eintrag(self, register: int) -> tuple[str, Any] | None:
        if self.alte_fw and (register in (5, 58) or register >= 1024):
            return None
        e = self.werte.get(register)
        if self.g1:
            if g1_fehlt(register):
                return None
            if e is not None and e is self._ab_werk.get(register):  # vom Test nicht geändert: Wert wie beim G1
                spannung = self.werte.get(216, ("f32", 400.0))[1]
                e = g1_werte(float(spannung)).get(register, e)
        return e

    def _antwort(self, funktion: int, daten: bytes) -> bytes | None:
        self.anfragen[funktion] = self.anfragen.get(funktion, 0) + 1
        if funktion in (5, 6, 15, 16):
            adr = struct.unpack(">H", daten[:2])[0] if len(daten) >= 2 else -1
            self.schreiben.append((funktion, adr))
            return bytes([funktion | 0x80, 1])
        if funktion != 3 or len(daten) != 4:
            return bytes([funktion | 0x80, 1])
        register, anzahl = struct.unpack(">HH", daten)
        self.gelesen.append(register)
        if any(register <= s < register + anzahl for s in SERIEN):
            self.serien += 1
        if register in self.still:
            return None
        e = self._eintrag(register)
        if e is None:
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
