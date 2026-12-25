"""Schreib-Takt für Kostal und SMA, Kern ohne Home Assistant (steuern_kern.Takt): Annehmen, Pausen, Enden, Zählen, Wettlauf.

Die Uhr ist gestellt. Statt der Regeln eines Herstellers steht hier eine Attrappe: Jeder ihrer Sätze verrät, aus welchem
Modus er stammt, und was sie antwortet, steht in den gelesenen Werten. Die Zeiten kommen aus den echten Werten beider
Hersteller. ``Fahrt`` macht, was später der Teil mit Home Assistant macht: ``naechste_s`` abwarten, lesen, ``runde`` fragen,
Laufnummer vergleichen, schreiben, melden – und prüft dabei in jeder Runde, was immer gelten muss.

    python3 -m unittest discover -s tests -p "test_steuern_kern.py" -v
"""

from __future__ import annotations

import ast
import dataclasses
import functools
import importlib
import itertools
import math
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest import mock

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
SK = importlib.import_module("fbm.steuern_kern")
KS = importlib.import_module("fbm.kostal_steuern")
MS = importlib.import_module("fbm.sma_steuern")
MODI = importlib.import_module("fbm.wr_befehle").MODI

AUTO, LADEN, ENTLADEN = "auto", "charge_from_grid", "discharge_to_grid"
KEIN_ENTLADEN, KEIN_LADEN = "block_discharging", "block_charging"
ZWANG, SPERREN = (LADEN, ENTLADEN), (KEIN_ENTLADEN, KEIN_LADEN)
GRENZEN = ("pv_charge_limit", "discharge_limit", "charge_and_discharge_limit")
BA, BF = "bis_automatik", "bis_freigabe"
ZUSTAENDE = ("aus", "bereit", "steuert", "wartet", "gestoert", "gesperrt")

WARTEZEIT = 180
WERTE = {"kostal": KS.werte(WARTEZEIT), "sma": MS.werte()}
PAUSE = {"kostal": 240, "sma": 60}
VERLOREN = {"kostal": 180, "sma": 420}  # so lange könnte der letzte Befehl noch gelten
NEU_AB = {"kostal": 180, "sma": 300}  # ab dann vielleicht nicht mehr: Er beginnt von vorn
LESEN = {"kostal": 15, "sma": 30}
TAG = 43200
FRUEH = 1000.0  # so lange nach dem Start ist auch die Pause des Starts vorbei

ART, WATT, VON, OFFEN, FALSCH = 1, 2, 3, 4, 99  # „Register“ der Attrappe; FALSCH: das Zurücklesen passt nicht
OK = "ok"
_T = unittest.TestCase()


def frei(direkt=False, laden=3000, ohne=(), offen=(6900.0, 6800.0)):
    befehle = {LADEN: laden, ENTLADEN: 500, KEIN_ENTLADEN: 0, KEIN_LADEN: 0}
    gesperrt = {m: "nicht_in_dieser_fassung" for m in GRENZEN}
    for m in ohne:
        del befehle[m]
        gesperrt[m] = "nicht_belegt"
    return SK.Freigabe(frei=True, gruende=(), befehle=befehle, gesperrt=gesperrt, sperre_direkt=direkt, offen=offen)


def nicht_frei(*gruende, offen=None):
    return SK.Freigabe(frei=False, gruende=gruende or ("haekchen_fehlt", "test_fehlt"), befehle={},
                       gesperrt={m: "nicht_in_dieser_fassung" for m in GRENZEN}, sperre_direkt=False, offen=offen)


class Attrappe:
    """Regeln ohne Hersteller. ``gelesen``: fehlt, start, ende, w (Akku-Leistung), folgt."""

    def __init__(self, werte):
        self.werte = werte
        self.gefolgt = []

    def lesbar(self, gelesen):
        return not gelesen.get("fehlt")

    def start(self, modus, gelesen):
        return gelesen.get("start")

    def ende(self, modus, gelesen):
        return gelesen.get("ende")

    def akku_w(self, gelesen):
        return gelesen.get("w")

    def satz(self, modus, w, freigabe):
        return {ART: MODI.index(modus), WATT: w, OFFEN: freigabe.offen[0] if freigabe.offen else None}

    def beenden(self, modus, freigabe):
        return {ART: 0, VON: MODI.index(modus) if modus else -1, OFFEN: freigabe.offen[0] if freigabe.offen else None}

    def zurueck_ok(self, satz, zurueck):
        return FALSCH not in zurueck

    def folgt(self, modus, w, gelesen, zurueck):
        self.gefolgt.append((modus, w, dict(zurueck)))
        return gelesen.get("folgt", True)


class Fahrt:
    """Ein ``Takt`` mit gestellter Uhr. ``buch``: was wirklich geschrieben wurde (Uhrzeit, Art, Satz); ``versucht``: was
    scheiterte."""

    def __init__(self, h, *, direkt=False, start=0.0, sperre=None, freigabe=None, regeln=None, beim_schreiben=None):
        self.h = h
        self.werte = regeln.werte if regeln is not None else WERTE[h]
        self.regeln = regeln if regeln is not None else Attrappe(self.werte)
        self.fg = freigabe if freigabe is not None else frei(direkt)
        self.t = float(start)
        self.takt = SK.Takt(self.regeln, self.fg, jetzt=self.t, sperre=sperre)
        self.beim_schreiben = beim_schreiben
        self.buch, self.versucht = [], []
        self.zuletzt = None  # (Satz, Uhrzeit) des letzten ganz geschriebenen Satzes
        self.ab = 0  # hier beginnt im Buch, was der Test selbst auslöst
        self.nachgesehen = False  # hat der Takt für diesen Befehl verlangt, dass vorher jemand nach dem Gerät sieht?

    # ---- Bedienen ----------------------------------------------------------------------------------------------------

    def _uhr(self, t):
        if t is not None:
            _T.assertGreaterEqual(t, self.t, "Die Uhr des Tests läuft rückwärts")
            self.t = float(t)
        return self.t

    def modus(self, modus, t=None):
        davor = self.takt.modus
        self.takt.modus_waehlen(modus, self._uhr(t))
        self.nachgesehen = self.nachgesehen and davor == modus

    def leistung(self, w, t=None, modus=None):
        self.takt.leistung_setzen(modus or self.takt.modus, w, self._uhr(t))

    def freigabe(self, fg, t=None):
        self.takt.freigabe_neu(fg, self._uhr(t))
        self.fg = fg

    def befehl(self, modus, w=500, t=None, **gelesen):
        """Modus wählen, Leistung dazu, eine Runde: Danach steht der Befehl."""
        self.modus(modus, t)
        if modus in ZWANG:
            self.leistung(w)
        self.runde(**gelesen)
        _T.assertEqual(self.buch[-1:], [(self.t, "befehl", self.satz(modus, w))])
        _T.assertEqual(self.takt.zustand, "steuert")

    # ---- Runden ------------------------------------------------------------------------------------------------------

    def runde(self, t=None, *, netz=True, fehler=OK, zurueck=None, dazwischen=None, waehrend=None, **gelesen):
        """Eine Runde. ``fehler``: Modbus-Ausnahme oder None (Verbindung) beim Schreiben. ``dazwischen`` läuft nach dem
        Lesen, ``waehrend`` nach dem Vergleich der Laufnummer."""
        t = self._uhr(t)
        beginnt = self.takt.beginnt(t)
        _T.assertFalse(beginnt and self.takt.modus == AUTO)
        self.nachgesehen = self.nachgesehen or beginnt
        a = self.takt.runde({"da": 1, **gelesen} if netz else None, t)
        if a.art == "befehl":
            _T.assertTrue(self.nachgesehen, "der erste Satz ging hinaus, ohne dass jemand nach dem Gerät sah")
            if self.zuletzt and t - self.zuletzt[1] > NEU_AB[self.h]:
                _T.assertTrue(beginnt, "nach einer Lücke sah niemand nach")
        self._immer(a, netz, self.regeln.lesbar({"da": 1, **gelesen}))
        if dazwischen is not None:
            dazwischen()
        if a.art == "nichts" or a.nummer != self.takt.nummer:
            return a
        if waehrend is not None:
            waehrend()
        if fehler is OK and netz:
            if self.beim_schreiben is not None:
                self.beim_schreiben(a)
            self.buch.append((t, a.art, dict(a.satz)))
            self.zuletzt = (dict(a.satz), t)
            if zurueck is None:
                zurueck = {} if self.h == "sma" else dict(a.satz)
            self.takt.geschrieben(a, zurueck, t)
        else:
            self.versucht.append((t, a.art, dict(a.satz)))
            self.zuletzt = None
            self.takt.fehlgeschlagen(a, None if fehler is OK else fehler, t)
        return a

    def _immer(self, a, netz, lesbar):
        k = self.takt
        _T.assertIn(a.art, ("nichts", "befehl", "beenden"))
        _T.assertIn(k.zustand, ZUSTAENDE)
        if k.modus not in ZWANG:
            _T.assertEqual(k.leistung_w, 0, "ohne Laden/Entladen steht die Leistung auf 0")
        if k.sperre is not None:
            _T.assertEqual(k.modus, AUTO, "gesperrt und trotzdem ein Befehl")
        _T.assertTrue(netz or a.art == "nichts", "ohne Verbindung wird nichts geschrieben")
        if a.art == "nichts":
            _T.assertIsNone(a.satz)
            return
        _T.assertEqual(a.nummer, k.nummer, "ein frischer Auftrag ist nie veraltet")
        alter = self.t - self.zuletzt[1] if self.zuletzt else None
        if alter is None or alter > VERLOREN[self.h]:
            _T.assertIsNone(a.vorher)
        elif alter < VERLOREN[self.h]:
            _T.assertEqual(a.vorher, self.zuletzt[0])
        if a.art == "beenden":
            _T.assertEqual(a.laden_max_w, 500)
            return
        _T.assertTrue(lesbar, "ohne gelesene Werte wird kein Befehl geschrieben")
        _T.assertNotEqual(k.modus, AUTO)
        _T.assertEqual(a.satz, self.regeln.satz(k.modus, k.leistung_w, self.fg))
        if k.modus in ZWANG:
            _T.assertGreaterEqual(k.leistung_w, 100)
        if k.modus == LADEN:
            _T.assertTrue(k.leistung_w <= a.laden_max_w <= max(500, self.fg.befehle[LADEN]), a.laden_max_w)
        else:
            _T.assertEqual(a.laden_max_w, 500)

    def laufen(self, bis, **kw):
        """Runden, wie ``naechste_s`` sie verlangt, bis zu dieser Uhrzeit."""
        ohne_pause = 0
        while True:
            s = self.takt.naechste_s(self.t)
            _T.assertGreaterEqual(s, 0)
            if self.t + s > bis:
                break
            ohne_pause = ohne_pause + 1 if s == 0 else 0
            _T.assertLess(ohne_pause, 10, "Runden ohne Pause")
            self.runde(self.t + s, **kw)
        self._uhr(max(self.t, bis))

    # ---- Vergleichen -------------------------------------------------------------------------------------------------

    def satz(self, modus, w=0):
        return self.regeln.satz(modus, w if modus in ZWANG else 0, self.fg)

    def ende(self, modus, fg=None):
        return self.regeln.beenden(modus, fg or self.fg)

    def seit(self, n):
        return [(art, satz) for _t, art, satz in self.buch[n:]]

    def nach_dem_letzten_befehl(self):
        letzter = max((i for i, (_t, art, _s) in enumerate(self.buch) if art == "befehl"), default=-1)
        return self.seit(max(letzter + 1, self.ab))

    def ruhig(self, zustand="bereit"):
        """Nichts mehr offen: keine Runde, Auswahl „auto“."""
        _T.assertEqual(self.takt.naechste_s(self.t), math.inf)
        _T.assertEqual((self.takt.modus, self.takt.leistung_w), (AUTO, 0))
        _T.assertEqual(self.takt.zustand, zustand)


def bereit(h, **kw):
    """Nichts läuft, nichts steht noch, die Pause nach dem Start ist vorbei."""
    f = Fahrt(h, **kw)
    if f.werte.start_beenden:  # das Beenden nach dem Start mit dem ersten Befehl erledigen
        f.modus(LADEN, 10)
        f.leistung(500)
        f.laufen(100)
        f.modus(AUTO)
        f.laufen(200)
    f.t, f.ab = FRUEH, len(f.buch)
    f.ruhig()
    return f


def unterwegs(h, modus, w=500, **kw):
    """Dieser Befehl ist gerade zum ersten Mal geschrieben."""
    f = bereit(h, **kw)
    f.befehl(modus, w)
    return f


def je(*achsen):
    """Dekorator: den Test für jede Kombination einmal, je als eigener Unter-Test."""
    def huelle(test):
        @functools.wraps(test)
        def alle(self):
            for fall in itertools.product(*achsen):
                with self.subTest(fall=fall):
                    test(self, *fall)
        return alle
    return huelle


class Pruefer(unittest.TestCase):
    def abgelehnt(self, code, tun, *enthalten):
        with self.assertRaises(SK.Abgelehnt) as fehler:
            tun()
        self.assertEqual(fehler.exception.code, code)
        self.assertIsInstance(fehler.exception.angaben, dict)
        for text in enthalten:
            self.assertIn(text, str(fehler.exception.angaben))


class Namen(Pruefer):
    def test_enden_mit_sperr_art(self):
        self.assertEqual((SK.BIS_AUTOMATIK, SK.BIS_FREIGABE), (BA, BF))
        self.assertEqual(SK.ENDEN, {
            "automatik": None, "hoechstdauer": BA, "soc_unten": BA, "soc_unten_sperre": BA, "soc_oben": BA,
            "steuerung_weg": BA, "verbindung": BA, "abgelehnt": BF, "zurueckgelesen": BF, "folgt_nicht": BF,
            "leistung_zu_hoch": BF, "freigabe_weg": BA, "knopf": BF, "knopf_nichts_geschrieben": BF, "keine_leistung": BA,
            "stillstand": BA, "neu_laden": None, "herunterfahren": None, "zuruecksetzen": BA})

    def test_optionen(self):
        self.assertEqual((SK.OPT_ERLAUBT, SK.OPT_ALLEIN, SK.OPT_NETZ),
                         ("wr_steuern_erlaubt", "wr_steuern_allein", "wr_steuern_netz"))

    def test_felder(self):
        for klasse, felder in ((SK.Freigabe, ("frei", "gruende", "befehle", "gesperrt", "sperre_direkt", "offen")),
                               (SK.Auftrag, ("art", "satz", "nummer", "laden_max_w", "vorher"))):
            self.assertLessEqual(set(felder), {f.name for f in dataclasses.fields(klasse)})
        self.assertIs(SK.Freigabe(True).sperre_direkt, False, "ohne Angabe mit Pause")
        auftrag = Fahrt("kostal").takt.runde({"da": 1}, 0.0)
        for ding, feld in ((frei(), "frei"), (WERTE["sma"], "lesen_s"), (auftrag, "nummer")):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(ding, feld, 1)


class NachDemGeraetSehen(Pruefer):
    """``beginnt``: Vor welcher Runde ist zu prüfen, ob es noch dasselbe Gerät mit derselben Firmware ist?"""

    @je(WERTE, ZWANG)
    def test_nur_wenn_etwas_hinausginge(self, h, modus):
        f = bereit(h)
        self.assertFalse(f.takt.beginnt(f.t))
        f.modus(modus)
        self.assertFalse(f.takt.beginnt(f.t), "ohne Leistung geht nichts hinaus")
        f.leistung(500)
        self.assertTrue(f.takt.beginnt(f.t))
        f.runde(netz=False)
        self.assertTrue(f.takt.beginnt(f.t), "es ist noch nichts geschrieben")
        f.runde(f.t + 5)
        for _ in range(5):
            self.assertFalse(f.takt.beginnt(f.t), "er läuft schon")
            f.runde(f.t + LESEN[h])
        f.leistung(400)
        self.assertFalse(f.takt.beginnt(f.t), "eine andere Leistung ist kein neuer Befehl")
        self.assertFalse(f.takt.beginnt(f.takt._schrieb + NEU_AB[h]))
        self.assertTrue(f.takt.beginnt(f.takt._schrieb + NEU_AB[h] + 1), "so lange war nichts mehr zu hören")
        f.modus(AUTO)
        self.assertFalse(f.takt.beginnt(f.t), "das Beenden hält nichts auf")

    @je(WERTE)
    def test_was_steht_wird_beendet_ohne_nachzusehen(self, h):
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 5)
        self.assertFalse(f.takt.beginnt(f.t))
        f.runde()
        self.assertEqual(f.buch[-1][1], "beenden")
        self.assertFalse(f.takt.beginnt(f.t), "die Pause")
        self.assertTrue(f.takt.beginnt(f.t + PAUSE[h] + 1))

    def test_auch_vor_dem_beenden_vor_dem_ersten_befehl(self):
        """Dort steht nichts von uns: Das ist schon der Anfang des neuen Befehls."""
        f = Fahrt("sma")
        f.modus(KEIN_ENTLADEN, 5)
        self.assertTrue(f.takt.beginnt(f.t))
        f.runde()
        self.assertEqual(f.buch[-1][1], "beenden")


class Ruhe(Pruefer):
    @je(WERTE)
    def test_am_anfang(self, h):
        f = Fahrt(h)
        f.ruhig()
        self.assertIsNone(f.takt.sperre)
        f.laufen(5000)
        self.assertEqual(f.buch, [])

    @je(WERTE, MODI[1:])
    def test_ohne_freigabe(self, h, modus):
        f = Fahrt(h, freigabe=nicht_frei())
        f.ruhig("aus")
        self.abgelehnt("nicht_frei", lambda: f.modus(modus, 500), "haekchen_fehlt", "test_fehlt")
        f.ruhig("aus")

    @je(WERTE)
    def test_freigabe_kommt_und_geht_ohne_befehl(self, h):
        f = Fahrt(h, freigabe=nicht_frei())
        f.freigabe(frei(), 500)
        f.ruhig()
        f.freigabe(nicht_frei(), 600)
        f.ruhig("aus")
        self.assertIsNone(f.takt.sperre)
        f.laufen(2000)
        self.assertEqual(f.buch, [])

    def test_auto_und_null_werden_nie_abgelehnt(self):
        for h, kw in ((h, kw) for h in WERTE for kw in (
                {}, {"freigabe": nicht_frei()}, {"sperre": (BA, "soc_oben")}, {"sperre": (BF, "folgt_nicht")})):
            with self.subTest(h=h, kw=kw):
                f = Fahrt(h, **kw)
                f.modus(AUTO, 10)
                for modus in ZWANG:
                    f.leistung(0, modus=modus)
                self.assertEqual(f.takt.modus, AUTO)

    @je(WERTE, ((BF, "abgelehnt"), (BF, "knopf"), (BA, "soc_oben")))
    def test_sperre_aus_dem_speicher(self, h, paar):
        art, code = paar
        f = Fahrt(h, sperre=(art, code))
        f.ruhig("gesperrt")
        self.assertEqual((f.takt.sperre, f.takt.grund), (art, code))
        for modus in ZWANG + SPERREN:
            self.abgelehnt("gesperrt", lambda: f.modus(modus), art, code)
        f.ruhig("gesperrt")
        (f.takt.freigeben if art == BF else f.takt.automatik)(20.0)
        self.assertIsNone(f.takt.sperre)
        f.ruhig()
        f.modus(LADEN, 30)

    @je(WERTE)
    def test_kaputte_sperre_im_speicher_gilt_als_strenge(self, h):
        f = Fahrt(h, sperre=("bis_morgen", "knopf"))
        self.assertEqual((f.takt.sperre, f.takt.grund, f.takt.zustand), (BF, "knopf", "gesperrt"))

    @je(WERTE)
    def test_womit_sich_eine_sperre_loest(self, h):
        """„Wieder freigeben“ löst beide, „Automatik“ nur die leichtere."""
        for art, loesen, danach in ((BA, "freigeben", None), (BF, "freigeben", None), (BA, "automatik", None),
                                    (BF, "automatik", BF), (BF, "steht_auf_automatik", BF)):
            f = Fahrt(h, sperre=(art, "soc_oben"))
            getattr(f.takt, loesen)(5000.0)
            self.assertEqual(f.takt.sperre, danach, loesen)

    @je(WERTE, ("soc_oben", "zuruecksetzen"))
    def test_bis_automatik_loest_sich_von_selbst(self, h, code):
        """Akku-Modus und Auswahl stehen schon auf „Automatik“: Dann stellt sie niemand mehr dorthin. Nicht gleich, sondern
        erst nach der Pause."""
        f = unterwegs(h, LADEN)
        f.runde(f.t + 30, ende="soc_oben") if code == "soc_oben" else f.takt.beenden(code, f.t + 30)
        t0 = f.t if code == "soc_oben" else f.t + 30
        f.laufen(t0 + 20)
        for s in (20, PAUSE[h] - 1):
            f.takt.steht_auf_automatik(t0 + s)
            self.assertEqual((f.takt.sperre, f.takt.zustand), (BA, "gesperrt"))
        f.takt.steht_auf_automatik(t0 + PAUSE[h])
        self.assertEqual((f.takt.sperre, f.takt.grund, f.takt.zustand), (None, code, "bereit"))
        f.t = t0 + PAUSE[h]
        f.ruhig()
        f.befehl(LADEN, 500, f.t + 10)

    @je(WERTE)
    def test_nicht_von_selbst_solange_das_beenden_aussteht(self, h):
        f = unterwegs(h, LADEN)
        f.runde(f.t + 30, ende="soc_oben", fehler=None)
        t0 = f.t
        f.laufen(t0 + VERLOREN[h] - 35, fehler=None)
        for t in (f.t, t0 + VERLOREN[h] + PAUSE[h]):  # auch wenn die Frist um ist, die nächste Runde aber noch fehlt
            f.takt.steht_auf_automatik(t)
            self.assertEqual((f.takt.beschaeftigt, f.takt.sperre), (True, BA))
        f.t = t0 + VERLOREN[h] + PAUSE[h]
        f.laufen(f.t + 60)
        f.takt.steht_auf_automatik(max(f.t, f.versucht[-1][0] + VERLOREN[h]))
        self.assertEqual((f.takt.beschaeftigt, f.takt.sperre), (False, None))

    @je(WERTE, ZWANG + SPERREN, ("gescheitert", "ohne Rückmeldung", "keine Verbindung"))
    def test_nicht_von_selbst_solange_ein_halbes_beenden_gelten_koennte(self, h, modus, wie):
        """Jeder Wert, der noch ankam, zieht die Frist am Wechselrichter neu auf. Zu beenden versucht es 2.0 deshalb nicht
        länger. Ging ohne Verbindung gar nichts hinaus, zählt nur der Befehl."""
        f = unterwegs(h, modus)
        t0 = t = angekommen = f.t
        f.takt.beenden("zuruecksetzen", t0 + 30)
        while f.takt.beschaeftigt:
            t = max(t0 + 30, t) + f.takt.naechste_s(max(t0 + 30, t))
            self.assertLess(t, t0 + VERLOREN[h] + 60)
            a = f.takt.runde(None if wie == "keine Verbindung" else {"da": 1}, t)
            if a.art == "beenden":
                angekommen = t
                if wie == "gescheitert":
                    t = angekommen = t + 8
                    f.takt.fehlgeschlagen(a, None, t)
        self.assertAlmostEqual(t, t0 + VERLOREN[h], delta=1)
        self.assertEqual(angekommen > t0, wie != "keine Verbindung")
        frei_ab = max(t0 + 30 + PAUSE[h], angekommen + VERLOREN[h])
        f.takt.steht_auf_automatik(frei_ab - 1)
        self.assertEqual((f.takt.sperre, f.takt.grund), (BA, "zuruecksetzen"))
        f.takt.steht_auf_automatik(frei_ab)
        self.assertEqual((f.takt.sperre, f.takt.zustand), (None, "bereit"))

    def test_auch_ein_beenden_mit_ausnahme_kam_vielleicht_an(self):
        """Das Gerät hat den Satz mittendrin abgelehnt; davor kann schon etwas angekommen sein."""
        f = unterwegs("sma", LADEN)
        f.runde(f.t + 61, fehler=1)
        a = f.takt.runde({"da": 1}, f.t + 1)
        self.assertEqual(a.art, "beenden")
        f.takt.fehlgeschlagen(a, 2, f.t + 9)
        self.assertEqual((f.takt.beschaeftigt, f.takt.sperre), (False, BF))
        self.assertEqual(f.takt._beenden_t, f.t + 9)

    @je(ZWANG + SPERREN)
    def test_nicht_von_selbst_solange_unbekannt_ist_was_dort_steht(self, modus):
        """SMA nach dem Start: Das Beenden vor dem ersten Befehl misslingt, dann nimmt er keine Befehle mehr an."""
        f = Fahrt("sma", start=0.0)
        f.modus(modus, FRUEH)
        if modus in ZWANG:
            f.leistung(500)
        self.assertEqual(f.runde(fehler=None).art, "beenden")
        t0 = f.t
        f.runde(t0 + 10, ende="steuerung_weg")
        f.laufen(t0 + 40, ende="steuerung_weg")
        self.assertEqual((f.takt.beschaeftigt, f.takt.sperre), (False, BA))
        f.takt.steht_auf_automatik(t0 + VERLOREN["sma"] - 1)
        self.assertEqual(f.takt.sperre, BA)
        f.takt.steht_auf_automatik(t0 + VERLOREN["sma"])
        self.assertIsNone(f.takt.sperre)

    @je(SPERREN)
    def test_nicht_von_selbst_nach_halbem_beenden_vor_einem_neuen_befehl(self, modus):
        f = unterwegs("sma", LADEN)
        t0 = f.t
        f.modus(modus, t0 + 5)
        while f.t < t0 + 400:
            f.runde(f.t + 10, fehler=None)
        a = f.takt.runde({"da": 1}, f.t + 10)
        self.assertEqual(a.art, "beenden")
        letzter = f.t = f.t + 18  # so lange dauerte dieser Versuch
        f.takt.fehlgeschlagen(a, None, letzter)
        f.takt.beenden("zuruecksetzen", f.t + 1)
        f.t += 1
        f.laufen(f.t + 40, netz=False)
        self.assertEqual((f.takt.beschaeftigt, f.takt.sperre), (False, BA))
        f.takt.steht_auf_automatik(letzter + VERLOREN["sma"] - 1)
        self.assertEqual(f.takt.sperre, BA)
        f.takt.steht_auf_automatik(letzter + VERLOREN["sma"])
        self.assertIsNone(f.takt.sperre)

    @je(WERTE, ZWANG + SPERREN)
    def test_nicht_von_selbst_solange_der_alte_befehl_noch_gelten_koennte(self, h, modus):
        """„Steuerung weg“, zweimal gelesen: Beendet wird nicht mehr, der Befehl läuft bis zum Rückfall weiter. Beim SMA ist
        die Pause da längst um."""
        f = unterwegs(h, modus)
        n, t0 = len(f.buch), f.t
        f.runde(t0 + 30, ende="steuerung_weg")
        f.laufen(t0 + 45, ende="steuerung_weg")
        self.assertEqual((f.takt.beschaeftigt, f.takt.sperre, f.takt.grund), (False, BA, "steuerung_weg"))
        frei_ab = max(t0 + 30 + PAUSE[h], t0 + VERLOREN[h])
        for t in (t0 + 30 + PAUSE["sma"], frei_ab - 1):
            f.takt.steht_auf_automatik(t)
            self.assertEqual((f.takt.sperre, f.takt.zustand), (BA, "gesperrt"), t - t0)
        f.takt.steht_auf_automatik(frei_ab)
        self.assertEqual((f.takt.sperre, f.takt.grund, f.takt.zustand), (None, "steuerung_weg", "bereit"))
        self.assertEqual(f.seit(n), [])

    @je(WERTE, ("automatik", "freigeben"))
    def test_ein_mensch_loest_sofort(self, h, wie):
        f = unterwegs(h, LADEN)
        f.runde(f.t + 30, ende="steuerung_weg")
        f.laufen(f.t + 15, ende="steuerung_weg")
        getattr(f.takt, wie)(f.t)
        self.assertEqual((f.takt.sperre, f.takt.zustand), (None, "bereit"))

    @je(WERTE)
    def test_von_selbst_zaehlt_ab_dem_letzten_ende(self, h):
        """Auch ab dem Start: Wann davor Schluss war, ist dann nicht bekannt."""
        f = Fahrt(h, start=1000.0, sperre=(BA, "soc_oben"))
        f.takt.steht_auf_automatik(1000.0 + PAUSE[h] - 1)
        self.assertEqual(f.takt.sperre, BA)
        f.takt.beenden("zuruecksetzen", 1000.0 + PAUSE[h] - 1)
        f.takt.steht_auf_automatik(1000.0 + PAUSE[h] + 5)
        self.assertEqual(f.takt.sperre, BA)
        f.takt.steht_auf_automatik(1000.0 + 2 * PAUSE[h])
        self.assertIsNone(f.takt.sperre)

    @je(WERTE)
    def test_ende_von_aussen_wenn_nichts_laeuft(self, h):
        f = Fahrt(h, sperre=(BA, "soc_oben"))
        f.takt.beenden("neu_laden", 5.0)
        self.assertEqual((f.takt.sperre, f.takt.grund), (BA, "soc_oben"))
        f.takt.beenden("knopf", 6.0)
        self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "knopf"))
        self.abgelehnt("gesperrt", lambda: f.modus(LADEN, 10), BF, "knopf")
        f = Fahrt(h)
        f.takt.beenden("diesen_code_gibt_es_nicht", 5.0)
        self.assertEqual(f.takt.sperre, BF, "im Zweifel die strenge Sperre")


class Annehmen(Pruefer):
    @je(WERTE, ZWANG + SPERREN)
    def test_auswahl_zeigt_den_modus_sofort(self, h, modus):
        f = bereit(h)
        f.modus(modus)
        self.assertEqual(f.takt.modus, modus)
        self.assertEqual(f.takt.naechste_s(f.t), 0)

    @je(WERTE, ("laden", "", "AUTO"))
    def test_unbekannter_modus(self, h, modus):
        f = bereit(h)
        self.abgelehnt("unbekannter_modus", lambda: f.modus(modus))
        f.ruhig()

    @je(WERTE, GRENZEN)
    def test_grenz_modus(self, h, modus):
        f = bereit(h)
        self.abgelehnt("modus_gesperrt", lambda: f.modus(modus), "nicht_in_dieser_fassung")
        f.ruhig()

    @je(WERTE, ZWANG + SPERREN)
    def test_gesperrter_modus_mit_grund(self, h, modus):
        f = Fahrt(h, freigabe=frei(ohne=(modus,)))
        self.abgelehnt("modus_gesperrt", lambda: f.modus(modus, 500), "nicht_belegt")
        f.ruhig()
        f = Fahrt(h, freigabe=SK.Freigabe(True, befehle={m: 500 for m in ZWANG + SPERREN if m != modus}))
        self.abgelehnt("modus_gesperrt", lambda: f.modus(modus, 500), "nicht_belegt")

    @je(WERTE, ((LADEN, 3000), (ENTLADEN, 500)))
    def test_grenzen_der_leistung(self, h, paar):
        modus, hoechste = paar
        f = unterwegs(h, modus, 300)
        for w, code in ((1, "leistung_klein"), (99, "leistung_klein"), (-500, "leistung_klein"),
                        (float("nan"), "leistung_klein"), (hoechste + 1, "leistung_gross")):
            self.abgelehnt(code, lambda: f.leistung(w))
            self.assertEqual((f.takt.modus, f.takt.leistung_w), (modus, 300))
        for w in (100, hoechste):
            f.leistung(w)
            self.assertEqual(f.takt.leistung_w, w)
            f.runde()
            self.assertEqual(f.buch[-1][2], f.satz(modus, w))

    @je(WERTE)
    def test_hoechste_leistung_kommt_aus_der_freigabe(self, h):
        f = Fahrt(h, freigabe=frei(laden=1500))
        f.modus(LADEN, 500)
        self.abgelehnt("leistung_gross", lambda: f.leistung(1501))
        f.leistung(1500)
        self.assertEqual(f.takt.leistung_w, 1500)

    @je(WERTE, SPERREN)
    def test_eine_sperre_hat_keine_leistung(self, h, modus):
        f = unterwegs(h, modus)
        f.leistung(0)
        self.assertEqual((f.takt.modus, f.takt.zustand), (modus, "steuert"))


class LeistungNachDemModus(Pruefer):
    @je(WERTE, ZWANG)
    def test_schreibt_erst_mit_leistung(self, h, modus):
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        f.laufen(f.t + 45)
        self.assertEqual((f.seit(n), f.takt.modus, f.takt.leistung_w, f.takt.zustand), ([], modus, 0, "wartet"))
        f.leistung(400, f.t + 5)
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(modus, 400))], "steuert"))

    @je(WERTE, ZWANG)
    def test_sechzig_sekunden(self, h, modus):
        f = bereit(h)
        f.modus(modus)
        t0 = f.t
        f.runde(t0 + 59)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.leistung(500, t0 + 59.5)
        f.runde()
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(modus, 500)))
        f = bereit(h)
        f.modus(modus)
        f.runde(t0 + 61)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "keine_leistung"))

    @je(WERTE, ZWANG)
    def test_leistung_von_vorher_zaehlt_nicht(self, h, modus):
        f = bereit(h)
        n = len(f.buch)
        f.leistung(500, modus=modus)
        f.modus(modus)
        f.laufen(f.t + 59)
        self.assertEqual((f.seit(n), f.takt.zustand), ([], "wartet"))
        f.runde(f.t + 2)
        self.assertEqual(f.takt.grund, "keine_leistung")

    @je(WERTE, (ZWANG, ZWANG[::-1]))
    def test_leistung_der_anderen_richtung_zaehlt_nicht(self, h, paar):
        modus, andere = paar
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        f.leistung(300, modus=andere)
        f.runde(f.t + 1)
        self.assertEqual((f.seit(n), f.takt.zustand), ([], "wartet"))
        f.leistung(400)
        f.runde()
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 400))])

    @je(WERTE, ZWANG)
    def test_derselbe_modus_verlaengert_die_frist_nicht(self, h, modus):
        f = bereit(h)
        t0 = f.t
        f.modus(modus)
        f.runde(t0 + 30)
        f.modus(modus, t0 + 40)
        f.runde(t0 + 61)
        self.assertEqual((f.takt.modus, f.takt.grund), (AUTO, "keine_leistung"))

    @je(WERTE, ZWANG, (AUTO,) + SPERREN)
    def test_nach_dem_verlassen_steht_sie_auf_null(self, h, modus, nach):
        f = unterwegs(h, modus, 500)
        f.modus(nach, f.t + 20)
        self.assertEqual(f.takt.leistung_w, 0)
        f.runde()
        n = len(f.buch)
        f.modus(modus, f.t + 20)
        self.assertEqual(f.takt.leistung_w, 0)
        f.runde()
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])


class LeistungGeaendert(Pruefer):
    @je(WERTE, ((LADEN, 3000, 500), (LADEN, 500, 3000), (ENTLADEN, 500, 200)))
    def test_sofort_eine_runde(self, h, paar):
        modus, w, neu = paar
        f = unterwegs(h, modus, w)
        f.leistung(neu, f.t + 5)
        self.assertEqual((f.takt.leistung_w, f.takt.naechste_s(f.t)), (neu, 0))
        a = f.runde()
        self.assertEqual(f.buch[-1], (f.t, "befehl", f.satz(modus, neu)))
        self.assertEqual(a.vorher, f.satz(modus, w))

    @je(WERTE, ZWANG)
    def test_dieselbe_noch_einmal(self, h, modus):
        f = unterwegs(h, modus, 500)
        nummer, s = f.takt.nummer, f.takt.naechste_s(f.t + 5)
        f.leistung(500, f.t + 5)
        self.assertEqual((f.takt.nummer, f.takt.naechste_s(f.t)), (nummer, s))

    @je(WERTE, ZWANG)
    def test_ohne_freigegebenen_modus_nur_gemerkt(self, h, modus):
        f = Fahrt(h, freigabe=nicht_frei())
        f.leistung(500, 10, modus=modus)
        f.ruhig("aus")

    @je(WERTE, ZWANG)
    def test_null_ist_wie_auto(self, h, modus):
        f = unterwegs(h, modus)
        f.leistung(0, f.t + 20)
        self.assertEqual((f.takt.modus, f.takt.naechste_s(f.t)), (AUTO, 0))
        f.laufen(f.t + 100)
        self.assertEqual(f.nach_dem_letzten_befehl(), [("beenden", f.ende(modus))])
        self.assertIsNone(f.takt.sperre)
        f.ruhig()

    @je(WERTE, (ZWANG, ZWANG[::-1]), (0, 300))
    def test_andere_richtung_aendert_nichts(self, h, paar, w):
        modus, andere = paar
        f = unterwegs(h, modus, 500)
        f.leistung(w, f.t + 5, modus=andere)
        self.assertEqual((f.takt.modus, f.takt.leistung_w), (modus, 500))
        f.runde(f.t + 100)
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(modus, 500)))


class Runden(Pruefer):
    @je(ZWANG + SPERREN)
    def test_kostal_schreibt_jede_runde(self, modus):
        f = unterwegs("kostal", modus)
        t0, n = f.t, len(f.buch)
        f.laufen(t0 + 60)
        self.assertEqual([t - t0 for t, _art, _satz in f.buch[n:]], [15, 30, 45, 60])
        self.assertEqual(set(art for art, _satz in f.seit(n)), {"befehl"})

    def test_kostal_ab_beginn_der_runde(self):
        f = bereit("kostal")
        f.modus(KEIN_ENTLADEN)
        a = f.takt.runde({"da": 1}, f.t)
        f.takt.geschrieben(a, dict(a.satz), f.t + 11)
        self.assertEqual(f.takt.naechste_s(f.t + 11), 4)
        self.assertEqual(f.takt.naechste_s(f.t + 15), 0)
        self.assertEqual(f.takt.naechste_s(f.t + 40), 0)

    @je(ZWANG + SPERREN)
    def test_sma_liest_alle_30_und_schreibt_alle_60(self, modus):
        f = unterwegs("sma", modus)
        t0, n = f.t, len(f.buch)
        self.assertEqual(f.takt.naechste_s(t0), 30)
        f.laufen(t0 + 240)
        self.assertEqual([t - t0 for t, _art, _satz in f.buch[n:]], [60, 120, 180, 240])

    def test_sma_grenze_der_60_sekunden(self):
        f = unterwegs("sma", KEIN_ENTLADEN)
        t0, n = f.t, len(f.buch)
        self.assertEqual(f.runde(t0 + 59).art, "nichts")
        self.assertEqual(f.seit(n), [])
        self.assertEqual(f.runde(t0 + 59.6).art, "befehl", "eine Runde kommt nie auf den Punkt")

    def test_sma_ab_beginn_der_runde(self):
        """Der Satz braucht einige Sekunden. Zählte es ab seinem Ende, käme der nächste erst nach 90 s."""
        f = bereit("sma")
        f.modus(KEIN_ENTLADEN)
        a = f.takt.runde({"da": 1}, f.t)
        f.takt.geschrieben(a, {}, f.t + 6)
        self.assertEqual([f.takt.runde({"da": 1}, f.t + s).art for s in (30, 60)], ["nichts", "befehl"])

    def test_sma_neue_offene_grenzen_gehen_mit_der_naechsten_runde_hinaus(self):
        f = unterwegs("sma", KEIN_ENTLADEN)
        f.freigabe(frei(offen=(5000.0, 5000.0)), f.t + 10)
        self.assertEqual(f.runde(f.t + 20).art, "befehl")

    @je(("geschrieben", "fehlgeschlagen"))
    def test_eine_runde_ohne_schreiben_aendert_nichts_am_vorigen_satz(self, melden):
        f = unterwegs("sma", KEIN_ENTLADEN)
        a = f.runde(f.t + 30)
        self.assertEqual(a.art, "nichts")
        getattr(f.takt, melden)(a, {} if melden == "geschrieben" else None, f.t)
        f.runde(f.t + 31)  # Fahrt vergleicht ``vorher``

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_jedem_neuen_befehl_sofort(self, h, modus):
        f = unterwegs(h, modus)
        for neu in (m for m in ZWANG + SPERREN if m != modus):
            g = unterwegs(h, modus)
            g.modus(neu, g.t + 1)
            self.assertEqual(g.takt.naechste_s(g.t), 0)
        f.modus(AUTO, f.t + 1)
        self.assertEqual(f.takt.naechste_s(f.t), 0)

    @je(WERTE, ZWANG + SPERREN)
    def test_derselbe_befehl_noch_einmal(self, h, modus):
        f = unterwegs(h, modus)
        nummer, s = f.takt.nummer, f.takt.naechste_s(f.t + 5)
        f.modus(modus, f.t + 5)
        self.assertEqual((f.takt.nummer, f.takt.naechste_s(f.t)), (nummer, s))
        self.assertEqual((f.takt.modus, f.takt.leistung_w, f.takt.zustand),
                         (modus, 500 if modus in ZWANG else 0, "steuert"))


class Wechsel(Pruefer):
    """Jeder Modus nach jedem anderen, mit und ohne Freigabe für den direkten Weg auf eine Sperre."""

    def _fahrt(self, h, direkt, von):
        if von == AUTO:
            return bereit(h, direkt=direkt)
        f = unterwegs(h, von, direkt=direkt)
        f.laufen(f.t + 400)  # auch die Zeiten nach dem Start sind lange vorbei
        return f

    @je(WERTE, (False, True), ZWANG + SPERREN)
    def test_auf_automatik(self, h, direkt, von):
        f = self._fahrt(h, direkt, von)
        n = len(f.buch)
        f.modus(AUTO)
        self.assertEqual(f.takt.modus, AUTO)
        f.runde()
        self.assertEqual(f.seit(n), [("beenden", f.ende(von))])
        f.ruhig()
        self.assertIsNone(f.takt.sperre)
        f.laufen(f.t + 1000)
        self.assertEqual(len(f.buch), n + 1)

    @je(WERTE, (False, True), (AUTO,) + ZWANG + SPERREN, ZWANG)
    def test_auf_laden_oder_entladen(self, h, direkt, von, nach):
        if von == nach:
            return
        f = self._fahrt(h, direkt, von)
        t0, n = f.t, len(f.buch)
        f.modus(nach)
        self.assertEqual((f.takt.modus, f.takt.leistung_w), (nach, 0))
        f.runde()
        davor = f.seit(n)
        if von in ZWANG:  # der alte Befehl läuft nicht weiter
            self.assertEqual(davor, [("beenden", f.ende(von))])
        else:
            self.assertIn(davor, ([], [("beenden", f.ende(von))]) if von != AUTO else ([],))
        self.assertEqual(f.takt.zustand, "wartet")
        f.laufen(t0 + 40)
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])
        n = len(f.buch)
        f.leistung(400, t0 + 45)
        f.runde()
        self.assertEqual(f.seit(n), [("befehl", f.satz(nach, 400))])
        self.assertEqual(f.takt.zustand, "steuert")

    @je(WERTE, (False, True), (AUTO,) + ZWANG + SPERREN, SPERREN)
    def test_auf_eine_sperre(self, h, direkt, von, nach):
        if von == nach:
            return
        f = self._fahrt(h, direkt, von)
        t0, n = f.t, len(f.buch)
        f.modus(nach)
        f.runde()
        if von in ZWANG and not direkt:
            self.assertEqual((f.seit(n), f.takt.zustand), ([("beenden", f.ende(von))], "wartet"))
            f.laufen(t0 + PAUSE[h] - 1)
            self.assertEqual((len(f.buch), f.takt.zustand, f.takt.modus), (n + 1, "wartet", nach))
            f.runde(t0 + PAUSE[h] + 1)
            n += 1
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(nach))], "steuert"))

    @je(WERTE, (ZWANG, ZWANG[::-1]))
    def test_neue_leistung_ersetzt_das_beenden(self, h, paar):
        """Kommt sie noch vor der Runde, braucht es kein Beenden: Der neue Satz überschreibt den alten."""
        von, nach = paar
        f = unterwegs(h, von)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        f.leistung(400)
        f.runde()
        self.assertEqual(f.seit(n), [("befehl", f.satz(nach, 400))])


class Pausen(Pruefer):
    """Bis eine Sperre beginnen darf."""

    @je(SPERREN)
    def test_kostal_nach_dem_start(self, modus):
        f = Fahrt("kostal", start=50)
        f.modus(modus, 60)
        f.runde()
        self.assertEqual((f.takt.modus, f.takt.zustand), (modus, "wartet"))
        f.laufen(50 + 239)
        self.assertEqual(f.buch, [], "ohne vorher zu schreiben")
        f.runde(50 + 241)
        self.assertEqual(f.seit(0), [("befehl", f.satz(modus))])

    def test_kostal_lange_nach_dem_start_sofort(self):
        f = Fahrt("kostal")
        f.modus(KEIN_ENTLADEN, 241)
        f.runde()
        self.assertEqual(f.seit(0), [("befehl", f.satz(KEIN_ENTLADEN))])

    def test_kostal_nach_dem_start_direkt(self):
        f = Fahrt("kostal", direkt=True)
        f.modus(KEIN_ENTLADEN, 1)
        f.runde()
        self.assertEqual(f.seit(0), [("befehl", f.satz(KEIN_ENTLADEN))])

    @je(ZWANG, (False, True))
    def test_kostal_laden_darf_sofort_nach_dem_start(self, modus, direkt):
        f = Fahrt("kostal", direkt=direkt)
        f.modus(modus, 1)
        f.leistung(500)
        f.runde()
        self.assertEqual(f.seit(0), [("befehl", f.satz(modus, 500))])

    @je(ZWANG, (False, True))
    def test_sma_schreibt_nach_dem_start_einmal_automatik(self, modus, direkt):
        f = Fahrt("sma", direkt=direkt)
        f.modus(modus, 5)
        f.leistung(500)
        f.runde()
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde(6)
        self.assertEqual(f.seit(1), [("befehl", f.satz(modus, 500))])
        f.modus(AUTO, 100)
        f.runde()
        n = len(f.buch)
        f.befehl(modus, 400, 200)
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 400))], "nur vor dem ersten Befehl überhaupt")

    @je(SPERREN)
    def test_sma_sperre_nach_dem_start(self, modus):
        f = Fahrt("sma")
        f.modus(modus, 2000)
        f.runde()
        self.assertEqual((f.seit(0), f.takt.zustand), ([("beenden", f.ende(None))], "wartet"))
        self.assertEqual(f.takt.naechste_s(f.t), 30, "in der Pause nur lesen, im gewohnten Abstand")
        f.laufen(2059)
        self.assertEqual(len(f.buch), 1)
        f.runde(2061)
        self.assertEqual(f.seit(1), [("befehl", f.satz(modus))])

    def test_sma_sperre_nach_dem_start_direkt_ohne_pause(self):
        f = Fahrt("sma", direkt=True)
        f.modus(KEIN_ENTLADEN, 5)
        f.runde()
        f.runde(6)
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(KEIN_ENTLADEN)))

    @je(WERTE)
    def test_ab_dem_eigenen_beenden(self, h):
        """Erst „auto“, später die Sperre: Die Pause läuft ab dem Beenden, und beendet wird nur einmal."""
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 20)
        f.runde()
        t1, n = f.t, len(f.buch)
        f.modus(KEIN_ENTLADEN, t1 + 20)
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual((f.seit(n), f.takt.zustand), ([], "wartet"))
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n), [("befehl", f.satz(KEIN_ENTLADEN))])

    @je(WERTE)
    def test_lange_nach_dem_beenden_sofort(self, h):
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 20)
        f.runde()
        n = len(f.buch)
        f.modus(KEIN_ENTLADEN, f.t + PAUSE[h] + 1)
        f.runde()
        self.assertEqual(f.seit(n), [("befehl", f.satz(KEIN_ENTLADEN))])

    @je(WERTE)
    def test_derselbe_befehl_beginnt_die_pause_nicht_neu(self, h):
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 20)
        f.runde()
        t1, n = f.t, len(f.buch)
        f.modus(KEIN_ENTLADEN, t1 + PAUSE[h] - 10)
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(f.seit(n), [])
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n), [("befehl", f.satz(KEIN_ENTLADEN))])

    @je(WERTE)
    def test_andere_sperre_in_der_pause(self, h):
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 20)
        f.runde()
        t1, n = f.t, len(f.buch)
        f.modus(KEIN_LADEN, t1 + PAUSE[h] - 10)
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(f.seit(n), [])
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n), [("befehl", f.satz(KEIN_LADEN))])

    @je(WERTE, ZWANG, SPERREN)
    def test_in_der_pause_zaehlt_nichts(self, h, von, nach):
        f = unterwegs(h, von)
        f.modus(nach, f.t + 5)
        f.runde()
        for _ in range(5):
            f.runde(f.t + 10, folgt=False, w=2000)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.zustand), (nach, None, "wartet"))

    @je(WERTE)
    def test_auto_in_der_pause(self, h):
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 20)
        f.runde()
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.laufen(f.t + 1000)
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])
        f.ruhig()

    @je(WERTE, ZWANG)
    def test_laden_in_der_pause(self, h, modus):
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 20)
        f.runde()
        n = len(f.buch)
        f.befehl(modus, 400, f.t + 10)
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 400))])

    @je(WERTE)
    def test_auch_nach_einem_versuch(self, h):
        """Der Sollwert kam vielleicht an, obwohl das Schreiben scheiterte."""
        f = bereit(h)
        f.modus(LADEN)
        f.leistung(500)
        f.runde(fehler=None)
        n = len(f.buch)
        f.modus(KEIN_ENTLADEN, f.t + 5)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), n + 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(KEIN_ENTLADEN))])

    @je(WERTE, (None, 6, 2), SPERREN)
    def test_auch_ein_halbes_beenden_zaehlt(self, h, fehler, modus):
        """Es beendete vielleicht einen Sollwert: Die Pause läuft neu, und der nächste Versuch schreibt dasselbe."""
        f = bereit(h, direkt=True)
        f.befehl(LADEN)
        t0 = f.t
        f.befehl(modus, t=t0 + 5)  # ohne Pause: Der Sollwert könnte noch gelten
        f.laufen(t0 + PAUSE[h] - 5)
        f.modus(AUTO)
        f.runde(fehler=fehler)
        self.assertEqual(f.versucht[-1][1:], ("beenden", f.ende(None)))
        f.freigabe(frei())  # von jetzt an mit Pause
        n = len(f.buch)
        f.laufen(t0 + PAUSE[h] + 6)
        self.assertEqual(f.seit(n), [("beenden", f.ende(None))])
        t1 = f.buch[-1][0]
        f.modus(modus)
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual((len(f.buch), f.takt.zustand), (n + 1, "wartet"))
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(modus))])

    @je(WERTE, ZWANG)
    def test_ausgegeben_ohne_rueckmeldung_kam_vielleicht_an(self, h, modus):
        """Der Auftrag ist draußen, aber niemand meldet, was daraus wurde. Dann eine Sperre ohne Pause: Am Ende geht auch der
        Sollwert weg."""
        f = bereit(h, direkt=True)
        f.modus(modus)
        f.leistung(500)
        self.assertEqual(f.takt.runde({"da": 1}, f.t).art, "befehl")
        f.befehl(KEIN_ENTLADEN, t=f.t + 5)
        f.modus(AUTO, f.t + 5)
        f.runde()
        self.assertEqual(f.buch[-1][1:], ("beenden", f.ende(None)))


class SperrCode(Pruefer):
    """Warum gesperrt ist, sagt ``sperr_code`` – auch wenn in ``grund`` gerade steht, wie es um das Beenden steht."""

    @je(WERTE, ZWANG + SPERREN)
    def test_knopf_ohne_verbindung(self, h, modus):
        f = unterwegs(h, modus)
        self.assertIsNone(f.takt.sperr_code)
        f.takt.beenden("knopf", f.t + 5)
        f.laufen(f.t + 40, netz=False)
        self.assertEqual((f.takt.grund, f.takt.sperre, f.takt.sperr_code), ("beenden_misslungen", BF, "knopf"))
        # so gespeichert, nennt der nächste Takt den richtigen Grund
        neu = Fahrt(h, start=5.0, sperre=(f.takt.sperre, f.takt.sperr_code)).takt
        self.assertEqual((neu.sperre, neu.sperr_code, neu.grund, neu.zustand), (BF, "knopf", "knopf", "gesperrt"))

    @je(WERTE, ((2, "abgelehnt", "beenden_aufgegeben"), (6, "abgelehnt", "beenden_misslungen")))
    def test_abgelehnt_und_das_beenden_auch(self, h, fall):
        ausnahme, code, grund = fall
        f = unterwegs(h, LADEN)
        while f.takt.modus != AUTO:
            f.runde(f.t + 61, fehler=ausnahme)
        f.laufen(f.t + 40, fehler=ausnahme)
        self.assertEqual((f.takt.grund, f.takt.sperre, f.takt.sperr_code), (grund, BF, code))

    @je(WERTE)
    def test_die_strengere_sperre_bleibt(self, h):
        f = Fahrt(h)
        for code, sperre, bleibt in (("automatik", None, None), ("zuruecksetzen", BA, "zuruecksetzen"),
                                     ("neu_laden", BA, "zuruecksetzen"), ("knopf", BF, "knopf"),
                                     ("zuruecksetzen", BF, "knopf")):
            f.takt.beenden(code, f.t + 1)
            self.assertEqual((f.takt.sperre, f.takt.sperr_code), (sperre, bleibt), code)

    @je(WERTE, ((BA, "automatik"), (BA, "steht_auf_automatik"), (BA, "freigeben"), (BF, "freigeben")))
    def test_geloest_ist_er_weg(self, h, paar):
        f = Fahrt(h, sperre=(paar[0], "soc_oben"))
        self.assertEqual(f.takt.sperr_code, "soc_oben")
        getattr(f.takt, paar[1])(5000.0)
        self.assertEqual((f.takt.sperre, f.takt.sperr_code, f.takt.grund), (None, None, "soc_oben"))


class GeloesteSperre(Pruefer):
    @je(WERTE, ("automatik", "freigeben", "von selbst"))
    def test_ihr_grund_kommt_nicht_wieder(self, h, wie):
        """Eine gelöste Sperre erklärt nichts mehr: Kommt das Beenden eines späteren Befehls nie an, steht das da."""
        f = unterwegs(h, LADEN)
        f.runde(f.t + LESEN[h], ende="soc_oben")
        f.laufen(f.t + 1000)
        self.assertEqual((f.takt.sperre, f.takt.grund), (BA, "soc_oben"))
        {"automatik": f.takt.automatik, "freigeben": f.takt.freigeben, "von selbst": f.takt.steht_auf_automatik}[wie](f.t)
        f.befehl(LADEN)
        f.modus(AUTO, f.t + 5)
        f.laufen(f.t + 1000, fehler=None)
        self.assertEqual(f.takt.grund, "beenden_aufgegeben")
        f.ruhig()


class Start(Pruefer):
    @je(WERTE, (
            (ENTLADEN, "soc_unten"), (KEIN_LADEN, "soc_unten_sperre"), (LADEN, "soc_oben"), (LADEN, "steuerung_weg"),
            (KEIN_ENTLADEN, "steuerung_weg")))
    def test_verletzte_startregel_schreibt_nichts(self, h, paar):
        modus, code = paar
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)  # angenommen: geprüft wird erst mit den ersten gelesenen Werten
        if modus in ZWANG:
            f.leistung(500)
        f.laufen(f.t + 100, start=code, ende=code)
        self.assertEqual(f.seit(n), [])
        self.assertEqual((f.takt.sperre, f.takt.grund), (BA, code))
        f.ruhig("gesperrt")

    @je(WERTE, ZWANG + SPERREN)
    def test_die_startregel_gilt_nur_am_anfang(self, h, modus):
        f = unterwegs(h, modus)
        f.runde(f.t + 100, start="soc_unten")
        self.assertEqual((f.takt.modus, f.buch[-1][1:]), (modus, ("befehl", f.satz(modus, 500))))


class NachHartemEnde(Pruefer):
    """Home Assistant ist ohne Beenden stehen geblieben: Ob von uns noch etwas läuft, weiß nach dem Start niemand. Von selbst
    wird nichts geschrieben. Der Knopf beendet, solange der Wechselrichter nicht selbst übernommen haben kann."""

    T0 = 1000.0

    @je(WERTE, (None, (BA, "soc_oben"), (BF, "folgt_nicht"), (BF, "knopf")))
    def test_der_knopf_beendet(self, h, sperre):
        for s in (0, 5, VERLOREN[h] - 1):
            f = Fahrt(h, start=self.T0, sperre=sperre)
            f.takt.beenden("knopf", self.T0 + s)
            f.runde(self.T0 + s)
            self.assertEqual((f.seit(0), f.takt.sperre), ([("beenden", f.ende(None))], BF))
            self.assertEqual(f.takt.grund, sperre[1] if sperre and sperre[0] == BF else "knopf")
            f.ruhig("gesperrt")
            f.takt.beenden("knopf", f.t + 1)
            f.ruhig("gesperrt")  # jetzt ist bekannt, dass nichts mehr steht

    @je(WERTE)
    def test_danach_ist_nichts_mehr_zu_beenden(self, h):
        for s in (VERLOREN[h] + 1, 5000):
            f = Fahrt(h, start=self.T0)
            f.takt.beenden("knopf", self.T0 + s)
            f.ruhig("gesperrt")
            f.takt.freigeben(self.T0 + s)
            f.laufen(self.T0 + 7000)
            f.modus(KEIN_ENTLADEN)
            f.laufen(self.T0 + 7061)
            arten = [art for art, _g in itertools.groupby(art for art, _satz in f.seit(0))]
            self.assertEqual(arten, ["beenden", "befehl"][h == "kostal":])

    @je(WERTE, SPERREN)
    def test_auch_nach_einer_halben_sperre_ist_unbekannt_was_davor_lief(self, h, modus):
        """Eine Sperre nimmt einen Sollwert von vor dem Start nicht weg."""
        f = Fahrt(h, start=self.T0, direkt=True)
        f.modus(modus, self.T0 + 5)
        f.runde(fehler=None)
        f.takt.beenden("knopf", self.T0 + VERLOREN[h] - 5)
        f.t = self.T0 + VERLOREN[h] - 5
        f.runde()
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])

    @je(WERTE, ("auto", "neu_laden", "herunterfahren", "zuruecksetzen"))
    def test_sonst_schreibt_nichts(self, h, wie):
        f = Fahrt(h, start=self.T0)
        f.modus(AUTO, self.T0 + 5) if wie == "auto" else f.takt.beenden(wie, self.T0 + 5)
        f.laufen(self.T0 + 5000)
        self.assertEqual(f.buch, [])

    @je(WERTE, (None, 6, 2))
    def test_der_knopf_versucht_es_weiter(self, h, fehler):
        f = Fahrt(h, start=self.T0)
        f.takt.beenden("knopf", self.T0 + 5)
        f.laufen(self.T0 + VERLOREN[h] - 1, fehler=fehler)
        self.assertEqual([t - self.T0 for t, _art, _satz in f.versucht],
                         [s for s in (5, 15, 25, 85, 145, 205, 265, 325, 385) if s < VERLOREN[h]])
        self.assertEqual(f.takt.grund, "beenden_misslungen")
        f.laufen(self.T0 + 5000)
        self.assertEqual((f.buch, f.takt.grund), ([], "knopf"))

    @je(WERTE)
    def test_der_knopf_schreibt_nichts_wenn_die_steuerung_weg_ist(self, h):
        f = Fahrt(h, start=self.T0)
        f.takt.beenden("knopf", self.T0)
        f.laufen(self.T0 + 5000, ende="steuerung_weg")
        self.assertEqual((f.buch, f.takt.grund), ([], "beenden_steuerung_weg"))

    @je(WERTE, SPERREN)
    def test_vor_der_naechsten_sperre_wird_es_nachgeholt(self, h, modus):
        f = Fahrt(h, start=self.T0, direkt=False)
        f.takt.beenden("knopf", self.T0)
        f.laufen(self.T0 + 5000, fehler=None)
        f.takt.freigeben(f.t)
        f.modus(modus)
        f.runde()
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(1), [("befehl", f.satz(modus))])

    @je(WERTE, SPERREN)
    def test_eine_misslungene_sperre_ersetzt_das_unbekannte_nicht(self, h, modus):
        f = Fahrt(h, start=self.T0, direkt=True)
        f.takt.beenden("knopf", self.T0)
        f.laufen(self.T0 + VERLOREN[h], fehler=None)
        f.takt.freigeben(f.t)
        f.modus(modus)
        f.runde(fehler=None)
        f.modus(AUTO, f.t + VERLOREN[h] - 5)
        f.runde()
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])

    @je(WERTE, ZWANG)
    def test_der_knopf_beim_warten_auf_die_leistung(self, h, modus):
        f = Fahrt(h, start=self.T0)
        f.modus(modus, self.T0 + 5)
        f.runde()
        n = len(f.buch)
        f.takt.beenden("knopf", f.t + 5)
        f.runde()
        self.assertEqual(f.seit(n), [("beenden", f.ende(None))])
        f.ruhig("gesperrt")

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_einem_eigenen_befehl_ist_alles_bekannt(self, h, modus):
        f = Fahrt(h, start=self.T0, direkt=True)
        f.modus(modus, self.T0 + 5)
        if modus in ZWANG:
            f.leistung(500)
        f.laufen(self.T0 + 35)
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(modus, 500)))
        n = len(f.buch)
        f.modus(AUTO)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        f.takt.beenden("knopf", f.t + 5)
        f.ruhig("gesperrt")

    @je((False, True), ("probe_fehlt", "ui_fehlt"))
    def test_der_knopf_vor_der_ersten_lese_probe(self, ist_frei, davor):
        """So lange sind die offenen Grenzen nicht bekannt. Sobald sie es sind, wird sofort beendet. Ebenso, wenn die Version
        der Kostal-Oberfläche fehlt."""
        class OhneGrenzen(Attrappe):
            def beenden(self, modus, freigabe):
                if freigabe.offen is None:
                    raise ValueError("offene Grenzen unbekannt")
                return super().beenden(modus, freigabe)

        f = Fahrt("kostal", start=self.T0, freigabe=nicht_frei(davor), regeln=OhneGrenzen(WERTE["kostal"]))
        f.takt.beenden("knopf", self.T0 + 5)
        with mock.patch.object(SK, "_LOGGER") as log:
            f.laufen(self.T0 + 40)
        self.assertEqual((f.buch, log.mock_calls, f.takt.beschaeftigt), ([], [], True))
        f.freigabe(frei() if ist_frei else nicht_frei("wartezeit", offen=(6900.0, 6800.0)), self.T0 + 41)
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual((f.seit(0), f.takt.grund), ([("beenden", f.ende(None))], "knopf"))
        f.ruhig("gesperrt" if ist_frei else "aus")

    NIE = ("modell", "test_fehlt", "beenden_widerlegt", "beenden_unbelegt", "sperre_unbelegt", "sperre_widerlegt",
           "offen_fehlt", "offen_ausserhalb", "kein_befehl", "allein_fehlt", "haekchen_fehlt")
    WARTEN = ("probe_fehlt", "byte_reihenfolge", "modell_fehlt", "firmware_fehlt")
    SONST = ("steuerung_weg", "wartezeit")
    OFFENE = (6900.0, 6800.0)

    @je(WERTE, NIE)
    def test_ohne_beleg_schreibt_der_knopf_nichts(self, h, grund):
        """Weiß 2.0 von keinem eigenen Befehl und fehlt mehr als die Lese-Probe, sperrt der Knopf nur und sagt es."""
        for davor in (("steuerung_weg", grund), (grund, "probe_fehlt")):
            f = Fahrt(h, start=self.T0, freigabe=nicht_frei(*davor, offen=self.OFFENE))
            f.takt.beenden("knopf", self.T0 + 5)
            self.assertEqual((f.takt.sperre, f.takt.sperr_code, f.takt.grund), (BF, *["knopf_nichts_geschrieben"] * 2))
            f.ruhig("aus")
            f.laufen(self.T0 + 5000)
            self.assertEqual(f.buch, [])

    @je(WERTE, SONST)
    def test_sind_alle_befehle_gesperrt_schreibt_der_knopf_nichts(self, h, grund):
        """Neben einem anderen Grund steht „kein_befehl“ nicht da, es gilt aber dasselbe. Fehlt nur ein Befehl nicht, wird
        beendet, und ohne Lese-Probe entscheidet es sich noch nicht."""
        def f_(anzahl, *gruende):
            gesperrt = dict.fromkeys((LADEN, ENTLADEN, *SPERREN)[:anzahl], "rueckfall_unbelegt")
            f = Fahrt(h, start=self.T0, freigabe=SK.Freigabe(
                frei=False, gruende=gruende, gesperrt=gesperrt, offen=self.OFFENE))
            f.takt.beenden("knopf", self.T0 + 5)
            return f
        f = f_(4, grund)
        self.assertEqual((f.takt.sperre, f.takt.sperr_code, f.takt.grund), (BF, *["knopf_nichts_geschrieben"] * 2))
        f.ruhig("aus")
        f.laufen(self.T0 + 5000)
        self.assertEqual(f.buch, [])
        f = f_(3, grund)
        f.runde()
        self.assertEqual((f.seit(0), f.takt.grund), ([("beenden", f.ende(None))], "knopf"))
        f = f_(4, grund, "probe_fehlt")
        self.assertEqual((f.takt._vermutet, f.takt.grund, f.takt.beschaeftigt), (True, "knopf", True))

    @je(WERTE)
    def test_ein_anderer_sperrgrund_bleibt_gespeichert(self, h):
        f = Fahrt(h, start=self.T0, sperre=(BF, "folgt_nicht"), freigabe=nicht_frei("test_fehlt"))
        f.takt.beenden("knopf", self.T0 + 5)
        self.assertEqual((f.takt.sperr_code, f.takt.grund), ("folgt_nicht", "knopf_nichts_geschrieben"))

    @je(WERTE, ("neu_laden", "herunterfahren", "zuruecksetzen"))
    def test_nur_der_knopf_sagt_dass_nichts_geschrieben_wurde(self, h, code):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei("test_fehlt"))
        f.takt.beenden(code, self.T0 + 5)
        self.assertEqual(f.takt.grund, code if code == "zuruecksetzen" else None)

    @je(WERTE)
    def test_ist_die_zeit_um_wartet_der_knopf_auf_nichts(self, h):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei("probe_fehlt"))
        f.takt.beenden("knopf", self.T0 + VERLOREN[h] + 1)
        f.ruhig("aus")
        f.freigabe(nicht_frei("test_fehlt"), f.t + 5)
        self.assertEqual((f.takt.grund, f.takt.sperr_code), ("knopf", "knopf"))

    @je(WERTE, NIE)
    def test_was_von_2_0_steht_beendet_der_knopf_auch_ohne_beleg(self, h, grund):
        f = unterwegs(h, LADEN)
        f.freigabe(nicht_frei(grund, offen=self.OFFENE), f.t + 5)
        n = len(f.buch)
        f.runde(fehler=None)
        f.takt.beenden("knopf", f.t + 1)
        f.runde()
        self.assertEqual((f.seit(n), f.takt.grund, f.takt.sperre), ([("beenden", f.ende(LADEN))], "knopf", BF))

    @je(NIE)
    def test_ein_halbes_beenden_vor_dem_ersten_befehl_ist_von_2_0(self, grund):
        f = Fahrt("sma", start=self.T0)
        f.modus(LADEN, self.T0 + 5)
        f.leistung(500)
        f.runde(fehler=None)
        f.freigabe(nicht_frei(grund, offen=self.OFFENE), self.T0 + 6)
        f.takt.beenden("knopf", self.T0 + 7)
        f.runde()
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])

    @je(WERTE, SONST)
    def test_andere_gruende_halten_den_knopf_nicht_auf(self, h, grund):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei(grund, offen=self.OFFENE))
        f.takt.beenden("knopf", self.T0 + 5)
        f.runde()
        self.assertEqual((f.seit(0), f.takt.grund), ([("beenden", f.ende(None))], "knopf"))

    @je(WERTE, WARTEN, (*NIE, *SONST, "frei"))
    def test_solange_die_lese_probe_fehlt_wartet_der_knopf(self, h, grund, danach):
        """Er schreibt nichts, was nicht belegt ist, und nichts geht verloren: Mit der Probe entscheidet es sich."""
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei(grund, offen=self.OFFENE))
        f.takt.beenden("knopf", self.T0 + 5)
        self.assertTrue(f.takt._vermutet)
        f.laufen(self.T0 + 40)
        self.assertEqual((f.buch, f.versucht, f.takt.beschaeftigt, f.takt.grund), ([], [], True, "knopf"))
        f.freigabe(nicht_frei(grund, offen=self.OFFENE), self.T0 + 41)
        self.assertTrue(f.takt._vermutet)
        f.freigabe(frei() if danach == "frei" else nicht_frei(danach, offen=self.OFFENE), self.T0 + 42)
        self.assertFalse(f.takt._vermutet)
        if danach in self.NIE:
            self.assertEqual((f.takt.sperre, f.takt.sperr_code, f.takt.grund), (BF, *["knopf_nichts_geschrieben"] * 2))
            f.laufen(self.T0 + 5000)
            self.assertEqual(f.buch, [])
        else:
            self.assertEqual(f.takt.naechste_s(f.t), 0)
            f.runde()
            self.assertEqual((f.seit(0), f.takt.grund), ([("beenden", f.ende(None))], "knopf"))
        f.ruhig("gesperrt" if danach == "frei" else "aus")

    @je(WERTE)
    def test_wartet_der_knopf_zu_lange_erfaehrt_man_es(self, h):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei("probe_fehlt", offen=self.OFFENE))
        f.takt.beenden("knopf", self.T0 + 5)
        f.laufen(self.T0 + 60)
        self.assertEqual(f.takt.grund, "knopf")
        f.laufen(self.T0 + 100)
        self.assertEqual((f.takt.grund, f.takt.sperr_code), ("beenden_misslungen", "knopf"))
        f.freigabe(nicht_frei("test_fehlt"), self.T0 + 101)
        self.assertEqual((f.takt.grund, f.takt.sperr_code), ("knopf_nichts_geschrieben",) * 2)
        f.ruhig("aus")

    @je(WERTE)
    def test_der_knopf_wartet_nur_solange_noch_etwas_stehen_kann(self, h):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei("probe_fehlt", offen=self.OFFENE))
        f.takt.beenden("knopf", self.T0 + 5)
        f.laufen(self.T0 + VERLOREN[h] + 1)
        self.assertEqual((f.buch, f.takt.grund, f.takt._vermutet), ([], "knopf", False))
        f.ruhig("aus")

    @je(WERTE)
    def test_noch_einmal_gedrueckt_gilt_was_inzwischen_bekannt_ist(self, h):
        f = Fahrt(h, start=self.T0, freigabe=nicht_frei("probe_fehlt", offen=self.OFFENE))
        f.takt.beenden("knopf", self.T0 + 5)
        f.takt.beenden("knopf", self.T0 + 6)
        self.assertTrue(f.takt._vermutet)
        f.freigabe(nicht_frei("test_fehlt"), self.T0 + 7)
        f.takt.beenden("knopf", self.T0 + 8)
        self.assertEqual(f.takt.grund, "knopf_nichts_geschrieben")
        f.ruhig("aus")

    @je((LADEN, ENTLADEN, *SPERREN), ("vorher", "waehrend", "nachher"), ("auto", "knopf"))
    def test_ein_begonnenes_beenden_vor_dem_ersten_befehl_wird_zu_ende_gefuehrt(self, modus, wann, wie):
        """Es kam vielleicht zur Hälfte an."""
        def ende():
            f.modus(AUTO) if wie == "auto" else f.takt.beenden("knopf", f.t)

        f = Fahrt("sma", start=self.T0)
        f.modus(modus, self.T0 + VERLOREN["sma"] + 50)
        if modus in ZWANG:
            f.leistung(500)
        f.runde(fehler=None, **({} if wann == "nachher" else {"dazwischen" if wann == "vorher" else "waehrend": ende}))
        f.t += 3
        if wann == "nachher":
            ende()
        self.assertEqual(f.takt.beschaeftigt, wann != "vorher")
        if wann == "vorher":  # der Auftrag war veraltet und wurde verworfen: Es ist nichts begonnen
            self.assertEqual(f.versucht, [])
            f.ruhig("bereit" if wie == "auto" else "gesperrt")
            return
        self.assertEqual(f.takt.naechste_s(f.t), 7 if wann == "waehrend" else 0)  # der erste Versuch zählt schon
        f.laufen(f.t + 15, fehler=None)
        self.assertEqual({art for _t, art, _satz in f.versucht}, {"beenden"})
        f.laufen(f.t + 100)
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])
        self.assertEqual(f.takt.grund, {"auto": "automatik", "knopf": "knopf"}[wie])
        f.ruhig("bereit" if wie == "auto" else "gesperrt")

    def test_auch_das_hoechstens_bis_er_selbst_uebernimmt(self):
        f = Fahrt("sma", start=self.T0)
        t0 = self.T0 + 5000
        f.modus(LADEN, t0)
        f.leistung(500)
        f.runde(fehler=None)
        f.modus(AUTO, t0 + 5)
        f.laufen(t0 + 1000, fehler=None)
        self.assertEqual([t - t0 for t, _art, _satz in f.versucht], [0, 5, 15, 25, 85, 145, 205, 265, 325, 385])
        self.assertEqual((f.buch, f.takt.grund), ([], "beenden_aufgegeben"))

    @je((LADEN, *SPERREN))
    def test_ein_begonnenes_beenden_braucht_keine_messwerte(self, modus):
        f = Fahrt("sma", start=self.T0)
        f.modus(modus, self.T0 + 400)
        if modus == LADEN:
            f.leistung(500)
        f.runde(fehler=None)
        f.runde(f.t + 10, fehlt=True)
        self.assertEqual(f.seit(0), [("beenden", f.ende(None))])

    @je((LADEN, *SPERREN), (2, 6))
    def test_ein_abgelehntes_beenden_vor_dem_ersten_befehl(self, modus, ausnahme):
        """Abgelehnt: danach höchstens ein Versuch. Beschäftigt: weiter."""
        f = Fahrt("sma", start=self.T0)
        f.modus(modus, self.T0 + 400)
        if modus == LADEN:
            f.leistung(500)
        while f.takt.modus != AUTO:
            f.runde(f.t + 10, fehler=ausnahme)
        n = len(f.versucht)
        self.assertEqual((n, f.takt.sperre, f.takt.grund), (1 if ausnahme == 2 else 3, BF, "abgelehnt"))
        f.laufen(f.t + 100, fehler=ausnahme)
        self.assertEqual(len(f.versucht) - n, 1 if ausnahme == 2 else 4)


class BeendenWiederholen(Pruefer):
    """Drei Versuche im Abstand von 10 s, danach alle 60 s – bis es gelingt oder der Wechselrichter selbst übernommen hat."""

    @je(WERTE, ZWANG + SPERREN, ({"fehler": None}, {"fehler": 6}, {"fehler": 2}, {"netz": False}))
    def test_bis_der_wechselrichter_selbst_uebernimmt(self, h, modus, kw):
        f = unterwegs(h, modus)
        t0, n = f.t, len(f.buch)
        f.modus(AUTO, t0 + 10)
        zeiten = [s for s in (10, 20, 30, 90, 150, 210, 270, 330, 390) if s < VERLOREN[h]]
        for i, s in enumerate(zeiten):
            self.assertEqual(f.t + f.takt.naechste_s(f.t), t0 + s)
            self.assertTrue(f.takt.beschaeftigt)
            f.runde(t0 + s, **kw)
            self.assertEqual(f.takt.grund, "beenden_misslungen" if i >= 2 else "automatik")
            self.assertEqual(f.takt.zustand, "bereit" if i < 2 and kw.get("fehler") else "gestoert")
        if "fehler" in kw:
            self.assertEqual([(t - t0, art) for t, art, _satz in f.versucht], [(s, "beenden") for s in zeiten])
        f.laufen(t0 + VERLOREN[h] - 1, **kw)
        self.assertEqual((f.takt.grund, f.takt.beschaeftigt), ("beenden_misslungen", True))
        f.laufen(t0 + VERLOREN[h] + 1, **kw)
        self.assertEqual((f.seit(n), f.takt.grund, f.takt.sperre), ([], "beenden_aufgegeben", None))
        f.ruhig()  # auch nicht mehr gestört
        self.assertEqual(len(f.versucht), len(zeiten) if "fehler" in kw else 0)

    @je(WERTE, ZWANG + SPERREN, (3, 4))
    def test_es_gelingt_doch_noch(self, h, modus, fehlversuche):
        """Der Grund sagt danach wieder, warum der Befehl zu Ende ist."""
        for ende, grund, sperre in ((lambda f: f.modus(AUTO), "automatik", None),
                                    (lambda f: f.takt.beenden("knopf", f.t), "knopf", BF)):
            f = unterwegs(h, modus)
            n = len(f.buch)
            f.t += 10
            ende(f)
            t0 = f.t
            for s in (0, 10, 20, 80)[:fehlversuche]:
                f.runde(t0 + s, fehler=None)
            self.assertEqual(f.takt.grund, "beenden_misslungen")
            f.laufen(f.t + 61)
            self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
            self.assertEqual((f.takt.grund, f.takt.sperre), (grund, sperre))
            f.ruhig("gesperrt" if sperre else "bereit")

    @je(WERTE, ("knopf", "zuruecksetzen"))
    def test_danach_steht_dort_wieder_der_grund_der_sperre(self, h, code):
        f = unterwegs(h, LADEN)
        t0 = f.t
        f.takt.beenden(code, t0 + 5)
        f.t += 5
        f.laufen(t0 + VERLOREN[h] - 1, fehler=None)
        self.assertEqual(f.takt.grund, "beenden_misslungen")
        f.laufen(t0 + VERLOREN[h] + 1, fehler=None)
        self.assertEqual((f.takt.grund, f.takt.sperre), (code, SK.ENDEN[code]))

    @je(WERTE)
    def test_abstand_ab_dem_ende_eines_versuchs(self, h):
        """Ein Versuch kann lange dauern, bis er scheitert; es bleibt bei drei schnellen."""
        f = unterwegs(h, LADEN)
        t0 = f.t
        f.modus(AUTO, t0)
        for beginn, ende, danach in ((0, 31, 10), (41, 60, 10), (70, 75, 60)):
            a = f.takt.runde({"da": 1}, t0 + beginn)
            self.assertEqual(a.art, "beenden")
            f.takt.fehlgeschlagen(a, None, t0 + ende)
            self.assertEqual(f.takt.naechste_s(t0 + ende), danach)

    @je(WERTE)
    def test_auch_ohne_jede_rueckmeldung(self, h):
        f = unterwegs(h, LADEN)
        t0 = f.t
        f.modus(AUTO)
        zeiten = []
        while len(zeiten) < 99 and (s := f.takt.naechste_s(f.t)) < math.inf:
            f.t += s
            if f.takt.runde({"da": 1}, f.t).art == "beenden":
                zeiten.append(f.t - t0)
            self.assertEqual(f.takt.grund, "automatik" if len(zeiten) < 4 else (
                "beenden_misslungen" if f.t < t0 + VERLOREN[h] else "beenden_aufgegeben"))
        self.assertEqual(zeiten, [s for s in (0, 10, 20, 80, 140, 200, 260, 320, 380) if s < VERLOREN[h]])

    @je(WERTE, ZWANG + SPERREN)
    def test_die_frist_zaehlt_ab_dem_letzten_befehl(self, h, modus):
        """Nicht ab dem Ende und nicht ab einem Versuch zu beenden."""
        f = unterwegs(h, modus)
        t0 = f.t
        f.runde(t0 + 60)
        f.modus(AUTO, t0 + VERLOREN[h])
        f.laufen(t0 + 60 + VERLOREN[h] + 200, fehler=None)
        zeiten = [t - t0 - VERLOREN[h] for t, _art, _satz in f.versucht]
        self.assertEqual((zeiten, f.takt.grund), ([0, 10, 20], "beenden_aufgegeben"))

    @je(WERTE, ZWANG + SPERREN)
    def test_die_frist_zaehlt_ab_dem_ende_des_schreibens(self, h, modus):
        f = unterwegs(h, modus)
        a = f.takt.runde({"da": 1}, f.t + 61)
        t1 = f.t + 61 + 8
        f.takt.geschrieben(a, dict(a.satz), t1)
        f.modus(AUTO, t1 + VERLOREN[h] - 5)
        self.assertEqual((a.art, f.takt.runde({"da": 1}, f.t).art), ("befehl", "beenden"))

    @je(WERTE, ZWANG + SPERREN)
    def test_ein_gescheiterter_befehl_kam_vielleicht_an(self, h, modus):
        """Auch er zählt für die Frist: Der Wechselrichter hielte ihn von da an."""
        f = unterwegs(h, modus)
        t0 = f.t
        f.runde(t0 + 90, fehler=None)
        f.modus(AUTO, t0 + 95)
        f.laufen(t0 + 90 + VERLOREN[h] + 100, fehler=None)
        self.assertGreater(f.versucht[-1][0], t0 + 90 + VERLOREN[h] - 60)
        self.assertLess(f.versucht[-1][0], t0 + 90 + VERLOREN[h])

    @je(WERTE, ZWANG + SPERREN)
    def test_hat_er_schon_uebernommen_wird_nichts_mehr_geschrieben(self, h, modus):
        """Ein Beenden finge beim Kostal wieder von vorn an: Der Akku stünde noch einmal eine Wartezeit lang."""
        for s, geschrieben in ((-1, 1), (-0.3, 0), (1, 0)):  # eine Runde kommt auch einmal etwas zu früh
            f = unterwegs(h, modus)
            n = len(f.buch)
            f.modus(AUTO, f.t + VERLOREN[h] + s)
            f.runde()
            self.assertEqual((len(f.buch) - n, f.takt.grund), (geschrieben, "automatik"))
            f.ruhig()

    @je(WERTE, ZWANG + SPERREN, ("auto", "knopf"))
    def test_auf_wunsch_sofort(self, h, modus, wie):
        """Noch einmal „auto“ oder der Knopf: nicht auf die nächsten 60 s warten."""
        f = unterwegs(h, modus)
        t0, n = f.t, len(f.buch)
        f.modus(AUTO, t0)
        f.laufen(t0 + 25, fehler=None)
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("beenden_misslungen", 55))
        for s, fehler in ((30, None), (35, 6), (40, OK)):
            f.modus(AUTO, t0 + s) if wie == "auto" else f.takt.beenden("knopf", t0 + s)
            self.assertEqual(f.takt.naechste_s(t0 + s), 0)
            f.runde(t0 + s, fehler=fehler)
            self.assertEqual(f.takt.naechste_s(f.t), math.inf if fehler is OK else 10)
        self.assertEqual((f.seit(n), len(f.versucht)), ([("beenden", f.ende(modus))], 5))
        self.assertEqual((f.takt.grund, f.takt.sperre), ("automatik", None) if wie == "auto" else ("knopf", BF))

    @je(WERTE, ZWANG + SPERREN)
    def test_noch_einmal_auto_wenn_nichts_aussteht(self, h, modus):
        """Geschrieben wird nur, wenn von uns noch etwas stehen könnte."""
        f = unterwegs(h, modus)
        f.modus(AUTO, f.t + 5)
        f.runde()
        n = len(f.buch)
        f.modus(AUTO, f.t + 5)
        f.ruhig()
        f = unterwegs(h, modus)
        f.modus(AUTO)
        f.laufen(f.t + VERLOREN[h] + 1, fehler=None)
        f.modus(AUTO)
        f.laufen(f.t + 100)
        self.assertEqual((len(f.buch), f.takt.grund), (n - 1, "beenden_aufgegeben"))
        f.ruhig()

    @je(WERTE, ZWANG + SPERREN, (False, True))
    def test_noch_einmal_auto_nach_steuerung_weg(self, h, modus, wieder_da):
        """Der Befehl endete ohne ein Schreiben. Hört der Wechselrichter wieder auf uns, wird es nachgeholt."""
        f = unterwegs(h, modus)
        n = len(f.buch)
        for s in (30, 10):
            f.runde(f.t + s, ende="steuerung_weg")
        self.assertEqual((f.takt.naechste_s(f.t), f.takt.grund, f.takt.sperre), (math.inf, "steuerung_weg", BA))
        f.modus(AUTO, f.t + 5)
        f.laufen(f.t + 30, ende=None if wieder_da else "steuerung_weg")
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))] if wieder_da else [])
        self.assertEqual((f.takt.grund, f.takt.sperre), ("steuerung_weg", BA))
        f.ruhig("gesperrt")

    @je(WERTE)
    def test_steuerung_weg_zaehlt_je_verlangen(self, h):
        f = unterwegs(h, LADEN)
        n = len(f.buch)
        for _ in range(3):
            f.modus(AUTO, f.t + 5)
            f.runde(ende="steuerung_weg")
            self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("automatik", 10))
        f.runde(f.t + 10)
        self.assertEqual(f.seit(n), [("beenden", f.ende(LADEN))])

    @je(WERTE, SPERREN)
    def test_der_alte_grund_kommt_nicht_wieder(self, h, modus):
        """Ein neuer Befehl wartet schon: Dass das Beenden davor gelingt, sagt über ihn nichts."""
        f = unterwegs(h, LADEN)
        f.runde(f.t + 30, ende="soc_oben", fehler=None)
        self.assertEqual((f.takt.grund, f.versucht[-1][1]), ("soc_oben", "beenden"))
        f.takt.automatik(f.t + 1)
        f.modus(modus, f.t + 1)
        f.runde()
        self.assertEqual((f.buch[-1][1], f.takt.modus, f.takt.grund), ("beenden", modus, None))

    @je(WERTE)
    def test_neu_verlangt_waehrend_eines_versuchs(self, h):
        """Danach gelten wieder drei Versuche."""
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 10)
        f.runde(waehrend=lambda: f.takt.beenden("knopf", f.t), fehler=None)
        t0 = f.t
        f.laufen(t0 + 50, fehler=None)
        self.assertEqual(([t - t0 for t, _art, _satz in f.versucht], f.takt.sperre), ([0, 0, 10, 20], BF))

    @je(WERTE)
    def test_der_grund_der_sperre_bleibt(self, h):
        f = unterwegs(h, LADEN)
        f.takt.beenden("knopf", f.t + 5)
        f.t += 5
        f.laufen(f.t + 100, fehler=None)
        self.assertEqual(f.takt.grund, "beenden_misslungen")
        self.abgelehnt("gesperrt", lambda: f.modus(LADEN), BF, "knopf")

    @je(WERTE, ZWANG + SPERREN)
    def test_hat_er_laengst_selbst_uebernommen_ist_nichts_misslungen(self, h, modus):
        f = unterwegs(h, modus)
        f.laufen(f.t + 1100, netz=False)
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("verbindung", math.inf))

    @je(WERTE, ZWANG + SPERREN)
    def test_alte_stoerung_gehoert_nicht_zum_neuen_befehl(self, h, modus):
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 10)
        f.laufen(f.t + 100, fehler=None)
        f.modus(modus)
        self.assertEqual(f.takt.zustand, "gestoert", "das Beenden steht noch aus, die Störung ist nicht alt")
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 10)
        f.laufen(f.t + VERLOREN[h], fehler=None)
        f.modus(modus)
        self.assertEqual(f.takt.zustand, "wartet")

    @je(WERTE, ZWANG + SPERREN)
    def test_auch_ganz_ohne_verbindung_ist_irgendwann_schluss(self, h, modus):
        f = unterwegs(h, modus)
        f.modus(AUTO, f.t + 10)
        f.laufen(f.t + VERLOREN[h], netz=False)
        self.assertEqual((f.takt.naechste_s(f.t), f.takt.grund), (math.inf, "beenden_aufgegeben"))

    @je(WERTE, ZWANG + SPERREN)
    def test_der_zweite_versuch_gelingt(self, h, modus):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.runde(fehler=None)
        f.laufen(f.t + 200)
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
        self.assertNotEqual(f.takt.grund, "beenden_misslungen")
        f.ruhig()

    @je(WERTE, SPERREN)
    def test_sperre_wartet_auf_das_beenden(self, h, modus):
        f = unterwegs(h, LADEN)
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.runde(fehler=None)
        f.modus(modus, f.t + 1)
        self.assertEqual(f.takt.modus, modus)
        f.runde()
        self.assertEqual(f.seit(n), [("beenden", f.ende(LADEN))])
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), n + 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(modus))])

    @je(WERTE, ZWANG + SPERREN, SPERREN)
    def test_auch_eine_sperre_ohne_pause_wartet_darauf(self, h, von, nach):
        f = unterwegs(h, von, direkt=True)
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.runde(fehler=None)
        f.modus(nach, f.t + 1)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(nach))])

    @je(WERTE, ZWANG + SPERREN, ZWANG, (False, True))
    def test_laden_mit_leistung_ersetzt_es(self, h, von, nach, direkt):
        f = unterwegs(h, von, direkt=direkt)
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.runde(fehler=None)
        f.befehl(nach, 400, f.t + 1)
        self.assertEqual(f.seit(n), [("befehl", f.satz(nach, 400))])
        if direkt:  # und es steht auch später nicht mehr aus
            f.befehl(KEIN_ENTLADEN, t=f.t + 5)
            self.assertEqual(len(f.buch), n + 2)

    @je(WERTE, ZWANG, ZWANG + SPERREN)
    def test_beenden_vor_einem_neuen_befehl_bald_noch_einmal(self, h, von, nach):
        if von == nach:
            return
        f = unterwegs(h, von)
        f.modus(nach, f.t + 5)
        f.runde(fehler=None)
        self.assertEqual((f.versucht[-1][1], f.takt.naechste_s(f.t)), ("beenden", 10))
        f = unterwegs(h, von)
        f.runde(f.t + 61, fehler=None)
        self.assertEqual((f.versucht[-1][1], f.takt.naechste_s(f.t)), ("befehl", LESEN[h]))

    @je(WERTE, SPERREN, (False, True))
    def test_nach_fehlversuchen_steht_vielleicht_noch_etwas(self, h, modus, aufgegeben):
        f = unterwegs(h, LADEN)
        n = len(f.buch)
        f.modus(AUTO, f.t + 10)
        f.laufen(f.t + (VERLOREN[h] if aufgegeben else 100), fehler=None)
        self.assertEqual(f.takt.grund, "beenden_aufgegeben" if aufgegeben else "beenden_misslungen")
        f.modus(modus, f.t + 1)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), n + 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(modus))])

    @je(WERTE, ZWANG, SPERREN)
    def test_nach_steuerung_weg_steht_noch_etwas(self, h, von, modus):
        """Dort wurde nicht beendet: Vor der nächsten Sperre wird es nachgeholt."""
        f = unterwegs(h, von)
        n = len(f.buch)
        for s in (30, 10):
            f.runde(f.t + s, ende="steuerung_weg")
        self.assertFalse(f.takt.beschaeftigt)
        f.takt.automatik(f.t + 5)
        f.modus(modus, f.t + 5)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), n + 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(modus))])

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_abgelehnt_hoechstens_ein_versuch(self, h, modus):
        f = unterwegs(h, modus)
        f.runde(f.t + 61, fehler=2)
        f.laufen(f.t + 200, fehler=2)
        self.assertEqual([art for _t, art, _satz in f.versucht], ["befehl", "beenden"])
        self.assertEqual((f.takt.sperre, f.takt.grund, f.takt.naechste_s(f.t)), (BF, "beenden_aufgegeben", math.inf))
        if h == "sma":  # auf Wunsch noch einer; beim Kostal ist die Zeit schon um
            f.modus(AUTO)
            f.laufen(f.t + 30, fehler=2)
            self.assertEqual(len(f.versucht), 3)
            self.abgelehnt("gesperrt", lambda: f.modus(LADEN), BF, "abgelehnt")

    @je(WERTE)
    def test_eine_alte_ablehnung_gilt_nicht_fuer_den_naechsten_befehl(self, h):
        f = unterwegs(h, LADEN)
        f.runde(f.t + 61, fehler=2)
        f.runde()
        f.takt.freigeben(f.t)
        f.befehl(LADEN, t=f.t + 100)
        n = len(f.buch)
        f.runde(f.t + 30, ende="steuerung_weg")
        f.modus(AUTO, f.t + 5)
        for s in (0, 10, 10):
            self.assertEqual(f.runde(f.t + s, fehler=None).art, "beenden")
        f.laufen(f.t + 60)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_abgelehnt_zaehlt_nur_ein_geschriebener_versuch(self, h, modus):
        """Ohne Verbindung wurde nichts versucht: Das Beenden kommt, sobald sie wieder da ist."""
        for geht in (True, False):
            f = unterwegs(h, modus)
            n = len(f.buch)
            f.runde(f.t + 61, fehler=2)
            danach = f.t + VERLOREN[h] - 20
            f.laufen(danach, netz=False)
            self.assertEqual((len(f.versucht), f.takt.grund, f.takt.beschaeftigt), (1, "abgelehnt", True))
            f.laufen(danach + 11, fehler=OK if geht else 6)
            self.assertEqual(f.seit(n), [("beenden", f.ende(modus))] if geht else [])
            self.assertEqual(len(f.versucht), 1 if geht else 2)
            self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)),
                             ("abgelehnt" if geht else "beenden_aufgegeben", math.inf))

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_abgelehnt_ganz_ohne_verbindung(self, h, modus):
        f = unterwegs(h, modus)
        f.runde(f.t + 61, fehler=2)
        f.laufen(f.t + VERLOREN[h] - 1, netz=False)
        self.assertTrue(f.takt.beschaeftigt)
        f.laufen(f.t + 2, netz=False)
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("abgelehnt", math.inf))

    @je(WERTE)
    def test_nach_abgelehnt_auch_ohne_rueckmeldung_nur_einer(self, h):
        f = unterwegs(h, LADEN)
        f.runde(f.t + 61, fehler=2)
        self.assertEqual(f.takt.runde({"da": 1}, f.t).art, "beenden")
        self.assertEqual(f.takt.runde({"da": 1}, f.t + 30).art, "nichts")
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t + 30)), ("beenden_aufgegeben", math.inf))

    @je(WERTE, ZWANG + SPERREN)
    def test_nach_abgelehnt_zaehlt_ein_veralteter_satz_nicht(self, h, modus):
        """Home Assistant stand beim Beenden still, der Rest ging nicht mehr hinaus. Abgelehnt hat das niemand: Es kommt noch
        einmal."""
        f = unterwegs(h, modus)
        f.runde(f.t + 61, fehler=2)
        n = len(f.buch)
        a = f.takt.runde({"da": 1}, f.t)
        self.assertEqual(a.art, "beenden")
        f.takt.fehlgeschlagen(a, None, f.t, veraltet=True)
        self.assertEqual((f.takt.beschaeftigt, f.takt.grund, f.takt.naechste_s(f.t)), (True, "abgelehnt", 10))
        f.zuletzt = None
        f.laufen(f.t + 1000)
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
        self.assertEqual((f.takt.grund, f.takt.beschaeftigt), ("abgelehnt", False))

    @je(WERTE)
    def test_ein_veralteter_satz_zaehlt_sonst_wie_eine_verbindung_die_weg_ist(self, h):
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 5)
        for n in range(3):
            a = f.takt.runde({"da": 1}, f.t)
            self.assertEqual(a.art, "beenden")
            f.takt.fehlgeschlagen(a, None, f.t, veraltet=True)
            self.assertEqual(f.takt.grund, "beenden_misslungen" if n == 2 else "automatik")
            f.t += f.takt.naechste_s(f.t)

    @je(WERTE, ZWANG + SPERREN, ((6, 6, 6), (5, 6, 5)))
    def test_nach_dreimal_beschaeftigt_geht_das_beenden_weiter(self, h, modus, folge):
        """Beschäftigt ist nicht abgelehnt: Der Befehl endet, das Beenden darf mehr als einmal versucht werden."""
        f = unterwegs(h, modus)
        for s, ausnahme in zip((61, 91, 121), folge):
            f.runde(FRUEH + s, fehler=ausnahme)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "abgelehnt"))
        t0, n = f.t, len(f.buch)
        f.laufen(t0 + 100, fehler=6)
        self.assertEqual([t - t0 for t, art, _satz in f.versucht if art == "beenden"], [0, 10, 20, 80])
        self.assertEqual(f.takt.grund, "beenden_misslungen")
        f.laufen(t0 + 141)
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
        self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "abgelehnt"))

    @je(WERTE, ((6, 6, 2), (6, 2), (5, 4)))
    def test_abgelehnt_nach_beschaeftigt_ist_abgelehnt(self, h, folge):
        f = unterwegs(h, LADEN)
        for s, ausnahme in zip((61, 91, 121), folge):
            f.runde(FRUEH + s, fehler=ausnahme)
        self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "abgelehnt"))
        f.laufen(f.t + 100, fehler=6)
        self.assertEqual([art for _t, art, _satz in f.versucht].count("beenden"), 1)

    @je(WERTE, ZWANG + SPERREN)
    def test_die_sperre_zu_loesen_nimmt_das_beenden_nicht_weg(self, h, modus):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.takt.beenden("zuruecksetzen", f.t + 5)
        f.takt.automatik(f.t + 6)
        f.t += 6
        f.laufen(f.t + 100)
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
        f.ruhig()

    @je(WERTE, ZWANG + SPERREN)
    def test_der_grund_bleibt_auch_wenn_vorher_jemand_loest(self, h, modus):
        f = unterwegs(h, modus)
        f.runde(f.t + 30, ende="soc_oben", fehler=None)
        f.takt.automatik(f.t + 1)
        f.laufen(f.t + 60)
        self.assertEqual((f.takt.sperre, f.takt.grund, f.takt.zustand), (None, "soc_oben", "bereit"))


# ---- Endgründe -------------------------------------------------------------------------------------------------------


def _gelesen(**gelesen):
    """Der Endgrund steht in den gelesenen Werten."""
    def tun(h, modus):
        f = unterwegs(h, modus)
        f.runde(f.t + 30, **gelesen)
        return f
    return tun


def _von_aussen(code):
    def tun(h, modus):
        f = unterwegs(h, modus)
        f.takt.beenden(code, f.t + 5)
        f.t += 5
        _T.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        return f
    return tun


def _dreimal(**kw):
    def tun(h, modus):
        f = unterwegs(h, modus)
        for s in (61, 91, 121):
            _T.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
            f.runde(FRUEH + s, **kw)
        return f
    return tun


def _automatik(h, modus):
    f = unterwegs(h, modus)
    f.modus(AUTO, f.t + 5)
    f.runde()
    return f


def _hoechstdauer(h, modus):
    f = unterwegs(h, modus)
    for s in range(90, TAG, 90):
        f.runde(FRUEH + s)
    f.runde(FRUEH + TAG - 1)
    _T.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
    f.runde(FRUEH + TAG + 1)
    return f


def _verbindung(h, modus):
    f = unterwegs(h, modus)
    for s in (*range(100, 900, 100), 899):
        f.runde(FRUEH + s, netz=False)
        _T.assertEqual((f.takt.modus, f.takt.sperre, f.takt.zustand), (modus, None, "gestoert"))
    f.runde(FRUEH + 901, netz=False)
    _T.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "verbindung"))
    return f


def _abgelehnt(h, modus):
    f = unterwegs(h, modus)
    f.runde(f.t + 61, fehler=2)
    return f


def _zurueckgelesen(h, modus):
    f = unterwegs(h, modus)
    f.runde(f.t + 15, zurueck={FALSCH: None})
    _T.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
    f.runde(f.t + 15, zurueck={FALSCH: None})
    return f


def _zu_hoch(h, modus):
    f = unterwegs(h, modus)
    w = 1001 if modus == ENTLADEN else -1001
    f.runde(f.t + 61, w=w)
    _T.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
    f.runde(f.t + 30, w=w)
    return f


def _freigabe_weg(h, modus):
    f = unterwegs(h, modus)
    f.takt.freigabe_neu(nicht_frei(), f.t + 5)
    f.t += 5
    _T.assertEqual(f.takt.naechste_s(f.t), 0)
    f.runde()
    return f


def _keine_leistung(h, modus):
    f = bereit(h)
    f.modus(modus)
    f.runde(f.t + 30)
    f.runde(f.t + 31)
    return f


ALLE = ZWANG + SPERREN
EINMAL, HOECHSTENS = "einmal", "höchstens einmal"
# Code → (Modi, Auslöser, wie oft danach beendet wird)
AUSLOESER = {
    "automatik": (ALLE, _automatik, EINMAL),
    "hoechstdauer": (ALLE, _hoechstdauer, EINMAL),
    "soc_unten": ((ENTLADEN,), _gelesen(ende="soc_unten"), EINMAL),
    "soc_unten_sperre": ((KEIN_LADEN,), _gelesen(ende="soc_unten_sperre"), EINMAL),
    "soc_oben": ((LADEN,), _gelesen(ende="soc_oben"), EINMAL),
    "steuerung_weg": (ALLE, _gelesen(ende="steuerung_weg"), EINMAL),  # einmal gelesen; zweimal: siehe ``WerteFehlen``
    "verbindung": (ALLE, _verbindung, HOECHSTENS),
    "abgelehnt": (ALLE, _abgelehnt, EINMAL),
    "zurueckgelesen": (ALLE, _zurueckgelesen, EINMAL),
    "folgt_nicht": (ALLE, _dreimal(folgt=False), EINMAL),
    "leistung_zu_hoch": (ZWANG, _zu_hoch, EINMAL),
    "freigabe_weg": (ALLE, _freigabe_weg, EINMAL),
    "knopf": (ALLE, _von_aussen("knopf"), EINMAL),
    "keine_leistung": (ZWANG, _keine_leistung, HOECHSTENS),
    "neu_laden": (ALLE, _von_aussen("neu_laden"), EINMAL),
    "herunterfahren": (ALLE, _von_aussen("herunterfahren"), EINMAL),
    "zuruecksetzen": (ALLE, _von_aussen("zuruecksetzen"), EINMAL),
    "stillstand": (ALLE, _von_aussen("stillstand"), EINMAL),
}


# Beim SMA gibt es kein Zurücklesen
ZEILEN = [(h, code, modus) for h in WERTE for code, (modi, _tun, _oft) in AUSLOESER.items() for modus in modi
          if (h, code) != ("sma", "zurueckgelesen")]


class Endgruende(Pruefer):
    def test_jede_zeile_kommt_vor(self):
        self.assertEqual(set(AUSLOESER), set(SK.ENDEN) - {"knopf_nichts_geschrieben"})  # dieser beendet keinen Befehl

    @je(ZEILEN)
    def test_ende(self, zeile):
        """Auswahl „auto“, Leistung 0, einmal beenden, danach nie wieder ein Befehl; Sperre und Grund wie in der Tabelle."""
        h, code, modus = zeile
        _modi, ausloesen, wie_oft = AUSLOESER[code]
        f = ausloesen(h, modus)
        n = len(f.buch)
        f.laufen(f.t + 1000)
        self.assertEqual((f.takt.modus, f.takt.leistung_w), (AUTO, 0))
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])
        beendet = [("beenden", f.ende(modus))]
        erlaubt = {EINMAL: (beendet,), HOECHSTENS: ([], beendet, [("beenden", f.ende(None))])}[wie_oft]
        self.assertIn(f.nach_dem_letzten_befehl(), erlaubt)
        self.assertEqual(f.takt.sperre, SK.ENDEN[code])
        if code != "automatik":
            self.assertEqual(f.takt.grund, code)
        self.assertEqual(f.takt.naechste_s(f.t), math.inf)
        zustaende = {None: ("bereit",), "freigabe_weg": ("aus", "gesperrt")}
        self.assertIn(f.takt.zustand, zustaende.get(code if SK.ENDEN[code] else None, ("gesperrt",)))

    @je(ZEILEN)
    def test_danach(self, zeile):
        """Gesperrt, bis das Richtige sie löst; danach geht ein neuer Befehl."""
        h, code, modus = zeile
        f = AUSLOESER[code][1](h, modus)
        f.laufen(f.t + 1000)
        if code == "freigabe_weg":
            f.freigabe(frei())
        art = SK.ENDEN[code]
        if art is not None:
            self.abgelehnt("gesperrt", lambda: f.modus(LADEN), art, code)
            self.assertEqual(f.takt.modus, AUTO)
        if art == BF:
            f.takt.automatik(f.t)
            self.assertEqual((f.takt.sperre, f.takt.zustand), (BF, "gesperrt"))
            f.takt.freigeben(f.t)
        elif art == BA:
            f.takt.automatik(f.t)
        self.assertIsNone(f.takt.sperre)
        f.ruhig()
        f.befehl(LADEN, 500, f.t + 10)
        self.assertIsNone(f.takt.grund)

    @je(WERTE, ("knopf", "abgelehnt", "folgt_nicht"))
    def test_gesperrt_bleibt_gesperrt(self, h, code):
        """Ein späteres Ende macht aus „bis Freigabe“ nie „bis Automatik“."""
        f = AUSLOESER[code][1](h, LADEN)
        f.laufen(f.t + 100)
        for spaeter in ("zuruecksetzen", "neu_laden", "herunterfahren"):
            f.takt.beenden(spaeter, f.t)
            f.takt.automatik(f.t)
            self.assertEqual(f.takt.sperre, BF, spaeter)
        f.freigabe(nicht_frei())
        f.freigabe(frei())
        f.modus(AUTO)
        f.takt.automatik(f.t)
        self.assertEqual(f.takt.sperre, BF)
        self.abgelehnt("gesperrt", lambda: f.modus(LADEN), BF)

    @je(WERTE, ALLE)
    def test_loesen_beendet_keinen_befehl(self, h, modus):
        """Der Akku-Modus-Helfer steht auf „Automatik“, während jemand von Hand steuert."""
        f = unterwegs(h, modus)
        f.takt.automatik(f.t + 5)
        f.takt.freigeben(f.t + 5)
        f.runde(f.t + 61)
        self.assertEqual((f.takt.modus, f.buch[-1][1:]), (modus, ("befehl", f.satz(modus, 500))))


class Hoechstdauer(Pruefer):
    @je(WERTE, ALLE)
    def test_nichts_verlaengert_sie(self, h, modus):
        """Sie zählt ab der Wahl des Modus, nicht ab dem ersten Schreiben."""
        f = bereit(h)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(500, FRUEH + 50)
        for s in range(90, TAG, 90):
            if s == 20070:
                f.modus(modus, FRUEH + s)
            if s == 30060 and modus in ZWANG:
                f.leistung(300, FRUEH + s)
            if 40050 < s < 40500:  # eine Lücke, nach der er von vorn beginnt
                continue
            f.runde(FRUEH + s)
        f.runde(FRUEH + TAG - 1)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(FRUEH + TAG + 1)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "hoechstdauer"))


class Verbindung(Pruefer):
    @je(WERTE, ALLE, ({"netz": False}, {"fehler": None}, {"fehlt": True}))
    def test_gestoert_und_zurueck(self, h, modus, kw):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(f.t + 61, **kw)
        self.assertEqual((f.takt.zustand, f.takt.modus, f.seit(n)), ("gestoert", modus, []))
        self.assertLessEqual(f.takt.naechste_s(f.t), LESEN[h])
        f.runde(f.t + 30)
        self.assertEqual((f.takt.zustand, f.seit(n)), ("steuert", [("befehl", f.satz(modus, 500))]))

    @je(WERTE, ALLE)
    def test_grenze_bis_verloren(self, h, modus):
        """Bis zur Grenze läuft der Befehl einfach weiter, danach beginnt er von vorn, mit den Startregeln. Endet er daran,
        wird beendet, solange der alte Satz noch gelten könnte."""
        for s in (-1, 0):
            f = unterwegs(h, modus)
            f.runde(FRUEH + 60, netz=False)
            f.runde(FRUEH + NEU_AB[h] + s, start="soc_unten")
            self.assertEqual((f.takt.modus, f.buch[-1][:2]), (modus, (f.t, "befehl")))
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(FRUEH + 60, netz=False)
        f.runde(FRUEH + NEU_AB[h] + 1, start="soc_unten")
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "soc_unten"))
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))] if h == "sma" else [])
        f.laufen(f.t + 5000)
        f.ruhig("gesperrt")

    @je(WERTE, ALLE)
    def test_nach_verloren_beginnt_er_von_vorn(self, h, modus):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(FRUEH + 60, netz=False)
        t1 = FRUEH + NEU_AB[h] + 50  # beim SMA könnte der alte Satz noch gelten: ``Fahrt`` erwartet ihn als ``vorher``
        f.runde(t1, folgt=False)
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(modus, 500))], "steuert"))
        for s in (15, 30, 45, 59):  # eine neue Einschwingzeit
            f.runde(t1 + s, folgt=False)
        for s in (61, 76):
            f.runde(t1 + s, folgt=False)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(t1 + 91, folgt=False)
        self.assertEqual(f.takt.grund, "folgt_nicht")

    def nach_der_luecke(self, h, modus):
        """Der Befehl beginnt gerade von vorn, das erste Schreiben misslingt."""
        f = unterwegs(h, modus)
        f.runde(FRUEH + 60, netz=False)
        f.runde(FRUEH + NEU_AB[h] + 10, fehler=None)
        return f, len(f.buch)

    @je(WERTE, ALLE)
    def test_nach_der_luecke_beendet_er_sich_nicht_selbst(self, h, modus):
        """Fehlt danach ein Messwert, steht am Gerät höchstens sein eigener Satz, kein alter."""
        f, n = self.nach_der_luecke(h, modus)
        for _ in range(3):
            f.runde(f.t + LESEN[h], fehlt=True)
            self.assertEqual((f.seit(n), f.takt.modus, f.takt.zustand), ([], modus, "gestoert"))
        f.runde(f.t + LESEN[h])
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(modus, 500))], "steuert"))

    @je(WERTE, ALLE, ALLE)
    def test_nach_der_luecke_endet_er_fuer_einen_neuen_befehl(self, h, von, nach):
        """Auch ohne Messwerte und auch, wenn derselbe noch einmal gewählt wird."""
        f, n = self.nach_der_luecke(h, von)
        if nach == von:
            f.modus(AUTO, f.t + 1)
        f.modus(nach, f.t + 1)
        f.runde(f.t + 1, fehlt=True)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(SPERREN)
    def test_nach_der_luecke_mit_messwerten_zaehlt_jedes_hindernis(self, modus):
        """Kostal: vom Laden direkt auf die Sperre, dann ist „direkt“ nicht mehr erlaubt. Muss sie nach der Lücke noch einmal
        warten, wird beendet, was steht: Auch der Sollwert davor könnte noch gelten."""
        f = unterwegs("kostal", LADEN, direkt=True)
        f.befehl(modus, t=FRUEH + 5)
        f.freigabe(frei())
        n = len(f.buch)
        f.runde(FRUEH + 5 + NEU_AB["kostal"] + 5)
        self.assertEqual((f.seit(n), f.takt.modus), ([("beenden", f.ende(None))], modus))

    def luecke(self, f, **gelesen):
        f.runde(f.t + NEU_AB[f.h] + 10, **gelesen)

    def laeuft(self, f):
        self.assertEqual((f.takt.modus != AUTO, f.takt.sperre), (True, None))

    @je(WERTE, ZWANG)
    def test_nach_der_luecke_beginnt_folgt_nicht_neu(self, h, modus):
        f = unterwegs(h, modus)
        for s in (61, 30):
            f.runde(f.t + s, folgt=False)
        self.luecke(f)
        f.runde(f.t + 61, folgt=False)
        self.laeuft(f)

    @je(SPERREN)
    def test_nach_der_luecke_beginnt_das_fenster_neu(self, modus):
        """Vier in 20 Minuten, auch nicht hintereinander: Die drei von vor der Lücke zählen nicht mehr."""
        f = unterwegs("sma", modus)
        f.t += 1
        for _ in range(3):
            f.runde(f.t + 60, folgt=False)
            f.runde(f.t + 30)
        self.luecke(f)
        f.runde(f.t + 61, folgt=False)
        self.laeuft(f)

    @je(WERTE, ZWANG)
    def test_nach_der_luecke_beginnt_zu_hoch_neu(self, h, modus):
        w = -1200 if modus == LADEN else 1200
        f = unterwegs(h, modus)
        f.runde(f.t + 61, w=w)
        self.luecke(f)
        f.runde(f.t + 61, w=w)
        self.laeuft(f)

    @je(ALLE)
    def test_nach_der_luecke_beginnt_das_zuruecklesen_neu(self, modus):
        f = unterwegs("kostal", modus)
        f.runde(f.t + 15, zurueck={FALSCH: 1})
        self.luecke(f, zurueck={FALSCH: 1})
        self.laeuft(f)

    @je(WERTE, ALLE)
    def test_beschaeftigt_zaehlt_ueber_die_luecke_weiter(self, h, modus):
        """Wer dauernd „beschäftigt“ meldet, soll den Befehl beenden, auch wenn er dazwischen von vorn beginnt."""
        f = unterwegs(h, modus)
        f.runde(f.t + 61, fehler=6)
        self.luecke(f, fehler=6)
        self.laeuft(f)
        f.runde(f.t + 61, fehler=6)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "abgelehnt"))

    @je(WERTE, ALLE)
    def test_von_vorn_zaehlt_ab_dem_letzten_gelungenen_schreiben(self, h, modus):
        """Lesen geht, Schreiben nicht: Der Akku regelt wieder selbst, obwohl 2.0 es jede Runde versucht. Kein „folgt
        nicht“, das bis zur Freigabe sperrte."""
        f = unterwegs(h, modus)
        t0 = f.t
        while f.t < t0 + NEU_AB[h] + 150:
            f.runde(f.t + LESEN[h], fehler=None, folgt=f.t + LESEN[h] <= t0 + NEU_AB[h])
        self.laeuft(f)

    @je(WERTE, ALLE)
    def test_von_vorn_zaehlt_ab_dem_ende_des_schreibens(self, h, modus):
        f = unterwegs(h, modus)
        t = f.t + 60
        a = f.takt.runde({"da": 1}, t)
        f.takt.geschrieben(a, {}, t + 8)
        f.zuletzt = (a.satz, t + 8)
        f.runde(t + 8 + NEU_AB[h], start="soc_unten")
        self.laeuft(f)

    @je(SPERREN)
    def test_nach_der_luecke_steht_nur_der_eigene_befehl_dort_auch_nach_einem_beenden(self, modus):
        """Kostal wie oben, das Beenden gelingt, nach der Pause misslingt die Sperre und ein Messwert fehlt: Was jetzt am
        Gerät steht, ist höchstens die gewählte Sperre. Ein zweites Beenden wäre eines zu viel."""
        f = unterwegs("kostal", LADEN, direkt=True)
        f.befehl(modus, t=f.t + 5)
        f.freigabe(frei())
        n = len(f.buch)
        self.luecke(f)
        f.laufen(f.t + PAUSE["kostal"] - 1)
        f.runde(f.t + 15, fehler=None)
        self.assertEqual(f.versucht[-1][1], "befehl")
        f.runde(f.t + 15, fehlt=True)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(SPERREN)
    def test_nach_der_luecke_wartet_das_beenden_auf_messwerte(self, modus):
        """Wie oben, aber schon das Beenden misslingt und ein Messwert fehlt: Es folgt mit der nächsten lesbaren Runde."""
        f = unterwegs("kostal", LADEN, direkt=True)
        f.befehl(modus, t=f.t + 5)
        f.freigabe(frei())
        n = len(f.buch)
        self.luecke(f, fehler=None)
        f.runde(f.t + 15, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.zustand), ([], "gestoert"))
        f.runde(f.t + 15)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(WERTE, ZWANG)
    def test_nach_der_luecke_ist_eine_neue_leistung_kein_neuer_befehl(self, h, modus):
        """Am Gerät steht auch dann höchstens der eigene Befehl: Ohne Messwerte wird er nicht beendet."""
        f, n = self.nach_der_luecke(h, modus)
        f.leistung(400, f.t + 1)
        f.runde(f.t + 1, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus), ([], modus))
        f.runde(f.t + LESEN[h])
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 400))])

    @je(WERTE, ALLE)
    def test_nicht_lesbar_ist_wie_ohne_verbindung(self, h, modus):
        f = unterwegs(h, modus)
        for s in (*range(100, 900, 100), 899):
            f.runde(FRUEH + s, fehlt=True)
            self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(FRUEH + 901, fehlt=True)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "verbindung"))

    @je(WERTE, ALLE)
    def test_eine_gute_runde_beginnt_die_15_minuten_neu(self, h, modus):
        f = unterwegs(h, modus)
        f.runde(FRUEH + 800, netz=False)
        f.runde(FRUEH + 850)
        f.runde(FRUEH + 1000, netz=False)
        f.runde(FRUEH + 850 + 899, netz=False)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(FRUEH + 850 + 901, netz=False)
        self.assertEqual((f.takt.modus, f.takt.grund), (AUTO, "verbindung"))

    @je(WERTE, ALLE)
    def test_15_minuten_ohne_jede_runde(self, h, modus):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(FRUEH + 901)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "verbindung"))
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])

    @je(WERTE, ALLE)
    def test_eine_runde_ohne_schreiben_ist_auch_gelungen(self, h, modus):
        """In der Pause vor einer Sperre und, beim SMA, zwischen zwei Sätzen."""
        f = unterwegs(h, LADEN)
        f.modus(KEIN_ENTLADEN, f.t + 5)
        f.runde()
        for netz, zustand in ((False, "gestoert"), (True, "wartet")):
            self.assertEqual((f.runde(f.t + 10, netz=netz).art, f.takt.zustand), ("nichts", zustand))
        f = unterwegs("sma", modus)
        for netz, zustand in ((False, "gestoert"), (True, "steuert")):
            self.assertEqual((f.runde(f.t + 20, netz=netz).art, f.takt.zustand), ("nichts", zustand))

    @je(WERTE, ZWANG)
    def test_wechsel_waehrend_einer_stoerung(self, h, modus):
        f = unterwegs(h, KEIN_ENTLADEN)
        f.runde(f.t + 61, netz=False)
        f.modus(modus, f.t + 5)
        self.assertEqual(f.takt.zustand, "gestoert")
        f.runde(netz=False)

    @je(WERTE, ALLE)
    def test_ohne_verbindung_beginnt_kein_befehl(self, h, modus):
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(500)
        f.runde(netz=False)
        self.assertEqual((f.seit(n), f.takt.zustand, f.takt.modus), ([], "gestoert", modus))
        f.runde(f.t + 30)
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 500))])

    @je(WERTE, ALLE)
    def test_lesen_geht_schreiben_nicht(self, h, modus):
        """Auch so eine Runde ist nicht gelungen."""
        f = unterwegs(h, modus)
        for s in (*range(100, 900, 100), 899):
            f.runde(FRUEH + s, fehler=None)
            self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.zustand), (modus, None, "gestoert"))
        f.runde(FRUEH + 901, fehler=None)
        f.laufen(FRUEH + 940, fehler=None)
        self.assertEqual((f.takt.modus, f.takt.sperre), (AUTO, BA))


class NeueLeistungMittendrin(Pruefer):
    """Eine neue Leistung ist kein neuer Befehl – auch nicht, während der erste Satz noch geschrieben wird."""

    def _erster_satz(self, h, modus, waehrend):
        f = bereit(h)
        f.modus(modus)
        f.leistung(500)
        f.runde(waehrend=lambda: waehrend(f))
        return f, len(f.buch)

    @je(WERTE, ZWANG)
    def test_der_eigene_befehl_wird_nicht_beendet(self, h, modus):
        f, n = self._erster_satz(h, modus, lambda f: f.leistung(400))
        f.runde(f.t + 5, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus, f.takt.zustand), ([], modus, "gestoert"))
        f.runde(f.t + 5, start="soc_unten")  # die Startregeln galten schon für den ersten Satz
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(modus, 400))], "steuert"))

    @je(WERTE, ZWANG)
    def test_einschwingen_erst_ab_der_neuen_leistung(self, h, modus):
        f, _n = self._erster_satz(h, modus, lambda f: f.leistung(400))
        f.runde(f.t + 50)
        t1 = f.t
        for s in (15, 30, 59):
            f.runde(t1 + s, folgt=False)
        for s in (61, 76):
            f.runde(t1 + s, folgt=False)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(t1 + 91, folgt=False)
        self.assertEqual(f.takt.grund, "folgt_nicht")

    @je(WERTE, ZWANG)
    def test_ein_neuer_befehl_beginnt_trotzdem_von_vorn(self, h, modus):
        """„auto“ und gleich wieder derselbe Modus: Was gerade ankam, gehört noch zum alten Befehl."""
        def neu(f):
            f.modus(AUTO)
            f.modus(modus)
            f.leistung(400)

        f, n = self._erster_satz(h, modus, neu)
        f.runde(f.t + 5, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus), ([("beenden", f.ende(modus))], modus))


class WerteFehlen(Pruefer):
    """Die Verbindung steht, aber nicht jeder Wert war lesbar."""

    def pruefen(self, f, n, geschrieben, sperre, grund):
        f.laufen(f.t + 15, fehlt=True, ende="steuerung_weg" if grund == "steuerung_weg" else None)
        self.assertEqual(f.seit(n), geschrieben)
        self.assertEqual((f.takt.modus, f.takt.sperre), (AUTO, sperre))
        if grund:
            self.assertEqual(f.takt.grund, grund)
        self.assertEqual(f.takt.naechste_s(f.t), math.inf)

    @je(WERTE, ALLE, (False, True))
    def test_steuerung_weg_beendet_den_befehl(self, h, modus, fehlt):
        """Was der Wechselrichter zur Steuerung sagt, zählt auch, wenn der Ladestand fehlt. Geschrieben wird nichts: Erst
        wird nach 10 s noch einmal gelesen, dann ist Schluss."""
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(f.t + 30, fehlt=fehlt, ende="steuerung_weg")
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "steuerung_weg"))
        self.assertEqual((f.seit(n), f.takt.naechste_s(f.t)), ([], 10))
        f.runde(f.t + 10, fehlt=fehlt, ende="steuerung_weg")
        self.pruefen(f, n, [], BA, "steuerung_weg")

    @je(WERTE, ALLE, (False, True), ({}, {"netz": False}, {"fehler": None}))
    def test_ein_lesefehler_laesst_den_alten_befehl_nicht_weiterlaufen(self, h, modus, fehlt, dazwischen):
        """Einmal „weg“ gelesen, danach wieder richtig: Der Befehl ist zu Ende, also wird er auch beendet."""
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.runde(f.t + 30, fehlt=fehlt, ende="steuerung_weg")
        if dazwischen:
            f.runde(f.t + 10, **dazwischen)
            self.assertEqual(f.seit(n), [])
        f.runde(f.t + 10, fehlt=fehlt)
        self.pruefen(f, n, [("beenden", f.ende(modus))], BA, "steuerung_weg")

    @je(WERTE, ALLE)
    def test_nach_misslungenem_beenden_nennt_der_grund_wieder_die_steuerung(self, h, modus):
        """„2.0 versucht es weiter“ darf nicht stehen bleiben, wenn niemand mehr etwas versucht."""
        f = unterwegs(h, modus)
        weg = {"ende": "steuerung_weg"}
        f.runde(f.t + 30, **weg)
        for s in (10, 10, 10):
            f.runde(f.t + s, netz=False)
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("beenden_misslungen", 60))
        for s in (60, 10):
            f.runde(f.t + s, **weg)
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("steuerung_weg", math.inf))
        f.ruhig("gesperrt")

    def test_zweimal_weg_heisst_hintereinander_auch_ohne_offene_grenzen(self):
        """Der Knopf gleich nach dem Start: Die offenen Grenzen sind noch nicht bekannt, gelesen wird schon."""
        class OhneGrenzen(Attrappe):
            def beenden(self, modus, freigabe):
                if freigabe.offen is None:
                    raise ValueError("offene Grenzen unbekannt")
                return super().beenden(modus, freigabe)

        f = Fahrt("kostal", start=1000.0, freigabe=nicht_frei("ui_fehlt"), regeln=OhneGrenzen(WERTE["kostal"]))
        f.takt.beenden("knopf", 1000.0)
        for kw in ({"ende": "steuerung_weg"}, {}, {}, {"ende": "steuerung_weg"}):
            f.runde(f.t + f.takt.naechste_s(f.t), **kw)
        self.assertTrue(f.takt.beschaeftigt)
        f.freigabe(frei(), f.t + 5)
        f.runde()
        self.assertEqual((f.seit(0), f.takt.grund), ([("beenden", f.ende(None))], "knopf"))

    @je(WERTE, ALLE, (False, True))
    def test_zweimal_steuerung_weg_verhindert_das_beenden(self, h, modus, fehlt):
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.modus(AUTO, f.t + 5)
        f.runde(fehlt=fehlt, ende="steuerung_weg")
        self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), ("automatik", 10))
        f.runde(f.t + 10, fehlt=fehlt, ende="steuerung_weg")
        self.pruefen(f, n, [], None, "beenden_steuerung_weg")
        f.ruhig()

    @je(WERTE, ALLE, ("auto", "knopf"))
    def test_einmal_steuerung_weg_kostet_keinen_versuch(self, h, modus, wie):
        """Einmal kann ein Lesefehler sein. Nur zweimal hintereinander zählt; eine Runde ohne Verbindung sagt dazu nichts."""
        weg, netz, geht = {"ende": "steuerung_weg"}, {"netz": False}, {"fehler": None}
        for folge, grund in (((weg, {}), None), ((weg, geht, weg, geht, weg, {}), None),
                             ((geht, geht, geht, weg, {}), None), ((geht, weg, weg), "beenden_steuerung_weg"),
                             ((weg, netz, weg), "beenden_steuerung_weg"), ((geht, geht, geht, weg, weg),
                                                                           "beenden_steuerung_weg")):
            f = unterwegs(h, modus)
            n, code = len(f.buch), "automatik" if wie == "auto" else "knopf"
            f.modus(AUTO) if wie == "auto" else f.takt.beenden("knopf", f.t)
            versuche = 0
            for kw in folge:
                f.runde(f.t + f.takt.naechste_s(f.t), **kw)
                versuche += kw is geht or kw is netz
                if kw is weg and f.takt.beschaeftigt:
                    self.assertEqual(f.takt.naechste_s(f.t), 10)
                elif kw is geht:
                    self.assertEqual((f.takt.naechste_s(f.t), f.takt.grund),
                                     (10, code) if versuche < 3 else (60, "beenden_misslungen"))
            self.assertEqual(f.seit(n), [] if grund else [("beenden", f.ende(modus))], folge)
            self.assertEqual((f.takt.grund, f.takt.naechste_s(f.t)), (grund or code, math.inf), folge)

    @je(WERTE, ALLE, ALLE, (False, True))
    def test_einmal_steuerung_weg_gleich_nach_dem_umstellen(self, h, von, nach, fehlt):
        """Der neue Befehl endet daran. Der alte ist damit nicht beendet: Das wird nachgeholt, wenn es ein Lesefehler war."""
        if von == nach:
            return
        for noch_einmal in (False, True):
            f = unterwegs(h, von)
            n = len(f.buch)
            f.modus(nach, f.t + 5)
            f.runde(fehlt=fehlt, ende="steuerung_weg")
            self.assertEqual((f.takt.modus, f.takt.grund, f.takt.sperre), (AUTO, "steuerung_weg", BA))
            self.assertEqual((f.seit(n), f.takt.naechste_s(f.t)), ([], 10))
            f.runde(f.t + 10, fehlt=fehlt, ende="steuerung_weg" if noch_einmal else None)
            self.pruefen(f, n, [] if noch_einmal else [("beenden", f.ende(von))], BA, "steuerung_weg")

    @je(WERTE, (ZWANG, ZWANG[::-1]))
    def test_steuerung_weg_beim_warten_auf_die_leistung(self, h, paar):
        von, nach = paar
        f = unterwegs(h, von)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        f.runde(fehlt=True, ende="steuerung_weg")
        f.runde(f.t + 10, fehlt=True, ende="steuerung_weg")
        self.pruefen(f, n, [], BA, "steuerung_weg")

    @je(WERTE, ALLE)
    def test_steuerung_weg_vor_dem_ersten_schreiben(self, h, modus):
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        f.runde(fehlt=True, ende="steuerung_weg")
        self.pruefen(f, n, [], BA, "steuerung_weg")

    @je(WERTE, ALLE)
    def test_sonst_wird_beendet(self, h, modus):
        """Zum Beenden braucht es keine Messwerte: Der Akku soll nicht weiterlaufen, nur weil der Ladestand fehlt."""
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.modus(AUTO, f.t + 5)
        f.runde(fehlt=True)
        self.pruefen(f, n, [("beenden", f.ende(modus))], None, None)

    @je(WERTE, ZWANG, SPERREN)
    def test_auch_vor_einer_sperre(self, h, von, nach):
        f = unterwegs(h, von)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        f.runde(fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus), ([("beenden", f.ende(von))], nach))

    def _dann(self, f, nach):
        """Der neue Befehl steht erst, wenn die Werte wieder da sind; bis dahin wird nichts mehr geschrieben."""
        n = len(f.buch)
        f.laufen(f.t + 100, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus, f.takt.zustand), ([], nach, "gestoert"))
        f.laufen(f.t + PAUSE[f.h] + LESEN[f.h] + 1)
        self.assertEqual((f.seit(n)[:1], f.takt.zustand), ([("befehl", f.satz(nach, 400))], "steuert"))

    @je(WERTE, ALLE, ZWANG, (False, True))
    def test_altes_endet_auch_wenn_die_neue_leistung_schon_da_ist(self, h, von, nach, direkt):
        """Der neue Satz ersetzte den alten – aber ohne Ladestand darf er nicht hinaus."""
        if von == nach:
            return
        f = unterwegs(h, von, 3000 if von == LADEN else 500, direkt=direkt)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        f.leistung(400)
        f.runde(fehlt=True)
        self.assertEqual(f.seit(n), [("beenden", f.ende(von))])
        self._dann(f, nach)

    @je(WERTE, ALLE, SPERREN)
    def test_altes_endet_auch_vor_einer_sperre_ohne_pause(self, h, von, nach):
        if von == nach:
            return
        f = unterwegs(h, von, direkt=True)
        f.laufen(f.t + 400)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        f.runde(fehlt=True)
        self.assertEqual(f.seit(n), [("beenden", f.ende(von))])
        self._dann(f, nach)

    @je(WERTE, ZWANG, ALLE, (False, True))
    def test_auto_und_gleich_ein_neuer_befehl(self, h, von, nach, direkt):
        """Beides vor der nächsten Runde: Das verlangte Beenden geht nicht verloren – auch wenn es derselbe Modus ist."""
        f = unterwegs(h, von, direkt=direkt)
        n = len(f.buch)
        f.modus(AUTO, f.t + 5)
        f.modus(nach)
        if nach in ZWANG:
            f.leistung(400)
        f.runde(fehlt=True)
        self.assertEqual(f.seit(n), [("beenden", f.ende(von))])
        self._dann(f, nach)

    @je(WERTE, ALLE, ALLE)
    def test_altes_endet_auch_nach_einem_gescheiterten_versuch(self, h, von, nach):
        """Der neue Befehl kam vielleicht halb an, vielleicht gar nicht: Beendet ist der alte damit nicht."""
        if von == nach:
            return
        f = unterwegs(h, von, direkt=True)
        n = len(f.buch)
        f.modus(nach, f.t + 5)
        if nach in ZWANG:
            f.leistung(400)
        f.runde(fehler=None)
        self.assertEqual(f.versucht[-1][1], "befehl")
        f.runde(f.t + 10, fehlt=True)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        self._dann(f, nach)

    @je(WERTE, SPERREN, ({}, {"fehlt": True}))
    def test_altes_endet_auch_in_einer_pause(self, h, von, kw):
        """Die Sperre kam ohne Pause nach dem Laden. Seither ist der direkte Weg nicht mehr belegt: Die andere Sperre muss
        warten, und so lange liefe die erste weiter."""
        nach = SPERREN[1 - SPERREN.index(von)]
        f = unterwegs(h, LADEN, direkt=True)
        f.befehl(von, t=f.t + 5)
        f.freigabe(frei(direkt=False), f.t + 5)
        n = len(f.buch)
        f.modus(nach)
        f.runde(**kw)
        self.assertEqual((f.seit(n), f.takt.zustand), ([("beenden", f.ende(None))], "wartet"))
        t1 = f.t
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual(len(f.buch), n + 1)
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(nach))])

    @je(WERTE, ZWANG)
    def test_neue_leistung_im_selben_befehl_wartet_auf_die_werte(self, h, modus):
        """Der Befehl ist derselbe: Er läuft mit der alten Leistung weiter, bis die Werte wieder da sind."""
        f = unterwegs(h, modus, 500)
        n = len(f.buch)
        f.leistung(300, f.t + 5)
        f.runde(fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus, f.takt.zustand), ([], modus, "gestoert"))
        f.runde(f.t + 10)
        self.assertEqual(f.seit(n), [("befehl", f.satz(modus, 300))])

    @je(WERTE, ALLE)
    def test_ohne_etwas_altes_wird_nichts_beendet(self, h, modus):
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(400)
        f.laufen(f.t + 100, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus), ([], modus))
        f = unterwegs(h, modus)
        n = len(f.buch)
        f.laufen(f.t + 100, fehlt=True)
        self.assertEqual((f.seit(n), f.takt.modus), ([], modus), "der laufende Befehl ist nichts Altes")
class Ablehnen(Pruefer):
    """Ausnahmen des Geräts beim Schreiben."""

    @je(WERTE, (1, 2, 3, 4))
    def test_sofort(self, h, ausnahme):
        f = unterwegs(h, KEIN_ENTLADEN)
        f.runde(f.t + 61, fehler=ausnahme)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "abgelehnt"))

    @je(WERTE, ((5, 5, 5), (6, 6, 6), (5, 6, 5)))
    def test_beschaeftigt_erst_beim_dritten_mal(self, h, folge):
        f = unterwegs(h, LADEN)
        for s, ausnahme in zip((61, 91, 121), folge):
            self.assertEqual((f.takt.modus, f.takt.sperre), (LADEN, None))
            self.assertEqual(f.takt.zustand, "steuert", "die Verbindung ist ja da")
            self.assertEqual(f.runde(FRUEH + s, fehler=ausnahme).art, "befehl")
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "abgelehnt"))

    @je(WERTE)
    def test_beschaeftigt_zaehlt_je_befehl(self, h):
        f = unterwegs(h, LADEN)
        for s in (61, 91):
            f.runde(FRUEH + s, fehler=6)
        f.modus(ENTLADEN)
        f.leistung(500)
        f.runde(fehler=6)
        self.assertEqual((f.takt.modus, f.takt.sperre), (ENTLADEN, None))

    @je(WERTE)
    def test_ein_gelungenes_schreiben_unterbricht_die_folge(self, h):
        f = unterwegs(h, LADEN)
        for s, fehler in ((61, 6), (91, 6), (121, OK), (182, 5), (212, 6), (242, OK)):
            self.assertEqual(f.runde(FRUEH + s, fehler=fehler).art, "befehl")
        self.assertEqual((f.takt.modus, f.takt.zustand), (LADEN, "steuert"))


class Zuruecklesen(Pruefer):
    @je(ALLE)
    def test_nur_hintereinander(self, modus):
        f = unterwegs("kostal", modus)
        for falsch in (True, False, True, False, True):
            f.runde(f.t + 15, zurueck={FALSCH: None} if falsch else None)
        self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None))
        f.runde(f.t + 15, zurueck={FALSCH: None})
        f.laufen(f.t + 15)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "zurueckgelesen"))

    @je(ZWANG + SPERREN, ZWANG)
    def test_ein_neuer_befehl_zaehlt_neu(self, modus, neu):
        if modus == neu:
            return
        f = unterwegs("kostal", modus)
        f.runde(f.t + 15, zurueck={FALSCH: None})
        f.modus(neu)
        f.leistung(500)
        f.runde(zurueck={FALSCH: None})
        self.assertEqual((f.takt.modus, f.takt.sperre), (neu, None))
        f.runde(f.t + 15, zurueck={FALSCH: None})
        self.assertEqual(f.takt.grund, "zurueckgelesen")


class Zaehlen(Pruefer):
    """„Folgt nicht“ und „zu hoch“."""

    def _urteile(self, h, modus, runden, w=500):
        """Runden (Sekunden nach dem ersten Schreiben, Urteil) → bei welcher der Befehl endete, sonst None."""
        f = unterwegs(h, modus, w)
        for s, urteil in runden:
            f.runde(FRUEH + s, folgt=urteil)
            if f.takt.modus == AUTO:
                self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "folgt_nicht"))
                return s
        return None

    @je(WERTE, ALLE)
    def test_erst_nach_60_sekunden(self, h, modus):
        vorher = [(s, False) for s in (15, 30, 45, 59)]
        self.assertIsNone(self._urteile(h, modus, vorher + [(61, False), (76, False), (91, True)]))
        self.assertEqual(self._urteile(h, modus, vorher + [(61, False), (76, False), (91, False)]), 91)

    @je(WERTE, ALLE)
    def test_ab_dem_ersten_gelungenen_schreiben(self, h, modus):
        f = bereit(h)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(500)
        f.runde(fehler=6)
        f.runde(FRUEH + 30)
        for s in (61, 70, 80, 89, 91, 106):
            f.runde(FRUEH + s, folgt=False)
            self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None), s)
        f.runde(FRUEH + 121, folgt=False)
        self.assertEqual(f.takt.grund, "folgt_nicht")

    @je(WERTE, ALLE)
    def test_folge_wird_unterbrochen(self, h, modus):
        self.assertIsNone(self._urteile(h, modus, zip((61, 76, 91, 106), (False, False, True, False))))

    @je(WERTE, ALLE)
    def test_was_nicht_zaehlt_unterbricht_nicht(self, h, modus):
        runden = list(zip((61, 76, 91, 106, 121), (False, None, False, None, False)))
        self.assertEqual(self._urteile(h, modus, runden), 121)
        self.assertIsNone(self._urteile(h, modus, runden[:4]))

    @je(WERTE, ZWANG, ({"folgt": False}, {"w": 2000}))
    def test_neue_leistung_beginnt_nur_das_einschwingen_neu(self, h, modus, kw):
        """Was vorher gezählt war, bleibt gezählt; 60 s ab dem Schreiben der neuen Leistung zählt nichts dazu."""
        if modus == LADEN and "w" in kw:
            kw = {"w": -kw["w"]}
        zuvor, grund = ((61, 76), "folgt_nicht") if "folgt" in kw else ((61,), "leistung_zu_hoch")
        f = unterwegs(h, modus, 500)
        for s in zuvor:
            f.runde(FRUEH + s, **kw)
        f.leistung(400, FRUEH + 80)
        self.assertEqual(f.runde().art, "befehl")
        for s in (91, 106, 121, 139):
            f.runde(FRUEH + s, **kw)
            self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None), s)
        f.runde(FRUEH + 141, **kw)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, grund))

    @je(ZWANG, (False, True))
    def test_nach_neuer_leistung_unterbricht_nur_ein_urteil_die_folge(self, modus, gefolgt):
        f = unterwegs("kostal", modus, 500)
        for s in (61, 76):
            f.runde(FRUEH + s, folgt=False)
        f.leistung(400, FRUEH + 80)
        f.runde()
        f.runde(FRUEH + 100)  # im Einschwingen: zählt weder dafür noch dagegen
        if gefolgt:
            f.runde(FRUEH + 141)
        f.runde(FRUEH + 156, folgt=False)
        self.assertEqual(f.takt.modus, modus if gefolgt else AUTO)

    @je(ZWANG)
    def test_neue_leistung_leert_das_fenster_nicht(self, modus):
        f = unterwegs("sma", modus, 500)
        for s in range(30, 1261, 30):
            if s in (480, 990):
                f.leistung(400 if s == 480 else 500, FRUEH + s)
            self.assertEqual((f.takt.modus, f.takt.sperre), (modus, None), s)
            f.runde(FRUEH + s, folgt=s not in (90, 450, 900, 1260))
        self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "folgt_nicht"))

    @je(WERTE, ZWANG, ({"folgt": False}, {"w": 2000}))
    def test_wer_oft_umstellt_wird_trotzdem_erwischt(self, h, modus, kw):
        """Alle 75 s eine neue Leistung (Automation des Besitzers), und der Akku macht, was er will."""
        if modus == LADEN and "w" in kw:
            kw = {"w": -kw["w"]}
        f = unterwegs(h, modus, 500)
        for s in range(15, 1800, 15):
            if s % 75 == 0:
                f.leistung(400 + s % 10, FRUEH + s)
            f.runde(FRUEH + s, **kw)
            if f.takt.modus == AUTO:
                break
        self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "folgt_nicht" if "folgt" in kw else "leistung_zu_hoch"))

    @je(WERTE, ZWANG)
    def test_unter_200_w_zaehlt_folgt_nicht_nie(self, h, modus):
        runden = [(s, False) for s in (61, 76, 91)]
        self.assertIsNone(self._urteile(h, modus, runden, w=199))
        self.assertEqual(self._urteile(h, modus, runden, w=200), 91)

    @je(WERTE)
    def test_neuer_befehl_zaehlt_neu(self, h):
        f = unterwegs(h, KEIN_ENTLADEN)
        f.runde(FRUEH + 61, folgt=False)
        f.runde(FRUEH + 76, folgt=False)
        f.modus(KEIN_LADEN, FRUEH + 80)
        f.runde()
        for s in (91, 106, 121, 139, 141, 156):
            f.runde(FRUEH + s, folgt=False)
            self.assertEqual((f.takt.modus, f.takt.sperre), (KEIN_LADEN, None), s)
        f.runde(FRUEH + 171, folgt=False)
        self.assertEqual(f.takt.grund, "folgt_nicht")

    @je(WERTE, ZWANG)
    def test_neuer_befehl_zaehlt_auch_zu_hoch_neu(self, h, von):
        nach = ENTLADEN if von == LADEN else LADEN
        zu_viel = {LADEN: -2000, ENTLADEN: 2000}
        f = unterwegs(h, von)
        f.runde(FRUEH + 61, w=zu_viel[von])
        f.modus(nach, FRUEH + 65)
        f.leistung(500)
        f.runde()
        f.runde(FRUEH + 130, w=zu_viel[nach])
        self.assertEqual((f.takt.modus, f.takt.sperre), (nach, None))
        f.runde(FRUEH + 145, w=zu_viel[nach])
        self.assertEqual(f.takt.grund, "leistung_zu_hoch")

    @je(ALLE)
    def test_sma_viermal_in_20_minuten(self, modus):
        alle = range(30, 1501, 30)
        self.assertEqual(self._urteile("sma", modus, [(s, s not in (90, 450, 900, 1260)) for s in alle]), 1260)
        self.assertIsNone(self._urteile("sma", modus, [(s, s not in (90, 450, 900, 1320)) for s in alle]))
        self.assertEqual(self._urteile("sma", modus, [(s, s not in (90, 450, 900, 1320, 1380)) for s in alle]), 1380)

    @je(ALLE)
    def test_kostal_kennt_nur_die_folge(self, modus):
        self.assertIsNone(self._urteile("kostal", modus, [(s, s % 45 == 0) for s in range(15, 1801, 15)]))

    def test_die_regeln_bekommen_was_zurueckkam(self):
        f = unterwegs("kostal", LADEN, 1500)
        f.runde(FRUEH + 61, zurueck={7: 123.0})
        f.runde(FRUEH + 76)
        self.assertEqual(f.regeln.gefolgt[-1], (LADEN, 1500, {7: 123.0}))

    def _leistungen(self, h, modus, runden, w=500):
        """Wie ``_urteile``, mit der Akku-Leistung in Richtung des Befehls statt eines Urteils."""
        f = unterwegs(h, modus, w)
        for s, watt in runden:
            f.runde(FRUEH + s, w=watt if watt is None or modus == ENTLADEN else -watt)
            if f.takt.modus == AUTO:
                self.assertEqual((f.takt.sperre, f.takt.grund), (BF, "leistung_zu_hoch"))
                return s
        return None

    @je(WERTE, ZWANG)
    def test_zu_hoch(self, h, modus):
        self.assertEqual(self._leistungen(h, modus, ((61, 1001), (76, 1001))), 76)
        self.assertIsNone(self._leistungen(h, modus, ((61, 1000), (76, 1000), (91, 1000))), "genau 500 W zu viel")
        self.assertIsNone(self._leistungen(h, modus, ((61, 1001), (76, 900), (91, 1001))))
        self.assertIsNone(self._leistungen(h, modus, ((30, 2000), (45, 2000), (59, 2000), (61, 2000), (76, 500))))
        self.assertEqual(self._leistungen(h, modus, ((59, 2000), (61, 2000), (76, 2000))), 76)
        self.assertEqual(self._leistungen(h, modus, ((61, 1001), (76, None), (91, 1001))), 91, "Lücke im Messen")
        self.assertIsNone(self._leistungen(h, modus, ((61, -2000), (76, -2000))), "das andere Urteil: falsch herum")

    @je(WERTE)
    def test_zu_hoch_misst_am_befehl(self, h):
        self.assertIsNone(self._leistungen(h, LADEN, ((61, 3400), (76, 3400)), w=3000))
        self.assertEqual(self._leistungen(h, LADEN, ((61, 3501), (76, 3501)), w=3000), 76)

    @je(WERTE, ((KEIN_ENTLADEN, -4000), (KEIN_LADEN, 4000)))
    def test_zu_hoch_gibt_es_bei_einer_sperre_nicht(self, h, paar):
        modus, w = paar
        f = unterwegs(h, modus)
        for s in (61, 76, 91, 106):
            f.runde(FRUEH + s, w=w)
        self.assertEqual((f.takt.modus, f.takt.zustand), (modus, "steuert"))


class FreigabeAendertSich(Pruefer):
    @je(WERTE, ALLE)
    def test_nur_dieser_modus_faellt_weg(self, h, modus):
        f = unterwegs(h, modus)
        f.freigabe(frei(ohne=(modus,)), f.t + 5)
        f.laufen(f.t + 100)
        self.assertEqual(f.nach_dem_letzten_befehl(), [("beenden", f.ende(modus))])
        self.assertEqual((f.takt.sperre, f.takt.grund), (BA, "freigabe_weg"))
        f.ruhig("gesperrt")

    @je(WERTE, ALLE)
    def test_ohne_frei_zaehlt_die_liste_der_befehle_nicht(self, h, modus):
        f = unterwegs(h, modus)
        f.takt.freigabe_neu(dataclasses.replace(frei(), frei=False), f.t + 5)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "freigabe_weg"))

    @je(WERTE)
    def test_weniger_leistung_als_gerade_befohlen(self, h):
        f = unterwegs(h, LADEN, 1500)
        f.freigabe(frei(laden=1500), f.t + 5)
        self.assertEqual(f.takt.modus, LADEN)
        f.freigabe(frei(laden=1499), f.t + 5)
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "freigabe_weg"))

    @je(WERTE, ALLE)
    def test_andere_modi_stoeren_nicht(self, h, modus):
        f = unterwegs(h, modus)
        nummer = f.takt.nummer
        f.freigabe(frei(ohne=tuple(m for m in ALLE if m != modus)), f.t + 5)
        f.freigabe(frei(), f.t + 5)
        f.runde(f.t + 61)
        self.assertEqual((f.takt.modus, f.takt.nummer, f.buch[-1][1:]),
                         (modus, nummer, ("befehl", f.satz(modus, 500))))

    @je(WERTE, ALLE)
    def test_beendet_wird_mit_den_offenen_werten_von_vorher(self, h, modus):
        """Die neue Freigabe kennt „offen“ vielleicht nicht mehr (andere Firmware)."""
        f = unterwegs(h, modus)
        alt = f.fg
        f.takt.freigabe_neu(nicht_frei(), f.t + 5)
        f.t += 5
        f.laufen(f.t + 100)
        self.assertEqual(f.nach_dem_letzten_befehl(), [("beenden", f.ende(modus, alt))])

    @je(WERTE, ALLE)
    def test_beendet_wird_mit_den_neuen_offenen_werten(self, h, modus):
        f = unterwegs(h, modus)
        f.freigabe(frei(offen=(5000.0, 4900.0)), f.t + 5)
        f.modus(AUTO)
        f.runde()
        self.assertEqual((f.buch[-1][1:], f.buch[-1][2][OFFEN]), (("beenden", f.ende(modus)), 5000.0))

    @je(WERTE, SPERREN)
    def test_waehrend_der_pause(self, h, modus):
        f = unterwegs(h, LADEN)
        f.modus(modus, f.t + 5)
        f.runde()
        n = len(f.buch)
        f.takt.freigabe_neu(nicht_frei(), f.t + 5)
        f.t += 5
        f.laufen(f.t + 1000)
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BA, "freigabe_weg"))


class Laufnummer(Pruefer):
    """Ein alter Auftrag überholt nie einen neuen Befehl."""

    @je(WERTE, ALLE)
    def test_auto_nach_dem_lesen(self, h, modus):
        """„auto“ kommt zwischen Lesen und Schreiben des ersten Befehls."""
        f = bereit(h)
        n = len(f.buch)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(500)
        a = f.runde(dazwischen=lambda: f.modus(AUTO))
        self.assertEqual(a.art, "befehl")
        self.assertNotEqual(a.nummer, f.takt.nummer)
        f.laufen(f.t + 1000)
        self.assertNotIn("befehl", [art for art, _satz in f.seit(n)])
        f.ruhig()

    @je(WERTE, ALLE)
    def test_auto_nach_dem_lesen_mitten_im_befehl(self, h, modus):
        f = unterwegs(h, modus)
        a = f.runde(f.t + 61, dazwischen=lambda: f.modus(AUTO))
        self.assertNotEqual(a.nummer, f.takt.nummer)
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual(f.nach_dem_letzten_befehl(), [("beenden", f.ende(modus))])
        f.ruhig()

    @je(WERTE, ALLE, (True, False), (OK, None))
    def test_auto_waehrend_des_schreibens(self, h, modus, erster, fehler):
        """Der alte Satz ist schon unterwegs: Danach kommt auf jeden Fall noch das Beenden."""
        f = bereit(h) if erster else unterwegs(h, modus)
        if erster:
            f.modus(modus)
            if modus in ZWANG:
                f.leistung(500)
        f.runde(f.t if erster else f.t + 61, waehrend=lambda: f.modus(AUTO), fehler=fehler)
        self.assertEqual((f.takt.modus, f.takt.sperre), (AUTO, None))
        n = len(f.buch)
        f.laufen(f.t + LESEN[h])
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        f.laufen(f.t + 1000)
        self.assertEqual(len(f.buch), n + 1)
        f.ruhig()

    @je(WERTE, ZWANG, SPERREN, (True, False), (OK, None))
    def test_sperre_waehrend_des_schreibens(self, h, modus, sperre, erster, fehler):
        """Der alte Sollwert ist noch angekommen, vielleicht: erst beenden, dann die Pause, dann die Sperre."""
        f = bereit(h) if erster else unterwegs(h, modus)
        if erster:
            f.modus(modus)
            f.leistung(500)
        f.runde(f.t if erster else f.t + 61, waehrend=lambda: f.modus(sperre), fehler=fehler)
        t0, n = f.t, len(f.buch)
        f.laufen(t0 + LESEN[h])
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        t1 = f.buch[-1][0]
        f.laufen(t1 + PAUSE[h] - 1)
        self.assertEqual((len(f.buch), f.takt.modus, f.takt.zustand), (n + 1, sperre, "wartet"))
        f.runde(t1 + PAUSE[h] + 1)
        self.assertEqual(f.seit(n + 1), [("befehl", f.satz(sperre))])

    @je(WERTE, ALLE, ("knopf", "neu_laden", "herunterfahren", "zuruecksetzen"), (OK, None))
    def test_ende_waehrend_des_schreibens(self, h, modus, code, fehler):
        f = unterwegs(h, modus)
        f.runde(f.t + 61, waehrend=lambda: f.takt.beenden(code, f.t), fehler=fehler)
        n = len(f.buch)
        f.laufen(f.t + 100)
        self.assertEqual(f.seit(n), [("beenden", f.ende(modus))])
        self.assertEqual((f.takt.modus, f.takt.sperre), (AUTO, SK.ENDEN[code]))

    @je(WERTE, ALLE, ALLE)
    def test_jeder_andere_befehl_macht_den_auftrag_alt(self, h, modus, neu):
        if modus != neu:
            f = unterwegs(h, modus)
            a = f.runde(f.t + 61, dazwischen=lambda: f.modus(neu))
            self.assertNotEqual(a.nummer, f.takt.nummer)

    @je(WERTE, ALLE)
    def test_derselbe_modus_nach_auto_ist_ein_neuer_befehl(self, h, modus):
        f = unterwegs(h, modus)

        def hin_und_her():
            f.modus(AUTO)
            f.modus(modus)

        a = f.runde(f.t + 61, dazwischen=hin_und_her)
        self.assertNotEqual(a.nummer, f.takt.nummer)

    @je(WERTE, ALLE, ("knopf", "neu_laden", "herunterfahren", "zuruecksetzen"))
    def test_jedes_ende_macht_den_auftrag_alt(self, h, modus, code):
        f = unterwegs(h, modus)
        a = f.runde(f.t + 61, dazwischen=lambda: f.takt.beenden(code, f.t))
        self.assertNotEqual(a.nummer, f.takt.nummer)
        f = unterwegs(h, modus)
        a = f.runde(f.t + 61, dazwischen=lambda: f.takt.freigabe_neu(nicht_frei(), f.t))
        self.assertNotEqual(a.nummer, f.takt.nummer)

    @je(WERTE, ZWANG)
    def test_neue_leistung_macht_den_auftrag_alt(self, h, modus):
        f = unterwegs(h, modus, 500)
        a = f.runde(f.t + 61, dazwischen=lambda: f.leistung(300))
        self.assertNotEqual(a.nummer, f.takt.nummer)

    @je(WERTE, ZWANG, ALLE)
    def test_abgelehnt_wurde_nur_der_alte_befehl(self, h, modus, neu):
        if modus != neu:
            f = unterwegs(h, modus)
            f.runde(f.t + 61, waehrend=lambda: f.modus(neu), fehler=2)
            self.assertEqual((f.takt.modus, f.takt.sperre), (neu, None))

    @je(WERTE, ALLE, SPERREN)
    def test_der_alte_befehl_erledigt_das_verlangte_beenden_nicht(self, h, modus, sperre):
        f = unterwegs(h, modus, direkt=True)

        def aus_und_sperren():
            f.modus(AUTO)
            f.modus(sperre)

        f.runde(f.t + 61, waehrend=aus_und_sperren)
        n = len(f.buch)
        f.runde()
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(WERTE, ALLE)
    def test_schreiben_abgebrochen_ohne_rueckmeldung(self, h, modus):
        """Vielleicht steht er schon: Bis er beendet ist, darf niemand sonst an den Wechselrichter."""
        f = bereit(h)
        f.modus(modus)
        if modus in ZWANG:
            f.leistung(500)
        self.assertEqual(f.takt.runde({"da": 1}, f.t).art, "befehl")
        f.modus(AUTO, f.t + 5)
        self.assertTrue(f.takt.beschaeftigt)
        f.runde()
        self.assertEqual(f.nach_dem_letzten_befehl()[-1][0], "beenden")
        self.assertFalse(f.takt.beschaeftigt)

    @je(WERTE, ALLE, (OK, None, 2))
    def test_rueckmeldung_erst_nach_dem_beenden(self, h, modus, fehler):
        """Der alte Satz kam vielleicht nach dem Beenden an: noch einmal beenden."""
        f = unterwegs(h, modus)
        alt = f.takt.runde({"da": 1}, f.t + 61)
        f.modus(AUTO, f.t + 62)
        f.runde()
        n = len(f.buch)
        if fehler is OK:
            f.takt.geschrieben(alt, dict(alt.satz), f.t)
            f.zuletzt = (dict(alt.satz), f.t)
        else:
            f.takt.fehlgeschlagen(alt, fehler, f.t)
            f.zuletzt = None
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.laufen(f.t + 100)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])
        f.ruhig()

    @je(WERTE, ZWANG)
    def test_neue_leistung_waehrend_des_schreibens(self, h, modus):
        f = unterwegs(h, modus, 500)
        f.runde(f.t + 61, waehrend=lambda: f.leistung(300))
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(modus, 300)))

    @je(WERTE, ZWANG)
    def test_neuer_befehl_waehrend_des_beendens(self, h, modus):
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 5)

        def neu():
            f.modus(modus)
            f.leistung(400)

        f.runde(waehrend=neu)
        self.assertEqual((f.takt.modus, f.takt.leistung_w), (modus, 400))
        f.laufen(f.t + 35)
        self.assertEqual(f.buch[-1][1:], ("befehl", f.satz(modus, 400)))

    @je(WERTE, ALLE, SPERREN)
    def test_das_beenden_gilt_auch_mit_alter_nummer(self, h, modus, sperre):
        f = unterwegs(h, modus, direkt=True)
        f.modus(AUTO, f.t + 5)
        f.runde(waehrend=lambda: f.modus(sperre))
        n = len(f.buch)
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.runde()
        self.assertEqual(f.seit(n), [("befehl", f.satz(sperre))])

    @je(WERTE, SPERREN, ("dazwischen", "waehrend"))
    def test_sperre_waehrend_des_beendens(self, h, modus, wann):
        f = unterwegs(h, LADEN)
        f.modus(AUTO, f.t + 5)
        t1, n = f.t, len(f.buch)
        f.runde(**{wann: lambda: f.modus(modus)})
        f.laufen(t1 + PAUSE[h] - 1)
        arten = [art for art, _satz in f.seit(n)]
        self.assertIn("beenden", arten)
        self.assertNotIn("befehl", arten)
        f.laufen(f.t + PAUSE[h] + 2 * LESEN[h])
        self.assertEqual((f.takt.modus, f.buch[-1][1:]), (modus, ("befehl", f.satz(modus))))


class OhnePause(Pruefer):
    """Die Sperre kam direkt nach dem Laden/Entladen: Der Sollwert davor könnte noch gelten."""

    @je(WERTE, ZWANG, SPERREN)
    def test_beenden_nimmt_auch_den_sollwert_weg(self, h, von, nach):
        for s, modus in ((-1, None), (1, nach)):  # so lange, wie sonst die Pause dauerte
            f = unterwegs(h, von, direkt=True)
            t0 = f.t
            f.befehl(nach, t=t0 + 20)
            f.laufen(t0 + PAUSE[h] + s)
            f.modus(AUTO)
            f.runde()
            self.assertEqual(f.buch[-1][1:], ("beenden", f.ende(modus)))

    @je(WERTE, SPERREN)
    def test_auch_ein_misslungener_sollwert(self, h, nach):
        """Er zählt ab dem Ende des Versuchs."""
        f = bereit(h, direkt=True)
        f.modus(LADEN)
        f.leistung(500)
        a = f.takt.runde({"da": 1}, f.t)
        f.takt.fehlgeschlagen(a, None, f.t + 10)
        f.befehl(nach, t=f.t + 11)
        f.laufen(FRUEH + PAUSE[h] + 5)
        f.modus(AUTO)
        f.runde()
        self.assertEqual(f.buch[-1][1:], ("beenden", f.ende(None)))

    @je(WERTE, ZWANG, SPERREN)
    def test_misslungene_sperre_ersetzt_den_sollwert_nicht(self, h, von, nach):
        f = unterwegs(h, von, direkt=True)
        f.modus(nach, f.t + 20)
        f.runde(fehler=None)
        f.modus(AUTO, f.t + VERLOREN[h] - 5)
        f.runde()
        self.assertEqual(f.buch[-1][1:], ("beenden", f.ende(von)))

    @je(WERTE, SPERREN)
    def test_nach_misslungenem_beenden_steht_die_sperre_vielleicht_noch(self, h, sperre):
        f = unterwegs(h, LADEN, direkt=True)
        f.befehl(sperre, t=f.t + 5)
        f.modus(AUTO, f.t + 1)
        f.laufen(f.t + 100, fehler=None)
        n = len(f.buch)
        f.modus(LADEN)
        f.runde()  # noch ohne Leistung
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(WERTE, SPERREN)
    def test_eine_laufende_sperre_bleibt_wenn_der_direkte_weg_wegfaellt(self, h, sperre):
        f = unterwegs(h, LADEN, direkt=True)
        f.befehl(sperre, t=f.t + 5)
        n = len(f.buch)
        f.freigabe(frei(direkt=False), f.t + 5)
        f.runde(f.t + 50)
        self.assertEqual((f.seit(n), f.takt.zustand), ([("befehl", f.satz(sperre))] if h == "kostal" else [], "steuert"))


def _wirft(*_a):
    raise KeyError("unerwartet")


class UnerwarteterFehler(Pruefer):
    """Die Regeln werfen: Nach außen dringt nichts, der Befehl endet, und es bleibt nichts stehen."""

    def beendet(self, f, n):
        self.assertEqual((f.takt.modus, f.takt.sperre, f.takt.grund), (AUTO, BF, "fehler"))
        self.assertEqual(f.takt.naechste_s(f.t), 0)
        f.laufen(f.t + 100)
        self.assertEqual([art for art, _satz in f.seit(n)], ["beenden"])

    @je(WERTE, ALLE, ("lesbar", "ende", "folgt", "satz"))
    def test_beim_urteilen(self, h, modus, wo):
        f = unterwegs(h, modus)
        n = len(f.buch)
        setattr(f.regeln, wo, _wirft)
        with self.assertLogs("fbm.steuern_kern", "ERROR"):
            f.t += 61
            self.assertEqual(f.takt.runde({"da": 1}, f.t).art, "nichts")
        delattr(f.regeln, wo)
        self.beendet(f, n)

    @je(WERTE, ALLE)
    def test_beim_zuruecklesen(self, h, modus):
        f = unterwegs(h, modus)
        f.regeln.zurueck_ok = _wirft
        with self.assertLogs("fbm.steuern_kern", "ERROR"):
            f.runde(f.t + 61)
        self.beendet(f, len(f.buch))

    @je(WERTE, ALLE)
    def test_beim_beenden(self, h, modus):
        """Zählt als Versuch."""
        f = unterwegs(h, modus)
        f.regeln.beenden = _wirft
        t0 = f.t + 5
        f.modus(AUTO, t0)
        with self.assertLogs("fbm.steuern_kern", "ERROR"):
            for s, danach in ((0, 10), (10, 10), (20, 60)):
                self.assertEqual(f.takt.runde({"da": 1}, t0 + s).art, "nichts")
                self.assertEqual(f.takt.naechste_s(t0 + s), danach)
        self.assertEqual(f.takt.grund, "beenden_misslungen")

    @je(WERTE, ALLE)
    def test_im_zweifel_wird_beendet(self, h, modus):
        f = unterwegs(h, modus)
        f.modus(AUTO, f.t + 5)
        f.regeln.ende = _wirft
        with self.assertLogs("fbm.steuern_kern", "ERROR"):
            f.runde()
        self.assertEqual(f.buch[-1][1], "beenden")


MODULE = ("steuern_kern", "kostal_steuern", "sma_steuern")


class OhneHomeAssistant(Pruefer):
    def test_nichts_von_home_assistant(self):
        """In einem eigenen Prozess, in dem es Home Assistant nicht gibt."""
        code = ("import importlib, sys, types\n"
                "class Sperre:\n"
                "    def find_spec(self, name, *_):\n"
                "        if name.split('.')[0] in ('homeassistant', 'voluptuous'):\n"
                "            raise ImportError(name)\n"
                "sys.meta_path.insert(0, Sperre())\n"
                "p = types.ModuleType('fbm')\n"
                "p.__path__ = [sys.argv[1]]\n"
                "sys.modules['fbm'] = p\n"
                "importlib.import_module('fbm.' + sys.argv[2])\n"
                "print(sorted(m for m in sys.modules if m.startswith('fbm.')))\n")
        for modul in MODULE:
            with self.subTest(modul):
                r = subprocess.run([sys.executable, "-c", code, str(_ORDNER), modul], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                geladen = ast.literal_eval(r.stdout.strip())
                self.assertIn("fbm." + modul, geladen)
                if modul == "steuern_kern":  # der Kern kennt keinen Hersteller
                    self.assertEqual([m for m in geladen if "kostal" in m or "sma" in m], [])

    @je(MODULE)
    def test_auch_nicht_erst_beim_aufruf(self, modul):
        for k in ast.walk(ast.parse((_ORDNER / f"{modul}.py").read_text(encoding="utf-8"))):
            namen = [a.name for a in k.names] if isinstance(k, ast.Import) else (
                [k.module or ""] if isinstance(k, ast.ImportFrom) and not k.level else [])
            self.assertEqual([n for n in namen if n.split(".")[0] in ("homeassistant", "voluptuous")], [])

    @je(MODULE)
    def test_die_uhr_kommt_von_aussen(self, modul):
        for k in ast.walk(ast.parse((_ORDNER / f"{modul}.py").read_text(encoding="utf-8"))):
            if isinstance(k, ast.Import):
                self.assertNotIn("time", [a.name for a in k.names])
            elif isinstance(k, ast.ImportFrom) and not k.level:
                self.assertNotEqual(k.module, "time")
            elif isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute):
                self.assertNotIn(k.func.attr, ("now", "utcnow", "today", "monotonic", "perf_counter"))


if __name__ == "__main__":
    unittest.main()
