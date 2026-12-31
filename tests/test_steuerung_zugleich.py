"""Akku-Steuerung: Zusatz-Aktionen und Meldung nebeneinander (``Zugleich``, B-178/B-180) und wer den Modus beendet hat.
Der Treiber mit nachgestelltem Home Assistant, der Ablauf in der Welt des Prüfstands. In Home Assistant prüft es
dev/test_treiber_schlange.py.

    python3 -m unittest discover -s tests -p "test_steuerung_zugleich.py" -v
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import replace
import importlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

_HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(_HIER), str(_HIER.parent / "dev" / "s1")]
import welt as W  # noqa: E402

# lädt die Treiber mit nachgestelltem Home Assistant; unter dem Namen wie diese Datei, sonst stünde es zweimal da
TT = importlib.import_module(f"{__package__}.test_sprache_treiber" if __package__ else "test_sprache_treiber")

ST = TT.MODULE["steuerung"]
SK = ST.SK
M, SM = W.E["modus"], W.E["steuermodus"]


class ZugleichTest(unittest.IsolatedAsyncioTestCase):
    """``Steuerung._zugleich``: Hängt oder scheitert ein Zweig, läuft der andere doch; weiter geht es, wenn alle fertig sind."""

    def setUp(self):
        self.t = object.__new__(ST.Steuerung)
        self.t.kern, self.t.eigene, self.spur = object(), deque(), []
        self.dienst_weiter, self.meldung_weiter = asyncio.Event(), asyncio.Event()
        self.dienst_weiter.set()
        self.meldung_weiter.set()
        self.fehler = None

        async def dienst(_self, s, _ctx):
            self.spur.append(s.dienst)
            await self.dienst_weiter.wait()
            if self.fehler is not None:
                raise self.fehler
            self.spur.append("fertig")
            return True

        async def melde(_self, m):
            self.spur.append(m.anlass)
            await self.meldung_weiter.wait()
            self.spur.append("gemeldet")

        for name, ersatz in (("_aufruf", dienst), ("_melde", melde)):
            p = TT.mock.patch.object(TT.T.Treiber, name, ersatz)
            p.start()
            self.addCleanup(p.stop)
        self.t._steht = lambda: None  # noqa: SLF001

    def _los(self, *mehr):
        def skript():
            yield ST.Pause(0)
            yield ST.Aufruf("script.raten")

        def meldung():
            yield ST.Meldung("ende", "Titel", "Text")

        return asyncio.ensure_future(self.t._aufruf(SK.Zugleich(zweige=(skript(), meldung(), *mehr)), SimpleNamespace(id="lauf")))  # noqa: SLF001

    async def _luft(self):
        for _ in range(20):
            await asyncio.sleep(0)

    async def test_meldung_haengt(self):
        self.meldung_weiter.clear()
        lauf = self._los()
        await self._luft()
        self.assertIn("fertig", self.spur)
        self.assertFalse(lauf.done())  # der nächste Lauf wartet, bis beide fertig sind
        self.meldung_weiter.set()
        self.assertTrue(await lauf)

    async def test_skript_haengt(self):
        self.dienst_weiter.clear()
        lauf = self._los()
        await self._luft()
        self.assertIn("gemeldet", self.spur)
        self.assertFalse(lauf.done())
        self.dienst_weiter.set()
        self.assertTrue(await lauf)

    async def test_skript_scheitert(self):
        for self.fehler in (TT.T._Abbruch(), asyncio.CancelledError()):  # noqa: SLF001 – das zweite: jemand hält das Skript an
            with self.subTest(type(self.fehler).__name__):
                self.spur.clear()
                self.meldung_weiter.clear()
                lauf = self._los()
                await self._luft()
                self.assertFalse(lauf.done())  # erst, wenn auch die Meldung fertig ist
                self.meldung_weiter.set()
                with self.assertRaises(type(self.fehler)):
                    await lauf
                self.assertEqual(self.spur, ["ende", "script.raten", "gemeldet"])

    async def test_angehalten(self):
        self.meldung_weiter.clear()
        self.dienst_weiter.clear()
        lauf = self._los()
        await self._luft()
        lauf.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await lauf
        self.assertEqual(sorted(self.spur), ["ende", "script.raten"])

    async def test_kern_weg(self):
        """Kam der Abbruch nicht durch (ein Dienst kann ihn verschlucken), macht kein Zweig mehr weiter."""
        def zwei():
            yield ST.Meldung("korrektur", "Titel", "Text")
            yield ST.Aufruf("select.select_option")

        self.meldung_weiter.clear()
        self.dienst_weiter.clear()
        lauf = self._los(zwei())
        await self._luft()
        self.t.kern = None
        self.dienst_weiter.set()
        self.meldung_weiter.set()
        self.assertTrue(await lauf)
        self.assertNotIn("select.select_option", self.spur)

    async def test_logbuch(self):
        """Was ein Zweig ins Logbuch schreibt („korrigiert“), kommt dort an."""
        self.t.wirksam = lambda: "aktiv"
        with TT.mock.patch.object(self.t, "_log", lambda *x: self.spur.append(x), create=True):
            self.assertTrue(await self._los(x for x in (ST.Logbuch("Name", "Text", M),)))
        self.assertEqual(self.spur.count(("Name", "Text", M)), 1)

    async def test_logbuch_beim_beobachten(self):
        """„… auf „auto“ gestellt.“ liest sich sonst wie ein Eingriff, obwohl 2.0 nur beobachtet (Z-166)."""
        self.t.wirksam = lambda: "beobachten"
        for sprache, zusatz in (("de", " (2.0 beobachtet)"), ("en", " (2.0 is observing)")):
            self.t.hass = TT.types.SimpleNamespace(config=TT.types.SimpleNamespace(language=sprache))
            with TT.mock.patch.object(self.t, "_log", lambda *x: self.spur.append(x), create=True):
                self.assertTrue(await self._los(x for x in (ST.Logbuch("Name", "Text", M),)))
            self.assertEqual(self.spur.count(("Name", "Text" + zusatz, M)), 1, self.spur)

    async def test_unbekannter_schritt(self):
        """Ein Schritt, den der Treiber nicht kennt, fällt auf und verschwindet nicht einfach."""
        with self.assertRaises(TypeError):
            await self._los(x for x in ("?",))


class GestelltTest(unittest.TestCase):
    """``SteuerWelt.gestellt``: Hat jemand anderes den Steuermodus gestellt, als der Modus endete (1.x B-276)? Nur mit Nachweis – ein
    Wechselrichter, der von selbst umfällt, zählt nicht."""

    KENNUNG = "fbm"

    def setUp(self):
        self.staende = {M: self._stand("wahl"), SM: self._stand("geraet")}
        self.automationen, self.schatten = [], None
        self.t = SimpleNamespace(eigene=deque(["lauf"]))
        self.welt = object.__new__(ST.SteuerWelt)
        self.welt.hass = SimpleNamespace(states=SimpleNamespace(async_all=lambda _d: self.automationen, get=self.staende.get))
        self.welt.treiber = self.t
        self.welt.verbund = SimpleNamespace(kennung=self.KENNUNG, sichtbar=lambda _t, _e: self.schatten)
        self.welt._stand = self.staende.get  # noqa: SLF001

    @staticmethod
    def _stand(kennung, parent=None, user=None):
        return SimpleNamespace(context=SimpleNamespace(id=kennung, parent_id=parent, user_id=user))

    def _gestellt(self, *stand, **kw):
        self.staende[SM] = self._stand(*stand, **kw)
        return self.welt.gestellt(SM, M)

    def test_wechselrichter_von_selbst(self):
        self.assertFalse(self._gestellt("geraet"))
        self.assertFalse(self._gestellt("geraet", "unbekannt"))

    def test_mensch(self):
        self.assertTrue(self._gestellt("klick", user="person"))

    def test_automation_auf_den_moduswechsel(self):
        self.assertTrue(self._gestellt("folge", "wahl"))

    def test_andere_funktion_von_2_0(self):
        self.assertTrue(self._gestellt("bremse", self.KENNUNG))

    def test_laufende_automation(self):
        self.automationen = [self._stand("takt")]
        self.assertTrue(self._gestellt("takt"))
        self.assertFalse(self._gestellt("geraet"))

    def test_der_eigene_lauf_zaehlt_nicht(self):
        """Weder das Schreiben dieses Ablaufs noch der Lauf, der den Modus beendet hat (dieselbe Herkunft wie der Wechsel)."""
        self.assertFalse(self._gestellt("lauf", self.KENNUNG))
        self.automationen = [self._stand("wahl")]
        self.assertFalse(self._gestellt("wahl"))

    def test_beobachten(self):
        """Dann gilt, was 2.0 gestellt hätte: von einer anderen Funktion ja, vom eigenen Ablauf nein."""
        self.schatten = SimpleNamespace(wer=object())
        self.assertTrue(self._gestellt("geraet"))
        self.schatten = SimpleNamespace(wer=self.t)
        self.assertFalse(self._gestellt("klick", user="person"))

    def test_nichts_da(self):
        del self.staende[SM]
        self.assertFalse(self.welt.gestellt(SM, M))
        self.staende[SM] = self._stand("geraet")
        del self.staende[M]
        self.assertFalse(self.welt.gestellt(SM, M))


class EndeTest(unittest.TestCase):
    """Wer hat den Modus beendet? Der eigene Lauf schreibt „auto“ und führt die Zusatz-Aktionen aus, der Abgleich danach nichts mehr.
    Der Blueprint schließt das aus den Kontexten und schreibt im Zweifel zweimal; hier weiß es der Ablauf (Kopf des Kerns)."""

    def setUp(self):
        self.w = W.Welt(W.KernAusfuehrer(sprache="de"), soc=40, st={M: "Laden aus Netz"},
                        changed={M: -3600, W.E["ende"]: -3600, SM: -60})
        self.kern, self.kw = self.w.aus.kern, self.w.aus.kw

    def _lauf(self, a):
        """Einen Lauf ohne Warten fahren → was er schreibt und ausführt."""
        n = len(self.w.spur)
        for _ in self.w.aus._treiben(self.kern.lauf(self.kw, a)):  # noqa: SLF001
            pass
        return [x[4].get("option") or x[2] for x in self.w.spur[n:] if x[1] == "dienst" and x[2] != W.A.SICHERN.dienst]

    def _wechsel(self, **kw):
        return W.A.Ausloeser("modus", M, "Laden aus Netz", "Automatik", M, **kw)

    def test_eigenes_ende(self):
        """„auto“ stand schon vor dem Ende. Ein Auslöser dazwischen ändert nichts – im Blueprint käme alles ein zweites Mal."""
        skript = self.kern.e.skript
        self.assertEqual(self._lauf(W.A.Ausloeser("ziel")), ["Automatik", "auto", skript])
        self.assertEqual(self._lauf(W.A.Ausloeser("ende")), [])
        self.assertEqual(self._lauf(self._wechsel(eltern="2.0")), [])
        # nach dem Neuladen gilt das nicht: Der Lauf davor kam vielleicht nicht zu Ende
        self.assertEqual(self._lauf(self._wechsel(eltern="2.0", daten=W.SK.NACHHOLEN)), ["auto", skript])

    def test_andere_automation_beendet(self):
        self._lauf(W.A.Ausloeser("ziel"))
        self.w.now += W.timedelta(minutes=1)
        for v in ("Laden aus Netz", "Automatik"):
            self.w.set(M, v, None)
            self.w.now += W.timedelta(seconds=1)
        self.assertEqual(self._lauf(self._wechsel(eltern="andere")), ["auto", self.kern.e.skript])


class ZwischendurchTest(unittest.TestCase):
    """Die Lade-Bremse begrenzt, sobald „auto“ steht, und das, bevor das Warten der Akku-Steuerung beginnt (Z-237). Ein zweites „auto“
    höbe die Begrenzung auf, und die Bremse glaubte sich noch im Eingriff."""

    def test_auto_nur_einmal(self):
        w = W.Welt(W.KernAusfuehrer(sprache="de"), soc=40, st={M: "Automatik", SM: "charge_from_grid"}, changed={M: -1, SM: -3600})
        geschrieben, wert = [], None
        lauf = w.aus.kern.lauf(w.aus.kw, W.A.Ausloeser("modus", M, "Laden aus Netz", "Automatik", M, user_id="ich"))
        while True:
            try:
                schritt = lauf.send(wert)
            except StopIteration:
                break
            wert = True
            if isinstance(schritt, W.SK.Zugleich):
                for zweig in schritt.zweige:
                    for x in zweig:
                        if isinstance(x, W.A.Warte):
                            w.set(SM, "pv_charge_limit", None)
                            self.assertTrue(x.bedingung(), "„auto“ stand, wurde aber nicht mehr gesehen")
            elif isinstance(schritt, W.A.Warte):
                wert = schritt.bedingung()
            elif isinstance(schritt, W.A.Aufruf) and schritt.entity_id == SM:
                geschrieben.append(schritt.daten["option"])
                w.set(SM, schritt.daten["option"], None)
        self.assertEqual(geschrieben, ["auto"])


class NeuladenTest(unittest.TestCase):
    """``_offen``: Ein offener Moduswechsel kommt nach dem Neuladen wieder dran, und zwar als ganzer Abgleich."""

    def test_offener_wechsel(self):
        A = ST.Ausloeser
        wechsel = A("modus", M, "Laden aus Netz", "Automatik", M)
        t = object.__new__(ST.Steuerung)
        t.kern = W.KernAusfuehrer(sprache="de").kern
        t._erreicht = None  # noqa: SLF001
        for schlange, aktuell in (((wechsel,), A("ende")), ((), wechsel)):
            t._schlange, t._aktuell = deque(schlange), aktuell  # noqa: SLF001
            self.assertEqual(t._offen(), [replace(wechsel, daten=SK.NACHHOLEN)])  # noqa: SLF001
        t._schlange, t._aktuell = deque([A("leistung")]), A("pruefung")  # noqa: SLF001
        self.assertEqual(t._offen(), [A("leistung")])  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
