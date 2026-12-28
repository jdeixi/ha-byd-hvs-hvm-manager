"""„Rückstand je Modul“ (modul_soc, aus 1.x Begleit-Integration 1.3.0/1.3.1, B-096/B-097) über einen erfundenen
Recorder in SQLite (dev/modul_soc_stand.py: lernen, Pause, 7,5 Ah laden, Ruhe). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Erwartet: Widerstand gelernt (Modul 3 rund 1 mΩ höher), Rückstand 0 / +0,5 / −0,3 Ah, „gemessen“, danach „gerechnet“
und nach 42 Tagen ohne Zahl; ein zweiter Lauf zählt nichts doppelt; ein fremder Speicherstand wird verworfen;
``info`` nennt Türme und Gründe ohne Ergebnis (nicht im Stand); bis 80 s üblichem Abstand lernt der
Sensor (B-135), seltener nie – dann nennt das Ergebnis den Abstand (B-134).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import os
from pathlib import Path
import random
from statistics import median
import sys
import threading
import unittest

_REPO = Path(__file__).resolve().parents[1]
_KOMPONENTE = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "byd_hvs_manager")
_spec = importlib.util.spec_from_file_location("modul_soc_stand", _REPO / "dev" / "modul_soc_stand.py")
D = importlib.util.module_from_spec(_spec)
sys.modules["modul_soc_stand"] = D
_spec.loader.exec_module(D)
M = D.kern(_KOMPONENTE)

JETZT = 1_797_000_000.0  # fester Zeitpunkt: gleiche Rechnung bei jedem Lauf
TAG = 86400


class LaufTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.z = M.lauf(D.recorder(JETZT), "byd", None, JETZT)

    def turm(self, z=None):
        return (z or self.z)["towers"]["1"]

    def test_turm_und_widerstand(self):
        tz = self.turm()
        self.assertEqual(tz["layout"], [D.ZELLEN] * D.MODULE)
        self.assertGreaterEqual(tz["lern"]["n"], M.R_MIN)
        r = M.widerstand(tz)
        self.assertIsNotNone(r)
        je_modul = [sum(r[m * D.ZELLEN:(m + 1) * D.ZELLEN]) / D.ZELLEN for m in range(D.MODULE)]
        for ist, soll in zip(je_modul, D.R_MODUL):
            self.assertAlmostEqual(ist, soll, delta=0.1)

    def test_rueckstand_gemessen(self):
        e = M.ergebnis(self.z, JETZT)
        t = e["tuerme"][0]
        self.assertEqual((t["turm"], t["ah_zelle"], t["r_bereit"], t["grund"]), (1, 25.0, True, None))
        self.assertEqual([m["status"] for m in t["module"]], ["gemessen"] * D.MODULE)
        for m, soll in zip(t["module"], D.ERWARTET_AH):
            self.assertAlmostEqual(m["ah"], soll, delta=0.02)
            self.assertAlmostEqual(m["messwert"], soll, delta=0.02)
            self.assertAlmostEqual(m["spanne"], M.SPANNE_START, delta=0.01)
        self.assertEqual(t["letzte_messung"]["strom"], D.STROM_A)
        self.assertEqual(t["letzte_messung"]["zellen"], D.MODULE * D.ZELLEN)
        self.assertEqual(len(self.turm()["messungen"]), 1)

    def test_ohne_ir_berichtigung_waere_modul_3_falsch(self):
        """Gegenprobe: Der Widerstand von Modul 3 ist doppelt so hoch – ohne Berichtigung käme es 0,6 Ah zu früh."""
        polls, _ = M.abfragen(M.lesen(D.recorder(JETZT), "byd", 1, [f"sensor.byd_tower_1_module_{m}" for m in (1, 2, 3)],
                                      JETZT - TAG, JETZT, "sensor.byd_tower_1_current"), JETZT - TAG, JETZT)
        laden = [p for p in polls if p["i"] < -1 and p["c"][0] > D.U_LERNEN + 5]
        res, why = M.messung(laden, [0.0] * (D.MODULE * D.ZELLEN), [D.ZELLEN] * D.MODULE)
        self.assertIsNone(why)
        self.assertAlmostEqual(res["ah"][2] - D.ERWARTET_AH[2], -0.6, delta=0.05)

    def test_zweiter_lauf_zaehlt_nichts_doppelt(self):
        z2 = M.lauf(D.recorder(JETZT), "byd", copy.deepcopy(self.z), JETZT + 3600)
        tz, tz2 = self.turm(), self.turm(z2)
        self.assertEqual(len(tz2["messungen"]), 1)
        self.assertAlmostEqual(tz2["lern"]["n"], tz["lern"]["n"], delta=0.01)
        self.assertEqual([m["ah"] for m in tz2["mods"]], [m["ah"] for m in tz["mods"]])

    def test_status_ueber_die_zeit(self):
        def status(dt):
            return [m["status"] for m in M.ergebnis(self.z, JETZT + dt)["tuerme"][0]["module"]]

        self.assertEqual(status(2 * TAG), ["gerechnet"] * D.MODULE)
        spaeter = M.ergebnis(self.z, JETZT + 2 * TAG)["tuerme"][0]["module"][1]
        self.assertAlmostEqual(spaeter["spanne"], M.SPANNE_START + 2 * M.SPANNE_TAG, delta=0.01)  # Spanne wächst
        alt = M.ergebnis(self.z, JETZT + (M.ZU_ALT_TAGE + 1) * TAG)["tuerme"][0]["module"]
        self.assertEqual([m["status"] for m in alt], ["zu_alt"] * D.MODULE)
        self.assertEqual([m["ah"] for m in alt], [None] * D.MODULE)

    def test_speicher_rundreise(self):
        """So wie HA ihn speichert (JSON) – danach gültig und dasselbe Ergebnis."""
        z = json.loads(json.dumps(self.z))
        self.assertTrue(M.gueltig(z))
        self.assertEqual(M.ergebnis(z, JETZT), M.ergebnis(self.z, JETZT))


def json_rund(z):
    """So wie HA den Stand speichert und wieder liest."""
    return json.loads(json.dumps(z))


class RandTest(unittest.TestCase):
    def test_leerer_recorder(self):
        z = M.lauf(D.recorder(JETZT - 30 * TAG), "anderer", None, JETZT)  # kein Turm mit diesem Präfix
        self.assertEqual(z, M.neu())
        self.assertIsNone(M.ergebnis(z, JETZT))
        self.assertIsNone(M.ergebnis(None, JETZT))

    def test_abbruch_vor_dem_lauf(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(M.lauf(D.recorder(JETZT), "byd", None, JETZT, stop), M.neu())

    def test_fremder_stand_wird_verworfen(self):
        gut = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        self.assertTrue(M.gueltig(gut))
        for kaputt in ({"v": M.VERSION + 1, "towers": {}}, {"v": M.VERSION, "towers": {"x": {}}},
                       {"v": M.VERSION, "towers": {"1": {**gut["towers"]["1"], "layout": []}}}, [], "x"):
            self.assertFalse(M.gueltig(kaputt), kaputt)
            self.assertIsNone(M.ergebnis(kaputt, JETZT))
        # ein kaputter Stand stört den Lauf nicht: neu angefangen, gleiches Ergebnis wie ohne Stand
        z = M.lauf(D.recorder(JETZT), "byd", {"v": M.VERSION + 1, "towers": {"1": None}}, JETZT)
        self.assertEqual(M.ergebnis(z, JETZT), M.ergebnis(gut, JETZT))


class InfoTest(unittest.TestCase):
    """B-097 (aus 1.x 1.3.1): ``lauf(info=…)`` nennt die gefundenen Türme und je Turm ohne Ergebnis den Grund – damit die
    Karte „kein Ergebnis“ begründen kann. Nur Laufzeit: nichts davon landet im gespeicherten Stand."""

    def test_voll(self):
        info = {"alt": 1}  # wird geleert
        z = M.lauf(D.recorder(JETZT), "byd", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [1], "ohne": {}})
        self.assertEqual(set(z), {"v", "towers"})

    def test_kein_turm(self):
        info = {}
        M.lauf(D.recorder(JETZT), "anderer", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [], "ohne": {}})

    def test_modul_ohne_zellwerte(self):
        con = D.recorder(JETZT)
        con.execute("UPDATE states SET attributes_id = NULL WHERE metadata_id = "
                    "(SELECT metadata_id FROM states_meta WHERE entity_id = 'sensor.byd_tower_1_module_3')")
        info = {}
        z = M.lauf(con, "byd", None, JETZT, None, info)
        self.assertEqual(info, {"tuerme": [1], "ohne": {"1": "keine_zellen"}})
        self.assertEqual(z, M.neu())  # Turm übersprungen, nichts gespeichert

    def test_ohne_info_gleich(self):
        ohne = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        self.assertEqual(ohne, M.lauf(D.recorder(JETZT), "byd", None, JETZT, None, {}))


def _polls(n, takt=20.0, strom=3.0, luecke_nach=None):
    return [{"t": 1000.0 + takt * k + (900 if luecke_nach is not None and k > luecke_nach else 0), "c": [3300.0] * 64, "f": True,
             "i": strom, "soc": 50.0, "bal": None} for k in range(n)]


class AbstandTest(unittest.TestCase):
    """B-134/B-135 (aus 1.x 1.4.1 und 1.5.0): Bis 80 s üblichem Abstand lernt der Sensor, seltener nie – dann nennt das
    Ergebnis den Abstand, damit die Karte den Grund sagen kann."""

    def turm(self, takt, seit=None, n=0):
        """n Abfragen beim Lernen (0 = 20 Minuten lang)."""
        z = M.lauf(D.recorder(JETZT, takt=takt, lernen_s=n * takt or D.LERNEN_S), "byd", None, JETZT)
        return z, M.ergebnis(z, JETZT, seit)["tuerme"][0]

    def test_bis_25_s_wie_bisher(self):
        for takt in (10, 20, 24):
            _, t = self.turm(takt)
            self.assertEqual(t["abstand"], takt)
            self.assertGreater(t["spruenge"], 0, takt)

    def test_30_bis_75_s_lernt_und_misst(self):
        for takt in (30, 45, 60, 75):
            z, t = self.turm(takt, n=130)
            self.assertEqual((t["abstand"], t["r_bereit"], {m["status"] for m in t["module"]}), (takt, True, {"gemessen"}), takt)
            r = M.widerstand(z["towers"]["1"])  # das Nachgeben ist herausgerechnet
            for m, soll in enumerate(D.R_MODUL):
                self.assertAlmostEqual(median(r[m * D.ZELLEN:(m + 1) * D.ZELLEN]), soll, delta=0.1, msg=takt)
            for m, soll in zip(t["module"], D.ERWARTET_AH):
                self.assertAlmostEqual(m["ah"], soll, delta=0.1, msg=takt)

    def test_ueber_80_s_nie_mit_abstand(self):
        for takt in (90, 120):
            z, t = self.turm(takt, n=130)
            self.assertEqual((t["abstand"], t["spruenge"], t["r_bereit"]), (takt, 0, False))
            self.assertEqual({m["status"] for m in t["module"]}, {"lernt"})
            self.assertTrue(M.gueltig(json.loads(json.dumps(z))))

    def test_stand_von_1_4_x_holt_einmal_nach(self):
        con = D.recorder(JETZT, takt=60, lernen_s=130 * 60)
        frisch = M.lauf(con, "byd", None, JETZT)
        alt = copy.deepcopy(frisch)  # so sah er unter 1.4.1 aus: gelesen, aber wegen des Abstands nichts gelernt und gemessen
        tz = alt["towers"]["1"]
        tz["lern"].update(num=[0.0] * len(tz["lern"]["num"]), den=0.0, n=0.0, t=None)
        tz["messungen"] = []
        for m in tz["mods"]:
            m.update(ah=None, gemessen=None, messwert=None)
        neu = copy.deepcopy(alt)
        del tz["lern"]["lang"]
        self.assertEqual(M.lauf(con, "byd", alt, JETZT), frisch)
        z = M.lauf(con, "byd", neu, JETZT)  # mit dem Merker nie wieder von vorn
        self.assertEqual((z["towers"]["1"]["lern"]["n"], z["towers"]["1"]["messungen"]), (0.0, []))

    def test_halb_gelernt_faengt_nicht_neu_an(self):
        con = D.recorder(JETZT)
        z = M.lauf(con, "byd", None, JETZT)
        del z["towers"]["1"]["lern"]["lang"]
        z["towers"]["1"]["lern"]["n"], z["towers"]["1"]["messungen"] = 60.0, []
        z2 = M.lauf(con, "byd", z, JETZT + 60)
        self.assertAlmostEqual(z2["towers"]["1"]["lern"]["n"], 60.0, delta=0.5)
        self.assertTrue(z2["towers"]["1"]["lern"]["lang"])

    def test_intervall_wechselt(self):
        def spruenge(dts):
            t, polls = 1000.0, []
            for k, dt in enumerate(dts):
                t += dt
                i = 3.0 if k % 2 else 6.0
                polls.append({"t": t, "c": [3300.0 - 2.5 * i] * 64, "f": True, "i": i, "soc": 50.0, "bal": None})
            tz = M.neuer_turm([32] * 2)
            M.lernen(tz, polls)
            return tz["lern"]["n"]
        self.assertAlmostEqual(spruenge([20] * 30 + [60] + [20] * 5), 34, delta=0.1)  # eine Lücke zählt nicht
        self.assertTrue(45 <= spruenge([20] * 30 + [60] * 30) <= 50)  # 20 → 60 s: nach etwa zehn Abfragen geht es weiter
        self.assertEqual(spruenge([120] * 60), 0)

    def test_geaendertes_intervall_verwirft_alte_abstaende(self):
        z, _ = self.turm(120)
        self.assertIsNone(M.ergebnis(z, JETZT, JETZT - 1)["tuerme"][0]["abstand"])
        self.assertEqual(M.ergebnis(z, JETZT, JETZT - TAG)["tuerme"][0]["abstand"], 120)

    def test_speicher_von_vor_1_4_1(self):
        z = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        n = z["towers"]["1"]["lern"]["n"]
        del z["towers"]["1"]["lern"]["abst"], z["towers"]["1"]["lern"]["lang"]
        self.assertTrue(M.gueltig(z))
        self.assertIsNone(M.ergebnis(z, JETZT)["tuerme"][0]["abstand"])
        z2 = M.lauf(D.recorder(JETZT), "byd", z, JETZT + 3600)  # Gelerntes bleibt, der Lauf fängt nicht neu an
        self.assertGreater(z2["towers"]["1"]["lern"]["n"], n * 0.99)
        self.assertEqual(len(z2["towers"]["1"]["messungen"]), 1)

    def test_kaputter_abstand_stoert_nicht(self):
        z, _ = self.turm(30)
        for x in ("kaputt", [1, 2], [[1]], None, [["a", "b"]] * 9):
            k = copy.deepcopy(z)
            k["towers"]["1"]["lern"]["abst"] = x
            self.assertIsNone(M.ergebnis(k, JETZT)["tuerme"][0]["abstand"], x)
            self.assertIsNotNone(M.lauf(D.recorder(JETZT, takt=30), "byd", k, JETZT + 60))

    def test_ruhe_luecke_und_zu_wenig(self):
        def abstand(polls):
            tz = M.neuer_turm([32] * 2)
            M.lernen(tz, polls)
            return M.abstand(tz)
        self.assertIsNone(abstand(_polls(50, 300.0, 0.2)))  # ohne Strom schreibt der Recorder seltener – zählt nicht
        self.assertEqual(abstand(_polls(30, luecke_nach=12)), 20)  # ein Neustart dazwischen ändert nichts
        self.assertIsNone(abstand(_polls(5)))
        self.assertEqual(abstand(_polls(6)), 20)


def _bits(an, per=32):
    """Ausgleichs-Marken eines Turms (hex), Modul m ganz an oder aus."""
    bits = [b for m in an for b in ([1] * per if m else [0] * per)]
    return "".join("%04x" % sum(bits[w * 16 + b] << b for b in range(16)) for w in range(len(bits) // 16))


def _verlauf(seed, verlust, k, tage, bal, per=32, f=1.0, marken=True):
    """Erfundener Turm: jedes Modul verliert verlust[m] × f Ah am Tag, der Ausgleich zieht in Wahrheit k × 66 mA; alle 1,5 bis
    4,5 Tage eine Messung. Fährt _ausgleich und _uebernehmen so, wie messen() es tut."""
    n = len(verlust)
    rng, tz, ah, dt = random.Random(seed), M.neuer_turm([per] * n), [0.0] * n, 600.0
    t, naechste, prev = 0.0, rng.uniform(1.5, 4.5) * TAG, None
    while t < tage * TAG:
        an = bal(t / TAG)
        p = {"t": t, "bal": _bits(an, per) if marken else None}
        if prev is not None:
            M._ausgleich(tz, prev, p)
        prev = p
        for m in range(n):
            ah[m] += f * verlust[m] * dt / TAG + (k * M.AUSGLEICH_MA / 1000 * dt / 3600 if an[m] else 0)
            ah[m] += f * rng.gauss(0, 0.015) * math.sqrt(dt / TAG)
        if t >= naechste:
            x = [v + f * rng.gauss(0, 0.1) for v in ah]
            M._uebernehmen(tz, {"t": t, "ah": [v - median(x) for v in x], "strom": 4.6, "zellen": n * per})
            naechste = t + rng.uniform(1.5, 4.5) * TAG
        t += dt
    return tz


def _wechselnd(tag):
    """Module 3–5 gleichen täglich 2,5 h aus, ab Tag 20 nur 1 h; Modul 2 ein Fünftel davon."""
    h, n = (tag % 1) * 24, 2.5 if tag < 20 else 1.0
    return [0, h < n * 0.2, h < n, h < n, h < n]


def _versetzt(tag):
    """Jedes Modul gleicht zu einer anderen Zeit aus, nie zwei zugleich."""
    h, n = (tag % 1) * 24, 0.5 if int(tag) // 12 % 2 else 5
    return [0, h < n, 6 <= h < 6 + n, 12 <= h < 12 + n, 18 <= h < 18 + n]


def _status(tz):
    return tz["verlust"]["erg"]["status"]


class VerlustTest(unittest.TestCase):
    """Dauerverlust je Modul (aus 1.x 1.4.0): aus den Messungen gelernt, zwischen zwei Messungen eingerechnet."""

    def test_zu_wenig_messungen_rechnen_wie_bisher(self):
        tz = _verlauf(1, [0.05, 0, 0, 0, 0], 0.9, 12, _wechselnd)
        self.assertEqual(_status(tz), ["lernt"] * 5)
        self.assertEqual(M._verlust_anwenden(tz), ([0.0] * 5, 1.0))

    def test_verlust_gelernt(self):
        tz = _verlauf(1, [0.05, 0, 0, 0, 0], 0.9, 60, _wechselnd)
        e = tz["verlust"]["erg"]
        self.assertEqual(e["status"][0], "gelernt")
        self.assertAlmostEqual(e["r"][0], 0.05, delta=0.015)
        self.assertNotIn("gelernt", e["status"][1:])
        r, k = M._verlust_anwenden(tz)
        self.assertEqual(r[1:], [0.0] * 4)
        self.assertAlmostEqual(k, 0.9, delta=0.2)

    def test_ohne_verlust_nichts_behauptet(self):
        """Ausgleichsstrom 58 statt 66 mA sähe ohne gemeinsames k wie ein Verlust aus."""
        for seed in range(100, 110):
            self.assertNotIn("gelernt", _status(_verlauf(seed, [0.0] * 5, 58 / 66, 63, _wechselnd)), seed)

    def test_ausgleich_zu_verschiedenen_zeiten(self):
        """Der Median wechselt das Modul – verlust_fit rechnet darum nur mit Unterschieden, _bezug bezieht den Stand neu."""
        tz = _verlauf(9, [0.05, 0, 0, 0, 0], 0.9, 90, _versetzt)
        e = tz["verlust"]["erg"]
        self.assertEqual(e["status"][0], "gelernt")
        self.assertAlmostEqual(e["r"][0], 0.05, delta=0.02)
        self.assertNotIn("gelernt", e["status"][1:])
        M._bezug(tz)
        self.assertAlmostEqual(median(m["ah"] for m in tz["mods"]), 0.0, delta=1e-9)
        versatz = [{**p, "b": [b + 0.3 * math.sin(i) for b in p["b"]], "y": [y - 0.2 * math.cos(i) for y in p["y"]]}
                   for i, p in enumerate(tz["verlust"]["punkte"])]
        a, b = M.verlust_fit(tz["verlust"]["punkte"], 5), M.verlust_fit(versatz, 5)
        for x, y in zip([*a["r"], a["k"]], [*b["r"], b["k"]]):
            self.assertAlmostEqual(x, y, delta=1e-6)

    def test_unplausibler_ausgleichsstrom_behauptet_nichts(self):
        """Zieht der Ausgleich scheinbar das Doppelte (k über VERLUST_K_MAX), passt die Rechnung nicht: bleibt „lernt“."""
        tz = _verlauf(2, [0.05, 0, 0, 0, 0], 2.2, 90, _versetzt)
        e = tz["verlust"]["erg"]
        self.assertGreater(e["k"], M.VERLUST_K_MAX)
        self.assertGreaterEqual(e["n"], M.VERLUST_N)
        self.assertGreaterEqual(e["tage"], M.VERLUST_TAGE)
        self.assertEqual(e["status"], ["lernt"] * 5)
        self.assertEqual(M._verlust_anwenden(tz), ([0.0] * 5, 1.0))

    def test_ohne_marken_lernt_nie(self):
        tz = _verlauf(3, [0.05, 0, 0, 0, 0], 1.0, 60, _wechselnd, marken=False)
        self.assertNotIn("gelernt", (tz["verlust"]["erg"] or {"status": []})["status"])

    def test_hvm_im_massstab_der_zelle(self):
        tz = _verlauf(5, [0.05, 0, 0], 1.0, 60, lambda tag: [(tag % 1) * 24 < 3] * 3, per=16, f=54 / 25)
        self.assertEqual(_status(tz)[0], "gelernt")
        self.assertAlmostEqual(tz["verlust"]["erg"]["r"][0], 0.108, delta=0.04)
        t = M.ergebnis({"v": M.VERSION, "towers": {"1": tz}}, tz["verlust"]["t"])["tuerme"][0]
        self.assertEqual(t["verlust_grenze"], 0.065)

    def test_ergebnis_felder(self):
        tz = _verlauf(1, [0.05, 0, 0, 0, 0], 0.9, 60, _wechselnd)
        t = M.ergebnis({"v": M.VERSION, "towers": {"1": tz}}, tz["verlust"]["t"])["tuerme"][0]
        self.assertEqual(t["module"][0]["verlust_status"], "gelernt")
        self.assertGreater(t["module"][0]["verlust"], 0)
        for m in t["module"]:
            self.assertEqual(m["verlust"] is None, m["verlust_status"] == "lernt")
            self.assertEqual(m["verlust_sd"] is None, m["verlust_status"] == "lernt")
        self.assertGreaterEqual(t["verlust_messungen"], M.VERLUST_N)
        self.assertGreaterEqual(t["verlust_tage"], M.VERLUST_TAGE)
        self.assertEqual(t["verlust_grenze"], M.VERLUST_KEINER)
        self.assertTrue(40 < t["ausgleich_ma"] < 80, t["ausgleich_ma"])

    def test_nach_einer_messung(self):
        t = M.ergebnis(M.lauf(D.recorder(JETZT), "byd", None, JETZT), JETZT)["tuerme"][0]
        self.assertEqual([(m["verlust"], m["verlust_sd"], m["verlust_status"]) for m in t["module"]], [(None, None, "lernt")] * D.MODULE)
        self.assertEqual((t["verlust_messungen"], t["verlust_tage"], t["ausgleich_ma"]), (1, 0.0, None))


class UebergangTest(unittest.TestCase):
    """Stand aus 1.x 1.3.2 (so bringt ihn der Umzug mit): gleiche VERSION, nur der Schlüssel „verlust“ fehlt."""

    def alt(self):
        z = json.loads(json.dumps(M.lauf(D.recorder(JETZT), "byd", None, JETZT)))
        del z["towers"]["1"]["verlust"]
        return z

    def test_gilt_und_zeigt_dasselbe(self):
        z = self.alt()
        self.assertTrue(M.gueltig(z))
        neu = M.ergebnis(M.lauf(D.recorder(JETZT), "byd", None, JETZT), JETZT)["tuerme"][0]["module"]
        for a, b in zip(M.ergebnis(z, JETZT)["tuerme"][0]["module"], neu):
            self.assertEqual({k: a[k] for k in ("ah", "spanne", "status", "gemessen", "messwert")},
                             {k: b[k] for k in ("ah", "spanne", "status", "gemessen", "messwert")})
            self.assertEqual(a["verlust_status"], "lernt")

    def test_messungen_werden_nachgeholt(self):
        z = self.alt()
        n = M.lauf(D.recorder(JETZT), "byd", copy.deepcopy(z), JETZT + 3600)["towers"]["1"]
        v = z["towers"]["1"]
        self.assertEqual(len(n["verlust"]["punkte"]), 1)
        self.assertEqual((n["messungen"], n["mods"]), (v["messungen"], v["mods"]))  # Rückstand bleibt, wie er war
        self.assertAlmostEqual(n["lern"]["n"], v["lern"]["n"], delta=0.01)

    def test_abbruch_holt_spaeter_nach(self):
        stop = threading.Event()
        stop.set()
        z = M.lauf(D.recorder(JETZT), "byd", self.alt(), JETZT + 3600, stop)
        self.assertFalse(z["towers"]["1"].get("verlust"))
        z = M.lauf(D.recorder(JETZT), "byd", z, JETZT + 7200)
        self.assertEqual(len(z["towers"]["1"]["verlust"]["punkte"]), 1)

    def test_kaputter_merker_nur_er_neu(self):
        gut = M.lauf(D.recorder(JETZT), "byd", None, JETZT)
        for kaputt in ({"b": [0]}, "x", None, {**M._verlust_neu(D.MODULE), "punkte": [{"t": 1}]},
                       {**M._verlust_neu(D.MODULE), "b": [float("nan")] * D.MODULE}):
            z = copy.deepcopy(gut)
            z["towers"]["1"]["verlust"] = kaputt
            self.assertTrue(M.gueltig(z))
            self.assertEqual([m["ah"] for m in M.ergebnis(z, JETZT)["tuerme"][0]["module"]],
                             [m["ah"] for m in M.ergebnis(gut, JETZT)["tuerme"][0]["module"]])
            M._verlust(z["towers"]["1"])
            self.assertEqual(z["towers"]["1"]["verlust"], M._verlust_neu(D.MODULE))


class MessregelTest(unittest.TestCase):
    """Aus 1.x 1.6.0 (B-247): Eine Stufe zählt nur, wenn alle Module sie kreuzen und jedes davor VORLAUF_AH geladen hat."""

    def laden(self, u0, steigung, einbruch_ah=0.0, je=32, module=3, versatz=(0.5, 0.0, 0.0), strom=1.3, n=1200):
        """Abfragen alle 20 s beim Laden; ``einbruch_ah``: so lange klingt der Spannungseinbruch nach einem Entladen ab."""
        rnd, out, q = random.Random(1), [], 0.0
        for k in range(n):
            q += strom * 20 / 3600 if k else 0
            tief = 22 * max(0.0, 1 - q / einbruch_ah) if einbruch_ah else 0.0
            out.append({"t": k * 20.0, "f": True, "i": -strom, "soc": 70, "bal": None,
                        "c": [u0 + steigung * (q - versatz[m]) - tief + rnd.gauss(0, 0.4) for m in range(module) for _ in range(je)]})
        return out

    def messen(self, polls, je=32, module=3):
        return M.messung(polls, [0.0] * (je * module), [je] * module)

    def test_von_unten_zaehlt(self):
        res, warum = self.messen(self.laden(3325, 4.0))
        self.assertIsNone(warum)
        self.assertAlmostEqual(res["ah"][0], 0.5, delta=0.05)

    def test_nur_nach_dem_entladen_erholt_zaehlt_nicht(self):
        """Der Akku liegt schon über den Stufen, ein kurzes Entladen drückt ihn darunter: Alle Zellen kommen fast zugleich zurück."""
        self.assertEqual(self.messen(self.laden(3352, 0.8, einbruch_ah=0.05)), (None, "zellen"))

    def test_ein_volleres_modul_verhindert_die_messung(self):
        """Modul 1 liegt schon darüber und kreuzt deshalb nie: ohne es stünden die übrigen zu gut da."""
        self.assertEqual(self.messen(self.laden(3325, 4.0, versatz=(-8.0, 0.0, 0.3))), (None, "zellen"))
        # … auch nicht, wenn ein kurzes Entladen es darunter drückt und es gleich nach dem Beginn zurückkommt (der Median hätte Vorlauf)
        self.assertEqual(self.messen(self.laden(3325, 4.0, einbruch_ah=0.05, versatz=(-8.0, 0.0, 0.3))), (None, "zellen"))

    def test_vorlauf_im_massstab_der_zelle(self):
        """Eine HVM-Zelle ist größer, der Vorlauf wächst mit."""
        knapp = self.laden(3332, 4.0, je=16, versatz=(0.0, 0.1, 0.0), strom=2.0)
        self.assertGreater(M.ZELL_AH[16], M.ZELL_AH[32])
        self.assertIsNone(self.messen(knapp, je=16)[1])  # die oberen Stufen liegen weit genug weg
        alt = M.VORLAUF_AH
        try:
            M.VORLAUF_AH = 4.5 * M.ZELL_AH[32] / M.ZELL_AH[16]
            self.assertEqual(self.messen(knapp, je=16), (None, "zellen"))
        finally:
            M.VORLAUF_AH = alt

    def delle(self, u0, steigung, delle_ab, tief, erholung=0.0, versatz=None, je=32, module=5, ah=9.0):
        """4,6 A alle 20 s; ab ``delle_ab`` Ah etwa 10 Minuten nur 1,3 A und ``tief`` mV weniger; ``erholung``: so viele Ah klingt
        der Spannungseinbruch nach einem Entladen ab."""
        versatz = versatz or (0.5,) + (0.0,) * (module - 1)
        out, q = [], 0.0
        while q < ah:
            in_delle = delle_ab <= q < delle_ab + 0.22
            i = -1.3 if in_delle else -4.6
            q += -i * 20 / 3600 if out else 0
            ab = (22 * max(0.0, 1 - q / erholung) if erholung else 0) + (tief if in_delle else 0)
            out.append({"t": len(out) * 20.0, "f": True, "i": i, "soc": 70, "bal": None,
                        "c": [u0 + steigung * (q - versatz[m]) - ab for m in range(module) for _ in range(je)]})
        return out

    def test_vorlauf_bis_zum_ersten_ueberschreiten(self):
        """Aus 1.x 1.6.1 (B-275): Beginnt eine Ladung über der Stufe und bricht der Strom später ein, liegt die Mitte der Kreuzungen
        weit hinten. Sie zählt trotzdem nicht."""
        for ab in (1.7, 3.3, 5.0):
            for tief in (9, 16):
                with self.subTest(ab=ab, tief=tief):
                    self.assertEqual(self.messen(self.delle(3351, 0.8, ab, tief, 0.45), module=5), (None, "zellen"))
        self.assertEqual(self.messen(self.delle(3351, 0.8, 5.0, 16, 0.45, je=16, module=3), je=16), (None, "zellen"))

    def test_vorlauf_grenze_mit_delle_danach(self):
        """Eine Stufe: 1 Ah bei der HVS, bei der HVM auf ihre Zelle umgerechnet (2,16 Ah). Ein zu frühes Modul genügt."""
        alt = M.STUFEN
        try:
            M.STUFEN = (3338.0,)
            for je, module, vor, zaehlt in ((32, 5, 0.9, False), (32, 5, 1.1, True), (16, 3, 2.0, False), (16, 3, 2.4, True)):
                with self.subTest(je=je, vor=vor):
                    res = self.messen(self.delle(3338 - 4 * vor, 4.0, vor + 1.2, 9, je=je, module=module), je=je, module=module)
                    self.assertEqual(res[0] is not None, zaehlt, res)
            frueh = self.delle(3332, 4.0, 2.0, 14, versatz=(0.0, -0.8, 0.0, 0.0, 0.0))  # Modul 2: Stufe schon nach 0,7 Ah
            self.assertEqual(self.messen(frueh, module=5), (None, "zellen"))
        finally:
            M.STUFEN = alt

    def test_delle_nach_dem_vorlauf_stoert_nicht(self):
        res, warum = self.messen(self.delle(3318, 4.0, 99.0, 0), module=5)
        self.assertIsNone(warum)
        self.assertAlmostEqual(res["ah"][0], 0.5, delta=0.06)
        self.assertIsNotNone(self.messen(self.delle(3318, 4.0, 5.8, 9), module=5)[0])

    def test_alter_stand_trennt_den_dauerverlust_einmal(self):
        """Übernommen aus 1.x bis 1.5.5 oder von 2.0 bis b21: kein Merker. Ein Stand mit Merker (1.6.0) bleibt, wie er ist."""
        gut = json_rund(M.lauf(D.recorder(JETZT), "byd", None, JETZT))
        self.assertEqual(gut["towers"]["1"]["regel"], M.MESSREGEL)
        alt = copy.deepcopy(gut)
        del alt["towers"]["1"]["regel"]
        self.assertTrue(M.gueltig(alt))
        seg = alt["towers"]["1"]["verlust"]["seg"]
        eins = M.lauf(D.recorder(JETZT), "byd", copy.deepcopy(alt), JETZT + 60)
        zwei = M.lauf(D.recorder(JETZT), "byd", json_rund(eins), JETZT + 120)
        self.assertEqual([z["towers"]["1"]["verlust"]["seg"] for z in (eins, zwei)], [seg + 1, seg + 1])
        mit = M.lauf(D.recorder(JETZT), "byd", copy.deepcopy(gut), JETZT + 60)
        self.assertEqual(mit["towers"]["1"]["verlust"]["seg"], seg)
        # Rückstand, Messungen und Widerstand bleiben, auch die Spur einer gerade offenen Ladung
        for k in ("mods", "messungen", "lern", "mess"):
            self.assertEqual(eins["towers"]["1"][k], mit["towers"]["1"][k], k)
        self.assertEqual({k: v for k, v in eins["towers"]["1"]["verlust"].items() if k != "seg"},
                         {k: v for k, v in mit["towers"]["1"]["verlust"].items() if k != "seg"})

    def test_ohne_messung_nichts_zu_trennen(self):
        tz = M.neuer_turm([32] * 3)
        M._neue_regel(tz)
        self.assertEqual(tz["regel"], M.MESSREGEL)
        kaputt = {**M.neuer_turm([32] * 3), "messungen": [{"t": 1.0}], "verlust": "x"}
        M._neue_regel(kaputt)
        self.assertEqual((kaputt["regel"], kaputt["verlust"]), (M.MESSREGEL, "x"))


if __name__ == "__main__":
    unittest.main()
