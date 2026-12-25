"""SMA-Wechselrichter über Modbus TCP lesen – Stufe 2 des Testplans für andere Wechselrichter (Z-069), **nur lesen**.

Ohne Home Assistant (wie die ``*_kern``-Dateien), damit die Unit-Tests es ohne HA prüfen.

**Schreibt nie.** Es gibt hier nur Funktion 03 (Holding-Register lesen) und, falls das Gerät 03 für ein Register ablehnt,
einmal 04 (Input-Register lesen). Andere Funktionen lehnt ``Leser.lesen`` ab, eine Schreibfunktion (05, 06, 15, 16) gibt es
nicht; ``tests/test_sma_lesen.py`` prüft das. Gelesen werden nur die Register aus ``REGISTER``.

**Quellen** (17.12.2026, nicht am Gerät geprüft): Register, Datentypen, Geräte-Nummer 3, Port 502, Adresse = Registernummer
(kein Versatz), Byte-Reihenfolge big-endian und Lesen mit Funktion 03 aus zwei am Gerät erprobten Projekten (evcc-Vorlage
„sma-hybrid“, Akku-Adapter für den Sunny Tripower Smart Energy mit BYD HVS). 41193/41195 (Rückfall der externen
Leistungsvorgabe) nur aus der Recherche vom 16.12., 30059 (Firmware) ohne geprüfte Quelle – liefert das Gerät sie nicht,
steht das als „nicht lesbar“ im Ergebnis, die Probe besteht trotzdem. Die Quellen widersprechen sich, ob 30845 und 30053
mit 03 oder 04 zu lesen sind; darum versucht die Probe 04, wenn 03 abgelehnt wird.
Zuletzt liest die Probe drei Register nur zur Ansicht (``ZUSATZ``): 40073 und 40723 (untere Entladegrenze und Notstromreserve
in %, Einstellungen im Speicher des Wechselrichters, die 2.0 nie schreibt) und 30217 (laut Foren das Netzrelais,
unbestätigt). Was dort schiefgeht, ändert das Ergebnis der Probe nie.

**NaN:** SMA meldet „kein Wert“ mit festen Mustern (U32 ``0xFFFFFFFF``, Aufzählung ``0x00FFFFFD``, S32 ``0x80000000``).
Die gelten als „nicht lesbar“, nie als 0.

**Schonend:** eine Verbindung je Durchgang, danach zu; zwischen zwei Anfragen eine Pause (``ABSTAND_S``).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import struct
from typing import Any

PORT, GERAET = 502, 3
NUR_LESEN = (3, 4)  # Modbus-Funktionen, die dieses Modul überhaupt sendet
ABSTAND_S = 0.5  # Pause nach jeder Anfrage
ZEIT_S = 5.0  # Verbindung aufbauen, Antwort abwarten

# Name: (Register, Typ, Faktor). Typ: "u32", "s32", "enum" (U32 mit eigenem NaN), "roh" (U32 unverändert, z. B. Firmware)
# Reihenfolge = Reihenfolge der Probe: zuerst, was für „bestanden“ zählt, dann die Register mit unsicherer Quelle, ganz
# hinten ``ZUSATZ``
REGISTER: dict[str, tuple[int, str, float]] = {
    "soc": (30845, "u32", 1),
    "laden_w": (31393, "u32", 1),
    "entladen_w": (31395, "u32", 1),
    "ac_w": (30775, "s32", 1),
    "spannung_v": (30851, "u32", 0.01),
    "temperatur_c": (30849, "s32", 0.1),
    "steuerung_verfuegbar": (31061, "enum", 1),
    "geraeteklasse": (30051, "enum", 1),
    "geraetetyp": (30053, "enum", 1),
    "rueckfall_art": (41193, "enum", 1),
    "rueckfall_zeit_s": (41195, "u32", 1),
    "firmware": (30059, "roh", 1),
    "untergrenze": (40073, "u32", 1),
    "reserve": (40723, "u32", 1),
    "netzrelais": (30217, "enum", 1),
}
ZUSATZ = ("untergrenze", "reserve", "netzrelais")  # nur zur Ansicht: Ein Fehler dabei ist nur „nicht lesbar“
PROBE = tuple(REGISTER)  # alles, in dieser Reihenfolge
MAX_STUMM = 3  # so viele Register ohne Antwort, solange noch nichts gelesen ist: das Gerät gilt als stumm
MESSEN = ("soc", "laden_w", "entladen_w", "ac_w")  # laufend
GERAETETYPEN = {19048: "STP5.0-3SE-40", 19049: "STP6.0-3SE-40", 19050: "STP8.0-3SE-40", 19051: "STP10.0-3SE-40"}
JA, NEIN = 1129, 1130  # 31061 „Steuerung verfügbar“
RUECKFALL_BLEIBT, RUECKFALL_WERT = 2506, 2507  # 41193 nach Ablauf der Zeit: Vorgabe bleibt / Rückfallwert

# Ergebnis der Probe (Zustand des Sensors „Lese-Probe“)
BESTANDEN, NICHT_BESTANDEN, KEINE_VERBINDUNG = "bestanden", "nicht_bestanden", "keine_verbindung"


class ModbusFehler(Exception):
    """Antwort passt nicht zur Anfrage (Kennung, Gerät, Funktion, Länge)."""


class Ausnahme(ModbusFehler):
    """Das Gerät meldet eine Modbus-Ausnahme (z. B. 2 = Register gibt es nicht)."""

    def __init__(self, code: int) -> None:
        super().__init__(f"Ausnahme {code}")
        self.code = code


def dekodieren(worte: list[int] | tuple[int, ...], typ: str, faktor: float = 1) -> float | int | None:
    """Zwei 16-Bit-Worte (höheres zuerst) → Wert; None bei NaN."""
    roh = (worte[0] << 16) | worte[1]
    if typ == "s32":
        if roh == 0x80000000:
            return None
        wert = roh - (1 << 32) if roh & 0x80000000 else roh
    else:
        if roh == 0xFFFFFFFF or (typ == "enum" and roh == 0x00FFFFFD):
            return None
        wert = roh
    if typ == "roh":
        return roh
    return round(wert * faktor, 3) if faktor != 1 else wert


class Leser:
    """Eine Modbus-TCP-Verbindung, nur Funktion 03. ``async with Leser(host) as l: await l.lesen(30845)``."""

    def __init__(self, host: str, port: int = PORT, geraet: int = GERAET, zeit_s: float = ZEIT_S,
                 abstand_s: float = ABSTAND_S) -> None:
        self.host, self.port, self.geraet, self.zeit_s, self.abstand_s = host, int(port), int(geraet), zeit_s, abstand_s
        self._kennung = 0
        self._r: asyncio.StreamReader | None = None
        self._w: asyncio.StreamWriter | None = None

    async def __aenter__(self) -> Leser:
        self._r, self._w = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), self.zeit_s)
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._w is not None:
            self._w.close()
            try:
                await asyncio.wait_for(self._w.wait_closed(), 2)
            except (OSError, asyncio.TimeoutError):
                pass
        self._r = self._w = None

    async def lesen(self, register: int, anzahl: int = 2, funktion: int = 3) -> list[int]:
        """Register lesen: Funktion 03 (Holding) oder 04 (Input), sonst nichts. Adresse = Registernummer."""
        if funktion not in NUR_LESEN:
            raise ValueError("nur lesen")
        assert self._r is not None and self._w is not None
        self._kennung = (self._kennung + 1) & 0xFFFF
        pdu = struct.pack(">BHH", funktion, register, anzahl)
        self._w.write(struct.pack(">HHHB", self._kennung, 0, len(pdu) + 1, self.geraet) + pdu)
        await self._w.drain()
        kopf = await asyncio.wait_for(self._r.readexactly(7), self.zeit_s)
        kennung, protokoll, laenge, geraet = struct.unpack(">HHHB", kopf)
        if protokoll != 0 or laenge < 2 or laenge > 260:
            raise ModbusFehler("Kopf passt nicht")
        rest = await asyncio.wait_for(self._r.readexactly(laenge - 1), self.zeit_s)
        try:
            if kennung != self._kennung or geraet != self.geraet:
                raise ModbusFehler("Kennung oder Gerät passt nicht")
            if rest[0] == funktion | 0x80 and len(rest) >= 2:
                raise Ausnahme(rest[1])
            if rest[0] != funktion or len(rest) < 2 or rest[1] != 2 * anzahl or len(rest) != 2 + 2 * anzahl:
                raise ModbusFehler("Antwort passt nicht")
            return list(struct.unpack(f">{anzahl}H", rest[2:]))
        finally:
            await asyncio.sleep(self.abstand_s)

    async def wert(self, name: str, funktion: int = 3) -> float | int | None:
        reg, typ, faktor = REGISTER[name]
        return dekodieren(await self.lesen(reg, funktion=funktion), typ, faktor)


class Unlesbar(str):
    """Ein Register ohne Wert, so wie es im Attribut „nicht_lesbar“ und in der Diagnose steht: „soc: Ausnahme 2“. Was daraus
    folgt, hängt an ``name`` und ``stumm`` (es gab gar keine Antwort), nie am Text."""

    name: str = ""
    stumm: bool = False


def _unlesbar(name: str, warum: str, stumm: bool = False) -> Unlesbar:
    u = Unlesbar(f"{name}: {warum}")
    u.name, u.stumm = name, stumm
    return u


async def durchgang(host: str, port: int, geraet: int, namen: tuple[str, ...], funktion_04: bool = False,
                    funktionen: dict[str, int] | None = None,
                    wert: Callable[[Leser, str, int], Awaitable[Any]] | None = None,
                    **kw: Any) -> tuple[dict[str, Any], list[Unlesbar], str | None, dict[str, int]]:
    """``namen`` lesen, danach die Verbindung schließen. → (Werte, nicht lesbar, Fehler-Code oder None, Register mit 04).

    - ``funktionen``: Register, die mit 04 zu lesen sind (aus der Probe), sonst 03.
    - ``funktion_04``: lehnt das Gerät 03 für ein Register ab, einmal mit 04 versuchen (nur die Probe).
    - ``wert``: eigene Lese-Funktion (Leser, Name, Funktion) → Wert oder None, z. B. für Kostal (Z-071); ohne: SMA.
    - Antwortet ein einzelnes Register nicht, steht es als ``stumm`` in der Liste; danach neu verbinden (eine späte
      Antwort käme sonst bei der nächsten Anfrage an) und weiterlesen. Antworten die ersten ``MAX_STUMM`` Register
      gar nicht, gilt das Gerät als stumm.
    - Bricht die Verbindung erst bei ``ZUSATZ`` ab (nur SMA), ist das kein Fehler: Der Rest gilt als nicht lesbar.
    Fehlertexte enthalten nie die Adresse (Diagnose)."""
    werte: dict[str, Any] = {}
    fehlt: list[Unlesbar] = []
    mit_04: dict[str, int] = {}
    vorgabe = funktionen or {}
    offen = list(namen)
    stumm = 0
    try:
        while offen:
            async with Leser(host, port, geraet, **kw) as leser:
                while offen:
                    name = offen.pop(0)
                    fc = vorgabe.get(name, 3)
                    try:
                        try:
                            v = await (wert(leser, name, fc) if wert else leser.wert(name, funktion=fc))
                        except Ausnahme as a:
                            if not (funktion_04 and fc == 3):
                                fehlt.append(_unlesbar(name, f"Ausnahme {a.code}"))
                                continue
                            try:
                                v = await (wert(leser, name, 4) if wert else leser.wert(name, funktion=4))
                            except Ausnahme as a4:
                                fehlt.append(_unlesbar(name, f"Ausnahme {a.code}/{a4.code}"))
                                continue
                            fc = 4
                    except asyncio.TimeoutError:
                        fehlt.append(_unlesbar(name, "keine Antwort", stumm=True))
                        stumm += 1
                        if not werte and stumm >= MAX_STUMM:
                            return werte, fehlt, "zeitueberschreitung", mit_04
                        break  # neu verbinden
                    if fc == 4:
                        mit_04[name] = 4
                    if v is None:
                        fehlt.append(_unlesbar(name, "NaN"))
                    else:
                        werte[name] = v
    except asyncio.TimeoutError:  # Verbindung kam nicht zustande
        fehler = "zeitueberschreitung"
    except ModbusFehler:
        fehler = "antwort_passt_nicht"
    except (OSError, asyncio.IncompleteReadError):
        fehler = "keine_verbindung"
    else:
        return werte, fehlt, "zeitueberschreitung" if not werte and stumm else None, mit_04
    if wert is None and werte:
        rest = [n for n in namen if n not in werte and n not in {f.name for f in fehlt}]
        if rest and set(rest) <= set(ZUSATZ):
            return werte, [*fehlt, *(_unlesbar(n, fehler) for n in rest)], None, mit_04
    return werte, fehlt, fehler, mit_04


def firmware_text(roh: int) -> str | None:
    """30059 → „4.08.39.R“: Haupt- und Unterversion BCD, Build binär, Art 4 = R (Release). Am Gerät bestätigt nur mit
    0x04082704 = 4.08.39.R; andere Arten als 4 oder Bytes, die kein BCD sind → None (dann bleibt nur der Rohwert)."""
    haupt, unter, build, art = int(roh).to_bytes(4, "big")
    if art != 4 or any(b >> 4 > 9 or b & 15 > 9 for b in (haupt, unter)):
        return None
    bcd = lambda b: (b >> 4) * 10 + (b & 15)  # noqa: E731
    return f"{bcd(haupt)}.{bcd(unter):02d}.{build:02d}.R"


def bewerten(werte: dict[str, Any], fehlt: list[str], fehler: str | None, byd_soc: float | None,
             mit_04: dict[str, int] | None = None) -> dict[str, Any]:
    """Ergebnis der Lese-Probe, sprachneutral (Codes statt Sätze)."""
    hinweise: list[str] = []
    soc = werte.get("soc")
    if fehler is not None and not werte:
        zustand = KEINE_VERBINDUNG
    elif (soc is None or not 0 <= soc <= 100 or "laden_w" not in werte or "entladen_w" not in werte
          or fehler is not None):
        zustand = NICHT_BESTANDEN
    else:
        zustand = BESTANDEN
    if (t := werte.get("geraetetyp")) is not None and t not in GERAETETYPEN:
        hinweise.append("geraetetyp_unbekannt")
    if werte.get("steuerung_verfuegbar") == NEIN:
        hinweise.append("steuerung_nicht_verfuegbar")
    art = werte.get("rueckfall_art")
    if art == RUECKFALL_BLEIBT:
        hinweise.append("rueckfall_bleibt")
    elif art is None:
        hinweise.append("rueckfall_unbekannt")
    if soc is not None and byd_soc is not None and abs(soc - byd_soc) > 10:
        hinweise.append("soc_weicht_ab")
    erg: dict[str, Any] = {"zustand": zustand, "fehler": fehler, "werte": dict(werte), "nicht_lesbar": list(fehlt),
                           "hinweise": hinweise, "byd_soc": byd_soc, "funktion_04": sorted(mit_04 or {})}
    if (t := werte.get("geraetetyp")) in GERAETETYPEN:
        erg["modell"] = GERAETETYPEN[t]
    if "firmware" in werte:
        erg["werte"]["firmware"] = f"0x{int(werte['firmware']):08X}"  # roh, bleibt immer dabei
        if (fw := firmware_text(werte["firmware"])) is not None:
            erg["firmware"] = fw
    return erg
