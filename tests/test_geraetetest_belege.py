"""Gerätetest Teil 1: Was in den Speicher geht, darf kein Zufall genauso gut erklären, und ein ehrlicher Lauf muss trotzdem
zählen. Dafür erfundene Zahlen, wie sie ein Gerät liefern könnte, und Läufe gegen die Nachbauten in ``dev/nachbau`` auf der
Uhr, die springt (``ablauf_teil2``):

    python3 -m unittest discover -s tests -p "test_geraetetest_belege.py" -v
"""

from __future__ import annotations

from datetime import datetime, timezone
import unittest

from ablauf_teil2 import KG, SG, TE, nur_neu
import test_kostal_teil2_ablauf as KA
import test_sma_teil2_ablauf as SA

RAHMEN = TE.Rahmen("kostal", "Modell K", "MC 01.50 · IOC 01.40", 1234, "1.30")
VORHER = {"soc": 57, "min_soc": 5.0, "lade_max_w": 5000.0, "entlade_max_w": 6000.0, "sollwert_w": 0.0, "schritt_s": 120}


def verlauf(davor_w: float, ziel_w: float) -> list[float]:
    """Alle 10 s eine Messung, 120 s lang. Am Ziel ist der Akku nach 20 s."""
    return [davor_w, (davor_w + ziel_w) / 2] + [ziel_w] * 10


class KostalFolgt(unittest.TestCase):
    """Ein Kostal, der folgt, mit erfundenen Leistungen: 1034 = ±500 hält ±495 W, die Grenze 500 W, eine Sperre steht bei
    15 W."""

    ABEND = {"laden_sperren": 1700.0, "entladen_sperren": 15.0, "grenzen": 495.0, "netzladen": -495.0, "entladen": 495.0}
    TAG = {"laden_sperren": 15.0, "entladen_sperren": -3000.0, "grenzen": -500.0, "netzladen": -495.0, "entladen": 495.0}

    def lauf(self, vorlauf_w, schritte, ende_w, daten=None, spaet=()):
        """Aus den Leistungen je Schritt das Protokoll wie im Betrieb, und was danach im Speicher steht. ``spaet``: Schritte,
        in denen sich die Leistung erst mit der vierten Messung ändert."""
        prot, mitten, davor_w = [], {}, vorlauf_w
        for name, w in schritte.items():
            v = [davor_w] * 3 + [w] * 9 if name in spaet else verlauf(davor_w, w)
            messungen = [(10.0 * i, x) for i, x in enumerate(v)]
            erg, grund, m = KG.urteil(name, vorlauf_w, KG.zweite_haelfte(messungen, 120), mitten)
            mitten[name], davor_w = m, w
            prot.append({"schritt": name, "ergebnis": erg, "grund": grund, "vorher_w": vorlauf_w, "mittel_w": m,
                         "verlauf_w": [round(x) for x in v]})
            for n, warum in KG.nachpruefen({e["schritt"]: e["ergebnis"] for e in prot}, mitten):
                next(e for e in prot if e["schritt"] == n).update(ergebnis="nicht_pruefbar", grund=warum)
        letzter = 500.0 if "entladen" in schritte else -500.0
        erg, grund, m = KG.urteil_zurueck(vorlauf_w, letzter, [ende_w] * 3)
        prot.append({"schritt": "zurueck", "ergebnis": erg, "grund": grund, "vorher_w": vorlauf_w, "mittel_w": m,
                     "letzter_sollwert": letzter})
        lauf = KG.ergebnisse(prot, {**VORHER, "akku_w_vorlauf": vorlauf_w})
        return TE.uebernehmen(daten or {}, RAHMEN, lauf, datetime.now(timezone.utc))

    def belegt(self, daten):
        return {b for b in TE.BEFEHLE if TE.belegt(daten, RAHMEN, b)}

    def test_abend_und_tag(self):
        abend = self.lauf(1750.0, self.ABEND, 1850.0)
        self.assertEqual(self.belegt(abend), {"entladen_sperren", "entladegrenze", "netzladen", "entladen"})
        tag = self.lauf(-3000.0, self.TAG, -2950.0)
        self.assertEqual(self.belegt(tag), {"laden_sperren", "ladegrenze", "netzladen", "entladen"})
        for d in (abend, tag):
            self.assertEqual(TE.rueckfall_urteil(d, RAHMEN, "entladen"), "faellt_zurueck")
        beide = self.lauf(-3000.0, self.TAG, -2950.0, abend)
        self.assertEqual(self.belegt(beide), {"laden_sperren", "entladen_sperren", "ladegrenze", "entladegrenze",
                                              "netzladen", "entladen"})

    def test_abend_ohne_netzladen(self):
        """„Entladen“ gleich nach „Grenzen“: Der Akku entlud schon mit 500 W, eine Gegenprobe fehlt."""
        ohne = {k: w for k, w in self.ABEND.items() if k != "netzladen"}
        abend = self.lauf(1750.0, ohne, 1850.0)
        self.assertEqual(self.belegt(abend), {"entladen_sperren", "entladegrenze"})
        self.assertNotEqual(TE.rueckfall_urteil(abend, RAHMEN, "entladen"), "faellt_zurueck")
        tag = self.lauf(-3000.0, {k: w for k, w in self.TAG.items() if k != "netzladen"}, -2950.0, abend)
        self.assertEqual(self.belegt(tag), {"laden_sperren", "entladen_sperren", "ladegrenze", "entladegrenze", "entladen"})

    def test_die_grenze_davor_erklaert_die_500_watt_nur_mit_gegenprobe(self):
        """Bei Sonne lädt der Akku schon an der Grenze mit 500 W. Dass danach „Netzladen“ wirkte und nicht die Sonne genau
        auf 500 W fiel, zeigt erst derselbe Sollwert in die andere Richtung."""
        def grund(schritte):
            b = self.lauf(-3000.0, schritte, -2950.0)["kostal"]["befehle"]["netzladen"]["500"]
            return b["urteil"], b["grund"]
        self.assertEqual(grund(self.TAG), ("folgt", None))
        ohne = {k: w for k, w in self.TAG.items() if k != "entladen"}
        self.assertEqual(grund(ohne), ("nicht_pruefbar", "wie_vorher"))
        for w in (-495.0, 700.0):  # nicht gefolgt, neben dem Befehl
            self.assertEqual(grund({**self.TAG, "entladen": w}), ("nicht_pruefbar", "wie_vorher"), w)
        self.assertEqual(grund({**self.TAG, "grenzen": -540.0}), ("nicht_pruefbar", "wie_vorher"))  # so genau hält er sie

    def test_die_gegenprobe_muss_selbst_belegt_sein(self):
        """Kam „Entladen“ erst mit der vierten Messung, lag der Akku vor dem Test schon dort, oder folgte er einer Sperre
        nicht, belegt es auch „Netzladen“ nicht."""
        def stand(schritte, vorlauf_w=-3000.0, spaet=()):
            d = self.lauf(vorlauf_w, schritte, -2950.0, spaet=spaet)["kostal"]
            e = [d["befehle"][b]["500"] for b in ("netzladen", "entladen")]
            return [(x["urteil"], x["grund"]) for x in e], d["rueckfall"]["entladen"]["urteil"]
        self.assertEqual(stand(self.TAG), ([("folgt", None)] * 2, "faellt_zurueck"))
        for warum, *lauf in (("wechsel_zu_spaet", self.TAG, -3000.0, ("entladen",)), ("wie_vorher", self.TAG, 400.0),
                             ("anderer_befehl", {**self.TAG, "laden_sperren": -3000.0})):
            self.assertEqual(stand(*lauf), (
                [("nicht_pruefbar", "wie_vorher"), ("nicht_pruefbar", warum)], "nicht_gemessen"), warum)


class SmaFolgt(unittest.TestCase):
    """Ein SMA, der folgt, abends, mit erfundenen Messwerten: Laden und Entladen auf Befehl zeigt er mit der zweiten Messung."""

    VERLAUF = {
        "automatik": [2000, 2050, 1950, 2100, 2000, 1980, 2020, 2060, 1940, 2000, 2030, 1990],
        "entladen_sperren": [0] * 12,
        "laden_sperren": [300, 900, 1500, 1900, 2000, 2050, 1950, 2000, 2020, 1980, 2000, 2010],
        "grenzen": [445, 450, 450, 455, 450, 445, 450, 450, 455, 450, 445, 450],
        "netzladen": [0, -550, -555, -550, -545, -550, -575, -550, -555, -550, -550, -545],
        "entladen": [-200, 450, 455, 450, 450, 445, 450, 455, 430, 450, 450, 445],
        "zurueck": [1000, 1900, 2000, 2050, 1950, 2000, 1980, 2020, 2000, 2060, 1940, 2000]}

    def test_speichert_dasselbe_wie_bisher(self):
        prot, mitten = [], {}
        for name, v in self.VERLAUF.items():
            erg, grund, m = SG.urteil(name, 2000.0, [float(w) for w in v[6:]], mitten, [float(w) for w in v])
            mitten[name] = m
            prot.append({"schritt": name, "ergebnis": erg, "grund": grund, "vorher_w": 2000.0, "mittel_w": m,
                         "verlauf_w": v})
        lauf = SG.ergebnisse(prot, {"akku_w_vorlauf": 2000.0, "schritt_s": 120})
        self.assertEqual({e.befehl: (e.urteil, e.grund) for e in lauf.ergebnisse}, {
            "frei_entladen": ("folgt", None), "entladen_sperren": ("folgt", None),
            "laden_sperren": ("nicht_pruefbar", "lud_nicht"), "entladegrenze": ("folgt", None),
            "netzladen": ("folgt", None), "entladen": ("nicht_pruefbar", "wie_grenze")})


@nur_neu
class Kostal(KA.KostalLauf):
    """Der Nachbau führt etwas nicht aus, und Last oder Sonne täuschen es vor."""

    def stand(self, x):
        d = x.speicher.daten["kostal"]
        return ({f"{b} {w}": (e["urteil"], e["grund"]) for b, es in d["befehle"].items() for w, e in es.items()},
                {b: e["urteil"] for b, e in d["rueckfall"].items()})

    def test_sauberer_lauf(self):
        """Der Nachbau folgt überall: Alles, was abends bzw. bei Sonne zu sehen ist, zählt, samt Rückfall."""
        folgt = ("folgt", None)
        abends, r1 = self.stand(self.lauf(teil=1))
        self.assertEqual({b for b, e in abends.items() if e == folgt},
                         {"entladen_sperren 0", "entladegrenze 0", "netzladen 500", "entladen 500"})
        sonne, r2 = self.stand(self.lauf(teil=1, last=-3000))
        self.assertEqual({b for b, e in sonne.items() if e == folgt},
                         {"laden_sperren 0", "ladegrenze 0", "netzladen 500", "entladen 500"})
        self.assertEqual((r1, r2), ({"entladen": "faellt_zurueck"},) * 2)

    def test_entladen_wie_im_schritt_davor(self):
        """Der Verbrauch im Haus fällt vor „Entladen“ auf rund 500 W und bleibt dort: Der Akku täte ohne Befehl dasselbe."""
        for schritt in ("laden_sperren", "entladen_sperren", "grenzen", "netzladen"):
            with self.subTest(schritt):
                def stellen(nb, _g, _w, s=schritt):
                    nb.setzen(folgt_nicht=True)
                    nb.bei.append((s, 1, lambda: nb.last(520)))
                x = self.lauf(stellen, teil=1)
                befehle, rueckfall = self.stand(x)
                self.assertEqual(befehle["entladen 500"], ("nicht_pruefbar", "wie_vorher"))
                self.assertEqual(rueckfall, {"entladen": "nicht_gemessen"})
                self.codes(x, {"entladen": ("ergebnis", "folgt")})  # angezeigt wird es wie bisher

    def test_netzladen_aus_der_sonne(self):
        """Der Kostal ignoriert „Netzladen“, die Sonne lädt den Akku mit 700 W."""
        def stellen(nb, _g, _w):
            nb.nur_in("netzladen", "entladen", folgt_nicht=True)
            nb.bei.append(("netzladen", 1, lambda: nb.last(-700)))
        x = self.lauf(stellen, teil=1, last=-1500)
        self.assertEqual(self.stand(x)[0]["netzladen 500"], ("nicht_pruefbar", "neben_befehl"))
        self.codes(x, {"netzladen": ("ergebnis", "folgt")})

    def test_netzladen_wie_ohne_befehl(self):
        """Dasselbe, aber die Sonne liefert schon vorher genau 500 W."""
        def stellen(nb, _g, _w):
            nb.setzen(folgt_nicht=True)
            nb.bei.append(("entladen_sperren", 1, lambda: nb.last(-510)))
        self.assertEqual(self.stand(self.lauf(stellen, teil=1, last=-1500))[0]["netzladen 500"],
                         ("nicht_pruefbar", "wie_vorher"))

    def test_last_faellt_mitten_in_der_sperre_weg(self):
        """Der Kostal ignoriert die Sperre. Beim Laden (Sonne) und beim Entladen (Last) dasselbe."""
        for sperre, danach, w in (("entladen_sperren", "grenzen", 1500), ("laden_sperren", "entladen_sperren", -1500)):
            for weg_ab, wieder_ab, soll in ((4, 4, ("nicht_pruefbar", "wechsel_zu_spaet")),
                                            (1, 4, ("nicht_pruefbar", "wechsel_zu_spaet")),
                                            (4, 1, ("nicht_pruefbar", "wechsel_zu_spaet")), (3, 3, ("folgt", None))):
                with self.subTest(sperre, weg_ab=weg_ab, wieder_ab=wieder_ab):
                    def stellen(nb, _g, _w, w=w, ab=weg_ab, wieder=wieder_ab, s=sperre, d=danach):
                        nb.nur_in(s, d, folgt_nicht=True)
                        nb.bei += [(s, ab, lambda: nb.last(0)), (d, wieder, lambda: nb.last(w))]
                    self.assertEqual(self.stand(self.lauf(stellen, teil=1, last=w))[0][f"{sperre} 0"], soll)

    def test_haelt_noch_zaehlt_nur_wenn_er_folgte(self):
        """Wie in Teil 2: Aus einem Befehl, dem er nicht folgte, kann er nicht zurückfallen."""
        def stellen(nb, _g, _w):
            nb.setzen(folgt_nicht=True)
            nb.bei.append(("grenzen", 1, lambda: nb.last(510)))
        x = self.lauf(stellen, teil=1)
        self.codes(x, {"zurueck": ("grund", "haelt_noch")})
        self.assertEqual(self.stand(x)[1], {"entladen": "nicht_gemessen"})

    def test_verbrauch_wechselt_genau_im_schritt(self):
        """Der Kostal ignoriert alles, und in „Entladen“ (abends) oder „Netzladen“ (Sonne) kommen von selbst rund 500 W.
        Bleiben sie bis zum Schluss, sähe es auch noch so aus, als hielte er den Befehl fest."""
        for schritt, danach, davor_w, w in (("entladen", None, 1500, 520), ("entladen", "zurueck", 1500, 520),
                                            ("netzladen", None, -1500, -520), ("netzladen", "entladen", 1500, -520)):
            for ab, sekunden in ((1, 120), (2, 120), (3, 120), (4, 120), (1, 60), (3, 60), (1, 40)):
                with self.subTest(schritt, danach=danach, ab=ab, sekunden=sekunden):
                    def stellen(nb, _g, _w, s=schritt, d=danach, ab=ab, w=w, davor_w=davor_w):
                        nb.setzen(folgt_nicht=True)
                        nb.bei.append((s, ab, lambda: nb.last(w)))
                        if d is not None:
                            nb.bei.append((d, 1, lambda: nb.last(davor_w)))
                    x = self.lauf(stellen, teil=1, last=davor_w, kt_schritt=sekunden)
                    befehle, rueckfall = self.stand(x)
                    self.codes(x, {schritt: ("ergebnis", "folgt")})  # angezeigt wird es wie bisher
                    self.assertEqual(befehle[f"{schritt} 500"], (
                        "nicht_pruefbar", "anderer_befehl" if ab < 4 else "wechsel_zu_spaet"))
                    self.assertEqual([b for b in befehle if befehle[b][0] == "folgt"], [])
                    self.assertEqual(set(rueckfall.values()), {"nicht_gemessen"})

    def test_sonne_an_der_grenze_und_gleich_danach_verbrauch(self):
        """Er ignoriert alles. Die Sonne lädt seit „Grenzen“ mit 500 W, in „Entladen“ braucht das Haus 500 W: Das sähe aus,
        als folgte er in beide Richtungen."""
        def stellen(nb, _g, _w):
            nb.setzen(folgt_nicht=True)
            nb.bei += [("grenzen", 1, lambda: nb.last(-500)), ("entladen", 1, lambda: nb.last(500)),
                       ("zurueck", 1, lambda: nb.last(-1500))]
        x = self.lauf(stellen, teil=1, last=-1500)
        self.codes(x, {"netzladen": ("ergebnis", "folgt"), "entladen": ("ergebnis", "folgt")})
        befehle, rueckfall = self.stand(x)
        self.assertEqual((befehle["netzladen 500"], befehle["entladen 500"], rueckfall),
                         (("nicht_pruefbar", "wie_vorher"), ("nicht_pruefbar", "anderer_befehl"),
                          {"entladen": "nicht_gemessen"}))

    def test_wer_folgt_dem_schadet_ein_wechsel_nicht(self):
        """Der Verbrauch springt mitten in den Schritten, der Kostal hält trotzdem jeden Befehl."""
        def stellen(nb, _g, _w):
            nb.bei += [("netzladen", 3, lambda: nb.last(520)), ("entladen", 4, lambda: nb.last(1500))]
        befehle, rueckfall = self.stand(self.lauf(stellen, teil=1))
        self.assertEqual({b for b, e in befehle.items() if e == ("folgt", None)},
                         {"entladen_sperren 0", "entladegrenze 0", "netzladen 500", "entladen 500"})
        self.assertEqual(rueckfall, {"entladen": "faellt_zurueck"})


@nur_neu
class Sma(SA.SmaLauf):
    """Dieselbe Lücke beim SMA: Er ignoriert alles, Verbrauch oder Sonne wechseln in dem Schritt auf rund 500 W."""

    def stand(self, x, befehl):
        e = x.speicher.daten["sma"]["befehle"][befehl]["500"]
        return e["urteil"], e["grund"]

    FAELLE = (("entladen", -1500, 520, True), ("netzladen", 1500, -520, True), ("netzladen", -1500, -520, True),
              ("netzladen", 1500, -520, False))  # (Schritt, Akku davor, dann, 30775 lesbar)

    def test_verbrauch_wechselt_genau_im_schritt(self):
        for schritt, davor_w, w, ac in self.FAELLE:
            for ab, sekunden in ((1, 120), (3, 120), (4, 120), (1, 60), (1, 40)):
                with self.subTest(schritt, davor_w=davor_w, ac=ac, ab=ab, sekunden=sekunden):
                    def stellen(nb, _g, _w, s=schritt, ab=ab, w=w, ac=ac):
                        nb.setzen(folgt_nicht=True)
                        if not ac:
                            nb.werte.pop(30775)
                        nb.bei.append((s, ab, lambda: nb.last(w)))
                    x = self.lauf(stellen, teil=1, last=davor_w, smt_schritt=sekunden)
                    self.codes(x, {schritt: ("ergebnis", "folgt")})
                    self.assertEqual(self.stand(x, schritt), (
                        "nicht_pruefbar", "anderer_befehl" if ab < 4 else "wechsel_zu_spaet"))
                    self.assertFalse(TE.belegt(x.speicher.daten, x.rahmen, schritt))

    def test_wer_folgt_dem_schadet_ein_wechsel_nicht(self):
        for schritt, davor_w, w, ac in self.FAELLE:
            for ab in (1, 4):
                with self.subTest(schritt, davor_w=davor_w, ac=ac, ab=ab):
                    def stellen(nb, _g, _w, s=schritt, ab=ab, w=w, ac=ac):
                        if not ac:
                            nb.werte.pop(30775)
                        nb.bei.append((s, ab, lambda: nb.last(w)))
                    self.assertEqual(self.stand(self.lauf(stellen, teil=1, last=davor_w), schritt), ("folgt", None))

    def test_wer_nicht_aus_dem_netz_laedt_kann_entladen_trotzdem_belegen(self):
        """Teil 2 bestätigt „Entladen“ nie. Darum muss es Teil 1 ohne „Netzladen“ können, wie es der Text sagt."""
        def stellen(nb, _g, _w):
            nb.setzen(kein_netzladen=True)
        x = self.lauf(stellen, teil=1, last=-1500)
        self.codes(x, {"netzladen": ("ergebnis", "folgt_nicht"), "entladen": ("ergebnis", "folgt")})
        self.assertEqual(self.stand(x, "entladen"), ("nicht_pruefbar", "anderer_befehl"))
        x = self.lauf(stellen, teil=1, last=-1500, smt_netzladen=False)
        self.assertEqual(self.stand(x, "entladen"), ("folgt", None))


class GemeinsameRegel(unittest.TestCase):
    def test_eine_funktion_fuer_beide(self):
        self.assertIs(SG.wechsel_passt, KG.wechsel_passt)
        self.assertIs(SG.sollwert_zweifel, KG.sollwert_zweifel)
        self.assertEqual(set(KG.BEFEHLE), set(SG.SCHRITTE) - {"automatik", "zurueck", "rueckfall"})  # dieselben Namen


if __name__ == "__main__":
    unittest.main()
