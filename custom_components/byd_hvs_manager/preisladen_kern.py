"""Netzladen nach Strompreis ohne Home Assistant – neu in 2.0 (Z-047 im Backlog 2.0), ohne Vorbild in 1.x.

Ist die PV-Prognose für den Tag nach der Nacht schwach, lädt der Akku im günstigsten Block der Nacht aus dem Netz. Wie
Zeitplan und Winter-Schonung über „Laden & Halten“ (Ziel, „Halten bis“, Schalter) – schreibt nie selbst in den
Wechselrichter. So begrenzen „Lastspitzen“ und „Sanftes Netzladen“ die Netz-Ladeleistung weiter, und es gibt nie zwei
Netzladungen zugleich: Wer Laden & Halten schon laufen sieht, setzt aus.

**Ablauf (jede Minute zur Sekunde 50, nach Zeitplan und Lade-Grenze):**

1. **Planen – einmal je Fenster** (Vorgabe 22:00–06:00), am Fensterbeginn oder beim ersten Lauf im Fenster. Prognose für
   den Tag des Fensterendes („heute“ oder „morgen“) unter der Schwelle? Preise da? Dann der günstigste zusammenhängende
   Block (Vorgabe 3 h, zeitgewichtet, Slot-Länge aus den Daten) im Rest des Fensters – ohne Blöcke, die ein Zeitplan-Fenster
   berühren. Er muss mindestens ``abstand`` % unter dem Mittel der bekannten Preise nach dem Block liegen (sonst lohnt das
   Laden die Verluste nicht) und, falls gesetzt, höchstens ``preis_max`` kosten. Ist der Vollladen-Wächter in dieser
   Nacht fällig, lädt er ohnehin. Der Plan steht im Merker; danach wird im Fenster nicht neu gerechnet.
2. **Starten am Blockbeginn** – einmal: nicht, wenn Laden & Halten schon läuft, der Akku-Modus nicht „Automatik“ ist,
   Notstrom erkannt ist, die Kalibrierhilfe eingreift, der Ladestand das Ziel schon hat oder weniger als 15 Minuten
   übrig sind. Räumt Laden & Halten gerade noch auf (gemerkte Reserve, Entladesperre), wartet er. Erst merken, dann Ziel, „Halten bis“
   = Blockende und Laden & Halten an.
3. **Beenden:** Laden & Halten endet selbst am Blockende. Ist es 30 s aus und steht der Akku-Modus seit 30 s auf
   „Automatik“, steht das Ziel wieder wie vorher (außer jemand hat es inzwischen geändert). Solange dort etwas anderes
   steht, gehört das Ziel z. B. dem Vollladen, das genau am Blockende begonnen hat (wie beim Zeitplan, Z-051). Hält 11 Minuten nach dem Blockende noch jemand, gibt er den Merker frei (ohne Ziel).

**Stufe:** nur im Menü von 2.0 (kein Helfer). „Nur beobachten“ schreibt nichts; ins Logbuch kommt, was er täte. Die
Stufe während eines Blocks umgestellt: Laden & Halten läuft bis zum Blockende weiter.

**Absturz von Home Assistant** (1.x B-251): Selbst sichert er mit Absicht nicht, wie der Zeitplan. Am Beginn sichert Laden & Halten, sobald
Merker, Ziel und Schalter stehen; früher wäre es ein halber Stand. Geht das Ende hier verloren, steht der Merker noch auf „an“ und Laden &
Halten auf „aus“: Das Ziel kommt dann nach dem Start zurück.

**Preisliste:** ein Attribut des Preis-Sensors mit Einträgen (Beginn, optional Ende, Preis) oder zwei Zahlenlisten für
heute und morgen. Bekannte Formate erkennt ``preisliste`` selbst; das Attribut lässt sich einstellen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta
import json
import math
import re
from typing import Any

from .ablauf import Aufruf, Ausloeser, AufTakt, Lauf, Logbuch, Welt, ganz, ist_zahl, zahl, zeit_text
from .laden_halten_kern import NETZ_AUS, WERTE_MUSTER
from .sprachen import helferwert, komma, logsprache, texte
from .vollladen_kern import gesperrt_zur, neuer_versuch

AUTOMATIK = "Automatik"
ZP_AKTIV = "Aktiv"  # Helfer „Stufe Zeitplan“ von 1.x (auch im englischen Blueprint dieser Wert)
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
ZP_FENSTER = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „zuletzt voll“ genau 00:00:00 = noch nicht bekannt
KURZ = 900  # weniger als 15 Minuten übrig: nicht mehr starten
FREIGABE = 660  # so lange nach dem Blockende gibt er den Merker frei, wenn Laden & Halten noch läuft
WARNUNG = 600  # ab hier steht einmal „nicht beendet“ im Logbuch (wie der Zeitplan)

TEXTE = {
    "de": {
        "log": "Netzladen nach Strompreis",
        "beob": "Nur beobachten – ",
        "plant": "plant {von}–{bis}: lädt bis {ziel} % (Ø {preis}, {proz} % unter dem Mittel danach; Prognose {prog} kWh)",
        "startet": "startet: lädt bis {ziel} % bis {bis} (Ladestand {soc} %)",
        "wuerde_starten": "würde starten: lädt bis {ziel} % bis {bis} (Ladestand {soc} %)",
        "aussetzen": "setzt aus: {grund}",
        "beendet": "beendet",
        "zurueck": " · Ziel wieder {z} %",
        "nicht_beendet": "Achtung: Laden & Halten hat am Blockende nicht beendet",
        "frei": "Laden & Halten läuft nach dem Blockende weiter – Netzladen nach Strompreis ist fertig (Ziel bleibt)",
        "gruende": {
            "sonnig": "Prognose {prog} kWh (lädt erst unter {max} kWh)",
            "prognose": "keine PV-Prognose für {tag}",
            "prognose_alt": "PV-Prognose noch von gestern",
            "preise": "keine Preisliste am Preis-Sensor",
            "luecke": "keine {h} h am Stück mit Preisen im Fenster",
            "vergleich": "keine Preise nach dem Block zum Vergleich",
            "abstand": "günstigster Block Ø {preis}, nur {proz} % unter dem Mittel danach ({mittel}; nötig {min} %)",
            "teuer": "günstigster Block Ø {preis}, über dem höchsten Preis {max}",
            "zeitplan": "Zeitplan belegt die günstigen Stunden",
            "voll": "Vollladen ist in dieser Nacht fällig",
            "halten": "Laden & Halten läuft schon",
            "modus": "Akku-Modus ist „{modus}“",
            "notstrom": "Stromausfall erkannt",
            "kalib": "die Kalibrierhilfe greift ein",
            "erreicht": "Ladestand schon {soc} %",
            "kurz": "weniger als 15 Minuten übrig",
        },
        "heute": "heute",
        "morgen": "morgen",
    },
    "en": {
        "log": "Grid charging by price",
        "beob": "Observe only – ",
        "plant": "plans {von}–{bis}: charges to {ziel} % (avg {preis}, {proz} % below the average after; forecast {prog} kWh)",
        "startet": "starts: charges to {ziel} % until {bis} (state of charge {soc} %)",
        "wuerde_starten": "would start: charges to {ziel} % until {bis} (state of charge {soc} %)",
        "aussetzen": "skips: {grund}",
        "beendet": "ended",
        "zurueck": " · target back to {z} %",
        "nicht_beendet": "Warning: charge & hold did not end at the end of the block",
        "frei": "charge & hold keeps running after the block – grid charging by price is done (target stays)",
        "gruende": {
            "sonnig": "forecast {prog} kWh (charges only below {max} kWh)",
            "prognose": "no PV forecast for {tag}",
            "prognose_alt": "PV forecast still from yesterday",
            "preise": "no price list on the price sensor",
            "luecke": "no {h} h in a row with prices in the window",
            "vergleich": "no prices after the block to compare with",
            "abstand": "cheapest block avg {preis}, only {proz} % below the average after ({mittel}; needs {min} %)",
            "teuer": "cheapest block avg {preis}, above the highest price {max}",
            "zeitplan": "the schedule uses the cheap hours",
            "voll": "full charge is due tonight",
            "halten": "charge & hold is already running",
            "modus": "battery mode is “{modus}”",
            "notstrom": "power outage detected",
            "kalib": "the calibration aid is intervening",
            "erreicht": "state of charge already {soc} %",
            "kurz": "less than 15 minutes left",
        },
        "heute": "today",
        "morgen": "tomorrow",
    },
}


# ---- Preisliste --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Slot:
    """Ein Preis-Abschnitt: Beginn und Ende als Unix-Zeit (s), Preis in der Einheit der Liste."""

    a: int
    e: int
    p: float


# Listen von Einträgen: (Attribut, zweites Attribut für morgen oder None). Reihenfolge = Vorrang. Geprüft am Quelltext
# (14.12.2026): Nord Pool (HACS 0.0.18) und Energi Data Service (1.6.24) raw_today/raw_tomorrow (morgen: [] bzw. None),
# ENTSO-e (HACS) prices_today/prices_tomorrow („time“ mit Leerzeichen, ohne Ende), EPEX Spot (4.1.0) data (Abschnitte
# verschieden lang, wenn gleiche Preise zusammengefasst sind), Frank Energie prices (morgen fehlt: Eintrag ohne Zeit),
# Amber Electric forecasts, Octopus Energy rates (Ereignis-Entitäten je Tag), Tibber-Preise (HACS) data der
# Diagramm-Entität (nur laut Doku, ab Werk deaktiviert). Nicht dabei: „forecast“ (bei Energi Data Service eine Vorhersage, bei Zonneplan Beträge in 10⁻⁷ €
# und verschachtelt) – dafür das Attribut im Dialog nennen. Nord Pool und Tibber aus HA selbst haben keine Liste.
LISTEN_ATTRIBUTE: tuple[tuple[str, str | None], ...] = (
    ("raw_today", "raw_tomorrow"),  # Nord Pool (HACS), Energi Data Service
    ("prices_today", "prices_tomorrow"),  # ENTSO-e (HACS)
    ("data", None),  # EPEX Spot (HACS), Tibber-Preise (HACS, Diagramm-Entität)
    ("prices", None),  # ENTSO-e (alle), Frank Energie
    ("forecasts", None),  # Amber Electric
    ("rates", None),  # Octopus Energy (Ereignis-Entitäten)
)
ZAHLEN_ATTRIBUTE = ("today", "tomorrow")  # Nord Pool (HACS), Energi Data Service: Zahlenlisten je Tag (nur ohne raw_*)
BEGINN_SCHLUESSEL = ("start", "start_time", "startsAt", "starts_at", "from", "time", "hour", "start_date", "datetime",
                     "start_timestamp", "date", "begin")
ENDE_SCHLUESSEL = ("end", "end_time", "endsAt", "ends_at", "till", "end_date", "end_timestamp", "to", "until")
PREIS_SCHLUESSEL = ("value", "price", "price_per_kwh", "per_kwh", "total", "value_inc_vat", "electricity_price",
                    "price_ct_per_kwh", "price_pence_per_kwh", "marketprice", "price_eur_per_mwh", "price_gbp_per_mwh")


def _zeit(wert: Any, tz: Any) -> datetime | None:
    if isinstance(wert, datetime):
        d = wert
    elif isinstance(wert, (int, float)) and not isinstance(wert, bool) and wert > 1e9:
        d = datetime.fromtimestamp(wert / 1000 if wert > 1e11 else wert, tz)
    elif isinstance(wert, str) and wert:
        try:
            d = datetime.fromisoformat(wert.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return d if d.tzinfo is not None else d.replace(tzinfo=tz)


def _preis(wert: Any) -> float | None:
    if isinstance(wert, bool):
        return None
    try:
        x = float(wert)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _eintraege(liste: Any, tz: Any) -> list[Slot]:
    """Einträge mit Beginn, optional Ende, Preis → Slots (ohne Ende: bis zum nächsten Beginn, der letzte so lang wie der
    vorige, allein 1 h)."""
    if not isinstance(liste, (list, tuple)):
        return []
    roh: list[tuple[datetime, datetime | None, float]] = []
    for x in liste:
        if not isinstance(x, dict):
            continue
        a = next((_zeit(x[k], tz) for k in BEGINN_SCHLUESSEL if k in x and _zeit(x[k], tz)), None)
        p = next((_preis(x[k]) for k in PREIS_SCHLUESSEL if k in x and _preis(x[k]) is not None), None)
        if a is None or p is None:
            continue
        e = next((_zeit(x[k], tz) for k in ENDE_SCHLUESSEL if k in x and _zeit(x[k], tz)), None)
        roh.append((a, e, p))
    roh.sort(key=lambda t: t[0])
    out: list[Slot] = []
    for i, (a, e, p) in enumerate(roh):
        if e is None:
            if i + 1 < len(roh):
                e = roh[i + 1][0]
            elif out:
                e = a + timedelta(seconds=out[-1].e - out[-1].a)
            else:
                e = a + timedelta(hours=1)
        if e > a:
            out.append(Slot(int(a.timestamp()), int(e.timestamp()), p))
    return out


def _tag_liste(werte: Any, tag: date, tz: Any) -> list[Slot]:
    """Zahlenliste eines Tages (Nord Pool: 24 oder 96 Werte, an Tagen der Zeitumstellung 23/25 bzw. 92/100): gleich
    lange Abschnitte von Mitternacht bis Mitternacht (Ortszeit), gerechnet in echter Zeit."""
    if not isinstance(werte, (list, tuple)) or not werte:
        return []
    a = datetime.combine(tag, dtime(0), tz)
    b = datetime.combine(tag + timedelta(days=1), dtime(0), tz)
    sek = int(b.timestamp()) - int(a.timestamp())
    if sek % len(werte):
        return []
    schritt = sek // len(werte)
    if schritt < 300:
        return []
    out = []
    for i, w in enumerate(werte):
        p = _preis(w)
        if p is not None:
            s = int(a.timestamp()) + i * schritt
            out.append(Slot(s, s + schritt, p))
    return out


def preisliste(attrs: dict[str, Any] | None, attribut: str | None, jetzt: datetime) -> list[Slot]:
    """Alle Slots aus den Attributen des Preis-Sensors, sortiert, ohne Überlappung (der erste gewinnt). ``attribut``:
    eingestellter Name (dann nur dieses, als Einträge oder Zahlenliste für heute); leer = bekannte Formate."""
    attrs = attrs or {}
    tz = jetzt.tzinfo
    slots: list[Slot] = []
    if attribut:
        wert = attrs.get(attribut)
        slots = _eintraege(wert, tz) or _tag_liste(wert, jetzt.date(), tz)
    else:
        for erst, zweit in LISTEN_ATTRIBUTE:
            if erst in attrs:
                slots = _eintraege(attrs.get(erst), tz) + (_eintraege(attrs.get(zweit), tz) if zweit else [])
                if slots:
                    break
        if not slots and any(k in attrs for k in ZAHLEN_ATTRIBUTE):
            slots = (_tag_liste(attrs.get("today"), jetzt.date(), tz)
                     + _tag_liste(attrs.get("tomorrow"), jetzt.date() + timedelta(days=1), tz))
    slots.sort(key=lambda s: (s.a, s.e))
    out: list[Slot] = []
    for s in slots:
        if out and s.a < out[-1].e:
            continue
        out.append(s)
    return out


@dataclass(frozen=True)
class Block:
    a: int
    e: int
    p: float  # zeitgewichteter Mittelwert


def _mittel(slots: list[Slot]) -> float | None:
    dauer = sum(s.e - s.a for s in slots)
    return sum(s.p * (s.e - s.a) for s in slots) / dauer if dauer > 0 else None


def guenstigster_block(slots: list[Slot], von: int, bis: int, sekunden: int,
                       gesperrt: list[tuple[int, int]] | None = None) -> Block | None:
    """Günstigster zusammenhängender Block ab dem Beginn eines Slots, ``sekunden`` lang (eine Minute Spiel), Beginn
    frühestens 5 Minuten vor ``von``, Ende spätestens ``bis``; keiner, der einen gesperrten Abschnitt berührt. Ein Slot,
    der früher begann und über ``von`` hinaus reicht, zählt ab ``von``. Ragt der letzte Slot hinaus (lange Slots, z. B.
    bei EPEX Spot zusammengefasste gleiche Preise), endet der Block in ihm – der Preis ist dort ja gleich. Bis zu einer
    Minute zwischen zwei Slots gilt nicht als Lücke (Amber: Beginn eine Sekunde nach dem Ende davor). Gleich teuer: der
    frühere."""
    gesperrt = gesperrt or []
    best: Block | None = None
    slots = [Slot(von, x.e, x.p) if x.a < von - 300 else x for x in slots if x.e > von]
    n = len(slots)
    for i in range(n):
        if slots[i].a >= bis:
            continue
        teil: list[Slot] = []
        for j in range(i, n):
            if teil and not 0 <= slots[j].a - teil[-1].e <= 60:
                break  # Lücke
            teil.append(slots[j])
            if teil[-1].e - teil[0].a >= sekunden - 60 or teil[-1].e > bis:
                break
        if not teil or teil[-1].e - teil[0].a < sekunden - 60:
            continue
        a, e = teil[0].a, teil[-1].e
        if e - a > sekunden + 60:  # der letzte Slot ragt hinaus: im Slot enden
            e = a + sekunden
            teil[-1] = Slot(teil[-1].a, e, teil[-1].p)
        if e > bis:
            continue
        if any(a < ge and ga < e for ga, ge in gesperrt):
            continue
        p = _mittel(teil)
        if p is not None and (best is None or p < best.p - 1e-12):
            best = Block(a, e, p)
    return best


def preis_text(p: float, einheit: str | None, mit_komma: bool) -> str:
    t = f"{p:.3f}" if abs(p) < 1 else f"{p:.2f}" if abs(p) < 100 else f"{p:.0f}"
    if mit_komma:
        t = t.replace(".", ",")
    return f"{t} {einheit}" if einheit else t


def _zahl_text(x: float, mit_komma: bool, stellen: int = 1) -> str:
    t = f"{x:.{stellen}f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",") if mit_komma else t


# ---- Rollen, Einstellungen, Merker -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PreisRollen:
    """Entitäten. Gemeinsam mit Laden & Halten, Vollladen und Zeitplan (im Übergang die Helfer von 1.x)."""

    preis: str  # Preis-Sensor mit Preisliste
    merker: str  # eigene text-Entität von 2.0
    halten: str  # Schalter „Laden & Halten“
    bis: str  # input_datetime „Halten bis“
    vorher: str  # input_number „gemerkte Notstromreserve“ von Laden & Halten
    ziel: str  # input_number „Ziel-Ladestand“
    modus: str  # Akku-Modus der Steuerung
    soc: str  # Ladestand (%)
    reserve: str  # number „Notstromreserve“ (nur gelesen: startet nur, solange sie lesbar ist)
    prognose_heute: str | None = None  # PV-Prognose heute (kWh)
    prognose_morgen: str | None = None  # PV-Prognose morgen (kWh)
    kalib: str | None = None  # Merker „Kalibrierhilfe greift ein“
    sperre: str | None = None  # Merker „hält über Entladesperre“ von Laden & Halten
    backup: tuple[str, ...] = ()  # Notstrom aktiv (Binärsensoren)
    netzstatus: tuple[str, ...] = ()  # Netzstatus (Sensoren)
    voll_stufe: str | None = None
    voll_zuletzt: str | None = None
    voll_tage: str | None = None
    voll_werte: str | None = None
    voll_aussetzen: str | None = None
    voll_merker: str | None = None
    zp_stufe: str | None = None  # Helfer „Stufe Zeitplan“
    zp_plan: str | None = None  # Text-Helfer „Zeiten“ des Zeitplans


@dataclass(frozen=True)
class PreisEinstellungen:
    von: str = "22:00"
    bis: str = "06:00"
    stunden: float = 3
    ziel: int = 80
    prognose_max: float = 10  # kWh: nur laden, wenn weniger vorhergesagt ist
    abstand: float = 20  # %: Block mindestens so viel unter dem Mittel der bekannten Preise danach
    preis_max: float | None = None  # höchster Preis (Einheit der Liste), leer = egal
    attribut: str | None = None  # Attribut mit der Preisliste; leer = bekannte Formate
    pruefzeit: str = "01:00:00"  # Prüfzeit des Vollladen-Wächters
    neuer_versuch: Any = 3  # „Neuer Versuch“ des Wächters (Tage), wenn der Feinwert n fehlt
    beobachten: bool = False  # Stufe „Nur beobachten“ (nur für die Texte; geschrieben wird dann ohnehin nichts)
    sprache: str = "de"


def merker_lesen(roh: str) -> dict[str, Any]:
    """Merker als dict; leer, unlesbar oder kein dict = {}."""
    if not isinstance(roh, str) or not roh.startswith("{"):
        return {}
    try:
        m = json.loads(roh)
    except ValueError:
        return {}
    return m if isinstance(m, dict) else {}


def _json(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


class Preisladen:
    """Auslöser und ein Ablauf je Takt. Kein eigener Zustand: der Merker ist eine Entität."""

    MODUS, MAX = "single", 1

    def __init__(self, rollen: PreisRollen, einstellungen: PreisEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or PreisEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        self.komma = komma(logsprache(self.e.sprache))  # Zahlen stehen nur im Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 0, sekunden=60, versatz=50)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.preis, r.merker, r.halten, r.bis, r.vorher, r.ziel, r.modus, r.soc, r.reserve, r.prognose_heute,
               r.prognose_morgen, r.kalib, r.sperre, *r.backup, *r.netzstatus, r.voll_stufe, r.voll_zuletzt, r.voll_tage,
               r.voll_werte, r.voll_aussetzen, r.voll_merker, r.zp_stufe, r.zp_plan]
        return [x for x in ids if x]

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        return a

    # ---- Hilfen ------------------------------------------------------------------------------------------------------

    def _um(self, tag: date, hhmm: str, tz: Any) -> datetime:
        return datetime.combine(tag, dtime.fromisoformat(hhmm), tz)

    def fenster(self, j: datetime) -> tuple[int, int] | None:
        """Das Fenster, in dem ``j`` liegt: (Beginn, Ende) als Unix-Zeit, sonst None."""
        von, bis = self.e.von, self.e.bis
        if not (UHR.match(von) and UHR.match(bis)):
            return None
        for d in (0, 1):
            tag = j.date() - timedelta(days=d)
            a = self._um(tag, von, j.tzinfo)
            b = self._um(tag + timedelta(days=1 if bis <= von else 0), bis, j.tzinfo)
            if a <= j < b:
                return int(a.timestamp()), int(b.timestamp())
        return None

    def _voll_werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.voll_werte) if self.r.voll_werte else "unknown"
        werte = json.loads(t) if WERTE_MUSTER.match(t) else {}
        return werte if isinstance(werte, dict) else {}

    def _pruefzeit(self, w: Welt) -> str:
        v = self._voll_werte(w).get("u")
        return v + ":00" if isinstance(v, str) and UHR.match(v) else self.e.pruefzeit

    def _voll(self, w: Welt, von: int, bis: int) -> bool:
        """Will der Vollladen-Wächter zwischen ``von`` und ``bis`` laden? (Formel wie im Zeitplan.)"""
        r = self.r
        if not r.voll_stufe or w.zustand(r.voll_stufe) != ZP_AKTIV:
            return False
        last = 0 if UNBEKANNT.search(w.zustand(r.voll_zuletzt)) else zahl(w.attribut(r.voll_zuletzt, "timestamp"), 0)
        # 1.x 1.70.1: Tage wie der Wächter (B-155) ab dem Start seiner letzten Ladung, wenn er sie selbst voll geladen hat
        m = w.zustand(r.voll_merker) if r.voll_merker else "unknown"
        try:
            v = zahl(json.loads(m).get("t", 0), 0) if m.startswith("{") else 0
        except ValueError:  # 2.0 allein: ein kaputter Merker zählt wie keiner
            v = 0
        bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last
        tage = zahl(w.zustand(r.voll_tage), 14)
        skip = zahl(w.attribut(r.voll_aussetzen, "timestamp"), 0)
        j = w.jetzt()
        pz = dtime.fromisoformat(self._pruefzeit(w))
        n = neuer_versuch(self._voll_werte(w), self.e.neuer_versuch)  # B-156: Sperre „Neuer Versuch“ wie der Wächter
        for d in (-1, 0, 1, 2):
            c = datetime.combine(j.date() + timedelta(days=d), pz, j.tzinfo).timestamp()
            if von <= c < bis and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):
                return last > 0
        return False

    def _zeitplan(self, w: Welt, von: int, bis: int) -> list[tuple[int, int]]:
        """Zeitfenster des Zeitplans (Helfer „Aktiv“), die zwischen ``von`` und ``bis`` laufen."""
        r = self.r
        if not (r.zp_stufe and r.zp_plan) or w.zustand(r.zp_stufe) != ZP_AKTIV:
            return []
        j = w.jetzt()
        out = []
        for teil in w.zustand(r.zp_plan).split(";"):
            p = teil.split()
            if not (len(p) >= 3 and "aus" not in p and ZP_FENSTER.match(p[0])):
                continue
            a_t, e_t = p[0][:5], p[0][6:]
            for d in (-1, 0, 1, 2):
                tag = j.date() + timedelta(days=d)
                a = self._um(tag, a_t, j.tzinfo)
                b = self._um(tag + timedelta(days=0 if e_t > a_t else 1), e_t, j.tzinfo)
                if str(a.isoweekday()) in p[2] and a.timestamp() < bis and von < b.timestamp():
                    out.append((int(a.timestamp()), int(b.timestamp())))
        return out

    def _prognose(self, w: Welt, ende: int) -> tuple[float | None, str]:
        """PV-Prognose für den Tag des Fensterendes: (kWh oder None, Grund)."""
        r, j = self.r, w.jetzt()
        tag = datetime.fromtimestamp(ende - 1, j.tzinfo).date()
        if tag == j.date():
            eid, name = r.prognose_heute, self.tl["heute"]
            if eid and ist_zahl(w.zustand(eid)):
                mitternacht = datetime.combine(j.date(), dtime(0), j.tzinfo)
                g = w.gemeldet(eid)
                if g is not None and g < mitternacht:
                    return None, "prognose_alt"
        elif tag == j.date() + timedelta(days=1):
            eid, name = r.prognose_morgen, self.tl["morgen"]
        else:
            return None, "prognose"
        if not eid or not ist_zahl(w.zustand(eid)):
            return None, "prognose:" + name
        return zahl(w.zustand(eid)), ""

    def _grund(self, key: str, **kw: Any) -> str:
        if key.startswith("prognose:"):
            return self.tl["gruende"]["prognose"].format(tag=key.split(":", 1)[1])
        return self.tl["gruende"][key].format(**kw)

    def _log(self, text: str) -> Logbuch:
        return Logbuch(self.tl["log"], (self.tl["beob"] if self.e.beobachten else "") + text, self.r.merker)

    def _merker(self, d: dict) -> Aufruf:
        return Aufruf("text.set_value", self.r.merker, {"value": _json(d)})

    # ---- Ablauf ------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901
        r, t = self.r, self.tl
        j = w.jetzt()
        jetzt = int(j.timestamp())
        halten = w.zustand(r.halten)
        roh = w.zustand(r.merker)
        if halten not in ("on", "off") or roh in ("unavailable",) or not w.gibt_es(r.merker):
            return  # nach einem Neustart erst, wenn alles da ist
        m = merker_lesen(roh)
        s = m.get("s", "")
        m_f, m_a, m_e = ganz(m.get("f", 0), 0), ganz(m.get("a", 0), 0), ganz(m.get("e", 0), 0)
        bis_attr = zahl(w.attribut(r.bis, "timestamp"), 0)

        # ---------- 1) Er hat Laden & Halten gestartet: auf das Ende achten ----------
        if s == "an":
            geaendert = w.geaendert(r.halten)
            # Probelauf: Laden & Halten läuft nicht wirklich, im Schatten bleibt es an – 30 s nach dem Blockende so
            # weitermachen, als hätte es dort beendet (sonst jede beobachtete Nacht „Achtung … nicht beendet“), und den
            # Schalter im Schatten wieder aus (sonst hieße es in der nächsten Nacht „Laden & Halten läuft schon“)
            probe_ende = self.e.beobachten and halten == "on" and jetzt >= m_e + 30
            if probe_ende:
                yield Aufruf("input_boolean.turn_off", r.halten, {})
            seit = w.geaendert(r.modus) if w.zustand(r.modus) == AUTOMATIK else None
            if (halten == "off" and geaendert is not None and (j - geaendert).total_seconds() >= 30
                    and seit is not None and (j - seit).total_seconds() >= 30) or probe_ende:
                m_z, m_g = zahl(m.get("z", 0), 0), zahl(m.get("g", 0), 0)
                zurueck = m_z >= 10 and zahl(w.zustand(r.ziel), 0) == m_g
                if zurueck:
                    yield Aufruf("input_number.set_value", r.ziel, {"value": m_z})
                yield self._merker({**m, "s": "fertig"})
                yield self._log(t["beendet"] + (t["zurueck"].format(z=int(m_z)) if zurueck else ""))
            elif halten == "on" and m_e + WARNUNG <= jetzt < m_e + WARNUNG + 60 and bis_attr <= jetzt:
                yield self._log(t["nicht_beendet"])
            elif halten == "on" and jetzt >= m_e + FREIGABE:
                yield self._merker({**m, "s": "fertig"})
                yield self._log(t["frei"])
            return

        # ---------- 2) Geplant: am Blockbeginn einmal entscheiden ----------
        if s == "plan" and m_e > jetzt - FREIGABE:
            if jetzt < m_a:
                return
            soc_txt = w.zustand(r.soc)
            if not (ist_zahl(w.zustand(r.reserve)) and ist_zahl(soc_txt)
                    and w.zustand(r.modus) not in ("unavailable", "unknown")):
                if jetzt < m_e - KURZ:
                    return  # noch nicht lesbar: nächste Minute
                grund = "kurz"
            elif (halten == "off" and (zahl(w.zustand(r.vorher), 0) >= 5 or w.zustand(r.sperre) == "on")
                  and jetzt < m_e - KURZ):
                return  # Laden & Halten räumt noch auf; mit hängender Entladesperre lehnte es den Start ab (B-206)
            else:
                soc = zahl(soc_txt, 0)
                ziel = ganz(m.get("g", self.e.ziel), self.e.ziel)
                modus = w.zustand(r.modus)
                notstrom = (any(w.zustand(x) == "on" for x in r.backup)
                            or any(w.zustand(x) in NETZ_AUS for x in r.netzstatus))
                grund = ("halten" if halten == "on" else "modus" if modus != AUTOMATIK else "notstrom" if notstrom
                         else "kalib" if r.kalib and w.zustand(r.kalib) == "on" else "kurz" if m_e - jetzt < KURZ
                         else "erreicht" if soc >= ziel - 0.5 else "")
            if grund:
                modus = helferwert(w.zustand(r.modus), self.e.sprache)  # im englischen Text englisch, wie im Zeitplan
                yield self._merker({**m, "s": "aus", "w": grund})
                yield self._log(t["aussetzen"].format(grund=self._grund(
                    grund, modus=modus, soc=_zahl_text(zahl(w.zustand(r.soc), 0), self.komma))))
                return
            vorher_ziel = zahl(w.zustand(r.ziel), 80)
            yield self._merker({**m, "s": "an", "z": vorher_ziel, "g": ziel})
            yield Aufruf("input_number.set_value", r.ziel, {"value": ziel})
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": m_e})
            yield Aufruf("input_boolean.turn_on", r.halten, {})
            yield self._log(t["wuerde_starten" if self.e.beobachten else "startet"].format(
                ziel=ziel, bis=zeit_text(w, m_e, "%H:%M"), soc=_zahl_text(soc, self.komma)))
            return

        # ---------- 3) Neues Fenster: einmal planen ----------
        f = self.fenster(j)
        if f is None or m_f == f[0]:
            return
        f_a, f_e = f
        if f_e - jetzt < KURZ:
            return
        neu = {"f": f_a}
        prog, pg = self._prognose(w, f_e)
        if pg == "prognose_alt" and jetzt < f_a + 3600:
            return  # der Sensor springt um Mitternacht erst mit seiner nächsten Abfrage um: bis zu einer Stunde warten
        einheit = w.attribut(r.preis, "unit_of_measurement")
        einheit = einheit if isinstance(einheit, str) else None
        grund, kw = "", {}
        if pg:
            grund = pg
        elif prog is not None and prog >= self.e.prognose_max:
            grund, kw = "sonnig", {"prog": _zahl_text(prog, self.komma), "max": _zahl_text(self.e.prognose_max, self.komma)}
        elif self._voll(w, jetzt, f_e):
            grund = "voll"
        if not grund:
            attrs = {}
            for k in (self.e.attribut,) if self.e.attribut else (*[x for p in LISTEN_ATTRIBUTE for x in p if x],
                                                                    *ZAHLEN_ATTRIBUTE):
                v = w.attribut(r.preis, k)
                if v is not None:
                    attrs[k] = v
            slots = preisliste(attrs, self.e.attribut, j)
            if not slots:
                grund = "preise"
            else:
                sek = int(round(self.e.stunden * 3600))
                frei = guenstigster_block(slots, jetzt, f_e, sek)
                block = guenstigster_block(slots, jetzt, f_e, sek, self._zeitplan(w, jetzt, f_e)) if frei else None
                h = _zahl_text(self.e.stunden, self.komma, 2)
                if frei is None:
                    grund, kw = "luecke", {"h": h}
                elif block is None:
                    grund = "zeitplan"
                else:
                    nach = [Slot(max(x.a, block.e), x.e, x.p) for x in slots if x.e > block.e]
                    mittel = _mittel(nach)
                    if mittel is None:
                        grund = "vergleich"
                    else:
                        proz = (mittel - block.p) / abs(mittel) * 100 if mittel else 0.0
                        kw = {"preis": preis_text(block.p, einheit, self.komma),
                              "mittel": preis_text(mittel, einheit, self.komma),
                              "proz": _zahl_text(max(proz, 0), self.komma, 0),
                              "min": _zahl_text(self.e.abstand, self.komma, 0)}
                        if block.p > mittel - abs(mittel) * self.e.abstand / 100:
                            grund = "abstand"
                        elif self.e.preis_max is not None and block.p > self.e.preis_max:
                            grund = "teuer"
                            kw["max"] = preis_text(self.e.preis_max, einheit, self.komma)
                        else:
                            neu.update({"s": "plan", "a": block.a, "e": block.e, "g": int(self.e.ziel),
                                        "p": round(block.p, 6)})
                            yield self._merker(neu)
                            yield self._log(t["plant"].format(
                                von=zeit_text(w, block.a, "%H:%M"), bis=zeit_text(w, block.e, "%H:%M"),
                                ziel=int(self.e.ziel), preis=kw["preis"], proz=kw["proz"],
                                prog=_zahl_text(prog or 0, self.komma)))
                            return
        yield self._merker({**neu, "s": "aus", "w": grund.split(":")[0]})
        yield self._log(t["aussetzen"].format(grund=self._grund(grund, **kw)))
