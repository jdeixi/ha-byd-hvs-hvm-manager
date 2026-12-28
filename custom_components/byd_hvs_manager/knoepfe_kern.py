"""Knöpfe in Push-Meldungen ohne Home Assistant – Baustein 5 (Z-036 im Backlog 2.0).

Übertragen aus dem Blueprint ``akku_knoepfe(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand v1.44.5. Ziel ist dasselbe
Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch dieselben Szenarien und
vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Führt die Knöpfe der Push-Meldungen (Companion-App) aus: „Heute nicht“ in der Vorankündigung des Vollladens setzt genau
diese Prüfzeit aus (eine Minute danach wieder frei), „Jetzt beenden“ in den Meldungen von Laden & Halten schaltet Laden &
Halten aus. Feste Regeln: Vom Sperrbildschirm lässt sich nur beenden oder aussetzen, nie etwas starten. Die Knöpfe wirken
nur für die eingetragenen Personen (Benutzer aus dem Kontext des Ereignisses) – ohne Eintrag für niemanden. „Jetzt
beenden“ gilt höchstens 12 Stunden nach der Meldung und nur, solange Laden & Halten läuft; „Heute nicht“ nur bis zur
angekündigten Prüfzeit (höchstens 12 Stunden voraus).

**Wie Home Assistant (mode: queued, max: 5):** Auslöser ist jedes Ereignis ``mobile_app_notification_action``. Variablen
und Bedingung gelten beim Auslösen (Schnappschuss); passt der Knopf nicht, läuft nichts (kein Eintrag im Logbuch).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import re

from .ablauf import SICHERN, AufEreignis, Aufruf, Ausloeser, Lauf, Logbuch, Welt, ganz, zahl, zeit_text
from .sprachen import logsprache, texte

EREIGNIS = "mobile_app_notification_action"
VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+$")
HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+$")
GUELTIG_S = 12 * 3600

KNOPF = {
    "de": {"voll": "Heute nicht", "halten": "Jetzt beenden", "link": "In der Steuerung ansehen"},
    "en": {"voll": "Not tonight", "halten": "Stop now", "link": "Show in battery control"},
}


def adresse(link: str, aks: str) -> str:
    """Link in der Meldung: ``?aks=…`` vor ein „#…“ der Adresse (Reiter-Ansicht), sonst liest die Karte es nicht (1.30.0)."""
    if not link:
        return ""
    u = link.split("#", 1)
    return u[0] + ("&" if "?" in u[0] else "?") + "aks=" + aks + ("#" + u[1] if len(u) > 1 else "")


def knopf_link(url: str, sprache: str) -> tuple:
    """Knopf, der die Seite öffnet (nur mit Link)."""
    return ({"action": "URI", "title": texte(KNOPF, __name__, sprache)["link"], "uri": url},) if url else ()


def knopf_voll(pruef_ts: float, sprache: str) -> dict:
    """„Heute nicht“ trägt die angekündigte Prüfzeit."""
    return {"action": f"AKKU_VOLL_AUSSETZEN_{int(pruef_ts)}", "title": texte(KNOPF, __name__, sprache)["voll"]}


def knopf_halten(ts: float, sprache: str) -> dict:
    """„Jetzt beenden“ trägt die Zeit der Meldung (gilt 12 h)."""
    return {"action": f"AKKU_HALTEN_BEENDEN_{int(ts)}", "title": texte(KNOPF, __name__, sprache)["halten"]}


TEXTE = {
    "de": {"log": "Akku Knöpfe",
           "voll": "Vollladen um {uhr} ausgesetzt (Knopf „Heute nicht“ in der Meldung)",
           "halten": "ausgeschaltet (Knopf „Jetzt beenden“ in der Meldung)"},
    "en": {"log": "Battery buttons",
           "voll": "Full charge at {uhr} skipped (button “Not tonight” in the notification)",
           "halten": "switched off (button “Stop now” in the notification)"},
}


@dataclass(frozen=True)
class KnoepfeRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    halten: str  # Schalter „Laden & Halten“ (input_boolean)
    aussetzen: str  # „Vollladen aussetzen bis“ (input_datetime)
    personen: tuple[str, ...] = ()  # person.<…>; ihre Benutzer dürfen die Knöpfe benutzen


@dataclass(frozen=True)
class KnoepfeEinstellungen:
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    art: str  # "voll" | "halten"
    knopf_ts: int


class Knoepfe:
    """Ablauf „Knöpfe in Meldungen“ (wie der Blueprint)."""

    MODUS, MAX = "queued", 5

    def __init__(self, rollen: KnoepfeRollen, einstellungen: KnoepfeEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or KnoepfeEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufEreignis("knopf", EREIGNIS)]

    def beobachtet(self) -> list[str]:
        return []  # nur Ereignisse lösen aus; Schalter, Helfer und Personen liest der Schnappschuss

    # ---- Schnappschuss beim Auslösen: Variablen und Bedingung ---------------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        r = self.r
        daten = a.ereignis or {}
        aktion = str(daten.get("action", ""))
        art = "voll" if VOLL.match(aktion) else "halten" if HALTEN.match(aktion) else ""
        knopf_ts = ganz(aktion.split("_")[-1], 0) if art else 0
        benutzer = [u for p in r.personen if (u := w.attribut(p, "user_id"))]
        erlaubt = a.user_id is not None and a.user_id in benutzer
        jetzt = w.jetzt().timestamp()
        if not (art != "" and erlaubt and (
                (art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)
                or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):
            return None
        return replace(a, daten=Schnappschuss(art, knopf_ts))

    # ---- Ablauf ---------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        r, t, s = self.r, self.tl, a.daten
        if s.art == "voll":
            # „Heute nicht“: genau die angekündigte Prüfzeit aussetzen (eine Minute danach wieder frei)
            if zahl(w.attribut(r.aussetzen, "timestamp"), 0) < s.knopf_ts + 60:
                yield Aufruf("input_datetime.set_datetime", r.aussetzen, {"timestamp": s.knopf_ts + 60})
                yield SICHERN  # sonst lüde der Akku nach einem Absturz von Home Assistant trotzdem
            yield Logbuch(t["log"], t["voll"].format(uhr=zeit_text(w, s.knopf_ts, "%H:%M")), r.aussetzen)
        elif s.art == "halten":
            # „Jetzt beenden“: Laden & Halten aus, den Rest erledigt dessen Automation
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield Logbuch(t["log"], t["halten"], r.halten)

