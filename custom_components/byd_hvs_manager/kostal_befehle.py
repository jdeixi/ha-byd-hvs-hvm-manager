"""Kostal Plenticore: Speicher-Steuermodus + Watt → Register – Stufe 3 des Testplans („Nur beobachten“), **schreibt nie**.

Reine Funktion ohne Home Assistant (wie ``kostal_lesen``). Sie sagt nur, was ein Übersetzer schreiben *würde*; in Stufe 3
wird daraus Logbuch-Text. Schreiben können nur der Kostal-Gerätetest (``geraetetest``, auf Knopfdruck) und das Steuern
(``wr_steuern``, erst mit Häkchen und bestandenem Gerätetest), beide mit eigenem Plan über ``kostal_schreiben``.

**Register** (Kostal-Schnittstellenbeschreibung Rev. 2.10, über die Recherche vom 16.12.2026; an einem G1 mit UI 01.30.12092
nur gelesen): 1034 Sollwert Akku-Gleichstromleistung in W (minus = laden, plus = entladen), 1038 höchste Ladeleistung,
1040 höchste Entladeleistung (je W, Float32). Nur diese drei stehen in ``ERLAUBT``. 1042 (Mindest-Ladestand, „Halten bei
X %“) kommt erst mit einer eigenen Funktion.

- ``auto``: nichts mehr schreiben. Der Kostal übernimmt erst, wenn eine Weile **gar kein** Akku-Register geschrieben wurde
  (Wartezeit im Web-Portal).
- Die Befehle müssen laufend neu geschrieben werden (``NACHSCHREIBEN_S``), sonst fällt der Kostal nach der Wartezeit zurück.
- Beim Laden, Entladen und Sperren steht im Text derselbe Satz, den ``kostal_steuern`` schreibt: auch die Grenzen, die offen
  bleiben, mit dem Wert aus der Lese-Probe. Kennt sie eine davon nicht sicher, fehlen beide.
- Fehlt für eine Grenze der Wert in Watt, wird **nichts** geschrieben – nie 0, denn 1040 = 0 sperrt das Entladen.
- Steht 1080 (aus der Probe) nicht auf 2 („extern über Modbus“), würde der Kostal den Befehl still ignorieren → Hinweis.
"""

from __future__ import annotations

import math
from typing import Any

from .kostal_lesen import STEUERUNG_MODBUS, wortfolge_geprueft
from .steuern_kern import WERTE_KOSTAL
from .wr_befehle import MODI, Vorgabe

SOLLWERT, LADE_MAX, ENTLADE_MAX = 1034, 1038, 1040
ERLAUBT = (SOLLWERT, LADE_MAX, ENTLADE_MAX)
EINHEITEN = {r: "W" for r in ERLAUBT}
NACHSCHREIBEN_S = int(WERTE_KOSTAL.schreiben_s)  # im selben Takt schreibt das Steuern wirklich
F32 = "f32"


def _watt(watt: dict[str, Any], schluessel: str) -> int | None:
    v = watt.get(schluessel)
    try:
        return None if v is None else max(0, int(round(float(v))))
    except (TypeError, ValueError):
        return None


def _offen(werte: dict[str, Any]) -> dict[int, float]:
    """Beide Grenzen aus der Lese-Probe, ganz offen: Register → W; leer, wenn eine davon nicht sicher bekannt ist."""
    lade, entlade = werte.get("lade_max_w"), werte.get("entlade_max_w")
    if not wortfolge_geprueft(werte) or not all(w is not None and 0 < w < math.inf for w in (lade, entlade)):
        return {}
    return {LADE_MAX: float(round(lade)), ENTLADE_MAX: float(round(entlade))}


def befehle(modus: str, watt: dict[str, Any], probe: dict[str, Any] | None = None,
            jetzt: dict[str, Any] | None = None) -> Vorgabe:
    """Modus (die acht Werte von fronius_modbus) + Watt (netz_laden, netz_entladen, pv_grenze, entladegrenze) → Vorgabe.
    ``probe``: Ergebnis der Lese-Probe (für 1080 und die offenen Grenzen); ``jetzt``: laufende Werte (für „Halten bei
    X %“, noch nicht genutzt)."""
    werte = (probe or {}).get("werte") or {}
    st = werte.get("steuerung")
    hinweis = "steuerung_nicht_modbus" if st is not None and st != STEUERUNG_MODBUS else None
    if modus not in MODI:
        return Vorgabe([], None, "unbekannter_modus")
    if modus == "auto":
        return Vorgabe([], None, None)  # nichts schreiben: dann gibt es auch nichts zu ignorieren
    plan: list[tuple[int, str, float]] = []
    if modus == "charge_from_grid":
        plan = [(SOLLWERT, F32, -float(_watt(watt, "netz_laden") or 0) + 0.0)]  # + 0.0: nie −0
    elif modus == "discharge_to_grid":
        plan = [(SOLLWERT, F32, float(_watt(watt, "netz_entladen") or 0))]
    elif modus == "block_charging":
        plan = [(LADE_MAX, F32, 0.0)]
    elif modus == "block_discharging":
        plan = [(ENTLADE_MAX, F32, 0.0)]
    else:  # Grenzen: ohne Wert in Watt nichts schreiben (0 wäre eine Sperre)
        lade, entlade = _watt(watt, "pv_grenze"), _watt(watt, "entladegrenze")
        if modus in ("pv_charge_limit", "charge_and_discharge_limit"):
            if lade is None:
                return Vorgabe([], None, "grenze_fehlt")
            plan.append((LADE_MAX, F32, float(lade)))
        if modus in ("discharge_limit", "charge_and_discharge_limit"):
            if entlade is None:
                return Vorgabe([], None, "grenze_fehlt")
            plan.append((ENTLADE_MAX, F32, float(entlade)))
    if modus in ("charge_from_grid", "discharge_to_grid", "block_charging", "block_discharging"):
        plan += [(reg, F32, w) for reg, w in _offen(werte).items() if reg != plan[0][0]]
        plan.sort()  # wie überall nach Registern
    assert all(reg in ERLAUBT for reg, _t, _w in plan)
    return Vorgabe(plan, NACHSCHREIBEN_S, hinweis)
