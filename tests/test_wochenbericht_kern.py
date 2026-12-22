"""Wochenbericht: der letzte Schritt eines Netzladens, das 2.0 selbst am Ziel beendet (Z-113). Der Prüfstand dev/s1 rechnet in
ganzen Sekunden und kennt nur den Blueprint – hier zählt, was innerhalb derselben Millisekunden passiert.

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dev" / "s1"))
import b2_welt as B  # noqa: E402

WB = B.kern_laden("wochenbericht_kern")
AB = B.kern_laden("ablauf")
T0 = datetime(2026, 12, 22, 14, 10, 1, 248386, tzinfo=timezone.utc)
MS = timedelta(milliseconds=1)
MEMO, MODUS, SOC, SONNE = "input_text.m", "input_select.modus", "sensor.soc", "sun.sun"


class Welt:
    """Zustände mit eigener Änderungszeit."""

    def __init__(self, modus, modus_seit, memo="", nacht=True):
        self.now = T0 + MS
        self.st = {MODUS: (modus, modus_seit), SOC: ("60.5", T0), MEMO: (memo, T0 - timedelta(minutes=5)),
                   SONNE: ("below_horizon" if nacht else "above_horizon", T0 - timedelta(hours=5))}

    def jetzt(self):
        return self.now

    def zustand(self, e):
        return self.st[e][0] if e in self.st else "unknown"

    def geaendert(self, e):
        return self.st[e][1] if e in self.st else None

    def attribut(self, e, name):
        return None


def zaehle(w, alt="57.0", neu="60.5"):
    """Eine Änderung des Ladestands: der Merker danach oder None, wenn sie nicht zählt."""
    kern = WB.Wochenbericht(WB.WochenberichtRollen(merker=MEMO, modus=MODUS, soc=SOC), WB.WochenberichtEinstellungen(kapazitaet=10))
    a = kern.schnappschuss(w, AB.Ausloeser("soc", SOC, alt, neu))
    if a is None:
        return None
    return json.loads(next(iter(kern.lauf(w, a))).daten["value"])


class LetzterSchritt(unittest.TestCase):
    def test_steuerung_war_im_selben_ereignis_schneller(self):
        for nacht in (True, False):
            m = zaehle(Welt("Automatik", T0 + MS / 2, nacht=nacht))
            self.assertEqual((m.get("lk"), m.get("n")), (350, None), m)

    def test_modus_schon_vorher_auf_automatik(self):
        m = zaehle(Welt("Automatik", T0 - timedelta(hours=1)))
        self.assertEqual((m.get("lk"), m.get("n"), m.get("nk")), (None, 1, 350), m)
        self.assertIsNone(zaehle(Welt("Automatik", T0 - timedelta(hours=1), nacht=False)))

    def test_gleiche_zeit_zaehlt_wie_im_blueprint(self):
        self.assertEqual(zaehle(Welt("Automatik", T0)).get("n"), 1)

    def test_nach_neustart_alter_merker(self):
        # der Helfer ist nach dem Neustart frisch, der Ladestand kam danach: kein Netzladen
        alt = json.dumps({"s": 1, "e": int(T0.timestamp()) - 3600})
        self.assertEqual(zaehle(Welt("Automatik", T0 - timedelta(seconds=20), memo=alt)).get("n"), 1)

    def test_entladen_und_fehlender_modus(self):
        for modus in ("Entladen", "unavailable", "unknown"):
            m = zaehle(Welt(modus, T0 + MS / 2))
            self.assertEqual((m.get("lk"), m.get("n")), (None, 1), (modus, m))

    def test_kaputte_zeit_im_merker(self):
        self.assertEqual(zaehle(Welt("Automatik", T0 - timedelta(hours=1), memo="unknown")).get("n"), 1)


if __name__ == "__main__":
    unittest.main()
