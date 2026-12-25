"""Steuern von Kostal und SMA über Stunden, mit gestellter Uhr: ``steuern_kern.Takt`` und die echten Regeln treiben ein
kleines Modell des Wechselrichters – ohne Sockets, ohne Home Assistant.

``Lauf`` macht, was im Betrieb der Teil mit Home Assistant macht: ``naechste_s`` abwarten, lesen, ``runde``, schreiben,
zurücklesen, ``geschrieben`` oder ``fehlgeschlagen``. Lesen und Schreiben kosten Zeit; mitten darin darf alles passieren
(der Nutzer stellt um, die Verbindung bricht ab, Home Assistant startet neu). Geschrieben wird mit den Prüfungen der echten
Schreiber.

``Waechter`` prüft dabei laufend Sätze, die immer gelten müssen (``SAETZE``), keine einzelnen Zahlen. Er kennt nur, was der
Nutzer wollte, was gesendet wurde und was der Akku tut. ``Gegenproben`` zeigt mit einem absichtlich schlechten Takt, dass er
jeden Satz wirklich prüft; das läuft auch ohne die Module zum Steuern.

    python3 -m unittest discover -s tests -p 'test_steuern_ablauf.py' -v
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import heapq
import importlib
import importlib.util
import inspect
import itertools
import math
import os
from pathlib import Path
import random
import struct
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg

KSCH = importlib.import_module("fbm.kostal_schreiben")
SSCH = importlib.import_module("fbm.sma_schreiben")
TE = importlib.import_module("fbm.testergebnisse")
FEHLT = [n for n in ("steuern_kern", "kostal_steuern", "sma_steuern") if not (_ORDNER / f"{n}.py").exists()]
if not FEHLT:
    SK = importlib.import_module("fbm.steuern_kern")
    KS = importlib.import_module("fbm.kostal_steuern")
    SS = importlib.import_module("fbm.sma_steuern")
MIT_VORHER = "vorher" in inspect.signature(SSCH.reihenfolge).parameters

AUTO = "auto"
LADEN, ENTLADEN, E_SPERRE, L_SPERRE = "charge_from_grid", "discharge_to_grid", "block_discharging", "block_charging"
BEFEHLE = (LADEN, ENTLADEN, E_SPERRE, L_SPERRE)
MIT_LEISTUNG, SPERREN = (LADEN, ENTLADEN), (E_SPERRE, L_SPERRE)
FREI = "frei"
BA, BF = "bis_automatik", "bis_freigabe"
ENDEN = {"automatik": None, "neu_laden": None, "herunterfahren": None,
         **dict.fromkeys(("abgelehnt", "zurueckgelesen", "folgt_nicht", "leistung_zu_hoch", "knopf",
                          "knopf_nichts_geschrieben"), BF),
         **dict.fromkeys(("hoechstdauer", "soc_unten", "soc_unten_sperre", "soc_oben", "steuerung_weg", "verbindung",
                          "freigabe_weg", "keine_leistung", "zuruecksetzen", "stillstand"), BA)}
CODES = {"nicht_frei", "modus_gesperrt", "gesperrt", "geraetetest_laeuft", "leistung_klein", "leistung_gross",
         "unbekannter_modus"}
SAETZE = {
    "ohne_befehl": "Ohne Befehl wird nichts geschrieben",
    "alter_befehl": "Nach „auto“, einem Ende oder einem Wechsel wird der alte Befehl nie wieder geschrieben und wirkt nicht "
                    "fort",
    "einmal_beenden": "Beendet wird nur, was stehen könnte, und nur einmal: dreimal im Abstand von 10 s, dann alle 60 s, "
                      "bis es gelingt, der Wechselrichter von selbst übernommen hat oder ablehnt",
    "nach_ende_frei": "Was niemand mehr will, steht die Wartezeit bzw. 309 s nach dem letzten Schreiben nicht mehr",
    "laedt_weiter": "Nach Netzladen und dann einer Sperre lädt der Akku nicht aus dem alten Befehl weiter",
    "pause": "Ohne Beleg beginnt eine Sperre erst nach der Pause",
    "leistung": "Entladen höchstens 500 W, Laden höchstens die freigegebene Leistung, und nur, was befohlen ist",
    "leistung_zuerst": "Laden und Entladen beginnen erst mit einer Leistung, die nach dem Modus kam",
    "ladestand": "Entladen nie unter die Grenze plus Reserve, Laden nie über 95 bzw. 90 %",
    "zwoelf_stunden": "Kein Befehl länger als 12 h",
    "zu_oft": "Derselbe Satz nie öfter, als der Takt erlaubt",
    "steuerung_weg": "Gibt der Wechselrichter die Steuerung nicht her, wird nichts geschrieben",
    "verbindung": "Nach 15 min ohne Verbindung ist der Befehl zu Ende",
    "haelt": "Solange nichts stört, wirkt der Befehl ohne Lücke und mit der befohlenen Leistung",
    "sperre": "Nach einem Ende von selbst ist gesperrt, wie es zu dem Grund gehört",
    "vorher": "Der vorige Satz ist der, der wirklich zuletzt ganz geschrieben wurde",
    "zwischenschritt": "In keinem Zwischenschritt ist die kleinste Leistung größer als die größte",
    "register": "Nur Sätze, die ein Befehl oder das Beenden sind; der Schreiber nimmt sie an",
}
SEKUNDEN = 1e-6


class Verletzt(AssertionError):
    def __init__(self, satz: str, text: str, verlauf: list[str]) -> None:
        super().__init__(f"„{SAETZE[satz]}“ verletzt: {text}\n  " + "\n  ".join(verlauf))
        self.satz = satz


class Weg(Exception):
    """Keine Verbindung oder keine Antwort."""


class Ablehnung(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


class Neustart(Exception):
    """Home Assistant ist mitten in der Runde weg."""


# ---- Wechselrichter mit Akku, Haus und Sonne -------------------------------------------------------------------------


class Modell:
    """Leistung wie überall: minus = laden. ``leistung`` sagt auch, woher sie kommt: „selbst“ (Haus und Sonne), „befehl“
    (von 2.0 erzwungen), „rest“ (lädt nach einer Sperre aus dem alten Befehl weiter) oder „fremd“ (zweites Programm)."""

    MAX_W = 5000.0
    LESEN: tuple[str, ...] = ()

    def __init__(self, soc: float = 55.0, kwh: float = 1000.0, haus: float = 1200.0, sonne: float = 0.0) -> None:
        self.t = 1000.0
        self.soc, self.kwh, self.haus, self.sonne, self.min_soc = soc, kwh, haus, sonne, 10.0
        self.steuerbar, self.taub, self.zu_viel_w, self.ausnahmen = True, False, 0.0, []
        self.abschnitt = lambda *_a: None  # (von, bis, Leistung, Herkunft) – hört der Wächter
        self.von: dict[int, str] = {}
        self.vorgaben()

    def vorgaben(self) -> None:
        """Eigene Vorgaben des Herstellers."""

    def selbst(self) -> float:
        w = min(max(self.haus - self.sonne, -self.MAX_W), self.MAX_W)
        return 0.0 if (w > 0 and self.soc <= self.min_soc) or (w < 0 and self.soc >= 100) else w

    def leistung(self) -> tuple[float, str]:
        w, woher = (self.selbst(), "selbst") if self.taub else self.befohlen()
        if woher != "selbst":
            w = math.copysign(self.zu_viel_w, w) if self.zu_viel_w and w else w
            w = 0.0 if (w > 0 and self.soc <= 0) or (w < 0 and self.soc >= 100) else w
        return w, woher

    def vor(self, bis: float) -> None:
        """Die Uhr stellen; dazwischen läuft der Akku und Befehle laufen von selbst ab."""
        while True:
            self.auslaufen()
            if self.t >= bis:
                return
            w, woher = self.leistung()
            ende = min(bis, self.naechstes_auslaufen())
            if w:
                je_s = -w / 36.0 / 1000.0 / self.kwh  # Prozentpunkte je Sekunde
                ziel = 100.0 if w < 0 else (self.min_soc if woher == "selbst" else 0.0)
                bis_ziel = self.t + (ziel - self.soc) / je_s
                if bis_ziel <= ende:
                    ende, neu = max(bis_ziel, self.t), ziel
                else:
                    neu = self.soc + je_s * (ende - self.t)
                self.soc = neu
            von, self.t = self.t, ende
            self.abschnitt(von, ende, w, woher)

    def schreiben(self, register: int, wert: float, von: str = "wir") -> None:
        if von == "wir" and self.ausnahmen:
            raise Ablehnung(self.ausnahmen.pop(0))
        if register not in self.ERLAUBT:
            raise Ablehnung(2)
        self.annehmen(register, wert, von)

    def woher(self, register: int) -> str:
        return "befehl" if self.von.get(register, "wir") == "wir" else "fremd"


class Kostal(Modell):
    """Ein Sollwert (1034) ersetzt Haus und Sonne und lebt weiter, solange irgendein Akku-Register kommt; nach der Wartezeit
    ohne Schreiben regelt er wieder selbst. ``wacht_auf``: Nach so einem Rückfall macht das erste Schreiben einer Grenze den
    alten Sollwert wieder gültig. ``laeuft_ab``: Der Sollwert endet für sich nach der Wartezeit, auch wenn Grenzen weiter
    kommen. ``sofort_weg``: Er endet, sobald eine Grenze ohne ihn kommt (mehr als 5 s nach ihm). ``gemessen_s``: So lange
    brauchte er in einem früheren Gerätetest; 2.0 beendet dann so lange und wartet vor einer Sperre entsprechend."""

    HERSTELLER = "kostal"
    ERLAUBT = (1034, 1038, 1040)
    LESEN = ("steuerung", "soc", "min_soc", "akku_w")
    ANFRAGE_S, SCHREIBEN_S, SCHREIB_TAKT_S, VORAB = 1.1, 1.1, 15.0, False
    OFFEN = (6900.0, 6900.0)
    LADEN_ENDE = 95

    def vorgaben(self) -> None:
        self.frist_s, self.gemessen_s = 180.0, 0.0  # Wartezeit im Web-Portal, längste je gemessene
        self.wacht_auf = self.laeuft_ab = self.sofort_weg = False
        self.sollwert_t = -math.inf
        self.befehl: dict[int, float] = {}
        self.wirkt: dict[int, float] = {}
        self.extern_bis = self.sollwert_bis = math.inf
        self.rueckfaelle = 0
        self.zeigt_sollwert: float | None = None

    @property
    def pause_s(self) -> float:
        return self.verloren_s + 60

    @property
    def verloren_s(self) -> float:
        return max(self.frist_s, self.gemessen_s)

    @property
    def neu_ab_s(self) -> float:
        return self.frist_s

    def auslaufen(self) -> None:
        if self.t >= self.sollwert_bis:
            self.wirkt.pop(1034, None)
            self.sollwert_bis = math.inf
        if self.t >= self.extern_bis:
            self.wirkt, self.extern_bis, self.sollwert_bis = {}, math.inf, math.inf
            self.rueckfaelle += 1

    def naechstes_auslaufen(self) -> float:
        return min(self.extern_bis, self.sollwert_bis)

    def annehmen(self, register: int, wert: float, von: str) -> None:
        self.auslaufen()
        war_extern = bool(self.wirkt)
        self.befehl[register] = wert
        self.von[register] = von
        if not self.steuerbar:
            return
        if register == 1034:
            self.sollwert_t, self.sollwert_bis = self.t, self.t + self.frist_s if self.laeuft_ab else math.inf
        elif self.wacht_auf and self.rueckfaelle and not war_extern and 1034 in self.befehl:
            self.wirkt[1034] = self.befehl[1034]
        elif self.sofort_weg and self.t - self.sollwert_t > 5:
            self.wirkt.pop(1034, None)
        self.wirkt[register] = wert
        self.extern_bis = self.t + self.frist_s

    def befohlen(self) -> tuple[float, str]:
        w, woher = self.wirkt.get(1034), self.woher(1034)
        if w is None:
            w, woher = self.selbst(), "selbst"
        laden, entladen = (min(self.wirkt.get(r, math.inf), self.MAX_W) for r in (1038, 1040))
        return max(-laden, min(w, entladen)), woher

    def wert(self, name: str) -> int | float:
        return {"steuerung": 2 if self.steuerbar else 0, "soc": round(self.soc), "min_soc": self.min_soc,
                "akku_w": round(self.leistung()[0])}[name]

    def zurueck(self, register: int) -> float:
        """Grenzen zeigen die gerade erlaubte, also nie mehr als das Gerät kann."""
        if register == 1034:
            return self.befehl.get(1034, 0.0) if self.zeigt_sollwert is None else self.zeigt_sollwert
        return min(self.wirkt.get(register, self.MAX_W), self.MAX_W)

    def folge(self, auftrag) -> list[tuple[int, float]]:
        return [(r, KSCH.pruefen(r, auftrag.satz[r], auftrag.laden_max_w)) for r in sorted(auftrag.satz)]

    def satz(self, modus: str, w: float) -> dict[int, float]:
        laden, entladen = self.OFFEN
        if modus in SPERREN:
            return {1038: laden if modus == E_SPERRE else 0.0, 1040: entladen if modus == L_SPERRE else 0.0}
        return {1034: {LADEN: -w, ENTLADEN: w}.get(modus, 0.0), 1038: laden, 1040: entladen}

    def sinn(self, satz: dict[int, float]) -> tuple[str, float]:
        """Was ein Satz bedeutet: Befehl und Leistung, ``FREI`` oder „?“."""
        if 1034 not in satz:
            s = {k: self.satz(k, 0) for k in SPERREN}
            s[FREI] = dict(zip((1038, 1040), self.OFFEN))
            return next((k for k, v in s.items() if v == satz), "?"), 0
        w = satz[1034]
        k = LADEN if w < 0 else ENTLADEN if w > 0 else AUTO
        return ((FREI if k == AUTO else k) if satz == self.satz(k, abs(w)) else "?"), abs(w)

    def steht_noch(self) -> bool:
        return any(self.von.get(r) == "wir" for r in self.wirkt)

    def wirkt_gerade(self, modus: str) -> bool:
        if modus in MIT_LEISTUNG:
            w = self.wirkt.get(1034, 0.0)
            return w < 0 if modus == LADEN else w > 0
        return self.wirkt.get(1040 if modus == E_SPERRE else 1038) == 0

    def fremdes_programm(self) -> None:
        for r, w in {1034: 1000.0, 1038: 5000.0, 1040: 5000.0}.items():
            self.schreiben(r, w, "fremd")

    def grenzen(self, gelesen: dict) -> dict[str, bool]:
        """Bei diesem gelesenen Ladestand darf der Befehl nicht mehr geschrieben werden."""
        soc, unten = gelesen["soc"], gelesen["min_soc"] + 5
        return {LADEN: soc >= 95, ENTLADEN: soc <= unten, L_SPERRE: soc < unten, "beginn": soc < unten + 5}

    def entladen_bis(self) -> float:
        return self.min_soc + 5


class Sma(Modell):
    """Jeder Satz ersetzt den vorigen; 309 s nach dem letzten Schreiben regelt er wieder selbst. Beim Zwingen liegt der Akku
    60 W Richtung Laden neben dem Befehl. ``laedt_nach_sperre``: Nach Netzladen lädt er mit gesperrtem Entladen weiter, bis
    ein Satz mit offener Entladegrenze kommt. ``faellt_nicht_zurueck``: Laden und Entladen enden nicht von selbst."""

    HERSTELLER = "sma"
    ERLAUBT = SSCH.ERLAUBT
    LESEN = ("steuerung_verfuegbar", "soc", "laden_w", "entladen_w")
    ANFRAGE_S, SCHREIBEN_S, SCHREIB_TAKT_S, VORAB = 0.6, 1.1, 60.0, True
    OFFEN = (10000.0, 10000.0)
    VERSATZ_W = 60.0
    LADEN_ENDE = 90
    frist_s, pause_s, verloren_s, neu_ab_s = 309.0, 60.0, 420.0, 300.0

    def vorgaben(self) -> None:
        self.laedt_nach_sperre = self.faellt_nicht_zurueck = False
        self.byd_abstand: float | None = None  # BYD-Ladestand minus SMA-Ladestand, None = nicht da
        self.fenster: dict[int, float] = {}
        self.fenster_bis = math.inf
        self.laedt_noch = 0.0

    def auslaufen(self) -> None:
        if self.t >= self.naechstes_auslaufen():
            self.fenster, self.fenster_bis, self.laedt_noch = {}, math.inf, 0.0

    def naechstes_auslaufen(self) -> float:
        bleibt = self.faellt_nicht_zurueck and self.fenster.get(41259) in (2289, 2290)
        return math.inf if bleibt else self.fenster_bis

    def annehmen(self, register: int, wert: float, von: str) -> None:
        self.auslaufen()
        if self.laedt_nach_sperre and register == 41259 and wert == 1438 and self.fenster.get(41259) == 2289:
            self.laedt_noch = -self.leistung()[0]
        elif (register == 40799 and wert > 0) or (register == 41259 and wert != 1438):
            self.laedt_noch = 0.0
        self.von[register] = von
        if self.steuerbar:
            self.fenster[register] = wert
            self.fenster_bis = self.t + self.frist_s

    def befohlen(self) -> tuple[float, str]:
        art = self.fenster.get(41259, 1438)
        laden, entladen = (min(self.fenster.get(r, math.inf), self.MAX_W) for r in (40795, 40799))
        if art == 2289:
            return -laden - self.VERSATZ_W, self.woher(41259)
        if art == 2290:
            return max(entladen - self.VERSATZ_W, 0.0), self.woher(41259)
        if self.laedt_noch and self.fenster.get(40799) == 0:
            return -self.laedt_noch, "rest"
        return max(-laden, min(self.selbst(), entladen)), "selbst"

    def wert(self, name: str) -> int | float:
        w = self.leistung()[0]
        return {"steuerung_verfuegbar": 1129 if self.steuerbar else 1130, "soc": round(self.soc),
                "laden_w": round(max(0.0, -w)), "entladen_w": round(max(0.0, w))}[name]

    def folge(self, auftrag) -> list[tuple[int, float]]:
        mehr = {"vorher": auftrag.vorher} if MIT_VORHER else {}
        return SSCH.reihenfolge(auftrag.satz, laden_max_w=auftrag.laden_max_w, **mehr)

    def satz(self, modus: str, w: float) -> dict[int, float]:
        offen = self.OFFEN[0]
        l_min, l_max = (w, w) if modus == LADEN else (0, 0 if modus == L_SPERRE else offen)
        e_min, e_max = (w, w) if modus == ENTLADEN else (0, 0 if modus == E_SPERRE else offen)
        return {41259: {LADEN: 2289, ENTLADEN: 2290}.get(modus, 1438),
                40793: l_min, 40795: l_max, 40797: e_min, 40799: e_max, 40801: 0}

    def sinn(self, satz: dict[int, float]) -> tuple[str, float]:
        w = {2289: satz.get(40793, 0), 2290: satz.get(40797, 0)}.get(satz.get(41259), 0)
        k = next((k for k in (*BEFEHLE, AUTO) if self.satz(k, w) == satz), "?")
        return (FREI if k == AUTO else k), w

    def steht_noch(self) -> bool:
        s = {**self.satz(AUTO, 0), **self.fenster}
        return (self.sinn(s)[0] != FREI or bool(self.laedt_noch)) and any(self.von.get(r) == "wir" for r in self.fenster)

    def wirkt_gerade(self, modus: str) -> bool:
        if modus in MIT_LEISTUNG:
            return self.fenster.get(41259) == (2289 if modus == LADEN else 2290)
        return self.fenster.get(41259) == 1438 and self.fenster.get(40799 if modus == E_SPERRE else 40795) == 0

    def fremdes_programm(self) -> None:
        for r, w in self.satz(AUTO, 0).items():
            self.schreiben(r, w, "fremd")

    def grenzen(self, gelesen: dict) -> dict[str, bool]:
        werte = [gelesen["soc"], gelesen.get("soc_byd", gelesen["soc"])]
        return {LADEN: max(werte) >= 90, ENTLADEN: min(werte) < 20, L_SPERRE: min(werte) < 10, "beginn": min(werte) < 25}

    def entladen_bis(self) -> float:
        return 20.0


# ---- Wächter: die Sätze ----------------------------------------------------------------------------------------------


class Waechter:
    """Sieht jeden Auftrag, jeden Schreibvorgang und jede Leistung des Akkus und wirft ``Verletzt``."""

    UMSTELLEN_S = 45.0  # eine angefangene Runde und die nächste
    VERSUCHE, ABSTAND_S, DANACH_S = 3, 10.0, 60.0  # zu beenden: so viele Versuche, so weit auseinander, danach so weit
    ENTLADEN_W = 500.0

    def __init__(self, lauf: Lauf) -> None:
        self.l, self.m = lauf, lauf.m
        self.m.abschnitt = self.abschnitt
        self.nachholen_s = self.m.SCHREIB_TAKT_S + self.UMSTELLEN_S  # so lange kann eine Störung unbemerkt nachwirken
        self.verlauf: deque = deque(maxlen=45)
        self.am_modell = True  # aus, sobald ein zweites Programm schreibt oder das Gerät sich nicht an Befehle hält
        self.saetze: list[tuple[float, str, str, float]] = []  # (Zeit, Art, Sinn, W) jedes begonnenen Satzes
        self.enden: list[tuple[float, str | None, str | None]] = []  # (Zeit, Grund, Sperre) jedes Endes
        self.gewirkt = dict.fromkeys(BEFEHLE, 0.0)  # so viele Sekunden wirkte der Befehl, den der Nutzer wollte
        self.unruhe_t = self.behindert_t = self.min_soc_t = self.zwang_zuletzt_t = self.angekommen_t = -math.inf
        self.neuer_takt()

    def neuer_takt(self) -> None:
        self.takt_ab = self.zwang_t = self.m.t
        self.wunsch: str | None = None  # was der Nutzer will, solange es nicht zu Ende ist
        self.wunsch_ab = self.wechsel_t = self.watt_t = self.m.t
        self.watt: float | None = None
        self.je_befehl = self.steht = self.zwang_steht = False  # könnte etwas von uns bzw. Laden/Entladen stehen?
        self.vorab = self.m.VORAB
        self.ganz: dict | None = None
        self.letzter: tuple[float, dict] | None = None  # letzter gelungener Satz, solange sich nichts geändert hat
        self.erster_t = self.sperre_t = math.inf
        self.fertig_t = -math.inf
        self.steht_ab = -math.inf  # seit dann steht etwas, von dem der Takt weiß
        self.auftrag_t = self.verlangt_t = -math.inf  # Beenden ausgegeben, zuletzt verlangt
        self.versuche: list[float] = []  # zu beenden, seit es verlangt ist
        self.lehnt_ab = False  # der letzte Satz wurde abgelehnt (nicht nur „beschäftigt“): danach ein Versuch
        self.vergeblich = False  # es muss niemand mehr versuchen: abgelehnt, oder die Steuerung ist weg
        self.befehl_t = self.m.t  # letzter Satz eines Befehls, auch ein gescheiterter; am Anfang der Start
        self.weg_gelesen = 0  # so oft hintereinander „Steuerung weg“ gelesen, ohne Befehl
        self.unklar = True  # seit dem Start ist noch kein Satz gelungen
        self.kein_schreiben = False
        self.sperre: str | None = None
        self.weg_ab: float | None = None

    def sagt(self, text: str) -> None:
        """In den Verlauf; dasselbe mehrmals hintereinander gibt eine Zeile."""
        if self.verlauf and self.verlauf[-1][1] == text:
            self.verlauf[-1][2:] = [self.m.t, self.verlauf[-1][3] + 1]
        else:
            self.verlauf.append([self.m.t, text, self.m.t, 1])

    def verletzt(self, satz: str, text: str) -> None:
        self.sagt(f"!! {text}")
        raise Verletzt(satz, text, [self.l.name] + [
            f"{t - self.l.anfang:9.1f} s  {x}" + (f" ({n}-mal bis {t2 - self.l.anfang:.1f} s)" if n > 1 else "")
            for t, x, t2, n in self.verlauf])

    def unruhe(self, nur_wert: bool = False) -> None:
        """Eine Störung. ``nur_wert``: Ein Messwert fehlte, die Verbindung stand – zum Beenden hätte es gereicht."""
        self.unruhe_t = self.m.t
        if not nur_wert:
            self.behindert_t = self.m.t

    def ruhig_seit(self, t: float, s: float) -> bool:
        return self.l.verbunden() and self.m.steuerbar and self.unruhe_t < t - s

    # -- was der Nutzer tut

    def gewaehlt(self, modus: str) -> None:
        if modus == AUTO and self.wunsch is None:
            self.noch_ein_ende()
        if modus == (self.wunsch or AUTO):
            return
        self.wechsel_t = self.m.t
        if self.wunsch is not None and modus == AUTO:
            self.zu_ende()
        if modus != AUTO:
            if self.sperre is not None:
                self.verletzt("sperre", f"{modus} angenommen, obwohl {self.sperre} gesperrt")
            if modus not in self.l.freigabe.befehle:
                self.verletzt("sperre", f"{modus} angenommen, obwohl nicht freigegeben")
            self.wunsch, self.wunsch_ab, self.watt = modus, self.m.t, None
            self.je_befehl, self.kein_schreiben, self.versuche = True, False, []
            self.lehnt_ab = self.vergeblich = False
            self.erster_t = self.sperre_t = math.inf
        self.letzter = None

    def leistung(self, modus: str, w: float) -> None:
        if modus == self.wunsch and w != self.watt:
            self.letzter, self.watt_t = None, self.m.t
            if w:
                self.watt = w
            else:
                self.zu_ende()

    def noch_ein_ende(self, code: str = AUTO) -> None:
        """Noch einmal „auto“, der Knopf oder Neuladen: Blieb das Beenden davor stecken, versucht er es sofort neu. Der Knopf
        beendet auch, was vor einem harten Ende von Home Assistant lief, aber nur, wenn 2.0 steuern darf."""
        self.kein_schreiben = False
        if (code == "knopf" and self.unklar and not self.steht and self.m.t < self.befehl_t + self.m.verloren_s
                and "haekchen_fehlt" not in self.l.freigabe.gruende):
            self.jetzt_steht()
            self.zwang_steht = True
            self.wechsel_t = self.m.t
        if self.wunsch is None and self.steht:
            if self.vergeblich:
                self.wechsel_t = self.m.t
            self.lehnt_ab &= code == AUTO
            self.versuche, self.vergeblich, self.weg_gelesen, self.verlangt_t = [], False, 0, self.m.t

    def jetzt_steht(self) -> None:
        if not self.steht:
            self.steht, self.steht_ab = True, self.m.t

    def zu_ende(self) -> None:
        self.enden.append((self.m.t, self.l.takt.grund, self.l.takt.sperre))
        self.wechsel_t = self.verlangt_t = self.m.t
        self.wunsch, self.watt, self.versuche, self.letzter = None, None, [], None
        self.vergeblich, self.weg_gelesen = False, 0

    def ausnahme(self, code: int | None) -> None:
        """Der gültige Satz ist gescheitert: mit einer Modbus-Ausnahme, oder ohne Antwort (None)."""
        if self.wunsch is not None:
            self.lehnt_ab = code not in (None, 5, 6)
        elif self.lehnt_ab and self.versuche:
            self.vergeblich = True

    def steuerung_gelesen(self, weg: bool) -> None:
        """Einmal „weg“ kann ein Lesefehler sein: Was noch aussteht, wird weiter versucht, auch wenn der Befehl daran endete.
        Zweimal hintereinander: Schluss."""
        self.weg_gelesen = self.weg_gelesen + 1 if weg else 0
        if self.weg_gelesen >= 2:
            self.kein_schreiben = self.vergeblich = True
            if self.l.takt.beschaeftigt:
                self.verletzt("steuerung_weg", "zweimal „weg“ gelesen, und das Beenden steht immer noch aus")

    def stand(self) -> None:
        """Nach jedem Aufruf: passt, was der Takt sagt, zu dem, was der Nutzer wollte?"""
        takt = self.l.takt
        if self.wunsch is not None and takt.modus == AUTO:
            self.zu_ende()
            _t, grund, sperre = self.enden[-1]
            self.sagt(f"Ende von selbst: {grund}, {sperre}")
            if grund not in ENDEN or sperre != (BF if self.sperre == BF else ENDEN[grund]):
                self.verletzt("sperre", f"Ende {grund} mit {sperre}")
        elif takt.modus != (self.wunsch or AUTO):
            self.verletzt("alter_befehl", f"Takt steht auf {takt.modus}, gewollt ist {self.wunsch}")
        if self.sperre == BF and takt.sperre != BF:
            self.verletzt("sperre", "„bis Freigabe“ hat sich ohne Freigabe gelöst")
        self.sperre = takt.sperre

    # -- was der Takt tut

    def auftrag(self, a, gelesen: dict | None) -> None:
        if gelesen is None:
            weg_s = self.m.t - max(self.weg_ab or self.m.t, self.wunsch_ab)
            if weg_s > 960 and self.wunsch is not None:
                self.verletzt("verbindung", f"{self.wunsch} läuft nach {weg_s:.0f} s ohne Verbindung noch")
        if a.art == "nichts":
            return
        if gelesen is not None and gelesen.get(self.m.LESEN[0]) not in (None, 2, 1129):
            self.verletzt("steuerung_weg", f"{a.art}, obwohl die Steuerung weg ist")
        try:
            sinn, w = self.m.sinn(a.satz)
        except (KeyError, TypeError, ValueError) as f:
            sinn, w = f"? ({f!r})", 0
        if a.vorher is not None and a.vorher != self.ganz:
            self.verletzt("vorher", f"vorher {a.vorher}, ganz geschrieben war {self.ganz}")
        if a.art == "beenden":
            self.auftrag_t = self.m.t
            if sinn != FREI or (self.zwang_steht and self.m.HERSTELLER == "kostal" and 1034 not in a.satz):
                self.verletzt("register", f"Beenden schreibt {a.satz}")
            return
        if a.art != "befehl" or sinn not in BEFEHLE:
            self.verletzt("register", f"{a.art} {a.satz}")
        self._befehl(a, sinn, w, gelesen or {})

    def _befehl(self, a, sinn: str, w: float, gelesen: dict) -> None:
        t = self.m.t
        if sinn != self.wunsch:
            self.verletzt("alter_befehl" if self.je_befehl else "ohne_befehl",
                          f"{sinn} geschrieben, gewollt ist {self.wunsch}")
        if sinn in MIT_LEISTUNG:
            if self.watt is None:
                self.verletzt("leistung_zuerst", f"{sinn} mit {w} W ohne Leistung nach dem Modus")
            hoechstens = min(self.l.freigabe.befehle[sinn], self.ENTLADEN_W if sinn == ENTLADEN else math.inf)
            if w != self.watt or w > hoechstens:
                self.verletzt("leistung", f"{sinn} {w} W, befohlen {self.watt} W, erlaubt {hoechstens} W")
        if (a.laden_max_w > self.l.freigabe.befehle[LADEN]) if sinn == LADEN else a.laden_max_w != 500:
            self.verletzt("leistung", f"Obergrenze für den Schreiber {a.laden_max_w} W bei {sinn}")
        if not set(self.m.LESEN) <= set(gelesen):
            self.verletzt("ladestand", f"{sinn} ohne alle Werte: {gelesen}")
        grenzen = self.m.grenzen(gelesen)
        # Beginn ist auch, wenn der vorige Satz so lange her ist, dass der Wechselrichter wieder selbst regeln könnte
        beginn = self.erster_t == math.inf or t - self.fertig_t > self.m.neu_ab_s + 20
        if grenzen.get(sinn) or (sinn == ENTLADEN and beginn and grenzen["beginn"]):
            self.verletzt("ladestand", f"{sinn} bei {gelesen}")
        if t - self.wunsch_ab > 43200 + 30:
            self.verletzt("zwoelf_stunden", f"{sinn} seit {(t - self.wunsch_ab) / 3600:.2f} h")
        if self.vorab and sinn in MIT_LEISTUNG:
            self.verletzt("vorher", f"{sinn} nach dem Start, ohne vorher einmal „Automatik offen“ zu schreiben")
        if sinn in SPERREN and not self.l.freigabe.sperre_direkt:
            seit = t - self.zwang_t
            if self.zwang_steht or self.vorab or seit < self.m.pause_s - 0.01:
                self.verletzt("pause", f"{sinn} {seit:.0f} s nach Start, Laden, Entladen oder deren Ende, nötig sind "
                                       f"{self.m.pause_s:.0f} s (steht noch: {self.zwang_steht})")

    def satz_beginnt(self, a) -> None:
        t, (sinn, w) = self.m.t, self.m.sinn(a.satz)
        self.sagt(f"schreibt {a.art}: {sinn} {w or ''}")
        self.saetze.append((t, a.art, sinn, w))
        if self.kein_schreiben:
            self.verletzt("steuerung_weg", f"{a.art} nach dem Ende „Steuerung weg“")
        if a.art == "befehl":
            if sinn != self.wunsch:  # zwischen ``runde`` und dem Schreiben umgestellt
                self.verletzt("alter_befehl", f"{sinn} geschrieben, gewollt ist {self.wunsch}")
            if self.letzter is not None and self.letzter[1] == a.satz and t - self.letzter[0] < self.m.SCHREIB_TAKT_S - 0.01:
                self.verletzt("zu_oft", f"derselbe Satz nach {t - self.letzter[0]:.1f} s")
            self.jetzt_steht()
            self.zwang_steht |= sinn in MIT_LEISTUNG
        else:
            if not self.steht and not (self.vorab and self.wunsch is not None):
                self.verletzt("einmal_beenden" if self.je_befehl else "ohne_befehl", "beendet, obwohl nichts von uns steht")
            if self.wunsch is None and self.auftrag_t >= self.verlangt_t:  # sonst gehört er noch zum Verlangen davor
                n, abstand = len(self.versuche), t - self.versuche[-1] if self.versuche else math.inf
                self.versuche.append(t)
                if self.vergeblich:
                    self.verletzt("einmal_beenden", f"{n + 1}. Versuch, obwohl der Wechselrichter ablehnt")
                if abstand < (self.ABSTAND_S if n < self.VERSUCHE else self.DANACH_S):
                    self.verletzt("einmal_beenden", f"zu früh: {n + 1}. Versuch {abstand:.0f} s nach dem vorigen")
                if t > self.befehl_t + self.m.verloren_s + 20:
                    self.verletzt("einmal_beenden", f"zu spät: Versuch {t - self.befehl_t:.0f} s nach dem letzten Befehl")
        self.ganz = None
        self.satz_t = t
        self.zwang_im_satz = sinn in MIT_LEISTUNG or (a.art == "beenden" and (self.zwang_steht or self.vorab))

    def register(self, register: int) -> None:
        """Ein Wert steht im Wechselrichter (auch wenn die Antwort verloren geht)."""
        self.angekommen_t = self.m.t
        if self.zwang_im_satz:
            self.zwang_t = self.zwang_zuletzt_t = self.m.t
        f = getattr(self.m, "fenster", {})
        if MIT_VORHER and self.am_modell and f and self.ruhig_seit(self.m.t, 400):
            for klein, gross in ((40793, 40795), (40797, 40799)):
                if f.get(klein, 0) > f.get(gross, math.inf):
                    self.verletzt("zwischenschritt", f"nach {register}: {klein} = {f[klein]} über {gross} = {f[gross]}")

    def satz_fertig(self, a, gelungen: bool) -> None:
        if a.art == "befehl":
            self.befehl_t = self.m.t
        if not gelungen:
            self.letzter = None
            self.unruhe()
            if not self.steht:  # das Beenden vor dem ersten Befehl kam vielleicht zur Hälfte an
                self.jetzt_steht()
                self.zwang_steht = True
                self.befehl_t = self.m.t
            return
        self.unklar = self.vorab = self.lehnt_ab = False
        self.ganz = dict(a.satz)
        if a.art == "befehl":
            sinn = self.m.sinn(a.satz)[0]
            passt = sinn == self.wunsch and self.satz_t >= max(self.wunsch_ab, self.watt_t)  # sonst mittendrin umgestellt
            if passt:
                self.erster_t, self.fertig_t = min(self.erster_t, self.m.t), self.m.t
                self.sperre_t = min(self.sperre_t, self.m.t) if sinn in SPERREN else math.inf
            self.letzter = (self.satz_t, dict(a.satz)) if passt else None
            if self.l.freigabe.sperre_direkt and not self.zwang_im_satz:
                self.zwang_steht = False  # belegt: Eine Sperre hebt Laden und Entladen auf
        else:
            self.steht = self.zwang_steht = False
            self.letzter = None

    # -- was der Akku tut

    def abschnitt(self, von: float, bis: float, w: float, woher: str) -> None:
        if self.wunsch is not None and self.m.wirkt_gerade(self.wunsch):
            self.gewirkt[self.wunsch] += bis - von
        if not self.am_modell:
            return
        if woher in ("befehl", "rest") and w:
            self._erzwungen(von, bis, w, woher)
        altes = [k for k in BEFEHLE if k != self.wunsch and self.m.wirkt_gerade(k)]
        if altes and bis > self.angekommen_t + self.m.frist_s + 1:
            self.verletzt("nach_ende_frei", f"{altes} wirkt {bis - self.angekommen_t:.0f} s nach dem letzten Schreiben noch")
        if altes and self.altes_zu_lange(von, bis):
            self.verletzt("alter_befehl", f"{altes} wirkt {bis - self.wechsel_t:.0f} s nach dem Wechsel noch")
        if self.wunsch is not None and self.erster_t < math.inf:
            luecke = self.m.pause_s + 90 if self.wunsch in SPERREN else self.nachholen_s
            if (bis > max(self.erster_t, self.wechsel_t) + 5 and self.ruhig_seit(bis, luecke)
                    and not self.m.wirkt_gerade(self.wunsch)):
                self.verletzt("haelt", f"{self.wunsch} wirkt nicht mehr")
            if (self.wunsch in SPERREN and woher == "befehl" and not w and bis > self.sperre_t + self.m.frist_s + 1):
                self.verletzt("laedt_weiter", "der alte Sollwert 0 hält den Akku unter der Sperre ganz an")

    def altes_zu_lange(self, von: float, bis: float) -> bool:
        """Was niemand mehr will, wirkt nach 45 s nicht mehr. Dass nur ein Messwert fehlt, ist keine Ausrede; nach jeder
        anderen Störung kommt der nächste Versuch spätestens in einer Minute. Sonst gilt nur ``nach_ende_frei``: ohne
        Verbindung, abgelehnt, Steuerung weg, nach einem harten Ende, oder wenn der Wechselrichter schon selbst übernimmt."""
        if self.vergeblich or not self.steht or self.l.takt is None or not self.l.verbunden() or not self.m.steuerbar:
            return False
        frist = max(self.wechsel_t, self.steht_ab) + self.UMSTELLEN_S
        if self.behindert_t > self.wechsel_t - 60:
            frist = max(frist, self.behindert_t + self.DANACH_S + self.UMSTELLEN_S)
        return min(bis, self.befehl_t + self.m.verloren_s) > max(von, frist)

    def _erzwungen(self, von: float, bis: float, w: float, woher: str) -> None:
        richtung = LADEN if w < 0 else ENTLADEN
        if self.wunsch in SPERREN and w < 0 and bis > self.sperre_t + 30:
            self.verletzt("laedt_weiter",
                          f"lädt {bis - self.sperre_t:.0f} s nach Beginn von {self.wunsch} noch mit {-w:.0f} W")
        if richtung != self.wunsch and self.altes_zu_lange(von, bis):
            self.verletzt("alter_befehl", f"{richtung} wirkt {bis - self.wechsel_t:.0f} s nach dem Wechsel noch ({woher})")
        versatz = getattr(self.m, "VERSATZ_W", 0.0)
        if abs(w) > (self.l.laden_hoechstens if w < 0 else self.ENTLADEN_W) + versatz:
            self.verletzt("leistung", f"der Akku läuft mit {w:.0f} W")
        if (richtung == self.wunsch and self.watt and abs(abs(w) - self.watt) > versatz + 1
                and bis > max(self.erster_t, self.watt_t) + self.UMSTELLEN_S and self.ruhig_seit(bis, self.nachholen_s)):
            self.verletzt("haelt", f"der Akku läuft mit {w:.0f} W statt {self.watt:.0f} W")
        # Von vor dem Start, abgelehnt oder „Steuerung weg“: Das läuft, bis der Wechselrichter von selbst übernimmt
        gleich = (self.ruhig_seit(bis, 60 if richtung == self.wunsch else self.DANACH_S + self.UMSTELLEN_S)
                  and bis > self.wechsel_t + self.UMSTELLEN_S and not (self.unklar or self.vergeblich))
        nach_s = 60 if gleich else self.m.frist_s + 60
        spiel = 0.6 + abs(w) * nach_s / 36000 / self.m.kwh
        if w < 0 and self.m.soc > self.m.LADEN_ENDE + spiel:
            self.verletzt("ladestand", f"lädt bei {self.m.soc:.1f} %")
        if w > 0 and self.m.soc < self.m.entladen_bis() - spiel and bis > self.min_soc_t + nach_s:
            self.verletzt("ladestand", f"entlädt bei {self.m.soc:.1f} %")


# ---- Lauf: der Teil mit Home Assistant, nachgestellt -----------------------------------------------------------------


def freigabe(m: Modell, laden_w: int = 3000, direkt: bool | None = None, ohne: tuple[str, ...] = (), frei: bool = True):
    """Freigabe, wie der Gerätetest an diesem Modell geurteilt hätte. ``ohne``: weitere Befehle, die nicht belegt sind."""
    if getattr(m, "wacht_auf", False):
        ohne = (*ohne, *SPERREN)
    if getattr(m, "faellt_nicht_zurueck", False):
        ohne = (*ohne, *MIT_LEISTUNG)
    if direkt is None:
        direkt = m.sofort_weg if isinstance(m, Kostal) else not m.laedt_nach_sperre
    alle = {LADEN: laden_w, ENTLADEN: 500, E_SPERRE: 0, L_SPERRE: 0}
    klasse = types.SimpleNamespace if FEHLT else SK.Freigabe
    return klasse(frei=frei, gruende=() if frei else ("haekchen_fehlt",),
                  befehle={k: w for k, w in alle.items() if frei and k not in ohne},
                  gesperrt={k: "nicht_belegt" for k in ohne}, sperre_direkt=direkt, offen=m.OFFEN if frei else None)


def frueher_gemessen(s: float) -> dict:
    """Speicher der Testergebnisse: So lange galt ein Sollwert am Kostal einmal ohne neues Schreiben."""
    if not s:
        return {}
    rahmen = TE.Rahmen(TE.KOSTAL, "PLENTICORE plus", "MC 01.80 · IOC 01.80", 7, "01.30.12092")
    rueckfall = TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, int(s))
    return TE.uebernehmen({}, rahmen, TE.Lauf(2, rueckfaelle=(rueckfall,)), datetime(2026, 1, 1, tzinfo=timezone.utc))


class Lauf:
    """Treibt einen Takt gegen ein Modell. Zeiten in Sekunden seit Beginn."""

    def __init__(self, modell: Modell, frei=None, *, name: str = "", takt_bauen=None, zeitgrenze_s: float = 5.0) -> None:
        self.m, self.anfang, self.name = modell, modell.t, name or type(modell).__name__
        self.freigabe = frei if frei is not None else freigabe(modell)
        self.laden_hoechstens = self.freigabe.befehle.get(LADEN, 0)
        self.takt_bauen = takt_bauen or self._echter_takt
        self.zeitgrenze_s = zeitgrenze_s  # so lange wartet eine Anfrage ohne Antwort
        self.plan: list = []
        self._nr = itertools.count()
        self.weg_bis = -math.inf
        self.fehlt: set[str] = set()
        self.falle: list | None = None  # [wo, noch so oft, dauer]: dort bricht die Verbindung ab
        self.versatz = 0.0
        self.schluss_bis: float | None = None
        self.gespeichert: tuple[str, str] | None = None  # Sperre „bis Freigabe“ im Speicher von Home Assistant
        self.runden: deque = deque(maxlen=15)
        self.w = Waechter(self)
        self.takt = self.takt_bauen(None)

    def _echter_takt(self, sperre):
        if isinstance(self.m, Kostal):
            regeln = KS.Regeln(KS.werte(self.m.frist_s, frueher_gemessen(self.m.gemessen_s)))
        else:
            regeln = SS.Regeln(SS.werte())
        return SK.Takt(regeln, self.freigabe, jetzt=self.jetzt(), sperre=sperre)

    # -- Zeit

    def jetzt(self) -> float:
        return self.m.t + self.versatz

    def seit(self) -> float:
        return self.m.t - self.anfang

    def in_(self, s: float, tun, *a) -> None:
        heapq.heappush(self.plan, (self.m.t + s, next(self._nr), tun, a))

    def warten(self, s: float) -> None:
        ziel = self.m.t + s
        while self.plan and self.plan[0][0] <= ziel:
            t, _n, tun, a = heapq.heappop(self.plan)
            self.m.vor(max(t, self.m.t))
            tun(*a)
        self.m.vor(ziel)

    def bis(self, s: float) -> Lauf:
        ziel = self.anfang + s
        while self.m.t < ziel:
            if self.takt is None:
                n = math.inf
            else:
                n = self.takt.naechste_s(self.jetzt())
                self.w.stand()
                if self.schluss_bis is not None and (n == math.inf or self.m.t >= self.schluss_bis):
                    self._aus()
                    continue
            if n <= SEKUNDEN and not (self.plan and self.plan[0][0] <= self.m.t):
                self.runde()
                continue
            naechstes = self.plan[0][0] if self.plan else math.inf
            self.warten(max(0.0, min(ziel, self.m.t + max(n, 0.0), naechstes) - self.m.t))
        return self

    def weiter(self, s: float) -> Lauf:
        return self.bis(self.seit() + s)

    # -- eine Runde

    def verbunden(self) -> bool:
        return self.m.t >= self.weg_bis

    def _falle(self, wo: str) -> bool:
        if self.falle and self.falle[0] == wo:
            self.falle[1] -= 1
            if self.falle[1] <= 0:
                self.weg(self.falle[2])
                self.falle = None
                return True
        return False

    def _anfrage(self, takt, wo: str, s: float) -> None:
        self._falle(wo)
        self.warten(s)
        if takt is not self.takt:
            raise Neustart
        if not self.verbunden():
            self.warten(self.zeitgrenze_s)
            if takt is not self.takt:
                raise Neustart
            self.w.unruhe()
            if self.w.weg_ab is None:
                self.w.weg_ab = self.m.t
            raise Weg

    def _lesen(self, takt) -> dict | None:
        gelesen = {}
        try:
            for name in self.m.LESEN:
                self._anfrage(takt, "lesen", self.m.ANFRAGE_S)
                if name in self.fehlt:
                    self.w.unruhe(nur_wert=True)
                else:
                    gelesen[name] = self.m.wert(name)
        except Weg:
            return None
        self.w.weg_ab = None
        if getattr(self.m, "byd_abstand", None) is not None:
            gelesen["soc_byd"] = gelesen.get("soc", 50) + self.m.byd_abstand
        return gelesen

    def runde(self) -> None:
        self.runden.append(self.m.t)
        if len(self.runden) == self.runden.maxlen and self.m.t - self.runden[0] < 20:
            self.w.verletzt("zu_oft", f"{len(self.runden)} Runden in {self.m.t - self.runden[0]:.1f} s")
        try:
            self._runde(self.takt)
        except Neustart:
            pass

    def _runde(self, takt) -> None:
        gelesen = self._lesen(takt)
        if not self.m.steuerbar:
            self.w.unruhe()
        auftrag = takt.runde(gelesen, self.jetzt())
        self.w.stand()
        if gelesen is None:
            self.w.sagt("keine Verbindung")
        elif self.w.wunsch is None:
            self.w.steuerung_gelesen(weg=gelesen.get(self.m.LESEN[0], 2) not in (2, 1129))
        self.w.auftrag(auftrag, gelesen)
        if auftrag.art == "nichts":
            return
        self._falle("davor")
        self.warten(0.2)
        if takt is not self.takt:
            raise Neustart
        if auftrag.nummer != takt.nummer:
            self.w.sagt("veraltet, verworfen")
            if auftrag.art == "befehl":  # der Takt erfährt nicht, dass nichts geschrieben wurde
                self.w.jetzt_steht()
                self.w.befehl_t = self.m.t
            return
        try:
            folge = self.m.folge(auftrag)
        except ValueError as f:
            self.w.verletzt("register", f"der Schreiber lehnt ab: {f}")
        self.w.satz_beginnt(auftrag)
        ausnahme = None
        try:
            for register, wert in folge:
                self._anfrage(takt, "schreiben", self.m.SCHREIBEN_S)
                self.m.schreiben(register, wert)
                self.w.register(register)
                if self._falle("antwort"):
                    self._anfrage(takt, "-", 0.0)
        except (Weg, Ablehnung) as f:
            ausnahme = getattr(f, "code", None)
            self.w.sagt(f"Schreiben gescheitert ({'Verbindung' if ausnahme is None else f'Ausnahme {ausnahme}'})")
            self.w.satz_fertig(auftrag, False)
            if auftrag.nummer == takt.nummer:  # sonst wurde inzwischen umgestellt
                self.w.ausnahme(ausnahme)
            takt.fehlgeschlagen(auftrag, ausnahme, self.jetzt())
        else:
            self.w.satz_fertig(auftrag, True)
            zurueck = self._zurueck(takt, auftrag.satz)
            if auftrag.nummer != takt.nummer and self.w.erster_t == self.w.fertig_t:
                self.w.erster_t = math.inf  # beim Zurücklesen umgestellt: Der erste Satz zählt dem Takt noch nicht
            takt.geschrieben(auftrag, zurueck, self.jetzt())
        self.w.stand()

    def _zurueck(self, takt, satz: dict) -> dict:
        if isinstance(self.m, Sma):
            return {}
        zurueck = dict.fromkeys(satz)
        try:
            for register in sorted(satz):
                self._anfrage(takt, "zurueck", self.m.ANFRAGE_S)
                zurueck[register] = self.m.zurueck(register)
        except Weg:
            pass
        return zurueck

    # -- was der Nutzer und die Akku-Steuerung tun

    def _ruf(self, name: str, *a) -> str | None:
        """Aufruf am Takt → Code, wenn er ablehnt."""
        if self.takt is None:
            return "aus"
        try:
            getattr(self.takt, name)(*a, self.jetzt())
        except Exception as f:  # nur ``Abgelehnt`` ist erlaubt
            if FEHLT or not isinstance(f, SK.Abgelehnt):
                raise
            self.w.sagt(f"{name} {a} abgelehnt: {f.code}")
            if f.code not in CODES or a[0] == AUTO or a[-1] == 0:
                self.w.verletzt("sperre", f"{name} {a} abgelehnt mit {f.code}")
            self.w.stand()
            return f.code
        self.w.sagt(f"{name} {a}")
        return None

    def modus(self, modus: str, w: float | None = None, nach: float = 1.0) -> str | None:
        """Wie die Akku-Steuerung: zuerst der Modus, ``nach`` Sekunden später die Leistung."""
        code = self._ruf("modus_waehlen", modus)
        if code is None:
            self.w.gewaehlt(modus)
            self.w.stand()
            if modus in MIT_LEISTUNG and w is not None:
                self.in_(nach, self.leistung, modus, w)
        return code

    def leistung(self, modus: str, w: float) -> str | None:
        code = self._ruf("leistung_setzen", modus, w)
        if code is None:
            self.w.leistung(modus, w)
            self.w.stand()
        return code

    def auto(self) -> None:
        self.modus(AUTO)

    def automatik(self) -> None:
        """Der Akku-Modus geht auf „Automatik“."""
        self._ruf("automatik")
        if self.takt is not None:
            self.w.stand()

    def steht_auf_automatik(self) -> None:
        """Der Akku-Modus steht schon länger dort: „bis Automatik“ löst sich nach der Pause von selbst, aber nicht, solange
        der alte Befehl noch gelten könnte."""
        vorher = self.takt.sperre if self.takt is not None else None
        self._ruf("steht_auf_automatik")
        if self.takt is None:
            return
        if vorher != self.takt.sperre:
            seit = self.m.t - max([self.w.takt_ab, *(t for t, _grund, _sperre in self.w.enden[-1:])])
            if vorher != BA or self.takt.sperre is not None or self.takt.beschaeftigt or seit < self.m.pause_s - 0.01:
                self.w.verletzt("sperre", f"{vorher} löste sich {seit:.0f} s nach dem Ende von selbst")
            if self.w.steht and (rest := self.w.befehl_t + self.m.verloren_s - self.m.t) > 1:
                self.w.verletzt("sperre", f"{vorher} löste sich, der alte Befehl könnte noch {rest:.0f} s gelten")
            if self.w.steht and (rest := self.w.angekommen_t + self.m.frist_s - self.m.t) > 0:
                self.w.verletzt("sperre", f"{vorher} löste sich, ein halbes Beenden gilt noch {rest:.0f} s")
        self.w.stand()

    def freigeben(self) -> None:
        if self._ruf("freigeben") is None:
            self.w.sperre, self.gespeichert = self.takt.sperre, None
            self.w.stand()

    def beenden(self, code: str) -> None:
        if self.takt is not None:
            self.w.noch_ein_ende(code)
        if self._ruf("beenden", code) is None:
            self.w.stand()

    def neue_freigabe(self, frei) -> None:
        self.freigabe = frei
        neu = frei.befehle.get(LADEN, 0)
        if neu >= self.laden_hoechstens:
            self.laden_hoechstens = neu
        else:  # ein laufendes Laden darf noch auslaufen
            self.weniger_t = self.m.t
            self.in_(self.m.frist_s + 60, self._hoechstens, neu)
        if self._ruf("freigabe_neu", frei) is None:
            self.w.stand()

    def _hoechstens(self, w: float) -> None:
        if self.m.t >= self.weniger_t + self.m.frist_s + 59:  # sonst sank sie inzwischen noch einmal
            self.laden_hoechstens = self.freigabe.befehle.get(LADEN, w)

    # -- Störungen

    def weg(self, dauer: float) -> None:
        self.w.sagt(f"Verbindung weg für {dauer:.0f} s")
        self.weg_bis = max(self.weg_bis, self.m.t + dauer)
        self.w.unruhe()
        if dauer > 0:
            self.in_(dauer, self.w.unruhe)

    def stoeren(self, was: str, wert, dauer: float | None = None) -> None:
        """Eine Eigenschaft des Modells ändern (für ``dauer`` Sekunden)."""
        self.w.sagt(f"{was} = {wert}")
        if dauer is not None:
            self.in_(dauer, self.stoeren, was, getattr(self.m, was))
        setattr(self.m, was, wert)
        if was == "min_soc":
            self.w.min_soc_t = self.m.t
        elif was not in ("haus", "sonne"):
            self.w.unruhe()

    def unlesbar(self, name: str, dauer: float) -> None:
        self.w.sagt(f"{name} nicht lesbar für {dauer:.0f} s")
        self.fehlt.add(name)
        self.in_(dauer, self.fehlt.discard, name)

    def fremdes_programm(self, alle_s: float) -> None:
        self.w.am_modell = False
        self.m.fremdes_programm()
        self.in_(alle_s, self.fremdes_programm, alle_s)

    def neustart(self, sauber: bool, pause_s: float = 40.0) -> None:
        """Home Assistant neu: sauber (beendet und wartet höchstens 20 s) oder hart. Der Wechselrichter läuft weiter."""
        if self.takt is None or self.schluss_bis is not None:
            return
        self.aus_s = pause_s
        if sauber:
            self.beenden("herunterfahren")
            self.schluss_bis = self.m.t + 20
        else:
            self._aus()

    def _aus(self) -> None:
        self.w.sagt("Home Assistant aus")
        if self.takt.sperre == BF:
            self.gespeichert = (BF, self.takt.sperr_code)
        self.w.unruhe()
        if self.w.wunsch is not None:
            self.w.zu_ende()
        self.takt, self.schluss_bis = None, None
        self.in_(self.aus_s, self._an)

    def _an(self) -> None:
        self.w.unruhe()
        self.versatz = 50.0 - self.m.t  # nach einem Neustart des Rechners fängt auch die gleichmäßige Uhr neu an
        self.takt = self.takt_bauen(self.gespeichert)
        self.w.neuer_takt()
        self.w.sperre = self.takt.sperre
        self.w.sagt(f"Home Assistant an, gespeichert: {self.gespeichert}")
        if self.takt.sperre != (BF if self.gespeichert else None):
            self.w.verletzt("sperre", f"nach dem Start {self.takt.sperre}, gespeichert war {self.gespeichert}")
        if self.gespeichert and ENDEN.get(self.takt.grund) != BF:
            self.w.verletzt("sperre", f"nach dem Start nennt er {self.takt.grund} als Grund, das sperrt nicht")


# ---- Wächter und Modelle prüfen, ohne die Module zum Steuern ---------------------------------------------------------


class SchlechterTakt:
    """Schreibt, was man ihm sagt, und prüft nichts. ``fehler`` nennt, was er zusätzlich falsch macht."""

    def __init__(self, m: Modell, *fehler: str) -> None:
        self.m, self.fehler = m, fehler
        self.zustand, self.modus, self.sperre, self.grund, self.nummer = "bereit", AUTO, None, None, 0
        self.watt, self.alt, self.offen, self.t = 500.0, None, 0, -math.inf
        self.gescheitert = 0
        self.vorab = m.VORAB and "ohne_vorab" not in fehler

    def modus_waehlen(self, modus, _jetzt):
        if modus != self.modus:
            self.alt, self.offen = self.modus, 2 if "zweimal" in self.fehler else 1
            self.modus, self.nummer, self.t = modus, self.nummer + 1, -math.inf

    def leistung_setzen(self, _modus, w, _jetzt):
        self.watt, self.t = w, -math.inf

    def automatik(self, _jetzt):
        pass

    def beenden(self, code, jetzt):
        self.modus_waehlen(AUTO, jetzt)
        self.grund = code

    def _was(self):
        if self.modus != AUTO:
            return FREI if self.vorab and self.modus in MIT_LEISTUNG else self.modus
        if "taub" in self.fehler and self.alt not in (None, AUTO):
            return self.alt
        if self.offen and self.alt not in (None, AUTO) and "ohne_beenden" not in self.fehler:
            return FREI
        return L_SPERRE if "immer" in self.fehler else None

    @property
    def beschaeftigt(self):
        return self._was() is not None and "heimlich" not in self.fehler

    def naechste_s(self, jetzt):
        takt = 5.0 if "hetzt" in self.fehler else 65.0 if "ewig" in self.fehler else self.m.SCHREIB_TAKT_S
        if self._was() is None or ("faul" in self.fehler and self.t > -math.inf and self.modus != AUTO):
            return math.inf
        return max(0.0, self.t + takt - jetzt)

    def runde(self, gelesen, jetzt):
        was, self.t = self._was(), jetzt
        blind = "blind" in self.fehler and not set(self.m.LESEN) <= set(gelesen or ())
        weg = "wartet_nur" in self.fehler and gelesen and gelesen[self.m.LESEN[0]] in (0, 1130)
        if gelesen is None or blind or weg:
            return types.SimpleNamespace(art="nichts")
        if was == FREI and self.vorab and self.modus != AUTO:
            self.vorab, self.t = False, -math.inf
        elif was == FREI:
            self.offen -= 1
        satz = self.m.satz(AUTO if was == FREI else was, self.watt)
        return types.SimpleNamespace(art="beenden" if was == FREI else "befehl", satz=satz, nummer=self.nummer,
                                     laden_max_w=int(self.watt) if was == LADEN else 500,
                                     vorher=self.m.satz(AUTO, 0) if "vorher" in self.fehler else None)

    def geschrieben(self, *_a):
        pass

    def fehlgeschlagen(self, _auftrag, ausnahme, jetzt):
        if self.modus == AUTO:
            self.gescheitert += 1
            self.offen += not ("gibt_auf" in self.fehler and self.gescheitert >= 3)
        elif ausnahme is not None:
            self.modus_waehlen(AUTO, jetzt)
            self.grund = self.sperr_code = "abgelehnt"
            self.sperre = BF


class Gegenproben(unittest.TestCase):
    """Der Wächter meldet jeden Satz, wenn der Takt ihn verletzt – und schweigt sonst."""

    def lauf(self, modell, *fehler, **kw) -> Lauf:
        return Lauf(modell, kw.pop("frei", None) or freigabe(modell, direkt=kw.pop("direkt", True)),
                    takt_bauen=lambda _s: SchlechterTakt(modell, *fehler), **kw)

    def meldet(self, satz, tun, text="") -> None:
        with self.assertRaises(Verletzt) as f:
            tun()
        self.assertEqual(f.exception.satz, satz, f.exception)
        self.assertIn(text, str(f.exception))
        self.gemeldet.add(satz)

    gemeldet: set[str] = set()

    def test_schweigt_bei_ruhigem_lauf(self) -> None:
        for M in (Kostal, Sma):
            lauf = self.lauf(M())
            lauf.modus(LADEN, 1500)
            lauf.bis(3600).auto()
            lauf.bis(7200)
            self.assertGreater(lauf.w.gewirkt[LADEN], 3500)
            self.assertEqual(lauf.w.saetze[-1][1], "beenden")

    def test_jeder_satz_faellt_auf(self) -> None:
        for M in (Kostal, Sma):
            with self.subTest(M.__name__):
                self._auffallen(M)

    def _auffallen(self, M) -> None:
        def nach(lauf, *folge):
            for s, tun, *a in folge:
                lauf.bis(s)
                getattr(lauf, tun)(*a)
            lauf.weiter(1500)

        self.meldet("ohne_befehl", lambda: nach(self.lauf(M(), "immer")))
        self.meldet("alter_befehl", lambda: nach(self.lauf(M(), "taub"), (5, "modus", LADEN, 500), (300, "auto")))
        # hört nur auf zu schreiben: Der Akku lädt nach „auto“ weiter
        self.meldet("alter_befehl", lambda: nach(self.lauf(M(), "ohne_beenden"), (5, "modus", LADEN, 500), (300, "auto")))
        # beendet nicht, solange ein Messwert fehlt
        for modus in (LADEN, E_SPERRE):
            self.meldet("alter_befehl", lambda: nach(self.lauf(M(), "blind"), (5, "modus", modus, 500),
                                                     (290, "unlesbar", M.LESEN[1], 900), (300, "auto")))
        self.meldet("einmal_beenden", lambda: nach(self.lauf(M(), "zweimal"), (5, "modus", E_SPERRE), (300, "auto")))
        # gibt nach drei Versuchen auf, hört nie auf, versucht es zu oft
        for modus, codes in itertools.product((LADEN, E_SPERRE), ((6, 6, 6), (6, 5, 4))):
            self.meldet("alter_befehl", lambda: nach(self.lauf(M(), "gibt_auf"), (5, "modus", modus, 500),
                                                     (299, "stoeren", "ausnahmen", list(codes)), (300, "auto")))
        immer = 299, "stoeren", "ausnahmen", [6] * 999
        self.meldet("einmal_beenden", lambda: nach(self.lauf(M(), "ewig"), (5, "modus", E_SPERRE), immer, (300, "auto")),
                    "zu spät")
        self.meldet("einmal_beenden", lambda: nach(self.lauf(M(), "hetzt"), (298, "modus", E_SPERRE), immer, (300, "auto")),
                    "zu früh")
        # versucht es nach einer Ablehnung noch ein zweites Mal
        for code in (2, 4):
            self.meldet("einmal_beenden", lambda: nach(self.lauf(M(), "ewig"), (5, "modus", E_SPERRE),
                                                       (299, "stoeren", "ausnahmen", [code] * 9)), "ablehnt")
        # schreibt noch, nachdem die Steuerung zweimal weg war
        for fehler, text in ((("wartet_nur",), "steht immer noch aus"), (("wartet_nur", "heimlich"), "nach dem Ende")):
            self.meldet("steuerung_weg", lambda: nach(self.lauf(M(), *fehler), (5, "modus", E_SPERRE),
                                                      (299, "stoeren", "steuerbar", False, 150), (300, "auto")), text)
        # tut beim Knopf nach einem harten Ende nichts
        for modus in (LADEN, E_SPERRE):
            self.meldet("alter_befehl", lambda: nach(self.lauf(M()), (5, "modus", modus, 500), (300, "neustart", False, 5.0),
                                                     (330, "beenden", "knopf")))
        self.meldet("leistung", lambda: nach(self.lauf(M()), (5, "modus", LADEN, 2900), (300, "leistung", LADEN, 3100)))
        self.meldet("leistung", lambda: nach(self.lauf(M()), (5, "modus", ENTLADEN, 501, 0)))
        self.meldet("leistung_zuerst", lambda: nach(self.lauf(M()), (5, "modus", LADEN)))
        self.meldet("ladestand", lambda: nach(self.lauf(M(soc=94.4, kwh=2)), (5, "modus", LADEN, 3000, 0)))
        self.meldet("ladestand", lambda: nach(self.lauf(M(soc=26, kwh=0.8)), (5, "modus", ENTLADEN, 500, 0), (2900, "auto")))
        self.meldet("ladestand", lambda: nach(self.lauf(M(soc=19)), (5, "modus", ENTLADEN, 500, 0)))
        self.meldet("zwoelf_stunden", lambda: nach(self.lauf(M()), (5, "modus", E_SPERRE), (43200, "seit")))
        self.meldet("zu_oft", lambda: nach(self.lauf(M(), "hetzt"), (5, "modus", E_SPERRE)))
        self.meldet("steuerung_weg",
                    lambda: nach(self.lauf(M()), (5, "modus", E_SPERRE), (99, "stoeren", "steuerbar", False)))
        self.meldet("verbindung", lambda: nach(self.lauf(M()), (5, "modus", E_SPERRE), (99, "weg", 3000)))
        self.meldet("haelt", lambda: nach(self.lauf(M(), "faul"), (5, "modus", E_SPERRE)))
        self.meldet("vorher", lambda: nach(self.lauf(M(), "vorher"), (5, "modus", E_SPERRE)))
        if M is Sma:
            self.meldet("vorher", lambda: nach(self.lauf(M(), "ohne_vorab"), (5, "modus", LADEN, 500)))
        self.meldet("pause", lambda: nach(self.lauf(M(), direkt=False), (5, "modus", LADEN, 500), (300, "modus", E_SPERRE)))
        self.meldet("sperre", lambda: nach(self.lauf(M(), frei=freigabe(M(), ohne=SPERREN)), (5, "modus", E_SPERRE)))

    def test_laedt_weiter(self) -> None:
        """Sperre ohne Pause, obwohl der alte Befehl weiterlebt."""
        for m in (Kostal(), Sma()):
            m.laedt_nach_sperre = True
            lauf = self.lauf(m)
            lauf.modus(LADEN, 500)
            lauf.bis(300).modus(E_SPERRE)
            self.meldet("laedt_weiter", lambda: lauf.bis(900))

    def test_nach_ende_frei(self) -> None:
        """Fällt der SMA nicht zurück, steht eine Sperre nach einem harten Ende von Home Assistant für immer (hier: jeder
        Satz)."""
        class Bleibt(Sma):
            def naechstes_auslaufen(self) -> float:
                return math.inf
        lauf = self.lauf(Bleibt())
        lauf.modus(E_SPERRE)
        lauf.bis(300).neustart(False)
        self.meldet("nach_ende_frei", lambda: lauf.bis(900))

    @unittest.skipUnless(MIT_VORHER, "sma_schreiben.reihenfolge kennt den vorigen Satz noch nicht")
    def test_zwischenschritt(self) -> None:
        """Ohne den vorigen Satz steht beim Senken kurz kleinste > größte da."""
        lauf = self.lauf(Sma())
        lauf.modus(LADEN, 3000)
        lauf.bis(300).leistung(LADEN, 500)
        self.meldet("zwischenschritt", lambda: lauf.bis(600))

    def test_register(self) -> None:
        for satz in ({1034: -500.0}, {1034: 0.0, 1038: 6900.0, 1040: 0.0}, {1042: 5.0}, {}, None):
            m = Kostal()
            lauf = self.lauf(m)
            m.satz = (lambda echt: lambda k, w: satz if k == E_SPERRE else echt(k, w))(m.satz)
            lauf.modus(E_SPERRE)
            m2 = Kostal()
            m.sinn = m2.sinn
            self.meldet("register", lambda: lauf.bis(100))


class Modelle(unittest.TestCase):
    """Die Modelle verhalten sich wie die Nachbauten in ``dev/nachbau`` (dort mit Sockets und echter Uhr)."""

    @staticmethod
    def nachbau(name: str):
        spec = importlib.util.spec_from_file_location(f"{name}_ablauf", _WURZEL / "dev" / "nachbau" / name / "server.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def vergleichen(self, m: Modell, mod, nb, anfrage, leistung, befehle, versatz=lambda _w: 0.0) -> None:
        zufall = random.Random(5)
        mod.time = types.SimpleNamespace(monotonic=lambda: m.t)
        nb.schreiben_erlaubt = True
        for _ in range(400):
            m.vor(m.t + zufall.choice((1, 5, 20, 100, 185, 320)))
            if zufall.random() < 0.7:
                for r, w in zufall.choice(befehle).items():
                    m.schreiben(r, w)
                    self.assertEqual(nb._schreiben(anfrage(r, w))[0], 16)
            w, woher = m.leistung()
            self.assertAlmostEqual(w - (versatz(w) if woher == "befehl" else 0.0), leistung(), delta=1, msg=f"{m.t} {woher}")

    def test_kostal(self) -> None:
        mod = self.nachbau("kostal_wr")
        for haus, schalter in itertools.product((1200.0, -900.0), ("", "wacht_auf", "laeuft_ab", "sofort_weg")):
            with self.subTest(schalter, haus=haus):
                m, nb = Kostal(haus=haus), mod.Nachbau()
                nb.wartezeit_s = m.frist_s
                nb.wacht_auf = schalter == "wacht_auf"
                nb.sollwert_nach_sperre = {"laeuft_ab": "wartezeit", "sofort_weg": "sofort"}.get(schalter, "lebt")
                if schalter:
                    setattr(m, schalter, True)
                befehle = [m.satz(k, w) for k, w in ((LADEN, 500.0), (LADEN, 3000.0), (ENTLADEN, 500.0), (E_SPERRE, 0),
                                                     (L_SPERRE, 0), (AUTO, 0), (E_SPERRE, 0))]
                self.vergleichen(m, mod, nb, lambda r, w: struct.pack(">HHBHH", r, 2, 4, *KSCH.worte(w, False)),
                                 lambda: nb._akku_w(haus), befehle)

    def test_sma(self) -> None:
        mod = self.nachbau("sma_wr")
        for haus, schalter in itertools.product((1200, -900), ("", "laedt_nach_sperre", "faellt_nicht_zurueck")):
            with self.subTest(schalter, haus=haus):
                m, nb = Sma(haus=haus), mod.Nachbau()
                nb.rueckfall_s = m.frist_s
                nb.werte.update({31393: max(0, -haus), 31395: max(0, haus)})
                m.laedt_nach_sperre = nb.laedt_nach_sperre = schalter == "laedt_nach_sperre"
                m.faellt_nicht_zurueck = nb.zwang_bleibt = schalter == "faellt_nicht_zurueck"
                m.VERSATZ_W = 0.0
                befehle = [m.satz(k, w) for k, w in ((LADEN, 500), (LADEN, 3000), (ENTLADEN, 500), (E_SPERRE, 0),
                                                     (L_SPERRE, 0), (AUTO, 0), (E_SPERRE, 0))]
                self.vergleichen(m, mod, nb, lambda r, w: struct.pack(">HHBI", r, 2, 4, int(w)), nb.akku_w, befehle)

    def test_ladestand(self) -> None:
        """10 kWh, eine Stunde mit 1000 W: 10 Punkte; selbst entlädt er nur bis zur Mindestladung."""
        m = Kostal(soc=50, kwh=10, haus=0, sonne=1000)
        m.vor(m.t + 3600)
        self.assertAlmostEqual(m.soc, 60, places=6)
        m.haus = 3000
        m.vor(m.t + 36000)
        self.assertEqual((m.soc, m.leistung()), (10, (0.0, "selbst")))


ANDERS = {Kostal: ("sofort_weg", "laeuft_ab", "wacht_auf"), Sma: ("laedt_nach_sperre", "faellt_nicht_zurueck")}


def geraet(M, anders: str | None = None, **kw) -> Modell:
    """Ein Modell, das sich in einem Punkt anders verhält (``ANDERS``)."""
    m = M(**kw)
    if anders:
        setattr(m, anders, True)
    return m


# ---- der echte Takt mit den echten Regeln ----------------------------------------------------------------------------


@unittest.skipIf(FEHLT, f"noch nicht da: {', '.join(FEHLT)}")
class Ablauf(unittest.TestCase):
    WATT = {LADEN: 1500, ENTLADEN: 500}

    def je(self, *listen):
        """Beide Hersteller mal alle Listen: (Modell, Name, …)."""
        for M, *rest in itertools.product((Kostal, Sma), *listen):
            yield (M, " ".join([M.__name__, *map(str, rest)]), *rest)

    def befehl(self, lauf: Lauf, modus: str, w: int | None = None, nach: float = 1.0) -> None:
        self.assertIsNone(lauf.modus(modus, self.WATT.get(modus) if w is None else w, nach), lauf.name)

    def ruhe(self, lauf: Lauf, s: float = 1800) -> None:
        """Ab jetzt kein Schreibvorgang mehr und kein Befehl."""
        n = len(lauf.w.saetze)
        lauf.weiter(s)
        self.assertEqual(lauf.w.saetze[n:], [], lauf.name)
        self.assertFalse(lauf.m.steht_noch(), lauf.name)

    def bis_beginn(self, lauf: Lauf) -> float:
        """So lange darf es dauern, bis eine Sperre wirklich steht."""
        return lauf.m.pause_s + 60

    def endet(self, lauf: Lauf, *gruende: str) -> None:
        self.assertIsNone(lauf.w.wunsch, lauf.name)
        self.assertIn(lauf.w.enden[-1][1], gruende, lauf.name)

    def test_ohne_befehl(self) -> None:
        for M, name in self.je():
            with self.subTest(name):
                lauf = Lauf(M(kwh=10), name=name)
                for s, tun, *a in ((10, "auto"), (60, "leistung", LADEN, 500), (90, "leistung", ENTLADEN, 0),
                                   (99, "automatik"), (500, "weg", 1200), (4000, "neustart", True),
                                   (9000, "neustart", False), (9100, "auto"), (9200, "leistung", LADEN, 3000),
                                   (9300, "freigeben")):
                    lauf.in_(s, getattr(lauf, tun), *a)
                lauf.bis(24 * 3600)
                self.assertEqual(lauf.w.saetze, [])

    def test_zwoelf_stunden_je_befehl(self) -> None:
        for M, name, modus in self.je(BEFEHLE):
            with self.subTest(name):
                m = M(haus=1200)
                lauf = Lauf(m, name=name)
                for h in range(1, 13):  # Wolken und Verbraucher, Akku mal voller, mal leerer
                    lauf.in_(h * 3000, lauf.stoeren, "sonne", 700.0 * (h % 4))
                    lauf.in_(h * 3300, lauf.modus, modus)  # derselbe Befehl noch einmal verlängert nichts
                self.befehl(lauf, modus)
                lauf.bis(43100)
                self.assertEqual(lauf.w.wunsch, modus)
                self.assertGreater(lauf.w.gewirkt[modus], 43100 - self.bis_beginn(lauf))
                self.assertLess(len(lauf.w.saetze), 43100 / lauf.m.SCHREIB_TAKT_S + 5)
                lauf.bis(43300)
                self.endet(lauf, "hoechstdauer")
                self.ruhe(lauf, 600)
                for _ in range(4):  # die Prüfung alle 5 min stellt ihn wieder ein: abgelehnt, bis „Automatik“ kommt
                    self.assertEqual(lauf.modus(modus, 500), "gesperrt")
                    self.ruhe(lauf, 300)
                lauf.automatik()
                self.befehl(lauf, modus)
                lauf.weiter(600)
                self.assertEqual(lauf.w.wunsch, modus)

    def test_alle_paare(self) -> None:
        """Jeder Befehl nach jedem, dazwischen unterschiedlich lang – auch „auto“ dazwischen, mit und ohne Sonne."""
        for M, name, eins, zwei, nach, sonne in self.je(BEFEHLE, BEFEHLE, (0.5, 3.3, 7, 100, 700), (0, 3000)):
            with self.subTest(name):
                for ueber_auto, anders in itertools.product((False, True), (None, *ANDERS[M])):
                    lauf = Lauf(geraet(M, anders, sonne=sonne), name=f"{name} auto={ueber_auto} {anders}")
                    if not {eins, zwei} <= set(lauf.freigabe.befehle):
                        continue
                    self.befehl(lauf, eins)
                    lauf.bis(nach)
                    if ueber_auto:
                        lauf.auto()
                        lauf.weiter(nach % 8)
                    self.befehl(lauf, zwei)
                    lauf.weiter(self.bis_beginn(lauf) + 300)
                    self.assertEqual(lauf.w.wunsch, zwei, lauf.name)
                    self.assertGreater(lauf.w.gewirkt[zwei], 290)
                    lauf.auto()
                    lauf.weiter(60)
                    self.ruhe(lauf)

    def test_auto_in_jedem_augenblick(self) -> None:
        """„auto“ zu jeder Zehntelsekunde einer Runde: danach einmal beenden, sonst nichts."""
        for M, name, modus in self.je(BEFEHLE):
            with self.subTest(name):
                for zehntel in range(0, 400, 3):
                    lauf = Lauf(geraet(M, "sofort_weg" if M is Kostal else None), name=f"{name} {zehntel / 10} s")
                    self.befehl(lauf, modus)
                    lauf.in_(120 + zehntel / 10, lauf.auto)
                    lauf.bis(200)
                    self.assertEqual([s[1:3] for s in lauf.w.saetze[-1:]], [("beenden", FREI)], lauf.name)
                    self.ruhe(lauf, 400)

    def test_verbindung_weg(self) -> None:
        orte = [(None, 0)] + [("lesen", n) for n in (1, 3)] + [("davor", 1)] + [("schreiben", n) for n in (1, 2, 3, 6)] \
            + [("antwort", n) for n in (1, 2, 3, 6)] + [("zurueck", n) for n in (1, 2)]
        for M, name, modus, dauer, (ort, n), grenze_s in self.je(BEFEHLE, (30, 360, 1200), orte, (0.1, 5.0)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name, zeitgrenze_s=grenze_s)
                beginn = self.bis_beginn(lauf) + 100
                self.befehl(lauf, modus)
                if ort is None:
                    lauf.in_(beginn, lauf.weg, dauer)
                else:
                    lauf.in_(beginn, setattr, lauf, "falle", [ort, n, dauer])
                lauf.bis(beginn + 100)
                if ort == "zurueck" and M is Sma:
                    continue  # da gibt es nichts zurückzulesen
                self.assertIsNone(lauf.falle)
                lauf.weiter(dauer + 60)
                if dauer < 900:
                    self.assertEqual(lauf.w.wunsch, modus, lauf.name)
                    lauf.weiter(self.bis_beginn(lauf))
                    self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)
                    lauf.auto()
                    lauf.weiter(60)
                    self.ruhe(lauf)
                else:
                    self.endet(lauf, "verbindung")
                    self.ruhe(lauf)
                    self.assertEqual(lauf.modus(modus), "gesperrt")

    def test_verloren_beginnt_von_vorn(self) -> None:
        """Länger weg als Wartezeit bzw. 300 s: Der Befehl gilt als verloren, und bei der Rückkehr zählen wieder die Regeln
        für den Beginn. Kürzer weg: Es geht einfach weiter."""
        for M, name, dauer in self.je((100, 200, 330, 370, 600)):
            with self.subTest(name):
                m = M()
                lauf = Lauf(m, name=name)
                self.befehl(lauf, ENTLADEN)
                lauf.bis(600)
                lauf.weg(dauer)
                m.soc = m.entladen_bis() + 3  # reicht zum Weiterlaufen, nicht für einen neuen Beginn
                lauf.weiter(dauer - 5)
                n = len(lauf.w.saetze)
                lauf.weiter(120)
                if dauer <= {Kostal: 100, Sma: 200}[M]:
                    self.assertTrue(m.wirkt_gerade(ENTLADEN), lauf.name)
                    continue
                self.endet(lauf, "soc_unten")
                self.assertNotIn("befehl", [s[1] for s in lauf.w.saetze[n:]])

    def luecken(self, m: Modell, modus: str, dauer: float, wie_oft: int = 1, beschaeftigt: bool = False) -> None:
        """Der Befehl läuft, dann kommt so lange nichts an, dass der Wechselrichter selbst regelt; zwischen zwei Lücken geht
        es 15 s. ``beschaeftigt``: Das erste Schreiben danach nimmt er nicht an."""
        name = f"{type(m).__name__} {modus} Haus {m.haus} Sonne {m.sonne}: {wie_oft}-mal {dauer} s, {beschaeftigt}"
        with self.subTest(name):
            lauf = Lauf(m, name=name)
            self.befehl(lauf, modus, 500)
            lauf.bis(self.bis_beginn(lauf) + 200)
            t = lauf.w.fertig_t
            while lauf.w.fertig_t == t:  # bis zum nächsten Satz
                lauf.weiter(0.5)
            for _ in range(wie_oft):
                lauf.m.ausnahmen = [6] * beschaeftigt
                lauf.weg(dauer)
                lauf.weiter(dauer - 1)
                self.assertEqual((m.wirkt_gerade(modus), m.leistung()[1]), (False, "selbst"), name)
                lauf.weiter(16)
            lauf.weiter(300)
            self.assertEqual((lauf.takt.sperre, lauf.takt.grund, lauf.takt.modus), (None, None, modus), name)
            self.assertEqual((m.wirkt_gerade(modus), m.ausnahmen), (True, []), name)

    # Von selbst liefe der Akku in dieselbe Richtung, nur viel stärker, oder in die falsche
    STAERKER = ((ENTLADEN, 1200.0, 0.0), (LADEN, 0.0, 3000.0))
    FALSCH = ((ENTLADEN, 0.0, 3000.0), (LADEN, 1200.0, 0.0), (E_SPERRE, 1200.0, 0.0), (L_SPERRE, 0.0, 3000.0))

    def test_sma_luecke_und_dann_beschaeftigt(self) -> None:
        """Nach 309 s regelt er selbst. Was der Akku dabei tut, darf nicht als „zu hoch“ gegen den Befehl zählen."""
        for modus, haus, sonne in (*self.STAERKER, *self.FALSCH):
            self.luecken(Sma(haus=haus, sonne=sonne), modus, 330, beschaeftigt=True)

    def test_nach_der_luecke_laeuft_der_eigene_befehl_weiter(self) -> None:
        """Der Wechselrichter hält ihn noch. Das erste Schreiben danach nimmt er nicht an, dann fehlt ein Messwert."""
        for M, name, modus in self.je(BEFEHLE):
            with self.subTest(name):
                m = M()
                if M is Kostal:
                    m.frist_s, m.gemessen_s = 60.0, 905.0
                lauf = Lauf(m, name=name)
                m.frist_s = 415.0  # so lange dauert es diesmal
                self.befehl(lauf, modus)
                lauf.bis(self.bis_beginn(lauf) + 200)
                t = lauf.w.fertig_t
                while lauf.w.fertig_t == t:
                    lauf.weiter(0.5)
                n = len(lauf.w.saetze)
                m.ausnahmen = [6]
                lauf.weg(lauf.takt.werte.neu_ab_s + 30)
                while m.ausnahmen:
                    lauf.weiter(0.5)
                    self.assertTrue(m.wirkt_gerade(modus), lauf.name)
                lauf.unlesbar(m.LESEN[1], lauf.takt.werte.lesen_s + 5)
                for _ in range(300):
                    lauf.weiter(0.5)
                    self.assertTrue(m.wirkt_gerade(modus), lauf.name)
                self.assertEqual({s[1] for s in lauf.w.saetze[n:]}, {"befehl"}, lauf.name)

    def test_sma_mehrere_luecken(self) -> None:
        for modus, haus, sonne in self.STAERKER:
            self.luecken(Sma(haus=haus, sonne=sonne), modus, 330, 2)
        for modus, haus, sonne in self.FALSCH:  # „folgt nicht“ viermal in 20 min
            self.luecken(Sma(haus=haus, sonne=sonne), modus, 330, 4)

    def test_kostal_luecke_und_frueher_laenger_gemessen(self) -> None:
        """Im Dialog stehen 60 s, früher gemessen waren 905 s: Beendet wird so lange, von vorn beginnt er nach 60 s."""
        for modus, haus, sonne in (*self.STAERKER, *self.FALSCH):
            m = Kostal(haus=haus, sonne=sonne)
            m.frist_s, m.gemessen_s = 60.0, 905.0
            werte = Lauf(m).takt.werte
            self.assertEqual((werte.verloren_s, werte.pause_s), (905, 965))
            self.luecken(m, modus, 100, beschaeftigt=True)

    def test_auto_ohne_verbindung(self) -> None:
        """Umstellen, während nichts ankommt: Der alte Befehl kommt danach nie wieder, eine Sperre wartet die Pause ab."""
        for M, name, eins, zwei, dauer in self.je(BEFEHLE, (AUTO, *BEFEHLE), (20, 200, 700)):
            with self.subTest(name):
                for anders in (None, *ANDERS[M]):
                    lauf = Lauf(geraet(M, anders), name=f"{name} {anders}")
                    if not {eins, zwei} <= {AUTO, *lauf.freigabe.befehle}:
                        continue
                    self.befehl(lauf, eins)
                    lauf.bis(600)
                    lauf.weg(dauer)
                    lauf.weiter(5)
                    lauf.modus(zwei, self.WATT.get(zwei))
                    lauf.weiter(dauer + self.bis_beginn(lauf) + 200)
                    if zwei != AUTO:
                        self.assertTrue(lauf.m.wirkt_gerade(zwei), lauf.name)
                    lauf.auto()
                    lauf.weiter(60)
                    self.ruhe(lauf)

    def test_umstellen_ohne_messwerte(self) -> None:
        """Ein Messwert fehlt, und der Nutzer stellt um: Das Alte endet gleich, das Neue beginnt, sobald der Wert da ist."""
        for M, name, eins, zwei, fehlt, ab in self.je(BEFEHLE, (AUTO, *BEFEHLE), (1, 3), (-20, 4)):
            with self.subTest(name):
                for ueber_auto, anders in itertools.product((False, True), (None, "sofort_weg" if M is Kostal else
                                                                            "laedt_nach_sperre")):
                    lauf = Lauf(geraet(M, anders), name=f"{name} auto={ueber_auto} {anders}")
                    self.befehl(lauf, eins)
                    lauf.in_(600 + ab, lauf.unlesbar, lauf.m.LESEN[fehlt], 700)  # vor oder nach dem Umstellen
                    lauf.bis(600)
                    if ueber_auto:
                        lauf.auto()
                    lauf.modus(zwei, self.WATT.get(zwei))
                    lauf.weiter(650)
                    self.assertFalse(eins != zwei and lauf.m.wirkt_gerade(eins), lauf.name)
                    lauf.weiter(self.bis_beginn(lauf) + 60)
                    if zwei != AUTO:
                        self.assertTrue(lauf.m.wirkt_gerade(zwei), lauf.name)

    def test_beenden_bis_es_gelingt(self) -> None:
        """Umstellen, während etwas klemmt: Spätestens eine Minute danach wirkt das Alte nicht mehr."""
        faelle = (("weg", 45), ("weg", 110), ("ausnahmen", 3), ("ausnahmen", 4), ("antwort", 45))
        for M, name, modus, (was, wert), wie, wartezeit in self.je(BEFEHLE, faelle, ("auto", "knopf", L_SPERRE), (180, 900)):
            if modus == wie or (M is Sma and wartezeit != 180):
                continue
            with self.subTest(name):
                m = M()
                if M is Kostal:
                    m.frist_s = float(wartezeit)
                lauf = Lauf(m, name=name)
                self.befehl(lauf, modus)
                lauf.bis(self.bis_beginn(lauf) + 200)
                self.assertTrue(m.wirkt_gerade(modus))
                t0, dauer = lauf.seit(), wert
                if was == "weg":
                    lauf.weg(wert)
                elif was == "ausnahmen":
                    lauf.stoeren("ausnahmen", [6] * wert)
                else:
                    lauf.falle = ["antwort", 1, wert]
                {"auto": lauf.auto, "knopf": lambda: lauf.beenden("knopf")}.get(wie, lambda: lauf.modus(wie))()
                lauf.bis(t0 + ({3: 110, 4: 175}[wert] if was == "ausnahmen" else dauer + 75))
                self.assertFalse(m.wirkt_gerade(modus), lauf.name)
                if wie != L_SPERRE:
                    self.assertEqual(lauf.takt.grund, {"auto": "automatik"}.get(wie, wie))
                    self.assertEqual([s[1] for s in lauf.w.saetze[-1:]], ["beenden"])
                    self.ruhe(lauf)

    def test_beenden_gelingt_nie(self) -> None:
        """Dann ist Schluss, sobald der Wechselrichter selbst übernommen hat. Noch einmal „auto“ ändert daran nichts."""
        for M, name, modus, was in self.je(BEFEHLE, ("weg", "ausnahmen")):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.weg(5000) if was == "weg" else lauf.stoeren("ausnahmen", [6] * 999)
                lauf.auto()
                lauf.weiter(lauf.m.verloren_s - 30)
                self.assertEqual((lauf.takt.grund, lauf.takt.beschaeftigt), ("beenden_misslungen", True), lauf.name)
                lauf.weiter(40)
                self.assertEqual((lauf.takt.grund, lauf.takt.beschaeftigt), ("beenden_aufgegeben", False), lauf.name)
                lauf.m.ausnahmen = []
                lauf.auto()
                self.ruhe(lauf)

    def test_beschaeftigt_ist_nicht_abgelehnt(self) -> None:
        for M, name, modus, mehr in self.je(BEFEHLE, (1, 3)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.m.ausnahmen = [6] * (3 + mehr)
                lauf.weiter(3 * lauf.m.SCHREIB_TAKT_S + 110)
                self.endet(lauf, "abgelehnt")
                self.assertEqual((lauf.m.ausnahmen, lauf.takt.grund), ([], "abgelehnt"))
                self.assertFalse(lauf.m.wirkt_gerade(modus), lauf.name)
                self.ruhe(lauf)

    def test_abgelehnt_und_gleich_danach_keine_verbindung(self) -> None:
        """Den einen Versuch danach gibt es, sobald wieder etwas geschrieben werden kann."""
        for M, name, modus, weg_s, code in self.je(BEFEHLE, (20, 100), (2, 4)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.m.ausnahmen = [code]
                while lauf.takt.modus != AUTO:
                    lauf.weiter(0.5)
                lauf.weg(weg_s)
                lauf.weiter(weg_s + 25)
                self.assertFalse(lauf.m.wirkt_gerade(modus), lauf.name)
                self.endet(lauf, "abgelehnt")
                self.ruhe(lauf)

    def test_knopf_nach_hartem_ende(self) -> None:
        """Von selbst schreibt nach dem Start nichts. Der Knopf beendet, solange der alte Befehl noch wirken könnte."""
        for M, name, modus, nach, klemmt in self.je(BEFEHLE, (3, 30, 90), (0, 2)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.neustart(False, 20.0)
                lauf.weiter(20 + nach)
                self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)
                n = len(lauf.w.saetze)
                lauf.m.ausnahmen = [6] * klemmt
                lauf.beenden("knopf")
                lauf.weiter(20 + 15 * klemmt)
                self.assertEqual([s[1:3] for s in lauf.w.saetze[n:]], [("beenden", FREI)] * (klemmt + 1))
                self.assertFalse(lauf.m.wirkt_gerade(modus), lauf.name)
                self.assertEqual((lauf.takt.sperre, lauf.takt.grund), (BF, "knopf"))
                self.ruhe(lauf)
                lauf.beenden("knopf")
                self.ruhe(lauf)

    def test_knopf_lange_nach_dem_start(self) -> None:
        for M, name in self.je():
            lauf = Lauf(M(), name=name)
            lauf.bis(lauf.m.verloren_s + 1).beenden("knopf")
            self.ruhe(lauf)
            self.assertEqual(lauf.w.saetze, [])

    def test_beenden_vor_dem_ersten_befehl_klemmt(self) -> None:
        """Es kam zur Hälfte an, dann nimmt der Nutzer den Befehl zurück: Der Rest folgt trotzdem."""
        for name, modus, register, wie in ((" ".join(map(str, x)), *x) for x in itertools.product(
                BEFEHLE, (1, 3, 6), ("auto", "knopf"))):
            with self.subTest(name):
                lauf = Lauf(Sma(), freigabe(Sma(), direkt=False), name=name)
                lauf.bis(1000)
                lauf.falle = ["schreiben", register, 20]
                self.befehl(lauf, modus)
                lauf.weiter(15)
                self.assertIsNone(lauf.falle)
                lauf.auto() if wie == "auto" else lauf.beenden("knopf")
                lauf.weiter(60)
                self.assertEqual({s[1] for s in lauf.w.saetze}, {"beenden"})
                self.assertEqual((lauf.w.ganz, lauf.takt.beschaeftigt), (lauf.m.satz(AUTO, 0), False), lauf.name)
                self.ruhe(lauf)

    def test_steuerung_kurz_weg(self) -> None:
        """Beim Beenden einmal „weg“ gelesen: Das war vielleicht ein Lesefehler, es geht danach weiter. Zweimal: Schluss."""
        for M, name, modus, wie, kurz in self.je(BEFEHLE, (AUTO, "knopf", E_SPERRE, L_SPERRE), (True, False)):
            if modus == wie:
                continue
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.stoeren("steuerbar", False, 6 if kurz else 40)
                lauf.beenden("knopf") if wie == "knopf" else lauf.modus(wie)
                n = len(lauf.w.saetze)
                lauf.weiter(45)
                self.assertEqual([s[1] for s in lauf.w.saetze[n:]], ["beenden"] if kurz else [], lauf.name)
                self.assertIsNone(lauf.w.wunsch)
                self.assertEqual(lauf.takt.grund, "steuerung_weg" if wie in SPERREN else "beenden_steuerung_weg" if not kurz
                                 else {AUTO: "automatik"}.get(wie, wie))
                self.ruhe(lauf)

    def test_steuerung_einmal_falsch_gelesen(self) -> None:
        """Mitten im Befehl: Er endet, und kurz darauf steht am Gerät nichts mehr von ihm."""
        for M, name, modus, ab in self.je(BEFEHLE, (400, 407, 411, 419)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(ab).weiter(max(0.0, lauf.takt.naechste_s(lauf.jetzt()) - 1))
                lauf.stoeren("steuerbar", False, 4)
                n = len(lauf.w.saetze)
                lauf.weiter(25)
                self.endet(lauf, "steuerung_weg")
                self.assertEqual([s[1] for s in lauf.w.saetze[n:]], ["beenden"], lauf.name)
                self.assertFalse(lauf.m.wirkt_gerade(modus), lauf.name)
                self.ruhe(lauf)
                lauf.steht_auf_automatik()
                self.befehl(lauf, modus)
                lauf.weiter(self.bis_beginn(lauf))
                self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)

    def test_steuerung_weg(self) -> None:
        """Der Wechselrichter gibt die Steuerung nicht mehr her, für immer oder eine Minute lang: Es wird nichts mehr
        geschrieben, auch kein Beenden."""
        for M, name, modus, ab, dauer in self.je(BEFEHLE, (400, 403.5, 407, 411), (60, 5000)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.in_(ab, lauf.stoeren, "steuerbar", False, dauer)
                lauf.bis(ab + 55)
                self.endet(lauf, "steuerung_weg")
                self.ruhe(lauf)
                self.assertEqual(lauf.modus(modus), "gesperrt")
                lauf.automatik()
                self.befehl(lauf, modus)
                lauf.weiter(self.bis_beginn(lauf))
                if dauer == 60:
                    self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)
                else:
                    self.endet(lauf, "steuerung_weg")

    def test_nach_steuerung_weg_loest_es_sich_erst_wenn_er_selbst_regelt(self) -> None:
        """Beenden ging nicht mehr: Bis zum Rückfall führt er den alten Befehl aus. So lange heißt es nicht „bereit“."""
        for M, name, modus in self.je(BEFEHLE):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(self.bis_beginn(lauf) + 200)
                lauf.stoeren("steuerbar", False, 60)
                lauf.weiter(50)
                self.endet(lauf, "steuerung_weg")
                self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)
                while lauf.takt.sperre is not None:
                    self.assertLess(lauf.m.t - lauf.w.enden[-1][0], lauf.m.verloren_s + 60, lauf.name)
                    lauf.weiter(5)
                    lauf.steht_auf_automatik()
                self.assertFalse(lauf.m.steht_noch(), lauf.name)
                self.assertEqual((lauf.takt.zustand, lauf.takt.grund), ("bereit", "steuerung_weg"))
                self.befehl(lauf, modus)
                lauf.weiter(self.bis_beginn(lauf))
                self.assertTrue(lauf.m.wirkt_gerade(modus), lauf.name)

    def test_nach_halbem_beenden_loest_es_sich_erst_wenn_er_selbst_regelt(self) -> None:
        """Jeder Versuch zu beenden bricht an derselben Stelle ab: Was bis dahin ankam, hält den Rest am Leben."""
        def abbruch(m: Modell, register: int) -> None:
            schreiben = m.schreiben

            def bricht_ab(r: int, wert: float, von: str = "wir") -> None:
                if r == register:
                    raise Weg
                schreiben(r, wert, von)

            m.schreiben = bricht_ab

        for M, name, modus, stelle in self.je(BEFEHLE, (1, 2, 3, 4)):
            stellen = sorted(M.ERLAUBT)
            if stelle >= len(stellen):
                continue
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(self.bis_beginn(lauf) + 200)
                abbruch(lauf.m, stellen[stelle])
                lauf.beenden("zuruecksetzen")
                befehl_t, zuletzt_t = lauf.w.befehl_t, 0.0
                while lauf.takt.sperre is not None:
                    self.assertLess(lauf.m.t - befehl_t, 2 * lauf.m.verloren_s + 20, lauf.name)
                    zuletzt_t = lauf.m.t if lauf.m.steht_noch() else zuletzt_t
                    lauf.weiter(5)
                    lauf.steht_auf_automatik()
                self.assertFalse(lauf.m.steht_noch(), lauf.name)
                self.assertGreater(zuletzt_t, 0.0)
                self.assertEqual((lauf.takt.zustand, lauf.takt.grund), ("bereit", "zuruecksetzen"))
                self.ruhe(lauf)

    def test_steuerung_weg_und_lesefehler(self) -> None:
        """Dasselbe, wenn in derselben Runde ein anderer Wert fehlt: Was er zur Steuerung sagt, zählt trotzdem."""
        for M, name, modus, fehlt in self.je(BEFEHLE, (1, 2, 3)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(600)
                lauf.stoeren("steuerbar", False)
                lauf.unlesbar(lauf.m.LESEN[fehlt], 300)
                lauf.auto()
                lauf.weiter(200)

    def test_zweites_programm(self) -> None:
        for M, name, modus, ab in self.je(BEFEHLE, range(0, 240, 27)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.in_(400 + ab, lauf.fremdes_programm, 240.0)
                lauf.bis(3 * 3600)
                if lauf.w.wunsch is None:
                    self.endet(lauf, "folgt_nicht", "zurueckgelesen", "leistung_zu_hoch")
                    self.assertEqual(lauf.modus(modus), "gesperrt")
                else:
                    lauf.auto()
                lauf.weiter(60)
                n = len(lauf.w.saetze)
                lauf.weiter(1800)
                self.assertEqual(lauf.w.saetze[n:], [])

    def test_neustart(self) -> None:
        """Home Assistant neu, sauber oder hart, mitten in jedem Befehl; danach steht nichts mehr, und jeder Befehl geht
        wieder."""
        for M, name, eins, sauber, ab in self.je(BEFEHLE, (True, False), (301, 303.5, 306, 309, 312)):
            with self.subTest(name):
                for zwei, nach in ((AUTO, 1), (LADEN, 1), (ENTLADEN, 1), (E_SPERRE, 1), (L_SPERRE, 90)):
                    lauf = Lauf(M(sonne=2000 if ab > 305 else 0), name=f"{name} dann {zwei}")
                    self.befehl(lauf, eins)
                    lauf.in_(ab, lauf.neustart, sauber, 5.0)
                    lauf.bis(ab + 30)
                    n = len(lauf.w.saetze)
                    if zwei == AUTO:
                        self.ruhe(lauf)
                        continue
                    lauf.weiter(nach)
                    self.assertEqual(len(lauf.w.saetze), n, lauf.name)
                    self.befehl(lauf, zwei)
                    lauf.weiter(self.bis_beginn(lauf) + 60)
                    self.assertTrue(lauf.m.wirkt_gerade(zwei), lauf.name)

    def test_ladestand(self) -> None:
        """Kleiner Akku: Jeder Befehl endet an seiner Grenze, der Beginn knapp darüber oder darunter wird geprüft."""
        for M, name, modus, abstand in self.je((LADEN, ENTLADEN, L_SPERRE), (-1, 2, 5, 9, 12)):
            with self.subTest(name):
                m = M(kwh=3, haus=900)
                m.byd_abstand = {-1: None, 2: 1, 5: -3}.get(abstand, 0)
                grenze = {LADEN: m.LADEN_ENDE, ENTLADEN: m.entladen_bis(),
                          L_SPERRE: m.entladen_bis() if M is Kostal else 10}[modus]
                m.min_soc = m.min_soc if M is Kostal else 3.0
                m.soc = grenze - abstand if modus == LADEN else grenze + abstand
                lauf = Lauf(m, name=name)
                self.befehl(lauf, modus, 1500 if modus == LADEN else None)
                lauf.bis(8 * 3600)
                self.endet(lauf, {LADEN: "soc_oben", ENTLADEN: "soc_unten"}.get(modus, "soc_unten_sperre"))
                darf = abstand > (0 if modus != ENTLADEN else 4 if M is Kostal else 5)
                self.assertEqual(lauf.w.gewirkt[modus] > 0, darf, f"{lauf.name}: {lauf.w.gewirkt}")
                if not darf:
                    self.assertNotIn("befehl", [s[1] for s in lauf.w.saetze])

    def test_mindestladung_steigt(self) -> None:
        for modus in (ENTLADEN, L_SPERRE):
            lauf = Lauf(Kostal(), name=modus)
            self.befehl(lauf, modus)
            lauf.in_(900, lauf.stoeren, "min_soc", 60.0)
            lauf.bis(990)
            self.endet(lauf, "soc_unten", "soc_unten_sperre")
            self.ruhe(lauf)

    def test_leistung(self) -> None:
        for M, name in self.je():
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                lauf.leistung(LADEN, 700)  # vor dem Modus: zählt nicht
                lauf.modus(LADEN)
                lauf.bis(120)
                self.endet(lauf, "keine_leistung")
                lauf.automatik()
                self.befehl(lauf, LADEN, 3000)
                for w in (500, 3000, 1500, 100, 2999, 200):
                    lauf.weiter(100)
                    self.assertIsNone(lauf.leistung(LADEN, w))
                for w, code in ((99, "leistung_klein"), (3001, "leistung_gross")):
                    self.assertEqual(lauf.leistung(LADEN, w), code)
                lauf.leistung(ENTLADEN, 400)  # gehört nicht zu diesem Modus
                lauf.weiter(100)
                self.assertAlmostEqual(-lauf.m.leistung()[0], 200, delta=61)
                self.assertIsNone(lauf.leistung(LADEN, 0))
                self.assertIsNone(lauf.w.wunsch)
                lauf.weiter(60)
                self.ruhe(lauf)
                self.befehl(lauf, ENTLADEN)
                self.assertEqual(lauf.leistung(ENTLADEN, 501), "leistung_gross")
                lauf.weiter(300)
                self.assertGreater(lauf.w.gewirkt[ENTLADEN], 200)

    def test_freigabe_faellt_weg(self) -> None:
        """Häkchen heraus oder nur dieser Befehl nicht mehr frei: einmal beenden, danach nichts mehr."""
        for M, name, modus, ganz, ab in self.je(BEFEHLE, (True, False), (500, 503, 506, 510)):
            with self.subTest(name):
                m = M()
                lauf = Lauf(m, name=name)
                self.befehl(lauf, modus)
                lauf.in_(ab, lauf.neue_freigabe, freigabe(m, frei=False) if ganz else freigabe(m, ohne=(modus,)))
                lauf.bis(ab + 60)
                self.endet(lauf, "freigabe_weg")
                self.ruhe(lauf)
                lauf.automatik()
                self.assertEqual(lauf.modus(modus), "nicht_frei" if ganz else "modus_gesperrt")
                lauf.neue_freigabe(freigabe(m))
                self.befehl(lauf, modus)
                lauf.weiter(self.bis_beginn(lauf))
                self.assertTrue(m.wirkt_gerade(modus))

    def test_ausnahmen(self) -> None:
        for M, name, modus, (codes, geht) in self.je(BEFEHLE, (([6], True), ([5, 6], True), ([4], False), ([6, 6, 6], False),
                                                               ([2] * 9, False))):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.bis(500)
                lauf.m.ausnahmen = list(codes)
                lauf.weiter(300)
                if geht:
                    self.assertEqual(lauf.w.wunsch, modus, lauf.name)
                    continue
                self.endet(lauf, "abgelehnt")
                lauf.m.ausnahmen = []
                self.ruhe(lauf)
                lauf.automatik()
                self.assertEqual(lauf.modus(modus), "gesperrt")
                lauf.neustart(False)
                lauf.weiter(90)
                self.assertEqual(lauf.modus(modus), "gesperrt")
                lauf.freigeben()
                self.befehl(lauf, modus)

    def test_haelt_sich_nicht_daran(self) -> None:
        """Der Akku folgt nicht, läuft viel zu stark, oder 1034 zeigt etwas anderes: Ende, gesperrt bis zur Freigabe."""
        faelle = (("taub", True, "folgt_nicht"), ("zu_viel_w", 2800.0, "leistung_zu_hoch"),
                  ("zeigt_sollwert", 7.0, "zurueckgelesen"))
        for M, name, modus, (was, wert, grund) in self.je(BEFEHLE, faelle):
            with self.subTest(name):
                if (was != "taub" and modus in SPERREN) or (was == "zeigt_sollwert" and M is Sma):
                    continue
                lauf = Lauf(M(haus=1500 if modus in (LADEN, E_SPERRE) else 0, sonne=1500), name=name)
                if modus == E_SPERRE:
                    lauf.m.sonne = 0
                lauf.w.am_modell = False
                lauf.stoeren(was, wert)
                self.befehl(lauf, modus, 500 if modus == LADEN else None)
                lauf.bis(self.bis_beginn(lauf) + 400)
                self.endet(lauf, grund)
                self.assertEqual(lauf.takt.sperre, BF)
                self.ruhe(lauf)

    def test_oft_neue_leistung(self) -> None:
        """Eine Automation stellt die Leistung alle paar Runden um: „Folgt nicht“ und „zu hoch“ greifen trotzdem. (Geurteilt
        wird 60 s nach dem Schreiben der neuen Leistung, in der ersten Runde danach.)"""
        for M, name, (modus, w), (was, wert, grund), alle_s in self.je(
                ((LADEN, 1000), (ENTLADEN, 400)), (("taub", True, "folgt_nicht"), ("zu_viel_w", 9000.0, "leistung_zu_hoch")),
                (90, 120, 150)):
            if M is Sma and alle_s == 90:  # da kommt keine Runde mehr dazwischen
                continue
            with self.subTest(name):
                m = M(haus=800 if modus == LADEN else 0, sonne=0 if modus == LADEN else 800)  # von selbst falsch herum
                lauf = Lauf(m, name=name)
                lauf.w.am_modell = False
                lauf.stoeren(was, wert)
                self.befehl(lauf, modus, w)
                for n in range(1, 40):
                    lauf.in_(n * alle_s, lauf.leistung, modus, w + 10 * (n % 2))
                lauf.bis(1800)
                self.endet(lauf, grund)

    def test_knopf(self) -> None:
        for M, name, modus, ab in self.je(BEFEHLE, (350, 354, 358)):
            with self.subTest(name):
                lauf = Lauf(M(), name=name)
                self.befehl(lauf, modus)
                lauf.in_(ab, lauf.beenden, "knopf")
                lauf.bis(ab + 60)
                self.endet(lauf, "knopf")
                self.ruhe(lauf)
                lauf.auto()
                lauf.automatik()
                self.assertEqual(lauf.modus(modus), "gesperrt")

    def test_zufall(self) -> None:
        for M, name, start in self.je(range(ZUFALLSLAEUFE)):
            with self.subTest(name):
                zufallslauf(M, start, fremd=start % 5 == 4).bis(4 * 3600)


ZUFALLSLAEUFE = int(os.environ.get("STEUERN_ZUFALL") or 1500)  # je Hersteller


def zufallslauf(M, start: int, fremd: bool) -> Lauf:
    """Nutzer und Störungen durcheinander, mit festem Startwert."""
    z = random.Random(f"{M.__name__} {start}")
    m = M(soc=z.uniform(12, 94), kwh=z.choice((3, 8, 1000)),
          haus=z.choice((0, 300, 1500, 4000)), sonne=z.choice((0, 0, 1000, 4000)))
    if M is Kostal:
        m.frist_s = z.choice((60.0, 180.0, 180.0, 900.0))
        m.gemessen_s = 905.0 if start % 3 == 2 else 0.0
    else:
        m.byd_abstand = z.choice((None, 0, -3, 4))
    if (anders := z.choice((None, None, *ANDERS[M]))) is not None:
        setattr(m, anders, True)
    lauf = Lauf(m, freigabe(m, laden_w=z.choice((500, 3000, 3000))), name=f"{M.__name__} {anders} Startwert {start}",
                zeitgrenze_s=z.choice((0.05, 5.0)))

    def befehl() -> None:
        lauf.modus(z.choice(BEFEHLE), z.choice((100, 500, 500, 1500, 3000, 3001, 60, 0, None)),
                   z.choice((0.0, 0.5, 5.0, 30.0, 70.0)))

    was = [
        (10, befehl),
        (4, lambda: lauf.auto()),
        (4, lambda: lauf.leistung(z.choice(MIT_LEISTUNG), z.choice((0, 80, 100, 450, 500, 1500, 2999, 9999)))),
        (6, lambda: lauf.automatik()),
        (6, lambda: lauf.steht_auf_automatik()),
        (3, lambda: lauf.freigeben()),
        (1, lambda: lauf.beenden(z.choice(("knopf", "zuruecksetzen", "stillstand")))),
        (1, lambda: lauf.neue_freigabe(freigabe(m, frei=False))),
        (3, lambda: lauf.neue_freigabe(freigabe(m, ohne=z.choice(((), (), (LADEN,), SPERREN))))),
        (1, lambda: lauf.neustart(z.random() < 0.5, z.uniform(1, 200))),
        (4, lambda: lauf.weg(z.choice((3, 30, 100, 360, 1200)))),
        (3, lambda: setattr(lauf, "falle", [z.choice(("lesen", "davor", "schreiben", "antwort", "zurueck")), z.randint(1, 6),
                                            z.choice((1, 40, 400))])),
        (1, lambda: lauf.unlesbar(z.choice(m.LESEN), z.choice((10, 100)))),
        (1, lambda: lauf.stoeren("steuerbar", False, z.choice((20, 500)))),
        (1, lambda: m.ausnahmen.extend([z.choice((2, 4, 6))] * z.randint(1, 3))),
        (4, lambda: lauf.stoeren("haus", z.choice((0.0, 300.0, 2500.0, 6000.0)))),
        (4, lambda: lauf.stoeren("sonne", z.choice((0.0, 0.0, 800.0, 6000.0)))),
        (1, lambda: lauf.stoeren("min_soc", z.choice((5.0, 10.0, 40.0)))),
    ]
    t = 0.0
    while t < 4 * 3600:
        t += z.expovariate(1 / z.choice((5, 100, 600)))
        lauf.in_(t, z.choices([tun for _g, tun in was], [g for g, _tun in was])[0])
    if fremd:
        lauf.in_(z.uniform(0, 240), lauf.fremdes_programm, 240.0)
    return lauf


# ---- die echte Freigabe: aus dem, was der Gerätetest an genau diesem Modell gemessen hätte ---------------------------


@unittest.skipIf(FEHLT, f"noch nicht da: {', '.join(FEHLT)}")
class MitEchterFreigabe(unittest.TestCase):
    JETZT = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def freigabe(self, m: Modell):
        optionen = {SK.OPT_ERLAUBT: True, SK.OPT_ALLEIN: True, SK.OPT_NETZ: True,
                    "kt_wartezeit": int(m.frist_s), "wr_anlage": 7}
        folgt = [TE.Ergebnis(b, TE.FOLGT, befohlen_w=w) for b, w in (
            (TE.NETZLADEN, 500), (TE.NETZLADEN, 1500), (TE.NETZLADEN, 3000), (TE.ENTLADEN, 500), (TE.LADEN_SPERREN, 0),
            (TE.ENTLADEN_SPERREN, 0))]
        if isinstance(m, Kostal):
            probe = {"zustand": "bestanden", "modell": "PLENTICORE plus", "firmware": "MC 01.80 · IOC 01.80", "hinweise": [],
                     "reihenfolge": "CDAB", "nicht_lesbar": [], "fehler": None, "byd_soc": None,
                     "werte": {"soc": 55, "soc_genau": 55.2, "steuerung": 2, "reihenfolge": 0, "akku_w": 0, "min_soc": 10.0,
                               "produkt": "PLENTICORE plus", "mc": "01.80", "ioc": "01.80"}}
            rahmen = TE.rahmen_kostal(probe, "01.30.12092", 7)
            a1 = "sofort_weg" if m.sofort_weg else "nach_wartezeit_weg" if m.laeuft_ab else "lebt_weiter"
            befunde = {"A1": a1, "A2": "steht", "A3": "regelt_selbst",
                       "A4": "sollwert_wacht_auf" if m.wacht_auf else "grenze_wirkt"}
            rueckfall, offen, kern = TE.FAELLT_ZURUECK, m.OFFEN, KS
        else:
            probe = {"zustand": "bestanden", "modell": "STP5.0-3SE-40", "hinweise": [], "nicht_lesbar": [], "fehler": None,
                     "byd_soc": None, "firmware": "4.08.39.R", "funktion_04": [],
                     "werte": {"soc": 55, "laden_w": 0, "entladen_w": 0, "steuerung_verfuegbar": 1129, "geraetetyp": 19048,
                               "rueckfall_art": 2507, "firmware": "0x04082704"}}
            rahmen = TE.rahmen_sma(probe, 7)
            befunde = {"T1": "laedt_weiter" if m.laedt_nach_sperre else "wirkt_sofort"}
            rueckfall, offen, kern = TE.FAELLT_NICHT_ZURUECK if m.faellt_nicht_zurueck else TE.FAELLT_ZURUECK, None, SS
        zeit = int(m.frist_s) if rueckfall == TE.FAELLT_ZURUECK else None
        lauf = TE.Lauf(2, tuple(folgt),
                       (TE.Rueckfall(TE.NETZLADEN, rueckfall, zeit), TE.Rueckfall(TE.ENTLADEN, rueckfall, zeit),
                        TE.Rueckfall(TE.ENTLADEN_SPERREN, TE.FAELLT_ZURUECK, int(m.frist_s))),
                       tuple(TE.Befund(n, c) for n, c in befunde.items()), offen)
        return kern.freigabe(optionen, probe, TE.uebernehmen({}, rahmen, lauf, self.JETZT), rahmen)

    def test_alles_belegt(self) -> None:
        for M in (Kostal, Sma):
            f = self.freigabe(M())
            self.assertEqual((f.frei, tuple(f.gruende)), (True, ()), M.__name__)
            self.assertEqual(f.befehle, {LADEN: 3000, ENTLADEN: 500, E_SPERRE: 0, L_SPERRE: 0}, M.__name__)
            self.assertEqual(f.sperre_direkt, M is Sma)

    def netzladen_dann_sperren(self, m: Modell) -> None:
        """Der Satz, um den es geht: Danach lädt der Akku nie aus dem alten Befehl weiter – und ohne Sperre steht auch keine
        an."""
        f = self.freigabe(m)
        for sperre, dazwischen, sonne in itertools.product(SPERREN, ("", "auto", "hart", "sauber", "weg"), (0, 3000)):
            neu = type(m)(sonne=sonne)
            for k in ANDERS[type(m)]:
                setattr(neu, k, getattr(m, k))
            with self.subTest(sperre=sperre, dazwischen=dazwischen, sonne=sonne):
                lauf = Lauf(neu, f, name=f"{type(m).__name__} {sperre} {dazwischen}")
                if LADEN in f.befehle:
                    self.assertIsNone(lauf.modus(LADEN, 3000))
                lauf.bis(600)
                {"": lambda: None, "auto": lauf.auto, "hart": lambda: lauf.neustart(False, 5.0),
                 "sauber": lambda: lauf.neustart(True, 5.0), "weg": lambda: lauf.weg(400)}[dazwischen]()
                lauf.weiter(30)
                code = lauf.modus(sperre)
                lauf.weiter(500 + neu.pause_s)
                if sperre in f.befehle:
                    self.assertIsNone(code)
                    self.assertTrue(neu.wirkt_gerade(sperre), lauf.name)
                else:
                    self.assertEqual(code, "modus_gesperrt")
                    self.assertNotIn(sperre, [s[2] for s in lauf.w.saetze])

    def test_kostal_sollwert_lebt(self) -> None:
        self.netzladen_dann_sperren(Kostal())

    def test_kostal_sollwert_wacht_auf(self) -> None:
        m = Kostal()
        m.wacht_auf = True
        self.assertEqual(set(self.freigabe(m).befehle), {LADEN, ENTLADEN})
        self.netzladen_dann_sperren(m)

    def test_kostal_sollwert_sofort_weg(self) -> None:
        m = Kostal()
        m.sofort_weg = True
        self.assertTrue(self.freigabe(m).sperre_direkt)
        self.netzladen_dann_sperren(m)

    def test_kostal_sollwert_laeuft_ab(self) -> None:
        m = Kostal()
        m.laeuft_ab = True
        self.netzladen_dann_sperren(m)

    def test_sma(self) -> None:
        self.netzladen_dann_sperren(Sma())

    def test_sma_laedt_nach_der_sperre_weiter(self) -> None:
        m = Sma()
        m.laedt_nach_sperre = True
        self.assertFalse(self.freigabe(m).sperre_direkt)
        self.netzladen_dann_sperren(m)

    def test_sma_faellt_nicht_zurueck(self) -> None:
        """Dann sind Laden und Entladen gesperrt; nichts davon wird je geschrieben."""
        m = Sma()
        m.faellt_nicht_zurueck = True
        f = self.freigabe(m)
        self.assertFalse(set(f.befehle) & set(MIT_LEISTUNG), f)
        lauf = Lauf(m, f)
        for modus in MIT_LEISTUNG:
            self.assertIn(lauf.modus(modus, 500), ("modus_gesperrt", "nicht_frei"))
            lauf.weiter(600)
        self.assertEqual(lauf.w.saetze, [])


if __name__ == "__main__":
    unittest.main()
