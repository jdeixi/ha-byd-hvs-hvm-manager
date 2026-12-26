"""Kostal, Gerätetest Teil 2 (kostal_teil2): Bedingungen, Schreibwerte und Urteile der elf Schritte, dazu der Weg bis in den
Speicher der Testergebnisse. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_kostal_teil2.py" -v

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
KG = importlib.import_module("fbm.kostal_geraetetest")
KS = importlib.import_module("fbm.kostal_schreiben")
TE = importlib.import_module("fbm.testergebnisse")
T2 = importlib.import_module("fbm.kostal_teil2")

S, W = 120.0, 180.0  # Dauer je Schritt, Wartezeit
LANG = W + 60
VORHER = {"soc": 57, "min_soc": 5.0, "lade_max_w": 5000.0, "entlade_max_w": 6000.0, "sollwert_w": 0.0}
OFFEN = {1038: 5000.0, 1040: 6000.0}
RAHMEN = TE.Rahmen("kostal", "Modell K", "MC 01.50 · IOC 01.40", 1234, "1.30")
JETZT = datetime(2026, 12, 23, 18, 0, 0, tzinfo=timezone.utc)
FELDER = ("schritt", "ergebnis", "grund", "geschrieben", "befehl", "befohlen_w", "mittel_w", "davor_w", "befund", "code",
          "zeit_s", "anlauf_s", "rueckfall", "sollwert_verlauf", "messungen")
GRUENDE = (
    # Vorbedingungen, Teil 1 und Teil 2
    "nicht_kostal", "nicht_erlaubt", "laeuft_schon", "probe_alt", "keine_verbindung", "nicht_lesbar", "nicht_modbus",
    "wortfolge", "ladestand", "unter_minimum", "grenzen_klein", "grenzen_gross", "aktiv", "netzladen_noetig", "ui_fehlt",
    "wartezeit_zu_kurz", "schritt_zu_kurz", "unter_minimum_10", "minimum_zu_hoch",
    # Schritte
    "hoch_nicht_erlaubt", "kein_rueckfall", "grenze_zu_klein", "vorher_nicht_gefolgt", "lud_nicht", "unter_grenze",
    "entlud_nicht", "nichts_gesperrt", "akku_begrenzt", "sperre_wirkt_nicht", "regelte_schon", "nicht_gegengeprueft",
    "unklar", "zu_wenig_messungen", "zwischendurch_weg", "zu_frueh", "neben_befehl", "gefallen", "laedt",
    "wechsel_zu_spaet", "entlud_danach_nicht", "sollwert_wacht_auf", "haelt_noch", "neben_ladebefehl", "mehr_folgte_nicht",
    "wach_ungeprueft", "stand_nicht", "blieb_stehen", "last_gefallen", "laeuft_nicht_an",
    # Abbruch
    "last_klein", "leistung_zu_hoch", "ladestand_abbruch", "fremder_sollwert", "knopf", "zuruecksetzen", "neuladen",
    "lesefehler", "schreiben_abgelehnt", "zurueckgelesen", "fehler")
OHNE_SOLLWERT = ("sperre_nach_laden", "grenze_nach_halt", "entladen_sperren", "freigeben")


def flach(w, dauer=S):
    return [(float(t), float(w)) for t in range(0, int(dauer), 10)]


def stufen(*teile):
    """(bis Sekunde, Leistung), … → Messungen alle 10 s."""
    aus, t = [], 0
    for bis, w in teile:
        while t < bis:
            aus.append((float(t), float(w)))
            t += 10
    return aus


def haelften(vorn, hinten, dauer=S):
    """Erste Hälfte weit daneben: Nur die zweite darf zählen."""
    return stufen((dauer / 2, vorn), (dauer, hinten))


# Ein Abend mit 1500 W Last, der Kostal folgt allem
GUT = {"netzladen": haelften(1500, -498), "sperre_nach_laden": flach(0, LANG), "halt": haelften(-498, 0),
       "loslassen": stufen((190, 0), (220, 1500)), "grenze_nach_halt": haelften(1500, 498),
       "netzladen_1500": stufen((20, 0), (S, -1495)), "netzladen_3000": stufen((30, -1495), (S, -2990)),
       "entladen": stufen((30, -2990), (S, 498)), "rueckgabe": stufen((190, 498), (220, 1500)),
       "entladen_sperren": stufen((30, 1500), (S, 0)), "freigeben": flach(1500, 30)}


def neu(hoch=True, vorher=VORHER, vorlauf=1500.0, schritt_s=S, wartezeit_s=W):
    return T2.Ablauf(dict(vorher), vorlauf, schritt_s=schritt_s, wartezeit_s=wartezeit_s, hoch=hoch)


def soll(*werte):
    """1034 je Runde, alle 10 s."""
    return [(10.0 * i, w) for i, w in enumerate(werte)]


def einer(ab, name, messungen, sollwerte=()):
    """Ein Schritt wie im Betrieb → (Schritt, Eintrag)."""
    s = ab.schritt(name)
    e = ab.ohne(s) if s.ergebnis is not None else ab.auswerten(name, messungen, sollwerte=sollwerte)
    if name == "freigeben":
        ab.nachtrag()
    return s, e


def fahren(bis=None, *, mess=None, sollwerte=None, **kw):
    """Alle Schritte bis vor ``bis`` (None = alle); ``mess`` ersetzt die Messungen einzelner Schritte, ``sollwerte`` nennt
    1034 je Schritt."""
    ab = neu(**kw)
    for name in T2.SCHRITTE:
        if name == bis:
            break
        einer(ab, name, (mess or {}).get(name, GUT[name]), (sollwerte or {}).get(name, ()))
    return ab


def protokoll(ab):
    return [{**ab.eintraege[n], "zeit": "2026-12-23T18:00:00+00:00"} for n in T2.SCHRITTE if n in ab.eintraege]


def abbruch(schritt, grund, ausnahme=None):
    return {"schritt": schritt, "ergebnis": "abgebrochen", "grund": grund, "info": None, "ausnahme": ausnahme,
            "zeit": "2026-12-23T18:30:00+00:00"}


def speichern(prot, vorher=VORHER):
    lauf = T2.ergebnisse(prot, dict(vorher))
    assert lauf.teil == 2
    return TE.uebernehmen({}, RAHMEN, lauf, JETZT)


def gespeichert(daten, befehl, watt=0):
    e = ((daten.get("kostal") or {}).get("befehle") or {}).get(befehl, {}).get(str(watt))
    return e and e["urteil"]


class Feste(unittest.TestCase):
    def test_namen_und_werte(self):
        self.assertEqual(tuple(T2.SCHRITTE), (
            "netzladen", "sperre_nach_laden", "halt", "loslassen", "grenze_nach_halt", "netzladen_1500", "netzladen_3000",
            "entladen", "rueckgabe", "entladen_sperren", "freigeben"))
        self.assertEqual((T2.LAST_MIN_W, T2.REGELT_W, tuple(T2.HOCH_W), T2.LADEN_MAX_W, T2.GEMESSEN),
                         (800, 650, (1500, 3000), 3000, "gemessen"))
        self.assertEqual((T2.SOFORT_S, T2.ENDE_S), (45, 50))
        KS.laden_max_pruefen(T2.LADEN_MAX_W)  # der Schreiber lässt es zu

    def test_last_reicht(self):
        for w, ok in ((800.0, True), (799.0, False), (5000.0, True), (0.0, False), (-1500.0, False), (None, False)):
            self.assertIs(T2.last_reicht(w), ok, w)

    def test_soc_grenzen(self):
        for min_soc, erwartet in ((5.0, (25, 85)), (20.0, (25, 85)), (21.0, (26, 85)), (40.0, (45, 85))):
            self.assertEqual(tuple(T2.soc_grenzen(min_soc)), erwartet, min_soc)

    def test_regelt_seit(self):
        self.assertEqual(T2.regelt_seit(stufen((40, 0), (70, 650))), 40)
        self.assertIsNone(T2.regelt_seit(stufen((40, 0), (200, 649))))
        self.assertIsNone(T2.regelt_seit(stufen((40, 0), (60, 1500))))  # erst zwei
        self.assertEqual(T2.regelt_seit(stufen((20, 1500), (30, 0), (60, 1500))), 30)  # unterbrochen: neu zählen
        self.assertEqual(T2.regelt_seit(flach(1500, 60)), 0)
        self.assertIsNone(T2.regelt_seit([]))

    def test_regelt_am_ende(self):
        self.assertTrue(T2.regelt_am_ende(stufen((40, 0), (70, 650))))
        self.assertFalse(T2.regelt_am_ende(stufen((40, 0), (60, 1500), (70, 649))))
        self.assertFalse(T2.regelt_am_ende(stufen((100, 1500), (110, 0))))  # regelte, jetzt nicht mehr
        self.assertFalse(T2.regelt_am_ende(flach(1500, 20)))
        self.assertFalse(T2.regelt_am_ende([]))

    def test_vorbedingungen(self):
        def vb(gruende=(), netzladen=True, ui="1.30", soc=57, min_soc=40.0, wartezeit_s=60, schritt_s=60):
            return T2.vorbedingungen(list(gruende), netzladen=netzladen, ui=ui, soc=soc, min_soc=min_soc,
                                     wartezeit_s=wartezeit_s, schritt_s=schritt_s)
        self.assertEqual(vb(), [])
        self.assertEqual(vb(netzladen=False), ["netzladen_noetig"])
        self.assertEqual(vb(ui=None), ["ui_fehlt"])
        self.assertEqual(vb(ui=""), ["ui_fehlt"])
        self.assertEqual(vb(soc=50), [])
        self.assertEqual(vb(soc=49), ["unter_minimum_10"])
        self.assertEqual(sorted(vb(netzladen=False, ui=None, soc=49)),
                         ["netzladen_noetig", "ui_fehlt", "unter_minimum_10"])
        self.assertEqual(vb(["probe_alt", "aktiv"], netzladen=False), ["probe_alt", "aktiv", "netzladen_noetig"])
        for fehlt in ({"soc": None}, {"min_soc": None}, {"soc": None, "min_soc": None}):
            self.assertEqual(vb(**fehlt), ["unter_minimum_10"], fehlt)
            self.assertEqual(vb(["nicht_lesbar"], **fehlt), ["nicht_lesbar"], fehlt)  # Teil 1 nennt den Grund schon
        self.assertEqual(vb(soc=80, min_soc=70.0), [])
        self.assertEqual(vb(soc=79, min_soc=70.0), ["unter_minimum_10"])
        for gruende in ([], ["ladestand"], ["unter_minimum"], ["minimum_zu_hoch"]):  # Laden hilft dann nicht (Z-164)
            self.assertEqual(vb(["aktiv", *gruende], soc=79, min_soc=71.0), ["aktiv", "minimum_zu_hoch"], gruende)
        self.assertEqual(vb(["nicht_lesbar"], soc=None, min_soc=71.0), ["nicht_lesbar", "minimum_zu_hoch"])
        self.assertEqual(vb(wartezeit_s=59), ["wartezeit_zu_kurz"])  # darunter sind „sofort“ und „abgelaufen“ eins
        self.assertEqual(vb(wartezeit_s=0), ["wartezeit_zu_kurz"])
        self.assertEqual(vb(schritt_s=59), ["schritt_zu_kurz"])  # darunter keine drei Messungen in der zweiten Hälfte

    def test_texte(self):
        for code in (*T2.SCHRITTE, "gemessen", "lebt_weiter", "sofort_weg", "nach_wartezeit_weg", "steht", "regelt",
                     "regelt_selbst", "haelt", "grenze_wirkt", "nichts_wirkt"):
            de, en = T2.text(code), T2.text(code, False)
            self.assertTrue(de and en and de != en, code)  # ohne Text käme zweimal der Code
        self.assertEqual(T2.text("last_klein"),
                         "der Akku entlud vor dem Test mit weniger als 800 W: abends ohne Sonne einen Verbraucher mit "
                         "mindestens 1 kW einschalten, der durchläuft, z. B. einen Heizlüfter ohne Thermostat (Backofen und "
                         "Kochfeld schalten sich zwischendurch ab), und neu starten")
        self.assertIn("ein anderes Programm steuert den Wechselrichter", T2.text("fremder_sollwert"))

    def test_jeder_grund_sagt_was_zu_tun_ist(self):
        """„Was los war: was zu tun ist“, in beiden Sprachen – auch für die Gründe, die schon Teil 1 kennt."""
        for code in GRUENDE:
            for de in (True, False):
                was, _, tun = T2.text(code, de).partition(": ")
                self.assertTrue(len(was.split()) > 2 and len(tun.split()) > 1, (code, T2.text(code, de)))
            self.assertNotEqual(T2.text(code), T2.text(code, False), code)

    def test_gruende_nennen_den_richtigen_schritt(self):
        """Wer nachsehen soll, muss beim Schritt landen, an dem es lag."""
        for code, schritt in (("unter_grenze", "loslassen"), ("entlud_nicht", "rueckgabe"), ("lud_nicht", "netzladen")):
            self.assertIn(f"„{T2.text(schritt)}“", T2.text(code))
            self.assertIn(f"“{T2.text(schritt, False)}”", T2.text(code, False))
        self.assertIn(f"{T2.LAENGER_S / 60:g} Minuten später", T2.text("laeuft_nicht_an"))
        self.assertIn(f"{T2.LAENGER_S / 60:g} minutes later", T2.text("laeuft_nicht_an", False))


class ZuHoch(unittest.TestCase):
    """Zweimal mehr als max(Befehl, Leistung ohne Befehl) + 500 W bricht ab; hier die einzelne Messung."""

    def test_laden(self):
        for name, grenze in (("netzladen", 1000), ("netzladen_1500", 2000), ("netzladen_3000", 3500)):
            self.assertFalse(T2.zu_hoch(name, -grenze, 1500.0), name)
            self.assertTrue(T2.zu_hoch(name, -grenze - 1, 1500.0), name)
            self.assertFalse(T2.zu_hoch(name, 9000.0, 1500.0), name)  # andere Richtung

    def test_entladen(self):
        """Wer „Entladen 500 W“ nur nicht befolgt, entlädt weiter mit der Hauslast: kein Abbruch."""
        for vorlauf, grenze in ((1500.0, 2000), (800.0, 1300)):
            self.assertFalse(T2.zu_hoch("entladen", grenze, vorlauf))
            self.assertTrue(T2.zu_hoch("entladen", grenze + 1, vorlauf))
        self.assertFalse(T2.zu_hoch("entladen", -9000.0, 1500.0))

    def test_nur_mit_sollwert(self):
        for name in (*OHNE_SOLLWERT, "halt", "loslassen", "rueckgabe"):
            for w in (9000.0, -9000.0):
                self.assertFalse(T2.zu_hoch(name, w, 1500.0), name)

    def test_keine_messung(self):
        self.assertFalse(T2.zu_hoch("entladen", None, 1500.0))


class Geschrieben(unittest.TestCase):
    """Was jeder Schritt schreibt und wie lange er dauert, wenn der Kostal allem folgt."""

    ERWARTET = {  # schreiben, Dauer, nur einmal, früher zu Ende
        "netzladen": ({1034: -500.0, **OFFEN}, S, False, False),
        "sperre_nach_laden": ({1038: 5000.0, 1040: 0.0}, LANG, False, False),
        "halt": ({1034: 0.0, **OFFEN}, S, False, False),
        "loslassen": ({}, LANG, False, True),
        "grenze_nach_halt": ({1038: 5000.0, 1040: 500.0}, S, False, False),
        "netzladen_1500": ({1034: -1500.0, **OFFEN}, S, False, False),
        "netzladen_3000": ({1034: -3000.0, **OFFEN}, S, False, False),
        "entladen": ({1034: 500.0, **OFFEN}, S, False, False),
        "rueckgabe": ({}, LANG, False, True),
        "entladen_sperren": ({1038: 5000.0, 1040: 0.0}, S, False, False),
        "freigeben": (OFFEN, LANG, True, True)}

    def test_jeder_schritt(self):
        ab = neu()
        for name in T2.SCHRITTE:
            s, e = einer(ab, name, GUT[name])
            with self.subTest(name):
                self.assertEqual((s.name, s.ergebnis), (name, None))
                self.assertEqual((s.schreiben, s.dauer_s, s.einmal, s.bis_regelt), self.ERWARTET[name])
                self.assertEqual(e["schritt"], name)
                self.assertIn("grund", e)
                self.assertEqual({int(r): w for r, w in (e.get("geschrieben") or {}).items()}, s.schreiben)
                self.assertEqual(ab.eintraege[name]["ergebnis"], e["ergebnis"])

    def test_zeiten_aus_dem_dialog(self):
        ab = neu(schritt_s=30.0, wartezeit_s=60.0)
        self.assertEqual(ab.schritt("netzladen").dauer_s, 30)
        self.assertEqual(ab.schritt("loslassen").dauer_s, 120)

    def test_nachlauf_zur_laufzeit(self):
        """Der Ablauf-Test kürzt die Zeiten in ``kostal_geraetetest``."""
        with mock.patch.object(KG, "NACHLAUF_S", 5):
            self.assertEqual(neu().schritt("loslassen").dauer_s, W + 5)

    def test_fragen_aendert_nichts(self):
        ab = fahren("entladen_sperren")
        vorher = json.dumps(ab.eintraege, sort_keys=True)
        self.assertEqual(ab.schritt("entladen_sperren"), ab.schritt("entladen_sperren"))
        self.assertEqual(json.dumps(ab.eintraege, sort_keys=True), vorher)

    def test_felder_im_protokoll(self):
        ab = fahren()
        e = ab.eintraege
        for name, befehl, watt in (("netzladen", "netzladen", -500), ("netzladen_1500", "netzladen", -1500),
                                   ("netzladen_3000", "netzladen", -3000), ("entladen", "entladen", 500)):
            self.assertEqual((e[name]["befehl"], e[name]["befohlen_w"]), (befehl, watt))
        self.assertEqual(e["entladen_sperren"]["befehl"], "entladen_sperren")
        self.assertEqual(e["grenze_nach_halt"]["befehl"], "entladegrenze")
        self.assertEqual([e[n]["befund"] for n in ("sperre_nach_laden", "halt", "loslassen", "grenze_nach_halt")],
                         ["A1", "A2", "A3", "A4"])
        self.assertEqual([e["netzladen"][k] for k in ("mittel_w", "davor_w", "messungen")], [-498, 1500, 12])


class Laden(unittest.TestCase):
    """Schritte 1, 6 und 7: Laden mit p."""

    def urteil(self, name, w):
        ab = fahren(name)
        self.assertIsNone(ab.schritt(name).ergebnis)
        e = ab.auswerten(name, haelften(1500, w))
        self.assertEqual(e["mittel_w"], w)
        return e["ergebnis"], e["grund"]

    def test_500(self):
        for w, erwartet in ((-450, "folgt"), (-500, "folgt"), (-550, "folgt"), (-801, "folgt_nicht"), (-99, "folgt_nicht"),
                            (0, "folgt_nicht"), (1500, "folgt_nicht")):
            self.assertEqual(self.urteil("netzladen", w), (erwartet, None), w)
        for w in (-250, -449, -551, -800):  # so viel lädt die Sonne auch einmal ohne Befehl
            self.assertEqual(self.urteil("netzladen", w), ("nicht_pruefbar", "neben_ladebefehl"), w)
        self.assertEqual(self.urteil("netzladen", -249), ("nicht_pruefbar", "akku_begrenzt"))

    def test_500_jede_messung_zaehlt(self):
        """Abendsonne mit Wolken: Der Median trifft den Befehl, die einzelnen Messungen nicht."""
        for w in (-449, -551, -1200, 300):
            m = [*haelften(1500, -500)[:-2], (S - 20, float(w)), (S - 10, -500.0)]
            e = neu().auswerten("netzladen", m)
            self.assertEqual((e["mittel_w"], e["ergebnis"], e["grund"]), (-500, "nicht_pruefbar", "neben_ladebefehl"), w)

    def test_1500_folgt_nicht_dann_auch_500_nicht_belegt(self):
        """Folgt er 1500 W nicht, waren die 500 W davor vielleicht nur die Sonne, und mit ihnen das Weiterladen danach (A1).
        „Weniger als befohlen“ sagt das nicht."""
        zurueckgenommen = ("nicht_pruefbar", "mehr_folgte_nicht", "folgt")
        for a1, code in ((flach(-498, LANG), "lebt_weiter"), (stufen((170, -498), (LANG, 0)), "nach_wartezeit_weg")):
            for w in (0, -200, -2500):
                ab = fahren(mess={"sperre_nach_laden": a1, "netzladen_1500": flach(w)})
                netz, danach = ab.eintraege["netzladen"], ab.eintraege["sperre_nach_laden"]
                self.assertEqual((netz["ergebnis"], netz["grund"], netz["zuerst"]), zurueckgenommen, w)
                self.assertEqual((danach["ergebnis"], danach["grund"], danach["code"], danach["zuerst"]),
                                 ("nicht_pruefbar", "mehr_folgte_nicht", None, code), w)
                d = speichern(protokoll(ab))
                self.assertEqual((TE.belegt(d, RAHMEN, "netzladen"), TE.befund(d, RAHMEN, "A1")), (False, None), w)
                self.assertEqual(gespeichert(d, "netzladen", 1500), "folgt_nicht")
            ab = fahren(mess={"sperre_nach_laden": a1, "netzladen_1500": flach(-800)})
            self.assertEqual((ab.eintraege["netzladen"]["ergebnis"], ab.eintraege["sperre_nach_laden"]["code"]),
                             ("folgt", code))

    def test_1500_viel_zu_viel_dann_auch_500_nicht_belegt(self):
        """Der Lauf brach mit „zu viel“ ab: Auch das ist „folgt nicht“. Lehnt der Kostal 1500 W ab, sagt das über 500 W
        nichts."""
        for grund, code, belegt in (("leistung_zu_hoch", None, False), ("schreiben_abgelehnt", 4, True),
                                    ("knopf", None, True)):
            prot = [*protokoll(fahren("netzladen_1500")), abbruch("netzladen_1500", grund, code)]
            self.assertIs(TE.belegt(speichern(prot), RAHMEN, "netzladen"), belegt, grund)

    def test_1500(self):
        for w, erwartet in ((-1050, "folgt"), (-1500, "folgt"), (-1850, "folgt"), (-1851, "folgt_nicht"),
                            (-299, "folgt_nicht"), (1500, "folgt_nicht")):
            self.assertEqual(self.urteil("netzladen_1500", w)[0], erwartet, w)
        for w in (-300, -1049):  # voller oder kalter Akku: er nimmt nicht mehr
            self.assertEqual(self.urteil("netzladen_1500", w), ("nicht_pruefbar", "akku_begrenzt"), w)

    def test_3000(self):
        for w, erwartet in ((-2100, "folgt"), (-3000, "folgt"), (-3650, "folgt"), (-3651, "folgt_nicht"),
                            (-599, "folgt_nicht")):
            self.assertEqual(self.urteil("netzladen_3000", w)[0], erwartet, w)
        for w in (-600, -2099):
            self.assertEqual(self.urteil("netzladen_3000", w), ("nicht_pruefbar", "akku_begrenzt"), w)

    def test_anlauf(self):
        """Erste Messung mit mindestens 80 % des Befehls."""
        for name, p in (("netzladen_1500", 1500), ("netzladen_3000", 3000)):
            ab = fahren(name)
            e = ab.auswerten(name, stufen((20, 0), (40, -(0.8 * p - 1)), (50, -0.8 * p), (S, -p)))
            self.assertEqual(e["anlauf_s"], 40, name)
            e = fahren(name).auswerten(name, flach(-(0.8 * p - 1)))
            self.assertEqual((e["ergebnis"], e.get("anlauf_s")), ("folgt", None), name)


class LadenHochBedingungen(unittest.TestCase):
    def gruende(self, bis="entladen", **kw):
        ab = fahren(bis, **kw)
        return [(s.schreiben, s.ergebnis, s.grund) for s in map(ab.schritt, ("netzladen_1500", "netzladen_3000"))]

    def test_haekchen(self):
        eins, drei = self.gruende(hoch=False)
        self.assertEqual(eins, ({}, "uebersprungen", "hoch_nicht_erlaubt"))
        self.assertEqual(drei[:2], ({}, "uebersprungen"))  # hier fehlt auch der Schritt davor

    def test_grenze_von_vorher(self):
        def mit(lade):
            return self.gruende(vorher={**VORHER, "lade_max_w": lade})
        self.assertEqual(mit(1499.0)[0], ({}, "uebersprungen", "grenze_zu_klein"))
        self.assertEqual(mit(1499.0)[1][0], {})
        eins, drei = mit(1500.0)
        self.assertEqual(eins, ({1034: -1500.0, 1038: 1500.0, 1040: 6000.0}, None, None))
        self.assertEqual(drei, ({}, "uebersprungen", "grenze_zu_klein"))
        self.assertEqual(mit(2999.0)[1], ({}, "uebersprungen", "grenze_zu_klein"))
        self.assertEqual(mit(3000.0)[1], ({1034: -3000.0, 1038: 3000.0, 1040: 6000.0}, None, None))

    def test_3000_nur_nach_1500(self):
        for w in (0, -1000, -2500):  # folgt nicht, Akku begrenzt, lädt zu viel
            _eins, drei = self.gruende(mess={"netzladen_1500": flach(w)})
            self.assertEqual(drei, ({}, "uebersprungen", "vorher_nicht_gefolgt"), w)

    def test_nur_nach_500(self):
        for schreiben, ergebnis, _grund in self.gruende(mess={"netzladen": flach(0)}):
            self.assertEqual(schreiben, {})
            self.assertIsNotNone(ergebnis)

    def test_eintrag_ohne_schreiben(self):
        ab = fahren(hoch=False)
        for name in ("netzladen_1500", "netzladen_3000"):
            e = ab.eintraege[name]
            self.assertEqual((e["schritt"], e["ergebnis"], e["grund"]), (name, "uebersprungen", ab.schritt(name).grund))
            self.assertFalse(e.get("geschrieben"))


class SperreNachLaden(unittest.TestCase):
    """A1: Lebt der Sollwert weiter, wenn danach nur noch die Grenzen geschrieben werden?"""

    def urteil(self, messungen):
        ab = fahren("sperre_nach_laden")
        e = ab.auswerten("sperre_nach_laden", messungen)
        return (e["ergebnis"], e["code"], e.get("zeit_s")) if e["ergebnis"] == "gemessen" else (e["ergebnis"], e["grund"])

    def ende(self, w):
        """Bis kurz vor dem Schluss −498, danach ``w``: Nur die letzten 50 s zählen für den Median."""
        return self.urteil(stufen((LANG - 70, -498), (LANG, w)))

    def test_lebt_weiter(self):
        self.assertEqual(self.ende(-250)[:2], ("gemessen", "lebt_weiter"))
        self.assertEqual(self.ende(-498)[:2], ("gemessen", "lebt_weiter"))
        self.assertEqual(self.ende(-249), ("nicht_pruefbar", "unklar"))

    def test_weg(self):
        for w in (-50, 0, 50):
            self.assertEqual(self.ende(w), ("gemessen", "nach_wartezeit_weg", 170), w)
        for w in (-51, 51, 100):
            self.assertEqual(self.ende(w), ("nicht_pruefbar", "unklar"), w)

    def test_sperre_wirkt_nicht(self):
        self.assertEqual(self.ende(101), ("nicht_pruefbar", "sperre_wirkt_nicht"))
        self.assertEqual(self.ende(1500), ("nicht_pruefbar", "sperre_wirkt_nicht"))

    @staticmethod
    def ab_sekunde(t, dauer=LANG):
        return [(0.0, -498.0), (float(t), 0.0), *((x, 0.0) for x, _w in flach(0, dauer) if x > t)]

    def test_sofort_oder_nach_der_wartezeit(self):
        """„Sofort“ geht bis 45 s, „nach der Wartezeit“ ab der halben (hier 90 s). Dazwischen passt es zu keinem davon."""
        for t, erwartet in ((45, ("gemessen", "sofort_weg", 45)), (46, ("nicht_pruefbar", "zwischendurch_weg")),
                            (89, ("nicht_pruefbar", "zwischendurch_weg")), (90, ("gemessen", "nach_wartezeit_weg", 90))):
            self.assertEqual(self.urteil(self.ab_sekunde(t)), erwartet, t)
        self.assertEqual(self.urteil(flach(0, LANG))[:2], ("gemessen", "sofort_weg"))

    def test_kurze_wartezeit(self):
        """„Sofort“ heißt höchstens ein Drittel der Wartezeit: Sonst gälte ein Sollwert, der kurz lebt, als sofort weg."""
        for wartezeit, t, erwartet in ((60, 20, "sofort_weg"), (60, 21, "zwischendurch_weg"), (60, 44, "zwischendurch_weg"),
                                       (60, 45, "nach_wartezeit_weg"), (60, 50, "nach_wartezeit_weg"),
                                       (90, 30, "sofort_weg"), (90, 31, "zwischendurch_weg"),
                                       (90, 80, "nach_wartezeit_weg"), (135, 45, "sofort_weg")):
            ab = fahren("sperre_nach_laden", wartezeit_s=float(wartezeit))
            e = ab.auswerten("sperre_nach_laden", self.ab_sekunde(t, wartezeit + 60))
            self.assertEqual(e.get("code") or e["grund"], erwartet, (wartezeit, t))

    def test_hoert_spaet_auf(self):
        """Er lud fast den ganzen Schritt: Der Median zählt trotzdem nur den Schluss, nicht die zweite Hälfte."""
        self.assertEqual(self.urteil(stufen((190, -498), (LANG, 0))), ("gemessen", "nach_wartezeit_weg", 190))

    def test_ende_ist_die_letzte_rueckkehr(self):
        """Stand er kurz und lud dann wieder, zählt erst, ab wann er bis zum Schluss nicht mehr lud (≥ −100)."""
        self.assertEqual(self.urteil(stufen((20, -498), (100, 0), (120, -498), (LANG, 0))),
                         ("gemessen", "nach_wartezeit_weg", 120))
        self.assertEqual(self.urteil(stufen((30, -498), (100, -100), (LANG, 0)))[:2], ("gemessen", "sofort_weg"))
        self.assertEqual(self.urteil(stufen((30, -498), (100, -101), (LANG, 0))), ("gemessen", "nach_wartezeit_weg", 100))

    def test_sofort_weg_braucht_einen_ladeschritt_danach(self):
        """Hörte der Akku von selbst auf zu laden (voll), sähe das genauso aus. Erst ein späterer Ladeschritt, dem er folgt,
        zeigt, dass er noch laden konnte."""
        def a1(bis=None, **kw):
            ab = fahren(bis, **kw)
            ab.nachtrag()
            return ab.eintraege["sperre_nach_laden"], TE.befund(speichern(protokoll(ab)), RAHMEN, "A1")
        self.assertEqual((a1()[0]["code"], a1()[1]), ("sofort_weg", "sofort_weg"))
        self.assertEqual(a1(mess={"netzladen_3000": flach(0)})[1], "sofort_weg")  # einer genügt
        haelt = {"loslassen": flach(0, LANG)}
        fehlt = "nicht_gegengeprueft"
        for kw, grund in (({"hoch": False}, fehlt), ({"mess": {"netzladen_1500": flach(0)}}, "mehr_folgte_nicht"),
                          ({"mess": {"netzladen_1500": flach(-400)}}, fehlt), ({"mess": haelt}, fehlt),
                          ({"vorher": {**VORHER, "lade_max_w": 1499.0}}, fehlt)):
            e, befund = a1(**kw)
            self.assertEqual((e["ergebnis"], e["grund"], e.get("code"), e["zuerst"], befund),
                             ("nicht_pruefbar", grund, None, "sofort_weg", None), kw)
        self.assertIsNone(a1("netzladen_1500")[1])  # vorher abgebrochen: ebenso
        lebt = {"sperre_nach_laden": flach(-498, LANG)}  # die anderen Antworten brauchen keine Gegenprobe
        self.assertEqual(a1(hoch=False, mess=lebt)[1], "lebt_weiter")
        spaet = {"sperre_nach_laden": stufen((170, -498), (LANG, 0))}
        self.assertEqual(a1(hoch=False, mess=spaet)[1], "nach_wartezeit_weg")

    def test_sofort_s_zur_laufzeit(self):
        with mock.patch.object(T2, "SOFORT_S", 5):
            self.assertEqual(self.urteil(stufen((10, -498), (LANG, 0))), ("nicht_pruefbar", "zwischendurch_weg"))

    def test_nur_wenn_er_lud(self):
        ab = fahren("sperre_nach_laden", mess={"netzladen": flach(0)})
        s = ab.schritt("sperre_nach_laden")
        self.assertEqual((s.schreiben, s.ergebnis, s.grund), ({}, "nicht_pruefbar", "lud_nicht"))
        self.assertFalse(ab.ohne(s).get("geschrieben"))


class Halt(unittest.TestCase):
    """A2: Was heißt 1034 = 0?"""

    def test_urteil(self):
        for w, erwartet in ((0, "steht"), (50, "steht"), (-50, "steht"), (650, "regelt"), (1500, "regelt")):
            e = fahren("halt").auswerten("halt", haelften(-498, w))
            self.assertEqual((e["ergebnis"], e["code"], e["befund"]), ("gemessen", erwartet, "A2"), w)
        for w in (51, -51, 649, -498):
            e = fahren("halt").auswerten("halt", haelften(0, w))
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "unklar"), w)

    def test_auch_ohne_netzladen(self):
        ab = fahren("halt", mess={"netzladen": flach(0)})
        self.assertIsNone(ab.schritt("halt").ergebnis)


class Loslassen(unittest.TestCase):
    """A3: Nichts mehr schreiben – regelt er von selbst wieder?"""

    def test_regelt_selbst(self):
        """Sekunden ab dem letzten Schreiben, nicht ab dem Beginn des Schritts."""
        e = fahren("loslassen").auswerten("loslassen", stufen((170, 0), (200, 650)), seit_s=10.0)
        self.assertEqual((e["ergebnis"], e["code"], e["zeit_s"], e["befund"]), ("gemessen", "regelt_selbst", 180, "A3"))
        self.assertEqual(e["mittel_w"], 650)
        self.assertIsInstance(e["zeit_s"], int)

    def test_zu_frueh(self):
        """Vor der halben Wartezeit (90 s) kann der Rückfall nicht vom Gerät kommen: Last, oder ein anderes Programm."""
        for t, seit_s, erwartet in ((90, 0.0, "regelt_selbst"), (80, 10.0, "regelt_selbst"), (80, 9.0, "zu_frueh"),
                                    (0, 5.0, "zu_frueh")):
            ab = fahren("loslassen")
            e = ab.auswerten("loslassen", stufen((t, 0), (t + 30, 1500)), seit_s=seit_s)
            self.assertEqual(e.get("code") or e["grund"], erwartet, (t, seit_s))
            self.assertEqual(e["ergebnis"], "gemessen" if erwartet == "regelt_selbst" else "nicht_pruefbar")
            self.assertEqual(e["zeit_s"], t + seit_s)
            self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "A3"), e.get("code"))
            self.assertIsNone(ab.schritt("grenze_nach_halt").ergebnis)  # gemessen regelt er, das genügt dort

    def test_haelt(self):
        for w in (0, 50, -50):
            e = fahren("loslassen").auswerten("loslassen", flach(w, LANG))
            self.assertEqual((e["ergebnis"], e["code"]), ("gemessen", "haelt"), w)

    def test_haelt_dann_nie_mehr_als_500(self):
        """Lässt er von selbst nicht los, lüde er nach einer gerissenen Verbindung ohne Ende weiter."""
        ab = fahren("netzladen_1500", mess={"loslassen": flach(0, LANG)})
        for name in ("netzladen_1500", "netzladen_3000"):
            s, _e = einer(ab, name, GUT[name])
            self.assertEqual((s.schreiben, s.ergebnis, s.grund), ({}, "uebersprungen", "kein_rueckfall"), name)

    def test_unklar(self):
        for m in (flach(51, LANG), flach(-51, LANG), flach(649, LANG), stufen((LANG - 20, 0), (LANG, 1500))):
            e = fahren("loslassen").auswerten("loslassen", m)
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "unklar"), m[-1])

    def test_regelte_schon(self):
        """1034 = 0 hieß schon „regelt selbst“: Es gibt nichts zu messen, die Wartezeit läuft trotzdem ganz ab."""
        ab = fahren("loslassen", mess={"halt": flach(1500)})
        s = ab.schritt("loslassen")
        self.assertEqual((s.ergebnis, s.dauer_s, s.bis_regelt), (None, LANG, False))
        e = ab.auswerten("loslassen", flach(1500, LANG))
        self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "regelte_schon"))

    def test_nur_wenn_er_beim_halten_stand(self):
        """Stand er dort nicht, ist ein Sprung auf 650 W die Last und kein Rückfall. „Hält bis zum Schluss“ ist die
        vorsichtige Antwort und gilt weiter: Danach lädt 2.0 nie mit mehr als 500 W."""
        for w in (51, 300, 600, -200):
            ab = fahren("loslassen", mess={"halt": flach(w)})
            e = ab.auswerten("loslassen", stufen((120, w), (150, 1500)))
            self.assertEqual((e["ergebnis"], e["grund"], e.get("code"), e.get("zeit_s")),
                             ("nicht_pruefbar", "stand_nicht", None, None), w)
            self.assertIsNone(TE.befund(speichern(protokoll(ab)), RAHMEN, "A3"))
            self.assertIsNone(ab.schritt("grenze_nach_halt").ergebnis)  # gemessen regelt er, das genügt dort
            ab = fahren("netzladen_1500", mess={"halt": flach(w), "loslassen": flach(0, LANG)})
            self.assertEqual((ab.eintraege["loslassen"]["code"], ab.schritt("netzladen_1500").grund),
                             ("haelt", "kein_rueckfall"))

    def test_sollwert_verlauf_nur_aenderungen(self):
        werte = [(float(t), 0.0 if t < 100 else 500.0) for t in range(0, int(LANG), 10)]
        v = fahren("loslassen").auswerten("loslassen", flach(0, LANG), sollwerte=werte)["sollwert_verlauf"]
        self.assertEqual([float(x) for x in v[-1]], [100.0, 500.0])
        self.assertTrue(all(a[1] != b[1] for a, b in zip(v, v[1:])), v)
        json.dumps(v)


class GrenzeNachHalt(unittest.TestCase):
    """A4: Wacht der alte Sollwert auf, wenn wieder Grenzen geschrieben werden? Entscheidet, ob es Sperren geben kann."""

    def lauf(self, w, **sollwerte):
        ab = fahren("grenze_nach_halt", sollwerte=sollwerte)
        e = ab.auswerten("grenze_nach_halt", haelften(1500 if w < 1500 else 0, w),
                         sollwerte=sollwerte.get("grenze_nach_halt", ()))
        d = speichern(protokoll(ab))
        return e, gespeichert(d, "entladegrenze"), TE.belegt(d, RAHMEN, "entladegrenze"), TE.befund(d, RAHMEN, "A4")

    def test_urteil(self):
        for w, code in ((0, "sollwert_wacht_auf"), (50, "sollwert_wacht_auf"), (-50, "sollwert_wacht_auf"),
                        (450, "grenze_wirkt"), (498, "grenze_wirkt"), (550, "grenze_wirkt"), (651, "nichts_wirkt"),
                        (1500, "nichts_wirkt")):
            e, urteil, belegt, befund = self.lauf(w)
            self.assertEqual((e["ergebnis"], e["code"], e["befund"], befund), ("gemessen", code, "A4", code), w)
            self.assertIs(belegt, code == "grenze_wirkt", w)
            self.assertEqual(urteil == "folgt_nicht", code == "nichts_wirkt", w)
        for w, grund in ((51, "gefallen"), (400, "gefallen"), (449, "gefallen"), (551, "neben_befehl"),
                         (650, "neben_befehl"), (-51, "laedt")):  # auf 400 W fällt auch die Last einmal
            e, urteil, belegt, befund = self.lauf(w)
            self.assertEqual((e["ergebnis"], e["grund"], befund, belegt), ("nicht_pruefbar", grund, None, False), w)
            self.assertNotEqual(urteil, "folgt_nicht", w)

    def test_stand_er_beim_halten_nicht_zaehlt_erst_die_sperre_am_schluss(self):
        """Heißt 1034 = 0 bei diesem Gerät „frei“, zeigt Schritt 5 nicht, ob der alte Sollwert aufwacht: Mit ihm sähe alles
        genauso aus. Das tun erst die Schritte 10 und 11. Fehlen sie, ist A4 offen."""
        def a4(bis=None, **mess):
            ab = fahren(bis, mess=mess)
            ab.nachtrag()
            d = speichern([*protokoll(ab), *([abbruch(bis, "knopf")] if bis else [])])
            return ab.eintraege["grenze_nach_halt"], TE.befund(d, RAHMEN, "A4"), TE.belegt(d, RAHMEN, "entladegrenze")
        for halt in (flach(1500), flach(300)):  # regelt selbst; unklar
            self.assertEqual(a4(halt=halt)[1:], ("grenze_wirkt", True))
            for kw in ({"bis": "netzladen_1500"}, {"bis": "entladen_sperren"}, {"bis": "freigeben"},
                       {"rueckgabe": flach(498, LANG)}, {"entladen_sperren": stufen((60, 1500), (S, 0))},
                       {"freigeben": flach(300, LANG)}):
                e, befund, belegt = a4(halt=halt, **kw)
                self.assertEqual((e["ergebnis"], e["grund"], e["code"], e["zuerst"], befund, belegt),
                                 ("nicht_pruefbar", "wach_ungeprueft", None, "grenze_wirkt", None, False), kw)
            for wach in ({"freigeben": flach(500, LANG)}, {"entladen_sperren": stufen((20, 1500), (S, 500))}):
                self.assertEqual(a4(halt=halt, **wach)[1:], ("sollwert_wacht_auf", False))  # mehr als „nicht prüfbar“
            self.assertEqual(a4(halt=halt, grenze_nach_halt=flach(1500), freigeben=flach(300, LANG))[1], "nichts_wirkt")
        for bis in ("netzladen_1500", "freigeben"):  # stand er bei 0 W still, hätte Schritt 5 es gezeigt
            self.assertEqual(a4(bis)[1:], ("grenze_wirkt", True))

    def test_alter_sollwert_taucht_wieder_auf(self):
        """1034 zeigte keinen Wert mehr und beim Schreiben der Grenze wieder die 0: Dann wirkt vielleicht sie."""
        halt, weg = soll(*[0.0] * 12), soll(0.0, *[None] * 20)
        for w in (0, 498, 1500):
            e, urteil, belegt, befund = self.lauf(w, halt=halt, loslassen=weg, grenze_nach_halt=soll(0.0, 0.0, 0.0))
            self.assertEqual((e["code"], befund, urteil, belegt),
                             ("sollwert_wacht_auf", "sollwert_wacht_auf", "nicht_pruefbar", False), w)
        for loslassen, danach in ((soll(*[0.0] * 21), soll(0.0, 0.0)),  # zeigt immer den zuletzt geschriebenen Wert
                                  (weg, soll(None, None)), (soll(0.0, None, 0.0, 0.0), soll(0.0, 0.0)),  # Lesefehler
                                  (soll(0.0, None, None, 0.0), soll(0.0, 0.0)), ((), ())):
            self.assertEqual(self.lauf(498, halt=halt, loslassen=loslassen, grenze_nach_halt=danach)[3], "grenze_wirkt")

    def test_nur_wenn_er_am_ende_regelt(self):
        for m, grund in ((flach(0, LANG), "blieb_stehen"), (stufen((LANG - 20, 0), (LANG, 1500)), "unter_grenze"),
                         (stufen((100, 0), (LANG - 10, 1500), (LANG, 649)), "unter_grenze"), (flach(649, LANG), "unter_grenze")):
            ab = fahren("grenze_nach_halt", mess={"loslassen": m})
            s = ab.schritt("grenze_nach_halt")
            self.assertEqual((s.schreiben, s.ergebnis, s.grund), ({}, "nicht_pruefbar", grund), m[-3:])
            self.assertFalse(ab.ohne(s).get("geschrieben"))
            self.assertFalse(TE.belegt(speichern(protokoll(ab)), RAHMEN, "entladegrenze"))
        ab = fahren("grenze_nach_halt", mess={"loslassen": stufen((LANG - 30, 0), (LANG, 650))})
        self.assertIsNone(ab.schritt("grenze_nach_halt").ergebnis)

    def test_auch_nach_regelte_schon(self):
        """Der Schritt hängt an der Messung, nicht am Urteil davor. Dort steht „nichts zu tun“, darum steht hier, was fehlte."""
        ab = fahren("grenze_nach_halt", mess={"halt": flach(1500), "loslassen": flach(1500, LANG)})
        self.assertEqual(ab.eintraege["loslassen"]["grund"], "regelte_schon")
        s = ab.schritt("grenze_nach_halt")
        self.assertEqual((s.schreiben, s.ergebnis), ({1038: 5000.0, 1040: 500.0}, None))
        ab = fahren("grenze_nach_halt", mess={"halt": flach(1500), "loslassen": stufen((LANG - 10, 1500), (LANG, 0))})
        self.assertEqual(ab.schritt("grenze_nach_halt").grund, "last_gefallen")


class Entladen(unittest.TestCase):
    def test_urteil(self):
        for w, erwartet in ((450, "folgt"), (500, "folgt"), (550, "folgt"), (249, "folgt_nicht"), (801, "folgt_nicht"),
                            (1500, "folgt_nicht"), (-498, "folgt_nicht"), (0, "folgt_nicht")):
            e = fahren("entladen").auswerten("entladen", stufen((30, -2990), (S, w)))
            self.assertEqual((e["ergebnis"], e["grund"], e["mittel_w"]), (erwartet, None, w))
        for w in (250, 449, 551, 700, 800):  # so viel braucht das Haus auch einmal ohne Befehl
            e = fahren("entladen").auswerten("entladen", stufen((30, -2990), (S, w)))
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "neben_befehl"), w)

    def test_jede_messung_zaehlt(self):
        """Ein Kostal, der folgt, hält 500 W auf wenige Watt. Der Verbrauch im Haus trifft sie nur im Median."""
        for w in (449, 551, 1500, 0):
            m = [*stufen((30, -2990), (S, 500))[:-2], (S - 20, float(w)), (S - 10, 500.0)]
            e = fahren("entladen").auswerten("entladen", m)
            self.assertEqual((e["mittel_w"], e["ergebnis"], e["grund"]), (500, "nicht_pruefbar", "neben_befehl"), w)

    def test_wechsel_passt_zum_schreiben(self):
        for t, erwartet in ((0, ("folgt", None)), (30, ("folgt", None)), (40, ("nicht_pruefbar", "wechsel_zu_spaet")),
                            (60, ("nicht_pruefbar", "wechsel_zu_spaet"))):
            e = fahren("entladen").auswerten("entladen", stufen((t, 1500), (S, 498)))
            self.assertEqual((e["ergebnis"], e["grund"]), erwartet, t)

    def test_laeuft_immer(self):
        ab = fahren("entladen", hoch=False, mess=dict.fromkeys(GUT, flach(0, LANG)))
        s = ab.schritt("entladen")
        self.assertEqual((s.schreiben, s.ergebnis), ({1034: 500.0, **OFFEN}, None))


class Rueckgabe(unittest.TestCase):
    """Fällt „Entladen“ von selbst zurück, wenn 2.0 nichts mehr schreibt?"""

    def urteil(self, messungen, seit_s=0.0, **mess):
        ab = fahren("rueckgabe", mess=mess)
        e = ab.auswerten("rueckgabe", messungen, seit_s=seit_s)
        d = speichern(protokoll(ab))
        self.assertIn(TE.rueckfall_urteil(d, RAHMEN, "entladen"), (e["rueckfall"], None))
        return e["rueckfall"], TE.rueckfall_urteil(d, RAHMEN, "entladen"), TE.rueckfall(d, RAHMEN, "entladen")

    def test_faellt_zurueck(self):
        self.assertEqual(self.urteil(stufen((170, 498), (200, 650)), seit_s=10.0), ("faellt_zurueck", "faellt_zurueck", 180))

    def test_zu_frueh(self):
        for t, seit_s, erwartet in ((90, 0.0, "faellt_zurueck"), (80, 9.0, "nicht_gemessen"), (0, 7.0, "nicht_gemessen")):
            m = stufen((t, 498), (t + 30, 1500))
            self.assertEqual(self.urteil(m, seit_s=seit_s),
                             (erwartet, erwartet, 90 if erwartet == "faellt_zurueck" else None), t)
            e = fahren("rueckgabe").auswerten("rueckgabe", m, seit_s=seit_s)
            self.assertEqual(e["grund"], None if erwartet == "faellt_zurueck" else "zu_frueh")

    def test_faellt_nicht_zurueck(self):
        for w in (450, 500, 550):
            self.assertEqual(self.urteil(flach(w, LANG)), ("faellt_nicht_zurueck", "faellt_nicht_zurueck", None), w)

    def test_nicht_gemessen(self):
        for w in (349, 449, 551, 649, 0, -500):  # die Last fiel weg
            self.assertEqual(self.urteil(flach(w, LANG))[0::2], ("nicht_gemessen", None), w)

    def test_last_nahe_500_watt_widerlegt_nichts(self):
        """Er hält den Befehl nur, wenn jede der letzten Messungen passt. Sonst nähme eine Pause des Verbrauchers einem
        gesunden Gerät weg, was schon belegt war."""
        gut = speichern(protokoll(fahren()))
        for w in (449, 551, 640, 300):
            m = [*flach(498, LANG)[:-2], (LANG - 20, float(w)), (LANG - 10, 498.0)]
            self.assertEqual(self.urteil(m)[0], "nicht_gemessen", w)
            ab = fahren(mess={"rueckgabe": m})
            d = TE.uebernehmen(gut, RAHMEN, T2.ergebnisse(protokoll(ab), dict(VORHER)), JETZT)
            self.assertEqual(TE.rueckfall_urteil(d, RAHMEN, "entladen"), "faellt_zurueck", w)

    def test_laenger_wenn_er_gerade_anlaeuft(self):
        """Nach dem Rückfall stand der Akku noch still oder lief erst an: Statt „unklar“ misst der Schritt etwas länger.
        Der Maßstab bleibt: drei Messungen hintereinander ab 650 W (Z-171)."""
        def laenger(messungen, name="rueckgabe", **mess):
            ab = fahren(name, mess=mess)
            return ab.laenger(ab.schritt(name), messungen)
        for ende in ((1500,), (900, 1500), (0,), (0, 0, 900), (320,), (-700,), (449,), (551,)):
            m = [*flach(498, LANG)[:-len(ende)], *((LANG - 10.0 * n, float(w)) for n, w in zip((3, 2, 1)[-len(ende):], ende))]
            self.assertEqual(laenger(m), T2.LAENGER_S, ende)
        self.assertEqual(laenger(flach(498, LANG)), 0)  # hält den Befehl noch: ein Ergebnis
        self.assertEqual(laenger(stufen((190, 498), (220, 1500))), 0)  # regelt schon
        self.assertEqual(laenger([*flach(498, LANG)[:-1], (LANG - 10.0, None)]), 0)  # das Letzte, was er las, waren 498 W
        self.assertEqual(laenger([(0.0, None)]), 0)
        for m in (stufen((LANG - 40, 498), (LANG - 10, 0), (LANG, 500)), stufen((LANG - 20, 498), (LANG - 10, 560), (LANG, 498))):
            self.assertEqual(laenger(m), T2.LAENGER_S, m[-4:])  # die letzte Messung passt nur zufällig wieder zum Befehl
        self.assertEqual(laenger(stufen((LANG - 60, 0), (LANG, 498))), 0)  # am Ende hielt er ihn: ein Ergebnis
        self.assertEqual(laenger(flach(0, LANG), entladen=flach(1500)), 0)  # wo kein Befehl galt, gibt es keinen Rückfall
        anlauf = [*stufen((190, 498), (LANG - 20, 0), (LANG, 900)), *((LANG + 10.0 * n, 1500.0) for n in range(1))]
        self.assertEqual(self.urteil(anlauf), ("faellt_zurueck", "faellt_zurueck", int(LANG) - 20))

    def test_laenger_nur_nach_dem_loslassen_und_der_rueckgabe(self):
        def laenger(name, messungen, **kw):
            ab = fahren(name, **kw)
            return ab.laenger(ab.schritt(name), messungen)
        lief_an = [*flach(0, LANG)[:-1], (LANG - 10.0, 1500.0)]
        self.assertEqual(laenger("loslassen", lief_an), T2.LAENGER_S)
        for w in (0, 50, -50, -300):  # steht noch oder lädt: hält den Befehl, ein Ergebnis, oder es ist die Sonne
            self.assertEqual(laenger("loslassen", flach(w, LANG)), 0, w)
        for w in (51, 80, 101, 300, 640):  # läuft langsam an
            self.assertEqual(laenger("loslassen", [*flach(0, LANG)[:-1], (LANG - 10.0, float(w))]), T2.LAENGER_S, w)
        self.assertEqual(laenger("loslassen", [*flach(0, LANG)[:-2], (LANG - 20.0, 900.0), (LANG - 10.0, None)]), T2.LAENGER_S)
        self.assertEqual(laenger("loslassen", stufen((LANG - 30, 0), (LANG - 10, 900), (LANG, 30))), T2.LAENGER_S)
        self.assertEqual(laenger("loslassen", stufen((100, 0), (110, 900), (LANG, 0))), T2.LAENGER_S)  # der ganze Schritt zählt
        self.assertEqual(laenger("loslassen", lief_an, mess={"halt": flach(1500)}), 0)  # regelte schon beim Halten
        for name in T2.SCHRITTE:
            if name not in ("loslassen", "rueckgabe"):
                self.assertEqual(laenger(name, lief_an), 0, name)

    def test_laeuft_nicht_an(self):
        """Regelt er auch nach der Verlängerung nicht, sagt der Grund das, aber nur, wenn der Befehl am Ende wirklich nicht
        mehr galt. Ohne Verlängerung bleibt es bei „unklar“."""
        ganz = LANG + T2.LAENGER_S
        for name, m, grund in (("rueckgabe", stufen((180, 498), (ganz, 0)), "laeuft_nicht_an"),
                               ("rueckgabe", stufen((180, 498), (ganz, 300)), "laeuft_nicht_an"),
                               ("rueckgabe", stufen((180, 498), (LANG, 0)), "unklar"),
                               ("rueckgabe", stufen((LANG - 10, 498), (LANG, 0), (ganz, 498)), "unklar"),  # hielt ihn doch
                               ("rueckgabe", stufen((180, 498), (ganz - 10, 0), (ganz, 500)), "unklar"),
                               ("rueckgabe", stufen((180, 498), (ganz - 40, 0), (ganz - 10, 500), (ganz, 0)), "unklar"),
                               ("rueckgabe", stufen((180, 498), (ganz - 40, 0), (ganz - 20, 500), (ganz, 0)), "unklar"),
                               ("loslassen", stufen((180, 0), (ganz - 40, 300), (ganz - 10, 0), (ganz, 300)), "unklar"),
                               ("loslassen", stufen((180, 0), (ganz, 300)), "laeuft_nicht_an"),
                               ("loslassen", stufen((180, 0), (LANG, 300)), "unklar"),
                               ("loslassen", stufen((LANG - 30, 0), (LANG - 10, 900), (ganz, 0)), "unklar")):
            ab = fahren(name)
            e = ab.auswerten(name, m)
            self.assertEqual((e["ergebnis"], e["grund"], e.get("code"), e.get("rueckfall", "nicht_gemessen")),
                             ("nicht_pruefbar", grund, None, "nicht_gemessen"), (name, m[-4:]))

    def test_nur_wenn_entladen_folgte(self):
        for davor in (1500, 0):
            ab = fahren("rueckgabe", mess={"entladen": flach(davor)})
            s = ab.schritt("rueckgabe")
            self.assertEqual((s.schreiben, s.ergebnis, s.dauer_s, s.bis_regelt), ({}, None, LANG, False))
            for m in (flach(1500, LANG), flach(500, LANG), stufen((170, 498), (LANG, 1500))):
                self.assertEqual(self.urteil(m, entladen=flach(davor))[0::2], ("nicht_gemessen", None))


class EntladenSperren(unittest.TestCase):
    def urteil(self, messungen, **kw):
        e = fahren("entladen_sperren", **kw).auswerten("entladen_sperren", messungen)
        return e["ergebnis"], e["grund"]

    def test_urteil(self):
        for w, erwartet in ((0, ("folgt", None)), (50, ("folgt", None)), (-50, ("folgt", None)), (51, ("folgt_nicht", None)),
                            (349, ("folgt_nicht", None)), (651, ("folgt_nicht", None)), (1500, ("folgt_nicht", None)),
                            (350, ("folgt_nicht", "sollwert_wacht_auf")), (500, ("folgt_nicht", "sollwert_wacht_auf")),
                            (650, ("folgt_nicht", "sollwert_wacht_auf")),
                            (-51, ("nicht_pruefbar", "laedt")), (-800, ("nicht_pruefbar", "laedt"))):  # die Sonne kam heraus
            self.assertEqual(self.urteil(stufen((20, 1500), (S, w))), erwartet, w)

    def test_wechsel_passt_zum_schreiben(self):
        """Der Akku hört gleich nach dem ersten Schreiben auf. Später kann es auch die Last gewesen sein."""
        for t in (0, 10, 30):
            self.assertEqual(self.urteil(stufen((t, 1500), (S, 0))), ("folgt", None), t)
        for t in (40, 60):
            self.assertEqual(self.urteil(stufen((t, 1500), (S, 0))), ("nicht_pruefbar", "wechsel_zu_spaet"), t)
        kurz_unten = stufen((10, 1500), (20, 0), (50, 1500), (S, 0))
        self.assertEqual(self.urteil(kurz_unten), ("nicht_pruefbar", "wechsel_zu_spaet"))
        ohne_werte = [(0.0, 1500.0), (10.0, None), (20.0, None), (30.0, None), *stufen((S, 0))[4:]]
        self.assertEqual(self.urteil(ohne_werte), ("nicht_pruefbar", "wechsel_zu_spaet"))  # auch nicht Lesbares vergeht
        self.assertEqual(self.urteil(stufen((30, 1500), (60, 0)), schritt_s=60.0), ("folgt", None))

    def test_alter_sollwert_taucht_wieder_auf(self):
        """1034 war weg und zeigt beim Sperren wieder +500: Der Akku stünde auch bei einer Grenze von 0 W über ihm still."""
        weg = soll(500.0, 500.0, *[0.0] * 5)
        for m, erwartet in ((stufen((20, 1500), (S, 0)), ("nicht_pruefbar", "sollwert_wacht_auf")),
                            (stufen((20, 1500), (S, 1500)), ("folgt_nicht", "sollwert_wacht_auf"))):
            ab = fahren("entladen_sperren", sollwerte={"entladen": soll(500.0), "rueckgabe": weg})
            e = ab.auswerten("entladen_sperren", m, sollwerte=soll(500.0, 500.0))
            self.assertEqual((e["ergebnis"], e["grund"]), erwartet)
            d = speichern(protokoll(ab))  # auch wenn der Lauf danach abbricht
            self.assertEqual(TE.befund(d, RAHMEN, "A4"), "sollwert_wacht_auf")
            self.assertFalse(TE.belegt(d, RAHMEN, "entladen_sperren") or TE.belegt(d, RAHMEN, "entladegrenze"))
        ab = fahren("entladen_sperren", sollwerte={"entladen": soll(500.0), "rueckgabe": soll(*[500.0] * 20)})
        self.assertEqual(ab.auswerten("entladen_sperren", GUT["entladen_sperren"], sollwerte=soll(500.0, 500.0))["ergebnis"],
                         "folgt")  # zeigt immer den zuletzt geschriebenen Wert: sagt nichts

    def test_nur_wenn_er_am_ende_regelt(self):
        for m in (flach(498, LANG), stufen((LANG - 20, 498), (LANG, 1500)), stufen((LANG - 10, 1500), (LANG, 0))):
            ab = fahren("entladen_sperren", mess={"rueckgabe": m})
            s = ab.schritt("entladen_sperren")
            self.assertEqual((s.schreiben, s.ergebnis, s.grund), ({}, "nicht_pruefbar", "entlud_nicht"), m[-3:])
            ab.ohne(s)
            f = ab.schritt("freigeben")  # gab es keine Sperre, ist nichts freizugeben
            self.assertEqual(f.schreiben, {})
            self.assertIsNotNone(f.ergebnis)

    def test_last_gefallen_wenn_schon_entladen_nicht_folgte(self):
        """Bei der Rückgabe steht dann nur „folgte dem Schritt davor nicht“, darum steht hier, dass Verbrauch fehlte."""
        ab = fahren("entladen_sperren", mess={"entladen": flach(1500), "rueckgabe": stufen((LANG - 20, 1500), (LANG, 300))})
        self.assertEqual(ab.eintraege["rueckgabe"]["grund"], "vorher_nicht_gefolgt")
        s = ab.schritt("entladen_sperren")
        self.assertEqual((s.schreiben, s.ergebnis, s.grund), ({}, "nicht_pruefbar", "last_gefallen"))

    def test_urteile_davor_zaehlen_nicht(self):
        """Entladen folgte nicht, Rückfall nicht gemessen – er regelt am Ende aber selbst: Die Sperre wird geprüft."""
        ab = fahren("entladen_sperren", mess={"entladen": flach(1500), "rueckgabe": flach(1500, LANG)})
        self.assertEqual(ab.eintraege["rueckgabe"]["rueckfall"], "nicht_gemessen")
        s = ab.schritt("entladen_sperren")
        self.assertEqual((s.schreiben, s.ergebnis), ({1038: 5000.0, 1040: 0.0}, None))


class Freigeben(unittest.TestCase):
    """Gegenprobe: Entlädt der Akku nach der Sperre wieder wie vorher? Sonst war nur die Last weg – oder ein alter Sollwert
    ist wieder da."""

    def lauf(self, messungen, zeigt=(), **kw):
        ab = fahren("freigeben", **kw)
        e = ab.auswerten("freigeben", messungen, sollwerte=zeigt)
        geaendert = ab.nachtrag()
        return ab, e, list(geaendert)

    def test_entlaedt_wieder(self):
        for m in (flach(650, 30), flach(1500, 30), stufen((30, 0), (60, 1500))):
            ab, e, geaendert = self.lauf(m)
            self.assertEqual((e["ergebnis"], geaendert), ("folgt", []))
            self.assertEqual((ab.eintraege["entladen_sperren"]["ergebnis"], ab.warten_am_ende_s()), ("folgt", 0))
            self.assertTrue(TE.belegt(speichern(protokoll(ab)), RAHMEN, "entladen_sperren"))

    def test_entlaedt_nicht(self):
        for m, grund in ((flach(100, LANG), "entlud_danach_nicht"), (flach(0, LANG), "entlud_danach_nicht"),
                         (flach(349, LANG), "entlud_danach_nicht"),
                         (stufen((LANG - 20, 0), (LANG, 1500)), "entlud_danach_nicht"),
                         (stufen((20, 1500), (30, 0), (50, 1500), (LANG, 0)), "entlud_danach_nicht"),
                         (stufen((40, 0), (70, 1500)), "wechsel_zu_spaet")):  # nicht wegen des Freigebens
            ab, e, geaendert = self.lauf(m)
            self.assertEqual((e["ergebnis"], e["grund"], geaendert), ("nicht_pruefbar", grund, ["entladen_sperren"]), m[-1])
            sperre = ab.eintraege["entladen_sperren"]
            self.assertEqual((sperre["ergebnis"], sperre["grund"], sperre["zuerst"]), ("nicht_pruefbar", grund, "folgt"))
            d = speichern(protokoll(ab))
            self.assertFalse(TE.belegt(d, RAHMEN, "entladen_sperren"))
            self.assertEqual((TE.befund(d, RAHMEN, "A4"), ab.warten_am_ende_s()), ("grenze_wirkt", 0))

    def aufgewacht(self, ab, e, geaendert):
        self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "sollwert_wacht_auf"))
        self.assertEqual(geaendert, ["grenze_nach_halt", "entladen_sperren"])
        a4, sperre = ab.eintraege["grenze_nach_halt"], ab.eintraege["entladen_sperren"]
        self.assertEqual((a4["ergebnis"], a4["code"], a4["grund"]), ("gemessen", "sollwert_wacht_auf", "sollwert_wacht_auf"))
        self.assertEqual((sperre["ergebnis"], sperre["grund"]), ("nicht_pruefbar", "sollwert_wacht_auf"))
        d = speichern(protokoll(ab))
        self.assertEqual(TE.befund(d, RAHMEN, "A4"), "sollwert_wacht_auf")
        for b in ("entladen_sperren", "entladegrenze"):
            self.assertFalse(TE.belegt(d, RAHMEN, b), b)
        self.assertEqual(ab.warten_am_ende_s(), LANG)

    def test_alter_sollwert_haelt_500_watt(self):
        """Die 500 W von „entladen“ gelten wieder: Bei 0 W Entladegrenze sah man das nicht, erst jetzt."""
        for m in (flach(500, LANG), flach(475, LANG), flach(525, LANG), stufen((180, 500), (210, 1500)),
                  stufen((20, 0), (50, 500), (80, 1500))):
            self.aufgewacht(*self.lauf(m))
        self.assertEqual(self.lauf(stufen((10, 0), (30, 500), (60, 1500)))[1]["ergebnis"], "folgt")  # nur der Anlauf

    def test_last_nahe_500_watt_ist_kein_alter_sollwert(self):
        """Der alte Sollwert hielte 500 W auf wenige Watt. Sonst widerlegte eine Pause des Verbrauchers ein gesundes
        Gerät."""
        for w in (350, 474, 526, 649):
            ab, e, geaendert = self.lauf(flach(w, LANG))
            self.assertEqual((e["ergebnis"], e["grund"], geaendert),
                             ("nicht_pruefbar", "entlud_danach_nicht", ["entladen_sperren"]), w)
            self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "A4"), "grenze_wirkt", w)
        self.assertEqual(self.lauf(stufen((30, 600), (60, 1500)))[1]["ergebnis"], "folgt")

    def test_alter_sollwert_in_1034(self):
        """Die Leistung sagt nichts, aber 1034 zeigt wieder die 500 W, die schon weg waren."""
        weg = {"entladen": soll(500.0), "rueckgabe": soll(500.0, None, None), "entladen_sperren": soll(*[None] * 12)}
        self.aufgewacht(*self.lauf(flach(1500, 30), soll(500.0, 500.0, 500.0), sollwerte=weg))
        self.assertEqual(self.lauf(flach(1500, 30), soll(None, None, None), sollwerte=weg)[2], [])

    def test_schritt_5_wusste_es_schon(self):
        """Dann ändert sich an ihm nichts."""
        ab, _e, geaendert = self.lauf(flach(500, LANG), mess={"grenze_nach_halt": flach(0)})
        self.assertEqual(geaendert, ["entladen_sperren"])
        a4 = ab.eintraege["grenze_nach_halt"]
        self.assertEqual((a4["code"], "zuerst" in a4), ("sollwert_wacht_auf", False))

    def test_grenze_wirkte_nicht(self):
        """Widerlegt bleibt die Grenze auch, wenn danach noch der alte Sollwert aufwacht."""
        ab, _e, _g = self.lauf(flach(500, LANG), mess={"grenze_nach_halt": flach(1500)})
        vorher = speichern(protokoll(fahren()))
        self.assertTrue(TE.belegt(vorher, RAHMEN, "entladegrenze"))
        d = TE.uebernehmen(vorher, RAHMEN, T2.ergebnisse(protokoll(ab), dict(VORHER)), JETZT)
        self.assertEqual(TE.befund(d, RAHMEN, "A4"), "sollwert_wacht_auf")
        self.assertFalse(TE.belegt(d, RAHMEN, "entladegrenze"))

    def test_schon_beim_sperren_aufgewacht(self):
        """Dann bleibt es dabei, auch wenn der Akku nach dem Freigeben wieder regelt."""
        ab, e, geaendert = self.lauf(flach(1500, 30), mess={"entladen_sperren": stufen((20, 1500), (S, 500))})
        self.assertEqual((e["ergebnis"], geaendert), ("folgt", ["grenze_nach_halt"]))
        self.assertEqual(ab.eintraege["entladen_sperren"]["ergebnis"], "folgt_nicht")  # mehr als „nicht prüfbar“
        self.assertEqual((ab.eintraege["grenze_nach_halt"]["code"], ab.warten_am_ende_s()), ("sollwert_wacht_auf", LANG))

    def test_ohne_schritt_5(self):
        """Lief „grenze_nach_halt“ nicht, steht der Befund trotzdem fest."""
        ab, _e, geaendert = self.lauf(flach(500, LANG), mess={"sperre_nach_laden": flach(-498, LANG),
                                                              "loslassen": flach(0, LANG)})
        self.assertEqual(geaendert, ["grenze_nach_halt", "entladen_sperren"])
        self.assertEqual(TE.befund(speichern(protokoll(ab)), RAHMEN, "A4"), "sollwert_wacht_auf")

    def test_nur_einmal_nachgetragen(self):
        ab, _e, _g = self.lauf(flach(500, LANG))
        self.assertEqual(ab.nachtrag(), [])


class FremderSollwert(unittest.TestCase):
    """Zeigt 1034 zweimal hintereinander etwas, das 2.0 nicht schrieb, steuert ein anderes Programm mit."""

    def fremd(self, name, werte, davor=()):
        ab = fahren(name, sollwerte=dict(davor))
        self.assertIsNone(ab.schritt(name).ergebnis)
        return ab, ab.fremder_sollwert(name, soll(*werte))

    def test_erkannt(self):
        for name, eigener, davor in (("sperre_nach_laden", -500.0, "netzladen"), ("loslassen", 0.0, "halt"),
                                     ("rueckgabe", 500.0, "entladen")):
            d = {davor: soll(eigener, eigener)}
            for werte in ((eigener, 1500.0, 1500.0), (1500.0, -1500.0), (eigener, eigener, 300.0, 280.0)):
                self.assertEqual(self.fremd(name, werte, d)[1], werte[-1], (name, werte))
            for werte in ((), (1500.0,), (eigener, 1500.0), (1500.0, eigener, 1500.0), (eigener, 1500.0, None, 1500.0),
                          (eigener, 1500.0, 0.0), (0.0, 0.0), (None, None), (eigener, None, 0.0, eigener),
                          (float("nan"), float("nan")), (eigener + 2, eigener - 2)):
                self.assertIsNone(self.fremd(name, werte, d)[1], (name, werte))

    def test_ueber_die_schrittgrenze(self):
        """Auch wenn die erste der beiden Messungen noch zum Schritt davor gehörte."""
        davor = {"halt": soll(0.0), "loslassen": soll(0.0, 0.0, 800.0)}
        self.assertEqual(self.fremd("grenze_nach_halt", (800.0,), davor)[1], 800.0)

    def test_was_der_wechselrichter_aus_dem_eigenen_macht(self):
        """Zeigte 1034 schon beim Schreiben einen gekappten Wert, ist der kein fremder."""
        davor = {"netzladen": soll(-460.0, -460.0)}
        self.assertIsNone(self.fremd("sperre_nach_laden", (-460.0, -460.0), davor)[1])
        self.assertIsNone(self.fremd("sperre_nach_laden", (-500.0, -500.0), davor)[1])

    def test_nicht_wo_er_selbst_schreibt(self):
        """Da steht jede Runde der eigene Wert, vielleicht gekappt; ob er passt, prüft der Ablauf beim Zurücklesen."""
        for name in ("netzladen", "halt", "netzladen_3000", "entladen"):
            self.assertIsNone(self.fremd(name, (-2600.0, -2600.0))[1], name)

    def test_schritt_belegt_dann_nichts(self):
        ab, _f = self.fremd("sperre_nach_laden", ())
        e = ab.auswerten("sperre_nach_laden", flach(0, LANG), sollwerte=soll(-500.0, 1500.0, 1500.0))
        self.assertEqual((e["ergebnis"], e["grund"], e.get("code")), ("nicht_pruefbar", "fremder_sollwert", None))

    def test_ganzer_lauf_belegt_nichts(self):
        """Wer weiß, was das andere Programm in den Schritten davor tat: Gespeichert wird aus diesem Lauf kein Urteil, und
        was schon belegt war, bleibt."""
        for schritt in ("loslassen", "rueckgabe", "freigeben"):
            prot = [*protokoll(fahren(schritt)), abbruch(schritt, "fremder_sollwert")]
            d = speichern(prot)
            self.assertFalse([b for b in TE.BEFEHLE if TE.belegt(d, RAHMEN, b)], schritt)
            self.assertFalse([a for a in ("A1", "A2", "A3", "A4") if TE.befund(d, RAHMEN, a)], schritt)
            self.assertIsNone(TE.rueckfall(d, RAHMEN, "entladen"))
            davor = speichern(protokoll(fahren()))
            danach = TE.uebernehmen(davor, RAHMEN, T2.ergebnisse(prot, dict(VORHER)), JETZT)
            for b in TE.BEFEHLE:
                self.assertEqual(TE.belegt(danach, RAHMEN, b), TE.belegt(davor, RAHMEN, b), (schritt, b))


class ZuWenigMessungen(unittest.TestCase):
    """Gewertet wird erst ab drei Messungen in der gewerteten Zeit: Ein Ausreißer allein belegt nichts."""

    def test_zweite_haelfte(self):
        for name in ("netzladen", "halt", "grenze_nach_halt", "netzladen_1500", "netzladen_3000", "entladen",
                     "entladen_sperren"):
            for n, genug in ((3, True), (2, False), (1, False), (0, False)):
                ab = fahren(name)
                w = GUT[name][-1][1]
                e = ab.auswerten(name, [(t, w if t < S / 2 or t >= S - 10 * n else None) for t, _w in flach(0)])
                if genug:
                    self.assertIn(e["ergebnis"], ("folgt", "gemessen"), (name, n))
                else:
                    self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "zu_wenig_messungen"), (name, n))

    def test_ausreisser_bei_kurzem_schritt(self):
        for name, w in (("entladen_sperren", 0), ("grenze_nach_halt", 480), ("entladen", 500)):
            ab = fahren(name, schritt_s=30.0)
            e = ab.auswerten(name, stufen((20, 1500), (30, w)))
            self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "zu_wenig_messungen"), name)

    def test_die_letzten_50_sekunden(self):
        for name, w, belegt in (("sperre_nach_laden", 0, "sofort_weg"), ("loslassen", 0, "haelt"),
                                ("rueckgabe", 498, "faellt_nicht_zurueck")):
            for n, genug in ((3, True), (2, False)):
                ab = fahren(name)
                e = ab.auswerten(name, [(t, float(w) if t < LANG - 50 or t >= LANG - 10 * n else None)
                                        for t, _w in flach(0, LANG)])
                self.assertEqual(belegt in (e.get("code"), e.get("rueckfall")), genug, (name, n))
                if not genug:
                    self.assertEqual((e["ergebnis"], e["grund"]), ("nicht_pruefbar", "zu_wenig_messungen"), name)


class Speicher(unittest.TestCase):
    """Vom Protokoll bis zum Speicher."""

    def test_alles_folgt(self):
        ab = fahren()
        d = speichern(protokoll(ab))
        self.assertEqual({b for b in TE.BEFEHLE if TE.belegt(d, RAHMEN, b)},
                         {"netzladen", "entladen", "entladegrenze", "entladen_sperren"})
        self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), 3000)
        self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "entladen"), 500)
        self.assertEqual(TE.rueckfall(d, RAHMEN, "entladen"), 190)
        self.assertIsNone(TE.rueckfall_urteil(d, RAHMEN, "netzladen"))
        self.assertEqual([TE.befund(d, RAHMEN, a) for a in ("A1", "A2", "A3", "A4")],
                         ["sofort_weg", "steht", "regelt_selbst", "grenze_wirkt"])
        self.assertEqual(TE.offen(d, RAHMEN), (5000.0, 6000.0))
        e = d["kostal"]["befehle"]["netzladen"]
        self.assertEqual([(w, e[w]["gemessen_w"], e[w]["teil"]) for w in ("500", "1500", "3000")],
                         [("500", -498, 2), ("1500", -1495, 2), ("3000", -2990, 2)])

    def test_hoechste_leistung(self):
        for mess, erwartet in (({"netzladen_3000": flach(0)}, 1500), ({"netzladen_3000": flach(-1500)}, 1500),
                               ({"netzladen_1500": flach(-800)}, 500), ({"netzladen_1500": flach(0)}, None),
                               ({"loslassen": flach(0, LANG)}, 500),
                               ({"netzladen": flach(0)}, None)):
            d = speichern(protokoll(fahren(mess=mess)))
            self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), erwartet, list(mess))
        self.assertEqual(TE.hoechste_leistung(speichern(protokoll(fahren(hoch=False))), RAHMEN, "netzladen"), 500)

    def test_nur_die_vereinbarten_felder(self):
        """``ergebnisse`` liest nur, was im Protokoll steht: auch nach dem Weg durch JSON, ohne alles Übrige."""
        for mess in ({}, {"netzladen": flach(0)}, {"loslassen": flach(0, LANG)}, {"freigeben": flach(0, LANG)}):
            p = protokoll(fahren(mess=mess))
            knapp = json.loads(json.dumps([{k: e[k] for k in FELDER if k in e} for e in p]))
            self.assertEqual(speichern(knapp), speichern(p))

    def test_leer(self):
        for prot in ([], [abbruch("vorlauf", "last_klein")], [abbruch("vorlauf", "knopf")]):
            lauf = T2.ergebnisse(prot, dict(VORHER))
            self.assertEqual((lauf.teil, len(lauf.ergebnisse), len(lauf.rueckfaelle), len(lauf.befunde), lauf.offen),
                             (2, 0, 0, 0, None))

    def test_offen_nur_wenn_fertig(self):
        self.assertIsNone(TE.offen(speichern(protokoll(fahren("freigeben"))), RAHMEN))
        ab = fahren(mess={"rueckgabe": flach(498, LANG)})  # Schritte 10 und 11 schreiben nichts: trotzdem fertig
        self.assertEqual(TE.offen(speichern(protokoll(ab)), RAHMEN), (5000.0, 6000.0))
        self.assertIsNone(TE.offen(speichern([*protokoll(ab), abbruch("freigeben", "knopf")]), RAHMEN))


class Abbruch(unittest.TestCase):
    MIT_BEFEHL = {"netzladen": ("netzladen", 500), "netzladen_1500": ("netzladen", 1500),
                  "netzladen_3000": ("netzladen", 3000), "entladen": ("entladen", 500),
                  "entladen_sperren": ("entladen_sperren", 0)}

    def lauf(self, schritt, grund, ausnahme=None):
        return speichern([*protokoll(fahren(schritt)), abbruch(schritt, grund, ausnahme)])

    def test_nichts_neu_belegt(self):
        """In jedem Schritt: Belegt ist danach höchstens, was es ohne den Abbruch schon war, und „offen“ fehlt. (Ein
        abgelehntes 1040 = 500 steht in ``test_entladegrenze``.)"""
        for schritt in T2.SCHRITTE:
            davor = speichern(protokoll(fahren(schritt)))
            for grund, code in (("knopf", None), ("schreiben_abgelehnt", 4), ("schreiben_abgelehnt", 6),
                                ("lesefehler", None)):
                d = self.lauf(schritt, grund, code)
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertIsNone(TE.offen(d, RAHMEN))
                    for b in TE.BEFEHLE:
                        self.assertLessEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                        if code != 4 and schritt != "freigeben":  # sagt nichts über den Kostal, nimmt also auch nichts weg
                            self.assertEqual(TE.belegt(d, RAHMEN, b), TE.belegt(davor, RAHMEN, b), b)
                            self.assertEqual(TE.hoechste_leistung(d, RAHMEN, b), TE.hoechste_leistung(davor, RAHMEN, b))
                    for a in ("A1", "A2", "A3", *(["A4"] if (schritt, code) != ("grenze_nach_halt", 4) else [])):
                        self.assertEqual(TE.befund(d, RAHMEN, a), TE.befund(davor, RAHMEN, a))
                    self.assertEqual(TE.rueckfall(d, RAHMEN, "entladen"), TE.rueckfall(davor, RAHMEN, "entladen"))

    def test_sperre_zaehlt_erst_mit_gegenprobe(self):
        """„Entladen sperren“ folgte, dann brach der Lauf vor dem Urteil von „freigeben“ ab: nicht belegt. Danach schon."""
        for grund, code in (("knopf", None), ("schreiben_abgelehnt", 4)):
            prot = [*protokoll(fahren("freigeben")), abbruch("freigeben", grund, code)]
            sperre = [e for e in T2.ergebnisse(prot, VORHER).ergebnisse if e.befehl == "entladen_sperren"]
            self.assertEqual([(e.urteil, e.grund) for e in sperre], [("nicht_pruefbar", "nicht_gegengeprueft")])
            self.assertFalse(TE.belegt(speichern(prot), RAHMEN, "entladen_sperren"))
        ganz = [*protokoll(fahren()), abbruch("freigeben", "knopf")]  # erst nach dem Urteil
        self.assertTrue(TE.belegt(speichern(ganz), RAHMEN, "entladen_sperren"))

    def test_entladegrenze(self):
        """Lehnt der Kostal sie in Schritt 5 ab, ist sie widerlegt; ein Abbruch aus anderem Grund sagt nichts."""
        for grund, code, erwartet in (("schreiben_abgelehnt", 2, "folgt_nicht"), ("knopf", None, "nicht_pruefbar")):
            prot = [*protokoll(fahren("grenze_nach_halt")), abbruch("grenze_nach_halt", grund, code)]
            grenze = [e for e in T2.ergebnisse(prot, VORHER).ergebnisse if e.befehl == "entladegrenze"]
            self.assertEqual([(e.urteil, e.grund) for e in grenze], [(erwartet, grund)])

    def test_abgelehnte_grenze_nimmt_den_alten_befund_weg(self):
        """Ein früherer Lauf maß „die Grenze wirkt“. Nimmt der Kostal 1040 = 500 jetzt nicht mehr an, gilt das nicht mehr;
        „beschäftigt“ (6) oder der Knopf sagen darüber nichts."""
        frueher = speichern(protokoll(fahren()))
        self.assertEqual(TE.befund(frueher, RAHMEN, "A4"), "grenze_wirkt")
        for grund, code, erwartet in (("schreiben_abgelehnt", 2, "nichts_wirkt"), ("schreiben_abgelehnt", 4, "nichts_wirkt"),
                                      ("schreiben_abgelehnt", 6, "grenze_wirkt"), ("knopf", None, "grenze_wirkt"),
                                      ("lesefehler", 2, "grenze_wirkt")):
            prot = [*protokoll(fahren("grenze_nach_halt")), abbruch("grenze_nach_halt", grund, code)]
            d = TE.uebernehmen(frueher, RAHMEN, T2.ergebnisse(prot, dict(VORHER)), JETZT)
            self.assertEqual(TE.befund(d, RAHMEN, "A4"), erwartet, (grund, code))
        prot = [*protokoll(fahren("entladen_sperren")), abbruch("entladen_sperren", "schreiben_abgelehnt", 2)]
        self.assertEqual(TE.befund(speichern(prot), RAHMEN, "A4"), "grenze_wirkt")  # anderer Schritt

    def test_laufender_befehl(self):
        for schritt, (befehl, watt) in self.MIT_BEFEHL.items():
            for grund, code, folgt_nicht in (
                    ("schreiben_abgelehnt", 2, True), ("schreiben_abgelehnt", 4, True), ("schreiben_abgelehnt", 5, False),
                    ("schreiben_abgelehnt", 6, False), ("zurueckgelesen", None, True), ("leistung_zu_hoch", None, True),
                    ("knopf", None, False), ("neuladen", None, False), ("ladestand_abbruch", None, False)):
                if schritt == "entladen_sperren" and grund in ("zurueckgelesen", "leistung_zu_hoch"):
                    continue  # gibt es nur beim Sollwert
                urteil = gespeichert(self.lauf(schritt, grund, code), befehl, watt)
                with self.subTest(schritt, grund=grund, code=code):
                    self.assertIn(urteil, ("folgt_nicht",) if folgt_nicht else ("nicht_pruefbar", None))

    def test_hoechste_leistung(self):
        for schritt, erwartet in (("netzladen", None), ("netzladen_1500", None), ("netzladen_3000", 1500),
                                  ("entladen", 3000)):
            d = self.lauf(schritt, "leistung_zu_hoch")
            self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), erwartet, schritt)

    def test_eigener_eintrag_zaehlt(self):
        """Der Abbruch kam erst nach dem Urteil: Es bleibt."""
        d = speichern([*protokoll(fahren("sperre_nach_laden")), abbruch("netzladen", "schreiben_abgelehnt", 4)])
        self.assertTrue(TE.belegt(d, RAHMEN, "netzladen"))


class JederLauf(unittest.TestCase):
    """Zufällige Läufe (fester Startwert): Was auch gemessen wird, geschrieben wird nur Erlaubtes, und der Speicher sagt nie
    mehr als das Protokoll."""

    WERTE = (-3700, -3000, -1500, -800, -500, -250, -100, -50, 0, 50, 100, 250, 350, 498, 580, 650, 800, 1500, 3000)
    SOLLWERTE = (None, None, 0.0, -500.0, 500.0, 500.0, 1500.0)

    def messungen(self, rng, dauer):
        w = rng.choice(self.WERTE)
        if rng.random() < 0.4:
            return stufen((rng.randrange(0, int(dauer), 10), w), (dauer, rng.choice(self.WERTE)))
        return flach(w, dauer)

    def einer(self, rng):
        vorher = {**VORHER, "lade_max_w": rng.choice((500.0, 1499.0, 1500.0, 2999.0, 3000.0, 6848.57)),
                  "entlade_max_w": rng.choice((500.0, 6848.57))}
        ab = neu(hoch=rng.random() < 0.8, vorher=vorher, vorlauf=float(rng.choice((800, 1500, 4000))))
        letztes = None
        for name in T2.SCHRITTE:
            gut = rng.random() < 0.7  # sonst käme kaum ein Lauf bis zu den späten Schritten
            lang = name in ("sperre_nach_laden", "loslassen", "rueckgabe", "freigeben")
            m = GUT[name] if gut else self.messungen(rng, LANG if lang else S)
            seltsam = soll(*[] if rng.random() < 0.9 else [rng.choice(self.SOLLWERTE) for _ in m])
            if ab.schritt(name).ergebnis is None and ab.fremder_sollwert(name, seltsam) is not None:
                return ab, vorher, abbruch(name, "fremder_sollwert")
            s, e = einer(ab, name, m, seltsam)
            if e["grund"] is not None:
                self.assertIn(e["grund"], GRUENDE)  # jeder davon hat einen Satz: ``test_jeder_grund_sagt_…``
            self.schreiben_pruefen(name, s, vorher)
            letztes = (name, s) if s.schreiben else letztes
        self.assertIn(letztes[0], ("freigeben", "entladen"))
        if letztes[0] == "entladen":  # danach ist die Wartezeit ganz abgelaufen
            self.assertIn("rueckgabe", ab.eintraege)
        else:
            self.assertEqual(letztes[1].schreiben, {1038: vorher["lade_max_w"], 1040: vorher["entlade_max_w"]})
        return ab, vorher, None

    def schreiben_pruefen(self, name, s, vorher):
        self.assertLessEqual(set(s.schreiben), {1034, 1038, 1040})
        self.assertLessEqual(s.schreiben.get(1034, 0.0), 500.0)
        for r, w in s.schreiben.items():
            KS.pruefen(r, w, 3000.0)
        if name in OHNE_SOLLWERT:
            self.assertNotIn(1034, s.schreiben)
        if s.ergebnis is not None or name in ("loslassen", "rueckgabe"):
            self.assertEqual(s.schreiben, {})
        else:
            self.assertEqual(s.schreiben[1038], vorher["lade_max_w"])
            self.assertIn(1040, s.schreiben)
        self.assertGreaterEqual(s.schreiben.get(1034, 0.0), -vorher["lade_max_w"])

    def test_zufall(self):
        rng, fremde = random.Random(20261223), 0
        for i in range(400):
            ab, vorher, fremd = self.einer(rng)
            e = json.loads(json.dumps(ab.eintraege))
            d = speichern(protokoll(ab) + ([fremd] if fremd else []), vorher)
            fremde += fremd is not None
            with self.subTest(i):
                if fremd:
                    self.assertFalse([b for b in TE.BEFEHLE if TE.belegt(d, RAHMEN, b)])
                    self.assertFalse([a for a in ("A1", "A2", "A3", "A4") if TE.befund(d, RAHMEN, a)])
                    self.assertIsNone(TE.offen(d, RAHMEN))
                    continue
                hoechste, offen_nach_oben = None, True
                for name, watt in (("netzladen", 500), ("netzladen_1500", 1500), ("netzladen_3000", 3000)):
                    offen_nach_oben = offen_nach_oben and e[name]["ergebnis"] != "folgt_nicht"
                    if offen_nach_oben and e[name]["ergebnis"] == "folgt":
                        hoechste = watt
                self.assertEqual(TE.hoechste_leistung(d, RAHMEN, "netzladen"), hoechste)
                self.assertIs(TE.belegt(d, RAHMEN, "entladen"), e["entladen"]["ergebnis"] == "folgt")
                self.assertIs(TE.belegt(d, RAHMEN, "entladen_sperren"), e["entladen_sperren"]["ergebnis"] == "folgt")
                self.assertIs(TE.belegt(d, RAHMEN, "entladegrenze"), e["grenze_nach_halt"].get("code") == "grenze_wirkt")
                for b in ("laden_sperren", "ladegrenze", "frei_laden", "frei_entladen"):
                    self.assertIsNone(gespeichert(d, b))
                for a, name in (("A1", "sperre_nach_laden"), ("A2", "halt"), ("A3", "loslassen"),
                                ("A4", "grenze_nach_halt")):
                    code = e[name].get("code") if e[name]["ergebnis"] == "gemessen" else None
                    self.assertEqual(TE.befund(d, RAHMEN, a), code)
                self.assertEqual(TE.offen(d, RAHMEN), (vorher["lade_max_w"], vorher["entlade_max_w"]))
        self.assertIn(fremde, range(20, 200))  # beides kam oft genug vor


if __name__ == "__main__":
    unittest.main()
