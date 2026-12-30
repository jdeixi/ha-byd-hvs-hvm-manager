"""Nachgebauter SMA-Wechselrichter (Modbus TCP) für Tests – ohne Home Assistant, nur asyncio.

Antwortet wie ein Sunny Tripower Smart Energy laut den Quellen in ``sma_lesen.py``: Gerät 3, Funktion 03 (und 04),
U32/S32 als zwei Worte, höheres zuerst. Register ohne Wert (die Steuer-Register 40149/40151 sind nur zum Schreiben)
antworten mit dem NaN-Muster. Unbekannte Register: Ausnahme 2. Schreib-Anfragen (05, 06, 15, 16) werden ab Werk **nie**
ausgeführt, nur gezählt und mit Ausnahme 1 beantwortet – so bleiben alle Tests „keine Schreib-Anfrage“ gültig.

**Schreiben (Stufe 4, nur mit ``schreiben_erlaubt``):** Funktion 16 mit 2 Registern an 41259, 40793–40801 (je das erste
von zweien), sonst Ausnahme 2. Diese Register lesen sich danach als 0 (wie laut Berichten am Gerät). Bis ``rueckfall_s``
nach dem letzten Schreiben gilt das **Fenster**, danach regelt der Nachbau wieder selbst; „selbst“ ist die eingestellte
Akku-Leistung (31395 − 31393 aus ``werte``, plus = entladen):

- 1438: wie selbst, begrenzt auf 0/kleinste … größte Leistung je Richtung;
- 2289/2290: lädt/entlädt mit der **größten** Leistung der Richtung, höchstens ``geraet_max_w``. Eine offene Grenze
  hieße also volle Leistung; ``zwang_max_w`` merkt sich die höchste, die je anlag – auch zwischen zwei Registern eines
  Satzes. Damit prüft der Test die Schreibreihenfolge.

Schalter für Geräte, die sich anders verhalten: ``folgt_nicht`` (nimmt alles an, tut nichts – wie bei 40151 = 802),
``kein_netzladen`` (2289 lädt nicht aus dem Netz, ältere Firmware), ``kein_rueckfall`` (das Fenster gilt für immer),
``offen_ist_null`` (Werte über ``geraet_max_w`` gelten als 0), ``ablehnen`` {Register: [Werte]} bzw. ``ablehnen_ab``
(Watt-Werte ab dieser Größe) mit Ausnahme 3, ``ausnahme_schreiben`` (jedes Schreiben), ``stumm_nach`` n (nach n
angenommenen Schreib-Anfragen keine Antwort mehr), ``stoss_w`` (Spitze für ``STOSS_S`` Sekunden nach 2290 → 1438),
``zu_viel_w`` (hält sich beim Zwingen nicht an die Leistung).

Dazu für Teil 2 des Gerätetests: ``zwang_bleibt`` (aus 2289/2290 kein Rückfall, aus 1438 schon), ``laedt_nach_sperre`` (nach
2289 lädt er in der Automatik mit gesperrtem Entladen weiter wie zuvor, bis ein Satz mit offener Entladegrenze kommt),
``entladen_nur_grenze`` (2290 begrenzt nur, erzwingt nichts), ``laden_hoechstens_w`` (lädt nie mit mehr, 0 = egal). Fürs
Vollladen (Z-218): ``akku_voll`` (nimmt nichts mehr auf, egal was befohlen ist; den Ladestand 30845 stellt der Test selbst).

Die AC-Leistung (30775, minus = Bezug aus dem Netz) steht ab Werk fest auf 1234. Solange das Fenster gilt, ist sie die
Akku-Leistung plus ``sonne_w`` (PV-Leistung, ab Werk 0 = Abend); mit ``sonne_w`` immer. So lässt sich nachstellen, dass der
Akku aus der Sonne lädt statt aus dem Netz.

Einstellbar: ``versatz`` (−1 = das Gerät erwartet Register − 1, wie manche Quellen), ``geraet`` (Gerätenummer),
``nur_04`` (Register, die nur mit Funktion 04 antworten), ``still`` (Register ohne jede Antwort, wie ein Gerät,
das ein Register nicht kennt und schweigt), ``stumm`` (gar keine Antwort).
"""

from __future__ import annotations

import asyncio
import struct
import time
from typing import Any

AUTOMATIK, LADEN, ENTLADEN = 1438, 2289, 2290
ART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL = 41259, 40793, 40795, 40797, 40799, 40801
SCHREIBBAR = (ART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)
STOSS_S = 12.0
NAN_U32, NAN_S32, NAN_ENUM = 0xFFFFFFFF, 0x80000000, 0x00FFFFFD


def vorgaben() -> dict[int, int]:
    """Register → 32-Bit-Rohwert (Testwerte, keine echten Messwerte)."""
    return {30051: 8009, 30053: 19048, 30059: 0x03270052, 30775: 1234, 30845: 57, 30849: 215, 30851: 40210,
            31061: 1129, 31393: 800, 31395: 0, 41193: 2507, 41195: 600, 41215: 0,
            40073: 10, 40723: 15, 30217: 51,  # nur lesen: untere Entladegrenze %, Notstromreserve %, Netzrelais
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
        self.zuruecksetzen_schreiben()

    def zuruecksetzen_schreiben(self) -> None:
        self.schreiben_erlaubt = self.folgt_nicht = self.kein_netzladen = False
        self.kein_rueckfall = self.offen_ist_null = False
        self.rueckfall_s, self.geraet_max_w = 300.0, 5000.0
        self.ablehnen: dict[int, list[int]] = {}
        self.ablehnen_ab = self.ausnahme_schreiben = self.stumm_nach = 0
        self.stoss_w = self.zu_viel_w = 0.0
        self.fenster: dict[int, int] = {}  # was gerade gilt, leer nach dem Rückfall
        self.geschrieben_werte: list[tuple[int, int]] = []  # angenommen, in Reihenfolge
        self.geschrieben_zeit: list[float] = []  # dazu die Zeit (monotonic)
        self.zwang_max_w = 0.0  # höchste erzwungene Leistung, die je anlag
        self._stoss_bis = 0.0
        self.zwang_bleibt = self.laedt_nach_sperre = self.entladen_nur_grenze = False
        self.laden_hoechstens_w = 0.0
        self.akku_voll = False
        self.sonne_w = 0.0
        self._laedt_noch = 0.0  # Ladeleistung, die nach 2289 → 1438 bleibt (nur mit laedt_nach_sperre)

    def fenster_gilt(self) -> bool:
        bleibt = self.kein_rueckfall or (self.zwang_bleibt and self.fenster.get(ART) in (LADEN, ENTLADEN))
        if self.fenster and not bleibt and time.monotonic() - self.geschrieben_zeit[-1] >= self.rueckfall_s:
            self.fenster, self._laedt_noch = {}, 0.0
        return bool(self.fenster)

    def _grenze(self, register: int) -> float:
        w = self.fenster.get(register)
        if w is None:
            return self.geraet_max_w if register in (LADEN_MAX, ENTLADEN_MAX) else 0.0
        if self.offen_ist_null and w > self.geraet_max_w:
            return 0.0
        return min(float(w), self.geraet_max_w)

    def akku_w(self) -> float:
        """Akku-Leistung (plus = entladen): eingestellt oder nach dem Fenster."""
        w = self._akku_w()
        return 0.0 if self.akku_voll and w < 0 else w

    def _akku_w(self) -> float:
        selbst = float(self.werte.get(31395, 0)) - float(self.werte.get(31393, 0))
        if not self.fenster_gilt() or self.folgt_nicht:
            return selbst
        if time.monotonic() < self._stoss_bis:
            return self.stoss_w
        art = self.fenster.get(ART, AUTOMATIK)
        if art == LADEN:
            if self.kein_netzladen:
                return min(0.0, selbst)
            w = self.zu_viel_w or self._grenze(LADEN_MAX)
            return -(min(w, self.laden_hoechstens_w) if self.laden_hoechstens_w else w)
        if art == ENTLADEN and self.entladen_nur_grenze:
            return min(selbst, self._grenze(ENTLADEN_MAX))
        if art == ENTLADEN:
            return self.zu_viel_w or self._grenze(ENTLADEN_MAX)
        if self._laedt_noch and self.fenster.get(ENTLADEN_MAX) == 0:
            return -self._laedt_noch
        if selbst < 0:
            return -min(max(-selbst, self._grenze(LADEN_MIN)), self._grenze(LADEN_MAX))
        return min(max(selbst, self._grenze(ENTLADEN_MIN)), self._grenze(ENTLADEN_MAX))

    def _schreiben(self, daten: bytes) -> bytes:
        """Funktion 16 (nur mit ``schreiben_erlaubt``)."""
        if len(daten) != 9:
            return bytes([0x90, 3])
        adr, anzahl, nbytes = struct.unpack(">HHB", daten[:5])
        register = adr - self.versatz
        if register not in SCHREIBBAR or anzahl != 2 or nbytes != 4:
            return bytes([0x90, 2])
        wert = struct.unpack(">I", daten[5:9])[0]
        if self.ausnahme_schreiben:
            return bytes([0x90, int(self.ausnahme_schreiben)])
        if wert in self.ablehnen.get(register, ()) or (register != ART and self.ablehnen_ab and wert >= self.ablehnen_ab):
            return bytes([0x90, 3])
        self.fenster_gilt()
        if register == ART and self.fenster.get(ART) == ENTLADEN and wert == AUTOMATIK and self.stoss_w:
            self._stoss_bis = time.monotonic() + STOSS_S
        if self.laedt_nach_sperre and register == ART and wert == AUTOMATIK and self.fenster.get(ART) == LADEN:
            self._laedt_noch = max(0.0, -self.akku_w())
        elif (register == ENTLADEN_MAX and wert > 0) or (register == ART and wert != AUTOMATIK):
            self._laedt_noch = 0.0
        self.geschrieben_werte.append((register, wert))
        self.geschrieben_zeit.append(time.monotonic())
        self.fenster[register] = wert
        if self.fenster.get(ART) in (LADEN, ENTLADEN) and not self.folgt_nicht:
            self.zwang_max_w = max(self.zwang_max_w, abs(self.akku_w()))
        if self.stumm_nach and len(self.geschrieben_werte) >= self.stumm_nach:
            self.stumm = True  # diese Antwort geht noch raus, danach keine mehr
        return struct.pack(">BHH", 16, adr, 2)

    def zustand(self) -> dict[str, Any]:
        return {"anfragen": {str(k): v for k, v in sorted(self.anfragen.items())}, "schreiben": len(self.schreiben),
                "verbindungen": self.verbindungen, "offen": self.offen, "hoechstens_offen": self.hoechstens_offen,
                "versatz": self.versatz, "geraet": self.geraet, "schreiben_erlaubt": self.schreiben_erlaubt,
                "fenster_gilt": self.fenster_gilt(), "fenster": {str(k): v for k, v in sorted(self.fenster.items())},
                "geschrieben_werte": [[r, v] for r, v in self.geschrieben_werte], "zwang_max_w": self.zwang_max_w,
                "akku_w": self.akku_w(), "seit_schreiben_s": (round(time.monotonic() - self.geschrieben_zeit[-1], 1)
                                                              if self.geschrieben_zeit else None)}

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
            if funktion == 16 and self.schreiben_erlaubt:
                return self._schreiben(daten)
            return bytes([funktion | 0x80, 1])
        if funktion not in (3, 4) or len(daten) != 4:
            return bytes([funktion | 0x80, 1])
        adr, anzahl = struct.unpack(">HH", daten)
        register = adr - self.versatz  # versatz −1: das Gerät nimmt Adresse = Register − 1
        if register in self.still:
            return None
        if self.schreiben_erlaubt and register in SCHREIBBAR and register not in self.werte and anzahl == 2:
            return struct.pack(">BBHH", funktion, 4, 0, 0)  # Schreib-Register lesen sich als 0
        if anzahl != 2 or register not in self.werte:
            return bytes([funktion | 0x80, 2])
        if (funktion == 3) == (register in self.nur_04):
            return bytes([funktion | 0x80, 1])
        roh = self.werte[register] & 0xFFFFFFFF
        if register in (31393, 31395) and self.fenster_gilt():
            w = self.akku_w()
            roh = int(round(max(0.0, w if register == 31395 else -w)))
        elif register == 30775 and roh != NAN_S32 and (self.sonne_w or self.fenster_gilt()):
            roh = int(round(self.akku_w() + self.sonne_w)) & 0xFFFFFFFF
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
