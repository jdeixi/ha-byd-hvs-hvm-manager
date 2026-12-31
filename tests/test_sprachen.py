"""Sprachen der Python-Texte (sprachen.py). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

- Abzug: ``texte_de_en.json`` hält jeden deutschen und englischen Text des Python-Codes fest, wie er vor dem Umbau auf
  zwölf Sprachen dastand. Der Umbau verschiebt Texte, er ändert keinen. Eine bewusste Änderung steht dort einzeln unter
  „bewusst“.
- Prüfsprache ⟦…⟧: durch alle Szenarien von dev/s1. Gleiche Schritte wie auf Englisch, jeder Text in Klammern, jede
  Logbuch-Zeile einer Automatik genau die englische.
- Wächter: außerhalb von sprachen.py entscheidet niemand selbst zwischen Deutsch und Englisch.
"""

from __future__ import annotations

import ast
from collections import Counter
import copy
from datetime import datetime, timedelta
import importlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

_HIER = Path(__file__).resolve().parent
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _HIER.parent / "custom_components" / "byd_hvs_manager")
sys.path[:0] = [str(_HIER), str(_HIER.parent / "dev" / "s1")]
import b2_welt as B  # noqa: E402
import test_preisladen_kern as PL  # noqa: E402 – seine Welt; nur als Modul, sonst liefen seine Tests hier noch einmal

S = B.kern_laden("sprachen")
ABZUG = _HIER / "texte_de_en.json"
NEUE = tuple(s for s in S.SPRACHEN if s not in ("de", "en"))


# ---- Texte aus dem Quelltext lesen ----------------------------------------------------------------------------------------
# Verglichen wird nur Modul + deutscher + englischer Text. Wo er steht (Tabelle, Paar, „… if de else …“, satz((…), …)) und
# wie eine Variable heißt, ist gleich. Ein f-String steht im Abzug als Gerüst: „{…}“ für jeden Platzhalter.

def _geruest(n):
    """Text eines Ausdrucks, Platzhalter von f-Strings und angehängte Variablen als „{…}“; None = kein Text."""
    if isinstance(n, ast.Constant):
        return n.value if isinstance(n.value, str) else None
    if isinstance(n, ast.JoinedStr):
        aus = ""
        for v in n.values:
            if isinstance(v, ast.Constant):
                aus += v.value
            else:
                art = "" if v.conversion == -1 else "!" + chr(v.conversion)
                aus += "{…" + art + (":" + _geruest(v.format_spec) if v.format_spec else "") + "}"
        return aus
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _geruest(n.left), _geruest(n.right)
        return None if a is None and b is None else (a or "{…}") + (b or "{…}")
    return None


def _ohne_namen(text):
    """„{preis:.1f}“ → „{…:.1f}“: So passt ein f-String auch, wenn er danach eine Vorlage für ``.format`` ist."""
    return re.sub(r"\{[^{}:!]*((?:![rsa])?(?::[^{}]*)?)\}", r"{…\1}", text)


def _blaetter(n, pfad=()):
    if isinstance(n, ast.Dict):
        for i, (k, v) in enumerate(zip(n.keys, n.values)):
            yield from _blaetter(v, (*pfad, (k and _geruest(k)) or i))
    elif isinstance(n, (ast.Tuple, ast.List)):
        for i, v in enumerate(n.elts):
            yield from _blaetter(v, (*pfad, i))
    else:
        yield pfad, _geruest(n)


def _fragt_sprache(n):
    """Hängt die Bedingung an der Sprache? („de“, ``sprache(…) == "de"``, ``self._de()`` …)"""
    for x in ast.walk(n):
        name = x.id if isinstance(x, ast.Name) else x.attr if isinstance(x, ast.Attribute) else None
        if name in ("de", "_de", "sprache") or (isinstance(x, ast.Constant) and x.value in ("de", "en")):
            return True
    return False


def _texte_lesen(quelle):
    """→ (sicher, möglich): Paare (deutsch, englisch), die nur Sprache sein können, und alle übrigen 2-Tupel aus Texten."""
    sicher, moeglich, in_satz, drin = [], [], set(), set()
    baum = ast.parse(quelle)
    for n in ast.walk(baum):
        if isinstance(n, ast.Dict):
            k = [x.value if isinstance(x, ast.Constant) else None for x in n.keys]
            if "de" in k and "en" in k:
                de, en = (dict(_blaetter(n.values[k.index(s)])) for s in ("de", "en"))
                if set(de) != set(en):
                    raise AssertionError(f"Zeile {n.lineno}: Deutsch und Englisch haben verschiedene Schlüssel")
                sicher += [(de[p], en[p]) for p in de if not str(de[p]).startswith("https://")]
                drin.update(id(x) for x in ast.walk(n))
        if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Tuple):
            if getattr(n.func, "attr", getattr(n.func, "id", "")) == "satz":
                in_satz.add(id(n.args[0]))
    for n in ast.walk(baum):
        paar = None
        if isinstance(n, ast.Tuple) and len(n.elts) == 2:
            paar = tuple(_geruest(x) for x in n.elts)
        elif isinstance(n, ast.IfExp) and _fragt_sprache(n.test):
            paar = _geruest(n.body), _geruest(n.orelse)
        if paar is None or None in paar or id(n) in drin or set(paar) == {"de", "en"}:
            continue
        (sicher if isinstance(n, ast.IfExp) or id(n) in in_satz else moeglich).append(paar)
    return sicher, moeglich


def _fehlt_und_neu(soll, quelle):
    """Was im Code nicht mehr steht und was dort neu ist. ``soll``: Paare aus dem Abzug."""
    sicher, moeglich = _texte_lesen(quelle)
    sicher, moeglich = Counter(sicher), Counter(moeglich)
    fehlt = []
    offen = []
    for p in map(tuple, soll):  # erst Zeichen für Zeichen …
        quelle_ = sicher if sicher[p] else moeglich
        if quelle_[p]:
            quelle_[p] -= 1
        else:
            offen.append(p)
    for p in offen:  # … dann die Gerüste gegen Vorlagen für .format
        treffer = next((c for zaehler in (sicher, moeglich) for c in zaehler if zaehler[c] and "{…" in "".join(p)
                        and tuple(map(_ohne_namen, c)) == p), None)
        if treffer is None:
            fehlt.append(p)
        else:
            (sicher if sicher[treffer] else moeglich)[treffer] -= 1
    return fehlt, list(sicher.elements())


def _abzug():
    daten = json.loads(ABZUG.read_text(encoding="utf-8"))
    soll = {m: [tuple(p) for p in paare] for m, paare in daten["texte"].items()}
    for b in daten["bewusst"]:
        liste = soll.setdefault(b["modul"], [])
        if b.get("alt"):
            liste.remove(tuple(b["alt"]))
        if b.get("neu"):
            liste.append(tuple(b["neu"]))
    return daten, soll


class AbzugTest(unittest.TestCase):
    def test_kein_text_hat_sich_geaendert(self):
        _, soll = _abzug()
        for datei in sorted(_ORDNER.glob("*.py")):
            with self.subTest(modul=datei.stem):
                fehlt, neu = _fehlt_und_neu(soll.pop(datei.stem, []), datei.read_text(encoding="utf-8"))
                self.assertEqual(fehlt, [], "steht im Abzug, aber nicht mehr im Code")
                self.assertEqual(neu, [], "steht im Code, aber nicht im Abzug")
        self.assertEqual({m for m, p in soll.items() if p}, set(), "Modul fehlt")

    def test_umfang(self):
        daten, _ = _abzug()
        self.assertEqual(daten["stand"], "676a432")
        self.assertEqual(sum(map(len, daten["texte"].values())), 875)
        for b in daten["bewusst"]:
            self.assertTrue(b["grund"] and (b.get("alt") or b.get("neu")), b)

    def test_umbau_passt_eine_aenderung_nicht(self):
        """Der Vergleich hält den Umbau aus (f-String → Vorlage, Paar → satz), aber keinen anderen Buchstaben."""
        vorher = 't = (f"noch {n} Minuten, {w:.0f} W" if de else f"{n} minutes left, {w:.0f} W")\nT = {"a": ("an", "on")}\n'
        soll = [("noch {…} Minuten, {…:.0f} W", "{…} minutes left, {…:.0f} W"), ("an", "on")]
        self.assertEqual(_fehlt_und_neu(soll, vorher), ([], []))
        nachher = ('t = satz(("noch {zeit} Minuten, {watt:.0f} W", "{zeit} minutes left, {watt:.0f} W"), __name__, sp)'
                   '.format(zeit=n, watt=w)\nu = satz(("an", "on"), __name__, sp)\n')
        self.assertEqual(_fehlt_und_neu(soll, nachher), ([], []))
        for alt, neu in (("Minuten", "Minute"), ("left", "Left"), (".0f} W\"), _", ".1f} W\"), _"), ('"on"', '"On"')):
            with self.subTest(neu=neu):
                self.assertEqual(nachher.count(alt), 1)
                fehlt, dazu = _fehlt_und_neu(soll, nachher.replace(alt, neu))
                self.assertEqual((len(fehlt), len(dazu)), (1, 1))



# ---- Prüfsprache ----------------------------------------------------------------------------------------------------------
PRUEF = "qps"
# „Spitzen kappen ohne Web-Zugang“ hat einen anders gebauten Prüfstand und darum einen eigenen Test (test_spitzen_modbus)
S1 = sorted(p.stem for p in Path(B.__file__).parent.glob("*_s1.py") if p.stem != "spitzen_modbus_s1")
KERNE = sorted(p.stem for p in _ORDNER.glob("*_kern.py"))
TABELLEN = ("aufraeumen", *KERNE)


def _alle(n):
    if not isinstance(n, (dict, tuple, list)):
        return [n]
    return [x for v in (n.values() if isinstance(n, dict) else n) for x in _alle(v)]


def _klammern(text):
    """„noch {n} min“ → „⟦noch ⟧{n}⟦ min⟧“: Eingesetztes steht außerhalb und fällt auf, wenn es nicht übersetzt ist."""
    return "".join(x if re.fullmatch(r"\{[^{}]*\}", x) else f"⟦{x}⟧" for x in re.split(r"(\{[^{}]*\})", text) if x)


def _katalog():
    """Sprachdatei der Prüfsprache: jeder englische Text aller Tabellen in Klammern, Muster für ``strftime`` wie sie sind."""
    aus = {}
    for modul in TABELLEN:
        for t in vars(B.kern_laden(modul)).values():
            if isinstance(t, dict) and set(t) == {"de", "en"}:
                for x in _alle(t["en"]):
                    if isinstance(x, str) and x and not re.search("%[a-zA-Z]", x):
                        aus.setdefault(modul, {})[x] = _klammern(x)
    return aus


def _ohne_klammern(o):
    """Ohne die Klammern und mit Punkt statt Komma in Zahlen (die Prüfsprache schreibt Komma wie die neuen Sprachen)."""
    return re.sub(r"(\d),(\d)", r"\1.\2", re.sub("[⟦⟧]", "", json.dumps(o, ensure_ascii=False, default=str)))


def _aussen(text):
    """Eingesetzte Werte mit Buchstaben (sie stehen außerhalb der Klammern), Zahlen als „#“."""
    return {re.sub(r"\d+", "#", x).strip() for x in re.split("⟦[^⟦⟧]*⟧", text) if re.search("[A-Za-z]", x)}


def _titel(o):
    if isinstance(o, dict):
        return [o["title"]] if "title" in o else [x for v in o.values() for x in _titel(v)]
    return [x for v in o for x in _titel(v)] if isinstance(o, (list, tuple)) else []


class PruefspracheTest(unittest.TestCase):
    """Eine dritte Sprache durch alle Abläufe – ohne eine Übersetzung zu brauchen."""

    # Eingesetzt wird nur, was nie übersetzt wird: Steuermodi, IDs, Namen und Einheiten aus Home Assistant. „Dec“ kommt aus
    # dem Muster „%d %b“, das jede Sprachdatei durch ihr eigenes ersetzt.
    ERLAUBT = {
        "halten_s1": {"# Dec #:#", "auto", "block_discharging", "charge_and_discharge_limit", "charge_from_grid", "pv_charge_limit",
                      "unavailable", "unknown", "input_boolean.akku_halten_sperre_eingriff", "W", "kW"},
        "lade_grenze_s1": {"auto", "pv_charge_limit"},
        "ladesperre_s1": {"auto", "block_charging", "none", "unavailable", "unknown", "input_boolean.akku_ladesperre_eingriff", "W", "kW", "MW"},
        "netzziel_s1": {"(# W)", "(-# W)"},  # der fremde Zielwert, wenn es einen gibt
        "steuerung_s1": {"auto", "block_charging", "block_discharging", "charge_from_grid", "discharge_to_grid", "unavailable",
                         "unknown", "Gast", "input_select.akku_modus", "input_number.akku_ladeleistung", "select.steuermodus"},
        # „3.512 V“: höchste Zelle aus dem Text-Merker, mit Einheit; dazu der Helfer, der fehlt oder zu kurz ist
        "vollladen_s1": {"#.# V", "input_text.akku_vollladen_merker"},
        "wochenbericht_s1": {"Kalibrierhilfe", "Ausgleich", "Entlade-Bremse", "Winter-Schonung", "Netzladen sanft",
                             "Lastspitzen", "Haus Akku Bremse", "Lade-Grenze", "input_select.akku_entlade_bremse",
                             "EUR", "ct"},
    }

    # Ihre Meldungen nennen Zahlen mit Nachkommastelle: in der dritten Sprache mit Komma. (Feste Stellen wie 3.123 V
    # behalten den Punkt, auch auf Deutsch.)
    MIT_KOMMA = ("reserve_s1", "wochenbericht_s1")

    def setUp(self):
        S._GELADEN[PRUEF] = _katalog()
        self.addCleanup(S._GELADEN.pop, PRUEF)

    def _spur(self, M, sz, sp):
        """→ (Spur wie im Prüfstand, alle Meldungen mit ihrer Fassung fürs Logbuch)"""
        W = getattr(M, "B", None) or M.W
        if M.__name__ == "steuerung_s1":
            aus = W.KernAusfuehrer(sprache=sp, **sz.get("ausfuehrer", {}))
        elif M.__name__ == "halten_s1":
            aus = W.KernAusfuehrer(sp)
        else:
            aus = W.KernAusfuehrer(M.fabrik, sp)
        self.meldungen = []
        return json.loads(json.dumps(M.spur(M.lauf(aus, sz)), ensure_ascii=False, default=str)), self.meldungen

    def _merken(self, *a, **kw):
        m = B.A.Meldung(*a, **kw)
        self.meldungen.append(m)
        return m

    def _szenarien(self, M):
        g = json.loads(M.GOLDEN.read_text(encoding="utf-8"))
        if M.__name__ == "steuerung_s1":
            return g["szenarien"]
        if M.__name__ == "halten_s1":
            return [dict(x, welt=M._dekodieren(x["welt"])) for x in M.szenarien(M._dekodieren(g["proben"]))]
        return M.szenarien()

    def test_alle_szenarien(self):
        for modul in KERNE:
            K = B.kern_laden(modul)
            if hasattr(K, "Meldung"):
                p = mock.patch.object(K, "Meldung", self._merken)
                p.start()
                self.addCleanup(p.stop)
        self.assertEqual(len(S1), 17)
        aussen, komma = {}, {}
        for name in S1:
            M = importlib.import_module(name)
            versatz = 1 if name == "halten_s1" else 0
            for sz in self._szenarien(M):
                with self.subTest(ablauf=name, szenario=sz["name"]):
                    en, m_en = self._spur(M, sz, "en")
                    de, m_de = self._spur(M, sz, "de")
                    qps, m_qps = self._spur(M, sz, PRUEF)
                    self.assertEqual(_ohne_klammern(qps), _ohne_klammern(en))
                    for a, b in zip(en["spur"], qps["spur"]):
                        if a[1] == "logbuch":
                            self.assertEqual(b, a, "Logbuch-Zeile nicht englisch")
                        elif a[1] == "meldung":
                            for text in (*b[3 + versatz:5 + versatz], *_titel(b[5 + versatz:])):
                                self.assertIn("⟦", text)
                                aussen.setdefault(name, set()).update(_aussen(text))
                                if name in self.MIT_KOMMA:
                                    ohne = re.sub("[⟦⟧]", "", text)
                                    self.assertNotRegex(ohne, r"\d\.\d")
                                    komma[name] = komma.get(name, 0) + len(re.findall(r"\d,\d", ohne))
                    # fürs Logbuch („Nur beobachten – würde melden: …“) Deutsch oder Englisch, nie die dritte Sprache
                    self.assertEqual([m.log for m in m_qps], [(m.titel, m.text) for m in m_en])
                    self.assertEqual([m.log for m in m_de], [(m.titel, m.text) for m in m_de])
        self.assertEqual({k: v for k, v in aussen.items() if v}, self.ERLAUBT)
        self.assertTrue(all(komma.get(name) for name in self.MIT_KOMMA), komma)

    def test_spitzen_modbus(self):
        """Dasselbe für „Spitzen kappen ohne Web-Zugang“: eigener Prüfstand, die Zufallsabläufe nur auf Deutsch."""
        M = importlib.import_module("spitzen_modbus_s1")
        kern, spuren, meldungen = M.SW.SM, {}, {}
        self.assertIs(kern, B.kern_laden("spitzen_modbus_kern"))
        with mock.patch.object(kern, "Meldung", self._merken), mock.patch.dict(os.environ, {"S1_PROZESSE": "1"}):
            for sp in ("en", PRUEF):
                self.meldungen = []
                erg = M.durchlauf("kern", sp)
                self.assertEqual([n for n, (ok, _m, _s) in erg.items() if not ok], [], sp)
                spuren[sp], meldungen[sp] = {n: s for n, (_ok, _m, s) in erg.items()}, self.meldungen
        self.assertGreater(len(spuren["en"]), 300)
        self.assertEqual(_ohne_klammern(spuren[PRUEF]), _ohne_klammern(spuren["en"]))
        aussen, zahl = set(), 0
        for name, welten in spuren[PRUEF].items():
            for w, w_en in zip(welten, spuren["en"][name], strict=True):
                self.assertEqual(w["logbuch"], w_en["logbuch"], f"{name}: Logbuch-Zeile nicht englisch")
                for _zeit, *texte in w["meldungen"]:
                    zahl += 1
                    for text in texte:
                        self.assertIn("⟦", text)
                        aussen |= _aussen(text)
        self.assertGreater(zahl, 20)
        self.assertEqual(aussen, {"auto", "block_discharging", "discharge_limit", "# W", "input_text.merker"})
        self.assertEqual([m.log for m in meldungen[PRUEF]], [(m.titel, m.text) for m in meldungen["en"]])

    def _nur(self, qps, en, werte):
        """Gleich wie Englisch, und außerhalb der Klammern steht nur, was in ``werte`` steht."""
        self.assertIn("⟦", qps)
        self.assertEqual(_ohne_klammern(qps), _ohne_klammern(en))
        self.assertEqual(_aussen(qps) - set(werte), set(), qps)

    def test_netzladen_nach_strompreis(self):
        """Ohne Vorbild in 1.x und nicht in dev/s1: alles steht im Logbuch, also Englisch."""
        faelle = ({}, {"beobachten": True}, {"prognose_max": 3}, {"abstand": 90}, {"preis_max": 0.05}, {"stunden": 9})
        for kw in faelle:
            logs = []
            for sp in ("en", PRUEF):
                w = PL.Welt(PL.ort(2026, 12, 14, 22, 0, 50))
                PL.standard(w)
                PL.bis_ende(PL.kern(sprache=sp, **kw), w, w.now + timedelta(hours=6, minutes=30))
                logs.append(w.log)
            with self.subTest(**kw):
                self.assertTrue(logs[0])
                self.assertEqual(logs[1], logs[0])

    def test_warnungen(self):
        K = B.kern_laden("warnungen_kern")
        werte = dict(zelle="3", tief="2.9", spreizung="120", abweichung="-80", soc="12", fehler="4", fehler_text="Text")
        for grund in (K.TIEF, K.SPREIZUNG, K.FEHLER):
            for qps, en in zip(K.zell_meldung(grund, PRUEF, **werte), K.zell_meldung(grund, "en", **werte)):
                self._nur(qps, en, {"Text"})
        for richtung, wort in (("geladen", "charged"), ("entnommen", "discharged"), ("entladen", "discharged"),
                               (None, "discharged")):
            q = K.FruehQuellen(
                modul_zustand="-160", modul={"modul": 1, "turm": 1, "letzter_tag": "2026-12-01", "aenderung_mv": -45.5,
                                             "vergleich_mv": -110, "module_mv": [[-160], [-10]]},
                sprung={"mittel_letzte_5": 12.4, "zeit": "2026-12-05T06:10:00", "soc_vorher": 9, "ziel": 1},
                kapazitaet_zustand="8.9", kapazitaet={"anteil_nenn_prozent": 66, "gemessen_am": "2026-12-04",
                                                      "nenn_kwh": 13.8, "richtung": richtung, "geladen_kwh": 0})
            de, en, qps = (K.frueh_befunde(q, K.FruehEinstellungen(), datetime(2026, 12, 9, 9), sp)
                           for sp in ("de", "en", PRUEF))
            self.assertEqual((len(de), len(en), len(qps)), (4, 4, 4))
            self.assertIn(f"({richtung} am 2026-12-04;", de[3])
            self.assertIn(f"({wort} on 2026-12-04;", en[3])
            for a, b in zip(qps, en):
                self._nur(a, b, ())
            for a, b in zip(K.frueh_meldung(qps, "/akku", PRUEF), K.frueh_meldung(en, "/akku", "en")):
                self._nur(a, b, {"– /akku"})

    def test_zuruecksetzen(self):
        K = B.kern_laden("zuruecksetzen_kern")
        self.assertGreater(len(K.NAMEN["en"]), 15)
        for k in K.NAMEN["en"]:  # auch Akku-Modus und Stufe sind übersetzt: außerhalb der Klammern steht kein deutscher Wert
            self._nur(K.name(k, PRUEF, "Entladen"), K.name(k, "en", "Entladen"), set())
        for keys in ([], list(K.NAMEN["en"])):
            self._nur(K.liste(keys, PRUEF, "Entladen"), K.liste(keys, "en", "Entladen"), {","})
        for w in K.WERTE["en"]:
            self._nur(K.wert(w, PRUEF), K.wert(w, "en"), set())

    def test_aufraeumen(self):
        A = B.kern_laden("aufraeumen")
        alte = [A.Alte("automation.a", "Alt", z, bp, ein, ("number.x",) if ein == A.FREMD else ())
                for z in ("on", "off", "unavailable") for bp in (True, False) for ein in A.EINGABEN]
        funktionen = [A.Funktion(art, stufe, tuple(alte), doppelt) for art in A.TITEL["en"]
                      for stufe in ("aus", "beobachten", "aktiv") for doppelt in (False, True)]
        funktionen += [A.Funktion("zeitplan", "aus", None)]
        dateien = [A.Datei("x/a.yaml", 0), A.Datei("x/b.yaml", 3)]
        alles = ""
        for f, karten in ((funktionen, ("1.74.0", "9:00")), ([], None)):
            en, qps = (A.text(f, dateien, sp, karten, "1.53.0") for sp in ("en", PRUEF))
            self._nur(qps, en, {"Alt", "automation.a", "`number.x`", "x/a.yaml", "x/b.yaml"})
            alles += qps
        for x in _alle([A.TITEL["en"], A.DIALOG["en"], A.TEXTE["en"]]):
            for stueck in re.findall("⟦[^⟦⟧]*⟧", _klammern(x)):
                self.assertIn(stueck, alles)


# ---- sprachen.py ----------------------------------------------------------------------------------------------------------
class SprachenTest(unittest.TestCase):
    TABELLE = {"de": {"a": "Hallo", "b": {"c": "noch {n} Tage", "d": ("eins", "zwei")}, "z": 3},
               "en": {"a": "Hello", "b": {"c": "{n} days left", "d": ("one", "two")}, "z": 3}}

    def setUp(self):
        p = mock.patch.dict(S._GELADEN, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def _dateien(self, **dateien):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        for name, inhalt in dateien.items():
            (Path(ordner.name) / f"{name}.json").write_text(
                inhalt if isinstance(inhalt, str) else json.dumps(inhalt, ensure_ascii=False), encoding="utf-8")
        p = mock.patch.object(S, "ORDNER", Path(ordner.name))
        p.start()
        self.addCleanup(p.stop)

    def test_basis(self):
        for code, soll in (("de", "de"), ("de_AT", "de"), ("DE-ch", "de"), ("en-GB", "en"), ("pt-BR", "pt"),
                           ("es-419", "es"), ("sl", "sl"), ("sv", "en"), ("", "en"), (None, "en"), ("deutsch", "en")):
            self.assertEqual(S.basis(code), soll, code)

    def test_ohne_datei_englisch(self):
        self._dateien()
        for code in NEUE:
            with self.assertNoLogs("fbm.sprachen", "WARNING") if hasattr(self, "assertNoLogs") else mock.MagicMock():
                self.assertEqual(S.laden(code), "en")
            self.assertIs(S.texte(self.TABELLE, "fbm.x", code), self.TABELLE["en"])
            self.assertEqual((S.satz(("ja", "yes"), "fbm.x", code), S.komma(code), S.logsprache(code)), ("yes", False, "en"))

    def test_de_en_sind_das_objekt_aus_dem_code(self):
        for code, sp in (("de", "de"), ("de-AT", "de"), ("en", "en"), ("sv", "en")):
            self.assertEqual(S.laden(code), sp)
            self.assertIs(S.texte(self.TABELLE, "fbm.x", code), self.TABELLE[sp])
        self.assertEqual(S._GELADEN, {})  # dafür liest niemand eine Datei

    def test_uebersetzt_je_modul_auch_verschachtelt(self):
        self._dateien(it={"x": {"Hello": "Ciao", "one": "uno"}, "y": {"Hello": "Salve", "yes": "sì"}})
        self.assertEqual(S.laden("it-IT"), "it")
        t = S.texte(self.TABELLE, "custom_components.byd_hvs_manager.x", "it")
        self.assertEqual(t, {"a": "Ciao", "b": {"c": "{n} days left", "d": ("uno", "two")}, "z": 3})  # Fehlendes: Englisch
        self.assertEqual(S.texte(self.TABELLE, "fbm.y", "it")["a"], "Salve")
        self.assertEqual(S.texte(self.TABELLE, "fbm.nirgends", "it"), self.TABELLE["en"])
        self.assertEqual(self.TABELLE["en"]["a"], "Hello")  # die Tabelle im Code bleibt, wie sie ist
        self.assertEqual(S.satz(("ja", "yes"), "fbm.y", "it"), "sì")
        # __init__.py heißt zur Laufzeit wie das Paket, in der Sprachdatei wie die Datei
        S._GELADEN["it"]["__init__"] = {"yes": "sì!"}
        self.assertEqual(S.satz(("ja", "yes"), "fbm", "it"), "sì!")
        self.assertEqual(S.satz((("ja", 1), ("yes", 1)), "fbm.y", "it"), ("sì", 1))
        self.assertEqual((S.satz(("ja", "yes"), "fbm.y", True), S.satz(("ja", "yes"), "fbm.y", False)), ("ja", "yes"))

    def test_kaputte_datei(self):
        self._dateien(fr="{", pl="[1]", cs={"x": ["kein", "Modul"], "y": {"yes": "", "no": 5}})
        for code in ("fr", "pl"):
            with self.assertLogs("fbm.sprachen", "WARNING"):
                self.assertEqual(S.laden(code), "en")
        self.assertEqual(S.laden("cs"), "cs")
        self.assertEqual(S.texte(self.TABELLE, "fbm.x", "cs"), self.TABELLE["en"])
        self.assertEqual([S.satz(("d", en), "fbm.y", "cs") for en in ("yes", "no")], ["yes", "no"])  # leer, kein Text

    def test_vorlage_passt_nicht(self):
        """Ein falscher Platzhalter in einer Übersetzung bricht keinen Ablauf ab: Es kommt der englische Satz."""
        self._dateien(it={"x": {"{n} days left": "x", "a {n:.1f} b": "x"}})
        S.laden("it")
        for kaputt in ("ancora {giorni}", "ancora {}", "ancora {n", "ancora {n:q}", "ancora {n.x}", "ancora {n[0]}"):
            S._GELADEN["it"]["x"]["{n} days left"] = kaputt
            self.assertEqual(S.satz(("", "{n} days left"), "fbm.x", "it").format(n=3), "3 days left", kaputt)
        S._GELADEN["it"]["x"]["{n} days left"] = "ancora {n}"
        self.assertEqual(S.satz(("", "{n} days left"), "fbm.x", "it").format(n=3), "ancora 3")

    def test_uebersetzung_ist_ein_text(self):
        t = S.Uebersetzung("modo {modo}", "mode {modo}")
        self.assertEqual((t, t + "!", t.replace("modo", "x", 1), f"{t}"),
                         ("modo {modo}", "modo {modo}!", "x {modo}", str(t)))
        self.assertEqual(json.dumps(t), '"modo {modo}"')
        m = S.Mehrzahl("it", {"one": "{n} giorno", "other": "{n} giorni"}, "{n} days")
        for x in (copy.copy(t), copy.deepcopy(t)):
            self.assertEqual((x, x.en), (t, t.en))
        self.assertEqual(copy.deepcopy(m).format(n=1), "1 giorno")

    def test_mehrzahl(self):
        self._dateien(pl={"x": {"{n} days left": {"one": "{n} dzień", "few": "{n} dni", "many": "{n} dni!"},
                                "{zahl_h} h": {"zahl": "zahl_h", "one": "eine", "other": "{zahl_h} viele"}}})
        S.laden("pl")
        t = S.satz(("", "{n} days left"), "fbm.x", "pl")
        self.assertEqual([t.format(n=n) for n in (1, 3, 5, 22)], ["1 dzień", "3 dni", "5 dni!", "22 dni"])
        self.assertEqual(t.format(n=1.5), "1.5 dni!")  # „other“ fehlt: die allgemeine Form
        u = S.satz(("", "{zahl_h} h"), "fbm.x", "pl")
        self.assertEqual([u.format(zahl_h=n) for n in (1, 2)], ["eine", "2 viele"])

    def test_form(self):
        soll = {  # wie Intl.PluralRules für ganze Zahlen
            "it": "one:1 other:0,2,5,11,21,101", "es": "one:1 other:0,2,21", "nl": "one:1 other:0,2,21",
            "fr": "one:0,1 other:2,21", "pt": "one:0,1 other:2,21",
            "cs": "one:1 few:2,3,4 other:0,5,12,21,22,101", "sk": "one:1 few:2,3,4 other:0,5,12,21,22,101",
            "pl": "one:1 few:2,3,4,22,34,102 many:0,5,11,12,14,21,25,101,112",
            "sl": "one:1,101,201 two:2,102 few:3,4,103 other:0,5,11,12,21,22",
            "hr": "one:1,21,101 few:2,3,4,22,34,102 other:0,5,11,12,14,25,111,112"}
        self.assertEqual(set(soll), set(NEUE))
        for sp, zeile in soll.items():
            for teil in zeile.split():
                art, zahlen = teil.split(":")
                for n in zahlen.split(","):
                    self.assertEqual((S.form(sp, int(n)), S.form(sp, n), S.form(sp, float(n))), (art,) * 3, f"{sp} {n}")
        self.assertEqual([S.form("pl", x) for x in (None, "–", float("nan"), 1.5)], ["other"] * 4)

    def test_komma(self):
        self._dateien(**{s: {} for s in NEUE})
        for code in ("it", "es", "es-419", "pt-BR", "pl"):
            S.laden(code)
        for code, soll in (("de", True), ("de-AT", True), ("en", False), ("it", True), ("es", True), ("es-419", False),
                           ("es_419", False), ("pt-BR", True), ("sv", False), (None, False)):
            self.assertEqual((S.komma(code), S.komma(S.sprache(code))), (soll, soll), code)  # auch zweimal hintereinander
        self.assertFalse(S.komma("fr"))  # nicht geladen: englischer Text, also auch Punkt
        self.assertEqual((S.sprache("es-419"), S.sprache("es-MX")), ("es-419", "es"))

    def test_lateinamerika(self):
        """„es-419“ nimmt die spanischen Texte, schreibt Zahlen aber mit Punkt."""
        self._dateien(es={"y": {"yes": "sí", "{n} days": {"one": "{n} día", "other": "{n} días"}}})
        S.laden("es-419")
        self.assertEqual((S.satz(("ja", "yes"), "fbm.y", "es-419"), S.komma("es-419")), ("sí", False))
        self.assertEqual(S.satz(("{n} Tage", "{n} days"), "fbm.y", "es-419").format(n=1), "1 día")

    def test_die_treiber_holen_dieselbe(self):
        self.assertIs(B.A.sprache, S.sprache)

    def test_logsprache(self):
        self._dateien(it={})
        S.laden("it")
        self.assertEqual([S.logsprache(c) for c in ("de", "de-AT", "en", "it", "sv", None)], ["de"] * 2 + ["en"] * 4)


# ---- Wächter --------------------------------------------------------------------------------------------------------------
def _de_en(n):
    if isinstance(n, (ast.Tuple, ast.Set, ast.List)):
        return bool(n.elts) and all(map(_de_en, n.elts))
    return isinstance(n, ast.Constant) and n.value in ("de", "en")


def _name(n):
    return getattr(n, "attr", getattr(n, "id", ""))


def _heisst_deutsch(n):
    return _name(n) in ("de", "_de", "deutsch")


def _eigene_sprachwahl(quelle):
    """Stellen, die selbst zwischen Deutsch und Englisch wählen oder die Logbuch-Zeile in der ganzen Sprache holen:
    [(Funktion, Zeile, was)]."""
    aus = []

    def gehe(n, funktion):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funktion = n.name
        was = None
        if isinstance(n, ast.Compare) and any(map(_de_en, (n.left, *n.comparators))):
            was = "Vergleich mit „de“/„en“"
        elif isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "startswith" and n.args and _de_en(n.args[0]):
            was = "startswith(„de“)"
        elif isinstance(n, (ast.IfExp, ast.If)) and any(map(_heisst_deutsch, ast.walk(n.test))):
            was = "„… if de else …“"
        elif isinstance(n, ast.Attribute) and n.attr == "t" and _name(n.value) == "kern":
            was = "kern.t statt kern.tl fürs Logbuch"
        if was:
            aus.append((funktion, n.lineno, was))
        for kind in ast.iter_child_nodes(n):
            gehe(kind, funktion)

    gehe(ast.parse(quelle), "")
    return aus


def _falsches_modul(quelle):
    """``texte``/``satz`` mit einer Tabelle aus einem anderen Modul, aber ``__name__`` (oder umgekehrt): Die Übersetzung
    steht unter dem Modul der Tabelle, sonst bliebe der Text still englisch. [Zeile]"""
    baum = ast.parse(quelle)
    fremd = {a.asname or a.name for n in ast.walk(baum) if isinstance(n, ast.ImportFrom) and n.level for a in n.names}
    aus = []
    for n in ast.walk(baum):
        if isinstance(n, ast.Call) and _name(n.func) in ("texte", "satz") and len(n.args) == 3:
            wurzel = n.args[0]
            while isinstance(wurzel, (ast.Attribute, ast.Subscript, ast.Call)):
                wurzel = wurzel.func if isinstance(wurzel, ast.Call) else wurzel.value
            name = getattr(wurzel, "id", "")
            if name != "self" and ast.unparse(n.args[1]) != (f"{name}.__name__" if name in fremd else "__name__"):
                aus.append(n.lineno)
    return aus


class ZitatTest(unittest.TestCase):
    def test_anfuehrungszeichen(self):
        """Namen von Schritten stehen in den Anführungszeichen der Sprache, in der sie kommen."""
        with mock.patch.dict(S._GELADEN, {sp: {} for sp in NEUE}, clear=True):
            ist = {sp: S.zitat("x", sp) for sp in (*S.SPRACHEN, "de-AT", "pt-BR", "es-419", "sv", None)}
        self.assertEqual(ist, {
            "de": "„x“", "en": "“x”", "it": "«x»", "fr": "«\u202fx\u202f»", "es": "«x»", "pt": "«x»", "cs": "„x“", "pl": "„x”",
            "sl": "„x“", "hr": "„x”", "sk": "„x“", "nl": "“x”", "de-AT": "„x“", "pt-BR": "«x»", "es-419": "«x»",
            "sv": "“x”", None: "“x”"})
        with mock.patch.dict(S._GELADEN, clear=True):  # Datei fehlt: Text und Zeichen englisch
            self.assertEqual([S.zitat("x", sp) for sp in ("fr", "pl", "de")], ["“x”", "“x”", "„x“"])


class WaechterTest(unittest.TestCase):
    # Einzeln erlaubt: Links führen bei Deutsch zur deutschen, sonst zur englischen Anleitung; neue Entitäten bekommen
    # außer auf einem deutschen System die ID aus dem englischen Namen.
    ERLAUBT = {("pruefung", "links"), ("entity", "suggested_object_id")}

    def test_niemand_waehlt_selbst(self):
        for datei in sorted(_ORDNER.glob("*.py")):
            if datei.stem == "sprachen":
                continue
            with self.subTest(modul=datei.stem):
                stellen = [x for x in _eigene_sprachwahl(datei.read_text(encoding="utf-8"))
                           if (datei.stem, x[0]) not in self.ERLAUBT]
                self.assertEqual(stellen, [])

    def test_waechter_findet(self):
        for quelle in ('x = "de" if s == "de" else "en"', 'x = s.lower().startswith("de")', 'x = T[0 if de else 1]',
                       'x = f"noch {n}" if self._de() else f"{n} left"', 'if de:\n    x = "ja"', 'x = s in ("de", "en")',
                       'x = self.kern.t["log"]'):
            self.assertTrue(_eigene_sprachwahl(quelle), quelle)
        for quelle in ('x = texte(T, __name__, sprache(c))["a"]', 'x = {"de": "ja", "en": "yes"}', 'x = self.kern.tl["log"]',
                       'x = "a" if modus == "auto" else "b"'):
            self.assertEqual(_eigene_sprachwahl(quelle), [], quelle)

    def test_uebersetzung_unter_dem_modul_der_tabelle(self):
        for datei in sorted(_ORDNER.glob("*.py")):
            with self.subTest(modul=datei.stem):
                self.assertEqual(_falsches_modul(datei.read_text(encoding="utf-8")), [])
        kopf = "from . import x_kern as X\nfrom .y import T\n"
        for zeile, soll in (("texte(X.TEXTE, X.__name__, s)", []), ("texte(X.TEXTE, __name__, s)", [3]),
                            ("satz(T[c], __name__, s)", [3]), ("satz(('ja', 'yes'), __name__, s)", []),
                            ("satz(EIGENE[c], __name__, s)", []), ("texte(EIGENE, X.__name__, s)", [3])):
            self.assertEqual(_falsches_modul(kopf + zeile), soll, zeile)

    def test_kerne(self):
        """Jede Meldung bringt ihre Fassung fürs Logbuch mit; ein Ablauf ohne Meldung braucht die ganze Sprache nicht."""
        meldungen = 0
        for datei in sorted(_ORDNER.glob("*_kern.py")):
            baum = ast.parse(datei.read_text(encoding="utf-8"))
            rufe = [n for n in ast.walk(baum) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "Meldung"]
            meldungen += len(rufe)
            with self.subTest(modul=datei.stem):
                for n in rufe:
                    self.assertTrue(len(n.args) == 6 or "log" in [k.arg for k in n.keywords], f"Zeile {n.lineno}: ohne log=")
                if not rufe and any(isinstance(n, ast.Attribute) and n.attr == "tl" for n in ast.walk(baum)):
                    gelesen = [n.lineno for n in ast.walk(baum) if isinstance(n, ast.Attribute) and n.attr == "t"
                               and isinstance(n.ctx, ast.Load) and getattr(n.value, "id", "") == "self"]
                    self.assertEqual(gelesen, [], "self.t in einem Ablauf ohne Meldung")
        self.assertGreater(meldungen, 8)


if __name__ == "__main__":
    unittest.main()
