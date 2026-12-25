"""Ausgleichs-Halten (Akku einmal ins Ausgleichsfenster fahren und dort halten) ohne Home Assistant – Baustein 5 (Z-036).

Übertragen aus dem Blueprint ``fronius_akku_ausgleich(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``47cf212``
(Paket 1.76.0). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Zur Startzeit (17:00) lädt sie über „Laden & Halten“ aus dem Netz bis zum oberen Ziel (80 %), senkt dort das Ziel aufs
Fenster (70 %) – das Haus entlädt den Akku hinein – und hält bis zur Endzeit (12:00, mindestens 6 Stunden später). Im
Fenster prüft sie nach einigen Minuten Zellspannung und Spreizung (verfehlt → Ende) und endet, wenn die Spreizung lange
genug klein ist. Abbruch bei hoher Zelle, hohem Ladestand, Stromausfall, Entladesperre, anderem Akku-Modus, tiefer Zelle
im Halten oder wenn das obere Ziel nicht erreicht wird. Von Hand geändert: heraushalten. Nach dem Ende steht das Ziel wie
vorher und die Stufe auf „Nur beobachten“; wird gerade aus dem Netz geladen (etwa vom Vollladen) oder von Hand entladen,
erst danach. Schreibt nie selbst in den Wechselrichter.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte, nur seine Texte nennen Stufe und Akku-Modus englisch –
``helferwert``, 1.x B-208). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 5, still verworfen):** Zur Startzeit und jede Minute (Sekunde 0). Alle obersten
Variablen – auch „was ist zu tun“ – gelten beim Auslösen (Schnappschuss); ist nichts zu tun, läuft nichts. Die Variablen
der Aktionen (Texte) liest der Lauf bei seinem Start.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import AufTageszeit, AufTakt, Aufruf, Ausloeser, Lauf, Logbuch, Welt, ganz, ist_zahl, zahl, zeit_text
from .laden_halten_kern import NETZ_AUS, WERTE_MUSTER
from .vollladen_kern import gesperrt_zur, neuer_versuch
from .lastspitzen_kern import _json, _nativ
from .sprachen import helferwert, logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Helfers „Akku Ausgleichs-Halten“ (auch englisch)
STUFEN = (AUS, BEOBACHTEN, AKTIV)
AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"  # Optionen des Akku-Modus (Helfer von 1.x, auch englisch)
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „zuletzt voll“ genau 00:00:00 = noch nicht bekannt
LAEUFT = ("laden", "senken", "fenster", "ende")

TEXTE = {
    "de": {
        "log": "Akku Ausgleichs-Halten",
        "zeit": "%d.%m. %H:%M",
        "lage": "Ladestand {soc} % · tiefste Zelle {umin} V · höchste {umax} V · Spreizung {spread} mV",
        "vorhaben": "lädt bis {oben} %, senkt dann auf {fenster} % und hält bis {bis}",
        "gruende": {"halten": "Laden & Halten läuft schon", "modus": "Akku-Modus ist „{modus}“",
                    "notstrom": "Stromausfall erkannt", "kalib": "die Kalibrierhilfe greift ein", "voll": "Vollladen ist fällig",
                    "art": "Laden & Halten hält über die Entladesperre – so entlädt der Akku nicht ins Fenster",
                    "netz": "Laden & Halten lädt nicht aus dem Netz",
                    "sensor": "Zell-Sensoren, Ladestand oder Notstromreserve nicht lesbar",
                    "soc": "Ladestand nicht unter {max} %"},
        "abbrueche": {"zelle_hoch": "eine Zelle über {u} V", "soc_hoch": "Ladestand über {soc} %",
                      "notstrom": "Stromausfall erkannt",
                      "sperre": "Laden & Halten hält über die Entladesperre – so entlädt der Akku nicht ins Fenster",
                      "modus": "Akku-Modus ist „{modus}“", "zelle_tief": "tiefste Zelle im Halten unter {u} V",
                      "oben_nicht": "nach {h} Stunden noch nicht bei {oben} %"},
        "beendet": "beendet",
        "zurueck": " · Ziel wieder {z} %",
        "stufe_zurueck": " · Stufe zurück auf „Nur beobachten“ (für einen neuen Durchgang wieder „Aktiv“ wählen)",
        "schalter_aus": "Laden & Halten hat 10 min nach „Halten bis“ nicht beendet – läuft die Automation „Laden & Halten“? "
                        "Schalter aus · {lage}",
        "hand": "hält sich heraus: {was} von Hand geändert – Laden & Halten läuft so weiter, nichts wird zurückgestellt",
        "hand_ziel": "Ziel",
        "hand_bis": "„Halten bis“",
        "w_stufe": "Stufe „{stufe}“",
        "w_verfehlt": "Fenster verfehlt: nach {m} min tiefste Zelle nicht über {u} V oder Spreizung unter {s} mV – hier gleicht "
                      "das BMS wohl nicht aus",
        "w_ausgeglichen": "ausgeglichen: Spreizung {m} min unter {s} mV",
        "endet": "endet",
        "bricht_ab": "bricht ab",
        "senken": "hält oben ({oben} %): Ziel {fenster} % – das Haus entlädt den Akku ins Fenster · {lage}",
        "fenster": "im Fenster ({fenster} %), hält bis {bis} · {lage}",
        "geprueft": "Fenster passt (tiefste Zelle und Spreizung hoch genug) – hält weiter · {lage}",
        "n_merken": "Spreizung unter {s} mV – bleibt sie {m} min darunter, endet der Durchgang · {lage}",
        "wuerde_aus": "würde aussetzen: {grund} · {lage}",
        "wuerde_starten": "würde starten (nur beobachtet): {vorhaben} · {lage}",
        "aussetzen": "setzt heute aus: {grund} · {lage}",
        "startet": "startet: {vorhaben} · {lage}",
    },
    "en": {
        "log": "Battery balancing hold",
        "zeit": "%d %b %H:%M",
        "lage": "state of charge {soc} % · lowest cell {umin} V · highest {umax} V · spread {spread} mV",
        "vorhaben": "charges to {oben} %, then lowers to {fenster} % and holds until {bis}",
        "gruende": {"halten": "charge & hold is already running", "modus": "battery mode is “{modus}”",
                    "notstrom": "power outage detected", "kalib": "the calibration aid is intervening", "voll": "full charge is due",
                    "art": "charge & hold holds via the discharge block – so the battery does not discharge into the window",
                    "netz": "charge & hold does not charge from the grid",
                    "sensor": "cell sensors, state of charge or backup reserve not readable",
                    "soc": "state of charge not below {max} %"},
        "abbrueche": {"zelle_hoch": "a cell above {u} V", "soc_hoch": "state of charge above {soc} %",
                      "notstrom": "power outage detected",
                      "sperre": "charge & hold holds via the discharge block – so the battery does not discharge into the window",
                      "modus": "battery mode is “{modus}”", "zelle_tief": "lowest cell below {u} V while holding",
                      "oben_nicht": "after {h} hours still not at {oben} %"},
        "beendet": "ended",
        "zurueck": " · target back to {z} %",
        "stufe_zurueck": " · stage back to “Observe” (choose “Active” again for a new run)",
        "schalter_aus": "charge & hold has not ended 10 min after “Hold until” – is the “Charge & hold” automation running? "
                        "Switch off · {lage}",
        "hand": "stays out: {was} changed by hand – charge & hold keeps running like this, nothing is restored",
        "hand_ziel": "target",
        "hand_bis": "“Hold until”",
        "w_stufe": "stage “{stufe}”",
        "w_verfehlt": "window missed: after {m} min lowest cell not above {u} V or spread below {s} mV – the BMS probably "
                      "does not balance here",
        "w_ausgeglichen": "balanced: spread {m} min below {s} mV",
        "endet": "ends",
        "bricht_ab": "aborts",
        "senken": "holds at the top ({oben} %): target {fenster} % – the house discharges the battery into the window · {lage}",
        "fenster": "in the window ({fenster} %), holds until {bis} · {lage}",
        "geprueft": "window fits (lowest cell and spread high enough) – keeps holding · {lage}",
        "n_merken": "spread below {s} mV – if it stays below for {m} min, the run ends · {lage}",
        "wuerde_aus": "would skip: {grund} · {lage}",
        "wuerde_starten": "would start (observed only): {vorhaben} · {lage}",
        "aussetzen": "skips today: {grund} · {lage}",
        "startet": "starts: {vorhaben} · {lage}",
    },
}


@dataclass(frozen=True)
class AusgleichRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_min: str  # tiefste Zellspannung (V)
    zelle_max: str  # höchste Zellspannung (V)
    spreizung: str  # Spreizung (mV)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Akku Ausgleichs-Halten“ (Aus / Nur beobachten / Aktiv)
    merker: str  # Text-Helfer „Merker Ausgleichs-Halten“
    halten: str  # Schalter „Laden & Halten“
    bis: str  # input_datetime „Halten bis“
    ziel: str  # input_number „Ziel-Ladestand“
    modus: str  # Akku-Modus der Steuerung
    sperre: str  # Merker „Laden & Halten hält über die Entladesperre“
    kalib: str  # Merker „Kalibrierhilfe greift ein“
    reserve: str  # number „Notstromreserve“ (nur gelesen)
    werte: str | None = None  # Feineinstellungen der Karte (JSON: f = Fenster; geht der Einstellung vor)
    halten_werte: str | None = None  # Feineinstellungen von Laden & Halten (s, n)
    backup: tuple[str, ...] = ()  # Notstrom aktiv (Binärsensoren)
    netzstatus: tuple[str, ...] = ()  # Netzstatus (Sensoren)
    voll_stufe: str | None = None  # Stufe „Vollladen“
    voll_zuletzt: str | None = None  # „zuletzt voll“
    voll_tage: str | None = None  # „spätestens alle … Tage voll“
    voll_werte: str | None = None  # Feineinstellungen des Vollladen-Wächters (Prüfzeit „u“)
    voll_aussetzen: str | None = None  # „Vollladen aussetzen bis“
    voll_merker: str | None = None  # Merker des Vollladen-Wächters (letzter Versuch „t“)


@dataclass(frozen=True)
class AusgleichEinstellungen:
    start: str = "17:00:00"  # Startzeit
    ende: str = "12:00:00"  # Endzeit (die nächste, mindestens 6 Stunden nach dem Start)
    start_soc_max: Any = 45  # nur unter diesem Ladestand (%)
    oben: Any = 80  # oberes Ziel (%)
    fenster: Any = 70  # Fenster (%)
    fenster_zelle: Any = 3.21  # tiefste Zelle im Fenster mindestens (V)
    fenster_spreizung: Any = 25  # Spreizung im Fenster mindestens (mV)
    ende_spreizung: Any = 20  # ausgeglichen unter (mV)
    ende_minuten: Any = 45  # … so lange (min)
    pruef_minuten: Any = 20  # Fenster prüfen nach (min)
    halte_zelle: Any = 3.2  # Abbruch: tiefste Zelle im Halten unter (V)
    zelle_abbruch: Any = 3.65  # Abbruch: eine Zelle über (V)
    soc_abbruch: Any = 85  # Abbruch: Ladestand über (%)
    oben_stunden: Any = 6  # Abbruch: oberes Ziel nach … Stunden nicht erreicht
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
    """Filter ``round(0)`` von Home Assistant: wie Python ``round``, dann ganzzahlig."""
    return int(round(float(x), 0))


def _f2(x: float) -> str:
    return "%.2f" % x  # noqa: UP031 – wie ``'%.2f' | format(x)``


def _f3(x: float) -> str:
    return "%.3f" % x  # noqa: UP031


class Ausgleich:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 5

    def __init__(self, rollen: AusgleichRollen, einstellungen: AusgleichEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or AusgleichEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        zeit = dtime.fromisoformat(str(self.e.start)).strftime("%H:%M:%S")  # „17:00“ wie „17:00:00“
        return [AufTageszeit("start", zeit), AufTakt("takt", 1)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_min, r.zelle_max, r.spreizung, r.soc, r.stufe, r.merker, r.halten, r.bis, r.ziel, r.modus, r.sperre,
               r.kalib, r.reserve, r.werte, r.halten_werte, *r.backup, *r.netzstatus, r.voll_stufe, r.voll_zuletzt, r.voll_tage,
               r.voll_werte, r.voll_aussetzen, r.voll_merker]
        return [e for e in ids if e]

    def _st(self, w: Welt, e: str | None) -> str:
        return w.zustand(e) if e else "unknown"

    def _attr(self, w: Welt, e: str | None, name: str) -> Any:
        return w.attribut(e, name) if e else None

    def _voll(self, w: Welt, pruefzeit: str, jetzt: int, bis_ts: int, n: Any = 3) -> bool:
        """Will der Vollladen-Wächter in dieser Zeit laden? (wie in der Winter-Schonung, drei Tage)"""
        r = self.r
        last = 0 if UNBEKANNT.search(self._st(w, r.voll_zuletzt)) else zahl(self._attr(w, r.voll_zuletzt, "timestamp"), 0)
        # 1.x 1.70.1: Tage wie der Wächter (B-155) ab dem Start seiner letzten Ladung, wenn er sie selbst voll geladen hat
        m = self._st(w, r.voll_merker)
        v = zahl(json.loads(m).get("t", 0), 0) if m.startswith("{") else 0  # kein JSON: Fehler, kein Lauf (wie in HA)
        bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last
        tage = zahl(self._st(w, r.voll_tage), 14)
        skip = zahl(self._attr(w, r.voll_aussetzen, "timestamp"), 0)
        j = w.jetzt()
        x = False
        for d in (0, 1, 2):
            c = (datetime.combine(j.date(), dtime.fromisoformat(pruefzeit), j.tzinfo) + timedelta(days=d)).timestamp()
            # 1.x 1.71.1 (B-156): nicht in der Sperre „Neuer Versuch“ des Wächters – gerechnet zur Prüfzeit
            if jetzt <= c < bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):
                x = True
        return x and last > 0 and self._st(w, r.voll_stufe) == AKTIV

    # ---- Schnappschuss beim Auslösen: oberste Variablen und Bedingung --------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e = self.r, self.e
        st = lambda x: self._st(w, x)  # noqa: E731
        j = w.jetzt()
        window = _begrenzt(_objekt(st(r.werte)), "f", 50, 80, e.fenster)
        hw = _objekt(st(r.halten_werte))
        sperre_art = hw.get("s") in [1, "1", "true", "on"]
        netz_aus = hw.get("n") in [0, "0", "false", "off"]
        vw = _objekt(st(r.voll_werte))
        v = vw.get("u")
        pruefzeit = _nativ(v + ":00" if isinstance(v, str) and UHR.match(v) else e.pruefzeit)
        jetzt = int(j.timestamp())
        stufe = _nativ(st(r.stufe))
        halten = _nativ(st(r.halten))
        merker = _objekt(st(r.merker))
        m_s = _nativ(merker.get("s", ""))
        m_t = _nativ(ganz(merker.get("t", 0), 0))
        m_e = _nativ(ganz(merker.get("e", 0), 0))
        m_z = _nativ(zahl(merker.get("z", 0), 0))
        m_g = _nativ(zahl(merker.get("g", 0), 0))
        m_f = _nativ(ganz(merker.get("f", 0), 0))
        m_c = _nativ(ganz(merker.get("c", 0), 0))
        m_n = _nativ(ganz(merker.get("n", 0), 0))
        m_w = _nativ(merker.get("w", ""))
        # In ganzen Prozent (1.x bis 1.75 in 5-%-Schritten); das Fenster mindestens 5 % unter dem oberen Ziel. Im laufenden
        # Abschnitt gilt das gemerkte Ziel g: Ein neuer Wert zählt beim Laden erst nach diesem Durchgang, beim Fenster erst
        # beim nächsten Senken
        oben = int(m_g if m_s == "laden" and m_g > 0 else min([max([_rund0(zahl(e.oben, 80)), 60]), 85]))
        fenster_neu = int(min([max([_rund0(zahl(window, 70)), 50]), oben - 5]))
        fenster = int(m_g if m_s in ("senken", "fenster") and m_g > 0 else fenster_neu)
        soc = _nativ(zahl(st(r.soc), None))
        umin = _nativ(zahl(st(r.zelle_min), None))
        umax = _nativ(zahl(st(r.zelle_max), None))
        spread = _nativ(zahl(st(r.spreizung), None))
        umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.8)
        umax_ok = bool(_zahl(umax) and 2.5 < umax < 3.8)
        spread_ok = bool(_zahl(spread) and 0 <= spread < 1000)
        reserve = _nativ(zahl(st(r.reserve), None))
        ziel_jetzt = _nativ(zahl(st(r.ziel), 0))
        bis_jetzt = _nativ(ganz(self._attr(w, r.bis, "timestamp"), 0))
        bereit = bool(stufe in STUFEN and halten in ("on", "off") and w.gibt_es(r.merker) and st(r.merker) != "unavailable")
        laeuft = m_s in LAEUFT
        ende_heute = datetime.combine(j.date(), dtime.fromisoformat(str(e.ende)), j.tzinfo)
        d = jetzt + 21600 - ende_heute.timestamp()
        k = int((d + 86399) // 86400) if d > 0 else 0
        bis_ts = int((ende_heute + timedelta(days=k)).timestamp())
        notstrom = (len([x for x in r.backup if st(x) == "on"]) > 0
                    or len([x for x in r.netzstatus if st(x) in NETZ_AUS]) > 0)
        voll = self._voll(w, pruefzeit, jetzt, bis_ts, neuer_versuch(vw, e.neuer_versuch))
        automatik = st(r.modus) == AUTOMATIK
        grund = ("halten" if halten == "on" else "modus" if not automatik else "notstrom" if notstrom
                 else "art" if sperre_art else "netz" if netz_aus
                 else "kalib" if st(r.kalib) == "on" else "voll" if voll
                 else "sensor" if not (umin_ok and umax_ok and spread_ok and _zahl(soc) and _zahl(reserve))
                 else "soc" if soc >= zahl(e.start_soc_max, 45) else "")
        # Abbruch während eines Durchgangs (leer = weiter)
        if umax_ok and umax > zahl(e.zelle_abbruch, 3.65):
            abbruch = "zelle_hoch"
        elif _zahl(soc) and soc > zahl(e.soc_abbruch, 85):
            abbruch = "soc_hoch"
        elif notstrom:
            abbruch = "notstrom"
        elif st(r.sperre) == "on":
            abbruch = "sperre"
        elif m_s in ("senken", "fenster") and not automatik:
            abbruch = "modus"
        elif m_s == "fenster" and umin_ok and umin < zahl(e.halte_zelle, 3.2):
            abbruch = "zelle_tief"
        elif m_s == "laden" and jetzt - m_t > zahl(e.oben_stunden, 6) * 3600:
            abbruch = "oben_nicht"
        else:
            abbruch = ""
        # was in diesem Takt zu tun ist (leer = nichts, dann läuft nichts und es steht nichts im Logbuch)
        geaendert = w.geaendert(r.halten)
        aus_seit = (j - geaendert).total_seconds() if halten == "off" and w.gibt_es(r.halten) and geaendert else 0
        # „ende“ nicht, solange aus dem Netz geladen wird (und 30 s danach): Beginnt das Vollladen genau am Ende des Haltens,
        # merkt es sich das Ziel von hier und stellt es am Schluss wieder ein – erst dann ist das alte Ziel dran (1.61.3).
        # Ebenso, solange von Hand entladen wird und das alte Ziel zurückkäme (1.61.5): „Entladen“ endet, sobald der Ladestand
        # nicht über dem Ziel liegt. Hat jemand das Ziel inzwischen selbst geändert, bleibt es ohnehin: gleich aufräumen.
        modus_seit = w.geaendert(r.modus) if w.gibt_es(r.modus) else None
        belegt = bool(st(r.modus) == LADEN or (st(r.modus) == ENTLADEN and m_z >= 10 and ziel_jetzt == m_g)
                      or (modus_seit is not None and (j - modus_seit).total_seconds() < 30))
        aufgabe = ""
        if not bereit:
            pass
        elif laeuft:
            if halten == "off":
                aufgabe = "ende" if aus_seit >= 30 and not belegt else ""
            elif m_s == "ende":
                aufgabe = "schalter_aus" if bis_jetzt > 0 and jetzt - bis_jetzt >= 600 else ""
            elif ziel_jetzt != m_g or bis_jetzt != m_e:
                aufgabe = "hand"
            elif m_e > 0 and jetzt - m_e >= 600:
                aufgabe = "schalter_aus"
            elif stufe != AKTIV:
                aufgabe = "stufe"
            elif abbruch != "":
                aufgabe = "abbruch"
            elif m_s == "laden":
                aufgabe = ("senken" if automatik and _zahl(reserve) and reserve >= oben - 1 and _zahl(soc) and soc >= oben - 1
                           else "")
            elif m_s == "senken":
                aufgabe = ("fenster" if _zahl(soc) and soc <= fenster + 0.5 and _zahl(reserve) and reserve <= fenster + 0.5
                           else "")
            elif m_s == "fenster":
                if m_c == 0:
                    if jetzt - m_f >= zahl(e.pruef_minuten, 20) * 60:
                        aufgabe = ("geprueft" if umin_ok and umin >= zahl(e.fenster_zelle, 3.21) and spread_ok
                                   and spread >= zahl(e.fenster_spreizung, 25) else "verfehlt")
                elif spread_ok and spread < zahl(e.ende_spreizung, 20):
                    aufgabe = ("n_merken" if m_n == 0 else "ausgeglichen" if jetzt - m_n >= zahl(e.ende_minuten, 45) * 60
                               else "")
                elif spread_ok and m_n > 0:
                    aufgabe = "n_vergessen"
        elif stufe == AUS:
            if st(r.merker) != "":
                aufgabe = "leeren"
        elif a.id == "start":
            aufgabe = "beobachten" if stufe == BEOBACHTEN else "aussetzen" if grund != "" else "starten"
        if aufgabe == "":  # Bedingung: nichts zu tun – die Automation läuft nicht
            return None
        return replace(a, daten={
            "aufgabe": aufgabe, "jetzt": jetzt, "stufe": stufe, "merker": merker, "m_t": m_t, "m_e": m_e, "m_z": m_z,
            "m_g": m_g, "m_w": m_w, "soc": soc, "umin": umin, "umax": umax, "spread": spread, "umin_ok": umin_ok,
            "umax_ok": umax_ok, "spread_ok": spread_ok, "ziel_jetzt": ziel_jetzt, "oben": oben, "fenster": fenster,
            "bis_ts": bis_ts, "grund": grund, "abbruch": abbruch})

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e, t, s = self.r, self.e, self.tl, a.daten
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        lage = t["lage"].format(soc=_rund0(s["soc"]) if _zahl(s["soc"]) else "–", umin=_f3(s["umin"]) if s["umin_ok"] else "–",
                                umax=_f3(s["umax"]) if s["umax_ok"] else "–",
                                spread=int(_rund0(s["spread"])) if s["spread_ok"] else "–")
        vorhaben = t["vorhaben"].format(oben=s["oben"], fenster=s["fenster"], bis=zeit_text(w, s["bis_ts"], t["zeit"]))
        modus = helferwert(self._st(w, r.modus), e.sprache)
        grund_txt = t["gruende"].get(s["grund"], "").format(modus=modus, max=ganz(e.start_soc_max))
        abbruch_txt = t["abbrueche"].get(s["abbruch"], "").format(
            u=_f2(zahl(e.zelle_abbruch, 3.65)) if s["abbruch"] == "zelle_hoch" else _f2(zahl(e.halte_zelle, 3.2)),
            soc=ganz(e.soc_abbruch), modus=modus, h=ganz(e.oben_stunden), oben=s["oben"])
        merker = s["merker"]
        aufgabe = s["aufgabe"]

        def log(text: str) -> Logbuch:
            return Logbuch(t["log"], text, r.stufe)

        def merke(m: dict | str) -> Aufruf:
            return Aufruf("input_text.set_value", r.merker, {"value": m if isinstance(m, str) else _json(m)})

        # ---------- Laden & Halten ist aus: Ziel wie vorher, Stufe zurück auf „Nur beobachten“ ----------
        if aufgabe == "ende":
            zurueck = s["m_z"] >= 10 and s["ziel_jetzt"] == s["m_g"]
            if zurueck:
                yield Aufruf("input_number.set_value", r.ziel, {"value": s["m_z"]})
            yield merke({"s": "fertig", "t": s["m_t"], "w": s["m_w"]})
            if s["stufe"] == AKTIV:
                yield Aufruf("input_select.select_option", r.stufe, {"option": BEOBACHTEN})
            yield log(t["beendet"] + (t["zurueck"].format(z=int(s["m_z"])) if zurueck else "")
                      + (t["stufe_zurueck"] if s["stufe"] == AKTIV else "") + " · " + lage)
        # ---------- Laden & Halten beendet 10 min nach „Halten bis“ nicht: Schalter selbst aus ----------
        elif aufgabe == "schalter_aus":
            yield merke(dict(merker, s="ende", w=(s["m_w"] or "lh")))
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield log(t["schalter_aus"].format(lage=lage))
        # ---------- von Hand geändert: heraushalten, nichts zurückstellen ----------
        elif aufgabe == "hand":
            yield merke({"s": "fertig", "t": s["m_t"], "w": "hand"})
            yield log(t["hand"].format(was=t["hand_ziel"] if s["ziel_jetzt"] != s["m_g"] else t["hand_bis"]))
        # ---------- Stufe umgestellt oder Abbruchgrund: über „Halten bis“ beenden ----------
        elif aufgabe in ("stufe", "abbruch", "verfehlt", "ausgeglichen"):
            warum = "stufe" if aufgabe == "stufe" else s["abbruch"] if aufgabe == "abbruch" else aufgabe
            if aufgabe == "stufe":
                warum_txt = t["w_stufe"].format(stufe=helferwert(s["stufe"], e.sprache))
            elif aufgabe == "abbruch":
                warum_txt = abbruch_txt
            elif aufgabe == "verfehlt":
                warum_txt = t["w_verfehlt"].format(m=ganz(e.pruef_minuten), u=_f2(zahl(e.fenster_zelle, 3.21)),
                                                   s=ganz(e.fenster_spreizung))
            else:
                warum_txt = t["w_ausgeglichen"].format(m=ganz(e.ende_minuten), s=ganz(e.ende_spreizung))
            yield merke(dict(merker, s="ende", w=warum))
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s["jetzt"]})
            yield log((t["endet"] if aufgabe in ("verfehlt", "ausgeglichen", "stufe") else t["bricht_ab"]) + ": " + warum_txt
                      + " · " + lage)
        # ---------- hält oben: Ziel aufs Fenster senken ----------
        elif aufgabe == "senken":
            yield merke(dict(merker, s="senken", g=s["fenster"]))
            yield Aufruf("input_number.set_value", r.ziel, {"value": s["fenster"]})
            yield log(t["senken"].format(oben=s["oben"], fenster=s["fenster"], lage=lage))
        elif aufgabe == "fenster":
            yield merke(dict(merker, s="fenster", f=s["jetzt"]))
            yield log(t["fenster"].format(fenster=s["fenster"], bis=zeit_text(w, s["m_e"], t["zeit"]), lage=lage))
        elif aufgabe == "geprueft":
            yield merke(dict(merker, c=1))
            yield log(t["geprueft"].format(lage=lage))
        elif aufgabe in ("n_merken", "n_vergessen"):
            yield merke(dict(merker, n=(s["jetzt"] if aufgabe == "n_merken" else 0)))
            if aufgabe == "n_merken":
                yield log(t["n_merken"].format(s=ganz(e.ende_spreizung), m=ganz(e.ende_minuten), lage=lage))
        # ---------- Stufe „Aus“: nur den eigenen Merker leeren ----------
        elif aufgabe == "leeren":
            yield merke("")
        # ---------- Startzeit ----------
        elif aufgabe == "beobachten":
            yield merke({"s": "beob", "w": s["grund"], "d": str(w.jetzt().date())})
            if s["grund"]:
                yield log(t["wuerde_aus"].format(grund=grund_txt, lage=lage))
            else:
                yield log(t["wuerde_starten"].format(vorhaben=vorhaben, lage=lage))
        elif aufgabe == "aussetzen":
            yield merke({"s": "aus", "w": s["grund"], "d": str(w.jetzt().date())})
            yield log(t["aussetzen"].format(grund=grund_txt, lage=lage))
        elif aufgabe == "starten":  # erst merken, dann einstellen und starten (wie Zeitplan und Winter-Schonung)
            yield merke({"s": "laden", "t": s["jetzt"], "e": s["bis_ts"], "z": s["ziel_jetzt"], "g": s["oben"]})
            yield Aufruf("input_number.set_value", r.ziel, {"value": s["oben"]})
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s["bis_ts"]})
            yield Aufruf("input_boolean.turn_on", r.halten)
            yield log(t["startet"].format(vorhaben=vorhaben, lage=lage))
