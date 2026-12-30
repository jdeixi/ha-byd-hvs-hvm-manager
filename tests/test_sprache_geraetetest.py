"""Sprache der Gerätetests von Kostal und SMA: Beide Teile laufen auf Deutsch, auf Englisch und in der Prüfsprache ⟦…⟧ gegen
die Nachbauten in ``dev/nachbau``, auf der Uhr, die springt (``ablauf_teil2``). Geschrieben, gemessen und gespeichert wird
jedes Mal dasselbe. Übersetzt ist alles, was jemand liest: Logbuch, Attribute, Fehler der Knöpfe und Dialoge. Protokoll und
Diagnose bleiben Deutsch oder Englisch, und gespeichert wird nie ein übersetzter Text.

    python3 -m unittest discover -s tests -p "test_sprache_geraetetest.py" -v
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache, partial
import importlib
import importlib.abc
import importlib.machinery
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest import mock

import ablauf_teil2 as A2
from ablauf_teil2 import GK, GS, K2, KG, S2, SG, TE, gemerkt, knopf, nur_neu, weg
import test_kostal_teil2_ablauf as KA
import test_sma_teil2_ablauf as SA
import test_sprachen as TS  # die Klammern der Prüfsprache
import test_uebersetzungen as TU  # das Werkzeug: Übersetzt wird nur, was in dessen Liste steht

PRUEF = TS.PRUEF
SPRACHEN = ("de", "en", PRUEF)
ABLAEUFE = ("geraetetest", "geraetetest_sma", "geraetetest_teil2")  # ihre Texte kommen nur im Ablauf selbst vor
KERNE = {"kostal_geraetetest": KG, "kostal_teil2": K2, "sma_geraetetest": SG, "sma_teil2": S2}
TECHNIK = {"W", "s", "Modbus", "RuntimeError"}  # Wörter, die in jeder Sprache gleich bleiben


# ---- Dialog und Knopf mit nachgestelltem Home Assistant --------------------------------------------------------------


class _Beliebig(type):
    def __getattr__(cls, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return cls


class _Platzhalter(Exception, metaclass=_Beliebig):
    """Steht für alles, was Dialog und Knöpfe von Home Assistant und voluptuous nur zum Laden brauchen."""

    def __init__(self, *_a: Any, **kw: Any) -> None:
        self.angaben = kw

    def __init_subclass__(cls, **_kw: Any) -> None:
        pass

    def __class_getitem__(cls, _x: Any) -> Any:
        return cls

    def __call__(self, f: Any = None, *_a: Any, **_kw: Any) -> Any:
        return f


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name: str, _pfad: Any = None, _ziel: Any = None) -> Any:
        return importlib.machinery.ModuleSpec(name, self, is_package=True) if name.partition(".")[0] in (
            "homeassistant", "voluptuous", "aiohttp") else None

    def create_module(self, _spec: Any) -> None:
        return None

    def exec_module(self, modul: Any) -> None:
        def fehlt(name: str) -> Any:
            if name.startswith("__"):
                raise AttributeError(name)
            setattr(modul, name, (lambda f: f) if name == "callback" else type(name, (_Platzhalter,), {}))
            return vars(modul)[name]
        modul.__getattr__ = fehlt


def _oberflaeche() -> tuple[Any, Any, Any]:
    """button, config_flow und wr_lesen im selben Paket wie der Ablauf: mit denselben geladenen Sprachen."""
    finder, paket = _Finder(), GK.__name__.partition(".")[0]
    with mock.patch.dict(sys.modules), mock.patch.object(sys, "meta_path", [finder, *sys.meta_path]):
        for name in [n for n in sys.modules if n.partition(".")[0] in ("homeassistant", "voluptuous")]:
            del sys.modules[name]
        return tuple(importlib.import_module(f"{paket}.{n}") for n in ("button", "config_flow", "wr_lesen"))


BT, CF, WL = _oberflaeche() if GK is not None and GS is not None else (None, None, None)
S = sys.modules[f"{A2.__dict__['_PAKET']}.sprachen"]


# ---- Prüfsprache -----------------------------------------------------------------------------------------------------


class Merkend(dict):
    """Texte eines Moduls; merkt sich, welche der Code geholt hat."""

    def __init__(self, *a: Any) -> None:
        super().__init__(*a)
        self.geholt: set[str] = set()

    def get(self, name: Any, sonst: Any = None) -> Any:
        self.geholt.add(name)
        return super().get(name, sonst)


@lru_cache(maxsize=None)
def katalog() -> dict[str, Merkend]:
    """Sprachdatei der Prüfsprache aus der Liste des Werkzeugs."""
    wurzel = A2.__dict__["_ORDNER"].parents[1]
    aus: dict[str, dict[str, str]] = {}
    for t in TU.U.quellen_lesen(wurzel, TU.U.daten_lesen(wurzel), ("python",)).texte:
        if isinstance(t.en, str) and not re.search("%[a-zA-Z]", t.en):
            aus.setdefault(t.id.split(":", 2)[1], {})[t.en] = TS._klammern(t.en)  # noqa: SLF001
    return {m: Merkend(d) for m, d in aus.items()}


def pruefsprache() -> Any:
    return mock.patch.dict(S._GELADEN, {PRUEF: katalog()})  # noqa: SLF001


def ohne_klammern(o: Any) -> Any:
    return json.loads(re.sub("[⟦⟧]", "", json.dumps(o, ensure_ascii=False, default=str)))


def aussen(text: str) -> set[str]:
    """Wörter außerhalb der Klammern: Sie kamen an der Übersetzung vorbei."""
    return set(re.findall(r"[^\W\d_]+", re.sub("⟦[^⟦⟧]*⟧", " ", text))) - TECHNIK


# ---- Fälle -----------------------------------------------------------------------------------------------------------


@dataclass
class Gesehen:
    """Was ein Lauf in einer Sprache getan und gezeigt hat."""

    lauf: A2.Lauf
    logbuch: list[tuple[str, str]]  # (Name, Zeile)
    attribute: dict[str, Any]
    diagnose: dict[str, Any]
    knopf: tuple[list[str], str | None]  # Codes und Text, wenn „starten“ gleich danach nicht geht
    grenzen: tuple[str | None, ...] = ()  # was „Kostal-Grenzen zurückstellen“ zeigt, je Druck


async def druecken(gt: Any, klasse: Any, teil: int, nicht_moeglich: str) -> str | None:
    """Der echte Knopf als Admin. → der Fehler, den Home Assistant zeigt"""
    async def admin(_id: str) -> Any:
        return SimpleNamespace(is_admin=True)
    wr = SimpleNamespace(geraetetest=gt)
    wr.geraetetest_text = partial(WL.WrLesen.geraetetest_text, wr)
    k = klasse.__new__(klasse)
    k.hass = SimpleNamespace(config=gt.hass.config, auth=SimpleNamespace(async_get_user=admin))
    k._context, k._teil = SimpleNamespace(user_id="admin"), teil  # noqa: SLF001
    k._entry = SimpleNamespace(runtime_data=SimpleNamespace(wr=wr))  # noqa: SLF001
    try:
        await k.async_press()
    except BT.ServiceValidationError as err:
        assert err.angaben["translation_key"] == nicht_moeglich, err.angaben
        return err.angaben["translation_placeholders"]["gruende"]
    return None


async def start_druecken(gt: Any, teil: int) -> str | None:
    text = await druecken(gt, BT.GeraetetestStartButton, teil, "geraetetest_nicht_moeglich")
    if text is None:
        await gt.async_abbrechen()  # noch im Vorlauf: schreibt nichts
    return text


async def grenzen_druecken(gt: Any) -> str | None:
    return await druecken(gt, BT.KostalGrenzenButton, 1, "kostal_grenzen_nicht_moeglich")


def in_sprache(lauf: Any, modul: Any, sp: str, fall: dict[str, Any]) -> Gesehen:
    """``lauf``: ``KostalLauf().lauf`` oder ``SmaLauf().lauf``, mit allem, was dort für jeden Lauf gilt."""
    fall, aus, logbuch = dict(fall), {}, []
    stellen, teil, grenzen = fall.pop("stellen", None), fall.pop("teil", 2), fall.pop("grenzen", ())

    def alles(nb: Any, gt: Any, wr: Any) -> None:
        aus["nb"], gt.hass.config.language = nb, sp
        if stellen is not None:
            stellen(nb, gt, wr)

    async def danach(neu: Callable[[], Any]) -> None:
        gt, nb = neu(), aus.pop("nb")
        texte = []
        for warten, tun in grenzen:
            await asyncio.sleep(warten)
            tun(nb, gt)
            texte.append(await grenzen_druecken(gt))
        aus["grenzen"] = tuple(texte)
        text = await start_druecken(gt, teil)
        aus["knopf"] = (list(gt.gruende) if text is not None else [], text)
    with mock.patch.object(modul, "async_log_entry", lambda _h, name, text, *_a: logbuch.append((name, text))):
        x = lauf(alles, teil=teil, danach=danach, **fall)
    return Gesehen(x, logbuch, x.gt.attribute(), x.gt.diagnose(), **aus)


def beim(schritt: str, n: int, tun: Callable[[Any, Any], Any], vorher: Callable[..., Any] | None = None) -> Any:
    """In der ``n``-ten Verbindung von ``schritt`` geschieht ``tun(nb, gt)``."""
    def stellen(nb: Any, gt: Any, wr: Any) -> None:
        if vorher is not None:
            vorher(nb, gt, wr)
        nb.bei.append((schritt, n, lambda: tun(nb, gt)))
    return stellen


def abbrechen(_nb: Any, gt: Any) -> None:
    knopf(gt)()


def abgerissen(_nb: Any, gt: Any) -> None:
    """„abbrechen“, und gleich darauf ist die Verbindung weg: Der Rückweg kommt nicht an."""
    knopf(gt)()
    weg(30)


def frueher(*rueckfaelle: tuple[str, str], zeit_s: float | None = None) -> Any:
    """Das hat ein früherer Lauf gemessen."""
    def stellen(_nb: Any, _gt: Any, wr: Any) -> None:
        wr.speicher.daten = gemerkt(wr.rahmen(), *(r if zeit_s is None else (*r, zeit_s) for r in rueckfaelle))
    return stellen


def umlegen(**schalter: Any) -> Any:
    return lambda nb, *_a: nb.setzen(**schalter)


def lehnt_nur_ab(nb: Any, register: int) -> None:
    """Von jetzt an lehnt der Nachbau dieses eine Register ab."""
    echt = nb._antwort  # noqa: SLF001

    def antwort(funktion: int, daten: bytes) -> bytes | None:
        if funktion == 16 and int.from_bytes(daten[:2], "big") == register:
            nb.schreiben.append((funktion, register))
            nb._runde().versuche.append(register)  # noqa: SLF001
            return bytes([0x90, 4])
        return echt(funktion, daten)
    nb._antwort = antwort  # noqa: SLF001


def fehler_im_ablauf(_nb: Any, gt: Any) -> None:
    async def kaputt(*_a: Any, **_kw: Any) -> None:
        raise RuntimeError
    gt._runde = kaputt  # noqa: SLF001


HAELT = umlegen(wartezeit_s=1e6)
NIE, JA = (("netzladen", "faellt_nicht_zurueck"),), (("netzladen", "faellt_zurueck"),)
def grenzen(laden_w: float = 0.0, danach: Any = None) -> Any:
    """So stehen 1038 und 1040 am Kostal, sobald seine Wartezeit vorbei ist."""
    def tun(nb: Any, gt: Any) -> None:
        nb.werte.update({KA.LADEN: ("f32", laden_w), KA.ENTLADEN: ("f32", 5000.0)})
        if danach is not None:
            danach(nb, gt)
    return tun


def spaeter(s: float, tun: Any) -> Any:
    return lambda nb, gt: asyncio.get_running_loop().call_later(s, tun, nb, gt)


def abbrechen_dann(tun: Any) -> dict[str, Any]:
    return {"stellen": beim("netzladen", 2, lambda nb, gt: (abbrechen(nb, gt), tun(nb, gt)))}


KOSTAL: dict[str, dict[str, Any]] = {
    "Teil 1": {"teil": 1},
    "Teil 2": {},
    "Teil 1, der letzte Befehl gilt weiter": {"teil": 1, "stellen": HAELT},
    "Teil 1, Rückfall nicht geprüft": {"teil": 1, "stellen": beim("zurueck", 3, lambda nb, _g: nb.last(570))},
    "Teil 1, nur Grenzen": {"teil": 1, "kt_netzladen": False,
                            "stellen": lambda nb, *_a: nb.werte.update({1042: ("f32", 49.0)})},
    "Teil 2, fällt nie zurück": {"stellen": HAELT},
    "Teil 2, regelt nach dem Rückweg": {"stellen": lambda nb, *_a: nb.nur_in("rueckgabe", "freigeben", fest_w=500.0)},
    "Teil 2, läuft nach der Rückgabe erst an": {"stellen": lambda nb, *_a: nb.bei.extend([
        ("rueckgabe", 10, lambda: nb.setzen(fest_w=0.0)), ("rueckgabe", 16, lambda: nb.setzen(fest_w=None))])},
    "Teil 2, ein Urteil zurückgenommen": {"stellen": umlegen(sollwert_nach_sperre="sofort"), "kt_hoch": False},
    "Teil 2, beim Freigeben ohne Last": {"stellen": beim("entladen_sperren", 2, lambda nb, _g: nb.last(0))},
    "Teil 2, regelt am Ende vielleicht nicht": {"stellen": beim(
        "freigeben", 5, lambda nb, _g: nb.last(0), beim("entladen_sperren", 1, umlegen(wacht_auf=True)))},
    "Knopf": {"stellen": beim("netzladen", 2, abbrechen)},
    "Knopf, fällt gemessen nicht zurück": {"stellen": beim("netzladen", 2, abbrechen, frueher(*NIE))},
    "Rückweg kam nicht an": {"teil": 1, "stellen": beim("netzladen", 2, abgerissen)},
    "Rückweg kam nicht an, fällt gemessen zurück": {"stellen": beim("netzladen", 2, abgerissen, frueher(*JA, zeit_s=189.0))},
    "Rückweg kam nicht an, fällt gemessen nicht zurück": {"stellen": beim("netzladen", 2, abgerissen, frueher(*NIE))},
    "Rückweg halb abgelehnt": {"stellen": beim("netzladen", 2, lambda nb, gt: (abbrechen(nb, gt),
                                                                             lehnt_nur_ab(nb, KA.ENTLADEN)))},
    "Rückweg stand schon da": {"stellen": beim("freigeben", 4, abbrechen, HAELT)},
    "Grenzen bleiben zu": {**abbrechen_dann(spaeter(140, grenzen())), "grenzen": (
        (10, lambda *_a: None), (400, lambda *_a: None), (400, grenzen(5000.0))),
                           "danach_schreiben": 3},
    "Grenzen, Register abgelehnt": {**abbrechen_dann(spaeter(140, grenzen())), "grenzen": (
        (400, lambda nb, _gt: lehnt_nur_ab(nb, KA.LADEN)),), "danach_schreiben": 3},
    "Grenzen, Verbindung weg": {**abbrechen_dann(spaeter(140, grenzen())), "grenzen": (
        (400, lambda nb, _gt: nb.setzen(stumm_nach=len(nb.geschrieben_werte) + 1)),), "danach_schreiben": 1},
    "danach auf Intern": abbrechen_dann(spaeter(140, lambda nb, _gt: nb.werte.update({1080: ("u16", 0)}))),
    "danach ohne Antwort": abbrechen_dann(spaeter(140, lambda *_a: weg(1000))),
    "nimmt nichts an": {"stellen": umlegen(ausnahme_schreiben=4)},
    "liest sich anders zurück": {"stellen": lambda nb, *_a: nb.nach_schreiben.append(
        ("netzladen", KA.ENTLADEN, lambda: nb.befehl.update({KA.SOLL: -2000.0})))},
    "Fehler im Ablauf": {"stellen": beim("netzladen", 2, fehler_im_ablauf), "fehler": True},
    "Rahmen unvollständig": {"rahmen": TE.Rahmen("kostal", None, None, None, None) if TE else None},
    "startet nicht": {"last": 300, "kt_ui": None, "kt_netzladen": False, "kt_wartezeit": 59, "kt_schritt": 59},
}
SMA: dict[str, dict[str, Any]] = {
    "Teil 1": {"teil": 1},
    "Teil 2": {},
    "Teil 1, fällt nicht zurück": {"teil": 1, "stellen": umlegen(kein_rueckfall=True)},
    "Teil 1, folgt keinem Befehl": {"teil": 1, "stellen": umlegen(folgt_nicht=True)},
    "Teil 2, fällt nie zurück": {"stellen": umlegen(zwang_bleibt=True)},
    "Teil 2, ohne AC-Leistung": {"stellen": lambda nb, _g, _w: nb.werte.pop(30775)},
    "Knopf im Vorlauf": {"teil": 1, "stellen": beim("vorlauf", 2, abbrechen)},
    "Knopf": {"stellen": beim("netzladen", 2, abbrechen)},
    "Rückweg kam nicht an": {"teil": 1, "stellen": beim("netzladen", 2, abgerissen)},
    "Rückweg kam nicht an, fällt gemessen nicht zurück": {"stellen": beim("netzladen", 2, abgerissen, frueher(*NIE))},
    "nimmt nichts an": {"stellen": umlegen(ausnahme_schreiben=4)},
    "Schreibsperre": {"stellen": beim("netzladen", 2, lambda _nb, gt: setattr(gt, "_schreibsperre", True))},
    "startet nicht": {"last": 300, "smt_netzladen": False, "smt_schritt": 59},
}


HERSTELLER = {"kostal": (KA.KostalLauf().lauf, GK, KOSTAL), "sma": (SA.SmaLauf().lauf, GS, SMA)}


@lru_cache(maxsize=None)
def gelaufen(hersteller: str) -> dict[str, dict[str, Gesehen]]:
    """Fall → Sprache → was zu sehen war."""
    lauf, modul, faelle = HERSTELLER[hersteller]
    with pruefsprache():
        return {name: {sp: in_sprache(lauf, modul, sp, fall) for sp in SPRACHEN} for name, fall in faelle.items()}


def ohne_zeit(o: Any) -> Any:
    """Uhrzeiten sind von Lauf zu Lauf verschieden."""
    if isinstance(o, dict):
        return {k: ohne_zeit(v) for k, v in o.items() if k not in ("zeit", "start", "ende", "schritt_ende", "datum",
                                                                    "intern_ab")}
    return [ohne_zeit(v) for v in o] if isinstance(o, (list, tuple)) else o


# ---- Tests -----------------------------------------------------------------------------------------------------------


def alle_faelle() -> list[tuple[str, str, dict[str, Gesehen]]]:
    """(Hersteller, Fall, je Sprache was zu sehen war)"""
    return [(h, name, je) for h in ("kostal", "sma") for name, je in gelaufen(h).items()]


def ohne_uhr(text: str | None) -> str | None:
    return None if text is None else re.sub(r"\b\d\d:\d\d\b", "hh:mm", text)


class Texte(unittest.TestCase):
    """Die Texttabellen der vier Kerne."""

    def test_jeder_code(self) -> None:
        with pruefsprache():
            for name, kern in KERNE.items():
                for code, (de, en) in kern.TEXTE.items():
                    with self.subTest(name, code=code):
                        self.assertEqual([kern.text(code, sp) for sp in ("de", True, "en", False, PRUEF, "xx")],
                                         [de, de, en, en, TS._klammern(en), en])  # noqa: SLF001
                self.assertEqual([kern.text("gibt es nicht", sp) for sp in SPRACHEN], ["gibt es nicht"] * 3)

    def test_teil_2_nimmt_sonst_die_texte_von_teil_1(self) -> None:
        with pruefsprache():
            for teil_2, teil_1 in ((K2, KG), (S2, SG)):
                nur_dort = set(teil_1.TEXTE) - set(teil_2.TEXTE)
                self.assertTrue(nur_dort)
                for code in nur_dort:
                    self.assertEqual([teil_2.text(code, sp) for sp in SPRACHEN], [teil_1.text(code, sp) for sp in SPRACHEN])


@nur_neu
class Ablauf(unittest.TestCase):
    maxDiff = None

    def test_in_jeder_sprache_dieselben_schreibvorgaenge(self) -> None:
        geschrieben = 0
        for hersteller, name, je in alle_faelle():
            with self.subTest(hersteller, fall=name):
                folgen = [[(r.schritt, r.zustand, r.zeit, r.versuche, r.geschrieben) for r in je[sp].lauf.nb.runden]
                          for sp in SPRACHEN]
                self.assertEqual(folgen[1], folgen[0])
                self.assertEqual(folgen[1], folgen[2])
                geschrieben += sum(len(r[4]) for r in folgen[2])
        self.assertGreater(geschrieben, 1000)

    def test_logbuch(self) -> None:
        """Zeile für Zeile dasselbe wie auf Englisch, nur übersetzt, auch der Name davor."""
        namen = {"kostal": ("Kostal-Gerätetest", "Kostal device test"), "sma": ("SMA-Gerätetest", "SMA device test")}
        for hersteller, name, je in alle_faelle():
            if je["en"].lauf.gruende:
                continue  # fing nicht an
            with self.subTest(hersteller, fall=name):
                de, en = namen[hersteller]
                self.assertEqual([{name for name, _z in je[sp].logbuch} for sp in SPRACHEN], [{de}, {en}, {f"⟦{en}⟧"}])
                zeilen = [z for _name, z in je[PRUEF].logbuch]
                self.assertEqual([ohne_uhr(ohne_klammern(z)) for z in zeilen], [ohne_uhr(z) for _name, z in je["en"].logbuch])
                self.assertEqual(len(zeilen), len(je["de"].logbuch))
                for z in zeilen:
                    self.assertIn("⟦", z)
                    self.assertEqual(aussen(z), set(), z)

    def test_falscher_platzhalter_stoert_keinen_lauf(self) -> None:
        """Eine Übersetzung mit einem Platzhalter, den es nicht gibt, darf einen Lauf nicht abbrechen, wenn schon etwas am
        Wechselrichter steht: Dann steht der englische Satz da, und geschrieben wird dasselbe."""
        kaputt = {m: {en: "{gibt_es_nicht}" if "{" in en else v for en, v in d.items()} for m, d in katalog().items()}
        with mock.patch.dict(S._GELADEN, {PRUEF: kaputt}):  # noqa: SLF001
            for hersteller, (lauf, modul, faelle) in HERSTELLER.items():
                for name, fall in faelle.items():
                    with self.subTest(hersteller, fall=name):
                        x, en = in_sprache(lauf, modul, PRUEF, fall), gelaufen(hersteller)[name]["en"]
                        self.assertEqual(*([r.geschrieben for r in y.lauf.nb.runden] for y in (x, en)))
                        self.assertEqual([ohne_uhr(ohne_klammern(z)) for _n, z in x.logbuch], [ohne_uhr(z) for _n, z in en.logbuch])
                        self.assertEqual((x.lauf.gt.zustand, x.knopf[0]), (en.lauf.gt.zustand, en.knopf[0]))

    def test_jede_meldung_kam_vor(self) -> None:
        """Sonst sagten die anderen Tests über sie nichts."""
        for hersteller in ("kostal", "sma"):
            gelaufen(hersteller)
        for modul in ABLAEUFE:
            texte = katalog()[modul]
            self.assertEqual((len(texte) > 9, set(texte) - texte.geholt), (True, set()), modul)

    def test_knopf_starten(self) -> None:
        """Startet er nicht, nennt Home Assistant die Gründe, auch den mit Uhrzeit."""
        gesehen = set()
        for hersteller, name, je in alle_faelle():
            with self.subTest(hersteller, fall=name):
                (codes, text), (en_codes, en_text) = je[PRUEF].knopf, je["en"].knopf
                self.assertEqual((codes, codes), (en_codes, je["de"].knopf[0]))
                gesehen |= set(codes)
                if text is not None:
                    self.assertEqual(ohne_uhr(ohne_klammern(text)), ohne_uhr(en_text))
                    self.assertEqual(aussen(text), set(), text)
                    self.assertNotEqual(ohne_uhr(en_text), ohne_uhr(je["de"].knopf[1]))
        self.assertLessEqual({"noch_im_nachlauf", "steht_noch", "netzladen_noetig", "ui_fehlt"}, gesehen)

    def test_knopf_grenzen(self) -> None:
        """Ebenso „Kostal-Grenzen zurückstellen“."""
        gezeigt = {name: [je[sp].grenzen for sp in SPRACHEN] for _h, name, je in alle_faelle() if je["en"].grenzen}
        self.assertEqual({name: [t is not None for t in en] for name, (_de, en, _pruef) in gezeigt.items()}, {
            "Grenzen bleiben zu": [True, False, True], "Grenzen, Register abgelehnt": [True],
            "Grenzen, Verbindung weg": [True]})
        for name, (de, en, pruef) in gezeigt.items():
            for t_de, t_en, t in zip(de, en, pruef):
                with self.subTest(name, text=t_en):
                    self.assertEqual(ohne_uhr(ohne_klammern(t)), ohne_uhr(t_en))
                    if t is not None:
                        self.assertEqual(aussen(t), set(), t)
                        self.assertNotEqual(ohne_uhr(t_de), ohne_uhr(t_en))

    def test_attribute(self) -> None:
        """Gründe und Hinweis sind übersetzt, das Protokoll darunter und alle Codes nicht."""
        texte = 0
        for hersteller, name, je in alle_faelle():
            with self.subTest(hersteller, fall=name):
                a, en = (ohne_zeit(je[sp].attribute) for sp in (PRUEF, "en"))
                gezeigt, soll = ([*x.pop("gruende_text"), x.pop("hinweis", None) or ""] for x in (a, en))
                self.assertEqual(ohne_klammern(gezeigt), soll)
                self.assertEqual([aussen(z) for z in gezeigt], [set()] * len(soll))
                texte += sum("⟦" in z for z in gezeigt)
                self.assertEqual(a, en)
                self.assertNotIn("⟦", json.dumps(a, ensure_ascii=False))
        self.assertGreater(texte, 15)

    def test_protokoll_und_diagnose_deutsch_oder_englisch(self) -> None:
        """So kann sie im Forum jeder lesen."""
        infos = {}
        for hersteller, name, je in alle_faelle():
            with self.subTest(hersteller, fall=name):
                for sp in ("de", PRUEF):
                    self.assertNotIn("⟦", json.dumps(je[sp].diagnose, ensure_ascii=False, default=str))
                self.assertEqual(ohne_zeit(je[PRUEF].diagnose), ohne_zeit(je["en"].diagnose))
                ohne_info = [[{k: v for k, v in e.items() if k != "info"} for e in ohne_zeit(je[sp].lauf.gt.protokoll)]
                             for sp in SPRACHEN]
                self.assertEqual(ohne_info[0], ohne_info[1])
                self.assertEqual(ohne_info[2], ohne_info[1])
                infos[hersteller, name] = [next((e["info"] for e in je[sp].lauf.gt.protokoll if e.get("info")), None)
                                           for sp in SPRACHEN]
        self.assertEqual({k: v for k, v in infos.items() if v[0] != v[1]}, {
            ("kostal", "liest sich anders zurück"): ["1034 = -2000.0 statt -500", *["1034 = -2000.0 instead of -500"] * 2],
            ("sma", "Schreibsperre"): ["Schreibsperre", "write lock", "write lock"]})
        self.assertIn(["1034: Modbus 4"] * 3, infos.values())

    def test_gespeichert_wird_kein_text(self) -> None:
        for hersteller, name, je in alle_faelle():
            with self.subTest(hersteller, fall=name):
                daten = [ohne_zeit(je[sp].lauf.speicher.daten) for sp in SPRACHEN]
                self.assertEqual(daten[1:], [daten[0]] * 2)
                self.assertEqual(je[PRUEF].lauf.speicher.aufrufe, je["en"].lauf.speicher.aufrufe)
                self.assertNotIn("⟦", repr(je[PRUEF].lauf.speicher.aufrufe) + repr(daten[2]))


@nur_neu
class Dialog(unittest.TestCase):
    """Was der Dialog „{wr} steuern“ und die der Gerätetests einsetzen."""

    maxDiff = None

    def dialog(self, sp: str, typ: str, frei: Any = None) -> Any:
        flow = CF.FroniusBatteryManagerOptionsFlow.__new__(CF.FroniusBatteryManagerOptionsFlow)
        flow.hass = SimpleNamespace(config=SimpleNamespace(language=sp))
        flow._entry = SimpleNamespace(options={}, runtime_data=None)  # noqa: SLF001
        flow._wr_typ, flow._steuer_freigabe = lambda: typ, lambda _o: frei  # noqa: SLF001
        return flow

    def stand(self, typ: str, frei: Any) -> dict[str, dict[str, str]]:
        with pruefsprache():
            return {sp: self.dialog(sp, typ, frei)._steuern_stand() for sp in SPRACHEN}  # noqa: SLF001

    def uebersetzt(self, je: dict[str, dict[str, str]]) -> None:
        self.assertEqual(ohne_klammern(je[PRUEF]), je["en"])
        for name, text in je[PRUEF].items():
            if name != "wr":
                self.assertEqual(aussen(text), set(), (name, text))

    def test_steuern(self) -> None:
        SK = CF._SK  # noqa: SLF001
        for typ, wr in (("kostal", "Kostal"), ("sma", "SMA")):
            for frei, de, en in (
                    (None, {"belegt": "nichts", "hoechstens": "–", "fehlt": "nichts"},
                     {"belegt": "nothing", "hoechstens": "–", "fehlt": "nothing"}),
                    (SK.Freigabe(True, (), {SK.LADEN: 3000, SK.ENTLADEN: 500, SK.ENTLADEN_SPERREN: 0, SK.LADEN_SPERREN: 0}),
                     {"belegt": "Laden aus Netz, Entladen ins Netz, Entladen sperren, Laden sperren",
                      "hoechstens": "Laden aus Netz 3000 W, Entladen ins Netz 500 W", "fehlt": "nichts"},
                     {"belegt": "Charge from grid, Discharge to grid, Block discharging, Block charging",
                      "hoechstens": "Charge from grid 3000 W, Discharge to grid 500 W", "fehlt": "nothing"})):
                with self.subTest(typ, frei=frei):
                    je = self.stand(typ, frei)
                    self.assertEqual((je["de"], je["en"]), ({"wr": wr, "voll": "noch keiner", **de}, {"wr": wr, "voll": "none yet", **en}))
                    self.uebersetzt(je)

    def test_steuern_nennt_was_fehlt(self) -> None:
        """Jeder Grund, der einen Befehl sperren kann, dazu einer für alle."""
        SK = CF._SK  # noqa: SLF001
        for typ, kern in (("kostal", CF._KS), ("sma", CF._MS)):  # noqa: SLF001
            codes = sorted({*SK.TEXTE, *kern.TEXTE} - {"modell", "test_fehlt"})
            self.assertGreater(len(codes), 60)
            for code in codes:
                with self.subTest(typ, code=code):
                    je = self.stand(typ, SK.Freigabe(False, (code,), {}, {SK.LADEN: code, SK.ENTLADEN: code}))
                    en = je["en"]["fehlt"]
                    self.assertIn(f"- **Charge from grid, Discharge to grid:** {kern.text(code, False)}", en)
                    self.assertIn(f"- **Laden aus Netz, Entladen ins Netz:** {kern.text(code, True)}", je["de"]["fehlt"])
                    self.uebersetzt({sp: {**x, "fehlt": x["fehlt"].replace(CF._WR_STEUERN[typ][0], "")}  # noqa: SLF001
                                     for sp, x in je.items()})

    def test_zwei_befehle_mit_demselben_namen(self) -> None:
        """Heißen zwei Befehle in einer Sprache gleich, geht keiner verloren."""
        SK = CF._SK  # noqa: SLF001
        gleich = {"config_flow": dict.fromkeys(("Charge from grid", "Discharge to grid"), "Rete")}
        with mock.patch.dict(S._GELADEN, {PRUEF: gleich}):  # noqa: SLF001
            x = self.dialog(PRUEF, "kostal", SK.Freigabe(True, (), {SK.LADEN: 3000, SK.ENTLADEN: 500}))._steuern_stand()
        self.assertEqual((x["belegt"], x["hoechstens"]), ("Rete, Rete", "Rete 3000 W, Rete 500 W"))

    def test_steuerung_abgelehnt(self) -> None:
        """Der Fehler im Dialog „Akku-Steuerung“, wenn 2.0 diesen Wechselrichter nicht steuern darf."""
        SK = CF._SK  # noqa: SLF001
        frei = SK.Freigabe(False, ("nicht_erlaubt", "test_fehlt"))
        with pruefsprache():
            for typ in ("kostal", "sma"):
                de, en, dritte = (self.dialog(sp, typ)._steuer_gruende(frei) for sp in SPRACHEN)  # noqa: SLF001
                self.assertNotEqual(de, en)
                self.assertEqual((ohne_klammern(dritte), dritte.count("⟦") >= 2), (en, True))
            self.assertEqual(self.dialog(PRUEF, "kostal")._steuer_gruende(None), "")  # noqa: SLF001

    def test_zaehler_passen_nicht(self) -> None:
        """Allgemeine Einstellungen: Der englische Fehlertext nennt „about 1.0“, also auch die Werte darin mit Punkt."""
        async def pruefen(_paar: Any) -> dict[str, Any]:
            return {"ok": False, "in": 0.25, "out": None, "tage": 9, "falsch": [1.5, 0.125]}

        def zeigen(sp: str) -> Any:
            flow = self.dialog(sp, "kostal")
            flow._entry.runtime_data = SimpleNamespace(  # noqa: SLF001
                archiv=SimpleNamespace(source="intern", async_check_energy=pruefen), bms=SimpleNamespace(source="intern"))
            flow.async_show_form = lambda **kw: kw
            form = asyncio.run(flow.async_step_allgemein({CF.CONF_ENERGY_IN: "sensor.a", CF.CONF_ENERGY_OUT: "sensor.b"}))
            self.assertEqual(form["errors"], {"base": "energy_bad"})
            return {k: form["description_placeholders"][k] for k in ("ein", "eout", "falsch", "tage")}
        leer = SimpleNamespace(zeichen=lambda _x: {}, pruefen=lambda _x: None, links=lambda _x: {})
        mit_komma = {"ein": "0,25", "eout": "–", "falsch": "1,50 / 0,12", "tage": "9"}
        with pruefsprache(), mock.patch.multiple(CF, pruefung=leer, _bms_zahl=dict, _check=lambda _x: {}, _akku=mock.Mock(),
                                                 _schema=mock.Mock()):
            self.assertEqual([zeigen(sp) for sp in SPRACHEN],
                             [mit_komma, {k: x.replace(",", ".") for k, x in mit_komma.items()}, mit_komma])

    def test_ladestand_fuer_teil_2(self) -> None:
        """Ohne Lese-Probe die Regel, danach die Zahl samt Rechnung, und ab 70 % der Hinweis, was dann hilft (Z-164)."""
        def zeigen(sp: str, minimum: float | None) -> dict[str, str]:
            flow = self.dialog(sp, "kostal")
            wr = SimpleNamespace(probe={"werte": {}}, ist=lambda typ: typ == "kostal",
                                 art=SimpleNamespace(sensoren=lambda _w: {"min_soc": minimum}))
            flow._entry.runtime_data = SimpleNamespace(wr=wr)  # noqa: SLF001
            return flow._kostal_ladestand()  # noqa: SLF001
        with pruefsprache():
            for je in ([self.dialog(sp, "kostal")._kostal_ladestand() for sp in SPRACHEN],  # noqa: SLF001
                       [zeigen(sp, None) for sp in SPRACHEN]):
                self.assertEqual(je, [{"soc_min": s, "soc_hinweis": ""} for s in (
                    "**Mindest-Ladestand + 10 %**", "**minimum state of charge + 10 %**",
                    "⟦**minimum state of charge + ⟧10⟦ %**⟧")])
            de, en, dritte = (zeigen(sp, 15.0) for sp in SPRACHEN)
            self.assertEqual(de, {"soc_min": "**25 %** (Mindest-Ladestand 15 % + 10)", "soc_hinweis": ""})
            self.assertEqual(en, {"soc_min": "**25 %** (minimum state of charge 15 % + 10)", "soc_hinweis": ""})
            self.assertEqual({k: ohne_klammern(v) for k, v in dritte.items()}, en)
            self.assertEqual(zeigen("de", 69.0)["soc_hinweis"], "")
            flow = self.dialog("de", "kostal")
            flow.async_show_form = lambda **kw: kw
            gegeben = asyncio.run(flow.async_step_kostal_geraetetest())["description_placeholders"]
            texte = json.loads(Path(CF.__file__).with_name("strings.json").read_text(encoding="utf-8"))["options"]["step"]
            text = texte["kostal_geraetetest"]["description"]
            self.assertEqual(set(gegeben), set(re.findall(r"{(\w+)}", text)))  # alles kommt im Dialog an
            for minimum in (70.0, 95.0):
                de, en, dritte = (zeigen(sp, minimum) for sp in SPRACHEN)
                self.assertIn(f"**{minimum + 10:g} %** (Mindest-Ladestand {minimum:g} % + 10)", de["soc_min"])
                self.assertTrue(de["soc_hinweis"].startswith(" **Dein Mindest-Ladestand ist für Teil 2 zu hoch:** "), de)
                self.assertTrue(en["soc_hinweis"].startswith(" **Your minimum state of charge is too high for part 2:** "), en)
                self.assertEqual({k: ohne_klammern(v) for k, v in dritte.items()}, en)


if __name__ == "__main__":
    unittest.main()
