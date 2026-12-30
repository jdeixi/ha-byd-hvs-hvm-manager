"""Speicher der Gerätetest-Ergebnisse, Kern ohne Home Assistant (testergebnisse): jede Regel einmal, dazu die Grenzfälle.

    python3 -m unittest discover -s tests -p "test_testergebnisse.py" -v
"""

from __future__ import annotations

import copy
import dataclasses
from datetime import datetime, timedelta, timezone
import importlib
import json
import os
from pathlib import Path
import random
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
TE = importlib.import_module("fbm.testergebnisse")
KG = importlib.import_module("fbm.kostal_geraetetest")

K = TE.Rahmen(hersteller="kostal", modell="Modell K", firmware="MC 01.50 · IOC 01.40", anlage=1234, ui="01.30")
S = TE.Rahmen(hersteller="sma", modell="Modell S", firmware="0x04082704", anlage=5678)
ANDERS = {"modell": "Modell X", "firmware": "MC 09.99 · IOC 09.99", "ui": "09.99", "anlage": 9999}
JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)
DATUM = "2026-12-23T18:00:00+00:00"
SPAETER, DATUM_SPAETER = JETZT + timedelta(days=1), "2026-12-24T18:00:00+00:00"
OHNE_LEISTUNG = tuple(b for b in TE.BEFEHLE if b not in TE.MIT_LEISTUNG)
OFFENE_URTEILE = (TE.NICHT_PRUEFBAR, TE.UEBERSPRUNGEN)

VOLL = {"kostal": {
    "rahmen": {"modell": K.modell, "firmware": K.firmware, "ui": K.ui, "anlage": K.anlage},
    "befehle": {
        "netzladen": {
            "500": {"datum": DATUM, "urteil": "folgt", "grund": None, "gemessen_w": -498.0, "teil": 1, "fassung": 1},
            "1500": {"datum": DATUM, "urteil": "folgt_nicht", "grund": "zu_wenig", "gemessen_w": -300.5, "teil": 2,
                     "fassung": 1}},
        "laden_sperren": {
            "0": {"datum": DATUM, "urteil": "nicht_pruefbar", "grund": "akku_lud_nicht", "gemessen_w": None, "teil": 1,
                  "fassung": 1}}},
    "rueckfall": {"entladen": {"datum": DATUM, "urteil": "faellt_zurueck", "zeit_s": 185, "zeit_max_s": 187, "teil": 2,
                               "fassung": 1}},
    "befunde": {"A1": {"datum": DATUM, "code": "bleibt", "zeit_s": None, "zeit_max_s": None, "teil": 2, "fassung": 1}},
    "offen": {"laden_w": 6900.0, "entladen_w": 6900.0, "datum": DATUM}}}


def erg(befehl, urteil, w=0, grund=None, gemessen=None):
    return TE.Ergebnis(befehl=befehl, urteil=urteil, grund=grund, befohlen_w=w, gemessen_w=gemessen)


def lauf(*ergebnisse, teil=1, rueckfaelle=(), befunde=(), offen=None):
    return TE.Lauf(teil=teil, ergebnisse=tuple(ergebnisse), rueckfaelle=tuple(rueckfaelle), befunde=tuple(befunde),
                   offen=offen)


def rueck(befehl, urteil, zeit_s=None, teil=2):
    return lauf(teil=teil, rueckfaelle=(TE.Rueckfall(befehl=befehl, urteil=urteil, zeit_s=zeit_s),))


def bef(name, code, zeit_s=None):
    return lauf(teil=2, befunde=(TE.Befund(name=name, code=code, zeit_s=zeit_s),))


def folge(*laeufe, rahmen=K, alt=None, jetzt=JETZT):
    d = {} if alt is None else alt
    for lf in laeufe:
        d = TE.uebernehmen(d, rahmen, lf, jetzt)
    return d


def zweig(d, bereich, name, h="kostal"):
    return ((d.get(h) or {}).get(bereich) or {}).get(name)


def eintrag(d, befehl, w=0, h="kostal"):
    return (zweig(d, "befehle", befehl, h) or {}).get(str(w))


def urteile(d, befehl, h="kostal"):
    """{Leistung als Zahl: Urteil} eines Befehls."""
    return {int(w): e["urteil"] for w, e in (zweig(d, "befehle", befehl, h) or {}).items()}


def andere_fassung(d, bereich, name, w=None, um=1, h="kostal"):
    """Kopie, in der dieser eine Eintrag aus einer anderen Fassung stammt."""
    d = copy.deepcopy(d)
    e = d[h][bereich][name] if w is None else d[h][bereich][name][str(w)]
    e["fassung"] += um
    return d


def ohne(teil, rahmen=K):
    return dataclasses.replace(rahmen, **{teil: None})


def anders(teil, rahmen=K):
    return dataclasses.replace(rahmen, **{teil: ANDERS[teil]})


def zerstoeren(knoten):
    """Alles in diesem Baum umschreiben: Wer daran hängt, merkt es."""
    if isinstance(knoten, dict):
        for v in list(knoten.values()):
            zerstoeren(v)
        knoten["zerstoert"] = True


def beide():
    """Beide Hersteller, alle Bereiche belegt."""
    d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=-498.0), erg(TE.LADEN_SPERREN, TE.FOLGT),
                   rueckfaelle=(TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185),),
                   befunde=(TE.Befund("A1", "bleibt"),), offen=(6900.0, 6800.0)))
    return folge(lauf(erg(TE.ENTLADEN, TE.FOLGT, 1000, gemessen=990.0), erg(TE.ENTLADEN_SPERREN, TE.FOLGT),
                      rueckfaelle=(TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_NICHT_ZURUECK),),
                      befunde=(TE.Befund("T1", "wirkt"),)), rahmen=S, alt=d)


class Namen(unittest.TestCase):
    def test_urteile_wie_im_geraetetest(self):
        for name in ("FOLGT", "FOLGT_NICHT", "NICHT_PRUEFBAR", "UEBERSPRUNGEN"):
            self.assertEqual(getattr(TE, name), getattr(KG, name), name)

    def test_werte(self):
        self.assertEqual(TE.VERSION, 1)
        self.assertEqual((TE.KOSTAL, TE.SMA), ("kostal", "sma"))
        alle = ("netzladen", "entladen", "laden_sperren", "entladen_sperren", "ladegrenze", "entladegrenze", "frei_laden",
                "frei_entladen")
        self.assertEqual((TE.NETZLADEN, TE.ENTLADEN, TE.LADEN_SPERREN, TE.ENTLADEN_SPERREN, TE.LADEGRENZE, TE.ENTLADEGRENZE,
                          TE.FREI_LADEN, TE.FREI_ENTLADEN), alle)
        self.assertEqual(len(TE.BEFEHLE), 8)
        self.assertEqual(set(TE.BEFEHLE), set(alle))
        self.assertEqual(TE.MIT_LEISTUNG, (TE.NETZLADEN, TE.ENTLADEN))
        self.assertEqual((TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK, TE.NICHT_GEMESSEN),
                         ("faellt_zurueck", "faellt_nicht_zurueck", "nicht_gemessen"))
        self.assertEqual(TE.BEFUNDE, {"kostal": ("A1", "A2", "A3", "A4"), "sma": ("T1",)})
        self.assertEqual(TE.RICHTUNG_W, 100.0)

    def test_fassung_je_befehl_und_befund(self):
        self.assertEqual(set(TE.FASSUNG), {"kostal", "sma"})
        for h in ("kostal", "sma"):
            self.assertEqual(TE.FASSUNG[h], {n: 1 for n in TE.BEFEHLE + TE.BEFUNDE[h]}, h)

    def test_neue_fassung_gilt_nur_fuer_diesen_hersteller_und_namen(self):
        """Steigt eine Zahl in FASSUNG, belegt der alte Eintrag nichts mehr, bis der Test wiederholt ist."""
        voll = lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), erg(TE.LADEGRENZE, TE.FOLGT), erg(TE.FREI_LADEN, TE.FOLGT),
                    rueckfaelle=(TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185),
                                 TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 60)),
                    befunde=(TE.Befund("A1", "eins"), TE.Befund("A2", "zwei"), TE.Befund("T1", "te")))

        def stand(d, r):
            return ([b for b in (TE.NETZLADEN, TE.LADEGRENZE, TE.FREI_LADEN) if TE.belegt(d, r, b)],
                    [TE.rueckfall(d, r, b) for b in TE.MIT_LEISTUNG], [TE.befund(d, r, n) for n in ("A1", "A2", "T1")])

        d = folge(voll, rahmen=S, alt=folge(voll))
        alles = [TE.NETZLADEN, TE.LADEGRENZE, TE.FREI_LADEN]
        with mock.patch.dict(TE.FASSUNG["kostal"], {TE.NETZLADEN: 2, TE.LADEGRENZE: 3, "A1": 2}):
            self.assertEqual(stand(d, K), ([TE.FREI_LADEN], [None, 60], [None, "zwei", None]))
            self.assertEqual(stand(d, S), (alles, [185, 60], [None, None, "te"]))
            d = folge(voll, alt=d, jetzt=SPAETER)
            self.assertEqual(stand(d, K), (alles, [185, 60], ["eins", "zwei", None]))
            self.assertEqual([eintrag(d, TE.NETZLADEN, 500)["fassung"], eintrag(d, TE.LADEGRENZE)["fassung"],
                              zweig(d, "rueckfall", TE.NETZLADEN)["fassung"], zweig(d, "befunde", "A1")["fassung"],
                              zweig(d, "befunde", "A2")["fassung"]], [2, 3, 2, 2, 1])

    def test_haengt_weder_an_home_assistant_noch_am_kostal_test(self):
        code = ("import importlib, sys, types\n"
                "p = types.ModuleType('fbm'); p.__path__ = [sys.argv[1]]; sys.modules['fbm'] = p\n"
                "importlib.import_module('fbm.testergebnisse')\n"
                "print([m for m in sys.modules if m.split('.')[0] == 'homeassistant' or m == 'fbm.kostal_geraetetest'])\n")
        r = subprocess.run([sys.executable, "-c", code, str(_ORDNER)], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "[]"), r.stderr)


class RahmenTeile(unittest.TestCase):
    def test_vollstaendig(self):
        for r in (K, S):
            self.assertEqual(tuple(r.fehlt()), ())
            self.assertIs(r.vollstaendig, True)

    def test_jeder_teil_einzeln(self):
        for r, teile in ((K, ("modell", "firmware", "ui", "anlage")), (S, ("modell", "firmware", "anlage"))):
            for teil in teile:
                with self.subTest(hersteller=r.hersteller, teil=teil):
                    self.assertEqual(tuple(ohne(teil, r).fehlt()), (teil,))
                    self.assertIs(ohne(teil, r).vollstaendig, False)

    def test_feste_reihenfolge(self):
        self.assertEqual(tuple(TE.Rahmen("kostal", None, None, None).fehlt()), ("modell", "firmware", "ui", "anlage"))
        self.assertEqual(tuple(TE.Rahmen("sma", None, None, None).fehlt()), ("modell", "firmware", "anlage"))

    def test_ui_nur_leerzeichen_fehlt_bei_kostal(self):
        for ui in ("", "   ", "\t"):
            self.assertEqual(tuple(dataclasses.replace(K, ui=ui).fehlt()), ("ui",), repr(ui))

    def test_ui_zaehlt_bei_sma_nicht(self):
        mit = dataclasses.replace(S, ui="01.30")
        self.assertEqual(tuple(mit.fehlt()), ())
        self.assertIs(mit.vollstaendig, True)
        self.assertIsNone(mit.als_dict()["ui"])
        self.assertEqual(mit.als_dict(), S.als_dict())

    def test_als_dict_ohne_hersteller(self):
        self.assertEqual(K.als_dict(), {"modell": K.modell, "firmware": K.firmware, "ui": K.ui, "anlage": K.anlage})
        self.assertEqual(S.als_dict(), {"modell": S.modell, "firmware": S.firmware, "ui": None, "anlage": S.anlage})

    def test_eingaben_sind_fest_und_haben_vorgaben(self):
        e, r, b, lf = TE.Ergebnis("netzladen", "folgt"), TE.Rueckfall("netzladen", "faellt_zurueck"), TE.Befund("A1", "x"), \
            TE.Lauf(1)
        self.assertEqual((e.grund, e.befohlen_w, e.gemessen_w, r.zeit_s, b.zeit_s), (None, 0, None, None, None))
        self.assertEqual((lf.ergebnisse, lf.rueckfaelle, lf.befunde, lf.offen), ((), (), (), None))
        for ding, feld in ((K, "modell"), (e, "urteil"), (r, "urteil"), (b, "code"), (lf, "teil")):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(ding, feld, "x")


class UebernehmenRahmen(unittest.TestCase):
    """Regeln 1 und 2, die Form der Einträge und das leere Ende."""

    def test_unvollstaendig_aendert_und_loescht_nichts(self):
        neu = lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 500), befunde=(TE.Befund("A1", "neu"),), offen=(1.0, 1.0))
        for r, teile in ((K, ("modell", "firmware", "ui", "anlage")), (S, ("modell", "firmware", "anlage"))):
            for teil in teile:
                with self.subTest(hersteller=r.hersteller, teil=teil):
                    alt = beide()
                    d = TE.uebernehmen(alt, ohne(teil, r), neu, SPAETER)
                    self.assertEqual(d, alt)
                    self.assertIsNot(d, alt)

    def test_unvollstaendig_loescht_auch_nicht_wenn_ein_anderer_teil_abweicht(self):
        alt = beide()
        r = dataclasses.replace(K, modell=None, firmware=ANDERS["firmware"], anlage=ANDERS["anlage"])
        self.assertEqual(TE.uebernehmen(alt, r, lauf(erg(TE.LADEN_SPERREN, TE.FOLGT_NICHT)), SPAETER), alt)

    def test_anderer_rahmen_beginnt_neu(self):
        for teil in ("modell", "firmware", "ui", "anlage"):
            with self.subTest(teil=teil):
                alt, r = beide(), anders(teil)
                d = TE.uebernehmen(alt, r, lauf(erg(TE.ENTLADEN_SPERREN, TE.FOLGT)), SPAETER)
                self.assertEqual(d["kostal"]["rahmen"], r.als_dict())
                self.assertTrue(TE.belegt(d, r, TE.ENTLADEN_SPERREN))
                self.assertEqual([(z.get("befehl"), z.get("befund")) for z in TE.uebersicht(d, "kostal")],
                                 [(TE.ENTLADEN_SPERREN, None)])
                self.assertIsNone(TE.offen(d, r))
                self.assertFalse(TE.passt(d, K))
                self.assertEqual(d["sma"], alt["sma"])

    def test_anderer_rahmen_bei_sma(self):
        for teil in ("modell", "firmware", "anlage"):
            with self.subTest(teil=teil):
                alt, r = beide(), anders(teil, S)
                d = TE.uebernehmen(alt, r, lauf(erg(TE.LADEN_SPERREN, TE.FOLGT)), SPAETER)
                self.assertEqual([z.get("befehl") for z in TE.uebersicht(d, "sma")], [TE.LADEN_SPERREN])
                self.assertEqual(d["kostal"], alt["kostal"])

    def test_ui_bei_sma_ist_kein_anderer_rahmen(self):
        alt = beide()
        d = TE.uebernehmen(alt, dataclasses.replace(S, ui="01.30"), lauf(erg(TE.LADEN_SPERREN, TE.FOLGT)), SPAETER)
        self.assertEqual(eintrag(d, TE.ENTLADEN, 1000, "sma"), eintrag(alt, TE.ENTLADEN, 1000, "sma"))
        self.assertIsNone(d["sma"]["rahmen"]["ui"])

    def test_leerer_lauf_aendert_nichts(self):
        alt = beide()
        self.assertEqual(TE.uebernehmen(alt, K, lauf(), SPAETER), alt)
        self.assertEqual(TE.uebernehmen({}, K, lauf(), SPAETER), {})

    def test_leerer_lauf_mit_anderem_rahmen_raeumt_trotzdem(self):
        alt = beide()
        d = TE.uebernehmen(alt, anders("anlage"), lauf(), SPAETER)
        self.assertEqual(TE.uebersicht(d, "kostal"), [])
        self.assertFalse(TE.passt(d, K))
        self.assertEqual(d["sma"], alt["sma"])

    def test_form_der_eintraege(self):
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=-498.0),
                       erg(TE.LADEN_SPERREN, TE.NICHT_PRUEFBAR, grund="kein_laden"),
                       teil=2, rueckfaelle=(TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185),),
                       befunde=(TE.Befund("A2", "zuerst_grenze", 12),), offen=(6900.0, 6800.0)))
        self.assertEqual(d["kostal"]["rahmen"], K.als_dict())
        self.assertEqual(eintrag(d, TE.NETZLADEN, 500), {"datum": DATUM, "urteil": "folgt", "grund": None,
                                                         "gemessen_w": -498.0, "teil": 2, "fassung": 1})
        self.assertEqual(eintrag(d, TE.LADEN_SPERREN), {"datum": DATUM, "urteil": "nicht_pruefbar", "grund": "kein_laden",
                                                        "gemessen_w": None, "teil": 2, "fassung": 1})
        self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN), {"datum": DATUM, "urteil": "faellt_zurueck", "zeit_s": 185,
                                                              "zeit_max_s": 185, "teil": 2, "fassung": 1})
        self.assertEqual(zweig(d, "befunde", "A2"), {"datum": DATUM, "code": "zuerst_grenze", "zeit_s": 12,
                                                     "zeit_max_s": 12, "teil": 2, "fassung": 1})
        self.assertEqual(d["kostal"]["offen"], {"laden_w": 6900.0, "entladen_w": 6800.0, "datum": DATUM})

    def test_datum_utc_auf_die_sekunde(self):
        ortszeit = datetime(2026, 12, 23, 19, 0, 0, 654321, tzinfo=timezone(timedelta(hours=1)))
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), rueckfaelle=(TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 1),),
                       befunde=(TE.Befund("A1", "x"),), offen=(1.0, 1.0)), jetzt=ortszeit)
        self.assertEqual([eintrag(d, TE.LADEN_SPERREN)["datum"], zweig(d, "rueckfall", TE.ENTLADEN)["datum"],
                          zweig(d, "befunde", "A1")["datum"], d["kostal"]["offen"]["datum"]], [DATUM] * 4)

    def test_leistung_zaehlt_nur_bei_netzladen_und_entladen(self):
        for b in OHNE_LEISTUNG:
            self.assertEqual(urteile(folge(lauf(erg(b, TE.FOLGT, 500))), b), {0: TE.FOLGT}, b)
        for b in TE.MIT_LEISTUNG:
            self.assertEqual(urteile(folge(lauf(erg(b, TE.FOLGT, 500))), b), {500: TE.FOLGT}, b)

    def test_messwert_der_keine_zahl_ist_bleibt_json_tauglich(self):
        for w in (float("nan"), float("inf")):
            json.dumps(folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=w))), allow_nan=False)


class UebernehmenErgebnisse(unittest.TestCase):
    """Regel 3."""

    def test_folgt_ersetzt_nur_dieselbe_leistung(self):
        for b in TE.MIT_LEISTUNG:
            d = folge(lauf(erg(b, TE.FOLGT, 500), erg(b, TE.FOLGT_NICHT, 1500, grund="alt")))
            d = folge(lauf(erg(b, TE.FOLGT, 1500, gemessen=1490.0), teil=2), alt=d, jetzt=SPAETER)
            self.assertEqual(eintrag(d, b, 1500), {"datum": DATUM_SPAETER, "urteil": TE.FOLGT, "grund": None,
                                                   "gemessen_w": 1490.0, "teil": 2, "fassung": 1})
            self.assertEqual(eintrag(d, b, 500)["datum"], DATUM)

    def test_folgt_unter_einem_folgt_nicht_laesst_es_stehen(self):
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 3000)), lauf(erg(TE.NETZLADEN, TE.FOLGT, 1500)))
        self.assertEqual(urteile(d, TE.NETZLADEN), {1500: TE.FOLGT, 3000: TE.FOLGT_NICHT})

    def test_folgt_und_folgt_nicht_ersetzen_sich_ohne_leistung(self):
        for b in OHNE_LEISTUNG:
            for erst, dann in ((TE.FOLGT, TE.FOLGT_NICHT), (TE.FOLGT_NICHT, TE.FOLGT)):
                self.assertEqual(urteile(folge(lauf(erg(b, erst)), lauf(erg(b, dann))), b), {0: dann}, b)

    def test_folgt_nicht_ersetzt_dieselbe_leistung(self):
        d = folge(lauf(erg(TE.ENTLADEN, TE.FOLGT, 1500)), lauf(erg(TE.ENTLADEN, TE.FOLGT_NICHT, 1500, grund="zu_wenig")))
        self.assertEqual(urteile(d, TE.ENTLADEN), {1500: TE.FOLGT_NICHT})
        self.assertEqual(eintrag(d, TE.ENTLADEN, 1500)["grund"], "zu_wenig")

    def test_folgt_aus_teil_1_ersetzt_kein_folgt_nicht_aus_teil_2(self):
        for b in TE.BEFEHLE:
            alt = folge(lauf(erg(b, TE.FOLGT_NICHT, 500, grund="zu_wenig", gemessen=-120.0), teil=2))
            with self.subTest(b):
                self.assertEqual(folge(lauf(erg(b, TE.FOLGT, 500)), alt=alt, jetzt=SPAETER), alt)
                # derselbe Teil darf es
                w = 500 if b in TE.MIT_LEISTUNG else 0
                self.assertEqual(urteile(folge(lauf(erg(b, TE.FOLGT, 500), teil=2), alt=alt), b), {w: TE.FOLGT})

    def test_teil_1_bestaetigt_ein_folgt_nicht_aus_teil_2(self):
        """Der Eintrag bekommt das neue Datum, bleibt aber einer aus Teil 2: Sonst zählte danach ein „folgt“ aus Teil 1."""
        for r in (K, S):
            for b in TE.BEFEHLE:
                w = 500 if b in TE.MIT_LEISTUNG else 0
                ja, nein = lauf(erg(b, TE.FOLGT, w)), lauf(erg(b, TE.FOLGT_NICHT, w, grund="neu"))
                alt = folge(lauf(erg(b, TE.FOLGT_NICHT, w, grund="zu_wenig"), teil=2), rahmen=r)
                with self.subTest(b, hersteller=r.hersteller):
                    d = folge(nein, rahmen=r, alt=alt, jetzt=SPAETER)
                    e = eintrag(d, b, w, r.hersteller)
                    self.assertEqual((e["urteil"], e["grund"], e["datum"], e["teil"]),
                                     (TE.FOLGT_NICHT, "neu", DATUM_SPAETER, 2))
                    if (r, b) != (S, TE.ENTLADEN):  # diese eine Ausnahme: der nächste Test
                        self.assertEqual(folge(nein, ja, nein, ja, rahmen=r, alt=d, jetzt=SPAETER), d)
                    # ein „folgt“ aus Teil 2 räumt auf, danach zählt wieder alles aus Teil 1
                    d = folge(lauf(erg(b, TE.FOLGT, w), teil=2), nein, rahmen=r, alt=d)
                    self.assertEqual(eintrag(d, b, w, r.hersteller)["teil"], 1)
                    self.assertEqual(urteile(folge(ja, rahmen=r, alt=d), b, r.hersteller), {w: TE.FOLGT})
                    # ein „folgt nicht“, das nicht mehr gilt, hält nichts auf
                    alt = andere_fassung(alt, "befehle", b, w, h=r.hersteller)
                    self.assertEqual(eintrag(folge(nein, rahmen=r, alt=alt), b, w, r.hersteller)["teil"], 1)
        # die andere Leistung zählt für sich
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 1500), teil=2), lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 500)))
        self.assertEqual((eintrag(d, TE.NETZLADEN, 500)["teil"], eintrag(d, TE.NETZLADEN, 1500)["teil"]), (1, 2))

    def test_sma_entladen_kann_nur_teil_1_bestaetigen(self):
        """Teil 2 nennt „Entladen“ beim SMA auch im besten Fall „nicht prüfbar“ (``wie_grenze``). Ein „folgt nicht“ von dort
        ginge sonst nie mehr weg, egal wie oft jemand beide Teile wiederholt."""
        ja, nein_1 = lauf(erg(TE.ENTLADEN, TE.FOLGT, 500)), lauf(erg(TE.ENTLADEN, TE.FOLGT_NICHT, 500))
        nein_2 = lauf(erg(TE.ENTLADEN, TE.FOLGT_NICHT, 500, grund="schreiben_abgelehnt"), teil=2)
        sauber_2 = lauf(erg(TE.ENTLADEN, TE.NICHT_PRUEFBAR, 500, grund="wie_grenze"), teil=2)
        for davor in ((nein_2,), (nein_2, nein_1), (nein_2, sauber_2), (nein_2, sauber_2, nein_1, sauber_2)):
            alt = folge(*davor, rahmen=S)
            self.assertFalse(TE.belegt(alt, S, TE.ENTLADEN))
            d = folge(ja, rahmen=S, alt=alt, jetzt=SPAETER)
            self.assertTrue(TE.belegt(d, S, TE.ENTLADEN))
            e = eintrag(d, TE.ENTLADEN, 500, "sma")
            self.assertEqual((e["datum"], e["teil"]), (DATUM_SPAETER, 1))
            self.assertTrue(TE.belegt(folge(sauber_2, rahmen=S, alt=d), S, TE.ENTLADEN))
            self.assertFalse(TE.belegt(folge(nein_2, rahmen=S, alt=d), S, TE.ENTLADEN))  # das neuere zählt
            self.assertFalse(TE.belegt(folge(*davor, ja), K, TE.ENTLADEN))  # der Kostal kann es in Teil 2 bestätigen
        # auch in einem Lauf, und nur für diesen Befehl
        d = folge(nein_2, lauf(*nein_1.ergebnisse, *ja.ergebnisse), rahmen=S)
        self.assertTrue(TE.belegt(d, S, TE.ENTLADEN))
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 500), teil=2), lauf(erg(TE.NETZLADEN, TE.FOLGT, 500)), rahmen=S)
        self.assertFalse(TE.belegt(d, S, TE.NETZLADEN))

    def test_folgt_aus_teil_1_ersetzt_sonst_alles(self):
        for b, w in ((TE.NETZLADEN, 500), (TE.ENTLADEN_SPERREN, 0)):
            folgt = lauf(erg(b, TE.FOLGT, w))
            for steht in (TE.FOLGT, *OFFENE_URTEILE):  # aus Teil 2, aber kein „folgt nicht“
                d = folge(folgt, alt=folge(lauf(erg(b, steht, w), teil=2)), jetzt=SPAETER)
                self.assertEqual((urteile(d, b), eintrag(d, b, w)["datum"]), ({w: TE.FOLGT}, DATUM_SPAETER))
            self.assertEqual(urteile(folge(lauf(erg(b, TE.FOLGT_NICHT, w)), folgt), b), {w: TE.FOLGT})  # aus Teil 1
            nicht = folge(lauf(erg(b, TE.FOLGT_NICHT, w), teil=2))
            for um in (1, -1):
                self.assertEqual(urteile(folge(folgt, alt=andere_fassung(nicht, "befehle", b, w, um)), b), {w: TE.FOLGT})
            self.assertEqual(urteile(folge(folgt, alt=nicht, rahmen=anders("firmware")), b), {w: TE.FOLGT})
        # die andere Leistung zählt für sich
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 1500), teil=2), lauf(erg(TE.NETZLADEN, TE.FOLGT, 500)))
        self.assertEqual(urteile(d, TE.NETZLADEN), {500: TE.FOLGT, 1500: TE.FOLGT_NICHT})

    def test_folgt_nicht_nimmt_ein_folgt_darueber_weg(self):
        """Nur das „folgt“: Was darüber schon widerlegt war, bleibt widerlegt."""
        # 10000 und 3000 stehen als Text vor bzw. hinter „500“ – es zählt die Zahl
        alt = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), erg(TE.NETZLADEN, TE.FOLGT, 3000),
                         erg(TE.NETZLADEN, TE.FOLGT, 5000),
                         erg(TE.NETZLADEN, TE.NICHT_PRUEFBAR, 8000), erg(TE.NETZLADEN, TE.FOLGT_NICHT, 10000),
                         erg(TE.ENTLADEN, TE.FOLGT, 5000)))
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 3000)), alt=alt)
        self.assertEqual(urteile(d, TE.NETZLADEN), {500: TE.FOLGT, 3000: TE.FOLGT_NICHT, 8000: TE.NICHT_PRUEFBAR,
                                                    10000: TE.FOLGT_NICHT})
        self.assertEqual(urteile(d, TE.ENTLADEN), {5000: TE.FOLGT})  # der andere Befehl bleibt

    def test_ein_hoeheres_folgt_nicht_ueberlebt_einen_schlechten_lauf(self):
        """3000 W widerlegt, dann ging auch 500 W einmal nicht: Folgt er bei 500 und 1500 W wieder, gilt für 3000 W weiter
        das alte Urteil."""
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 1500), erg(TE.NETZLADEN, TE.FOLGT_NICHT, 3000)),
                  lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 500)), lauf(erg(TE.NETZLADEN, TE.FOLGT, 500)))
        self.assertEqual(urteile(d, TE.NETZLADEN), {500: TE.FOLGT, 3000: TE.FOLGT_NICHT})
        self.assertEqual(TE.hoechste_leistung(d, K, TE.NETZLADEN), 500)

    def test_nicht_pruefbar_laesst_gueltiges_stehen(self):
        for b in TE.BEFEHLE:
            for steht in (TE.FOLGT, TE.FOLGT_NICHT):
                for neu in OFFENE_URTEILE:
                    with self.subTest(befehl=b, steht=steht, neu=neu):
                        alt = folge(lauf(erg(b, steht, 500, gemessen=490.0)))
                        d = folge(lauf(erg(b, neu, 500, grund="x"), teil=2), alt=alt, jetzt=SPAETER)
                        self.assertEqual(d, alt)

    def test_nicht_pruefbar_fuellt_luecken(self):
        for neu in OFFENE_URTEILE:
            self.assertEqual(urteile(folge(lauf(erg(TE.FREI_LADEN, neu))), TE.FREI_LADEN), {0: neu})
            d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), erg(TE.NETZLADEN, neu, 1500)))
            self.assertEqual(urteile(d, TE.NETZLADEN), {500: TE.FOLGT, 1500: neu})

    def test_nicht_pruefbar_nimmt_hoehere_leistungen_nicht_weg(self):
        for neu in OFFENE_URTEILE:
            d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 3000)), lauf(erg(TE.NETZLADEN, neu, 500)))
            self.assertEqual(urteile(d, TE.NETZLADEN), {500: neu, 3000: TE.FOLGT})

    def test_nicht_pruefbar_ersetzt_ein_frueheres(self):
        for erst in OFFENE_URTEILE:
            for dann in OFFENE_URTEILE:
                for b in (TE.ENTLADEN, TE.LADEGRENZE):
                    w = 500 if b == TE.ENTLADEN else 0
                    d = folge(lauf(erg(b, erst, w, grund="alt")))
                    d = folge(lauf(erg(b, dann, w, grund="neu")), alt=d, jetzt=SPAETER)
                    e = eintrag(d, b, w)
                    self.assertEqual((e["urteil"], e["grund"], e["datum"]), (dann, "neu", DATUM_SPAETER))

    def test_nicht_pruefbar_ersetzt_eintrag_anderer_fassung(self):
        for b, w in ((TE.NETZLADEN, 500), (TE.ENTLADEN_SPERREN, 0)):
            for steht in (TE.FOLGT, TE.FOLGT_NICHT):
                for neu in OFFENE_URTEILE:
                    for um in (1, -1):
                        with self.subTest(befehl=b, steht=steht, neu=neu, um=um):
                            alt = andere_fassung(folge(lauf(erg(b, steht, w))), "befehle", b, w, um)
                            e = eintrag(folge(lauf(erg(b, neu, w)), alt=alt), b, w)
                            self.assertEqual((e["urteil"], e["fassung"]), (neu, 1))

    def test_regel_gilt_auch_innerhalb_eines_laufs(self):
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), erg(TE.NETZLADEN, TE.FOLGT, 3000),
                       erg(TE.NETZLADEN, TE.FOLGT_NICHT, 1500),
                       erg(TE.NETZLADEN, TE.NICHT_PRUEFBAR, 500), erg(TE.LADEN_SPERREN, TE.NICHT_PRUEFBAR),
                       erg(TE.LADEN_SPERREN, TE.FOLGT_NICHT), erg(TE.LADEN_SPERREN, TE.FOLGT)))
        self.assertEqual(urteile(d, TE.NETZLADEN), {500: TE.FOLGT, 1500: TE.FOLGT_NICHT})
        self.assertEqual(urteile(d, TE.LADEN_SPERREN), {0: TE.FOLGT})
        # andersherum: erst „folgt nicht“ bei 1500, dann „folgt“ bei 3000 → beides steht
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 1500), erg(TE.NETZLADEN, TE.FOLGT, 3000)))
        self.assertEqual(urteile(d, TE.NETZLADEN), {1500: TE.FOLGT_NICHT, 3000: TE.FOLGT})

    def test_unbekanntes_wird_uebergangen(self):
        d = folge(lauf(erg("grenzen", TE.FOLGT), erg(TE.LADEN_SPERREN, "abgebrochen"), erg(TE.NETZLADEN, TE.FOLGT, 0),
                       erg(TE.ENTLADEN, TE.FOLGT_NICHT), erg(TE.ENTLADEN_SPERREN, TE.FOLGT)))
        self.assertEqual([(z["befehl"], z["urteil"]) for z in TE.uebersicht(d, "kostal")], [(TE.ENTLADEN_SPERREN, TE.FOLGT)])
        # und nimmt nichts weg, was schon steht
        alt = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), erg(TE.NETZLADEN, TE.FOLGT, 500)))
        d = folge(lauf(erg(TE.LADEN_SPERREN, "abgebrochen"), erg(TE.NETZLADEN, TE.FOLGT_NICHT, 0)), alt=alt)
        self.assertEqual(d, alt)

    def test_zufaellige_folgen_wie_die_tabelle(self):
        rng = random.Random(20261223)
        for runde in range(150):
            soll, d = {}, {}
            for _ in range(rng.randint(1, 5)):
                schritte = []
                for _ in range(rng.randint(1, 4)):
                    w, u = rng.choice((500, 1500, 3000, 10000)), rng.choice((TE.FOLGT, TE.FOLGT_NICHT) + OFFENE_URTEILE)
                    schritte.append(erg(TE.ENTLADEN, u, w))
                    if u == TE.FOLGT_NICHT:
                        soll = {k: v for k, v in soll.items() if k <= w or v != TE.FOLGT}
                    if u not in OFFENE_URTEILE or soll.get(w) not in (TE.FOLGT, TE.FOLGT_NICHT):
                        soll[w] = u
                d = folge(lauf(*schritte), alt=d)
            self.assertEqual(urteile(d, TE.ENTLADEN), soll, runde)
            nicht = min([w for w, u in soll.items() if u == TE.FOLGT_NICHT], default=10 ** 6)
            self.assertEqual(TE.hoechste_leistung(d, K, TE.ENTLADEN),
                             max([w for w, u in soll.items() if u == TE.FOLGT and w < nicht], default=None), soll)


class UebernehmenRest(unittest.TestCase):
    """Regeln 4 bis 6."""

    def test_rueckfall_unabhaengig_vom_befehl(self):
        d = folge(rueck(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185))
        self.assertIsNone(eintrag(d, TE.NETZLADEN, 500))
        for u in (TE.FOLGT, TE.FOLGT_NICHT, TE.NICHT_PRUEFBAR):
            d = folge(lauf(erg(TE.NETZLADEN, u, 500)), alt=d, jetzt=SPAETER)
            self.assertEqual(zweig(d, "rueckfall", TE.NETZLADEN)["datum"], DATUM)
            self.assertEqual(TE.rueckfall(d, K, TE.NETZLADEN), 185)
        # und umgekehrt: der Rückfall rührt den Eintrag nicht an, andere Befehle bleiben
        neu = folge(rueck(TE.NETZLADEN, TE.FAELLT_NICHT_ZURUECK), rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 60), alt=d)
        self.assertEqual(eintrag(neu, TE.NETZLADEN, 500), eintrag(d, TE.NETZLADEN, 500))
        self.assertEqual((TE.rueckfall_urteil(neu, K, TE.NETZLADEN), TE.rueckfall(neu, K, TE.ENTLADEN)),
                         (TE.FAELLT_NICHT_ZURUECK, 60))

    def test_rueckfall_urteile_ersetzen_sich(self):
        d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185), rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK))
        self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN)["urteil"], TE.FAELLT_NICHT_ZURUECK)
        d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 60), alt=d)
        self.assertEqual((zweig(d, "rueckfall", TE.ENTLADEN)["urteil"], TE.rueckfall(d, K, TE.ENTLADEN)),
                         (TE.FAELLT_ZURUECK, 60))
        self.assertEqual(TE.rueckfall(folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 90), alt=d), K, TE.ENTLADEN), 90)

    def test_faellt_zurueck_aus_teil_1_ersetzt_kein_nein_aus_teil_2(self):
        for r in (K, S):
            alt = folge(rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK), rahmen=r)
            self.assertEqual(folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, teil=1), rahmen=r, alt=alt, jetzt=SPAETER), alt)
            # die gemessene Zeit zählt trotzdem fürs Warten, sonst bleibt der Eintrag, wie er ist
            d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 300, 1), rahmen=r, alt=alt, jetzt=SPAETER)
            davor = zweig(alt, "rueckfall", TE.ENTLADEN, r.hersteller)
            self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN, r.hersteller), {**davor, "zeit_max_s": 300})
            self.assertIsNone(davor["zeit_max_s"])
            self.assertIsNone(TE.rueckfall(d, r, TE.ENTLADEN))
            self.assertEqual(TE.laengste_zeit(d, r.hersteller, (TE.ENTLADEN,)), 300)
            self.assertEqual(folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 250, 1), rahmen=r, alt=d, jetzt=SPAETER), d)
            # derselbe Teil darf es; ein Nein aus Teil 1 und ein Eintrag einer anderen Fassung halten nichts auf
            for lauf_, steht in ((rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185), alt),
                                 (rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185, 1),
                                  folge(rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK, teil=1), rahmen=r)),
                                 (rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185, 1),
                                  andere_fassung(alt, "rueckfall", TE.ENTLADEN, h=r.hersteller))):
                self.assertEqual(TE.rueckfall(folge(lauf_, rahmen=r, alt=steht), r, TE.ENTLADEN), 185)

    def test_teil_1_bestaetigt_ein_faellt_nicht_zurueck_aus_teil_2(self):
        """Neues Datum, aber weiter ein Eintrag aus Teil 2. Das gilt auch für „Entladen“ beim SMA: Den Rückfall daraus misst
        dort nur Teil 2, und der kann ihn auch bestätigen."""
        nein, ja = rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK, teil=1), rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185, 1)
        for r in (K, S):
            h = r.hersteller
            alt = folge(rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK), rahmen=r)
            d = folge(nein, rahmen=r, alt=alt, jetzt=SPAETER)
            self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN, h),
                             {**zweig(alt, "rueckfall", TE.ENTLADEN, h), "datum": DATUM_SPAETER})
            d = folge(ja, nein, ja, rahmen=r, alt=d, jetzt=SPAETER)
            self.assertEqual((TE.rueckfall_urteil(d, r, TE.ENTLADEN), zweig(d, "rueckfall", TE.ENTLADEN, h)["teil"]),
                             (TE.FAELLT_NICHT_ZURUECK, 2))
            self.assertEqual(TE.laengste_zeit(d, h, (TE.ENTLADEN,)), 185)  # gewartet wird so lange
            d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 60), nein, rahmen=r, alt=d)  # Teil 2 räumt auf
            self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN, h)["teil"], 1)
            self.assertEqual(TE.rueckfall(folge(ja, rahmen=r, alt=d), r, TE.ENTLADEN), 185)
            alt = andere_fassung(alt, "rueckfall", TE.ENTLADEN, h=h)
            self.assertEqual(zweig(folge(nein, rahmen=r, alt=alt), "rueckfall", TE.ENTLADEN, h)["teil"], 1)

    def test_nicht_gemessen_nur_in_die_luecke(self):
        for steht in (TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK):
            alt = folge(rueck(TE.ENTLADEN, steht, 185))
            self.assertEqual(folge(rueck(TE.ENTLADEN, TE.NICHT_GEMESSEN), alt=alt, jetzt=SPAETER), alt)
            for um in (1, -1):
                d = folge(rueck(TE.ENTLADEN, TE.NICHT_GEMESSEN), alt=andere_fassung(alt, "rueckfall", TE.ENTLADEN, um=um))
                r = zweig(d, "rueckfall", TE.ENTLADEN)
                self.assertEqual((r["urteil"], r["fassung"]), (TE.NICHT_GEMESSEN, 1))
        d = folge(rueck(TE.ENTLADEN, TE.NICHT_GEMESSEN))
        self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN)["urteil"], TE.NICHT_GEMESSEN)
        d = folge(rueck(TE.ENTLADEN, TE.NICHT_GEMESSEN), alt=d, jetzt=SPAETER)
        self.assertEqual(zweig(d, "rueckfall", TE.ENTLADEN)["datum"], DATUM_SPAETER)

    def test_widerspruch_beim_sma(self):
        """Aus Laden und Entladen fällt ein SMA nach derselben eingestellten Zeit zurück. Sagen Läufe Verschiedenes, gilt
        das vorsichtige Urteil, egal welches zuerst kam. Ein späterer Lauf, der beide misst, ersetzt beide."""
        def stand(d, r):
            return tuple(TE.rueckfall_urteil(d, r, b) for b in (TE.NETZLADEN, TE.ENTLADEN))
        for faellt, bleibt in ((TE.NETZLADEN, TE.ENTLADEN), (TE.ENTLADEN, TE.NETZLADEN)):
            ja, nein = rueck(faellt, TE.FAELLT_ZURUECK, 300), rueck(bleibt, TE.FAELLT_NICHT_ZURUECK)
            for laeufe in ((ja, nein), (nein, ja)):
                d = folge(*laeufe, rahmen=S)
                self.assertEqual(TE.rueckfall_urteil(d, S, bleibt), TE.FAELLT_NICHT_ZURUECK)
                self.assertEqual((TE.rueckfall_urteil(d, S, faellt), TE.rueckfall(d, S, faellt)), (TE.NICHT_GEMESSEN, None))
                self.assertEqual(TE.sauber(json.loads(json.dumps(d))), d)
                beide_ja = lauf(teil=2, rueckfaelle=[TE.Rueckfall(b, TE.FAELLT_ZURUECK, 300) for b in (faellt, bleibt)])
                self.assertEqual(stand(folge(beide_ja, rahmen=S, alt=d), S), (TE.FAELLT_ZURUECK,) * 2)
                self.assertEqual(TE.rueckfall(folge(*laeufe), K, faellt), 300)  # beim Kostal nicht: dort zählt A3
            alt = andere_fassung(folge(nein, rahmen=S), "rueckfall", bleibt, h="sma")
            self.assertEqual(TE.rueckfall(folge(ja, rahmen=S, alt=alt), S, faellt), 300)  # gilt nicht mehr
        sperre = folge(rueck(TE.ENTLADEN_SPERREN, TE.FAELLT_ZURUECK, 300), rueck(TE.NETZLADEN, TE.FAELLT_NICHT_ZURUECK),
                       rahmen=S)
        self.assertEqual(TE.rueckfall(sperre, S, TE.ENTLADEN_SPERREN), 300)  # aus der Sperre kann er es trotzdem

    def test_die_laengste_zeit_ueberlebt_jedes_spaetere_urteil(self):
        """``zeit_s`` und Datum sind immer vom letzten Lauf, ``zeit_max_s`` ist die größte, die je gemessen wurde."""
        ja, nein = TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK
        for bereich, name, neu, erst, folgen in (
                ("rueckfall", TE.ENTLADEN, rueck, ja, ((ja, 60), (ja, None), (nein, None), (ja, 184))),
                ("befunde", "A1", bef, "nach_wartezeit_weg", (("lebt_weiter", None), ("sofort_weg", 12))),
                ("befunde", "A3", bef, "regelt_selbst", (("haelt", None), ("regelt_selbst", 90)))):
            alt = folge(neu(name, erst, 185))
            for was, zeit_s in folgen:
                d = folge(neu(name, was, zeit_s), alt=alt, jetzt=SPAETER)
                e = zweig(d, bereich, name)
                self.assertEqual((e.get("urteil", e.get("code")), e["zeit_s"], e["zeit_max_s"], e["datum"]),
                                 (was, zeit_s, 185, DATUM_SPAETER))
            d = folge(*(neu(name, was, zeit_s) for was, zeit_s in folgen), alt=alt)  # auch über mehrere Läufe
            self.assertEqual(zweig(d, bereich, name)["zeit_max_s"], 185)
            d = folge(neu(name, erst, 190), alt=d)
            self.assertEqual((zweig(d, bereich, name)["zeit_s"], zweig(d, bereich, name)["zeit_max_s"]), (190, 190))
            # nicht über eine andere Testfassung oder ein anderes Gerät hinweg
            for um in (1, -1):
                d = folge(neu(name, erst, 60), alt=andere_fassung(alt, bereich, name, um=um))
                self.assertEqual(zweig(d, bereich, name)["zeit_max_s"], 60)
            self.assertEqual(zweig(folge(neu(name, erst, 60), alt=alt, rahmen=anders("firmware")), bereich, name)[
                "zeit_max_s"], 60)

    def test_laengste_zeit_aus_einer_frueheren_datei(self):
        """Dort gibt es das Feld noch nicht: Der Eintrag bleibt, und seine ``zeit_s`` zählt."""
        alt = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185), bef("A1", "nach_wartezeit_weg", 183))
        for bereich, name in (("rueckfall", TE.ENTLADEN), ("befunde", "A1")):
            del alt["kostal"][bereich][name]["zeit_max_s"]
        self.assertEqual(TE.sauber(alt), alt)
        self.assertEqual(TE.laengste_zeit(alt, "kostal", (TE.ENTLADEN, "A1")), 185)
        d = folge(rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK), bef("A1", "lebt_weiter"), alt=alt)
        self.assertEqual((zweig(d, "rueckfall", TE.ENTLADEN)["zeit_max_s"], zweig(d, "befunde", "A1")["zeit_max_s"]),
                         (185, 183))

    def test_ohne_aussage_keine_zeit(self):
        d = folge(rueck(TE.ENTLADEN, TE.NICHT_GEMESSEN, 60), bef("A1", TE.NICHT_PRUEFBAR, 60))
        self.assertEqual((zweig(d, "rueckfall", TE.ENTLADEN)["zeit_max_s"], zweig(d, "befunde", "A1")["zeit_max_s"]),
                         (None, None))
        self.assertIsNone(TE.laengste_zeit(d, "kostal", (TE.ENTLADEN, "A1")))

    def test_unbekannter_rueckfall_wird_uebergangen(self):
        alt = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185), lauf(erg(TE.LADEN_SPERREN, TE.FOLGT)))
        for falsch in (rueck("grenzen", TE.FAELLT_ZURUECK, 60), rueck(TE.ENTLADEN, "abgebrochen", 60),
                       rueck(TE.NETZLADEN, TE.FOLGT, 60)):
            d = folge(falsch, alt=alt, jetzt=SPAETER)
            self.assertEqual(d, alt)
            self.assertEqual(TE.sauber(json.loads(json.dumps(d))), d)

    def test_befund_neuer_code_ersetzt(self):
        d = folge(bef("A1", "erst", 5), bef("A2", "zwei"), bef("A1", "dann"))
        self.assertEqual((TE.befund(d, K, "A1"), TE.befund(d, K, "A2")), ("dann", "zwei"))
        self.assertIsNone(zweig(d, "befunde", "A1")["zeit_s"])

    def test_befund_nicht_pruefbar_nur_in_die_luecke(self):
        alt = folge(bef("A1", "bleibt"))
        self.assertEqual(folge(bef("A1", "nicht_pruefbar"), alt=alt, jetzt=SPAETER), alt)
        self.assertEqual(zweig(folge(bef("A1", "nicht_pruefbar")), "befunde", "A1")["code"], "nicht_pruefbar")
        for um in (1, -1):
            d = folge(bef("A1", "nicht_pruefbar"), alt=andere_fassung(alt, "befunde", "A1", um=um))
            b = zweig(d, "befunde", "A1")
            self.assertEqual((b["code"], b["fassung"]), ("nicht_pruefbar", 1))
        self.assertEqual(TE.befund(folge(bef("A1", "nicht_pruefbar"), bef("A1", "doch")), K, "A1"), "doch")

    def test_befund_namen_je_hersteller(self):
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT),
                       befunde=tuple(TE.Befund(n, "x") for n in ("T1", "A1", "A2", "A3", "A4", "A5"))))
        self.assertEqual([z["befund"] for z in TE.uebersicht(d, "kostal") if "befund" in z], ["A1", "A2", "A3", "A4"])
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), befunde=(TE.Befund("A1", "x"), TE.Befund("T1", "x"))), rahmen=S)
        self.assertEqual([z["befund"] for z in TE.uebersicht(d, "sma") if "befund" in z], ["T1"])

    def test_befund_aendert_kein_urteil(self):
        d = folge(lauf(erg(TE.ENTLADEN_SPERREN, TE.FOLGT)), bef("T1", "wirkt_nicht"), rahmen=S)
        self.assertTrue(TE.belegt(d, S, TE.ENTLADEN_SPERREN))

    def test_offen_nur_mit_zwei_brauchbaren_zahlen(self):
        d = folge(lauf(offen=(6900.0, 6800.0)))
        self.assertEqual(TE.offen(d, K), (6900.0, 6800.0))
        for falsch in ((0.0, 5000.0), (5000.0, 0.0), (-1.0, 5000.0), (5000.0, -1.0), (float("nan"), 5000.0),
                       (5000.0, float("nan")), (float("inf"), 5000.0), (5000.0, float("inf"))):
            with self.subTest(offen=falsch):
                n = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), offen=falsch), alt=d, jetzt=SPAETER)
                self.assertEqual(n["kostal"]["offen"], d["kostal"]["offen"])
                self.assertIsNone(TE.offen(folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), offen=falsch)), K))
        self.assertEqual(TE.offen(folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT)), alt=d), K), (6900.0, 6800.0))  # Lauf ohne
        self.assertEqual(TE.offen(folge(lauf(offen=(5000.0, 4000.0)), alt=d), K), (5000.0, 4000.0))

    def test_offen_nur_kostal(self):
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), offen=(6900.0, 6800.0)), rahmen=S)
        self.assertIsNone(TE.offen(d, S))
        self.assertNotIn("offen", d["sma"])

    def test_offen_nur_mit_passendem_rahmen(self):
        d = folge(lauf(offen=(6900.0, 6800.0)))
        self.assertIsNone(TE.offen({}, K))
        for teil in ("modell", "firmware", "ui", "anlage"):
            for r in (ohne(teil), anders(teil)):
                self.assertIsNone(TE.offen(d, r), r)


class Lesen(unittest.TestCase):
    def test_passt(self):
        d = beide()
        self.assertIs(TE.passt(d, K), True)
        self.assertIs(TE.passt(d, S), True)
        self.assertIs(TE.passt(d, dataclasses.replace(S, ui="01.30")), True)
        self.assertIs(TE.passt({}, K), False)
        self.assertIs(TE.passt({"sma": d["sma"]}, K), False)
        for r, teile in ((K, ("modell", "firmware", "ui", "anlage")), (S, ("modell", "firmware", "anlage"))):
            for teil in teile:
                self.assertIs(TE.passt(d, ohne(teil, r)), False, teil)
                self.assertIs(TE.passt(d, anders(teil, r)), False, teil)

    def test_unvollstaendig_passt_auch_nicht_zum_gleichen(self):
        for teil in ("modell", "firmware", "ui", "anlage"):
            d = copy.deepcopy(VOLL)
            d["kostal"]["rahmen"][teil] = None
            self.assertIs(TE.passt(d, ohne(teil)), False, teil)
            self.assertIs(TE.belegt(d, ohne(teil), TE.NETZLADEN), False, teil)

    def test_ausmustern(self):
        for r, h, bleibt, teile in ((K, "kostal", "sma", ("modell", "firmware", "ui", "anlage")),
                                    (S, "sma", "kostal", ("modell", "firmware", "anlage"))):
            for teil in teile:
                with self.subTest(hersteller=h, teil=teil):
                    d = beide()
                    neu, weg = TE.ausmustern(d, anders(teil, r))
                    self.assertIs(weg, True)
                    self.assertEqual(TE.uebersicht(neu, h), [])
                    self.assertEqual(neu[bleibt], d[bleibt])
                    self.assertIs(TE.ausmustern(neu, anders(teil, r))[1], False)  # danach steht nichts Fremdes mehr da
                    gleich, weg = TE.ausmustern(d, ohne(teil, r))  # nicht lesbar: nie löschen
                    self.assertEqual((gleich, weg), (d, False))
                    self.assertIsNot(gleich, d)

    def test_ausmustern_ohne_anlass(self):
        d = beide()
        self.assertEqual(TE.ausmustern(d, K), (d, False))
        self.assertIsNot(TE.ausmustern(d, K)[0], d)
        self.assertEqual(TE.ausmustern(d, dataclasses.replace(S, ui="01.30")), (d, False))
        self.assertEqual(TE.ausmustern({}, K), ({}, False))
        nur_sma = {"sma": d["sma"]}
        self.assertEqual(TE.ausmustern(nur_sma, K), (nur_sma, False))
        # unvollständig und in einem anderen Teil anders: auch dann nicht
        self.assertEqual(TE.ausmustern(d, dataclasses.replace(K, modell=None, anlage=9999)), (d, False))

    def test_belegt_ohne_leistung(self):
        for b in OHNE_LEISTUNG:
            for u, soll in ((TE.FOLGT, True), (TE.FOLGT_NICHT, False), (TE.NICHT_PRUEFBAR, False),
                            (TE.UEBERSPRUNGEN, False)):
                self.assertIs(TE.belegt(folge(lauf(erg(b, u))), K, b), soll, (b, u))
            d = folge(lauf(erg(b, TE.FOLGT)))
            for um in (1, -1):
                self.assertIs(TE.belegt(andere_fassung(d, "befehle", b, 0, um), K, b), False, b)

    def test_belegt_mit_leistung(self):
        for b in TE.MIT_LEISTUNG:
            self.assertIs(TE.belegt(folge(lauf(erg(b, TE.FOLGT, 500), erg(b, TE.FOLGT_NICHT, 3000))), K, b), True)
            self.assertIs(TE.belegt(folge(lauf(erg(b, TE.FOLGT_NICHT, 500), erg(b, TE.FOLGT, 1500))), K, b), False)
            self.assertIs(TE.belegt(folge(lauf(erg(b, TE.NICHT_PRUEFBAR, 500))), K, b), False)

    def test_widerlegt(self):
        """„Folgt nicht“ ist etwas anderes als „nie gemessen“: Beides ist nicht belegt, aber der Grund ist ein anderer."""
        f, n, p, u = TE.FOLGT, TE.FOLGT_NICHT, TE.NICHT_PRUEFBAR, TE.UEBERSPRUNGEN
        for b in OHNE_LEISTUNG:
            for urteil in (f, n, p, u):
                self.assertIs(TE.widerlegt(folge(lauf(erg(b, urteil))), K, b), urteil == n, (b, urteil))
        for b in TE.MIT_LEISTUNG:
            for schritte, soll in (([(500, n)], True), ([(500, p), (3000, n)], True), ([(500, f), (3000, n)], True),
                                   ([(500, f)], False), ([(500, p), (1500, u)], False), ([], False)):
                self.assertIs(TE.widerlegt(folge(lauf(*(erg(b, x, w) for w, x in schritte))), K, b), soll, (b, schritte))
        d = folge(lauf(erg(TE.LADEN_SPERREN, n), erg(TE.NETZLADEN, n, 500)))
        for b in (TE.LADEN_SPERREN, TE.NETZLADEN):
            self.assertIs(TE.widerlegt(d, K, b), True)
            for r in (S, ohne("ui"), anders("firmware")):
                self.assertIs(TE.widerlegt(d, r, b), False)
        self.assertIs(TE.widerlegt(andere_fassung(d, "befehle", TE.LADEN_SPERREN, 0), K, TE.LADEN_SPERREN), False)
        for kaputt in ({}, None, {"kostal": 5}):
            self.assertIs(TE.widerlegt(kaputt, K, TE.NETZLADEN), False)

    def test_nichts_belegt_ohne_passenden_rahmen(self):
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT), erg(TE.NETZLADEN, TE.FOLGT, 500),
                       rueckfaelle=(TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185),), befunde=(TE.Befund("A1", "x"),)))
        for teil in ("modell", "firmware", "ui", "anlage"):
            for r in (ohne(teil), anders(teil)):
                with self.subTest(teil=teil, rahmen=r):
                    self.assertIs(TE.belegt(d, r, TE.LADEN_SPERREN), False)
                    self.assertIs(TE.belegt(d, r, TE.NETZLADEN), False)
                    self.assertIsNone(TE.hoechste_leistung(d, r, TE.NETZLADEN))
                    self.assertIsNone(TE.rueckfall(d, r, TE.NETZLADEN))
                    self.assertIsNone(TE.rueckfall_urteil(d, r, TE.NETZLADEN))
                    self.assertIsNone(TE.befund(d, r, "A1"))
        for b in TE.BEFEHLE:
            self.assertIs(TE.belegt({}, K, b), False)
        self.assertIs(TE.belegt(d, K, "grenzen"), False)
        self.assertIs(TE.belegt(d, S, TE.LADEN_SPERREN), False)  # belegt am einen, nicht am anderen Hersteller

    def test_hoechste_leistung(self):
        f, n, p, u = TE.FOLGT, TE.FOLGT_NICHT, TE.NICHT_PRUEFBAR, TE.UEBERSPRUNGEN
        for schritte, soll in (
                ([(500, f)], 500),
                ([(500, f), (3000, n)], 500),
                ([(500, n), (1500, f)], None),
                ([(500, f), (1500, f), (10000, f)], 10000),  # als Zahl, nicht als Text
                ([(500, f), (1500, n), (3000, f)], 500),
                ([(500, p), (1500, f), (3000, u)], 1500),
                ([(500, p)], None), ([(500, n)], None), ([], None)):
            for b in TE.MIT_LEISTUNG:
                with self.subTest(befehl=b, schritte=schritte):
                    hoechste = TE.hoechste_leistung(folge(lauf(*(erg(b, urteil, w) for w, urteil in schritte))), K, b)
                    self.assertEqual(hoechste, soll)
                    self.assertIsInstance(hoechste, type(soll))

    def test_hoechste_leistung_nur_mit_leistung(self):
        for b in OHNE_LEISTUNG:
            self.assertIsNone(TE.hoechste_leistung(folge(lauf(erg(b, TE.FOLGT, 500))), K, b), b)

    def test_hoechste_leistung_und_die_fassung(self):
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), erg(TE.NETZLADEN, TE.FOLGT, 1500)))
        self.assertEqual(TE.hoechste_leistung(andere_fassung(d, "befehle", TE.NETZLADEN, 1500), K, TE.NETZLADEN), 500)
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 500), erg(TE.NETZLADEN, TE.FOLGT, 1500)))
        self.assertEqual(TE.hoechste_leistung(andere_fassung(d, "befehle", TE.NETZLADEN, 500), K, TE.NETZLADEN), 1500)

    def test_rueckfall(self):
        d = folge(rueck(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185), rueck(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK, 300),
                  rueck(TE.ENTLADEN_SPERREN, TE.NICHT_GEMESSEN))
        self.assertEqual([TE.rueckfall(d, K, b) for b in (TE.NETZLADEN, TE.ENTLADEN, TE.ENTLADEN_SPERREN, TE.LADEN_SPERREN)],
                         [185, None, None, None])
        # „nicht gemessen“ ist etwas anderes als „fällt nicht zurück“ und als „nie versucht“
        self.assertEqual([TE.rueckfall_urteil(d, K, b) for b in (TE.NETZLADEN, TE.ENTLADEN, TE.ENTLADEN_SPERREN,
                                                                 TE.LADEN_SPERREN)],
                         [TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK, TE.NICHT_GEMESSEN, None])
        for um in (1, -1):
            alt = andere_fassung(d, "rueckfall", TE.NETZLADEN, um=um)
            self.assertIsNone(TE.rueckfall(alt, K, TE.NETZLADEN))
            self.assertIsNone(TE.rueckfall_urteil(alt, K, TE.NETZLADEN))

    def test_befund(self):
        d = folge(bef("A1", "bleibt"), bef("A2", "nicht_pruefbar"))
        self.assertEqual([TE.befund(d, K, n) for n in ("A1", "A2", "A3", "T1")], ["bleibt", None, None, None])
        self.assertIsNone(TE.befund(andere_fassung(d, "befunde", "A1"), K, "A1"))


    def test_laengste_zeit(self):
        d = folge(rueck(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185), rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 0),
                  bef("A1", "nach_wartezeit_weg", 183), bef("A3", "regelt_selbst", 187), bef("A3", "haelt"))
        for namen, soll in (((TE.NETZLADEN,), 185), ((TE.ENTLADEN,), 0), ((TE.NETZLADEN, TE.ENTLADEN), 185), (("A1",), 183),
                            ((*TE.MIT_LEISTUNG, "A1", "A3"), 187), (("A2", TE.LADEN_SPERREN), None), ((), None)):
            self.assertEqual(TE.laengste_zeit(d, "kostal", namen), soll, namen)
        for um in (1, -1):
            self.assertEqual(TE.laengste_zeit(andere_fassung(d, "befunde", "A3", um=um), "kostal", ("A1", "A3")), 183)
        for daten, h in ((d, "sma"), (d, "x"), ({}, "kostal"), (None, "kostal"), ({"kostal": "kaputt"}, "kostal")):
            self.assertIsNone(TE.laengste_zeit(daten, h, TE.BEFEHLE))

    def test_kuerzeste_zeit(self):
        """Nur die letzte Messung je Befehl, nur aus Rückfällen: Ab da regelt das Gerät vielleicht schon selbst."""
        d = folge(rueck(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185), rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 170),
                  rueck(TE.LADEN_SPERREN, TE.FAELLT_NICHT_ZURUECK, 90), bef("A1", "nach_wartezeit_weg", 100))
        for namen, soll in (((TE.NETZLADEN,), 185), (TE.MIT_LEISTUNG, 170), ((TE.LADEN_SPERREN,), None), (("A1",), None),
                            ((*TE.BEFEHLE, "A1"), 170), ((), None)):
            self.assertEqual(TE.kuerzeste_zeit(d, "kostal", namen), soll, namen)
        self.assertEqual(TE.kuerzeste_zeit(andere_fassung(d, "rueckfall", TE.ENTLADEN), "kostal", TE.BEFEHLE), 185)
        d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 200), alt=d)
        self.assertEqual(TE.kuerzeste_zeit(d, "kostal", (TE.ENTLADEN,)), 200)
        for daten, h in ((d, "sma"), (d, "x"), ({}, "kostal"), (None, "kostal"), ({"kostal": "kaputt"}, "kostal")):
            self.assertIsNone(TE.kuerzeste_zeit(daten, h, TE.BEFEHLE))

    def test_befund_zeit(self):
        d = folge(bef("A1", "sofort_weg", 12), bef("A2", "nicht_pruefbar", 30), bef("A3", "faellt_zurueck"),
                  bef("A4", "x", 0))
        self.assertEqual([TE.befund_zeit(d, K, n) for n in ("A1", "A2", "A3", "A4", "T1")], [12, None, None, 0, None])
        self.assertIsNone(TE.befund_zeit(andere_fassung(d, "befunde", "A1"), K, "A1"))
        for r in (anders("firmware"), ohne("anlage"), S):
            self.assertIsNone(TE.befund_zeit(d, r, "A1"))
        for kaputt in (None, [], {"kostal": 5}, {"kostal": {"befunde": {"A1": 5}}}):
            self.assertIsNone(TE.befund_zeit(kaputt, K, "A1"))

    def test_datum(self):
        d = folge(lauf(erg(TE.ENTLADEN, TE.FOLGT, 500)))
        d = folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 185), bef("A3", "regelt_selbst"), alt=d, jetzt=SPAETER)
        self.assertEqual([TE.datum(d, K, n) for n in (TE.ENTLADEN, "A3", "A1", TE.NETZLADEN, "T1", "x")],
                         [DATUM_SPAETER, DATUM_SPAETER, None, None, None, None])
        for r in (anders("firmware"), ohne("anlage"), S):
            self.assertIsNone(TE.datum(d, r, "A3"))
        self.assertIsNone(TE.datum(andere_fassung(d, "befunde", "A3"), K, "A3"))
        self.assertIsNone(TE.datum(andere_fassung(d, "rueckfall", TE.ENTLADEN), K, TE.ENTLADEN))
        self.assertIsNone(TE.datum(None, K, "A3"))


class Uebersicht(unittest.TestCase):
    def setUp(self):
        self.d = folge(
            lauf(erg(TE.FREI_ENTLADEN, TE.NICHT_PRUEFBAR, grund="akku_stand"), erg(TE.NETZLADEN, TE.FOLGT, 10000),
                 erg(TE.NETZLADEN, TE.FOLGT, 1500), erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=-498.0),
                 erg(TE.LADEN_SPERREN, TE.FOLGT)),
            lauf(teil=2, rueckfaelle=(TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185),
                                      TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_ZURUECK, 190)),
                 befunde=(TE.Befund("A4", "vier"), TE.Befund("A1", "eins", 7))))
        self.zeilen = TE.uebersicht(self.d, "kostal")

    def test_reihenfolge(self):
        self.assertEqual([(z["befehl"], z["befohlen_w"]) for z in self.zeilen if z.get("urteil")],
                         sorted([(TE.NETZLADEN, 500), (TE.NETZLADEN, 1500), (TE.NETZLADEN, 10000), (TE.LADEN_SPERREN, 0),
                                 (TE.FREI_ENTLADEN, 0)], key=lambda z: (TE.BEFEHLE.index(z[0]), z[1])))
        self.assertEqual(["befund" in z for z in self.zeilen], [False] * 6 + [True] * 2)  # Befunde zuletzt
        self.assertEqual([z["befund"] for z in self.zeilen[6:]], ["A1", "A4"])
        reihe = [TE.BEFEHLE.index(z["befehl"]) for z in self.zeilen[:6]]
        self.assertEqual(reihe, sorted(reihe))

    def test_zeile_eines_befehls(self):
        erste = [z for z in self.zeilen if z.get("befehl") == TE.NETZLADEN][0]
        self.assertEqual(erste, {"befehl": TE.NETZLADEN, "befohlen_w": 500, "urteil": TE.FOLGT, "grund": None,
                                 "gemessen_w": -498.0, "datum": DATUM, "teil": 1, "gilt": True,
                                 "rueckfall": TE.FAELLT_ZURUECK, "rueckfall_s": 185, "rueckfall_gilt": True})
        sperre = [z for z in self.zeilen if z.get("befehl") == TE.LADEN_SPERREN]
        self.assertEqual(sperre, [{"befehl": TE.LADEN_SPERREN, "befohlen_w": 0, "urteil": TE.FOLGT, "grund": None,
                                   "gemessen_w": None, "datum": DATUM, "teil": 1, "gilt": True, "rueckfall": None,
                                   "rueckfall_s": None, "rueckfall_gilt": None}])

    def test_rueckfall_nur_am_ersten_eintrag(self):
        self.assertEqual([(z["rueckfall"], z["rueckfall_s"]) for z in self.zeilen if z.get("befehl") == TE.NETZLADEN],
                         [(TE.FAELLT_ZURUECK, 185), (None, None), (None, None)])

    def test_rueckfall_ohne_eintrag_ist_eine_zeile(self):
        zeilen = [z for z in self.zeilen if z.get("befehl") == TE.ENTLADEN]
        self.assertEqual([(z["urteil"], z["rueckfall"], z["rueckfall_s"]) for z in zeilen], [(None, TE.FAELLT_ZURUECK, 190)])
        self.assertEqual(set(zeilen[0]), set(self.zeilen[0]))  # jede Zeile eines Befehls hat dieselben Felder

    def test_rueckfall_und_eintrag_haben_je_ihre_fassung(self):
        for eintrag_um, rueckfall_um in ((0, 0), (1, 0), (0, 1), (-1, -1)):
            d = andere_fassung(self.d, "befehle", TE.NETZLADEN, 500, um=eintrag_um)
            d = andere_fassung(d, "rueckfall", TE.NETZLADEN, um=rueckfall_um)
            z = next(z for z in TE.uebersicht(d, "kostal") if z.get("befehl") == TE.NETZLADEN)
            self.assertEqual((z["gilt"], z["rueckfall"], z["rueckfall_gilt"]),
                             (not eintrag_um, TE.FAELLT_ZURUECK, not rueckfall_um))

    def test_zeile_eines_befunds(self):
        self.assertEqual(self.zeilen[6],
                         {"befund": "A1", "code": "eins", "zeit_s": 7, "datum": DATUM, "teil": 2, "gilt": True})

    def test_gilt_nur_mit_heutiger_fassung(self):
        d = andere_fassung(andere_fassung(self.d, "befehle", TE.NETZLADEN, 1500), "befunde", "A4", um=-1)
        self.assertEqual([z["gilt"] for z in TE.uebersicht(d, "kostal") if z.get("befehl") == TE.NETZLADEN],
                         [True, False, True])
        self.assertEqual([z["gilt"] for z in TE.uebersicht(d, "kostal") if "befund" in z], [True, False])
        for um, soll in ((0, True), (1, False)):  # Zeile nur mit Rückfall: Es zählt dessen Fassung
            d = andere_fassung(self.d, "rueckfall", TE.ENTLADEN, um=um)
            self.assertEqual([z["gilt"] for z in TE.uebersicht(d, "kostal") if z.get("befehl") == TE.ENTLADEN], [soll])

    def test_je_hersteller(self):
        self.assertEqual(TE.uebersicht(self.d, "sma"), [])
        self.assertEqual(TE.uebersicht({}, "kostal"), [])
        self.assertEqual([z.get("befehl", z.get("befund")) for z in TE.uebersicht(beide(), "sma")][-1], "T1")


class Abbruch(unittest.TestCase):
    def test_folgt_nicht(self):
        for ausnahme in (None, 1, 4, 5, 6):  # die Ausnahme zählt nur bei „schreiben_abgelehnt“
            self.assertEqual(TE.abbruch_urteil("leistung_zu_hoch", ausnahme), TE.FOLGT_NICHT)
            self.assertEqual(TE.abbruch_urteil("zurueckgelesen", ausnahme), TE.FOLGT_NICHT)

    def test_schreiben_abgelehnt(self):
        for ausnahme, soll in ((None, TE.FOLGT_NICHT), (1, TE.FOLGT_NICHT), (2, TE.FOLGT_NICHT), (3, TE.FOLGT_NICHT),
                               (4, TE.FOLGT_NICHT), (5, TE.NICHT_PRUEFBAR), (6, TE.NICHT_PRUEFBAR), (7, TE.FOLGT_NICHT)):
            self.assertEqual(TE.abbruch_urteil("schreiben_abgelehnt", ausnahme), soll, ausnahme)

    def test_alles_andere(self):
        for grund in ("knopf", "zuruecksetzen", "neuladen", "lesefehler", "ladestand", "aktiv", "fehler", "gibt_es_nicht",
                      ""):
            for ausnahme in (None, 4, 5):
                self.assertEqual(TE.abbruch_urteil(grund, ausnahme), TE.NICHT_PRUEFBAR, grund)


class Richtung(unittest.TestCase):
    """Ein Schritt, der beide Richtungen setzt, zählt nur in der, in die der Akku lief (− lädt, + entlädt)."""

    @staticmethod
    def rufe(urteil, gemessen, davor, grund=None, befehle=(TE.LADEGRENZE, TE.ENTLADEGRENZE)):
        return [(e.befehl, e.urteil, e.grund) for e in TE.richtung(*befehle, urteil, grund, gemessen, davor)]

    def test_richtung_aus_der_leistung_davor(self):
        for befehle in ((TE.LADEGRENZE, TE.ENTLADEGRENZE), (TE.FREI_LADEN, TE.FREI_ENTLADEN)):
            for urteil in (TE.FOLGT, TE.FOLGT_NICHT):
                for davor, gemessen, soll in ((-900.0, -480.0, befehle[0]), (900.0, 480.0, befehle[1]),
                                              (-100.0, -480.0, befehle[0]), (100.0, 480.0, befehle[1])):
                    e = TE.richtung(*befehle, urteil, "g", gemessen, davor)
                    self.assertEqual([(x.befehl, x.urteil, x.grund, x.gemessen_w) for x in e],
                                     [(soll, urteil, "g", gemessen)])

    def test_davor_zu_klein_ist_nichts(self):
        for davor in (0.0, 99.9, -99.9):
            for urteil in (TE.FOLGT, TE.FOLGT_NICHT, TE.NICHT_PRUEFBAR, TE.UEBERSPRUNGEN):
                for gemessen in (None, 0.0, 99.9, -99.9, 480.0, -480.0):
                    if urteil != TE.FOLGT_NICHT or gemessen in (None, 0.0, 99.9, -99.9):
                        self.assertEqual(self.rufe(urteil, gemessen, davor), [], (davor, urteil, gemessen))
                    self.assertEqual(self.rufe(urteil, gemessen, davor, befehle=(TE.FREI_LADEN, TE.FREI_ENTLADEN)), [])

    def test_davor_unbekannt_zaehlt_die_messung(self):
        for urteil in (TE.FOLGT, TE.FOLGT_NICHT):
            for gemessen, soll in ((-560.0, TE.LADEGRENZE), (444.0, TE.ENTLADEGRENZE), (-100.0, TE.LADEGRENZE),
                                   (100.0, TE.ENTLADEGRENZE)):
                self.assertEqual(self.rufe(urteil, gemessen, None), [(soll, urteil, None)], gemessen)
            for gemessen in (99.9, -99.9, 0.0, None):
                self.assertEqual(self.rufe(urteil, gemessen, None), [], gemessen)

    def test_nicht_pruefbar_nur_mit_fester_richtung(self):
        for urteil in OFFENE_URTEILE:
            self.assertEqual(self.rufe(urteil, None, None, "g"), [])
            self.assertEqual(self.rufe(urteil, -480.0, None, "g"), [])  # die Messung allein reicht hier nicht
            self.assertEqual(self.rufe(urteil, None, -100.0, "g"), [(TE.LADEGRENZE, urteil, "g")])
            self.assertEqual(self.rufe(urteil, None, 100.0, "g"), [(TE.ENTLADEGRENZE, urteil, "g")])
            # auch wenn er danach andersherum lief: Das eigene Urteil und sein Grund bleiben
            self.assertEqual(self.rufe(urteil, 480.0, -900.0, "g"), [(TE.LADEGRENZE, urteil, "g")])

    def test_akku_lief_andersherum(self):
        for davor, gemessen in ((-900.0, 480.0), (900.0, -480.0), (-900.0, 100.0), (900.0, -100.0)):
            soll, soll_frei = ((TE.LADEGRENZE, TE.FREI_LADEN) if davor < 0 else (TE.ENTLADEGRENZE, TE.FREI_ENTLADEN))
            self.assertEqual(self.rufe(TE.FOLGT, gemessen, davor, "g"), [(soll, TE.NICHT_PRUEFBAR, "andere_richtung")])
            for urteil in (TE.FOLGT, TE.FOLGT_NICHT):
                self.assertEqual(self.rufe(urteil, gemessen, davor, "g", (TE.FREI_LADEN, TE.FREI_ENTLADEN)),
                                 [(soll_frei, TE.NICHT_PRUEFBAR, "andere_richtung")])

    def test_gebrochene_grenze_zaehlt_immer(self):
        """Wer die Grenze überfährt, widerlegt sie, auch wenn der Akku davor stand oder andersherum lief."""
        for gemessen, gebrochen, andere in ((3000.0, TE.ENTLADEGRENZE, TE.LADEGRENZE),
                                            (-3000.0, TE.LADEGRENZE, TE.ENTLADEGRENZE),
                                            (100.0, TE.ENTLADEGRENZE, TE.LADEGRENZE)):
            for davor in (0.0, 99.9, None):
                self.assertEqual(self.rufe(TE.FOLGT_NICHT, gemessen, davor, "g"), [(gebrochen, TE.FOLGT_NICHT, "g")])
            davor = -2000.0 if gemessen > 0 else 2000.0
            e = TE.richtung(TE.LADEGRENZE, TE.ENTLADEGRENZE, TE.FOLGT_NICHT, "g", gemessen, davor)
            self.assertEqual([(x.befehl, x.urteil, x.grund, x.gemessen_w) for x in e],
                             [(gebrochen, TE.FOLGT_NICHT, "g", gemessen),
                              (andere, TE.NICHT_PRUEFBAR, "andere_richtung", gemessen)])
        d = folge(lauf(erg(TE.ENTLADEGRENZE, TE.FOLGT)),
                  lauf(*TE.richtung(TE.LADEGRENZE, TE.ENTLADEGRENZE, TE.FOLGT_NICHT, None, 3000.0, -2000.0)))
        self.assertFalse(TE.belegt(d, K, TE.ENTLADEGRENZE))

    def test_abgelehnt_gilt_fuer_beide_richtungen(self):
        """Das Gerät nimmt den Schritt nicht an: Kein früheres „folgt“ überlebt, egal, was der Akku gerade tat."""
        for befehle in ((TE.LADEGRENZE, TE.ENTLADEGRENZE), (TE.FREI_LADEN, TE.FREI_ENTLADEN)):
            for grund in ("schreiben_abgelehnt", "zurueckgelesen"):
                for davor in (None, 30.0, -2000.0, 2000.0):
                    for gemessen in (None, 480.0):
                        e = TE.richtung(*befehle, TE.abbruch_urteil(grund, 3), grund, gemessen, davor)
                        self.assertEqual([(x.befehl, x.urteil, x.grund, x.gemessen_w) for x in e],
                                         [(b, TE.FOLGT_NICHT, grund, gemessen) for b in befehle])
            # „beschäftigt“ sagt dagegen nichts über den Befehl
            urteil = TE.abbruch_urteil("schreiben_abgelehnt", 6)
            self.assertEqual(self.rufe(urteil, None, None, "schreiben_abgelehnt", befehle), [])

    def test_kleine_messung_kehrt_die_richtung_nicht_um(self):
        self.assertEqual(self.rufe(TE.FOLGT_NICHT, 99.9, -900.0, "g"), [(TE.LADEGRENZE, TE.FOLGT_NICHT, "g")])
        self.assertEqual(self.rufe(TE.FOLGT, -99.9, 900.0), [(TE.ENTLADEGRENZE, TE.FOLGT, None)])
        self.assertEqual(self.rufe(TE.FOLGT, None, 900.0), [(TE.ENTLADEGRENZE, TE.FOLGT, None)])


class RahmenAusProbe(unittest.TestCase):
    KOSTAL = {"zustand": "bestanden", "modell": "Modell K", "firmware": "Text", "werte": {"mc": "01.50", "ioc": "01.40"}}
    SMA = {"zustand": "bestanden", "modell": "Modell S", "firmware": "4.8.39.R", "werte": {"geraetetyp": 19999,
                                                                                      "firmware": "0x04082704"}}

    def test_kostal(self):
        self.assertEqual(TE.rahmen_kostal(self.KOSTAL, " 01.30 ", 1234), dataclasses.replace(K, ui="1.30"))

    def test_kostal_ui_einheitlich(self):
        for ui, soll in (("01.30", "1.30"), ("1.30", "1.30"), ("V01.30", "1.30"), ("01.30.00", "1.30"),
                         ("UI: 01.30.12092", "1.30.12092"), ("02.10", "2.10"), ("0", "0"), ("00.00", "0"), ("neu", None),
                         ("²", None)):
            self.assertEqual(TE.rahmen_kostal(self.KOSTAL, ui, 1234).ui, soll, ui)

    def test_kostal_firmware_nur_mit_beiden(self):
        for werte in ({"mc": "01.50"}, {"ioc": "01.40"}, {"mc": "01.50", "ioc": None}, {}):
            r = TE.rahmen_kostal(dict(self.KOSTAL, werte=werte), "01.30", 1234)
            self.assertEqual((r.modell, r.firmware, tuple(r.fehlt())), ("Modell K", None, ("firmware",)), werte)

    def test_kostal_ui_leer(self):
        for ui in (None, "", "   "):
            r = TE.rahmen_kostal(self.KOSTAL, ui, 1234)
            self.assertIsNone(r.ui)
            self.assertEqual(tuple(r.fehlt()), ("ui",))

    def test_kostal_probe_nicht_bestanden(self):
        for probe in (None, {}, dict(self.KOSTAL, zustand="nicht_bestanden"), dict(self.KOSTAL, zustand="keine_verbindung")):
            r = TE.rahmen_kostal(probe, "01.30", 1234)
            self.assertEqual((r.hersteller, r.modell, r.firmware, r.ui, r.anlage), ("kostal", None, None, "1.30", 1234))

    def test_kostal_ohne_modell_und_anlage(self):
        r = TE.rahmen_kostal({"zustand": "bestanden", "werte": self.KOSTAL["werte"]}, "01.30", None)
        self.assertEqual(tuple(r.fehlt()), ("modell", "anlage"))

    def test_sma(self):
        self.assertEqual(TE.rahmen_sma(self.SMA, 5678), dataclasses.replace(S, modell="Typ 19999"))  # beides roh

    def test_sma_typ_wird_spaeter_bekannt(self):
        """Nimmt 2.0 einen neuen Gerätetyp in seine Liste auf, bleiben die Ergebnisse dieses Geräts."""
        ohne_modell = {k: v for k, v in self.SMA.items() if k != "modell"}
        self.assertEqual(TE.rahmen_sma(ohne_modell, 5678), TE.rahmen_sma(self.SMA, 5678))

    def test_sma_ohne_typ(self):
        ohne_typ = dict(self.SMA, werte={"firmware": "0x04082704"})
        self.assertEqual(TE.rahmen_sma(ohne_typ, 5678), S)
        r = TE.rahmen_sma({k: v for k, v in ohne_typ.items() if k != "modell"}, 5678)
        self.assertEqual(tuple(r.fehlt()), ("modell",))

    def test_sma_ohne_firmware(self):
        r = TE.rahmen_sma(dict(self.SMA, werte={"geraetetyp": 19999}), 5678)  # der lesbare Text springt nicht ein
        self.assertEqual(tuple(r.fehlt()), ("firmware",))

    def test_sma_probe_nicht_bestanden(self):
        for probe in (None, {}, dict(self.SMA, zustand="nicht_bestanden"), dict(self.SMA, zustand="keine_verbindung")):
            r = TE.rahmen_sma(probe, 5678)
            self.assertTrue(r is None or (r.modell, r.firmware) == (None, None), probe)

    def test_kaputte_probe_wirft_nicht(self):
        for werte in (None, [], "x", 5):
            TE.rahmen_kostal(dict(self.KOSTAL, werte=werte), "01.30", 1234)
            TE.rahmen_sma(dict(self.SMA, werte=werte), 5678)


class Sauber(unittest.TestCase):
    def mit(self, *pfad, wert):
        """Kopie von VOLL, an dieser Stelle ``wert``."""
        d = copy.deepcopy(VOLL)
        k = d["kostal"]
        for p in pfad[:-1]:
            k = k[p]
        k[pfad[-1]] = wert
        return d

    def test_gutes_bleibt_wie_es_ist(self):
        for d in ({}, VOLL, beide(), folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT))),
                  folge(rueck(TE.ENTLADEN, TE.FAELLT_ZURUECK, 1)),
                  folge(bef("A1", "x")), folge(lauf(offen=(1.0, 2.0)))):
            self.assertEqual(TE.sauber(json.loads(json.dumps(d))), d)

    def test_alles_andere_als_ein_dict(self):
        for roh in (None, 5, 1.5, True, "kostal", [], [VOLL], ("kostal",)):
            self.assertEqual(TE.sauber(roh), {}, repr(roh))

    def test_unbekanntes_faellt_weg(self):
        eintr = VOLL["kostal"]["befehle"]["laden_sperren"]["0"]
        self.assertEqual(TE.sauber(dict(copy.deepcopy(VOLL), fronius=VOLL["kostal"])), VOLL)
        self.assertEqual(TE.sauber(self.mit("fremd", wert=1)), VOLL)
        self.assertEqual(TE.sauber(self.mit("befehle", "grenzen", wert={"0": eintr})), VOLL)
        self.assertEqual(TE.sauber(self.mit("rueckfall", "grenzen", wert=VOLL["kostal"]["rueckfall"]["entladen"])), VOLL)
        for name in ("T1", "A5"):
            self.assertEqual(TE.sauber(self.mit("befunde", name, wert=VOLL["kostal"]["befunde"]["A1"])), VOLL)
        sma = beide()
        sma["sma"]["offen"] = copy.deepcopy(VOLL["kostal"]["offen"])  # die Grenzen ohne Befehl gibt es nur bei Kostal
        self.assertEqual(TE.sauber(sma), beide())
        for pfad in (("befehle", "netzladen", "500"), ("rueckfall", "entladen"), ("befunde", "A1")):  # Schlüssel im Eintrag
            self.assertEqual(TE.sauber(self.mit(*pfad, "fremd", wert=1)), VOLL, pfad)

    def test_falscher_typ_im_eintrag(self):
        nan, inf = float("nan"), float("inf")
        for feld, werte in (("urteil", (None, 5, [], {}, "unsinn", "faellt_zurueck")), ("datum", (None, 5, [], {})),
                            ("fassung", (None, "1", 1.5, [], True)), ("teil", (None, "1", 1.5, [], True)),
                            ("gemessen_w", ("500", [], {}, True, nan, inf, -inf)), ("grund", (5, [], {}))):
            for wert in werte:
                with self.subTest(feld=feld, wert=wert):
                    d = TE.sauber(self.mit("befehle", "netzladen", "500", feld, wert=wert))
                    self.assertIsNone(eintrag(d, TE.NETZLADEN, 500))
                    self.assertEqual(eintrag(d, TE.NETZLADEN, 1500), VOLL["kostal"]["befehle"]["netzladen"]["1500"])
                    self.assertEqual({k: v for k, v in d["kostal"].items() if k != "befehle"},
                                     {k: v for k, v in VOLL["kostal"].items() if k != "befehle"})
        for wert in (None, 5, "folgt", []):
            d = TE.sauber(self.mit("befehle", "netzladen", "500", wert=wert))
            self.assertEqual(set(urteile(d, TE.NETZLADEN)), {1500}, wert)

    def test_leistung_als_schluessel(self):
        gut = VOLL["kostal"]["befehle"]["netzladen"]["500"]
        for schluessel in ("0", "-500", "abc", "", "nan", "inf", "²", "500 W", "500\n", "0500"):
            d = TE.sauber(self.mit("befehle", "netzladen", schluessel, wert=gut))
            self.assertEqual(d, VOLL, repr(schluessel))
        for schluessel in ("500", "-1", "abc", ""):
            d = TE.sauber(self.mit("befehle", "laden_sperren", schluessel, wert=gut))
            self.assertEqual(d, VOLL, repr(schluessel))

    def test_falscher_typ_in_rueckfall_und_befund(self):
        for feld, werte in (("urteil", (None, 5, [], "folgt")), ("datum", (None, 5)), ("zeit_s", ("185", [], float("nan"))),
                            ("zeit_max_s", ("185", [], -1, 1.5)),
                            ("fassung", (None, "1", 1.5)), ("teil", (None, "2", 1.5))):
            for wert in werte:
                d = TE.sauber(self.mit("rueckfall", "entladen", feld, wert=wert))
                self.assertIsNone(zweig(d, "rueckfall", "entladen"), (feld, wert))
                self.assertEqual(d["kostal"]["befehle"], VOLL["kostal"]["befehle"])
        for feld, werte in (("code", (None, 5, [])), ("datum", (None, 5)), ("zeit_s", ("7", [], float("inf"))),
                            ("zeit_max_s", ("7", [], -1, 1.5)),
                            ("fassung", (None, "1", 1.5)), ("teil", (None, "2", 1.5))):
            for wert in werte:
                d = TE.sauber(self.mit("befunde", "A1", feld, wert=wert))
                self.assertIsNone(zweig(d, "befunde", "A1"), (feld, wert))
                self.assertEqual(d["kostal"]["befehle"], VOLL["kostal"]["befehle"])

    def test_falscher_typ_in_offen(self):
        for feld, werte in (("laden_w", (None, "6900", [], float("nan"), float("inf"))),
                            ("entladen_w", (None, "6900", float("nan"))),
                            ("datum", (None, 5))):
            for wert in werte:
                d = TE.sauber(self.mit("offen", feld, wert=wert))
                self.assertIsNone(TE.offen(d, K), (feld, wert))
                self.assertEqual(d["kostal"]["befehle"], VOLL["kostal"]["befehle"])

    def test_bereich_ist_kein_dict(self):
        for bereich in ("befehle", "rueckfall", "befunde", "offen"):
            for wert in (None, 5, "x", []):
                d = TE.sauber(self.mit(bereich, wert=wert))
                self.assertTrue(TE.passt(d, K), (bereich, wert))
                andere = [b for b in ("befehle", "rueckfall", "befunde", "offen") if b != bereich]
                self.assertEqual([d["kostal"][b] for b in andere], [VOLL["kostal"][b] for b in andere])

    def test_ohne_vollstaendigen_rahmen_faellt_der_hersteller_weg(self):
        d = beide()
        for h, bleibt, teile in (("kostal", "sma", ("modell", "firmware", "ui", "anlage")),
                                 ("sma", "kostal", ("modell", "firmware", "anlage"))):
            for teil in teile:
                kaputt = copy.deepcopy(d)
                kaputt[h]["rahmen"][teil] = None
                self.assertEqual(TE.sauber(kaputt), {bleibt: d[bleibt]}, (h, teil))
                del kaputt[h]["rahmen"][teil]
                self.assertEqual(TE.sauber(kaputt), {bleibt: d[bleibt]}, (h, teil))
        for anlage in ("1234", 1.5, True, []):
            self.assertEqual(TE.sauber(self.mit("rahmen", "anlage", wert=anlage)), {}, repr(anlage))
        self.assertEqual(TE.sauber(self.mit("rahmen", "ui", wert="  ")), {})
        for rahmen in (None, 5, [], {}):
            self.assertEqual(TE.sauber(self.mit("rahmen", wert=rahmen)), {}, repr(rahmen))
        for h in (None, 5, [], {}):
            self.assertEqual(TE.sauber({"kostal": h, "sma": d["sma"]}), {"sma": d["sma"]}, repr(h))


class NichtsAnOrtUndStelle(unittest.TestCase):
    def test_eingabe_bleibt_und_das_ergebnis_haengt_nicht_daran(self):
        viel = lauf(erg(TE.NETZLADEN, TE.FOLGT_NICHT, 100), erg(TE.LADEN_SPERREN, TE.FOLGT_NICHT), offen=(1.0, 2.0),
                    rueckfaelle=(TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK),), befunde=(TE.Befund("A1", "neu"),))
        for name, aufruf in (
                ("uebernehmen", lambda d: TE.uebernehmen(d, K, viel, SPAETER)),
                ("uebernehmen anderer Rahmen", lambda d: TE.uebernehmen(d, anders("anlage"), viel, SPAETER)),
                ("uebernehmen unvollständig", lambda d: TE.uebernehmen(d, ohne("ui"), viel, SPAETER)),
                ("uebernehmen leer", lambda d: TE.uebernehmen(d, K, lauf(), SPAETER)),
                ("ausmustern", lambda d: TE.ausmustern(d, anders("ui"))[0]),
                ("ausmustern gleich", lambda d: TE.ausmustern(d, K)[0]),
                ("ausmustern unvollständig", lambda d: TE.ausmustern(d, ohne("ui"))[0]),
                ("sauber", TE.sauber)):
            with self.subTest(name):
                d = beide()
                neu = aufruf(d)
                self.assertEqual(d, beide())
                self.assertIsNot(neu, d)
                zerstoeren(neu)
                self.assertEqual(d, beide())

    def test_lesen_aendert_nichts(self):
        d = beide()
        alles_lesen(d)
        self.assertEqual(d, beide())


def alles_lesen(d):
    for r in (K, S, anders("anlage"), ohne("ui")):
        TE.passt(d, r)
        TE.offen(d, r)
        for b in TE.BEFEHLE + ("grenzen",):
            TE.belegt(d, r, b)
            TE.hoechste_leistung(d, r, b)
            TE.rueckfall(d, r, b)
            TE.rueckfall_urteil(d, r, b)
            TE.datum(d, r, b)
        for n in ("A1", "A2", "T1", "A9"):
            TE.befund(d, r, n)
            TE.datum(d, r, n)
    for h in ("kostal", "sma", "fronius"):
        TE.uebersicht(d, h)
        TE.laengste_zeit(d, h, (*TE.BEFEHLE, "A1", "A9", "T1"))
        TE.kuerzeste_zeit(d, h, (*TE.BEFEHLE, "A1"))


class Zufall(unittest.TestCase):
    """Kaputte Daten: Wirft nie, und was ``sauber`` durchlässt, ist sauber."""

    MUELL = (None, True, False, 0, -1, 5, 1.5, float("nan"), float("inf"), 10 ** 400, "", "x", "²", "500", "folgt",
             "nicht_pruefbar", [], {}, [1, None], {"x": 1}, {"500": None}, {"0": {"urteil": []}})
    NAMEN = ("x", "", "0", "500", "-5", "²", "1" * 5000, "netzladen", "A1", "T1", "urteil", "fassung", "sma", "kostal",
             "offen")

    def kaputt(self, rng, d):
        d = copy.deepcopy(d)
        for _ in range(rng.randint(1, 4)):
            stelle, tiefe = d, rng.randint(0, 5)
            while tiefe and any(isinstance(v, dict) and v for v in stelle.values()):
                stelle = rng.choice([v for v in stelle.values() if isinstance(v, dict) and v])
                tiefe -= 1
            if not stelle:
                continue
            name = rng.choice(sorted(stelle))
            art = rng.randrange(4)
            if art == 0:
                del stelle[name]
            elif art == 1:
                stelle[rng.choice(self.NAMEN)] = copy.deepcopy(stelle[name])
            elif art == 2:
                stelle[rng.choice(self.NAMEN)] = copy.deepcopy(rng.choice(self.MUELL))
            else:
                stelle[name] = copy.deepcopy(rng.choice(self.MUELL))
        return d

    def test_wirft_nie(self):
        rng = random.Random(5)
        gut = dict(copy.deepcopy(VOLL), sma=beide()["sma"])
        viel = lauf(erg(TE.NETZLADEN, TE.FOLGT, 1000), erg(TE.NETZLADEN, TE.FOLGT_NICHT, 700),
                    erg(TE.LADEN_SPERREN, TE.NICHT_PRUEFBAR), erg(TE.ENTLADEN, TE.NICHT_PRUEFBAR, 1000),
                    rueckfaelle=(TE.Rueckfall(TE.ENTLADEN, TE.NICHT_GEMESSEN),),
                    befunde=(TE.Befund("A1", "nicht_pruefbar"), TE.Befund("T1", "nicht_pruefbar")), offen=(1.0, 2.0))
        for runde in range(500):
            roh = self.kaputt(rng, gut)
            try:
                rein = TE.sauber(roh)
                json.dumps(rein, allow_nan=False)
                for d in (roh, rein):
                    alles_lesen(d)
                    for r in (K, S, anders("firmware"), ohne("anlage")):
                        TE.uebernehmen(d, r, viel, JETZT)
                        TE.ausmustern(d, r)
            except Exception as err:  # noqa: BLE001 – jede Ausnahme ist hier der Fehler
                raise AssertionError(f"Runde {runde}: {err!r}\n{repr(roh)[:3000]}") from err
            self.assertEqual(TE.sauber(rein), rein, runde)
            self.assertLessEqual(set(rein), {"kostal", "sma"})

    def test_nur_zahlen_die_in_die_datei_passen(self):
        """Home Assistant schreibt ganze Zahlen nur bis 64 Bit. Eine größere machte die ganze Datei unschreibbar."""
        grenze = 2 ** 63
        self.assertFalse(dataclasses.replace(K, anlage=grenze).vollstaendig)
        self.assertTrue(dataclasses.replace(K, anlage=grenze - 1).vollstaendig)
        for zeit in (1e300, float(2 ** 63), 2 ** 64):
            d = folge(lauf(rueckfaelle=(TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, zeit),),
                           befunde=(TE.Befund("A1", "x", zeit),)))
            self.assertIsNone(TE.rueckfall(d, K, TE.NETZLADEN))
            self.assertIsNone(d["kostal"]["befunde"]["A1"]["zeit_s"])
        d = folge(lauf(erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=-(2 ** 70))))
        self.assertTrue(TE.belegt(d, K, TE.NETZLADEN))
        self.assertIsNone(d["kostal"]["befehle"]["netzladen"]["500"]["gemessen_w"])
        self.assertEqual(TE.uebernehmen({}, K, lauf(erg(TE.NETZLADEN, TE.FOLGT, 500), teil=2 ** 64), JETZT), {})

    def test_riesige_zahl_wirft_nicht(self):
        riesig = 10 ** 400  # in JSON erlaubt, passt aber in keine Kommazahl
        for pfad in (("rahmen", "anlage"), ("befehle", "netzladen", "500", "gemessen_w"), ("offen", "laden_w"),
                     ("befehle", "netzladen", "500", "fassung"), ("rueckfall", "entladen", "zeit_s"),
                     ("befunde", "A1", "zeit_s"), ("befunde", "A1", "zeit_max_s")):
            d = copy.deepcopy(VOLL)
            k = d["kostal"]
            for p in pfad[:-1]:
                k = k[p]
            k[pfad[-1]] = riesig
            with self.subTest(pfad):
                for daten in (d, TE.sauber(d)):
                    alles_lesen(daten)
                    TE.uebernehmen(daten, K, lauf(erg(TE.NETZLADEN, TE.NICHT_PRUEFBAR, 500), offen=(1.0, 2.0)), JETZT)

    def test_sauber_mit_fremden_schluesseln(self):
        for roh in ({5: 1, None: 2, ("a",): 3}, {"kostal": {5: 1, "rahmen": {None: 1}}},
                    {"kostal": dict(VOLL["kostal"], befehle={5: {}, "netzladen": {500: {}, None: {}}})}):
            rein = TE.sauber(roh)
            self.assertEqual(TE.sauber(rein), rein)

    def test_was_uebernommen_wurde_uebersteht_die_datei(self):
        rng = random.Random(6)
        d = {}
        for runde in range(200):
            r = rng.choice((K, K, K, S, S, anders("ui")))
            d = TE.uebernehmen(d, r, TE.Lauf(
                teil=rng.choice((1, 2)),
                ergebnisse=tuple(erg(rng.choice(TE.BEFEHLE), rng.choice((TE.FOLGT, TE.FOLGT_NICHT) + OFFENE_URTEILE),
                                     rng.choice((500, 1500, 3000)), rng.choice((None, "grund")),
                                     rng.choice((None, -498.0, 510.5))) for _ in range(rng.randint(0, 4))),
                rueckfaelle=tuple(TE.Rueckfall(rng.choice(TE.BEFEHLE), rng.choice(
                    (TE.FAELLT_ZURUECK, TE.FAELLT_NICHT_ZURUECK, TE.NICHT_GEMESSEN)), rng.choice((None, 60)))
                    for _ in range(rng.randint(0, 2))),
                befunde=tuple(TE.Befund(rng.choice(("A1", "A2", "A3", "A4", "T1")), rng.choice(("x", "nicht_pruefbar")))
                              for _ in range(rng.randint(0, 2))),
                offen=rng.choice((None, (6900.0, 6800.0), (0.0, 1.0)))), JETZT + timedelta(hours=runde))
            self.assertEqual(TE.sauber(json.loads(json.dumps(d, allow_nan=False))), d, runde)


class AbendsDannSonne(unittest.TestCase):
    """Teil 1 abends (der Akku entlädt), Teil 2, Teil 1 bei Sonne (er lädt): alles belegt, kein Rückfall verloren."""

    @staticmethod
    def teil1(davor):
        laedt = davor < 0
        return lauf(
            erg(TE.LADEN_SPERREN, TE.FOLGT if laedt else TE.NICHT_PRUEFBAR, grund=None if laedt else "akku_lud_nicht"),
            erg(TE.ENTLADEN_SPERREN, TE.NICHT_PRUEFBAR if laedt else TE.FOLGT, grund="akku_entlud_nicht" if laedt else None),
            *TE.richtung(TE.LADEGRENZE, TE.ENTLADEGRENZE, TE.FOLGT, None, -480.0 if laedt else 480.0, davor),
            erg(TE.NETZLADEN, TE.FOLGT, 500, gemessen=-498.0), erg(TE.ENTLADEN, TE.FOLGT, 500, gemessen=497.0),
            *TE.richtung(TE.FREI_LADEN, TE.FREI_ENTLADEN, TE.FOLGT, None, davor, davor))

    def test_folge(self):
        for r, name in ((K, "A1"), (S, "T1")):
            with self.subTest(r.hersteller):
                d = TE.uebernehmen({}, r, self.teil1(900.0), JETZT)
                self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, r, b)},
                                 {TE.NETZLADEN, TE.ENTLADEN, TE.ENTLADEN_SPERREN, TE.ENTLADEGRENZE, TE.FREI_ENTLADEN})
                teil2 = lauf(erg(TE.NETZLADEN, TE.FOLGT, 3000), erg(TE.ENTLADEN, TE.FOLGT, 1500),
                             erg(TE.ENTLADEN, TE.FOLGT_NICHT, 3000), teil=2,
                             rueckfaelle=(TE.Rueckfall(TE.ENTLADEN_SPERREN, TE.FAELLT_ZURUECK, 64),
                                          TE.Rueckfall(TE.NETZLADEN, TE.FAELLT_ZURUECK, 185),
                                          TE.Rueckfall(TE.ENTLADEN, TE.FAELLT_NICHT_ZURUECK)),
                             befunde=(TE.Befund(name, "wirkt"),))
                d = TE.uebernehmen(d, r, teil2, JETZT + timedelta(hours=2))
                d = TE.sauber(json.loads(json.dumps(d)))  # Neustart dazwischen
                d = TE.uebernehmen(d, r, self.teil1(-1200.0), JETZT + timedelta(hours=18))
                self.assertEqual([b for b in TE.BEFEHLE if not TE.belegt(d, r, b)], [])
                self.assertEqual([TE.rueckfall(d, r, b) for b in (TE.ENTLADEN_SPERREN, TE.NETZLADEN, TE.ENTLADEN)],
                                 [64, 185 if r is K else None, None])  # beim SMA: test_widerspruch_beim_sma
                self.assertEqual(TE.rueckfall_urteil(d, r, TE.ENTLADEN), TE.FAELLT_NICHT_ZURUECK)
                self.assertEqual([TE.hoechste_leistung(d, r, b) for b in TE.MIT_LEISTUNG], [3000, 1500])
                self.assertEqual(TE.befund(d, r, name), "wirkt")


class Voll(unittest.TestCase):
    """Z-218: das letzte Vollladen, das an diesem Gerät bis zum Ende ging."""

    EINTRAG = {"datum": DATUM, "soc": 100.0, "zelle_v": 3.48, "dauer_s": 21600}

    def eintragen(self, d, r, soc=100.0, zelle_v=3.48, dauer_s=21600.2, jetzt=JETZT):
        return TE.voll_eintragen(d, r, soc, zelle_v, dauer_s, jetzt)

    def test_hin_und_zurueck(self):
        for r in (K, S):
            with self.subTest(r.hersteller):
                alt = beide()
                davor = copy.deepcopy(alt)
                d = self.eintragen(alt, r)
                self.assertEqual(alt, davor)
                self.assertEqual(TE.voll(d, r), self.EINTRAG)
                self.assertIsNone(TE.voll(d, S if r is K else K))
                self.assertEqual(TE.sauber(json.loads(json.dumps(d))), d)  # Neustart
                self.assertEqual({k: v for k, v in d[r.hersteller].items() if k != "voll"}, alt[r.hersteller])

    def test_ein_neuer_geraetetest_laesst_es_stehen(self):
        d = folge(lauf(erg(TE.LADEN_SPERREN, TE.FOLGT)), alt=self.eintragen(beide(), K), jetzt=SPAETER)
        self.assertEqual(TE.voll(d, K), self.EINTRAG)

    def test_nur_an_diesem_geraet(self):
        d = self.eintragen(beide(), K)
        for teil in ANDERS:
            self.assertIsNone(TE.voll(d, anders(teil)), teil)
            self.assertNotIn("kostal", TE.ausmustern(d, anders(teil))[0])

    def test_ohne_geraetetest_kein_platz(self):
        self.assertEqual(self.eintragen({}, K), {})
        self.assertEqual(self.eintragen(beide(), anders("firmware")), beide())

    def test_das_letzte_zaehlt(self):
        d = self.eintragen(self.eintragen(beide(), K), K, soc=98.0, zelle_v=None, jetzt=SPAETER)
        self.assertEqual(TE.voll(d, K), {"datum": DATUM_SPAETER, "soc": 98.0, "zelle_v": None, "dauer_s": 21600})

    def test_unbrauchbares_gilt_nicht(self):
        for falsch in ({"soc": 101.0}, {"soc": None}, {"soc": True}, {"zelle_v": "3.4"}, {"dauer_s": -1}, {"datum": 5}):
            with self.subTest(**falsch):
                d = self.eintragen(beide(), K)
                d["kostal"]["voll"] = {**self.EINTRAG, **falsch}
                self.assertIsNone(TE.voll(TE.sauber(d), K))
                self.assertTrue(TE.belegt(TE.sauber(d), K, TE.NETZLADEN))
        self.assertIsNone(TE.voll(self.eintragen(beide(), K, soc=float("nan")), K))


if __name__ == "__main__":
    unittest.main()
