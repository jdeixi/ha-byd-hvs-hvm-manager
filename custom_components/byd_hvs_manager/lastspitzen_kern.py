"""Lastspitzen (Monatsspitze zählen, Netzladen begrenzen) ohne Home Assistant – Baustein 4 (Z-035 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_lastspitzen(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``3975c9e``
(Paket 1.79.6). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Zwei Aufgaben:

- **Monatsspitze:** Merkt sich die höchste Viertelstunde Netzbezug jedes Monats („JJMM:kW:TTHHMM“, höchstens zwölf, im
  Text-Helfer „Monatsspitzen“). Gezählt wird immer, auch bei Stufe „Aus“ (des Stufen-Helfers).
- **Netzladen begrenzen:** Solange die Akku-Steuerung aus dem Netz lädt, bleibt der Bezug von Haus und Akku zusammen
  unter der Obergrenze aus der Karte – nie mehr als die Leistung der Akku-Steuerung und die erreichte Stufe von „Sanftes
  Netzladen“, nie unter 100 W, nach oben höchstens 500 W je Minute.

**Zwei Stufen:** Die Stufe „Lastspitzen“ ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Netzziel (Spitzen kappen) liest denselben Helfer. Die
Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 5, max_exceeded: silent):** Jede Minute (Sekunde 0). Die Bedingung gilt beim
Auslösen (Schnappschuss), alle anderen Zustände liest der Lauf bei seinem Start bzw. dort, wo der Blueprint sie liest.
Variablen gehen wie in Skripten durch „ausgeben und wieder lesen“ (``_nativ``); die Filter (``int(0)``, ``float(none)``,
``round``, ``max``/``min``) sind so nachgebaut, wie Home Assistant sie rechnet. Ein Merker oder eine Einstellung, die mit
„{“ beginnt, aber kein JSON ist, lässt die Bedingung bzw. den Lauf mit Fehler enden (wie in HA).
"""

from __future__ import annotations

from ast import literal_eval
from dataclasses import dataclass
import json
import re
from typing import Any

from .ablauf import SICHERN, Aufruf, Ausloeser, AufTakt, Lauf, Logbuch, Welt, ganz, ist_zahl, watt, zahl, zeit_text
from .sprachen import logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Stufen-Helfers (auch englisch)
LADEN_AUS_NETZ = "Laden aus Netz"  # Wert des Akku-Modus (auch englisch)
_MONAT = re.compile(r"^[0-9]{4}:[0-9.]+:[0-9]{6}$")
_ZAHL = re.compile(r"^[+-]?(?!0\d)\d*(?:\.\d*)?$")  # wie _IS_NUMERIC in homeassistant/helpers/template

TEXTE = {
    "de": {
        "log": "Akku Lastspitzen",
        "beob": "würde das Laden aus dem Netz begrenzen (nur beobachtet): {ist} → {soll} W · Netzbezug {bezug} W, "
                "Obergrenze {grenze} W",
        "los": "begrenzt das Laden aus dem Netz: {ist} → {soll} W · Netzbezug {bezug} W, Obergrenze {grenze} W",
        "zurueck": "begrenzt nicht mehr · Netz-Ladeleistung wieder {w} W",
    },
    "en": {
        "log": "Battery peak loads",
        "beob": "would limit charging from the grid (observed only): {ist} → {soll} W · grid import {bezug} W, limit {grenze} W",
        "los": "limits charging from the grid: {ist} → {soll} W · grid import {bezug} W, limit {grenze} W",
        "zurueck": "no longer limiting · grid charging power back to {w} W",
    },
}


@dataclass(frozen=True)
class LastspitzenRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zaehler: str  # Zähler Netzbezug (kWh, MWh oder Wh; zählt immer weiter hoch)
    netzleistung: str  # Netzleistung jetzt (W oder kW)
    steuermodus: str  # select „Speicher-Steuermodus“ (nur gelesen)
    netz_laden: str  # number „Netz-Ladeleistung“ von fronius_modbus
    stufe: str  # Helfer „Stufe Lastspitzen“ (auch von Netzziel gelesen)
    werte: str  # Text-Helfer „Einstellungen Lastspitzen“ (schreibt die Karte)
    monate: str  # Text-Helfer „Monatsspitzen“ (schreibt nur dieser Ablauf)
    merker: str  # Text-Helfer „Merker Lastspitzen“
    modus: str  # Akku-Modus der Steuerung
    leistung: str  # Leistung der Akku-Steuerung (W)
    sanft_stufe: str  # Stufe „Sanftes Netzladen“
    sanft_merker: str  # Merker „Sanftes Netzladen“ (erreichte Stufe p)


@dataclass(frozen=True)
class LastspitzenEinstellungen:
    option_laden: str = "charge_from_grid"  # Option „Laden aus Netz“ des Speicher-Steuermodus
    sprache: str = "de"


def _nativ(wert: Any) -> Any:
    """Ein Wert, der in einer Vorlage ausgegeben und (wie Variablen in Skripten) wieder gelesen wird."""
    text = str(wert).strip()
    try:
        r = literal_eval(text)
    except (ValueError, TypeError, SyntaxError, MemoryError):
        return text
    if not isinstance(r, (str, complex)) and (not isinstance(r, (int, float)) or isinstance(r, bool)
                                              or _ZAHL.match(text) is not None):
        return r
    return text


def _json(d: dict) -> str:
    """``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def _objekt(t: str) -> dict:
    """``(t | from_json) if t.startswith('{') else {}`` – kein JSON: Fehler wie in HA."""
    return json.loads(t) if t.startswith("{") else {}


def _zahl_wie(x: Any) -> bool:
    """Test ``is number`` (Jinja: jede Zahl, auch bool – kommt hier nicht vor)."""
    return isinstance(x, (int, float))


class Lastspitzen:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 5

    def __init__(self, rollen: LastspitzenRollen, einstellungen: LastspitzenEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or LastspitzenEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 1)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zaehler, r.netzleistung, r.steuermodus, r.netz_laden, r.stufe, r.werte, r.monate, r.merker, r.modus,
               r.leistung, r.sanft_stufe, r.sanft_merker]
        return [e for e in ids if e]

    def _netz(self, w: Welt) -> bool:
        return w.zustand(self.r.modus) == LADEN_AUS_NETZ and w.zustand(self.r.steuermodus) == self.e.option_laden

    # ---- Schnappschuss beim Auslösen: die Bedingung ------------------------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        # Takt nur, wenn es etwas zu tun gibt: die ersten 3 Minuten jeder Viertelstunde (Monatsspitze zählen), Netzladen
        # läuft, eine Begrenzung ist noch zurückzunehmen oder der Merker stammt aus einer älteren Viertelstunde
        try:
            m = _objekt(w.zustand(self.r.merker))
        except ValueError:  # kein JSON: die Bedingung scheitert, die Automation läuft nicht (wie in HA)
            return None
        m = m if isinstance(m, dict) else {}
        jetzt = int(w.jetzt().timestamp())
        q = jetzt // 900 * 900
        t = ganz(m.get("t", 0), 0)
        if jetzt - q < 180 or ganz(m.get("g", 0), 0) != 0 or (t > 0 and t < q) or self._netz(w):
            return a
        return None

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _zaehler(self, w: Welt) -> float | None:
        """Zählerstand in Wh; ungültig = None."""
        v = w.zustand(self.r.zaehler)
        if not ist_zahl(v):
            return None
        f = {"kWh": 1000, "MWh": 1000000}.get(w.attribut(self.r.zaehler, "unit_of_measurement"), 1)
        return _nativ(float(v) * f)

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912, PLR0915 – folgt dem Blueprint
        r, t = self.r, self.tl
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        jetzt = int(w.jetzt().timestamp())
        q = jetzt // 900 * 900  # Beginn der laufenden Viertelstunde (die Uhr-Viertelstunde, wie beim Netzbetreiber)
        stufe = _nativ(w.zustand(r.stufe))
        werte = _nativ(_objekt(w.zustand(r.werte)))
        merker = _nativ(_objekt(w.zustand(r.merker)))
        m_t = ganz(merker.get("t", 0), 0)
        m_e = _nativ(zahl(merker.get("e", 0), 0))
        # gesetzte Netz-Ladeleistung (0 = nichts gesetzt, -1 = in dieser Ladung schon „würde begrenzen“ gemeldet)
        m_g = ganz(merker.get("g", 0), 0)
        zaehler = self._zaehler(w)
        # ---- Viertelstunde fertig? Nur, wenn ihr Beginn bekannt ist (nach einem Ausfall zählt erst die nächste ganze) ----
        fertig = (_zahl_wie(zaehler) and m_t > 0 and m_t // 900 * 900 == q - 900 and jetzt - q < 180 and zaehler >= m_e)
        kw = _nativ(round((zaehler - m_e) * 3.6 / (jetzt - m_t), 2)) if fertig else 0
        neu_t = m_t if m_t >= q else jetzt if _zahl_wie(zaehler) and jetzt - q < 180 else 0
        neu_e = _nativ(m_e if m_t >= q else zaehler if neu_t > 0 else 0)

        monate_vor = w.zustand(r.monate)
        if fertig and kw < 100 and w.zustand(r.monate) != "unavailable":
            monat = _nativ(zeit_text(w, q - 900, "%y%m"))
            liste = [x for x in w.zustand(r.monate).split() if _MONAT.match(x)]
            vor = f"^{monat}:"
            l_ = [x for x in liste if re.match(vor, x)]
            bisher = _nativ(zahl(l_[0].split(":")[1], 0)) if l_ else -1
            if kw > bisher:
                neu = sorted([x for x in liste if not re.match(vor, x)] + [f"{monat}:{kw}:{zeit_text(w, q - 900, '%d%H%M')}"])
                yield Aufruf("input_text.set_value", r.monate, {"value": " ".join(neu[-12:])})

        # ---- Netzladen begrenzen ----
        netz = self._netz(w)
        # Steuermodus während der Ladung nicht lesbar (Home Assistant startet gerade, Wechselrichter kurz weg): Das ist nicht ihr Ende.
        # Ginge der Merker jetzt verloren, bliebe die Netz-Ladeleistung bis zum Schluss gesenkt (1.x B-251).
        unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) in ("unavailable", "unknown")
        an = stufe in (AKTIV, BEOBACHTEN) and ganz(werte.get("la", 1), 1) == 1
        grenze = _nativ(max([zahl(werte.get("l", 2000), 2000), 500]))
        ist = _nativ(zahl(w.zustand(r.netz_laden), None))
        bezug = _nativ(watt(w, r.netzleistung, None))  # in W, auch wenn der Sensor kW liefert (1.x B-196)
        st = w.zustand(r.sanft_merker)
        sanft = _nativ(_objekt(st) if w.zustand(r.sanft_stufe) == AKTIV and st.startswith("{") else {})
        # höchstens so viel wie die Akku-Steuerung und die erreichte Stufe von „Sanftes Netzladen“
        p = zahl(w.zustand(r.leistung), 2000)
        deckel = _nativ(min([p, zahl(sanft.get("p", p), p)]) if isinstance(sanft, dict) else p)
        # so viel darf bis zum Ende der Viertelstunde im Mittel noch bezogen werden (5 % Luft für plötzliche Verbraucher)
        rest = max([q + 900 - jetzt, 60])
        frei = _nativ(min([max([(grenze * 900 - (zaehler - neu_e) * 3600) / rest, 0])
                           if _zahl_wie(zaehler) and neu_t > 0 else grenze, grenze * 0.95]))
        # nie unter 100 W: bei 0 W stellt fronius_modbus den Steuermodus anders dar; nach oben höchstens 500 W je Minute
        if _zahl_wie(ist) and _zahl_wie(bezug):
            x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 100]) / 10
            soll = _nativ(ganz(int(round(float(x), 0)), 0) * 10)
        else:
            soll = None
        # was jetzt zu tun ist: los (begrenzen), beob (würde begrenzen), weiter (nachstellen), zurueck (ausgeschaltet)
        if not netz:
            tat = "ende" if m_g != 0 and not unklar else ""
        elif m_g > 0 and not (an and stufe == AKTIV):
            tat = "zurueck"
        elif not an or not _zahl_wie(soll):
            tat = ""
        elif m_g <= 0 and soll <= ist - 100:
            tat = "los" if stufe == AKTIV else "beob" if m_g == 0 else ""
        elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel - 10)):
            tat = "weiter"
        else:
            tat = ""

        def text(k: str) -> str:
            return t[k].format(ist=ganz(ist), soll=soll, bezug=ganz(bezug), grenze=ganz(grenze))

        if tat == "beob":
            yield Logbuch(t["log"], text("beob"), r.stufe)
        elif tat in ("los", "weiter"):
            # Beginn: erst merken und sichern, dann schreiben (1.x B-251) – ohne Merker bliebe das Laden nach einem Absturz gedrosselt
            if tat == "los" and w.zustand(r.merker) != "unavailable":
                yield Aufruf("input_text.set_value", r.merker, {"value": _json({"t": neu_t, "e": round(float(neu_e), 1), "g": soll})})
                yield SICHERN
            yield Aufruf("number.set_value", r.netz_laden, {"value": soll}, weiter=True)
            if tat == "los":
                yield Logbuch(t["log"], text("los"), r.stufe)
        # ausgeschaltet, während begrenzt wird: wieder die Leistung der Akku-Steuerung
        elif tat == "zurueck" and _zahl_wie(ist):
            yield Aufruf("number.set_value", r.netz_laden, {"value": ganz(deckel)}, weiter=True)
            yield Logbuch(t["log"], t["zurueck"].format(w=ganz(deckel)), r.stufe)
        neu_g = soll if tat in ("los", "weiter") else -1 if tat == "beob" else 0 if tat in ("ende", "zurueck") else m_g
        if tat != "los" and (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":
            yield Aufruf("input_text.set_value", r.merker, {"value": _json({"t": neu_t, "e": round(float(neu_e), 1), "g": neu_g})})
        # Neue Monatsspitze gleich sichern (1.x B-265): Home Assistant merkt sich Helfer sonst nur alle 15 min, ein Absturz davor kostete
        # sie. Erst hier am Ende, dann steht auch der Beginn der laufenden Viertelstunde drin. „los“ hat oben schon gesichert
        if w.zustand(r.monate) != monate_vor and tat != "los":
            yield SICHERN
