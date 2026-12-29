"""Kostal: Grenzen (1038, 1040) nach dem Gerätetest (Z-214). Ab wann der Kostal wieder auf „Intern“ darf, ob 2.0 danach
nachsieht, und was der Knopf „Kostal-Grenzen zurückstellen“ schreibt – alles gegen den Nachbau, auf der Uhr, die springt:

    python3 -m unittest discover -s tests -p "test_kostal_grenzen.py" -v
"""

from __future__ import annotations

import asyncio
import copy
import re
import types
import unittest
from datetime import datetime, timedelta, timezone

from ablauf_teil2 import KG, LOGBUCH, TE, gemerkt, knopf, nur_neu, ohne_intern, weg
import test_kostal_teil2_ablauf as KA

LADEN, ENTLADEN, STEUERUNG = KA.LADEN, KA.ENTLADEN, 1080
OFFEN = (KA.OFFEN_W, KA.OFFEN_W)
FRIST_S = KA.WARTEZEIT_S + KA.NACHLAUF_S
GELESEN = {"soc": 50, "soc_genau": 50.3, "steuerung": 2, "lade_max_w": 5000.0, "entlade_max_w": 5000.0}


def zu(nb, laden=0.0, entladen=0.0) -> None:
    """So stand der echte Kostal nach einem Lauf da, sobald seine Wartezeit vorbei war."""
    nb.werte.update({LADEN: ("f32", laden), ENTLADEN: ("f32", entladen)})


@nur_neu
class Kern(unittest.TestCase):
    def test_grenze_klein(self):
        for gelesen, offen, klein in (
                (0, 5000, True), (500, 5000, True), (550, 5000, True), (2499, 5000, True), (2500, 5000, False),
                (4800, 5000, False), (6000, 5000, False),  # am G1 hängt sie an der Akkuspannung
                (550, 600, True), (551, 600, False), (560, 600, False), (500, 520, False), (400, 520, True),
                (0, 501, True)):
            with self.subTest(gelesen=gelesen, offen=offen):
                self.assertEqual(KG.grenze_klein(gelesen, offen), klein)

    def test_urteil(self):
        for aendern, soll in (
                ({}, KG.STEHEN), ({"lade_max_w": 0.0}, KG.KLEIN), ({"entlade_max_w": 0.0}, KG.KLEIN),
                ({"steuerung": 0}, KG.NICHT_EXTERN), ({"steuerung": 1, "lade_max_w": 0.0}, KG.NICHT_EXTERN),
                ({"steuerung": 0, "lade_max_w": None}, KG.NICHT_EXTERN),
                ({"steuerung": None}, KG.NICHT_LESBAR), ({"lade_max_w": None}, KG.NICHT_LESBAR),
                ({"entlade_max_w": float("nan")}, KG.NICHT_LESBAR), ({"lade_max_w": float("inf")}, KG.NICHT_LESBAR),
                ({"soc_genau": 1e-30, "lade_max_w": 0.0}, KG.NICHT_LESBAR),  # falsche Wortfolge: keine der Zahlen stimmt
                ({"soc": None, "lade_max_w": 0.0}, KG.NICHT_LESBAR)):
            with self.subTest(aendern):
                self.assertEqual(KG.grenzen_urteil(OFFEN, {**GELESEN, **aendern}), soll)
        self.assertEqual(KG.grenzen_urteil(OFFEN, {}), KG.NICHT_LESBAR)

    def test_vorbedingungen(self):
        klein = {**GELESEN, "lade_max_w": 0.0}
        for offen, frisch, fehler, soll in (
                (OFFEN, klein, None, []), (OFFEN, {**klein, "soc": 5, "soc_genau": 5.2}, None, []),
                (OFFEN, None, None, ["keine_verbindung"]), (OFFEN, klein, "timeout", ["keine_verbindung"]),
                (OFFEN, {**klein, "steuerung": 0}, None, ["nicht_modbus"]),
                (OFFEN, {**klein, "steuerung": None}, None, ["nicht_lesbar"]),
                (OFFEN, {}, None, ["nicht_lesbar"]), (OFFEN, {**klein, "entlade_max_w": None}, None, ["nicht_lesbar"]),
                (OFFEN, {**klein, "soc_genau": 9000.0}, None, ["wortfolge"]),
                (OFFEN, {**klein, "entlade_max_w": float("nan")}, None, ["nicht_lesbar"]),
                (OFFEN, GELESEN, None, ["grenzen_stehen"]),
                (None, klein, None, ["offen_unbekannt"]), ((5000.0, 500.0), klein, None, ["offen_unbekannt"]),
                # hier lief noch kein Test, aber beide stehen offen: nicht „auf intern stellen und melden“ raten
                (None, GELESEN, None, ["grenzen_stehen"]), ((5000.0, 500.0), GELESEN, None, ["grenzen_stehen"]),
                (None, {**GELESEN, "entlade_max_w": 500.0}, None, ["offen_unbekannt"]),
                ((5000.0, float("nan")), klein, None, ["offen_unbekannt"]),
                ((KG.GRENZE_MAX_W + 1, 5000.0), klein, None, ["offen_unbekannt"]),
                ((501.0, KG.GRENZE_MAX_W), klein, None, [])):  # unter 3000 W genügt hier: Zum Steuern gälte mehr
            with self.subTest(offen=offen, frisch=frisch, fehler=fehler):
                self.assertEqual(KG.grenzen_vorbedingungen(offen, frisch, fehler), soll)


class Lauf(KA.KostalLauf):
    def abbruch(self, stellen=None, danach=None, **kw):
        """Ein Lauf, den der Knopf im Netzladen abbricht: Der Rückweg kommt an."""
        def alles(nb, gt, wr):
            wr.nb = nb
            nb.bei.append(("netzladen", 2, knopf(gt)))
            if stellen is not None:
                stellen(nb, gt, wr)
        return self.lauf(alles, danach=danach, **kw)

    def nachgesehen(self, x, urteil: str) -> str:
        """Genau eine Zeile, und der Sensor zeigt dasselbe."""
        self.assertEqual(len(x.nachgesehen), 1, x.nachgesehen)
        self.assertEqual(x.gt.attribute()["grenzen"]["urteil"], urteil)
        self.assertNotIn("intern_ab", x.gt.attribute()["grenzen"])
        self.assertEqual([r for r in x.nb.alle_runden if r.zustand == "nachsehen" and r.versuche], [])
        return x.nachgesehen[0]


class NochEtwas(Lauf):
    """Nach dem Ende des Laufs schreibt noch jemand; was, prüft jeder Test selbst."""

    def ganz(self, x):
        pass  # auch der Rückweg des Knopfs kann abreißen

    def immer(self, x, _fehler=False, _danach=0):
        self.assertLessEqual({r for _f, r in x.nb.schreiben}, set(self.erlaubt))
        self.assertEqual((x.gt.laeuft, x.fehler), (False, []))
        return x


@nur_neu
class NachDemLauf(Lauf):
    def test_offen(self):
        for name, laufen in (("Teil 1", lambda: self.lauf(teil=1)), ("Teil 2", self.fertig),
                             ("abgebrochen", self.abbruch)):
            with self.subTest(name):
                x = laufen()
                zeile = self.nachgesehen(x, KG.STEHEN)
                self.assertEqual(zeile, "Grenzen geprüft: 1038 = 5000 W, 1040 = 5000 W, beide sind wieder offen. Der "
                                        "Kostal darf jetzt wieder auf intern.")
                if name == "Teil 1":  # der wartet am Ende selbst so lange: gleich nachsehen
                    self.assertEqual(x.log[-1], "fertig")
                else:
                    ohne_intern(x.log[-1])

    def test_erst_wenn_alles_abgelaufen_ist(self):
        """Nicht vor der Wartezeit samt Nachlauf nach dem letzten Schreiben. Bis dahin steht im Sensor, ab wann."""
        gesehen = {}

        async def danach(_neu):
            gesehen.update(x["gt"].attribute()["grenzen"])
        x = {}

        def stellen(_nb, gt, _wr):
            x["gt"] = gt
        lauf = self.abbruch(stellen, danach)
        rueckweg, = lauf.rueckwege()
        nachsehen, = [r for r in lauf.nb.alle_runden if r.zustand == "nachsehen"]
        self.assertTrue(FRIST_S <= nachsehen.zeit - rueckweg.zeit <= FRIST_S + 5, nachsehen.zeit - rueckweg.zeit)
        self.assertEqual(set(nachsehen.gelesen), {514, 210, STEUERUNG, LADEN, ENTLADEN})
        self.assertEqual(set(gesehen), {"intern_ab"})
        ab = datetime.fromisoformat(gesehen["intern_ab"])
        self.assertEqual(ab.second, 0)
        self.assertIn(f"erst ab {ab:%H:%M} Uhr", lauf.log[-1])

    def test_uhrzeit_passt_zum_naechsten_start(self):
        """Der Satz zu „Intern“ und der Grund, warum noch kein neuer Lauf startet, nennen dieselbe Minute."""
        texte = []

        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(), ["steht_noch"])
            texte.append(gt.text("steht_noch", True))
        x = self.abbruch(danach=danach)
        start, intern = (datetime.strptime(re.search(r"ab (\d\d:\d\d) Uhr", t)[1], "%H:%M") for t in (texte[0], x.log[-1]))
        self.assertIn((start - intern) % timedelta(days=1), (timedelta(0), timedelta(minutes=1)))

    def test_laenger_gemessen(self):
        """Fiel er früher erst nach 170 s zurück, gilt das und nicht die Wartezeit aus dem Dialog."""
        x = self.abbruch(lambda _nb, _gt, wr: setattr(wr.speicher, "daten", gemerkt(
            wr.rahmen(), ("netzladen", "faellt_zurueck", 170.0))))
        nachsehen, = [r for r in x.nb.alle_runden if r.zustand == "nachsehen"]
        self.assertGreaterEqual(nachsehen.zeit - x.rueckwege()[0].zeit, 170 + KA.NACHLAUF_S)

    def test_zu(self):
        for name, werte in (("beide", (0.0, 0.0)), ("Laden", (0.0, 5000.0)), ("Entladen", (5000.0, 0.0)),
                            ("halb", (2400.0, 5000.0))):
            with self.subTest(name):
                x = self.abbruch(lambda nb, _gt, _wr, w=werte: asyncio.get_running_loop().call_later(200, zu, nb, *w))
                zeile = self.nachgesehen(x, KG.KLEIN)
                self.assertIn(f"1038 = {werte[0]:.0f} W, 1040 = {werte[1]:.0f} W. Das ist zu wenig", zeile)
                self.assertIn("Lass den Kostal auf extern und drücke „Kostal-Grenzen zurückstellen“", zeile)
                self.assertNotIn("darf", zeile)

    def test_zu_frueh_auf_intern(self):
        x = self.abbruch(lambda nb, _gt, _wr: asyncio.get_running_loop().call_later(
            200, nb.werte.update, {STEUERUNG: ("u16", 0)}))
        self.assertIn("steht nicht mehr auf „Extern", self.nachgesehen(x, KG.NICHT_EXTERN))

    def test_antwortet_erst_spaeter(self):
        """Dreimal nachsehen, mit einer Minute Pause."""
        for dauer, urteil, versuche in ((100, KG.STEHEN, None), (1500, KG.NICHT_LESBAR, 0)):
            with self.subTest(dauer=dauer):
                x = self.abbruch(lambda _nb, _gt, _wr, d=dauer: asyncio.get_running_loop().call_later(200, weg, d))
                zeile = self.nachgesehen(x, urteil)
                if versuche is not None:
                    self.assertEqual(len([r for r in x.nb.alle_runden if r.zustand == "nachsehen"]), versuche)
                    self.assertIn("er darf wieder auf intern", zeile)

    def test_nichts_angenommen(self):
        """Lehnt er jeden Wert ab, gibt es nichts abzuwarten und nichts nachzusehen."""
        x = self.lauf(lambda nb, _g, _w: nb.setzen(ausnahme_schreiben=4))
        self.assertEqual((x.nachgesehen, "auf intern" in x.log[-1], x.gt.attribute().get("grenzen")), ([], False, None))

    def test_abbruch_vor_dem_ersten_schreiben(self):
        x = self.lauf(lambda nb, gt, _w: nb.bei.append(("vorlauf", 1, knopf(gt))))
        self.assertEqual((x.nachgesehen, "auf intern" in x.log[-1], x.nb.schreiben), ([], False, []))

    def test_inzwischen_gesteuert(self):
        """Schrieb 2.0 seither einen Befehl von Hand, ist es dessen Sache."""
        for steuern in ({"laeuft": True}, {"zuletzt_geschrieben": datetime.now(timezone.utc) + timedelta(days=1)}):
            with self.subTest(steuern):
                x = self.abbruch(lambda _nb, _gt, wr, s=steuern: asyncio.get_running_loop().call_later(
                    200, setattr, wr, "steuern", types.SimpleNamespace(**s)))
                self.assertEqual(x.nachgesehen, [])
        x = self.abbruch(lambda _nb, _gt, wr: setattr(wr, "steuern", types.SimpleNamespace(
            laeuft=False, zuletzt_geschrieben=datetime.now(timezone.utc) - timedelta(days=1))))
        self.nachgesehen(x, KG.STEHEN)

    def test_neuladen(self):
        """Der alte Lauf stellt noch zurück, da gibt es schon den neuen Gerätetest: Der sieht nach, einmal und nicht zu
        früh."""
        neue = []

        def stellen(nb, gt, wr):
            wr.nb = nb

            def neuladen():
                gt.async_stop()
                neu = type(gt)(gt.hass, gt.entry, wr)
                neue.append(neu)
                asyncio.get_running_loop().call_later(1, neu.async_start)
            nb.bei.append(("netzladen", 2, neuladen))
        x = self.lauf(stellen)
        self.assertEqual(len(x.nachgesehen), 1, x.nachgesehen)
        self.assertEqual((neue[0].grenzen["urteil"], x.gt.grenzen.get("urteil")), (KG.STEHEN, None))
        rueckweg, = x.rueckwege()
        nachsehen, = [r for r in x.nb.alle_runden if set(r.gelesen) >= {STEUERUNG, LADEN, ENTLADEN} and r.zeit > rueckweg.zeit]
        self.assertGreaterEqual(nachsehen.zeit - rueckweg.zeit, FRIST_S)

    def test_neuladen_nach_dem_lauf(self):
        """Gewartet hat noch der alte: Den bricht Home Assistant beim Entladen ab, der neue fängt da wieder an."""
        async def danach(neu):
            await asyncio.sleep(30)
            alt["gt"].async_stop()
            alt["gt"]._nachsehen_task.cancel()
            gt = alt["neu"] = neu()
            gt.async_start()
            gt.async_start()  # noch eine Lese-Probe: nicht zweimal
        alt = {}
        x = self.abbruch(lambda _nb, gt, _wr: alt.update(gt=gt), danach)
        self.assertEqual((len(x.nachgesehen), alt["neu"].grenzen["urteil"]), (1, KG.STEHEN))

    def test_neuladen_ohne_etwas_angenommenes(self):
        def stellen(nb, gt, wr):
            nb.setzen(ausnahme_schreiben=4)

            def neuladen():
                gt.async_stop()
                type(gt)(gt.hass, gt.entry, wr).async_start()
            nb.bei.append(("netzladen", 1, neuladen))
        self.assertEqual(self.lauf(stellen).nachgesehen, [])


@nur_neu
class NeuerLauf(NochEtwas):
    def test_ein_neuer_lauf_hebt_es_auf(self):
        """Dann sähe er dessen Befehle. Nach dem neuen wird ohnehin wieder nachgesehen."""
        async def danach(neu):
            gt = neu()
            self.assertEqual(await gt.async_starten(teil=1), [])
            await asyncio.sleep(400)
            self.assertTrue(gt.laeuft)
            await gt.async_abbrechen()
        x = self.lauf(danach=danach)
        self.assertEqual(len(x.nachgesehen), 1, x.log)
        self.assertNotIn("urteil", x.gt.attribute().get("grenzen", {}))


@nur_neu
class Knopf(NochEtwas):
    """„Kostal-Grenzen zurückstellen“."""

    def druecken(self, vorher=None, warten=FRIST_S + 30, stellen=None, speicher=True, neu=False, zusehen=400, **kw):
        """Nach einem fertigen Lauf (``speicher`` True) oder einem abgebrochenen ``warten`` Sekunden später drücken. ``vorher``
        geschieht gleich davor. → (Gründe, Runden des Knopfs, der Lauf davor, der Gerätetest, was danach im Logbuch stand)"""
        aus = {}

        async def danach(neuer):
            gt = aus["gt"] = neuer() if neu else aus["gt"]
            nb = aus["nb"]
            await asyncio.sleep(warten)
            aus["stand"] = copy.deepcopy((gt.protokoll, gt.vorher, gt.gespeichert, gt.zustand, gt.ende, aus["wr"].speicher.daten))
            if vorher is not None:
                vorher(nb, gt, aus["wr"])
            n, zeilen = len(nb.alle_runden), len(LOGBUCH)
            aus["gruende"] = await gt.async_grenzen_zurueck()
            aus["runden"] = nb.alle_runden[n:]
            self.assertFalse(gt.laeuft)
            await asyncio.sleep(zusehen)
            aus["log"] = LOGBUCH[zeilen:]
            aus["nachher"] = (gt.protokoll, gt.vorher, gt.gespeichert, gt.zustand, gt.ende, aus["wr"].speicher.daten)

        def alles(nb, gt, wr):
            wr.nb = nb
            aus.update(nb=nb, gt=gt, wr=wr)
            if not speicher:
                nb.bei.append(("netzladen", 2, knopf(gt)))
            if stellen is not None:
                stellen(nb, gt, wr)
        aus["x"] = self.lauf(alles, danach=danach, **kw)
        return types.SimpleNamespace(**aus)

    def geschrieben(self, k, satz=None) -> None:
        """Genau einmal der Rückweg, und danach nichts mehr."""
        self.assertEqual(k.gruende, [])
        self.assertEqual([r.geschrieben for r in k.nb.alle_runden if r.versuche and r.nr >= k.runden[0].nr],
                         [satz or KA.RUECKWEG])

    def nichts(self, k, *gruende) -> None:
        self.assertEqual((k.gruende, [r.versuche for r in k.runden if r.versuche]), (list(gruende), []))
        for g in gruende:
            de, en = k.gt.text(g, True), k.gt.text(g, False)
            self.assertTrue(de != en and g not in (de, en), (g, de, en))

    def test_stellt_zurueck(self):
        """Am Gerät stehen beide auf 0: einmal der Rückweg mit den Werten von vor dem Lauf, danach nur noch nachsehen."""
        for neu in (False, True):
            with self.subTest(neu=neu):
                k = self.druecken(lambda nb, _gt, _wr: (nb.setzen(grenzen_bleiben=True), zu(nb)), neu=neu)
                self.geschrieben(k)
                self.assertEqual(set(k.runden[0].gelesen), {514, 210, STEUERUNG, LADEN, ENTLADEN})
                meldung, danach = k.log
                self.assertEqual(ohne_intern(meldung),
                                 "Grenzen zurückstellen: einmal 1034 = 0 W, 1038 = 5000 W, 1040 = 5000 W geschrieben. Der Akku "
                                 "steht jetzt bis zum Ende der Wartezeit (gemessen 97 s) still.")
                self.assertIn("beide sind wieder offen", danach)
                self.assertEqual(k.gt.grenzen["urteil"], KG.STEHEN)
                self.assertEqual(k.nachher, k.stand)  # Protokoll und Ergebnis des letzten Laufs bleiben

    def test_hilft_nicht(self):
        """Er nimmt alles an, und nach der Wartezeit stehen sie wieder auf 0: Dann sagt es das Logbuch."""
        k = self.druecken(lambda nb, _gt, _wr: zu(nb))
        self.geschrieben(k)
        self.assertIn("Hilft das nicht, stell ihn auf intern und melde es bitte", k.log[-1])
        self.assertEqual(k.gt.grenzen["urteil"], KG.KLEIN)

    def test_nach_einem_abgebrochenen_ersten_lauf(self):
        """Der Speicher kennt die offenen Grenzen noch nicht: Es gelten die vor dem Lauf, auch nach dem Neuladen."""
        for neu in (False, True):
            with self.subTest(neu=neu):
                k = self.druecken(lambda nb, _gt, _wr: zu(nb), speicher=False, neu=neu)
                self.assertIsNone(TE.offen(k.wr.speicher.daten, k.wr.rahmen()))
                self.geschrieben(k)

    def test_der_speicher_geht_vor(self):
        """Lief der letzte Lauf mit gedrosselten Grenzen, gelten die aus dem, der zu Ende ging."""
        def vorher(nb, gt, _wr):
            zu(nb)
            gt._gemerkte()[gt.wr.ziel].offen = (900.0, 900.0)
        self.geschrieben(self.druecken(vorher))

    def test_offen_unbekannt(self):
        """Nie eine geratene oder eben gelesene Grenze schreiben."""
        def vorher(nb, gt, _wr):
            zu(nb, 0.0, 4000.0)
            gt._gemerkte().clear()
        self.nichts(self.druecken(vorher, speicher=False), "offen_unbekannt")

    def test_anderer_wechselrichter(self):
        """Der Speicher gilt nur für genau dieses Gerät und diese Firmware."""
        def vorher(nb, gt, wr):
            zu(nb)
            gt._gemerkte().clear()
            wr.rahmen = lambda: TE.rahmen_kostal({"zustand": "bestanden", **KA.PROBE}, "01.31", 4711)
        self.nichts(self.druecken(vorher), "offen_unbekannt")

    def test_nichts_zu_tun(self):
        self.nichts(self.druecken(), "grenzen_stehen")

    def test_abgelehnt(self):
        def steuern(**kw):
            return lambda nb, _gt, wr: (zu(nb), setattr(wr, "steuern", types.SimpleNamespace(**kw)))
        for name, vorher, grund in (
                ("auf Intern", lambda nb, _gt, _wr: (zu(nb), nb.werte.update({STEUERUNG: ("u16", 0)})), "nicht_modbus"),
                ("ohne Verbindung", lambda nb, _gt, _wr: (zu(nb), weg(60)), "keine_verbindung"),
                ("Wortfolge nie geprüft", lambda nb, _gt, wr: (zu(nb), setattr(wr.art.dekoder, "geprueft", False)), "wortfolge"),
                ("Wortfolge passt nicht mehr", lambda nb, _gt, _wr: (zu(nb), nb.werte.update({210: ("f32", 12.0)})), "wortfolge"),
                ("1040 nicht lesbar", lambda nb, _gt, _wr: (zu(nb), nb.werte.pop(ENTLADEN)), "nicht_lesbar"),
                ("ohne Häkchen", lambda nb, gt, _wr: (zu(nb), setattr(gt, "erlaubt", False)), "nicht_erlaubt"),
                ("Funktion aktiv", lambda nb, gt, _wr: (zu(nb), setattr(gt, "_aktiv", lambda: ["halten"])), "aktiv"),
                ("wird gesteuert", steuern(laeuft=True), "wird_gesteuert"),
                ("Neuladen", lambda nb, gt, _wr: (zu(nb), gt.async_stop()), "neuladen")):
            with self.subTest(name):
                self.nichts(self.druecken(vorher), grund)

    def test_waehrend_eines_laufs(self):
        gruende = []

        def stellen(nb, gt, _wr):
            async def druecken():
                gruende.append(await gt.async_grenzen_zurueck())
            nb.bei.append(("netzladen", 2, lambda: asyncio.ensure_future(druecken())))
        x = self.lauf(stellen)
        self.assertEqual((gruende, x.gt.zustand, x.rueckwege()), ([["laeuft_schon"]], "fertig", []))

    def test_erst_nach_der_wartezeit(self):
        """So lange gilt am Kostal noch der letzte Befehl: Was dort steht, sagt nichts."""
        k = self.druecken(lambda nb, _gt, _wr: zu(nb), warten=20, speicher=False)
        self.nichts(k, "grenzen_warten")
        self.assertEqual(k.runden, [])
        self.assertRegex(k.gt.text("grenzen_warten", True), r"ab \d\d:\d\d Uhr noch einmal drücken$")

    def test_zweimal_gedrueckt(self):
        """Der zweite Druck kommt während des ersten oder kurz danach: Geschrieben wird einmal."""
        zweite = []

        def vorher(nb, gt, _wr):
            zu(nb)

            async def noch_einmal(nach):
                await asyncio.sleep(nach)
                zweite.append(await gt.async_grenzen_zurueck())
            for nach in (0.5, 6, 30):
                asyncio.ensure_future(noch_einmal(nach))
        k = self.druecken(vorher)
        self.geschrieben(k)
        self.assertEqual((zweite[0], zweite[-1]), (["laeuft_schon"], ["grenzen_warten"]))

    def test_danach_kein_neuer_lauf(self):
        """1034 = 0 hält den Akku fest: Ein Gerätetest gleich danach mäße nur Stillstand."""
        starts = []

        def vorher(nb, gt, _wr):
            zu(nb)

            async def starten():
                await asyncio.sleep(20)
                starts.append(await gt.async_starten())
            asyncio.ensure_future(starten())
        self.geschrieben(self.druecken(vorher))
        self.assertEqual(starts, [["steht_noch"]])

    def test_abbrechen_waehrend_des_lesens(self):
        """Wer jetzt „abbrechen“ drückt, will nichts geschrieben haben, auch keinen Rückweg mit alten Werten."""
        def vorher(nb, gt, _wr):
            zu(nb)
            nb.gt = types.SimpleNamespace(schritt=None, zustand="fertig", laeuft=True)
            asyncio.get_running_loop().call_later(1.5, gt._aufhoeren, "knopf")
        self.nichts(self.druecken(vorher), "knopf")

    def test_abbrechen_waehrend_des_schreibens(self):
        """Dann kommt der Satz noch ganz an, und mehr nicht."""
        def vorher(nb, gt, _wr):
            zu(nb)
            asyncio.get_running_loop().call_later(8, gt._aufhoeren, "knopf")
        self.geschrieben(self.druecken(vorher))

    def test_ein_register_abgelehnt(self):
        def vorher(nb, _gt, _wr):
            zu(nb)
            echt = nb._antwort

            def antwort(funktion, daten):
                if funktion == 16 and int.from_bytes(daten[:2], "big") == LADEN:
                    nb.schreiben.append((funktion, LADEN))
                    nb._runde().versuche.append(LADEN)
                    return bytes([0x90, 4])
                return echt(funktion, daten)
            nb._antwort = antwort
        k = self.druecken(vorher)
        self.assertEqual(k.gruende, ["schreiben_abgelehnt"])
        self.assertIn("Grenzen zurückstellen: der Kostal lehnte 1038 ab. Der Akku steht jetzt", k.log[0])
        self.assertEqual(k.gt.grenzen["urteil"], KG.KLEIN)

    def test_alles_abgelehnt(self):
        k = self.druecken(lambda nb, _gt, _wr: (zu(nb), nb.setzen(ausnahme_schreiben=4)))
        self.assertEqual((k.gruende, len(k.log), k.gt.grenzen), (["schreiben_abgelehnt"], 1, {}))
        self.assertIn("Der Wechselrichter hat keinen Wert angenommen", k.log[0])

    def test_verbindung_reisst_ab(self):
        def vorher(nb, _gt, _wr):
            zu(nb)
            asyncio.get_running_loop().call_later(4.5, weg, 30)
        k = self.druecken(vorher)
        self.assertEqual((k.gruende, [r.versuche for r in k.runden if r.versuche]), (["keine_verbindung"], []))
        self.assertIn("hat keinen Wert angenommen", k.log[0])

    def test_verbindung_reisst_mitten_im_schreiben_ab(self):
        """Was ankam, gilt bis zum Ende der Wartezeit: So lange wartet auch der nächste Druck."""
        zweite = []

        def vorher(nb, gt, _wr):
            zu(nb)
            nb.setzen(stumm_nach=len(nb.geschrieben_werte) + 1)

            async def noch_einmal():
                await asyncio.sleep(60)
                zweite.append(await gt.async_grenzen_zurueck())
            asyncio.ensure_future(noch_einmal())
        k = self.druecken(vorher, zusehen=900)
        self.assertEqual((k.gruende, zweite), (["keine_verbindung"], [["grenzen_warten"]]))
        self.assertIn("nicht ganz geschrieben, die Verbindung war weg. Der Akku steht jetzt", ohne_intern(k.log[0]))
        self.assertEqual(k.gt.grenzen["urteil"], KG.NICHT_LESBAR)

    def test_steuerung_beginnt_von_vorn(self):
        """``WrSteuern`` hört auf den Zeitpunkt: Am Kostal steht jetzt etwas, das nicht von ihr ist."""
        k = self.druecken(lambda nb, _gt, _wr: zu(nb))
        self.assertIsNotNone(k.gt.zurueckgestellt)
        self.assertIsNone(self.druecken().gt.zurueckgestellt)


if __name__ == "__main__":
    unittest.main()
