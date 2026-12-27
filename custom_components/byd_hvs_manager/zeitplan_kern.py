"""Zeitplan (Laden & Halten nach Uhrzeit) ohne Home Assistant – Baustein 3 (Z-034 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_zeitplan(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``d9b92de``
(Paket 1.79.0). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und ins Logbuch geschrieben wird (S-1).

Startet „Laden & Halten“ zu festen Uhrzeiten (Text-Helfer der Karte, je Zeitfenster „23:00-05:00 60 1234567“: Beginn
und Ende, Ziel in % oder „-“ = nur halten, Wochentage des Beginns). Am Beginn jedes Zeitfensters entscheidet er genau
einmal (Merker), ob er startet: nicht, wenn der Akku-Modus nicht „Automatik“ ist, Laden & Halten schon läuft, der
Vollladen-Wächter in dieser Zeit laden will, der Ladestand beim reinen Halten unter 10 % liegt oder weniger als
15 Minuten übrig sind. Räumt Laden & Halten gerade noch auf (gemerkte Reserve, Entladesperre), wartet er. Startet er,
merkt er sich das Ziel und stellt es nach dem Ende wieder zurück (außer jemand hat es inzwischen geändert) – aber erst,
wenn der Akku-Modus seit 30 s wieder „Automatik“ ist: Beginnt zum Ende des Zeitfensters das Vollladen, gehört das Ziel so
lange ihm. Ein Zeitfenster, das in dieser Zeit beginnt, setzt aus (Merker bleibt „an“, dazu ``w``). Stufe während des
Zeitfensters umgestellt oder Zeitfenster gelöscht: beendet Laden & Halten über „Halten bis“. Schreibt nie selbst in den
Wechselrichter.

**Zwei Stufen:** Die Stufe ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur beobachten``,
``Aktiv``; auch im englischen Blueprint diese Werte, nur seine Texte nennen Stufe und Akku-Modus englisch –
``helferwert``, 1.x B-208). Die Stufe der Integration sagt nur, wer ausführt.

**Wie Home Assistant (mode: queued, max: 10):** Jede Minute (Sekunde 0). Die Prüfzeit des Vollladen-Wächters (mit der
Feineinstellung der Karte) und die Bedingung gelten beim Auslösen (Schnappschuss), alle Zustände liest der Lauf bei
seinem Start. Ein Merker, der mit „{“ beginnt, aber kein JSON ist, lässt die Bedingung scheitern: dann läuft nichts
(wie in HA).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, time as dtime, timedelta
import json
import re
from typing import Any

from .ablauf import Aufruf, Ausloeser, AufTakt, Lauf, Logbuch, Welt, ganz, ist_zahl, runden, zahl, zeit_text
from .laden_halten_kern import WERTE_MUSTER
from .vollladen_kern import gesperrt_zur, neuer_versuch
from .sprachen import helferwert, logsprache, texte

AKTIV, BEOBACHTEN, AUS = "Aktiv", "Nur beobachten", "Aus"  # Werte des Helfers „Stufe Zeitplan“ (auch englisch)
AUTOMATIK = "Automatik"
FENSTER = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$")
ZIEL = re.compile(r"^(-|[0-9]+)$")
UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
UNBEKANNT = re.compile(r"00:00:00$")  # „zuletzt voll“ genau 00:00:00 = noch nicht bekannt

TEXTE = {
    "de": {
        "log": "Akku Zeitplan",
        "beendet": "beendet",
        "zurueck": " · Ziel wieder {z} %",
        "vorzeitig": "beendet Laden & Halten vorzeitig ({grund})",
        "stufe": "Stufe {stufe}",
        "geaendert": "Zeitfenster geändert",
        "nicht_beendet": "Achtung: Laden & Halten hat am Ende nicht beendet – läuft die Automation?",
        "gruende": {"halten": "Laden & Halten läuft schon", "modus": "Akku-Modus ist „{modus}“",
                    "voll": "Vollladen ist fällig", "leer": "Ladestand unter 10 %",
                    "kurz": "weniger als 15 Minuten übrig"},
        "haelt": "hält",
        "haelt_ziel": "hält {ziel} %",
        "laedt": "lädt bis {ziel} % und hält",
        "bis": " bis {bis} (Ladestand {soc} %)",
        "wuerde": "würde aussetzen: {grund}",
        "beobachtet": "nur beobachtet: {vorhaben}",
        "aussetzen": "setzt aus: {grund}",
        "startet": "startet: {vorhaben}",
    },
    "en": {
        "log": "Battery schedule",
        "beendet": "ended",
        "zurueck": " · target back to {z} %",
        "vorzeitig": "ends charge & hold early ({grund})",
        "stufe": "stage {stufe}",
        "geaendert": "time slot changed",
        "nicht_beendet": "Warning: charge & hold did not end in time – is the automation running?",
        "gruende": {"halten": "charge & hold is already running", "modus": "battery mode is “{modus}”",
                    "voll": "full charge is due", "leer": "state of charge below 10 %",
                    "kurz": "less than 15 minutes left"},
        "haelt": "holds",
        "haelt_ziel": "holds {ziel} %",
        "laedt": "charges to {ziel} % and holds",
        "bis": " until {bis} (state of charge {soc} %)",
        "wuerde": "would skip: {grund}",
        "beobachtet": "observed only: {vorhaben}",
        "aussetzen": "skips: {grund}",
        "startet": "starts: {vorhaben}",
    },
}


@dataclass(frozen=True)
class ZeitplanRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    reserve: str  # number „Notstromreserve“ (nur gelesen: startet nur, solange sie lesbar ist)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Stufe Zeitplan“ (Aus / Nur beobachten / Aktiv)
    plan: str  # Text-Helfer „Zeiten“ (schreibt die Karte)
    merker: str  # Text-Helfer „Merker Zeitplan“
    halten: str  # Schalter „Laden & Halten“
    bis: str  # input_datetime „Halten bis“
    vorher: str  # input_number „gemerkte Notstromreserve“ von Laden & Halten
    ziel: str  # input_number „Ziel-Ladestand“
    modus: str  # Akku-Modus der Steuerung
    sperre: str | None = None  # Merker „hält über Entladesperre“ von Laden & Halten
    voll_stufe: str | None = None  # Stufe „Vollladen“
    voll_zuletzt: str | None = None  # „zuletzt voll“
    voll_tage: str | None = None  # „spätestens alle … Tage voll“
    voll_werte: str | None = None  # Feineinstellungen des Vollladen-Wächters (Prüfzeit „u“)
    voll_aussetzen: str | None = None  # „Vollladen aussetzen bis“
    voll_merker: str | None = None  # Merker des Vollladen-Wächters (letzter Versuch „t“)


@dataclass(frozen=True)
class ZeitplanEinstellungen:
    pruefzeit: str = "01:00:00"  # Prüfzeit des Vollladen-Wächters
    neuer_versuch: Any = 3  # „Neuer Versuch“ des Wächters (Tage), wenn der Feinwert n fehlt (1.x: immer 3)
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    """Die obersten Variablen des Blueprints beim Auslösen."""

    pruefzeit: str
    neuer_versuch: Any = 3  # full_retry_days (B-156)


def _heute_um(j: datetime, hhmm: str) -> datetime:
    """``today_at(hhmm)``"""
    return datetime.combine(j.date(), dtime.fromisoformat(hhmm), j.tzinfo)


def _json(d: dict) -> str:
    """``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


class Zeitplan:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand (der Merker ist ein Helfer)."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: ZeitplanRollen, einstellungen: ZeitplanEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or ZeitplanEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        return [AufTakt("takt", 1)]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.reserve, r.soc, r.stufe, r.plan, r.merker, r.halten, r.bis, r.vorher, r.ziel, r.modus, r.sperre,
               r.voll_stufe, r.voll_zuletzt, r.voll_tage, r.voll_werte, r.voll_aussetzen, r.voll_merker]
        return [e for e in ids if e]

    # ---- Schnappschuss beim Auslösen: oberste Variablen und Bedingung --------------------------------------------------

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        r = self.r
        t = w.zustand(r.voll_werte) if r.voll_werte else "unknown"
        werte = json.loads(t) if WERTE_MUSTER.match(t) else {}
        v = werte.get("u") if isinstance(werte, dict) else None
        pruefzeit = v + ":00" if isinstance(v, str) and UHR.match(v) else self.e.pruefzeit
        # Bedingung: Stufe nicht „Aus“ oder der Zeitplan hat Laden & Halten gestartet (und muss es beenden)
        roh = w.zustand(r.merker)
        try:
            m = json.loads(roh) if roh.startswith("{") else {}
        except ValueError:  # kein JSON: die Bedingung scheitert, die Automation läuft nicht (wie in HA)
            return None
        if not (w.zustand(r.stufe) != AUS or (isinstance(m, dict) and m.get("s", "") == "an")):
            return None
        return replace(a, daten=Schnappschuss(pruefzeit=pruefzeit, neuer_versuch=neuer_versuch(werte, self.e.neuer_versuch)))

    # ---- Ablauf -------------------------------------------------------------------------------------------------------

    def _fenster(self, w: Welt, plan: str) -> list[list[int]]:
        """Alle Zeitfenster, die gerade laufen: [Beginn, Ende, Ziel] – der Wochentag gilt für den Beginn."""
        j = w.jetzt()
        out: list[list[int]] = []
        for teil in plan.split(";"):
            p = teil.split()
            if not (len(p) >= 3 and "aus" not in p and FENSTER.match(p[0]) and ZIEL.match(p[1])):
                continue
            von, ende = p[0][:5], p[0][6:]
            for d in (0, 1):
                a = _heute_um(j, von) - timedelta(days=d)
                b = _heute_um(j, ende) - timedelta(days=(d if ende > von else d - 1))
                if a <= j < b and str(a.isoweekday()) in p[2]:
                    out.append([int(a.timestamp()), int(b.timestamp()), ganz(p[1], 0)])
        return out

    def _voll(self, w: Welt, pruefzeit: str, jetzt: int, bis_ts: int, n: Any = 3) -> bool:
        """Will der Vollladen-Wächter in diesem Zeitfenster laden? (Er startet nicht, solange gehalten wird.)"""
        r = self.r
        last = 0 if UNBEKANNT.search(w.zustand(r.voll_zuletzt)) else zahl(w.attribut(r.voll_zuletzt, "timestamp"), 0)
        # 1.x 1.70.1: Tage wie der Wächter (B-155) ab dem Start seiner letzten Ladung, wenn er sie selbst voll geladen hat
        m = w.zustand(r.voll_merker) if r.voll_merker else "unknown"
        v = zahl(json.loads(m).get("t", 0), 0) if m.startswith("{") else 0  # kein JSON: Fehler, der Lauf endet (wie in HA)
        bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last
        tage = zahl(w.zustand(r.voll_tage), 14)
        skip = zahl(w.attribut(r.voll_aussetzen, "timestamp"), 0)
        j = w.jetzt()
        x = False
        for d in (0, 1):
            c = (datetime.combine(j.date(), dtime.fromisoformat(pruefzeit), j.tzinfo) + timedelta(days=d)).timestamp()
            # 1.x 1.71.1 (B-156): nicht in der Sperre „Neuer Versuch“ des Wächters – gerechnet zur Prüfzeit
            if jetzt <= c < bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):
                x = True
        return x and last > 0 and w.zustand(r.voll_stufe) == AKTIV

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, t = self.r, self.tl
        s = a.daten if isinstance(a.daten, Schnappschuss) else self.schnappschuss(w, a).daten
        # Variablen am Anfang der Aktionen (beim Start des Laufs)
        jetzt = int(w.jetzt().timestamp())
        stufe = w.zustand(r.stufe)
        plan = w.zustand(r.plan)
        halten = w.zustand(r.halten)
        roh = w.zustand(r.merker)
        merker = json.loads(roh) if roh.startswith("{") else {}  # kein JSON: Fehler, der Lauf endet (wie in HA)
        ist_map = isinstance(merker, dict)
        m_t = ganz(merker.get("t", 0), 0) if ist_map else 0
        m_e = ganz(merker.get("e", 0), 0) if ist_map else 0
        m_s = merker.get("s", "") if ist_map else ""
        m_z = zahl(merker.get("z", 0), 0) if ist_map else 0
        m_g = zahl(merker.get("g", 0), 0) if ist_map else 0
        m_w = merker.get("w", "") if ist_map else ""
        # nach einem Neustart erst weitermachen, wenn die Helfer da sind (sonst gälte der Zeitplan als leer)
        bereit = (stufe in (AUS, BEOBACHTEN, AKTIV) and halten in ("on", "off") and plan not in ("unavailable", "unknown")
                  and w.zustand(r.merker) != "unavailable")
        fenster = self._fenster(w, plan)
        von_ts = max(f[0] for f in fenster) if fenster else 0
        if not bereit:
            return
        bis_attr = w.attribut(r.bis, "timestamp")

        # ---------- 1) Der Zeitplan hat Laden & Halten gestartet ----------
        if m_s == "an":
            modus = w.zustand(r.modus)
            aus_seit = (w.jetzt() - w.geaendert(r.halten)).total_seconds() if halten == "off" else -1
            if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:
                # beendet (Uhrzeit, von Hand, Stromausfall): Ziel wie vorher – außer jemand hat es inzwischen geändert.
                # Erst wenn auch „Automatik“ seit 30 s steht: Das Vollladen stellt sein gemerktes Ziel erst nach dem
                # Moduswechsel zurück (1.x 1.61.2, B-130)
                zurueck = m_z >= 10 and zahl(w.zustand(r.ziel), 0) == m_g
                if zurueck:
                    yield Aufruf("input_number.set_value", r.ziel, {"value": m_z})
                fertig = {"t": m_t, "e": m_e, "s": "aus", "w": m_w} if m_w else {"t": m_t, "e": m_e, "s": "fertig"}
                yield Aufruf("input_text.set_value", r.merker, {"value": _json(fertig)})
                yield Logbuch(t["log"], t["beendet"] + (t["zurueck"].format(z=int(m_z)) if zurueck else ""), r.stufe)
            elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):
                # noch nicht aufgeräumt, und das nächste Zeitfenster beginnt: setzt aus wie sonst auch, das alte Ziel
                # bleibt gemerkt. 90 s Luft für Zeitfenster, die direkt aneinander anschließen
                neu_e = next(f[1] for f in fenster if f[0] == von_ts)
                yield Aufruf("input_text.set_value", r.merker, {"value": _json(
                    {"t": von_ts, "e": neu_e, "s": "an", "z": m_z, "g": m_g, "w": "modus"})})
                yield Logbuch(t["log"], t["aussetzen"].format(grund=t["gruende"]["modus"].format(
                    modus=helferwert(modus, self.e.sprache))), r.stufe)
            elif (halten == "on" and (stufe != AKTIV or m_t not in [f[0] for f in fenster]) and jetzt < m_e - 60
                  and ganz(bis_attr, 0) == m_e):
                # ausgeschaltet oder Zeitfenster gelöscht: über „Halten bis“ beenden, dann räumt Laden & Halten auf
                yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": jetzt})
                grund = t["stufe"].format(stufe=helferwert(stufe, self.e.sprache)) if stufe != AKTIV else t["geaendert"]
                yield Logbuch(t["log"], t["vorzeitig"].format(grund=grund), r.stufe)
            elif halten == "on" and m_e + 600 <= jetzt < m_e + 660 and zahl(bis_attr, 0) <= jetzt:
                yield Logbuch(t["log"], t["nicht_beendet"], r.stufe)
            return

        # ---------- 2) Neues Zeitfenster: einmal entscheiden ----------
        # wartet, solange Laden & Halten seine Reserve noch zurückstellt oder seine Entladesperre noch nicht gelöst hat
        # (1.x 1.79.0, B-236) – sonst lehnt es den Start ab, und das Zeitfenster fiele aus
        if not (stufe in (BEOBACHTEN, AKTIV) and von_ts > 0
                and (von_ts > m_t or (von_ts == m_t and m_s == "beob" and stufe == AKTIV))
                and ist_zahl(w.zustand(r.reserve)) and ist_zahl(w.zustand(r.soc))
                and w.zustand(r.modus) not in ("unavailable", "unknown")
                and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")
                     or (halten == "on" and zahl(bis_attr, 0) > jetzt + 300))):
            return
        wahl = next(f for f in fenster if f[0] == von_ts)
        bis_ts = wahl[1]
        soc = zahl(w.zustand(r.soc), 0)
        nur_halten = wahl[2] < 10
        ziel = ganz(soc, 0) if nur_halten else min([wahl[2], 100])
        voll = self._voll(w, s.pruefzeit, jetzt, bis_ts, s.neuer_versuch)
        modus = w.zustand(r.modus)
        grund = ("halten" if halten == "on" else "modus" if modus != AUTOMATIK else "voll" if voll
                 else "leer" if nur_halten and soc < 10 else "kurz" if bis_ts - jetzt < 900 else "")
        grund_txt = t["gruende"].get(grund, "").format(modus=helferwert(modus, self.e.sprache))
        if nur_halten:
            vorhaben = t["haelt"]
        elif soc >= ziel - 0.5:
            vorhaben = t["haelt_ziel"].format(ziel=ziel)
        else:
            vorhaben = t["laedt"].format(ziel=ziel)
        vorhaben += t["bis"].format(bis=zeit_text(w, bis_ts, "%H:%M"), soc=runden(soc))

        if stufe == BEOBACHTEN:
            yield Aufruf("input_text.set_value", r.merker,
                         {"value": _json({"t": von_ts, "e": bis_ts, "s": "beob", "w": grund})})
            yield Logbuch(t["log"], t["wuerde"].format(grund=grund_txt) if grund
                          else t["beobachtet"].format(vorhaben=vorhaben), r.stufe)
        elif grund:
            yield Aufruf("input_text.set_value", r.merker,
                         {"value": _json({"t": von_ts, "e": bis_ts, "s": "aus", "w": grund})})
            yield Logbuch(t["log"], t["aussetzen"].format(grund=grund_txt), r.stufe)
        else:  # erst merken, dann einstellen und starten
            yield Aufruf("input_text.set_value", r.merker, {"value": _json(
                {"t": von_ts, "e": bis_ts, "s": "an", "z": zahl(w.zustand(r.ziel), 80), "g": ziel})})
            yield Aufruf("input_number.set_value", r.ziel, {"value": ziel})
            yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": bis_ts})
            yield Aufruf("input_boolean.turn_on", r.halten, {})
            yield Logbuch(t["log"], t["startet"].format(vorhaben=vorhaben), r.stufe)
