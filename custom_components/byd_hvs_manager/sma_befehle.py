"""SMA: Steuermodus + Watt → Register, die 2.0 schreiben **würde** (Stufe 3 des Testplans, „Nur beobachten“).

Ohne Home Assistant und **ohne Schreibcode**: Hier entsteht nur die Liste (Register, Typ, Wert). In Stufe 3 wird daraus
ein Logbuch-Text, gesendet wird nichts. Was beim Steuern wirklich hinausgeht, steht in ``sma_steuern``. Hängt sich über
``wr_lesen._Sma.befehle`` an das gemeinsame Gerüst (``wr_befehle``).

**Ein Weg, das Fenster** (Quellen: ``vorschau/wechselrichter-modbus/notizen/sma-kaco.md`` und die Automationen eines
Testers, Sunny Tripower Smart Energy mit BYD HVS, 19.12.2026): Betriebsart 41259 + kleinste/größte Lade- und
Entladeleistung (40793–40799) + Netz-Ziel (40801), immer als ganzer Satz. Grenzen und Sperren in der Betriebsart Automatik
(1438): größte Leistung = Grenze, 0 = gesperrt. Zwangsweise laden/entladen, auch aus dem bzw. ins Netz: Betriebsart
2289/2290, kleinste = größte Leistung; die Richtung legt die Betriebsart fest. Läuft von selbst aus: Begrenzen wie
Zwangsladen/-entladen fällt beim Tester ohne Nachschreiben in die Automatik zurück (Gerätetest: 309 s nach dem letzten
Schreiben; Sunny Boy Storage laut Berichten unter 1 min), darum laufend neu (``NACHSCHREIBEN_S``). „auto“ schreibt einmal
Automatik mit offenen Grenzen, dann nichts mehr.

**Kein Sollwert:** Den zweiten Weg des SMA (40151 = an/aus, 40149 = Watt) nutzt 2.0 nie, egal was 41193 (Rückfall) sagt.
Schaltet ihn ein anderes Programm ein, ignoriert der SMA das Fenster, solange er an ist.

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

**Nie** in einer Liste: der Sollwert, Einstellungen im Speicher des Wechselrichters (Reserve 40723/40073, Rückfall
41193/41195/41215, Betriebsart der Wirkleistung 40210). ``ERLAUBT`` ist die feste Liste, ``tests/test_sma_befehle.py``
prüft sie.
"""

from __future__ import annotations

from typing import Any

from .sma_lesen import BESTANDEN, NEIN
from .steuern_kern import WERTE_SMA
from .wr_befehle import MODI, Vorgabe

BETRIEBSART = 41259  # CmpBMS.OpMod (vom Tester bestätigt; 40236 ist eine zweite Adresse dafür)
AUTOMATIK, LADEN, ENTLADEN = 1438, 2289, 2290  # 303 = aus, 2424 = Voreinstellung: nutzt 2.0 nicht
LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL = 40793, 40795, 40797, 40799, 40801
FREI_W = 10000  # Grenze „frei“: am echten SMA beim Entladen als offene Grenze bestätigt (22.12.2026)
MAX_W = 10000  # mehr schreibt 2.0 nie
NACHSCHREIBEN_S = int(WERTE_SMA.schreiben_s)  # im selben Takt schreibt das Steuern wirklich
ERLAUBT = frozenset({BETRIEBSART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL})  # wie sma_schreiben.ERLAUBT
TYP = {NETZ_ZIEL: "s32"}  # alle anderen u32
EINHEITEN = {r: "W" for r in (LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)}  # 41259 ist ein Code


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

    if modus == "auto":  # einmal Automatik mit offenen Grenzen, danach regelt der Wechselrichter selbst
        return Vorgabe(_fenster(AUTOMATIK, 0, FREI_W, 0, FREI_W), None, None)

    if modus in ("charge_from_grid", "discharge_to_grid"):
        laden = modus == "charge_from_grid"
        w = _watt(watt, "netz_laden" if laden else "netz_entladen")
        if w is None:
            return Vorgabe([], None, "leistung_fehlt")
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
    return Vorgabe(_fenster(AUTOMATIK, 0, laden_max, 0, entladen_max), NACHSCHREIBEN_S, None)
