"""Netzziel (Spitzen kappen und Einspeisen) ohne Home Assistant – Baustein 3 (Z-034 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_netzziel(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``4b3cdf6`` (Paket
1.79.5). Mit 1.44.7: Ein Wert gilt nur als gesetzt, wenn er passt oder sich beim Schreiben bewegt hat und kein harmloser Wert ist
(B-082). Mit 1.79.5: Eine Pause „von Hand“ übersteht einen Ausfall der Vorhersage (B-248), und steht im Eigenverbrauch schon ein
Zielwert, den dieser Ablauf nicht gesetzt hat, meldet er nach 10 Minuten einmal, worauf er wartet (B-265).
Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch dieselben
Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Stellt die Eigenverbrauchs-Optimierung des Wechselrichters (Web-Zugang von fronius_modbus) für eine Zeit auf einen
festen Wert am Netzanschluss. Zwei Aufgaben, beide mit eigenem Stufen-Helfer und Einstellungen (Text) aus der Karte:

- **Spitzen kappen** („Lastspitzen“): Wird der Akku leer, kommen einige hundert Watt gleichmäßig aus dem Netz. Drei
  Stufen nach Ladestand (je leerer, desto mehr Netzbezug); eine Stufe endet erst 4 % darüber.
- **Einspeisen:** In einem Zeitfenster mit fester Leistung ins Netz, bis der Akku den eingestellten Ladestand hat.

Setzt aus, solange der Akku-Modus nicht „Automatik“ ist, Laden & Halten läuft, eine andere Automatik den Steuermodus
benutzt oder der Ladestand nicht frisch ist. Wer während des Laufs selbst auf „Automatisch“ oder einen harmlosen Wert
(0 bis 200 W) stellt, pausiert ihn nach drei Minuten. Am Ende 20 W und zurück auf „Automatisch“.

**Zwei Stufen:** Die Stufen „Lastspitzen“ und „Einspeisen“ sind (wie in 1.x) Helfer, die die Karte umschaltet (``Aus``,
``Nur beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer
ausführt.

**Wie Home Assistant (mode: single, max_exceeded: silent):** Jede Minute (Sekunde 0); solange ein Lauf noch wartet,
fällt der nächste Takt still weg. Die Bedingungen gelten beim Auslösen (Schnappschuss), alle anderen Zustände liest der
Lauf bei seinem Start. Die Vorlagen-Filter (``int(0)``, ``float(none)``, ``round(0)``, ``today_at``) sind so
nachgebaut, wie Home Assistant sie rechnet – auch für schiefe Einstellungen. Ein Merker oder eine Einstellung, die mit
„{“ beginnt, aber kein JSON ist, lässt die Bedingung bzw. den Lauf mit Fehler enden (wie in HA).
"""

from __future__ import annotations

from ast import literal_eval
from dataclasses import dataclass
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import SICHERN, Aufruf, Ausloeser, AufTakt, Lauf, Logbuch, Meldung, Warte, Welt, ganz, ist_zahl, kurz_weg, runden, zahl
from .sprachen import logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte der Stufen-Helfer (auch englisch)
STUFEN = (AUS, BEOBACHTEN, AKTIV)
AUTOMATIK = "Automatik"
K_STUFEN = [[24, 500], [15, 1200], [10, 1900]]  # Ladestand unter … % → … W aus dem Netz
K_MONATE = [1, 2, 3, 10, 11, 12]
F_MONATE = [5, 6, 7, 8]
_ZAHL = re.compile(r"^[+-]?(?!0\d)\d*(?:\.\d*)?$")  # wie _IS_NUMERIC in homeassistant/helpers/template

TEXTE = {
    "de": {
        "log": "Akku Netzziel",  # nur für „Nur beobachten – würde …“ der Integration
        "log_f": "Akku Einspeisen",
        "log_k": "Akku Lastspitzen",
        "beob": "nur beobachtet: {txt}",
        "hand": "setzt aus: Zielwert wurde von Hand geändert",
        "beendet": "beendet, Eigenverbrauch wieder automatisch",
        "f_txt": "speist {w} W ein, bis {ziel} % oder {bis} (Ladestand {soc} %)",
        "k_txt": "holt {w} W aus dem Netz (Ladestand {soc} %)",
        "titel": "Akku-Steuerung – Achtung",
        "meldung": "Die Eigenverbrauchs-Optimierung lässt sich nicht auf „Automatisch“ stellen (Zielwert {w} W). Bitte am "
                   "Wechselrichter prüfen.",
        "fremd_f": "Das Einspeisen",
        "fremd_k": "Das Spitzenkappen",
        "fremd": "{wer} wartet: Im Eigenverbrauch steht ein eigener Zielwert{wert}, den diese Automation nicht gesetzt hat. So lange "
                 "tut sie nichts. Soll sie arbeiten, in der Karte unter „Eigenverbrauch“ auf „Automatisch“ stellen.",
    },
    "en": {
        "log": "Battery grid target",
        "log_f": "Battery feed-in",
        "log_k": "Battery peak loads",
        "beob": "observed only: {txt}",
        "hand": "pauses: target value was changed by hand",
        "beendet": "ended, self-consumption automatic again",
        "f_txt": "feeds in {w} W until {ziel} % or {bis} (state of charge {soc} %)",
        "k_txt": "draws {w} W from the grid (state of charge {soc} %)",
        "titel": "Battery control – warning",
        "meldung": "The self-consumption optimisation cannot be set to “Automatic” (target value {w} W). Please check the "
                   "inverter.",
        "fremd_f": "Feed-in",
        "fremd_k": "Capping peaks",
        "fremd": "{wer} is waiting: self-consumption is set to an own target{wert} that this automation did not set. Meanwhile it "
                 "does nothing. If it should work, set “Self-consumption” to “Automatic” in the card.",
    },
}


@dataclass(frozen=True)
class NetzzielRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    optimierung: str  # select „Eigenverbrauchs-Optimierung“ (auto / manual) – fronius_modbus mit Web-Zugang
    einspeisung: str  # number „Ziel-Einspeisung“ (W; + = Einspeisung, − = Netzbezug; bei „auto“ nicht lesbar)
    steuermodus: str  # select „Speicher-Steuermodus“ (nur gelesen: läuft eine andere Automatik?)
    soc: str  # Ladestand (%)
    stufe_k: str  # Helfer „Stufe Lastspitzen“
    werte_k: str  # Text-Helfer „Einstellungen Lastspitzen“ (schreibt die Karte)
    stufe_f: str  # Helfer „Stufe Einspeisen“
    werte_f: str  # Text-Helfer „Einstellungen Einspeisen“ (schreibt die Karte)
    merker: str  # Text-Helfer „Merker Netzziel“
    modus: str  # Akku-Modus der Steuerung
    halten: str  # Schalter „Laden & Halten“
    prognose: str | None = None  # PV-Vorhersage für morgen (kWh), nur fürs Einspeisen; leer = ohne Vorhersage


@dataclass(frozen=True)
class NetzzielEinstellungen:
    prognose_min: float = 25  # nur einspeisen, wenn mindestens so viel vorhergesagt ist (kWh); die Karte geht vor
    sprache: str = "de"


def _nativ(wert: Any) -> Any:
    """Ein Wert, der in einer Vorlage ausgegeben und (wie Variablen in Skripten) wieder gelesen wird."""
    text = str(wert)
    try:
        r = literal_eval(text)
    except (ValueError, TypeError, SyntaxError, MemoryError):
        return text
    if not isinstance(r, (str, complex)) and (not isinstance(r, (int, float)) or isinstance(r, bool)
                                              or _ZAHL.match(text) is not None):
        return r
    return text


def _heute_um(j: datetime, zeit: str) -> datetime:
    """``today_at(zeit)`` (``dt_util.parse_time``: „H:M“ oder „H:M:S“, weitere Teile zählen nicht)."""
    teile = str(zeit).split(":")
    try:
        if len(teile) < 2:
            raise ValueError
        t = dtime(int(teile[0]), int(teile[1]), int(teile[2]) if len(teile) > 2 else 0)
    except (ValueError, OverflowError):
        raise ValueError(f"could not convert {type(zeit).__name__} to datetime: '{zeit}'") from None
    return datetime.combine(j.date(), t, j.tzinfo)


def _json(d: dict) -> str:
    """``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def _objekt(t: str) -> dict:
    """``(t | from_json) if t.startswith('{') else {}`` – kein JSON: Fehler wie in HA."""
    return json.loads(t) if t.startswith("{") else {}


class Netzziel:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "single", 1

    def __init__(self, rollen: NetzzielRollen, einstellungen: NetzzielEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or NetzzielEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 1)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.optimierung, r.einspeisung, r.steuermodus, r.soc, r.stufe_k, r.werte_k, r.stufe_f, r.werte_f, r.merker,
               r.modus, r.halten, r.prognose]
        return [e for e in ids if e]

    # ---- Schnappschuss beim Auslösen: die Bedingungen ------------------------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        r = self.r
        # nach einem Neustart erst weitermachen, wenn Helfer und Wechselrichter lesbar sind
        if not (w.zustand(r.optimierung) in ("auto", "manual") and w.zustand(r.merker) != "unavailable"
                and w.zustand(r.stufe_k) in STUFEN and w.zustand(r.stufe_f) in STUFEN):
            return None
        # Takt nur, wenn es etwas zu tun gibt: beide Stufen „Aus“ und nichts mehr zurückzustellen → nichts
        try:
            m = _objekt(w.zustand(r.merker))
        except ValueError:  # kein JSON: die Bedingung scheitert, die Automation läuft nicht (wie in HA)
            return None
        m = m if isinstance(m, dict) else {}
        if not (w.zustand(r.stufe_k) != AUS or w.zustand(r.stufe_f) != AUS or len(m) < 7
                or ganz(m.get("w", 0), 0) != 0 or ganz(m.get("p", 0), 0) != 0 or ganz(m.get("k", 0), 0) != 0
                or ganz(m.get("r", 0), 0) != 0):
            return None
        return a

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _soc(self, w: Welt) -> float | None:
        """Ladestand nur, solange er frisch ist (ein eingefrorener Wert würde endlos aus dem Netz laden)."""
        r = self.r
        if not w.gibt_es(r.soc):
            return None
        s = w.zustand(r.soc)
        gemeldet = w.gemeldet(r.soc)
        if ist_zahl(s) and gemeldet is not None and (w.jetzt() - gemeldet).total_seconds() < 3600:
            return float(s)
        return None

    def _k_neu(self, k_an: bool, soc: float | None, stufen: Any, m_k: int) -> int:
        """Stufe nach Ladestand, gelöst erst 4 % darüber."""
        if not k_an or soc is None:
            return 0
        lo = hi = 0
        for i, s in enumerate(stufen, 1):
            # ein fehlender Index ist in der Vorlage „Undefined“ – jeder Vergleich damit scheitert wie hier
            if soc < s[0]:
                lo = i
            if soc < s[0] + 4:
                hi = i
        return max(lo, min(m_k, hi))

    def _fenster(self, w: Welt, wf: dict, f_von: str, f_bis: str) -> list[int]:
        """Läuft gerade ein Einspeise-Zeitfenster? [Beginn, Ende] oder [0, 0]."""
        j = w.jetzt()
        out = [0, 0]
        for d in (0, 1):
            a = _heute_um(j, f_von) - timedelta(days=d)
            b = _heute_um(j, f_bis) - timedelta(days=(d if f_bis > f_von else d - 1))
            if a <= j < b and a.month in wf.get("m", F_MONATE):
                out = [int(a.timestamp()), int(b.timestamp())]
        return out

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, t = self.r, self.tl
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        jetzt = int(w.jetzt().timestamp())
        s_k = w.zustand(r.stufe_k)
        s_f = w.zustand(r.stufe_f)
        wk = _objekt(w.zustand(r.werte_k))
        wf = _objekt(w.zustand(r.werte_f))
        # Mindest-Vorhersage: Feineinstellung der Karte (v) vor der Einstellung, auf deren Bereich begrenzt
        v = wf.get("v")
        if (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v)):
            f_prog_min: float = min(max(float(v), 0), 200)
        else:
            f_prog_min = self.e.prognose_min
        merker = _objekt(w.zustand(r.merker))
        m_w = ganz(merker.get("w", 0), 0)
        m_s = _nativ(merker.get("s", ""))
        m_p = ganz(merker.get("p", 0), 0)
        m_k = ganz(merker.get("k", 0), 0)
        m_f = ganz(merker.get("f", 0), 0)
        m_b = ganz(merker.get("b", 0), 0)
        m_r = ganz(merker.get("r", 0), 0)
        sco = w.zustand(r.optimierung)
        wert = zahl(w.zustand(r.einspeisung), None)
        soc = self._soc(w)
        # Ladestand erst kurz nicht lesbar (1.x B-238): Dann bleibt, was läuft (Stufe, Zielwert, Pause), und nichts Neues beginnt. Ein
        # alter, aber lesbarer Wert beendet sofort.
        kurz = kurz_weg(w, r.soc)
        steuer = w.zustand(r.steuermodus)
        # läuft etwas anderes? (Steuermodus nicht lesbar: nicht anfangen, aber auch nicht aufhören)
        sperre = ((soc is None and not kurz) or w.zustand(r.halten) == "on" or w.zustand(r.modus) != AUTOMATIK
                  or (steuer != "auto" and not (m_w != 0 and steuer in ("unavailable", "unknown"))))
        # ---- Spitzen kappen: Stufe nach Ladestand, gelöst erst 4 % darüber ----
        stufen = wk.get("k", K_STUFEN)
        k_an = s_k != AUS and ganz(wk.get("ka", 0), 0) == 1 and w.jetzt().month in wk.get("m", K_MONATE)
        k_neu = min([m_k, len(stufen)]) if k_an and kurz else self._k_neu(k_an, soc, stufen, m_k)
        # fehlt der Wert: Fehler wie „Undefined | int(0)“
        k_w = 0 if k_neu == 0 else m_w if kurz and m_w < 0 else 0 - ganz(stufen[k_neu - 1][1], 0)
        # ---- Einspeisen: läuft gerade ein Zeitfenster? ----
        f_von = f"{wf.get('a', '20:00')}:00"
        f_bis = f"{wf.get('e', '23:00')}:00"
        f_ziel = max(ganz(wf.get("s", 45), 45), 10)
        fenster = self._fenster(w, wf, f_von, f_bis)
        # Die Vorhersage entscheidet nur über den Beginn: Was läuft, läuft weiter, und eine Pause „von Hand“ des Einspeisens (m_k = 0:
        # nicht vom Kappen) bleibt, auch wenn der Sensor kurz ausfällt oder unter die Grenze sinkt (1.x B-248)
        sonne = (not r.prognose or zahl(w.zustand(r.prognose), 0) >= zahl(f_prog_min, 0) or m_w > 0
                 or (m_p == 1 and m_k == 0 and s_f == AKTIV))
        # Ladestand kurz weg: Das Zeitfenster gilt nur weiter, wenn schon eingespeist wird oder eine Pause läuft
        f_w = ((m_w if kurz and m_w > 0 else ganz(wf.get("p", 1500), 0)) if s_f != AUS and fenster[0] > 0 and fenster[0] != m_f
               and (soc > f_ziel if soc is not None else kurz and (m_w > 0 or m_p == 1)) and sonne else 0)
        # ---- Ergebnis ----
        wer = "f" if s_f == AKTIV and f_w > 0 else "k" if s_k == AKTIV and k_w < 0 else ""
        # Ladestand kurz weg: höchstens der Wert, der schon gesetzt ist – nichts beginnt, keine andere Stufe
        soll = 0 if sperre or wer == "" else f_w if wer == "f" else k_w
        if kurz and soll != m_w:
            soll = 0
        # ein Zeitfenster ist fertig, wenn der Ladestand erreicht ist (sonst begänne es nach dem Anstieg von vorn)
        neu_f = fenster[0] if m_w > 0 and fenster[0] > 0 and soc is not None and soc <= f_ziel else m_f
        # von Hand geändert? Erst nach drei Minuten und nur bei einem harmlosen Wert
        anders = (m_w != 0 and m_s == "ok"
                  and (sco == "auto" or (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) > 15)))
        hand = anders and m_r > 0 and jetzt - m_r >= 170
        neu_p = 1 if hand else m_p if wer != "" else 0
        soc_txt = runden(soc, "–")
        f_txt = t["f_txt"].format(w=f_w, ziel=f_ziel, bis=f_bis[:5], soc=soc_txt)
        k_txt = t["k_txt"].format(w=0 - k_w, soc=soc_txt)
        if hand:
            tat = "hand"
        elif anders:
            tat = ""
        elif m_w != 0 and (soll == 0 or m_s == "weg"):
            tat = "weg"
        elif kurz and sco != "manual":
            tat = ""
        elif soll != 0 and neu_p == 0 and (soll != m_w or m_s != "ok") and (m_w != 0 or sco == "auto"):
            tat = "setzen"
        else:
            tat = ""
        # Der Eigenverbrauch steht auf „Eigener Zielwert“, und dieser Ablauf hat ihn nicht gesetzt (von Hand vergessen, Merker verloren):
        # Dann beginnt er nichts, für immer (1.x B-265). Wollte er 10 Minuten lang arbeiten, meldet er das einmal; wieder erst, wenn der
        # Eigenverbrauch inzwischen auf „Automatisch“ stand oder keine Stufe mehr „Aktiv“ war. Ein kurz fehlender Ladestand hält die Zeit
        # nicht an.
        fremd = m_w == 0 and neu_p == 0 and sco == "manual" and AKTIV in (s_f, s_k)
        melden = fremd and soll != 0 and m_r > 1 and jetzt - m_r >= 600
        if not fremd:
            r_fremd = 0
        elif melden or m_r == 1:
            r_fremd = 1
        else:
            r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0
        log_f = s_f == BEOBACHTEN and f_w > 0 and not sperre and not kurz and m_b != fenster[0]
        log_k = s_k == BEOBACHTEN and k_neu > m_k and not sperre
        neu = {"w": 0 if hand else soll if tat == "setzen" else m_w,
               "s": "" if hand else "neu" if tat == "setzen" else "weg" if tat == "weg" else m_s,
               "p": neu_p, "k": k_neu, "f": neu_f, "b": fenster[0] if log_f else m_b,
               "r": (m_r if m_r > 0 else jetzt) if tat == "weg" or (anders and not hand) else r_fremd}

        # erst merken, dann schreiben (nach einem Ausfall geht es hier weiter)
        if neu != merker:
            yield Aufruf("input_text.set_value", r.merker, {"value": _json(neu)})
            # Beginn und Ende gleich sichern (1.x B-251): Ohne Merker hielte die Funktion ihren eigenen Zielwert nach einem Absturz für
            # von Hand eingestellt und ließe ihn für immer stehen
            if (tat == "setzen" and m_w == 0) or tat == "hand" or (tat == "weg" and m_s != "weg"):
                yield SICHERN
        if log_f:
            yield Logbuch(t["log_f"], t["beob"].format(txt=f_txt), r.stufe_f)
        if log_k:
            yield Logbuch(t["log_k"], t["beob"].format(txt=k_txt), r.stufe_k)
        if melden:
            wert_txt = f" ({ganz(runden(wert))} W)" if wert is not None else ""
            text, log_text = (x["fremd"].format(wer=x["fremd_f" if wer == "f" else "fremd_k"], wert=wert_txt) for x in (self.t, t))
            yield Logbuch(t["log_f" if wer == "f" else "log_k"], log_text, r.stufe_f if wer == "f" else r.stufe_k)
            yield Meldung("", self.t["titel"], text, log=(t["titel"], log_text))
        name_m, ent_m = (t["log_f"], r.stufe_f) if m_w > 0 else (t["log_k"], r.stufe_k)
        if tat == "hand":
            yield Logbuch(name_m, t["hand"], ent_m)
        # ---------- Wert setzen ----------
        elif tat == "setzen":
            if sco == "auto":
                yield Aufruf("select.select_option", r.optimierung, {"option": "manual"}, weiter=True)
                yield Warte(lambda: ist_zahl(w.zustand(r.einspeisung)), 90)
            # Umstellen nicht angenommen: nächste Minute noch einmal
            if not ist_zahl(w.zustand(r.einspeisung)):
                return
            # Wert vor dem Schreiben – bleibt er stehen, ist das Schreiben gescheitert (ab 1.44.7, B-082)
            vorher = zahl(w.zustand(r.einspeisung))
            yield Aufruf("number.set_value", r.einspeisung, {"value": soll}, weiter=True)
            yield Warte(lambda: w.zustand(r.optimierung) == "manual"
                        and abs(zahl(w.zustand(r.einspeisung), 999999) - soll) <= 15, 60)
            # nimmt der Wechselrichter einen etwas anderen Wert, ist das in Ordnung; sonst beim nächsten freien Takt noch
            # einmal. Nicht in Ordnung: ein harmloser Wert 0–200 W (der Parkwert 20 W) oder ein Wert, der sich beim
            # Schreiben nicht bewegt hat.
            ws = zahl(w.zustand(r.einspeisung), 0)
            if not (ws * soll > 0 and (abs(ws - soll) <= 15
                                       or not (0 <= ws <= 200 or (vorher is not None and abs(ws - vorher) <= 15)))):
                return
            yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "s": "ok"})})
            if wer == "f":
                yield Logbuch(t["log_f"], f_txt, r.stufe_f)
            else:
                yield Logbuch(t["log_k"], k_txt, r.stufe_k)
        # ---------- Zurück auf „Automatisch“: vorher 20 W, damit der Wert beim nächsten Umstellen harmlos ist ----------
        elif tat == "weg":
            if sco == "manual" and wert is not None:
                yield Aufruf("number.set_value", r.einspeisung, {"value": 20}, weiter=True)
                yield Warte(lambda: abs(zahl(w.zustand(r.einspeisung), 999999) - 20) <= 15, 30)
            yield Aufruf("select.select_option", r.optimierung, {"option": "auto"}, weiter=True)
            ok = yield Warte(lambda: w.zustand(r.optimierung) == "auto", 60)
            if ok:
                yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "w": 0, "s": "", "r": 0})})
                yield Logbuch(name_m, t["beendet"], ent_m)
            elif m_r > 1 and jetzt - m_r >= 600:
                # klappt es 10 Minuten lang nicht, einmal melden (versucht wird es jede Minute weiter)
                yield Meldung("", self.t["titel"], self.t["meldung"].format(w=m_w),
                              log=(t["titel"], t["meldung"].format(w=m_w)))
                yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "r": 1})})
