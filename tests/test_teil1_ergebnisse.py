"""Gerätetest Teil 1 → Speicher der Testergebnisse: was ``kostal_geraetetest.ergebnisse`` und ``sma_geraetetest.ergebnisse``
aus dem Protokoll machen, jede Zeile der Zuordnung und ein Abbruch in jedem Schritt. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_teil1_ergebnisse.py" -v

Geprüft wird, was danach im Speicher steht. Die Protokolle sehen aus wie die von ``geraetetest`` und ``geraetetest_sma``; was
der Akku ohne Befehl täte („davor“), ist in jedem Test von Hand ausgerechnet.
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import sys
import types
import unittest

_WURZEL = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _WURZEL / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
KG = importlib.import_module("fbm.kostal_geraetetest")
SG = importlib.import_module("fbm.sma_geraetetest")
TE = importlib.import_module("fbm.testergebnisse")

JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)
ZEIT = "2026-12-23T18:00:00+00:00"
ABGELEHNT, KNOPF = ("schreiben_abgelehnt", 2), ("knopf", None)
FOLGT_NICHT = (("schreiben_abgelehnt", 1), ABGELEHNT, ("schreiben_abgelehnt", 4), ("schreiben_abgelehnt", None))
SAGT_NICHTS = (KNOPF, ("neuladen", None), ("zuruecksetzen", None), ("lesefehler", None), ("ladestand_abbruch", None),
               ("aktiv", None), ("fehler", None), ("schreiben_abgelehnt", 5), ("schreiben_abgelehnt", 6))


def abbruch(schritt, grund, ausnahme=None):
    return {"schritt": schritt, "ergebnis": "abgebrochen", "grund": grund, "info": None, "ausnahme": ausnahme, "zeit": ZEIT}


class Gemeinsam:
    MODUL = RAHMEN = VORHER = None

    def speichern(self, prot, vorlauf=1500.0, alt=None, schritt_s=120):
        """Protokoll → Speicher, mit einem Umweg über JSON (so steht es im Sensor)."""
        lauf = self.MODUL.ergebnisse(json.loads(json.dumps(prot)),
                                     {**self.VORHER, "akku_w_vorlauf": vorlauf, "schritt_s": schritt_s})
        self.assertEqual(lauf.teil, 1)
        self.assertEqual(len(lauf.befunde), 0)
        return TE.uebernehmen(alt or {}, self.RAHMEN, lauf, JETZT)

    def stand(self, daten):
        """{Befehl: (Urteil, Grund, gemessen)}; mit Leistung heißt der Befehl z. B. „netzladen 500“."""
        aus = {}
        for befehl, eintraege in daten.get(self.RAHMEN.hersteller, {}).get("befehle", {}).items():
            for watt, e in eintraege.items():
                aus[befehl if watt == "0" else f"{befehl} {watt}"] = (e["urteil"], e["grund"], e["gemessen_w"])
        return aus

    def urteil(self, daten, befehl):
        return self.stand(daten).get(befehl, (None,))[0]

    def rueckfaelle(self, daten):
        r = daten.get(self.RAHMEN.hersteller, {}).get("rueckfall", {})
        return {b: (e["urteil"], e["zeit_s"]) for b, e in r.items()}

    def nur(self, *eintraege, vorlauf=1500.0, schritt_s=120):
        return self.stand(self.speichern(list(eintraege), vorlauf, schritt_s=schritt_s))

    def leer(self, prot):
        lauf = self.MODUL.ergebnisse(prot, dict(self.VORHER))
        self.assertEqual((lauf.teil, len(lauf.ergebnisse), len(lauf.rueckfaelle), len(lauf.befunde), lauf.offen),
                         (1, 0, 0, 0, None))

    def test_leer(self):
        self.leer([])
        self.leer([abbruch("vorlauf", "knopf")])
        self.leer([abbruch("vorlauf", "lesefehler")])

    def test_am_befehl_ab_der_vierten_messung(self):
        """Ein Verbrauch, der nur bei 500 W vorbeikommt, trifft den Median, aber nicht jede Messung."""
        zufall = [600, 3500, 3600, 3400, 3500, 2400, 1300, 250, 470, 450, 440, 420]
        for schritt, vz, davor, befehl in (("entladen", 1, -1500.0, "entladen 500"), ("grenzen", 1, 1500.0, "entladegrenze"),
                                           ("grenzen", -1, -1500.0, "ladegrenze")):
            spaet = "wechsel_zu_spaet" if schritt == "entladen" else None  # für die Grenze zählt erst die vierte Messung
            for verlauf, grund in (([1500, 1500, 900] + [498] * 9, spaet), ([0, 0, 0, 400, 600, 500], spaet),
                                   ([1500, 900] + [498] * 10, None), ([0, 0, 400, 400, 600, 500], None),
                                   ([498, 498, 498, None, 498, None], None), (zufall, "neben_befehl"),
                                   ([498] * 11 + [399], "neben_befehl"), ([498] * 11 + [601], "neben_befehl"),
                                   ([498, 498, 498, -498, 498, 498], "neben_befehl"),
                                   ([498, 498, 498], "kurzer_schritt")):
                w = [None if x is None else vz * x for x in verlauf]
                e = {**self.eintrag(schritt, "folgt", None, vz * 498.0, davor), "verlauf_w": w}
                self.assertEqual(self.nur(e, vorlauf=davor)[befehl],
                                 ("nicht_pruefbar" if grund else "folgt", grund, vz * 498.0), (befehl, w))

    def test_kurzer_schritt_widerlegt_nichts(self):
        """In weniger als 60 s ist ein gesundes Gerät vielleicht noch unterwegs. Lehnt es ab, zählt das immer."""
        for schritt, befehl in self.MIT_BEFEHL.items():
            e = self.eintrag(schritt, "folgt_nicht", None, 900.0)
            for schritt_s, erwartet in ((59, ("nicht_pruefbar", "kurzer_schritt")), (60, ("folgt_nicht", None)),
                                        (None, ("folgt_nicht", None))):
                self.assertEqual(self.nur(e, schritt_s=schritt_s)[befehl], (*erwartet, 900.0), (schritt, schritt_s))
            for grund, code in FOLGT_NICHT:
                self.assertEqual(self.nur(abbruch(schritt, grund, code), schritt_s=30)[befehl][0], "folgt_nicht")
        for davor, befehl in ((-1500.0, "ladegrenze"), (1500.0, "entladegrenze")):
            e = self.eintrag("grenzen", "folgt_nicht", None, davor, davor)
            self.assertEqual(self.nur(e, vorlauf=davor, schritt_s=30)[befehl], ("nicht_pruefbar", "kurzer_schritt", davor))

    SOLLWERTE = (("netzladen", -1, 1500.0), ("entladen", 1, -1500.0))  # (Schritt, Vorzeichen, was der Akku davor tat)

    def test_sollwert_passt_zum_schreiben(self):
        """Eine der ersten drei Messungen liegt schon am Befehl. Sonst war es vielleicht nur der Verbrauch oder die Sonne."""
        for befehl, vz, davor in self.SOLLWERTE:
            for anfang, belegt in (([-1500, 0, 498], True), ([-1500, 498, 498], True), ([498, 498, 498], True),
                                   ([None, None, 400], True), ([600, None, None], True), ([-1500, 0, 399], False),
                                   ([-1500, 0, 601], False), ([-1500, -1500, -1500], False), ([-498, -498, -498], False),
                                   ([None, None, None], False)):
                w = [None if x is None else vz * x for x in [*anfang, *[498] * 9]]
                e = {**self.eintrag(befehl, "folgt", None, vz * 498.0, davor), "verlauf_w": w}
                self.assertEqual(self.nur(e, vorlauf=davor)[f"{befehl} 500"], ("folgt", None, vz * 498.0) if belegt else
                                 ("nicht_pruefbar", "wechsel_zu_spaet", vz * 498.0), (befehl, w))

    def test_sollwert_neben_einem_nein(self):
        """Zeigte der Wechselrichter im selben Lauf einem anderen Befehl „folgt nicht“, davor oder danach, auch in kurzen
        Schritten, erklärt der Verbrauch die 500 W genauso gut. Was ihn nicht widerlegt, ändert nichts."""
        befehle = ("laden_sperren", "entladen_sperren", "grenzen", "netzladen", "entladen")
        for befehl, vz, davor in self.SOLLWERTE:
            def grund(*andere, schritt_s=120, b=befehl, vz=vz, davor=davor):
                e = self.eintrag(b, "folgt", None, vz * 498.0, davor)
                prot = sorted([e, *andere], key=lambda x: self.MODUL.SCHRITTE.index(x["schritt"]))
                return self.nur(*prot, vorlauf=davor, schritt_s=schritt_s)[f"{b} 500"][:2]
            for anderer in befehle:
                if anderer == befehl:
                    continue
                nein = self.eintrag(anderer, "folgt_nicht", None, davor, davor)
                for schritt_s in (120, 30):
                    self.assertEqual(grund(nein, schritt_s=schritt_s), ("nicht_pruefbar", "anderer_befehl"),
                                     (befehl, anderer, schritt_s))
                ohne = self.eintrag(anderer, "nicht_pruefbar", "keine_messung")
                self.assertEqual(grund(ohne), ("folgt", None), (befehl, anderer))
            # hält er den letzten Befehl noch, ist er ihm ja gefolgt
            self.assertEqual(grund(self.eintrag("zurueck", "folgt_nicht", "haelt_noch", vz * 498.0, davor)), ("folgt", None))
        # ein Abbruch ist keine Messung: Was davor belegt war, bleibt es
        e = self.eintrag("netzladen", "folgt", None, -498.0)
        for grund, code in (*FOLGT_NICHT, *SAGT_NICHTS):
            stand = self.nur(e, abbruch("entladen", grund, code))
            self.assertEqual(stand["netzladen 500"][:2], ("folgt", None), (grund, code))


class Kostal(Gemeinsam, unittest.TestCase):
    MODUL, MIT_BEFEHL = KG, {"laden_sperren": "laden_sperren", "entladen_sperren": "entladen_sperren",
                             "netzladen": "netzladen 500", "entladen": "entladen 500"}
    RAHMEN = TE.Rahmen("kostal", "Modell K", "MC 01.50 · IOC 01.40", 1234, "1.30")
    VORHER = {"soc": 57, "min_soc": 5.0, "lade_max_w": 5000.0, "entlade_max_w": 6000.0, "sollwert_w": 0.0}
    PLAN = {s.name: s.schreiben for s in KG.plan(VORHER, True)}

    def eintrag(self, schritt, ergebnis, grund=None, mittel_w=None, vorher_w=1500.0, letzter=500.0):
        """Ein Schritt, der lief. (Übersprungene haben nur Schritt, Ergebnis, Grund und Zeit: ``ohne``.)"""
        e = {**self.ohne(schritt, ergebnis, grund), "vorher_w": vorher_w, "mittel_w": mittel_w}
        if schritt == "zurueck":
            return {**e, "letzter_sollwert": letzter}
        return {**e, "geschrieben": {str(r): w for r, w in self.PLAN[schritt].items()}, "messungen": 12,
                "verlauf_w": [None if mittel_w is None else round(mittel_w)] * 12}

    @staticmethod
    def ohne(schritt, ergebnis, grund):
        return {"schritt": schritt, "ergebnis": ergebnis, "grund": grund, "zeit": ZEIT}

    def lauf(self, vorlauf, bis=None, **mediane):
        """Ein Lauf aus Medianen je Schritt, geurteilt und nachgeprüft wie im Betrieb."""
        prot, mitten = [], {}
        for name in KG.SCHRITTE:
            if name == bis:
                break
            m = mediane[name]
            if name == "zurueck":
                prot.append(self.eintrag(name, *KG.urteil_zurueck(vorlauf, 500.0, [m]), vorher_w=vorlauf))
                break
            prot.append(self.eintrag(name, *KG.urteil(name, vorlauf, [m], mitten), vorher_w=vorlauf))
            mitten[name] = m
            for n, grund in KG.nachpruefen({e["schritt"]: e["ergebnis"] for e in prot}, mitten):
                next(e for e in prot if e["schritt"] == n).update(ergebnis="nicht_pruefbar", grund=grund, zuerst="folgt")
        return prot

    ABEND = {"laden_sperren": 1750.0, "entladen_sperren": 20.0, "grenzen": 498.0, "netzladen": -498.0, "entladen": 499.0,
             "zurueck": 1700.0}
    SONNE = {"laden_sperren": 10.0, "entladen_sperren": -1950.0, "grenzen": -498.0, "netzladen": -497.0, "entladen": 499.0,
             "zurueck": -1900.0}

    def abends(self, bis=None):
        return self.lauf(1800.0, bis, **self.ABEND)

    def test_abends(self):
        d = self.speichern(self.abends(), 1800.0)
        self.assertEqual(self.stand(d), {
            "laden_sperren": ("nicht_pruefbar", "lud_nicht", 1750.0), "entladen_sperren": ("folgt", None, 20.0),
            "entladegrenze": ("folgt", None, 498.0), "netzladen 500": ("folgt", None, -498.0),
            "entladen 500": ("folgt", None, 499.0)})
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, self.RAHMEN, b)},
                         {"entladen_sperren", "entladegrenze", "netzladen", "entladen"})
        self.assertEqual(TE.hoechste_leistung(d, self.RAHMEN, "netzladen"), 500)
        self.assertEqual(self.rueckfaelle(d), {"entladen": ("faellt_zurueck", None)})
        self.assertEqual(TE.offen(d, self.RAHMEN), (5000.0, 6000.0))

    def test_abends_und_bei_sonne(self):
        d = self.speichern(self.lauf(-2000.0, **self.SONNE), -2000.0)
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, self.RAHMEN, b)},
                         {"laden_sperren", "ladegrenze", "netzladen", "entladen"})
        d = self.speichern(self.abends(), 1800.0, alt=d)
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, self.RAHMEN, b)},
                         {"laden_sperren", "entladen_sperren", "ladegrenze", "entladegrenze", "netzladen", "entladen"})

    DANACH = {"laden_sperren": "entladen_sperren", "entladen_sperren": "grenzen"}  # zeigt, dass die Sperre es war
    WIEDER_W = {"laden_sperren": -498.0, "entladen_sperren": 498.0}  # … denn dort läuft er wieder in ihre Richtung

    def test_sperren(self):
        for befehl, danach in self.DANACH.items():
            for ergebnis, grund, w in (("folgt", None, 10.0), ("folgt_nicht", None, 900.0),
                                       ("nicht_pruefbar", "entlud_danach_nicht", 0.0)):
                stand = self.nur(self.eintrag(befehl, ergebnis, grund, w),
                                 self.eintrag(danach, "folgt", None, self.WIEDER_W[befehl]))
                self.assertEqual(stand[befehl], (ergebnis, grund, w))

    def test_sperre_ohne_den_schritt_danach(self):
        """Fiel nur die Last weg, sähe es genauso aus. Endet der Lauf vor dem nächsten Schritt oder misst der nichts, ist die
        Sperre nicht belegt; ein „folgt nicht“ gilt trotzdem."""
        for befehl, danach in self.DANACH.items():
            for rest in ([], [abbruch(danach, *KNOPF)], [abbruch(danach, *ABGELEHNT)], [abbruch(danach, "lesefehler")],
                         [self.eintrag(danach, "nicht_pruefbar", "keine_messung")]):
                stand = self.nur(self.eintrag(befehl, "folgt", None, 10.0), *rest)
                self.assertEqual(stand[befehl], ("nicht_pruefbar", "nicht_gegengeprueft", 10.0), rest)
                stand = self.nur(self.eintrag(befehl, "folgt_nicht", None, 900.0), *rest)
                self.assertEqual(stand[befehl], ("folgt_nicht", None, 900.0), rest)

    def test_sperre_und_die_andere_richtung(self):
        """Lief der Akku im Schritt in die andere Richtung, war es die Sonne (oder ihr Ende), nicht die Sperre."""
        for befehl, w, erwartet in (("entladen_sperren", -51.0, "laedt"), ("entladen_sperren", -50.0, None),
                                    ("laden_sperren", 51.0, "entlaedt"), ("laden_sperren", 50.0, None)):
            stand = self.nur(self.eintrag(befehl, "folgt", None, w),
                             self.eintrag(self.DANACH[befehl], "folgt", None, self.WIEDER_W[befehl]))
            self.assertEqual(stand[befehl], ("nicht_pruefbar" if erwartet else "folgt", erwartet, w))

    def test_sperre_passt_zum_schreiben(self):
        """Spätestens bei der dritten Messung steht der Akku, und nach dem Freigeben läuft er ebenso schnell wieder."""
        an, aus = [1700, 900, 15, 15, 15, 15], [15, 15, 495, 495, 495, 495]
        for befehl, danach in self.DANACH.items():
            vz = 1 if befehl == "entladen_sperren" else -1
            for v1, v2, belegt in ((an, aus, True), ([1700, *an], aus, False), (an, [15, *aus], False),
                                   ([None, None, None, 15, 15, 15], aus, False), ([1700, None, *an[2:]], aus, True)):
                eintraege = [{**self.eintrag(n, "folgt", None, w), "verlauf_w": [None if x is None else vz * x for x in v]}
                             for n, w, v in ((befehl, 15.0, v1), (danach, vz * 495.0, v2))]
                self.assertEqual(self.nur(*eintraege)[befehl], ("folgt", None, 15.0) if belegt else
                                 ("nicht_pruefbar", "wechsel_zu_spaet", 15.0), (befehl, v1, v2))

    def test_wie_ohne_befehl(self):
        """Lag der Akku schon vor dem ersten Befehl nahe am Sollwert, täte er ohne ihn dasselbe."""
        for befehl, w in (("netzladen", -498.0), ("entladen", 498.0)):
            for abstand, belegt in ((-300, False), (300, False), (-301, True), (301, True), (1500, True)):
                vorher_w = (-500.0 if befehl == "netzladen" else 500.0) + abstand
                e = self.eintrag(befehl, "folgt", None, w, vorher_w)
                self.assertEqual(self.nur(e, vorlauf=vorher_w)[f"{befehl} 500"][:2],
                                 ("folgt", None) if belegt else ("nicht_pruefbar", "wie_vorher"), (befehl, vorher_w))

    def test_entladen_nur_nahe_am_befehl(self):
        """Angezeigt wird weiter „folgt“ (250 bis 800 W). So viel braucht das Haus aber auch einmal ohne Befehl, und dann ist
        auch kein Rückfall gemessen."""
        for w, belegt in ((400.0, True), (600.0, True), (399.0, False), (601.0, False), (250.0, False), (800.0, False)):
            self.assertEqual(KG.urteil("entladen", 1500.0, [w])[0], "folgt")
            d = self.speichern([*self.abends("entladen"), self.eintrag("entladen", "folgt", None, w),
                                self.eintrag("zurueck", "folgt", None, 1700.0)])
            self.assertEqual(self.stand(d)["entladen 500"],
                             ("folgt", None, w) if belegt else ("nicht_pruefbar", "neben_befehl", w))
            self.assertEqual(self.rueckfaelle(d), {"entladen": ("faellt_zurueck" if belegt else "nicht_gemessen", None)}, w)
            self.assertEqual(self.urteil(d, "netzladen 500"), "folgt")

    def test_rueckfall_nur_aus_einem_belegten_sollwert(self):
        """Kam „Entladen“ zu spät oder folgte er einem anderen Befehl nicht, sagt „Zurück“ nichts, in beide Richtungen."""
        for ergebnis, grund, erwartet in (("folgt", None, "faellt_zurueck"),
                                          ("folgt_nicht", "haelt_noch", "faellt_nicht_zurueck")):
            zurueck = self.eintrag("zurueck", ergebnis, grund, 1700.0)
            prot = [*self.abends("zurueck"), zurueck]
            self.assertEqual(self.rueckfaelle(self.speichern(prot)), {"entladen": (erwartet, None)})
            spaet = [{**e, "verlauf_w": [-498] * 3 + [499] * 9} if e["schritt"] == "entladen" else e for e in prot]
            nein = [{**e, "ergebnis": "folgt_nicht"} if e["schritt"] == "entladen_sperren" else e for e in prot]
            for p, warum in ((spaet, "wechsel_zu_spaet"), (nein, "anderer_befehl")):
                d = self.speichern(p)
                self.assertEqual(self.stand(d)["entladen 500"], ("nicht_pruefbar", warum, 499.0))
                self.assertEqual(self.rueckfaelle(d), {"entladen": ("nicht_gemessen", None)})

    def test_gruende_haben_einen_satz(self):
        for code in ("nicht_gegengeprueft", "neben_befehl", "laedt", "entlaedt", "andere_richtung", "wechsel_zu_spaet",
                     "kurzer_schritt", "anderer_befehl"):
            for de in (True, False):
                was, _, tun = KG.text(code, de).partition(": ")
                self.assertTrue(len(was.split()) > 2 and len(tun.split()) > 1, (code, KG.text(code, de)))
            self.assertNotEqual(KG.text(code), KG.text(code, False), code)

    def test_netzladen_und_entladen(self):
        for befehl, vz in (("netzladen", -1), ("entladen", 1)):
            for ergebnis, grund, w in (("folgt", None, vz * 498.0), ("folgt_nicht", None, 1500.0),
                                       ("nicht_pruefbar", "wie_vorher", vz * 480.0)):
                self.assertEqual(self.nur(self.eintrag(befehl, ergebnis, grund, w)), {f"{befehl} 500": (ergebnis, grund, w)})

    def test_uebersprungen_belegt_nichts(self):
        for e in (self.ohne("netzladen", "uebersprungen", "netzladen_nicht_erlaubt"),
                  self.ohne("entladen", "nicht_pruefbar", "ladestand_nahe_minimum")):
            d = self.speichern([e])
            self.assertIn(self.urteil(d, f"{e['schritt']} 500"), (e["ergebnis"], None))

    def test_grenzen_richtung(self):
        """Ein Schritt setzt beide Grenzen, gezählt wird die Richtung, in die der Akku ohne Befehl lief."""
        for davor, w, befehl in ((-2000.0, -498.0, "ladegrenze"), (2000.0, 498.0, "entladegrenze")):
            for ergebnis, grund in (("folgt", None), ("folgt_nicht", None), ("nicht_pruefbar", "gefallen")):
                self.assertEqual(self.nur(self.eintrag("grenzen", ergebnis, grund, w, davor), vorlauf=davor),
                                 {befehl: (ergebnis, grund, w)})
        for davor in (99.0, -99.0, 0.0):
            e = self.eintrag("grenzen", "nicht_pruefbar", "unter_grenze", 20.0, davor)
            self.assertEqual(self.nur(e, vorlauf=davor), {}, davor)

    def test_grenzen_davor_aus_den_schritten(self):
        """Im Vorlauf lud der Akku noch mit 2000 W, in „Laden sperren“ entlud er schon mit 900 W: Ohne Befehl entlüde er."""
        prot = [self.eintrag("laden_sperren", "nicht_pruefbar", "lud_danach_nicht", 900.0, -2000.0),
                self.eintrag("entladen_sperren", "folgt", None, 0.0, -2000.0),
                self.eintrag("grenzen", "folgt", None, 490.0, -2000.0)]
        stand = self.nur(*prot, vorlauf=-2000.0)
        self.assertEqual(stand["entladegrenze"], ("folgt", None, 490.0))
        self.assertNotIn("ladegrenze", stand)

    def test_grenzen_davor_ohne_den_eigenen_wert(self):
        """Auch ein späterer Schritt und der eigene Median zählen nicht zu „davor“."""
        prot = [self.eintrag("laden_sperren", "nicht_pruefbar", "lud_nicht", 900.0),
                self.eintrag("entladen_sperren", "folgt", None, 0.0),
                self.eintrag("grenzen", "nicht_pruefbar", "gefallen", -300.0),
                self.eintrag("netzladen", "folgt", None, -498.0)]
        stand = self.nur(*prot)
        self.assertEqual(stand["entladegrenze"], ("nicht_pruefbar", "gefallen", -300.0))
        self.assertNotIn("ladegrenze", stand)

    def test_zurueck(self):
        for ergebnis, grund, erwartet in (
                ("folgt", None, "faellt_zurueck"), ("folgt_nicht", "haelt_noch", "faellt_nicht_zurueck"),
                ("nicht_pruefbar", "gleich", "nicht_gemessen"), ("nicht_pruefbar", "losgelassen", "nicht_gemessen"),
                ("nicht_pruefbar", "keine_messung", "nicht_gemessen")):
            d = self.speichern([*self.abends("zurueck"), self.eintrag("zurueck", ergebnis, grund, 1000.0)])
            self.assertEqual(self.rueckfaelle(d), {"entladen": (erwartet, None)}, (ergebnis, grund))

    def test_zurueck_ohne_entladen(self):
        """Lief „Entladen“ nicht, stand zuletzt der Sollwert vom Netzladen."""
        prot = [*self.abends("entladen"), self.ohne("entladen", "nicht_pruefbar", "ladestand_nahe_minimum"),
                self.eintrag("zurueck", "folgt", None, 1700.0, letzter=-500.0)]
        self.assertEqual(self.rueckfaelle(self.speichern(prot)), {"netzladen": ("faellt_zurueck", None)})

    def test_zurueck_ohne_sollwert(self):
        prot = [*self.abends("netzladen"), self.ohne("netzladen", "uebersprungen", "netzladen_nicht_erlaubt"),
                self.ohne("entladen", "nicht_pruefbar", "ladestand_nahe_minimum"),
                self.eintrag("zurueck", "folgt", None, 1700.0, letzter=None)]
        d = self.speichern(prot)
        self.assertEqual(self.rueckfaelle(d), {})
        self.assertEqual(TE.offen(d, self.RAHMEN), (5000.0, 6000.0))  # fertig wurde er trotzdem

    def test_offen_nur_wenn_fertig(self):
        self.assertIsNone(TE.offen(self.speichern(self.abends("zurueck")), self.RAHMEN))
        self.assertIsNone(TE.offen(self.speichern([*self.abends(), abbruch("zurueck", "knopf")]), self.RAHMEN))
        for fehlt in ("lade_max_w", "entlade_max_w"):  # von vorher nur eine Grenze bekannt: keine
            self.assertIsNone(KG.offen_von({**self.VORHER, fehlt: None}), fehlt)

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def abgebrochen(self, schritt, grund, ausnahme):
        d = self.speichern([*self.abends(schritt), abbruch(schritt, grund, ausnahme)], 1800.0)
        self.assertIsNone(TE.offen(d, self.RAHMEN))
        return d

    def test_abbruch_folgt_nicht(self):
        for schritt, befehl in self.MIT_BEFEHL.items():
            for grund, code in (*FOLGT_NICHT, *([("zurueckgelesen", None)] if "sperren" not in schritt else [])):
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertEqual(self.urteil(self.abgebrochen(schritt, grund, code), befehl), "folgt_nicht")

    def test_abbruch_sagt_nichts(self):
        for schritt, befehl in self.MIT_BEFEHL.items():
            for grund, code in SAGT_NICHTS:
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertEqual(self.urteil(self.abgebrochen(schritt, grund, code), befehl), "nicht_pruefbar")

    def test_abbruch_grenzen(self):
        for grund, code in FOLGT_NICHT:  # abgelehnt: gilt für beide Richtungen
            d = self.abgebrochen("grenzen", grund, code)
            self.assertEqual([self.urteil(d, b) for b in ("ladegrenze", "entladegrenze")], ["folgt_nicht"] * 2, code)
        for grund, code in SAGT_NICHTS:
            d = self.abgebrochen("grenzen", grund, code)
            for b in ("ladegrenze", "entladegrenze"):
                self.assertIn(self.urteil(d, b), ("nicht_pruefbar", None), (grund, code))

    def test_abbruch_zurueck(self):
        """Immer „nicht gemessen“, auch wenn das Gerät den Grund lieferte."""
        for grund, code in (*FOLGT_NICHT, *SAGT_NICHTS):
            d = self.abgebrochen("zurueck", grund, code)
            self.assertEqual(self.rueckfaelle(d), {"entladen": ("nicht_gemessen", None)}, (grund, code))
            self.assertEqual(self.urteil(d, "entladen 500"), "folgt")

    def test_abbruch_laesst_die_schritte_davor(self):
        for schritt in KG.SCHRITTE:
            davor = self.stand(self.speichern(self.abends(schritt), 1800.0))
            danach = self.stand(self.abgebrochen(schritt, *KNOPF))
            self.assertEqual({b: danach.get(b) for b in davor}, davor, schritt)

    def test_abbruch_nach_dem_eigenen_eintrag(self):
        """Das Urteil stand schon da, der Abbruch kam vor dem nächsten Schritt: Es bleibt."""
        for i, schritt in enumerate(KG.SCHRITTE[:5], 1):
            prot = self.abends(KG.SCHRITTE[i])
            for grund, code in (KNOPF, ABGELEHNT):
                self.assertEqual(self.stand(self.speichern([*prot, abbruch(schritt, grund, code)], 1800.0)),
                                 self.stand(self.speichern(prot, 1800.0)), (schritt, grund))

    def test_abbruch_ohne_ausnahme_im_protokoll(self):
        e = abbruch("netzladen", "schreiben_abgelehnt")
        del e["ausnahme"]
        self.assertEqual(self.urteil(self.speichern([e]), "netzladen 500"), "folgt_nicht")


class Sma(Gemeinsam, unittest.TestCase):
    MODUL, MIT_BEFEHL = SG, {"entladen_sperren": "entladen_sperren", "laden_sperren": "laden_sperren",
                             "netzladen": "netzladen 500", "entladen": "entladen 500"}
    RAHMEN = TE.Rahmen("sma", "Typ 1", "0x04082704", 5678)
    VORHER = {"soc": 57, "laden_w": 0, "entladen_w": 1500, "steuerung_verfuegbar": 1129, "rueckfall_art": 2506}
    PLAN = {s.name: s.satz for s in SG.plan(True, True)}

    def eintrag(self, schritt, ergebnis, grund=None, mittel_w=None, vorher_w=1500.0, **mehr):
        e = self.ohne(schritt, ergebnis, grund)
        e["geschrieben"] = {str(r): w for r, w in self.PLAN[schritt].items()}
        if schritt != "rueckfall":
            verlauf = [None if mittel_w is None else round(mittel_w)] * 12
            e = {**e, "vorher_w": vorher_w, "mittel_w": mittel_w, "verlauf_w": verlauf}
        return {**e, **mehr}

    @staticmethod
    def ohne(schritt, ergebnis, grund):
        return {"schritt": schritt, "ergebnis": ergebnis, "grund": grund, "zeit": ZEIT}

    def lauf(self, vorlauf, bis=None, rueckfall=("folgt", None, 309), **mediane):
        """Ein Lauf aus Medianen je Schritt, geurteilt und nachgeprüft wie im Betrieb."""
        prot, mitten = [], {}
        for name in SG.SCHRITTE:
            if name == bis:
                break
            if name == "rueckfall":
                erg, grund, zeit = rueckfall
                prot.append(self.ohne(name, erg, grund) if zeit is None else
                            self.eintrag(name, erg, grund, rueckfall_gemessen_s=zeit))
                break
            m = mediane[name]
            prot.append(self.eintrag(name, *SG.urteil(name, vorlauf, [m], mitten), vorher_w=vorlauf))
            mitten[name] = m
            for n, grund in SG.nachpruefen({e["schritt"]: e["ergebnis"] for e in prot}, mitten):
                next(e for e in prot if e["schritt"] == n).update(ergebnis="nicht_pruefbar", grund=grund, zuerst="folgt")
        return prot

    ABEND = {"automatik": 1950.0, "entladen_sperren": 10.0, "laden_sperren": 1900.0, "grenzen": 440.0, "netzladen": -563.0,
             "entladen": 441.0, "zurueck": 1800.0}
    SONNE = {"automatik": -1950.0, "entladen_sperren": -1900.0, "laden_sperren": -40.0, "grenzen": -560.0,
             "netzladen": -563.0, "entladen": 440.0, "zurueck": -1850.0}

    def abends(self, bis=None):
        return self.lauf(2000.0, bis, **self.ABEND)

    def test_abends(self):
        d = self.speichern(self.abends(), 2000.0)
        self.assertEqual(self.stand(d), {
            "frei_entladen": ("folgt", None, 1800.0), "entladen_sperren": ("folgt", None, 10.0),
            "laden_sperren": ("nicht_pruefbar", "lud_nicht", 1900.0), "entladegrenze": ("folgt", None, 440.0),
            "netzladen 500": ("folgt", None, -563.0), "entladen 500": ("nicht_pruefbar", "wie_grenze", 441.0)})
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, self.RAHMEN, b)},
                         {"frei_entladen", "entladen_sperren", "entladegrenze", "netzladen"})
        self.assertEqual(self.rueckfaelle(d), {"entladen_sperren": ("faellt_zurueck", 309)})
        self.assertIsNone(TE.offen(d, self.RAHMEN))

    def test_abends_und_bei_sonne(self):
        """Bei Sonne entlädt „Entladen 500 W“ gegen den Überschuss: Das kann eine bloße Grenze nicht."""
        sonne = self.lauf(-2000.0, rueckfall=("nicht_pruefbar", "entlud_nicht", None), **self.SONNE)
        d = self.speichern(sonne, -2000.0, alt=self.speichern(self.abends(), 2000.0))
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, self.RAHMEN, b)}, set(TE.BEFEHLE))
        self.assertEqual(TE.rueckfall(d, self.RAHMEN, "entladen_sperren"), 309)  # „nicht gemessen“ nimmt ihn nicht weg

    def test_automatik_richtung(self):
        for davor, w, befehl in ((-2000.0, -1900.0, "frei_laden"), (2000.0, 1900.0, "frei_entladen")):
            for ergebnis, grund in (("folgt", None), ("folgt_nicht", "offen_klein"), ("nicht_pruefbar", "gefallen")):
                self.assertEqual(self.nur(self.eintrag("automatik", ergebnis, grund, w, davor), vorlauf=davor),
                                 {befehl: (ergebnis, grund, w)})
        for davor in (99.0, -99.0):
            e = self.eintrag("automatik", "nicht_pruefbar", "last_klein", 60.0, davor)
            self.assertEqual(self.nur(e, vorlauf=davor), {}, davor)

    def test_automatik_wirkt_als_sperre(self):
        """„offen_null“: Das Urteil steht schon im Protokoll, danach folgt gleich der Abbruch mit demselben Grund."""
        for davor, befehl in ((2000.0, "frei_entladen"), (-2000.0, "frei_laden")):
            prot = [self.eintrag("automatik", "folgt_nicht", "offen_null", 10.0, davor), abbruch("automatik", "offen_null")]
            self.assertEqual(self.nur(*prot, vorlauf=davor), {befehl: ("folgt_nicht", "offen_null", 10.0)})
            self.assertEqual(self.nur(*prot, vorlauf=davor, schritt_s=30), {befehl: ("folgt_nicht", "offen_null", 10.0)})

    def test_zurueck_mit_kurzem_schritt(self):
        e = self.eintrag("zurueck", "folgt_nicht", "haelt_noch", 480.0)
        self.assertEqual(self.nur(e, schritt_s=30)["frei_entladen"], ("nicht_pruefbar", "kurzer_schritt", 480.0))

    DANACH = {"entladen_sperren": ("laden_sperren", 1), "laden_sperren": ("grenzen", -1)}  # gibt die Richtung wieder frei

    def sperre(self, befehl, ergebnis="folgt", grund=None, w=10.0, verlauf=None, danach=None):
        """Was der Speicher von einer Sperre hält, auf die der nächste Schritt noch folgte."""
        naechster, vz = self.DANACH[befehl]
        mehr = [{} if v is None else {"verlauf_w": v} for v in (verlauf, danach)]
        return self.nur(self.eintrag(befehl, ergebnis, grund, w, **mehr[0]),
                        self.eintrag(naechster, "nicht_pruefbar", "lud_nicht", vz * 440.0, **mehr[1]))[befehl]

    def test_sperren(self):
        for befehl in self.DANACH:
            for ergebnis, grund, w in (("folgt", None, 10.0), ("folgt_nicht", None, 900.0),
                                       ("nicht_pruefbar", "entlud_danach_nicht", 0.0)):
                self.assertEqual(self.sperre(befehl, ergebnis, grund, w), (ergebnis, grund, w))

    def test_sperre_ohne_den_schritt_danach(self):
        """Fiel nur die Last weg, sähe es genauso aus: Ohne den nächsten Schritt ist die Sperre nicht belegt."""
        for befehl, (naechster, _vz) in self.DANACH.items():
            for rest in ([], [abbruch(naechster, *KNOPF)], [abbruch(naechster, *ABGELEHNT)],
                         [self.eintrag(naechster, "nicht_pruefbar", "keine_messung")]):
                for ergebnis, grund, erwartet in (("folgt", None, ("nicht_pruefbar", "nicht_gegengeprueft", 10.0)),
                                                  ("folgt_nicht", None, ("folgt_nicht", None, 10.0))):
                    stand = self.nur(self.eintrag(befehl, ergebnis, grund, 10.0), *rest)
                    self.assertEqual(stand[befehl], erwartet, rest)

    def test_sperre_und_die_andere_richtung(self):
        """Lief der Akku im Schritt in die andere Richtung, war es die Sonne (oder ihr Ende), nicht die Sperre."""
        for befehl, w, grund in (("entladen_sperren", -51.0, "laedt"), ("entladen_sperren", -50.0, None),
                                 ("laden_sperren", 51.0, "entlaedt"), ("laden_sperren", 50.0, None)):
            self.assertEqual(self.sperre(befehl, w=w), ("nicht_pruefbar" if grund else "folgt", grund, w))

    def test_sperre_passt_zum_schreiben(self):
        """Spätestens bei der dritten Messung steht der Akku, und nach dem Freigeben läuft er ebenso schnell wieder."""
        an, aus = [1900, 1900, 0, 0, 0, 0], [0, 0, 500, 1200, 1800, 1900]
        for befehl, (_naechster, vz) in self.DANACH.items():
            for verlauf, danach, belegt in (
                    (an, aus, True), ([1900, *an], aus, False), (an, [0, *aus], False), ([1900, None, *an[2:]], aus, True),
                    ([None, None, None, 0, 0, 0], aus, False), (an, [0, 0, 99, 1900, 1900, 1900], False)):
                reihen = [[None if w is None else vz * w for w in r] for r in (verlauf, danach)]
                self.assertEqual(self.sperre(befehl, verlauf=reihen[0], danach=reihen[1]),
                                 ("folgt", None, 10.0) if belegt else ("nicht_pruefbar", "wechsel_zu_spaet", 10.0), reihen)

    def test_netzladen_nur_mit_bezug(self):
        """Die AC-Leistung (minus = Bezug) muss mindestens die Hälfte zeigen. War sie nicht lesbar, zählt der Akku allein."""
        for ac, belegt in ((-587.0, True), (-250.0, True), (-249.0, False), (900.0, False), (None, True)):
            stand = self.nur(self.eintrag("netzladen", "folgt", None, -563.0, ac_w=ac))
            self.assertEqual(stand["netzladen 500"],
                             ("folgt", None, -563.0) if belegt else ("nicht_pruefbar", "kein_bezug", -563.0), ac)
        self.assertEqual(self.nur(self.eintrag("netzladen", "folgt_nicht", None, 0.0, ac_w=900.0))["netzladen 500"][0],
                         "folgt_nicht")

    def test_entladen_nur_nahe_am_befehl(self):
        """Angezeigt wird weiter „folgt“ (250 bis 800 W). So viel braucht das Haus aber auch einmal ohne Befehl."""
        for w, belegt in ((400.0, True), (600.0, True), (399.0, False), (601.0, False), (250.0, False), (800.0, False)):
            self.assertEqual(SG.urteil("entladen", -1500.0, [w], {})[0], "folgt")
            stand = self.nur(self.eintrag("entladen", "folgt", None, w, -1500.0), vorlauf=-1500.0)
            self.assertEqual(stand["entladen 500"], ("folgt", None, w) if belegt else ("nicht_pruefbar", "neben_befehl", w))

    def test_rueckfall_zu_frueh(self):
        """Unter 60 % der eingestellten Zeit; ist die nicht bekannt, der kleinsten, die der Dialog zulässt (60 s)."""
        prot = self.abends("rueckfall")
        for soll, zeit, gemessen in ((300, 180, True), (300, 179, False), (None, 36, True), (None, 35, False)):
            lauf = SG.ergebnisse([*prot, self.eintrag("rueckfall", "folgt", rueckfall_gemessen_s=zeit)],
                                 {**self.VORHER, **({} if soll is None else {"rueckfall_s": soll})})
            self.assertEqual([(r.urteil, r.zeit_s) for r in lauf.rueckfaelle],
                             [("faellt_zurueck", zeit) if gemessen else ("nicht_gemessen", None)], (soll, zeit))

    def test_gruende_haben_einen_satz(self):
        for code in ("nicht_gegengeprueft", "neben_befehl", "laedt", "entlaedt", "wechsel_zu_spaet", "kein_bezug",
                     "wie_grenze", "kurzer_schritt", "anderer_befehl"):
            for de in (True, False):
                was, _, tun = SG.text(code, de).partition(": ")
                self.assertTrue(len(was.split()) > 2 and len(tun.split()) > 1, (code, SG.text(code, de)))
            self.assertNotEqual(SG.text(code), SG.text(code, False), code)

    def test_grenzen(self):
        for davor, w, befehl in ((-2000.0, -560.0, "ladegrenze"), (2000.0, 440.0, "entladegrenze")):
            for ergebnis, grund in (("folgt", None), ("folgt_nicht", None), ("nicht_pruefbar", "danach_kleiner")):
                self.assertEqual(self.nur(self.eintrag("grenzen", ergebnis, grund, w, davor), vorlauf=davor),
                                 {befehl: (ergebnis, grund, w)})

    WOLKEN = {"automatik": -1950.0, "entladen_sperren": -10.0, "laden_sperren": 900.0}  # im Vorlauf lud er mit 2000 W

    def wolken(self):
        return [self.eintrag(n, "nicht_pruefbar", "gefallen", w, -2000.0) for n, w in self.WOLKEN.items()]

    def test_grenzen_davor_aus_den_schritten(self):
        stand = self.nur(*self.wolken(), self.eintrag("grenzen", "folgt", None, 440.0, -2000.0), vorlauf=-2000.0)
        self.assertEqual(stand["entladegrenze"], ("folgt", None, 440.0))
        self.assertNotIn("ladegrenze", stand)

    def test_grenzen_davor_ohne_den_eigenen_wert(self):
        prot = [self.eintrag("laden_sperren", "nicht_pruefbar", "lud_nicht", 900.0),
                self.eintrag("grenzen", "nicht_pruefbar", "gefallen", -300.0)]
        stand = self.nur(*prot)
        self.assertEqual(stand["entladegrenze"], ("nicht_pruefbar", "gefallen", -300.0))
        self.assertNotIn("ladegrenze", stand)

    def test_netzladen(self):
        for ergebnis, grund, w in (("folgt", None, -563.0), ("folgt_nicht", None, 0.0),
                                   ("nicht_pruefbar", "wie_vorher", -480.0)):
            stand = self.nur(self.eintrag("netzladen", ergebnis, grund, w))
            self.assertEqual(stand, {"netzladen 500": (ergebnis, grund, w)})

    def test_uebersprungen_belegt_nichts(self):
        for n in ("netzladen", "entladen"):
            d = self.speichern([self.ohne(n, "uebersprungen", f"{n}_nicht_erlaubt")])
            self.assertIn(self.urteil(d, f"{n} 500"), ("uebersprungen", None))

    def test_entladen_wie_grenze(self):
        """„folgt“ zählt nur, wenn der Akku ohne Befehl höchstens 200 W entlüde; sonst täte es auch eine Grenze von 500 W."""
        def mit(davor, ergebnis="folgt", grund=None):
            # so wenig in „Grenzen“ heißt: Dort bremste nichts, und mehr täte der Akku auch jetzt nicht
            return self.nur(self.eintrag("grenzen", "nicht_pruefbar", "unter_grenze", davor),
                            self.eintrag("entladen", ergebnis, grund, 440.0))["entladen 500"]
        for davor in (200.0, 0.0, -300.0):
            self.assertEqual(mit(davor), ("folgt", None, 440.0), davor)
        for davor in (201.0, 340.0):
            self.assertEqual(mit(davor), ("nicht_pruefbar", "wie_grenze", 440.0), davor)
            self.assertEqual(mit(davor, "folgt_nicht")[0], "folgt_nicht", davor)
            self.assertEqual(mit(davor, "nicht_pruefbar", "wie_vorher"), ("nicht_pruefbar", "wie_vorher", 440.0), davor)

    def test_entladen_davor(self):
        """„davor“ kommt aus dem Vorlauf, wenn kein Schritt mehr weiß; ist auch der unbekannt, ist nichts belegt."""
        def mit(vorlauf):
            return self.nur(self.eintrag("entladen", "folgt", None, 440.0, vorlauf), vorlauf=vorlauf)["entladen 500"][:2]
        self.assertEqual(mit(-1500.0), ("folgt", None))
        self.assertEqual(mit(1500.0), ("nicht_pruefbar", "wie_grenze"))
        self.assertEqual(mit(None), ("nicht_pruefbar", "wie_grenze"))
        stand = self.nur(*self.wolken(), self.eintrag("entladen", "folgt", None, 440.0, -2000.0), vorlauf=-2000.0)
        self.assertEqual(stand["entladen 500"][:2], ("nicht_pruefbar", "wie_grenze"))

    def test_zurueck(self):
        """Wie „Automatik“, die Richtung aber aus den Schritten davor."""
        for ergebnis, grund, w in (("folgt", None, 900.0), ("folgt_nicht", "haelt_noch", 480.0),
                                   ("nicht_pruefbar", "losgelassen", 1700.0)):
            prot = [*self.wolken()[1:], self.eintrag("zurueck", ergebnis, grund, w, -2000.0)]
            stand = self.nur(*prot, vorlauf=-2000.0)
            self.assertEqual(stand["frei_entladen"], (ergebnis, grund, w))
            self.assertNotIn("frei_laden", stand)

    def test_rueckfall(self):
        for ergebnis, grund, zeit, erwartet in (
                ("folgt", None, 309, ("faellt_zurueck", 309)),
                ("folgt_nicht", "kein_rueckfall", None, ("faellt_nicht_zurueck", None)),
                ("nicht_pruefbar", "sperre_wirkte_nicht", None, ("nicht_gemessen", None)),
                ("nicht_pruefbar", "entlud_danach_nicht", None, ("nicht_gemessen", None))):
            prot = [*self.abends("rueckfall"), self.eintrag("rueckfall", ergebnis, grund, rueckfall_gemessen_s=zeit)]
            d = self.speichern(prot, 2000.0)
            self.assertEqual(self.rueckfaelle(d), {"entladen_sperren": erwartet}, (ergebnis, grund))
            self.assertEqual(self.urteil(d, "entladen_sperren"), "folgt")
        prot = [*self.abends("rueckfall"), self.ohne("rueckfall", "nicht_pruefbar", "entlud_nicht")]  # lief gar nicht
        self.assertEqual(self.rueckfaelle(self.speichern(prot, 2000.0)), {"entladen_sperren": ("nicht_gemessen", None)})

    # ---- Abbruch -----------------------------------------------------------------------------------------------------

    def abgebrochen(self, schritt, grund, ausnahme):
        return self.speichern([*self.abends(schritt), abbruch(schritt, grund, ausnahme)], 2000.0)

    def test_abbruch_folgt_nicht(self):
        for schritt, befehl in self.MIT_BEFEHL.items():
            for grund, code in (*FOLGT_NICHT, *([("leistung_zu_hoch", None)] if "sperren" not in schritt else [])):
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertEqual(self.urteil(self.abgebrochen(schritt, grund, code), befehl), "folgt_nicht")

    def test_abbruch_sagt_nichts(self):
        for schritt, befehl in self.MIT_BEFEHL.items():
            for grund, code in SAGT_NICHTS:
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertEqual(self.urteil(self.abgebrochen(schritt, grund, code), befehl), "nicht_pruefbar")

    def test_abbruch_beide_richtungen(self):
        """Grenzen und „Automatik offen“: Abgelehnt gilt für beide Richtungen, alles andere sagt nichts."""
        for schritt, befehle in (("automatik", ("frei_laden", "frei_entladen")),
                                 ("grenzen", ("ladegrenze", "entladegrenze"))):
            for grund, code in FOLGT_NICHT:
                d = self.abgebrochen(schritt, grund, code)
                self.assertEqual([self.urteil(d, b) for b in befehle], ["folgt_nicht"] * 2, (schritt, code))
            for grund, code in SAGT_NICHTS:
                d = self.abgebrochen(schritt, grund, code)
                for b in befehle:
                    self.assertIn(self.urteil(d, b), ("nicht_pruefbar", None), (schritt, grund, code))

    def test_abbruch_rueckfall(self):
        for grund, code in (*FOLGT_NICHT, *SAGT_NICHTS):
            d = self.abgebrochen("rueckfall", grund, code)
            self.assertEqual(self.rueckfaelle(d), {"entladen_sperren": ("nicht_gemessen", None)}, (grund, code))
            self.assertEqual(self.urteil(d, "entladen_sperren"), "folgt")

    def test_abbruch_laesst_die_schritte_davor(self):
        for schritt in SG.SCHRITTE:
            davor = self.stand(self.speichern(self.abends(schritt), 2000.0))
            danach = self.stand(self.abgebrochen(schritt, *KNOPF))
            self.assertEqual({b: danach.get(b) for b in davor}, davor, schritt)

    def test_abbruch_nach_dem_eigenen_eintrag(self):
        for i, schritt in enumerate(SG.SCHRITTE[:7], 1):
            prot = self.abends(SG.SCHRITTE[i])
            for grund, code in (KNOPF, ABGELEHNT):
                self.assertEqual(self.stand(self.speichern([*prot, abbruch(schritt, grund, code)], 2000.0)),
                                 self.stand(self.speichern(prot, 2000.0)), (schritt, grund))


if __name__ == "__main__":
    unittest.main()
