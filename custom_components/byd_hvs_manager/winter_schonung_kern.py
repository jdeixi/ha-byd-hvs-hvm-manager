"""Winter-Schonung (schwache Zelle nicht lange fast leer liegen lassen) ohne Home Assistant – Baustein 4 (Z-035).

Übertragen aus dem Blueprint ``fronius_akku_winter_schonung(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand
``a32128d`` (Paket 1.79.5). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint
und Ablauf durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Liegt der Akku fast leer (Ladestand höchstens 5 %) und die tiefste Zelle dabei viele Stunden unter der Schwelle (3,00 V,
6 Stunden), startet sie „Laden & Halten“: aus dem Netz auf das Ziel laden (10 %) und dort halten (24 Stunden). Danach
steht das Ziel wieder wie vorher (außer jemand hat es inzwischen geändert), und die Zählung beginnt von vorn. Sie setzt
aus, wenn Laden & Halten schon läuft, der Akku-Modus nicht „Automatik“ ist, ein Stromausfall erkannt ist, die
Kalibrierhilfe eingreift oder der Vollladen-Wächter in dieser Zeit ohnehin laden will. Räumt Laden & Halten gerade noch
auf (gemerkte Reserve, Entladesperre), wartet sie. Stufe während des Haltens umgestellt: beendet Laden & Halten über
„Halten bis“. Wird nach dem Halten aus dem Netz geladen (etwa vom Vollladen) oder von Hand entladen, stellt sie das Ziel
erst danach zurück. Schreibt nie selbst in den Wechselrichter.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte, nur seine Texte nennen Stufe und Akku-Modus englisch –
``helferwert``, 1.x B-208). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 5, still verworfen):** Alle 5 Minuten (Sekunde 0). Alle obersten Variablen –
auch „was ist zu tun“ – gelten beim Auslösen (Schnappschuss); ist nichts zu tun, läuft nichts. Die Variablen der
Aktionen (Text des Grunds, Ziel zurück?, Merker beim Start) liest der Lauf bei seinem Start bzw. an seiner Stelle.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import SICHERN, Aufruf, Ausloeser, AufTakt, Lauf, Logbuch, Welt, ganz, ist_zahl, zahl, zeit_text
from .laden_halten_kern import NETZ_AUS, WERTE_MUSTER
from .vollladen_kern import gesperrt_zur, neuer_versuch
from .lastspitzen_kern import _json, _nativ
from .sprachen import helferwert, logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Helfers „Akku Winter-Schonung“ (auch englisch)
STUFEN = (AUS, BEOBACHTEN, AKTIV)
AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"  # Optionen des Akku-Modus (Helfer von 1.x, auch englisch)
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „zuletzt voll“ genau 00:00:00 = noch nicht bekannt

TEXTE = {
    "de": {
        "log": "Akku Winter-Schonung",
        "beendet": "beendet",
        "zurueck": " · Ziel wieder {z} %",
        "abbruch": "beendet Laden & Halten vorzeitig (Stufe {stufe})",
        "haengt": "Achtung: Laden & Halten hat am Ende nicht beendet – läuft die Automation?",
        "zeit": "%d.%m. %H:%M",
        "lage": "tiefste Zelle seit {seit} unter {u} V (jetzt {jetzt} V) · Ladestand {soc} %",
        "vorhaben": "lädt bis {ziel} % und hält bis {bis}",
        "gruende": {"halten": "Laden & Halten läuft schon", "modus": "Akku-Modus ist „{modus}“",
                    "notstrom": "Stromausfall erkannt", "kalib": "die Kalibrierhilfe greift ein",
                    "voll": "Vollladen ist fällig"},
        "wuerde_aus": "würde aussetzen: {grund} · {lage}",
        "wuerde_laden": "würde laden (nur beobachtet): {vorhaben} · {lage}",
        "aussetzen": "setzt aus: {grund} · {lage}",
        "startet": "startet: {vorhaben} · {lage}",
    },
    "en": {
        "log": "Battery winter care",
        "beendet": "ended",
        "zurueck": " · target back to {z} %",
        "abbruch": "ends charge & hold early (stage {stufe})",
        "haengt": "Warning: charge & hold did not end in time – is the automation running?",
        "zeit": "%d %b %H:%M",
        "lage": "lowest cell since {seit} below {u} V (now {jetzt} V) · state of charge {soc} %",
        "vorhaben": "charges to {ziel} % and holds until {bis}",
        "gruende": {"halten": "charge & hold is already running", "modus": "battery mode is “{modus}”",
                    "notstrom": "power outage detected", "kalib": "the calibration aid is intervening",
                    "voll": "full charge is due"},
        "wuerde_aus": "would skip: {grund} · {lage}",
        "wuerde_laden": "would charge (observed only): {vorhaben} · {lage}",
        "aussetzen": "skips: {grund} · {lage}",
        "startet": "starts: {vorhaben} · {lage}",
    },
}


@dataclass(frozen=True)
class WinterRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_min: str  # tiefste Zellspannung (V)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Akku Winter-Schonung“ (Aus / Nur beobachten / Aktiv)
    merker: str  # Text-Helfer „Merker Winter-Schonung“
    halten: str  # Schalter „Laden & Halten“
    bis: str  # input_datetime „Halten bis“
    vorher: str  # input_number „gemerkte Notstromreserve“ von Laden & Halten
    ziel: str  # input_number „Ziel-Ladestand“
    modus: str  # Akku-Modus der Steuerung
    kalib: str  # Merker „Kalibrierhilfe greift ein“
    reserve: str  # number „Notstromreserve“ (nur gelesen: startet nur, solange sie lesbar ist)
    werte: str | None = None  # Feineinstellungen der Karte (u, s, h, z, d)
    sperre: str | None = None  # Merker „hält über Entladesperre“ von Laden & Halten
    backup: tuple[str, ...] = ()  # Notstrom aktiv (Binärsensoren)
    netzstatus: tuple[str, ...] = ()  # Netzstatus (Sensoren)
    voll_stufe: str | None = None  # Stufe „Vollladen“
    voll_zuletzt: str | None = None  # „zuletzt voll“
    voll_tage: str | None = None  # „spätestens alle … Tage voll“
    voll_werte: str | None = None  # Feineinstellungen des Vollladen-Wächters (Prüfzeit „u“)
    voll_aussetzen: str | None = None  # „Vollladen aussetzen bis“
    voll_merker: str | None = None  # Merker des Vollladen-Wächters (letzter Versuch „t“)


@dataclass(frozen=True)
class WinterEinstellungen:
    spannung: float = 3.0  # tiefste Zelle unter … V
    max_soc: float = 5  # Ladestand höchstens … %
    stunden: float = 6  # so lange tief, dann laden
    ziel: float = 10  # laden bis … %
    halten: float = 24  # und so lange halten (h)
    pruefzeit: str = "01:00:00"  # Prüfzeit des Vollladen-Wächters
    neuer_versuch: Any = 3  # „Neuer Versuch“ des Wächters (Tage), wenn der Feinwert n fehlt (1.x: immer 3)
    sprache: str = "de"


def _objekt(t: str) -> dict:
    """``(t | from_json) if t is match(MUSTER) else {}`` und ``m if m is mapping else {}`` – nie ein Fehler."""
    m = json.loads(t) if WERTE_MUSTER.match(t) else {}
    return m if isinstance(m, dict) else {}


def _begrenzt(werte: dict, k: str, lo: float, hi: float, sonst: Any) -> Any:
    """``([[v | float, lo] | max, hi] | min) if v ist eine Zahl (oder Zahl-Text) else sonst`` – ausgegeben und gelesen."""
    v = werte.get(k)
    if (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v)):
        return _nativ(min([max([float(v), lo]), hi]))
    return _nativ(sonst)


def _zahl(x: Any) -> bool:
    """Test ``is number`` (bool kommt hier nicht vor)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _rund0(x: float) -> int:
    """Filter ``round(0)`` von Home Assistant: kaufmännisch nach Python (Banker's), dann ganzzahlig."""
    return int(round(float(x), 0))


@dataclass(frozen=True)
class Schnappschuss:
    """Die obersten Variablen des Blueprints beim Auslösen."""

    aufgabe: str
    jetzt: int
    stufe: Any
    soc: Any
    umin: Any
    umin_ok: bool
    spannung: Any
    m_a: int
    m_t: int
    m_z: float
    m_g: float
    bis_ts: int
    ziel: int
    grund: str


class WinterSchonung:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 5

    def __init__(self, rollen: WinterRollen, einstellungen: WinterEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or WinterEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 5)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_min, r.soc, r.stufe, r.merker, r.halten, r.bis, r.vorher, r.ziel, r.modus, r.kalib, r.reserve,
               r.werte, r.sperre, *r.backup, *r.netzstatus, r.voll_stufe, r.voll_zuletzt, r.voll_tage, r.voll_werte,
               r.voll_aussetzen, r.voll_merker]
        return [e for e in ids if e]

    # ---- Schnappschuss beim Auslösen: oberste Variablen und Bedingung --------------------------------------------------

    def _st(self, w: Welt, e: str | None) -> str:
        return w.zustand(e) if e else "unknown"

    def _attr(self, w: Welt, e: str | None, name: str) -> Any:
        return w.attribut(e, name) if e else None

    def _voll(self, w: Welt, pruefzeit: str, jetzt: int, bis_ts: int, n: Any = 3) -> bool:
        """Will der Vollladen-Wächter in dieser Zeit laden? (Er startet nicht, solange gehalten wird.)"""
        r = self.r
        last = 0 if UNBEKANNT.search(self._st(w, r.voll_zuletzt)) else zahl(self._attr(w, r.voll_zuletzt, "timestamp"), 0)
        # 1.x 1.70.1: Tage wie der Wächter (B-155) ab dem Start seiner letzten Ladung, wenn er sie selbst voll geladen hat
        m = self._st(w, r.voll_merker)
        v = zahl((json.loads(m) if WERTE_MUSTER.match(m) else {}).get("t", 0), 0)  # beschädigt zählt wie leer (1.x B-283)
        bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last
        tage = zahl(self._st(w, r.voll_tage), 14)
        skip = zahl(self._attr(w, r.voll_aussetzen, "timestamp"), 0)
        j = w.jetzt()
        x = False
        for d in (0, 1, 2, 3):
            c = (datetime.combine(j.date(), dtime.fromisoformat(pruefzeit), j.tzinfo) + timedelta(days=d)).timestamp()
            # 1.x 1.71.1 (B-156): nicht in der Sperre „Neuer Versuch“ des Wächters – gerechnet zu jeder Prüfzeit
            if jetzt <= c < bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):
                x = True
        return x and last > 0 and self._st(w, r.voll_stufe) == AKTIV

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:  # noqa: C901 – folgt dem Blueprint
        r, e = self.r, self.e
        st = lambda x: self._st(w, x)  # noqa: E731
        werte = _objekt(st(r.werte))
        spannung = _begrenzt(werte, "u", 2.9, 3.2, e.spannung)
        max_soc = _begrenzt(werte, "s", 3, 15, e.max_soc)
        stunden = _begrenzt(werte, "h", 1, 48, e.stunden)
        ziel_in = _begrenzt(werte, "z", 10, 30, e.ziel)
        halten_h = _begrenzt(werte, "d", 2, 72, e.halten)
        vw = _objekt(st(r.voll_werte))
        v = vw.get("u")
        pruefzeit = _nativ(v + ":00" if isinstance(v, str) and UHR.match(v) else e.pruefzeit)
        jetzt = int(w.jetzt().timestamp())
        stufe = _nativ(st(r.stufe))
        halten = _nativ(st(r.halten))
        merker = _objekt(st(r.merker))
        m_s = _nativ(merker.get("s", ""))
        m_a = _nativ(ganz(merker.get("a", 0), 0))
        m_t = _nativ(ganz(merker.get("t", 0), 0))
        m_e = _nativ(ganz(merker.get("e", 0), 0))
        m_z = _nativ(zahl(merker.get("z", 0), 0))
        m_g = _nativ(zahl(merker.get("g", 0), 0))
        m_w = _nativ(merker.get("w", ""))
        soc = _nativ(zahl(st(r.soc), None))
        umin = _nativ(zahl(st(r.zelle_min), None))
        umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.6)
        tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))
        hoch = bool((_zahl(soc) and soc > zahl(max_soc, 5) + 1) or (umin_ok and umin >= zahl(spannung, 3.0) + 0.02))
        lange = bool(m_a > 0 and jetzt - m_a >= zahl(stunden, 6) * 3600)
        bereit = bool(stufe in STUFEN and halten in ("on", "off") and w.gibt_es(r.merker) and st(r.merker) != "unavailable")
        # Laden & Halten hat seine Reserve zurückgestellt und seine Entladesperre gelöst (1.x 1.79.0, B-236)
        frei = bool((halten == "on" or (zahl(st(r.vorher), 0) < 5 and st(r.sperre) != "on")) and ist_zahl(st(r.reserve))
                    and st(r.modus) not in ("unavailable", "unknown"))
        bis_ts = _nativ(jetzt + int(zahl(halten_h, 24) * 3600))
        ziel = _nativ(int(min([max([_rund0(zahl(ziel_in, 10)), 10]), 100])))
        notstrom = (len([x for x in r.backup if st(x) == "on"]) > 0
                    or len([x for x in r.netzstatus if st(x) in NETZ_AUS]) > 0)
        voll = self._voll(w, pruefzeit, jetzt, bis_ts, neuer_versuch(vw, e.neuer_versuch))
        grund = ("halten" if halten == "on" else "modus" if st(r.modus) != AUTOMATIK else "notstrom" if notstrom
                 else "kalib" if st(r.kalib) == "on" else "voll" if voll else "")
        # was in diesem Takt zu tun ist (leer = nichts, dann läuft nichts und es steht nichts im Logbuch)
        geaendert = w.geaendert(r.halten)
        aus_seit = ((w.jetzt() - geaendert).total_seconds() if halten == "off" and w.gibt_es(r.halten) and geaendert
                    else 0)
        # „ende“ nicht, solange aus dem Netz geladen wird (und 30 s danach): Beginnt das Vollladen genau am Ende des Haltens,
        # merkt es sich das Ziel von hier und stellt es am Schluss wieder ein – erst dann ist das alte Ziel dran (1.61.3).
        # Ebenso, solange von Hand entladen wird und das alte Ziel zurückkäme (1.61.5): „Entladen“ endet, sobald der Ladestand
        # nicht über dem Ziel liegt. Hat jemand das Ziel inzwischen selbst geändert, bleibt es ohnehin: gleich aufräumen.
        modus_seit = w.geaendert(r.modus) if w.gibt_es(r.modus) else None
        belegt = bool(st(r.modus) == LADEN or (st(r.modus) == ENTLADEN and m_z >= 10 and zahl(st(r.ziel), 0) == m_g)
                      or (modus_seit is not None and (w.jetzt() - modus_seit).total_seconds() < 30))
        until = self._attr(w, r.bis, "timestamp")
        aufgabe = ""
        if not bereit:
            pass
        elif m_s == "an":
            if halten == "off" and aus_seit >= 30 and not belegt:
                aufgabe = "ende"
            elif halten == "on" and stufe != AKTIV and jetzt < m_e - 60 and ganz(until, 0) == m_e:
                aufgabe = "abbruch"
            elif halten == "on" and m_e + 600 <= jetzt < m_e + 900 and zahl(until, 0) <= jetzt:
                aufgabe = "haengt"
        elif stufe == AUS:
            if st(r.merker) != "":
                aufgabe = "leeren"
        elif hoch and (m_a > 0 or m_s in ("beob", "aus", "fertig")):
            aufgabe = "vorbei"
        elif tief and m_a == 0:
            aufgabe = "zaehlen"
        elif tief and lange and frei:
            if stufe == BEOBACHTEN:
                aufgabe = "beobachten" if m_s != "beob" else ""
            elif grund != "":
                aufgabe = "aussetzen" if m_s != "aus" or m_w != grund else ""
            else:
                aufgabe = "starten"
        if aufgabe == "":  # Bedingung: nichts zu tun – die Automation läuft nicht
            return None
        return replace(a, daten=Schnappschuss(aufgabe=aufgabe, jetzt=jetzt, stufe=stufe, soc=soc, umin=umin, umin_ok=umin_ok,
                                              spannung=spannung, m_a=m_a, m_t=m_t, m_z=m_z, m_g=m_g, bis_ts=bis_ts, ziel=ziel,
                                              grund=grund))

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        r, t = self.r, self.tl
        s = a.daten if isinstance(a.daten, Schnappschuss) else None
        if s is None:
            neu = self.schnappschuss(w, a)
            if neu is None:
                return
            s = neu.daten
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        seit_txt = zeit_text(w, s.m_a, t["zeit"]) if s.m_a > 0 else "–"
        lage = t["lage"].format(seit=seit_txt, u="%.2f" % zahl(s.spannung, 3.0),  # noqa: UP031 – wie ``format``
                                jetzt=("%.3f" % s.umin) if s.umin_ok else "–",  # noqa: UP031
                                soc=_rund0(s.soc) if _zahl(s.soc) else "–")
        vorhaben = t["vorhaben"].format(ziel=s.ziel, bis=zeit_text(w, s.bis_ts, t["zeit"]))
        grund_txt = t["gruende"].get(s.grund, "")
        if s.grund == "modus":
            grund_txt = grund_txt.format(modus=helferwert(self._st(w, r.modus), self.e.sprache))

        def log(text: str) -> Logbuch:
            return Logbuch(t["log"], text, r.stufe)

        def merke(m: dict | str) -> Aufruf:
            return Aufruf("input_text.set_value", r.merker, {"value": m if isinstance(m, str) else _json(m)})

        aufgabe = s.aufgabe
        # ---------- Laden & Halten ist aus: Ziel wie vorher, neue Zählung ----------
        if aufgabe == "ende":
            zurueck = s.m_z >= 10 and zahl(self._st(w, r.ziel), 0) == s.m_g
            if zurueck:
                yield Aufruf("input_number.set_value", r.ziel, {"value": s.m_z})
            yield merke({"s": "fertig", "t": s.m_t})
            yield log(t["beendet"] + (t["zurueck"].format(z=int(s.m_z)) if zurueck else ""))
        # ---------- Stufe umgestellt: über „Halten bis“ beenden ----------
        elif aufgabe == "abbruch":
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.jetzt})
            yield log(t["abbruch"].format(stufe=helferwert(s.stufe, self.e.sprache)))
        elif aufgabe == "haengt":
            yield log(t["haengt"])
        # ---------- Stufe „Aus“ / Zelle oder Ladestand wieder höher: Merker leeren ----------
        elif aufgabe in ("leeren", "vorbei"):
            yield merke("")
        # ---------- Zählung beginnt ----------
        elif aufgabe == "zaehlen":
            yield merke({"a": s.jetzt})
        # ---------- lange genug tief: einmal entscheiden ----------
        elif aufgabe == "beobachten":
            yield merke({"a": s.m_a, "s": "beob", "w": s.grund})
            if s.grund:
                yield log(t["wuerde_aus"].format(grund=grund_txt, lage=lage))
            else:
                yield log(t["wuerde_laden"].format(vorhaben=vorhaben, lage=lage))
        elif aufgabe == "aussetzen":
            yield merke({"a": s.m_a, "s": "aus", "w": s.grund})
            yield log(t["aussetzen"].format(grund=grund_txt, lage=lage))
        elif aufgabe == "starten":  # erst merken, dann einstellen und starten (wie der Zeitplan)
            yield merke({"s": "an", "t": s.jetzt, "e": s.bis_ts, "z": zahl(self._st(w, r.ziel), 80), "g": s.ziel})
            yield Aufruf("input_number.set_value", r.ziel, {"value": s.ziel})
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.bis_ts})
            yield Aufruf("input_boolean.turn_on", r.halten, {})
            yield log(t["startet"].format(vorhaben=vorhaben, lage=lage))
        # Das Ende gleich sichern (1.x B-251): Nach einem Absturz hielte Laden & Halten sonst weiter. „starten“ fehlt mit Absicht: Dabei
        # sichert Laden & Halten, oder die Akku-Steuerung, wenn erst geladen wird – früher wäre es ein halber Stand.
        if aufgabe in ("abbruch", "ende"):
            yield SICHERN
