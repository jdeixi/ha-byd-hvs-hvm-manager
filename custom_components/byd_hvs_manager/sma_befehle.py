"""SMA: Steuermodus + Watt → Register, die 2.0 schreiben **würde** (Stufe 3 des Testplans, „Nur beobachten“).

Ohne Home Assistant und **ohne Schreibcode**: Hier entsteht nur die Liste (Register, Typ, Wert). In Stufe 3 wird daraus
ein Logbuch-Text, gesendet wird nichts. Hängt sich über ``wr_lesen._Sma.befehle`` an das gemeinsame Gerüst (``wr_befehle``).

**Zwei Wege beim SMA** (Quellen: ``vorschau/wechselrichter-modbus/notizen/sma-kaco.md``):

- **Sollwert:** 40151 = 802 (an) / 803 (aus), 40149 = Watt (minus laden, plus entladen). Nur, wenn die Probe
  41193 = 2507 („Rückfallwert“) gelesen hat. Sonst behielte der Wechselrichter nach einem Ausfall von Home Assistant
  den letzten Wert – womöglich stundenlang Netzladen. Netzladen und Entladen ins Netz gibt es darum nur mit Sollwert.
- **Fenster:** Betriebsart + kleinste/größte Lade- und Entladeleistung (40793–40799) + Netz-Ziel (40801), immer als
  ganzer Satz. Läuft von selbst aus (Sunny Tripower etwa 5 min, Sunny Boy Storage unter 1 min), darum alle 30 s nach.
  Solange der Sollwert an ist, ignoriert der SMA das Fenster: Wer den Sollwert benutzen darf, schaltet ihn davor aus.

**Unbestätigt** (aus der Modbus-Konfiguration des Testers berichtigen): Register und Wert der Betriebsart
(``BETRIEBSART``) und der Wert für „frei“ (``FREI_W``).

**Nie** in einer Liste: Einstellungen im Speicher des Wechselrichters (Reserve 40723/40073, Rückfall 41193/41195/41215,
Betriebsart der Wirkleistung 40210). ``ERLAUBT`` ist die feste Liste, ``tests/test_sma_befehle.py`` prüft sie.
"""

from __future__ import annotations

from typing import Any

from .sma_lesen import BESTANDEN, NEIN, RUECKFALL_WERT
from .wr_befehle import MODI, Vorgabe

SOLLWERT_AN_AUS, SOLLWERT_W = 40151, 40149
AN, AUS = 802, 803
LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL = 40793, 40795, 40797, 40799, 40801
BETRIEBSART = (40236, 2424)  # unbestätigt: 40236 oder 41259; 2424 = Standard (evcc), Gerätetest nutzte 2289/2290
FREI_W = 10000  # unbestätigt: Grenze „frei“; liegt sie über der Gerätegrenze, lehnt der SMA womöglich ab
MAX_W = 10000  # mehr schreibt 2.0 nie
NACHSCHREIBEN_S = 30
ERLAUBT = frozenset({SOLLWERT_AN_AUS, SOLLWERT_W, BETRIEBSART[0], LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX,
                     NETZ_ZIEL})
TYP = {SOLLWERT_W: "s32", NETZ_ZIEL: "s32"}  # alle anderen u32
EINHEITEN = {r: "W" for r in (SOLLWERT_W, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)}  # 40151, 40236: Codes


def _w(register: int, wert: float) -> tuple[int, str, float]:
    return register, TYP.get(register, "u32"), wert


def _watt(watt: dict[str, Any], name: str) -> int | None:
    """Watt aus den Bedienelementen: Zahl ≥ 0, auf ``MAX_W`` begrenzt; sonst None."""
    try:
        w = float(watt[name])
    except (KeyError, TypeError, ValueError):
        return None
    if w != w or w < 0:  # NaN oder negativ
        return None
    return int(round(min(w, MAX_W)))


def sollwert_erlaubt(probe: dict[str, Any] | None) -> bool:
    return bool(probe) and (probe.get("werte") or {}).get("rueckfall_art") == RUECKFALL_WERT


def befehle(modus: str, watt: dict[str, Any], probe: dict[str, Any] | None,
            jetzt: dict[str, Any] | None = None) -> Vorgabe:
    """Modus (die acht Werte von fronius_modbus) + Watt (netz_laden, netz_entladen, pv_grenze, entladegrenze) → Vorgabe.
    Leere Liste + Hinweis = geht nicht, nichts geschrieben. Liste ohne ``nachschreiben_s`` = einmal schreiben.
    ``jetzt`` (laufende Werte) braucht der SMA hier noch nicht."""
    if not probe or probe.get("zustand") != BESTANDEN:
        return Vorgabe([], None, "probe_nicht_bestanden")
    if (probe.get("werte") or {}).get("steuerung_verfuegbar") == NEIN:
        return Vorgabe([], None, "steuerung_nicht_verfuegbar")
    if modus not in MODI:
        return Vorgabe([], None, "unbekannter_modus")
    sollwert = sollwert_erlaubt(probe)
    aus = [_w(SOLLWERT_AN_AUS, AUS)] if sollwert else []  # ein früherer Sollwert würde das Fenster verdecken

    if modus == "auto":  # Sollwert aus (falls 2.0 ihn benutzt haben kann), das Fenster läuft von selbst aus
        return Vorgabe(aus, None, None)

    if modus in ("charge_from_grid", "discharge_to_grid"):
        laden = modus == "charge_from_grid"
        if not sollwert:
            return Vorgabe([], None, "sollwert_braucht_rueckfallwert")
        w = _watt(watt, "netz_laden" if laden else "netz_entladen")
        if w is None:
            return Vorgabe([], None, "leistung_fehlt")
        return Vorgabe([_w(SOLLWERT_AN_AUS, AN), _w(SOLLWERT_W, -w if laden else w)], NACHSCHREIBEN_S, None)

    laden_max: int | None = FREI_W
    entladen_max: int | None = FREI_W
    if modus == "block_charging":
        laden_max = 0
    elif modus == "block_discharging":
        entladen_max = 0
    if modus in ("pv_charge_limit", "charge_and_discharge_limit"):
        laden_max = _watt(watt, "pv_grenze")
    if modus in ("discharge_limit", "charge_and_discharge_limit"):
        entladen_max = _watt(watt, "entladegrenze")
    if laden_max is None or entladen_max is None:
        return Vorgabe([], None, "grenze_fehlt")
    fenster = [_w(*BETRIEBSART), _w(LADEN_MIN, 0), _w(LADEN_MAX, laden_max), _w(ENTLADEN_MIN, 0),
               _w(ENTLADEN_MAX, entladen_max), _w(NETZ_ZIEL, 0)]
    return Vorgabe(aus + fenster, NACHSCHREIBEN_S, None)
