"""Sungrow SH-RT / SH-RS über Modbus TCP lesen – Stufe 2 des Testplans für andere Wechselrichter (Z-072), **nur lesen**.

Ohne Home Assistant (wie ``sma_lesen`` und ``kostal_lesen``). Verbindung und Durchgang kommen aus ``sma_lesen``
(``Leser``, ``durchgang``): Funktion 04 (Messwerte) und 03 (Einstellungen lesen), eine Verbindung je Durchgang, keine
Schreibfunktion.

**Schreibt nie.** Gelesen werden nur die Register aus ``REGISTER``. Die Seriennummern (Wechselrichter 4989–4998, Akku
10710–10719) stehen bewusst nicht in der Liste; ``tests/test_sungrow_lesen.py`` prüft das.

**Quellen** (18.12.2026, nicht am Gerät geprüft): Port 502, Gerät 1, Mindestabstand 1 s je Anfrage aus dem
Sungrow-Protokoll (über die Recherche vom 16.12.); Adressen, Funktion, Typ und Faktor aus der Home-Assistant-Vorlage
mkaiser/Sungrow-SHx-Inverter-Modbus-Home-Assistant (``modbus_sungrow.yaml``, Stand 08.12.2026, MIT), dort selbst
nachgelesen und per Skript abgeglichen. **Adresse = Registernummer − 1** (Sungrow zählt Register ab 1). 32-Bit-Werte:
niedriges Wort zuerst (``swap: word``). Gerätekennungen aus derselben Vorlage.

**Akkuleistung:** nur 5213 (Register 5214/5215, S32, minus = laden, plus = entladen; vom Protokoll 1.1.11 empfohlen).
Das alte 13021 (Register 13022) hat je nach Firmware kein oder das umgekehrte Vorzeichen – nur als Wert in der Probe.

**Plausibel:** 32-Bit-Leistungen über ±100 kW gelten als „nicht lesbar“ (falsche Wortfolge oder Ungültig-Marke), nie als
Zahl. 0xFFFF bei 16 Bit ebenso (so liefert der SH10RT unbenutzte Register). Hinweis ``byte_reihenfolge`` nur, wenn alle
Leistungen außer 0 unsinnig sind; eine einzelne gibt ``leistung_unplausibel``.

**Schonend:** mindestens 1 s zwischen zwei Anfragen. Der Sungrow nimmt nur wenige Modbus-Verbindungen zugleich an und
braucht nach Überlast eine Pause.
"""

from __future__ import annotations

import struct
from typing import Any

from .sma_lesen import BESTANDEN, KEINE_VERBINDUNG, NICHT_BESTANDEN, Leser, durchgang  # noqa: F401 (weitergereicht)

PORT, GERAET = 502, 1
ABSTAND_S = 1.0
GRENZE_W = 100_000  # ±100 kW: darüber ist eine 32-Bit-Leistung Unsinn

# Name: (Adresse, Funktion, Typ, Anzahl Register, Faktor). Typen: u16, s16, s32 (niedriges Wort zuerst), str.
# Reihenfolge = Probe: Gerätekennung und Ladestand zuerst (zählen für „bestanden“), Texte zuletzt.
REGISTER: dict[str, tuple[int, int, str, int, float]] = {
    "typ": (4999, 4, "u16", 1, 1),           # Register 5000: Gerätekennung
    "soc": (13022, 4, "u16", 1, 0.1),        # Register 13023: Ladestand %
    "akku_w": (5213, 4, "s32", 2, 1),        # Register 5214/5215: Akkuleistung W, minus = laden
    "akku_roh": (13021, 4, "s16", 1, 1),     # Register 13022: Akkuleistung alt, Vorzeichen je nach Firmware
    "netz_w": (5600, 4, "s32", 2, 1),        # Register 5601/5602: Zähler W, plus = Bezug, minus = Einspeisung
    "ac_w": (13033, 4, "s32", 2, 1),         # Register 13034/13035: Wechselrichter gesamt W
    "haus_w": (13007, 4, "s32", 2, 1),       # Register 13008/13009: Hauslast W
    "soh": (13023, 4, "u16", 1, 0.1),        # Register 13024: Gesundheit %
    "spannung_v": (13019, 4, "u16", 1, 0.1),  # Register 13020: Akkuspannung V
    "temperatur_c": (13024, 4, "s16", 1, 0.1),  # Register 13025: Akkutemperatur °C
    "ems_modus": (13049, 3, "u16", 1, 1),    # Register 13050: 0 Eigenverbrauch, 2 erzwungen, 3 extern, 4 VPP
    "max_soc": (13057, 3, "u16", 1, 0.1),    # Register 13058
    "min_soc": (13058, 3, "u16", 1, 0.1),    # Register 13059
    "reserve_soc": (13099, 3, "u16", 1, 1),  # Register 13100: Reserve für Notstrom %
    "firmware": (13249, 4, "str", 15, 1),    # Register 13250–13264 (SH-RS: nicht vorhanden)
    "firmware_komm": (13264, 4, "str", 15, 1),  # Register 13265–13279
}
NIE_LESEN = ((4989, 4999), (10710, 10720))  # Adressbereiche [von, bis) der Seriennummern
PROBE = tuple(REGISTER)
MESSEN = ("soc", "akku_w", "netz_w", "ac_w")  # laufend
S32 = tuple(n for n, r in REGISTER.items() if r[2] == "s32")

MODELLE: dict[int, str] = {
    0x0D17: "SH3.0RS", 0x0D0D: "SH3.6RS", 0x0D18: "SH4.0RS", 0x0D0F: "SH5.0RS", 0x0D10: "SH6.0RS", 0x0D1A: "SH8.0RS",
    0x0D1B: "SH10RS",
    0x0E00: "SH5.0RT", 0x0E01: "SH6.0RT", 0x0E02: "SH8.0RT", 0x0E03: "SH10RT",
    0x0E10: "SH5.0RT-20", 0x0E11: "SH6.0RT-20", 0x0E12: "SH8.0RT-20", 0x0E13: "SH10RT-20",
    0x0E0C: "SH5.0RT-V112", 0x0E0D: "SH6.0RT-V112", 0x0E0E: "SH8.0RT-V112", 0x0E0F: "SH10RT-V112",
    0x0E08: "SH5.0RT-V122", 0x0E09: "SH6.0RT-V122", 0x0E0A: "SH8.0RT-V122", 0x0E0B: "SH10RT-V122",
}


def dekodieren(worte: list[int] | tuple[int, ...], typ: str, faktor: float = 1) -> float | int | str | None:
    """Register-Worte → Wert; None bei 0xFFFF (16 Bit) oder leerem Text. 32 Bit: niedriges Wort zuerst."""
    if typ == "u16":
        v: float | int = worte[0]
        if worte[0] == 0xFFFF:
            return None
    elif typ == "s16":
        if worte[0] in (0x7FFF, 0x8000):
            return None
        v = worte[0] - 0x10000 if worte[0] & 0x8000 else worte[0]
    elif typ == "s32":
        roh = (worte[1] << 16) | worte[0]
        v = roh - 0x1_0000_0000 if roh & 0x8000_0000 else roh
    elif typ == "str":
        b = b"".join(struct.pack(">H", w) for w in worte).split(b"\0")[0]
        t = "".join(c if c.isprintable() else "?" for c in b.decode("ascii", "replace")).strip()
        return t or None
    else:
        raise ValueError(typ)
    return round(v * faktor, 1) if faktor != 1 else v


async def _wert(leser: Leser, name: str, _fc: int) -> Any:
    adresse, funktion, typ, anzahl, faktor = REGISTER[name]
    return dekodieren(await leser.lesen(adresse, anzahl, funktion), typ, faktor)


async def lesen(host: str, port: int, geraet: int, namen: tuple[str, ...],
                **kw: Any) -> tuple[dict[str, Any], list[str], str | None]:
    """``namen`` lesen (Funktion je Register aus ``REGISTER``) → (Werte, nicht lesbar, Fehler-Code oder None)."""
    kw.setdefault("abstand_s", ABSTAND_S)
    werte, fehlt, fehler, _ = await durchgang(host, port, geraet, namen, wert=_wert, **kw)
    return werte, fehlt, fehler


def plausibel(name: str, v: Any) -> bool:
    return v is not None and (name not in S32 or abs(v) <= GRENZE_W)


def veroeffentlichen(werte: dict[str, Any]) -> dict[str, Any]:
    """Werte für die Sensoren: unplausible 32-Bit-Leistungen weg – leer statt einer falschen Zahl."""
    return {k: v for k, v in werte.items() if plausibel(k, v)}


def bewerten(werte: dict[str, Any], fehlt: list[str], fehler: str | None, byd_soc: float | None) -> dict[str, Any]:
    """Ergebnis der Lese-Probe, sprachneutral (Codes statt Sätze)."""
    hinweise: list[str] = []
    soc, typ = werte.get("soc"), werte.get("typ")
    if fehler is not None and not werte:
        zustand = KEINE_VERBINDUNG
    elif soc is None or not 0 <= soc <= 100 or typ is None or fehler is not None:
        zustand = NICHT_BESTANDEN
    else:
        zustand = BESTANDEN
    if zustand != KEINE_VERBINDUNG:
        if typ not in MODELLE:
            hinweise.append("geraetetyp_unbekannt")
        if "akku_w" not in werte:
            hinweise.append("akku_w_alte_firmware")  # 5213 fehlt: Akkuleistung bleibt leer
        unsinn = [k for k in S32 if werte.get(k) not in (None, 0) and not plausibel(k, werte[k])]
        if unsinn and len(unsinn) == len([k for k in S32 if werte.get(k) not in (None, 0)]):
            hinweise.append("byte_reihenfolge")  # alle Leistungen unsinnig: Wortfolge falsch
        elif unsinn:
            hinweise.append("leistung_unplausibel")  # einzelne Leistung über ±100 kW (etwa ohne Zähler am Gerät)
        if werte.get("ems_modus") not in (None, 0):
            hinweise.append("ems_nicht_eigenverbrauch")
        if soc is not None and werte.get("min_soc") is not None and werte["min_soc"] > soc:
            hinweise.append("min_soc_ueber_ladestand")  # Sungrow lädt dann mit voller Leistung aus dem Netz nach
        if soc is not None and byd_soc is not None and abs(soc - byd_soc) > 10:
            hinweise.append("soc_weicht_ab")
    erg: dict[str, Any] = {"zustand": zustand, "fehler": fehler, "werte": dict(werte), "nicht_lesbar": list(fehlt),
                           "hinweise": hinweise, "byd_soc": byd_soc}
    if typ is not None:
        erg["modell"] = MODELLE.get(typ, f"0x{typ:04X}")
    fw = " · ".join(str(werte[k]) for k in ("firmware", "firmware_komm") if werte.get(k))
    if fw:
        erg["firmware"] = fw
    return erg
