"""Spitzen kappen ohne Web-Zugang ohne Home Assistant (Z-117 im Backlog 2.0). Experimentell, an keinem Wechselrichter getestet.

Übertragen aus dem Blueprint ``fronius_akku_spitzen_modbus(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``7ff9eae`` (Paket
1.79.5; 1.x B-172). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/spitzen_modbus_s1.py`` fährt
Blueprint und Ablauf durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

**Was es tut:** Unter einem Ladestand („Vorrat“) ist das Entladen gesperrt (``block_discharging``), der Rest bleibt für Spitzen.
Braucht das Haus mehr als die Obergrenze, wechselt es auf „Entladen begrenzen“ (``discharge_limit``) und lässt den Akku gerade so
viel liefern, dass aus dem Netz höchstens die Obergrenze kommt. Alles über den Speicher-Steuermodus, also Modbus – ohne den
Web-Zugang, den „Netzziel“ braucht. Obergrenze (``l``) und Monate (``m``) kommen aus dem Text-Helfer „Einstellungen Lastspitzen“,
die Monatsspitze aus dem Helfer von „Lastspitzen“.

**Merker** (JSON, höchstens 120 Zeichen), leer = nichts: ``s`` „an“ = Sperre oder Begrenzung ist von hier, „beob“ = nur beobachtet ·
``m`` „r“ = Ruhe (Entladen gesperrt), „k“ = kappt gerade eine Spitze mit ``w`` Watt · ``t`` = Zeit des letzten Befehls · ``u`` = seit
wann weniger reicht · ``f`` = letzte Meldung über einen Fehler. ``w`` bei Ruhe = diese Zahl ließ sich zuletzt nicht setzen.

**Eigene Befehle, die zu spät ankommen:** Ein Befehl kann noch unterwegs sein, wenn eine andere Funktion schon übernommen hat, und
stellt den Wechselrichter dann wieder um. Darum wird der Merker frühestens 150 s nach dem letzten Befehl geleert; taucht die Sperre
bis dahin auf, löst sie der Auslöser „wr“ oder der nächste Takt. **Absturz:** Am Beginn (vor dem ersten Befehl) und am Ende wird der
Merker gleich gesichert (``SICHERN``).

**Nur in 2.0:** ``ein`` und ``vorrat`` ersetzen den Schalter ``kd`` und den Vorrat ``s`` aus dem Helfer. Die Karte von 1.x zeigt beide
unter 2.0 nicht, sie stehen hier im Dialog. ``None`` = wie im Blueprint aus dem Helfer. ``ka`` = 1 („Spitzen kappen“ über den
Web-Zugang) schließt diese Funktion in beiden Fällen aus.

**Wie Home Assistant (mode: queued, max: 3):** Die Bedingung gilt beim Auslösen (Schnappschuss), alles andere liest der Lauf selbst,
vor jedem Befehl neu.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
from typing import Any

from .ablauf import (SICHERN, Aufruf, Ausloeser, AufStart, AufTakt, AufVorlage, AufZustand, Lauf, Logbuch, Meldung, Pause, Warte, Welt,
                     ganz, ist_zahl, kurz_weg, runden, watt, zahl)
from .sprachen import ZEICHEN, basis, helferwert, komma, logsprache, sprache, texte

AKTIV, BEOBACHTEN = "Aktiv", "Nur beobachten"  # Werte des Helfers „Stufe Lastspitzen“ (auch englisch)
AUTOMATIK = "Automatik"
MONATE = [1, 2, 3, 10, 11, 12]
INSELNETZ = ("off_grid", "off_grid_operating")
NICHT_DA = ("unavailable", "unknown", "none", "")
SICHER_S = 150  # so lange kann noch ein eigener Befehl unterwegs sein
NIE = 999999  # „seit wann“ einer Entität, die es nicht gibt

# Schalter „ohne Web-Zugang“ (kd) im Text der Karte – so lässt er sich auch vor jedem Schreiben frisch prüfen
_KD_AN = re.compile(r'"kd" *: *1 *[,}]')
_S_AN = re.compile(r'"s" *: *"an"')
_S_IRGENDWAS = re.compile(r'"s" *: *"(an|beob)"')
_M_RUHE = re.compile(r'"m" *: *"r"')
_F_DA = re.compile(r'"f" *:')
_NETZZIEL_DA = re.compile(r'"w" *: *-?[1-9]')
_VORRAT = re.compile(r'"s" *: *([0-9.]+)')
_GRENZE = re.compile(r'"l" *: *([0-9.]+)')
_MONATE = re.compile(r'"m" *: *\[([0-9, ]*)')
_SCHLUESSEL = re.compile(r"[A-Za-z0-9_]+")
_TEXT = re.compile(r"[A-Za-z0-9 _.:+-]*")

TEXTE = {
    "de": {
        "log": "Akku Spitzen ohne Web",
        "titel": "Akku – Spitzen ohne Web",
        "l_notstrom": "Stromausfall",
        "l_stufe": "Stufe „{stufe}“",
        "l_aus": "ausgeschaltet",
        "l_monat": "Monat nicht ausgewählt",
        "l_hand": "Handbetrieb",
        "l_halten": "Laden & Halten läuft",
        "l_soc": "Ladestand nicht lesbar",
        "l_netz": "Netzleistung nicht lesbar",
        "l_voll": "Vorrat wieder voll",
        "l_modus": "Akku-Modus „{modus}“",
        "l_bremse": "Lade-Bremse greift ein",
        "l_kalib": "Kalibrierhilfe greift ein",
        "f_halten": "Laden & Halten übernimmt",
        "f_kalib": "Kalibrierhilfe übernimmt",
        "f_bremse": "Lade-Bremse übernimmt",
        "f_wr": "Steuermodus „{wr}“",
        "wieder_auto": "Wechselrichter steht wieder auf „{opt}“",
        "h_helfer": "Der Helfer „{merker}“ fehlt. In der Akku-Steuerung „Helfer anlegen“ wählen.",
        "h_dialog": "Der Helfer „{merker}“ fehlt. Wie du ihn anlegst, steht im Dialog „Spitzen kappen ohne Web-Zugang“.",
        "h_option": "Der Speicher-Steuermodus kennt die Option „{opt}“ nicht.",
        "h_fremd": "Der Speicher-Steuermodus steht auf „{wr}“, und keine Automation hat das vermerkt. Hast du das nicht selbst "
                   "eingestellt, stelle ihn auf „{opt}“.",
        "lage": "Ladestand {soc}",
        "ruhe": "gesperrt (Vorrat {vorrat} %){zusatz}",
        "ruhe_p": ", Akku-Leistung nicht lesbar",
        "ruhe_vorbei": ", Spitze vorbei",
        "spitze": "(Spitze: Bedarf {bedarf} kW, Grenze {grenze} kW)",
        "geloest": "gelöst ({grund}) · {lage}",
        "auto_nein": "Achtung: Der Speicher-Steuermodus ließ sich nicht zurück auf „{opt}“ stellen (steht auf „{ist}“). Der Akku "
                     "entlädt weiter nicht oder nur begrenzt. Neuer Versuch jede Minute.",
        "begrenzt": "begrenzt das Entladen: {ruhe} · {lage}",
        "begrenzt_auf": "begrenzt das Entladen auf {kw} kW {spitze} · {lage}",
        "zahl_nein": "Achtung: Die Entladebegrenzung ließ sich nicht auf {w} W stellen (steht auf {ist}). Das Entladen wird wieder "
                     "gesperrt, neuer Versuch in 30 Minuten.",
        "modus_nein": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“). Neuer Versuch jede "
                      "Minute.",
        "wuerde": "würde das Entladen begrenzen: {ruhe} (nur beobachtet) · {lage}",
        "wuerde_auf": "würde das Entladen begrenzen: auf {kw} kW {spitze} (nur beobachtet) · {lage}",
        "melden": "Achtung: Spitzen werden nicht gekappt. {hindernis}",
    },
    "en": {
        "log": "Battery peaks without web",
        "titel": "Battery – peaks without web",
        "l_notstrom": "power outage",
        "l_stufe": "stage “{stufe}”",
        "l_aus": "switched off",
        "l_monat": "month not selected",
        "l_hand": "manual mode",
        "l_halten": "Charge & hold is running",
        "l_soc": "state of charge not readable",
        "l_netz": "grid power not readable",
        "l_voll": "state of charge is high enough again",
        "l_modus": "battery mode “{modus}”",
        "l_bremse": "charge brake is intervening",
        "l_kalib": "calibration aid is intervening",
        "f_halten": "Charge & hold takes over",
        "f_kalib": "calibration aid takes over",
        "f_bremse": "charge brake takes over",
        "f_wr": "control mode “{wr}”",
        "wieder_auto": "inverter is back on “{opt}”",
        "h_helfer": "The helper “{merker}” is missing. Choose “Create helpers” in the battery control.",
        "h_dialog": "The helper “{merker}” is missing. The dialog “Cap peaks without web access” shows how to create it.",
        "h_option": "The storage control mode does not know the option “{opt}”.",
        "h_fremd": "The storage control mode is “{wr}”, and no automation has recorded this. If you did not set it yourself, set it "
                   "to “{opt}”.",
        "lage": "state of charge {soc}",
        "ruhe": "blocked ({vorrat} % kept for peaks){zusatz}",
        "ruhe_p": ", battery power not readable",
        "ruhe_vorbei": ", peak over",
        "spitze": "(peak: demand {bedarf} kW, limit {grenze} kW)",
        "geloest": "released ({grund}) · {lage}",
        "auto_nein": "Warning: the storage control mode could not be set back to “{opt}” (it is “{ist}”). The battery still does not "
                     "discharge, or only to a limited extent. The automation retries every minute.",
        "begrenzt": "limits discharging: {ruhe} · {lage}",
        "begrenzt_auf": "limits discharging to {kw} kW {spitze} · {lage}",
        "zahl_nein": "Warning: the discharge limit could not be set to {w} W (it is {ist}). Discharging is being blocked again, next "
                     "attempt in 30 minutes.",
        "modus_nein": "Warning: the storage control mode could not be set to “{opt}” (it is “{ist}”). The automation retries every "
                      "minute.",
        "wuerde": "would limit discharging: {ruhe} (observed only) · {lage}",
        "wuerde_auf": "would limit discharging: to {kw} kW {spitze} (observed only) · {lage}",
        "melden": "Warning: peaks are not being capped. {hindernis}",
    },
}


@dataclass(frozen=True)
class SpitzenModbusRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    netzleistung: str  # Leistung am Netzanschluss (W oder kW, + = Bezug)
    steuermodus: str  # select „Speicher-Steuermodus“
    entladegrenze: str  # number „Entladebegrenzung“ (nur bei „discharge_limit“ lesbar)
    soc: str  # Ladestand (%)
    leistung: str  # Akku-Leistung (W oder kW, + = Entladen)
    stufe: str  # Helfer „Stufe Lastspitzen“
    werte: str  # Text-Helfer „Einstellungen Lastspitzen“ (schreibt die Karte)
    monate: str  # Text-Helfer mit den höchsten Viertelstunden (schreibt „Lastspitzen“)
    merker: str  # Text-Helfer „Merker Spitzen ohne Web“ (schreibt diese Funktion)
    modus: str  # Akku-Modus der Steuerung
    halten: str  # Schalter „Laden & Halten“
    halte_sperre: str | None = None  # Merker „Laden & Halten sperrt das Entladen“
    bremse: str | None = None  # Merker „Lade-Bremse greift ein“
    kalib: str | None = None  # Merker „Kalibrierhilfe greift ein“
    netzziel: str | None = None  # Text-Helfer „Merker Netzziel“
    handbetrieb: str | None = None  # Zeitpunkt, bis zu dem Handbetrieb gilt
    backup: tuple[str, ...] = ()  # Binärsensoren „Notstrom an“
    netzstatus: tuple[str, ...] = ()  # Sensoren mit off_grid / off_grid_operating


@dataclass(frozen=True)
class SpitzenModbusEinstellungen:
    ein: bool | None = None  # None = Schalter „kd“ im Helfer (wie im Blueprint)
    vorrat: float | None = None  # None = „s“ im Helfer (wie im Blueprint)
    opt_auto: str = "auto"
    opt_grenze: str = "discharge_limit"
    opt_sperren: str = "block_discharging"
    freigabe: float = 12800  # Entladebegrenzung beim Lösen (W)
    skript: str | None = None  # Dienst nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
    sprache: str = "de"


def _json(d: dict) -> str:
    """``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def _einfach(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and _TEXT.fullmatch(v) is not None)


def _reihe(v: Any) -> bool:
    """Liste aus Zahlen oder aus Listen von Zahlen (wie das Muster im Blueprint)."""
    nur_zahlen = lambda x: isinstance(x, list) and all(isinstance(y, (int, float)) and not isinstance(y, bool) for y in x)  # noqa: E731
    return nur_zahlen(v) or (isinstance(v, list) and all(nur_zahlen(x) for x in v))


def lesen(t: str, listen: bool = False) -> dict:
    """Merker oder Einstellungen. Nur, was sicher gültiges JSON in der vereinbarten Form ist – alles andere gilt als leer (1.x B-035)."""
    if not t.lstrip(" ").startswith("{"):
        return {}
    try:
        d = json.loads(t, parse_constant=lambda _x: math.nan)
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    for k, v in d.items():
        if not _SCHLUESSEL.fullmatch(k) or (isinstance(v, float) and not math.isfinite(v)):  # NaN, Infinity, 1e999
            return {}
        if not (_einfach(v) or (listen and _reihe(v))):
            return {}
    return d


def _vorrat(wert: Any) -> float:
    return min([max([zahl(wert, 20), 10]), 50])


class SpitzenModbus:
    """Auslöser, Bedingung beim Auslösen und ein Ablauf. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 3

    def __init__(self, rollen: SpitzenModbusRollen, einstellungen: SpitzenModbusEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or SpitzenModbusEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        r = rollen
        # Steht einer davon auf „an“, wird nichts gesperrt oder begrenzt
        self.stopper = tuple(e for e in (r.halten, r.halte_sperre, r.bremse, r.kalib, *r.backup) if e)

    def ausloeser(self) -> list:
        r = self.r
        return [
            # zur Sekunde 20: nicht zugleich mit Lade-Bremse, Kalibrierhilfe, Lastspitzen und Netzziel (0 und 30) und Lade-Grenze (15 und 45)
            AufTakt("takt", 1, sekunden=60, versatz=20),
            AufZustand("stufe", (r.stufe, r.werte), nur_zustand=True),
            AufZustand("umfeld", tuple(e for e in (r.modus, r.halten, r.handbetrieb) if e), nur_zustand=True),
            # Steuermodus umgestellt – von einer anderen Funktion oder durch einen eigenen Befehl, der zu spät ankam
            AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=10),
            AufVorlage("notstrom", self._notstrom),
            AufStart("start"),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.netzleistung, r.steuermodus, r.entladegrenze, r.soc, r.leistung, r.stufe, r.werte, r.monate, r.merker, r.modus, r.halten,
               r.halte_sperre, r.bremse, r.kalib, r.netzziel, r.handbetrieb, *r.backup, *r.netzstatus]
        return [e for e in ids if e]

    # ---- gemeinsame Fragen --------------------------------------------------------------------------------------------

    def _notstrom(self, w: Welt) -> bool:
        return any(w.zustand(e) == "on" for e in self.r.backup) or self._insel(w)

    def _insel(self, w: Welt) -> bool:
        return any(w.zustand(e) in INSELNETZ for e in self.r.netzstatus)

    def _gestoppt(self, w: Welt) -> bool:
        return any(w.zustand(e) == "on" for e in self.stopper)

    def _ein(self, w: Welt) -> bool:
        return self.e.ein if self.e.ein is not None else _KD_AN.search(w.zustand(self.r.werte)) is not None

    def _seit(self, w: Welt, e: str | None) -> float:
        """Sekunden seit der letzten Änderung (nach einem Neustart von Home Assistant zählt es neu – das ist die sichere Seite)."""
        g = w.geaendert(e) if e else None
        return NIE if g is None else (w.jetzt() - g).total_seconds()

    def _noch_frei(self, w: Welt) -> bool:
        """Vor jedem Befehl: Stufe, Schalter, Akku-Modus, eigener Merker und die Merker der anderen neu gelesen."""
        r, e = self.r, self.e
        return (w.zustand(r.stufe) == AKTIV and self._ein(w) and w.zustand(r.modus) == AUTOMATIK
                and _S_AN.search(w.zustand(r.merker)) is not None
                and w.zustand(r.steuermodus) in (e.opt_auto, e.opt_sperren, e.opt_grenze) and not self._gestoppt(w) and not self._insel(w))

    def _darf_loesen(self, w: Welt, notstrom: bool) -> bool:
        """Vor jedem Befehl beim Lösen: Gehört die Sperre oder Begrenzung noch uns? Fängt gerade ein anderer an, ihm den Vortritt lassen."""
        r, e = self.r, self.e
        wr = w.zustand(r.steuermodus)
        if wr not in (e.opt_sperren, e.opt_grenze) or w.zustand(r.halte_sperre if wr == e.opt_sperren else r.kalib) == "on":
            return False
        if notstrom:
            return True
        modus = w.zustand(r.modus)
        if not (modus == AUTOMATIK or not w.gibt_es(r.modus) or self._seit(w, r.modus) >= 60):
            return False
        return (w.zustand(r.halte_sperre) != "on" or modus not in (AUTOMATIK, "unavailable", "unknown")
                or self._seit(w, r.halte_sperre) >= 600)

    # ---- Schnappschuss beim Auslösen: gibt es etwas zu tun? -----------------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        """Sonst schreibt Home Assistant jede Minute „ausgelöst“ ins Logbuch. In Ruhe (alles steht, keine Spitze, zuletzt kein Fehler) reicht ein
        Blick alle 5 Minuten. Das gilt für den Moment des Auslösens; alles, wonach geschrieben wird, liest der Lauf selbst neu."""
        r, e = self.r, self.e
        t, text, soc = w.zustand(r.merker), w.zustand(r.werte), w.zustand(r.soc)
        if e.vorrat is not None:
            s = _vorrat(e.vorrat)
        else:
            m = _VORRAT.search(text)
            s = _vorrat(m[1] if m else 20)
        if _S_IRGENDWAS.search(t) is None:
            if not (self._ein(w) and w.zustand(r.stufe) in (BEOBACHTEN, AKTIV)):
                return None
            if a.id in ("stufe", "start"):
                return a
            if not (a.id == "takt" and ist_zahl(soc) and float(soc) < s and w.zustand(r.steuermodus) == e.opt_auto
                    and w.zustand(r.modus) == AUTOMATIK and not self._gestoppt(w)):
                return None
            m = _MONATE.search(text)
            return a if m is None or str(w.jetzt().month) in m[1].replace(" ", "").split(",") else None
        if a.id != "takt" or w.jetzt().minute % 5 == 0 or _F_DA.search(t) is not None:
            return a
        aktiv = _S_AN.search(t) is not None
        m = _GRENZE.search(text)
        ruhig = (_M_RUHE.search(t) is not None and w.zustand(r.steuermodus) == (e.opt_sperren if aktiv else e.opt_auto)
                 and w.zustand(r.stufe) == (AKTIV if aktiv else BEOBACHTEN) and self._ein(w) and w.zustand(r.modus) == AUTOMATIK
                 and not self._gestoppt(w) and ist_zahl(soc) and float(soc) < s + 3 and ist_zahl(w.zustand(r.netzleistung))
                 and watt(w, r.netzleistung) + watt(w, r.leistung) <= max([zahl(m[1] if m else 2000, 2000), 500]))
        return None if ruhig else a

    # ---- Texte ------------------------------------------------------------------------------------------------------

    def _z1(self, x: float, lang: str) -> str:
        """Eine Nachkommastelle, ohne „,0“."""
        s = str(round(float(x), 1))
        return s.replace(".", ",").replace(",0", "") if komma(lang) else s.replace(".0", "")

    def _satz(self, t: dict, lang: str, was: tuple) -> str:
        """Grund oder Hindernis als Text: (Schlüssel, Werte)."""
        key, werte = was
        if key == "l_stufe":
            werte = {"stufe": helferwert(werte["stufe"], lang)}
        elif key == "l_modus":
            werte = {"modus": helferwert(werte["modus"], lang)}
        elif key == "h_option":
            auf, zu = ZEICHEN[basis(sprache(lang))]  # steht im Satz schon in Anführungszeichen
            werte = {"opt": f"{zu}, {auf}".join(werte["opt"])}
        return t[key].format(**werte)

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e, tl = self.r, self.e, self.tl
        ll = logsprache(e.sprache)
        st = w.zustand

        # ---- Einstellungen und Grenze ----
        text = st(r.werte)
        werte = lesen(text, listen=True)
        # Nur in 2.0 (Schalter im Dialog): ein noch leerer Helfer heißt „Vorgaben der Karte“. „Spitzen kappen“ über den Web-Zugang schließt aus
        lesbar = len(werte) > 0 or (e.ein is True and w.gibt_es(r.werte) and text.strip() in ("", "unknown", "{}"))
        an = lesbar and self._ein(w) and ganz(werte.get("ka", 0), 0) != 1
        vorrat = _vorrat(e.vorrat if e.vorrat is not None else werte.get("s", 20))
        monate = werte["m"] if isinstance(werte.get("m"), list) else MONATE
        # höchste Viertelstunde dieses Monats in W (0 = kein Eintrag): Sie ist schon zu bezahlen und muss nicht mehr verteidigt werden
        muster = re.compile("^" + w.jetzt().strftime("%y%m") + r":[0-9.]+:[0-9]{6}$")
        eintraege = [x for x in st(r.monate).split() if muster.match(x)]
        kw = zahl(eintraege[0].split(":")[1], 0) if eintraege else 0
        monatsspitze = runden(kw * 1000) if 0 < kw < 100 else 0
        grenze = max([min([zahl(werte.get("l", 2000), 2000), 50000]), 500, monatsspitze])
        a_stufe, a_wr, a_hand = st(r.stufe), st(r.steuermodus), st(r.handbetrieb)
        merker_text = st(r.merker)
        a_bedarf = watt(w, r.netzleistung) + watt(w, r.leistung) if ist_zahl(st(r.netzleistung)) else None
        warten = (a.id == "takt" and a_bedarf is not None and a_bedarf > grenze and _M_RUHE.search(merker_text) is not None
                  and a_wr == (e.opt_sperren if _S_AN.search(merker_text) else e.opt_auto))
        # ---- In Ruhe und das Haus braucht zu viel: 40 s abwarten (Wasserkocher). Ein harter Grund beendet das Warten sofort. ----
        gewartet = False
        if warten:
            fertig = yield Warte(lambda: (st(r.stufe) != a_stufe or not self._ein(w) or st(r.modus) != AUTOMATIK or st(r.steuermodus) != a_wr
                                          or st(r.handbetrieb) != a_hand or self._gestoppt(w) or self._insel(w)), 40)
            gewartet = not fertig

        # ---- alles neu lesen und entscheiden ----
        jetzt = int(w.jetzt().timestamp())
        monat = w.jetzt().month
        stufe = st(r.stufe)
        merker = lesen(st(r.merker))
        m_s = merker.get("s") if merker.get("s") in ("an", "beob") else ""
        m_m = "k" if merker.get("m") == "k" else "r"
        m_w = max([ganz(merker.get("w", 0), 0), 500]) if m_m == "k" else 0
        m_t = ganz(merker.get("t", 0), 0)
        m_u = ganz(merker.get("u", 0), 0)
        # letzte Meldung über einen Fehler, solange sie keine 30 Minuten alt ist (0 = es darf wieder gemeldet werden)
        m_f = ganz(merker.get("f", 0), 0)
        m_f = m_f if jetzt - m_f < 1800 else 0
        alter = abs(jetzt - m_t)
        # Kann noch ein eigener Befehl unterwegs sein? Dann den Merker behalten (siehe oben)
        sicher = alter >= SICHER_S
        wr = st(r.steuermodus)
        wr_da = wr not in NICHT_DA
        eigen = wr in (e.opt_sperren, e.opt_grenze)
        g = w.geaendert(r.steuermodus)
        wr_zeit = g.timestamp() if g is not None else 0
        zahl_wert = zahl(st(r.entladegrenze), -1)
        zahl_da = ist_zahl(st(r.entladegrenze))
        # Höchstwert der Zahl nur, solange sie verfügbar ist (0 = unbekannt)
        maxw = zahl(w.attribut(r.entladegrenze, "max"), 0) if zahl_da else 0
        # erst kurz (keine 15 min) nicht lesbar: Solange bleibt, was eingestellt ist, und nichts Neues beginnt (1.x B-238)
        soc_kurz, netz_kurz, p_kurz = kurz_weg(w, r.soc), kurz_weg(w, r.netzleistung), kurz_weg(w, r.leistung)
        helfer_weg = [x for x in (r.stufe, r.werte, r.modus) if st(x) == "unavailable" and self._seit(w, x) < 900]
        # Ladestand nur verwenden, solange er frisch ist (ein eingefrorener Wert hielte die Sperre endlos)
        gemeldet = w.gemeldet(r.soc)
        soc = (float(st(r.soc)) if ist_zahl(st(r.soc)) and gemeldet is not None and (w.jetzt() - gemeldet).total_seconds() < 3600
               else None)
        netz = watt(w, r.netzleistung) if ist_zahl(st(r.netzleistung)) else None
        p = watt(w, r.leistung) if ist_zahl(st(r.leistung)) else None
        # Bedarf = was das Haus über die Sonne hinaus braucht. Er bleibt gleich, wenn der Akku liefert – so pendelt nichts. Ohne Akku-Leistung
        # zählt in Ruhe die Netzleistung allein (der Akku liefert dann ja nichts), aber nur für 15 Minuten.
        if netz is not None and p is not None:
            bedarf = netz + p
        else:
            bedarf = netz if netz is not None and m_s == "an" and m_m == "r" and p_kurz else None
        # so viel soll der Akku davon liefern: in Stufen von 500 W aufgerundet, höchstens das Maximum der Zahl
        soll = math.ceil((bedarf - grenze) / 500) * 500 if bedarf is not None and bedarf > grenze else 0
        if maxw >= 500:
            soll = int(min([soll, maxw]))
        modus = st(r.modus)
        modus_fremd = modus != AUTOMATIK and r.modus not in helfer_weg
        halten, halte_sperre = st(r.halten) == "on", st(r.halte_sperre) == "on"
        bremse, kalib = st(r.bremse) == "on", st(r.kalib) == "on"
        h = w.attribut(r.handbetrieb, "timestamp")
        hand = isinstance(h, (int, float)) and not isinstance(h, bool) and h > jetzt
        notstrom = self._notstrom(w)
        seit = lambda x: int(self._seit(w, x))  # noqa: E731

        # ---- Gründe zum Lösen ----
        ende: tuple | None = None
        if notstrom:
            ende = ("l_notstrom", {})
        elif stufe != AKTIV and not (m_s == "beob" and stufe == BEOBACHTEN) and r.stufe not in helfer_weg:
            ende = ("l_stufe", {"stufe": stufe})
        elif not an and r.werte not in helfer_weg:
            ende = ("l_aus", {})
        elif an and monat not in monate:
            ende = ("l_monat", {})
        elif hand:
            ende = ("l_hand", {})
        elif halten and seit(r.halten) >= 300:
            ende = ("l_halten", {})
        elif soc is None and not soc_kurz:
            ende = ("l_soc", {})
        elif netz is None and not netz_kurz:
            ende = ("l_netz", {})
        elif soc is not None and soc >= vorrat + 3:
            ende = ("l_voll", {})
        grund = ende
        if grund is None:
            if modus_fremd:
                grund = ("l_modus", {"modus": modus})
            elif bremse:
                grund = ("l_bremse", {})
            elif kalib:
                grund = ("l_kalib", {})
            elif halte_sperre:
                grund = ("l_halten", {})
        # Gehört der Steuermodus jetzt einem anderen? Dann nichts schreiben: Ein „auto“ höbe dessen Einstellung auf. Den Merker von Laden &
        # Halten gibt es schon, bevor es sperrt – solange noch die eigene Begrenzung steht, bleibt der eigene Merker darum an.
        fremd: tuple | None = None
        if not wr_da:
            pass
        elif halte_sperre and wr != e.opt_grenze:
            fremd = ("f_halten", {})
        elif kalib and wr == e.opt_grenze:
            fremd = ("f_kalib", {})
        elif modus_fremd and not eigen:
            fremd = ("l_modus", {"modus": modus})
        elif bremse and not eigen:
            fremd = ("f_bremse", {})
        elif not eigen and wr != e.opt_auto:
            fremd = ("f_wr", {"wr": wr})
        # Eine andere Funktion fängt gerade erst an und stellt gleich selbst um: kurz Vorrang lassen. Steht die eigene Sperre oder Begrenzung
        # danach immer noch (der eigene Befehl kam zuletzt an), wird sie gelöst. Sonst lüde der Akku bei „Laden aus Netz“ nicht.
        vorrang = not notstrom and ((modus_fremd and min([seit(r.modus), seit(r.steuermodus)]) < 60) or (bremse and seit(r.bremse) < 90)
                                    or (kalib and seit(r.kalib) < 90) or (halte_sperre and not modus_fremd and seit(r.halte_sperre) < 600))

        # ---- Beginn: nur, wenn sonst nichts läuft und schon eine Weile Ruhe ist ----
        optionen = w.attribut(r.steuermodus, "options")
        fehlende = ([o for o in (e.opt_auto, e.opt_sperren, e.opt_grenze) if o not in optionen]
                    if isinstance(optionen, (list, tuple)) else [])
        hindernis: tuple | None = None
        if not w.gibt_es(r.merker) or st(r.merker) == "unavailable":
            # in 2.0 (Schalter im Dialog) bietet die Karte diesen Helfer nicht an
            hindernis = ("h_helfer" if e.ein is None else "h_dialog", {"merker": r.merker})
        elif fehlende:
            hindernis = ("h_option", {"opt": fehlende})
        elif m_s == "" and eigen and modus == AUTOMATIK and not (halten or halte_sperre or bremse or kalib):
            hindernis = ("h_fremd", {"wr": wr, "opt": e.opt_auto})
        frei = (hindernis is None and an and monat in monate and wr == e.opt_auto and seit(r.steuermodus) >= 60 and modus == AUTOMATIK
                and seit(r.modus) > 120 and not halten and seit(r.halten) >= 300 and not halte_sperre and not bremse and not kalib
                and not hand and not notstrom and _NETZZIEL_DA.search(st(r.netzziel)) is None and soc is not None and soc < vorrat
                and netz is not None)
        # nach dem Lösen frühestens nach 5 Minuten wieder; von „Nur beobachten“ auf „Aktiv“ geht es gleich weiter
        beginnt = (a.id == "takt" and m_s != "an" and frei and (stufe == AKTIV or (stufe == BEOBACHTEN and m_s == ""))
                   and (m_s == "beob" or seit(r.merker) >= 300))

        # ---- Regeln: Ruhe (r) oder Spitze (k) mit wie viel Watt? ----
        # Ließ sich die Zahl zuletzt nicht setzen (dann steht „w“ auch in der Ruhe im Merker), 30 Minuten lang keine neue Spitze: Bis das
        # Scheitern feststeht, liefert der Akku jedes Mal eine halbe Minute lang unbegrenzt.
        pause = m_m == "r" and ganz(merker.get("w", 0), 0) > 0 and m_f > 0
        weniger = m_m == "k" and bedarf is not None and soll < m_w
        n_u = (m_u if m_u > 0 else jetzt) if weniger else m_u if m_m == "k" and bedarf is None else 0
        lange_weniger = weniger and jetzt - n_u >= 115
        if beginnt:
            n_m = "r"
        elif m_m == "r":
            n_m = "k" if gewartet and not pause and bedarf is not None and soll > 0 and (m_s == "beob" or wr == e.opt_sperren) else "r"
        elif (p is None and not p_kurz) or (lange_weniger and soll == 0):
            n_m = "r"
        else:
            n_m = "k"
        # höchstens ein Schritt je Minute
        if n_m == "r":
            n_w = 0
        elif m_m == "r" or (a.id == "takt" and alter >= 59 and bedarf is not None and soll > 0 and (soll > m_w or lange_weniger)):
            n_w = soll
        else:
            n_w = m_w
        ziel_wr = e.opt_sperren if n_m == "r" else e.opt_grenze

        # ---- Was ist zu tun? ----
        tat = ""
        if m_s == "an":
            if not wr_da:
                pass
            elif fremd is not None or (grund is not None and not eigen):
                tat = "abgeben" if sicher else ""
            elif grund is not None:
                tat = "" if vorrang else "loesen"
            elif halten or helfer_weg:
                pass
            elif wr == e.opt_auto and wr_zeit > m_t:
                tat = "abgeben" if sicher else ""
            elif n_m != m_m or n_w != m_w or wr != ziel_wr or (n_m == "k" and abs(zahl_wert - n_w) > 60):
                tat = "stellen"
            elif n_u != m_u:
                tat = "merken"
        elif beginnt:
            tat = "stellen" if stufe == AKTIV else "beobachten"
        elif m_s == "beob":
            if not wr_da:
                pass
            elif grund is not None or wr != e.opt_auto or (stufe == AKTIV and a.id == "takt"):
                tat = "weg"
            elif halten or helfer_weg:
                pass
            elif n_m != m_m or n_w != m_w:
                tat = "beobachten"
            elif n_u != m_u:
                tat = "merken"
        elif hindernis is not None and a.id in ("stufe", "start") and stufe == AKTIV and an:
            tat = "melden"

        # ---- Texte ----
        lage = tl["lage"].format(soc=f"{self._z1(soc, ll)} %" if soc is not None else "–")
        zusatz = "" if m_m == "r" or beginnt else tl["ruhe_p"] if p is None else tl["ruhe_vorbei"]
        ruhe_txt = tl["ruhe"].format(vorrat=runden(vorrat), zusatz=zusatz)
        spitze_txt = tl["spitze"].format(bedarf=self._z1((bedarf or 0) / 1000, ll), grenze=self._z1(grenze / 1000, ll))

        def log(t: str) -> Logbuch:
            return Logbuch(tl["log"], t, r.stufe)

        def meldung(key: str, **was: Any) -> Meldung:
            return Meldung("", self.t["titel"], self.t[key].format(**was), log=(tl["titel"], tl[key].format(**was)))

        def merke(d: dict) -> Aufruf:
            return Aufruf("input_text.set_value", r.merker, {"value": _json(d) if d else ""})

        fest = (e.opt_sperren, e.opt_grenze, *NICHT_DA)

        # 1) Abgeben: Den Steuermodus hat ein anderer, oder er steht schon auf „auto“. Nichts schreiben, nur den Merker leeren.
        if tat == "abgeben":
            yield merke({})
            was = fremd or grund or ("wieder_auto", {"opt": e.opt_auto})
            yield log(tl["geloest"].format(grund=self._satz(tl, ll, was), lage=lage))

        # 2) Lösen: die eigene Sperre oder Begrenzung zurück auf „auto“, mit Kontrolle und bis zu drei Versuchen. Vor jedem Befehl neu lesen:
        #    Hat inzwischen ein anderer übernommen, nichts mehr schreiben.
        elif tat == "loesen":
            if zahl_da and st(r.steuermodus) == e.opt_grenze and self._darf_loesen(w, notstrom):
                frei_w = int(min([e.freigabe, maxw])) if maxw > 0 else int(e.freigabe)
                yield Aufruf("number.set_value", r.entladegrenze, {"value": frei_w}, weiter=True)
                yield Pause(2)
            for i in (1, 2, 3):
                if self._darf_loesen(w, notstrom):
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                    yield Warte(lambda: st(r.steuermodus) not in fest, i * 10)
                if st(r.steuermodus) not in fest:
                    break
            if st(r.steuermodus) == e.opt_auto:
                yield Pause(3)
                # nur, wenn „auto“ noch gilt: Hat in den 3 s jemand gesperrt oder begrenzt, höbe das Skript das wieder auf
                if e.skript and st(r.steuermodus) == e.opt_auto and st(r.halte_sperre) != "on":
                    yield Aufruf(e.skript)
            # Merker zuletzt leeren, und erst, wenn kein eigener Befehl mehr unterwegs sein kann. Sonst macht das ein späterer Lauf (1).
            if sicher and st(r.steuermodus) not in fest:
                yield merke({})
                yield log(tl["geloest"].format(grund=self._satz(tl, ll, grund), lage=lage))
            if m_f == 0 and self._darf_loesen(w, notstrom):
                yield merke({**merker, "f": jetzt})
                m = meldung("auto_nein", opt=e.opt_auto, ist=st(r.steuermodus))
                yield log(m.log[1])
                yield m

        # 3) Sperren oder begrenzen. Der Merker kommt zuerst: Bricht der Lauf danach ab, gehört die Einstellung trotzdem uns.
        elif tat == "stellen":
            fehler = {"f": m_f} if m_f > 0 else {}
            yield merke({"s": "an", "m": n_m, "t": jetzt, **({"w": n_w} if n_m == "k" else {}), **fehler})
            if m_s != "an":  # am Beginn den Merker gleich sichern, noch vor dem ersten Befehl
                yield SICHERN
            for i in (1, 2, 3):
                if st(r.steuermodus) != ziel_wr and self._noch_frei(w):
                    yield Aufruf("select.select_option", r.steuermodus, {"option": ziel_wr}, weiter=True)
                    yield Warte(lambda: st(r.steuermodus) == ziel_wr or not self._noch_frei(w), i * 10)
                if st(r.steuermodus) == ziel_wr:
                    break
            # Die Zahl gibt es nur in „Entladen begrenzen“; nach dem Wählen steht sie vermutlich kurz auf dem Maximum
            yield Warte(lambda: n_m == "r" or st(r.steuermodus) != e.opt_grenze or ist_zahl(st(r.entladegrenze)), 10)
            s_max = zahl(w.attribut(r.entladegrenze, "max"), 0) if ist_zahl(st(r.entladegrenze)) else 0
            s_w = int(max([min([n_w, s_max]) if s_max > 0 else n_w, 500]))
            s_t = int(w.jetzt().timestamp())
            passt = lambda: abs(zahl(st(r.entladegrenze), -1) - s_w) <= 60  # noqa: E731
            # „t“ ist der Zeitpunkt, zu dem die Zahl geschrieben wird – danach richtet sich „höchstens ein Schritt je Minute“
            if n_m == "k" and st(r.steuermodus) == e.opt_grenze and (s_w != n_w or s_t - jetzt > 2):
                yield merke({"s": "an", "m": "k", "t": s_t, "w": s_w, **fehler})
            if n_m == "k":
                for _i in (1, 2, 3):
                    if st(r.steuermodus) == e.opt_grenze and not passt() and self._noch_frei(w):
                        yield Aufruf("number.set_value", r.entladegrenze, {"value": s_w}, weiter=True)
                        yield Warte(lambda: passt() or not self._noch_frei(w), 10)
                    if passt():
                        break
            ist_wr = st(r.steuermodus)
            ok = ist_wr == ziel_wr and (n_m == "r" or passt())
            # Hat inzwischen ein anderer übernommen, ist das kein Fehler – der nächste Lauf sieht nach
            noch_frei = self._noch_frei(w)
            if ok:
                yield log(tl["begrenzt"].format(ruhe=ruhe_txt, lage=lage) if n_m == "r"
                          else tl["begrenzt_auf"].format(kw=self._z1(s_w / 1000, ll), spitze=spitze_txt, lage=lage))
            elif noch_frei:
                # Nicht gestellt: Eine Spitze gilt als nicht gekappt (Ruhe). Steht schon „Entladen begrenzen“, aber nicht die Zahl, gleich wieder
                # sperren – sonst läuft der Vorrat ungebremst leer. Den Rest macht der nächste Takt.
                if ist_wr == ziel_wr:
                    steht = st(r.entladegrenze)
                    m = meldung("zahl_nein", w=s_w, ist=f"{runden(steht)} W" if ist_zahl(steht) else "–")
                else:
                    m = meldung("modus_nein", opt=ziel_wr, ist=ist_wr)
                yield merke({"s": "an", "m": "r", "t": int(w.jetzt().timestamp()), "f": m_f if m_f > 0 else jetzt,
                             **({"w": s_w} if ist_wr == ziel_wr else {})})
                if n_m == "k" and st(r.steuermodus) == e.opt_grenze and self._noch_frei(w):
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_sperren}, weiter=True)
                    yield Warte(lambda: st(r.steuermodus) == e.opt_sperren, 10)
                if m_f == 0:  # Logbuch und Meldung höchstens alle 30 Minuten
                    yield log(m.log[1])
                    yield m

        # 4) Nur beobachten: dieselbe Rechnung, aber nur Merker und Logbuch
        elif tat == "beobachten":
            yield merke({"s": "beob", "m": n_m, "t": jetzt, **({"w": n_w} if n_m == "k" else {})})
            yield log(tl["wuerde"].format(ruhe=ruhe_txt, lage=lage) if n_m == "r"
                      else tl["wuerde_auf"].format(kw=self._z1(n_w / 1000, ll), spitze=spitze_txt, lage=lage))
        elif tat == "weg":
            yield merke({})

        # 5) nur merken, seit wann weniger reicht
        elif tat == "merken":
            yield merke({"s": m_s, "m": m_m, "w": m_w, "t": m_t, **({"u": n_u} if n_u > 0 else {}), **({"f": m_f} if m_f > 0 else {})})

        # 6) Es fehlt etwas (Helfer oder Option), oder eine Sperre gehört niemandem: nicht beginnen, beim Einschalten und nach einem Neustart
        #    einmal sagen
        elif tat == "melden":
            log_text = tl["melden"].format(hindernis=self._satz(tl, ll, hindernis))
            yield log(log_text)
            yield Meldung("", self.t["titel"], self.t["melden"].format(hindernis=self._satz(self.t, e.sprache, hindernis)),
                          log=(tl["titel"], log_text))

        # Auch das Ende gleich sichern: Nach einem Absturz hielte diese Funktion sonst eine fremde Sperre für ihre eigene
        if m_s == "an" and _S_AN.search(st(r.merker)) is None:
            yield SICHERN
