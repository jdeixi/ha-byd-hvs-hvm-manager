"""SMA, Gerätetest Teil 2 (sma_teil2): Bedingungen, Sätze und Urteile der sieben Schritte, dazu der Weg bis in den Speicher
der Testergebnisse. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_sma_teil2.py" -v

Jeder Test geht den Ablauf Schritt für Schritt wie im Betrieb (``fahren``), nie steht ein Eintrag von Hand da.
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import random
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
SG = importlib.import_module("fbm.sma_geraetetest")
SS = importlib.import_module("fbm.sma_schreiben")
TE = importlib.import_module("fbm.testergebnisse")
T2 = importlib.import_module("fbm.sma_teil2")

ART, LMIN, LMAX, EMIN, EMAX, NETZ = 41259, 40793, 40795, 40797, 40799, 40801
FREI = 10000
S, R = 120.0, 300.0  # Dauer je Schritt, Rückfallzeit
STILL = R + 120
RAHMEN = TE.Rahmen("sma", "Typ 1", "0x04082704", 5678)
JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)
FELDER = ("schritt", "ergebnis", "grund", "geschrieben", "befehl", "befohlen_w", "mittel_w", "davor_w", "befund", "code",
          "zeit_s", "anlauf_s", "rueckfall", "messungen")  # nur daraus wird gespeichert


def satz(art, laden, entladen):
    return {ART: art, LMIN: laden[0], LMAX: laden[1], EMIN: entladen[0], EMAX: entladen[1], NETZ: 0}


OFFEN = satz(1438, (0, FREI), (0, FREI))
SPERRE = satz(1438, (0, FREI), (0, 0))
ENTLADEN = satz(2290, (0, FREI), (500, 500))


def laden(p):
    return satz(2289, (p, p), (0, FREI))


def flach(w, dauer=S, ab=0):
    return [(float(t), float(w)) for t in range(int(ab), int(dauer), 10)]


def stufen(*teile):
    """(bis Sekunde, Leistung), … → Messungen alle 10 s."""
    aus, t = [], 0
    for bis, w in teile:
        while t < bis:
            aus.append((float(t), float(w)))
            t += 10
    return aus


def haelften(vorn, hinten, dauer):
    """Erste Hälfte weit daneben: Nur die zweite darf zählen."""
    return stufen((dauer / 2, vorn), (dauer, hinten))


def abends(messungen):
    """AC-Leistung (30775, minus = Bezug) je Messung, wenn keine Sonne scheint: der Akku und ein paar Watt Eigenbedarf."""
    return [None if w is None else w - 25 for _t, w in messungen]


# Ein Abend mit 1500 W Last; der SMA folgt allem und liegt rund 60 W Richtung Laden neben dem Befehl
GUT = {"netzladen": {"messungen": haelften(1500, -563, 60)}, "sperre_direkt": {"messungen": stufen((20, -563), (S, -40))},
       "rueckfall_laden": {"messungen": flach(-563, 60), "still": stufen((300, -563), (330, 1500)),
                           "danach": flach(1500, 60)},
       "rueckfall_entladen": {"messungen": flach(440, 60), "still": stufen((310, 440), (340, 1500)),
                              "danach": flach(1500, 60)},
       "netzladen_1500": {"messungen": stufen((20, 0), (90, -1560))},
       "netzladen_3000": {"messungen": stufen((30, -1560), (90, -3060))},
       "automatik": {"messungen": flach(1500, S, 20),
                     "fein": [(0.0, -3060.0), (2.0, -900.0), (4.0, 1800.0), (18.0, 1500.0)]}}
DAUER = {"netzladen": 60, "sperre_direkt": S, "rueckfall_laden": 60, "rueckfall_entladen": 60, "netzladen_1500": 90,
         "netzladen_3000": 90, "automatik": S}
LADESCHRITTE = {"netzladen": 500, "rueckfall_laden": 500, "netzladen_1500": 1500, "netzladen_3000": 3000}
HOCH = ("netzladen_1500", "netzladen_3000")
KEIN_LADEN = {"messungen": flach(0, 60), "still": flach(0, STILL), "danach": flach(1500, 60)}  # Schritt 3, Akku voll


def neu(hoch=True, entladen=True, vorlauf=1500.0, schritt_s=S, rueckfall_s=R):
    return T2.Ablauf(vorlauf, schritt_s=schritt_s, rueckfall_s=rueckfall_s, hoch=hoch, entladen=entladen)


def einer(ab, name, mess):
    """Ein Schritt wie im Betrieb → (Schritt, Eintrag). Kommt in der stillen Zeit kein Rückfall, hebt 2.0 die Vorgabe selbst
    auf und misst weiter (``danach``)."""
    s = ab.schritt(name)
    if s.ergebnis is not None:
        return s, ab.ohne(s)
    kw = {"ac_w": mess.get("ac_w", abends(mess["messungen"]))}
    if s.still_s:
        kw["still"] = mess["still"]
        kw["danach"] = mess["danach"] if ab.zurueckgefallen(name, mess["still"]) is None else None
    if s.fein_s:
        kw["fein"] = mess["fein"]
    return s, ab.auswerten(name, mess["messungen"], **kw)


def fahren(bis=None, *, mess=None, **kw):
    """Alle Schritte bis vor ``bis`` (None = alle); ``mess`` ersetzt die Messungen einzelner Schritte."""
    ab = neu(**kw)
    for name in T2.SCHRITTE:
        if name == bis:
            break
        einer(ab, name, {**GUT[name], **(mess or {}).get(name, {})})
    return ab


def protokoll(ab):
    return [{**ab.eintraege[n], "zeit": "2026-12-23T18:00:00+00:00"} for n in T2.SCHRITTE if n in ab.eintraege]


def abbruch(schritt, grund, ausnahme=None):
    return {"schritt": schritt, "ergebnis": "abgebrochen", "grund": grund, "info": None, "ausnahme": ausnahme,
            "zeit": "2026-12-23T18:30:00+00:00", "rueckweg": "geschrieben"}


def speichern(prot):
    lauf = T2.ergebnisse(prot, {"soc": 57, "akku_w_vorlauf": 1500.0})
    assert lauf.teil == 2
    return TE.uebernehmen({}, RAHMEN, lauf, JETZT)


def gespeichert(daten, befehl, watt=0):
    e = ((daten.get("sma") or {}).get("befehle") or {}).get(befehl, {}).get(str(watt))
    return e and e["urteil"]


class Feste(unittest.TestCase):
    def test_namen_und_werte(self):
        self.assertEqual(tuple(T2.SCHRITTE), ("netzladen", "sperre_direkt", "rueckfall_laden", "rueckfall_entladen",
                                              "netzladen_1500", "netzladen_3000", "automatik"))
        self.assertEqual((T2.LAST_MIN_W, tuple(T2.HOCH_W), T2.LADEN_MAX_W, T2.GEMESSEN),
                         (800, (1500, 3000), 3000, "gemessen"))
        self.assertEqual((T2.ZWANG_S, T2.HOCH_S, T2.FEIN_S, T2.FEIN_TAKT_S, T2.DANACH_S), (60, 90, 20, 2, 60))
        self.assertEqual((T2.SCHRITT_MIN_S, T2.WERTUNG_MIN, SG.WECHSEL_MESSUNGEN, SG.ZU_FRUEH, SG.BELEGT_W),
                         (60, 3, 3, 0.6, (400, 600)))
        SS.laden_max_pruefen(T2.LADEN_MAX_W)  # der Schreiber lässt es zu

    def test_last_reicht(self):
        for w, ok in ((800.0, True), (799.0, False), (5000.0, True), (0.0, False), (-1500.0, False), (None, False)):
            self.assertIs(T2.last_reicht(w), ok, w)

    def test_regelt_seit(self):
        self.assertEqual(T2.regelt_seit(stufen((40, 0), (70, 650))), 40)
        self.assertIsNone(T2.regelt_seit(stufen((40, 0), (200, 649))))
        self.assertIsNone(T2.regelt_seit(stufen((40, 0), (60, 1500))))

    def test_vorbedingungen(self):
        self.assertEqual(T2.vorbedingungen([], netzladen=True), [])
        self.assertEqual(T2.vorbedingungen([], netzladen=False), ["netzladen_noetig"])
        self.assertEqual(T2.vorbedingungen(["probe_alt"], netzladen=False), ["probe_alt", "netzladen_noetig"])

    def test_vorbedingung_schrittdauer(self):
        """Unter 60 s je Schritt lägen zu wenige Messungen in der gewerteten Zeit."""
        for s, erwartet in ((30, ["schritt_zu_kurz"]), (59, ["schritt_zu_kurz"]), (60, []), (120, [])):
            self.assertEqual(T2.vorbedingungen([], netzladen=True, schritt_s=s), erwartet, s)
        self.assertEqual(T2.vorbedingungen(["probe_alt"], netzladen=False, schritt_s=30, offen_sperrt=True),
                         ["probe_alt", "netzladen_noetig", "schritt_zu_kurz", "offen_sperrt"])
        with mock.patch.object(T2, "SCHRITT_MIN_S", 5):  # der Ablauf-Test kürzt auch das
            self.assertEqual(T2.vorbedingungen([], netzladen=True, schritt_s=9), [])

    def test_vorbedingung_offen_sperrt(self):
        """Stand der Akku in Teil 1 mit offenen Grenzen, ließe Teil 2 ihn am Ende gesperrt zurück: Er startet nicht."""
        self.assertEqual(T2.vorbedingungen([], netzladen=True, offen_sperrt=True), ["offen_sperrt"])

        def teil(nr, urteil, grund, befehl="frei_entladen", alt=None, tag=23, rahmen=RAHMEN):
            lauf = TE.Lauf(nr, (TE.Ergebnis(befehl, urteil, grund),))
            return TE.uebernehmen(alt or {}, rahmen, lauf, JETZT.replace(day=tag))
        self.assertFalse(T2.offen_sperrt({}, RAHMEN))
        self.assertFalse(T2.offen_sperrt({}, None))
        for befehl in ("frei_entladen", "frei_laden"):
            for grund in ("offen_null", "offen_klein"):
                gesperrt = teil(1, "folgt_nicht", grund, befehl)
                self.assertTrue(T2.offen_sperrt(gesperrt, RAHMEN), (befehl, grund))
                # ein späterer Lauf, der „offen“ bestätigt, macht den Weg frei, egal in welche Richtung
                self.assertFalse(T2.offen_sperrt(teil(1, "folgt", None, alt=gesperrt, tag=24), RAHMEN))
                self.assertTrue(T2.offen_sperrt(teil(1, "nicht_pruefbar", "last_klein", alt=gesperrt, tag=24), RAHMEN))
        self.assertFalse(T2.offen_sperrt(teil(1, "folgt_nicht", None), RAHMEN))
        self.assertFalse(T2.offen_sperrt(teil(1, "folgt", None), RAHMEN))
        self.assertFalse(T2.offen_sperrt(teil(1, "folgt_nicht", "offen_null", rahmen=TE.Rahmen("sma", "Typ 2", "0x1", 9)),
                                         RAHMEN))  # ein anderes Gerät
        # was Teil 2 selbst fand, nimmt kein „folgt“ aus Teil 1 mehr weg; damit ließe sich Teil 2 nie wieder starten
        steht = speichern(protokoll(fahren(mess={"automatik": {"messungen": flach(0, S, 20)}})))
        self.assertEqual(steht["sma"]["befehle"]["frei_entladen"]["0"]["grund"], "offen_null")
        self.assertFalse(T2.offen_sperrt(steht, RAHMEN))
        self.assertFalse(T2.offen_sperrt(teil(1, "folgt_nicht", "offen_null"), TE.Rahmen("sma", "Typ 1", None, 5678)))

    def test_texte(self):
        for code in (*T2.SCHRITTE, "netzladen_noetig", "last_klein", "leistung_zu_hoch", "gemessen", "akku_begrenzt",
                     "lud_nicht", "wirkt_sofort", "laedt_weiter", "entlaedt", "unklar", "kein_rueckfall", "wie_grenze",
                     "gefallen"):
            de, en = T2.text(code), T2.text(code, False)
            self.assertTrue(de and en and de != en, code)  # ohne Text käme zweimal der Code

    GRUENDE = ("schritt_zu_kurz", "offen_sperrt", "netzladen_noetig", "hoch_nicht_erlaubt", "entladen_nicht_erlaubt",
               "kein_rueckfall", "vorher_nicht_gefolgt", "lud_nicht", "akku_begrenzt", "gefallen", "unklar", "wie_grenze",
               "keine_messung", "zu_wenig_messungen", "zu_frueh", "kein_bezug", "ohne_ac", "nicht_gegengeprueft",
               "mehr_folgte_nicht", "wechsel_zu_spaet", "laedt", "haelt_noch", "neben_befehl", "offen_null", "offen_klein",
               "widerspricht_sich", "regelte_sofort",
               # Abbruch
               "last_klein", "leistung_zu_hoch", "knopf", "zuruecksetzen", "neuladen", "ladestand_abbruch", "lesefehler",
               "schreiben_abgelehnt", "fehler", "aktiv")

    def test_jeder_grund_sagt_was_zu_tun_ist(self):
        """Ein Satz, was war, und einer, was jetzt zu tun ist (nach dem letzten Doppelpunkt)."""
        for code in self.GRUENDE:
            for de in (True, False):
                satz = T2.text(code, de)
                with self.subTest(code, de=de):
                    self.assertNotEqual(satz, code)
                    was, _doppelpunkt, handlung = satz.rpartition(": ")
                    self.assertGreaterEqual(len(was.split()), 2, satz)
                    self.assertGreaterEqual(len(handlung.split()), 3, satz)
                    self.assertFalse(satz.endswith("."), satz)

    def test_offen_heisst_wie_in_teil_1(self):
        for code in ("offen_null", "offen_klein"):
            for de in (True, False):
                self.assertTrue(T2.text(code, de).startswith(SG.text(code, de)), code)

    def test_last_klein(self):
        self.assertEqual(T2.text("last_klein"),  # in Teil 1 heißt derselbe Code etwas anderes
                         "der Akku entlud vor dem Test mit weniger als 800 W: abends ohne Sonne einen Verbraucher mit "
                         "mindestens 1 kW einschalten, der durchläuft, z. B. einen Heizlüfter ohne Thermostat (Backofen und "
                         "Kochfeld schalten sich zwischendurch ab), und neu starten")


class ZuHoch(unittest.TestCase):
    """Zweimal mehr als max(Befehl, Leistung ohne Befehl) + 500 W bricht ab; hier die einzelne Messung."""

    def test_laden(self):
        for name, grenze in (("netzladen", 1000), ("rueckfall_laden", 1000), ("netzladen_1500", 2000),
                             ("netzladen_3000", 3500)):
            self.assertFalse(T2.zu_hoch(name, -grenze, 1500.0), name)
            self.assertTrue(T2.zu_hoch(name, -grenze - 1, 1500.0), name)
            self.assertFalse(T2.zu_hoch(name, 9000.0, 1500.0), name)

    def test_entladen(self):
        """Wer „Entladen 500 W“ nur nicht befolgt, entlädt weiter mit der Hauslast: kein Abbruch."""
        for vorlauf, grenze in ((1500.0, 2000), (800.0, 1300)):
            self.assertFalse(T2.zu_hoch("rueckfall_entladen", grenze, vorlauf))
            self.assertTrue(T2.zu_hoch("rueckfall_entladen", grenze + 1, vorlauf))
        self.assertFalse(T2.zu_hoch("rueckfall_entladen", -9000.0, 1500.0))

    def test_nur_mit_sollwert(self):
        for name in ("sperre_direkt", "automatik"):
            for w in (9000.0, -9000.0):
                self.assertFalse(T2.zu_hoch(name, w, 1500.0), name)
        self.assertFalse(T2.zu_hoch("netzladen", None, 1500.0))


class Geschrieben(unittest.TestCase):
    ERWARTET = {  # Satz, Dauer, nur einmal, still, fein
        "netzladen": (laden(500), 60, False, 0, 0), "sperre_direkt": (SPERRE, S, False, 0, 0),
        "rueckfall_laden": (laden(500), 60, False, STILL, 0), "rueckfall_entladen": (ENTLADEN, 60, False, STILL, 0),
        "netzladen_1500": (laden(1500), 90, False, 0, 0), "netzladen_3000": (laden(3000), 90, False, 0, 0),
        "automatik": (OFFEN, S, True, 0, 20)}

    def test_jeder_schritt(self):
        self.assertEqual(OFFEN, SG.AUTOMATIK_OFFEN)
        ab = neu()
        for name in T2.SCHRITTE:
            s, e = einer(ab, name, GUT[name])
            with self.subTest(name):
                self.assertEqual((s.name, s.ergebnis), (name, None))
                self.assertEqual((s.satz, s.dauer_s, s.einmal, s.still_s, s.fein_s), self.ERWARTET[name])
                self.assertEqual(SS.satz_pruefen(s.satz, T2.LADEN_MAX_W), s.satz)
                self.assertEqual(e["schritt"], name)
                self.assertIn("grund", e)
                self.assertEqual({int(r): w for r, w in e["geschrieben"].items()}, s.satz)
                self.assertEqual(ab.eintraege[name]["ergebnis"], e["ergebnis"])

    def test_dauer(self):
        for schritt_s, erwartet in ((30.0, [30, 30, 30, 30, 30, 30, 30]), (70.0, [60, 70, 60, 60, 70, 70, 70]),
                                    (600.0, [60, 600, 60, 60, 90, 90, 600])):
            ab, dauer = neu(schritt_s=schritt_s), []
            for name in T2.SCHRITTE:
                w = {"netzladen": -500, "netzladen_1500": -1500}.get(name, 0)
                s, _e = einer(ab, name, {**GUT[name], "messungen": flach(w, 600)})
                dauer.append(s.dauer_s)
            self.assertEqual(dauer, erwartet)

    def test_zeiten_zur_laufzeit(self):
        """Der Ablauf-Test kürzt sie."""
        with mock.patch.object(SG, "NACHLAUF_S", 7), mock.patch.multiple(T2, ZWANG_S=5, HOCH_S=6, FEIN_S=1):
            netz, still, auto = (neu().schritt(n) for n in ("netzladen", "rueckfall_laden", "automatik"))
            self.assertEqual((netz.dauer_s, still.dauer_s, still.still_s, auto.fein_s), (5, 5, R + 7, 1))

    def test_fragen_aendert_nichts(self):
        ab = fahren("automatik")
        vorher = json.dumps(ab.eintraege, sort_keys=True)
        self.assertEqual(ab.schritt("automatik"), ab.schritt("automatik"))
        self.assertEqual(json.dumps(ab.eintraege, sort_keys=True), vorher)

    def test_felder_im_protokoll(self):
        e = fahren().eintraege
        for name, befehl, watt in (("netzladen", "netzladen", 500), ("netzladen_1500", "netzladen", 1500),
                                   ("netzladen_3000", "netzladen", 3000), ("rueckfall_entladen", "entladen", 500)):
            self.assertEqual((e[name]["befehl"], abs(e[name]["befohlen_w"])), (befehl, watt))
        self.assertEqual(e["automatik"]["befehl"], "frei_entladen")
        self.assertEqual(e["sperre_direkt"]["befund"], "T1")
        self.assertIsNone(e["rueckfall_laden"].get("befehl"))  # den Befehl trägt schon Schritt 1
        self.assertIsNone(e["sperre_direkt"].get("befehl"))
        self.assertEqual([e["netzladen"][k] for k in ("mittel_w", "davor_w", "messungen")], [-563, 1500, 6])


class Laden(unittest.TestCase):
    """Schritte 1, 5 und 6: wie beim Kostal."""

    def urteil(self, name, w):
        ab = fahren(name)
        self.assertIsNone(ab.schritt(name).ergebnis)
        e = ab.auswerten(name, haelften(1500, w, DAUER[name]))
        self.assertEqual(e["mittel_w"], w)
        return e["ergebnis"], e["grund"]

    def test_500(self):
        for w, erwartet in ((-250, "folgt"), (-563, "folgt"), (-800, "folgt"), (-801, "folgt_nicht"), (-99, "folgt_nicht"),
                            (0, "folgt_nicht"), (1500, "folgt_nicht")):
            self.assertEqual(self.urteil("netzladen", w)[0], erwartet, w)
        self.assertNotEqual(self.urteil("netzladen", -249)[0], "folgt")

    def test_1500_3000(self):
        for name, p, unten, oben, wenig in (("netzladen_1500", 1500, 1050, 1850, 300),
                                            ("netzladen_3000", 3000, 2100, 3650, 600)):
            for w, erwartet in ((unten, "folgt"), (p, "folgt"), (oben, "folgt"), (oben + 1, "folgt_nicht"),
                                (wenig - 1, "folgt_nicht"), (-1500, "folgt_nicht")):
                self.assertEqual(self.urteil(name, -w)[0], erwartet, (name, w))
            for w in (wenig, unten - 1):
                self.assertEqual(self.urteil(name, -w), ("nicht_pruefbar", "akku_begrenzt"), (name, w))

    def test_anlauf(self):
        for name, p in (("netzladen_1500", 1500), ("netzladen_3000", 3000)):
            ab = fahren(name)
            e = ab.auswerten(name, stufen((20, 0), (30, -(0.8 * p - 1)), (40, -0.8 * p), (90, -p)))
            self.assertEqual(e["anlauf_s"], 30, name)
            e = fahren(name).auswerten(name, flach(-(0.8 * p - 1), 90))
            self.assertEqual((e["ergebnis"], e.get("anlauf_s")), ("folgt", None), name)


class Netzbezug(unittest.TestCase):
    """Lädt der Akku abends, bezieht der Wechselrichter ebenso viel aus dem Netz. Tut er das nicht, ist es die Sonne."""

    def eintrag(self, name, ac_w):
        ab = fahren(name)
        mess = GUT[name]["messungen"]
        ac = None if ac_w is None else [ac_w if t >= DAUER[name] / 2 else 9000 for t, _w in mess]  # erste Hälfte zählt nicht
        kw = {"still": GUT[name]["still"]} if "still" in GUT[name] else {}
        return ab, ab.auswerten(name, mess, ac_w=ac, **kw)

    def test_mindestens_die_halbe_leistung(self):
        for name, p in LADESCHRITTE.items():
            for ac, folgt in ((-p, True), (-p / 2, True), (-p / 2 + 1, False), (0, False), (p, False)):
                _ab, e = self.eintrag(name, ac)
                with self.subTest(name, ac=ac):
                    self.assertEqual((e["ergebnis"], e["grund"]),
                                     ("folgt", None) if folgt else ("nicht_pruefbar", "kein_bezug"))
                    self.assertEqual(e["ac_w"], ac)
                    self.assertNotIn("vermerk", e)

    def test_ohne_ac_leistung_wie_bisher(self):
        for name in LADESCHRITTE:
            for ab, e in (self.eintrag(name, None), (None, None)):
                if ab is None:
                    ab = fahren(name)
                    kw = {"still": GUT[name]["still"]} if "still" in GUT[name] else {}
                    e = ab.auswerten(name, GUT[name]["messungen"], ac_w=[None] * len(GUT[name]["messungen"]), **kw)
                self.assertEqual((e["ergebnis"], e["grund"], e["vermerk"]), ("folgt", None, "ohne_ac"), name)
                self.assertNotIn("ac_w", e)

    def test_nur_beim_laden(self):
        e = fahren().eintraege
        for name in ("sperre_direkt", "rueckfall_entladen", "automatik"):
            self.assertNotIn("vermerk", e[name])

    def test_sonne_statt_netz(self):
        """500 W aus der Sonne in den Schritten 1 und 3, dann eine Wolke: Belegt ist nichts, auch kein Rückfall."""
        sonne = {"ac_w": [900.0] * 6}
        ab = fahren(mess={"netzladen": sonne, "rueckfall_laden": sonne})
        self.assertEqual(ab.eintraege["sperre_direkt"]["grund"], "lud_nicht")
        self.assertEqual(ab.eintraege["rueckfall_laden"]["rueckfall"], "nicht_gemessen")
        self.assertEqual(ab.eintraege["netzladen_1500"]["grund"], "vorher_nicht_gefolgt")
        d = speichern(protokoll(ab))
        self.assertFalse(TE.belegt(d, RAHMEN, "netzladen"))
        self.assertIsNone(TE.rueckfall(d, RAHMEN, "netzladen"))


class GenugMessungen(unittest.TestCase):
    """Zwei Messungen in der gewerteten Zeit sind zu wenig: Ein Ausreißer wäre schon das Ergebnis."""

    @staticmethod
    def luecken(messungen, ab_s, wie_viele):
        """Ab ``ab_s`` sind nur die letzten ``wie_viele`` lesbar."""
        spaet = [t for t, _w in messungen if t >= ab_s]
        return [(t, w if t < ab_s or t in spaet[len(spaet) - wie_viele:] else None) for t, w in messungen]

    def test_je_schritt(self):
        for name in T2.SCHRITTE:
            ab_s = 20 if name == "automatik" else DAUER[name] / 2
            for n in (0, 1, 2, 3):
                ab = fahren(name)
                davor = speichern(protokoll(ab))
                _s, e = einer(ab, name, {**GUT[name], "messungen": self.luecken(GUT[name]["messungen"], ab_s, n)})
                d = speichern(protokoll(ab))
                with self.subTest(name, gelesen=n):
                    if n == 3:
                        self.assertNotIn(e["grund"], ("keine_messung", "zu_wenig_messungen"))
                        continue
                    self.assertEqual((e["ergebnis"], e["grund"]),
                                     ("nicht_pruefbar", "zu_wenig_messungen" if n else "keine_messung"))
                    self.assertNotEqual(e.get("rueckfall"), "faellt_zurueck")
                    for b in TE.BEFEHLE:
                        self.assertEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                    self.assertIsNone(TE.befund(d, RAHMEN, "T1") if name == "sperre_direkt" else None)

    def test_nach_dem_aufheben(self):
        """Für „fällt nicht zurück“ reicht eine: Das ist die vorsichtige Antwort, danach lädt 2.0 nie mit mehr als 500 W."""
        for name, w in (("rueckfall_laden", -563), ("rueckfall_entladen", 440)):
            for n, erwartet in ((3, "faellt_nicht_zurueck"), (1, "faellt_nicht_zurueck"), (0, "nicht_gemessen")):
                ab = fahren(name)
                _s, e = einer(ab, name, {**GUT[name], "still": flach(w, STILL),
                                         "danach": self.luecken(flach(1500, 60), 30, n)})
                self.assertEqual(e["rueckfall"], erwartet, (name, n))


class LadenHochBedingungen(unittest.TestCase):
    def schritte(self, **kw):
        ab = fahren("automatik", **kw)
        return [ab.schritt(n) for n in HOCH]

    def laufen_nicht(self, *schritte):
        for s in schritte:
            self.assertEqual(s.satz, {}, s.name)
            self.assertIsNotNone(s.ergebnis, s.name)

    def test_haekchen(self):
        self.laufen_nicht(*self.schritte(hoch=False))
        self.assertEqual([s.ergebnis for s in self.schritte()], [None, None])

    def test_nur_wenn_netzladen_folgt(self):
        self.laufen_nicht(*self.schritte(mess={"netzladen": {"messungen": flach(0, 60)}}))

    def test_nur_mit_rueckfall(self):
        bleibt = {"rueckfall_laden": {"still": flach(-563, STILL), "danach": flach(1500, 60)}}
        eins, drei = self.schritte(mess=bleibt)
        self.assertEqual((eins.satz, eins.ergebnis, eins.grund), ({}, "uebersprungen", "kein_rueckfall"))
        self.laufen_nicht(drei)

    def test_kein_rueckfall_schuetzt_immer(self):
        """Lud er in Schritt 3 weiter, bis 2.0 es aufhob, gibt es keine 1500 W, auch wenn der Schritt selbst nichts belegt:
        eine Messung fehlt, der Bezug fehlt, er lud mit zu viel oder wurde mittendrin voll."""
        dauer = {"still": flach(-563, STILL)}
        fehlt = [(t, None if t == 40 else -563.0) for t, _w in flach(-563, 60)]
        for was, mess, grund in (
                ("wie befohlen", {**dauer, "messungen": flach(-563, 60)}, None),
                ("eine Messung fehlt", {**dauer, "messungen": fehlt}, "zu_wenig_messungen"),
                ("keine Messung", {**dauer, "messungen": [(t, None) for t, _w in fehlt]}, "keine_messung"),
                ("kein Bezug", {**dauer, "messungen": flach(-563, 60), "ac_w": [900.0] * 6}, "kein_bezug"),
                ("zu viel", {"messungen": flach(-900, 60), "still": flach(-900, STILL)}, None),
                ("voll", {"messungen": flach(-563, 60), "still": stufen((100, -563), (STILL, 0))}, None)):
            ab = fahren("netzladen_1500", mess={"rueckfall_laden": mess})
            e, s = ab.eintraege["rueckfall_laden"], ab.schritt("netzladen_1500")
            with self.subTest(was):
                self.assertEqual((e["grund"], e["rueckfall"], s.ergebnis, s.grund),
                                 (grund, "faellt_nicht_zurueck", "uebersprungen", "kein_rueckfall"))
                self.assertEqual(TE.rueckfall_urteil(speichern(protokoll(ab)), RAHMEN, "netzladen"), "faellt_nicht_zurueck")

    def test_auch_wenn_der_rueckfall_nicht_gemessen_ist(self):
        """Verboten ist nur „fällt nicht zurück“; „nicht gemessen“ (die Last fiel weg) hält nichts auf."""
        offen = {"rueckfall_laden": {"still": flach(-563, STILL), "danach": flach(0, 60)}}
        self.assertEqual([s.ergebnis for s in self.schritte(mess=offen)], [None, None])

    def test_kein_rueckfall_aus_dem_entladen_schuetzt_auch(self):
        """Schrieb in Schritt 3 ein anderes Programm „offen“, sah es dort nach Rückfall aus. Schritt 4 zeigt es besser."""
        ab = fahren("netzladen_1500", mess={"rueckfall_entladen": {"still": flach(440, STILL)}})
        self.assertEqual(ab.eintraege["rueckfall_entladen"]["rueckfall"], "faellt_nicht_zurueck")
        s = ab.schritt("netzladen_1500")
        self.assertEqual((s.satz, s.ergebnis, s.grund), ({}, "uebersprungen", "kein_rueckfall"))

    def test_3000_nur_nach_1500(self):
        for w in (0, -1000, -2500):
            eins, drei = self.schritte(mess={"netzladen_1500": {"messungen": flach(w, 90)}})
            self.assertIsNone(eins.ergebnis)
            self.laufen_nicht(drei)

    def test_1500_folgt_nicht_dann_auch_500_nicht_belegt(self):
        """Folgt er 1500 W nicht, waren die 500 W davor vielleicht nur die Sonne. „Weniger als befohlen“ sagt das nicht."""
        for w, belegt in ((0, False), (-200, False), (-2000, False), (-1000, True), (-1560, True)):
            for mit_nachtrag in (True, False):
                ab = fahren("netzladen_3000", mess={"netzladen_1500": {"messungen": flach(w, 90)}})
                geaendert = ab.nachtrag() if mit_nachtrag else []
                d = speichern(protokoll(ab))
                with self.subTest(w, mit_nachtrag=mit_nachtrag):
                    self.assertIs(TE.belegt(d, RAHMEN, "netzladen"), belegt)
                    self.assertEqual(TE.befund(d, RAHMEN, "T1"), "wirkt_sofort" if belegt else None)
                    self.assertEqual(TE.rueckfall(d, RAHMEN, "netzladen"), 300 if belegt else None)
                    self.assertEqual(TE.rueckfall(d, RAHMEN, "entladen"), 310)
                    if mit_nachtrag:
                        self.assertEqual(geaendert, [] if belegt else ["netzladen", "rueckfall_laden", "sperre_direkt"])
                        e = ab.eintraege["netzladen"]
                        self.assertEqual((e["ergebnis"], e["grund"], e.get("zuerst")), ("folgt", None, None) if belegt else
                                         ("nicht_pruefbar", "mehr_folgte_nicht", "folgt"))
                        self.assertEqual(ab.nachtrag(), [])  # nur einmal
                        self.assertEqual([s.ergebnis for s in (ab.schritt("netzladen_3000"),)],
                                         ["uebersprungen"] if w != -1560 else [None])

    def test_1500_folgt_nicht_dann_auch_laedt_weiter_nicht_belegt(self):
        """Lud die Sonne den Akku, dann auch nach dem Sperren. „Entlädt trotz Sperre“ bleibt, das macht keine Sonne."""
        for danach, code in ((-563, "laedt_weiter"), (1500, "entlaedt")):
            for mit_nachtrag in (True, False):
                ab = fahren(mess={"sperre_direkt": {"messungen": flach(danach)},
                                  "netzladen_1500": {"messungen": flach(-200, 90)}})
                namen = ab.nachtrag() if mit_nachtrag else []
                erwartet = None if code == "laedt_weiter" else code
                self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "T1"), erwartet, mit_nachtrag)
                if mit_nachtrag:
                    e = ab.eintraege["sperre_direkt"]
                    self.assertEqual("sperre_direkt" in namen, erwartet is None)
                    self.assertEqual((e["ergebnis"], e["grund"], e["code"], e.get("zuerst")),
                                     ("nicht_pruefbar", "mehr_folgte_nicht", None, "laedt_weiter") if erwartet is None else
                                     ("gemessen", None, "entlaedt", None))
                    self.assertEqual(ab.nachtrag(), [])

    def test_500_nimmt_ein_frueheres_folgt_nicht_weg(self):
        """„Nicht prüfbar“ heißt nicht „folgt nicht“: Was ein früherer Lauf bei 500 W belegte, bleibt."""
        ab = fahren(mess={"netzladen_1500": {"messungen": flach(0, 90)}})
        d = TE.uebernehmen(speichern(protokoll(fahren())), RAHMEN, T2.ergebnisse(protokoll(ab), {}), JETZT)
        self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), 500)

    def test_eintrag_ohne_schreiben(self):
        ab = fahren(hoch=False)
        for name in HOCH:
            self.assertEqual(ab.eintraege[name]["schritt"], name)
            self.assertFalse(ab.eintraege[name].get("geschrieben"))


class SperreDirekt(unittest.TestCase):
    """T1: Netzladen, dann ohne Pause Entladen sperren – hört das Laden auf?"""

    def test_urteil(self):
        for w, code in ((0, "wirkt_sofort"), (50, "wirkt_sofort"), (-50, "wirkt_sofort"), (-250, "laedt_weiter"),
                        (-563, "laedt_weiter"), (100, "entlaedt"), (1500, "entlaedt"), (51, None), (99, None), (-51, None)):
            ab = fahren("sperre_direkt")
            e = ab.auswerten("sperre_direkt", stufen((20, -563), (S / 2, 0 if w < -100 else w), (S, w)))
            self.assertEqual((e["ergebnis"], e.get("code"), e["befund"]),
                             ("gemessen" if code else "nicht_pruefbar", code, "T1"), w)
            einer(ab, "rueckfall_laden", GUT["rueckfall_laden"])
            self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "T1"), code, w)
        for w in (-100, -249):
            ab = fahren("sperre_direkt")
            e = ab.auswerten("sperre_direkt", haelften(0, w, S))
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "unklar"), w)
            self.assertIsNone(TE.befund(speichern(protokoll(ab)), RAHMEN, "T1"), w)

    def test_sofort_heisst_spaetestens_die_dritte_messung(self):
        """Hört er erst später auf, war es vielleicht der volle Akku oder die Frist für den alten Befehl."""
        for bis, sofort in ((0, True), (20, True), (30, False), (60, False)):
            ab = fahren("sperre_direkt")
            e = ab.auswerten("sperre_direkt", stufen((bis, -563), (S, 0)))
            self.assertEqual((e["ergebnis"], e["grund"], e.get("code")), ("gemessen", None, "wirkt_sofort") if sofort else
                             ("nicht_pruefbar", "wechsel_zu_spaet", None), bis)

    def test_erst_mit_gegenprobe(self):
        """„Steht sofort“ sagt nur etwas, wenn der Akku danach noch laden konnte oder wieder entlud."""
        ohne_hoch = {"hoch": False}
        laedt_nie = {"rueckfall_laden": KEIN_LADEN}
        kurz = {"rueckfall_laden": {"messungen": [(t, None) for t, _w in flach(0, 60)]}}
        steht = {"automatik": {"messungen": flach(0, S, 20)}}
        for was, kw, belegt in (
                ("Schritt 3 lädt", {**ohne_hoch, "mess": steht}, True),
                ("1500 W laden", {"mess": {**laedt_nie, **steht}}, True),
                ("Schritt 3 lädt nicht, der Akku entlädt am Ende", {**ohne_hoch, "mess": laedt_nie}, False),
                ("Schritt 3 lädt nicht, der Akku steht am Ende", {**ohne_hoch, "mess": {**laedt_nie, **steht}}, False),
                ("Schritt 3 nicht gemessen, der Akku entlädt am Ende", {**ohne_hoch, "mess": kurz}, True),
                ("Schritt 3 nicht gemessen, der Akku steht am Ende", {**ohne_hoch, "mess": {**kurz, **steht}}, False)):
            for mit_nachtrag in (True, False):
                ab = fahren(**kw)
                geaendert = ab.nachtrag() if mit_nachtrag else []
                with self.subTest(was, mit_nachtrag=mit_nachtrag):
                    d = speichern(protokoll(ab))
                    self.assertEqual(TE.befund(d, RAHMEN, "T1"), "wirkt_sofort" if belegt else None)
                    if mit_nachtrag:
                        e = ab.eintraege["sperre_direkt"]
                        self.assertEqual((geaendert, e["grund"], e.get("code"), e.get("zuerst")),
                                         ([], None, "wirkt_sofort", None) if belegt else
                                         (["sperre_direkt"], "nicht_gegengeprueft", None, "wirkt_sofort"))

    def test_gegenprobe_wartet_auf_spaetere_schritte(self):
        """Nach jedem Schritt gefragt, urteilt ``nachtrag`` erst, wenn nichts mehr kommt."""
        ab = neu()
        for name in T2.SCHRITTE:
            einer(ab, name, {**GUT[name], **(KEIN_LADEN if name == "rueckfall_laden" else {})})
            self.assertEqual(ab.nachtrag(), [], name)
        ab = neu(hoch=False)
        geaendert = []
        for name in T2.SCHRITTE:
            einer(ab, name, {**GUT[name], **(KEIN_LADEN if name == "rueckfall_laden" else {})})
            geaendert += [(name, n) for n in ab.nachtrag()]
        self.assertEqual(geaendert, [("automatik", "sperre_direkt")])

    def test_abbruch_vor_der_gegenprobe(self):
        ab = fahren("rueckfall_laden")
        self.assertEqual(ab.eintraege["sperre_direkt"]["code"], "wirkt_sofort")
        for prot in (protokoll(ab), [*protokoll(ab), abbruch("rueckfall_laden", "knopf")]):
            self.assertIsNone(TE.befund(speichern(prot), RAHMEN, "T1"))
        for w, code in ((-563, "laedt_weiter"), (1500, "entlaedt")):  # diese Antworten brauchen keine
            ab = fahren("rueckfall_laden", mess={"sperre_direkt": {"messungen": flach(w)}})
            self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "T1"), code)

    def test_nur_wenn_er_lud(self):
        ab = fahren("sperre_direkt", mess={"netzladen": {"messungen": flach(0, 60)}})
        s = ab.schritt("sperre_direkt")
        self.assertEqual((s.satz, s.ergebnis, s.grund), ({}, "nicht_pruefbar", "lud_nicht"))
        self.assertFalse(ab.ohne(s).get("geschrieben"))

    def test_nie_ein_urteil_ueber_entladen_sperren(self):
        for w in (0, -563, 1500, -200):
            d = speichern(protokoll(fahren(mess={"sperre_direkt": {"messungen": flach(w)}})))
            self.assertIsNone(gespeichert(d, "entladen_sperren"), w)
            self.assertIsNone(TE.rueckfall_urteil(d, RAHMEN, "entladen_sperren"), w)


class RueckfallLaden(unittest.TestCase):
    """Schritt 3: Hört das Netzladen von selbst auf, wenn 2.0 nichts mehr schreibt?"""

    def urteil(self, **mess):
        ab = fahren("rueckfall_entladen", mess={"rueckfall_laden": mess})
        e = ab.eintraege["rueckfall_laden"]
        d = speichern(protokoll(ab))
        self.assertIn(TE.rueckfall_urteil(d, RAHMEN, "netzladen"), (e["rueckfall"], None))
        return e["rueckfall"], TE.rueckfall_urteil(d, RAHMEN, "netzladen"), TE.rueckfall(d, RAHMEN, "netzladen")

    def test_zurueckgefallen(self):
        ab = fahren("rueckfall_laden")
        self.assertEqual(ab.zurueckgefallen("rueckfall_laden", stufen((300, -563), (330, 100))), 300)
        self.assertIsNone(ab.zurueckgefallen("rueckfall_laden", stufen((300, -563), (400, 99))))
        self.assertIsNone(ab.zurueckgefallen("rueckfall_laden", stufen((300, -563), (320, 1500))))
        self.assertIsNone(ab.zurueckgefallen("rueckfall_laden", stufen((300, -563), (320, 1500), (330, 0), (350, 1500))))
        self.assertIsNone(ab.zurueckgefallen("rueckfall_laden", []))

    def test_faellt_zurueck(self):
        self.assertEqual(self.urteil(), ("faellt_zurueck", "faellt_zurueck", 300))

    def test_sekunden_ab_dem_letzten_schreiben(self):
        ab = fahren("rueckfall_laden")
        e = ab.auswerten("rueckfall_laden", flach(-563, 60), still=stufen((290, -563), (320, 1500)), seit_s=10.0)
        self.assertEqual((e["rueckfall"], e["zeit_s"]), ("faellt_zurueck", 300))
        self.assertIsInstance(e["zeit_s"], int)

    def test_faellt_nicht_zurueck(self):
        """Erst „Automatik offen“ beendet das Laden: Last war also da."""
        bleibt = flach(-563, STILL)
        self.assertEqual(self.urteil(still=bleibt, danach=haelften(0, 100, 60)),
                         ("faellt_nicht_zurueck", "faellt_nicht_zurueck", None))
        self.assertEqual(self.urteil(still=bleibt, danach=haelften(1500, 99, 60))[0::2], ("nicht_gemessen", None))

    def test_zu_frueh(self):
        """Unter 60 % der eingestellten Zeit kann es auch an der Sonne, der Last oder einem anderen Programm liegen."""
        for ende, seit_s, gemessen in ((180, 0.0, True), (170, 10.0, True), (170, 0.0, False), (170, 9.0, False),
                                       (20, 0.0, False)):
            ab = fahren("rueckfall_laden")
            still = stufen((ende, -563), (ende + 30, 1500))
            self.assertIsNotNone(ab.zurueckgefallen("rueckfall_laden", still))  # zu warten gibt es trotzdem nichts mehr
            e = ab.auswerten("rueckfall_laden", flach(-563, 60), still=still, seit_s=seit_s)
            d = speichern(protokoll(ab))
            with self.subTest(ende, seit_s=seit_s):
                self.assertEqual((e["rueckfall"], e["grund"], e["zeit_s"]),
                                 ("faellt_zurueck", None, 180) if gemessen else
                                 ("nicht_gemessen", "zu_frueh", int(ende + seit_s)))
                self.assertEqual(TE.rueckfall_urteil(d, RAHMEN, "netzladen"), e["rueckfall"])
                self.assertEqual(d["sma"]["rueckfall"]["netzladen"]["zeit_s"], 180 if gemessen else None)

    def test_nur_wenn_er_lud(self):
        self.assertEqual(self.urteil(messungen=flach(-250, 60)), ("faellt_zurueck", "faellt_zurueck", 300))
        self.assertEqual(self.urteil(messungen=flach(-900, 60))[0::2], ("nicht_gemessen", None))  # viel mehr als befohlen
        self.assertEqual(self.urteil(messungen=flach(-249, 60))[0::2], ("nicht_gemessen", None))
        self.assertEqual(self.urteil(messungen=flach(0, 60), still=flach(0, STILL))[0::2], ("nicht_gemessen", None))

    def test_laeuft_auch_ohne_folgen_in_schritt_1(self):
        ab = fahren("rueckfall_laden", mess={"netzladen": {"messungen": flach(0, 60)}})
        self.assertIsNone(ab.schritt("rueckfall_laden").ergebnis)


class RueckfallEntladen(unittest.TestCase):
    """Schritt 4: „Entladen“ mit Rückfall. Mit Last sieht es aus wie eine Grenze von 500 W, belegt ist es damit nie."""

    def urteil(self, **mess):
        ab = fahren("netzladen_1500", mess={"rueckfall_entladen": mess})
        e = ab.eintraege["rueckfall_entladen"]
        d = speichern(protokoll(ab))
        self.assertIn(TE.rueckfall_urteil(d, RAHMEN, "entladen"), (e["rueckfall"], None))
        return e["rueckfall"], TE.rueckfall(d, RAHMEN, "entladen")

    def test_haekchen(self):
        ab = fahren("rueckfall_entladen", entladen=False)
        s = ab.schritt("rueckfall_entladen")
        self.assertEqual((s.satz, s.ergebnis), ({}, "uebersprungen"))
        self.assertFalse(ab.ohne(s).get("geschrieben"))
        d = speichern(protokoll(ab))
        self.assertIsNone(TE.rueckfall(d, RAHMEN, "entladen"))
        self.assertFalse(TE.belegt(d, RAHMEN, "entladen"))

    def test_urteil_folgen(self):
        for w in (250, 399, 400, 440, 600, 601, 800):
            grund = "wie_grenze" if 400 <= w <= 600 else "neben_befehl"
            ab = fahren("rueckfall_entladen")
            e = ab.auswerten("rueckfall_entladen", haelften(1500, w, 60), still=GUT["rueckfall_entladen"]["still"])
            self.assertEqual((e["ergebnis"], e["grund"], e["mittel_w"]), ("nicht_pruefbar", grund, w))
            self.assertEqual(e["rueckfall"], "faellt_zurueck" if grund == "wie_grenze" else "nicht_gemessen", w)
            self.assertFalse(TE.belegt(speichern(protokoll(ab)), RAHMEN, "entladen"))
        for w in (249, 801, 0, 1500, -500):
            ab = fahren("rueckfall_entladen")
            e = ab.auswerten("rueckfall_entladen", haelften(440, w, 60), still=GUT["rueckfall_entladen"]["still"])
            self.assertEqual(e["ergebnis"], "folgt_nicht", w)
            self.assertEqual(gespeichert(speichern(protokoll(ab)), "entladen", 500), "folgt_nicht", w)

    def test_zurueckgefallen(self):
        ab = fahren("rueckfall_entladen")
        self.assertEqual(ab.zurueckgefallen("rueckfall_entladen", stufen((300, 440), (330, 650))), 300)
        self.assertEqual(ab.zurueckgefallen("rueckfall_entladen", stufen((20, 440), (50, 1500))), 20)
        self.assertIsNone(ab.zurueckgefallen("rueckfall_entladen", stufen((10, 440), (40, 1500))))  # davor nur eine
        self.assertIsNone(ab.zurueckgefallen("rueckfall_entladen", stufen((300, 440), (400, 649))))
        self.assertIsNone(ab.zurueckgefallen("rueckfall_entladen", stufen((300, 440), (320, 1500))))
        self.assertIsNone(ab.zurueckgefallen("rueckfall_entladen",
                                             stufen((300, 440), (320, 1500), (330, 440), (350, 1500))))

    def test_rueckfall(self):
        self.assertEqual(self.urteil(), ("faellt_zurueck", 310))
        bleibt = flach(440, STILL)
        self.assertEqual(self.urteil(still=bleibt, danach=haelften(0, 650, 60)), ("faellt_nicht_zurueck", None))
        self.assertEqual(self.urteil(still=bleibt, danach=haelften(1500, 649, 60)), ("nicht_gemessen", None))
        self.assertEqual(self.urteil(still=flach(0, STILL), danach=flach(0, 60)), ("nicht_gemessen", None))

    def test_wenig_verbrauch_ist_kein_gehaltener_befehl(self):
        """Macht der Heizlüfter gerade Pause, entlädt der Akku nach dem Rückfall mit weniger als 650 W, und mit „Automatik
        offen“ springt er wieder an. Gehalten hat ihn der Befehl nur, wenn er bis zum Schluss fest auf rund 500 W lag."""
        danach = flach(1500, 60)
        haelt = [(t, 440 + (45 if t % 20 else -45)) for t, _w in flach(0, STILL)]
        self.assertEqual(self.urteil(still=haelt, danach=danach)[0], "faellt_nicht_zurueck")
        for was, still in (("300 W", stufen((300, 440), (STILL, 300))), ("nichts", stufen((300, 440), (STILL, 0))),
                           ("560 W", stufen((200, 440), (STILL, 560))),
                           ("streut", [(t, 440 + (51 if t % 20 else -51)) for t, _w in flach(0, STILL)]),
                           ("zu wenige", [(t, 440.0 if t >= STILL - 20 else None) for t, _w in flach(0, STILL)])):
            self.assertEqual(self.urteil(still=still, danach=danach), ("nicht_gemessen", None), was)

    def test_sekunden_ab_dem_letzten_schreiben(self):
        ab = fahren("rueckfall_entladen")
        e = ab.auswerten("rueckfall_entladen", flach(440, 60), still=stufen((290, 440), (320, 1500)), seit_s=10.0)
        self.assertEqual((e["rueckfall"], e["zeit_s"]), ("faellt_zurueck", 300))

    def test_zu_frueh(self):
        """Ein Lastrückgang auf 500 W für zwei Minuten ist weder „Entladen“ noch ein Rückfall."""
        ab = fahren("rueckfall_entladen")
        e = ab.auswerten("rueckfall_entladen", flach(500, 60), still=stufen((60, 500), (90, 1500)), seit_s=7.0)
        self.assertEqual((e["rueckfall"], e["grund"], e["zeit_s"]), ("nicht_gemessen", "zu_frueh", 67))
        d = speichern(protokoll(ab))
        self.assertEqual(TE.rueckfall_urteil(d, RAHMEN, "entladen"), "nicht_gemessen")
        self.assertIsNone(d["sma"]["rueckfall"]["entladen"]["zeit_s"])


    def test_regelte_schon_am_anfang(self):
        """Entlud der Akku gleich nach dem letzten Schreiben, was das Haus braucht, hielt ihn kein Befehl. Fällt die Last
        später auf 500 W und steigt wieder, ist das kein Rückfall."""
        still = stufen((30, 1500), (200, 1500), (260, 500), (300, 1500))
        ab = fahren("rueckfall_entladen")
        self.assertIsNone(ab.zurueckgefallen("rueckfall_entladen", still))
        for m, erwartet in ((still[:3], True), (still[:2], False), (still, True), ([], False),
                            (stufen((10, 440), (40, 1500)), True), (stufen((20, 440), (50, 1500)), False)):
            self.assertIs(ab.regelte_sofort("rueckfall_entladen", m), erwartet, m[:5])
            self.assertFalse(ab.regelte_sofort("rueckfall_laden", m))
        for m in (still, still[:3], stufen((10, 440), (40, 1500))):
            e = fahren("rueckfall_entladen").auswerten("rueckfall_entladen", flach(440, 60), still=m, danach=flach(1500, 60))
            self.assertEqual((e["rueckfall"], e["grund"], e.get("zeit_s")), ("nicht_gemessen", "regelte_sofort", None))
        e = fahren("rueckfall_entladen").auswerten("rueckfall_entladen", flach(1500, 60), still=still,
                                                   danach=flach(1500, 60))
        self.assertEqual((e["rueckfall"], e["ergebnis"], e["grund"]), ("nicht_gemessen", "folgt_nicht", None))

    def test_widerspruch_zwischen_laden_und_entladen(self):
        """Ein Rückfall hängt an der eingestellten Zeit, nicht an der Richtung. Kommt er nur einmal, war es ein anderes
        Programm: Der zählt nicht, „fällt nicht zurück“ schon."""
        for bleibt, w, faellt in (("rueckfall_entladen", 440, "rueckfall_laden"),
                                  ("rueckfall_laden", -563, "rueckfall_entladen")):
            for mit_nachtrag in (True, False):
                ab = fahren(mess={bleibt: {"still": flach(w, STILL)}})
                self.assertEqual(ab.eintraege[faellt]["rueckfall"], "faellt_zurueck")
                if mit_nachtrag:
                    self.assertEqual(ab.nachtrag(), [faellt])
                    e = ab.eintraege[faellt]
                    self.assertEqual((e["rueckfall"], e["grund"]), ("nicht_gemessen", "widerspricht_sich"))
                    self.assertEqual(ab.nachtrag(), [])
                d = speichern(protokoll(ab))
                self.assertEqual([TE.rueckfall_urteil(d, RAHMEN, T2.RUECKFAELLE[n]) for n in (bleibt, faellt)],
                                 ["faellt_nicht_zurueck", "nicht_gemessen"], (bleibt, mit_nachtrag))


class Automatik(unittest.TestCase):
    """Schritt 7: einmal „Automatik offen“, regelt er wieder selbst, und gibt es dabei einen Leistungsstoß?"""

    def eintrag(self, w, vorlauf=1500.0, fein=GUT["automatik"]["fein"]):
        ab = fahren("automatik", vorlauf=vorlauf)
        return ab, ab.auswerten("automatik", flach(w, S, 20), fein=fein)

    def test_urteil(self):
        for w, erwartet, grund in ((650, "folgt", None), (1500, "folgt", None), (530, "folgt_nicht", "offen_klein"),
                                   (430, "folgt_nicht", "offen_klein"), (50, "folgt_nicht", "offen_null"),
                                   (0, "folgt_nicht", "offen_null"), (-50, "folgt_nicht", "offen_null")):
            for vorlauf in (800.0, 1500.0):
                self.assertEqual(SG.urteil("automatik", vorlauf, [w] * 6, {})[:2], (erwartet, grund))  # wie in Teil 1
                ab, e = self.eintrag(w, vorlauf)
                self.assertEqual((e["ergebnis"], e["grund"], e["mittel_w"]), (erwartet, grund, w))
                d = speichern(protokoll(ab))
                self.assertIs(TE.belegt(d, RAHMEN, "frei_entladen"), erwartet == "folgt")
                self.assertEqual(gespeichert(d, "frei_entladen"), erwartet)
        for w in (51, 300, 429, 531, 649):  # so viel braucht das Haus auch einmal
            ab, e = self.eintrag(w)
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "gefallen"), w)
            self.assertFalse(TE.belegt(speichern(protokoll(ab)), RAHMEN, "frei_entladen"))

    def test_verbrauch_um_500_watt_ist_keine_grenze(self):
        """Eine Grenze von 500 W hält still. Schaltet der Backofen ab, trifft der Verbrauch sie nur im Median."""
        def urteil(messungen):
            e = fahren("automatik").auswerten("automatik", messungen, fein=GUT["automatik"]["fein"])
            return e["ergebnis"], e["grund"]
        grenze = ("folgt_nicht", "offen_klein")
        self.assertEqual(urteil([(t, 460 + (30 if t % 20 else -30)) for t, _w in flach(0, S, 20)]), grenze)
        # langsam von 3000 W Laden herauf: Der Anfang zählt weder für die Streuung noch für den Median
        self.assertEqual(urteil([(t, min(440.0, -3000 + 55 * t)) for t, _w in flach(0, S, 20)]), grenze)
        for was, m in (("streut", [(t, 465 + (31 if t % 20 else -31)) for t, _w in flach(0, S, 20)]),
                       ("vorher mehr", [*flach(1500, 60, 20), *flach(480, S, 60)]),
                       ("zwischendurch mehr", [(t, 700.0 if t == 70 else 480.0) for t, _w in flach(0, S, 20)]),
                       ("zu wenige", [(t, 480.0 if t >= 100 else None) for t, _w in flach(0, S, 20)])):
            self.assertEqual(urteil(m)[0], "nicht_pruefbar", was)

    def test_laden_ist_keine_sperre(self):
        """Lädt er nach „Automatik offen“ mit den zuletzt befohlenen 3000 W, hält er den Befehl noch; sonst ist es die
        Sonne, und über „offen“ sagt es nichts."""
        for w, hoch, erwartet in ((-3060, True, ("folgt_nicht", "haelt_noch")), (-2850, True, ("folgt_nicht", "haelt_noch")),
                                  (-2800, True, ("nicht_pruefbar", "laedt")), (-51, True, ("nicht_pruefbar", "laedt")),
                                  (-1500, True, ("nicht_pruefbar", "laedt")), (-3060, False, ("nicht_pruefbar", "laedt"))):
            ab = fahren("automatik", hoch=hoch)
            e = ab.auswerten("automatik", flach(w, S, 20), fein=[])
            self.assertEqual((e["ergebnis"], e["grund"]), erwartet, (w, hoch))
            self.assertEqual(gespeichert(speichern(protokoll(ab)), "frei_entladen"), erwartet[0])

    def test_zeiten_beider_reihen(self):
        """Die Feinmessung zählt nie zum Median, wenn danach noch gemessen wurde; sonst zählt, was ``messungen`` hat."""
        ab = fahren("automatik")
        drei = [(0.0, 1500.0), (10.0, 1500.0), (15.0, 1500.0)]
        self.assertEqual(ab.auswerten("automatik", [(1.0, -3000.0), (2.0, -3000.0), *flach(1500, 60, 30)],
                                      fein=[(0.0, -3000.0)])["mittel_w"], 1500)
        self.assertEqual(ab.auswerten("automatik", drei, fein=[(0.0, -3000.0)])["mittel_w"], 1500)
        self.assertEqual(ab.auswerten("automatik", drei)["grund"], "keine_messung")

    def test_spitze(self):
        for fein, erwartet in (([(0.0, -3060.0), (2.0, 900.0), (4.0, 1500.0)], -3060),
                               ([(0.0, -500.0), (2.0, 4200.0)], 4200)):
            self.assertEqual(self.eintrag(1500, fein=fein)[1]["spitze_w"], erwartet)

    def test_laeuft_immer(self):
        nichts = {n: {"messungen": flach(0), "still": flach(0, STILL), "danach": flach(0, 60)} for n in T2.SCHRITTE}
        ab = fahren("automatik", mess=nichts, hoch=False, entladen=False)
        s = ab.schritt("automatik")
        self.assertEqual((s.satz, s.einmal, s.ergebnis), (OFFEN, True, None))


class Speicher(unittest.TestCase):
    def test_alles_folgt(self):
        d = speichern(protokoll(fahren()))
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, RAHMEN, b)}, {"netzladen", "frei_entladen"})
        self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), 3000)
        self.assertEqual((TE.rueckfall(d, RAHMEN, "netzladen"), TE.rueckfall(d, RAHMEN, "entladen")), (300, 310))
        self.assertEqual(gespeichert(d, "entladen", 500), "nicht_pruefbar")
        self.assertEqual(d["sma"]["befehle"]["entladen"]["500"]["grund"], "wie_grenze")
        self.assertEqual(TE.befund(d, RAHMEN, "T1"), "wirkt_sofort")
        self.assertIsNone(TE.offen(d, RAHMEN))
        e = d["sma"]["befehle"]["netzladen"]
        self.assertEqual([(w, e[w]["gemessen_w"], e[w]["teil"]) for w in ("500", "1500", "3000")],
                         [("500", -563, 2), ("1500", -1560, 2), ("3000", -3060, 2)])

    def test_hoechste_leistung(self):
        def mit(name, w):
            d = speichern(protokoll(fahren(mess={name: {"messungen": flach(w, 90)}})))
            return TE.hoechste_leistung(d, RAHMEN, "netzladen")
        self.assertEqual(mit("netzladen_3000", 0), 1500)
        self.assertEqual(mit("netzladen_3000", -1500), 1500)
        self.assertIsNone(mit("netzladen_1500", 0))  # dann sind auch die 500 W nicht belegt
        self.assertEqual(mit("netzladen_1500", -800), 500)
        self.assertIsNone(mit("netzladen", 0))

    def test_schritt_3_traegt_netzladen_nicht_noch_einmal_ein(self):
        """Lud er in Schritt 3 nicht, widerlegt das den Befehl aus Schritt 1 nicht."""
        d = speichern(protokoll(fahren(mess={"rueckfall_laden": {"messungen": flach(0, 60), "still": flach(0, STILL)}})))
        self.assertTrue(TE.belegt(d, RAHMEN, "netzladen"))

    def test_nur_die_vereinbarten_felder(self):
        """``ergebnisse`` liest nur, was im Protokoll steht: auch nach dem Weg durch JSON, ohne alles Übrige."""
        for mess in ({}, {"netzladen": {"messungen": flach(0, 60)}}, {"automatik": {"messungen": flach(0)}},
                     {"rueckfall_laden": {"still": flach(-563, STILL)}}):
            p = protokoll(fahren(mess=mess))
            knapp = json.loads(json.dumps([{k: e[k] for k in FELDER if k in e} for e in p]))
            self.assertEqual(speichern(knapp), speichern(p))

    def test_leer(self):
        for prot in ([], [abbruch("vorlauf", "last_klein")], [abbruch("vorlauf", "knopf")]):
            lauf = T2.ergebnisse(prot, {"akku_w_vorlauf": 1500.0})
            self.assertEqual((lauf.teil, len(lauf.ergebnisse), len(lauf.rueckfaelle), len(lauf.befunde), lauf.offen),
                             (2, 0, 0, 0, None))


class Abbruch(unittest.TestCase):
    MIT_BEFEHL = {"netzladen": ("netzladen", 500), "netzladen_1500": ("netzladen", 1500),
                  "netzladen_3000": ("netzladen", 3000), "automatik": ("frei_entladen", 0)}

    def lauf(self, schritt, grund, ausnahme=None):
        return speichern([*protokoll(fahren(schritt)), abbruch(schritt, grund, ausnahme)])

    def test_nichts_neu_belegt(self):
        """In jedem Schritt: Belegt ist danach höchstens, was es ohne den Abbruch schon war."""
        for schritt in T2.SCHRITTE:
            davor = speichern(protokoll(fahren(schritt)))
            for grund, code in (("knopf", None), ("schreiben_abgelehnt", 4), ("schreiben_abgelehnt", 6),
                                ("lesefehler", None)):
                d = self.lauf(schritt, grund, code)
                with self.subTest(schritt, grund=grund, code=code):
                    for b in TE.BEFEHLE:
                        self.assertLessEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                        self.assertEqual(TE.rueckfall(d, RAHMEN, b), TE.rueckfall(davor, RAHMEN, b), b)
                        if code != 4:  # sagt nichts über den SMA, nimmt also auch nichts weg
                            self.assertEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                            self.assertEqual(TE.hoechste_leistung(d, RAHMEN, b), TE.hoechste_leistung(davor, RAHMEN, b))
                    self.assertEqual(TE.befund(d, RAHMEN, "T1"), TE.befund(davor, RAHMEN, "T1"))
                    self.assertIsNone(gespeichert(d, "entladen_sperren"))

    def test_laufender_befehl(self):
        for schritt, (befehl, watt) in self.MIT_BEFEHL.items():
            for grund, code, folgt_nicht in (
                    ("schreiben_abgelehnt", 2, True), ("schreiben_abgelehnt", 4, True), ("schreiben_abgelehnt", 5, False),
                    ("schreiben_abgelehnt", 6, False), ("leistung_zu_hoch", None, True), ("knopf", None, False),
                    ("neuladen", None, False), ("ladestand_abbruch", None, False)):
                if schritt == "automatik" and grund == "leistung_zu_hoch":
                    continue  # gibt es nur beim Laden und Entladen
                urteil = gespeichert(self.lauf(schritt, grund, code), befehl, watt)
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertIn(urteil, ("folgt_nicht",) if folgt_nicht else ("nicht_pruefbar", None))

    def test_schritt_3_widerlegt_netzladen(self):
        """Lehnt das Gerät dort 500 W ab oder lädt mit viel mehr, bleibt das „folgt“ aus Schritt 1 nicht stehen. Ein Abbruch
        in Schritt 4 oder 7 sagt über das Netzladen nichts."""
        for schritt, grund, code, belegt in (
                ("rueckfall_laden", "schreiben_abgelehnt", 2, False), ("rueckfall_laden", "leistung_zu_hoch", None, False),
                ("rueckfall_laden", "knopf", None, True), ("rueckfall_laden", "schreiben_abgelehnt", 6, True),
                ("rueckfall_entladen", "schreiben_abgelehnt", 2, True), ("automatik", "schreiben_abgelehnt", 2, True)):
            with self.subTest(schritt, grund=grund, code=code):
                self.assertIs(TE.belegt(self.lauf(schritt, grund, code), RAHMEN, "netzladen"), belegt)

    def test_hoechste_leistung(self):
        for schritt, erwartet in (("netzladen", None), ("netzladen_1500", 500), ("netzladen_3000", 1500),
                                  ("automatik", 3000)):
            d = self.lauf(schritt, "schreiben_abgelehnt", 2)
            self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), erwartet, schritt)

    def test_1500_viel_zu_hoch(self):
        """Lädt er bei 1500 W mit weit mehr, folgt er nicht, und die 500 W davor sind auch nicht belegt."""
        d = self.lauf("netzladen_1500", "leistung_zu_hoch")
        self.assertFalse(TE.belegt(d, RAHMEN, "netzladen"))
        self.assertIsNone(TE.rueckfall(d, RAHMEN, "netzladen"))
        self.assertIsNone(TE.befund(d, RAHMEN, "T1"))
        self.assertEqual(TE.hoechste_leistung(self.lauf("netzladen_3000", "leistung_zu_hoch"), RAHMEN, "netzladen"), 1500)

    def test_eigener_eintrag_zaehlt(self):
        """Der Abbruch kam erst nach dem Urteil: Es bleibt."""
        d = speichern([*protokoll(fahren("sperre_direkt")), abbruch("netzladen", "schreiben_abgelehnt", 4)])
        self.assertTrue(TE.belegt(d, RAHMEN, "netzladen"))


class JederLauf(unittest.TestCase):
    """Zufällige Läufe (fester Startwert): Was auch gemessen wird, geschrieben wird nur Erlaubtes, und der Speicher sagt nie
    mehr als das Protokoll."""

    WERTE = (-3700, -3000, -1500, -800, -500, -250, -200, -60, 0, 60, 150, 250, 440, 525, 600, 650, 800, 1500, 3000)

    def reihe(self, rng, dauer, ab=0):
        w = rng.choice(self.WERTE)
        if rng.random() < 0.4:
            m = stufen((rng.randrange(0, int(dauer), 10), w), (dauer, rng.choice(self.WERTE)))
            return [x for x in m if x[0] >= ab]
        return flach(w, dauer, ab)

    def einer(self, rng):
        entladen = rng.random() < 0.8
        ab = neu(hoch=rng.random() < 0.8, entladen=entladen, vorlauf=float(rng.choice((800, 1500, 4000))))
        self.ohne_nachtrag = {}
        for name in T2.SCHRITTE:
            mess = GUT[name] if rng.random() < 0.7 else {
                "messungen": self.reihe(rng, DAUER[name], 20 if name == "automatik" else 0),
                "still": self.reihe(rng, STILL), "danach": self.reihe(rng, 60),
                "fein": [(float(t), float(rng.choice(self.WERTE))) for t in range(0, 20, 2)]}
            if rng.random() < 0.2:
                mess = {**mess, "ac_w": [float(rng.choice(self.WERTE)) for _ in mess["messungen"]]}
            s, e = einer(ab, name, mess)
            self.ohne_nachtrag[name] = dict(e)
            ab.nachtrag()
            if s.ergebnis is not None:
                self.assertEqual(s.satz, {})
                continue
            self.assertEqual(SS.satz_pruefen(s.satz, 3000), s.satz)  # genau die sechs Register, nie 40723 oder 40073
            self.assertLessEqual(s.satz[EMIN], 500)
            self.assertTrue(entladen or s.satz[ART] != 2290)
        self.assertEqual((s.name, s.satz), ("automatik", OFFEN))
        return ab

    def test_zufall(self):
        rng = random.Random(20261223)
        for i in range(400):
            ab = self.einer(rng)
            e = json.loads(json.dumps(ab.eintraege))
            d = speichern(protokoll(ab))
            with self.subTest(i):
                # der Speicher sieht dasselbe, ob die Nachträge schon im Protokoll stehen oder nicht
                self.assertEqual(speichern(list(self.ohne_nachtrag.values())), d)
                self.assertEqual(ab.nachtrag(), [])
                hoechste, offen_nach_oben = None, True
                for name, watt in (("netzladen", 500), ("netzladen_1500", 1500), ("netzladen_3000", 3000)):
                    offen_nach_oben = offen_nach_oben and e[name]["ergebnis"] != "folgt_nicht"
                    if offen_nach_oben and e[name]["ergebnis"] == "folgt":
                        hoechste = watt
                self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), hoechste)
                self.assertIs(TE.belegt(d, RAHMEN, "frei_entladen"), e["automatik"]["ergebnis"] == "folgt")
                self.assertFalse(TE.belegt(d, RAHMEN, "entladen"))  # mit Last nie von der bloßen Grenze zu unterscheiden
                for b in ("laden_sperren", "entladen_sperren", "ladegrenze", "entladegrenze", "frei_laden"):
                    self.assertIsNone(gespeichert(d, b))
                for b, name in (("netzladen", "rueckfall_laden"), ("entladen", "rueckfall_entladen")):
                    r = e[name].get("rueckfall")
                    self.assertEqual(TE.rueckfall(d, RAHMEN, b), e[name]["zeit_s"] if r == "faellt_zurueck" else None)
                    self.assertIn(TE.rueckfall_urteil(d, RAHMEN, b), (r, None if r != "faellt_nicht_zurueck" else r))
                code = e["sperre_direkt"].get("code") if e["sperre_direkt"]["ergebnis"] == "gemessen" else None
                self.assertEqual(TE.befund(d, RAHMEN, "T1"), code)

    def test_ohne_messwert_kein_urteil(self):
        """Fallen alle Messungen der zweiten Hälfte aus, belegt der Schritt nichts."""
        for name in ("netzladen", "sperre_direkt", "netzladen_1500", "netzladen_3000"):
            ab = fahren(name)
            davor = speichern(protokoll(ab))
            w = GUT[name]["messungen"][-1][1]
            e = ab.auswerten(name, [(t, w if t < DAUER[name] / 2 else None) for t, _w in flach(0, DAUER[name])])
            d = speichern(protokoll(ab))
            with self.subTest(name):
                self.assertNotIn(e["ergebnis"], ("folgt", "folgt_nicht", "gemessen"))
                for b in TE.BEFEHLE:
                    self.assertEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                self.assertEqual(TE.befund(d, RAHMEN, "T1"), TE.befund(davor, RAHMEN, "T1"))


if __name__ == "__main__":
    unittest.main()
