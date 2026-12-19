"""Kostal Plenticore: Speicher-Steuermodus + Watt → Register – Stufe 3 des Testplans („Nur beobachten“), **schreibt nie**.

Reine Funktion ohne Home Assistant (wie ``kostal_lesen``). Sie sagt nur, was ein Übersetzer schreiben *würde*; in Stufe 3
wird daraus Logbuch-Text. Die Akku-Steuerung hat keinen Schreib-Pfad. Schreiben kann nur der Kostal-Gerätetest (Stufe 4,
``geraetetest`` mit ``kostal_schreiben``), auf Knopfdruck und mit eigenem Plan.

**Register** (Kostal-Schnittstellenbeschreibung Rev. 2.10, über die Recherche vom 16.12.2026; an einem G1 mit UI 01.30.12092
nur gelesen): 1034 Sollwert Akku-Gleichstromleistung in W (minus = laden, plus = entladen), 1038 höchste Ladeleistung,
1040 höchste Entladeleistung (je W, Float32). Nur diese drei stehen in ``ERLAUBT``. 1042 (Mindest-Ladestand, „Halten bei
X %“) kommt erst mit einer eigenen Funktion.

- ``auto``: nichts mehr schreiben. Der Kostal übernimmt erst, wenn eine Weile **gar kein** Akku-Register geschrieben wurde
  (Wartezeit im Web-Portal).
- Die Befehle müssen laufend neu geschrieben werden (``NACHSCHREIBEN_S``), sonst fällt der Kostal nach der Wartezeit zurück.
- Fehlt für eine Grenze der Wert in Watt, wird **nichts** geschrieben – nie 0, denn 1040 = 0 sperrt das Entladen.
- Steht 1080 (aus der Probe) nicht auf 2 („extern über Modbus“), würde der Kostal den Befehl still ignorieren → Hinweis.
"""

from __future__ import annotations

from typing import Any

from .kostal_lesen import STEUERUNG_MODBUS
from .wr_befehle import MODI, Vorgabe

SOLLWERT, LADE_MAX, ENTLADE_MAX = 1034, 1038, 1040
ERLAUBT = (SOLLWERT, LADE_MAX, ENTLADE_MAX)
EINHEITEN = {r: "W" for r in ERLAUBT}
NACHSCHREIBEN_S = 10  # Kostal nennt keine Wartezeit; Integrationen nehmen 30–60 s, also deutlich darunter
F32 = "f32"


def _watt(watt: dict[str, Any], schluessel: str) -> int | None:
    v = watt.get(schluessel)
    try:
        return None if v is None else max(0, int(round(float(v))))
    except (TypeError, ValueError):
        return None


def befehle(modus: str, watt: dict[str, Any], probe: dict[str, Any] | None = None,
            jetzt: dict[str, Any] | None = None) -> Vorgabe:
    """Modus (die acht Werte von fronius_modbus) + Watt (netz_laden, netz_entladen, pv_grenze, entladegrenze) → Vorgabe.
    ``probe``: Ergebnis der Lese-Probe (für 1080); ``jetzt``: laufende Werte (für „Halten bei X %“, noch nicht genutzt)."""
    st = ((probe or {}).get("werte") or {}).get("steuerung")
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
    assert all(reg in ERLAUBT for reg, _t, _w in plan)
    return Vorgabe(plan, NACHSCHREIBEN_S, hinweis)
