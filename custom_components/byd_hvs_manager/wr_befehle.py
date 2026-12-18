"""Übersetzer für andere Wechselrichter: gemeinsame Form der Befehle – Stufe 3 des Testplans („Nur beobachten“).

Ohne Home Assistant, damit die Unit-Tests es ohne HA prüfen. Je Hersteller gibt es eine reine Funktion
``befehle(modus, watt, probe, jetzt) -> Vorgabe`` (Kostal: ``kostal_befehle``, SMA: ``sma_befehle``), aufgerufen über ``wr_lesen._Art.befehle``.

**Hier wird nichts geschrieben.** ``Vorgabe`` sagt nur, was ein Übersetzer schreiben *würde*. In Stufe 3 wird daraus
Logbuch-Text („Kostal: würde 1034 = −500 W schreiben“). Einen Schreib-Pfad gibt es nicht.

Die Modi sind die acht Werte der Auswahl „Speicher-Steuermodus“ von fronius_modbus, damit die Steuerung von 2.0 keinen
Unterschied merkt. Eine leere Liste ohne Hinweis heißt „aufhören“ (auto): Der Wechselrichter übernimmt wieder selbst.
Eine leere Liste mit Hinweis heißt „geht nicht“: nichts geschrieben, der Hinweis sagt warum.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MODI = ("auto", "pv_charge_limit", "discharge_limit", "charge_and_discharge_limit", "charge_from_grid",
        "discharge_to_grid", "block_discharging", "block_charging")

# Hinweise einer Vorgabe (sprachneutral) → Text
HINWEISE = {
    "steuerung_nicht_modbus": ("der Wechselrichter würde das ignorieren, seine Batteriesteuerung steht nicht auf "
                               "„extern über Modbus“",
                               "the inverter would ignore it, its battery control is not set to “external via Modbus”"),
    "grenze_fehlt": ("dafür fehlt die Grenze in Watt, nichts geschrieben", "the limit in watts is missing, nothing written"),
    "unbekannter_modus": ("unbekannter Modus, nichts geschrieben", "unknown mode, nothing written"),
    # SMA (sma_befehle)
    "probe_nicht_bestanden": ("die Lese-Probe ist nicht bestanden", "the read probe has not passed"),
    "steuerung_nicht_verfuegbar": ("der Wechselrichter meldet die Steuerung als nicht verfügbar (31061)",
                                   "the inverter reports control as not available (31061)"),
    "sollwert_braucht_rueckfallwert": ("das geht nur mit Sollwert, und den nutzt 2.0 nur bei 41193 = 2507 (Rückfallwert)",
                                       "this needs the setpoint, which 2.0 only uses with 41193 = 2507 (fallback value)"),
    "leistung_fehlt": ("dafür fehlt die Leistung in Watt", "the power in watts is missing"),
}


@dataclass(frozen=True)
class Vorgabe:
    """Was ein Übersetzer schreiben würde: (Register, Typ, Wert); ``nachschreiben_s``: so oft neu schreiben, solange der
    Befehl gilt (None = nicht neu schreiben: die Liste einmal, eine leere gar nicht). ``hinweis``: ein Code aus
    ``HINWEISE`` oder None."""

    schreiben: list[tuple[int, str, float]] = field(default_factory=list)
    nachschreiben_s: int | None = None
    hinweis: str | None = None


def _zahl(x: float) -> str:
    n = int(round(x))
    return f"−{-n}" if n < 0 else str(n)


def beschreiben(v: Vorgabe, name: str, einheiten: dict[int, str], de: bool = True) -> str:
    """Logbuch-Text, z. B. „Kostal: würde 1034 = −500 W schreiben, alle 10 s neu“."""
    if v.schreiben:
        regs = ", ".join(f"{reg} = {_zahl(wert)}{' ' + einheiten[reg] if einheiten.get(reg) else ''}"
                         for reg, _typ, wert in v.schreiben)
        alle = ""
        if v.nachschreiben_s:
            alle = f", alle {v.nachschreiben_s} s neu" if de else f", every {v.nachschreiben_s} s"
        text = f"{name}: würde {regs} schreiben{alle}" if de else f"{name}: would write {regs}{alle}"
    elif v.hinweis:  # geht nicht (grenze_fehlt, unbekannter_modus, SMA-Gründe): nichts geschrieben
        text = f"{name}: würde nichts schreiben" if de else f"{name}: would write nothing"
    else:
        text = (f"{name}: würde nichts mehr schreiben, der Wechselrichter regelt nach seiner Wartezeit selbst" if de
                else f"{name}: would stop writing, the inverter takes over after its timeout")
    if v.hinweis in HINWEISE:
        text += f" ({HINWEISE[v.hinweis][0 if de else 1]})"
    return text
