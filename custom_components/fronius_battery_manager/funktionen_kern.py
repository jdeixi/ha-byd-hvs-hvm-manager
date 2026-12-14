"""Stand der Funktionen für die Akku-Steuerungs-Karte (Z-008 Punkt 2 / 1.x B-101 Teil 2) – ohne Home Assistant (testbar).

Die Karte fragt über ``fronius_battery_manager/funktionen`` (befehle.py), welche Funktion 2.0 ausführt. Ohne diese
Antwort meldete sie unter 2.0 „Keine Automation – schaltet nichts“, obwohl 2.0 steuert (B-063 kennt 2.0 nicht).

Form (Format 1, abgestimmt mit „Entwicklung“ am 12.12.)::

    {"v": 1, "geladen": true, "funktionen": {"<Basisname des 1.x-Blueprints>": {
        "an": bool,              # Stufe im Menü von 2.0 ≠ „aus“
        "stufe": "aus" | "beobachten" | "aktiv",   # Menü von 2.0 (Optionen), getrennt vom Stufen-Helfer der Karte
        "wirksam": "aus" | "beobachten" | "aktiv", # was gerade gilt; den Stufen-Helfer rechnet die Karte selbst ein
        "grund": None | "alte_automation" | "nicht_pruefbar" | "nicht_bereit",   # nur wenn wirksam ≠ stufe
        "alte": [entity_id, …],  # eingeschaltete alte Automationen derselben Funktion (aus dem Blueprint)
        "helfer": [entity_id, …],# Stufen-Helfer, die 2.0 für die Funktion liest (Netzziel: zwei)
        "handbetrieb": entity_id # nur „fronius_akku_steuerung“, ab 2.0.0b7 (Z-048 / 1.x B-118, abgestimmt 14.12.):
                                 # der Helfer „Handbetrieb bis“, den 2.0 liest. Fehlt, solange die Steuerung nicht läuft
                                 # (Stufe aus, nicht bereit) oder 2.0 den Handbetrieb nicht kennt (b6 und früher).
    }, …}}

Schlüssel: die zwölf aus ``AKS_AUTO_BP`` der Karte (ab 0.40.0 mit der Lade-Grenze), dazu ``fronius_akku_laden_halten`` (Ausgleichs-Halten braucht es)
und ``fronius_akku_steuerung``. Unbekannte Schlüssel ignoriert die Karte, fehlende nimmt sie wie ohne 2.0.
"""

from __future__ import annotations

from typing import Any

FORMAT = 1
AUS, BEOBACHTEN, AKTIV = "aus", "beobachten", "aktiv"
ALTE_AUTOMATION, NICHT_PRUEFBAR, NICHT_BEREIT = "alte_automation", "nicht_pruefbar", "nicht_bereit"

# Basisname des 1.x-Blueprints → (Attribut in runtime_data, Felder der Stufen-Helfer in kern.r)
FUNKTIONEN: dict[str, tuple[str, tuple[str, ...]]] = {
    "fronius_akku_steuerung": ("steuerung", ()),
    "fronius_akku_laden_halten": ("halten", ()),
    "fronius_akku_zeitplan": ("zeitplan", ("stufe",)),
    "fronius_akku_vollladen": ("vollladen", ("stufe",)),
    "akku_reserve_nachfuehren": ("reserve", ("stufe",)),  # ohne „fronius_“ (wie in 1.x)
    "fronius_akku_lade_bremse": ("lade_bremse", ("stufe",)),
    "fronius_akku_netzladen_sanft": ("sanft", ("stufe",)),
    "fronius_akku_entlade_bremse": ("entlade_bremse", ("stufe",)),
    "fronius_akku_kalibrierhilfe": ("kalib", ("stufe",)),
    "fronius_akku_lastspitzen": ("lastspitzen", ("stufe",)),
    "fronius_akku_netzziel": ("netzziel", ("stufe_k", "stufe_f")),
    "fronius_akku_winter_schonung": ("winter", ("stufe",)),
    "fronius_akku_ausgleich": ("ausgleich", ("stufe",)),
    "fronius_akku_lade_grenze": ("lade_grenze", ("stufe",)),  # ab Karte 0.40.0 (1.x fa55ba9, B-102)
}
# Zusätzliche Felder je Eintrag: Feld in kern.r → Schlüssel im Eintrag (nur, wenn gesetzt)
ZUSATZ: dict[str, tuple[str, ...]] = {"fronius_akku_steuerung": ("handbetrieb",)}


def eintrag(stufe: str, bereit: bool, wirksam: str, alte: list[str] | None, helfer: list[str | None],
            zusatz: dict[str, str | None] | None = None) -> dict[str, Any]:
    """Ein Eintrag. ``bereit``: Kern gebaut (sonst fehlt eine Pflicht-Entität); ``wirksam``: Treiber.wirksam();
    ``alte``: Treiber.alte() (None = nicht prüfbar); ``zusatz``: Felder aus ZUSATZ (leer oder None = weglassen)."""
    stufe = stufe if stufe in (AUS, BEOBACHTEN, AKTIV) else AUS
    grund = None
    if stufe == AUS:
        wirksam = AUS
    elif not bereit:
        wirksam, grund = AUS, NICHT_BEREIT
    else:
        wirksam = wirksam if wirksam in (AUS, BEOBACHTEN, AKTIV) else BEOBACHTEN
        if wirksam != stufe:
            grund = NICHT_PRUEFBAR if alte is None else ALTE_AUTOMATION
    e = {"an": stufe != AUS, "stufe": stufe, "wirksam": wirksam, "grund": grund,
         "alte": sorted(str(a) for a in (alte or [])), "helfer": [str(h) for h in helfer if h]}
    if stufe != AUS and bereit:
        e.update({k: str(v) for k, v in (zusatz or {}).items() if v})
    return e


def stand(geladen: bool, funktionen: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Die ganze Antwort."""
    return {"v": FORMAT, "geladen": bool(geladen), "funktionen": dict(funktionen or {}) if geladen else {}}
