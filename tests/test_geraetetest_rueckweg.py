"""Gerätetest von Kostal und SMA: Kam der Rückweg nach einem Abbruch nicht an, gilt am Wechselrichter vielleicht noch ein
Befehl. Was das Logbuch dann sagt, und ab wann ein neuer Lauf starten darf. Gegen die Nachbauten in ``dev/nachbau``, auf der
Uhr, die springt (``ablauf_teil2``):

    python3 -m unittest discover -s tests -p "test_geraetetest_rueckweg.py" -v
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import unittest

from ablauf_teil2 import LOGBUCH, TE, gemerkt, knopf, nur_neu, ohne_intern, weg
import test_kostal_teil2_ablauf as KA
import test_sma_teil2_ablauf as SA

SOLLTE = "sollte nach seiner {frist} von selbst zurückfallen, gemessen ist das nicht"
GEMESSEN = "fällt nach seiner {frist} von selbst zurück, das ist gemessen"
NICHT = "fällt nicht von selbst zurück. Stelle {was} am Wechselrichter von Hand zurück"
KERN = {SOLLTE: "gemessen ist das nicht", GEMESSEN: "das ist gemessen", NICHT: "fällt nicht von selbst zurück"}
NICHTS = "Der Wechselrichter hat keinen Wert angenommen: Von diesem Lauf gilt dort nichts."
EINMAL = "einmal 1034 = 0, 1038/1040 wie vorher geschrieben, danach nichts mehr"
RUHT = ("Der Akku steht jetzt bis zum Ende der Wartezeit (90 s) still. Regelt er danach nicht wieder selbst, die "
        "Batteriesteuerung am Wechselrichter von Hand zurückstellen.")


class Faelle:
    """Dieselben Fälle für beide Hersteller."""

    wie_netzladen = andere = ()  # Befehle derselben Betriebsart; (Schritt, Teil, Befehle einer anderen)
    frist = laenger = was = ""  # ``laenger``: so heißt die Frist, wenn dieser Lauf schon einen Rückfall gemessen hat
    frist_s = 0
    spaet = ""  # Schritt, bis zu dem ein Rückfall ausblieb
    # (Schritt, Teil, Verbindung darin: still, länger als ``laenger``; Schalter, mit denen er nie zurückfällt, ab Schritt)
    warten = ()

    def ohne_rueckweg(self, schritt, stellen=None, s=30, **kw):
        """„abbrechen“ in ``schritt``, und gleich darauf ist ``s`` Sekunden lang die Verbindung weg."""
        def alles(nb, gt, wr):
            nb.bei.append((schritt, 2, lambda: (knopf(gt)(), weg(s))))
            if stellen is not None:
                stellen(nb, gt, wr)
        x = self.lauf(alles, **kw)
        self.abgebrochen(x, schritt, "knopf")
        self.assertEqual([r for r in x.rueckwege() if r.geschrieben], [])
        return x

    def satz(self, x, vorlage: str) -> None:
        """Genau dieser der drei Sätze steht am Ende im Logbuch."""
        self.nur_satz(x.log[-1], vorlage, self.frist)

    def nur_satz(self, zeile: str, vorlage: str, frist: str) -> None:
        self.assertIn(vorlage.format(frist=frist, was=self.was), zeile)
        self.assertEqual([v for v, kern in KERN.items() if kern in zeile], [vorlage], zeile)

    # ---- Texte -------------------------------------------------------------------------------------------------------

    def test_nichts_gemessen(self):
        for teil in (1, 2):
            with self.subTest(teil=teil):
                self.satz(self.ohne_rueckweg("netzladen", teil=teil), SOLLTE)

    def test_rueckfall_in_diesem_lauf_gemessen(self):
        """In „netzladen_1500“ gilt wieder der Befehl, aus dem er vorher schon einmal zurückfiel."""
        self.nur_satz(self.ohne_rueckweg("netzladen_1500").log[-1], GEMESSEN, self.laenger)

    def test_kein_rueckfall_in_diesem_lauf(self):
        self.satz(self.ohne_rueckweg(self.spaet, self.haelt), NICHT)

    def test_frueherer_lauf(self):
        """Was ein gespeicherter Lauf gemessen hat, gilt, bis dieser etwas anderes misst."""
        for befehl in self.wie_netzladen:
            for urteil, satz in (("faellt_zurueck", GEMESSEN), ("faellt_nicht_zurueck", NICHT)):
                for teil in (1, 2):
                    with self.subTest(befehl, urteil=urteil, teil=teil):
                        self.satz(self.ohne_rueckweg("netzladen", self.merken((befehl, urteil)), teil=teil), satz)

    @staticmethod
    def merken(*rueckfaelle):
        def stellen(_nb, _gt, wr):
            wr.speicher.daten = gemerkt(wr.rahmen(), *rueckfaelle)
        return stellen

    def gemessen(self, *befehle):
        """Speicher, in dem ein früherer Lauf aus diesen Befehlen zurückfiel, nach so vielen Sekunden wie in ``laenger``."""
        def daten(rahmen):
            zeit = float(self.laenger.split("gemessen ")[1].split(" s")[0])
            lauf = TE.Lauf(2, (), tuple(TE.Rueckfall(b, "faellt_zurueck", zeit) for b in befehle))
            return TE.uebernehmen({}, rahmen, lauf, datetime.now(timezone.utc))
        return daten

    def test_abbruch_mitten_im_warten(self):
        """Er schreibt nichts mehr und wartet auf den Rückfall. Liegt der Akku dabei länger beim Befehl, als ein Rückfall je
        dauerte, hilft Abwarten nicht. Ist er eben zurückgefallen, schon: Die Uhr allein sagt das nicht."""
        for schritt, teil, ab, schalter, dort in self.warten:
            for haelt in (True, False):
                with self.subTest(schritt, teil=teil, haelt=haelt):
                    texte = []

                    async def danach(neu, texte=texte):
                        gt = neu()
                        self.assertEqual(await gt.async_starten(), ["noch_im_nachlauf"])
                        texte.append(gt.text("noch_im_nachlauf", True))

                    def stellen(nb, gt, wr, schritt=schritt, ab=ab, dort=dort, schalter=schalter if haelt else {}):
                        wr.speicher.daten = self.gemessen("netzladen", "entladen", "entladen_sperren")(wr.rahmen())
                        nb.bei += [(dort, 1, lambda: nb.setzen(**schalter)),
                                   (schritt, ab, lambda: (knopf(gt)(), weg(30)))]
                    x = self.lauf(stellen, teil=teil, danach=danach)
                    self.abgebrochen(x, schritt, "knopf")
                    letzte = max(r.zeit for r in x.nb.runden if r.geschrieben)
                    self.assertGreater(x.nb.runden[-1].zeit - letzte, float(self.laenger.split()[-2]))  # so lange her
                    self.nur_satz(x.log[-1], NICHT if haelt else GEMESSEN, self.laenger)
                    self.assertEqual("dort von Hand zurückstellen" in texte[0], haelt)

    def test_lange_gehalten_im_lauf_davor(self):
        """Was derselbe Gerätetest im Lauf davor sah, widerlegt in diesem nichts."""
        def stellen(_nb, gt, wr):
            gt._hielt_s = 500.0
            wr.speicher.daten = self.gemessen("netzladen")(wr.rahmen())
        self.nur_satz(self.ohne_rueckweg("netzladen", stellen).log[-1], GEMESSEN, self.laenger)

    def test_ja_nur_aus_demselben_befehl(self):
        """Mancher Wechselrichter fällt aus dem einen Befehl zurück und aus dem anderen nicht. Ein Nein zählt immer."""
        for schritt, teil, befehle in self.andere:
            for befehl in befehle:
                with self.subTest(schritt, befehl=befehl):
                    zeile = self.ohne_rueckweg(schritt, self.merken((befehl, "faellt_zurueck")), teil=teil).log[-1]
                    # hat dieser Lauf schon etwas gemessen, steht dessen Zeit da, aber nicht als gemessen für diesen Befehl
                    self.nur_satz(zeile, SOLLTE, self.frist if teil == 1 or schritt == "netzladen" else
                                  self.laenger.replace("gemessen ", ""))
                    if (schritt, befehl) != ("rueckfall_entladen", "netzladen"):  # das maß dieser Lauf eben selbst anders
                        self.satz(self.ohne_rueckweg(schritt, self.merken((befehl, "faellt_nicht_zurueck")), teil=teil),
                                  NICHT)

    def test_sagt_was_zu_tun_ist(self):
        """Auch wenn der Rückfall nicht gemessen ist: Regelt der Akku danach nicht selbst, hilft nur Zurückstellen."""
        self.assertIn(f"Tut er es nicht, {self.was} am Wechselrichter von Hand zurückstellen.",
                      self.ohne_rueckweg("netzladen").log[-1])

    def test_anderes_geraet_zaehlt_nicht(self):
        def stellen(_nb, _gt, wr):
            r = wr.rahmen()
            wr.speicher.daten = gemerkt(TE.Rahmen(r.hersteller, r.modell, "9.9.9", r.anlage, r.ui),
                                        ("entladen", "faellt_nicht_zurueck"))
        self.satz(self.ohne_rueckweg("netzladen", stellen), SOLLTE)

    def test_ohne_speicher(self):
        self.satz(self.ohne_rueckweg("netzladen", mit_speicher=False), SOLLTE)

    def test_englisch(self):
        def stellen(_nb, gt, _wr):
            gt.hass.config.language = "en"
        x = self.ohne_rueckweg("netzladen", stellen)
        self.assertIn("should fall back on its own after its", x.log[-1])
        self.assertIn("this has not been measured", x.log[-1])

    # ---- der nächste Lauf --------------------------------------------------------------------------------------------

    def erst_nach_der_frist(self, grund: str, wort_de: str, laufen) -> None:
        """Startet ein neuer Lauf erst wieder, wenn die Frist samt Nachlauf vorbei ist, und nennt der Grund die Uhrzeit?"""
        gesehen = []

        async def danach(neu):
            gt, loop = neu(), asyncio.get_running_loop()
            t0, n = loop.time(), len(gt.wr.nb.schreiben)
            for warten, soll in ((0, [grund]), (self.frist_s + 55, [grund]), (6, [])):
                await asyncio.sleep(warten)
                rest = t0 + self.frist_s + 60 - loop.time()
                self.assertEqual(await gt.async_starten(teil=2), soll)
                if soll:
                    self.assertEqual((gt.gruende, gt.laeuft, gt.zustand), (soll, False, "bereit"))
                    frei = datetime.now(timezone.utc) + timedelta(seconds=rest)
                    uhr = [(frei + timedelta(minutes=m)).strftime("%H:%M") for m in (0, 1)]
                    for de, wort in ((True, "ab {} Uhr"), (False, "from {}")):
                        text = gt.text(soll[0], de)
                        self.assertTrue(any(wort.format(u) in text for u in uhr), (text, uhr))
                        self.assertEqual(wort_de in text, de)
                    self.assertEqual(gt.attribute()["gruende_text"], [gt.text(soll[0], True)])
                    gesehen.append(rest)
            await gt.async_abbrechen()  # noch im Vorlauf
            self.assertEqual(len(gt.wr.nb.schreiben), n)
        laufen(lambda nb, _g, wr: setattr(wr, "nb", nb), danach)
        self.assertEqual(len(gesehen), 2)

    def test_startet_erst_nach_der_frist(self):
        """Auch nach dem Neuladen von 2.0: Bis dahin gilt am Wechselrichter vielleicht noch der alte Befehl."""
        self.erst_nach_der_frist("noch_im_nachlauf", "gilt vielleicht noch ein Befehl",
                                 lambda stellen, danach: self.ohne_rueckweg("netzladen", stellen, danach=danach))

    def erster_start(self, seit_schreiben: bool = False):
        """→ (Liste, ``danach``): In die Liste kommt, wie viele Sekunden nach dem Ende (oder nach dem letzten angenommenen
        Wert) der nächste Lauf starten darf."""
        zeiten = []

        async def danach(neu):
            gt, loop = neu(), asyncio.get_running_loop()
            t0 = max(r.zeit for r in gt.wr.nb.runden if r.geschrieben) if seit_schreiben else loop.time()
            while True:
                t = loop.time()  # das Lesen vor dem Lauf dauert selbst ein paar Sekunden
                if not await gt.async_starten(teil=1):
                    break
                await asyncio.sleep(1)
            zeiten.append(t - t0)
            await gt.async_abbrechen()
        return zeiten, danach

    @staticmethod
    def mit_nb(stellen):
        """``wr.nb``, damit ``danach`` an den Nachbau kommt."""
        def alles(nb, gt, wr):
            wr.nb = nb
            stellen(nb, gt, wr)
        return alles

    def test_frist_ist_die_laengste_gemessene_zeit(self):
        """Braucht der Wechselrichter länger, als im Dialog steht, zählt, was gemessen ist: aus dem Speicher, auch von einer
        anderen Firmware, oder aus diesem Lauf."""
        def stellen(_nb, _gt, wr):
            r = wr.rahmen()
            lauf = TE.Lauf(2, (), (TE.Rueckfall("netzladen", "faellt_zurueck", 189.0),))
            wr.speicher.daten = TE.uebernehmen({}, r, lauf, datetime.now(timezone.utc))
        zeiten, danach = self.erster_start()
        x = self.ohne_rueckweg("netzladen", self.mit_nb(stellen), danach=danach)
        frist = self.frist.replace(f"({self.frist_s} s)", "(gemessen 189 s)")
        self.nur_satz(x.log[-1], GEMESSEN, frist)
        self.assertAlmostEqual(zeiten[0], 189 + 60, delta=3)
        # aus diesem Lauf: ``laenger`` steht in ``test_rueckfall_in_diesem_lauf_gemessen``
        zeiten, danach = self.erster_start()
        self.ohne_rueckweg("netzladen_1500", self.mit_nb(lambda _nb, _g, _w: None), danach=danach)
        self.assertGreater(zeiten[0], self.frist_s + 60 + 5)

    def test_kein_nachlauf_wenn_nichts_ankam(self):
        """Lehnt der Wechselrichter jeden Wert ab, gilt dort nichts von diesem Lauf. Was der Lauf davor schrieb, zählt nicht
        mehr."""
        def lehnt_ab(code):
            def stellen(nb, gt, _w):
                nb.setzen(ausnahme_schreiben=code)
                gt._steht = {41259: {2289}, 1034: {-500.0}}
            return self.mit_nb(stellen)
        for teil in (1, 2):
            for code, frei in ((4, True), (2, True), (5, False), (11, False)):  # 5 und 11: vielleicht angekommen
                with self.subTest(teil=teil, code=code):
                    zeiten, danach = self.erster_start()

                    async def spaeter(neu, danach=danach):
                        neu().wr.nb.setzen(ausnahme_schreiben=0)
                        await danach(neu)
                    x = self.lauf(lehnt_ab(code), teil=teil, danach=spaeter)
                    self.assertEqual((x.gt.zustand, x.gt.gruende), ("abgebrochen", ["schreiben_abgelehnt"]))
                    self.assertEqual(zeiten[0] < 1, frei, zeiten)
                    if x.rueckwege():
                        self.assertEqual(NICHTS in x.log[-1], frei, x.log[-1])
                        self.assertEqual("von selbst zurück" in x.log[-1], not frei, x.log[-1])

    @staticmethod
    def eine_antwort_fehlt(nb) -> None:
        """Den nächsten Wert, den 2.0 schreibt, nimmt der Nachbau an oder nicht, aber er antwortet nicht."""
        echt = nb._antwort

        def einmal_ohne(funktion, daten):
            antwort = echt(funktion, daten)
            if funktion != 16:
                return antwort
            nb._antwort = echt
            return None
        nb._antwort = einmal_ohne

    def test_nachlauf_wenn_eine_antwort_ausblieb(self):
        """Auf den ersten Wert kommt keine Antwort, danach lehnt er alles ab: Der erste ist vielleicht angekommen."""
        def stellen(nb, _g, _w):
            nb.setzen(ausnahme_schreiben=4)
            self.eine_antwort_fehlt(nb)
        zeiten, danach = self.erster_start()

        async def spaeter(neu):
            neu().wr.nb.setzen(ausnahme_schreiben=0)
            await danach(neu)
        x = self.lauf(self.mit_nb(stellen), danach=spaeter)
        self.assertEqual((x.gt.zustand, x.gt.gruende), ("abgebrochen", ["schreiben_abgelehnt"]))
        self.assertGreater(zeiten[0], self.frist_s)
        self.assertNotIn(NICHTS, x.log[-1])

    def test_start_grund_nennt_das_zurueckstellen(self):
        """Fällt er gemessen nicht von selbst zurück, hilft Warten allein nicht: Der Grund nennt, was zu tun ist."""
        for urteil, hand in (("faellt_nicht_zurueck", True), ("faellt_zurueck", False)):
            texte = []

            async def danach(neu, texte=texte):
                gt = neu()
                self.assertEqual(await gt.async_starten(), ["noch_im_nachlauf"])
                texte += [gt.text("noch_im_nachlauf", de) for de in (True, False)]
            self.ohne_rueckweg("netzladen", self.merken(("netzladen", urteil)), danach=danach)
            de, en = texte
            self.assertEqual(f"er fällt nicht von selbst zurück: {self.was} dort von Hand zurückstellen, dann ab " in de,
                             hand)
            self.assertEqual("it does not fall back on its own: reset " in en, hand)
            self.assertRegex(de, r"ab \d\d:\d\d Uhr neu starten$")
            self.assertRegex(en, r"start again from \d\d:\d\d$")

    def startet_gleich(self, stellen=lambda _nb, _gt, _wr: None) -> None:
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(teil=1), [])
            await gt.async_abbrechen()

        def alles(nb, gt, wr):
            nb.bei.append(("netzladen", 2, knopf(gt)))
            stellen(nb, gt, wr)
        self.assertEqual(len(self.lauf(alles, danach=danach).rueckwege()), 1)

    def test_startet_nicht_waehrend_der_alte_noch_zurueckstellt(self):
        """Nach dem Neuladen gibt es schon einen neuen Gerätetest, während der alte noch den Rückweg schreibt."""
        gruende = []

        def stellen(nb, gt, wr):
            neu = type(gt)(gt.hass, gt.entry, wr)

            async def starten():
                gruende.append(await neu.async_starten())
            nb.bei += [("netzladen", 2, gt.async_stop), ("netzladen", 0, lambda: asyncio.ensure_future(starten()))]
        x = self.lauf(stellen)
        self.abgebrochen(x, "netzladen", "neuladen")
        self.assertEqual((gruende, len(x.rueckwege())), ([["noch_im_nachlauf"]], 1))

    def test_startet_nicht_wenn_der_alte_waehrend_des_lesens_aufhoert(self):
        """Beim Druck auf „starten“ lief der alte noch: Was der neue dann liest, stammt von dessen letztem Befehl."""
        gruende = []

        def stellen(nb, gt, wr):
            neu = type(gt)(gt.hass, gt.entry, wr)

            async def starten():
                start = asyncio.ensure_future(neu.async_starten())
                await asyncio.sleep(0)
                self.assertTrue(neu.laeuft)  # wartet auf die Verbindung
                gt.async_stop()
                gruende.append(await start)
                self.assertEqual((neu.gruende, neu.laeuft, neu.anfragen), (["noch_im_nachlauf"], False, 0))
            nb.bei.append(("netzladen", 2, lambda: asyncio.ensure_future(starten())))
        x = self.lauf(stellen)
        self.abgebrochen(x, "netzladen", "neuladen")
        self.assertEqual((gruende, len(x.rueckwege())), ([["noch_im_nachlauf"]], 1))

    def test_anderer_wechselrichter_darf(self):
        async def danach(neu):
            gt = neu()
            typ, host, port, geraet = gt.wr.ziel
            gt.wr.ziel = (typ, host, port, geraet + 1)
            self.assertNotEqual(await gt.async_starten(teil=1), ["noch_im_nachlauf"])
            await gt.async_abbrechen()
        self.ohne_rueckweg("netzladen", danach=danach)


@nur_neu
class Kostal(Faelle, KA.KostalLauf):
    frist, laenger, was = "Wartezeit (90 s)", "Wartezeit (gemessen 97 s)", "die Batteriesteuerung"
    frist_s, spaet = KA.WARTEZEIT_S, "entladen"
    wie_netzladen = ("netzladen", "entladen")  # ein Register
    andere = (("grenze_nach_halt", 2, wie_netzladen), ("entladen_sperren", 1, wie_netzladen), ("grenzen", 1, wie_netzladen))
    warten = (("zurueck", 1, 14, {"wartezeit_s": 1e6}, "netzladen"), ("rueckgabe", 2, 12, {"wartezeit_s": 1e6}, "entladen"))

    @staticmethod
    def haelt(nb, _g, _w):
        nb.setzen(wartezeit_s=1e6)

    def test_abbruch_wo_der_verbrauch_wie_der_befehl_ist(self):
        """Der Akku entlud schon im Vorlauf mit rund 500 W: Dass er es am Ende noch tut, widerlegt kein früheres Ja."""
        def stellen(nb, gt, wr):
            wr.speicher.daten = self.gemessen("netzladen", "entladen")(wr.rahmen())
            nb.bei.append(("zurueck", 14, lambda: (knopf(gt)(), weg(30))))
        x = self.lauf(stellen, teil=1, last=520)
        self.abgebrochen(x, "zurueck", "knopf")
        self.nur_satz(x.log[-1], GEMESSEN, self.laenger)

    def test_rueckweg_kam_an_obwohl_er_haelt(self):
        """Hält er länger als gemessen, hält er danach auch 1034 = 0: Der Akku stünde, bis es jemand zurückstellt."""
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), ["steht_noch"])
            self.assertIn("dort von Hand zurückstellen", gt.text("steht_noch", True))

        for min_soc, entladen, w in ((5.0, "folgt", 500.0), (50.0, "nicht_pruefbar", -500.0)):  # hier zuletzt das Laden
            with self.subTest(w=w):
                def stellen(nb, gt, wr, min_soc=min_soc):
                    wr.speicher.daten = self.gemessen("netzladen", "entladen")(wr.rahmen())
                    self.haelt(nb, gt, wr)
                    nb.werte[1042] = ("f32", min_soc)
                    nb.bei.append(("zurueck", 14, knopf(gt)))
                x = self.lauf(stellen, teil=1, danach=danach)
                self.assertEqual((x.eintrag("entladen")["ergebnis"], x.gt.wr.werte["akku_w"]), (entladen, w))
                self.assertIn(f", {EINMAL}. ", x.log[-1])
                self.satz(x, NICHT)

    def test_wartezeit_inzwischen_laenger(self):
        """Früher fiel er nach 97 s zurück, seither steht die Wartezeit auf 180 s. Hält er 130 s lang, widerlegt das nichts,
        hält er länger als 180 s, schon."""
        ruht = RUHT.replace("90 s", "180 s")
        for ab, haelt, satz in ((14, False, ruht), (14, True, ruht), (21, True, NICHT.format(was=self.was))):
            with self.subTest(ab=ab, haelt=haelt):
                def stellen(nb, gt, wr, ab=ab, haelt=haelt):
                    nb.wartezeit_s = 1e6 if haelt else 180.0
                    wr.speicher.daten = self.gemessen("netzladen", "entladen")(wr.rahmen())
                    nb.bei.append(("zurueck", ab, knopf(gt)))
                x = self.lauf(stellen, teil=1, kt_wartezeit=180)
                self.abgebrochen(x, "zurueck", "knopf")
                self.assertEqual([t for t in (ruht, NICHT.format(was=self.was)) if t in x.log[-1]], [satz], x.log[-1])

    def test_rueckweg_kam_an(self):
        """Mit 1034 = 0 steht der Akku, bis der Wechselrichter zurückfällt. Tut er das nicht, muss es jemand sagen."""
        for teil in (1, 2):
            with self.subTest(teil=teil):
                x = self.lauf(lambda nb, gt, _w: nb.bei.append(("netzladen", 2, knopf(gt))), teil=teil)
                self.assertTrue(ohne_intern(x.log[-1]).endswith(f", {EINMAL}. {RUHT}"), x.log[-1])

        def stellen(nb, gt, wr):
            self.haelt(nb, gt, wr)
            nb.bei.append(("entladen", 2, knopf(gt)))
        x = self.lauf(stellen)
        self.satz(x, NICHT)
        self.assertNotIn(RUHT, x.log[-1])

    def test_startet_auch_nach_dem_rueckweg_erst_nach_der_frist(self):
        """1034 = 0 hält den Akku fest, bis der Wechselrichter zurückfällt: So lange misst ein neuer Lauf nur Stillstand."""
        def laufen(stellen, danach):
            def alles(nb, gt, wr):
                stellen(nb, gt, wr)
                nb.bei.append(("netzladen", 2, knopf(gt)))
            self.assertEqual(len(self.lauf(alles, danach=danach).rueckwege()), 1)
        self.erst_nach_der_frist("steht_noch", "der Akku steht nach dem letzten Lauf noch still", laufen)

    def test_startet_gleich_wenn_der_akku_nicht_steht(self):
        """Regelt der Kostal mit 1034 = 0 selbst weiter (A2), gibt es nichts abzuwarten."""
        self.startet_gleich(lambda _nb, _gt, wr: setattr(
            wr.speicher, "daten", gemerkt(wr.rahmen(), befunde=(("A2", "regelt"),))))

    def test_rueckweg_kam_an_englisch(self):
        def stellen(nb, gt, _wr):
            gt.hass.config.language = "en"
            nb.bei.append(("netzladen", 2, knopf(gt)))
        self.assertTrue(ohne_intern(self.lauf(stellen).log[-1]).endswith(
            "nothing after that. The battery now stands still until the timeout (90 s) ends. If it does not regulate itself "
            "again after that, reset battery control on the inverter by hand."))

    def test_rueckweg_haelt_den_akku_nicht_an(self):
        """Regelt der Kostal mit 1034 = 0 selbst weiter (A2), steht der Akku nach dem Rückweg nicht still."""
        def stellen(nb, gt, _wr):
            nb.setzen(null_ist_frei=True)
            nb.bei.append(("grenze_nach_halt", 2, knopf(gt)))
        self.assertTrue(ohne_intern(self.lauf(stellen).log[-1]).endswith(f"{EINMAL}."))

        def frueher(nb, gt, wr):
            nb.bei.append(("netzladen", 2, knopf(gt)))
            wr.speicher.daten = gemerkt(wr.rahmen(), befunde=(("A2", "regelt"),))
        self.assertTrue(ohne_intern(self.lauf(frueher).log[-1]).endswith(f"{EINMAL}."))

    # ---- Rückweg am Schluss, dann erst der Abbruch -------------------------------------------------------------------

    def am_schluss(self, *bei, danach=None, nach_schreiben=(), **schalter):
        """Kein Rückfall gemessen: Am Schluss schreibt der Lauf den Rückweg selbst. ``bei`` geschieht danach."""
        def stellen(nb, gt, wr):
            self.haelt(nb, gt, wr)
            nb.bei += [("freigeben", n, lambda fn=fn: fn(nb, gt)) for n, fn in bei]
            nb.nach_schreiben += [("freigeben", reg, lambda fn=fn: fn(nb, gt)) for reg, fn in nach_schreiben]
        return self.lauf(stellen, danach=danach, **schalter)

    def einmal(self, x, grund: str) -> None:
        """Der Rückweg steht genau einmal ganz am Wechselrichter, und das Logbuch sagt es."""
        self.abgebrochen(x, "freigeben", grund)
        self.assertEqual([sorted(r.geschrieben) for r in x.nb.runden if r.schritt == "freigeben" and r.versuche],
                         [sorted(KA.RUECKWEG)])
        e = x.gt.protokoll[-1]
        self.assertEqual((e["rueckweg"], e["rueckweg_schon_da"]), ({str(r): w for r, w in KA.RUECKWEG}, True))
        self.assertIn(", der Rückweg war schon geschrieben, danach nichts mehr. ", x.log[-1])
        self.satz(x, NICHT)

    def test_abbruch_nach_dem_rueckweg_am_schluss(self):
        """Noch einmal geschrieben finge die Wartezeit von vorn an. Auch der nächste Lauf wartet nur ab dem Rückweg, nicht ab
        dem Abbruch 30 s später."""
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), ["steht_noch"])
            await asyncio.sleep(self.frist_s + KA.NACHLAUF_S - 25)
            self.assertNotIn("steht_noch", await gt.async_starten())  # nach „Ladestand“ passt dieser noch nicht
            await gt.async_abbrechen()
        for was, grund, fn in (("Knopf", "knopf", lambda _nb, gt: knopf(gt)()),
                               ("Neuladen", "neuladen", lambda _nb, gt: gt.async_stop()),
                               ("Verbindung weg", "lesefehler", lambda _nb, _gt: weg(35)),
                               ("Ladestand", "ladestand_abbruch", lambda nb, _gt: nb.werte.update({514: ("u16", 20)}))):
            with self.subTest(was):
                self.einmal(self.am_schluss((4, fn), danach=danach), grund)

    def test_abbruch_gleich_nach_dem_letzten_wert(self):
        """Alles ist angenommen, der Lauf liest nur noch zurück: Auch dann ist der Rückweg schon da."""
        def gleich(_nb, gt):
            async def druecken(n=gt._saetze):
                while gt._saetze == n:
                    await asyncio.sleep(0.001)  # mit 0 bliebe die Uhr stehen
                await gt.async_abbrechen()
            asyncio.ensure_future(druecken())
        self.einmal(self.am_schluss((1, gleich)), "knopf")

    def test_abbruch_mitten_im_rueckweg_am_schluss(self):
        """Kam er nur teilweise an, schreibt der Abbruch ihn einmal ganz."""
        x = self.am_schluss(nach_schreiben=[(KA.LADEN, lambda _nb, gt: knopf(gt)())])
        self.abgebrochen(x, "freigeben", "knopf")
        self.assertEqual([sorted(r.geschrieben) for r in x.rueckwege()], [sorted(KA.RUECKWEG)])
        self.assertNotIn("rueckweg_schon_da", x.gt.protokoll[-1])

    def test_rueckweg_am_schluss_liest_sich_anders(self):
        """Angenommen, aber 1034 zeigt etwas anderes: nicht noch einmal schreiben, aber der nächste Lauf wartet."""
        starts = []

        async def danach(neu):
            gt = neu()
            starts.append(await gt.async_starten())
            await gt.async_abbrechen()
        x = self.am_schluss(nach_schreiben=[(KA.ENTLADEN, lambda nb, _gt: nb.befehl.update({KA.SOLL: -2000.0}))],
                            danach=danach)
        self.einmal(x, "zurueckgelesen")
        self.assertEqual(starts, [["noch_im_nachlauf"]])

    # ---- Teil 1 ------------------------------------------------------------------------------------------------------

    def test_teil_1_haelt_noch(self):
        """Der letzte Befehl gilt nach dem Ende weiter: Das Logbuch sagt, was zu tun ist, und der nächste Lauf hielte ihn
        für die Werte von vorher. Geschrieben wird dafür nichts."""
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), ["noch_im_nachlauf"])
            for de, wort in ((True, "Rückweg"), (False, "way back")):
                self.assertNotIn(wort, gt.text("noch_im_nachlauf", de))
        x = self.lauf(self.haelt, teil=1, danach=danach)
        self.codes(x, {"zurueck": ("grund", "haelt_noch")})
        self.assertEqual((x.gt.zustand, x.rueckwege(), ohne_intern(x.log[-1])), ("fertig", [], "fertig."))
        self.assertIn(NICHT.format(was=self.was), x.log[-2])
        self.assertEqual([r for r in x.nb.im_schritt("zurueck") if r.versuche], [])

    def test_teil_1_rueckfall_nicht_geprueft(self):
        """Passt die Leistung am Ende zu nichts oder zu beidem, gilt der letzte Befehl vielleicht noch. Lief kein Sollwert,
        war das die Grenze von 500 W: Dann schreibt er am Ende einmal die Grenzen von vorher, und nichts gilt mehr."""
        nur_grenzen = {"kt_netzladen": False}  # und der Ladestand zu nahe am Minimum für „Entladen“
        fertig = (("nicht_pruefbar", "unklar"), ("nicht_pruefbar", "gleich"), ("nicht_pruefbar", "keine_messung"))
        for was, last, am_ende, haelt, options, soll, rest in (
                ("steht am Ende nahe am Befehl", 1500, 570, False, {}, fertig[0], True),
                ("Last wie der Befehl", 300, None, True, {}, fertig[1], True),
                ("Last wie die Grenze", 700, None, True, nur_grenzen, fertig[1], False),
                ("Last unter der Grenze", 150, None, True, nur_grenzen, fertig[1], False),
                ("Grenze gilt noch", 1500, None, True, nur_grenzen, ("folgt_nicht", "haelt_noch"), False),
                ("Grenze gilt noch, Sonne", -1500, None, True, nur_grenzen, ("folgt_nicht", "haelt_noch"), False),
                ("knapp neben der Grenze", 1500, 570, False, nur_grenzen, fertig[0], False),
                ("Grenze gilt nicht mehr", 1500, None, False, nur_grenzen, ("folgt", None), False),
                ("anders, aber sicher los", 1500, 2600, False, {}, ("nicht_pruefbar", "losgelassen"), False),
                ("anders, sicher los, Grenze", 1500, 2600, False, nur_grenzen, ("nicht_pruefbar", "losgelassen"), False)):
            with self.subTest(was):
                starts = []

                async def danach(neu, starts=starts):
                    gt = neu()
                    starts.append(await gt.async_starten())
                    self.assertEqual("dort von Hand zurückstellen" in gt.text("noch_im_nachlauf", True),
                                     rest and soll == ("folgt_nicht", "haelt_noch"))
                    await gt.async_abbrechen()

                def stellen(nb, gt, wr, am_ende=am_ende, haelt=haelt, grenzen=bool(options)):
                    if haelt:
                        self.haelt(nb, gt, wr)
                    if grenzen:
                        nb.werte[1042] = ("f32", 49.0)
                    if am_ende is not None:
                        nb.bei.append(("zurueck", 3, lambda: nb.last(am_ende)))
                x = self.lauf(stellen, teil=1, last=last, danach=danach, **options)
                e = x.eintrag("zurueck")
                self.assertEqual(((e["ergebnis"], e["grund"]), x.gt.zustand, x.rueckwege()), (soll, "fertig", []))
                self.assertEqual(starts, [["noch_im_nachlauf"] if rest else []])
                self.assertEqual("Ob der Wechselrichter wieder selbst regelt, ist damit nicht geprüft" in x.log[-2],
                                 rest and soll in fertig, x.log[-2])
                geschrieben = [r.geschrieben for r in x.nb.im_schritt("zurueck") if r.versuche]
                if options:
                    self.assertEqual((geschrieben, x.log[-2]), (
                        [KA.OFFEN], "einmal 1038/1040 wie vorher geschrieben, danach nichts mehr"))
                    self.assertEqual(e["rueckweg"], {str(r): w for r, w in KA.OFFEN})
                else:
                    self.assertEqual((geschrieben, "rueckweg" in e), ([], False))
                self.assertEqual("von Hand zurück" in x.log[-2], rest, x.log[-2])
                if soll != ("folgt", None):  # aus einer Grenze misst er keinen Rückfall
                    self.assertNotIn("faellt_nicht_zurueck", str(x.speicher.daten))

    def test_teil_1_nahe_am_befehl_ist_kein_beleg(self):
        """Der Akku entlädt am Ende von selbst mit 450 W: „Fällt nicht zurück“ sperrte das Steuern, das darf kein Zufall."""
        for am_ende, soll, gespeichert in ((450, ("nicht_pruefbar", "unklar"), "nicht_gemessen"),
                                           (550, ("nicht_pruefbar", "unklar"), "nicht_gemessen"),
                                           (451, ("folgt_nicht", "haelt_noch"), "faellt_nicht_zurueck")):
            with self.subTest(am_ende):
                x = self.lauf(lambda nb, _g, _w, w=am_ende: nb.bei.append(("zurueck", 3, lambda: nb.last(w))), teil=1,
                              last=900)
                e = x.eintrag("zurueck")
                self.assertEqual((e["ergebnis"], e["grund"]), soll)
                self.assertEqual(x.speicher.daten["kostal"]["rueckfall"]["entladen"]["urteil"], gespeichert)

    def test_steht_noch_nennt_das_zurueckstellen(self):
        """Der Rückweg kam an, aber 1034 = 0 hält den Akku fest, bis es jemand von Hand zurückstellt."""
        for urteil, hand in (("faellt_nicht_zurueck", True), ("faellt_zurueck", False)):
            texte = []

            async def danach(neu, texte=texte):
                gt = neu()
                self.assertEqual(await gt.async_starten(), ["steht_noch"])
                texte += [gt.text("steht_noch", de) for de in (True, False)]

            def stellen(nb, gt, wr, urteil=urteil):
                self.merken(("entladen", urteil))(nb, gt, wr)
                nb.bei.append(("netzladen", 2, knopf(gt)))
            self.lauf(stellen, danach=danach)
            self.assertRegex(texte[0], r"^der Akku steht nach dem letzten Lauf noch still.* ab \d\d:\d\d Uhr neu starten$")
            self.assertRegex(texte[1], r"^the battery still stands still after the last run.* again from \d\d:\d\d$")
            self.assertEqual("fällt nicht von selbst zurück: die Batteriesteuerung dort von Hand zurückstellen" in texte[0],
                             hand)

    # ---- Lesen -------------------------------------------------------------------------------------------------------

    def test_eine_modbus_ausnahme_beim_lesen(self):
        """Eine allein zählt wie ein fehlender Messwert, erst die zweite hintereinander bricht ab."""
        for teil, register in ((1, 582), (2, 582), (2, 514)):
            for sekunden, bricht_ab in ((8, False), (18, True)):
                with self.subTest(teil=teil, register=register, sekunden=sekunden):
                    def stellen(nb, _g, _w, register=register, sekunden=sekunden):
                        def fehlt():
                            wert = nb.werte.pop(register)
                            asyncio.get_running_loop().call_later(sekunden, nb.werte.update, {register: wert})
                        nb.bei.append(("netzladen", 3, fehlt))
                    x = self.lauf(stellen, teil=teil)
                    if bricht_ab:
                        self.assertEqual(self.abgebrochen(x, "netzladen", "lesefehler", 2)["info"], "Modbus 2")
                        self.assertEqual(len(x.nb.im_schritt("netzladen")), 4)
                    else:
                        self.assertEqual((x.gt.zustand, x.eintrag("netzladen")["ergebnis"]), ("fertig", "folgt"))

    def test_teil_1_faellt_zurueck(self):
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), [])
            await gt.async_abbrechen()
        x = self.lauf(teil=1, danach=danach)
        self.assertNotIn("von Hand zurück", x.log[-2])

    def test_rueckweg_abgelehnt(self):
        def stellen(nb, gt, _w):
            nb.bei += [("netzladen", 2, knopf(gt)), ("netzladen", 0, lambda: nb.setzen(ausnahme_schreiben=4))]

        async def danach(neu):
            self.assertEqual(await neu().async_starten(), ["noch_im_nachlauf"])
        x = self.lauf(stellen, danach=danach)
        self.assertEqual(x.gt.protokoll[-1]["rueckweg_abgelehnt"], [str(r) for r in (1034, 1038, 1040)])
        self.satz(x, SOLLTE)

    def test_haelt_aus_dem_befund(self):
        """Auch „der Akku steht bis zum Schluss still“ (A3) heißt: Er fällt nicht zurück."""
        def stellen(_nb, _gt, wr):
            wr.speicher.daten = gemerkt(wr.rahmen(), befunde=(("A3", "haelt"),))
        self.satz(self.ohne_rueckweg("netzladen", stellen), NICHT)

    def test_grenzen_von_500_watt(self):
        """Genau 500 W sind keine Grenze, die ohne Befehl gilt: So stünde es da, wenn ein früherer Lauf sie hinterließ."""
        for register, name in ((KA.LADEN, "laden"), (KA.ENTLADEN, "entladen")):
            for teil in (1, 2):
                for w, soll in ((500.0, ["grenzen_klein"]), (499.0, ["grenzen_klein"]), (501.0, [])):
                    with self.subTest(name, teil=teil, w=w):
                        def stellen(nb, gt, _wr, register=register, w=w):
                            nb.werte[register] = ("f32", w)
                            nb.bei.append(("vorlauf", 1, knopf(gt)))
                        self.assertEqual(self.lauf(stellen, teil=teil).gruende, soll)


@nur_neu
class Sma(Faelle, SA.SmaLauf):
    frist, laenger, was = "Rückfallzeit (100 s)", "Rückfallzeit (gemessen 109 s)", "die Betriebsart des Akkus"
    frist_s, spaet = SA.RUECKFALL_S, "rueckfall_entladen"
    wie_netzladen = ("netzladen",)
    andere = (("netzladen", 2, ("entladen", "entladen_sperren")), ("rueckfall_entladen", 2, ("netzladen", "laden_sperren")),
              ("entladen_sperren", 1, ("netzladen", "entladen")))
    warten = (("rueckfall_laden", 2, 19, {"zwang_bleibt": True}, "rueckfall_laden"),
              ("rueckfall_entladen", 2, 19, {"zwang_bleibt": True}, "rueckfall_entladen"),
              ("rueckfall", 1, 14, {"kein_rueckfall": True}, "rueckfall"))

    def test_sperren_und_automatik_sind_eine_betriebsart(self):
        for schritt in ("laden_sperren", "grenzen"):
            self.satz(self.ohne_rueckweg(schritt, self.merken(("entladen_sperren", "faellt_zurueck")), teil=1), GEMESSEN)

    @staticmethod
    def haelt(nb, _g, _w):
        nb.setzen(zwang_bleibt=True)

    def test_startet_gleich_wenn_der_rueckweg_ankam(self):
        """„Automatik offen“ hält nichts fest: Der SMA regelt sofort wieder selbst."""
        self.startet_gleich()

    # ---- Der letzte Befehl gilt am Ende noch -------------------------------------------------------------------------

    def haelt_am_ende(self, schritt: str, w: float, urteile, **kw):
        """Von ``schritt`` an bleibt der Akku bei ``w``, egal was kommt. → (Lauf, Start-Grund danach samt Text)"""
        starts = []

        async def danach(neu):
            gt = neu()
            starts.append((await gt.async_starten(), gt.text("noch_im_nachlauf", True)))
            await gt.async_abbrechen()

        def stellen(nb, gt, wr):
            self.merken(*urteile)(nb, gt, wr)
            nb.bei.append((schritt, 1, lambda: nb.setzen(akku_w=lambda: w)))
        return self.lauf(stellen, danach=danach, **kw), starts[0]

    def test_haelt_am_ende_den_letzten_befehl(self):
        """Kein Abbruch, geschrieben wird nichts mehr: Das Logbuch sagt, was zu tun ist, und der nächste Lauf wartet."""
        for teil, schritt, w, befehl, options in (
                (2, "automatik", -3000.0, "netzladen", {}), (1, "zurueck", 500.0, "entladen", {}),
                (1, "zurueck", -500.0, "netzladen", {"smt_entladen": False})):
            for urteil, satz in (("faellt_nicht_zurueck", NICHT), ("faellt_zurueck", None), (None, SOLLTE)):
                with self.subTest(teil=teil, w=w, urteil=urteil):
                    x, (grund, text) = self.haelt_am_ende(schritt, w, () if urteil is None else ((befehl, urteil),),
                                                          teil=teil, **options)
                    self.assertEqual((x.gt.zustand, x.gt.protokoll[-1 if teil == 2 else -2]["grund"]),
                                     ("fertig", "haelt_noch"))
                    self.assertEqual((grund, x.rueckwege()), (["noch_im_nachlauf"], []))
                    zeile = next(z for z in reversed(x.log[:-1]) if "zurückstellen" in z or "von Hand zurück" in z
                                 or "nur abwarten" in z)
                    if teil == 1:
                        self.nur_satz(zeile, satz or GEMESSEN, self.frist)
                    elif satz != NICHT:  # aus dem Laden fiel er in diesem Lauf schon zurück
                        self.nur_satz(zeile, GEMESSEN, self.laenger)
                    self.assertEqual("dort von Hand zurückstellen" in text, urteil == "faellt_nicht_zurueck" and teil == 1)

    def test_haelt_erst_noch_und_faellt_dann_zurueck(self):
        """Der letzte Schritt sah ihn wieder selbst regeln: Dann gilt der Befehl nicht mehr."""
        zeiten, danach = self.erster_start()

        def stellen(nb, _g, _w):
            echt = nb.akku_w
            nb.bei += [("zurueck", 1, lambda: nb.setzen(akku_w=lambda: 500.0)),
                       ("rueckfall", 1, lambda: nb.setzen(akku_w=echt))]
        x = self.lauf(self.mit_nb(stellen), teil=1, danach=danach)
        self.codes(x, {"zurueck": ("grund", "haelt_noch"), "rueckfall": ("ergebnis", "folgt")})
        self.assertEqual((x.gt.zustand, zeiten), ("fertig", [0.0]))
        self.assertNotIn("von Hand", " ".join(x.log[-3:]))

    def haelt_und_abbruch(self, ab: int, zeile: str, laenger: str | None = None, **kw):
        """In „Zurück“ bleibt er bei 500 W, in „Rückfall“ drückt jemand in der ``ab``-ten Verbindung „abbrechen“. ``zeile``:
        dieser Satz steht dann im Logbuch. → (Lauf, wann der nächste Lauf starten darf, dessen Start-Grund)"""
        zeiten, danach = self.erster_start(seit_schreiben=True)
        texte = []

        async def grund(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), ["noch_im_nachlauf"])
            texte.append(gt.text("noch_im_nachlauf", True))
            await danach(neu)

        def stellen(nb, gt, wr, urteile=kw.pop("daten", None)):
            wr.nb = nb
            if urteile is not None:
                wr.speicher.daten = urteile(wr.rahmen())
            nb.bei += [("zurueck", 1, lambda: nb.setzen(akku_w=lambda: 500.0, kein_rueckfall=True)),
                       ("rueckfall", ab, knopf(gt))]
        x = self.lauf(stellen, teil=1, danach=grund, **kw)
        self.codes(x, {"zurueck": ("grund", "haelt_noch")})
        self.abgebrochen(x, "rueckfall", "knopf")
        self.nur_satz(x.log[-1], zeile, laenger or self.frist)
        return x, zeiten[0], texte[0]

    def test_haelt_noch_und_abbruch_danach(self):
        """Dass „Automatik offen“ nicht wirkte, weiß der Lauf aus „Zurück“. Auch wenn er danach abbricht und den Rückweg ganz
        schreibt, gilt dort vielleicht noch der Befehl von davor, oder die Sperre aus „Rückfall“."""
        ja, nein = "faellt_zurueck", "faellt_nicht_zurueck"
        for urteile, satz in (((), SOLLTE), ((("entladen", ja),), SOLLTE), ((("entladen_sperren", ja),), SOLLTE),
                              ((("entladen", ja), ("entladen_sperren", ja)), GEMESSEN), ((("entladen", nein),), NICHT)):
            for ab, rueckweg in ((1, "geschrieben"), (3, "geschrieben"), (25, "nicht_noetig")):
                with self.subTest(urteile, ab=ab):
                    x, frei_s, text = self.haelt_und_abbruch(ab, satz, daten=lambda r, u=urteile: gemerkt(r, *u))
                    self.assertEqual((x.gt.protokoll[-1]["rueckweg"], len(x.rueckwege())),
                                     (rueckweg, int(rueckweg == "geschrieben")))
                    self.assertAlmostEqual(frei_s, self.frist_s + 60, delta=5)
                    self.assertEqual("dort von Hand zurückstellen" in text, satz == NICHT)

    def test_abbruch_im_rueckfall_ohne_halten(self):
        """Regelte er in „Zurück“ wieder selbst, hebt „Automatik offen“ auch die Sperre auf: kein Hinweis und keine
        Wartezeit."""
        for ab in (1, 3, 12):
            with self.subTest(ab):
                zeiten, danach = self.erster_start()
                x = self.lauf(self.mit_nb(lambda nb, gt, _w, ab=ab: nb.bei.append(("rueckfall", ab, knopf(gt)))), teil=1,
                              danach=danach)
                self.abgebrochen(x, "rueckfall", "knopf")
                self.assertEqual((x.eintrag("zurueck")["ergebnis"], len(x.rueckwege()), zeiten), ("folgt", 1, [0.0]))
                self.assertTrue(x.log[-1].endswith(
                    "einmal „Automatik mit offenen Grenzen“ geschrieben, danach nichts mehr"), x.log[-1])

    def test_halten_gilt_nur_fuer_diesen_lauf(self):
        """Derselbe Gerätetest noch einmal gestartet: Was er im Lauf davor sah, zählt nicht mehr."""
        gesehen = []

        def stellen(nb, gt, _wr):
            nb.bei += [("zurueck", 1, lambda: nb.setzen(akku_w=lambda: 500.0)), ("rueckfall", 2, knopf(gt))]

        async def danach(neu):
            gt = neu().wr.nb.gt
            geschrieben = gt.anfragen
            await asyncio.sleep(self.frist_s + 65)
            self.assertEqual(await gt.async_starten(teil=1), [])
            await asyncio.sleep(5)
            await gt.async_abbrechen()  # noch im Vorlauf
            gesehen.append(LOGBUCH[-1])
            self.assertEqual((await gt.async_starten(teil=1), gt.anfragen), ([], 0))
            await gt.async_abbrechen()
            gt.anfragen = geschrieben  # verglichen wird der ganze Lauf mit dem Nachbau
        self.lauf(self.mit_nb(stellen), teil=1, danach=danach)
        self.assertTrue(gesehen[0].endswith(", danach nichts mehr geschrieben"), gesehen)

    # ---- Ein früheres Ja, das der Lauf eben widerlegt hat ------------------------------------------------------------

    def test_verspricht_nichts_was_er_eben_widerlegt_hat(self):
        """Hält er noch, obwohl das letzte Schreiben länger her ist als jeder gemessene Rückfall, hilft Abwarten nicht. Fiel
        er am Ende des Schritts gerade zurück, stimmt „nur abwarten“ weiter."""
        nur_laden = {"smt_entladen": False}  # dann ist nach „Zurück“ Schluss
        for teil, schritt, w, bleibt, schritt_s, options, von_hand in (
                (2, "automatik", -3000.0, True, 60, {}, False), (2, "automatik", -3000.0, True, 120, {}, True),
                (2, "automatik", -3000.0, False, 120, {}, False),
                (1, "zurueck", -500.0, True, 60, nur_laden, False), (1, "zurueck", -500.0, True, 130, nur_laden, True),
                (1, "zurueck", -500.0, False, 130, nur_laden, False),
                (1, "zurueck", 500.0, True, 60, {}, True), (1, "zurueck", 500.0, False, 60, {}, False)):
            with self.subTest(teil=teil, w=w, bleibt=bleibt, schritt_s=schritt_s):
                texte = []

                async def danach(neu, texte=texte):
                    gt = neu()
                    self.assertEqual(await gt.async_starten(), ["noch_im_nachlauf"])
                    texte.append(gt.text("noch_im_nachlauf", True))

                def stellen(nb, _g, wr, schritt=schritt, w=w, bleibt=bleibt):
                    wr.speicher.daten = self.gemessen("netzladen", "entladen", "entladen_sperren")(wr.rahmen())
                    nb.bei.append((schritt, 1, lambda: nb.setzen(akku_w=lambda: w, kein_rueckfall=bleibt)))
                x = self.lauf(stellen, teil=teil, danach=danach, smt_schritt=schritt_s, **options)
                self.codes(x, {schritt: ("grund", "haelt_noch")})
                self.assertEqual(x.gt.zustand, "fertig")
                zeile, = [z for z in x.log if any(kern in z for kern in KERN.values())]
                self.nur_satz(zeile, NICHT if von_hand else GEMESSEN, self.laenger)
                self.assertEqual("er fällt nicht von selbst zurück: die Betriebsart des Akkus dort von Hand zurückstellen, "
                                 "dann ab " in texte[0], von_hand)

    def test_verspricht_auch_nach_einem_abbruch_nichts_widerlegtes(self):
        """In „Rückfall“ schreibt er nichts mehr: Lag der Akku dort länger beim Befehl, als ein Rückfall je dauerte, zählt
        das auch nach dem Rückweg."""
        daten = self.gemessen("entladen", "entladen_sperren")
        for ab, von_hand in ((3, False), (15, True), (25, True)):
            with self.subTest(ab):
                _x, _s, text = self.haelt_und_abbruch(ab, NICHT if von_hand else GEMESSEN, self.laenger, daten=daten)
                self.assertEqual("dort von Hand zurückstellen" in text, von_hand)

    def test_sauberer_lauf_bekommt_weder_hinweis_noch_wartezeit(self):
        for teil in (1, 2):
            for schritt_s in (60, 120, 150):
                with self.subTest(teil=teil, schritt_s=schritt_s):
                    zeiten, danach = self.erster_start()

                    def stellen(nb, _g, wr):
                        wr.nb = nb
                        wr.speicher.daten = self.gemessen("netzladen", "entladen", "entladen_sperren")(wr.rahmen())
                    x = self.lauf(stellen, teil=teil, danach=danach, smt_schritt=schritt_s)
                    self.assertEqual((x.gt.zustand, zeiten), ("fertig", [0.0]))
                    self.assertEqual([z for z in x.log if any(kern in z for kern in KERN.values())], [])

    def test_ja_muss_fuer_alles_gelten_was_dort_stehen_kann(self):
        """Der Rückweg hört nach dem ersten Wert ohne Antwort auf: Dort gilt das Laden noch oder schon die Automatik."""
        ja = "faellt_zurueck"
        for urteile, satz in (((("netzladen", ja),), SOLLTE), ((("entladen_sperren", ja),), SOLLTE),
                              ((("netzladen", ja), ("entladen_sperren", ja)), GEMESSEN)):
            with self.subTest(urteile):
                self.satz(self.ohne_antwort(urteile), satz)

    def ohne_antwort(self, urteile):
        def stellen(nb, gt, wr):
            self.merken(*urteile)(nb, gt, wr)
            nb.bei += [("netzladen", 2, knopf(gt)), ("netzladen", 2, lambda: self.eine_antwort_fehlt(nb))]
        x = self.lauf(stellen)
        self.assertEqual((x.gt.protokoll[-1]["rueckweg"], len(x.rueckwege()[0].versuche)), ("fehler", 1))
        return x

    def test_teil_1_regelt_am_ende_wieder(self):
        """Nach „Zurück auf Automatik“ regelt er selbst: kein Wort dazu, und der nächste Lauf darf gleich."""
        zeiten, danach = self.erster_start()
        x = self.lauf(self.mit_nb(lambda _nb, _g, _w: None), teil=1, danach=danach)
        self.assertEqual((x.gt.zustand, zeiten), ("fertig", [0.0]))
        self.assertNotIn("von Hand", " ".join(x.log[-3:]))

    # ---- „Automatik offen“ wirkt vielleicht als Sperre ---------------------------------------------------------------

    def test_abbruch_in_schritt_1(self):
        """Dort steht nur „Automatik offen“. Bei manchem Gerät sperrt das, also wartet der nächste Lauf ab dem Schreiben,
        außer ein früherer Lauf hat belegt, dass damit nichts begrenzt ist."""
        def frei(befehl):
            def stellen(_nb, _gt, wr):
                lauf = TE.Lauf(1, (TE.Ergebnis(befehl, "folgt", None, 0, 1500.0),))
                wr.speicher.daten = TE.uebernehmen({}, wr.rahmen(), lauf, datetime.now(timezone.utc))
            return stellen
        for was, fn, wartet in (("nie gemessen", lambda _nb, _g, _w: None, True), ("Laden frei", frei("frei_laden"), False),
                                ("Entladen frei", frei("frei_entladen"), False), ("andere", frei("laden_sperren"), True)):
            with self.subTest(was):
                zeiten, danach = self.erster_start(seit_schreiben=True)

                def stellen(nb, gt, wr, fn=fn):
                    fn(nb, gt, wr)
                    nb.bei.append(("automatik", 4, knopf(gt)))
                x = self.lauf(self.mit_nb(stellen), teil=1, danach=danach)
                self.abgebrochen(x, "automatik", "knopf")
                self.assertEqual((x.gt.protokoll[-1]["rueckweg"], x.rueckwege()), ("nicht_noetig", []))
                if wartet:
                    self.assertAlmostEqual(zeiten[0], self.frist_s + 60, delta=5)
                else:
                    self.assertLess(zeiten[0], 45)

    def test_offene_grenze_abgelehnt(self):
        """Ein Teil des Satzes kam an, dann lehnt er ab: Dort gilt etwas, und niemand weiß, wie es wirkt."""
        zeiten, danach = self.erster_start(seit_schreiben=True)
        x = self.lauf(self.mit_nb(lambda nb, _g, _w: nb.setzen(ablehnen_ab=SA.OFFEN_W)), teil=1, danach=danach)
        self.abgebrochen(x, "automatik", "schreiben_abgelehnt", 3)
        self.assertEqual(len(x.nb.geschrieben_werte), 3)
        self.assertAlmostEqual(zeiten[0], self.frist_s + 60, delta=3)

    def test_abbruch_wo_nichts_mehr_gilt(self):
        """Im Vorlauf hat er nichts geschrieben. In „Zurück“ steht „Automatik offen“, und Schritt 1 hat eben gezeigt, dass
        damit nichts begrenzt ist."""
        def stellen(nb, gt, _w, schritt):
            gt._gesendet_zeit = asyncio.get_running_loop().time()  # vom Lauf davor
            nb.bei.append((schritt, 3, knopf(gt)))
        for schritt in ("vorlauf", "zurueck"):
            with self.subTest(schritt):
                zeiten, danach = self.erster_start()
                x = self.lauf(self.mit_nb(lambda *a, s=schritt: stellen(*a, s)), teil=1, danach=danach)
                self.abgebrochen(x, schritt, "knopf")
                self.assertEqual((x.rueckwege(), zeiten), ([], [0.0]))

    def test_sperre_zaehlt_ab_dem_schreiben(self):
        """„Offen“ sperrt, das zeigt sich erst am Ende des Schritts: Die Frist läuft da schon."""
        for schritt_s in (60, 120, 150):
            with self.subTest(schritt_s):
                zeiten, danach = self.erster_start(seit_schreiben=True)
                x = self.lauf(self.mit_nb(lambda nb, _g, _w: nb.setzen(offen_ist_null=True)), danach=danach,
                              smt_schritt=schritt_s)
                self.abgebrochen(x, "automatik", "offen_null")
                # was dieser Lauf an Rückfällen maß, liegt je nach Takt etwas über den 100 s
                self.assertAlmostEqual(zeiten[0], max(self.frist_s + 65, x.dauer("automatik")), delta=8)

    def test_rueckweg_abgelehnt(self):
        def stellen(nb, gt, _w):
            nb.bei += [("netzladen", 2, knopf(gt)), ("netzladen", 0, lambda: nb.setzen(ausnahme_schreiben=4))]

        async def danach(neu):
            self.assertEqual(await neu().async_starten(), ["noch_im_nachlauf"])
        x = self.lauf(stellen, danach=danach)
        self.assertEqual(x.gt.protokoll[-1]["rueckweg"], "abgelehnt")
        self.satz(x, SOLLTE)

    def test_offen_sperrt(self):
        """Wirkt „offen“ als Sperre, schreibt er gar keinen Rückweg: Dann gilt genau diese Sperre noch."""
        async def danach(neu):
            self.assertEqual(await neu().async_starten(), ["noch_im_nachlauf"])
        for teil in (1, 2):  # in Teil 2 ist da nur der Rückfall aus Laden und Entladen gemessen
            with self.subTest(teil=teil):
                x = self.lauf(lambda nb, _g, _w: nb.setzen(offen_ist_null=True), teil=teil, danach=danach)
                self.abgebrochen(x, "automatik", "offen_null")
                self.assertEqual((x.gt.protokoll[-1]["rueckweg"], x.rueckwege()), ("gesperrt", []))
                self.nur_satz(x.log[-1], SOLLTE, self.frist if teil == 1 else self.laenger.replace("gemessen ", ""))

        def frueher_frei(nb, _gt, wr):  # eben hat sich das Gegenteil gezeigt
            lauf = TE.Lauf(1, (TE.Ergebnis("frei_entladen", "folgt", None, 0, 1500.0),))
            wr.speicher.daten = TE.uebernehmen({}, wr.rahmen(), lauf, datetime.now(timezone.utc))
            nb.setzen(offen_ist_null=True)
        self.abgebrochen(self.lauf(frueher_frei, teil=1, danach=danach), "automatik", "offen_null")


if __name__ == "__main__":
    unittest.main()
