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
    }, …},
     "ids": {"<1.x-Vorgabe>": entity_id, …},   # ab 2.0.0b7 (Z-049 / 1.x B-072 Teil 2, abgestimmt 14.12.)
     "ids_konflikt": ["<1.x-Vorgabe>", …]}

``ids``: Rollen mit fester Vorgabe (``const.*_ROLLEN``), die 2.0 auf eine andere Entität stellt – Schlüssel die Vorgabe
(= die feste ID der Karte von 1.x), Wert die Entität, die 2.0 liest. Nur Abweichungen; fehlt ein Schlüssel, gilt die
Vorgabe. Unabhängig von der Stufe (Einstellung, kein Zustand). Eine leere Rolle bekommt in 2.0 die Vorgabe – ``null``
kommt deshalb nicht vor (die Karte nähme es als „fehlt“). Haben mehrere Rollen dieselbe Vorgabe und zeigen auf
verschiedene Ziele (eine Rolle auf der Vorgabe zählt mit), fehlt der Schlüssel in ``ids`` und steht in ``ids_konflikt``
(heute möglich bei ``input_select.akku_netzladen_sanft``, ``sensor.akku_hochste_zellspannung`` und Sensoren von
byd_hvs). Rollen ohne feste Vorgabe (folgen anderen Rollen, z. B. Zellen der Winter-Schonung) gehören nicht hinein.

Schlüssel: die zwölf aus ``AKS_AUTO_BP`` der Karte (ab 0.40.0 mit der Lade-Grenze), dazu ``fronius_akku_laden_halten`` (Ausgleichs-Halten braucht es)
und ``fronius_akku_steuerung``. Unbekannte Schlüssel ignoriert die Karte, fehlende nimmt sie wie ohne 2.0.
"""

from __future__ import annotations

from collections.abc import Iterable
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


def ids(options: dict[str, Any], tabellen: Iterable[dict[str, tuple]]) -> tuple[dict[str, str], list[str]]:
    """``ids`` und ``ids_konflikt`` aus den Optionen. ``tabellen``: die ``*_ROLLEN`` aus const.py (Option → (Feld,
    Vorgabe, Pflicht)); Einträge ohne feste Vorgabe (None, oder nur (Feld, Pflicht) wie beim Netzladen nach Strompreis)
    zählen nicht. Ziel wie in den Treibern: ``options.get(opt) or vorgabe``."""
    ziele: dict[str, set[str]] = {}
    for tabelle in tabellen:
        for opt, eintrag in tabelle.items():
            vorgabe = eintrag[1] if len(eintrag) >= 3 else None
            if not isinstance(vorgabe, str) or "." not in vorgabe:
                continue
            ziel = str(options.get(opt) or vorgabe).strip() or vorgabe
            ziele.setdefault(vorgabe, set()).add(ziel)
    abweichend = {v: next(iter(z)) for v, z in ziele.items() if len(z) == 1 and next(iter(z)) != v}
    return dict(sorted(abweichend.items())), sorted(v for v, z in ziele.items() if len(z) > 1)


def stand(geladen: bool, funktionen: dict[str, dict[str, Any]] | None = None,
          kennungen: tuple[dict[str, str], list[str]] | None = None) -> dict[str, Any]:
    """Die ganze Antwort. ``kennungen``: Ergebnis von ``ids()``."""
    i, k = kennungen if geladen and kennungen else ({}, [])
    return {"v": FORMAT, "geladen": bool(geladen), "funktionen": dict(funktionen or {}) if geladen else {},
            "ids": dict(i), "ids_konflikt": list(k)}
