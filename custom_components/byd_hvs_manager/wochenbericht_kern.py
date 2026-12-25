"""Wochenbericht ohne Home Assistant – Baustein 5 (Z-036 im Backlog 2.0).

Übertragen aus dem Blueprint ``akku_wochenbericht(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``0633b8d``
(Paket 1.75.1). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Zählt laufend in einem Merker (Text-Helfer, 255 Zeichen, JSON): je Automatik und Wochentag, ob sie eingegriffen hat, auf
„Nur beobachten“ eingegriffen hätte oder gewarnt hat (Logbuch-Einträge zu ihrer Stufe), wie oft das BMS selbst
kalibriert hat (jede Änderung des Sensors „letzte Kalibrierung“), wie oft der Akku-Modus auf „Laden aus Netz“ ging und
jeden Anstieg des Ladestands, solange „Laden aus Netz“ läuft (Netzladen) oder die Sonne nicht scheint (Nachladen durch
den Wechselrichter). Der Akku meldet den letzten Schritt oft erst Sekunden nach dem Ende: Bis unter 2 Minuten danach zählt
er noch zum Netzladen, wenn der Modus dann „Automatik“ ist. Das Ende steht als ``e`` im Merker (die Zeit der letzten
Änderung taugt nicht: Sie ist auch nach „Entladen“ und nach einem Neustart frisch). Einmal pro Woche (Tag und Uhrzeit einstellbar) eine Meldung, nur wenn etwas passiert ist; danach
zählt der Merker neu.

**Wie Home Assistant (mode: queued, max: 20):** Variablen und Bedingung gelten beim Auslösen (Schnappschuss: Art des
Eintrags, Anstieg, Netzladen, Nacht) – jeder Logbuch-Eintrag und jede Änderung des Ladestands löst aus, die Schlange
nimmt nur, was zählt. Merker, Zeit, Wochentag und Preis gelten beim Lauf (wartende Läufe zählen nacheinander weiter).

**Einziger Unterschied zu 1.x (Baustein 5):** Einträge einer Automatik von 2.0, die nur beobachtet (Stufe der
Integration „Nur beobachten“ oder eine alte Automation läuft noch), schreiben die Texte des Eingriffs („senkt …“) und
dazu „Nur beobachten – würde …“. Der Treiber markiert solche Einträge (``beobachtet``): Ein Eingriff, eine Warnung oder
ein „würde“ zählt dann als „hätte eingegriffen“, die eigenen „würde …“-Zeilen zählen nicht (sonst stünde eine Zeile
„würde melden: … ließ sich nicht …“ als Warnung im Bericht). Der Blueprint kennt diesen Fall nicht.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import re
from typing import Any

from .ablauf import (FEHLT, AufEreignis, AufTageszeit, AufZustand, Aufruf, Ausloeser, Lauf, Meldung, Welt, ganz,
                     ist_zahl, runden, watt_faktor, zahl)
from .knoepfe_kern import adresse
from .sprachen import komma, logsprache, texte

EREIGNIS = "logbook_entry"
MODUS_NETZ, MODUS_AUTO = "Laden aus Netz", "Automatik"
NACHLAUF = 120  # Sekunden nach dem Ende des Netzladens, in denen ein Anstieg noch dazu zählt (B-169)
ENDE_RE = re.compile(r'"e": *([0-9]{9,11})')  # wörtlich aus dem Blueprint
# wie der Prüfstand der Karte: Warnung, „würde“ (Nur beobachten) oder Eingriff; sonst zählt der Eintrag nicht. „begrenzt nicht
# mehr“ (Lastspitzen, ausgeschaltet während einer Begrenzung) ist ein Ende, kein Eingriff (1.x B-204)
WARN_RE = re.compile(r"ließ sich nicht|^Achtung|could not be set|^Warning", re.I)
WOULD_RE = re.compile(r"nur beobachtet|observed only", re.I)
DID_RE = re.compile(r"^(senkt|hält ab jetzt|Reserve (wieder )?auf den Startwert|bremst|begrenzt(?! nicht)|startet:|holt|speist|"
                    r"beendet:|lowers|holding from now on|Reserve (back )?to the start value|brakes|limits|starts:|draws|"
                    r"feeds|ended:)|Ladeleistung auf \d+ W gesenkt|charging power lowered to \d+ W")
# nur ein Merker dieser Form gilt (sonst neu anfangen) – wörtlich aus dem Blueprint
MEMO_RE = re.compile(
    r'^ *[{] *("[A-Za-z0-9_]+" *: *(-?(0|[1-9][0-9]{0,15})([.][0-9]+)?([eE][-+]?[0-9]{1,2})?|"[A-Za-z0-9 _.:+-]*"|true|'
    r'false|null|[{] *("[A-Za-z0-9_]+" *: *(-?(0|[1-9][0-9]{0,15})([.][0-9]+)?([eE][-+]?[0-9]{1,2})?|"[A-Za-z0-9 _.:+-]*"'
    r'|true|false|null) *(,(?= *")|(?=[}])) *)*[}]) *(,(?= *")|(?=[}])) *)*[}] *$')
# eigene Zeilen der beobachtenden Treiber von 2.0 (treiber.py: _wuerde, _melde)
WUERDE_2_0 = ("Nur beobachten – würde", "Observe only – would")
MERKER_MAX = 255

# Stufen der Automatiken von 1.x in dieser Reihenfolge: die Schlüssel im Merker sind die Stelle in der Liste (neue Stufen
# nur hinten anhängen – ab 1.53.0 die Lade-Grenze)
STUFEN_1X = ("input_select.akku_lade_bremse", "input_select.akku_kalibrierhilfe", "input_select.akku_entlade_bremse",
             "input_select.akku_netzladen_sanft", "input_select.akku_vollladen", "input_select.akku_reserve_nachfuhren",
             "input_select.akku_zeitplan", "input_select.akku_lastspitzen", "input_select.akku_einspeisen",
             "input_select.akku_winter_schonung", "input_select.akku_ausgleich", "input_select.akku_lade_grenze")
STUFEN_1X_ALT = STUFEN_1X[:11]  # die Vorgabe vor 1.53.0: gespeichert gilt sie wie die heutige (dieselben Stellen)

TEXTE = {
    "de": {"titel": "Akku – deine Woche", "knopf": "Prüfstand öffnen", "tag": " Tag", "tage": " Tagen",
           "an": ": an {n}{t} eingegriffen", "haette": ": hätte an {n}{t} eingegriffen (nur beobachtet)",
           "warn": ": Warnung an {n}{t}", "kal": "BMS hat {k}× selbst kalibriert",
           "nach": "Wechselrichter hat {n}× aus dem Netz nachgeladen, etwa {kwh} kWh",
           "netz": "Laden aus Netz: {n}×, etwa {kwh} kWh", "kosten": "Kosten fürs Laden aus dem Netz: etwa {x} {e}"},
    "en": {"titel": "Battery – your week", "knopf": "Open check-up", "tag": " day", "tage": " days",
           "an": ": stepped in on {n}{t} this week", "haette": ": would have stepped in on {n}{t} (observe only)",
           "warn": ": warning on {n}{t}", "kal": "BMS calibrated itself {k}×",
           "nach": "Inverter recharged from the grid {n}×, about {kwh} kWh",
           "netz": "Charge from grid: {n}×, about {kwh} kWh", "kosten": "Cost of charging from the grid: about {x} {e}"},
}


@dataclass(frozen=True)
class WochenberichtRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    merker: str  # Merker „Wochenbericht“ (input_text, 255 Zeichen)
    modus: str  # Akku-Modus der Akku-Steuerung (input_select)
    soc: str  # Ladestand des BMS (%)
    kalibrierung: str | None = None  # letzte Kalibrierung des BMS (jede Änderung = eine Kalibrierung)
    stufen: tuple[str, ...] = STUFEN_1X  # Stufen der Automatiken (Logbuch-Einträge zu ihnen zählen)
    pv: tuple[str, ...] = ()  # PV-Leistung (W oder kW): unter 50 W wie Nacht
    preis: tuple[str, ...] = ()  # Strompreis Bezug (…/kWh oder …/MWh)


@dataclass(frozen=True)
class WochenberichtEinstellungen:
    kapazitaet: float = 12.8  # kWh
    tag: str = "0"  # Wochentag des Berichts, Montag = 0
    uhrzeit: str = "09:00:00"
    link: str = ""  # Seite mit der Akku-Steuerungs-Karte (öffnet den Prüfstand)
    sprache: str = "de"


@dataclass(frozen=True)
class Schnappschuss:
    """Oberste Variablen des Blueprints beim Auslösen."""

    klasse: int  # -1 zählt nicht, 0 Eingriff, 1 „würde“, 2 Warnung
    anstieg: float  # Prozentpunkte (0 = nicht gestiegen oder nicht lesbar)
    netzmodus: bool
    eintrag: str | None  # Entität des Logbuch-Eintrags


def _zahl_text(x: float, sprache: str) -> str:
    """Makro ``zahl``: eine Stelle, ohne „,0“ (Komma oder Punkt je nach Sprache)."""
    s = str(round(float(x), 1))
    return s.replace(".", ",").replace(",0", "") if komma(sprache) else s.replace(".0", "")


def _tage(x: Any) -> int:
    """Makro ``tage``: gesetzte Bits 0–6."""
    v = ganz(x)
    return sum(1 for i in range(7) if (v // 2 ** i) % 2 == 1)


class Wochenbericht:
    """Ablauf „Akku – Wochenbericht“ (wie der Blueprint)."""

    MODUS, MAX = "queued", 20

    def __init__(self, rollen: WochenberichtRollen, einstellungen: WochenberichtEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or WochenberichtEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.url = adresse(self.e.link, "rev")
        self.knoepfe = ({"action": "URI", "title": self.t["knopf"], "uri": self.url},) if self.url else ()

    def ausloeser(self) -> list:
        r = self.r
        a: list = [AufEreignis("log", EREIGNIS), AufZustand("soc", (r.soc,), nur_zustand=True)]
        if r.kalibrierung:
            a.append(AufZustand("kal", (r.kalibrierung,), nur_zustand=True))
        a += [AufZustand("netz", (r.modus,), nach=MODUS_NETZ), AufZustand("netzende", (r.modus,), von=MODUS_NETZ),
              AufTageszeit("bericht", self.e.uhrzeit)]
        return a

    def beobachtet(self) -> list[str]:
        r = self.r
        return [e for e in (r.soc, r.kalibrierung, r.modus) if e]

    # ---- Schnappschuss beim Auslösen: Variablen und Bedingung ---------------------------------------------------------

    def _klasse(self, a: Ausloeser) -> tuple[int, str | None]:
        d = (a.ereignis or {}) if a.id == "log" else {}
        msg = str(d.get("message", ""))
        ent = d.get("entity_id")
        if a.id != "log" or ent not in self.r.stufen:
            return -1, ent
        if d.get("beobachtet"):  # 2.0, nur beobachtend (siehe oben)
            if msg.startswith(WUERDE_2_0):
                return -1, ent
            k = 2 if WARN_RE.search(msg) else 1 if WOULD_RE.search(msg) else 0 if DID_RE.search(msg) else -1
            return (1 if k >= 0 else -1), ent
        return (2 if WARN_RE.search(msg) else 1 if WOULD_RE.search(msg) else 0 if DID_RE.search(msg) else -1), ent

    def _netzmodus(self, w: Welt, a: Ausloeser) -> bool:
        """„Laden aus Netz“ – auch noch kurz nach dessen Ende (Merker ``e``), solange „Automatik“ gilt."""
        modus = w.zustand(self.r.modus)
        if modus != MODUS_AUTO:
            return modus == MODUS_NETZ
        ende = ENDE_RE.findall(str(w.zustand(self.r.merker)))
        if ende and w.jetzt().timestamp() - int(ende[0]) < NACHLAUF:
            return True
        # 2.0: Dieser Anstieg hat das Ziel erreicht und das Laden gerade beendet – die Akku-Steuerung kam im selben Ereignis
        # vor dem Bericht dran, ``e`` steht noch nicht im Merker (neuere Home Assistant, zum Beispiel 2026.12, stellen das
        # Ereignis des Moduswechsels hinten an; 2024.11 liefert es sofort). Erkennbar daran, dass der Modus jünger ist als
        # dieser Ladestand („Entladen“ endet nie durch einen Anstieg). Der Blueprint kennt den Fall nicht.
        m, s = w.geaendert(self.r.modus), w.geaendert(self.r.soc)
        return a.id == "soc" and m is not None and s is not None and m > s

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        r = self.r
        klasse, ent = self._klasse(a)
        anstieg = 0.0
        if a.id == "soc":
            x, y = a.alt or "", a.neu or ""
            if ist_zahl(x) and ist_zahl(y) and 0 < float(y) - float(x) < 10:
                anstieg = float(y) - float(x)
        netzmodus = self._netzmodus(w, a)
        # PV-Leistung in W, auch wenn der Sensor kW liefert (1.x B-196)
        nacht = w.zustand("sun.sun") == "below_horizon" or (
            len(r.pv) > 0 and ist_zahl(w.zustand(r.pv[0])) and float(w.zustand(r.pv[0])) * watt_faktor(w, r.pv[0]) < 50)
        if not ((a.id == "bericht" and str(w.jetzt().weekday()) == str(self.e.tag)) or klasse >= 0
                or (anstieg > 0 and (netzmodus or nacht))
                or (a.id == "kal" and a.alt is not None and a.neu is not None and a.alt not in FEHLT and a.neu not in FEHLT)
                or (a.id == "netz" and a.alt is not None and a.alt not in FEHLT)
                or (a.id == "netzende" and a.neu is not None and a.neu not in FEHLT)):
            return None
        return replace(a, daten=Schnappschuss(klasse, anstieg, netzmodus, ent))

    # ---- Ablauf ---------------------------------------------------------------------------------------------------------

    def _merker(self, w: Welt) -> dict:
        roh = w.zustand(self.r.merker)
        if not MEMO_RE.match(str(roh)):
            return {}
        x = json.loads(roh)
        return x if isinstance(x, dict) else {}

    def _preis(self, w: Welt) -> float:
        """Preis je kWh in der Währung des Sensors (…/MWh umgerechnet); 0 = ohne Preis."""
        e = self.r.preis[0] if self.r.preis else ""
        u = (w.attribut(e, "unit_of_measurement") or "") if e else ""
        return (float(w.zustand(e)) / (1000 if str(u).endswith("MWh") else 1)) if e and ist_zahl(w.zustand(e)) else 0

    def _bericht(self, w: Welt, memo: dict, sp: str) -> str:
        t = texte(TEXTE, __name__, sp)
        z: list[str] = []
        f = memo.get("f", {})
        for k, v in sorted((f if isinstance(f, dict) else {}).items()):
            i = ganz(k)
            e = self.r.stufen[i] if i < len(self.r.stufen) else ""
            if not e:  # state_attr('') – wie Home Assistant ein Fehler (der Bericht fällt aus, der Merker bleibt)
                raise ValueError(f"Invalid entity ID '{e}'")
            name = re.sub(r"^(Akku|Battery) ", "", str(w.attribut(e, "friendly_name") or e or "?"))
            g, wu, fw = _tage(ganz(v) % 128), _tage(ganz(v) // 128 % 128), _tage(ganz(v) // 16384)
            for n, schluessel in ((g, "an"), (wu, "haette"), (fw, "warn")):
                if n > 0:
                    z.append(name + t[schluessel].format(n=n, t=(t["tag"] if n == 1 else t["tage"]).format(n=n)))
        if memo.get("k", 0) > 0:
            z.append(t["kal"].format(k=memo["k"]))
        if memo.get("n", 0) > 0:
            z.append(t["nach"].format(n=memo["n"], kwh=_zahl_text(memo.get("nk", 0) / 1000, sp)))
        if memo.get("lk", 0) > 0 or memo.get("l", 0) > 0:
            z.append(t["netz"].format(n=memo.get("l", 0), kwh=_zahl_text(memo.get("lk", 0) / 1000, sp)))
        if memo.get("c", 0) >= 50 and len(self.r.preis) > 0:
            einheit = re.sub(r"/.*$", "", str(w.attribut(self.r.preis[0], "unit_of_measurement") or ""))
            z.append(t["kosten"].format(x=_zahl_text(memo["c"] / 1000, sp), e=einheit))
        return "\n".join(z)

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        r, s = self.r, a.daten
        memo = self._merker(w)
        jetzt = int(w.jetzt().timestamp())
        bit = 2 ** w.jetzt().weekday()  # je Automatik eine Zahl: Bit 0–6 Eingriff, 7–13 „würde“, 14–20 Warnung
        preis = self._preis(w)
        if a.id == "bericht":
            # einmal pro Woche, nur wenn etwas passiert ist; danach neu zählen
            text = self._bericht(w, memo, self.e.sprache)
            if text:
                ls = logsprache(self.e.sprache)  # derselbe Bericht fürs Logbuch („Nur beobachten – würde melden: …“)
                log = (texte(TEXTE, __name__, ls)["titel"], self._bericht(w, memo, ls))
                yield Meldung("woche", self.t["titel"], text, self.knoepfe, self.url, log)
            yield Aufruf("input_text.set_value", r.merker, {"value": _json({"s": jetzt})})
            return
        st = memo.get("s", jetzt)
        if s.klasse >= 0:
            i = -1
            for j, e in enumerate(r.stufen):
                if e == s.eintrag:
                    i = j
            f = memo.get("f", {}) if isinstance(memo.get("f", {}), dict) else {}
            k = str(i)
            v = ganz(f.get(k, 0))
            b = bit * 128 ** s.klasse
            neu = dict(memo, s=st, f=dict(f, **{k: v if (v // b) % 2 == 1 else v + b}))
        elif a.id == "kal":
            neu = dict(memo, s=st, k=memo.get("k", 0) + 1)
        elif a.id == "netz":
            neu = dict(memo, s=st, l=memo.get("l", 0) + 1)
        elif a.id == "netzende":
            neu = dict(memo, s=st, e=jetzt)
        else:
            kwh = s.anstieg * float(self.e.kapazitaet) / 100
            kosten = runden(kwh * preis * 1000)
            if s.netzmodus:
                neu = dict(memo, s=st, lk=memo.get("lk", 0) + runden(kwh * 1000), c=memo.get("c", 0) + kosten)
            else:
                neu = dict(memo, s=st, n=memo.get("n", 0) + (1 if jetzt - memo.get("t", 0) > 3600 else 0),
                           nk=memo.get("nk", 0) + runden(kwh * 1000), c=memo.get("c", 0) + kosten, t=jetzt)
        text = _json(neu)
        # passt nicht mehr in den Helfer (255 Zeichen): diesen Eintrag nicht zählen statt einen Fehler zu werfen
        if len(text) <= MERKER_MAX:
            yield Aufruf("input_text.set_value", r.merker, {"value": text})


def _json(v: Any) -> str:
    """Filter ``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
