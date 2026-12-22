"""SMA: Steuermodus + Watt → Register, die 2.0 schreiben **würde** (Stufe 3 des Testplans, „Nur beobachten“).

Ohne Home Assistant und **ohne Schreibcode**: Hier entsteht nur die Liste (Register, Typ, Wert). In Stufe 3 wird daraus
ein Logbuch-Text, gesendet wird nichts. Hängt sich über ``wr_lesen._Sma.befehle`` an das gemeinsame Gerüst (``wr_befehle``).

**Zwei Wege beim SMA** (Quellen: ``vorschau/wechselrichter-modbus/notizen/sma-kaco.md`` und die Automationen eines
Testers, Sunny Tripower Smart Energy mit BYD HVS, 19.12.2026):

- **Fenster** (der Normalfall): Betriebsart 41259 + kleinste/größte Lade- und Entladeleistung (40793–40799) + Netz-Ziel
  (40801), immer als ganzer Satz. Grenzen und Sperren in der Betriebsart Automatik (1438): größte Leistung = Grenze, 0 =
  gesperrt. Zwangsweise laden/entladen, auch aus dem bzw. ins Netz: Betriebsart 2289/2290, kleinste = größte Leistung;
  die Richtung legt die Betriebsart fest. Läuft von selbst aus: Begrenzen wie Zwangsladen/-entladen fällt beim Tester
  ohne Nachschreiben in die Automatik zurück (Gerätetest: 309 s nach dem letzten Schreiben; Sunny Boy Storage laut
  Berichten unter 1 min), darum alle 30 s nach. „auto“ schreibt einmal Automatik mit offenen Grenzen, dann nichts mehr.
- **Sollwert:** 40151 = 802 (an) / 803 (aus), 40149 = Watt (minus laden, plus entladen). Nur fürs Netzladen und Entladen
  ins Netz und nur, wenn die Probe 41193 = 2507 („Rückfallwert“) gelesen hat; sonst behielte der Wechselrichter nach
  einem Ausfall von Home Assistant den letzten Wert. Solange der Sollwert an ist, ignoriert der SMA das Fenster: Wer den
  Sollwert benutzen darf, schaltet ihn vor dem Fenster aus.

**Bestätigt vom Tester** (seine Automationen laufen seit rund einem Jahr): Register 41259 für die Betriebsart (eine
Register-Sammlung der Community nennt es CmpBMS.OpMod, 40236 als zweite Adresse dafür) und die Werte 1438/2289/2290,
Begrenzen über 40795/40799 in der Automatik, Laden sperren mit 40795 = 0, Entladen sperren mit 40799 = 0, Auslaufen
ohne Nachschreiben (auch mit 41193 = 2506). Zwangsladen mit 2289 lädt aus dem Netz (sein 5-kW-Gerät, Firmware 4.08:
5 kW bei 10000 W in allen vier Grenzen); welche Richtung, entscheidet laut Tester die Betriebsart (im Test standen auch
die Grenzen der Gegenrichtung auf 10000; 2.0 setzt dort 0 und ``FREI_W``). Mit älterer Firmware lud 2289 anderswo nicht
aus dem Netz.
**Gerätetest am echten SMA** (Stufe 4, 22.12.2026, 5-kW-Gerät, Firmware 4.08.39.R, abends ohne Sonne): ``FREI_W`` wirkt
in der Automatik als offene Grenze (Entladen mit bis zu 2,6 kW wie davor), Entladen sperren, 500-W-Grenze und Netzladen
mit 2289 folgen. Der Akku liegt dabei gleichbleibend rund 60 W Richtung Laden neben dem Befehl (Entladen 440 W, Laden
563 W bei 500 W). **Nicht gemessen:** Laden sperren/begrenzen und ``FREI_W`` beim Laden mit PV-Überschuss; ob 2290 über
den Hausbedarf hinaus ins Netz entlädt (das Haus brauchte rund 2 kW, 440 W sähen mit der bloßen 500-W-Grenze genauso
aus).

**Nie** in einer Liste: Einstellungen im Speicher des Wechselrichters (Reserve 40723/40073, Rückfall 41193/41195/41215,
Betriebsart der Wirkleistung 40210). ``ERLAUBT`` ist die feste Liste, ``tests/test_sma_befehle.py`` prüft sie.
"""

from __future__ import annotations

from typing import Any

from .sma_lesen import BESTANDEN, NEIN, RUECKFALL_WERT
from .wr_befehle import MODI, Vorgabe

SOLLWERT_AN_AUS, SOLLWERT_W = 40151, 40149
AN, AUS = 802, 803
BETRIEBSART = 41259  # CmpBMS.OpMod (vom Tester bestätigt; 40236 ist eine zweite Adresse dafür)
AUTOMATIK, LADEN, ENTLADEN = 1438, 2289, 2290  # 303 = aus, 2424 = Voreinstellung: nutzt 2.0 nicht
LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL = 40793, 40795, 40797, 40799, 40801
FREI_W = 10000  # Grenze „frei“: am echten SMA beim Entladen als offene Grenze bestätigt (22.12.2026)
MAX_W = 10000  # mehr schreibt 2.0 nie
NACHSCHREIBEN_S = 30
ERLAUBT = frozenset({SOLLWERT_AN_AUS, SOLLWERT_W, BETRIEBSART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX,
                     NETZ_ZIEL})
TYP = {SOLLWERT_W: "s32", NETZ_ZIEL: "s32"}  # alle anderen u32
# 40151 und 41259 sind Codes, alle anderen Watt
EINHEITEN = {r: "W" for r in (SOLLWERT_W, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)}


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


def _fenster(art: int, laden_min: int, laden_max: int, entladen_min: int, entladen_max: int) -> list:
    """Der ganze Satz, Betriebsart zuerst. Der Tester schreibt danach 40801, 40793, 40795, 40797, 40799 einzeln, je 1 s
    Pause – für Stufe 4 klären, ob die Reihenfolge zählt."""
    return [_w(BETRIEBSART, art), _w(LADEN_MIN, laden_min), _w(LADEN_MAX, laden_max), _w(ENTLADEN_MIN, entladen_min),
            _w(ENTLADEN_MAX, entladen_max), _w(NETZ_ZIEL, 0)]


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

    if modus == "auto":  # einmal Automatik mit offenen Grenzen, danach regelt der Wechselrichter selbst
        return Vorgabe(aus + _fenster(AUTOMATIK, 0, FREI_W, 0, FREI_W), None, None)

    if modus in ("charge_from_grid", "discharge_to_grid"):
        laden = modus == "charge_from_grid"
        w = _watt(watt, "netz_laden" if laden else "netz_entladen")
        if w is None:
            return Vorgabe([], None, "leistung_fehlt")
        if sollwert:
            return Vorgabe([_w(SOLLWERT_AN_AUS, AN), _w(SOLLWERT_W, -w if laden else w)], NACHSCHREIBEN_S, None)
        fenster = _fenster(LADEN, w, w, 0, FREI_W) if laden else _fenster(ENTLADEN, 0, FREI_W, w, w)
        return Vorgabe(fenster, NACHSCHREIBEN_S, None)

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
    return Vorgabe(aus + _fenster(AUTOMATIK, 0, laden_max, 0, entladen_max), NACHSCHREIBEN_S, None)
