"""Ausgleichs-Halten (Akku einmal ins Ausgleichsfenster fahren und dort halten) ohne Home Assistant – Baustein 5 (Z-036).

Übertragen aus dem Blueprint ``fronius_akku_ausgleich(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``a32128d``
(Paket 1.79.5). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Zur Startzeit (17:00) lädt sie über „Laden & Halten“ aus dem Netz bis zum oberen Ziel (80 %), senkt dort das Ziel aufs
Fenster (70 %) – das Haus entlädt den Akku hinein – und hält bis zur Endzeit (12:00, mindestens 6 Stunden später). Im
Fenster prüft sie nach einigen Minuten Zellspannung und Spreizung (verfehlt → Ende) und endet, wenn die Spreizung lange
genug klein ist. Abbruch bei hoher Zelle, hohem Ladestand, Stromausfall, Entladesperre, anderem Akku-Modus, tiefer Zelle
im Halten oder wenn das obere Ziel nicht erreicht wird. Von Hand geändert: heraushalten. Nach dem Ende steht das Ziel wie
vorher und die Stufe auf „Nur beobachten“; wird gerade aus dem Netz geladen (etwa vom Vollladen) oder von Hand entladen,
erst danach. Schreibt nie selbst in den Wechselrichter.

**Ziel selbst suchen** (experimentell, 1.x B-213, Vorgabe aus): Statt auf ein festes Ziel zu senken, vergleicht sie beim
Entladen jede Minute die Module eines Turms (Median ihrer Zellen). Liegt das schwächste ``such_minuten`` lang mindestens
``such_mv`` unter dem Mittel der anderen, hält sie beim jetzigen Ladestand an. Findet sie bis ``such_unten`` nichts, endet
der Durchgang; sind die Zellwerte 15 Minuten nicht lesbar, gilt ein festes Ziel. In 1.x stehen die Modul-Sensoren als
Präfix in den Eingaben, hier gibt sie der Treiber (``module``: byd_hvs aus den Kennzahlen, auch mit Seriennummer in der ID);
die Akku-Leistung (ob er gerade lädt) ist hier die von „Laden & Halten“, mit dem Vorzeichen von dort.

Der Abstand zählt nur beim Entladen von oben. Lädt der Akku zwischendurch (unter −50 W), zählt er danach erst wieder, wenn
der Ladestand so tief ist wie davor (``l`` im Merker: der tiefste seit oben) oder der Akku wieder oben war. Ein höheres Ziel
als die untere Grenze stellt die Suche nur in dem Takt ein, in dem der Ladestand einen neuen Tiefststand meldet
(``soc_sicher``): Steht er still, während der Akku weiter entlädt, läge die Reserve über dem echten Stand, und der
Wechselrichter lüde aus dem Netz. Dasselbe nach einer Lücke in den Takten: Fällt er um mehr als 4 % auf einmal, zählt erst
das nächste Fallen (``kein_sprung``, 1.x B-221), ebenso, wenn die Anzeige seit über 150 s steht (``frisch``): Dann war nur 2.0
aus. Nach einem Neustart von Home Assistant hilft ``frisch`` nicht (1.x B-227, bekannt). Ein einzelner falscher Ladestand
gilt beim Senken 15 Minuten nicht (B-223).

**Kurze Ausfälle** (1.x B-238): Sind tiefste Zelle oder Spreizung erst seit weniger als 15 Minuten nicht lesbar, wartet die Prüfung des
Fensters. Neues Ziel und Ende werden gleich gesichert (B-251); den Beginn sichert Laden & Halten.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte, nur seine Texte nennen Stufe und Akku-Modus englisch –
``helferwert``, 1.x B-208). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 5, still verworfen):** Zur Startzeit und jede Minute (Sekunde 0). Alle obersten
Variablen – auch „was ist zu tun“ – gelten beim Auslösen (Schnappschuss); ist nichts zu tun, läuft nichts. Die Variablen
der Aktionen (Texte) liest der Lauf bei seinem Start.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import SICHERN, AufTageszeit, AufTakt, Aufruf, Ausloeser, Lauf, Logbuch, Welt, ganz, ist_zahl, kurz_weg, watt_faktor, zahl, zeit_text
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
# danach gleich sichern; „starten“ fehlt mit Absicht: Dabei sichert Laden & Halten – früher wäre es ein halber Stand (1.x B-251)
GLEICH_SICHERN = ("senken", "gefunden", "ersatz", "stufe", "abbruch", "verfehlt", "ausgeglichen", "leer", "hand", "ende")

TEXTE = {
    "de": {
        "log": "Akku Ausgleichs-Halten",
        "zeit": "%d.%m. %H:%M",
        "lage": "Ladestand {soc} % · tiefste Zelle {umin} V · höchste {umax} V · Spreizung {spread} mV",
        "vorhaben": "lädt bis {oben} %, senkt dann auf {fenster} % und hält bis {bis}",
        "vorhaben_suche": "lädt bis {oben} %, sucht beim Entladen das Fenster selbst (experimentell, höchstens bis {unten} %) und "
                          "hält bis {bis}",
        "vorhaben_blind": " · Zellwerte der Module gerade nicht lesbar – bleibt das so, gilt {fenster} %",
        "fund": "Modul {modul} liegt {mv} mV unter den anderen",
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
        "w_unlesbar": "Fenster verfehlt: tiefste Zelle oder Spreizung nicht lesbar",
        "w_verfehlt": "Fenster verfehlt: nach {m} min tiefste Zelle nicht über {u} V oder Spreizung unter {s} mV – hier gleicht "
                      "das BMS wohl nicht aus",
        "w_ausgeglichen": "ausgeglichen: Spreizung {m} min unter {s} mV",
        "w_leer": "kein Fenster gefunden: bis {unten} % lag kein Modul {m} min lang mindestens {mv} mV unter den anderen",
        "endet": "endet",
        "bricht_ab": "bricht ab",
        "senken": "hält oben ({oben} %): Ziel {fenster} % – das Haus entlädt den Akku ins Fenster · {lage}",
        "senken_suche": "hält oben ({oben} %): sucht das Fenster, während das Haus den Akku entlädt – höchstens bis {ziel} % · {lage}",
        "gefunden": "Fenster gefunden: {fund} – hält bei {ziel} %{zuletzt} · {lage}",
        "zuletzt": " (zuletzt {liste} %)",
        "ersatz": "Zellwerte der Module seit 15 min nicht lesbar – festes Ziel {ziel} % · {lage}",
        "suche_aus": "Suche ausgeschaltet – festes Ziel {ziel} % · {lage}",
        "o_fund": "würde hier anhalten (nur beobachtet): Ziel {ziel} %, {fund}{von_voll} · {lage}",
        "o_leer": "hätte bis {unten} % kein Fenster gefunden{von_voll} · {lage}",
        "o_blind": "hätte nicht suchen können: Zellwerte der Module nicht lesbar{von_voll} · {lage}",
        "von_voll": " · kam von 100 %, nicht von {oben} % – im Durchgang kann es anders ausfallen",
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
        "vorhaben_suche": "charges to {oben} %, finds the window by itself while discharging (experimental, down to {unten} % at "
                          "most) and holds until {bis}",
        "vorhaben_blind": " · cell values of the modules cannot be read right now – if that stays so, {fenster} % applies",
        "fund": "module {modul} is {mv} mV below the others",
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
        "w_unlesbar": "window missed: lowest cell or spread not readable",
        "w_verfehlt": "window missed: after {m} min lowest cell not above {u} V or spread below {s} mV – the BMS probably "
                      "does not balance here",
        "w_ausgeglichen": "balanced: spread {m} min below {s} mV",
        "w_leer": "no window found: down to {unten} % no module stayed for {m} min at least {mv} mV below the others",
        "endet": "ends",
        "bricht_ab": "aborts",
        "senken": "holds at the top ({oben} %): target {fenster} % – the house discharges the battery into the window · {lage}",
        "senken_suche": "holds at the top ({oben} %): looks for the window while the house discharges the battery – down to {ziel} % at "
                        "most · {lage}",
        "gefunden": "window found: {fund} – holds at {ziel} %{zuletzt} · {lage}",
        "zuletzt": " (before: {liste} %)",
        "ersatz": "cell values of the modules unreadable for 15 min – fixed target {ziel} % · {lage}",
        "suche_aus": "search switched off – fixed target {ziel} % · {lage}",
        "o_fund": "would stop here (observed only): target {ziel} %, {fund}{von_voll} · {lage}",
        "o_leer": "would have found no window down to {unten} %{von_voll} · {lage}",
        "o_blind": "would not have been able to search: cell values of the modules cannot be read{von_voll} · {lage}",
        "von_voll": " · came from 100 %, not from {oben} % – a real run may turn out differently",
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
    werte: str | None = None  # Feineinstellungen der Karte (JSON: f = Fenster, a = Ziel selbst suchen; gehen den Einstellungen vor)
    gelernt: str | None = None  # Text-Helfer: die letzten drei selbst gefundenen Ziele (o, a/at, b/bt, c/ct)
    kal_letzte: str | None = None  # letzte Kalibrierung des BMS: ältere Ziele gelten dann nicht mehr
    leistung: str | None = None  # Akku-Leistung (W, kW oder MW): lädt er gerade?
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
    suche: Any = False  # Ziel selbst suchen (experimentell)
    such_mv: Any = 15  # … das schwächste Modul mindestens so weit unter den anderen (mV)
    such_minuten: Any = 3  # … so lange (min), dazu mindestens zwei Messungen
    such_unten: Any = 65  # … höchstens bis zu diesem Ladestand (%)
    vorzeichen: str = "discharge"  # Akku-Leistung: + = Entladen (byd_hvs, in 1.x immer) oder "charge"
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


def _zeitpunkt(t: str) -> float:
    """``as_timestamp(states(…), 0) | float(0)``: ein Zeitpunkt als Text, sonst 0."""
    try:
        return datetime.fromisoformat(t).timestamp()
    except (TypeError, ValueError, OverflowError):
        return 0.0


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

    def __init__(self, rollen: AusgleichRollen, einstellungen: AusgleichEinstellungen | None = None,
                 module: Callable[[], tuple[int, dict[tuple[int, int], str]]] | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or AusgleichEinstellungen()
        self.module = module or (lambda: (0, {}))  # Module je Turm (0 = unbekannt) und der Sensor je (Turm, Modul)
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        zeit = dtime.fromisoformat(str(self.e.start)).strftime("%H:%M:%S")  # „17:00“ wie „17:00:00“
        return [AufTageszeit("start", zeit), AufTakt("takt", 1)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_min, r.zelle_max, r.spreizung, r.soc, r.stufe, r.merker, r.halten, r.bis, r.ziel, r.modus, r.sperre,
               r.kalib, r.reserve, r.werte, r.gelernt, r.kal_letzte, r.halten_werte, *r.backup, *r.netzstatus, r.voll_stufe,
               r.voll_zuletzt, r.voll_tage, r.voll_werte, r.voll_aussetzen, r.voll_merker]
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
        v = zahl((json.loads(m) if WERTE_MUSTER.match(m) else {}).get("t", 0), 0)  # beschädigt zählt wie leer (1.x B-283)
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

    def _modul(self, w: Welt) -> list:  # noqa: C901 – folgt dem Blueprint
        """Das schwächste Modul: [mV unter dem Mittel der anderen Module seines Turms, Name, letzte Änderung]; je Modul zählt
        der Median seiner Zellen. Leer = nicht lesbar: kein Modul-Sensor, ein Turm mit nur einem Modul, ein Modul ohne gültige
        Werte (2000–4000 mV) oder seit über 15 min nicht gemeldet (byd_hvs fragt ab Werk nur alle 10 min ab), oder ein Turm, in
        dem sich seit 30 min kein Wert geändert hat."""
        ok, mv, wo, tuerme, zeit = True, -1, (0, 0), 0, 0
        soll, sensoren = self.module()
        for t in range(1, 5):
            liste, neueste = [], 0
            for m in range(1, 9):
                e = sensoren.get((t, m))
                if not e or not w.gibt_es(e):
                    continue
                cv = w.attribut(e, "cell_voltages")
                z = [x for x in cv if isinstance(x, (int, float))] if isinstance(cv, (list, tuple)) else []
                g = w.gemeldet(e)
                if (len(z) > 0 and len(z) == len(cv) and min(z) >= 2000 and max(z) <= 4000
                        and g is not None and (w.jetzt() - g).total_seconds() <= 900):
                    neu = w.aktualisiert(e)
                    neueste = max([neueste, int(neu.timestamp()) if neu else 0])
                    z = sorted(z)
                    liste.append((((z[(len(z) - 1) // 2] + z[len(z) // 2]) / 2), m))
                else:
                    ok = False
            k = len(liste)
            if k > 0:
                tuerme += 1
                if k < 2 or (soll > 0 and k != soll) or w.jetzt().timestamp() - neueste > 1800:
                    ok = False
                else:
                    tief = min(liste)
                    d = (sum(x[0] for x in liste) - tief[0]) / (k - 1) - tief[0]
                    if d > mv:
                        mv, wo, zeit = d, (t, tief[1]), neueste
        return [mv, (f"T{wo[0]}.M" if tuerme > 1 else "") + str(wo[1]), zeit] if ok and mv >= 0 else []

    # ---- Schnappschuss beim Auslösen: oberste Variablen und Bedingung --------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e = self.r, self.e
        st = lambda x: self._st(w, x)  # noqa: E731
        j = w.jetzt()
        werte = _objekt(st(r.werte))
        window = _begrenzt(werte, "f", 50, 80, e.fenster)
        v = werte.get("a")
        suche = (True if v in [1, "1", "true", "on"] else False if v in [0, "0", "false", "off"]
                 else e.suche in [True, "true", "on"])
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
        m_x = _nativ(ganz(merker.get("x", 0), 0))  # Suche: 1 = sucht, 2 = Ziel selbst gefunden
        m_u = _nativ(ganz(merker.get("u", 0), 0))  # … Abstand groß genug seit
        m_v = _nativ(ganz(merker.get("v", 0), 0))  # … Zellwerte nicht lesbar seit
        m_o = _nativ(ganz(merker.get("o", 0), 0))  # … nur beobachtet: 1 = war am oberen Ziel, 2 = war ganz voll
        m_l = _nativ(zahl(merker.get("l", 0), 0))  # … tiefster Ladestand seit oben
        # In ganzen Prozent (1.x bis 1.75 in 5-%-Schritten); das Fenster mindestens 5 % unter dem oberen Ziel. Im laufenden
        # Abschnitt gilt das gemerkte Ziel g: Ein neuer Wert zählt beim Laden erst nach diesem Durchgang, beim Fenster erst
        # beim nächsten Senken
        oben = int(m_g if m_s == "laden" and m_g > 0 else min([max([_rund0(zahl(e.oben, 80)), 60]), 85]))
        fenster_neu = int(min([max([_rund0(zahl(window, 70)), 50]), oben - 5]))
        # untere Grenze der Suche; läuft sie schon, gilt die gemerkte (steht als Ziel g)
        such_unten = int(m_g if m_s == "senken" and m_x == 1 and m_g > 0
                         else min([max([_rund0(zahl(e.such_unten, 65)), 50]), oben - 5]))
        # zuletzt gefundene Ziele [Ziel, Zeit], neueste zuerst: höchstens 60 Tage alt, für dasselbe obere Ziel und nach der
        # letzten Kalibrierung des BMS
        roh = _objekt(st(r.gelernt)) if r.gelernt else {}
        ab = max([jetzt - 5184000, _zeitpunkt(st(r.kal_letzte)) if r.kal_letzte else 0.0])
        gelernt = []
        if (suche or m_x == 2) and ganz(roh.get("o", 0), 0) == oben:
            for k in ("a", "b", "c"):
                z, t = ganz(roh.get(k, 0), 0), ganz(roh.get(k + "t", 0), 0)
                if 50 <= z <= 85 and t > ab:
                    gelernt.append([z, t])
        # Ziel ohne Suche und Ersatz, wenn die Zellwerte nicht lesbar sind: der mittlere der gefundenen Werte (bei zweien der
        # höhere), sonst das Fenster
        mitte = sorted(x[0] for x in gelernt)
        ersatz = int(min([max([mitte[len(mitte) // 2], 50]), oben - 5])) if mitte else fenster_neu
        fenster = int(m_g if m_s in ("senken", "fenster") and m_g > 0 else ersatz)
        soc = _nativ(zahl(st(r.soc), None))
        # Beim Senken gilt ein Wert mehr als 3 % unter dem Ziel erst, wenn er 15 min lang derselbe ist: So tief lässt die Reserve
        # den Akku nicht, und ein einzelner falscher Wert (etwa 0 %) würde das Ziel verstellen oder den Durchgang beenden. Bis
        # dahin gilt er als nicht lesbar
        soc_seit = w.geaendert(r.soc) if _zahl(soc) and m_s == "senken" and m_g > 0 and soc < m_g - 3 else None
        if soc_seit is not None and (j - soc_seit).total_seconds() < 900:
            soc = None
        umin = _nativ(zahl(st(r.zelle_min), None))
        umax = _nativ(zahl(st(r.zelle_max), None))
        spread = _nativ(zahl(st(r.spreizung), None))
        umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.8)
        umax_ok = bool(_zahl(umax) and 2.5 < umax < 3.8)
        spread_ok = bool(_zahl(spread) and 0 <= spread < 1000)
        modul = self._modul(w) if suche and stufe in (BEOBACHTEN, AKTIV) else []
        # Lädt der Akku gerade? Fehlt der Sensor oder meldet er keine Zahl: nein. In solchen Takten hält die Suche nicht an und
        # endet nicht. Die 3 Minuten beginnen erst von vorn, wenn der Ladestand dabei steigt (tiefer)
        p = float(st(r.leistung)) * watt_faktor(w, r.leistung) if ist_zahl(st(r.leistung)) else 0
        laedt = (p if e.vorzeichen == "discharge" else 0 - p) < -50
        # Der Abstand zählt nur beim Entladen von oben: Beim Laden und nach einem Zwischenladen liegt er anders. Darum läuft der
        # tiefste Ladestand seit oben mit (l, in Schritten von 0,5 %, während der 3 Minuten von 0,1 %, auch wenn die Zellwerte
        # fehlen). Gezählt wird nur, wenn der Akku so tief ist wie nie seit oben (tiefer) – das stimmt auch, wenn das Laden
        # niemand gesehen hat (Home Assistant aus, seltene Abfrage)
        tiefer = _zahl(soc) and (m_l == 0 or soc <= m_l + (0.4 if m_u > 0 else 0.2))
        tief_neu = bool(_zahl(soc) and m_l > 0 and soc < m_l - (0.05 if m_u > 0 else 0.45))
        l_wert = round(soc, 1) if _zahl(soc) and ((m_l == 0 and soc <= oben - 1) or tief_neu) else m_l
        l_neu = l_wert != m_l
        # Über die untere Grenze hebt die Suche das Ziel nur in dem Takt, in dem die Anzeige einen neuen Tiefststand meldet:
        # Bleibt sie stehen, während der Akku weiter entlädt, läge die Reserve sonst über dem echten Stand, und der
        # Wechselrichter lüde aus dem Netz. Weil l im Merker steht, gilt das auch nach einem Aussetzer des Sensors oder einem
        # Neustart – und in ganzen Prozent steht nach einem Zwischenladen zwar dieselbe Zahl schon fast 1 % früher da, die
        # nächste darunter aber erst, wenn der Akku wirklich so tief ist wie noch nie. Nicht zu erkennen ist eine Anzeige, die
        # dem Akku ständig hinterherläuft: Hinkt das BMS selbst nach, sieht der Wechselrichter in der Regel denselben Wert; hinkt
        # nur Home Assistant nach (etwa ein geglätteter Sensor), liegt die Reserve über dem echten Stand
        # Fällt sie um mehr als 4 % auf einmal, waren 2.0 oder Home Assistant wohl länger aus: Dann steht l nur neu, gehalten wird
        # erst beim nächsten Fallen (sonst läge das Ziel bei einer Anzeige, die seither steht, über dem echten Stand). Nicht enger:
        # Fragt byd_hvs nur alle 10 min ab, fällt sie bei 3 kW von selbst um fast 4 %, und die Suche fände nichts mehr. Ist sie
        # weniger gefallen und steht seither (frisch: nicht in den letzten 150 s geändert), weiß auch niemand, wo der Akku
        # wirklich ist: ebenso auf das nächste Fallen warten
        kein_sprung = bool(_zahl(soc) and m_l - soc <= 4)
        soc_stand = w.geaendert(r.soc)
        frisch = soc_stand is not None and (j - soc_stand).total_seconds() <= 150
        soc_sicher = kein_sprung and bool(soc < such_unten + 1 or (tief_neu and frisch))
        # Abstand groß genug (nur zusammen mit „lesbar“ gültig). Angehalten wird erst, wenn danach neue Messwerte kamen
        # (modul[2] > m_u): Bei seltener Abfrage reichte sonst ein einzelner Ausreißer
        weit = len(modul) == 3 and modul[0] >= zahl(e.such_mv, 15) and tiefer
        lange = (m_u != 0 and jetzt - m_u >= zahl(e.such_minuten, 3) * 60 and len(modul) == 3 and modul[2] > m_u
                 and soc_sicher)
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
            elif m_s == "senken" and m_x == 1:
                if not suche:
                    aufgabe = "ersatz" if soc_sicher else "l_merken" if l_neu else ""
                elif m_l > 0 and _zahl(soc) and soc >= oben:
                    aufgabe = "l_weg"
                elif len(modul) != 3:
                    aufgabe = ("v_merken" if m_v == 0 else "ersatz" if jetzt - m_v >= 900 and soc_sicher
                               else "l_merken" if l_neu else "")
                elif weit and soc <= oben - 1 and laedt:
                    aufgabe = "uv_null" if m_v > 0 else "l_merken" if l_neu else ""
                elif weit and soc <= oben - 1:
                    aufgabe = "u_merken" if m_u == 0 else "gefunden" if lange else "l_merken" if l_neu else ""
                elif (not laedt and kein_sprung and soc <= such_unten + 0.5
                      and _zahl(reserve) and reserve <= such_unten + 0.5):
                    aufgabe = "leer"
                elif m_u > 0 or m_v > 0:
                    aufgabe = "uv_null"
                elif l_neu:
                    aufgabe = "l_merken"
            elif m_s == "senken":
                aufgabe = ("fenster" if _zahl(soc) and soc <= fenster + 0.5 and _zahl(reserve) and reserve <= fenster + 0.5
                           and ("x" not in merker or reserve >= fenster - 1) else "")
            elif m_s == "fenster":
                if m_c == 0:
                    # ein Wert fehlt erst kurz: warten, auch wenn der andere schon zu niedrig ist (B-238)
                    if jetzt - m_f >= zahl(e.pruef_minuten, 20) * 60 and not (kurz_weg(w, r.zelle_min) or kurz_weg(w, r.spreizung)):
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
        elif stufe == BEOBACHTEN and not suche and m_o > 0:
            aufgabe = "o_weg"
        elif stufe == BEOBACHTEN and suche and _zahl(soc):  # der Akku entlädt von selbst durch den Bereich
            if soc >= oben:
                aufgabe = "o_oben" if m_o == 0 or m_u > 0 or m_l > 0 or (soc >= 99 and m_o < 2) else ""
            elif m_o > 0 and weit and soc <= oben - 1 and laedt:
                aufgabe = "l_merken" if l_neu else ""
            elif m_o > 0 and weit and soc <= oben - 1 and (soc >= such_unten or m_u > 0):
                aufgabe = "u_merken" if m_u == 0 else "o_fund" if lange else "l_merken" if l_neu else ""
            elif m_o > 0 and not (laedt and m_u > 0) and kein_sprung and soc < such_unten:
                aufgabe = "o_leer"
            elif m_u > 0:
                aufgabe = "uv_null"
            elif m_o > 0 and l_neu:
                aufgabe = "l_merken"
        if aufgabe == "":  # Bedingung: nichts zu tun – die Automation läuft nicht
            return None
        return replace(a, daten={
            "aufgabe": aufgabe, "jetzt": jetzt, "stufe": stufe, "merker": merker, "m_t": m_t, "m_e": m_e, "m_z": m_z,
            "m_g": m_g, "m_w": m_w, "m_x": m_x, "m_u": m_u, "m_o": m_o, "m_l": m_l, "l_wert": l_wert, "suche": suche,
            "such_unten": such_unten, "gelernt": gelernt, "ersatz": ersatz, "modul": modul, "soc": soc,
            "umin": umin, "umax": umax, "spread": spread, "umin_ok": umin_ok,
            "umax_ok": umax_ok, "spread_ok": spread_ok, "ziel_jetzt": ziel_jetzt, "oben": oben, "fenster": fenster,
            "bis_ts": bis_ts, "grund": grund, "abbruch": abbruch})

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, e, t, s = self.r, self.e, self.tl, a.daten
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        lage = t["lage"].format(soc=_rund0(s["soc"]) if _zahl(s["soc"]) else "–", umin=_f3(s["umin"]) if s["umin_ok"] else "–",
                                umax=_f3(s["umax"]) if s["umax_ok"] else "–",
                                spread=int(_rund0(s["spread"])) if s["spread_ok"] else "–")
        suche, modul = s["suche"], s["modul"]
        vorhaben = t["vorhaben_suche" if suche else "vorhaben"].format(
            oben=s["oben"], fenster=s["fenster"], unten=s["such_unten"], bis=zeit_text(w, s["bis_ts"], t["zeit"]))
        if suche and len(modul) != 3:
            vorhaben += t["vorhaben_blind"].format(fenster=s["fenster"])
        modus = helferwert(self._st(w, r.modus), e.sprache)
        grund_txt = t["gruende"].get(s["grund"], "").format(modus=modus, max=ganz(e.start_soc_max))
        abbruch_txt = t["abbrueche"].get(s["abbruch"], "").format(
            u=_f2(zahl(e.zelle_abbruch, 3.65)) if s["abbruch"] == "zelle_hoch" else _f2(zahl(e.halte_zelle, 3.2)),
            soc=ganz(e.soc_abbruch), modus=modus, h=ganz(e.oben_stunden), oben=s["oben"])
        merker = s["merker"]
        aufgabe = s["aufgabe"]
        # neues Ziel beim Senken, beim Fund und beim Rückfall aufs feste Ziel (nie über den Ladestand – sonst lädt Laden &
        # Halten nach)
        unter = int(s["soc"] // 1) if _zahl(s["soc"]) else s["such_unten"]
        if aufgabe in ("gefunden", "o_fund"):
            ziel_neu = min([max([unter, s["such_unten"]]), s["oben"] - 5])
        elif aufgabe == "ersatz":
            ziel_neu = max([min([s["ersatz"], unter]), 50])
        else:
            ziel_neu = s["such_unten"] if suche else s["fenster"]
        fund = t["fund"].format(modul=modul[1], mv=int(_rund0(modul[0]))) if len(modul) == 3 else ""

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
        elif aufgabe in ("stufe", "abbruch", "verfehlt", "ausgeglichen", "leer"):
            warum = "stufe" if aufgabe == "stufe" else s["abbruch"] if aufgabe == "abbruch" else aufgabe
            if aufgabe == "stufe":
                warum_txt = t["w_stufe"].format(stufe=helferwert(s["stufe"], e.sprache))
            elif aufgabe == "abbruch":
                warum_txt = abbruch_txt
            elif aufgabe == "verfehlt" and not (s["umin_ok"] and s["spread_ok"]):
                warum_txt = t["w_unlesbar"]
            elif aufgabe == "verfehlt":
                warum_txt = t["w_verfehlt"].format(m=ganz(e.pruef_minuten), u=_f2(zahl(e.fenster_zelle, 3.21)),
                                                   s=ganz(e.fenster_spreizung))
            elif aufgabe == "leer":
                warum_txt = t["w_leer"].format(unten=s["such_unten"], m=ganz(e.such_minuten), mv=ganz(e.such_mv))
            else:
                warum_txt = t["w_ausgeglichen"].format(m=ganz(e.ende_minuten), s=ganz(e.ende_spreizung))
            yield merke(dict(merker, s="ende", w=warum))
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s["jetzt"]})
            yield log((t["endet"] if aufgabe in ("verfehlt", "ausgeglichen", "stufe", "leer") else t["bricht_ab"]) + ": " + warum_txt
                      + " · " + lage)
        # ---------- hält oben: Ziel aufs Fenster senken ----------
        elif aufgabe == "senken":
            yield merke(dict(merker, s="senken", g=ziel_neu, x=1, u=0, v=0, l=0) if suche
                        else dict(merker, s="senken", g=ziel_neu))
            yield Aufruf("input_number.set_value", r.ziel, {"value": ziel_neu})
            yield log(t["senken_suche" if suche else "senken"].format(oben=s["oben"], fenster=ziel_neu, ziel=ziel_neu, lage=lage))
        # ---------- Suche (experimentell): merken, seit wann der Abstand reicht bzw. die Zellwerte fehlen, und den tiefsten
        # Ladestand seit oben ----------
        elif aufgabe == "o_oben":
            yield merke(dict(merker, o=(2 if s["soc"] >= 99 or s["m_o"] == 2 else 1), u=0, l=0))
        elif aufgabe == "o_weg":
            yield merke(dict(merker, o=0, u=0, l=0))
        elif aufgabe == "l_weg":  # wieder oben: der tiefere Stand davor zählt nicht mehr
            yield merke(dict(merker, l=0, u=0))
        elif aufgabe == "l_merken":
            yield merke(dict(merker, l=s["l_wert"]))
        elif aufgabe in ("u_merken", "v_merken", "uv_null"):
            yield merke(dict(merker, u=(s["jetzt"] if aufgabe == "u_merken" else 0), v=(s["jetzt"] if aufgabe == "v_merken" else 0),
                             l=(min([s["l_wert"], round(s["soc"], 1)]) if _zahl(s["soc"]) else s["m_l"])))
        # ---------- Suche: Fenster gefunden oder zurück aufs feste Ziel – erst merken, dann einstellen (sonst „von Hand“) ----------
        elif aufgabe in ("gefunden", "ersatz"):
            yield merke(dict(merker, g=ziel_neu, x=(2 if aufgabe == "gefunden" else 0), u=0, v=0))
            yield Aufruf("input_number.set_value", r.ziel, {"value": ziel_neu})
            zuletzt = t["zuletzt"].format(liste=", ".join(str(x[0]) for x in s["gelernt"])) if s["gelernt"] else ""
            yield log(t["gefunden" if aufgabe == "gefunden" else "ersatz" if suche else "suche_aus"].format(
                fund=fund, ziel=ziel_neu, zuletzt=zuletzt, lage=lage))
        # ---------- Suche, nur beobachtet: Der Akku entlädt von selbst durch den Bereich ----------
        elif aufgabe in ("o_fund", "o_leer"):
            yield merke(dict(merker, o=0, u=0))
            yield log(t["o_fund" if aufgabe == "o_fund" else "o_leer" if len(modul) == 3 else "o_blind"].format(
                ziel=ziel_neu, fund=fund, unten=s["such_unten"], lage=lage,
                von_voll=t["von_voll"].format(oben=s["oben"]) if s["m_o"] == 2 else ""))
        elif aufgabe == "fenster":
            yield merke(dict(merker, s="fenster", f=s["jetzt"]))
            yield log(t["fenster"].format(fenster=s["fenster"], bis=zeit_text(w, s["m_e"], t["zeit"]), lage=lage))
        elif aufgabe == "geprueft":
            yield merke(dict(merker, c=1))
            # selbst gefunden und bestätigt: merken (die letzten drei) – nur als Ersatz und zum Vergleich, gesucht wird jedes
            # Mal neu
            if s["m_x"] == 2 and w.gibt_es(r.gelernt):
                funde: dict[str, Any] = {"o": s["oben"]}
                for k, (z, zeit) in zip("abc", [[int(s["m_g"]), s["jetzt"]], *s["gelernt"]][:3]):
                    funde.update({k: z, k + "t": zeit})
                yield Aufruf("input_text.set_value", r.gelernt, {"value": _json(funde)})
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
            neu = {"s": "beob", "w": s["grund"], "d": str(w.jetzt().date())}
            if s["m_o"] > 0 and suche:  # die Suche beobachtet gerade: „war oben“ behalten
                neu.update(o=s["m_o"], u=s["m_u"], l=s["m_l"])
            yield merke(neu)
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

        if aufgabe in GLEICH_SICHERN:
            yield SICHERN
