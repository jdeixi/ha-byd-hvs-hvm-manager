"""„Alles zurücksetzen“ – die Regeln ohne Home Assistant (Z-046, Vorbild 1.x B-084, Akku-Steuerung 0.38.0 ff.).

Die Karte von 1.x macht das im Browser, solange die Seite offen ist. In 2.0 läuft der Ablauf in der Integration
(``zuruecksetzen.py``); hier steht nur, *was* als laufend, offen oder umzustellen gilt – dieselben Regeln wie in der Karte
(``_running``, ``_rsStages``, ``_rsLeft``, ``_rsInv``, ``_rsLock``, ``_rsBackup``):

- **Stufen:** nur Stufen-Helfer auf „Aktiv“, die „Aus“ kennen, und nur diese Funktionen (``STUFEN``). Lade-Bremse,
  Lade-Grenze und Entlade-Bremse bleiben, wie sie sind (Zellschutz).
- **Läuft:** Akku-Modus „Laden aus Netz“/„Entladen“, Laden & Halten an, Vollladen und Kalibrierhilfe greifen ein,
  Zeitplan/Winter-Schonung/Ausgleich mit ihrem Merker (nur solange Laden & Halten an ist), Spitzen kappen/Einspeisen
  mit ihrem Merker, Eigenverbrauch „manual“ ohne eine der beiden als Grund. „Spitzen kappen“ läuft auch, solange „Spitzen
  kappen ohne Web-Zugang“ sperrt oder begrenzt (``sm_steht``, wie ``_kdSteht``). Neu in 2.0: Netzladen nach Strompreis (Merker „an“).
- **Sperre:** Merker der Entladesperre (Laden & Halten) oder der Ladesperre an.
- **Wechselrichter weicht ab:** Speicher-Steuermodus nicht „auto“, ohne dass Lade-Bremse, Kalibrierhilfe oder die
  Lade-Grenze das erklären.
- **Offen** (Endkontrolle): Modus nicht „Automatik“, was noch läuft, Sperre, „Reserve vorher“ noch gesetzt (Laden &
  Halten stellt die Notstromreserve noch zurück), Wechselrichter weicht ab, eine Stufe steht noch auf „Aktiv“.
- **Stufen** (1.x B-255): Ließ sich eine nicht umstellen und steht sie seither unverändert auf „Aktiv“, gibt es einen zweiten
  Versuch, danach ist sie „offen“. Stellt der Nutzer sie selbst wieder auf „Aktiv“, bleibt sie so.
- **Merker der drei Sperren** (Ladesperre, Entladesperre, Kalibrierhilfe; 1.x B-242): An ihnen erkennt die Funktion, dass sie noch
  lösen muss, und versucht es immer wieder. Sie gehen erst aus, wenn der Steuermodus lesbar ist und nicht mehr sperrt
  (``sperrt``). Ohne sie bliebe der Akku gesperrt, sobald der Wechselrichter mit der Sperre zurückkommt. Ebenso der Text-Merker von
  „Spitzen kappen ohne Web-Zugang“ (``sm_frei``, wie ``_kdLeer``).
- **Neu begonnen** (1.x B-257, ``neu_begonnen``): Was erst nach dem Start wieder losging, geht diesen Ablauf nichts mehr an. Er wartet
  nicht darauf, beendet es nicht und nennt es am Ende.
- **Kein „auto“** gegen eine Sperre, die Laden & Halten gerade hält, etwa neu gestartet während des Ablaufs (``halten_sperrt``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any, Callable

from .sprachen import texte

AKTIV, AUS = "Aktiv", "Aus"
AUTOMATIK = "Automatik"
MODI_LAUFEN = ("Laden aus Netz", "Entladen")
NETZ_AUS = ("off_grid", "off_grid_operating")
BACKUP_SUCHE = re.compile(r"^binary_sensor\..*(backup_modus|backup_mode)$")  # wie die Karte ohne eigene Liste

# Funktionen, deren Stufe „Aktiv“ → „Aus“ geht (Schlüssel wie in der Karte → Option der Stufen-Rolle)
STUFEN = {"zp": "zp_stufe", "full": "vl_stufe", "res": "rn_stufe", "gr": "ns_stufe", "cal": "kh_stufe",
          "peaks": "nz_stufe_k", "feed_in": "nz_stufe_f", "winter": "ws_stufe", "balance": "ag_stufe"}
# Diese bleiben (Zellschutz) – nur für den Text im Logbuch
BLEIBEN = {"brk": "lb_stufe", "charge_cap": "lg_stufe", "dis": "eb_stufe"}
UEBER_MODUS = ("zp", "full", "winter", "balance")  # laden über den Akku-Modus oder Laden & Halten
# Treiber (``runtime_data``), die zu einer Funktion gehören: Hat sie neu begonnen, hält ihr Lauf den Ablauf nicht auf
TREIBER = {"zp": ("zeitplan",), "full": ("vollladen",), "res": ("reserve",), "gr": ("sanft",), "cal": ("kalib",),
           "peaks": ("netzziel", "spitzen_modbus"), "feed_in": ("netzziel",), "winter": ("winter",),
           "balance": ("ausgleich",), "preis": ("preisladen",), "charge": ("steuerung", "halten"), "hold": ("steuerung", "halten")}

MAX_S = 300  # Endkontrolle höchstens 5 min (wie AKS_RS_MAX)
KARENZ_S = 60  # nach dem Umstellen: so lange ohne Lauf, bevor nachgeholfen wird
NACH_HILFE_S = 60  # so lange nach dem Nachhelfen, dann „nicht alles“
PAUSE_S = 10  # so lange müssen Akku-Modus oder Laden & Halten seit dem Start aus gewesen sein, damit sie als neu begonnen gelten
NOCHMAL_S = 20  # so lange nach einer abgelehnten Stufe: zweiter Versuch
TAKT_S = 3
SM_SICHER_S = 150  # so lange nach seinem letzten Befehl kann von „Spitzen kappen ohne Web-Zugang“ noch einer unterwegs sein
FEHLT = ("unavailable", "unknown", "none", "")

NAMEN = {
    "de": {"charge": "Akku-Modus „{modus}“", "hold": "Laden & Halten", "zp": "Zeitplan", "full": "Vollladen",
           "res": "Reserve nachführen", "gr": "Sanftes Netzladen", "cal": "Kalibrierhilfe", "peaks": "Spitzen kappen",
           "feed_in": "Einspeisen", "winter": "Winter-Schonung", "balance": "Ausgleichs-Halten",
           "eig": "Eigenverbrauch manuell", "preis": "Netzladen nach Strompreis", "brk": "Lade-Bremse",
           "charge_cap": "Lade-Grenze", "dis": "Entlade-Bremse", "lock": "Sperre von Laden & Halten",
           "vorher": "Notstromreserve von Laden & Halten", "inv": "Wechselrichter"},
    "en": {"charge": "Battery mode “{modus}”", "hold": "Charge & hold", "zp": "Schedule", "full": "Full charge",
           "res": "Follow-down reserve", "gr": "Gentle grid charging", "cal": "Calibration aid", "peaks": "Cap peaks",
           "feed_in": "Feed-in", "winter": "Winter care", "balance": "Balancing hold",
           "eig": "Self-consumption manual", "preis": "Grid charging by price", "brk": "Charge brake",
           "charge_cap": "Charge limit", "dis": "Discharge brake", "lock": "Lock of charge & hold",
           "vorher": "Backup reserve of charge & hold", "inv": "Inverter"},
}
# Akku-Modus und Stufe im Text (die Helfer kennen sie nur auf Deutsch). Eigene Tabelle statt ``sprachen.helferwert``: Diese
# Zeile kommt in der Sprache von Home Assistant, nicht nur auf Deutsch oder Englisch (``logsprache``).
WERTE = {
    "de": {"Automatik": "Automatik", "Laden aus Netz": "Laden aus Netz", "Entladen": "Entladen", "Aus": "Aus",
           "Nur beobachten": "Nur beobachten", "Nur erinnern": "Nur erinnern", "Aktiv": "Aktiv"},
    "en": {"Automatik": "Automatic", "Laden aus Netz": "Charge from grid", "Entladen": "Discharge", "Aus": "Off",
           "Nur beobachten": "Observe", "Nur erinnern": "Remind", "Aktiv": "Active"},
}
TEXTE = {
    "de": {"titel": "Alles zurücksetzen", "start": "Zurücksetzen gestartet · lief: {lief} · Stufen vorher: {stufen}",
           "fertig": "Zurückgesetzt", "nachgeholfen": "Zurückgesetzt · zusätzlich gestellt: {liste}",
           "fehlgeschlagen": "Nicht alles zurückgesetzt: {liste}. Bitte Wechselrichter und Automationen ansehen.",
           "notstrom": "Abgebrochen: Notstrom", "nichts": "nichts", "h_merker": "Merker {name} aus",
           "h_modus": "Steuermodus auf „auto“", "h_skript": "Skript {name}", "h_eig": "Eigenverbrauch auf Automatik",
           "bleibt": "{name} greift gerade ein – das bleibt so.",
           "stufe": "{name} {stufe}", "h_stufe": "Stufe von {name} auf „Aus“", "w_stufe": "Stufe von {name} noch „Aktiv“"},
    "en": {"titel": "Reset everything", "start": "Reset started · running: {lief} · stages before: {stufen}",
           "fertig": "Reset done", "nachgeholfen": "Reset done · also set: {liste}",
           "fehlgeschlagen": "Not everything reset: {liste}. Please check the inverter and automations.",
           "notstrom": "Cancelled: backup power", "nichts": "nothing", "h_merker": "marker {name} off",
           "h_modus": "storage control mode to “auto”", "h_skript": "script {name}",
           "bleibt": "{name} is intervening right now – that stays.",
           "h_eig": "self-consumption to automatic", "stufe": "{name} {stufe}", "h_stufe": "stage of {name} to “Off”",
           "w_stufe": "stage of {name} still “Active”"},
}


@dataclass
class Rollen:
    """Entitäten der Rollen (None = nicht eingerichtet). Kommen aus den Optionen bzw. den Vorgaben von 1.x."""

    modus: str | None = None
    halten: str | None = None
    handbetrieb: str | None = None
    vorher: str | None = None  # „Reserve vorher“ von Laden & Halten (≥ 5 = stellt noch zurück)
    st_merker: str | None = None  # Sperre beim Halten
    ls_merker: str | None = None  # Ladesperre
    ls_schalter: str | None = None  # Schalter „Laden sperren“ (eine Dauer-Einstellung)
    steuermodus: str | None = None
    trocken: bool = False  # Kostal/SMA, die nie schreiben: Am Wechselrichter kann keine Sperre stehen
    opt_auto: str = "auto"
    opt_erzwungen: tuple[str, ...] = ("charge_from_grid", "discharge_to_grid")
    opt_laden_sperren: str = "block_charging"
    opt_entladen_sperren: str = "block_discharging"
    opt_kalib: str = "discharge_limit"
    opt_spitzen: str = "discharge_limit"  # „Spitzen kappen ohne Web-Zugang“: Option zum Begrenzen; sperren wie Laden & Halten
    sm_merker: str | None = None  # … und ihr Text-Merker
    bremse: str | None = None  # Lade-Bremse greift ein
    eb_eingriff: str | None = None  # Entlade-Bremse greift ein
    vl_eingriff: str | None = None
    vl_merker: str | None = None
    kalib: str | None = None
    lh_werte: str | None = None  # Feineinstellungen von Laden & Halten
    zp_merker: str | None = None
    ws_merker: str | None = None
    ag_merker: str | None = None
    nz_merker: str | None = None
    lg_stufe: str | None = None
    lg_merker: str | None = None
    optimierung: str | None = None  # Eigenverbrauchs-Optimierung (auto/manual)
    preis_merker: str | None = None
    stufen: dict[str, str | None] = field(default_factory=dict)  # Schlüssel aus STUFEN → Helfer
    bleiben: dict[str, str | None] = field(default_factory=dict)  # Schlüssel aus BLEIBEN → Helfer
    backup: list[str] = field(default_factory=list)
    netzstatus: list[str] = field(default_factory=list)


Zustand = Callable[[str], "str | None"]  # Zustand einer Entität, None = gibt es nicht
Attribut = Callable[[str, str], Any]


def _an(z: Zustand, eid: str | None) -> bool:
    return bool(eid) and z(eid) == "on"


def merker(z: Zustand, eid: str | None) -> dict[str, Any]:
    """Text-Merker als Objekt (kein JSON oder keine Entität: leer)."""
    t = z(eid) if eid else None
    if not t or not t.startswith("{"):
        return {}
    try:
        m = json.loads(t)
    except ValueError:
        return {}
    return m if isinstance(m, dict) else {}


def ohne_e(z: Zustand, r: Rollen) -> str | None:
    """Feineinstellungen von Laden & Halten ohne „e“ (Entladesperre nur für den nächsten Start, 1.x B-206) – oder None, wenn
    keines darin steht."""
    m = merker(z, r.lh_werte)
    if "e" not in m:
        return None
    return json.dumps({k: v for k, v in m.items() if k != "e"}, ensure_ascii=False, separators=(",", ":"))


def _zahl(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def notstrom(z: Zustand, r: Rollen, alle: list[str]) -> tuple[bool, str]:
    """(Notstrom?, woher). Ohne eigene Listen sucht es wie die Karte nach ``binary_sensor.*backup_mode``; ohne Treffer
    „keine“ – dann sieht 2.0 Notstrom nicht (steht so im Ergebnis)."""
    if r.backup or r.netzstatus:
        an = any(z(e) == "on" for e in r.backup) or any(z(e) in NETZ_AUS for e in r.netzstatus)
        return an, "listen"
    treffer = sorted(e for e in alle if BACKUP_SUCHE.match(e))
    if not treffer:
        return False, "keine"
    return z(treffer[0]) == "on", treffer[0]


def zu_stellen(z: Zustand, a: Attribut, r: Rollen) -> list[tuple[str, str]]:
    """Stufen-Helfer auf „Aktiv“, die „Aus“ kennen: [(Schlüssel, Helfer)]."""
    aus = []
    for k in STUFEN:
        eid = r.stufen.get(k)
        if eid and z(eid) == AKTIV and AUS in (a(eid, "options") or []):
            aus.append((k, eid))
    return aus


def _netzziel(z: Zustand, r: Rollen) -> float:
    m = merker(z, r.nz_merker)
    return _zahl(m.get("w")) if m.get("s") in ("ok", "weg") else 0.0


def sm_steht(z: Zustand, r: Rollen) -> bool:
    """„Spitzen kappen ohne Web-Zugang“ sperrt oder begrenzt gerade. Der Merker bleibt nach dem Lösen noch bis zu 3,5 Minuten an;
    ist der Wechselrichter schon frei oder gehört die Einstellung jemand anderem (Laden & Halten sperrt, die Kalibrierhilfe begrenzt,
    ein Akku-Modus läuft), zählt er nicht. Ist der Steuermodus nicht lesbar, gilt der Merker."""
    if r.trocken or not r.steuermodus or merker(z, r.sm_merker).get("s") != "an":
        return False
    if r.modus and (z(r.modus) or "") not in (AUTOMATIK, *FEHLT):
        return False
    v = z(r.steuermodus) or ""
    if v == r.opt_spitzen:
        return not _an(z, r.kalib)
    if v == r.opt_entladen_sperren:
        return not _an(z, r.st_merker)
    return v in FEHLT


def sm_frei(z: Zustand, r: Rollen, jetzt: float) -> bool:
    """Ihr Merker steht noch auf „an“, und sicher ist: Am Wechselrichter steht nichts mehr von ihr, und kein Befehl ist unterwegs.
    Nur dann darf „Alles zurücksetzen“ ihn leeren."""
    m = merker(z, r.sm_merker)
    v = (z(r.steuermodus) if r.steuermodus else None) or ""
    return (m.get("s") == "an" and abs(jetzt - _zahl(m.get("t"))) >= SM_SICHER_S
            and v not in (*FEHLT, r.opt_spitzen, r.opt_entladen_sperren))


def nur_meldung(z: Zustand, r: Rollen) -> bool:
    """Das Vollladen hat schon aufgeräumt und wartet nur noch mit seiner Meldung auf das BMS (Text-Merker „w“, bis 3 min,
    ohne lesbaren Ladestand rund eine halbe Stunde) – kein Grund, mit „Alles zurücksetzen“ zu warten (1.x B-229)."""
    return not _an(z, r.vl_eingriff) and "w" in merker(z, r.vl_merker)


def laeuft(z: Zustand, r: Rollen) -> list[str]:
    """Was gerade läuft (Schlüssel wie in der Karte, dazu „preis“ für Netzladen nach Strompreis)."""
    halten = _an(z, r.halten)
    nz = _netzziel(z, r)
    lauf = {
        "charge": bool(r.modus) and z(r.modus) in MODI_LAUFEN,
        "hold": halten,
        "zp": halten and merker(z, r.zp_merker).get("s") == "an",
        "full": _an(z, r.vl_eingriff),
        "cal": _an(z, r.kalib),
        "winter": halten and bool(r.stufen.get("winter")) and merker(z, r.ws_merker).get("s") == "an",
        "balance": halten and bool(r.stufen.get("balance"))
        and merker(z, r.ag_merker).get("s") in ("laden", "senken", "fenster"),
        "feed_in": bool(r.stufen.get("feed_in")) and nz > 0,
        "peaks": bool(r.stufen.get("peaks")) and (nz < 0 or sm_steht(z, r)),
        "preis": merker(z, r.preis_merker).get("s") == "an",
    }
    lauf["eig"] = (bool(r.optimierung) and z(r.optimierung) == "manual"
                   and not lauf["feed_in"] and not lauf["peaks"])
    return [k for k, v in lauf.items() if v]


def sperre(z: Zustand, r: Rollen) -> bool:
    return _an(z, r.st_merker) or _an(z, r.ls_merker)


def lade_grenze_begrenzt(z: Zustand, r: Rollen) -> bool:
    return bool(r.lg_stufe) and z(r.lg_stufe) == AKTIV and merker(z, r.lg_merker).get("s") == "an"


def bremse_greift(z: Zustand, r: Rollen) -> bool:
    return _an(z, r.bremse) or _an(z, r.eb_eingriff)


def wr_weicht_ab(z: Zustand, r: Rollen) -> bool:
    """Speicher-Steuermodus nicht „auto“, ohne dass Lade-Bremse, Kalibrierhilfe, Lade-Grenze oder „Spitzen kappen ohne Web-Zugang“ es
    erklären (wie _rsInv ohne Steuerregister)."""
    v = z(r.steuermodus) if r.steuermodus else None
    return (bool(v) and v not in (r.opt_auto, "unavailable", "unknown") and not _an(z, r.bremse) and not _an(z, r.kalib)
            and not lade_grenze_begrenzt(z, r) and not sm_steht(z, r))


def sperrt(z: Zustand, a: Attribut, r: Rollen, opt: str) -> bool | None:
    """Steht der Wechselrichter noch auf dieser Option? Falsch nur, wenn es sicher ist; None = nicht zu sagen (nicht lesbar, oder
    die Option heißt dort anders)."""
    if r.trocken:
        return False
    v = (z(r.steuermodus) if r.steuermodus else None) or ""
    if v in FEHLT:
        return None
    if v == opt:
        return True
    return False if v == r.opt_auto or opt in (a(r.steuermodus, "options") or []) else None


def marken(z: Zustand, r: Rollen) -> list[tuple[str, str, str]]:
    """Merker, an denen eine Sperre oder Grenze am Wechselrichter hängt und die an sind: [(Helfer, Schlüssel, Option)]."""
    alle = ((r.kalib, "cal", r.opt_kalib), (r.ls_merker, "hold", r.opt_laden_sperren), (r.st_merker, "hold", r.opt_entladen_sperren))
    return [(eid, k, opt) for eid, k, opt in alle if eid and z(eid) == "on"]


def halten_sperrt(z: Zustand, a: Attribut, r: Rollen) -> bool:
    """Laden & Halten läuft, und an seinem Merker hängt eine Sperre, die nicht sicher weg ist: Es ist seine. Die Ladesperre der
    Automationen vor 1.79.0 setzt den Merker erst nach dem Sperren; darum zählt auch ihr Schalter „Laden sperren“ – ist der
    Steuermodus nicht eindeutig, nur, wenn nichts erzwungen lädt oder entlädt."""
    if not _an(z, r.halten):
        return False
    if any(k == "hold" and sperrt(z, a, r, opt) is not False for _, k, opt in marken(z, r)):
        return True
    x = sperrt(z, a, r, r.opt_laden_sperren) if _an(z, r.ls_schalter) else False
    return x is True or (x is None and z(r.steuermodus or "") not in r.opt_erzwungen)


@dataclass
class Stufe:
    """Eine Stufe, die auf „Aus“ gehen soll."""

    k: str
    eid: str
    seit: Any  # ``last_changed`` vor dem Umstellen; None = gerade nicht lesbar
    versuche: int = 1
    abgelehnt: float | None = None  # wann (monotone Uhr)


def offene_stufen(z: Zustand, seit: Callable[[str], Any], stufen: list[Stufe]) -> list[Stufe]:
    """Die Stufen, die seit dem Umstellen unverändert auf „Aktiv“ stehen (oder gerade nicht lesbar sind). Stand eine einmal anders,
    ist sie erledigt – stellt sie danach jemand auf „Aktiv“, bleibt sie so."""
    offene = []
    for s in stufen:
        if (z(s.eid) or "") in FEHLT:
            s.seit = None
        elif z(s.eid) != AKTIV or (s.seit is not None and seit(s.eid) != s.seit):
            continue
        else:
            s.seit = seit(s.eid)
        offene.append(s)
    return offene


STUFE_OFFEN = "stufe:"  # Vorsatz in den Listen des Ablaufs; ``schluessel`` nimmt ihn für die Karte weg


def schluessel(keys: list[str]) -> list[str]:
    """Für den Stand (Karte): Schlüssel der Funktionen, jeder einmal."""
    return list(dict.fromkeys(k.removeprefix(STUFE_OFFEN) for k in keys))


class Pausen:
    """Waren Akku-Modus („Automatik“) und Laden & Halten (aus) seit dem Start einmal ``PAUSE_S`` am Stück aus? Kürzer kann es der
    Nachläufer einer gerade beendeten Funktion sein. ``sehen`` bei jeder Änderung und in jedem Takt."""

    def __init__(self) -> None:
        self.lang: set[str] = set()
        self._seit: dict[str, float] = {}

    def sehen(self, z: Zustand, r: Rollen, jetzt: float) -> None:
        for k, eid, aus in (("charge", r.modus, AUTOMATIK), ("hold", r.halten, "off")):
            if eid and k in self._seit and jetzt - self._seit[k] >= PAUSE_S:
                self.lang.add(k)
            if eid and z(eid) == aus:
                self._seit.setdefault(k, jetzt)
            else:
                self._seit.pop(k, None)


def neu_begonnen(z: Zustand, r: Rollen, erledigt: Callable[[str], bool], pausen: Pausen, preis: bool = False) -> list[str]:
    """Was läuft, aber erst nach dem Start neu begonnen hat. Eine Funktion mit Stufe: Sie steht wieder auf „Aktiv“, nachdem sie anders
    stand (``erledigt(schlüssel)``). „Laden aus Netz“, „Entladen“ und Laden & Halten haben keine: neu, wenn so eine Funktion sie
    führt oder wenn sie seit dem Start lang genug aus waren. ``preis``: Netzladen nach Strompreis wurde wieder eingeschaltet."""
    lauf = laeuft(z, r)
    neu = [k for k in STUFEN if k in lauf and z(r.stufen.get(k) or "") == AKTIV and erledigt(k)]
    if preis and "preis" in lauf:
        neu.append("preis")
    fuehrt = any(k in (*UEBER_MODUS, "preis") for k in neu)
    return neu + [k for k in ("hold", "charge") if k in lauf and (fuehrt or k in pausen.lang)]


def zu_nennen(neu: list[str]) -> list[str]:
    """Davon nur das, was führt: der Zeitplan, nicht auch noch Laden & Halten und „Laden aus Netz“."""
    fuehrt = any(k in (*UEBER_MODUS, "preis") for k in neu)
    return [k for k in neu if not (k == "hold" and fuehrt) and not (k == "charge" and (fuehrt or "hold" in neu))]


def stellen_neue(z: Zustand, r: Rollen, neu: list[str]) -> bool:
    """Stellt etwas neu Begonnenes gerade selbst den Wechselrichter? Laden & Halten prüft ``halten_sperrt``."""
    return "charge" in neu or "cal" in neu or ("peaks" in neu and sm_steht(z, r))


def offen(z: Zustand, r: Rollen, a: Attribut | None = None, neu: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(F, I): F = Funktionen und Helfer, die noch aufräumen; I = Wechselrichter weicht ab. ``neu``: Was neu begonnen hat, zählt nicht."""
    neu = neu or []
    f: list[str] = []
    modus = z(r.modus) if r.modus else None
    if modus and modus not in (AUTOMATIK, "unavailable", "unknown") and "charge" not in neu:
        f.append("charge")
    lauf = laeuft(z, r)
    f += [k for k in lauf if k != "charge" and k not in neu]
    if "hold" not in lauf and sperre(z, r):
        f.append("lock")
    if "hold" not in lauf and r.vorher and _zahl(z(r.vorher)) >= 5:
        f.append("vorher")
    seins = "charge" in neu or ("hold" in neu and a is not None and halten_sperrt(z, a, r))
    return f, (["inv"] if wr_weicht_ab(z, r) and not seins else [])


def wert(w: str | None, sprache: str) -> str:
    """Akku-Modus oder Stufe, wie sie in der Sprache heißt; was die Tabelle nicht kennt, bleibt, wie es ist."""
    return texte(WERTE, __name__, sprache).get(w, w or "")


def name(k: str, sprache: str, modus: str | None = None) -> str:
    if k.startswith(STUFE_OFFEN):
        return texte(TEXTE, __name__, sprache)["w_stufe"].format(name=name(k.removeprefix(STUFE_OFFEN), sprache))
    n = texte(NAMEN, __name__, sprache)
    return n[k].format(modus=wert(modus, sprache)) if k in n else k


def liste(keys: list[str], sprache: str, modus: str | None = None) -> str:
    return ", ".join(name(k, sprache, modus) for k in keys) or texte(TEXTE, __name__, sprache)["nichts"]


@dataclass
class Stand:
    """Fortschritt eines Ablaufs (Attribute des Knopfs, Antwort des WebSocket-Befehls)."""

    phase: str = "bereit"  # bereit, laeuft, fertig, nachgeholfen, fehlgeschlagen, notstrom
    start: str | None = None
    ende: str | None = None
    lief: list[str] = field(default_factory=list)
    gestellt: list[str] = field(default_factory=list)  # umgestellte Stufen (Schlüssel)
    offen: list[str] = field(default_factory=list)
    nachgeholfen: list[str] = field(default_factory=list)
    neu: list[str] = field(default_factory=list)  # hat nach dem Start neu begonnen und bleibt (Schlüssel, 1.x B-257)
    notstrom_quelle: str | None = None

    def als_dict(self) -> dict[str, Any]:
        return {"phase": self.phase, "start": self.start, "ende": self.ende, "lief": list(self.lief),
                "gestellt": list(self.gestellt), "offen": list(self.offen), "nachgeholfen": list(self.nachgeholfen), "neu": list(self.neu),
                "notstrom_quelle": self.notstrom_quelle}


def entscheiden(t: float, t0: float, ruhe_seit: float | None, karenz: float, hilfe_t: float | None,
                f: list[str], i: list[str], beschaeftigt: bool, eben: bool = False) -> str:
    """Ein Schritt der Endkontrolle (wie _rsStep): „fertig“, „warten“, „nachhelfen“ oder „fehlgeschlagen“.

    ``ruhe_seit``: seit wann nichts mehr läuft (F leer, niemand beschäftigt), sonst None. ``hilfe_t``: wann nachgeholfen
    wurde (None = noch nicht). ``eben``: Gerade ging noch ein Merker aus – vor „fehlgeschlagen“ noch einmal ansehen."""
    alles = f + i
    if not alles and not beschaeftigt:
        return "fertig"
    if hilfe_t is None:
        if alles and (t - t0 >= MAX_S or (ruhe_seit is not None and t - ruhe_seit >= karenz)):
            return "nachhelfen"
        return "warten"
    if alles and t - hilfe_t >= NACH_HILFE_S and not eben:
        return "fehlgeschlagen"
    return "warten"
