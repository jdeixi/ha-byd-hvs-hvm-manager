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

from .sprachen import logsprache, satz

MODI = ("auto", "pv_charge_limit", "discharge_limit", "charge_and_discharge_limit", "charge_from_grid",
        "discharge_to_grid", "block_discharging", "block_charging")

# Hinweise einer Vorgabe (sprachneutral) → Text
HINWEISE = {
    "steuerung_nicht_modbus": ("der Wechselrichter würde das ignorieren, seine Batteriesteuerung steht nicht auf "
                               "„Extern über Protokoll (Modbus TCP)“",
                               "the inverter would ignore it, its battery control is not set to “External via protocol "
                               "(Modbus TCP)”"),
    "grenze_fehlt": ("dafür fehlt die Grenze in Watt, nichts geschrieben", "the limit in watts is missing, nothing written"),
    "unbekannter_modus": ("unbekannter Modus, nichts geschrieben", "unknown mode, nothing written"),
    # SMA (sma_befehle)
    "probe_nicht_bestanden": ("die Lese-Probe ist nicht bestanden", "the read probe has not passed"),
    "steuerung_nicht_verfuegbar": ("der Wechselrichter meldet die Steuerung als nicht verfügbar (31061)",
                                   "the inverter reports control as not available (31061)"),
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


def beschreiben(v: Vorgabe, name: str, einheiten: dict[int, str], sprache: str | None) -> str:
    """Logbuch-Text, z. B. „Kostal: würde 1034 = −500 W, 1038 = 5000 W, 1040 = 5000 W schreiben, alle 15 s neu“. Er hängt an
    der Zeile „Nur beobachten – würde …“ einer Automatik: Deutsch oder Englisch, nie eine andere Sprache."""
    if v.schreiben:
        regs = ", ".join(f"{reg} = {_zahl(wert)}{' ' + einheiten[reg] if einheiten.get(reg) else ''}"
                         for reg, _typ, wert in v.schreiben)
        alle = ""
        if v.nachschreiben_s:
            alle = satz((", alle {s} s neu", ", every {s} s"), __name__, logsprache(sprache)).format(s=v.nachschreiben_s)
        text = satz(("{wr}: würde {regs} schreiben{alle}", "{wr}: would write {regs}{alle}"), __name__,
                    logsprache(sprache)).format(wr=name, regs=regs, alle=alle)
    elif v.hinweis:  # geht nicht (grenze_fehlt, unbekannter_modus, SMA-Gründe): nichts geschrieben
        text = satz(("{wr}: würde nichts schreiben", "{wr}: would write nothing"), __name__,
                    logsprache(sprache)).format(wr=name)
    else:
        text = satz(("{wr}: würde nichts mehr schreiben, der Wechselrichter regelt nach seiner Wartezeit selbst",
                     "{wr}: would stop writing, the inverter takes over after its timeout"), __name__,
                    logsprache(sprache)).format(wr=name)
    if v.hinweis in HINWEISE:
        text += f" ({satz(HINWEISE[v.hinweis], __name__, logsprache(sprache))})"
    return text
