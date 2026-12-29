"""Kostal-Gerätetest Teil 2: der ganze Ablauf gegen den Nachbau dev/nachbau/kostal_wr/server.py – was er Runde für Runde
schreibt, jede denkbare Antwort des Wechselrichters, jeder Abbruch, und was danach im Speicher steht. Zeiten wie am Gerät,
auf einer Uhr, die springt (``ablauf_teil2``):

    python3 -m unittest discover -s tests -p "test_kostal_teil2_ablauf.py" -v
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest import mock

from ablauf_teil2 import (GK, K2, KG, KL, TE, Ablauf, Lauf, folge, folge_bis_abbruch, knopf, laufen, nachbau, nur_neu,
                          obergrenzen, weg)

SOLL, LADEN, ENTLADEN = 1034, 1038, 1040
OFFEN_W, LAST_W, SCHRITT_S, WARTEZEIT_S, NACHLAUF_S = 5000.0, 1500, 60, 90, 60
OFFEN = [(LADEN, OFFEN_W), (ENTLADEN, OFFEN_W)]
SPERRE = [(LADEN, OFFEN_W), (ENTLADEN, 0.0)]
RUECKWEG = [(SOLL, 0.0), *OFFEN]
SCHRITTE = ("netzladen", "sperre_nach_laden", "halt", "loslassen", "grenze_nach_halt", "netzladen_1500", "netzladen_3000",
            "entladen", "rueckgabe", "entladen_sperren", "freigeben")
GANZ = [
    ("netzladen", [(SOLL, -500.0), *OFFEN]),
    ("sperre_nach_laden", SPERRE),
    ("halt", [(SOLL, 0.0), *OFFEN]),
    ("grenze_nach_halt", [(LADEN, OFFEN_W), (ENTLADEN, 500.0)]),
    ("netzladen_1500", [(SOLL, -1500.0), *OFFEN]),
    ("netzladen_3000", [(SOLL, -3000.0), *OFFEN]),
    ("entladen", [(SOLL, 500.0), *OFFEN]),
    ("entladen_sperren", SPERRE),
    ("freigeben", OFFEN),
]
STILL = ("loslassen", "rueckgabe")  # hier schreibt er nichts
OPTIONEN = {"wr_typ": "kostal", "wr_anlage": 4711, "kt_erlaubt": True, "kt_bestaetigt": True, "kt_netzladen": True,
            "kt_wartezeit": WARTEZEIT_S, "kt_schritt": SCHRITT_S, "kt_ui": "01.30", "kt_hoch": True}
PROBE = {"modell": "PLENTICORE plus", "werte": {"mc": "01.80", "ioc": "01.80", "min_soc": 5.0}}


class Nachbau(nachbau("kostal_wr")):
    """``fest_w``: so viel leistet der Akku, egal was gilt."""

    fest_w: float | None = None

    def _akku_w(self, intern: float) -> float:
        w = super()._akku_w(intern)
        return w if self.fest_w is None else self.fest_w

    def last(self, w: float) -> None:
        self.werte[582] = ("s16", w)

    def ladestand(self, soc: int) -> None:
        self.werte.update({514: ("u16", soc), 210: ("f32", soc + 0.3)})


class KostalLauf(Ablauf):
    """Ein Lauf gegen den Kostal und was für jeden gilt."""

    erlaubt = (SOLL, LADEN, ENTLADEN)

    def lauf(self, stellen=None, *, last=LAST_W, mit_speicher=True, rahmen=None, fehler=False, teil=2, danach=None,
             danach_schreiben=0, **options) -> Lauf:
        def alles(nb, gt, wr):
            nb.wartezeit_s = float(WARTEZEIT_S)
            nb.last(last)
            if stellen is not None:
                stellen(nb, gt, wr)
        o = {k: v for k, v in {**OPTIONEN, **options}.items() if v is not None}
        x = laufen(Nachbau, GK.Geraetetest, "kostal", 71, o, PROBE,
                   rahmen or TE.rahmen_kostal({"zustand": "bestanden", **PROBE}, o.get("kt_ui"), o.get("wr_anlage")),
                   alles, mit_speicher, teil, danach)
        self.assertEqual(x.nb.serien, 0)
        self.ganz(x)
        return self.immer(x, fehler, danach_schreiben)

    def ganz(self, x: Lauf) -> None:
        for r in x.rueckwege():
            self.assertEqual(r.versuche, [SOLL, LADEN, ENTLADEN])

    def fertig(self, stellen=None, **kw) -> Lauf:
        x = self.lauf(stellen, **kw)
        self.assertEqual((x.gruende, x.gt.zustand), ([], "fertig"), x.gt.protokoll)
        self.assertEqual(tuple(p["schritt"] for p in x.gt.protokoll), SCHRITTE)
        self.assertEqual(x.rueckwege(), [])
        self.zuletzt_offen(x)
        if x.speicher is not None:
            self.gespeichert(x)
            self.assertEqual(TE.offen(x.speicher.daten, x.rahmen), (OFFEN_W, OFFEN_W))
        return x

    def zuletzt_offen(self, x: Lauf) -> None:
        """Ein fertiger Lauf hinterlässt nie eine Sperre und keinen Sollwert, auch wenn der Wechselrichter ihn von selbst
        nicht hergab."""
        satz = dict([r for r in x.nb.runden if r.geschrieben][-1].geschrieben)
        self.assertEqual((satz.get(LADEN), satz.get(ENTLADEN)), (OFFEN_W, OFFEN_W))
        self.assertIn(satz.get(SOLL), (None, 0.0))

    def nur_noch_messen(self, x: Lauf, satz: list) -> None:
        """Im letzten Schritt schreibt er ``satz`` genau einmal und misst dann still Wartezeit + 60 s, bevor er
        fertig ist."""
        erste, *still = x.nb.im_schritt("freigeben")
        self.assertEqual(sorted(erste.geschrieben), sorted(satz))
        self.assertEqual([q.versuche for q in still if q.versuche], [])
        self.assertGreaterEqual(still[-1].zeit - erste.zeit, WARTEZEIT_S + NACHLAUF_S - 15)

    def urteil(self, x: Lauf, befehl: str, watt: int = 0):
        """Was der Speicher über einen Befehl weiß."""
        return x.speicher.daten.get("kostal", {}).get("befehle", {}).get(befehl, {}).get(str(watt), {}).get("urteil")


@nur_neu
class KostalTeil2(KostalLauf):
    # ---- die ganze Folge ---------------------------------------------------------------------------------------------

    def test_ganze_folge(self):
        x = self.fertig()
        self.assertEqual(K2.SCHRITTE, SCHRITTE)
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ)
        self.assertEqual({r.schritt for r in x.nb.runden if not r.versuche} - {None, "vorlauf"}, {*STILL, "freigeben"})
        self.assertEqual(len([r for r in x.nb.im_schritt("freigeben") if r.versuche]), 1)
        for name, _satz in GANZ[:-1]:
            self.abstaende(x.nb.im_schritt(name))
        self.abstaende(x.nb.im_schritt("netzladen") + x.nb.im_schritt("sperre_nach_laden"))  # die Sperre folgt ohne Pause
        self.assertEqual((x.gt.attribute()["schritte"], x.gt.attribute()["teil"]), (11, 2))
        json.dumps(x.gt.attribute())

    def test_jede_runde_liest_mit(self):
        """Auch wo er 1034 nicht schreibt, liest er es: Nur so sieht man, wann der Kostal den Sollwert fallen lässt."""
        x = self.fertig()
        for r in x.nb.runden:
            if r.schritt in SCHRITTE:
                self.assertLessEqual({SOLL, 514, 582, *r.versuche}, set(r.gelesen), r)
        self.codes(x, {"loslassen": ("sollwert_verlauf", [[0, 0.0]]), "rueckgabe": ("sollwert_verlauf", [[0, 500.0]])})

    def test_hoechste_ladeleistung_je_schritt(self):
        """Jede Verbindung darf nur so viel laden, wie ihr Schritt braucht."""
        merken, gts = {}, []
        with obergrenzen(GK, lambda: gts[0], merken):
            self.fertig(lambda _nb, gt, _w: gts.append(gt))
        self.assertEqual(merken, {s: {{"netzladen_1500": 1500, "netzladen_3000": 3000}.get(s, 500)}
                                  for s in SCHRITTE if s not in STILL})

    def test_ergebnisse_im_speicher(self):
        x = self.fertig()
        d, r = x.speicher.daten, x.rahmen
        self.codes(x, {"netzladen": ("ergebnis", "folgt"), "sperre_nach_laden": ("code", "lebt_weiter"),
                       "halt": ("code", "steht"), "loslassen": ("code", "regelt_selbst"),
                       "grenze_nach_halt": ("code", "grenze_wirkt"),
                       "netzladen_1500": ("ergebnis", "folgt"), "netzladen_3000": ("ergebnis", "folgt"),
                       "entladen": ("ergebnis", "folgt"), "rueckgabe": ("rueckfall", "faellt_zurueck"),
                       "entladen_sperren": ("ergebnis", "folgt"), "freigeben": ("ergebnis", "folgt")})
        self.assertEqual([TE.befund(d, r, n) for n in ("A1", "A2", "A3", "A4")],
                         ["lebt_weiter", "steht", "regelt_selbst", "grenze_wirkt"])
        self.assertEqual((TE.hoechste_leistung(d, r, "netzladen"), TE.hoechste_leistung(d, r, "entladen")), (3000, 500))
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, r, b)},
                         {"netzladen", "entladen", "entladen_sperren", "entladegrenze"})
        # gemessen ab dem letzten Schreiben, im Raster von 10 s; eine Runde dauert selbst einige Sekunden
        for s in (x.eintrag("loslassen")["zeit_s"], TE.rueckfall(d, r, "entladen")):
            self.assertIn(s, range(WARTEZEIT_S - 5, WARTEZEIT_S + 16))
        for name in ("loslassen", "rueckgabe"):  # ein Schreiben mit Zurücklesen dauert rund 3 s
            nach = x.rueckfall_nach(name, 650)
            self.assertTrue(nach - 5 <= x.eintrag(name)["zeit_s"] <= nach, (name, x.eintrag(name)["zeit_s"], nach))
        self.assertLess(x.dauer("loslassen"), WARTEZEIT_S + NACHLAUF_S - 15)  # hört auf zu warten, sobald er regelt
        for name in ("netzladen_1500", "netzladen_3000"):
            self.assertLessEqual(x.eintrag(name)["anlauf_s"], 15)

    def test_ohne_speicher_genauso(self):
        ohne_zeit = [[{k: v for k, v in p.items() if k != "zeit"} for p in self.fertig(mit_speicher=m).gt.protokoll]
                     for m in (True, False)]
        self.assertEqual(ohne_zeit[0], ohne_zeit[1])
        self.assertEqual(folge(self.fertig(mit_speicher=False).nb.runden, sortiert=True), GANZ)

    def test_zeiten_kuerzbar(self):
        """Der Ablauf liest seine Zeiten erst unterwegs aus den Modulen – nichts davon steht noch einmal fest im Code."""
        def kurz(nb, gt, _wr):
            nb.wartezeit_s, nb.sofort_s = 9.0, 0.5
            gt.schritt_s, gt.wartezeit_s = 6, 9
        with mock.patch.multiple(KG, NACHSCHREIBEN_S=1, VORLAUF_S=3, NACHLAUF_S=6), \
                mock.patch.multiple(K2, SOFORT_S=4.5, ENDE_S=5, WARTEZEIT_MIN_S=9, SCHRITT_MIN_S=6), \
                mock.patch.object(KL, "ABSTAND_S", 0):
            x = self.lauf(kurz)
        self.assertEqual(x.gt.zustand, "fertig", x.gt.protokoll)
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ)
        self.assertLess(x.dauer_s, 3 + 7 * 6 + 4 * (9 + 6) + 20)
        self.assertEqual(TE.befund(x.speicher.daten, x.rahmen, "A1"), "lebt_weiter")

    # ---- was der Kostal antworten kann -------------------------------------------------------------------------------

    def test_a1_sollwert_sofort_weg(self):
        x = self.fertig(lambda nb, _g, _w: nb.setzen(sollwert_nach_sperre="sofort"))
        self.codes(x, {"sperre_nach_laden": ("code", "sofort_weg")})
        self.assertEqual(TE.befund(x.speicher.daten, x.rahmen, "A1"), "sofort_weg")
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ)

    def test_a1_sollwert_laeuft_ab(self):
        x = self.fertig(lambda nb, _g, _w: nb.setzen(sollwert_nach_sperre="wartezeit"))
        self.codes(x, {"sperre_nach_laden": ("code", "nach_wartezeit_weg")})
        self.assertIn(x.eintrag("sperre_nach_laden")["zeit_s"], range(WARTEZEIT_S - 15, WARTEZEIT_S + 16))
        self.assertEqual(TE.befund(x.speicher.daten, x.rahmen, "A1"), "nach_wartezeit_weg")
        self.assertEqual(TE.befund_zeit(x.speicher.daten, x.rahmen, "A1"), x.eintrag("sperre_nach_laden")["zeit_s"])

    def test_a2_null_heisst_selbst_regeln(self):
        """Dann ist „lässt er von selbst los?“ nicht zu klären, wohl aber, ob danach eine Grenze wirkt."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(null_ist_frei=True))
        self.codes(x, {"halt": ("code", "regelt"), "loslassen": ("grund", "regelte_schon"),
                       "grenze_nach_halt": ("code", "grenze_wirkt")})
        self.assertGreaterEqual(x.dauer("loslassen"), WARTEZEIT_S + NACHLAUF_S - 15)  # wartet trotzdem die volle Zeit
        self.assertEqual([TE.befund(x.speicher.daten, x.rahmen, n) for n in ("A2", "A3", "A4")],
                         ["regelt", None, "grenze_wirkt"])

    def test_a3_haelt_ohne_ende(self):
        """Lässt er nie los, gibt es nichts zu begrenzen und nichts zu sperren, und mehr als 500 W wären nicht sicher: Diese
        Schritte schreiben nichts. Die 500 W von „entladen“ gälten nach dem Ende weiter, darum am Schluss genau einmal der
        Rückweg. Danach sieht er noch nach, ob der Akku wieder regelt, und sagt, was zu tun ist, wenn nicht."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(wartezeit_s=1e6))
        self.codes(x, {"loslassen": ("code", "haelt"), "grenze_nach_halt": ("grund", "blieb_stehen"),
                       "rueckgabe": ("rueckfall", "faellt_nicht_zurueck"), "entladen_sperren": ("grund", "entlud_nicht")})
        self.assertEqual([s for s, _ in folge(x.nb.runden)],
                         ["netzladen", "sperre_nach_laden", "halt", "entladen", "freigeben"])
        self.codes(x, {"netzladen_1500": ("grund", "kein_rueckfall"), "netzladen_3000": ("grund", "kein_rueckfall")})
        self.nur_noch_messen(x, RUECKWEG)
        self.assertEqual((x.eintrag("freigeben")["danach_w"], x.eintrag("freigeben")["regelt_danach"]), (0, False))
        self.assertIn("fällt nicht von selbst zurück. Stelle die Batteriesteuerung am Wechselrichter von Hand zurück.",
                      x.log[-2])
        self.assertGreaterEqual(x.dauer("rueckgabe"), WARTEZEIT_S + NACHLAUF_S - 15)  # erst voll gewartet
        self.assertIn("kein Rückfall gemessen: einmal 1034 = 0, 1038/1040 wie vorher", x.log)
        d, r = x.speicher.daten, x.rahmen
        self.assertEqual((TE.befund(d, r, "A3"), TE.befund(d, r, "A4")), ("haelt", None))
        self.assertEqual((TE.rueckfall_urteil(d, r, "entladen"), TE.rueckfall(d, r, "entladen")),
                         ("faellt_nicht_zurueck", None))

    def pause(self, schritt: str, ab: int, bis: int):
        """Der Akku steht von Verbindung ``ab`` in ``schritt`` an still und regelt ab Verbindung ``bis`` wieder."""
        return lambda nb, _g, _w: nb.bei.extend([(schritt, ab, lambda: nb.setzen(fest_w=0.0)),
                                                 (schritt, bis, lambda: nb.setzen(fest_w=None))])

    def test_rueckgabe_wartet_laenger(self):
        """Nach dem Rückfall steht der Akku erst still und läuft am Ende der Zeit gerade wieder an: Der Schritt misst weiter,
        bis er sicher regelt. Geschrieben wird dabei nichts, und danach geht es wie sonst weiter (Z-171)."""
        runden = (WARTEZEIT_S + NACHLAUF_S) // 10  # so viele Verbindungen hat der Schritt ohne Verlängerung
        for bis in (runden - 1, runden, runden + 5):  # zwei, eine oder keine Messung ab 650 W vor dem Ende
            with self.subTest(bis=bis):
                x = self.fertig(self.pause("rueckgabe", 10, bis))
                self.codes(x, {"rueckgabe": ("rueckfall", "faellt_zurueck"), "entladen_sperren": ("ergebnis", "folgt"),
                               "freigeben": ("ergebnis", "folgt")})
                self.assertEqual(folge(x.nb.runden), GANZ)
                self.assertEqual(len(x.nb.im_schritt("rueckgabe")), bis + 2)  # hört nach der dritten auf
                self.assertEqual([r.versuche for r in x.nb.im_schritt("rueckgabe") if r.versuche], [])
                e = x.eintrag("rueckgabe")
                self.assertLessEqual(abs(e["zeit_s"] - 10 * (bis - 1)), 10, e)
                self.assertEqual(len(e["verlauf_w"]), bis + 2)  # auch die späteren Messungen stehen im Protokoll
                self.assertEqual(TE.rueckfall_urteil(x.speicher.daten, x.rahmen, "entladen"), "faellt_zurueck")
                self.assertEqual(len([z for z in x.log if "höchstens 120 s länger warten" in z]), 1)
        x = self.fertig(lambda nb, _g, _w: nb.setzen(pause_s=75.0))  # so auch am Nachbau in Home Assistant
        self.codes(x, {"loslassen": ("code", "regelt_selbst"), "rueckgabe": ("rueckfall", "faellt_zurueck"),
                       "entladen_sperren": ("ergebnis", "folgt")})
        self.assertGreater(x.dauer("rueckgabe"), WARTEZEIT_S + NACHLAUF_S)
        x = self.fertig(self.pause("rueckgabe", 10, runden - 2))  # drei vor dem Ende: nichts zu verlängern
        self.assertFalse([z for z in x.log if "länger warten" in z])

    def test_rueckgabe_wartet_nicht_ewig(self):
        """Regelt er auch dann nicht, ist nichts gemessen, und der Rückweg kommt wie sonst. Der Sensor zeigt unterwegs, wie
        lange der Schritt noch dauert."""
        dauern = []

        def stellen(nb, gt, wr):
            self.pause("rueckgabe", 10, 99)(nb, gt, wr)
            beginn = gt._schritt_beginn  # noqa: SLF001
            gt._schritt_beginn = lambda nr, name, s: (dauern.append((name, s)), beginn(nr, name, s))[1]  # noqa: SLF001
        x = self.fertig(stellen)
        self.codes(x, {"rueckgabe": ("grund", "laeuft_nicht_an"), "entladen_sperren": ("grund", "entlud_nicht")})
        self.assertEqual([s for name, s in dauern if name == "rueckgabe"], [WARTEZEIT_S + NACHLAUF_S, K2.LAENGER_S])
        voll = WARTEZEIT_S + NACHLAUF_S + K2.LAENGER_S
        self.assertTrue(voll - 15 <= x.dauer("rueckgabe") <= voll + 5, x.dauer("rueckgabe"))
        self.assertEqual(TE.rueckfall_urteil(x.speicher.daten, x.rahmen, "entladen"), "nicht_gemessen")
        self.nur_noch_messen(x, RUECKWEG)

    def test_loslassen_wartet_laenger(self):
        runden = (WARTEZEIT_S + NACHLAUF_S) // 10
        x = self.fertig(self.pause("loslassen", 2, runden))
        self.codes(x, {"loslassen": ("code", "regelt_selbst"), "grenze_nach_halt": ("code", "grenze_wirkt")})
        self.assertEqual(len(x.nb.im_schritt("loslassen")), runden + 2)
        x = self.fertig(self.pause("loslassen", 2, 99))  # stand die ganze Zeit: das ist ein Ergebnis
        self.codes(x, {"loslassen": ("code", "haelt")})
        self.assertLess(x.dauer("loslassen"), WARTEZEIT_S + NACHLAUF_S + 5)

    def test_letzte_messung_passt_zufaellig_zum_befehl(self):
        """Vorher stand der Akku schon still bzw. lief schon an: Der Befehl gilt nicht mehr, auch wenn die letzte Messung
        wieder danach aussieht."""
        runden = (WARTEZEIT_S + NACHLAUF_S) // 10
        for schritt, werte, danach in (("rueckgabe", {8: 0.0, runden: 500.0}, "entladen_sperren"),
                                       ("loslassen", {2: 0.0, runden - 2: 900.0, runden: 30.0}, "grenze_nach_halt")):
            with self.subTest(schritt):
                def stellen(nb, _g, _w, schritt=schritt, werte=werte):
                    for ab, w in (*werte.items(), (runden + 1, None)):
                        nb.bei.append((schritt, ab, lambda w=w: nb.setzen(fest_w=w)))
                x = self.fertig(stellen)
                self.assertEqual(x.eintrag(schritt)["ergebnis"], "gemessen", x.eintrag(schritt))
                self.assertIsNone(x.eintrag(danach)["grund"])

    def test_abbruch_beim_laengeren_warten(self):
        """Auch dort gelten die Grenzen: ein anderes Programm, der Ladestand."""
        runden = (WARTEZEIT_S + NACHLAUF_S) // 10

        def ladestand(nb, _gt):
            nb.werte[1042] = ("f32", 40.0)
            nb.ladestand(44)
        for grund, tun in (("fremder_sollwert", lambda nb, _gt: nb.befehl.update({SOLL: -2000.0})),
                           ("ladestand_abbruch", ladestand)):
            with self.subTest(grund):
                def stellen(nb, gt, wr, tun=tun):
                    if tun is ladestand:
                        nb.werte[1042] = ("f32", 40.0)
                    self.pause("rueckgabe", 10, 99)(nb, gt, wr)
                    nb.bei.append(("rueckgabe", runden + 2, lambda: tun(nb, gt)))
                x = self.lauf(stellen)
                self.abgebrochen(x, "rueckgabe", grund)
                self.assertTrue(runden + 2 <= len(x.nb.im_schritt("rueckgabe")) <= runden + 4)
                self.assertNotEqual(TE.rueckfall_urteil(x.speicher.daten, x.rahmen, "entladen"), "faellt_zurueck")

    def test_rueckweg_am_schluss_gestoert(self):
        """Kommt er nicht an, noch einmal; geht auch das nicht oder drückt jemand den Knopf, endet der Lauf als Abbruch, und
        dessen Rückweg gilt. Was gemessen ist, bleibt."""
        def ohne_rueckfall(schritt, n, fn):
            def stellen(nb, gt, wr):
                nb.wr, nb.wartezeit_s = wr, 1e6
                nb.bei.append((schritt, n, lambda: fn(nb, gt)))
            return stellen

        def belegt(nb):
            """Die Verbindung ist 90 s lang vergeben und dann weg: Für einen zweiten Versuch bleibt keine Zeit."""
            async def halten():
                async with nb.wr._sperre:
                    await asyncio.sleep(90)
            asyncio.ensure_future(halten())
            weg(100)
        letzte = (WARTEZEIT_S + NACHLAUF_S) // 10  # die letzte Verbindung von „rueckgabe“, 10 s vor dem Ende
        x = self.fertig(ohne_rueckfall("rueckgabe", letzte, lambda _nb, _g: weg(15)))
        self.nur_noch_messen(x, RUECKWEG)
        self.assertGreaterEqual(x.nb.im_schritt("freigeben")[0].zeit - x.nb.im_schritt("rueckgabe")[-1].zeit, 19)
        for grund, code, wann in (
                ("lesefehler", None, ("rueckgabe", letzte, lambda _nb, _g: weg(3600))),
                ("lesefehler", None, ("rueckgabe", letzte, lambda nb, _g: belegt(nb))),
                ("schreiben_abgelehnt", 2, ("freigeben", 1, lambda nb, _g: nb.setzen(ausnahme_schreiben=2))),
                ("knopf", None, ("freigeben", 1, lambda _nb, gt: knopf(gt)())),
                ("knopf", None, ("freigeben", 9, lambda _nb, gt: knopf(gt)()))):  # während er nur noch misst
            with self.subTest(grund):
                x = self.lauf(ohne_rueckfall(*wann))
                self.abgebrochen(x, "freigeben", grund, code)
                self.assertEqual((self.urteil(x, "entladen", 500), self.urteil(x, "netzladen", 500)), ("folgt", "folgt"))
                self.assertEqual(TE.rueckfall_urteil(x.speicher.daten, x.rahmen, "entladen"), "faellt_nicht_zurueck")
                self.assertIsNone(TE.offen(x.speicher.daten, x.rahmen))

    def test_rueckweg_am_schluss_wirkt(self):
        """Der Rückfall aus „entladen“ kam nur zu spät: Nach dem Rückweg regelt der Akku wieder, und das steht im Logbuch."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("rueckgabe", "freigeben", fest_w=500.0))
        self.codes(x, {"rueckgabe": ("rueckfall", "faellt_nicht_zurueck"), "freigeben": ("regelt_danach", True)})
        self.nur_noch_messen(x, RUECKWEG)
        self.assertIn("der Akku regelt wieder selbst (1500 W)", x.log[-2])

    def test_a4_alter_sollwert_wacht_auf(self):
        x = self.fertig(lambda nb, _g, _w: nb.setzen(wacht_auf=True))
        self.codes(x, {"loslassen": ("code", "regelt_selbst"), "grenze_nach_halt": ("code", "sollwert_wacht_auf")})
        self.assertEqual(TE.befund(x.speicher.daten, x.rahmen, "A4"), "sollwert_wacht_auf")
        self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, "entladegrenze"))

    def test_alter_sollwert_wacht_beim_freigeben_auf(self):
        """Dann hielte er den Akku nach dem Ende weiter bei 500 W: Der Lauf wartet, bis auch das abgelaufen ist, und nimmt
        das Urteil über die Sperre zurück."""
        x = self.fertig(lambda nb, _g, _w: nb.bei.append(("entladen_sperren", 1, lambda: nb.setzen(wacht_auf=True))))
        self.nur_noch_messen(x, OFFEN)
        self.assertEqual(x.eintrag("freigeben")["regelt_danach"], True)
        self.codes(x, {"entladen_sperren": ("grund", "sollwert_wacht_auf")})
        self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, "entladen_sperren"))

    def test_nachtrag_im_logbuch(self):
        """Ohne einen Ladeschritt danach war der Akku vielleicht nur voll: „sofort weg“ wird zurückgenommen."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(sollwert_nach_sperre="sofort"), kt_hoch=False)
        self.codes(x, {"sperre_nach_laden": ("grund", "nicht_gegengeprueft")})
        zeilen = [z for z in x.log if KG.text("nachgeprueft") in z and K2.text("sperre_nach_laden") in z]
        self.assertEqual(len(zeilen), 1, x.log)
        self.assertIn(K2.text("nicht_gegengeprueft"), zeilen[0])
        self.assertIsNone(TE.befund(x.speicher.daten, x.rahmen, "A1"))

    def test_anderes_programm_steuert(self):
        """1034 zeigt zweimal einen Wert, der nicht von 2.0 ist: aufhören, und nichts aus diesem Lauf gilt als belegt."""
        x = self.lauf(lambda nb, _g, _w: nb.bei.append(("loslassen", 3, lambda: nb.befehl.update({SOLL: -2000.0}))))
        self.abgebrochen(x, "loslassen", "fremder_sollwert")
        self.assertEqual((x.gt.protokoll[-1]["info"], len(x.nb.im_schritt("loslassen"))), (f"{SOLL} = -2000 W", 4))
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])
        self.assertEqual([b for b in TE.BEFEHLE if TE.belegt(x.speicher.daten, x.rahmen, b)], [])

    def test_a4_nach_dem_rueckfall_taub(self):
        """Nach dem ersten Rückfall wirkt nichts mehr, der Akku entlädt mit 1500 W. Der Lauf geht trotzdem zu Ende."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(nach_rueckfall_taub=True))
        self.codes(x, {"grenze_nach_halt": ("code", "nichts_wirkt"), "netzladen_1500": ("ergebnis", "folgt_nicht"),
                       "netzladen_3000": ("grund", "vorher_nicht_gefolgt"), "entladen": ("ergebnis", "folgt_nicht"),
                       "rueckgabe": ("rueckfall", "nicht_gemessen"), "entladen_sperren": ("ergebnis", "folgt_nicht")})
        d, r = x.speicher.daten, x.rahmen
        # Die 500 W am Anfang zählen auch nicht mehr: Er folgte 1500 W nicht, es kann also die Sonne gewesen sein
        self.codes(x, {"netzladen": ("grund", "mehr_folgte_nicht"), "sperre_nach_laden": ("grund", "mehr_folgte_nicht")})
        self.assertEqual((TE.befund(d, r, "A4"), TE.hoechste_leistung(d, r, "netzladen")), ("nichts_wirkt", None))
        self.assertEqual([self.urteil(x, b) for b in ("entladegrenze", "entladen_sperren")], ["folgt_nicht"] * 2)
        self.assertNotIn("netzladen_3000", [s for s, _ in folge(x.nb.runden)])

    # ---- einzelne Schritte -------------------------------------------------------------------------------------------

    def test_entladen_nicht_befolgt_kein_abbruch(self):
        """1500 W, obwohl 500 W befohlen sind: Das ist die Last von vorher und kein Grund, abzubrechen."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("entladen", "rueckgabe", folgt_nicht=True))
        self.codes(x, {"entladen": ("ergebnis", "folgt_nicht"), "rueckgabe": ("rueckfall", "nicht_gemessen"),
                       "entladen_sperren": ("ergebnis", "folgt")})
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ)
        self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, "entladen"))

    def test_netzladen_nicht_befolgt(self):
        """Dann gibt es nichts zu sperren und nichts zu steigern; der Rest läuft."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("netzladen", "sperre_nach_laden", folgt_nicht=True))
        self.codes(x, {"netzladen": ("ergebnis", "folgt_nicht"), "sperre_nach_laden": ("grund", "lud_nicht"),
                       "netzladen_1500": ("ergebnis", "uebersprungen"), "netzladen_3000": ("ergebnis", "uebersprungen")})
        self.assertEqual([s for s, _ in folge(x.nb.runden)],
                         ["netzladen", "halt", "grenze_nach_halt", "entladen", "entladen_sperren", "freigeben"])
        self.assertIsNone(TE.befund(x.speicher.daten, x.rahmen, "A1"))

    def test_akku_laedt_nicht_so_stark(self):
        """1000 statt 1500 W: Vielleicht begrenzt der Akku. Kein Urteil, und 3000 W versucht er nicht."""
        x = self.fertig(lambda nb, _g, _w: nb.setzen(laden_hoechstens_w=1000.0))
        self.codes(x, {"netzladen_1500": ("grund", "akku_begrenzt"), "netzladen_3000": ("grund", "vorher_nicht_gefolgt")})
        self.assertEqual(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"), 500)
        self.assertGreaterEqual(min(w for r, w in x.nb.geschrieben_werte if r == SOLL), -1500)

    def test_ohne_haekchen_nie_ueber_500(self):
        x = self.fertig(kt_hoch=False)
        self.codes(x, {"netzladen_1500": ("grund", "hoch_nicht_erlaubt"), "netzladen_3000": ("grund", "hoch_nicht_erlaubt")})
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ[:4] + GANZ[6:])

    def test_ladegrenze_zu_klein_fuer_3000(self):
        def stellen(nb, _g, _w):
            nb.werte[LADEN] = ("f32", 2000.0)
        x = self.lauf(stellen)
        self.assertEqual(x.gt.zustand, "fertig", x.gt.protokoll)
        self.codes(x, {"netzladen_1500": ("ergebnis", "folgt"), "netzladen_3000": ("grund", "grenze_zu_klein")})
        self.assertEqual({w for r, w in x.nb.geschrieben_werte if r == LADEN}, {2000.0})

    def test_last_weg_nach_der_sperre(self):
        """Steht der Akku auch nach dem Freigeben, war es vielleicht nur die Last: Die Sperre ist nicht belegt."""
        x = self.fertig(lambda nb, _g, _w: nb.bei.append(("entladen_sperren", 2, lambda: nb.last(0))))
        self.codes(x, {"entladen_sperren": ("grund", "entlud_danach_nicht")})
        self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, "entladen_sperren"))
        self.assertGreaterEqual(x.dauer("freigeben"), WARTEZEIT_S + NACHLAUF_S - 15)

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
        def hoher_mindest_ladestand(nb, _g, _w):
            nb.werte[1042] = ("f32", 48.0)  # Ladestand 57: für Teil 1 reicht das (5 Punkte), für Teil 2 nicht (10)
        for stellen, options, grund in ((None, {"kt_netzladen": False}, "netzladen_noetig"),
                                        (None, {"kt_ui": None}, "ui_fehlt"),
                                        (None, {"kt_wartezeit": 59}, "wartezeit_zu_kurz"),
                                        (None, {"kt_schritt": 59}, "schritt_zu_kurz"),
                                        (hoher_mindest_ladestand, {}, "unter_minimum_10")):
            with self.subTest(grund=grund):
                x = self.lauf(stellen, **options)
                self.assertEqual((x.gruende, x.gt.gruende, x.nb.schreiben), ([grund], [grund], []))
                self.assertEqual(x.speicher.aufrufe, [])
                self.assertNotEqual(K2.text(grund), grund)

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def soll_bis(self, schritt: str) -> list:
        bis = SCHRITTE.index(schritt)
        return [s for s in GANZ if SCHRITTE.index(s[0]) <= bis]

    def test_knopf_in_jedem_schritt(self):
        for s in SCHRITTE:
            with self.subTest(schritt=s):
                x = self.lauf(lambda nb, gt, _w, s=s: nb.bei.append((s, 2, knopf(gt))))
                self.abgebrochen(x, s, "knopf")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])
                self.assertEqual(folge_bis_abbruch(x.nb.runden, GANZ, sortiert=True), self.soll_bis(s))
                self.gespeichert(x)
                self.assertIsNone(TE.offen(x.speicher.daten, x.rahmen))  # nur aus einem fertigen Lauf
                # was vorher belegt war, bleibt belegt; vom abgebrochenen Schritt selbst nichts
                belegt = [500, 1500, 3000][:sum(SCHRITTE.index(s) > i for i in (0, 5, 6))]
                self.assertEqual(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"), max(belegt, default=None))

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
                    nb.bei.append(("halt", 2, erst(gt)))
                    if dann is not None:
                        nb.bei.append(("halt", 0, dann(gt)))  # 0 = die Verbindung des Rückwegs
                x = self.lauf(stellen)
                e = self.abgebrochen(x, "halt", "neuladen" if name == "Neuladen" else "knopf")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])
                self.assertEqual((e.get("rueckweg_fehler"), e.get("rueckweg")), (None, {str(r): w for r, w in RUECKWEG}))
                self.gespeichert(x)
        self.assertEqual(gewartet, [(False, "abgebrochen")])

    def test_knopf_mitten_im_satz(self):
        for s, register in (("netzladen", SOLL), ("sperre_nach_laden", ENTLADEN), ("freigeben", LADEN)):
            with self.subTest(schritt=s):
                x = self.lauf(lambda nb, gt, _w, s=s, r=register: nb.nach_schreiben.append((s, r, knopf(gt))))
                self.abgebrochen(x, s, "knopf")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])

    def test_knopf_im_vorlauf_schreibt_nichts(self):
        x = self.lauf(lambda nb, gt, _w: nb.bei.append(("vorlauf", 2, knopf(gt))))
        self.abgebrochen(x, "vorlauf", "knopf")
        self.assertEqual((x.nb.schreiben, x.speicher.daten), ([], {}))

    def test_neuladen_speichert_noch(self):
        """2.0 wird mitten im Lauf entladen: Rückweg, dann das Ergebnis dorthin, wo der Lauf es beim Start vorhatte."""
        fremd = []

        def stellen(nb, gt, wr):
            def entladen():
                wr.speicher, wr.rahmen = SimpleNamespace(uebernehmen=lambda *a: fremd.append(a)), lambda: None
                gt.async_stop()
            nb.bei.append(("entladen", 2, entladen))
        x = self.lauf(stellen)
        self.abgebrochen(x, "entladen", "neuladen")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])
        self.gespeichert(x)
        self.assertEqual(fremd, [])
        self.assertEqual(TE.hoechste_leistung(x.speicher.daten, x.rahmen, "netzladen"), 3000)

    def test_ausnahme_beim_schreiben(self):
        """Ausnahme 4 lehnt den Befehl ab; 6 heißt nur „gerade beschäftigt“ und sagt nichts über ihn."""
        for schritt, befehl in (("netzladen", "netzladen"), ("entladen", "entladen")):
            for code, urteil in ((4, "folgt_nicht"), (6, "nicht_pruefbar")):
                with self.subTest(schritt=schritt, code=code):
                    x = self.lauf(lambda nb, _g, _w, s=schritt, c=code: nb.bei.append(
                        (s, 1, lambda: nb.setzen(ausnahme_schreiben=c))))
                    self.abgebrochen(x, schritt, "schreiben_abgelehnt", code)
                    self.assertEqual((len(x.rueckwege()), x.rueckwege()[0].geschrieben), (1, []))
                    self.assertEqual(x.gt.protokoll[-1]["info"], f"{SOLL}: Modbus {code}")
                    self.assertIn(f"({SOLL}: Modbus {code})", x.log[-1])
                    self.assertEqual(self.urteil(x, befehl, 500), urteil)

    def test_ladestand(self):
        """Untergrenze ist der Mindest-Ladestand + 5, wenn das mehr als 25 % sind."""
        for min_soc, soc in ((5.0, 24), (5.0, 86), (40.0, 44)):
            with self.subTest(min_soc=min_soc, soc=soc):
                def stellen(nb, _g, _w, m=min_soc, z=soc):
                    nb.werte[1042] = ("f32", m)
                    nb.bei.append(("halt", 2, lambda: nb.ladestand(z)))
                x = self.lauf(stellen)
                self.abgebrochen(x, "halt", "ladestand_abbruch")
                self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])

    def test_ladestand_nicht_mehr_lesbar(self):
        """Ohne ihn gibt es keine Untergrenze: Auch wo der Lauf nur wartet, hört er nach zwei Runden auf."""
        x = self.lauf(lambda nb, _g, _w: nb.bei.append(("rueckgabe", 3, lambda: nb.werte.pop(514))))
        self.abgebrochen(x, "rueckgabe", "lesefehler")
        self.assertEqual(len(x.nb.im_schritt("rueckgabe")), 4)
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])

    def test_viel_zu_hohe_leistung(self):
        """Einmal 1200 statt 500 W ist ein Ausreißer, zweimal hintereinander ein Grund aufzuhören."""
        def zweimal(nb, _g, _w):
            nb.bei.append(("netzladen", 3, lambda: nb.setzen(fest_w=-1200.0)))

        def einmal(nb, _g, _w):
            zweimal(nb, _g, _w)
            nb.bei.append(("netzladen", 4, lambda: nb.setzen(fest_w=None)))
        x = self.lauf(zweimal)
        self.abgebrochen(x, "netzladen", "leistung_zu_hoch")
        self.assertEqual([r.geschrieben for r in x.rueckwege()], [RUECKWEG])
        self.assertEqual(self.urteil(x, "netzladen", 500), "folgt_nicht")
        self.assertEqual(folge(self.fertig(einmal).nb.runden, sortiert=True), GANZ)

    def test_viel_zu_hohe_leistung_mit_luecken(self):
        """Fällt dazwischen jede zweite Messung aus, sind es trotzdem zwei hintereinander."""
        def stellen(nb, _g, _w):
            def zu_hoch_dann_weg():
                nb.setzen(fest_w=-1200.0)
                weg(15)
            nb.bei += [("netzladen", 3, zu_hoch_dann_weg), ("netzladen", 4, lambda: weg(15)),
                       ("sperre_nach_laden", 1, lambda: nb.setzen(fest_w=None))]
        x = self.lauf(stellen)
        self.abgebrochen(x, "netzladen", "leistung_zu_hoch")

    def test_zu_hoch_zaehlt_ab_der_last(self):
        """Beim Entladen ist die Last von vorher (1500 W) keine Gefahr, erst deutlich mehr als sie."""
        x = self.fertig(lambda nb, _g, _w: nb.nur_in("entladen", "rueckgabe", fest_w=1900.0))
        self.codes(x, {"entladen": ("ergebnis", "folgt_nicht")})
        x = self.lauf(lambda nb, _g, _w: nb.nur_in("entladen", "rueckgabe", fest_w=2100.0))
        self.abgebrochen(x, "entladen", "leistung_zu_hoch")

    # ---- Speichern ---------------------------------------------------------------------------------------------------

    def test_unvollstaendiger_rahmen(self):
        """Firmware nicht lesbar: Der Lauf geht seinen Weg, gespeichert wird nichts, und das Logbuch sagt, warum."""
        x = self.lauf(rahmen=TE.Rahmen("kostal", "PLENTICORE plus", None, 4711, "1.30"))
        self.assertEqual((x.gt.zustand, x.gt.gespeichert, x.speicher.daten), ("fertig", "unvollstaendig", {}))
        self.assertTrue(any("Firmware nicht lesbar" in z for z in x.log), x.log)

    def test_speicher_wirft(self):
        def stellen(_nb, _g, wr):
            wr.speicher.uebernehmen = mock.Mock(side_effect=RuntimeError("Platte voll"))
        x = self.lauf(stellen, fehler=True)
        self.assertEqual(x.gt.zustand, "fertig", x.gt.protokoll)
        self.assertIsNone(x.gt._task.exception())
        self.assertEqual(folge(x.nb.runden, sortiert=True), GANZ)

    def test_teil_1_wie_bisher(self):
        """Derselbe Aufbau mit Teil 1: sechs Schritte, nichts aus Teil 2."""
        x = self.lauf(teil=1)
        self.assertEqual((x.gt.zustand, x.gt.attribute()["schritte"]), ("fertig", 6), x.gt.protokoll)
        self.assertEqual([p["schritt"] for p in x.gt.protokoll], list(KG.SCHRITTE))
        self.assertEqual(x.speicher.aufrufe[0][1].teil, 1)
        self.assertEqual([self.urteil(x, b, w) for b, w in (("entladegrenze", 0), ("entladen", 500))], ["folgt"] * 2)

    def test_teil_1_verbrauch_bei_500_watt(self):
        """Der Kostal tut in „Entladen“ nichts, der Verbrauch im Haus kommt nur zwischendurch bei 500 W vorbei."""
        def stellen(nb, _g, _w):
            nb.nur_in("entladen", "zurueck", folgt_nicht=True)
            nb.bei += [("entladen", 4, lambda: nb.last(480)), ("entladen", 6, lambda: nb.last(700))]
        x = self.lauf(stellen, teil=1)
        self.codes(x, {"entladen": ("ergebnis", "folgt")})
        self.assertEqual(self.urteil(x, "entladen", 500), "nicht_pruefbar", x.eintrag("entladen"))

    def test_teil_1_mit_kurzem_schritt(self):
        x = self.lauf(lambda nb, _g, _w: nb.nur_in("entladen_sperren", "zurueck", folgt_nicht=True), teil=1,
                      kt_schritt=30)
        self.codes(x, {n: ("ergebnis", "folgt_nicht") for n in ("entladen_sperren", "grenzen", "netzladen", "entladen")})
        self.assertEqual([self.urteil(x, b, w) for b, w in (("entladen_sperren", 0), ("entladegrenze", 0),
                                                            ("netzladen", 500), ("entladen", 500))], ["nicht_pruefbar"] * 4)


if __name__ == "__main__":
    unittest.main()
