"""Lade-Bremse (Zellschutz) ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_lade_bremse(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand v1.44.5, mit
der Änderung aus Paket 1.53.0 (``fa55ba9``, B-102: zurück an die Lade-Grenze). Ziel ist dasselbe Verhalten, nicht ein
besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch dieselben
Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Steigt die höchste Zelle beim Laden über den Startwert, begrenzt die Bremse die PV-Ladeleistung (Steuermodus
„PV-Ladebegrenzung“) auf 80 % der Ladeleistung, nie unter die Mindestleistung, und senkt alle 30 s weiter. Unter dem
Freigabewert, bei vollem Akku, wenn er nicht mehr lädt, in einem anderen Akku-Modus oder wenn die Stufe auf „Aus“ geht,
löst sie (Freigabeleistung, dann „auto“, dann die Aktionen nach dem Lösen – in 2.0 ein Skript).

**Mit der Lade-Grenze** (ab 1.53.0): Begrenzt die Lade-Grenze gerade (ihr Merker „an“, ihre Stufe „Aktiv“), gibt die
Bremse beim Lösen an sie zurück – nur die PV-Ladebegrenzung auf deren Grenze (höchstens das Maximum der Zahl), der
Steuermodus bleibt, kein Skript. Steht der Steuermodus beim Bremsen schon auf „PV-Ladebegrenzung“, setzt sie ihren
Merker trotzdem (sonst gäbe sie beim Lösen nicht frei, und die Lade-Grenze sähe keinen Eingriff).

**Zwei Stufen:** Die Stufe der Lade-Bremse ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer ausführt
(Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: single, max_exceeded: silent):** Läuft ein Lauf, verfallen weitere Auslöser still. Die
Bedingung (Takt nur, wenn die Zelle hoch ist oder die Bremse greift) gilt beim Auslösen; alle Werte liest der Lauf.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .ablauf import (
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufZustand,
    Lauf,
    Logbuch,
    Pause,
    Welt,
    ganz,
    runden,
    zahl,
)
from .lastspitzen_kern import _nativ
from .sprachen import komma, logsprache, texte

AUTOMATIK = "Automatik"
NICHT_DA = ("unavailable", "unknown", "none", "")
AUS, BEOBACHTEN, AKTIV = "Aus", "Nur beobachten", "Aktiv"  # Werte des Helfers „Stufe der Lade-Bremse“ (auch englisch)

TEXTE = {
    "de": {
        "log": "Akku Lade-Bremse",
        "g_aus": "Bremse ausgeschaltet",
        "g_beobachten": "auf Beobachten umgestellt",
        "g_modus": "anderer Akku-Modus gewählt",
        "g_voll": "Akku voll",
        "g_laedt": "lädt nicht mehr",
        "g_zelle": "höchste Zelle unter {v} V",
        "geloest": "gelöst ({grund}) · höchste Zelle {zelle} {umax} V · Ladestand {soc} %",
        "bremst": "bremst",
        "wuerde": "würde bremsen (nur beobachtet)",
        "bremse": "{was} auf {kw} kW · Zelle {zelle} bei {umax} V · Ladeleistung {laden} kW · Ladestand {soc} %",
        "aussen": "Wechselrichter wurde anderweitig umgestellt ({wr}) – Bremse zurückgesetzt",
        "zurueck": " · zurück an die Lade-Grenze ({kw} kW)",
    },
    "en": {
        "log": "Battery charge brake",
        "g_aus": "brake switched off",
        "g_beobachten": "changed to observing",
        "g_modus": "other battery mode selected",
        "g_voll": "battery full",
        "g_laedt": "no longer charging",
        "g_zelle": "highest cell below {v} V",
        "geloest": "released ({grund}) · highest cell {zelle} {umax} V · state of charge {soc} %",
        "bremst": "brakes",
        "wuerde": "would brake (observed only)",
        "bremse": "{was} to {kw} kW · cell {zelle} at {umax} V · charging power {laden} kW · state of charge {soc} %",
        "aussen": "Inverter was changed by something else ({wr}) – brake reset",
        "zurueck": " · back to the charge limit ({kw} kW)",
    },
}


def hoechstens_max(w: Welt, entity: str | None, wert: Any) -> Any:
    """1.x B-151 (Paket 1.68.0): höchstens der Höchstwert der Zahl, aber nur, wenn der über 0 liegt – bei kleineren
    Akkus liegt er unter 12800 W, und Home Assistant lehnte den Wert sonst ab (die Begrenzung blieb dann stehen).
    Wie die Vorlage ``{% set m = state_attr(e, 'max') | float(0) %}{{ [wert | float(12800), m] | min if m > 0 else
    wert }}``."""
    m = zahl(w.attribut(entity, "max"), 0.0) if entity else 0.0
    if m is not None and m > 0:
        return _nativ(min(zahl(wert, 12800.0), m))
    return wert


@dataclass(frozen=True)
class LadeBremseRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_max: str  # höchste Zellspannung (V)
    leistung: str  # Akku-Leistung (W, + = Entladen)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Stufe der Lade-Bremse“ (Aus / Nur beobachten / Aktiv)
    start: str  # Startwert (V)
    frei: str  # Freigabewert (V)
    mindest: str  # Mindestleistung (W)
    grenze: str  # aktuelle Grenze (W, 0 = keine)
    eingriff: str  # Merker „Bremse greift ein“
    modus: str  # Akku-Modus der Steuerung
    steuermodus: str  # select „Speicher-Steuermodus“
    pv_grenze: str  # number „PV-Ladebegrenzung“
    zelle_nr: str | None = None  # Nummer der höchsten Zelle
    zellen_je_modul: str | None = None  # Zellen je Modul
    lg_stufe: str | None = None  # Helfer „Stufe der Lade-Grenze“ (ab 1.53.0)
    lg_merker: str | None = None  # Text-Helfer „Merker der Lade-Grenze“ (ab 1.53.0)


@dataclass(frozen=True)
class LadeBremseEinstellungen:
    freigabe: float = 12800  # Freigabeleistung beim Lösen (W)
    opt_auto: str = "auto"
    opt_pv_grenze: str = "pv_charge_limit"
    skript: str | None = None  # Dienst nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
    sprache: str = "de"


def _runden1(x: float) -> float:
    """``| round(1)`` (forgiving_round mit Stelle 1)."""
    return round(float(x), 1)


class LadeBremse:
    """Auslöser und ein Ablauf je Auslöser. Kein eigener Zustand."""

    MODUS, MAX = "single", 1

    def __init__(self, rollen: LadeBremseRollen, einstellungen: LadeBremseEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or LadeBremseEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufTakt("takt", 0, sekunden=30),
            AufZustand("einstellung", (r.stufe, r.modus)),
            AufStart("start"),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_max, r.leistung, r.soc, r.stufe, r.start, r.frei, r.mindest, r.grenze, r.eingriff, r.modus,
               r.steuermodus, r.pv_grenze, r.zelle_nr, r.zellen_je_modul, r.lg_stufe, r.lg_merker]
        return [e for e in ids if e]

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        """Bedingung des Blueprints: der Takt nur, wenn die Zelle hoch ist oder die Bremse schon greift."""
        r = self.r
        if (a.id != "takt" or zahl(w.zustand(r.zelle_max), 0) >= zahl(w.zustand(r.start), 3.45)
                or zahl(w.zustand(r.grenze), 0) > 0 or w.zustand(r.eingriff) == "on"):
            return a
        return None

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: ARG002, C901 – folgt dem Blueprint
        r, e, t = self.r, self.e, self.tl
        stufe = w.zustand(r.stufe)
        umax = zahl(w.zustand(r.zelle_max), 0)
        start_v = zahl(w.zustand(r.start), 3.45)
        frei_v = zahl(w.zustand(r.frei), 3.37)
        minp = zahl(w.zustand(r.mindest), 1800)
        laden = max([0, 0 - zahl(w.zustand(r.leistung), 0)])
        soc = zahl(w.zustand(r.soc), 0)
        grenze = zahl(w.zustand(r.grenze), 0)
        eingriff = w.zustand(r.eingriff) == "on"
        wr = w.zustand(r.steuermodus)
        automatik = w.zustand(r.modus) == AUTOMATIK
        nr = ganz(w.zustand(r.zelle_nr) if r.zelle_nr else "unknown", 0)
        zellen = ganz(w.zustand(r.zellen_je_modul) if r.zellen_je_modul else "unknown", 0)
        c = zellen if zellen > 0 else 32
        zelle = f"M{(nr - 1) // c + 1}.{(nr - 1) % c + 1}" if nr > 0 else "?"
        neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100])
        wr_da = wr not in NICHT_DA
        # Lade-Grenze (ab 1.53.0): begrenzt sie gerade, ihre Grenze in W, sonst 0
        lg_text = w.zustand(r.lg_merker) if r.lg_merker else "unknown"
        lg = json.loads(lg_text) if lg_text.startswith("{") else {}
        lg_stufe = w.zustand(r.lg_stufe) if r.lg_stufe else "unknown"
        grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)

        # ---------- lösen ----------
        if grenze > 0 and wr_da and (stufe == AUS or (stufe == BEOBACHTEN and eingriff) or not automatik or umax < frei_v
                                     or soc >= 99.5 or laden < 50):
            if stufe == AUS:
                grund = t["g_aus"]
            elif stufe == BEOBACHTEN and eingriff:
                grund = t["g_beobachten"]
            elif not automatik:
                grund = t["g_modus"]
            elif soc >= 99.5:
                grund = t["g_voll"]
            elif laden < 50:
                grund = t["g_laedt"]
            else:
                grund = t["g_zelle"].format(v=frei_v)
            zurueck = grenze_lg > 0 and eingriff and automatik and wr == e.opt_pv_grenze
            if eingriff and automatik and wr == e.opt_pv_grenze:
                if grenze_lg > 0:
                    # an die Lade-Grenze zurückgeben: Steuermodus bleibt, Begrenzung auf ihre Grenze
                    wert = _nativ(min([grenze_lg, zahl(w.attribut(r.pv_grenze, "max"), grenze_lg)]))
                    yield Aufruf("number.set_value", r.pv_grenze, {"value": wert}, weiter=True)
                else:
                    yield Aufruf("number.set_value", r.pv_grenze, {"value": hoechstens_max(w, r.pv_grenze, e.freigabe)},
                                 weiter=True)
                    yield Pause(3)
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})
                    yield Pause(3)
                    if e.skript:
                        yield Aufruf(e.skript)
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            yield Aufruf("input_number.set_value", r.grenze, {"value": 0})
            text = t["geloest"].format(grund=grund, zelle=zelle, umax=f"{umax:.3f}", soc=runden(soc))
            if zurueck:
                kw = str(_runden1(grenze_lg / 1000))
                text += t["zurueck"].format(kw=kw.replace(".", ",").replace(",0", "") if komma(logsprache(self.e.sprache))
                                            else kw.replace(".0", ""))
            yield Logbuch(t["log"], text, r.stufe)
            return

        # ---------- bremsen (oder weiter bremsen) ----------
        if (stufe != AUS and automatik and umax >= start_v and laden > minp and soc < 99.5
                and neu < (grenze if grenze > 0 else 99999) - 50):
            yield Aufruf("input_number.set_value", r.grenze, {"value": neu})
            if stufe == AKTIV:
                if wr != e.opt_pv_grenze:
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_pv_grenze})
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                    yield Pause(2)
                # steht der Steuermodus schon auf PV-Ladebegrenzung (z. B. von der Lade-Grenze): Merker trotzdem setzen
                # (ab 1.53.0)
                if wr == e.opt_pv_grenze and not eingriff:
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                yield Aufruf("number.set_value", r.pv_grenze, {"value": neu})
            was = t["bremst"] if stufe == AKTIV else t["wuerde"]
            yield Logbuch(t["log"], t["bremse"].format(was=was, kw=_runden1(neu / 1000), zelle=zelle, umax=f"{umax:.3f}",
                                                       laden=_runden1(laden / 1000), soc=runden(soc)), r.stufe)
            return

        # ---------- Wechselrichter wurde von außen umgestellt ----------
        if eingriff and wr_da and (wr != e.opt_pv_grenze or not automatik):
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            yield Aufruf("input_number.set_value", r.grenze, {"value": 0})
            yield Logbuch(t["log"], t["aussen"].format(wr=wr), r.stufe)
