"""SMA-Gerätetest Teil 2: der ganze Ablauf gegen den Nachbau dev/nachbau/sma_wr/server.py – was er Runde für Runde schreibt,
jede denkbare Antwort des Wechselrichters, jeder Abbruch, und was danach im Speicher steht. Zeiten wie am Gerät, auf einer
Uhr, die springt (``ablauf_teil2``):

    python3 -m unittest discover -s tests -p "test_sma_teil2_ablauf.py" -v
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from types import SimpleNamespace
import unittest
from unittest import mock

from ablauf_teil2 import (GS, KG, S2, SG, SL, TE, Ablauf, Lauf, folge, folge_bis_abbruch, knopf, laufen, nachbau, nur_neu,
                          obergrenzen, weg)

ART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL, SOC = 41259, 40793, 40795, 40797, 40799, 40801, 30845
OFFEN_W, LAST_W, SCHRITT_S, RUECKFALL_S, NACHLAUF_S = 10000, 1500, 60, 100, 120


def automatik(entladen_max: int) -> list[tuple[int, int]]:
    return [(ART, 1438), (LADEN_MIN, 0), (ENTLADEN_MIN, 0), (LADEN_MAX, OFFEN_W), (ENTLADEN_MAX, entladen_max),
            (NETZ_ZIEL, 0)]


def netzladen(w: int) -> list[tuple[int, int]]:
    """Erst die Leistung, dann die Betriebsart: So lädt er nie mit offener Grenze."""
    return [(LADEN_MAX, w), (LADEN_MIN, w), (ART, 2289), (ENTLADEN_MIN, 0), (ENTLADEN_MAX, OFFEN_W), (NETZ_ZIEL, 0)]


OFFEN, SPERRE = automatik(OFFEN_W), automatik(0)
ENTLADEN = [(ENTLADEN_MAX, 500), (ENTLADEN_MIN, 500), (ART, 2290), (LADEN_MIN, 0), (LADEN_MAX, OFFEN_W), (NETZ_ZIEL, 0)]
SCHRITTE = ("netzladen", "sperre_direkt", "rueckfall_laden", "rueckfall_entladen", "netzladen_1500", "netzladen_3000",
            "automatik")
GANZ = [
    ("netzladen", netzladen(500)),
    ("sperre_direkt", SPERRE),
    ("rueckfall_laden", netzladen(500)),
    ("rueckfall_entladen", ENTLADEN),
    ("netzladen_1500", netzladen(1500)),
    ("netzladen_3000", netzladen(3000)),
    ("automatik", OFFEN),
]
OPTIONEN = {"wr_typ": "sma", "wr_anlage": 4711, "smt_erlaubt": True, "smt_bestaetigt": True, "smt_netzladen": True,
            "smt_entladen": True, "smt_rueckfall": RUECKFALL_S, "smt_schritt": SCHRITT_S, "smt_hoch": True}
PROBE = {"modell": "STP Smart Energy", "werte": {"geraetetyp": 19048, "firmware": "0x04082704", "rueckfall_art": 2507}}


class Nachbau(nachbau("sma_wr")):
    def last(self, w: int) -> None:
        """Akku-Leistung, wenn er selbst regelt (plus = entladen)."""
        self.werte.update({31393: max(0, -w), 31395: max(0, w)})


class SmaLauf(Ablauf):
    """Ein Lauf gegen den SMA und was für jeden gilt."""

    erlaubt = (ART, LADEN_MIN, LADEN_MAX, ENTLADEN_MIN, ENTLADEN_MAX, NETZ_ZIEL)

    def lauf(self, stellen=None, *, last=LAST_W, mit_speicher=True, rahmen=None, fehler=False, teil=2, danach=None,
             **options) -> Lauf:
        def alles(nb, gt, wr):
            nb.rueckfall_s = float(RUECKFALL_S)
            nb.last(last)
            if stellen is not None:
                stellen(nb, gt, wr)
        o = {**OPTIONEN, **options}
        return self.immer(laufen(
            Nachbau, GS.GeraetetestSma, "sma", 3, o, PROBE,
            rahmen or TE.rahmen_sma({"zustand": "bestanden", **PROBE}, o["wr_anlage"]), alles, mit_speicher, teil,
            danach), fehler)

    def fertig(self, stellen=None, **kw) -> Lauf:
        x = self.lauf(stellen, **kw)
        self.assertEqual((x.gruende, x.gt.zustand), ([], "fertig"), x.gt.protokoll)
        self.assertEqual(tuple(p["schritt"] for p in x.gt.protokoll), SCHRITTE)
        self.assertEqual(x.rueckwege(), [])
        self.assertEqual(x.nb.geschrieben_werte[-6:], OFFEN)
        self.assertEqual(len([r for r in x.nb.im_schritt("automatik") if r.versuche]), 1)
        if x.speicher is not None:
            self.gespeichert(x)
        return x

    def urteil(self, x: Lauf, befehl: str, watt: int = 0):
        """Was der Speicher über einen Befehl weiß."""
        return x.speicher.daten.get("sma", {}).get("befehle", {}).get(befehl, {}).get(str(watt), {}).get("urteil")


@nur_neu
class SmaTeil2(SmaLauf):
    # ---- die ganze Folge ---------------------------------------------------------------------------------------------

    def test_ganze_folge(self):
        hoechste = []
        x = self.fertig(lambda nb, _g, _w: nb.bei.append(("netzladen_1500", 1, lambda: hoechste.append(nb.zwang_max_w))))
        self.assertEqual(S2.SCHRITTE, SCHRITTE)
        self.assertEqual(folge(x.nb.runden), GANZ)
        self.assertEqual((hoechste, x.nb.zwang_max_w), ([500.0], 3000.0))  # auch zwischen zwei Registern nie mehr
        for name, _satz in GANZ:
            self.abstaende(x.nb.im_schritt(name))
        self.abstaende(x.nb.im_schritt("netzladen") + x.nb.im_schritt("sperre_direkt"))  # die Sperre folgt ohne Pause
        for name in ("rueckfall_laden", "rueckfall_entladen"):  # eine Minute schreiben, dann nur noch zusehen
            schreibt = [bool(r.versuche) for r in x.nb.im_schritt(name)]
            self.assertEqual(schreibt, sorted(schreibt, reverse=True))
            self.assertIn(sum(schreibt), (6, 7))
        self.assertEqual((x.gt.attribute()["schritte"], x.gt.attribute()["teil"]), (7, 2))
        json.dumps(x.gt.attribute())

    def test_am_ende_kurz_genau_hinsehen(self):
        """Nach „Automatik offen“ 20 s lang alle 2 s nur die Leistung, in einer Verbindung: So entgeht ihm keine Spitze."""
        def stellen(nb, _g, _w):
            def spitze():
                nb.last(2600)
                asyncio.get_running_loop().call_later(8, nb.last, LAST_W)
            nb.nach_schreiben.append(("automatik", NETZ_ZIEL, spitze))
        x = self.fertig(stellen)
        fein = [r for r in x.nb.im_schritt("automatik") if r.gelesen.count(31395) >= 6]
        self.assertEqual(len(fein), 1)
        self.assertGreaterEqual(fein[0].gelesen.count(31393), 6)
        self.assertEqual(x.eintrag("automatik")["spitze_w"], 2600)
        self.codes(x, {"automatik": ("ergebnis", "folgt")})

    def test_spitze_gleich_nach_dem_schreiben(self):
        """Sie dauert keine 2 s und ist vorbei, bevor die zweite Verbindung steht: Dann zeigt sie die, die schrieb."""
        def stellen(nb, _g, _w):
            def spitze():
                nb.last(2600)
                asyncio.get_running_loop().call_later(1.8, nb.last, LAST_W)
            nb.nach_schreiben.append(("automatik", NETZ_ZIEL, spitze))
        x = self.fertig(stellen)
        self.assertEqual(x.eintrag("automatik")["spitze_w"], 2600)
        self.assertEqual(x.eintrag("automatik")["verlauf_fein_w"][:2], [2600, LAST_W])

    def test_hoechste_ladeleistung_je_schritt(self):
        """Jede Verbindung darf nur so viel laden, wie ihr Schritt braucht."""
        merken, gts = {}, []
        with obergrenzen(GS, lambda: gts[0], merken):
            self.fertig(lambda _nb, gt, _w: gts.append(gt))
        self.assertEqual(merken, {s: {{"netzladen_1500": 1500, "netzladen_3000": 3000}.get(s, 500)} for s in SCHRITTE})

    def test_logbuch_mit_eigenen_texten(self):
        """Ein Rückfall heißt beim SMA so wie in seinen eigenen Texten, nicht wie beim Kostal."""
        x = self.fertig()
        zeilen = [z for z in x.log if S2.text("faellt_zurueck") in z]
        self.assertEqual(len(zeilen), 2, x.log)
        self.assertNotEqual(S2.text("faellt_zurueck"), KG.text("faellt_zurueck"))

    def test_ergebnisse_im_speicher(self):
        x = self.fertig()
        d, r = x.speicher.daten, x.rahmen
        self.codes(x, {"netzladen": ("ergebnis", "folgt"), "sperre_direkt": ("code", "wirkt_sofort"),
                       "rueckfall_laden": ("rueckfall", "faellt_zurueck"),
                       "rueckfall_entladen": ("rueckfall", "faellt_zurueck"),
                       "netzladen_1500": ("ergebnis", "folgt"), "netzladen_3000": ("ergebnis", "folgt"),
                       "automatik": ("ergebnis", "folgt")})
        self.assertEqual((TE.befund(d, r, "T1"), TE.hoechste_leistung(d, r, "netzladen")), ("wirkt_sofort", 3000))
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, r, b)}, {"netzladen", "frei_entladen"})
        for befehl in ("netzladen", "entladen"):  # gemessen ab dem letzten Schreiben, im Raster von 10 s
            self.assertIn(TE.rueckfall(d, r, befehl), range(RUECKFALL_S, RUECKFALL_S + 16))
        for name, ab_w in (("rueckfall_laden", 100), ("rueckfall_entladen", 650)):  # ein Satz schreibt sich in rund 3 s
            nach = x.rueckfall_nach(name, ab_w)
            self.assertTrue(nach - 5 <= x.eintrag(name)["zeit_s"] <= nach + 3, (name, x.eintrag(name)["zeit_s"], nach))
        for s in ("rueckfall_laden", "rueckfall_entladen"):  # hört auf zu warten, sobald er regelt
            self.assertLess(x.dauer(s), SCHRITT_S + RUECKFALL_S + 60)
        self.assertIsNone(self.urteil(x, "entladen_sperren"))  # der Befund T1 ist kein Urteil über den Befehl
        for name in ("netzladen_1500", "netzladen_3000"):
            self.assertLessEqual(x.eintrag(name)["anlauf_s"], 15)

    def test_ohne_speicher_genauso(self):
        laeufe = [self.fertig(mit_speicher=m) for m in (True, False)]
        ohne_zeit = [[{k: v for k, v in p.items() if k != "zeit"} for p in x.gt.protokoll] for x in laeufe]
        self.assertEqual(ohne_zeit[0], ohne_zeit[1])
        self.assertEqual(folge(laeufe[1].nb.runden), GANZ)

    def test_zeiten_kuerzbar(self):
        """Der Ablauf liest seine Zeiten erst unterwegs aus den Modulen – nichts davon steht noch einmal fest im Code."""
        def kurz(nb, gt, _wr):
            nb.rueckfall_s, gt.rueckfall_s, gt.schritt_s = 10.0, 10, 9
        original = SL.Leser.__init__  # der Schreiber erbt ihn

        def schnell(selbst, *a, **kw):
            original(selbst, *a, **{**kw, "abstand_s": 0})
        with mock.patch.multiple(SG, NACHSCHREIBEN_S=1, VORLAUF_S=3, NACHLAUF_S=12), \
                mock.patch.multiple(S2, ZWANG_S=6, HOCH_S=9, FEIN_S=2, FEIN_TAKT_S=0.2, DANACH_S=6, SCHRITT_MIN_S=9), \
                mock.patch.object(SL.Leser, "__init__", schnell):
            x = self.fertig(kurz)
        self.assertEqual(folge(x.nb.runden), GANZ)
        self.assertLess(x.dauer_s, 3 + 6 + 9 + 2 * (6 + 10 + 12) + 3 * 9 + 20)

    # ---- was der SMA antworten kann ----------------------------------------------------------------------------------

    def test_t1_laedt_nach_der_sperre_weiter(self):
        x = self.fertig(lambda nb, _g, _w: nb.setzen(laedt_nach_sperre=True))
        self.codes(x, {"sperre_direkt": ("code", "laedt_weiter"), "rueckfall_laden": ("rueckfall", "faellt_zurueck")})
        self.assertEqual(TE.befund(x.speicher.daten, x.rahmen, "T1"), "laedt_weiter")
        self.assertIsNone(self.urteil(x, "entladen_sperren"))
        self.assertEqual(folge(x.nb.runden), GANZ)

    def test_kein_rueckfall(self):
        """Weder aus Laden noch aus Entladen: 2.0 hebt die Vorgabe jedes Mal selbst auf und steigert die Leistung nicht."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(zwang_bleibt=True))
        self.codes(x, {"rueckfall_laden": ("rueckfall", "faellt_nicht_zurueck"),
                       "rueckfall_entladen": ("rueckfall", "faellt_nicht_zurueck"),
                       "netzladen_1500": ("grund", "kein_rueckfall"), "netzladen_3000": ("grund", "kein_rueckfall")})
        self.assertEqual(folge(x.nb.runden), [GANZ[0], GANZ[1], GANZ[2], ("rueckfall_laden", OFFEN), GANZ[3],
                                              ("rueckfall_entladen", OFFEN), GANZ[6]])
        for name in ("rueckfall_laden", "rueckfall_entladen"):
            schreibend = [r for r in x.nb.im_schritt(name) if r.geschrieben]
            self.assertEqual([r.geschrieben == OFFEN for r in schreibend].count(True), 1)
            self.assertGreaterEqual(schreibend[-1].zeit - schreibend[-2].zeit, RUECKFALL_S + NACHLAUF_S - 15)
        d, r = x.speicher.daten, x.rahmen
        for befehl in ("netzladen", "entladen"):
            self.assertEqual((TE.rueckfall_urteil(d, r, befehl), TE.rueckfall(d, r, befehl)), ("faellt_nicht_zurueck", None))

    def test_anderes_programm_schreibt_einmal_offen(self):
        """In Schritt 3, bei einem SMA, der von selbst nie aufhört: Dort sah es nach Rückfall aus. Schritt 4 widerlegt das,
        und mehr als 500 W versucht der Lauf dann nicht."""
        def stellen(nb, _g, _w):
            nb.setzen(zwang_bleibt=True)
            nb.bei.append(("rueckfall_laden", 15, lambda: nb.fenster.update(dict(OFFEN))))
        x = self.fertig(stellen)
        self.codes(x, {"rueckfall_laden": ("grund", "widerspricht_sich"),
                       "rueckfall_entladen": ("rueckfall", "faellt_nicht_zurueck"),
                       "netzladen_1500": ("grund", "kein_rueckfall"), "netzladen_3000": ("grund", "kein_rueckfall")})
        self.assertGreater(x.eintrag("rueckfall_laden")["zeit_s"], SG.ZU_FRUEH * RUECKFALL_S)
        d, r = x.speicher.daten, x.rahmen
        self.assertEqual([TE.rueckfall_urteil(d, r, b) for b in ("netzladen", "entladen")],
                         ["nicht_gemessen", "faellt_nicht_zurueck"])
        self.assertEqual(x.nb.zwang_max_w, 500.0)
        self.assertEqual(len([z for z in x.log if S2.text("widerspricht_sich") in z]), 1)

    def test_entladen_regelt_schon_am_anfang_der_stille(self):
        """Der Verbrauch lag beim Schreiben zufällig bei 480 W und springt dann auf 1500: Auf einen Rückfall wartet der Lauf
        nicht mehr, er hebt die Vorgabe auf und macht weiter."""
        def stellen(nb, _g, _w):
            nb.nur_in("rueckfall_entladen", "netzladen_1500", folgt_nicht=True)
            nb.bei += [("rueckfall_entladen", n, lambda w=w: nb.last(w)) for n, w in ((1, 480), (8, LAST_W))]
        x = self.fertig(stellen)
        self.codes(x, {"rueckfall_entladen": ("grund", "regelte_sofort"), "netzladen_1500": ("ergebnis", "folgt")})
        self.assertEqual(x.eintrag("rueckfall_entladen")["rueckfall"], "nicht_gemessen")
        self.assertEqual(folge(x.nb.runden), [*GANZ[:4], ("rueckfall_entladen", OFFEN), *GANZ[4:]])
        self.assertLess(x.dauer("rueckfall_entladen"), SCHRITT_S + 40 + S2.DANACH_S)

    def test_teil_1_offen_klein_nur_bei_fester_leistung(self):
        """Schaltet der Backofen in Schritt 1 ab, liegt der Akku auch einmal bei 480 W. Nur wer dort festliegt, hängt an
        einer Grenze; den ließe auch Teil 2 so zurück, darum startet er dann nicht."""
        x = self.lauf(lambda nb, _g, _w: nb.bei.append(("automatik", 5, lambda: nb.last(480))), teil=1, smt_schritt=120)
        self.codes(x, {"automatik": ("grund", "gefallen")})
        self.assertEqual((x.gt.zustand, S2.offen_sperrt(x.speicher.daten, x.rahmen)), ("fertig", False))
        for schritt_s in (30, 60, 120):
            x = self.lauf(lambda nb, _g, _w: nb.setzen(geraet_max_w=440.0), teil=1, smt_schritt=schritt_s)
            self.abgebrochen(x, "automatik", "offen_klein")
            self.assertEqual((x.rueckwege(), S2.offen_sperrt(x.speicher.daten, x.rahmen)), ([], True))

    def test_teil_1_mit_kurzem_schritt(self):
        x = self.lauf(lambda nb, _g, _w: nb.nur_in("entladen_sperren", "zurueck", folgt_nicht=True), teil=1,
                      smt_schritt=30)
        self.codes(x, {n: ("ergebnis", "folgt_nicht") for n in ("entladen_sperren", "grenzen", "netzladen", "entladen")})
        self.assertEqual([self.urteil(x, b, w) for b, w in (("entladen_sperren", 0), ("entladegrenze", 0),
                                                            ("netzladen", 500), ("entladen", 500))], ["nicht_pruefbar"] * 4)

    def test_offen_ist_null(self):
        """Der Wert für „offen“ wirkt als Sperre: Nach „Automatik offen“ steht der Akku, obwohl die Last da ist. Wie in Teil
        1 hört er dann auf, ohne diesen Wert noch einmal zu schreiben."""
        x = self.lauf(lambda nb, _g, _w: nb.setzen(offen_ist_null=True))
        self.abgebrochen(x, "automatik", "offen_null")
        self.assertEqual((x.rueckwege(), x.gt.protokoll[-1]["rueckweg"]), ([], "gesperrt"))
        self.codes(x, {"automatik": ("ergebnis", "folgt_nicht")})
        self.assertEqual(self.urteil(x, "frei_entladen"), "folgt_nicht")

    def test_offen_sperrt_laut_teil_1(self):
        """Dann ließe Teil 2 den Akku am Ende gesperrt zurück: Er startet gar nicht."""
        def stellen(_nb, _g, wr):
            lauf = TE.Lauf(1, (TE.Ergebnis("frei_entladen", "folgt_nicht", "offen_null"),))
            wr.speicher.daten = TE.uebernehmen({}, wr.rahmen(), lauf, datetime.now(timezone.utc))
        x = self.lauf(stellen)
        self.assertEqual((x.gruende, x.nb.schreiben), (["offen_sperrt"], []))
        x = self.lauf(stellen, teil=1)
        self.assertEqual(x.gruende, [])

    def test_laedt_aus_der_sonne(self):
        """Der Akku lädt mit 500 W, aber nicht aus dem Netz: kein Beleg, und nichts wird gesteigert."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(sonne_w=400.0))
        self.codes(x, {"netzladen": ("grund", "kein_bezug"), "netzladen_1500": ("grund", "vorher_nicht_gefolgt")})
        self.assertEqual(self.urteil(x, "netzladen", 500), "nicht_pruefbar")

    def test_ac_leistung_nicht_lesbar(self):
        """Dann zählt nur die Akku-Leistung, und das steht dabei."""
        x = self.fertig(lambda nb, _g, _w: nb.werte.pop(30775))
        self.codes(x, {"netzladen": ("vermerk", "ohne_ac"), "netzladen_3000": ("ergebnis", "folgt")})
        self.assertEqual(len([z for z in x.log if S2.text("ohne_ac") in z]), 4)  # jeder Schritt, der lädt

    def test_folgt_1500_watt_nicht(self):
        """Dann waren auch die 500 W davor vielleicht nur die Sonne: Das Urteil wird sofort zurückgenommen."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("netzladen_1500", "automatik", kein_netzladen=True))
        self.codes(x, {"netzladen": ("grund", "mehr_folgte_nicht"), "netzladen_1500": ("ergebnis", "folgt_nicht"),
                       "rueckfall_laden": ("rueckfall", "nicht_gemessen"),
                       "sperre_direkt": ("grund", "nicht_gegengeprueft")})
        nach = [i for i, z in enumerate(x.log) if SG.text("nachgeprueft") in z]
        self.assertEqual(len(nach), 3, x.log)
        self.assertLess(nach[-1], next(i for i, z in enumerate(x.log) if f"„{S2.text('automatik')}“" in z))
        self.assertIsNone(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"))

    # ---- einzelne Schritte -------------------------------------------------------------------------------------------

    def test_entladen_500_beweist_nichts(self):
        """Bei 1500 W Last sieht „entlädt mit 500 W“ genauso aus wie „höchstens 500 W“, auch wenn er wirklich folgt."""
        for nur_grenze in (False, True):
            with self.subTest(nur_grenze=nur_grenze):
                x = self.fertig(lambda nb, _g, _w, g=nur_grenze: nb.setzen(entladen_nur_grenze=g))
                self.codes(x, {"rueckfall_entladen": ("grund", "wie_grenze")})
                self.assertEqual(self.urteil(x, "entladen", 500), "nicht_pruefbar")
                self.assertIsNotNone(TE.rueckfall(x.speicher.daten, x.rahmen, "entladen"))

    def test_entladen_nicht_befolgt_kein_abbruch(self):
        """1500 W, obwohl 500 W befohlen sind: Das ist die Last von vorher und kein Grund, abzubrechen."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("rueckfall_entladen", "netzladen_1500", folgt_nicht=True))
        self.codes(x, {"rueckfall_entladen": ("ergebnis", "folgt_nicht"), "netzladen_1500": ("ergebnis", "folgt"),
                       "netzladen_3000": ("ergebnis", "folgt"), "automatik": ("ergebnis", "folgt")})
        self.assertEqual(self.urteil(x, "entladen", 500), "folgt_nicht")
        self.assertIsNone(TE.rueckfall(x.speicher.daten, x.rahmen, "entladen"))

    def test_laedt_nicht_aus_dem_netz(self):
        """Dann gibt es nichts zu sperren, keinen Rückfall aus dem Laden und nichts zu steigern."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(kein_netzladen=True))
        self.codes(x, {"netzladen": ("ergebnis", "folgt_nicht"), "sperre_direkt": ("grund", "lud_nicht"),
                       "rueckfall_laden": ("rueckfall", "nicht_gemessen"), "netzladen_1500": ("ergebnis", "uebersprungen"),
                       "netzladen_3000": ("ergebnis", "uebersprungen")})
        self.assertFalse({"sperre_direkt", "netzladen_1500", "netzladen_3000"} & {s for s, _ in folge(x.nb.runden)})
        d, r = x.speicher.daten, x.rahmen
        self.assertEqual((TE.befund(d, r, "T1"), TE.rueckfall_urteil(d, r, "netzladen") or "nicht_gemessen"),
                         (None, "nicht_gemessen"))

    def test_akku_laedt_nicht_so_stark(self):
        """1000 statt 1500 W: Vielleicht begrenzt der Akku. Kein Urteil, und 3000 W versucht er nicht."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(laden_hoechstens_w=1000.0))
        self.codes(x, {"netzladen_1500": ("grund", "akku_begrenzt"), "netzladen_3000": ("grund", "vorher_nicht_gefolgt")})
        self.assertEqual(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"), 500)
        self.assertEqual(max(w for r, w in x.nb.geschrieben_werte if r == LADEN_MIN), 1500)

    def test_ohne_haekchen(self):
        x = self.fertig(smt_hoch=False, smt_entladen=False)
        self.codes(x, {"netzladen_1500": ("grund", "hoch_nicht_erlaubt"), "netzladen_3000": ("grund", "hoch_nicht_erlaubt"),
                       "rueckfall_entladen": ("ergebnis", "uebersprungen")})
        self.assertEqual(folge(x.nb.runden), [GANZ[0], GANZ[1], GANZ[2], GANZ[6]])

    def test_last_faellt_am_ende(self):
        x = self.fertig(lambda nb, _g, _w: nb.bei.append(("automatik", 1, lambda: nb.last(600))))
        self.codes(x, {"automatik": ("grund", "gefallen")})
        self.assertEqual(self.urteil(x, "frei_entladen"), "nicht_pruefbar")

    # ---- Start -------------------------------------------------------------------------------------------------------

    def test_kleine_last_schreibt_nichts(self):
        for last in (799, 0, -LAST_W):
            with self.subTest(last=last):
                x = self.lauf(last=last)
                self.assertEqual((x.gt.zustand, x.gt.gruende), ("abgebrochen", ["last_klein"]))
                self.assertEqual((x.nb.schreiben, x.speicher.daten), ([], {}))
                self.assertTrue(any("800 W" in z for z in x.log), x.log)

    def test_800_watt_reichen(self):
        x = self.lauf(lambda nb, gt, _w: nb.bei.append(("netzladen", 2, knopf(gt))), last=800)
        self.abgebrochen(x, "netzladen", "knopf")

    def test_vorbedingungen(self):
        for options, grund in (({"smt_netzladen": False}, "netzladen_noetig"), ({"smt_schritt": 59}, "schritt_zu_kurz")):
            with self.subTest(grund=grund):
                x = self.lauf(**options)
                self.assertEqual((x.gruende, x.gt.gruende, x.nb.schreiben), ([grund], [grund], []))
                self.assertEqual(x.speicher.aufrufe, [])
                self.assertNotEqual(S2.text(grund), grund)

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def test_knopf_in_jedem_schritt(self):
        """In der ersten Minute eines Schritts (2. Runde) und, wo er danach nur noch wartet, auch dort (9. Runde)."""
        for s, runde in [(s, 2) for s in SCHRITTE] + [("rueckfall_laden", 9), ("rueckfall_entladen", 9)]:
            with self.subTest(schritt=s, runde=runde):
                x = self.lauf(lambda nb, gt, _w, s=s, r=runde: nb.bei.append((s, r, knopf(gt))))
                self.abgebrochen(x, s, "knopf")
                # im letzten Schritt steht „Automatik offen“ schon ganz da
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [] if s == "automatik" else [OFFEN])
                self.assertEqual(x.nb.geschrieben_werte[-6:], OFFEN)
                self.assertEqual(folge_bis_abbruch(x.nb.runden, GANZ), GANZ[:SCHRITTE.index(s) + 1])
                self.gespeichert(x)
                # was vorher belegt war, bleibt belegt; vom abgebrochenen Schritt selbst nichts
                self.assertEqual(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"),
                                 {"netzladen": None, "netzladen_3000": 1500, "automatik": 3000}.get(s, 500))
                self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, "frei_entladen"))

    def test_noch_ein_abbruch_waehrend_des_rueckwegs(self):
        """Ein zweiter Druck wartet nur mit, und auch Home Assistant selbst (es bricht beim Entladen alle Aufgaben des
        Eintrags noch einmal ab) unterbricht den Rückweg nicht: Er kommt an und steht so im Protokoll."""
        gewartet = []

        def zweiter_druck(gt):
            async def druecken():
                await gt.async_abbrechen()
                gewartet.append((gt.laeuft, gt.protokoll[-1]["ergebnis"]))
            return lambda: asyncio.ensure_future(druecken())

        def entladen(gt):
            gt.async_stop()
            gt._task.cancel()
        for name, erst, dann in (("zweiter Druck", knopf, zweiter_druck),
                                 ("Doppelklick", lambda gt: lambda: (knopf(gt)(), knopf(gt)()), None),
                                 ("Neuladen", lambda gt: lambda: entladen(gt), lambda gt: lambda: entladen(gt))):
            with self.subTest(name):
                def stellen(nb, gt, _w, erst=erst, dann=dann):
                    nb.bei.append(("rueckfall_laden", 2, erst(gt)))
                    if dann is not None:
                        nb.bei.append(("rueckfall_laden", 0, dann(gt)))  # 0 = die Verbindung des Rückwegs
                x = self.lauf(stellen)
                e = self.abgebrochen(x, "rueckfall_laden", "neuladen" if name == "Neuladen" else "knopf")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])
                self.assertEqual(e["rueckweg"], "geschrieben")
                self.gespeichert(x)
        self.assertEqual(gewartet, [(False, "abgebrochen")])

    def test_knopf_mitten_im_satz(self):
        for s, register in (("netzladen", LADEN_MAX), ("sperre_direkt", ART), ("rueckfall_entladen", ART),
                            ("automatik", ART)):
            with self.subTest(schritt=s):
                x = self.lauf(lambda nb, gt, _w, s=s, r=register: nb.nach_schreiben.append((s, r, knopf(gt))))
                self.abgebrochen(x, s, "knopf")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])

    def test_knopf_im_vorlauf_schreibt_nichts(self):
        x = self.lauf(lambda nb, gt, _w: nb.bei.append(("vorlauf", 3, knopf(gt))))
        self.abgebrochen(x, "vorlauf", "knopf")
        self.assertEqual((x.nb.schreiben, x.speicher.daten), ([], {}))

    def test_neuladen_speichert_noch(self):
        """2.0 wird mitten im Lauf entladen: Rückweg, dann das Ergebnis dorthin, wo der Lauf es beim Start vorhatte."""
        fremd = []

        def stellen(nb, gt, wr):
            def entladen():
                wr.speicher, wr.rahmen = SimpleNamespace(uebernehmen=lambda *a: fremd.append(a)), lambda: None
                gt.async_stop()
            nb.bei.append(("rueckfall_entladen", 2, entladen))
        x = self.lauf(stellen)
        self.abgebrochen(x, "rueckfall_entladen", "neuladen")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])
        self.gespeichert(x)
        self.assertEqual(fremd, [])
        self.assertIsNotNone(TE.rueckfall(x.speicher.daten, x.rahmen, "netzladen"))

    def test_ausnahme_beim_schreiben(self):
        """Ausnahme 4 lehnt den Befehl ab; 6 heißt nur „gerade beschäftigt“ und sagt nichts über ihn."""
        for schritt, befehl, watt in (("netzladen", "netzladen", 500), ("rueckfall_entladen", "entladen", 500),
                                      ("netzladen_1500", "netzladen", 1500)):
            for code, urteil in ((4, "folgt_nicht"), (6, "nicht_pruefbar")):
                with self.subTest(schritt=schritt, code=code):
                    x = self.lauf(lambda nb, _g, _w, s=schritt, c=code: nb.bei.append(
                        (s, 1, lambda: nb.setzen(ausnahme_schreiben=c))))
                    self.abgebrochen(x, schritt, "schreiben_abgelehnt", code)
                    # der Rückweg hört beim ersten Nein auf
                    self.assertEqual([(r.versuche, r.geschrieben) for r in x.rueckwege()], [([ART], [])])
                    erstes = {"rueckfall_entladen": ENTLADEN_MAX}.get(schritt, LADEN_MAX)
                    self.assertEqual((x.gt.protokoll[-1]["info"], x.gt.protokoll[-1]["rueckweg_info"]),
                                     (f"{erstes}: Modbus {code}", f"{ART}: Modbus {code}"))
                    self.assertIn(f"({erstes}: Modbus {code})", x.log[-1])
                    self.assertEqual(self.urteil(x, befehl, watt), urteil)

    def test_ladestand(self):
        for soc in (24, 86):
            with self.subTest(soc=soc):
                x = self.lauf(lambda nb, _g, _w, z=soc: nb.bei.append(
                    ("sperre_direkt", 2, lambda: nb.werte.update({30845: z}))))
                self.abgebrochen(x, "sperre_direkt", "ladestand_abbruch")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])

    def test_viel_zu_hohe_leistung(self):
        """Einmal 1200 statt 500 W ist ein Ausreißer, zweimal hintereinander ein Grund aufzuhören."""
        def zweimal(nb, _g, _w):
            nb.bei.append(("netzladen", 3, lambda: nb.setzen(zu_viel_w=1200.0)))

        def einmal(nb, _g, _w):
            zweimal(nb, _g, _w)
            nb.bei.append(("netzladen", 4, lambda: nb.setzen(zu_viel_w=0.0)))
        x = self.lauf(zweimal)
        self.abgebrochen(x, "netzladen", "leistung_zu_hoch")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])
        self.assertEqual(self.urteil(x, "netzladen", 500), "folgt_nicht")
        self.assertEqual(folge(self.fertig(einmal).nb.runden), GANZ)

    def test_viel_zu_hohe_leistung_mit_luecken(self):
        """Fällt dazwischen jede zweite Messung aus, sind es trotzdem zwei hintereinander."""
        def stellen(nb, _g, _w):
            def zu_hoch_dann_weg():
                nb.setzen(zu_viel_w=1200.0)
                weg(15)
            nb.bei += [("netzladen", 3, zu_hoch_dann_weg), ("netzladen", 4, lambda: weg(15)),
                       ("sperre_direkt", 1, lambda: nb.setzen(zu_viel_w=0.0))]
        x = self.lauf(stellen)
        self.abgebrochen(x, "netzladen", "leistung_zu_hoch")

    def test_ladestand_nicht_mehr_lesbar(self):
        """Ohne Ladestand gibt es keine Untergrenze: Nach zwei Runden ohne ihn hört der Lauf auf, auch wenn die Leistung da
        ist. Fehlt er nur einmal, läuft er weiter."""
        def ohne(nb, _g, _w):
            nb.bei.append(("netzladen", 3, lambda: nb.werte.pop(SOC)))
        x = self.lauf(ohne)
        self.abgebrochen(x, "netzladen", "lesefehler")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])
        self.assertEqual(len(x.nb.im_schritt("netzladen")), 4)

        def einmal(nb, _g, _w):
            nb.bei += [("netzladen", 3, lambda: nb.werte.pop(SOC)), ("netzladen", 4, lambda: nb.werte.update({SOC: 57}))]
        self.assertEqual(folge(self.fertig(einmal).nb.runden), GANZ)

    def test_rohwert_nicht_lesbar(self):
        def stellen(nb, gt, _w):
            nb.schreiben_erlaubt = False  # dann kennt er die Schreib-Register gar nicht
            nb.bei.append(("vorlauf", 2, knopf(gt)))
        x = self.lauf(stellen)
        self.assertEqual(x.gt.vorher["roh"][str(NETZ_ZIEL)], "Modbus 2")

    def test_viel_zu_hohe_leistung_ohne_schreiben(self):
        """Auch wenn 2.0 nichts mehr schreibt, gilt der letzte Befehl noch: Mehr als 1000 W laden erklärt er nicht."""
        x = self.lauf(lambda nb, _g, _w: nb.bei.append(("rueckfall_laden", 9, lambda: nb.setzen(zu_viel_w=1200.0))))
        self.abgebrochen(x, "rueckfall_laden", "leistung_zu_hoch")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])

    def test_last_springt_nach_dem_rueckfall(self):
        """Regelt er nach „Entladen 500 W“ wieder selbst, deckt der Akku die Last, wie hoch sie auch ist: kein Abbruch."""
        def stellen(nb, _g, _w):
            nb.bei += [("rueckfall_entladen", 9, lambda: nb.last(2600)), ("netzladen_1500", 1, lambda: nb.last(LAST_W))]
        x = self.fertig(stellen)
        self.codes(x, {"rueckfall_entladen": ("rueckfall", "faellt_zurueck")})

    def test_zu_hoch_zaehlt_ab_der_last(self):
        """Beim Entladen ist die Last von vorher (1500 W) keine Gefahr, erst deutlich mehr als sie."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("rueckfall_entladen", "netzladen_1500", zu_viel_w=1900.0))
        self.codes(x, {"rueckfall_entladen": ("ergebnis", "folgt_nicht")})
        x = self.lauf(lambda nb, _g, _w: nb.nur_in("rueckfall_entladen", "netzladen_1500", zu_viel_w=2100.0))
        self.abgebrochen(x, "rueckfall_entladen", "leistung_zu_hoch")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [OFFEN])

    # ---- Speichern ---------------------------------------------------------------------------------------------------

    def test_unvollstaendiger_rahmen(self):
        """Firmware nicht lesbar: Der Lauf geht seinen Weg, gespeichert wird nichts, und das Logbuch sagt, warum."""
        x = self.lauf(rahmen=TE.Rahmen("sma", "Typ 19048", None, 4711))
        self.assertEqual((x.gt.zustand, x.gt.gespeichert, x.speicher.daten), ("fertig", "unvollstaendig", {}))
        self.assertTrue(any("Firmware nicht lesbar" in z for z in x.log), x.log)

    def test_speicher_wirft(self):
        def stellen(_nb, _g, wr):
            wr.speicher.uebernehmen = mock.Mock(side_effect=RuntimeError("Platte voll"))
        x = self.lauf(stellen, fehler=True)
        self.assertEqual(x.gt.zustand, "fertig", x.gt.protokoll)
        self.assertIsNone(x.gt._task.exception())
        self.assertEqual(folge(x.nb.runden), GANZ)

    def test_teil_1_wie_bisher(self):
        """Derselbe Aufbau mit Teil 1: acht Schritte, nichts aus Teil 2."""
        x = self.lauf(teil=1)
        self.assertEqual((x.gt.zustand, x.gt.attribute()["schritte"]), ("fertig", 8), x.gt.protokoll)
        self.assertEqual([p["schritt"] for p in x.gt.protokoll], list(SG.SCHRITTE))
        self.assertEqual(x.speicher.aufrufe[0][1].teil, 1)

    def test_teil_1_rueckfall_viel_zu_frueh(self):
        """Eingestellt sind 300 s, losgelassen hat er nach 100 s: Das kann auch etwas anderes gewesen sein und wird nicht
        gespeichert."""
        x = self.lauf(teil=1, smt_rueckfall=300)
        self.assertEqual((x.gt.zustand, x.eintrag("rueckfall")["ergebnis"]), ("fertig", "folgt"), x.gt.protokoll)
        self.assertIsNone(TE.rueckfall(x.speicher.daten, x.rahmen, "entladen_sperren"))


if __name__ == "__main__":
    unittest.main()
