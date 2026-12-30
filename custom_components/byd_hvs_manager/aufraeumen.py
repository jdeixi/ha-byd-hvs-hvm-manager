"""Aufräum-Liste nach dem Umzug von 1.x (Z-038 im Backlog 2.0) – nur lesend, ohne Home Assistant (testbar).

Je Funktion die alten Automationen von 1.x mit Zustand und einem Urteil, dazu die Blueprint-Dateien von 1.x. Das
Einsammeln (aus Home Assistant) macht ``altbestand.aufraeum_daten``; hier stehen nur das Urteil und der Text.

Urteil (``urteil``), je alte Automation:

==================  ======================  =====================================================================
aus dem Blueprint   an                      aus / nicht verfügbar
==================  ======================  =====================================================================
ja, 2.0 „Aktiv“     ausschalten             nach ``eingaben`` (Vergleich Wert für Wert, macht altbestand):
                    (2.0 beobachtet sonst)  WEG – nach dem Löschen zeigt der Dialog dieselben Werte;
ja, 2.0 sonst       noch nötig              SPEICHERN – der Dialog zeigt ihre Werte, hat sie aber noch nicht;
                                            ANDERS – im Dialog steht etwas anderes (Speichern übernimmt nichts);
                                            MEHRERE / UNLESBAR – der Dialog liest sie gar nicht;
                                            FREMD – sie nennt Entitäten, die in 2.0 nirgends eingetragen sind
nein (von Hand)     selbst prüfen           selbst prüfen – nie „kann weg“
==================  ======================  =====================================================================

„Kann weg“ also nur, wenn kein Wert der alten Automation verloren geht; „erst speichern“ nur, wenn Speichern ihn
wirklich übernimmt. Grenze: Eingaben ohne Feld im Dialog der Funktion (gemeinsame Rollen anderer Dialoge) werden nur als
Entität verglichen; Aktionen (Meldungen, Skripte) und Zahlen/Texte ohne Feld nicht. Bei den Warnungen heißt „an“ nicht „2.0 beobachtet nur“, sondern „jede Warnung kommt doppelt“
(``doppelt``). Nicht prüfbar (die Erkennung scheitert oder widerspricht der Sperre im Betrieb) → nie „kann weg“.
"""

from __future__ import annotations

from dataclasses import dataclass

from .sprachen import texte

AUSSCHALTEN, NOETIG, WEG, SPEICHERN, HAND = "ausschalten", "noetig", "weg", "speichern", "hand"
ANDERS, MEHRERE, UNLESBAR, FREMD = "anders", "mehrere", "unlesbar", "fremd"
EINGABEN = (WEG, SPEICHERN, ANDERS, MEHRERE, UNLESBAR, FREMD)


@dataclass(frozen=True)
class Alte:
    """Eine alte Automation von 1.x."""

    entity_id: str
    name: str
    zustand: str  # on / off / unavailable / …
    blueprint: bool  # aus dem Blueprint von 1.x (sonst ohne Blueprint, an einem Merkmal erkannt)
    eingaben: str = UNLESBAR  # was mit ihren Eingaben beim Löschen geschähe (EINGABEN); nur für Blueprint-Automationen
    fremd: tuple[str, ...] = ()  # bei FREMD: die Entitäten, die in 2.0 nirgends eingetragen sind


@dataclass(frozen=True)
class Funktion:
    """Eine Funktion von 2.0 mit ihren alten Automationen. ``alte`` = None: nicht prüfbar."""

    art: str
    stufe: str  # aus / beobachten / aktiv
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
           "woche": "Wochenbericht", "lade_grenze": "Lade-Grenze",
           "spitzen_modbus": "Spitzen kappen ohne Web-Zugang"},
    "en": {"zell": "Cell warning", "frueh": "Early warning", "steuerung": "Battery control", "halten": "Charge & hold",
           "ladesperre": "Charge block", "lade_bremse": "Charge brake", "entlade_bremse": "Discharge brake",
           "vollladen": "Full charge", "sanft": "Gentle grid charging", "zeitplan": "Schedule", "netzziel": "Grid target",
           "lastspitzen": "Peak loads", "reserve": "Follow-down reserve", "winter": "Winter care",
           "kalib": "Calibration aid", "ausgleich": "Balancing hold", "knoepfe": "Buttons in notifications",
           "woche": "Weekly report", "lade_grenze": "Charge limit",
           "spitzen_modbus": "Cap peaks without web access"},
}
DIALOG = {
    "de": {"zell": "Zell- und Frühwarnung", "frueh": "Zell- und Frühwarnung", "ladesperre": "Laden & Halten",
           "lade_bremse": "Bremsen", "entlade_bremse": "Bremsen", "lade_grenze": "Bremsen"},
    "en": {"zell": "Cell and early warning", "frueh": "Cell and early warning", "ladesperre": "Charge & hold",
           "lade_bremse": "Brakes", "entlade_bremse": "Brakes", "lade_grenze": "Brakes"},
}


def urteil(stufe: str, a: Alte) -> str:
    if not a.blueprint:
        return HAND
    if a.zustand == "on":
        return AUSSCHALTEN if stufe == "aktiv" else NOETIG
    return a.eingaben if a.eingaben in EINGABEN else UNLESBAR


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
        SPEICHERN: "erst den Dialog „{titel}“ einmal speichern (er zeigt ihre Eingaben, sonst gehen sie verloren), "
                   "dann löschen",
        ANDERS: "im Dialog „{titel}“ stehen andere Werte als in ihr – selbst vergleichen, dann löschen",
        MEHRERE: "mehrere alte Automationen – der Dialog „{titel}“ übernimmt keine; ihre Eingaben selbst vergleichen, "
                 "dann löschen",
        UNLESBAR: "ihre Eingaben sind nicht lesbar – selbst mit dem Dialog „{titel}“ vergleichen, dann löschen",
        FREMD: "sie nennt Entitäten, die in 2.0 nirgends eingetragen sind ({liste}) – selbst prüfen, dann löschen",
        HAND: "ohne Blueprint von 1.x – selbst prüfen",
        "dateien": "**Blueprint-Dateien von 1.x**",
        "datei_benutzt": "- `{pfad}` – noch von {n} Automation(en) benutzt",
        "datei_weg": "- `{pfad}` – kann gelöscht werden",
        "karten": "**Karten-Paket von 1.x**",
        "karten_stand": " (Stand {v})",
        "karten_gesehen": "- Ein Browser hat es zuletzt am {zeit} zusätzlich geladen (Fassung {paket}). Angezeigt "
                          "werden die Karten aus 2.0{kopie}. Es kann weg: im Marketplace entfernen (von Hand "
                          "eingetragen: Einstellungen → Dashboards → ⋮ → Ressourcen). Für den Weg zurück zu 1.x "
                          "brauchst du es wieder.",
        "karten_neuer": "- Es ist neuer als die Karten in 2.0. Angezeigt wird trotzdem die Fassung aus 2.0; die neueren "
                        "Karten kommen mit einem Update von 2.0.",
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
        SPEICHERN: "first save the dialog “{titel}” once (it shows its inputs; otherwise they are lost), then delete",
        ANDERS: "the dialog “{titel}” holds other values than it does – compare yourself, then delete",
        MEHRERE: "several old automations – the dialog “{titel}” takes over none of them; compare their inputs "
                 "yourself, then delete",
        UNLESBAR: "its inputs cannot be read – compare with the dialog “{titel}” yourself, then delete",
        FREMD: "it names entities that are not set anywhere in 2.0 ({liste}) – check yourself, then delete",
        HAND: "not from a 1.x blueprint – check yourself",
        "dateien": "**Blueprint files from 1.x**",
        "datei_benutzt": "- `{pfad}` – still used by {n} automation(s)",
        "datei_weg": "- `{pfad}` – can be deleted",
        "karten": "**Card package from 1.x**",
        "karten_stand": " (as of {v})",
        "karten_gesehen": "- A browser last loaded it in addition on {zeit} (version {paket}). The cards from "
                          "2.0{kopie} are shown. It can go: remove it in the Marketplace (added by hand: Settings → "
                          "Dashboards → ⋮ → Resources). You need it again to go back to 1.x.",
        "karten_neuer": "- It is newer than the cards in 2.0. The version from 2.0 is shown anyway; the newer cards come "
                        "with an update of 2.0.",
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


def _liste(ids: tuple[str, ...]) -> str:
    """Höchstens drei IDs als Code, dann „…“."""
    teile = [f"`{_md(i)}`" for i in ids[:3]]
    return ", ".join(teile + (["…"] if len(ids) > 3 else []))


def _neuer(a: str, b: str | None) -> bool:
    """Ist Version ``a`` neuer als ``b`` ("1.53.0")? Unbekannt → nein."""
    try:
        return b is not None and tuple(int(x) for x in a.split(".")) > tuple(int(x) for x in b.split("."))
    except ValueError:
        return False


def text(funktionen: list[Funktion], dateien: list[Datei], sprache: str, karten_1x: tuple[str, str] | None = None,
         kopie: str | None = None) -> str:
    """Die Liste als Markdown (ein Platzhalter im Dialog). ``sprache``: Code (nicht geladen: Englisch).

    ``karten_1x``: (Paketversion, Zeit als Text) des zuletzt im Browser gesehenen Laders von 1.x (befehle.py, Z-007),
    sonst None – dann fehlt der Abschnitt (nur positiv: nicht gemeldet heißt nicht „nicht geladen“). ``kopie``:
    Paketversion von 1.x, aus der die Karten in 2.0 stammen (karten.version)."""
    t, titel, dialog = (texte(x, __name__, sprache) for x in (TEXTE, TITEL, DIALOG))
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
                u = urteil(f.stufe, a)
                u = u + "_doppelt" if u == AUSSCHALTEN and f.doppelt else u
                zustand = t["an"] if a.zustand == "on" else t["aus"] if a.zustand == "off" else t["nicht_verfuegbar"]
                zeilen.append(t["zeile"].format(name=_klartext(a.name), entity_id=_md(a.entity_id), zustand=zustand,
                                                urteil=t[u].format(titel=dialog.get(f.art, titel.get(f.art, f.art)),
                                                                   liste=_liste(a.fremd))))
        zeilen.append("")
    if dateien:
        zeilen.append(t["dateien"])
        for d in dateien:
            zeilen.append((t["datei_benutzt"] if d.benutzt else t["datei_weg"]).format(pfad=_md(d.pfad), n=d.benutzt))
        zeilen.append("")
    if karten_1x:
        paket, zeit = karten_1x
        k = t["karten_stand"].format(v=_md(kopie)) if kopie else ""
        zeilen += [t["karten"], t["karten_gesehen"].format(zeit=zeit, paket=_md(paket), kopie=k)]
        if _neuer(paket, kopie):
            zeilen.append(t["karten_neuer"])
        zeilen.append("")
    zeilen.append(t["helfer"])
    return "\n".join(zeilen)
