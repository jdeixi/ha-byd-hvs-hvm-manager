"""Welche Helfer fehlen einer eingeschalteten Funktion? (Z-175) – für den Hinweis unter „Reparaturen“ und die Diagnose.

Ohne Home Assistant (Tests: tests/test_hinweise_neu.py). Gezählt wird nur, was sicher stört:
- Die Funktion ist im Dialog eingeschaltet („Nur beobachten“ oder „Aktiv“), und ihr Kern ist gebaut.
- Ihre Stufe in der Karte steht nicht auf „Aus“ (bei zwei Stufen: nicht beide).
- Der Helfer ist Pflicht (dritte Spalte der ``*_ROLLEN`` in const.py, dazu ``*_PFLICHT_GEMEINSAM``) und wirklich nicht da –
  „unbekannt“ zählt als da. Fehlende Sensoren und Entitäten des Wechselrichters meldet dieser Hinweis nicht.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from . import const as C

ARTEN = ("input_boolean.", "input_datetime.", "input_number.", "input_select.", "input_text.")
STUFE_AUS_KARTE = "Aus"

# Attribut in runtime_data → (eigene Rollen, Pflicht aus den anderen Tabellen, Optionen der Stufen-Helfer)
FUNKTIONEN: dict[str, tuple[dict[str, tuple], tuple[str, ...], tuple[str, ...]]] = {
    "steuerung": (C.STEUER_ROLLEN, (), ()),
    "halten": (C.HALTEN_ROLLEN, C.HALTEN_PFLICHT_GEMEINSAM, ()),
    "ladesperre": (C.LADESPERRE_ROLLEN, C.LADESPERRE_PFLICHT_GEMEINSAM, ()),
    "lade_bremse": (C.LADE_BREMSE_ROLLEN, C.LADE_BREMSE_PFLICHT_GEMEINSAM, ("lb_stufe",)),
    "entlade_bremse": (C.ENTLADE_BREMSE_ROLLEN, (), ("eb_stufe",)),
    "lade_grenze": (C.LADE_GRENZE_ROLLEN, (*C.LADE_GRENZE_PFLICHT_GEMEINSAM, *C.LADE_GRENZE_PFLICHT_BREMSE), ("lg_stufe",)),
    "vollladen": (C.VOLLLADEN_ROLLEN, C.VOLLLADEN_PFLICHT_GEMEINSAM, ("vl_stufe",)),
    "sanft": (C.SANFT_ROLLEN, C.SANFT_PFLICHT_GEMEINSAM, ("ns_stufe",)),
    "zeitplan": (C.ZEITPLAN_ROLLEN, C.ZEITPLAN_PFLICHT_GEMEINSAM, ("zp_stufe",)),
    "netzziel": (C.NETZZIEL_ROLLEN, C.NETZZIEL_PFLICHT_GEMEINSAM, ("nz_stufe_k", "nz_stufe_f")),
    # ohne die Helfer von „Sanftes Netzladen“ (ns_…): Fehlen sie, gilt es dort als aus
    "lastspitzen": (C.LASTSPITZEN_ROLLEN, tuple(o for o in C.LASTSPITZEN_PFLICHT_GEMEINSAM if not o.startswith("ns_")), ("nz_stufe_k",)),
    # ohne ihren Text-Merker: Den bietet die Karte bei „Lastspitzen“ an, nicht dort, wohin dieser Hinweis führt. Er fehlt nur, wenn ihn
    # jemand gelöscht hat (der Dialog verlangt ihn), und dann sagt es die Funktion selbst
    "spitzen_modbus": (C.SPITZEN_MODBUS_ROLLEN, tuple(o for o in C.SPITZEN_MODBUS_PFLICHT_GEMEINSAM if o != "st_spitzen"), ("nz_stufe_k",)),
    "reserve": (C.RESERVE_ROLLEN, (), ("rn_stufe",)),
    "winter": (C.WINTER_ROLLEN, C.WINTER_PFLICHT_GEMEINSAM, ("ws_stufe",)),
    "kalib": (C.KALIB_ROLLEN, C.KALIB_PFLICHT_GEMEINSAM, ("kh_stufe",)),
    "ausgleich": (C.AUSGLEICH_ROLLEN, C.AUSGLEICH_PFLICHT_GEMEINSAM, ("ag_stufe",)),
    "knoepfe": ({}, C.KNOEPFE_PFLICHT_GEMEINSAM, ()),
    "woche": (C.WOCHE_ROLLEN, C.WOCHE_PFLICHT_GEMEINSAM, ()),
    "preisladen": ({}, C.PREISLADEN_PFLICHT_GEMEINSAM, ()),
}
_VORGABEN: dict[str, str | None] = {opt: t[1] for tab, _p, _s in FUNKTIONEN.values() for opt, t in tab.items()}


def _id(options: dict[str, Any], opt: str) -> str:
    return str(options.get(opt) or _VORGABEN.get(opt) or "").strip()


def fehlende(options: dict[str, Any], an: Iterable[str], zustand: Callable[[str], str | None]) -> tuple[tuple[str, str], ...]:
    """(Option, Entitäts-ID) je fehlendem Helfer, jede Entität einmal. ``an``: Funktionen (Schlüssel aus ``FUNKTIONEN``), die
    eingeschaltet sind und laufen; ``zustand(entity_id)``: Zustand, None = gibt es nicht."""
    gefunden: dict[str, str] = {}
    for name in an:
        eigene, andere, stufen = FUNKTIONEN[name]
        karte = [zustand(_id(options, s)) for s in stufen]
        if karte and all(z == STUFE_AUS_KARTE for z in karte):
            continue
        for opt in (*(o for o, t in eigene.items() if t[2]), *andere):
            eid = _id(options, opt)
            if eid.startswith(ARTEN) and zustand(eid) is None:
                gefunden.setdefault(eid, opt)
    return tuple(sorted(((opt, eid) for eid, opt in gefunden.items()), key=lambda x: x[1]))
