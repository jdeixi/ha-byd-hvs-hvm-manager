"""Reserve nachführen (Mindest-Ladestand folgt der Selbstentladung) ohne Home Assistant – Baustein 4 (Z-035 im Backlog 2.0).

Übertragen aus dem Blueprint ``akku_reserve_nachfuehren(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``0633b8d``
(Paket 1.75.1). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Für den Winter mit wenig PV: Der Akku hält eine Reserve (Startwert), ohne dass der Wechselrichter ihn aus dem Netz
nachlädt. Sinkt der Ladestand durch den Eigenverbrauch des BMS mehr als den Abstand unter die Reserve, wird sie Schritt
für Schritt gesenkt (auf die nächste ganze Zahl über dem Ladestand, je Lauf 1 Punkt, nie unter die Untergrenze); lädt PV
den Akku über den Startwert, geht sie auf den Startwert zurück. Jede Änderung erst nach der Bestätigungszeit. Pause bei
Laden & Halten, Entlade-Bremse, Kalibrierhilfe und den Akku-Modi „Laden aus Netz“/„Entladen“. Im Notstrom folgt sie
sofort (bis 5 Punkte je Lauf). Liegt der Ladestand schon unter dem Startwert und wird noch nicht gehalten (nach dem
Einschalten, oder wenn der Startwert höher gestellt wurde), geht die Reserve nach der Bestätigungszeit einmal auf den
abgerundeten Ladestand (1.x B-139, hier Z-062). „Aus“ stellt die Reserve von vorher zurück (höchstens auf den abgerundeten Ladestand),
solange niemand sie inzwischen geändert hat. Der Merker (Text-Helfer) hält ``{"m": a|b, "v": vorher, "g": gesetzt, "s":
seit, "q": Ladestand dann, "i": Einschalten, "lt"/"ht": Beginn der Bestätigung, "f": Schreibfehler, "n":
Notstrom, "w": Prüfung „entlädt trotz Reserve“}``.

**Schreibfehler** (1.x 1.62.6, hier Z-070): ``f < 0`` heißt, seit ``-f`` nimmt der Wechselrichter den Wert nicht an. Dann
30 Minuten lang alle 5 Minuten ein Versuch, danach einmal je Stunde; eine geänderte Einstellung (Auslöser ``einstellung``)
oder ein Start (Neustart von HA oder geänderte Optionen dieses Teils) versucht es sofort. Ganz aufhören darf es nicht:
Bliebe die Reserve stehen, könnte z. B. ein GEN24 aus dem Netz nachladen. ``f > 0`` stammt von älteren Fassungen (Zeit der
letzten Meldung) und zählt nicht.

**Entlädt der Akku trotz Reserve?** (1.x B-136, hier Z-061) Nur auf „Aktiv“, solange gehalten wird, und nur unter der
Reserve: Sinkt der Ladestand um 2 Punkte in höchstens 2 h (Verdacht) und danach um noch einen in höchstens 1 h, kommen
Meldung und Logbuch-Eintrag, dann ruht die Prüfung 24 h. ``w`` ist 0 oder ``[Minuten seit s, Ladestand dort, Stufe]``
(Stufe 0 sucht, 1 Verdacht, 2 gemeldet; die Karte liest das). Es ist nur eine Warnung: Die Reserve folgt weiter, sonst
könnte der Wechselrichter bis dorthin aus dem Netz nachladen. ``haelt_echt`` gibt es nur in 2.0: Im Probelauf stellt
niemand die Reserve, der Akku entlädt dann ganz normal – der Treiber schaltet die Prüfung so lange ab.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 3):** Alle 5 Minuten, beim Start und bei einer Änderung von Stufe, Startwert
oder Untergrenze. Die Feineinstellungen (Abstand, Bestätigungszeit) gelten ab dem Auslösen (Schnappschuss), alle anderen
Zustände liest der Lauf bei seinem Start; nach dem Warten auf den Wechselrichter liest er nur noch die Reserve neu.
Variablen gehen wie in Skripten durch „ausgeben und wieder lesen“ (``_nativ``); die Filter (``int``, ``float(…)``,
``round``, ``max``/``min``) sind so nachgebaut, wie Home Assistant sie rechnet – auch die Reihenfolge in ``max``/``min``
(bei Gleichstand gewinnt das erste: ganze Zahl oder Kommazahl). Ein Merker, der mit „{“ beginnt, aber kein JSON ist,
lässt den Lauf mit Fehler enden (wie in HA).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import json
import math
from typing import Any

from .ablauf import (SICHERN, AufStart, AufTakt, Aufruf, Ausloeser, AufZustand, Lauf, Logbuch, Meldung, Warte, Welt, ganz,
                     ist_zahl, zahl)
from .laden_halten_kern import NETZ_AUS, WERTE_MUSTER
from .lastspitzen_kern import _json, _nativ
from .sprachen import komma, logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Stufen-Helfers (auch englisch)
PAUSE_MODI = ("Laden aus Netz", "Entladen")  # Werte des Akku-Modus (auch englisch)

TEXTE = {
    "de": {
        "log": "Akku Reserve nachführen",
        "aus_ok": "ausgeschaltet · Reserve wieder {z} %{vorher} · Ladestand {soc}",
        "vorher": " (vorher {v} %, höchstens der Ladestand)",
        "aus_fehler": "ausgeschaltet, aber die Reserve ließ sich nicht auf {z} % stellen (steht auf {ist}) – {f_text}",
        "f_neu": "neuer Versuch alle 5 Minuten, nach 30 Minuten nur noch einmal je Stunde",
        "f_seit": "seit {h} h, neuer Versuch in einer Stunde",
        "aus_fremd": "ausgeschaltet · Reserve bleibt {res} % (inzwischen von außen geändert)",
        "beob_ende": "Beobachten beendet",
        "ein": "{wer} · Reserve {res} %, Startwert {start} %, Untergrenze {unter} % · Ladestand {soc}",
        "ein_aktiv": "eingeschaltet",
        "ein_beob": "beobachtet ab jetzt",
        "fremd": "Reserve von außen auf {res} % gestellt (war {g} %) – übernommen",
        "wieder": "Reserve wieder auf den Startwert {neu} %",
        "start": "Reserve auf den Startwert {neu} %",
        "auf": "hält ab jetzt: Reserve {cur} → {neu} %",
        "senkt": "senkt Reserve {cur} → {neu} %",
        "wuerde": "würde (nur beobachtet): ",
        "betrieb": "{text} · Ladestand {soc}",
        "notstrom": " · Notstrom",
        "unten": " · Untergrenze erreicht",
        "fehler": "Reserve ließ sich nicht auf {neu} % stellen (steht auf {ist}) – {f_text}",
        "titel": "Akku – Reserve nachführen",
        "leck": "Achtung: Der Akku entlädt weiter, obwohl die Reserve ihn halten soll (Ladestand {soc}, Reserve {res} %, "
                "Startwert {start} %). So schnell sinkt er durch den Eigenverbrauch des BMS nicht. Bitte prüfen: Hält der "
                "Wechselrichter diese Reserve (Fronius: Ist Notstrom eingerichtet)? Ist als „Ladestand“ der Sensor eingetragen, mit dem der Wechselrichter "
                "rechnet? Ändert eine andere Automation die Reserve oder die Speichersteuerung? Die Reserve wird bis zur "
                "Untergrenze {unter} % weiter mitgesenkt.",
        "leck_log": "Achtung: Der Akku entlädt trotz Reserve weiter (Ladestand {soc}, Reserve {res} %) – hält der "
                    "Wechselrichter diese Reserve? Steht als „Ladestand“ der Sensor, mit dem er rechnet?",
    },
    "en": {
        "log": "Battery follow-down reserve",
        "aus_ok": "switched off · reserve back to {z} %{vorher} · state of charge {soc}",
        "vorher": " (before {v} %, at most the state of charge)",
        "aus_fehler": "switched off, but the reserve could not be set to {z} % (it is {ist}) – {f_text}",
        "f_neu": "retrying every 5 minutes, after 30 minutes only once an hour",
        "f_seit": "for {h} h, retrying in an hour",
        "aus_fremd": "switched off · reserve stays at {res} % (changed from outside in the meantime)",
        "beob_ende": "Observing ended",
        "ein": "{wer} · reserve {res} %, start value {start} %, lower limit {unter} % · state of charge {soc}",
        "ein_aktiv": "switched on",
        "ein_beob": "observing from now on",
        "fremd": "Reserve set to {res} % from outside (was {g} %) – adopted",
        "wieder": "Reserve back to the start value {neu} %",
        "start": "Reserve to the start value {neu} %",
        "auf": "holding from now on: reserve {cur} → {neu} %",
        "senkt": "lowers reserve {cur} → {neu} %",
        "wuerde": "would (observed only): ",
        "betrieb": "{text} · state of charge {soc}",
        "notstrom": " · backup power",
        "unten": " · lower limit reached",
        "fehler": "Reserve could not be set to {neu} % (it is {ist}) – {f_text}",
        "titel": "Battery – follow-down reserve",
        "leck": "Warning: the battery keeps discharging although the reserve should hold it (state of charge {soc}, reserve "
                "{res} %, start value {start} %). The BMS's own consumption does not lower it this fast. Please check: does "
                "the inverter hold this reserve (Fronius: is backup power set up)? Is the sensor entered as “State of charge” the one the inverter uses? Does "
                "another automation change the reserve or the storage control? The reserve is still lowered down "
                "to the lower limit of {unter} %.",
        "leck_log": "Warning: the battery keeps discharging despite the reserve (state of charge {soc}, reserve {res} %) – "
                    "does the inverter hold this reserve? Is the “State of charge” sensor the one it uses?",
    },
}

# Prüfung „entlädt trotz Reserve“: (Punkte, höchstens Minuten) für Verdacht und Meldung, danach Ruhe (Minuten)
LECK_SUCHE, LECK_VERDACHT, LECK_RUHE = (2, 120), (1, 60), 1440


@dataclass(frozen=True)
class ReserveRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    soc: str  # Ladestand (%), am besten der, mit dem der Wechselrichter rechnet
    reserve: str  # number „Notstromreserve“ bzw. Mindest-Ladestand des Wechselrichters
    stufe: str  # Helfer „Akku Reserve nachführen“ (Aus / Nur beobachten / Aktiv)
    start: str  # Helfer „Startwert“ (%)
    untergrenze: str  # Helfer „Untergrenze“ (%)
    merker: str  # Text-Helfer „Merker Reserve nachführen“
    modus: str  # Akku-Modus der Steuerung
    halten: str  # Schalter „Laden & Halten“
    halten_vorher: str  # Helfer „Reserve vor dem Halten“ (ab 5: Laden & Halten hat noch nicht zurückgestellt)
    bremse_merker: str  # Merker der Entlade-Bremse (beginnt mit „{“: die Bremse hat die Reserve angehoben)
    kalib: str  # Schalter „Kalibrierhilfe greift ein“
    werte: str | None = None  # Text-Helfer „Einstellungen Reserve“ (schreibt die Karte: a = Abstand, m = Minuten)
    backup: tuple[str, ...] = ()  # binary_sensor: an = Notstrom
    netzstatus: tuple[str, ...] = ()  # sensor: off_grid / off_grid_operating = Notstrom


@dataclass(frozen=True)
class ReserveEinstellungen:
    abstand: float = 1  # Punkte unter der Reserve, ab denen gesenkt wird (1–1,5)
    bestaetigung: float = 10  # Minuten, die ein Zustand anhalten muss (0–60)
    reserve_max: float = 95  # höchster Wert, den der Ablauf selbst wählt (50–100; GEN24: 95)
    sprache: str = "de"


def _kein_json(x: str) -> Any:
    raise ValueError(f"kein JSON: {x}")  # NaN/Infinity: orjson in HA liest sie nicht


def _nummer(v: Any) -> bool:
    """Jinja ``is number`` (auch Wahrheitswerte)."""
    return isinstance(v, (int, float))


def _zahlwert(v: Any) -> bool:
    """``(v is number and v is not boolean) or (v is string and v | is_number)``"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v))


def _rund(v: float) -> int:
    """``| round(0)`` ohne Ersatzwert: banker's rounding, ganze Zahl; NaN/unendlich → Fehler wie in HA."""
    return int(round(float(v), 0))


def _oben(v: float) -> int:
    """``| round(0, 'ceil') | int``"""
    return int(math.ceil(float(v)))


def _unten(v: float) -> int:
    """``| round(0, 'floor') | int``"""
    return int(math.floor(float(v)))


def _int(v: Any) -> int:
    """``| int`` ohne Ersatzwert (``forgiving_int``): nicht lesbar → Fehler wie in HA."""
    r = ganz(v, None)  # type: ignore[arg-type]
    if r is None:
        raise ValueError(f"int: {v!r}")
    return r


def _ist_w(v: Any) -> bool:
    """``m_w is sequence and m_w is not string and m_w | length == 3``"""
    return isinstance(v, (list, tuple)) and len(v) == 3


class Reserve:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser."""

    MODUS, MAX = "queued", 3

    def __init__(self, rollen: ReserveRollen, einstellungen: ReserveEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or ReserveEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        self.haelt_echt: Callable[[], bool] = lambda: True  # setzt der Treiber: False im Probelauf (keine Leck-Prüfung)

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        r = self.r
        return [AufZustand("einstellung", (r.stufe, r.start, r.untergrenze)), AufStart("start"), AufTakt("takt", 5)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.soc, r.reserve, r.stufe, r.start, r.untergrenze, r.merker, r.modus, r.halten, r.halten_vorher,
               r.bremse_merker, r.kalib, r.werte, *r.backup, *r.netzstatus]
        return [e for e in ids if e]

    # ---- Schnappschuss: die obersten Variablen gelten ab dem Auslösen --------------------------------------------------

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        werte = self._werte(w)
        v = werte.get("a")
        abstand = _nativ(min([max([float(v), 1]), 1.5]) if _zahlwert(v) else self.e.abstand)
        v = werte.get("m")
        minuten = _nativ(min([max([float(v), 0]), 60]) if _zahlwert(v) else self.e.bestaetigung)
        return replace(a, daten=(abstand, minuten))

    # ---- Ablauf ---------------------------------------------------------------------------------------------------

    def _st(self, w: Welt, e: str | None) -> str:
        return w.zustand(e) if e else "unknown"

    def _soc_text(self, soc: float, sprache: str) -> str:
        t = "%.1f" % soc  # noqa: UP031 – wie ``'%.1f' | format(soc)``
        return (t.replace(".", ",").replace(",0", "") if komma(sprache) else t.replace(".0", "")) + " %"

    def _reserve_ist(self, w: Welt) -> int:
        """``states(reserve_entity) | float(-1) | round(0) | int``"""
        return _rund(zahl(self._st(w, self.r.reserve), -1))

    @staticmethod
    def _leck(m_w: Any, jetzt_min: int, soc1: float) -> Any:
        """Nächster Stand von ``w``, wenn der Ladestand unter der Reserve liegt: neu beginnen, weiterzählen oder lassen."""
        if not _ist_w(m_w) or m_w[2] == 2:
            return [jetzt_min, soc1, 0]
        punkte, minuten = LECK_VERDACHT if m_w[2] == 1 else LECK_SUCHE
        if not 0 <= jetzt_min - m_w[0] <= minuten:
            return [jetzt_min, soc1, 0]
        if round(m_w[1] - soc1, 1) >= punkte:
            return [jetzt_min, soc1, m_w[2] + 1]
        return m_w

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, t, st = self.r, self.tl, lambda e: self._st(w, e)
        margin, confirm_minutes = a.daten if a.daten is not None else (self.e.abstand, self.e.bestaetigung)

        # ---- Variablen (je ausgeben und wieder lesen) ----
        stufe = _nativ(st(r.stufe))
        aktiv = stufe == AKTIV
        beob = stufe == BEOBACHTEN
        soc = _nativ(zahl(st(r.soc), None))
        soc_ok = _nummer(soc) and 0 <= soc <= 100
        soc_txt = _nativ(self._soc_text(soc, logsprache(self.e.sprache)) if soc_ok else "–")
        fs = _unten(soc) if soc_ok else None
        x = zahl(st(r.reserve), None)
        res = _nativ(_rund(x) if _nummer(x) else None)
        rmin = _oben(zahl(w.attribut(r.reserve, "min"), 0))
        rmax = _unten(zahl(w.attribut(r.reserve, "max"), 100))
        roben = min([rmax, min([max([_int(zahl(self.e.reserve_max, 95)), 50]), 100])])
        unter = max([_oben(zahl(st(r.untergrenze), 5)), rmin, 0])
        start = min([max([_rund(zahl(st(r.start), 0)), unter]), roben])
        jetzt = int(w.jetzt().timestamp())
        confirm_s = _int(zahl(confirm_minutes, 10) * 60)
        halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 5
        bremse = st(r.bremse_merker).startswith("{")
        modus = _nativ(st(r.modus))
        notstrom = (len([e for e in r.backup if st(e) == "on"]) > 0
                    or len([e for e in r.netzstatus if st(e) in NETZ_AUS]) > 0)
        pause = halten or bremse or st(r.kalib) == "on" or modus in PAUSE_MODI
        m_text = st(r.merker)
        merker = _nativ(json.loads(m_text, parse_constant=_kein_json) if m_text.startswith("{") else {})
        if not isinstance(merker, dict):  # Text, der mit „{“ beginnt, aber nach dem Lesen keiner ist
            merker = {}
        m_m = _nativ(merker.get("m", ""))
        m_v = _nativ(merker.get("v"))
        m_g = _nativ(merker.get("g"))
        m_s = ganz(merker.get("s", 0), 0)
        m_q = _nativ(merker.get("q", 0))
        m_i = ganz(merker.get("i", 0), 0)
        m_lt = ganz(merker.get("lt", 0), 0)
        m_ht = ganz(merker.get("ht", 0), 0)
        m_f = ganz(merker.get("f", 0), 0)
        m_n = ganz(merker.get("n", 0), 0)
        m_w = _nativ(merker.get("w", 0))
        n_neu = 1 if notstrom else 0
        # Schreibfehler (1.x 1.62.6): f < 0 = seit -f; die ersten 30 Minuten alle 5 Minuten, danach einmal je Stunde
        f_t = -m_f if m_f < 0 else 0
        versuch = bool(f_t == 0 or jetzt - f_t < 1800 or (jetzt - f_t) % 3600 < 300 or a.id in ("einstellung", "start"))
        f_fehl = m_f if f_t > 0 else -jetzt
        f_melden = f_t == 0 or jetzt - f_t >= 1800
        f_text = t["f_neu"] if f_t == 0 else t["f_seit"].format(h=int(round((jetzt - f_t) / 3600, 0)))
        cur = _nativ(res if aktiv else (m_g if _nummer(m_g) else res))
        fremd = bool(aktiv and m_m == "a" and _nummer(res) and _nummer(m_g) and res != _int(m_g))
        tief = bool(soc_ok and _nummer(cur) and cur > unter and soc < cur - max([zahl(margin, 1), 1]))
        hoch = bool(soc_ok and _nummer(cur) and soc >= start and cur != start)
        # m_s == 0: hält noch nicht. Beim Halten nie anheben – was PV geladen hat, darf das Haus wieder verbrauchen
        auf = bool((m_i == 1 or ((m_s == 0 or m_n == 1) and not notstrom)) and soc_ok and _nummer(cur) and soc < start and fs > cur)
        if hoch:
            n: Any = start
        elif tief:
            n = max([unter, fs + 1, cur - (5 if notstrom else 1)])
        elif auf:
            n = fs
        else:
            n = cur
        neu = _nativ(min([max([n, rmin]), roben]) if _nummer(n) else None)
        lt_neu = (m_lt if m_lt > 0 else jetzt) if tief else 0
        ht_neu = (m_ht if m_ht > 0 else jetzt) if (hoch or auf) else 0
        reif = bool(_nummer(neu) and _nummer(cur) and neu != cur
                    and ((tief and (notstrom or jetzt - lt_neu >= confirm_s))
                         or ((hoch or auf) and jetzt - ht_neu >= confirm_s)))
        darf = bool(reif and (neu < cur or (_nummer(fs) and neu <= fs)))
        # Entlädt der Akku trotz Reserve? Gezählt wird nur unter der Reserve: Was PV darüber geladen hat, darf das Haus
        # wieder verbrauchen.
        soc1 = _nativ(round(soc, 1) if soc_ok else 0)
        w_t = (jetzt - m_s) // 60 if m_s > 0 else 0
        if not (aktiv and m_s > 0 and soc_ok and soc < start and self.haelt_echt()):
            w_neu: Any = 0
        elif _ist_w(m_w) and m_w[2] == 2 and 0 <= w_t - m_w[0] < LECK_RUHE:
            w_neu = m_w
        elif notstrom or not _nummer(cur) or soc >= cur:
            w_neu = 0
        else:
            w_neu = _nativ(self._leck(m_w, w_t, soc1))
        leck = _ist_w(w_neu) and w_neu[2] == 2 and not (_ist_w(m_w) and m_w[2] == 2)

        def merke(**neu_werte: Any) -> Aufruf:
            return Aufruf("input_text.set_value", r.merker, {"value": _json({**merker, **neu_werte})})

        def log(text: str) -> Logbuch:
            return Logbuch(t["log"], text, r.stufe)

        # ---------- Aus (oder Wechsel zu „Nur beobachten“): gemerkte Reserve zurückstellen ----------
        if m_m == "a" and not aktiv and not pause:
            if _nummer(res) and _nummer(m_g) and res == _int(m_g) and _nummer(m_v) and _nummer(fs):
                zurueck = _nativ(min([max([min([_int(m_v), fs]), rmin]), rmax]))
                if zurueck != res and versuch:
                    yield Aufruf("number.set_value", r.reserve, {"value": zurueck}, weiter=True)
                    yield Warte(lambda: self._reserve_ist(w) == zurueck, 60)
                if self._reserve_ist(w) == zurueck:
                    yield Aufruf("input_text.set_value", r.merker, {"value": ""})
                    vorher = t["vorher"].format(v=_int(m_v)) if zurueck < _int(m_v) else ""
                    yield log(t["aus_ok"].format(z=zurueck, vorher=vorher, soc=soc_txt))
                else:  # Merker bleibt, bis die Reserve zurückgestellt ist
                    if versuch and f_fehl != m_f:
                        yield merke(f=f_fehl)
                    if versuch and f_melden:
                        yield log(t["aus_fehler"].format(z=zurueck, ist=st(r.reserve), f_text=f_text))
            elif _nummer(res) and _nummer(m_g) and res != _int(m_g):  # inzwischen von außen geändert: so lassen
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
                yield log(t["aus_fremd"].format(res=res))

        # ---------- Beobachten beendet: Merker leeren ----------
        elif m_m == "b" and not beob:
            yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            yield log(t["beob_ende"])

        # ---------- Einschalten: merken, noch nichts schreiben (Änderungen nur nach Bestätigung) ----------
        elif (aktiv or beob) and m_m == "" and not pause and soc_ok and _nummer(res):
            m = {"m": "a" if aktiv else "b", "v": res, "g": res, "s": jetzt if soc < start else 0,
                 "q": soc1 if soc < start else 0, "i": 1, "lt": 0, "ht": 0, "f": 0, "n": n_neu}
            yield Aufruf("input_text.set_value", r.merker, {"value": _json(m)})
            if aktiv:  # gleich sichern (1.x B-251): Nach einem Absturz käme die bisherige Reserve sonst nicht mehr zurück
                yield SICHERN
            yield log(t["ein"].format(wer=t["ein_aktiv"] if aktiv else t["ein_beob"], res=res, start=start, unter=unter,
                                      soc=soc_txt))

        # ---------- Betrieb: Reserve ändern (Aktiv) bzw. mitrechnen (Beobachten) ----------
        elif ((aktiv and m_m == "a") or (beob and m_m == "b")) and not pause and soc_ok and _nummer(cur):
            if fremd:
                yield log(t["fremd"].format(res=res, g=_int(m_g)))
            if darf and versuch:  # nach Schreibfehlern nur zu den Versuchszeiten
                if aktiv:
                    yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)
                    yield Warte(lambda: self._reserve_ist(w) == neu, 60)
                ok = (not aktiv) or self._reserve_ist(w) == neu
                s_neu = _nativ((m_s if m_s > 0 else jetzt) if neu < start else 0)
                q_neu = _nativ((m_q if m_s > 0 else soc1) if neu < start else 0)
                # beim ersten Senken zählt der Abfall ab der bisherigen Reserve (der Ladestand war eben noch darüber)
                w_erst = w_neu
                if aktiv and tief and not notstrom and m_s == 0 and neu < start and self.haelt_echt():
                    w_erst = _nativ([0, max([cur - 1, soc1]), 0])
                if hoch and neu > cur and m_s > 0:
                    text = t["wieder"].format(neu=neu)
                elif hoch:
                    text = t["start"].format(neu=neu)
                elif auf:
                    text = t["auf"].format(cur=cur, neu=neu)
                else:
                    text = t["senkt"].format(cur=cur, neu=neu)
                text = _nativ(text)
                if ok:
                    yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, f=0, n=n_neu, w=w_erst)
                    # die erste eigene Änderung gleich sichern (1.x B-251): Nach einem Absturz gälte sie sonst als „von außen gestellt“
                    if aktiv and ganz(m_g, 0) == ganz(m_v, 0) and neu != ganz(m_v, 0):
                        yield SICHERN
                    # beim Beobachten entlädt der Akku normal weiter: nur den ersten Schritt, jeden 5. Punkt und die Untergrenze
                    if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:
                        zeile = t["betrieb"].format(text=text if aktiv else t["wuerde"] + str(text), soc=soc_txt)
                        if notstrom:
                            zeile += t["notstrom"]
                        if neu <= unter and neu < start:
                            zeile += t["unten"]
                        yield log(zeile)
                else:
                    yield merke(g=(res if fremd else m_g), lt=lt_neu, ht=ht_neu, n=n_neu, f=f_fehl, w=w_neu)
                    if f_melden:
                        yield log(t["fehler"].format(neu=neu, ist=st(r.reserve), f_text=f_text))
            else:
                # sonst nur Merker nachführen (Bestätigungszeiten, übernommener Wert, Einschalt-Anheben erledigt). Ist nichts
                # mehr zu schreiben, endet eine Fehlerserie (f = 0); wartet ein Wert auf den nächsten Versuch, bleibt sie.
                i_neu = 1 if auf else 0
                f_rest = 0 if f_t > 0 and not darf else m_f
                if (fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n or w_neu != m_w
                        or f_rest != m_f):
                    yield merke(g=(res if fremd else m_g), lt=lt_neu, ht=ht_neu, i=i_neu, n=n_neu, f=f_rest, w=w_neu)
            if leck:  # nur warnen – die Reserve folgt weiter
                werte = {"soc": soc_txt, "res": _rund(zahl(st(r.reserve), cur)), "start": start, "unter": unter}
                yield log(t["leck_log"].format(**werte))
                text = self.t["leck"].format(**{**werte, "soc": self._soc_text(soc, self.e.sprache)})
                yield Meldung("", self.t["titel"], text, log=(t["titel"], t["leck"].format(**werte)))

        # ---------- Pause: laufende Prüfung „entlädt trotz Reserve“ vergessen (danach beginnt sie neu) ----------
        elif pause and aktiv and m_m == "a" and _ist_w(m_w) and m_w[2] != 2:
            yield merke(w=0)
        # Auch das Ausschalten gleich sichern, sonst liefe die Funktion nach einem Absturz weiter (1.x B-251)
        if m_m == "a" and not st(r.merker).startswith("{"):
            yield SICHERN
