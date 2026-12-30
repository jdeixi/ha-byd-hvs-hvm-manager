"""Vollladen-Wächter ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_vollladen(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``ed19f79``
(Paket 1.79.4). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch
dieselben Szenarien und vergleicht alles, was geschrieben, gemeldet und ins Logbuch geschrieben wird (S-1).

Merkt sich, wann der Ladestand des BMS zuletzt voll war. Ist das länger her als eingestellt, dann zur Prüfzeit: Stufe
„Nur erinnern“ → Meldung; Stufe „Aktiv“ → über die Akku-Steuerung aus dem Netz auf 100 % laden (Ziel, Leistung und
Höchstdauer vorher merken, danach zurückstellen). Zellschutz: über der Bremsspannung auf die Endleistung senken (nicht,
wenn „Sanftes Netzladen“ aktiv ist), über der Abbruchspannung beenden. Vorankündigung einige Stunden vorher;
„Nächste Ladung aussetzen“ (Helfer) verschiebt. Räumt Laden & Halten zur Prüfzeit noch auf, wartet der Wächter bis zu
5 Minuten auf dessen Ende (1.x B-189, Z-142). Zeigt der Wechselrichter 100 % früher als das BMS, wartet die Meldung am
Ende bis zu 3 Minuten auf dessen 100 % (1.x B-164); unterbricht das ein Neustart, kommt sie danach (1.x B-229). Ist der
Ladestand am Ende nicht lesbar, wartet sie ebenso; nach etwa einer halben Stunde kommt sie ohne ihn (1.x B-233). Läuft zur
Zeit der Vorankündigung noch Laden & Halten oder „Laden aus Netz“, kommt sie mit Vorbehalt (1.x B-194).

**Nichts bleibt verstellt** (1.x B-246, B-264): Gestartet wird nur, wenn Ziel, Leistung und Höchstdauer lesbar sind und sich merken lassen.
Klappt der Start nicht oder ist am Ende ein Helfer nicht lesbar, holt der Takt das Zurückstellen nach, höchstens 12 Stunden lang („r“ im
Merker). Zurückgestellt wird nur, was noch auf einem Wert des Wächters steht. Der Zellschutz greift auch, wenn die höchste Zelle schon vor dem
Laden über der Schwelle lag; gesenkt wird dabei nur einmal („q“ im Merker). Ein beschädigter Merker gilt als leer.

**Bewusst anders als der Blueprint (Z-174):** „Beendet bei … %“ nennt als Grund eine Unterbrechung statt eines Neustarts (in 2.0
genügt dafür ein Wechsel der Stufe). Und hat die alte Automation inzwischen selbst gemeldet, sagt 2.0 nichts mehr
(``tests/test_vollladen_nachgeholt.py``).

**Zwei Stufen:** Die Stufe des Wächters ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
erinnern``, ``Aktiv``). Die Stufe der Integration sagt nur, wer ausführt (Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: queued, max: 10):** Die Variablen des Blueprints gelten ab dem Auslösen (Schnappschuss), die
Variablen am Anfang der Aktionen ab dem Start des Laufs; ``states(…)`` in den Schritten und ``now()`` lesen den Stand von
dann.

Knöpfe und Link der Push-Meldung (``knoepfe``, ``url``, ab Baustein 5) gehen mit der Meldung an den Treiber; er hängt sie
an, wenn die Meldung an die Companion-App geht. „Heute nicht“ in der Vorankündigung führt der Ablauf „Knöpfe in
Meldungen“ aus (knoepfe_kern.py).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import (
    SICHERN,
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufVorlage,
    AufZustand,
    Lauf,
    Logbuch,
    Meldung,
    Pause,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    runden,
    zahl,
    zeit_text,
)
from . import vollladen_wr_kern as VW
from .knoepfe_kern import adresse, knopf_link, knopf_voll
from .laden_halten_kern import WERTE_MUSTER
from .sprachen import helferwert, logsprache, texte

AUTOMATIK, LADEN = "Automatik", "Laden aus Netz"  # Optionen des Akku-Modus (Helfer von 1.x, auch englisch)
AKTIV, ERINNERN = "Aktiv", "Nur erinnern"  # Werte des Helfers „Stufe Vollladen“ (auch englisch)
KNOPF = "knopf"  # nur 2.0 (Z-218): „Vollladen jetzt starten (dabeibleiben)“, kein Auslöser des Blueprints
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „zuletzt voll“ genau 00:00:00 = noch nicht bekannt

TEXTE = {
    "de": {
        "log": "Akku Vollladen",
        "gesenkt": "höchste Zelle {v} V – Ladeleistung auf {p} W gesenkt",
        "beendet": "beendet: höchste Zelle {v} V über {g} V",
        "t_ende": "Akku – Vollladen beendet",
        "ende_voll": "Der Akku ist voll ({soc} %). Der Ladestand des BMS ist jetzt am genauesten.",
        "ende_voll_ohne": "Der Akku ist voll. Der Ladestand des BMS ist jetzt am genauesten.",
        "ende_nicht": "Beendet ohne 100 % (Ladestand {soc} %, höchste Zelle {v} V). Neuer Versuch frühestens in {n}.",
        "ende_nicht_ohne": "Beendet ohne 100 % (Ladestand {soc} %). Neuer Versuch frühestens in {n}.",
        "ende_war": "Der Akku war voll. Der Ladestand des BMS ist damit wieder am genauesten.",
        "ende_offen": "Beendet bei {soc} % (höchste Zelle {v}). Ob das BMS danach noch 100 % gemeldet hat, ist nicht bekannt: Das "
                      "Warten darauf wurde unterbrochen, etwa durch einen Neustart. Neuer Versuch frühestens in {n}.",
        "ende_offen_ohne": "Beendet bei {soc} %. Ob das BMS danach noch 100 % gemeldet hat, ist nicht bekannt: Das Warten darauf "
                           "wurde unterbrochen, etwa durch einen Neustart. Neuer Versuch frühestens in {n}.",
        "ende_unlesbar": "Beendet. Der Ladestand des BMS ist nicht lesbar, deshalb ist nicht bekannt, ob der Akku voll wurde. "
                         "Neuer Versuch frühestens in {n}.",
        "ende_spaeter": "Beendet. Der Ladestand des BMS war dabei nicht lesbar, jetzt sind es {soc} %. Ob es dazwischen 100 % "
                        "gemeldet hat, ist nicht bekannt. Neuer Versuch frühestens in {n}.",
        "ende_rest": " Ziel, Leistung und Höchstdauer der Akku-Steuerung sind wieder wie vorher.",
        "ende_pruefen": " Bitte Ziel, Leistung und Höchstdauer der Akku-Steuerung prüfen: Die Werte von vorher sind nicht bekannt.",
        "noch_offen": " Noch nicht zurückgestellt: {was}. Das wird alle 10 Minuten versucht, höchstens 12 Stunden lang.",
        "was_z": "Ziel", "was_p": "Leistung", "was_d": "Höchstdauer",
        "nicht_zurueck": "Achtung: nicht zurückgestellt: {was} – bitte von Hand einstellen",
        "nachgeholt": "Ziel, Leistung und Höchstdauer der Akku-Steuerung nachträglich zurückgestellt",
        "t_vorschau": "Akku – Vollladen um {uhr}",
        "vorschau": "Der Akku war seit {tage} nicht voll. Um {uhr} lädt er aus dem Netz auf 100 %{kwh}{sofern}. Wenn bis "
                    "dahin genug Sonne kommt: in der Akku-Steuerung „Nächste Ladung aussetzen“.",
        "vorschau_kwh": " – etwa {kwh} kWh",
        "sofern_halten": ", sofern Laden & Halten bis dahin beendet ist",
        "sofern_netz": ", sofern „Laden aus Netz“ bis dahin beendet ist",
        "ausgesetzt": "fällig (seit {tage} nicht voll), ausgesetzt bis {bis}",
        "ausgesetzt_fmt": "%d.%m. %H:%M",
        "t_erinnern": "Akku – bitte einmal voll laden",
        "erinnern": "Der Akku war seit {tage} nicht voll (eingestellt: {alle}). Einmal auf 100 % laden – dann "
                    "stimmt der Ladestand des BMS wieder am besten. Das geht mit der Akku-Steuerung („Laden aus Netz“, Ziel "
                    "100 %) oder automatisch mit der Stufe „Aktiv“.",
        "erinnern_ohne": "Der Akku war seit {tage} nicht voll (eingestellt: {alle}). Einmal auf 100 % laden – dann "
                         "stimmt der Ladestand des BMS wieder am besten. Der BYD HVS/HVM Manager kann deinen "
                         "Wechselrichter noch nicht steuern: Voll wird der Akku nur durch die Sonne oder durch eine "
                         "Funktion des Wechselrichters.",
        "erinnern_wr": "Der Akku war seit {tage} nicht voll (eingestellt: {alle}). Einmal auf 100 % laden – dann stimmt der "
                       "Ladestand des BMS wieder am besten. Das geht mit dem Knopf „Vollladen jetzt starten (dabeibleiben)“ oder "
                       "nach dem ersten Lauf automatisch mit der Stufe „Aktiv“.",
        "erinnern_grund": "Der Akku war seit {tage} nicht voll (eingestellt: {alle}). Einmal auf 100 % laden – dann stimmt der "
                          "Ladestand des BMS wieder am besten. Von selbst lädt 2.0 ihn heute nicht: {gruende}",
        "nicht": "fällig (seit {tage} nicht voll), heute nicht gestartet: {grund}",
        "nicht_hand": "nicht gestartet: {grund}",
        "g_stufe": "Stufe „{stufe}“",
        "g_laeuft": "läuft schon",
        "g_modus": "Akku-Modus „{modus}“",
        "g_halten": "Laden & Halten läuft",
        "g_voll": "Akku ist gerade voll",
        "g_versuch": "letzter Versuch vor weniger als {n}",
        "t_fehler": "Akku – Vollladen nicht gestartet",
        "fehler": "Ziel, Leistung oder Höchstdauer der Akku-Steuerung ließen sich nicht einstellen – nichts gestartet.{zurueck} "
                  "Neuer Versuch frühestens in {n}.",
        "fehler_wieder": " Die drei Werte sind wieder wie vorher.",
        "fehler_lesen": "Ziel, Leistung oder Höchstdauer der Akku-Steuerung sind nicht lesbar – nichts gestartet. Neuer Versuch frühestens "
                        "in {n}.",
        "fehler_merken": "Ziel, Leistung und Höchstdauer der Akku-Steuerung lassen sich nicht merken – nichts gestartet. Dafür muss der "
                         "Helfer {helfer} (mindestens 100 Zeichen) vorhanden sein.",
        "t_start": "Akku – Vollladen",
        "start": "Der Akku war seit {tage} nicht voll. Lädt jetzt aus dem Netz auf 100 % – {kwh}mit {p} W, höchstens "
                 "{d} h. {ende}",
        "start_hand": "Lädt jetzt aus dem Netz auf 100 % – {kwh}mit {p} W, höchstens {d} h. {ende} Bleib dabei, bis der Akku voll "
                      "ist. „Jetzt beenden“ in der Karte hört sofort auf.",
        "start_kwh": "etwa {kwh} kWh, ",
        "start_sanft": "Gegen Ende senkt „Sanftes Netzladen“ die Leistung.",
        "start_end": "Nur noch {p} W, sobald die Spannung der höchsten Zelle hoch steigt.",
        "tag": "{n} Tag", "tage": "{n} Tagen", "jeden": "jeden Tag", "alle": "alle {n} Tage",
    },
    "en": {
        "log": "Battery full charge",
        "gesenkt": "highest cell {v} V – charging power lowered to {p} W",
        "beendet": "ended: highest cell {v} V above {g} V",
        "t_ende": "Battery – full charge ended",
        "ende_voll": "The battery is full ({soc} %). The state of charge of the BMS is now at its most accurate.",
        "ende_voll_ohne": "The battery is full. The state of charge of the BMS is now at its most accurate.",
        "ende_nicht": "Ended without reaching 100 % (state of charge {soc} %, highest cell {v} V). New attempt in {n} at the "
                      "earliest.",
        "ende_nicht_ohne": "Ended without reaching 100 % (state of charge {soc} %). New attempt in {n} at the earliest.",
        "ende_war": "The battery was full. The state of charge of the BMS is therefore at its most accurate again.",
        "ende_offen": "Ended at {soc} % (highest cell {v}). It is not known whether the BMS went on to report 100 %: waiting for it "
                      "was interrupted, for example by a restart. New attempt in {n} at the earliest.",
        "ende_offen_ohne": "Ended at {soc} %. It is not known whether the BMS went on to report 100 %: waiting for it was "
                           "interrupted, for example by a restart. New attempt in {n} at the earliest.",
        "ende_unlesbar": "Ended. The state of charge of the BMS cannot be read, so it is not known whether the battery became "
                         "full. New attempt in {n} at the earliest.",
        "ende_spaeter": "Ended. The state of charge of the BMS could not be read at that moment; now it is {soc} %. Whether it "
                        "reported 100 % in between is not known. New attempt in {n} at the earliest.",
        "ende_rest": " Target, power and maximum duration of the battery control are back to what they were.",
        "ende_pruefen": " Please check target, power and maximum duration of the battery control: the previous values are not known.",
        "noch_offen": " Not restored yet: {was}. This is tried again every 10 minutes, for 12 hours at most.",
        "was_z": "target", "was_p": "power", "was_d": "maximum duration",
        "nicht_zurueck": "Warning: not restored: {was} – please set by hand",
        "nachgeholt": "Target, power and maximum duration of the battery control restored afterwards",
        "t_vorschau": "Battery – full charge at {uhr}",
        "vorschau": "The battery has not been full for {tage}. At {uhr} it charges from the grid to 100 %{kwh}{sofern}. "
                    "If enough sun is coming until then: “Skip next charge” in the battery control card.",
        "vorschau_kwh": " – about {kwh} kWh",
        "sofern_halten": ", provided charge & hold has ended by then",
        "sofern_netz": ", provided “Charge from grid” has ended by then",
        "ausgesetzt": "due (not full for {tage}), skipped until {bis}",
        "ausgesetzt_fmt": "%d %b %H:%M",
        "t_erinnern": "Battery – please charge it fully once",
        "erinnern": "The battery has not been full for {tage} (set: {alle}). Charge it to 100 % once – then the "
                    "state of charge of the BMS is at its most accurate again. You can do this with the battery control "
                    "(“Charge from grid”, target 100 %) or automatically with the stage “Active”.",
        "erinnern_ohne": "The battery has not been full for {tage} (set: {alle}). Charge it to 100 % once – then the "
                         "state of charge of the BMS is at its most accurate again. BYD HVS/HVM Manager cannot control "
                         "your inverter yet: only the sun or a function of the inverter fills the battery.",
        "erinnern_wr": "The battery has not been full for {tage} (set: {alle}). Charge it to 100 % once – then the state of "
                       "charge of the BMS is at its most accurate again. Use the button “Start full charge now (stay with it)”, or "
                       "after the first run the stage “Active” does it by itself.",
        "erinnern_grund": "The battery has not been full for {tage} (set: {alle}). Charge it to 100 % once – then the state of "
                          "charge of the BMS is at its most accurate again. 2.0 does not charge it by itself today: {gruende}",
        "nicht": "due (not full for {tage}), not started today: {grund}",
        "nicht_hand": "not started: {grund}",
        "g_stufe": "stage “{stufe}”",
        "g_laeuft": "already running",
        "g_modus": "battery mode “{modus}”",
        "g_halten": "charge & hold is running",
        "g_voll": "the battery is full right now",
        "g_versuch": "last attempt less than {n} ago",
        "t_fehler": "Battery – full charge not started",
        "fehler": "Target, power or maximum duration of the battery control could not be changed – nothing started.{zurueck} New "
                  "attempt in {n} at the earliest.",
        "fehler_wieder": " The three values are back to what they were.",
        "fehler_lesen": "Target, power or maximum duration of the battery control cannot be read – nothing started. New attempt in {n} at "
                        "the earliest.",
        "fehler_merken": "Target, power and maximum duration of the battery control cannot be stored – nothing started. The helper "
                         "{helfer} (at least 100 characters) must exist for this.",
        "t_start": "Battery – full charge",
        "start": "The battery has not been full for {tage}. Now charging from the grid to 100 % – {kwh}with {p} W, at most "
                 "{d} h. {ende}",
        "start_hand": "Now charging from the grid to 100 % – {kwh}with {p} W, at most {d} h. {ende} Stay with it until the "
                      "battery is full. “Stop now” in the card stops it at once.",
        "start_kwh": "about {kwh} kWh, ",
        "start_sanft": "Towards the end “Gentle grid charging” lowers the power.",
        "start_end": "Only {p} W once the voltage of the highest cell gets high.",
        "tag": "{n} day", "tage": "{n} days", "jeden": "every day", "alle": "every {n} days",
    },
}


@dataclass(frozen=True)
class VollladenRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    stufe: str  # Helfer „Stufe Vollladen“ (Aus / Nur erinnern / Aktiv)
    tage: str  # „spätestens alle … Tage voll“
    zuletzt: str  # input_datetime „zuletzt voll“ (schreibt der Wächter)
    eingriff: str  # Merker „Vollladen Eingriff“
    merker: str  # Text-Helfer „Vollladen“ (Werte vor dem Laden, letzter Versuch)
    modus: str  # Akku-Modus der Steuerung
    ziel: str  # Ziel-Ladestand der Steuerung
    leistung: str  # Ladeleistung der Steuerung
    dauer: str  # Höchstdauer der Steuerung
    soc: str  # Ladestand des BMS
    zelle_max: str  # höchste Zellspannung
    sanft: str | None = None  # Stufe „Sanftes Netzladen“
    halten: str | None = None  # Schalter „Laden & Halten“
    halten_vorher: str | None = None  # von Laden & Halten gemerkte Notstromreserve (ab 5 = noch zurückzustellen)
    halten_sperre: str | None = None  # Merker „hält über Entladesperre“ von Laden & Halten
    werte: str | None = None  # Feineinstellungen der Karte (JSON)
    aussetzen: str | None = None  # input_datetime „Vollladen aussetzen bis“


@dataclass(frozen=True)
class VollladenEinstellungen:
    voll_soc: Any = 99.5  # voll ab Ladestand über (%)
    kapazitaet: Any = 12.8  # nur für die Meldung (kWh)
    pruefzeit: str = "01:00:00"
    ladeleistung: Any = 1500  # W
    end_spannung: Any = 3.45  # ab dieser höchsten Zelle Endleistung (V)
    endleistung: Any = 500  # W
    abbruch: Any = 3.7  # V
    hoechstdauer: Any = 10  # h
    neuer_versuch: Any = 3  # Tage
    ankuendigen: Any = 3  # Stunden vor der Prüfzeit (0 = nie)
    sprache: str = "de"
    link: str = ""  # Seite mit der Akku-Steuerungs-Karte für die Meldung (z. B. /lovelace/steuerung), leer = ohne
    # nur 2.0 (Z-132): Kostal, SMA, Sungrow – 2.0 schreibt nichts an den Wechselrichter, es lüde also niemand. „Aktiv“ erinnert dann nur
    ohne_steuerung: bool = False


@dataclass(frozen=True)
class Schnappschuss:
    """Die Variablen des Blueprints beim Auslösen (Eingaben, von den Feineinstellungen der Karte überschrieben)."""

    check_time: str
    charge_power: Any
    taper_voltage: Any
    taper_power: Any
    cutoff_voltage: Any
    max_hours: Any
    retry_days: Any


@dataclass(frozen=True)
class _Zurueck:
    """Was der Wächter zum Laden verstellt hat. Zurückgestellt wird nur, was noch auf einem seiner Werte steht."""

    k: str  # Schlüssel im Merker: z Ziel, p Leistung, d Höchstdauer
    ent: str
    v: float  # Wert von vorher
    eigene: tuple  # Werte des Wächters


def _zahlwert(v: Any) -> bool:
    """``(v is number and v is not boolean) or (v is string and v | is_number)``"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v))


def _grenze(v: Any, lo: Any, hi: Any, sonst: Any) -> Any:
    """``([[v | float, lo] | max, hi] | min) if v eine Zahl ist else sonst``"""
    return min([max([float(v), lo]), hi]) if _zahlwert(v) else sonst


def neuer_versuch(werte: Any, sonst: Any = 3) -> Any:
    """„Neuer Versuch“ in Tagen, gelesen wie hier im Wächter: Feinwert n der Karte (1–14), sonst ``sonst``.

    1.x 1.71.1 (B-156): Zeitplan, Winter-Schonung, Ausgleichs-Halten (und 2.0: Netzladen nach Strompreis) rechnen damit."""
    return _grenze(werte.get("n") if isinstance(werte, dict) else None, 1, 14, sonst)


def gesperrt_zur(c: float, versuch_ts: float, last_ts: float, tage: Any) -> bool:
    """Sperre „Neuer Versuch“ zur Prüfzeit ``c``: der letzte Versuch wurde nicht voll und ist noch keine ``tage`` her."""
    return versuch_ts > 0 and last_ts < versuch_ts - 60 and c - versuch_ts < zahl(tage, 3) * 86400


def _vorlage(v: Any) -> Any:
    """Ein Wert, der durch ``"{{ … }}"`` geht: Zahlen, Wahrheitswerte und None bleiben, Text wird gelesen wie in HA."""
    import ast  # noqa: PLC0415

    if v is None or isinstance(v, (bool, int, float)):
        return v
    s = str(v).strip()
    try:
        x = ast.literal_eval(s)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return {"True": True, "False": False, "None": None}.get(s, s)
    return x if x is None or isinstance(x, (bool, int, float)) else s


def _json(v: Any) -> str:
    """Filter ``to_json`` von HA (orjson: ohne Leerzeichen)."""
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class Vollladen:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: VollladenRollen, einstellungen: VollladenEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or VollladenEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        # Link und Knöpfe der Meldungen: öffnen die Seite (Vollladen aufgeklappt); die Vorankündigung bekommt dazu „Heute nicht“
        self.url = adresse(self.e.link, "full")
        self.knoepfe = knopf_link(self.url, self.e.sprache)
        # nur 2.0 (Z-218), gesetzt mit dem eigenen Kostal/SMA: Was spricht dagegen, dass der Wächter ab diesem Zeitpunkt selbst lädt?
        # (Codes aus vollladen_wr_kern, leer = nichts) – und mit welcher Leistung (W) höchstens?
        self.hindernisse: Callable[[Welt, datetime], list[str]] | None = None
        self.hoechstens_w: Callable[[], float | None] = lambda: None

    def _meldung(self, anlass: str, bau: Callable[[Any], tuple[str, str]], knoepfe: tuple | None = None) -> Meldung:
        """``bau`` macht aus einer Tabelle Titel und Text: einmal in der ganzen Sprache, einmal fürs Logbuch."""
        return Meldung(anlass, *bau(self.t), self.knoepfe if knoepfe is None else knoepfe, self.url, log=bau(self.tl))

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        return [
            AufVorlage("pruefen", self._pruefen, 0, minuetlich=True),
            AufVorlage("ankuendigen", self._ankuendigen, 0, minuetlich=True),
            AufVorlage("voll", self._voll, 120),  # numeric_state: über „voll ab“, 2 min
            AufVorlage("zelle", self._zelle, 60),
            AufVorlage("grenze", self._grenze, 60),
            AufZustand("begonnen", (self.r.eingriff,), nach="on", dauer=60),  # Liegt die höchste Zelle da schon über einer Schwelle? (B-264)
            AufZustand("modus", (self.r.modus,), nicht_nach=("unavailable", "unknown")),
            AufStart("start"),
            AufTakt("takt", 10),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.stufe, r.tage, r.zuletzt, r.eingriff, r.merker, r.modus, r.ziel, r.leistung, r.dauer, r.soc, r.zelle_max,
               r.sanft, r.halten, r.halten_vorher, r.halten_sperre, r.werte, r.aussetzen]
        return [e for e in ids if e]

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def _uhr(self, w: Welt) -> str:
        """Prüfzeit „HH:MM“: Feineinstellung „u“ der Karte, sonst die Eingabe."""
        v = self._werte(w).get("u")
        return v if isinstance(v, str) and UHR.match(v) else str(self.e.pruefzeit)[:5]

    def _pruefen(self, w: Welt) -> bool:
        return w.jetzt().strftime("%H:%M") == self._uhr(w)

    def _ankuendigen(self, w: Welt) -> bool:
        a = zahl(self.e.ankuendigen, 0)
        c = self._uhr(w)
        m = (ganz(c[:2]) * 60 + ganz(c[3:5]) - runden(a * 60)) % 1440
        return a > 0 and w.jetzt().strftime("%H:%M") == "%02d:%02d" % (m // 60, m % 60)

    def _voll(self, w: Welt) -> bool:
        x = zahl(w.zustand(self.r.soc))
        return x is not None and x > float(self.e.voll_soc)

    def _zelle_ueber(self, w: Welt, schluessel: str, lo: float, hi: float, sonst: Any) -> bool:
        g = _grenze(self._werte(w).get(schluessel), lo, hi, None)
        g = float(sonst) if g is None else g
        s = w.zustand(self.r.zelle_max)
        return ist_zahl(s) and float(s) > g

    def _zelle(self, w: Welt) -> bool:
        return self._zelle_ueber(w, "w", 3.35, 3.6, self.e.end_spannung)

    def _grenze(self, w: Welt) -> bool:
        return self._zelle_ueber(w, "v", 3.5, 3.75, self.e.abbruch)

    # ---- Schnappschuss beim Auslösen (die Variablen des Blueprints) -------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser:
        e, werte = self.e, self._werte(w)
        u = werte.get("u")
        return replace(a, daten=Schnappschuss(
            check_time=u + ":00" if isinstance(u, str) and UHR.match(u) else e.pruefzeit,
            charge_power=_grenze(werte.get("p"), 300, 12800, e.ladeleistung),
            taper_voltage=_grenze(werte.get("w"), 3.35, 3.6, e.end_spannung),
            taper_power=_grenze(werte.get("q"), 100, 5000, e.endleistung),
            cutoff_voltage=_grenze(werte.get("v"), 3.5, 3.75, e.abbruch),
            max_hours=_grenze(werte.get("h"), 1, 12, e.hoechstdauer),
            retry_days=_grenze(werte.get("n"), 1, 14, e.neuer_versuch)))

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _an(self, w: Welt, ent: str | None, wert: str) -> bool:
        return bool(ent) and w.zustand(ent) == wert

    def _pruef_ts(self, w: Welt, check_time: str) -> float:
        """Nächste Prüfzeit (heute oder morgen) – ``today_at(check_time)``."""
        j = w.jetzt()
        heute = datetime.combine(j.date(), dtime.fromisoformat(check_time), j.tzinfo)
        c = heute.timestamp()
        return c if c > j.timestamp() else (heute + timedelta(days=1)).timestamp()

    @staticmethod
    def _tage(t: Any, n: Any) -> str:
        """„1 Tag“ / „n Tagen“ (wie im Blueprint ab 1.x 1.70.0)."""
        return (t["tag"] if n == 1 else t["tage"]).format(n=n)

    def _kwh(self, soc: float) -> float:
        return round((100 - soc) / 100 * float(self.e.kapazitaet), 1)

    def _stufe(self, w: Welt, ab_ts: float | None = None) -> str:
        """Stufe des Helfers; ohne steuerbaren Wechselrichter erinnert „Aktiv“ nur (Z-132), am eigenen Kostal oder SMA auch, solange
        etwas dagegen spricht (Z-218). ``ab_ts``: dann begänne das Laden, sonst jetzt."""
        s = w.zustand(self.r.stufe)
        return ERINNERN if self.e.ohne_steuerung and s == AKTIV and self._dagegen(w, ab_ts) else s

    def _dagegen(self, w: Welt, ab_ts: float | None = None) -> list[str]:
        if self.hindernisse is None:
            return ["ohne"]
        return self.hindernisse(w, w.jetzt() if ab_ts is None else datetime.fromtimestamp(ab_ts, w.jetzt().tzinfo))

    def _nur_zelle_fehlt(self, w: Welt) -> bool:
        return self.e.ohne_steuerung and w.zustand(self.r.stufe) == AKTIV and self._dagegen(w) == ["zelle"]

    def _erinnerung(self, w: Welt, t: Any, tage: str, alle: str) -> str:
        """Am Kostal oder SMA sagt die Erinnerung auch, warum 2.0 nicht selbst lädt: mit der Stufe „Aktiv“, oder wenn das Häkchen
        dafür fehlt."""
        codes = self._dagegen(w) if self.e.ohne_steuerung else []
        if not self.e.ohne_steuerung or "ohne" in codes:
            return t["erinnern_ohne" if codes else "erinnern"].format(tage=tage, alle=alle)
        if not codes or (w.zustand(self.r.stufe) != AKTIV and "haekchen" not in codes):
            return t["erinnern_wr"].format(tage=tage, alle=alle)
        sp = self.e.sprache if t is self.t else logsprache(self.e.sprache)
        return t["erinnern_grund"].format(tage=tage, alle=alle, gruende=" ".join(VW.text(f"hindernis_{c}", sp) for c in codes))

    def _halten_raeumt(self, w: Welt) -> bool:
        """Laden & Halten ist an oder hat noch etwas zurückzustellen (Notstromreserve, Entladesperre)."""
        r = self.r
        return (self._an(w, r.halten, "on") or zahl(w.zustand(r.halten_vorher), 0) >= 5
                or self._an(w, r.halten_sperre, "on"))

    def knopf_dagegen(self, w: Welt) -> list[str]:
        """Was außer den ``hindernisse`` gegen „Vollladen jetzt starten“ spricht (Codes aus vollladen_wr_kern)."""
        r = self.r
        if self._an(w, r.eingriff, "on") or "w" in self._memo(w, r.merker):  # „w“: Die Meldung vom letzten Mal steht noch aus
            return ["laeuft"]
        return [*(["modus"] if w.zustand(r.modus) != AUTOMATIK else []), *(["halten"] if self._halten_raeumt(w) else [])]

    @staticmethod
    def _seit(w: Welt, ent: str) -> float:
        """``(now() - e.last_changed).total_seconds()``; ohne Entität unendlich (dort genügt ``expand(…) | count == 0``)."""
        g = w.geaendert(ent)
        return (w.jetzt() - g).total_seconds() if g is not None else float("inf")

    def _endleistung(self, w: Welt, s: Schnappschuss) -> Any:
        return max([s.taper_power, zahl(w.attribut(self.r.leistung, "min"), 0)])

    @staticmethod
    def _memo(w: Welt, ent: str) -> dict:
        """Der Merker; ein beschädigter gilt als leer, sonst fiele jeder Lauf aus, auch der Zellschutz. Bis 1.79.3 stand für eine nicht
        lesbare Zelle ein „–“ darin."""
        roh = w.zustand(ent).replace("–", "")
        return json.loads(roh) if WERTE_MUSTER.match(roh) else {}

    def _gemerkt(self, w: Welt, s: Schnappschuss, memo: dict) -> list[_Zurueck]:
        """Die gemerkten Werte. „v“ auf die Grenzen des Helfers begrenzt: Ein Wert außerhalb bricht den ganzen Lauf ab (auch mit
        ``weiter``), dann bliebe der Eingriff für immer stehen (1.x B-264)."""
        r = self.r
        ps, ds = zahl(memo["ps"]) if "ps" in memo else float(s.charge_power), zahl(memo["ds"]) if "ds" in memo else float(s.max_hours)
        aus = []
        for k, ent, eigene in (("z", r.ziel, (100.0,)),
                               ("p", r.leistung, (ps, float(s.charge_power), float(s.taper_power), float(self._endleistung(w, s)))),
                               ("d", r.dauer, (ds, float(s.max_hours)))):
            if isinstance(memo.get(k), (int, float)):
                v = float(memo[k])
                v = max([min([v, zahl(w.attribut(ent, "max"), v)]), zahl(w.attribut(ent, "min"), v)])
                aus.append(_Zurueck(k, ent, v, eigene))
        return aus

    @staticmethod
    def _steht_noch(w: Welt, x: _Zurueck) -> bool:
        return zahl(w.zustand(x.ent), -1) in x.eigene

    def _zurueckstellen(self, w: Welt, liste: list[_Zurueck]) -> Lauf:
        for x in liste:
            if self._steht_noch(w, x):
                yield Aufruf("input_number.set_value", x.ent, {"value": x.v}, weiter=True)

    def _offen(self, w: Welt, liste: list[_Zurueck]) -> list[str]:
        """Nachlesen: Was steht noch auf dem Wert des Wächters oder ist gerade nicht lesbar? (einen Helfer, den es nicht gibt, nicht)"""
        return [x.k for x in liste if w.gibt_es(x.ent) and (
            not ist_zahl(w.zustand(x.ent)) or (self._steht_noch(w, x) and zahl(w.zustand(x.ent)) != x.v))]

    @staticmethod
    def _was(t: Any, offen: list[str]) -> str:
        return ", ".join(t["was_" + k] for k in ("z", "p", "d") if k in offen)

    def _lesbar(self, w: Welt) -> bool:
        return all(ist_zahl(w.zustand(x)) for x in (self.r.ziel, self.r.leistung, self.r.dauer))

    def _senken(self, w: Welt, s: Schnappschuss, memo: dict) -> Lauf:
        """Auf die Endleistung senken. „q“: einmal gesenkt. Erhöht jemand die Leistung danach wieder, auch auf den Startwert, bleibt sie."""
        yield Aufruf("input_number.set_value", self.r.leistung, {"value": self._endleistung(w, s)})
        if "ps" in memo:
            yield Aufruf("input_text.set_value", self.r.merker, {"value": _json({**memo, "q": 1})})
        yield Logbuch(self.tl["log"], self.tl["gesenkt"].format(v=w.zustand(self.r.zelle_max), p=ganz(s.taper_power)), self.r.stufe)

    def _beenden(self, w: Welt, s: Schnappschuss) -> Lauf:
        yield Logbuch(self.tl["log"], self.tl["beendet"].format(v=w.zustand(self.r.zelle_max), g=s.cutoff_voltage), self.r.stufe)
        yield Aufruf("input_select.select_option", self.r.modus, {"option": AUTOMATIK})

    def _jetzt_setzen(self, w: Welt) -> Aufruf:
        return Aufruf("input_datetime.set_datetime", self.r.zuletzt, {"timestamp": int(w.jetzt().timestamp())})

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, tl, s = self.r, self.tl, a.daten
        voll_soc = float(self.e.voll_soc)
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        pruef_ts = self._pruef_ts(w, s.check_time)
        hand = a.id == KNOPF
        stufe_jetzt: Callable[[], str] = lambda: AKTIV if hand else self._stufe(w)
        stufe = self._stufe(w, pruef_ts) if a.id == "ankuendigen" else stufe_jetzt()
        eingriff = w.zustand(r.eingriff) == "on"
        modus = w.zustand(r.modus)
        soc = zahl(w.zustand(r.soc), -1)
        last_ts = 0 if UNBEKANNT.search(w.zustand(r.zuletzt)) else zahl(w.attribut(r.zuletzt, "timestamp"), 0)
        tage = zahl(w.zustand(r.tage), 14)
        jetzt = w.jetzt().timestamp()
        seit_tagen = max([runden((jetzt - last_ts) / 86400), 1]) if last_ts > 0 else -1
        memo = self._memo(w, r.merker)
        zurueck = self._gemerkt(w, s, memo)
        versuch_ts = zahl(memo.get("t", 0), 0)
        # 1.x B-155: Die Tage zählen ab „zuletzt voll“ – kam das vom letzten Versuch des Wächters (voll bis 13 h nach
        # dessen Start), ab dessen Start; 30 min Spielraum. So lädt „alle 1 Tag“ jeden Tag zur Prüfzeit.
        bezug_ts = versuch_ts if versuch_ts > 0 and versuch_ts - 60 <= last_ts <= versuch_ts + 46800 else last_ts
        faellig = last_ts > 0 and (jetzt - bezug_ts) >= tage * 86400 - 1800
        # neuer Versuch frühestens nach retry_days – nur, wenn der letzte Versuch nicht voll wurde
        gesperrt = versuch_ts > 0 and last_ts < versuch_ts - 60 and jetzt - versuch_ts < s.retry_days * 86400
        skip_ts = zahl(w.attribut(r.aussetzen, "timestamp"), 0) if r.aussetzen and not hand else 0
        gesperrt = gesperrt and not hand

        # ---------- voll: merken; läuft das Vollladen, beenden ----------
        if a.id == "voll":
            yield self._jetzt_setzen(w)
            if eingriff and modus == LADEN:
                yield Aufruf("input_select.select_option", r.modus, {"option": AUTOMATIK})
            return
        # ---------- höchste Zelle hoch: auf Endleistung senken ----------
        if (a.id == "zelle" and eingriff and modus == LADEN and not self._an(w, r.sanft, AKTIV)
                and zahl(w.zustand(r.leistung), 0) > s.taper_power):
            yield from self._senken(w, s, memo)
            return
        # ---------- höchste Zelle über der Abbruchspannung: beenden ----------
        if a.id == "grenze" and eingriff and modus == LADEN:
            yield from self._beenden(w, s)
            return
        # ---------- höchste Zelle war schon vorher zu hoch ----------
        # 1.x B-264: „zelle“ und „grenze“ lösen nur beim Wechsel von darunter nach darüber aus. Lag die Zelle schon vor dem Laden darüber oder
        # wurde Home Assistant mitten im Laden neu gestartet, käme nichts mehr. Darum hier nachsehen, ebenfalls erst nach 1 Minute. Gesenkt wird
        # nur einmal und nur, solange die Leistung noch die vom Beginn ist: Wer sie danach von Hand erhöht, behält sie.
        u, watt, ps = zahl(w.zustand(r.zelle_max), 0), zahl(w.zustand(r.leistung), 0), zahl(memo.get("ps"), 0)
        if (a.id in ("begonnen", "takt") and eingriff and modus == LADEN
                and (u > s.cutoff_voltage
                     or (u > s.taper_voltage and "q" not in memo and not self._an(w, r.sanft, AKTIV)
                         and watt > self._endleistung(w, s) and watt == ps))):
            grenze = s.cutoff_voltage if u > s.cutoff_voltage else s.taper_voltage
            if (yield Warte(lambda: not (zahl(w.zustand(r.zelle_max), 0) > grenze and w.zustand(r.modus) == LADEN), 60)):
                return
            if grenze == s.cutoff_voltage:
                yield from self._beenden(w, s)
            elif zahl(w.zustand(r.leistung), 0) == ps:
                yield from self._senken(w, s, memo)
            return
        # ---------- Laden ist vorbei (gleich warum): Werte zurück, Merker aus, melden ----------
        # 1.x B-229: Hat ein Neustart von Home Assistant oder ein Neuladen von 2.0 das Warten auf das BMS (unten) unterbrochen, steht im
        # Text-Merker noch „w“ (Ende des Ladens, dazu Ladestand und höchste Zelle von da). Aufgeräumt ist dann schon, es fehlt nur die
        # Meldung: beim Start oder beim nächsten Takt nachholen – erst, wenn der Ladestand wieder lesbar ist (nach 12 h aufgeben).
        # 1.x B-233: War er schon am Ende des Ladens nicht lesbar, fehlt „s“, und es geht ebenso weiter. Bleibt er eine halbe Stunde
        # weg, kommt die Meldung ohne ihn (nicht kurz nach einem Neustart: da ist er erst seit Kurzem weg).
        rest = (not eingriff and "w" in memo and a.id in ("start", "takt")
                and (soc >= 0 or not 900 <= jetzt - zahl(memo["w"], 0) <= 43200
                     or ("s" not in memo and jetzt - zahl(memo["w"], 0) >= 1800 and self._seit(w, r.soc) >= 600)))
        if rest or (eingriff and modus != LADEN and a.id in ("modus", "start", "takt")):
            ende_ts = zahl(memo["w"], 0) if rest else jetzt
            # Ist der Merker leer oder beschädigt, zählt der Abstand zum nächsten Versuch ab jetzt, sonst lüde er schon morgen wieder. Ob der Akku
            # voll wurde, sagt dann nur der Ladestand (1.x B-264)
            beginn = ganz(versuch_ts) if versuch_ts > 0 else int(jetzt)
            erreicht = (versuch_ts > 0 and last_ts >= versuch_ts - 60) or soc > voll_soc
            # Ladestand und höchste Zelle vom Ende (die Zelle entspannt sich danach); leer bzw. „–“ = war nicht lesbar
            ende_soc = memo.get("s", "") if rest else w.zustand(r.soc)
            ende_soc = _vorlage(ende_soc) if ist_zahl(ende_soc) else ""
            zelle = w.zustand(r.zelle_max)
            ende_zelle = (memo.get("c") or "–") if rest else zelle + " V" if ist_zahl(zelle) else "–"
            # 1.x B-164: Endet die Akku-Steuerung nach dem Ladestand des Wechselrichters, meldet das BMS seine 100 % oft erst
            # Sekunden später. Fehlen ihm höchstens 5 Punkte, bis zu 3 min darauf warten und erst dann melden. Vorher ist schon
            # alles aufgeräumt. Hat ein Benutzer beendet, war das Ziel noch nicht erreicht: nicht warten. Nach einer Unterbrechung
            # nur in den ersten 15 min danach. Ebenso warten, wenn der Ladestand gerade nicht lesbar ist (1.x B-233).
            warten = not erreicht and (jetzt - ende_ts < 900 if rest
                                       else (soc < 0 or soc >= voll_soc - 5) and a.user_id is None)
            yield from self._zurueckstellen(w, zurueck)
            offen = self._offen(w, zurueck)
            # Nur, was noch offen ist: Was schon zurückgestellt ist, darf seither jemand geändert haben. „r“: Der Takt holt es nach (B-246, B-264)
            fertig = _json({**{k: v for k, v in memo.items() if k in (*offen, "ps", "ds")}, "t": beginn, "r": int(w.jetzt().timestamp())}
                           if offen else {"t": beginn})
            yield Aufruf("input_text.set_value", r.merker, {"value": fertig if offen or not warten else _json({
                "t": beginn, "w": ganz(ende_ts), **({} if ende_soc == "" else {"s": ende_soc}),
                **({} if ende_zelle == "–" else {"c": str(ende_zelle)})})})
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            if eingriff:  # gleich sichern (1.x B-251): Nach einem Absturz lüde der Akku sonst wieder. Den Beginn sichert die Akku-Steuerung
                yield SICHERN
            if warten:
                yield Warte(lambda: zahl(w.zustand(r.soc), -1) > voll_soc, 180)
                if (rest or ende_soc == "") and zahl(w.zustand(r.soc), -1) < 0 and not offen:
                    return  # Ladestand noch nicht lesbar: „w“ bleibt stehen, der nächste Takt versucht es wieder
                # Nur 2.0: Wartet die alte Automation von 1.x selbst (kein Neustart), sieht der Takt von 2.0 ihr „w“ und wartet mit.
                # Hat sie inzwischen gemeldet, ist „w“ weg und nichts mehr zu sagen (sonst käme die Meldung doppelt)
                if rest and not offen and not re.search(r'"w"\s*:', w.zustand(r.merker) or ""):
                    return
                yield Aufruf("input_text.set_value", r.merker, {"value": fertig}, weiter=True)
            erreicht = erreicht or zahl(w.zustand(r.soc), -1) > voll_soc
            if erreicht and not (last_ts >= beginn - 60):
                yield self._jetzt_setzen(w)
            # Auch das gleich sichern: Nach einem Absturz käme die Meldung sonst ein zweites Mal, oder „zuletzt voll“ wäre vergessen
            if rest or warten or (erreicht and not (last_ts >= beginn - 60)):
                yield SICHERN
            if rest and w.jetzt().timestamp() - ende_ts > 43200:
                return  # war Home Assistant danach länger als 12 h aus, sagt die Meldung nichts mehr
            # nachgeholt und nicht (mehr) voll: der Ladestand vom Ende – was das BMS in der Unterbrechung gemeldet hat, weiß hier niemand
            # (am Ende nicht lesbar: der von jetzt; leer = noch immer nicht lesbar)
            soc_text = w.zustand(r.soc)
            jetzt_voll = zahl(soc_text, -1) > voll_soc
            stand = _vorlage(soc_text) if jetzt_voll or ((not rest or ende_soc == "") and ist_zahl(soc_text)) else ende_soc
            if erreicht:
                schluessel = "ende_war" if rest and not jetzt_voll else "ende_voll_ohne" if stand == "" else "ende_voll"
            elif stand == "":
                schluessel = "ende_unlesbar"
            elif rest and ende_soc == "":
                schluessel = "ende_spaeter"
            else:  # ohne „höchste Zelle“, wenn sie am Ende nicht lesbar war
                schluessel = ("ende_offen" if rest else "ende_nicht") + ("_ohne" if ende_zelle == "–" else "")
            yield self._meldung("ende", lambda t: (t["t_ende"], t[schluessel].format(
                soc=stand, v=ende_zelle if rest else zelle, n=self._tage(t, ganz(s.retry_days))) + (
                    t["noch_offen"].format(was=self._was(t, offen)) if offen
                    else t["ende_rest" if rest or zurueck else "ende_pruefen"])))
            return
        # ---------- Ziel, Leistung oder Höchstdauer stehen noch auf den Werten des Wächters: nachholen ----------
        # 1.x B-246, B-264: „r“ im Merker ohne Eingriff heißt, dass das Zurückstellen offen ist: Der Helfer war gerade nicht lesbar, oder Home
        # Assistant wurde beim Einstellen neu gestartet. Nur bei „Automatik“ und ohne Laden & Halten, sonst benutzt die Werte gerade jemand
        # anderes. Nach 12 Stunden aufgeben, ohne noch etwas zu verstellen: Wer dann 100 % eingestellt hat, meint es so. Ein Merker von früher
        # hat kein „r“ und bleibt liegen.
        if a.id in ("start", "takt") and not eingriff and "r" in memo and modus == AUTOMATIK and not self._an(w, r.halten, "on"):
            zu_alt = jetzt - zahl(memo["r"], 0) > 43200
            dran = any(self._steht_noch(w, x) and zahl(w.zustand(x.ent)) != x.v for x in zurueck)
            if not zu_alt:
                yield from self._zurueckstellen(w, zurueck)
            offen = self._offen(w, zurueck)
            if not offen or zu_alt:
                yield Aufruf("input_text.set_value", r.merker, {"value": _json({"t": ganz(versuch_ts)})})
                if offen or dran:
                    yield Logbuch(tl["log"], tl["nicht_zurueck"].format(was=self._was(tl, offen)) if offen else tl["nachgeholt"], r.stufe)
            elif len(offen) < len(zurueck):  # zum Teil erledigt: nur den Rest weiter merken
                yield Aufruf("input_text.set_value", r.merker, {"value": _json(
                    {k: v for k, v in memo.items() if k in (*offen, "t", "ps", "ds", "r")})})
            return
        # ---------- „zuletzt voll“ noch unbekannt → ab jetzt zählen ----------
        if last_ts == 0 and (a.id == "start" or (a.id == "takt" and UNBEKANNT.search(w.zustand(r.zuletzt)))):
            yield self._jetzt_setzen(w)
            return
        # ---------- Vorankündigung: startet der Wächter zur nächsten Prüfzeit? ----------
        # 1.x B-194: Läuft gerade Laden & Halten (etwa ein Zeitfenster) oder „Laden aus Netz“, kann er es danach trotzdem: ankündigen,
        # mit Vorbehalt. Lädt es gerade auf 100 % oder hält es dort, ist der Akku zur Prüfzeit voll – dann nicht.
        if (a.id == "ankuendigen" and stufe == AKTIV and not eingriff
                and (modus == AUTOMATIK or (modus == LADEN and zahl(w.zustand(r.ziel), 100) < 100))
                and not (self._an(w, r.halten, "on") and soc > voll_soc)
                and last_ts > 0 and pruef_ts - bezug_ts >= tage * 86400 - 1800
                and not (versuch_ts > 0 and last_ts < versuch_ts - 60 and pruef_ts - versuch_ts < s.retry_days * 86400)
                and skip_ts <= pruef_ts):
            uhr = zeit_text(w, pruef_ts, "%H:%M")
            sofern = "sofern_halten" if self._an(w, r.halten, "on") else "sofern_netz" if modus != AUTOMATIK else None
            yield self._meldung("vorschau", lambda t: (t["t_vorschau"].format(uhr=uhr), t["vorschau"].format(
                tage=self._tage(t, max([runden((pruef_ts - last_ts) / 86400), 1])), uhr=uhr,
                kwh=t["vorschau_kwh"].format(kwh=self._kwh(soc)) if soc >= 0 else "", sofern=t[sofern] if sofern else "")),
                                (knopf_voll(pruef_ts, self.e.sprache), *self.knoepfe))
            return
        # ---------- Prüfzeit ----------
        if not hand and not (a.id == "pruefen" and faellig and stufe in (ERINNERN, AKTIV)):
            return
        # 1.x B-189: Endet Laden & Halten genau jetzt (etwa ein Zeitfenster bis zur Prüfzeit), schreibt es noch die Notstromreserve
        # zurück und ist erst Sekunden später aus. Höchstens 5 Minuten darauf warten, dann neu lesen.
        # versuch: Der Abstand zum nächsten Versuch zählt ab der Prüfzeit, nicht ab dem späteren Start (sonst ein Tag mehr).
        versuch = int(w.jetzt().timestamp())
        # nur 2.0 (Z-218): Kommen am Kostal oder SMA gerade keine Zellwerte, etwa weil 2.0 das BMS-Log liest, höchstens 10 Minuten warten
        if not hand and self._nur_zelle_fehlt(w):
            yield Warte(lambda: not self._nur_zelle_fehlt(w), 600)
            stufe = stufe_jetzt()
        gewartet = (stufe == AKTIV and not eingriff and not gesperrt and skip_ts <= w.jetzt().timestamp()
                    and modus in (AUTOMATIK, LADEN) and self._halten_raeumt(w))
        if gewartet:
            yield Warte(lambda: w.zustand(r.modus) == AUTOMATIK and not self._halten_raeumt(w), 300)
            # Laden & Halten beendet beim Ausschalten auch ein „Laden aus Netz“, das bis zu 5 s danach begann – es wäre unseres.
            # Nicht länger: Ein Zeitfenster des Zeitplans, das jetzt beginnt, startete sonst vorher.
            yield Pause(6)
        # Ziel, Leistung oder Höchstdauer gerade nicht lesbar: bis zu 1 Minute warten (B-264). Vor dem Neulesen, denn inzwischen kann Laden &
        # Halten begonnen oder jemand den Modus umgestellt haben
        yield Warte(lambda: stufe_jetzt() != AKTIV or self._lesbar(w), 60)
        stufe = stufe_jetzt()
        eingriff = w.zustand(r.eingriff) == "on"
        modus = w.zustand(r.modus)
        soc = zahl(w.zustand(r.soc), -1)
        skip_ts = zahl(w.attribut(r.aussetzen, "timestamp"), 0) if r.aussetzen and not hand else 0
        if skip_ts > w.jetzt().timestamp():  # ausgesetzt: nur ins Logbuch
            yield Logbuch(tl["log"], tl["ausgesetzt"].format(tage=self._tage(tl, seit_tagen),
                                                             bis=zeit_text(w, skip_ts, tl["ausgesetzt_fmt"])), r.stufe)
            return
        if stufe == ERINNERN:
            yield self._meldung("erinnerung", lambda t: (t["t_erinnern"], self._erinnerung(
                w, t, self._tage(t, seit_tagen), t["jeden"] if ganz(tage) == 1 else t["alle"].format(n=ganz(tage)))))
            return
        halten = self._an(w, r.halten, "on")
        gerade_voll = gewartet and soc > voll_soc
        if stufe != AKTIV or eingriff or modus != AUTOMATIK or halten or gesperrt or gerade_voll:
            if gerade_voll:  # merken – der Auslöser „voll“ braucht 2 Minuten und käme vielleicht nicht mehr
                yield self._jetzt_setzen(w)
            ls = logsprache(self.e.sprache)
            grund = (tl["g_stufe"].format(stufe=helferwert(stufe, ls)) if stufe != AKTIV
                     else tl["g_laeuft"] if eingriff
                     else tl["g_modus"].format(modus=helferwert(modus, ls)) if modus != AUTOMATIK
                     else tl["g_halten"] if self._an(w, r.halten, "on") else tl["g_voll"] if gerade_voll
                     else tl["g_versuch"].format(n=self._tage(tl, ganz(s.retry_days))))
            yield Logbuch(tl["log"], tl["nicht_hand" if hand else "nicht"].format(tage=self._tage(tl, seit_tagen), grund=grund), r.stufe)
            return
        # aktiv: starten
        p_soll = max([min([s.charge_power, zahl(w.attribut(r.leistung, "max"), 99999), *([h] if (h := self.hoechstens_w()) else [])]),
                      zahl(w.attribut(r.leistung, "min"), 0)])
        d_soll = max([min([s.max_hours, zahl(w.attribut(r.dauer, "max"), 99)]), zahl(w.attribut(r.dauer, "min"), 0)])
        # Ohne die Werte von vorher nicht starten (B-264): Sind sie nicht lesbar oder lassen sie sich nicht merken, wüsste danach niemand, worauf
        # Ziel, Leistung und Höchstdauer zurückmüssen. „r“: Bleibt der Lauf hier stecken, etwa bei einem Neustart, stellt der Takt sie zurück
        lesbar = self._lesbar(w)
        memo = {"z": zahl(w.zustand(r.ziel), 80), "p": zahl(w.zustand(r.leistung), 2000), "d": zahl(w.zustand(r.dauer), 2),
                "t": versuch, "ps": float(p_soll), "ds": float(d_soll), "r": versuch}
        yield Aufruf("input_text.set_value", r.merker, {"value": _json(memo if lesbar else {"t": versuch})})
        if not lesbar or w.zustand(r.merker) != _json(memo):
            yield self._meldung("fehler", lambda t: (t["t_fehler"], t["fehler_merken"].format(helfer=r.merker) if lesbar
                                                     else t["fehler_lesen"].format(n=self._tage(t, ganz(s.retry_days)))))
            return
        if zahl(w.attribut(r.ziel, "max"), 100) >= 100:  # sonst bräche Home Assistant den Lauf ohne Meldung ab: dann gar nicht erst schreiben
            yield Aufruf("input_number.set_value", r.ziel, {"value": 100})
        yield Aufruf("input_number.set_value", r.leistung, {"value": p_soll})
        yield Aufruf("input_number.set_value", r.dauer, {"value": d_soll})
        fertig = yield Warte(lambda: (zahl(w.zustand(r.ziel), 0) == 100 and zahl(w.zustand(r.leistung), 0) == float(p_soll)
                                      and zahl(w.zustand(r.dauer), 0) == float(d_soll)), 30)
        if not fertig:  # zurückstellen, was schon eingestellt war (B-246) – sonst hielte der nächste Versuch die 100 % für das Ziel von vorher
            zurueck = [_Zurueck("z", r.ziel, memo["z"], (100.0,)), _Zurueck("p", r.leistung, memo["p"], (memo["ps"],)),
                       _Zurueck("d", r.dauer, memo["d"], (memo["ds"],))]
            yield from self._zurueckstellen(w, zurueck)
            offen = self._offen(w, zurueck)
            yield Aufruf("input_text.set_value", r.merker, {"value": _json(
                {k: v for k, v in memo.items() if k in (*offen, "t", "ps", "ds", "r")} if offen else {"t": versuch})})
            yield self._meldung("fehler", lambda t: (t["t_fehler"], t["fehler"].format(
                zurueck=t["noch_offen"].format(was=self._was(t, offen)) if offen else t["fehler_wieder"],
                n=self._tage(t, ganz(s.retry_days)))))
            return
        yield Aufruf("input_boolean.turn_on", r.eingriff)
        yield Aufruf("input_select.select_option", r.modus, {"option": LADEN})
        yield self._meldung("start", lambda t: (t["t_start"], t["start_hand" if hand else "start"].format(
            tage=self._tage(t, seit_tagen), kwh=t["start_kwh"].format(kwh=self._kwh(soc)) if soc >= 0 else "",
            p=ganz(p_soll), d=d_soll,
            ende=t["start_sanft"] if self._an(w, r.sanft, AKTIV) else t["start_end"].format(p=ganz(s.taper_power)))))
