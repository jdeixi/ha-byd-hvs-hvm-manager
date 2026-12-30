"""Kennung für die Logbuch-Zeilen der Automatiken – ohne Home Assistant (Z-183, 1.x B-201).

Prüfstand und Rückblick der Karte „Akku-Steuerung“ zählen je Automatik Eingriffe, „hätte eingegriffen“ und Warnungen.
Bisher erkennen sie das am deutschen oder englischen Wortlaut. 2.0 legt darum zwei Felder in dasselbe Ereignis
(``logbook_entry``), und ``byd_hvs_manager/logbuch`` (befehle.py) liefert sie der Karte:

- ``art``: ``warnung`` | ``haette`` | ``eingriff`` | ``info`` (zählt nicht: gelöst, ausgesetzt, nichts zu tun)
- ``reserve``: Notstromreserve in %, die eine Zeile von „Reserve nachführen“ oder der Entlade-Bremse nennt

Die Regeln sind die der Karte (``AKS_REV``, ``aksRevRes``), Wort für Wort; ``tests/test_logbuch_kern.py`` vergleicht sie mit
der mitgelieferten Karte. Einziger Unterschied: Beobachtet 2.0 nur, hat es nichts getan, und es kann auch nichts misslungen
sein. Eingriff und Warnung zählen dann als „hätte“, wie im Wochenbericht (``beobachtet`` in wochenbericht_kern.py). Den
gedachten Start des Vollladens erkennt die Karte am Wortlaut nicht (``GEDACHT``).

Die Regeln brauchen die deutsche oder englische Zeile (``sprachen.logsprache``). Kommen die Zeilen einmal in weiteren
Sprachen, muss der Ablauf die Art selbst nennen.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
import json
import re
from typing import Any

WARNUNG, HAETTE, EINGRIFF, INFO = "warnung", "haette", "eingriff", "info"

WARN_RE = re.compile(r"ließ sich nicht|^Achtung|could not be set|^Warning", re.I)
HAETTE_RE = re.compile(r"nur beobachtet|observed only", re.I)
# Schlüssel wie in der Karte
EINGRIFF_RE = {k: re.compile(muster) for k, muster in {
    "full": r"Ladeleistung auf \d+ W gesenkt|^beendet:|charging power lowered to \d+ W|^ended:",
    "res": r"^(senkt Reserve|hält ab jetzt|Reserve (wieder )?auf den Startwert|lowers reserve|holding from now on|"
           r"Reserve (back )?to the start value)",
    "brk": r"^(bremst|brakes)\b",
    "gr": r"^(senkt|lowers)\b",
    "cal": r"^(begrenzt|limits)\b",
    "dis": r"^(bremst|brakes):",
    "zp": r"^(startet|starts):",
    "peaks": r"^(begrenzt das|holt|limits|draws)\b",
    "feed_in": r"^(speist|feeds)\b",
    "winter": r"^(startet|starts):",
    "balance": r"^(startet|starts):",
    "charge_cap": r"^(begrenzt die Ladeleistung|limits charging power)\b",
}.items()}
RESERVE_RE = (re.compile(r"(\d+)\s*→\s*(\d+)\s*%"), re.compile(r"(?:Startwert|start value)\s+(\d+)\s*%"))
MIT_RESERVE = ("res", "dis")

# Ablauf (Modul) → Rolle des Stufen-Helfers → Schlüssel. Was hier fehlt (Akku-Steuerung, Laden & Halten …), zählt die Karte
# nicht, dort gibt es keine Kennung.
AUTOMATIKEN: dict[str, dict[str, str]] = {
    "vollladen_kern": {"stufe": "full"},
    "reserve_kern": {"stufe": "res"},
    "lade_bremse_kern": {"stufe": "brk"},
    "netzladen_sanft_kern": {"stufe": "gr"},
    "kalibrierhilfe_kern": {"stufe": "cal"},
    "entlade_bremse_kern": {"stufe": "dis"},
    "zeitplan_kern": {"stufe": "zp"},
    "lastspitzen_kern": {"stufe": "peaks"},
    "spitzen_modbus_kern": {"stufe": "peaks"},
    "netzziel_kern": {"stufe_k": "peaks", "stufe_f": "feed_in"},
    "winter_schonung_kern": {"stufe": "winter"},
    "ausgleich_kern": {"stufe": "balance"},
    "lade_grenze_kern": {"stufe": "charge_cap"},
}

# Ablauf → Meldung, die für einen gedachten Eingriff steht (Z-188): Vollladen schreibt beim Start keine Zeile. Aktiv zählt die
# Karte seinen Merker „Eingriff“; beobachtet 2.0 nur, bleibt der aus, und es bleibt nur „würde melden: … Lädt jetzt …“.
GEDACHT = {"vollladen_kern": "start"}


def automatik(kern: Any, entity_id: str | None) -> str | None:
    """Schlüssel der Automatik, zu deren Stufen-Helfer diese Zeile gehört, sonst None."""
    if kern is None or not entity_id:
        return None
    rollen = AUTOMATIKEN.get(type(kern).__module__.rpartition(".")[2], {})
    r = getattr(kern, "r", None)
    return next((k for rolle, k in rollen.items() if getattr(r, rolle, None) == entity_id), None)


def art(k: str, text: str) -> str:
    """Art der Zeile nach dem Wortlaut, in der Reihenfolge der Karte."""
    if WARN_RE.search(text):
        return WARNUNG
    if HAETTE_RE.search(text):
        return HAETTE
    return EINGRIFF if EINGRIFF_RE[k].search(text) else INFO


def reserve(k: str, text: str) -> int | None:
    """Notstromreserve in %, die eine Zeile von „Reserve nachführen“ oder der Entlade-Bremse nennt."""
    if k not in MIT_RESERVE:
        return None
    m = next((x for x in (r.search(text) for r in RESERVE_RE) if x), None)
    return int(m.group(m.lastindex)) if m else None


def kennung(kern: Any, entity_id: str | None, text: str | None, aktiv: bool, anlass: str | None = None) -> dict[str, Any]:
    """Felder für das Ereignis; leer, wenn die Karte diese Zeile nicht zählt.

    ``text``: Zeile des Ablaufs, ohne Zusatz des Treibers; None: eigene Zeile des Treibers („Nur beobachten – würde …“), sie
    sagt nur, was der Ablauf ohnehin meldet. ``anlass``: Steht sie für eine Meldung des Ablaufs, deren Anlass (Ausnahme
    ``GEDACHT``). ``aktiv``: 2.0 schaltet wirklich."""
    k = automatik(kern, entity_id)
    if k is None:
        return {}
    if text is None:
        gedacht = not aktiv and anlass is not None and GEDACHT.get(type(kern).__module__.rpartition(".")[2]) == anlass
        return {"art": HAETTE if gedacht else INFO}
    a = art(k, text)
    if not aktiv and a != INFO:
        a = HAETTE
    wert = reserve(k, text)
    return {"art": a} if wert is None else {"art": a, "reserve": wert}


# ---- Lesen: byd_hvs_manager/logbuch ----------------------------------------------------------------------------------

SQL = ("SELECT e.time_fired_ts, d.shared_data FROM events e JOIN event_types t ON t.event_type_id = e.event_type_id "
       "JOIN event_data d ON d.data_id = e.data_id WHERE t.event_type = :typ AND e.time_fired_ts >= :von "
       "ORDER BY e.time_fired_ts, e.event_id")


def eintraege(zeilen: Iterable[tuple], ids: Collection[str], domain: str) -> list[dict[str, Any]]:
    """(Zeit, Ereignisdaten als JSON) aus der Datenbank → Einträge mit Kennung zu diesen Entitäten. ``when`` ist unverändert
    die Zeit, die auch ``logbook/get_events`` nennt: Daran findet die Karte die Zeile. Sie muss genau vergleichen, denn 2.0
    schreibt oft mehrere Zeilen in derselben Millisekunde (``when`` nie runden). Bei genau gleicher Zeit gilt die Reihenfolge, in der
    sie geschrieben wurden."""
    aus = []
    for zeit, roh in zeilen:
        if zeit is None or not roh or '"art"' not in roh:
            continue
        try:
            d = json.loads(roh)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("domain") != domain or d.get("entity_id") not in ids or not isinstance(d.get("art"), str):
            continue
        aus.append({"when": float(zeit), "entity_id": d["entity_id"], "art": d["art"],
                    **({"reserve": d["reserve"]} if isinstance(d.get("reserve"), int) else {})})
    return aus
