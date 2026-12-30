"""Nachgebauter Kostal Plenticore (Modbus TCP) für Tests – ohne Home Assistant, nur asyncio (Z-071).

Antwortet wie ein Plenticore laut den Quellen in ``kostal_lesen.py``: Gerät 71, nur Funktion 03, Adresse =
Registernummer. Float32 als zwei Worte, ab Werk niedriges Wort zuerst (CDAB, Register 5 = 0), umschaltbar auf ABCD
(``abcd``). Ein Block muss ganz in einem Register-Eintrag liegen (Anfang und Länge passen), sonst Ausnahme 2 – wie das
Gerät bei Lücken. Unbekannte Register: Ausnahme 2. Schreib-Anfragen (05, 06, 15, 16) werden ab Werk **nie** ausgeführt,
nur gezählt und mit Ausnahme 1 beantwortet – so bleiben alle Tests „keine Schreib-Anfrage“ gültig.

**Schreiben (Stufe 4, nur mit ``schreiben_erlaubt``):** Funktion 16 mit 2 Registern an 1034/1038/1040, sonst Ausnahme 2
(1042 und alles andere). Der Wert gilt in der Wortfolge des Nachbaus. Steht 1080 auf 2 („extern über Modbus“), regelt
der Nachbau danach nach dem Befehl: Jedes Akku-Schreiben startet die Wartezeit (``wartezeit_s``) neu, ein geschriebener
Sollwert (1034) gilt, solange irgendein Akku-Register geschrieben wird; nach Ablauf wieder „intern“ (582 = eingestellter
Wert). 582 folgt dem Sollwert bzw. wird an 1038/1040 gekappt. Steht 1080 nicht auf 2, nimmt er die Werte an und
ignoriert sie (wie der Kostal laut Doku). ``folgt_nicht``: nimmt an, regelt aber nicht danach; ``ausnahme_schreiben``:
beantwortet jedes Schreiben mit dieser Ausnahme; ``zeigt_sollwert``: 1034 zeigt immer den Wert ab Werk (NaN);
``stumm_nach`` n: nach n angenommenen Schreib-Anfragen antwortet er nicht mehr (wie ``stumm``); ``kappt_nach`` n: danach
schickt er nur den Anfang der Antwort und schließt die Verbindung, ``kappt_noch`` Mal (−1 = immer); ``zeigt_grenze``: 1038/1040 zeigen immer den Wert ab Werk (wie
vielleicht der G1, der dort die gültige Grenze zeigt). 1034 zeigt danach weiter den letzten Wert (wie am G1 vermutet). Lese-Anfragen auf die Register mit der Seriennummer (14, 527, 559, 1070)
werden gezählt (``serien``) – der Test prüft, dass keine kommt.

Dazu für Teil 2 des Gerätetests, jede denkbare Antwort des echten Geräts: ``sollwert_nach_sperre`` = „lebt“ (wie oben: ein
alter Sollwert gilt, solange 1038/1040 geschrieben werden), „sofort“ (weg, sobald 1038/1040 mehr als ``sofort_s`` nach dem
letzten 1034 kommen) oder „wartezeit“ (läuft für sich nach ``wartezeit_s`` ab); ``wacht_auf`` (nach einem Rückfall macht das
erste Schreiben von 1038/1040 den letzten Sollwert wieder gültig); ``nach_rueckfall_taub`` (danach wirkt nichts mehr);
``null_ist_frei`` (1034 = 0 heißt: regelt selbst); ``laden_hoechstens_w`` (lädt nie mit mehr, 0 = egal); ``pause_s`` (fällt
er aus einem Entladebefehl zurück, steht der Akku erst so lange still, bevor er wieder selbst regelt).

``grenzen_bleiben`` (Z-214): Geschriebene 1038/1040 gelten und stehen auch nach der Wartezeit weiter, solange 1080 auf 2
steht. Auf „Intern“ (1080 ≠ 2) zeigt er dann wie das echte Gerät die Werte ab Werk. Mit ``werte`` 1038 = 1040 = 0 dazu sieht
er aus wie der Kostal, dessen Akku auf „Extern“ nichts mehr tat.

``akku_voll`` (Z-218): Der Akku nimmt nichts mehr auf, egal was befohlen ist; entladen geht weiter. Den Ladestand (514, 210)
stellt der Test selbst.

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
import math
import struct
import time
from typing import Any

SERIEN = (14, 527, 559, 1070)
SOLLWERT = 1034
SCHREIBBAR = (SOLLWERT, 1038, 1040)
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
        self.schreiben: list[tuple[int, int]] = []  # jede Schreib-Anfrage (Funktion, Register), auch abgelehnte
        self.schreiben_erlaubt = False
        self.wartezeit_s = 60.0
        self.folgt_nicht = False
        self.ausnahme_schreiben = 0
        self.zeigt_grenze = False
        self.zeigt_sollwert = False  # 1034 zeigt immer den Wert ab Werk (NaN) statt des Befehls
        self.stumm_nach = 0  # nach so vielen angenommenen Schreib-Anfragen keine Antwort mehr (Verbindung hängt)
        self.kappt_nach, self.kappt_noch = 0, -1  # nach so vielen Schreib-Anfragen: Antwort abgeschnitten, Verbindung zu
        self._teil2_vorgaben()
        self.befehl: dict[int, float] = {}  # zuletzt geschrieben (fürs Zurücklesen)
        self.wirkt: dict[int, float] = {}  # gilt gerade (extern), leer nach Ablauf der Wartezeit
        self.extern_bis: float | None = None
        self.geschrieben_werte: list[tuple[int, float]] = []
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
                "geraet": self.geraet, "schreiben_erlaubt": self.schreiben_erlaubt, "extern": self.extern(),
                "befehl": {str(k): v for k, v in sorted(self.befehl.items())},
                "wirkt": {str(k): v for k, v in sorted(self.wirkt.items())},
                "geschrieben_werte": [[r, v] for r, v in self.geschrieben_werte], "wartezeit_s": self.wartezeit_s}

    def _teil2_vorgaben(self) -> None:
        """Schalter für Teil 2 des Gerätetests, ab Werk ohne Wirkung (Bedeutung: Kopf der Datei)."""
        self.sollwert_nach_sperre, self.sofort_s = "lebt", 5.0
        self.wacht_auf = self.nach_rueckfall_taub = self.null_ist_frei = self.grenzen_bleiben = False
        self.laden_hoechstens_w = self.pause_s = 0.0
        self.akku_voll = False
        self._pause_bis = -math.inf
        self.rueckfaelle = 0  # so oft ist er schon auf intern zurückgefallen
        self._sollwert_zeit = -math.inf  # letztes Schreiben von 1034 (monotonic)

    def extern(self) -> bool:
        """Regelt der Nachbau gerade nach dem Befehl? Nach Ablauf der Wartezeit zurück auf intern."""
        if self.extern_bis is not None and time.monotonic() >= self.extern_bis:
            if self.pause_s and self.wirkt.get(SOLLWERT, 0.0) > 0:
                self._pause_bis = self.extern_bis + self.pause_s
            self.extern_bis, self.wirkt = None, {}
            self.rueckfaelle += 1
        if (self.sollwert_nach_sperre == "wartezeit" and SOLLWERT in self.wirkt
                and time.monotonic() - self._sollwert_zeit >= self.wartezeit_s):
            del self.wirkt[SOLLWERT]  # der Sollwert läuft für sich ab, auch wenn 1038/1040 weiter geschrieben werden
        return self.extern_bis is not None

    def zuruecksetzen_schreiben(self) -> None:
        self.schreiben_erlaubt, self.wartezeit_s, self.folgt_nicht = False, 60.0, False
        self.ausnahme_schreiben, self.zeigt_grenze, self.zeigt_sollwert, self.stumm_nach = 0, False, False, 0
        self.kappt_nach, self.kappt_noch = 0, -1
        self._teil2_vorgaben()
        self.befehl, self.wirkt, self.extern_bis, self.geschrieben_werte = {}, {}, None, []

    def _akku_w(self, intern: float) -> float:
        """582 aus dem Befehl (extern) oder dem eingestellten Wert (intern), gekappt an 1038/1040."""
        if not self.extern() or self.folgt_nicht:
            if self.grenzen_bleiben and self._steuerung() == 2:
                intern = max(-self.werte[1038][1], min(self.werte[1040][1], intern)) + 0.0
            return 0.0 if time.monotonic() < self._pause_bis or (self.akku_voll and intern < 0) else intern
        p = self.wirkt.get(1034, intern)  # minus = laden, wie 582
        if self.null_ist_frei and self.wirkt.get(1034) == 0:
            p = intern
        if p < 0:
            p = max(p, -self.wirkt.get(1038, math.inf))
            if self.laden_hoechstens_w:
                p = max(p, -self.laden_hoechstens_w)
            if self.akku_voll:
                p = 0.0
        elif p > 0:
            p = min(p, self.wirkt.get(1040, math.inf))
        return p + 0.0

    def _steuerung(self) -> int:
        e = self._eintrag(1080)
        return int(e[1]) if e is not None else 0

    def _schreiben(self, daten: bytes) -> bytes:
        """Funktion 16 (nur mit ``schreiben_erlaubt``)."""
        if len(daten) != 9:
            return bytes([0x90, 3])
        register, anzahl, nbytes = struct.unpack(">HHB", daten[:5])
        if register not in SCHREIBBAR or anzahl != 2 or nbytes != 4:
            return bytes([0x90, 2])
        if self.ausnahme_schreiben:
            return bytes([0x90, int(self.ausnahme_schreiben)])
        w1, w2 = struct.unpack(">HH", daten[5:9])
        hoch, tief = (w1, w2) if self.abcd else (w2, w1)
        wert = struct.unpack(">f", struct.pack(">HH", hoch, tief))[0]
        self.befehl[register] = wert
        self.geschrieben_werte.append((register, wert))
        if self.stumm_nach and len(self.geschrieben_werte) >= self.stumm_nach:
            self.stumm = True  # diese Antwort geht noch raus, danach keine mehr
        if self._steuerung() == 2:  # nur „extern über Modbus“ wirkt; sonst still ignorieren
            war_extern = self.extern()
            if self.nach_rueckfall_taub and self.rueckfaelle:
                return struct.pack(">BHH", 16, register, 2)
            if register == SOLLWERT:
                self._sollwert_zeit = time.monotonic()
            elif self.wacht_auf and self.rueckfaelle and not war_extern and SOLLWERT in self.befehl:
                self.wirkt[SOLLWERT] = self.befehl[SOLLWERT]
            elif self.sollwert_nach_sperre == "sofort" and time.monotonic() - self._sollwert_zeit > self.sofort_s:
                self.wirkt.pop(SOLLWERT, None)
            self.wirkt[register] = wert
            if self.grenzen_bleiben and register != SOLLWERT:
                self.werte[register] = ("f32", wert)
            self.extern_bis = time.monotonic() + float(self.wartezeit_s)
        return struct.pack(">BHH", 16, register, 2)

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
            if funktion == 16 and self.schreiben_erlaubt:
                return self._schreiben(daten)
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
        if register == 582:
            e = (e[0], int(round(self._akku_w(float(e[1])))))
        elif register == 1034 and register in self.befehl and not self.zeigt_sollwert:
            e = ("f32", self.befehl[register])
        elif register in (1038, 1040) and self.extern() and register in self.wirkt and not self.zeigt_grenze:
            e = ("f32", self.wirkt[register])
        elif register in (1038, 1040) and self.grenzen_bleiben and self._steuerung() != 2:
            e = self._ab_werk[register]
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
                rahmen = struct.pack(">HHHB", kennung, 0, len(antwort) + 1, geraet) + antwort
                if self.kappt_nach and self.kappt_noch and len(self.geschrieben_werte) >= self.kappt_nach:
                    self.kappt_noch -= 1 if self.kappt_noch > 0 else 0
                    w.write(rahmen[:9])  # Kopf und ein Stück der Antwort
                    await w.drain()
                    return
                w.write(rahmen)
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.offen -= 1
            w.close()
