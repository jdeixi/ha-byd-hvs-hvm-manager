"""Sanftes Netzladen ohne Home Assistant – Baustein 3 (Z-034 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_netzladen_sanft(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand
``3975c9e`` (Paket 1.79.6). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint
und Ablauf durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Senkt beim Laden aus dem Netz (Akku-Modus „Laden aus Netz“, Steuermodus ``charge_from_grid``) die Netz-Ladeleistung
des Wechselrichters in zwei Stufen, wenn die höchste Zelle 30 s über der Spannung der Stufe liegt (Vorgabe 3,40 V →
1.200 W, 3,41 V → 600 W), nie über die Leistung der Akku-Steuerung. Erreicht bleibt erreicht (Merker); schreibt jemand
die Leistung wieder höher, wird sie wieder gesenkt. Stufe auf „Aus“/„Nur beobachten“ während der Ladung: die Leistung
der Akku-Steuerung zurück. Endet die Netzladung, wird nur der Merker geleert.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte, nur seine Texte nennen die Stufe englisch – ``helferwert``, 1.x
B-208). Die Stufe der Integration sagt nur, wer ausführt (Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: queued, max: 10):** Die Einstellungen (mit den Feineinstellungen der Karte) gelten ab dem
Auslösen (Schnappschuss), alle Zustände liest der Lauf bei seinem Start. Ein Merker, der mit „{“ beginnt, aber kein
JSON ist, lässt den Lauf mit einem Fehler enden (wie in HA).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import math
from typing import Any

from .ablauf import (
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufVorlage,
    AufZustand,
    Lauf,
    Logbuch,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    kurz_weg,
    runden,
    zahl,
)
from .laden_halten_kern import WERTE_MUSTER
from .sprachen import helferwert, logsprache, texte

LADEN = "Laden aus Netz"  # Option des Akku-Modus (Helfer von 1.x, auch englisch)
AKTIV, BEOBACHTEN = "Aktiv", "Nur beobachten"  # Werte des Helfers „Stufe Sanftes Netzladen“ (auch englisch)
TOL = 20  # Toleranz beim Vergleich der Netz-Ladeleistung (W)

TEXTE = {
    "de": {
        "log": "Akku Sanftes Netzladen",
        "zurueck": "Stufe „{stufe}“ · Netz-Ladeleistung wieder {p} W (Akku-Steuerung)",
        "senkt": "senkt",
        "wuerde": "würde senken (nur beobachtet):",
        "hoeher": "{was} Netz-Ladeleistung {ist} → {ziel} W",
        "nicht_hoeher": "Stufe erreicht, Netz-Ladeleistung {ist} W ist schon nicht höher",
        "stufe": " (Stufe {s}) · höchste Zelle {zelle} {umax} V",
        "hinweis": " · Achtung: Höchstdauer der Akku-Steuerung endet in {m} min – mit weniger Leistung reicht das evtl. "
                   "nicht bis zum Ziel",
        "nicht_gesetzt": "Netz-Ladeleistung ließ sich nicht auf {ziel} W setzen (steht auf {steht}) – Stufe {s}",
        "wieder": "Netz-Ladeleistung wieder {ziel} W (stand auf {ist} W) · Stufe {s} · höchste Zelle {zelle} {umax} V",
    },
    "en": {
        "log": "Battery gentle grid charging",
        "zurueck": "Stage “{stufe}” · grid charge power back to {p} W (battery control)",
        "senkt": "lowers",
        "wuerde": "would lower (observed only):",
        "hoeher": "{was} grid charge power {ist} → {ziel} W",
        "nicht_hoeher": "Step reached, grid charge power {ist} W is not higher anyway",
        "stufe": " (step {s}) · highest cell {zelle} {umax} V",
        "hinweis": " · Note: maximum duration of the battery control ends in {m} min – with less power that may not be "
                   "enough to reach the target",
        "nicht_gesetzt": "Grid charge power could not be set to {ziel} W (it is {steht}) – step {s}",
        "wieder": "Grid charge power back to {ziel} W (was {ist} W) · step {s} · highest cell {zelle} {umax} V",
    },
}


@dataclass(frozen=True)
class SanftRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_max: str  # höchste Zellspannung (V)
    stufe: str  # Helfer „Stufe Sanftes Netzladen“ (Aus / Nur beobachten / Aktiv)
    merker: str  # Text-Helfer „Sanftes Netzladen Merker“ (erreichte Stufe)
    modus: str  # Akku-Modus der Steuerung
    leistung: str  # Ladeleistung der Steuerung (W, nur gelesen)
    steuermodus: str  # select „Speicher-Steuermodus“
    netz_leistung: str  # number „Netz-Ladeleistung“ (die einzige Entität, die geschrieben wird)
    ende: str | None = None  # input_datetime „Ende der Akku-Steuerung“ (für den Hinweis)
    werte: str | None = None  # Feineinstellungen der Karte (JSON)
    zelle_nr: str | None = None  # Nummer der höchsten Zelle
    zellen_je_modul: str | None = None  # Zellen je Modul
    tuerme: str | None = None  # Anzahl Türme (byd_hvs „Towers“), nur für „Leistung je Turm“ (1.x 1.63.0)


@dataclass(frozen=True)
class SanftEinstellungen:
    opt_laden: str = "charge_from_grid"
    stufe1_spannung: Any = 3.4  # V
    stufe1_leistung: Any = 1200  # W
    stufe2_spannung: Any = 3.41  # V
    stufe2_leistung: Any = 600  # W
    hinweis_min: Any = 45  # Hinweis, wenn bis zur Höchstdauer weniger bleibt (min, 0 = nie)
    je_turm: bool = False  # Leistungen der Stufen je Turm (mal Anzahl Türme); die Karte überschreibt es mit „t“
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    """Die Variablen des Blueprints beim Auslösen (Eingaben, von den Feineinstellungen der Karte überschrieben)."""

    u1: Any
    p1: Any
    u2: Any
    p2: Any
    hinweis: Any
    tuerme: int = 1
    tuerme_weg: bool = False  # „je Turm“ gewählt, aber die Anzahl ist nicht lesbar
    tuerme_kurz: bool = False  # … und das erst seit Kurzem (1.x B-238)


def _zahlwert(v: Any) -> bool:
    """``(v is number and v is not boolean) or (v is string and v | is_number)``"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v))


def _grenze(v: Any, lo: Any, hi: Any, sonst: Any) -> Any:
    """``([[v | float, lo] | max, hi] | min) if v eine Zahl ist else sonst``"""
    return min([max([float(v), lo]), hi]) if _zahlwert(v) else sonst


def _f(v: Any) -> float | None:
    """``"{{ x | float(none) }}"`` als Variable: nur eine endliche Zahl bleibt Zahl („nan“/„inf“ werden Text)."""
    x = zahl(v)
    return x if x is not None and math.isfinite(x) else None


def _v(x: float | None) -> str:
    """``'%.3f' | format(umax) if umax is number else '–'``"""
    return f"{x:.3f}" if x is not None else "–"


class NetzladenSanft:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: SanftRollen, einstellungen: SanftEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or SanftEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufVorlage("stufe", self._stufe1, 30),
            AufVorlage("stufe", self._stufe2, 30),
            AufZustand("netzzahl", (r.netz_leistung,), nur_zustand=True),
            AufZustand("einstellung", (r.stufe, r.modus, r.steuermodus), nur_zustand=True),
            AufStart("start"),
            AufTakt("takt", 5),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_max, r.stufe, r.merker, r.modus, r.leistung, r.steuermodus, r.netz_leistung, r.ende, r.werte,
               r.zelle_nr, r.zellen_je_modul, r.tuerme]
        return [e for e in ids if e]

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def _ueber(self, w: Welt, schluessel: str, hi: float, sonst: Any) -> bool:
        r = self.r
        g = _grenze(self._werte(w).get(schluessel), 3.35, hi, None)
        g = float(sonst) if g is None else g
        u = zahl(w.zustand(r.zelle_max), 0)
        return (w.zustand(r.modus) == LADEN and w.zustand(r.steuermodus) == self.e.opt_laden and 2.5 < u < 4.0
                and u >= g)

    def _stufe1(self, w: Welt) -> bool:
        return self._ueber(w, "u", 3.5, self.e.stufe1_spannung)

    def _stufe2(self, w: Welt) -> bool:
        return self._ueber(w, "v", 3.55, self.e.stufe2_spannung)

    # ---- Schnappschuss beim Auslösen (die Variablen des Blueprints) -------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser:
        e, werte = self.e, self._werte(w)
        # Leistung je Turm (1.x 1.63.0): Stufen erst begrenzt, dann mal Anzahl Türme; ohne gültige Anzahl (1 bis 4) ein Turm
        v = werte.get("t")
        je_turm = (ganz(v, 0) == 1) if _zahlwert(v) else e.je_turm
        n = ganz(w.zustand(self.r.tuerme) if self.r.tuerme else "unknown", 0)
        tuerme = n if je_turm and 1 <= n <= 4 else 1
        # 1.x B-238: nicht lesbar? Ist schon eine Stufe erreicht, kommt die Anzahl aus dem Merker (im Ablauf). Fehlt sie auch dort und ist
        # sie erst kurz weg, wartet eine neue Stufe.
        weg = bool(je_turm) and not ist_zahl(w.zustand(self.r.tuerme) if self.r.tuerme else "unknown")
        return replace(a, daten=Schnappschuss(
            u1=_grenze(werte.get("u"), 3.35, 3.5, e.stufe1_spannung),
            p1=(min([max([float(werte["p"]), 100]), 12800]) if _zahlwert(werte.get("p")) else float(e.stufe1_leistung)) * tuerme,
            u2=_grenze(werte.get("v"), 3.35, 3.55, e.stufe2_spannung),
            p2=(min([max([float(werte["q"]), 100]), 12800]) if _zahlwert(werte.get("q")) else float(e.stufe2_leistung)) * tuerme,
            hinweis=_grenze(werte.get("m"), 0, 180, e.hinweis_min),
            tuerme=tuerme, tuerme_weg=weg, tuerme_kurz=weg and kurz_weg(w, self.r.tuerme)))

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _nur_zurueck(self, w: Welt, a: Ausloeser, stufe: str) -> bool:
        """In „Nur beobachten“ bleibt der Merker stehen. Kommt nur der Steuermodus zurück, hat niemand die Stufe umgestellt: nichts
        schreiben. Umgestellt heißt: mindestens 10 s nach dem Ausfall (nach einem Neustart beginnen beide Zeiten fast gleichzeitig)."""
        if stufe != BEOBACHTEN or a.entity_id != self.r.steuermodus or a.alt not in (None, "unavailable", "unknown"):
            return False
        s = w.geaendert(self.r.stufe)
        return not (a.alt_seit is not None and s is not None and (s - a.alt_seit).total_seconds() > 10)

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, t = self.r, self.tl
        s = a.daten if isinstance(a.daten, Schnappschuss) else self.schnappschuss(w, a).daten
        stufe = w.zustand(r.stufe)
        umax = _f(w.zustand(r.zelle_max))
        umax_ok = umax is not None and 2.5 < umax < 4.0
        netz = w.zustand(r.modus) == LADEN and w.zustand(r.steuermodus) == self.e.opt_laden
        # Steuermodus während der Ladung nicht lesbar (Home Assistant startet gerade, Wechselrichter kurz weg): Das ist nicht ihr Ende.
        # Ginge der Merker jetzt verloren, bliebe die Leistung gesenkt, und „Aus“ gäbe sie nicht mehr zurück (1.x B-265)
        unklar = w.zustand(r.modus) == LADEN and w.zustand(r.steuermodus) in ("unavailable", "unknown")
        nur_zurueck = self._nur_zurueck(w, a, stufe)
        ist = _f(w.zustand(r.netz_leistung))
        p_st = _f(w.zustand(r.leistung))
        roh = w.zustand(r.merker)
        merker = json.loads(roh) if roh.startswith("{") else {}  # kein JSON: Fehler, der Lauf endet (wie in HA)
        jetzt = w.jetzt().timestamp()
        m_s = ganz(merker.get("s") if jetzt - zahl(merker.get("t", 0), 0) < 86400 else 0, 0)
        m_p = _f(merker.get("p"))
        jetzt_s = 2 if umax_ok and umax >= float(s.u2) else 1 if umax_ok and umax >= float(s.u1) else 0
        # 1.x B-238: Anzahl der Türme nicht lesbar? Dann gilt die, mit der die Stufe erreicht wurde (n im Merker) – mit einem Turm als
        # Ersatz bliebe es bis zum Ende der Ladung zu wenig, weil hier nur gesenkt wird. Gab es sie da schon nicht, bleibt es bei einem.
        m_n = ganz(merker.get("n"), 0)
        tuerme_m = m_n if s.tuerme_weg and m_s > 0 and 1 <= m_n <= 4 else 1
        # die erste Stufe wartet, solange die Anzahl erst kurz fehlt; der Takt holt sie nach
        neu_s = 0 if not netz else m_s if s.tuerme_kurz and not (m_s > 0 and m_n > 0) else max([m_s, jetzt_s])
        stufe_w = float(s.p2) * tuerme_m if neu_s == 2 else float(s.p1) * tuerme_m if neu_s == 1 else None
        ziel = (min([stufe_w, p_st]) if p_st is not None else stufe_w) if stufe_w is not None else None
        nr = ganz(w.zustand(r.zelle_nr) if r.zelle_nr else "unknown", 0)
        zellen = ganz(w.zustand(r.zellen_je_modul) if r.zellen_je_modul else "unknown", 0)
        c = zellen if zellen > 0 else 32
        zelle = f"M{(nr - 1) // c + 1}.{(nr - 1) % c + 1}" if nr > 0 else "?"
        e_ts = zahl(w.attribut(r.ende, "timestamp") if r.ende else None, 0)
        rest_min = runden((e_ts - jetzt) / 60) if e_ts > 0 else None

        # ---------- keine Netzladung (mehr): Merker leeren – zurückzustellen ist nichts ----------
        if not netz and not unklar and w.zustand(r.merker) not in ("", "unknown", "unavailable"):
            yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            return

        # ---------- Stufe während der Ladung auf „Aus“ oder „Nur beobachten“: Leistung der Akku-Steuerung zurück ----------
        if netz and stufe != AKTIV and m_s > 0 and a.id in ("einstellung", "start") and not nur_zurueck:
            # Kommt der Wechselrichter gerade zurück, ist die Leistung manchmal einen Moment später lesbar als der Steuermodus
            yield Warte(lambda: ist_zahl(w.zustand(r.netz_leistung)), 60)
            ist = _f(w.zustand(r.netz_leistung))
            if (ist is not None and m_p is not None and p_st is not None and abs(ist - m_p) <= TOL
                    and p_st > ist + TOL):
                # 1.x B-151 (1.68.0): höchstens der Höchstwert der Zahl, nur wenn der über 0 liegt
                m = zahl(w.attribut(r.netz_leistung, "max"), 0.0) or 0.0
                yield Aufruf("number.set_value", r.netz_leistung, {"value": round(min(p_st, m) if m > 0 else p_st, 0)},
                             weiter=True)
                yield Logbuch(t["log"], t["zurueck"].format(stufe=helferwert(stufe, self.e.sprache), p=runden(p_st)), r.stufe)
            if stufe != BEOBACHTEN:  # „Nur beobachten“ behält den Merker (sonst stünde dieselbe Stufe noch einmal im Logbuch)
                yield Aufruf("input_text.set_value", r.merker, {"value": ""})
            return

        # ---------- Netzladung mit Stufe „Aktiv“ oder „Nur beobachten“ ----------
        if not (netz and stufe in (AKTIV, BEOBACHTEN) and neu_s > 0):
            return
        if neu_s > m_s:  # neue Stufe erreicht: merken und ins Logbuch (je Stufe einmal)
            yield Aufruf("input_text.set_value", r.merker,
                         # ohne Leerzeichen: passt mit n in die 40 Zeichen, die der Helfer mindestens hat
                         {"value": f'{{"s":{neu_s},"p":{runden(ziel)},"t":{int(w.jetzt().timestamp())},"n":{s.tuerme * tuerme_m}}}'})
            if ist is not None and ist > ziel + TOL:
                text = t["hoeher"].format(was=t["senkt"] if stufe == AKTIV else t["wuerde"], ist=runden(ist), ziel=runden(ziel))
            else:
                text = t["nicht_hoeher"].format(ist=runden(ist) if ist is not None else "–")
            text += t["stufe"].format(s=neu_s, zelle=zelle, umax=_v(umax))
            h = ganz(s.hinweis, 0)
            if m_s == 0 and h > 0 and rest_min is not None and rest_min < h:
                text += t["hinweis"].format(m=max([rest_min, 0]))
            yield Logbuch(t["log"], text, r.stufe)
        # Aktiv: Netz-Ladeleistung senken, wenn sie (wieder) höher steht – nur wenn sie lesbar ist
        if stufe == AKTIV and ziel is not None and ist is not None and ist > ziel + TOL:
            yield Aufruf("number.set_value", r.netz_leistung, {"value": round(ziel, 0)}, weiter=True)
            fertig = yield Warte(lambda: zahl(w.zustand(r.netz_leistung), 99999) <= ziel + TOL, 30)
            if not fertig and a.id != "takt":  # nicht angenommen: einmal melden (der Takt versucht es alle 5 min still)
                yield Logbuch(t["log"], t["nicht_gesetzt"].format(ziel=runden(ziel), steht=w.zustand(r.netz_leistung),
                                                                  s=neu_s), r.stufe)
            elif fertig and neu_s == m_s:  # schon gemerkte Stufe, aber höher geschrieben: vermerken
                yield Logbuch(t["log"], t["wieder"].format(ziel=runden(ziel), ist=runden(ist), s=neu_s, zelle=zelle,
                                                           umax=_v(umax)), r.stufe)
