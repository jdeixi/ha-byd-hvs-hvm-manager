"""Ausgleichs-Halten, „Ziel selbst suchen“ (ausgleich_kern): was der Vergleich mit dem Blueprint (dev/s1/ausgleich_s1.py)
nicht zeigen kann. Das Vorzeichen der Akku-Leistung gibt es nur in 2.0, und fällt die Anzeige des Ladestands nicht, darf das
Ziel nie über die untere Grenze (sonst lüde der Wechselrichter aus dem Netz). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_ausgleich_kern.py" -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_sprache_treiber as TT  # noqa: E402 – lädt die Module mit nachgestelltem Home Assistant

_P = TT._PAKET  # noqa: SLF001
AG, AT, A, TU = (sys.modules[f"{_P}.{n}"] for n in ("ausgleich_kern", "ausgleich", "ablauf", "tuerme"))
JETZT = datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc)
TS = int(JETZT.timestamp())
R = AG.AusgleichRollen(**{f: f"x.{f}" for f in ("zelle_min", "zelle_max", "spreizung", "soc", "stufe", "merker", "halten", "bis", "ziel",
                                                "modus", "sperre", "kalib", "reserve", "leistung")})


class Welt:
    """Mitten in der Suche: Ziel und Reserve auf der unteren Grenze (65 %), ein Modul liegt ``mv`` unter den anderen, der
    Ladestand ist gerade von 72,1 auf 72 % gefallen (``l``: der tiefste davor)."""

    def __init__(self, soc="72.0", leistung=None, einheit="W", mv=20, reserve="65.0", **merker):
        self.z = {"x.zelle_min": "3.30", "x.zelle_max": "3.34", "x.spreizung": "40", "x.soc": soc, "x.stufe": "Aktiv",
                  "x.halten": "on", "x.bis": "", "x.ziel": "65.0", "x.modus": "Automatik", "x.sperre": "off", "x.kalib": "off",
                  "x.reserve": reserve, "x.merker": json.dumps({"s": "senken", "t": TS - 3600, "e": TS + 36000, "z": 50.0, "g": 65,
                                                              "x": 1, "u": 0, "v": 0, "l": 72.1, **merker})}
        self.a = {("x.bis", "timestamp"): TS + 36000}
        if leistung is not None:
            self.z["x.leistung"], self.a["x.leistung", "unit_of_measurement"] = leistung, einheit
        for m in range(1, 6 if mv is not None else 1):
            self.z[f"x.m{m}"], self.a[f"x.m{m}", "cell_voltages"] = "3.29", [3290 - (mv if m == 1 else 0)] * 32

    def jetzt(self):
        return JETZT

    def zustand(self, e):
        return self.z.get(e, "unknown")

    def gibt_es(self, e):
        return e in self.z

    def attribut(self, e, name):
        return self.a.get((e, name))

    def geaendert(self, e):
        return JETZT if e == "x.soc" else JETZT - timedelta(seconds=3600)  # der Ladestand sieht immer frisch aus

    def gemeldet(self, e):
        return JETZT

    def aktualisiert(self, e):
        return JETZT


def lauf(w, **einstellungen):
    """(Aufgabe, neues Ziel, Texte im Logbuch)"""
    kern = AG.Ausgleich(R, AG.AusgleichEinstellungen(suche=True, **einstellungen),
                        lambda: (0, {(1, m): f"x.m{m}" for m in range(1, 6) if f"x.m{m}" in w.z}))
    a = kern.schnappschuss(w, A.Ausloeser("takt"))
    if a is None:
        return "", None, []
    schritte = list(kern.lauf(w, a))
    ziel = [s.daten["value"] for s in schritte if isinstance(s, A.Aufruf) and s.entity_id == "x.ziel"]
    return a.daten["aufgabe"], ziel[0] if ziel else None, [s.text for s in schritte if isinstance(s, A.Logbuch)]


class AusgleichKernTest(unittest.TestCase):
    def test_vorzeichen(self):
        laeuft = {"u": TS - 200}
        for vorzeichen, laden in (("discharge", "-300"), ("charge", "300")):
            entladen = "300" if laden == "-300" else "-300"
            with self.subTest(vorzeichen):
                self.assertEqual(lauf(Welt(leistung=laden, **laeuft), vorzeichen=vorzeichen)[0], "l_merken")
                self.assertEqual(lauf(Welt(leistung=entladen, **laeuft), vorzeichen=vorzeichen)[:2], ("gefunden", 72))
                # unten angekommen: Mit falschem Vorzeichen endete der Durchgang nie
                self.assertEqual(lauf(Welt("65.0", leistung=entladen, mv=5, l=65.0), vorzeichen=vorzeichen)[0], "leer")
                self.assertEqual(lauf(Welt("65.0", leistung=laden, mv=5, l=65.0), vorzeichen=vorzeichen)[0], "")

    def test_kilowatt_mit_vorzeichen(self):
        w = {"einheit": "kW", "u": TS - 200}
        self.assertEqual(lauf(Welt(leistung="0.3", **w), vorzeichen="charge")[0], "l_merken")
        self.assertEqual(lauf(Welt(leistung="0.04", **w), vorzeichen="charge")[0], "gefunden")

    def test_ohne_neuen_tiefststand_nie_hoeher(self):
        """Kein Weg stellt ein Ziel über der unteren Grenze ein, solange die Anzeige nicht tiefer fällt als je seit oben – auch
        wenn der Wert frisch gemeldet aussieht (Aussetzer des Sensors, Neustart)."""
        for soc in ("65.9", "66.0", "70.0", "72.0", "78.0"):
            for tief in (float(soc), float(soc) - 1, float(soc) + 0.04):
                for merker in ({"u": TS - 200}, {"v": TS - 700}, {"v": TS - 2400}, {"v": TS - 99999}, {}):
                    for mv in (20, 5, None):
                        for suche in ('{"a":1}', '{"a":0}'):
                            for leistung in (None, "-300", "400"):
                                w = Welt(soc, mv=mv, leistung=leistung, **{**merker, "l": tief})
                                w.z["x.werte"] = suche
                                kern = AG.Ausgleich(AG.replace(R, werte="x.werte"), AG.AusgleichEinstellungen(vorzeichen="discharge"),
                                                    lambda w=w: (0, {(1, m): f"x.m{m}" for m in range(1, 6) if f"x.m{m}" in w.z}))
                                a = kern.schnappschuss(w, A.Ausloeser("takt"))
                                ziele = [s.daten["value"] for s in (kern.lauf(w, a) if a else ())
                                         if isinstance(s, A.Aufruf) and s.entity_id == "x.ziel"]
                                with self.subTest(soc=soc, tief=tief, merker=merker, mv=mv, suche=suche, leistung=leistung):
                                    self.assertTrue(all(z <= 65 for z in ziele), ziele)

    def test_ohne_zellwerte(self):
        """Festes Ziel nach 15 Minuten (1.x B-238), aber erst, wenn die Anzeige um 0,5 fällt."""
        self.assertIsNone(lauf(Welt(mv=None, v=TS - 9999, l=72.0))[1])
        self.assertIsNone(lauf(Welt(mv=None, v=TS - 899, l=72.5))[1])
        aufgabe, ziel, log = lauf(Welt(mv=None, v=TS - 900, l=72.5))
        self.assertEqual((aufgabe, ziel), ("ersatz", 70))
        self.assertIn("seit 15 min nicht lesbar – festes Ziel 70 %", log[0])

    def test_treiber_nimmt_leistung_und_vorzeichen_von_laden_halten(self):
        o = {"lh_reserve": "number.reserve"}
        self.assertEqual(AT.ausgleich_rollen(o).leistung, "sensor.byd_power")
        self.assertEqual(AT.ausgleich_rollen({**o, "lh_leistung": "sensor.akku"}).leistung, "sensor.akku")
        self.assertEqual(AT.ausgleich_einstellungen(o, "de").vorzeichen, "discharge")
        self.assertEqual(AT.ausgleich_einstellungen({**o, "lh_vorzeichen": "charge"}, "de").vorzeichen, "charge")

    def test_leistung_auch_bei_anderen_ids(self):
        """byd_hvs mit der Seriennummer in der ID: sensor.byd_power gibt es nicht, die Module findet 2.0 trotzdem."""
        def eintrag(eid, uid="byd_TEST_power", platform="byd_hvs", aus=None, akku="A"):
            return SimpleNamespace(entity_id=eid, unique_id=uid, platform=platform, domain="sensor", disabled_by=aus,
                                   config_entry_id=akku)

        def suche(eid, eintraege, zustaende=(), akkus=(("A", None),)):
            hass = SimpleNamespace(
                states=SimpleNamespace(get=lambda e: SimpleNamespace(attributes={}) if e in zustaende else None),
                config_entries=SimpleNamespace(async_entries=lambda d: [SimpleNamespace(entry_id=i, disabled_by=a) for i, a in akkus]))
            with mock.patch.object(TU.er, "async_get", lambda _h: SimpleNamespace(entities={e.entity_id: e for e in eintraege}), create=True):
                return TU.kopf(hass, eid)
        anders = "sensor.byd_battery_test_power"
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders)]), anders)
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders)], (TU.LEISTUNG,)), TU.LEISTUNG)  # die Vorgabe gibt es
        self.assertEqual(suche("sensor.eigener", [eintrag(anders)]), "sensor.eigener")  # eingetragen geht vor
        self.assertIsNone(suche(None, [eintrag(anders)]))
        for falsch in (eintrag(anders, uid="byd_TEST_max_power"), eintrag(anders, platform="template"), eintrag(anders, aus="user")):
            self.assertEqual(suche(TU.LEISTUNG, [falsch]), TU.LEISTUNG)
        zwei = [eintrag(anders), eintrag("sensor.byd_alt_power", uid="byd__power")]
        self.assertEqual(suche(TU.LEISTUNG, zwei), TU.LEISTUNG)  # mehrdeutig
        self.assertEqual(suche(TU.LEISTUNG, zwei, (anders,)), anders)  # nur einer ist in diesem Lauf da
        # Zwei Akkus: nie die Leistung des anderen, auch wenn der eigene Sensor fehlt oder abgeschaltet ist
        b, beide = eintrag("sensor.byd_battery_b_power", uid="byd_B_power", akku="B"), (("A", None), ("B", None))
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders), b], (b.entity_id,), beide), anders)  # A startet später
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders, aus="user"), b], (b.entity_id,), beide), TU.LEISTUNG)
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders), b], (), (("A", "user"), ("B", None))), b.entity_id)  # A ist abgeschaltet
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders)], (), ()), TU.LEISTUNG)  # byd_hvs ist weg, Rest im Register
        b = eintrag(TU.LEISTUNG, uid="byd_B_power", akku="B")  # sensor.byd_power gibt es, er gehört aber zum anderen Akku
        self.assertEqual(suche(TU.LEISTUNG, [eintrag(anders), b], (TU.LEISTUNG, anders), beide), anders)
        self.assertEqual(suche(TU.LEISTUNG, [b], (TU.LEISTUNG,), (("B", None),)), TU.LEISTUNG)


if __name__ == "__main__":
    unittest.main()
