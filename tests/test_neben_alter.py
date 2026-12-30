"""Beobachten neben der eingeschalteten alten Automation (treiber.py, Z-177): 2.0 rechnet bei Takt, Uhrzeit und Dauer kurz vor ihr,
sieht bei Zustandsänderungen den Stand vor ihrer Antwort und schreibt nichts doppelt. Mit „Aktiv“ und beim Beobachten ohne alte
Automation bleibt alles, wie Home Assistant es vorgibt.
Der Verbund und die Zeitgeber sind echt, Home Assistant ist nachgestellt; mit dem echten Kern: dev/test_neben_alter.py.

    python3 -m unittest discover -s tests -p "test_neben_alter.py" -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
ST = importlib.import_module(f"{__package__}.test_sprache_treiber" if __package__ else "test_sprache_treiber")
T, S = ST.T, ST.MODULE["steuerung"]
JETZT = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
MODUS = "input_select.modus"


def stand(wert, wer=None, **attrs):
    return types.SimpleNamespace(state=wert, name=MODUS, attributes=attrs, last_changed=JETZT, last_reported=JETZT, last_updated=JETZT,
                                 context=types.SimpleNamespace(user_id=wer, parent_id="alte"))


class Lauscher(T.Treiber):
    """Ein Treiber, der nur mitschreibt, was der Verbund ihm meldet."""

    def __init__(self, hass, verbund, wirksam="beobachten", alte=("automation.alte",)):
        super().__init__(hass, types.SimpleNamespace(options={}, runtime_data=None), verbund)
        self.kern, self.beobachtet, self.gesehen, self.neu, self.seit = object(), {MODUS}, [], 0, []
        self.wirksam, self._alte = lambda: wirksam, list(alte)

    def alte(self):
        return self._alte

    def verarbeiten(self, eid, alt, neu, name, user_id, eltern, nur_attribute):
        self.gesehen.append((alt, neu, nur_attribute))
        self.seit.append(self.alt_seit)

    def neu_pruefen(self):
        self.neu += 1


class Meldungen(unittest.TestCase):
    def setUp(self):
        self.st = {MODUS: stand("Automatik")}
        self.hass = types.SimpleNamespace(states=types.SimpleNamespace(get=self.st.get),
                                          bus=types.SimpleNamespace(async_listen=lambda *_a, **_kw: lambda: None))
        self.v = T.Verbund(self.hass)
        self.b, self.a = Lauscher(self.hass, self.v), Lauscher(self.hass, self.v, "aktiv")
        for t in (self.b, self.a):
            self.v.anmelden(t)
            self.assertEqual(t.welt.zustand(MODUS), "Automatik")
        self.uhr = JETZT
        p = mock.patch.object(T.dt_util, "utcnow", lambda: self.uhr, create=True)
        p.start()
        self.addCleanup(p.stop)

    def stellen(self, wert, **attrs):
        """Der neue Zustand steht da; gibt das Ereignis dazu zurück (noch nicht zugestellt)."""
        alt, self.st[MODUS] = self.st[MODUS], stand(wert, **attrs)
        return types.SimpleNamespace(data={"entity_id": MODUS, "old_state": alt, "new_state": self.st[MODUS]})

    def test_seit_wann_der_alte_zustand_galt(self):
        """``alt_seit`` ist ``from_state.last_changed`` (1.x B-265: daran erkennt das sanfte Netzladen, dass nur der Wechselrichter
        zurückkommt). Sieht ein Treiber noch den gedachten Stand, zählt der seit dem Schreiben."""
        vor5 = JETZT - timedelta(minutes=5)
        self.st[MODUS].last_changed = vor5
        self.b.welt.zustand(MODUS)
        self.v._zustand(self.stellen("Laden"))  # noqa: SLF001
        self.assertEqual((self.b.seit, self.a.seit), ([vor5], [vor5]))
        self.v.schatten_zustand(self.b, MODUS, "Entladen")  # gedacht um 12:00, nur der beobachtende sieht es
        self.assertEqual((self.b.gesehen[-1], self.b.seit[1:], self.a.seit[1:]), (("Laden", "Entladen", False), [JETZT], []))
        self.uhr = JETZT + timedelta(minutes=30)
        e = self.stellen("unavailable")
        e.data["old_state"].last_changed = vor5
        self.v._zustand(e)  # noqa: SLF001
        self.assertEqual((self.b.gesehen[-1][0], self.b.seit[-1]), ("Entladen", JETZT))
        self.assertEqual((self.a.gesehen[-1][0], self.a.seit[-1]), ("Laden", vor5))

    def test_neue_entitaet_hat_kein_seit(self):
        e = self.stellen("Laden")
        e.data["old_state"] = None
        self.st.pop(MODUS)
        self.b.gesehen.clear(), self.b.seit.clear()
        with mock.patch.object(self.v, "sichtbar", lambda *_: None):
            self.v._zustand(e)  # noqa: SLF001
        self.assertEqual((self.b.gesehen[-1][0], self.b.seit), (None, [None]))

    def test_ereignis_noch_unterwegs(self):
        e = self.stellen("Laden", x=1)
        self.assertEqual((self.b.welt.zustand(MODUS), self.a.welt.zustand(MODUS)), ("Automatik", "Laden"))
        self.assertEqual((self.b.welt.attribut(MODUS, "x"), self.a.welt.attribut(MODUS, "x")), (None, 1))
        self.v._zustand(e)  # noqa: SLF001
        self.assertEqual((self.b.welt.zustand(MODUS), self.b.welt.attribut(MODUS, "x")), ("Laden", 1))
        self.assertEqual((self.b.gesehen, self.a.gesehen), ([("Automatik", "Laden", False)],) * 2)

    def test_wechsel_geht_nicht_verloren(self):
        """Die alte stellt „Laden“, 2.0 denkt dasselbe, bevor das Ereignis da ist: ein Wechsel, nicht keiner und nicht zwei."""
        e = self.stellen("Laden")
        self.v.schatten_zustand(self.b, MODUS, "Laden")
        self.assertEqual((self.b.gesehen, self.a.gesehen), ([("Automatik", "Laden", False)], []))
        self.v._zustand(e)  # noqa: SLF001
        self.assertEqual((self.b.gesehen, self.b.neu), ([("Automatik", "Laden", False)], 1))
        self.assertEqual((self.a.gesehen, self.a.neu), ([("Automatik", "Laden", False)], 0))
        self.assertEqual(self.v.schatten, {})

    def test_eingetreten_wie_gedacht(self):
        """2.0 war schneller: Stellt die alte dann dasselbe, läuft nichts ein zweites Mal – etwas anderes schon."""
        self.v.schatten_zustand(self.b, MODUS, "Laden")
        self.v._zustand(self.stellen("Laden"))  # noqa: SLF001
        self.assertEqual((self.b.gesehen, self.b.neu), ([("Automatik", "Laden", False)], 1))
        self.v._zustand(self.stellen("Laden", x=1))  # noqa: SLF001 – nur ein Attribut, wie immer
        self.v.schatten_zustand(self.b, MODUS, "Entladen")
        self.v._zustand(self.stellen("Automatik"))  # noqa: SLF001
        self.assertEqual(self.b.gesehen[1:], [("Laden", "Laden", True), ("Laden", "Entladen", False), ("Entladen", "Automatik", False)])

    def test_gedacht_aber_nicht_von_der_alten(self):
        """2.0 hatte den Wechsel schon gedacht. Kommt er viel später oder von Hand, stellt die alte erst jetzt etwas: Es zählt."""
        for spaeter, wer, zaehlt in ((60, None, False), (60, "ich", True), (3600, None, True), (3600, "ich", True)):
            with self.subTest(spaeter=spaeter, wer=wer):
                self.setUp()
                self.v.schatten_zustand(self.b, MODUS, "Laden")
                self.b.gesehen.clear()
                self.uhr += timedelta(seconds=spaeter)
                self.v._zustand(self.stellen("Laden", wer=wer))  # noqa: SLF001
                self.assertEqual((self.b.gesehen, self.b.neu), ([("Laden", "Laden", True)], 0) if zaehlt else ([], 1))

    def test_noch_einmal_gedacht(self):
        """Es zählt der letzte Gedanke, auch wenn er nichts mehr geändert hat."""
        self.v.schatten_zustand(self.b, MODUS, "Laden")
        self.uhr += timedelta(hours=1)
        self.v.schatten_zustand(self.b, MODUS, "Laden")
        self.assertEqual(self.v.schatten[MODUS].seit, JETZT)
        self.b.gesehen.clear()
        self.v._zustand(self.stellen("Laden"))  # noqa: SLF001
        self.assertEqual((self.b.gesehen, self.b.neu), ([], 1))

    def test_ohne_alte_wie_immer(self):
        """Beobachten ohne (eingeschaltete) alte Automation, oder sie lässt sich nicht prüfen: Es zählt, was dasteht."""
        for alte in ([], None):
            with self.subTest(alte=alte):
                self.setUp()
                self.b._alte = alte  # noqa: SLF001
                e = self.stellen("Laden")
                self.assertEqual(self.b.welt.zustand(MODUS), "Laden")
                self.v._zustand(e)  # noqa: SLF001
                self.v.schatten_zustand(self.b, MODUS, "Entladen")
                self.v._zustand(self.stellen("Entladen"))  # noqa: SLF001 – jemand stellt von Hand, was 2.0 gedacht hat
                self.assertEqual((self.b.gesehen, self.b.neu), ([("Automatik", "Laden", False), ("Laden", "Entladen", False),
                                                                 ("Entladen", "Entladen", True)], 0))

    def test_ohne_zuhoerer(self):
        """Hört der Verbund (noch) nicht zu, merkt er sich nichts: Der Stand veraltete sonst."""
        v = T.Verbund(self.hass)
        b = Lauscher(self.hass, v)
        self.assertEqual(b.welt.zustand(MODUS), "Automatik")
        self.stellen("Laden")
        self.assertEqual((b.welt.zustand(MODUS), v.gemeldet), ("Laden", {}))
        v.anmelden(b)
        self.assertEqual((b.welt.zustand(MODUS), set(v.gemeldet)), ("Laden", {MODUS}))

    def test_nur_gelesen(self):
        """Was ein Treiber nur liest, hört der Verbund mit, meldet es aber keinem. Der Schatten fällt, sobald sich der echte
        Wert ändert (Z-179), nicht wenn er nur kurz nicht verfügbar ist."""
        eid = "input_text.merker"
        self.st[eid] = stand("a")
        self.assertFalse(self.v._filter({"entity_id": eid}))  # noqa: SLF001
        self.assertEqual(self.b.welt.zustand(eid), "a")
        self.assertTrue(self.v._filter({"entity_id": eid}))  # noqa: SLF001
        alt, self.st[eid] = self.st[eid], stand("b")
        self.assertEqual((self.b.welt.zustand(eid), self.a.welt.zustand(eid)), ("a", "b"))
        self.v.schatten_zustand(self.b, eid, "gedacht")
        self.b.gesehen.clear()
        for von, nach in ((alt, stand("unavailable")), (stand("unavailable"), alt), (None, alt), (alt, None), (alt, alt)):
            self.v._zustand(types.SimpleNamespace(data={"entity_id": eid, "old_state": von, "new_state": nach}))  # noqa: SLF001
            self.assertEqual(self.b.welt.zustand(eid), "gedacht")
        self.v._zustand(types.SimpleNamespace(data={"entity_id": eid, "old_state": alt, "new_state": self.st[eid]}))  # noqa: SLF001
        self.assertEqual((self.b.welt.zustand(eid), self.a.welt.zustand(eid), self.b.gesehen), ("b", "b", []))

    def test_nur_gedacht_nie_gelesen(self):
        """Auch ein Merker, den 2.0 schreibt, ohne ihn je zu lesen."""
        eid = "input_text.merker"
        self.st[eid] = stand("a")
        self.v.schatten[eid] = T._Schatten("gedacht", {}, JETZT, self.b, JETZT)  # noqa: SLF001
        self.v.gemeldet.pop(eid, None)
        self.assertTrue(self.v._filter({"entity_id": eid}))  # noqa: SLF001
        self.v._zustand(types.SimpleNamespace(data={"entity_id": eid, "old_state": stand("a"), "new_state": stand("b")}))  # noqa: SLF001
        self.assertNotIn(eid, self.v.schatten)

    def test_was_der_dienst_nicht_schreibt(self):
        """Fehlt der Helfer oder ist der Text zu lang für ihn, schreibt auch Home Assistant nichts – gedacht wird dann auch nichts (Z-212)."""
        eid = "input_text.merker"
        self.st["input_text.kurz"], self.st["input_text.genau"] = stand("a", max=9), stand("a", max=10)

        def denke(dienst, e, **daten):
            self.v.schatten_setzen(self.b, T.Aufruf(dienst, e, daten))
            return self.b.welt.gibt_es(e), self.b.welt.zustand(e)
        self.assertEqual(denke("input_text.set_value", eid, value="0123456789"), (False, "unknown"))
        self.assertEqual(denke("input_boolean.turn_on", "input_boolean.weg"), (False, "unknown"))
        self.assertEqual(denke("input_text.set_value", "input_text.kurz", value="0123456789"), (True, "a"))
        self.assertEqual(denke("input_text.set_value", "input_text.genau", value="0123456789"), (True, "0123456789"))
        self.st[eid] = stand("a")  # ohne Angabe zur Länge
        self.assertEqual(denke("input_text.set_value", eid, value="0123456789"), (True, "0123456789"))

    def test_entfernt_und_wieder_da(self):
        alt = self.st.pop(MODUS)
        self.assertEqual(self.b.welt.zustand(MODUS), "unknown")
        self.v._zustand(types.SimpleNamespace(data={"entity_id": MODUS, "old_state": alt, "new_state": None}))  # noqa: SLF001
        self.st[MODUS] = stand("Laden")
        self.assertEqual(self.b.welt.zustand(MODUS), "Laden")


class Zeitgeber(unittest.TestCase):
    """``_zeitgeber``, ``_nach_dauer`` und ``_zum_zeitpunkt`` mit einer Uhr zum Stellen."""

    def setUp(self):
        self.uhr, self.warten, self.takt = JETZT, [], []
        hass = types.SimpleNamespace(bus=types.SimpleNamespace(async_listen=lambda *_a, **_kw: lambda: None),
                                     states=types.SimpleNamespace(get=lambda _e: None))
        self.v = T.Verbund(hass)
        self.t = Lauscher(hass, self.v)
        self.v.anmelden(Lauscher(hass, self.v))
        self.v.anmelden(self.t)
        for name, x in (("async_call_later", lambda _h, s, f: self.um(self.uhr + timedelta(seconds=s), f)),
                        ("async_track_point_in_utc_time", lambda _h, f, wann: self.um(wann, f)),
                        ("async_track_time_change", lambda _h, f, **m: self.takt.append((f, m)) or (lambda: self.takt.clear()))):
            p = mock.patch.object(T, name, x)
            p.start()
            self.addCleanup(p.stop)
        dt = types.SimpleNamespace(utcnow=lambda: self.uhr, now=lambda: self.uhr, as_local=lambda x: x, parse_time_expression=lambda *a: a,
                                   find_next_time_expression_time=self.naechste)
        p = mock.patch.object(T, "dt_util", dt)
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def naechste(ab, sekunden, minuten, stunden):
        """Alle fünf Minuten; die Muster müssen richtig zugeordnet sein."""
        assert (sekunden, minuten, stunden) == ((0, 0, 59), ("/5", 0, 59), (None, 0, 23)), (sekunden, minuten, stunden)
        x = ab.replace(second=0, microsecond=0)
        while x < ab.replace(microsecond=0) or x.minute % 5:
            x += timedelta(minutes=1)
        return x

    def um(self, wann, f):
        eintrag = [wann, f]
        self.warten.append(eintrag)
        return lambda: eintrag in self.warten and self.warten.remove(eintrag)

    def bis(self, sekunden):
        ende = JETZT + timedelta(seconds=sekunden)
        while faellig := sorted((x for x in self.warten if x[0] <= ende), key=lambda x: x[0]):
            self.warten.remove(faellig[0])
            self.uhr = faellig[0][0]
            faellig[0][1](self.uhr)
        self.uhr = ende

    def test_dauer(self):
        for wirksam, alte, soll in (("beobachten", ["x"], 29.9), ("beobachten", [], 30), ("aktiv", [], 30), ("beobachten", None, 30)):
            with self.subTest(wirksam=wirksam, alte=alte):
                self.uhr, rufe = JETZT, []
                self.t.wirksam, self.t._alte = lambda w=wirksam: w, alte  # noqa: SLF001
                self.t._nach_dauer(30, lambda: rufe.append((self.uhr - JETZT).total_seconds()))  # noqa: SLF001
                self.bis(60)
                self.assertEqual((rufe, self.warten), ([soll], []))

    def test_uhrzeit(self):
        """Uhrzeit aus einem Helfer: ebenso kurz davor, und für den Ablauf ist sie dann schon da (sonst gälte ein Ende als zu früh)."""
        zeit = JETZT + timedelta(seconds=30)
        for wirksam, alte, soll in (("beobachten", ["x"], 29.9), ("beobachten", [], 30), ("aktiv", [], 30)):
            with self.subTest(wirksam=wirksam, alte=alte):
                self.uhr, self.t.vorgriff, rufe = JETZT, None, []
                self.t.wirksam, self.t._alte = lambda w=wirksam: w, alte  # noqa: SLF001
                self.t._zum_zeitpunkt(zeit, lambda: rufe.append(((self.uhr - JETZT).total_seconds(), self.t.welt.jetzt())))  # noqa: SLF001
                self.bis(29.95)
                self.assertEqual(self.t.welt.jetzt(), zeit if soll < 30 else self.uhr)
                self.bis(60)
                self.assertEqual((rufe, self.warten, self.t.welt.jetzt()), ([(soll, zeit)], [], self.uhr))

    def test_dauer_alte_inzwischen_aus(self):
        rufe = []
        self.t._nach_dauer(30, lambda: rufe.append((self.uhr - JETZT).total_seconds()))  # noqa: SLF001
        self.t._alte = []  # noqa: SLF001
        self.bis(60)
        self.assertEqual((rufe, self.warten), ([30], []))

    def test_dauer_abbestellt(self):
        ab = self.t._nach_dauer(30, self.fail)  # noqa: SLF001
        ab()
        self.assertEqual(self.warten, [])
        self.bis(60)

    def test_takt(self):
        rufe, zeiten = [], []
        self.t._zeitgeber(lambda now: (rufe.append((now - JETZT).total_seconds()),  # noqa: SLF001
                                       zeiten.append((self.t.welt.jetzt() - JETZT).total_seconds())), minute="/5", second=0)
        self.assertEqual(self.takt[0][1], {"minute": "/5", "second": 0})  # der von Home Assistant bleibt
        self.bis(299)
        self.t._alte = []  # noqa: SLF001 – alte Automation aus: Der Zeitgeber von Home Assistant reicht
        self.bis(599)
        self.t._alte = ["x"]  # noqa: SLF001
        self.bis(601)
        self.assertEqual(rufe, [0.0101, 600.0101])  # zweiter Treiber des Verbunds: 100 µs nach dem ersten
        self.assertEqual(zeiten, [0.5, 600.5])  # für den Ablauf so spät, wie Home Assistant selbst rechnen kann
        self.assertEqual(len(self.warten), 1)
        for ab in self.t._ab:  # noqa: SLF001
            ab()
        self.assertEqual((self.warten, self.takt), ([], []))

    def test_pruefung_der_steuerung_einmal_je_minute(self):
        s = object.__new__(S.Steuerung)
        s._geprueft, laeufe = None, []  # noqa: SLF001
        s.ausloesen = lambda a: laeufe.append(a.id)
        for sekunden in (0.01, 0.4, 300.01, 300.3):
            s._pruefung(JETZT + timedelta(seconds=sekunden))  # noqa: SLF001
        self.assertEqual(laeufe, ["pruefung", "pruefung"])


if __name__ == "__main__":
    unittest.main()
