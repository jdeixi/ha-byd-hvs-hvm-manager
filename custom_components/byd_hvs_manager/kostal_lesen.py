"""Kostal Plenticore über Modbus TCP lesen – Stufe 2 des Testplans für andere Wechselrichter (Z-071), **nur lesen**.

Ohne Home Assistant (wie ``sma_lesen``), damit die Unit-Tests es ohne HA prüfen. Verbindung und Durchgang kommen aus
``sma_lesen`` (``Leser``, ``durchgang``): nur Funktion 03, eine Verbindung je Durchgang, keine Schreibfunktion. (Schreiben
kann nur der Kostal-Gerätetest, Stufe 4, über ``kostal_schreiben``.)

**Schreibt nie.** Gelesen werden nur die Register aus ``REGISTER``, alle mit Funktion 03. Die Register mit der
Seriennummer (14, 527, 559, 1070) stehen bewusst nicht in der Liste; ``tests/test_kostal_lesen.py`` prüft das.

**Quellen** (17.12.2026, nicht am Gerät geprüft): Port 1502, Gerät 71, Adresse = Registernummer, Funktion 03 aus der
Kostal-Schnittstellenbeschreibung (Rev. 2.10, über die Recherche vom 16.12.); Register, Typen und Vorzeichen aus
mehreren offenen Projekten (nymea ``kostal-registers.json``, openWB ``kostal_plenticore/bat.py``, evcc-Vorlage
``kostal-plenticore-gen2``, eine HA-Integration für die Kostal-Akkusteuerung). Selbst nachgelesen: 514 (U16, %),
582 (S16, W; minus = laden, plus = entladen – openWB dreht das Vorzeichen für „+ = laden“).

**Byte-Reihenfolge:** 32-Bit-Werte (Float32) stehen ab Werk als CDAB (niedriges Wort zuerst), umschaltbar auf ABCD;
Register 5 sagt, was gilt (0 = CDAB, 1 = ABCD). An einem G1 mit UI 01.30.12092 / MC 01.80 gelesen (18.12.2026): alle
Register der Probe lesbar, auch 5 (= 0), 1080 und 1034–1044. Ob ältere Firmware Register 5 hat, ist offen. Darum hängt
„bestanden“ weiter nur an 514 und 582 (je ein Register, ohne Reihenfolge); 210 (Ladestand mit Nachkommastellen) dient als Gegenprobe: weicht er
von 514 ab, stimmt die Reihenfolge vermutlich nicht. Float32-Werte (Zähler, AC) kommen erst in die Sensoren, wenn eine
Probe die Reihenfolge so bestätigt hat – sonst bleiben sie leer. NaN oder unendlich gilt als „nicht lesbar“, nie als 0.

**Schonend:** Kostal empfiehlt mindestens 1 s zwischen zwei Anfragen (``ABSTAND_S``). Andere Modbus-Programme am selben
Wechselrichter können stören (evcc: „nur ein System“).
"""

from __future__ import annotations

import math
import struct
from typing import Any

from .sma_lesen import BESTANDEN, KEINE_VERBINDUNG, NICHT_BESTANDEN, Leser, durchgang  # noqa: F401 (weitergereicht)

PORT, GERAET = 1502, 71
ABSTAND_S = 1.0

# Name: (Register, Typ, Anzahl Register). Typ: "u16", "s16", "u8" (niedriges Byte eines Registers), "f32" (Float32,
# Wortfolge aus Register 5), "str" (ASCII, 2 Zeichen je Register, höheres Byte zuerst, mit NUL aufgefüllt).
# Reihenfolge = Reihenfolge der Probe: zuerst, was für „bestanden“ zählt, dann die Byte-Reihenfolge (vor jedem Float32),
# Texte zuletzt.
REGISTER: dict[str, tuple[int, str, int]] = {
    "soc": (514, "u16", 1),
    "akku_w": (582, "s16", 1),
    "reihenfolge": (5, "u16", 1),
    "steuerung": (1080, "u8", 1),
    "soc_genau": (210, "f32", 2),
    "netz_w": (252, "f32", 2),  # plus = Netzbezug, minus = Einspeisung (an einem G1 mit der App verglichen, 18.12.2026)
    "ac_w": (172, "f32", 2),
    "haus_aus_akku_w": (106, "f32", 2),
    "strom_a": (200, "f32", 2),
    "spannung_v": (216, "f32", 2),
    "temperatur_c": (214, "f32", 2),
    "min_soc": (1042, "f32", 2),
    "max_soc": (1044, "f32", 2),
    "lade_max_w": (1038, "f32", 2),
    "entlade_max_w": (1040, "f32", 2),
    "sollwert_w": (1034, "f32", 2),
    "produkt": (768, "str", 32),
    "mc": (38, "str", 8),
    "ioc": (46, "str", 8),
}
NIE_LESEN = (14, 527, 559, 1070)  # Seriennummern
PROBE = tuple(REGISTER)
MESSEN = ("soc", "akku_w", "netz_w", "ac_w")  # laufend
STEUERUNG_MODBUS = 2  # 1080: 0 keine, 1 digitale Ein-/Ausgänge, 2 Modbus (extern über Protokoll)
SOC_TOLERANZ = 2  # Punkte zwischen 514 und 210, darüber: Byte-Reihenfolge prüfen


def dekodieren(worte: list[int] | tuple[int, ...], typ: str, abcd: bool = False) -> float | int | str | None:
    """Register-Worte → Wert; None bei NaN, unendlich oder leerem Text."""
    if typ == "u16":
        return worte[0]
    if typ == "s16":
        return worte[0] - 0x10000 if worte[0] & 0x8000 else worte[0]
    if typ == "u8":
        return worte[0] & 0xFF
    if typ == "f32":
        hoch, tief = (worte[0], worte[1]) if abcd else (worte[1], worte[0])
        f = struct.unpack(">f", struct.pack(">HH", hoch, tief))[0]
        return round(f, 2) if math.isfinite(f) else None
    if typ == "str":
        roh = b"".join(struct.pack(">H", w) for w in worte).split(b"\0")[0]
        t = "".join(c if c.isprintable() else "?" for c in roh.decode("ascii", "replace")).strip()
        return t or None
    raise ValueError(typ)


F32 = tuple(n for n, (_r, t, _c) in REGISTER.items() if t == "f32")


def wortfolge_geprueft(werte: dict[str, Any]) -> bool:
    """Passt der Ladestand mit Kommastelle (210, Float32) zum ganzen (514, U16)? Nur dann stimmt die Wortfolge sicher."""
    soc, genau = werte.get("soc"), werte.get("soc_genau")
    try:
        return soc is not None and genau is not None and abs(genau - soc) <= SOC_TOLERANZ
    except OverflowError:  # eine ganze Zahl, die in keine Kommazahl passt
        return False


def veroeffentlichen(werte: dict[str, Any], geprueft: bool) -> dict[str, Any]:
    """Werte für die Sensoren: Float32 nur mit geprüfter Wortfolge – sonst leer, nie eine falsche Zahl."""
    return dict(werte) if geprueft else {k: v for k, v in werte.items() if k not in F32}


class Dekoder:
    """Lese-Funktion für ``sma_lesen.durchgang``: liest ein Register aus ``REGISTER`` und merkt sich Register 5.
    ``geprueft``: die letzte Probe hat die Wortfolge bestätigt (210 passt zu 514); ohne das liest das laufende Lesen keine
    Float32-Register."""

    def __init__(self, abcd: bool | None = None) -> None:
        self.abcd = abcd  # None = noch nicht gelesen → CDAB (ab Werk)
        self.geprueft = False

    async def __call__(self, leser: Leser, name: str, funktion: int) -> Any:
        reg, typ, anzahl = REGISTER[name]
        v = dekodieren(await leser.lesen(reg, anzahl, funktion), typ, bool(self.abcd))
        if name == "reihenfolge" and v in (0, 1):
            self.abcd = v == 1
        return v


async def lesen(host: str, port: int, geraet: int, namen: tuple[str, ...], dekoder: Dekoder,
                **kw: Any) -> tuple[dict[str, Any], list[str], str | None]:
    """``namen`` lesen (nur Funktion 03) → (Werte, nicht lesbar, Fehler-Code oder None)."""
    kw.setdefault("abstand_s", ABSTAND_S)
    werte, fehlt, fehler, _ = await durchgang(host, port, geraet, namen, wert=dekoder, **kw)
    return werte, fehlt, fehler


def bewerten(werte: dict[str, Any], fehlt: list[str], fehler: str | None, byd_soc: float | None) -> dict[str, Any]:
    """Ergebnis der Lese-Probe, sprachneutral (Codes statt Sätze)."""
    hinweise: list[str] = []
    soc = werte.get("soc")
    if fehler is not None and not werte:
        zustand = KEINE_VERBINDUNG
    elif soc is None or not 0 <= soc <= 100 or "akku_w" not in werte or fehler is not None:
        zustand = NICHT_BESTANDEN
    else:
        zustand = BESTANDEN
    st = werte.get("steuerung")
    if zustand == KEINE_VERBINDUNG:
        pass  # ohne Verbindung keine Hinweise
    elif st is None:
        hinweise.append("steuerung_unbekannt")
    elif st != STEUERUNG_MODBUS:
        hinweise.append("steuerung_nicht_modbus")  # Installateur: „extern über Protokoll (Modbus TCP)“
    if soc is not None and werte.get("soc_genau") is not None and not wortfolge_geprueft(werte):
        hinweise.append("byte_reihenfolge")  # 210 (Float32) weit weg von 514 (U16): Wortfolge falsch
    if soc is not None and byd_soc is not None and abs(soc - byd_soc) > 10:
        hinweise.append("soc_weicht_ab")
    erg: dict[str, Any] = {"zustand": zustand, "fehler": fehler, "werte": dict(werte), "nicht_lesbar": list(fehlt),
                           "hinweise": hinweise, "byd_soc": byd_soc}
    if werte.get("produkt"):
        erg["modell"] = werte["produkt"]
    fw = " · ".join(f"{k.upper()} {werte[k]}" for k in ("mc", "ioc") if werte.get(k))
    if fw:
        erg["firmware"] = fw
    if (r := werte.get("reihenfolge")) in (0, 1):
        erg["reihenfolge"] = "ABCD" if r == 1 else "CDAB"
    return erg
