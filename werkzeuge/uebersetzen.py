#!/usr/bin/env python3
"""Übersetzungen der Integration: Arbeitslisten ausgeben, Texte eintragen, alles prüfen.

Deutsch und Englisch stehen an drei Stellen und bleiben dort die Quelle. Die übrigen zehn Sprachen liegen daneben:

  dialog   translations/de.json, en.json              → translations/<sprache>.json (dazu die Kopien pt-BR und es-419)
  python   Texte im Code, gefunden im Syntaxbaum      → uebersetzungen/<sprache>.json
  karte    Tabellen in karten/*.js, gelesen mit node  → karten/<karte>.i18n.json; Neo 3 nur mit --neo3 PFAD

Ablauf je Sprache: Runde A (kurze Beschriftungen), eintragen, dann Runde B (alles andere). Sätze nennen Beschriftungen in
Anführungszeichen; erst wenn Runde A eingetragen ist, kennt die Liste deren Wortlaut.

  python3 werkzeuge/uebersetzen.py --liste fr --runde A --aus ORDNER [--je 80] [--teil dialog] [--neo3 PFAD]
  python3 werkzeuge/uebersetzen.py --eintragen fr DATEI…   {"id": "Text" oder {"one": "…", "other": "…"}, …,
                                                           "_englisch": [ids, deren Text wirklich gleich ist]}
  python3 werkzeuge/uebersetzen.py --pruefen [fr]          Rückgabe 1 bei Fehlern

Der übersetzte Text gehört in eine eigene Datei; dieses Werkzeug schreibt die Zieldateien, nie jemand von Hand. Was
Glossar, Zitate, Beispiele und Ausnahmen festlegen, steht in werkzeuge/sprachen/. Braucht nur Python ab 3.9, für die Karten
dazu node.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cached_property
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

WURZEL = Path(__file__).resolve().parent.parent
CC = Path("custom_components") / "byd_hvs_manager"
DATEN = Path("werkzeuge") / "sprachen"

SPRACHEN = ("de", "en", "it", "fr", "es", "pt", "cs", "pl", "sl", "hr", "sk", "nl")
NEUE = SPRACHEN[2:]
PFLICHT: tuple[str, ...] = NEUE  # Sprachen, die vollständig sein müssen; eine begonnene muss es immer
KOPIEN = {"pt-BR": "pt", "es-419": "es"}  # Home Assistant fiele sonst auf Englisch zurück
NAMEN = {"it": "Italienisch", "fr": "Französisch", "es": "Spanisch", "pt": "Portugiesisch", "cs": "Tschechisch",
         "pl": "Polnisch", "sl": "Slowenisch", "hr": "Kroatisch", "sk": "Slowakisch", "nl": "Niederländisch"}
SCHICHTEN = ("dialog", "python", "karte")

# Mehrzahl: Python zählt nur ganze Zahlen (sprachen.form), die Karten fragen Intl.PluralRules (auch Kommazahlen)
FORMEN_PYTHON = {"cs": ("one", "few", "other"), "sk": ("one", "few", "other"), "pl": ("one", "few", "many"),
                 "sl": ("one", "two", "few", "other"), "hr": ("one", "few", "other")}
FORMEN_KARTE = {"cs": ("one", "few", "many", "other"), "sk": ("one", "few", "many", "other"),
                "pl": ("one", "few", "many", "other"), "sl": ("one", "two", "few", "other"), "hr": ("one", "few", "other")}
FORMEN_FREI = {"it": ("many",), "fr": ("many",), "es": ("many",), "pt": ("many",)}  # erst ab einer Million, freiwillig
FORMEN = {"zero", "one", "two", "few", "many", "other"}
EINS_GENAU = {"it", "es", "cs", "sk", "pl", "nl"}  # „one“ heißt nur 1; sonst auch 0 (fr, pt), 21 (hr) oder 101 (sl, hr)

SCHMAL = "\u202f"
ANFUEHRUNG = {"de": ("„", "“"), "cs": ("„", "“"), "sk": ("„", "“"), "sl": ("„", "“"), "pl": ("„", "”"),
              "hr": ("„", "”"), "en": ("“", "”"), "nl": ("“", "”"), "it": ("«", "»"), "es": ("«", "»"),
              "pt": ("«", "»"), "fr": ("«" + SCHMAL, SCHMAL + "»")}
ZEICHEN = "→⋮✓✗⏱·"
MARKEN = ("BYD", "Fronius", "Kostal", "KOSTAL", "SMA", "Sungrow", "GoodWe", "Home Assistant", "byd_hvs", "fronius_modbus",
          "Modbus", "Battery-Box", "GEN24", "Plenticore", "Sunny Home Manager", "Sunny Tripower", "evcc", "HACS", "HVS",
          "HVM", "BMS", "BMU", "Docker", "Neo 3")
EINHEITEN = ("kWh", "mV", "W/m²")
WORT = re.compile(r"[^\W\d_]{2,}")

# Eindeutig deutsche Wörter: Keines davon gibt es in den zehn Sprachen
DEUTSCHE_WOERTER = re.compile(
    r"(?<!\w)(?:und|oder|nicht|ist|sind|wird|wurde|für|kein|keine|keinen|eine|einen|einem|einer|wenn|auch|steht|stehen|"
    r"läuft|über|zurück|fehlt|bitte|Akku|Akkus|Ladestand|Wechselrichter|Netzladen|Vollladen|Zellen|Zelle|Einstellungen|"
    r"Stufe|Meldung|Meldungen|Automatik|Leistung|Entladen|Türme|Turm|Tage|Stunden|Werte|zuletzt|gerade|schon|höchstens|"
    r"mindestens)(?!\w)")


class Fehler(Exception):
    """Etwas an den Quellen oder an der Eingabe passt nicht; die Meldung sagt was."""


# ---- Texte sammeln -------------------------------------------------------------------------------------------------------

@dataclass
class Text:
    """Ein Text mit deutschem und englischem Wortlaut; bei Mehrzahl-Texten der Karten je ein Objekt mit Formen."""

    id: str
    schicht: str
    gruppe: str  # Dialog: Pfad ohne letzten Teil, Python: Modul, Karte: Dateiname ohne .js
    schluessel: str  # Dialog: letzter Teil des Pfads, Python: englischer Text, Karte: Schlüssel
    de: Any
    en: Any
    ort: str = ""
    offen: str = ""  # warum der Text im Code noch keinen Weg zur Übersetzung hat
    weg: bool = True  # Python: Der Code gibt ihn über satz() oder texte() aus
    wo: str = ""  # Python: Name der Tabelle und Schlüssel darin


@dataclass
class Quellen:
    """Alles, was aus dem Repository gelesen wird."""

    texte: list[Text] = field(default_factory=list)
    ohne_weg: list[tuple[str, int, str, str]] = field(default_factory=list)  # Modul, Zeile, Text, woran er hängt
    nur_logbuch: list[tuple[str, str]] = field(default_factory=list)  # Modul, englischer Text
    karten_1x: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    karten_drin: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)  # Sprachen im JavaScript selbst (Neo 3)
    meldungen: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.nach_id: dict[str, Text] = {}

    def ordnen(self) -> None:
        self.nach_id = {t.id: t for t in self.texte}


def lesen_json(datei: Path) -> Any:
    try:
        return json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as err:
        raise Fehler(f"{datei}: kein gültiges JSON ({err})") from err


def als_json(d: Any, einzug: int = 2) -> str:
    return json.dumps(d, ensure_ascii=False, indent=einzug) + "\n"


def flach(d: Mapping[str, Any], pfad: str = "") -> Iterator[tuple[str, Any]]:
    for k, v in d.items():
        p = f"{pfad}/{k}" if pfad else k
        if isinstance(v, Mapping):
            yield from flach(v, p)
        else:
            yield p, v


def dialoge_lesen(wurzel: Path, q: Quellen) -> None:
    ordner = wurzel / CC / "translations"
    de, en = dict(flach(lesen_json(ordner / "de.json"))), dict(flach(lesen_json(ordner / "en.json")))
    for k in sorted(set(de) ^ set(en)):
        q.meldungen.append(f"translations: {k} gibt es nur auf {'Deutsch' if k in de else 'Englisch'}")
    for k, v in en.items():
        if k in de:
            gruppe, _, letzter = k.rpartition("/")
            q.texte.append(Text(f"dialog:{k}", "dialog", gruppe, letzter, de[k], v))


# ---- Python: Texte im Syntaxbaum -----------------------------------------------------------------------------------------

SPRACHTEST = re.compile(r"(?<![A-Za-z])_?(?:de|sprache|deutsch)\b")
KLAMMER = re.compile(r"\{[^{}\s]*\}")
DEUTSCH = re.compile(r"[äöüÄÖÜß„]|\b(?:der|die|das|dem|den|nicht|ist|ein|eine|einen|keine?n?|wird|und|von|für|mit|"
                     r"noch|bitte|auf|aus|bei|zum|zur|nach)\b")
ENGLISCH = re.compile(r"\b(?:the|is|are|was|not|for|with|has|have|from|please|cannot|your|of|to|and|on|by)\b", re.I)
STILLE_RUFE = ("_LOGGER.", "logging.", "re.compile", "warnings.", "ap.", "argparse.")
STILLE_FEHLER = ("ValueError", "KeyError", "TypeError", "RuntimeError", "LookupError", "OSError", "NotImplementedError")
SQL = re.compile(r"\s*(?:SELECT|CREATE|INSERT|UPDATE|DELETE|WHERE|ORDER BY)\b")


def _text(n: ast.AST | None) -> tuple[str, bool] | None:
    """Fester Text → (Text, True); f-String → (Gerüst, False), Ausdrücke darin als {…}; sonst None."""
    if isinstance(n, ast.Constant):
        return (n.value, True) if isinstance(n.value, str) else None
    if isinstance(n, ast.JoinedStr):
        teile = []
        for v in n.values:
            if isinstance(v, ast.FormattedValue):
                fmt = _text(v.format_spec)
                name = v.value.id if isinstance(v.value, ast.Name) else "…"
                teile.append("{" + name + (":" + fmt[0] if fmt and fmt[0] else "") + "}")
            else:
                teile.append(str(getattr(v, "value", "")))
        return "".join(teile), not any(isinstance(v, ast.FormattedValue) for v in n.values)
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _text(n.left), _text(n.right)
        return (a[0] + b[0], a[1] and b[1]) if a and b else None
    return None


def geruest(text: str) -> str:
    """Text mit leeren Platzhaltern: So steht er in den Ausnahmen und bleibt beim Umbau eines f-Strings gleich."""
    return KLAMMER.sub("{}", text)


def _name(k: ast.AST | None) -> str:
    return k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else "**" if k is None else ast.unparse(k)


def _nebeneinander(a: ast.AST | None, b: ast.AST | None, pfad: str = "") -> Iterator[tuple[str, str, str, str]]:
    """Deutschen und englischen Ausdruck gemeinsam absteigen → (Pfad, deutsch, englisch, warum noch offen)."""
    ta, tb = _text(a), _text(b)
    if ta and tb:
        yield pfad, ta[0], tb[0], "" if ta[1] and tb[1] else "f-String"
    elif isinstance(a, ast.Dict) and isinstance(b, ast.Dict):
        de, en = ({_name(k): v for k, v in zip(d.keys, d.values)} for d in (a, b))
        for k in [*de, *(k for k in en if k not in de)]:
            yield from _nebeneinander(de.get(k), en.get(k), f"{pfad}.{k}" if pfad else k)
    elif isinstance(a, (ast.Tuple, ast.List)) and isinstance(b, (ast.Tuple, ast.List)) and len(a.elts) == len(b.elts):
        for i, (x, y) in enumerate(zip(a.elts, b.elts)):
            yield from _nebeneinander(x, y, f"{pfad}.{i}" if pfad else str(i))
    elif isinstance(a, ast.IfExp) and isinstance(b, ast.IfExp):
        yield from _nebeneinander(a.body, b.body, pfad)
        yield from _nebeneinander(a.orelse, b.orelse, pfad)
    elif not (isinstance(a, ast.Constant) and isinstance(b, ast.Constant) and ta is None and tb is None):
        yield pfad, ta[0] if ta else "", tb[0] if tb else "", "Deutsch und Englisch verschieden gebaut"


def _rufname(n: ast.Call) -> str:
    return n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id if isinstance(n.func, ast.Name) else ""


def _wurzelname(n: ast.AST) -> tuple[str, str]:
    """Woraus ein Ausdruck liest: ``TEXTE[code]``, ``kern.TEXTE.get(code)``, ``self.FRIST`` → (davor, Name)."""
    while True:
        if isinstance(n, ast.Subscript):
            n = n.value
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get":
            n = n.func.value
        elif isinstance(n, ast.Attribute):
            return n.value.id if isinstance(n.value, ast.Name) else "self", n.attr
        else:
            return "", n.id if isinstance(n, ast.Name) else ""


def _boden(n: ast.AST) -> ast.AST:
    """TEXTE in TEXTE["a"]["b"]."""
    while isinstance(n, ast.Subscript):
        n = n.value
    return n


def _auswahl(n: ast.AST) -> set[str] | None:
    """Mögliche feste Schlüssel: "a" oder "a" if … else "b"; eine feste Zahl (x[0]) liest keine Texttabelle; None = steht erst zur Laufzeit fest."""
    if isinstance(n, ast.Constant) and isinstance(n.value, int):
        return set()
    if isinstance(n, ast.IfExp):
        a, b = _auswahl(n.body), _auswahl(n.orelse)
        return a | b if a is not None and b is not None else None
    return {n.value} if isinstance(n, ast.Constant) and isinstance(n.value, str) else None


def _logsprachlich(n: ast.AST | None) -> bool:
    """Holt satz(), texte() oder TABELLE[…] den Text in der Sprache des Logbuchs?"""
    code = n.args[2] if isinstance(n, ast.Call) and _rufname(n) in ("satz", "texte") and len(n.args) == 3 else \
        n.slice if isinstance(n, ast.Subscript) else None
    return code is not None and "logsprache(" in ast.unparse(code)


def _nach_text(a: str) -> bool:
    """Ist das eher deutscher Text als ein Code? Codes haben weder Leerzeichen noch Umlaut noch großen Anfang."""
    return bool(re.search(r"[ äöüÄÖÜß]|^[A-Z][a-z]{2}", a))


@dataclass
class Fund:
    wo: str  # Name der Zuweisung oder Funktion
    zeile: int
    pfad: str
    de: str
    en: str
    offen: str
    log: bool = False  # satz(…, logsprache(…)): bleibt deutsch oder englisch
    ruf: bool = False  # steht im Aufruf von satz() selbst


class Modul:
    """Ein Python-Modul: seine Texte, seine Ausgaben und was in keiner Liste landet."""

    def __init__(self, name: str, quelle: str, kein_text: Iterable[tuple[str, str]] = ()) -> None:
        self.name, self.baum, self.kein_text = name, ast.parse(quelle), {w for m, w in kein_text if m == name}
        self.knoten = list(ast.walk(self.baum))
        self.eltern = {c: n for n in self.knoten for c in ast.iter_child_nodes(n)}
        self.erledigt: set[ast.AST] = set()
        self.funde: list[Fund] = []
        self._tabellen()
        self._satz()
        self._bedingt()
        self._paare()

    @staticmethod
    def _ziel(n: ast.Assign | ast.AnnAssign) -> str:
        return ast.unparse(n.targets[0] if isinstance(n, ast.Assign) else n.target)

    def _wo(self, n: ast.AST) -> str:
        while n in self.eltern:
            n = self.eltern[n]
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                return self._ziel(n)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return f"{n.name}()"
        return ""

    def _nehmen(self, n: ast.AST, a: ast.AST, b: ast.AST, ruf: ast.Call | None = None) -> None:
        wo, zeile = self._wo(n), getattr(n, "lineno", 0)
        self.funde += [Fund(wo, zeile, *teil, log=_logsprachlich(ruf), ruf=ruf is not None) for teil in _nebeneinander(a, b)]
        self.erledigt.update(ast.walk(n))

    def _tabellen(self) -> None:
        """{"de": …, "en": …}, auch verschachtelt."""
        for n in self.knoten:
            if isinstance(n, ast.Dict) and n not in self.erledigt:
                k = {_name(x): v for x, v in zip(n.keys, n.values)}
                if "de" in k and "en" in k and self._wo(n) not in self.kein_text:
                    self._nehmen(n, k["de"], k["en"])

    def _satz(self) -> None:
        """satz((deutsch, englisch), __name__, sprache), auch satz(a if x else b, …)."""
        for n in self.knoten:
            if isinstance(n, ast.Call) and _rufname(n) == "satz" and n.args:
                offen = [n.args[0]]
                while offen:
                    p = offen.pop()
                    if isinstance(p, ast.IfExp):
                        offen += [p.orelse, p.body]
                    elif isinstance(p, ast.Tuple) and len(p.elts) == 2 and p not in self.erledigt:
                        self._nehmen(p, p.elts[0], p.elts[1], n)

    def _bedingt(self) -> None:
        """"Text" if de else "text" – so gibt es noch keinen Weg zur Übersetzung, der Text zählt aber mit."""
        for n in self.knoten:
            if isinstance(n, ast.IfExp) and n not in self.erledigt and SPRACHTEST.search(ast.unparse(n.test)):
                a, b = _text(n.body), _text(n.orelse)
                if a and b and (a[0], b[0]) != ("de", "en"):
                    self._nehmen(n, n.body, n.orelse)

    def _paare(self) -> None:
        """Paare (deutsch, englisch) in Tabellen und Zuweisungen, die später über ihren Namen ausgegeben werden."""
        paare: list[tuple[ast.Tuple, str, str]] = []
        for n in self.knoten:
            if isinstance(n, ast.Tuple) and len(n.elts) == 2 and n not in self.erledigt:
                a, b = _text(n.elts[0]), _text(n.elts[1])
                if a and b and self._wo(n) not in self.kein_text:
                    paare.append((n, a[0], b[0]))
        ausgegeben = {name for _, name, _ in self.ausgaben()}
        for n, a, b in paare:
            behaelter = self.eltern.get(n)
            daneben = [(x, y) for p, x, y in paare if self.eltern.get(p) is behaelter
                       and isinstance(behaelter, (ast.Dict, ast.List))]
            meist = sum(_nach_text(x) for x, _ in daneben) * 2 > len(daneben)
            if _nach_text(a) or meist or self._wo(n) in ausgegeben:
                self._nehmen(n, n.elts[0], n.elts[1])

    def ausgaben(self) -> Iterator[tuple[str, str, ast.Call]]:
        """Alle Aufrufe satz(NAME…, modul, …) und texte(NAME, modul, …) → (davor, Name, Aufruf). Ist der Name eine
        Laufvariable („for x in (TEXTE, TITEL)“), zählt, worüber sie läuft."""
        for n in self.knoten:
            if isinstance(n, ast.Call) and _rufname(n) in ("satz", "texte") and len(n.args) >= 2:
                offen = [n.args[0]]
                while offen:
                    p = offen.pop()
                    if isinstance(p, ast.IfExp):
                        offen += [p.body, p.orelse]
                    elif isinstance(p, ast.Name) and (lauf := self._laufwerte(p)):
                        offen += lauf
                    elif not isinstance(p, ast.Tuple):
                        davor, name = _wurzelname(p)
                        if name:
                            yield davor, name, n

    def _laufwerte(self, name: ast.Name) -> list[ast.expr]:
        """Woraus eine Laufvariable ihre Werte nimmt, wenn sie einzeln dastehen; sonst leer."""
        n: ast.AST | None = name
        while n := self.eltern.get(n):
            for g in getattr(n, "generators", [n] if isinstance(n, ast.For) else []):
                if isinstance(g.target, ast.Name) and g.target.id == name.id and isinstance(g.iter, (ast.Tuple, ast.List)):
                    return list(g.iter.elts)
        return []

    def nur_im_logbuch(self, andere: Iterable[Modul] = ()) -> Callable[[Fund], bool]:
        """→ Prüfung, ob ein Fund nur ins Logbuch geht; solche Zeilen bleiben deutsch oder englisch. Das sind Tabellen,
        die der Code nur mit logsprache() liest, und Schlüssel, die er nur aus self.tl = texte(…, logsprache(…)) holt.
        Im Zweifel nein: Eine Zeile zu viel in der Liste schadet nicht, eine zu wenig erschiene auf Englisch."""
        tabellen = {_wurzelname(n.value.args[0])[1] for n in self.knoten
                    if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and _logsprachlich(n.value)}
        log, sonst = self.schluessel
        sonst = sonst.union(*(m.schluessel[1] for m in andere))
        draussen = set().union(*(m.namen for m in andere))
        ganz_log = {name for name in {f.wo for f in self.funde} - draussen if self._immer_logsprachlich(name)}
        return lambda f: f.log or f.wo in ganz_log or f.wo in tabellen and bool((log - sonst) & set(f.pfad.split(".")))

    @cached_property
    def namen(self) -> set[str]:
        """Alle Namen, die im Modul vorkommen."""
        return {x.id if isinstance(x, ast.Name) else x.attr for x in self.knoten if isinstance(x, (ast.Name, ast.Attribute))}

    def _immer_logsprachlich(self, name: str) -> bool:
        orte = [n for n in self.knoten if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load)]
        return bool(orte) and all(_logsprachlich(self.eltern.get(n)) for n in orte)

    @cached_property
    def schluessel(self) -> tuple[set[str], set[str]]:
        """Womit der Code Texttabellen liest → (aus der Logbuch-Tabelle, aus anderen). Als Tabelle gilt, was texte()
        liefert oder .t heißt, dazu jeder Parameter und jede Laufvariable. Kommt der Schlüssel dort aus einer Variablen,
        zählen alle Zeichenfolgen des Moduls zu den anderen."""
        log: set[str] = set()
        sonst: set[str] = set()
        lose: set[str] = set()
        unklar = False

        def art(n: ast.AST, namen: dict[str, str]) -> str:
            """„log“, „text“ oder leer (keine Texttabelle)."""
            if isinstance(n, ast.Call) and _rufname(n) == "texte":
                return "log" if _logsprachlich(n) else "text"
            if isinstance(n, ast.Attribute):
                return {"tl": "log", "t": "text"}.get(n.attr, "")
            return namen.get(n.id, "") if isinstance(n, ast.Name) else ""

        def gehen(n: ast.AST, namen: dict[str, str]) -> None:
            nonlocal unklar
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                namen = {**namen, **{a.arg: "text" for a in n.args.args}}
                for z in ast.walk(n):
                    for ziel in z.targets if isinstance(z, ast.Assign) else ():
                        paare = zip(ziel.elts, z.value.elts) if isinstance(ziel, ast.Tuple) and isinstance(
                            z.value, ast.Tuple) else [(ziel, z.value)]
                        namen.update((a.id, art(b, namen)) for a, b in paare if isinstance(a, ast.Name))
            elif isinstance(n, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)):
                lauf = (x for g in n.generators for x in ast.walk(g.target))
                namen = {**namen, **{x.id: "text" for x in lauf if isinstance(x, ast.Name)}}
            if isinstance(n, ast.Subscript) and (was := art(_boden(n), namen)):
                schluessel: ast.AST = n
                while isinstance(schluessel, ast.Subscript):
                    fest = _auswahl(schluessel.slice)
                    (log if was == "log" else sonst).update(fest or ())
                    unklar = unklar or fest is None and was != "log"
                    schluessel = schluessel.value
                return
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n not in self.erledigt:
                lose.add(n.value)
            for c in ast.iter_child_nodes(n):
                gehen(c, namen)

        gehen(self.baum, {})
        return log, sonst | lose if unklar else sonst

    def ohne_weg(self) -> list[tuple[int, str, str]]:
        """Deutsche und englische Texte, die keine der Suchen findet → (Zeile, Text, woran er hängt)."""
        still = set(self.erledigt)
        for n in self.knoten:
            if (isinstance(n, ast.Expr) and isinstance(n.value, (ast.Constant, ast.JoinedStr))  # Docstring
                    or isinstance(n, (ast.Assign, ast.AnnAssign)) and self._ziel(n) in self.kein_text
                    or isinstance(n, ast.Call) and ast.unparse(n.func).startswith(STILLE_RUFE)
                    or isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and _rufname(n.exc) in STILLE_FEHLER):
                still.update(ast.walk(n))
        aus = []
        for n in self.knoten:
            t = None if n in still else _text(n)
            if t is None:
                continue
            still.update(ast.walk(n))
            nackt = KLAMMER.sub(" ", t[0])
            if " " in t[0].strip() and not SQL.match(t[0]) and (
                    DEUTSCH.search(nackt) or ENGLISCH.search(nackt) and len(nackt.split()) > 2):
                aus.append((n.lineno, t[0], self._wo(n)))
        return aus


def _einfuhren(m: Modul, module: Iterable[str]) -> dict[str, tuple[str, str]]:
    """Namen aus anderen Modulen der Integration: → {hiesiger Name: (Modul, dortiger Name)}, ganze Module mit „“."""
    aus = {}
    for n in m.knoten:
        if isinstance(n, ast.ImportFrom) and n.level:
            for a in n.names:
                if n.module:
                    aus[a.asname or a.name] = (n.module, a.name)
                elif a.name in module:
                    aus[a.asname or a.name] = (a.name, "")
    return aus


def zielmodule(module: Mapping[str, Modul], einfuhr: Mapping[str, Mapping[str, tuple[str, str]]]) -> dict[
        tuple[str, str], set[str]]:
    """Unter welchem Modul sprachen.py eine Tabelle sucht: das zweite Argument von satz()/texte() entscheidet, nicht der Ort
    der Tabelle. Geht ein Name über eine Hilfsfunktion, zählen deren Aufrufe. → {(Modul, Tabelle): Zielmodule}"""
    ziele: dict[tuple[str, str], set[str]] = {}
    helfer: dict[tuple[str, str], tuple[int, str]] = {}  # (Modul, Funktion) → (Stelle des Arguments, Zielmodul)

    def merken(m: Modul, davor: str, name: str, ziel: str) -> None:
        if davor in ("self", "cls"):  # auch die Tabelle einer Unterklasse in einem anderen Modul
            for k, x in module.items():
                if any(f.wo == name for f in x.funde):
                    ziele.setdefault((k, name), set()).add(ziel)
            return
        von, dort = einfuhr[m.name].get(davor or name, (m.name, ""))
        ziele.setdefault((von, dort or name) if not davor else (von, name), set()).add(ziel)

    for m in module.values():
        for davor, name, ruf in m.ausgaben():
            wo = ruf.args[1]
            ziel = m.name
            if isinstance(wo, ast.Constant):
                ziel = str(wo.value).rpartition(".")[2]
            elif isinstance(wo, ast.Attribute) and isinstance(wo.value, ast.Name):
                ziel = einfuhr[m.name].get(wo.value.id, (m.name, ""))[0]
            n: ast.AST = ruf
            while n in m.eltern and not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                n = m.eltern[n]
            namen = [a.arg for a in n.args.args] if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else []
            if not davor and name in namen:
                helfer[(m.name, n.name)] = (namen.index(name), ziel)
            else:
                merken(m, davor, name, ziel)
    for m in module.values():
        for n in m.knoten:
            if isinstance(n, ast.Call):
                davor, name = _wurzelname(n.func)
                von = einfuhr[m.name].get(davor or name, (m.name, name))
                stelle, ziel = helfer.get((von[0], von[1] or name), (99, ""))
                if stelle < len(n.args) and not isinstance(n.args[stelle], ast.Tuple):
                    d, w = _wurzelname(n.args[stelle])
                    if w:
                        merken(m, d, w, ziel)
    return ziele


def python_lesen(wurzel: Path, q: Quellen, ausnahmen: Mapping[str, Any]) -> None:
    kein_text = [(m, w) for m, namen in ausnahmen.get("kein_text", {}).items() for w in namen]
    logbuch = {(m, geruest(t)) for m, liste in ausnahmen.get("nur_logbuch", {}).items() for t in liste}
    module = {f.stem: Modul(f.stem, f.read_text(encoding="utf-8"), kein_text) for f in sorted((wurzel / CC).glob("*.py"))}
    einfuhren = {k: _einfuhren(m, module) for k, m in module.items()}
    ziele = zielmodule(module, einfuhren)
    gesehen: dict[str, Text] = {}
    for m in module.values():
        nur_im_logbuch = m.nur_im_logbuch([a for a in module.values() if a is not m and any(
            v[0] == m.name for v in einfuhren[a.name].values())])
        for f in m.funde:
            if not WORT.search(KLAMMER.sub("", f.en)) and "%" not in f.en:
                continue
            if (m.name, geruest(f.en)) in logbuch or nur_im_logbuch(f):
                q.nur_logbuch.append((m.name, f.en))
                continue
            for ziel in sorted(ziele.get((m.name, f.wo)) or {m.name}):
                t = Text(f"python:{ziel}:{f.en}", "python", ziel, f.en, f.de, f.en, f"{m.name}.py:{f.zeile}", f.offen,
                         f.ruf or (m.name, f.wo) in ziele, f"{f.wo}.{f.pfad}" if f.pfad else f.wo)
                t.de = ausnahmen.get("deutsch", {}).get(t.id, t.de)  # wo der Code das deutsche Wort erst einsetzt
                alt = gesehen.setdefault(t.id, t)
                if alt is not t and alt.de != t.de:
                    q.meldungen.append(f"python: „{alt.de}“ und „{t.de}“ ({ziel}) heißen auf Englisch gleich")
        q.ohne_weg += [(m.name, *x) for x in m.ohne_weg()]
    q.texte += gesehen.values()


# ---- Karten: Tabellen im JavaScript --------------------------------------------------------------------------------------

LESER = r"""
const fs = require("node:fs"), vm = require("node:vm"), aus = {};
for (const datei of JSON.parse(process.env.UEBERSETZEN_DATEIEN)) {
  const quelle = fs.readFileSync(datei, "utf8"), tabellen = {};
  for (const m of quelle.matchAll(/^const (\w+) = (\{[\s\S]*?\});[ \t]*(?:\/\/.*)?$/gm)) {
    if (!/\bde\b["']?\s*:/.test(m[2])) continue;
    let t = null;
    try { t = vm.runInNewContext("(" + m[2] + ")", {}, { timeout: 2000 }); } catch (e) { continue; }
    if (t && t.de && t.en && typeof t.de === "object" && typeof t.en === "object") tabellen[m[1]] = t;
  }
  aus[datei] = tabellen;
}
process.stdout.write(JSON.stringify(aus));
"""


def karten_lesen(wurzel: Path, q: Quellen, neo3: Path | None = None) -> None:
    dateien = sorted((wurzel / "karten").glob("*.js"))
    if not dateien:
        return
    if not shutil.which("node"):
        raise Fehler("Für die Karten braucht das Werkzeug node (oder --teil dialog bzw. --teil python)")
    r = subprocess.run(["node", "-e", LESER], capture_output=True, text=True, encoding="utf-8", check=False,
                       env={**os.environ, "UEBERSETZEN_DATEIEN": json.dumps([str(d) for d in dateien])})
    if r.returncode:
        raise Fehler(f"node: {r.stderr.strip()[-400:]}")
    for datei, tabellen in json.loads(r.stdout).items():
        karte = Path(datei).stem
        if not tabellen:
            q.meldungen.append(f"karten/{karte}.js: keine Tabelle mit de und en gefunden")
        gemeinsam: dict[str, dict[str, Any]] = {}
        for tabelle in tabellen.values():
            for sp, texte in tabelle.items():
                gemeinsam.setdefault(sp, {}).update(texte)
        if neo3 is not None and karte == NEO3:
            gemeinsam = lesen_json(neo3)
        q.karten_drin[karte] = {sp: t for sp, t in gemeinsam.items() if sp in NEUE}
        de, en = gemeinsam.get("de", {}), gemeinsam.get("en", {})
        for k in sorted(set(de) ^ set(en)):
            q.meldungen.append(f"karten/{karte}.js: {k} gibt es nur auf {'Deutsch' if k in de else 'Englisch'}")
        q.texte += [Text(f"karte:{karte}:{k}", "karte", karte, k, de[k], v, f"karten/{karte}.js")
                    for k, v in en.items() if k in de]


NEO3 = "pv-auswertung-neo3-card"
BLOCK_1X = re.compile(r"// I18N-START[^\n]*\n(?:const|window\.)[^=\n]*= (\{.*?\});\n// I18N-END", re.S)


def karten_1x_lesen(wurzel: Path, q: Quellen) -> None:
    """Die Karten aus 1.x gibt es schon in allen Sprachen; die Sätze nennen ihre Beschriftungen."""
    for datei in sorted((wurzel / CC / "frontend").glob("*.js")):
        if (wurzel / "karten" / datei.name).exists():
            continue
        m = BLOCK_1X.search(datei.read_text(encoding="utf-8"))
        if m:
            try:
                q.karten_1x[datei.stem] = json.loads(m.group(1))
            except ValueError as err:
                raise Fehler(f"{datei}: Textblock nicht lesbar ({err})") from err


def quellen_lesen(wurzel: Path, daten: Daten, teile: Iterable[str] = SCHICHTEN, neo3: Path | None = None) -> Quellen:
    q = Quellen()
    if "dialog" in teile:
        dialoge_lesen(wurzel, q)
    if "python" in teile:
        python_lesen(wurzel, q, daten.ausnahmen)
    if "karte" in teile:
        karten_lesen(wurzel, q, neo3)
    karten_1x_lesen(wurzel, q)
    q.ordnen()
    return q


# ---- Festlegungen: Glossar, Zitate, Namen von Home Assistant, Beispiele, Ausnahmen ---------------------------------------

@dataclass
class Daten:
    glossar: dict[str, dict[str, str]]
    zitate: dict[str, Any]
    ha_namen: dict[str, dict[str, str]]
    beispiele: dict[str, Any]
    ausnahmen: dict[str, Any]


def daten_lesen(wurzel: Path) -> Daten:
    o = wurzel / DATEN
    return Daten(lesen_json(o / "glossar.json"), lesen_json(o / "zitate.json"),
                 lesen_json(o / "ha_namen.json").get("namen", {}), lesen_json(o / "beispiele.json"),
                 lesen_json(o / "ausnahmen.json"))


def gleichen(s: str) -> str:
    """Zum Vergleichen: Groß- und Kleinschreibung, Apostroph, Leerzeichen und ein Doppelpunkt am Ende zählen nicht."""
    s = s.replace("’", "'").replace("\u00a0", " ").replace(SCHMAL, " ")
    return re.sub(r"\s+", " ", s).strip().rstrip(":. ").casefold()


KLAMMER_HINTEN = re.compile(r"\s*\([^()]*\)\s*$")


def ohne_zusatz(s: str) -> str:
    """„Beobachten (nichts senden)“ → „Beobachten“."""
    return KLAMMER_HINTEN.sub("", s)


# ---- Übersetzungen lesen und schreiben -----------------------------------------------------------------------------------

@dataclass
class Stand:
    """Die Übersetzungen einer Sprache, wie sie auf der Platte stehen (oder nach dem Eintragen stehen werden)."""

    sprache: str
    texte: dict[str, Any] = field(default_factory=dict)  # id → Text oder Mehrzahl-Objekt
    fehler: list[str] = field(default_factory=list)


def _karten_datei(ziel: Path, karte: str) -> Path:
    return ziel / "karten" / f"{karte}.i18n.json"


def stand_lesen(ziel: Path, sp: str, q: Quellen, neo3: Path | None = None) -> Stand:
    s = Stand(sp)
    try:
        s.texte.update((f"dialog:{k}", v) for k, v in flach(lesen_json(ziel / CC / "translations" / f"{sp}.json")))
        for modul, texte in lesen_json(ziel / CC / "uebersetzungen" / f"{sp}.json").items():
            s.texte.update((f"python:{modul}:{en}", v) for en, v in texte.items())
        for karte, drin in q.karten_drin.items():
            datei = neo3 if neo3 is not None and karte == NEO3 else _karten_datei(ziel, karte)
            da = lesen_json(datei) if datei.exists() else drin
            s.texte.update((f"karte:{karte}:{k}", v) for k, v in da.get(sp, {}).items())
    except Fehler as err:
        s.fehler.append(str(err))
    except AttributeError:
        s.fehler.append(f"{sp}: Aufbau einer Sprachdatei passt nicht")
    return s


def _gebaut(vorlage: Mapping[str, Any], werte: Mapping[str, Any], pfad: str = "") -> dict[str, Any]:
    """Werte in der Reihenfolge und Verschachtelung der englischen Datei."""
    aus: dict[str, Any] = {}
    for k, v in vorlage.items():
        p = f"{pfad}/{k}" if pfad else k
        if isinstance(v, Mapping):
            if tief := _gebaut(v, werte, p):
                aus[k] = tief
        elif f"dialog:{p}" in werte:
            aus[k] = werte[f"dialog:{p}"]
    return aus


def dateien_bauen(wurzel: Path, s: Stand, q: Quellen, teile: Iterable[str]) -> dict[str, str]:
    """→ {Pfad ab Wurzel: Inhalt}; genau so müssen die Dateien aussehen (Reihenfolge, Einrückung, Umbruch am Ende)."""
    aus: dict[str, str] = {}
    if "dialog" in teile:
        baum = _gebaut(lesen_json(wurzel / CC / "translations" / "en.json"), s.texte)
        for name in [s.sprache, *(k for k, v in KOPIEN.items() if v == s.sprache)]:
            aus[str(CC / "translations" / f"{name}.json")] = als_json(baum)
    if "python" in teile:
        module: dict[str, dict[str, Any]] = {}
        for t in q.texte:
            if t.schicht == "python" and t.id in s.texte:
                module.setdefault(t.gruppe, {})[t.schluessel] = s.texte[t.id]
        aus[str(CC / "uebersetzungen" / f"{s.sprache}.json")] = als_json(module)
    return aus


def karten_bauen(ziel: Path, s: Stand, q: Quellen, neo3: Path | None) -> dict[Path, str]:
    aus: dict[Path, str] = {}
    for karte in q.karten_drin:
        datei = neo3 if neo3 is not None and karte == NEO3 else _karten_datei(ziel, karte)
        von_hier = (t for t in q.texte if t.schicht == "karte" and t.gruppe == karte)
        neu = {t.schluessel: s.texte[t.id] for t in von_hier if t.id in s.texte}
        if not neu or karte == NEO3 and neo3 is None:
            continue
        alle = lesen_json(datei)
        alle[s.sprache] = neu
        alle = {sp: alle[sp] for sp in [*(x for x in SPRACHEN if x in alle), *(x for x in alle if x not in SPRACHEN)]}
        aus[datei] = als_json(alle, 1 if karte == NEO3 else 2)
    return aus


# ---- Zitate: Beschriftungen, die ein Satz nennt --------------------------------------------------------------------------

FETT = re.compile(r"\*\*(.+?)\*\*", re.S)
NUR_PLATZHALTER = re.compile(r"[^\w]*(?:\{[^{}]*\}[^\w]*)+")


@dataclass
class Zitat:
    form: str  # zitat | fett | pfad
    inhalt: str


def zitate_finden(text: str, sp: str) -> list[str]:
    """Inhalt aller Anführungszeichen der Sprache."""
    auf, zu = (x.strip(SCHMAL) for x in ANFUEHRUNG[sp])
    return [x.strip(SCHMAL) for x in re.findall(f"{auf}([^{auf}{zu}]*){zu}", text)]


def _segmente(text: str) -> Iterator[tuple[str, bool]]:
    """Teile eines Menüpfads „A → B → C“ → (Teil, ist der erste). Mit Auszeichnung zählen sie schon als Zitat."""
    for m in re.finditer(r"[^.!?\n:;()]*(?: → [^.!?\n:;()]*)+", text):
        teile = m.group(0).split(" → ")
        for i, teil in enumerate(teile):
            if teil.strip() and not re.search(r"[„“”«»*`{\]\[]", teil):
                yield teil.strip(), i == 0


def _pfadname(teil: str, erster: bool, namen: Iterable[str]) -> str | None:
    """Der längste bekannte Name am Ende (erster Teil) bzw. am Anfang eines Pfadteils."""
    wort = [n for n in namen if (re.search(rf"(?<!\w){re.escape(n)}$", teil) if erster else
                                 re.match(rf"{re.escape(n)}(?!\w)", teil))]
    return max(wort, key=len, default=None)


class Beschriftungen:
    """Findet zu einer deutschen Beschriftung die Quelle und deren Wortlaut in jeder Sprache."""

    def __init__(self, q: Quellen, daten: Daten) -> None:
        self.q, self.daten = q, daten
        self.quellen: dict[str, Any] = daten.zitate.get("quellen", {})
        self.an_stelle: dict[str, dict[str, Any]] = daten.zitate.get("an_stelle", {})
        self.pfad_frei: list[str] = daten.zitate.get("pfad_frei", [])
        self.namen = [k for k, v in self.quellen.items() if v != "frei"]
        self.glossar: dict[str, list[tuple[str, dict[str, str]]]] = {}
        for de, je in daten.glossar.items():
            self.glossar.setdefault(gleichen(de), []).append((de, je))
        self._gefunden: dict[str, tuple[list[tuple[Zitat, Any]], list[Zitat]]] = {}
        alle = [y for d in (self.quellen, *self.an_stelle.values()) for x in d.values()
                for y in (x if isinstance(x, list) else [x])]
        self.genannt = {x for x in alle if isinstance(x, str)}  # ids der Texte, die ein Satz als Ganzes nennt
        self.genannt |= {x["quelle"] for x in alle if isinstance(x, Mapping) and "ersetzen" in x}
        self.vorn: dict[str, str] = {}  # „Netz (Leistung)“ beginnt wie „Netz“: id → id
        einzeln = {(t.de, t.en): t.id for t in reversed(q.texte) if isinstance(t.de, str) and not t.offen}
        for t in q.texte:
            if isinstance(t.de, str) and not t.offen and all(KLAMMER_HINTEN.search(x) for x in (t.de, t.en)):
                if name := einzeln.get((KLAMMER_HINTEN.sub("", t.de), KLAMMER_HINTEN.sub("", t.en))):
                    self.vorn[t.id] = name
        self.aus_1x: dict[tuple[str, str], tuple[str, str]] = {}  # (deutsch, englisch) → (Karte aus 1.x, Schlüssel)
        for karte, je in q.karten_1x.items():
            for k, v in je.get("de", {}).items():
                en = je.get("en", {}).get(k)
                if isinstance(v, str) and isinstance(en, str):
                    self.aus_1x.setdefault((v, en), (karte, k))

    def quelle(self, t: Text, inhalt: str) -> Any:
        """Quelle einer Beschriftung an dieser Stelle; None = unbekannt."""
        for tabelle in (self.an_stelle.get(t.id, {}), self.quellen):
            for k in (inhalt, inhalt.strip().rstrip(":.").strip()):
                if k in tabelle:
                    return tabelle[k]
        teile = inhalt.split(" → ")  # „Einstellungen → Dashboards“: ein ganzer Menüpfad im Zitat
        if len(teile) > 1 and all(self.quelle(t, x) not in (None, "frei") for x in teile):
            return {"pfad": {x: self.quelle(t, x) for x in teile}}
        return None

    def finden(self, t: Text) -> tuple[list[tuple[Zitat, Any]], list[Zitat]]:
        """Alle Beschriftungen im deutschen Text → (mit Quelle, ohne Quelle)."""
        if t.id not in self._gefunden:
            self._gefunden[t.id] = self._suchen(t)
        return self._gefunden[t.id]

    def benannt(self, t: Text) -> list[tuple[str, Zitat, Any]]:
        """Wie finden, mit dem Namen für die Liste: „X“, und wo X an einer zweiten Stelle anderes meint, „X (fett)“ oder
        „X (2. Stelle)“."""
        aus, wie_oft = [], Counter()
        for z, quelle in self.finden(t)[0]:
            wie_oft[z.inhalt] += 1
            anders = wie_oft[z.inhalt] > 1 and isinstance(self.quelle(t, z.inhalt), list)
            stelle = "fett" if z.form == "fett" else f"{wie_oft[z.inhalt]}. Stelle"
            aus.append((f"{z.inhalt} ({stelle})" if anders else z.inhalt, z, quelle))
        return aus

    def _suchen(self, t: Text) -> tuple[list[tuple[Zitat, Any]], list[Zitat]]:
        text = " ".join(t.de.values()) if isinstance(t.de, Mapping) else t.de
        alle = [Zitat("zitat", x) for x in zitate_finden(text, "de")]
        alle += [Zitat("fett", x) for x in FETT.findall(text) if not re.fullmatch(r"„[^“]*“", x)]
        for teil, erster in _segmente(text):
            if name := _pfadname(teil, erster, self.namen):
                alle.append(Zitat("pfad", name))
            elif not _pfadname(teil, erster, self.pfad_frei):
                alle.append(Zitat("pfad", teil))
        gut, unbekannt = [], []
        wie_oft: Counter[str] = Counter()
        for z in alle:
            quelle = self.quelle(t, z.inhalt)
            if isinstance(quelle, list):  # derselbe Name meint je Stelle etwas anderes: der Reihe nach, erst Zitate, dann fett
                quelle = quelle[min(wie_oft[z.inhalt], len(quelle) - 1)]
                wie_oft[z.inhalt] += 1
            if quelle is None and (NUR_PLATZHALTER.fullmatch(z.inhalt) or not WORT.search(KLAMMER.sub("", z.inhalt))):
                quelle = "wert"
            if quelle is None:
                unbekannt.append(z)
            else:
                gut.append((z, quelle))
        return gut, unbekannt

    def wortlaut(self, quelle: Any, inhalt: str, sp: str, stand: Mapping[str, Any]) -> str | None:
        """Wie die Beschriftung in der Sprache heißt; None = noch nicht übersetzt."""
        if quelle == "wert":
            return inhalt
        if isinstance(quelle, Mapping):
            if "fest" in quelle:
                return quelle.get("de", inhalt) if sp == "de" else quelle["fest"]
            if "pfad" in quelle:
                teile = [self.wortlaut(x, k, sp, stand) for k, x in quelle["pfad"].items()]
                return None if None in teile else " → ".join(map(str, teile))
            for form, finden in (("zitat", lambda x: zitate_finden(x, sp)), ("fett", FETT.findall)):
                if form in quelle:  # die n-te Beschriftung, die ein anderer Text nennt
                    text = self.wortlaut(quelle["quelle"], "(", sp, stand)
                    alle = finden(text) if text else []
                    return alle[quelle[form] - 1] if len(alle) >= quelle[form] else None
            text = self.wortlaut(quelle["quelle"], inhalt, sp, stand)
            for alt, neu in quelle.get("ersetzen", {}).items():
                text = text.replace(alt, neu) if text else text
            return text.partition(quelle["bis"])[0] if text and "bis" in quelle else text
        art, _, rest = quelle.partition(":")
        if art == "ha":
            return self.daten.ha_namen.get(rest, {}).get(sp)
        if art == "1x":
            karte, _, schluessel = rest.partition(":")
            text = self.q.karten_1x.get(karte, {}).get(sp, {}).get(schluessel)
        elif sp in ("de", "en"):
            t = self.q.nach_id.get(quelle)
            text = getattr(t, sp) if t else None
        else:
            text = stand.get(quelle)
            if text is None and quelle in self.q.nach_id:  # steht schon durch das Glossar fest
                text = vorgabe(self.q.nach_id[quelle], sp, self, stand)
        if not isinstance(text, str):
            return None
        return text if "(" in inhalt else ohne_zusatz(text)


def zitate_pruefen(b: Beschriftungen, t: Text, sp: str, text: str, stand: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Nennt der Text jede Beschriftung so, wie sie heißt? → [(Fehlerart, Meldung)]"""
    fehler: list[tuple[str, str]] = []
    auf, zu = (x.strip(SCHMAL) for x in ANFUEHRUNG[sp])
    gut, _ = b.finden(t)
    da = {"zitat": zitate_finden(text, sp),
          "fett": [x for x in FETT.findall(text) if not re.fullmatch(f"{auf}[^{zu}]*{zu}", x)]}
    uebrig = {k: Counter(gleichen(x) for x in v) for k, v in da.items()}
    frei = Counter()
    for z, quelle in gut:
        if quelle == "frei":
            frei[z.form] += 1
            continue
        soll = b.wortlaut(quelle, z.inhalt, sp, stand)
        if soll is None:
            fehler.append(("zitat", f"„{z.inhalt}“ ist noch nicht übersetzt: zuerst {_kurz(quelle)} eintragen"))
            frei[z.form] += 1
        elif z.form == "pfad":
            if gleichen(soll) not in gleichen(text):
                fehler.append(("zitat", f"„{z.inhalt}“ heißt hier „{soll}“"))
        elif uebrig[z.form][gleichen(soll)] > 0:
            uebrig[z.form][gleichen(soll)] -= 1
        else:
            art = "helferwert" if quelle == "wert" else "zitat"
            fehler.append((art, f"„{z.inhalt}“ muss hier {ANFUEHRUNG[sp][0]}{soll}{ANFUEHRUNG[sp][1]} heißen"))
            frei[z.form] += 1
    # Ein Name aus dem Glossar darf Anführungszeichen haben, auch wo das Deutsche keine braucht: « Charger et maintenir » terminé
    namen = {gleichen(je[sp]) for de, je in b.daten.glossar.items() if sp in je and len(de) > 3 and de in t.de}
    zu_viel = sum(uebrig["zitat"].values()) - frei["zitat"]
    frei["zitat"] += max(0, min(zu_viel, sum(n for x, n in uebrig["zitat"].items() if x in namen)))
    # Oder das Englische hat dort welche: “{war}” ended
    mehr_en = len(zitate_finden(ganz(t.en), "en")) - len(zitate_finden(ganz(t.de), "de"))
    frei["zitat"] += max(0, min(sum(uebrig["zitat"].values()) - frei["zitat"], mehr_en))
    for form, art, wort in (("zitat", "anfuehrung", "Zitate"), ("fett", "fett", "fette Stellen")):
        if sum(uebrig[form].values()) != frei[form]:
            fehler.append((art, f"{len(da[form])} statt {sum(z.form == form for z, _ in gut)} {wort}"))
    return fehler


def _kurz(quelle: Any) -> str:
    """id der Quelle für eine Meldung."""
    if isinstance(quelle, Mapping):
        return ", ".join(_kurz(x) for x in quelle.get("pfad", {"": quelle.get("quelle", "")}).values())
    return str(quelle)


# ---- Prüfungen eines Textes ----------------------------------------------------------------------------------------------

# Alles, was gemeldet werden kann. Jede Art hat in tests/test_uebersetzungen.py eine absichtlich falsche Probe.
ARTEN = {
    "json": "Datei nicht lesbar", "form": "Reihenfolge oder Einrückung anders als vom Werkzeug geschrieben",
    "kopie": "pt-BR und es-419 sind Kopien von pt und es", "fehlt": "Text fehlt", "unbekannt": "gibt es im Original nicht",
    "leer": "leerer Text", "typ": "weder Text noch Mehrzahl-Objekt", "mehrzahl": "Formen passen nicht zur Sprache",
    "platzhalter": "andere Platzhalter", "format": ".format scheitert", "zahlen": "andere Zahlen",
    "prozent": "Prozentzeichen ohne Abstand oder andere Anzahl", "fett": "andere Fettschrift", "link": "andere Links",
    "absatz": "andere Absätze oder Umbrüche", "liste": "andere Listenpunkte", "code": "andere Stellen in `…`",
    "zeichen": f"andere Anzahl von {ZEICHEN}", "rand": "Leerzeichen am Rand anders",
    "datum": "Datumsmuster nicht nur Zahlen", "marke": "Marke, Eigenname oder Einheit verändert",
    "gerade": "gerades Anführungszeichen oder gerader Apostroph",
    "anfuehrung": "falsche oder ungleich viele Anführungszeichen", "spitz": "<, > oder & ohne Vorbild",
    "zitat": "Beschriftung heißt anders", "helferwert": "fester Wert verändert", "vorgabe": "muss genau so heißen",
    "englisch": "einfach Englisch", "deutsch": "deutsches Wort", "laenge": "zu lang", "doppelt": "zwei Auswahlpunkte gleich"}

MUSTER = re.compile(r"%[A-Za-z]")
MUSTER_ERLAUBT = {"%d", "%m", "%Y", "%y", "%H", "%M", "%S"}
ZAHL = re.compile(r"(?<![\w%])\d+(?:[.,:]\d+)*")
LINK = re.compile(r"\]\([^)\s]*\)|https?://[^\s)]+")
CODE = re.compile(r"`[^`\n]*`")
PUNKT = re.compile(r"^(?:- |\d+\. )", re.M)


def formen_von(schicht: str, sp: str) -> tuple[str, ...]:
    return (FORMEN_PYTHON if schicht == "python" else FORMEN_KARTE).get(sp, ("one", "other"))


def zahlwort(t: Text, daten: Daten) -> str | None:
    """Platzhalter, nach dem der Text seine Mehrzahl richtet; None = keine Mehrzahl."""
    if isinstance(t.de, Mapping) or isinstance(t.en, Mapping):
        return daten.beispiele.get("mehrzahl", {}).get(t.id, "n")
    return daten.beispiele.get("mehrzahl", {}).get(t.id)


def ganz(v: Any) -> str:
    """Text oder die allgemeine Form eines Mehrzahl-Objekts."""
    return str(v.get("other") or v.get("many") or next(iter(v.values()), "")) if isinstance(v, Mapping) else str(v)


def alle_formen(v: Any) -> list[str]:
    return [str(x) for k, x in v.items() if k in FORMEN] if isinstance(v, Mapping) else [str(v)]


def _mehrzahl_pruefen(t: Text, sp: str, neu: Any, daten: Daten) -> list[tuple[str, str]]:
    zahl = zahlwort(t, daten)
    if not isinstance(neu, Mapping):
        return [("mehrzahl", f"braucht {', '.join(formen_von(t.schicht, sp))}")] if zahl else []
    if zahl is None:
        return [("mehrzahl", "hier gibt es keine Mehrzahl, nur einen Text")]
    soll, da = set(formen_von(t.schicht, sp)), set(neu) - {"zahl"}
    frei = set(FORMEN_FREI.get(sp, ())) if t.schicht == "karte" else set()
    aus = []
    if da - frei != soll - frei:
        aus.append(("mehrzahl", f"hat {', '.join(sorted(da))}, braucht {', '.join(formen_von(t.schicht, sp))}"))
    if t.schicht == "python" and neu.get("zahl", "n") != zahl:
        aus.append(("mehrzahl", f"„zahl“ muss „{zahl}“ sein"))
    if t.schicht == "karte" and "zahl" in neu:
        aus.append(("mehrzahl", "„zahl“ gibt es nur bei den Python-Texten"))
    return aus


def _zaehlen(muster: re.Pattern[str], text: str) -> Counter[str]:
    return Counter(muster.findall(text))


def _zahlen(text: str) -> Counter[str]:
    text = re.sub(r"(?<=\d)[\u202f\u00a0](?=\d{3}(?!\d))", ".", text)  # 1 200 W: Tausender mit schmalem Leerzeichen
    return Counter(z.replace(",", ".") for z in ZAHL.findall(CODE.sub(" ", LINK.sub(" ", KLAMMER.sub(" ", text)))))


def _unterschied(soll: Counter[str], ist: Counter[str]) -> str:
    fehlt, mehr = soll - ist, ist - soll
    return "; ".join(x for x in (f"fehlt: {' '.join(sorted(fehlt.elements()))}" if fehlt else "",
                                 f"zu viel: {' '.join(sorted(mehr.elements()))}" if mehr else "") if x)


def _bau_pruefen(t: Text, sp: str, neu: str, daten: Daten, form: str) -> list[tuple[str, str]]:
    """Alles, was sich ohne Kenntnis der Sprache zählen lässt."""
    aus: list[tuple[str, str]] = []
    de, en, zahl = ganz(t.de), ganz(t.en), zahlwort(t, daten)
    soll, ist = _zaehlen(KLAMMER, de), _zaehlen(KLAMMER, neu)
    zahlen = [_zahlen(de), _zahlen(en)]
    if form == "one" and zahl and sp in EINS_GENAU:  # „ein Tag“ und „1 Tag“ dürfen ohne Platzhalter dastehen
        k = "{" + zahl + "}"
        zahlen += [z + Counter({"1": soll[k] - ist[k]}) for z in zahlen]
        soll[k] = min(soll[k], ist[k])
        if isinstance(t.de, Mapping) and "one" in t.de:  # „Am einzigen hellen Tag …“ nennt auch die zweite Zahl nicht
            eins = _zaehlen(KLAMMER, t.de["one"])
            soll = Counter({x: min(n, max(eins[x], ist[x])) for x, n in soll.items()})
        soll = +soll
    if soll != ist:
        aus.append(("platzhalter", _unterschied(soll, ist)))
    if t.schicht == "python":
        try:
            neu.format(**{k.strip("{}").split(":")[0]: 1 for k in soll})
        except (KeyError, IndexError, ValueError) as err:
            aus.append(("format", f"{type(err).__name__}: {err}"))
    if _zahlen(neu) not in zahlen and t.id not in daten.ausnahmen.get("zahlen", {}):
        aus.append(("zahlen", _unterschied(_zahlen(de), _zahlen(neu))))
    if muster := set(MUSTER.findall(de)) if t.schicht == "python" else set():
        if set(MUSTER.findall(neu)) != muster or set(MUSTER.findall(neu)) - MUSTER_ERLAUBT:
            aus.append(("datum", f"erlaubt sind nur {' '.join(sorted(muster & MUSTER_ERLAUBT))}"))
    elif neu.count("%") != de.count("%") or re.search(r"[\d}]%", neu):
        aus.append(("prozent", "vor % gehört ein Leerzeichen, und gleich viele wie im Deutschen"))
    for art, m in (("link", LINK), ("code", CODE)):
        if _zaehlen(m, neu) != _zaehlen(m, de):
            aus.append((art, _unterschied(_zaehlen(m, de), _zaehlen(m, neu))))
    if (neu.count("\n\n"), neu.count("\n"), neu.count("  \n")) != (de.count("\n\n"), de.count("\n"), de.count("  \n")):
        aus.append(("absatz", f"{neu.count(chr(10))} statt {de.count(chr(10))} Umbrüche"))
    if PUNKT.findall(neu) != PUNKT.findall(de) and not (  # „2. del“ am Anfang ist auf Slowenisch eine Ordnungszahl
            neu[:1].isdigit() and [neu[:3], *PUNKT.findall(de)] == PUNKT.findall(neu)):
        aus.append(("liste", f"{len(PUNKT.findall(neu))} statt {len(PUNKT.findall(de))} Punkte „- “ oder „1. “"))
    if [neu.count(z) for z in ZEICHEN] != [de.count(z) for z in ZEICHEN]:
        anders = (z for z in ZEICHEN if neu.count(z) != de.count(z))
        aus.append(("zeichen", ", ".join(f"{z} {neu.count(z)}-mal statt {de.count(z)}-mal" for z in anders)))
    vorn = neu[1:] if re.match(r"[\u202f\u00a0][:;?!]", neu) else neu  # Französisch: Leerzeichen vor dem Doppelpunkt
    if (vorn[:1].isspace(), neu[-1:].isspace()) != (de[:1].isspace(), de[-1:].isspace()):
        aus.append(("rand", "Leerzeichen am Anfang und Ende wie im Deutschen"))
    return aus


def _schrift_pruefen(t: Text, sp: str, neu: str) -> list[tuple[str, str]]:
    aus: list[tuple[str, str]] = []
    de, en = ganz(t.de), ganz(t.en)
    nackt = CODE.sub("x", LINK.sub("x", KLAMMER.sub("x", neu)))  # nicht leer: „{wr}“ ist ein Zitat
    if re.search(r"[\"']", nackt):
        aus.append(("gerade", f"Apostroph ’, Anführungszeichen {ANFUEHRUNG[sp][0]}…{ANFUEHRUNG[sp][1]}"))
    auf, zu = ANFUEHRUNG[sp]
    fremd = set("„“”«»‚‘‹›") - set(auf + zu)
    rest = re.sub(f"{auf}(?!\\s)[^{auf.strip()}{zu.strip()}]*(?<!\\s){zu}" if sp == "fr" else
                  f"{auf}(?!\\s)[^{auf}{zu}]*{zu}", "", nackt)
    if any(z in nackt for z in fremd) or any(z in rest for z in (auf + zu).replace(SCHMAL, "")):
        aus.append(("anfuehrung", f"nur {auf}…{zu}" + (" mit schmalem Leerzeichen U+202F innen" if sp == "fr" else "")))
    for z in "<>&":
        if z in neu and z not in de + en or z == "<" and re.search(r"<[A-Za-z/]", neu) and not re.search(r"<[A-Za-z/]", de):
            aus.append(("spitz", f"{z} steht weder im deutschen noch im englischen Text"))
    for m in MARKEN + EINHEITEN:
        n = min(de.count(m), en.count(m))
        if neu.count(m) < n:
            aus.append(("marke", f"{m} {neu.count(m)}-mal statt {n}-mal"))
    return aus


def _sprache_pruefen(t: Text, sp: str, neu: str, b: Beschriftungen) -> list[tuple[str, str]]:
    daten, en = b.daten, ganz(t.en)
    ohne = CODE.sub(" ", LINK.sub(" ", KLAMMER.sub(" ", neu)))
    for _z, quelle in b.finden(t)[0]:  # ein fester Name („Akku Spitzen Modbus Merker“) ist in jeder Sprache derselbe
        if isinstance(quelle, dict) and "fest" in quelle:
            ohne = ohne.replace(quelle["fest"], " ")
    if treffer := DEUTSCHE_WOERTER.findall(ohne):
        if not set(treffer) <= set(daten.ausnahmen.get("deutsch_erlaubt", {}).get(sp, ())):
            return [("deutsch", " ".join(sorted(set(treffer))))]
    gleich = daten.ausnahmen.get("englisch_gleich", {})
    eigen = re.sub("|".join(map(re.escape, sorted(MARKEN + EINHEITEN, key=len, reverse=True))), " ", KLAMMER.sub(" ", en))
    if gleichen(neu) == gleichen(en) and WORT.search(eigen):
        erlaubt = {gleichen(x) for x in [*gleich.get("alle", ()), *gleich.get(sp, ())]}
        glossar = {gleichen(v[sp]) for v in daten.glossar.values() if sp in v}
        if gleichen(en) not in erlaubt | glossar and t.id not in gleich.get("texte", {}):
            return [("englisch", "gleich dem englischen Text; stimmt das, die id unter \"_englisch\" nennen")]
    return []


def vorgabe(t: Text, sp: str, b: Beschriftungen, stand: Mapping[str, Any]) -> str | None:
    """Wortlaut, der feststeht: gleiche Beschriftung an anderer Stelle oder genau ein Begriff des Glossars."""
    if not isinstance(t.de, str) or not isinstance(t.en, str):
        return None
    vor = b.daten.zitate.get("vorgaben", {}).get(t.id)
    if vor is not None:
        return _wie_englisch(b.wortlaut(vor, "(", sp, stand), t.en)
    if t.id not in b.daten.ausnahmen.get("glossar_frei", {}):
        for de, je in b.glossar.get(gleichen(t.de), ()):
            englisch = (je["en"], *b.daten.ausnahmen.get("glossar_auch_en", {}).get(de, ()))
            if sp in je and gleichen(t.en) in map(gleichen, englisch):
                return _wie_englisch(typografisch(je[sp]), t.en)
    return None


def _wie_englisch(wort: str | None, en: str) -> str | None:
    """Groß oder klein am Anfang und Leerzeichen am Rand wie im englischen Text."""
    if wort is None:
        return None
    vorn, erster, hinten = re.fullmatch(r"(\s*)(.).*?(\s*)", en, re.S).groups()
    if erster.isupper():
        wort = wort[:1].upper() + wort[1:]
    elif erster.islower() and not wort[:2].isupper():  # „BMS“ bleibt
        wort = wort[:1].lower() + wort[1:]
    return vorn + wort + hinten


def anfang(t: Text, sp: str, b: Beschriftungen, stand: Mapping[str, Any]) -> str | None:
    """Womit „Netz (Leistung)“ beginnen muss, weil es „Netz“ auch allein gibt; None = nichts oder noch nicht übersetzt."""
    name = b.q.nach_id.get(b.vorn.get(t.id, ""))
    if name is None:
        return None
    wort = vorgabe(name, sp, b, stand) or stand.get(name.id)
    return wort if isinstance(wort, str) else None


def typografisch(s: str) -> str:
    """Gerade Apostrophe des Glossars wie im Zieltext."""
    return s.replace("'", "’")


def mit_beispielen(t: Text, text: str, daten: Daten) -> str:
    """Text mit den Beispielwerten statt der Platzhalter."""
    return KLAMMER.sub(lambda m: str(beispiel(t, m.group(0).strip("{}").split(":")[0], daten) or "…"), text)


def beispiel(t: Text, name: str, daten: Daten) -> str | None:
    d = daten.beispiele
    for tabelle in (d.get("je_text", {}).get(t.id, {}), d.get("je_gruppe", {}).get(f"{t.schicht}:{t.gruppe}", {}),
                    d.get("platzhalter", {})):
        if name in tabelle:
            return tabelle[name]
    return None


def hoechstlaenge(t: Text, daten: Daten) -> int | None:
    fest = daten.beispiele.get("laengen", {})
    if t.id in fest:
        return fest[t.id]
    if t.id in daten.beispiele.get("eng", ()):
        lang = max(len(mit_beispielen(t, x, daten)) for v in (t.de, t.en) for x in alle_formen(v))
        return max(lang + 2, int(lang * 1.3))
    return None


def text_pruefen(t: Text, sp: str, neu: Any, b: Beschriftungen, stand: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Ein übersetzter Text gegen das Original → [(Fehlerart, Meldung)]"""
    if not isinstance(neu, (str, Mapping)) or isinstance(neu, Mapping) and not (
            neu and set(neu) <= FORMEN | {"zahl"} and all(isinstance(x, str) for x in neu.values())):
        return [("typ", type(neu).__name__)]
    if neu == "" == t.en:  # Englisch schreibt dort nichts („22 Uhr“ → „22“)
        return []
    if not all(x.strip() for x in alle_formen(neu)):
        return [("leer", "")]
    aus = _mehrzahl_pruefen(t, sp, neu, b.daten)
    fest = vorgabe(t, sp, b, stand)
    grenze = hoechstlaenge(t, b.daten) if fest is None else None  # ein fester Wortlaut wird nicht kürzer
    for form, text in ((k, v) for k, v in (neu.items() if isinstance(neu, Mapping) else [("other", neu)]) if k in FORMEN):
        teil = _bau_pruefen(t, sp, text, b.daten, form) + _schrift_pruefen(t, sp, text)
        teil += zitate_pruefen(b, t, sp, text, stand) + _sprache_pruefen(t, sp, text, b)
        lang = len(mit_beispielen(t, text, b.daten))
        if grenze and lang > grenze:
            teil.append(("laenge", f"{lang} Zeichen samt Beispielwerten, höchstens {grenze}"))
        aus += [(art, f"[{form}] {m}" if isinstance(neu, Mapping) else m) for art, m in teil]
    if fest is not None and ganz(neu) != fest:
        aus.append(("vorgabe", f"„{ganz(t.de)}“ heißt „{fest}“"))
    vorn = anfang(t, sp, b, stand)
    if vorn is not None and not ganz(neu).startswith(vorn):
        aus.append(("vorgabe", f"beginnt mit „{vorn}“ wie {b.vorn[t.id]}"))
    return list(dict.fromkeys(aus))


def behaelter(t: Text) -> str:
    """Worin ein Text steht: die Dialoge, die Python-Texte oder eine Karte."""
    return t.gruppe if t.schicht == "karte" else t.schicht


def stand_pruefen(s: Stand, q: Quellen, b: Beschriftungen, teile: Iterable[str],
                  unfertig: bool = False) -> list[tuple[str, str, str]]:
    """Eine Sprache prüfen → [(Fehlerart, Stelle, Meldung)]. Vollständig sein müssen Dialoge, Python-Texte und jede Karte
    für sich, sobald sie begonnen sind; steht die Sprache in PFLICHT, alle."""
    aus = [("json", s.sprache, m) for m in s.fehler]
    begonnen = {behaelter(t) for t in q.texte if t.id in s.texte}
    auswahl: dict[str, dict[str, str]] = {}
    for t in q.texte:
        if t.schicht not in teile or t.offen:
            continue
        neu = s.texte.get(t.id)
        if neu is None:
            if not unfertig and (behaelter(t) in begonnen or s.sprache in PFLICHT):
                aus.append(("fehlt", t.id, ""))
            continue
        aus += [(art, t.id, m) for art, m in text_pruefen(t, s.sprache, neu, b, s.texte)]
        if t.schicht == "dialog" and re.search(r"/(?:options|state)$", t.gruppe) and isinstance(neu, str):
            gleich = auswahl.setdefault(t.gruppe, {})
            if gleichen(neu) in gleich and gleichen(t.de) != gleichen(q.nach_id[gleich[gleichen(neu)]].de):
                aus.append(("doppelt", t.id, f"heißt wie {gleich[gleichen(neu)]}"))
            gleich.setdefault(gleichen(neu), t.id)
    aus += [("unbekannt", k, "") for k in s.texte if k.partition(":")[0] in teile and k not in q.nach_id]
    return aus


def dateien_pruefen(wurzel: Path, ziel: Path, s: Stand, q: Quellen, teile: Iterable[str],
                    neo3: Path | None = None) -> list[tuple[str, str, str]]:
    """Stehen die Dateien so da, wie das Werkzeug sie schreibt, und sind die Kopien gleich?"""
    karten = karten_bauen(ziel, s, q, neo3) if "karte" in teile else {}
    aus = [("form", datei.name, "neu schreiben: --eintragen " + s.sprache) for datei, soll in karten.items()
           if not datei.exists() or datei.read_text(encoding="utf-8") != soll]
    for name, soll in dateien_bauen(wurzel, s, q, teile).items():
        datei = ziel / name
        kopie = Path(name).stem in KOPIEN
        if not datei.exists() and not (kopie and s.texte):
            continue
        if not datei.exists() or datei.read_text(encoding="utf-8") != soll:
            aus.append(("kopie" if kopie else "form", name, "neu schreiben: --eintragen " + s.sprache))
    return aus


# ---- Arbeitslisten -------------------------------------------------------------------------------------------------------

DIALOG_KURZ = re.compile(r"(?:^|/)(?:title|name|submit)$|/(?:menu_options|data|options|state|sections)/[^/]+$")


def art_von(t: Text, daten: Daten) -> str:
    """„stück“ = Teil eines Satzes, „beschriftung“ = kurzer Name, Knopf, Auswahl; sonst „satz“."""
    if t.id in daten.beispiele.get("stuecke", {}):
        return "stück"
    de = ganz(t.de)
    if t.schicht == "dialog":
        kurz = DIALOG_KURZ.search(t.id.partition(":")[2]) and not t.id.startswith("dialog:issues/")
    else:
        kurz = len(de) <= 40 and (de[:1].isupper() or not de[:1].isalpha())
    return "beschriftung" if kurz and len(de) <= 90 and not re.search(r"[.!?:;]$|[.!?:;] ", de) else "satz"


def runde_von(t: Text, b: Beschriftungen) -> str:
    """A, wenn der Text für sich steht oder ein Satz ihn nennt; nennt er selbst eine Beschriftung, kommt er nach ihr."""
    nennt = any(b.wortlaut(quelle, z.inhalt, "fr", {}) is None for z, quelle in b.finden(t)[0] if quelle != "frei")
    return "A" if (art_von(t, b.daten) == "beschriftung" or t.id in b.genannt) and not nennt else "B"


def gruppen_bilden(q: Quellen, b: Beschriftungen, teile: Iterable[str]) -> list[list[Text]]:
    """Gleiche Texte nur einmal, auch über die Schichten hinweg: Der erste steht für alle. Was eine Vorgabe hat, füllt
    eintragen() selbst."""
    aus: dict[tuple[Any, ...], list[Text]] = {}
    for t in q.texte:
        if t.schicht in teile and not t.offen and t.id not in b.daten.zitate.get("vorgaben", {}):
            zahl = zahlwort(t, b.daten)
            k = (json.dumps([t.de, t.en, b.an_stelle.get(t.id)], sort_keys=True), art_von(t, b.daten), runde_von(t, b),
                 hoechstlaenge(t, b.daten), zahl and (zahl, t.schicht), t.id in b.daten.ausnahmen.get("glossar_frei", {}))
            aus.setdefault(k, []).append(t)
    return list(aus.values())


def begriffe(t: Text, sp: str, daten: Daten) -> dict[str, str]:
    """Begriffe des Glossars, die im deutschen Text vorkommen; der längste gewinnt."""
    text, aus = " ".join(alle_formen(t.de)), {}
    for de in sorted(daten.glossar, key=len, reverse=True):
        if len(de) > 3 and sp in daten.glossar[de] and re.search(rf"(?<!\w){re.escape(de)}(?!\w)", text):
            aus[de] = typografisch(daten.glossar[de][sp])
            text = re.sub(rf"(?<!\w){re.escape(de)}(?!\w)", " ", text)
    return aus


def eintrag(gruppe: list[Text], sp: str, b: Beschriftungen, stand: Mapping[str, Any]) -> dict[str, Any]:
    t, daten = gruppe[0], b.daten
    e: dict[str, Any] = {"id": t.id, "de": t.de, "en": t.en, "art": art_von(t, daten)}
    if (fest := vorgabe(t, sp, b, stand)) is not None:
        e["vorgabe"] = fest
    if t.id in b.vorn and "vorgabe" not in e:
        e["anfang"] = anfang(t, sp, b, stand) or f"wie {b.vorn[t.id]}"
    if e["art"] == "stück":
        e["beispielsatz"] = daten.beispiele["stuecke"][t.id]
    namen = list(dict.fromkeys(m.strip("{}").split(":")[0] for m in KLAMMER.findall(" ".join(alle_formen(t.de)))))
    if namen:
        e["platzhalter"] = {n: beispiel(t, n, daten) for n in namen}
    if "vorgabe" not in e and (grenze := hoechstlaenge(t, daten)):
        e["max"] = grenze
    if zahl := zahlwort(t, daten):
        e["mehrzahl"] = {"formen": list(formen_von(t.schicht, sp)), "nach": zahl}
    zitate = {name: b.wortlaut(quelle, z.inhalt, sp, stand) for name, z, quelle in b.benannt(t)
              if quelle != "frei" and not NUR_PLATZHALTER.fullmatch(z.inhalt) and WORT.search(z.inhalt)}
    if zitate:
        e["zitate"] = zitate
    if spaeter := {name: _kurz(quelle) for name, z, quelle in b.benannt(t) if zitate.get(name, "") is None
                   and any(runde_von(b.q.nach_id[x], b) == "B" for x in _kurz(quelle).split(", ") if x in b.q.nach_id)}:
        e["wie_in"] = spaeter  # steht in derselben Runde
    if isinstance(t.de, str) and isinstance(t.en, str) and (t.de, t.en) in b.aus_1x:
        karte, schluessel = b.aus_1x[(t.de, t.en)]
        if schon := b.q.karten_1x[karte].get(sp, {}).get(schluessel):
            e["aus_1x"] = schon
    if woerter := {k: v for k, v in begriffe(t, sp, daten).items() if k not in zitate and "vorgabe" not in e}:
        e["begriffe"] = woerter
    if hinweis := daten.beispiele.get("hinweise", {}).get(t.id):
        e["hinweis"] = hinweis
    if len(gruppe) > 1:
        e["auch"] = [x.id for x in gruppe[1:]]
    return e


def regeln(sp: str) -> list[str]:
    auf, zu = ANFUEHRUNG[sp]
    return [
        f"Zielsprache {NAMEN[sp]}; übersetzt wird aus dem Deutschen, Englisch steht zum Vergleich dabei.",
        f"Anführungszeichen {auf}…{zu}" + (" mit schmalem geschütztem Leerzeichen (U+202F) innen" if sp == "fr" else "")
        + ", Apostroph ’, nie ' oder \".",
        "„zitate“: links die deutsche Beschriftung, rechts der Wortlaut, der im Text stehen muss (Grundform, nicht"
        " gebeugt); steht rechts null, ist es der Wortlaut, den du dem Text unter „wie_in“ gibst."
        " Namen aus „begriffe“ dürfen auch dann Anführungszeichen haben, wenn das Deutsche keine hat.",
        "„vorgabe“: genau so übernehmen. „anfang“: Damit beginnt der Text. „begriffe“: diese Wörter verwenden, im Satz"
        " gebeugt. „aus_1x“: So heißt derselbe Text schon in einer Karte; nur mit gutem Grund anders.",
        "Platzhalter {…}, Zahlen, Links, `Code`, Marken, ** und Umbrüche bleiben; vor % steht ein Leerzeichen."
        " Tausender wie in deiner Sprache: 1.200, 1,200 oder 1\u202f200 (U+202F).",
        "„stück“ ist ein Teil von „beispielsatz“; Leerzeichen und Satzzeichen am Rand bleiben.",
        "„mehrzahl“: ein Objekt mit genau diesen Formen statt eines Texts; " + (
            "„one“ darf die Zahl weglassen." if sp in EINS_GENAU else
            "auch „one“ braucht die Zahl, es steht nicht nur für 1.") +
        " Bei python kommt \"zahl\": \"<nach>\" dazu, wenn dort nicht n steht.",
        "„max“: Zeichen samt Beispielwerten. „auch“: Dort steht derselbe Text und bekommt dieselbe Übersetzung; passt sie"
        " an einer dieser Stellen nicht (etwa im Geschlecht), gib deren id zusätzlich mit eigenem Text an.",
        "Antwort: {\"id\": Text oder Objekt}, jede id genau einmal. Ist eine Übersetzung wirklich gleich dem Englischen,"
        " dazu \"_englisch\": [ids].",
    ]


def liste_schreiben(sp: str, runden: Iterable[str], aus: Path, q: Quellen, b: Beschriftungen, stand: Stand,
                    teile: Iterable[str], je: int = 0, alles: bool = False, vorab: bool = False) -> list[str]:
    """Arbeitslisten schreiben → Zeilen für die Ausgabe. Fehlt für Runde B eine Beschriftung, ist das ein Fehler."""
    gruppen = [g for g in gruppen_bilden(q, b, teile) if alles or any(t.id not in stand.texte for t in g)]
    zeilen, offen = [], Counter()
    aus.mkdir(parents=True, exist_ok=True)
    for runde in runden:
        for schicht in SCHICHTEN:
            wahl = [eintrag(g, sp, b, stand.texte) for g in gruppen
                    if g[0].schicht == schicht and runde_von(g[0], b) == runde]
            for e in wahl:
                offen.update(k for k, v in e.get("zitate", {}).items() if v is None and k not in e.get("wie_in", {}))
            if not wahl:
                continue
            teile_je = [wahl[i:i + je] for i in range(0, len(wahl), je)] if je else [wahl]
            for i, stueck in enumerate(teile_je, 1):
                name = f"{sp}-{runde}-{schicht}" + (f"-{i:02d}" if len(teile_je) > 1 else "") + ".json"
                inhalt = {"sprache": sp, "runde": runde, "schicht": schicht, "regeln": regeln(sp), "texte": stueck}
                (aus / name).write_text(als_json(inhalt, 1), encoding="utf-8")
            w = [sum(len(WORT.findall(KLAMMER.sub(" ", ganz(e[k])))) for e in wahl) for k in ("de", "en")]
            zeilen.append(f"Runde {runde} {schicht}: {len(wahl)} Texte, {w[0]} Wörter deutsch, {w[1]} englisch")
    if offen and "B" in runden and not vorab:
        raise Fehler(f"Runde A fehlt noch: {len(offen)} Beschriftungen haben keine Übersetzung, z. B. "
                     f"{', '.join(k for k, _ in offen.most_common(5))}. Erst Runde A eintragen (oder --vorab: Dann stehen "
                     "sie als null da)")
    return zeilen


# ---- Eintragen -----------------------------------------------------------------------------------------------------------

@contextmanager
def _allein(ordner: Path) -> Iterator[None]:
    """Wer gleichzeitig einträgt, wartet: Alle Sprachen einer Karte und alle Teile einer Sprache stehen in einer Datei."""
    import fcntl  # gibt es unter Windows nicht; zum Lesen und Prüfen braucht es niemand
    griff = os.open(ordner, os.O_RDONLY)
    try:
        fcntl.flock(griff, fcntl.LOCK_EX)
        yield
    finally:
        os.close(griff)


def eintragen(sp: str, dateien: Iterable[Path], wurzel: Path, ziel: Path, q: Quellen, b: Beschriftungen,
              neo3: Path | None = None) -> tuple[int, list[str]]:
    """Übersetzungen prüfen und die guten in die Zieldateien schreiben → (Zahl der übernommenen Texte, Fehler). Nennt eine
    Datei unter "_englisch" ids, darf deren Übersetzung gleich dem Englischen sein; das merkt sich ausnahmen.json."""
    with _allein(ziel):
        return _eintragen(sp, dateien, wurzel, ziel, q, b, neo3)


def _eintragen(sp: str, dateien: Iterable[Path], wurzel: Path, ziel: Path, q: Quellen, b: Beschriftungen,
               neo3: Path | None) -> tuple[int, list[str]]:
    stand = stand_lesen(ziel, sp, q, neo3)
    if stand.fehler:
        raise Fehler("; ".join(stand.fehler))
    neu: dict[str, Any] = {}
    fehler: list[str] = []
    gleich: set[str] = set()
    for datei in dateien:
        d = lesen_json(datei)
        if not isinstance(d, dict) or not d:
            raise Fehler(f"{datei}: erwartet {{\"id\": \"Text\"}}")
        gleich |= {ganz(q.nach_id[k].en) for k in d.pop("_englisch", ()) if k in q.nach_id}
        for k, v in d.items():
            if k not in q.nach_id:
                fehler.append(f"{k}: {ARTEN['unbekannt']}")
            elif k in neu and neu[k] != v:
                fehler.append(f"{k}: steht mit zwei Übersetzungen in den Dateien")
            else:
                neu[k] = v
    for g in gruppen_bilden(q, b, SCHICHTEN):  # gleiche Texte: Die Übersetzung des ersten gilt für alle ohne eigene
        erster = next((t.id for t in g if t.id in neu), None)
        for t in g if erster else ():
            if erster == g[0].id or t.id not in stand.texte:  # kam nur eine Schicht, bleiben die anderen, wie sie sind
                neu.setdefault(t.id, neu[erster])
    if ohne := [k for k in neu if k.startswith(f"karte:{NEO3}:")] if neo3 is None else []:
        raise Fehler(f"{len(ohne)} Texte von Neo 3: dafür --neo3 PFAD zur i18n-Datei der Quelle angeben")
    if gleich:
        ausnahmen = wurzel / DATEN / "ausnahmen.json"  # frisch gelesen: Eine andere Sprache kann dazugekommen sein
        for a in (frisch := lesen_json(ausnahmen), b.daten.ausnahmen):
            je = a.setdefault("englisch_gleich", {})
            je[sp] = sorted(gleich.union(je.get(sp, ())))
        if ziel == wurzel:
            ausnahmen.write_text(als_json(frisch, 1), encoding="utf-8")
    gemeinsam = {**stand.texte, **neu}
    gut: dict[str, Any] = {}
    for k, v in neu.items():
        if funde := text_pruefen(q.nach_id[k], sp, v, b, gemeinsam):
            fehler += [f"{k}: {art} – {ARTEN[art]}" + (f" ({m})" if m else "") for art, m in funde]
        else:
            gut[k] = v
    for k in b.daten.zitate.get("vorgaben", {}):  # heißt wie ein anderer Text
        text = vorgabe(q.nach_id[k], sp, b, {**stand.texte, **gut}) if k in q.nach_id and k not in neu else None
        if text is not None and text != stand.texte.get(k) and (neo3 is not None or not k.startswith(f"karte:{NEO3}:")):
            gut[k] = text
    if gut:
        stand.texte = {k: v for k, v in {**stand.texte, **gut}.items() if k in q.nach_id}
        teile = {k.partition(":")[0] for k in gut}
        for name, inhalt in dateien_bauen(wurzel, stand, q, teile).items():
            (ziel / name).parent.mkdir(parents=True, exist_ok=True)
            (ziel / name).write_text(inhalt, encoding="utf-8")
        if "karte" in teile:
            for datei, inhalt in karten_bauen(ziel, stand, q, neo3).items():
                datei.parent.mkdir(parents=True, exist_ok=True)
                datei.write_text(inhalt, encoding="utf-8")
    return len(gut), fehler


# ---- Quellen prüfen: Zitate, Beispiele, Texte ohne Weg -------------------------------------------------------------------

def quellen_pruefen(q: Quellen, b: Beschriftungen) -> tuple[list[str], list[str]]:
    """→ (Fehler, Hinweise): Beschriftungen ohne Quelle, Platzhalter ohne Beispiel, Stücke ohne Satz, Texte ohne Weg, dazu
    Festlegungen, die zu nichts mehr passen."""
    daten, fehler, hinweise = b.daten, list(q.meldungen), []
    schichten = {t.schicht for t in q.texte}
    benutzt: set[str] = set()
    for t in q.texte:
        gut, unbekannt = b.finden(t)
        benutzt |= {z.inhalt for z, _ in gut} | {z.inhalt.strip().rstrip(":.").strip() for z, _ in gut}
        fehler += [f"{t.id[:90]}: Beschriftung ohne Quelle in zitate.json: „{z.inhalt}“ ({z.form})" for z in unbekannt]
        for z, quelle in gut:
            if quelle != "frei" and b.wortlaut(quelle, z.inhalt, "en", {}) is None and (
                    not isinstance(quelle, str) or quelle.partition(":")[0] in schichten | {"ha", "1x"}):
                fehler.append(f"{t.id[:90]}: Quelle von „{z.inhalt}“ gibt es nicht: {quelle}")
        if t.offen:
            continue
        if set(KLAMMER.findall(ganz(t.de))) != set(KLAMMER.findall(ganz(t.en))):
            fehler.append(f"{t.id[:90]}: Deutsch und Englisch haben andere Platzhalter")
        for n in {m.strip("{}").split(":")[0] for v in (t.de, t.en) for m in KLAMMER.findall(" ".join(alle_formen(v)))}:
            if beispiel(t, n, daten) is None:
                fehler.append(f"{t.id[:90]}: kein Beispielwert für {{{n}}} in beispiele.json")
        de = ganz(t.de)
        if t.schicht != "dialog" and (de[:1].isspace() or de[-1:].isspace() or re.match(r"[,;.:)]", de)) \
                and t.id not in daten.beispiele.get("stuecke", {}):
            fehler.append(f"{t.id[:90]}: Satzstück ohne Beispielsatz in beispiele.json")
    for k, quelle in daten.zitate.get("vorgaben", {}).items():
        wort = b.wortlaut(quelle, "(", "de", {}) if k in q.nach_id else None
        if wort is not None and gleichen(wort) not in gleichen(q.nach_id[k].de):
            fehler.append(f"{k[:90]}: heißt auf Deutsch anders als seine Vorgabe {_kurz(quelle)} in zitate.json")
    je_grund = daten.ausnahmen.get("ohne_weg", {}).values()
    bekannt = {(m, geruest(x)) for je in je_grund for m, liste in je.items() for x in liste}
    da = {(m, geruest(x)) for m, _, x, _ in q.ohne_weg}
    fehler += [f"{m}.py:{zeile}: Text ohne Weg zur Übersetzung ({wo}): {x[:120]!r}" for m, zeile, x, wo in q.ohne_weg
               if (m, geruest(x)) not in bekannt]
    if "python" in schichten:
        alt = {(m, x) for m, liste in daten.ausnahmen.get("noch_offen", {}).items() for x in liste}
        offen = {(t.ort.partition(".py:")[0], geruest(t.en)): t for t in q.texte if t.offen}
        fehler += [f"{t.ort}: steht in keiner Liste ({t.offen}), gehört in satz(): {t.en[:90]!r}"
                   for k, t in offen.items() if k not in alt]
        hinweise += [f"{t.ort}: steht noch in keiner Liste ({t.offen}): {t.en[:90]!r}"
                     for k, t in offen.items() if k in alt]
        hinweise += [f"ausnahmen.json, noch_offen: gibt es nicht mehr: {m}: {x[:90]!r}"
                     for m, x in sorted(alt - set(offen))]
        ohne = Counter(t.ort.partition(":")[0] for t in q.texte if not t.weg and not t.offen)
        hinweise += [f"{m}: {n} Texte stehen in der Liste, der Code gibt sie noch nicht über satz() oder texte() aus"
                     for m, n in sorted(ohne.items())]
        hinweise += [f"ausnahmen.json, ohne_weg: gibt es nicht mehr: {m}: {x[:90]!r}" for m, x in sorted(bekannt - da)]
    if schichten == set(SCHICHTEN):
        hinweise += [f"zitate.json: kommt nirgends vor: „{k}“" for k in b.quellen if k not in benutzt]
        orte = {"zitate.json": [*b.an_stelle, *daten.zitate.get("vorgaben", {})]}
        orte["beispiele.json"] = [k for n in ("je_text", "stuecke", "laengen", "eng", "mehrzahl", "hinweise")
                                  for k in daten.beispiele.get(n, ())]
        hinweise += [f"zitate.json, an_stelle: „{k}“ steht nicht in {i[:90]}" for i, je in b.an_stelle.items()
                     if i in q.nach_id for k in je if k not in " ".join(alle_formen(q.nach_id[i].de))]
        orte["ausnahmen.json"] = [k for n in ("deutsch", "zahlen", "glossar_frei", "zitat_de", "zitat_en")
                                  for k in daten.ausnahmen.get(n, ())]
        hinweise += [f"{d}: gibt es nicht mehr: {k[:90]}" for d, ids in orte.items() for k in ids if k not in q.nach_id]
    return fehler, hinweise


def zitate_im_original(q: Quellen, b: Beschriftungen) -> list[tuple[str, str, str]]:
    """Stellen, an denen der deutsche oder englische Text selbst eine Beschriftung anders nennt → [(Sprache, id, was)]"""
    return [(sp, t.id, m) for t in q.texte for sp, v in (("de", t.de), ("en", t.en)) for _, m in
            zitate_pruefen(b, t, sp, " ".join(v.values()) if isinstance(v, Mapping) else v, {})]


# ---- Aufruf --------------------------------------------------------------------------------------------------------------

def argumente(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Übersetzungen: Listen ausgeben, eintragen, prüfen")
    p.add_argument("--liste", metavar="SPRACHE", choices=NEUE, help="Arbeitslisten schreiben (nach --aus)")
    p.add_argument("--runde", choices=("A", "B"), help="A = kurze Beschriftungen, B = alles andere (sonst beide)")
    p.add_argument("--aus", type=Path, help="Ordner für die Listen")
    p.add_argument("--je", type=int, default=0, metavar="N", help="höchstens N Texte je Datei")
    p.add_argument("--alles", action="store_true", help="auch Texte, die schon übersetzt sind")
    p.add_argument("--vorab", action="store_true", help="Runde B auch ohne die Beschriftungen aus Runde A")
    p.add_argument("--eintragen", nargs="+", metavar=("SPRACHE", "DATEI"), help="Übersetzungen prüfen und eintragen")
    p.add_argument("--pruefen", nargs="?", const="", metavar="SPRACHE", help="alles prüfen (ohne Sprache: jede begonnene)")
    p.add_argument("--unfertig", action="store_true", help="beim Prüfen fehlende Texte nicht melden")
    p.add_argument("--hinweise", action="store_true", help="beim Prüfen auch zeigen, was noch umzustellen oder veraltet ist")
    p.add_argument("--teil", action="append", choices=SCHICHTEN, help="nur diese Schicht (mehrfach möglich)")
    p.add_argument("--neo3", type=Path, metavar="PFAD", help="pv-auswertung-neo3.i18n.json der Quelle (mit de und en)")
    p.add_argument("--wurzel", type=Path, default=WURZEL, help=argparse.SUPPRESS)
    p.add_argument("--ziel", type=Path, help=argparse.SUPPRESS)  # Zieldateien woanders, für Proben
    a = p.parse_args(argv)
    if (a.liste is not None) + (a.eintragen is not None) + (a.pruefen is not None) != 1:
        p.error("genau eines von --liste, --eintragen, --pruefen")
    if a.liste and not a.aus:
        p.error("--liste braucht --aus ORDNER")
    if a.eintragen and (len(a.eintragen) < 2 or a.eintragen[0] not in NEUE):
        p.error(f"--eintragen SPRACHE DATEI… mit einer von {' '.join(NEUE)}")
    if a.pruefen and a.pruefen not in NEUE:
        p.error(f"--pruefen mit einer von {' '.join(NEUE)}")
    return a


def main(argv: list[str] | None = None) -> int:
    a = argumente(argv)
    wurzel, ziel = a.wurzel.resolve(), (a.ziel or a.wurzel).resolve()
    teile = tuple(a.teil or SCHICHTEN)
    daten = daten_lesen(wurzel)
    lesbar = SCHICHTEN if shutil.which("node") or "karte" in teile else ("dialog", "python")
    q = quellen_lesen(wurzel, daten, lesbar, a.neo3)
    b = Beschriftungen(q, daten)
    if a.liste:
        stand = stand_lesen(ziel, a.liste, q, a.neo3)
        zeilen = liste_schreiben(a.liste, a.runde or "AB", a.aus, q, b, stand, teile, a.je, a.alles, a.vorab)
        print("\n".join(zeilen) or "nichts zu übersetzen")
        if a.neo3 is None and "karte" in teile and NEO3 in q.karten_drin:
            print("Neo 3 ist dabei; eingetragen wird es in seiner Quelle (--eintragen … --neo3 PFAD)")
        if offen := sum(bool(t.offen) for t in q.texte if t.schicht in teile):
            print(f"noch in keiner Liste: {offen} Texte im Code (--pruefen --hinweise zeigt sie)")
        return 0
    if a.eintragen:
        zahl, fehler = eintragen(a.eintragen[0], map(Path, a.eintragen[1:]), wurzel, ziel, q, b, a.neo3)
        print("\n".join([*fehler, f"{zahl} Texte eingetragen, {len(fehler)} Fehler"]))
        return 1 if fehler else 0
    fehler, hinweise = quellen_pruefen(q, b)
    print("\n".join([*fehler, *(hinweise if a.hinweise else ())]
                    + [f"Quellen: {len(fehler)} Fehler, {len(hinweise)} Hinweise"]))
    schlecht, alle = len(fehler), sum(not t.offen for t in q.texte)
    for sp in [a.pruefen] if a.pruefen else NEUE:
        stand = stand_lesen(ziel, sp, q, a.neo3)
        if not stand.texte and not stand.fehler and sp not in PFLICHT and not a.pruefen:
            continue
        funde = stand_pruefen(stand, q, b, teile, a.unfertig)
        funde += dateien_pruefen(wurzel, ziel, stand, q, teile, a.neo3)
        schlecht += len(funde)
        print("\n".join([f"{sp}: {art} – {ARTEN[art]}: {wo}" + (f" ({m})" if m else "") for art, wo, m in funde]
                        + [f"{sp}: {len(stand.texte)} von {alle} Texten, {len(funde)} Fehler"]))
    return 1 if schlecht else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fehler as err:
        sys.exit(f"Fehler: {err}")
