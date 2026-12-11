"""Aufräum-Liste nach dem Umzug von 1.x (Z-038 im Backlog 2.0) – nur lesend, ohne Home Assistant (testbar).

Je Funktion die alten Automationen von 1.x mit Zustand und einem Urteil, dazu die Blueprint-Dateien von 1.x. Das
Einsammeln (aus Home Assistant) macht ``altbestand.aufraeum_daten``; hier stehen nur das Urteil und der Text.

Urteil (``urteil``), je alte Automation:

==================  ======================  =====================================================================
aus dem Blueprint   an                      aus / nicht verfügbar
==================  ======================  =====================================================================
ja, 2.0 „Aktiv“     ausschalten             kann weg, wenn ihre Eingaben gesichert sind (Dialog gespeichert oder
                    (2.0 beobachtet sonst)  beim Umzug gemerkt und seither unverändert), sonst erst speichern
ja, 2.0 sonst       noch nötig              wie links daneben
nein (von Hand)     selbst prüfen           selbst prüfen – nie „kann weg“
==================  ======================  =====================================================================

Bei den Warnungen heißt „an“ nicht „2.0 beobachtet nur“, sondern „jede Warnung kommt doppelt“ (``doppelt``).
Nicht prüfbar (die Erkennung scheitert oder widerspricht der Sperre im Betrieb) → nie „kann weg“.
"""

from __future__ import annotations

from dataclasses import dataclass

AUSSCHALTEN, NOETIG, WEG, SPEICHERN, HAND = "ausschalten", "noetig", "weg", "speichern", "hand"


@dataclass(frozen=True)
class Alte:
    """Eine alte Automation von 1.x."""

    entity_id: str
    name: str
    zustand: str  # on / off / unavailable / …
    blueprint: bool  # aus dem Blueprint von 1.x (sonst ohne Blueprint, an einem Merkmal erkannt)


@dataclass(frozen=True)
class Funktion:
    """Eine Funktion von 2.0 mit ihren alten Automationen. ``alte`` = None: nicht prüfbar."""

    art: str
    stufe: str  # aus / beobachten / aktiv
    sicher: bool  # Eingaben gesichert (Dialog gespeichert oder Umzug-Merkliste aktuell)
    alte: tuple[Alte, ...] | None
    doppelt: bool = False  # Warnung: läuft die alte, kommt jede Warnung doppelt (2.0 sendet trotzdem)


@dataclass(frozen=True)
class Datei:
    """Eine Blueprint-Datei von 1.x (Pfad unter blueprints/automation) und wie viele Automationen sie benutzen."""

    pfad: str
    benutzt: int


# Titel der Funktionen und der Dialog, in dem ihre Eingaben stehen (wie im Menü der Optionen, ohne Klammer)
TITEL = {
    "de": {"zell": "Zellwarnung", "frueh": "Frühwarnung", "steuerung": "Akku-Steuerung", "halten": "Laden & Halten",
           "ladesperre": "Ladesperre", "lade_bremse": "Lade-Bremse", "entlade_bremse": "Entlade-Bremse",
           "vollladen": "Vollladen", "sanft": "Sanftes Netzladen", "zeitplan": "Zeitplan", "netzziel": "Netzziel",
           "lastspitzen": "Lastspitzen", "reserve": "Reserve nachführen", "winter": "Winter-Schonung",
           "kalib": "Kalibrierhilfe", "ausgleich": "Ausgleichs-Halten", "knoepfe": "Knöpfe in Meldungen",
           "woche": "Wochenbericht"},
    "en": {"zell": "Cell warning", "frueh": "Early warning", "steuerung": "Battery control", "halten": "Charge & hold",
           "ladesperre": "Charge block", "lade_bremse": "Charge brake", "entlade_bremse": "Discharge brake",
           "vollladen": "Full charge", "sanft": "Gentle grid charging", "zeitplan": "Schedule", "netzziel": "Grid target",
           "lastspitzen": "Peak loads", "reserve": "Follow-down reserve", "winter": "Winter care",
           "kalib": "Calibration aid", "ausgleich": "Balancing hold", "knoepfe": "Buttons in notifications",
           "woche": "Weekly report"},
}
DIALOG = {
    "de": {"zell": "Zell- und Frühwarnung", "frueh": "Zell- und Frühwarnung", "ladesperre": "Laden & Halten",
           "lade_bremse": "Bremsen", "entlade_bremse": "Bremsen"},
    "en": {"zell": "Cell and early warning", "frueh": "Cell and early warning", "ladesperre": "Charge & hold",
           "lade_bremse": "Brakes", "entlade_bremse": "Brakes"},
}


def urteil(stufe: str, a: Alte, sicher: bool) -> str:
    if not a.blueprint:
        return HAND
    if a.zustand == "on":
        return AUSSCHALTEN if stufe == "aktiv" else NOETIG
    return WEG if sicher else SPEICHERN


TEXTE = {
    "de": {
        "kopf": "Nur eine Übersicht – hier wird nichts geändert. Reihenfolge: erst die Automationen, dann die "
                "Blueprint-Dateien.",
        "keine": "Keine alten Automationen von 1.x gefunden.",
        "funktion": "**{titel}** (2.0: {stufe})",
        "nicht_pruefbar": "- nicht prüfbar – lieber nichts löschen",
        "zeile": "- {name} (`{entity_id}`) – {zustand} – {urteil}",
        AUSSCHALTEN: "ausschalten: solange sie an ist, beobachtet 2.0 nur",
        AUSSCHALTEN + "_doppelt": "ausschalten: solange sie an ist, kommt jede Warnung doppelt",
        NOETIG: "noch nötig, solange 2.0 nicht auf „Aktiv“ steht",
        WEG: "kann gelöscht werden",
        SPEICHERN: "erst den Dialog „{titel}“ einmal speichern (sonst gehen ihre Eingaben verloren), dann löschen",
        HAND: "ohne Blueprint von 1.x – selbst prüfen",
        "dateien": "**Blueprint-Dateien von 1.x**",
        "datei_benutzt": "- `{pfad}` – noch von {n} Automation(en) benutzt",
        "datei_weg": "- `{pfad}` – kann gelöscht werden",
        "helfer": "Die Helfer von 1.x (input_boolean, input_number, …) bleiben: 2.0 liest sie.",
        "an": "an", "aus": "aus", "nicht_verfuegbar": "nicht verfügbar",
        "aktiv": "Aktiv", "beobachten": "Nur beobachten", "aus_stufe": "Aus",
    },
    "en": {
        "kopf": "Overview only – nothing is changed here. Order: first the automations, then the blueprint files.",
        "keine": "No old automations from 1.x found.",
        "funktion": "**{titel}** (2.0: {stufe})",
        "nicht_pruefbar": "- cannot be checked – better delete nothing",
        "zeile": "- {name} (`{entity_id}`) – {zustand} – {urteil}",
        AUSSCHALTEN: "turn off: while it is on, 2.0 only observes",
        AUSSCHALTEN + "_doppelt": "turn off: while it is on, every warning arrives twice",
        NOETIG: "still needed while 2.0 is not set to “Active”",
        WEG: "can be deleted",
        SPEICHERN: "first save the dialog “{titel}” once (otherwise its inputs are lost), then delete",
        HAND: "not from a 1.x blueprint – check yourself",
        "dateien": "**Blueprint files from 1.x**",
        "datei_benutzt": "- `{pfad}` – still used by {n} automation(s)",
        "datei_weg": "- `{pfad}` – can be deleted",
        "helfer": "The helpers from 1.x (input_boolean, input_number, …) stay: 2.0 reads them.",
        "an": "on", "aus": "off", "nicht_verfuegbar": "unavailable",
        "aktiv": "Active", "beobachten": "Observe only", "aus_stufe": "Off",
    },
}


def _md(x: str) -> str:
    """Für `…` (IDs, Pfade): Backticks herausnehmen."""
    return str(x).replace("`", "'")


_ZEICHEN = "\\`*_[]<>#|~!"


def _klartext(x: str) -> str:
    """Ein Name als normaler Text: Markdown-Zeichen entwertet, eine Zeile (ein Name kann Markdown enthalten)."""
    t = " ".join(str(x).split())
    return "".join("\\" + c if c in _ZEICHEN else c for c in t)


def text(funktionen: list[Funktion], dateien: list[Datei], sprache: str) -> str:
    """Die Liste als Markdown (ein Platzhalter im Dialog). ``sprache``: de oder en (sonst en)."""
    sp = "de" if sprache == "de" else "en"
    t, titel, dialog = TEXTE[sp], TITEL[sp], DIALOG[sp]
    zeilen = [t["kopf"], ""]
    gezeigt = [f for f in funktionen if f.alte is None or f.alte]
    if not gezeigt:
        zeilen += [t["keine"], ""]
    for f in gezeigt:
        stufe = t.get(f.stufe if f.stufe != "aus" else "aus_stufe", f.stufe)
        zeilen.append(t["funktion"].format(titel=titel.get(f.art, f.art), stufe=stufe))
        if f.alte is None:
            zeilen.append(t["nicht_pruefbar"])
        else:
            for a in f.alte:
                u = urteil(f.stufe, a, f.sicher)
                u = u + "_doppelt" if u == AUSSCHALTEN and f.doppelt else u
                zustand = t["an"] if a.zustand == "on" else t["aus"] if a.zustand == "off" else t["nicht_verfuegbar"]
                zeilen.append(t["zeile"].format(name=_klartext(a.name), entity_id=_md(a.entity_id), zustand=zustand,
                                                urteil=t[u].format(titel=dialog.get(f.art, titel.get(f.art, f.art)))))
        zeilen.append("")
    if dateien:
        zeilen.append(t["dateien"])
        for d in dateien:
            zeilen.append((t["datei_benutzt"] if d.benutzt else t["datei_weg"]).format(pfad=_md(d.pfad), n=d.benutzt))
        zeilen.append("")
    zeilen.append(t["helfer"])
    return "\n".join(zeilen)
