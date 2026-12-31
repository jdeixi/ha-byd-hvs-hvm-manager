"""Wer hat „Laden & Halten“ ausgeschaltet (halten.py, B-187)? Das eigene Ausschalten zählt nicht, das einer anderen Funktion von 2.0
(gleiche ``parent_id``, etwa der Knopf „Jetzt beenden“) schon – echt und im Schatten von „Nur beobachten“.
Dazu „Entladesperre nur für einen Lauf“ (Z-150 / 1.x B-206): „e“ in den Feineinstellungen und was die Karte dazu erfährt.
Treiber und Kern sind echt, Home Assistant ist nachgestellt; den Ablauf selbst prüft dev/s1/halten_s1.py.

    python3 -m unittest discover -s tests -p "test_halten_treiber.py" -v
"""

from __future__ import annotations

import asyncio
import contextvars
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import importlib
from itertools import count
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
# lädt die Treiber mit nachgestelltem Home Assistant; unter dem Namen wie diese Datei, sonst stünde es zweimal da
ST = importlib.import_module(f"{__package__}.test_sprache_treiber" if __package__ else "test_sprache_treiber")
H, T = ST.MODULE["halten"], ST.T
JETZT = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
_NR = count(1)


class Context:
    def __init__(self, user_id=None, parent_id=None):
        self.id, self.user_id, self.parent_id = f"k{next(_NR)}", user_id, parent_id


class Anlage:
    """Zustände und Dienste; jede Änderung geht wie in Home Assistant gleich an den Verbund."""

    def __init__(self, wirksam):
        self.st, self.dienste = {}, []
        self.hass = types.SimpleNamespace(
            config=types.SimpleNamespace(language="de"), loop=asyncio.get_running_loop(),
            states=types.SimpleNamespace(get=self.st.get, async_all=lambda *_a: []),
            bus=types.SimpleNamespace(async_listen=lambda *_a, **_kw: lambda: None),
            services=types.SimpleNamespace(async_call=self._dienst, has_service=lambda *_a: True),
            async_create_background_task=lambda coro, _name: asyncio.create_task(coro))
        self.verbund = T.Verbund(self.hass)
        self.verbund.kennung = "2.0"
        eintrag = types.SimpleNamespace(options={}, runtime_data=None,
                                        async_create_background_task=lambda _h, coro, _name: asyncio.create_task(coro))
        self.t = H.LadenHaltenTreiber(self.hass, eintrag, self.verbund)
        self.t.wirksam = lambda: wirksam
        self.t.alte = lambda: []
        rollen = H.LH.HaltenRollen(
            halten="input_boolean.halten", bis="input_datetime.bis", vorher="input_number.vorher", modus="input_select.modus",
            ziel="input_number.ziel", soc="sensor.soc", reserve="number.reserve", steuermodus="select.steuermodus", merker="input_boolean.merker",
            werte="input_text.werte")
        self.t._kern_setzen(H.LH.LadenHalten(rollen, H.halten_einstellungen({}, "de")))  # noqa: SLF001
        self.r = r = self.t.kern.r
        for eid, wert in ((r.halten, "off"), (r.vorher, "5"), (r.modus, "Automatik"), (r.ziel, "50"), (r.soc, "60"), (r.reserve, "50"),
                          (r.steuermodus, "auto"), (r.merker, "off"), (r.werte, "{}"), (r.bis, "2026-12-25 12:02:00")):
            self._setzen(eid, wert, Context())
        self.st[r.bis].attributes["timestamp"] = (JETZT + timedelta(seconds=120)).timestamp()  # zu nah: der Start lehnt ab
        self.verbund.anmelden(self.t)

    def _setzen(self, eid, wert, ctx, unterwegs=False):
        """Steht da, ohne dass jemand es erfährt; ``unterwegs``: Das Ereignis dazu kommt noch."""
        alt = self.st.get(eid)
        self.st[eid] = types.SimpleNamespace(state=wert, name=eid, context=ctx, last_changed=JETZT, last_reported=JETZT,
                                             attributes=dict(alt.attributes) if alt else {})
        if not unterwegs:
            self.verbund.gemeldet.pop(eid, None)
        return alt

    def aendern(self, eid, wert, ctx):
        alt = self._setzen(eid, wert, ctx)
        self.verbund._zustand(types.SimpleNamespace(data={"entity_id": eid, "old_state": alt, "new_state": self.st[eid]}))  # noqa: SLF001

    async def _dienst(self, domain, dienst, daten, blocking=True, context=None):
        self.dienste.append((f"{domain}.{dienst}", daten.get("entity_id"), context))
        if domain in ("input_boolean", "number", "input_number", "input_select", "select", "input_text"):
            wert = daten.get("value", daten.get("option", "on" if dienst.endswith("_on") else "off"))
            self.aendern(daten["entity_id"], str(wert), context)

    async def fertig(self):
        for _ in range(50):
            await asyncio.sleep(0)
        assert not self.t.beschaeftigt

    def reserve(self):
        """Hat ein Lauf die Reserve zurückgestellt (echt oder gedacht)?"""
        s = self.verbund.schatten.get(self.r.reserve)
        return float(s.zustand if s else self.st[self.r.reserve].state) == 5


@unittest.skipIf(sys.version_info < (3, 11), "asyncio.timeout im Treiber: ab Python 3.11 (Home Assistant 2024.11: 3.12)")
class EigenesAusschalten(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for p in (mock.patch.object(T, "Context", Context), mock.patch.object(T.dt_util, "now", lambda: JETZT, create=True),
                  mock.patch.object(T.dt_util, "utcnow", lambda: JETZT, create=True)):
            p.start()
            self.addCleanup(p.stop)

    async def test_eigenes_zaehlt_nicht(self):
        """„Halten bis“ zu nah: Der Start schaltet selbst wieder aus. Steht noch die Reserve vom Halten davor, stellt er sie selbst zurück
        (1.x B-271) – einmal, das eigene Ausschalten zählt nicht als fremdes. Ohne gemerkten Wert bleibt sie, wie sie ist."""
        sleep = asyncio.sleep
        for vorher, zurueck in (("5", True), ("0", False)):
            with self.subTest(vorher=vorher), mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):  # 20 s nach dem Moduswechsel
                a = Anlage("aktiv")
                a._setzen(a.r.vorher, vorher, Context())  # noqa: SLF001
                a.aendern(a.r.halten, "on", Context(user_id="ich"))
                await a.fertig()
                aus, = [c for d, e, c in a.dienste if (d, e) == ("input_boolean.turn_off", a.r.halten)]
                self.assertEqual((a.st[a.r.halten].state, aus.parent_id), ("off", "2.0"))
                self.assertIn(aus.id, a.t.eigene)
                self.assertEqual((a.reserve(), [e for _d, e, _c in a.dienste].count(a.r.reserve)), (zurueck, int(zurueck)))

    async def test_andere_funktion_zaehlt(self):
        """Derselbe ``parent_id``, aber nicht unser Lauf: Die Reserve geht gleich zurück."""
        for wer, ctx in (("Knopf", Context(parent_id="2.0")), ("Automation", Context(parent_id="x")), ("Person", Context(user_id="ich")),
                         ("Gerät", Context())):
            with self.subTest(wer):
                a = Anlage("aktiv")
                a._setzen(a.r.halten, "on", Context())  # noqa: SLF001
                a.aendern(a.r.halten, "off", ctx)
                await a.fertig()
                self.assertTrue(a.reserve())

    async def test_im_schatten(self):
        sleep = asyncio.sleep
        for vorher, zurueck in (("5", True), ("0", False)):
            with self.subTest(vorher=vorher), mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
                a = Anlage("beobachten")
                a._setzen(a.r.vorher, vorher, Context())  # noqa: SLF001
                a.aendern(a.r.halten, "on", Context(user_id="ich"))
                await a.fertig()
                self.assertEqual((a.verbund.schatten[a.r.halten].zustand, a.reserve(), a.dienste), ("off", zurueck, []))
        b = Anlage("beobachten")
        b._setzen(b.r.halten, "on", Context())  # noqa: SLF001
        b.verbund.schatten_zustand(object(), b.r.halten, "off")  # ein anderer beobachtender Ablauf
        await b.fertig()
        self.assertEqual((b.reserve(), b.dienste), (True, []))

    async def test_waehrend_ein_ende_laeuft(self):
        """„Entladen“ gewählt, und eine Automation schaltet aus, während das Ende noch wartet: Die Reserve geht nur einmal zurück."""
        a = Anlage("aktiv")
        a._setzen(a.r.halten, "on", Context())  # noqa: SLF001
        a._setzen(a.r.modus, "Laden aus Netz", Context())  # noqa: SLF001
        a._setzen(a.r.steuermodus, "discharge_to_grid", Context())  # noqa: SLF001
        sleep = asyncio.sleep
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):  # die 20 s Pause nach dem Moduswechsel
            a.aendern(a.r.modus, "Entladen", Context(user_id="ich"))
            self.assertTrue(a.t.welt.laeuft())
            a.aendern(a.r.halten, "off", Context(parent_id="x"))
            await a.fertig()
        self.assertEqual((a.reserve(), [e for _d, e, _c in a.dienste].count(a.r.reserve)), (True, 1))

    async def test_schnappschuss(self):
        """Was der Kern vom Treiber erfährt."""
        a = Anlage("aktiv")
        w = a.t.welt
        self.assertEqual((w.kontext(None), w.kontext("input_boolean.fehlt"), w.eigen(None), w.laeuft()), (None, None, False, False))
        self.assertEqual(w.kontext(a.r.modus), a.st[a.r.modus].context.id)
        for i in range(30):
            await a.t._aufruf(ST.B.A.Aufruf("script.x"), Context())  # noqa: SLF001
        self.assertEqual(len(a.t.eigene), 20)
        ctx, davor = Context(), a.t.eigene[-1]
        for _ in range(30):  # viele Aufrufe eines Laufs verdrängen die Läufe davor nicht
            await a.t._aufruf(ST.B.A.Aufruf("script.x"), ctx)  # noqa: SLF001
        self.assertEqual([k in a.t.eigene for k in (davor, ctx.id)], [True, True])


@unittest.skipIf(sys.version_info < (3, 11), "asyncio.timeout im Treiber: ab Python 3.11 (Home Assistant 2024.11: 3.12)")
class GescheiterterStart(unittest.IsolatedAsyncioTestCase):
    """1.x B-277: Der Start schaltet selbst aus. Misslingt dabei das Zurückstellen, versucht es der Lauf dahinter noch einmal, warnt aber nicht
    noch einmal. ``einschalten`` und ``folge`` sagen dem Kern, ob das Ausschalten auf genau dieses Einschalten zurückgeht."""

    def setUp(self):
        for p in (mock.patch.object(T, "Context", Context), mock.patch.object(T.dt_util, "now", lambda: JETZT, create=True),
                  mock.patch.object(T.dt_util, "utcnow", lambda: JETZT, create=True)):
            p.start()
            self.addCleanup(p.stop)

    async def _start(self, a, verloren):
        """Einschalten; die ersten ``verloren`` Schreibversuche der Reserve kommen nicht an. Gibt die Meldungen zurück."""
        meldungen, dienst, offen, sleep = [], a.hass.services.async_call, [verloren], asyncio.sleep

        async def schreiben(domain, name, daten, blocking=True, context=None):
            if domain == "number" and offen[0]:
                offen[0] -= 1
                a.dienste.append((f"{domain}.{name}", daten.get("entity_id"), context))
                return
            await dienst(domain, name, daten, blocking, context)

        async def melde(m):
            meldungen.append((m.anlass, m.text))
        a.hass.services.async_call, a.t._melde = schreiben, melde  # noqa: SLF001
        warte = a.t._warte  # noqa: SLF001

        async def kurz(bedingung, _frist):
            return await warte(bedingung, 0.02)
        a.t._warte = kurz  # noqa: SLF001
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
            a.aendern(a.r.halten, "on", Context(user_id="ich"))
            for _ in range(100):
                await sleep(0.005)
                if not a.t.beschaeftigt:
                    break
        self.assertFalse(a.t.beschaeftigt)
        return meldungen

    async def test_eine_warnung(self):
        for verloren, soll in ((0, ["fehler"]), (1, ["fehler", "ende"]), (2, ["fehler"])):
            with self.subTest(verloren=verloren):
                a = Anlage("aktiv")
                meldungen = await self._start(a, verloren)
                self.assertEqual([m for m, _t in meldungen], soll, meldungen)
                self.assertEqual([d for d, e, _c in a.dienste].count("number.set_value"), min(verloren, 1) + 1)
                self.assertEqual((a.st[a.r.halten].state, a.reserve()), ("off", verloren < 2))
                if verloren == 1:
                    self.assertIn("nachträglich", meldungen[1][1])

    async def test_gewaehltes_laden_bleibt(self):
        """„Laden aus Netz“, das nicht dieser Start gewählt hat, bleibt – das von diesem Start endet mit ihm."""
        a = Anlage("aktiv")
        w, t = a.t.welt, a.t
        a.aendern("input_boolean.fremd", "on", Context())
        an = Context(user_id="ich")
        a._setzen(a.r.halten, "on", an)  # noqa: SLF001
        t.eingeschaltet = an.id
        self.assertEqual(w.einschalten(), an.id)
        lauf = Context(parent_id="2.0")
        t.starts[lauf.id] = an.id
        for wer, ctx, soll in (("dieser Start", lauf, True), ("eine Automation, die darauf reagiert", Context(parent_id=an.id), True),
                               ("eine andere Funktion von 2.0", Context(parent_id="2.0"), False), ("eine Person", Context(user_id="ich"), False),
                               ("eine andere Automation", Context(parent_id="x"), False)):
            a._setzen(a.r.modus, "Laden aus Netz", ctx)  # noqa: SLF001
            self.assertEqual((wer, w.folge(a.r.modus, an.id)), (wer, soll))
        self.assertEqual([w.folge(a.r.modus, None), w.folge("sensor.fehlt", an.id), w.folge(None, an.id)], [False] * 3)

    async def test_letztes_einschalten(self):
        """Es zählt genau das Einschalten vor dem Ausschalten, nicht irgendeines davor."""
        a = Anlage("aktiv")
        a.t.kern = None  # nichts auslösen
        kern = H.LH.LadenHalten(a.r)
        erstes, zweites = Context(user_id="ich"), Context(parent_id="x")
        for kontext, stand, soll in ((erstes, "on", erstes), (Context(), "off", erstes), (zweites, "on", zweites), (Context(), "unavailable", zweites)):
            with mock.patch.object(H.LadenHaltenTreiber.__mro__[1], "verarbeiten", lambda *_a: None):
                a.t.kern = kern
                a.aendern(a.r.halten, stand, kontext)
            self.assertEqual(a.t.eingeschaltet, soll.id)
        a._setzen(a.r.halten, "on", erstes)  # noqa: SLF001 – neu eingehängt, während es schon läuft
        a.t._kern_setzen(kern)  # noqa: SLF001
        self.assertEqual(a.t.eingeschaltet, erstes.id)
        a._setzen(a.r.halten, "off", erstes)  # noqa: SLF001
        a.t._kern_setzen(kern)  # noqa: SLF001
        self.assertIsNone(a.t.eingeschaltet)

    async def test_beobachten(self):
        """Im Probelauf steht das Ausschalten nur im Schatten: Auch da geht es auf den Start zurück."""
        a = Anlage("beobachten")
        gesehen, schnappschuss = [], a.t.kern.schnappschuss

        def mit(w, x):
            y = schnappschuss(w, x)
            if x.id == "aus":
                gesehen.append((y.daten.vom_start, y.daten.eigen))
            return y
        a.t.kern.schnappschuss = mit
        self.assertEqual([m for m, _t in await self._start(a, 0)], ["fehler"])
        self.assertEqual((gesehen, a.reserve(), a.dienste), ([(True, True)], True, []))
        # ein anderer beobachtender Ablauf schaltet ein und wieder aus: keine Folge des Einschaltens
        b = Anlage("beobachten")
        anderer = object()
        b.verbund.schatten_zustand(anderer, b.r.halten, "on")
        self.assertIsNotNone(b.t.eingeschaltet)
        self.assertFalse(b.t.welt.folge(b.r.halten, b.t.eingeschaltet))
        await asyncio.sleep(0)

    async def test_starts_begrenzt(self):
        a = Anlage("aktiv")
        for i in range(30):
            ctx = Context()
            a.t._aktuell = types.SimpleNamespace(id="an", daten=types.SimpleNamespace(einschalten=f"e{i}"))  # noqa: SLF001
            await a.t._aufruf(ST.B.A.Aufruf("script.x"), ctx)  # noqa: SLF001
        self.assertEqual((len(a.t.starts), a.t.starts[ctx.id]), (20, "e29"))


@unittest.skipIf(sys.version_info < (3, 11), "asyncio.timeout im Treiber: ab Python 3.11 (Home Assistant 2024.11: 3.12)")
class NurEinLauf(unittest.IsolatedAsyncioTestCase):
    """„e“ in den Feineinstellungen: Entladesperre nur für diesen Start (Z-150 / 1.x B-206)."""

    BIS = "2026-12-25 18:00:00"
    MIT_E = f'{{"o":90,"e":"{BIS}"}}'

    def setUp(self):
        self.uhr = JETZT
        for p in (mock.patch.object(T, "Context", Context), mock.patch.object(T.dt_util, "now", lambda: self.uhr, create=True),
                  mock.patch.object(T.dt_util, "utcnow", lambda: self.uhr, create=True)):
            p.start()
            self.addCleanup(p.stop)

    def anlage(self, wirksam):
        a = Anlage(wirksam)
        r = a.r
        for eid, wert in ((r.vorher, "0"), (r.ziel, "100"), (r.soc, "100"), (r.werte, self.MIT_E), (r.bis, self.BIS)):
            a._setzen(eid, wert, Context(user_id="ich"))  # noqa: SLF001
        a.st[r.bis].attributes["timestamp"] = (JETZT + timedelta(hours=6)).timestamp()
        a.st[r.steuermodus].attributes["options"] = ["auto", "block_discharging", "charge_from_grid"]
        a.t._kern_setzen(a.t.kern)  # noqa: SLF001 – wie beim Einhängen: Er kennt den Stand von jetzt
        return a

    async def lauf(self, a):
        sleep = asyncio.sleep
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
            a.aendern(a.r.halten, "on", Context(user_id="ich"))
            await a.fertig()

    async def test_aktiv(self):
        a = self.anlage("aktiv")
        await self.lauf(a)
        self.assertEqual([(d, e) for d, e, _c in a.dienste][:4],  # Merker gleich sichern, dann erst sperren (1.x B-251)
                         [("input_text.set_value", a.r.werte), ("input_boolean.turn_on", a.r.merker), ("homeassistant.save_persistent_states", None),
                          ("select.select_option", a.r.steuermodus)])
        self.assertEqual((a.st[a.r.werte].state, a.st[a.r.steuermodus].state, a.st[a.r.reserve].state, a.st[a.r.halten].state),
                         ('{"o":90}', "block_discharging", "50", "on"))

    async def test_aktiv_ohne_e(self):
        a = self.anlage("aktiv")
        a._setzen(a.r.werte, '{"o":90}', Context())  # noqa: SLF001
        await self.lauf(a)
        self.assertEqual((a.st[a.r.steuermodus].state, a.st[a.r.reserve].state, a.st[a.r.merker].state), ("auto", "90", "off"))
        self.assertNotIn("input_text.set_value", [d for d, _e, _c in a.dienste])

    async def test_gleich_nach_einem_ende(self):
        """1.x B-237: Der Start wartet hinter dem Ende, das die Reserve erst zurückstellt. „vorher“ und die Ladesperre zählen von da."""
        for ladesperre, soll in ((None, ("block_discharging", "5", "on")), ("on", ("auto", "90", "off"))):
            with self.subTest(ladesperre=ladesperre):
                a = self.anlage("aktiv")
                r = a.r
                a._setzen(r.halten, "on", Context())  # noqa: SLF001
                a._setzen(r.vorher, "5", Context())  # noqa: SLF001
                if ladesperre:
                    a.t._kern_setzen(H.LH.LadenHalten(replace(r, ladesperre="input_boolean.ladesperre"), a.t.kern.e))  # noqa: SLF001
                    a._setzen("input_boolean.ladesperre", "off", Context())  # noqa: SLF001
                dienst = a._dienst  # noqa: SLF001

                async def schreiben(domain, name, daten, blocking=True, context=None, a=a, r=r, dienst=dienst, ladesperre=ladesperre):
                    if domain == "number" and a.st[r.halten].state == "off":  # das Ende schreibt gerade die Reserve: wieder ein
                        self.assertEqual((a.t.welt.laeuft(), a.st[r.vorher].state), (True, "5"))
                        a.aendern(r.halten, "on", Context(user_id="ich"))
                        if ladesperre:
                            a.aendern("input_boolean.ladesperre", ladesperre, Context(user_id="ich"))
                    await dienst(domain, name, daten, blocking, context)

                fristen = []

                async def warte(bedingung, frist, fristen=fristen):  # ohne echte Wartezeit
                    fristen.append(frist)
                    return bedingung()

                a.hass.services.async_call, a.t._warte = schreiben, warte  # noqa: SLF001
                sleep = asyncio.sleep
                with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
                    a.aendern(r.halten, "off", Context(user_id="ich"))
                    await a.fertig()
                self.assertEqual((a.st[r.steuermodus].state, a.st[r.reserve].state, a.st[r.merker].state), soll)
                self.assertEqual((a.st[r.halten].state, 20 in fristen), ("on", not ladesperre))  # 20 s Abstand nur vor der Sperre

    def gedacht(self, a):
        return {k: s.zustand for k, s in a.verbund.schatten.items()}

    async def beobachtet(self, reihenfolge, davor=(), kuerzt=False, aufschub=0):
        """Die alte Automation steuert, 2.0 sieht zu. ``reihenfolge``: „2.0 zuerst“; „alte zuerst“ (ältere Fassungen: Ereignisse sofort, das
        des Einschaltens zuletzt); „hinten an“ (neuere: Alles steht schon da, die Ereignisse kommen der Reihe nach)."""
        a = self.anlage("beobachten")
        a.t.alte = lambda: ["automation.alte"]
        r = a.r
        for eid, wert in davor:
            a.aendern(eid, wert, Context())
        ein = Context(user_id="ich")
        alte = Context(parent_id=ein.id)
        antwort = [(r.werte, '{"o":90}'), (r.merker, "on"), (r.steuermodus, "block_discharging")]
        if kuerzt:  # „Halten bis“ liegt hinter der Höchstdauer: Sie stellt es vor dem Merker zurück
            antwort.insert(1, (r.bis, "2026-12-25 16:00:00"))
        melde = lambda eid, alt, neu: a.verbund._zustand(types.SimpleNamespace(  # noqa: E731, SLF001
            data={"entity_id": eid, "old_state": alt, "new_state": neu}))
        sleep = asyncio.sleep
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
            if reihenfolge == "2.0 zuerst":
                a.aendern(r.halten, "on", ein)
                await sleep(0)
                for eid, wert in antwort:
                    a.aendern(eid, wert, alte)
            else:
                alt = a._setzen(r.halten, "on", ein, unterwegs=True)  # noqa: SLF001
                offen = [(r.halten, alt, a.st[r.halten])]
                for eid, wert in antwort:
                    alt = a._setzen(eid, wert, alte, unterwegs=True)  # noqa: SLF001
                    offen.append((eid, alt, a.st[eid]))
                if reihenfolge == "alte zuerst":
                    offen = [*offen[1:], offen[0]]
                for x in offen:
                    melde(*x)
                    for _ in range(aufschub):
                        await sleep(0)
            await a.fertig()
        return a

    async def test_beobachten(self):
        """Schreibt nichts, denkt aber dasselbe – gleich wer schneller war."""
        for reihenfolge in ("2.0 zuerst", "alte zuerst", "hinten an"):
            for aufschub, kuerzt in ((0, False), (1, False), (3, False), (0, True), (1, True)):
                with self.subTest(reihenfolge, aufschub=aufschub, kuerzt=kuerzt):
                    texte = []
                    with mock.patch.object(T, "async_log_entry", lambda _h, _n, text, *_a: texte.append(text)):
                        a = await self.beobachtet(reihenfolge, kuerzt=kuerzt, aufschub=aufschub)
                    self.assertEqual(a.dienste, [])
                    self.assertEqual([t.split("–")[1].strip()[:42] for t in texte if t.startswith("Nur beobachten")],
                                     ['würde input_text.werte auf „{"o":90}“ stel', "würde input_boolean.merker auf „an“ stelle",
                                      "würde select.steuermodus auf „block_discha", "würde melden: Akku"])
                    self.assertIn("Entladen gesperrt", texte[-1])
                    w = a.t.welt  # danach gilt wieder, was dasteht oder gedacht ist
                    self.assertEqual([w.zustand(e) for e in (a.r.werte, a.r.merker, a.r.steuermodus, a.r.reserve)], ['{"o":90}', "on", "block_discharging", "50"])

    async def test_beobachten_ohne_alte(self):
        """Niemand sonst steuert (die alte Automation ist weg, die Stufe steht auf „Nur beobachten“)."""
        a = self.anlage("beobachten")
        await self.lauf(a)
        g = {k: s.zustand for k, s in a.verbund.schatten.items()}
        self.assertEqual((a.dienste, g.get(a.r.steuermodus), g.get(a.r.merker), g.get(a.r.reserve), g[a.r.werte]),
                         ([], "block_discharging", "on", None, '{"o":90}'))

    async def test_beobachten_alte_sperre(self):
        """Der Merker stand schon VOR dem Start: Das ist wirklich die Sperre vom letzten Lauf. Sie zählt weiter."""
        for reihenfolge in ("alte zuerst", "hinten an"):
            with self.subTest(reihenfolge):
                r = self.anlage("beobachten").r
                texte = []
                with mock.patch.object(T, "async_log_entry", lambda _h, _n, text, *_a: texte.append(text)):
                    await self.beobachtet(reihenfolge, davor=((r.werte, "{}"), (r.steuermodus, "block_discharging"), (r.merker, "on")))
                self.assertTrue(texte[0].endswith("würde select.steuermodus auf „auto“ stellen"), texte)

    async def test_sicht_des_starts(self):
        """``zustand`` im Lauf des Starts: der Stand vor der Antwort der alten Automation, dann das Gedachte; außerhalb zählt, was zuletzt
        gemeldet wurde."""
        a = self.anlage("beobachten")
        a.t.alte = lambda: ["automation.alte"]
        r, w = a.r, a.t.welt
        sicht = lambda eid: contextvars.copy_context().run(lambda: (H._START.set(True), w.zustand(eid))[1])  # noqa: E731, SLF001
        ein = Context(user_id="ich")
        alte = Context(parent_id=ein.id)
        a._setzen(r.halten, "on", ein)  # noqa: SLF001
        for wert in ("60", "90"):  # sie schreibt zweimal
            a.aendern(r.reserve, wert, alte)
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("50", "90"))
        a.verbund.schatten_zustand(a.t, r.reserve, "95.0")  # das denkt der Start
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("95.0", "95.0"))
        a.aendern(r.reserve, "80", alte)  # noch einmal die alte: Der Schatten fällt, für den Start bleibt sein Gedachtes
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("95.0", "80"))
        a.aendern(r.reserve, "70", Context(parent_id="x"))  # eine andere Automation: gilt für alle
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("70", "70"))
        # Gedachtes eines anderen Ablaufs, das wieder wegfällt, gilt nicht weiter
        andere = types.SimpleNamespace()
        a.verbund.schatten_zustand(andere, r.ziel, "70")
        self.assertEqual(sicht(r.ziel), "70")
        a.verbund.schatten_weg(andere)
        self.assertEqual(sicht(r.ziel), "100")
        # nächster Start: der Stand vor ihm, nicht der vor dem letzten – auch wenn das Ereignis noch unterwegs ist
        ein = Context(user_id="ich")
        a._setzen(r.halten, "on", ein)  # noqa: SLF001
        alt = a._setzen(r.reserve, "90", Context(parent_id=ein.id), unterwegs=True)  # noqa: SLF001
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("70", "70"))
        a.verbund._zustand(types.SimpleNamespace(data={"entity_id": r.reserve, "old_state": alt, "new_state": a.st[r.reserve]}))  # noqa: SLF001
        self.assertEqual((sicht(r.reserve), w.zustand(r.reserve)), ("70", "90"))
        self.assertEqual((sicht("sensor.fehlt"), sicht(None)), ("unknown", "unknown"))

    async def test_nach_dem_start_gilt_was_dasteht(self):
        """Ein Auslöser, der während des Starts kommt, läuft danach im selben Task: Er sieht wieder, was dasteht."""
        a = self.anlage("beobachten")
        gesehen = []
        lauf = a.t.kern.lauf

        def merken(w, x):
            gesehen.append((x.id, w.zustand(a.r.merker)))
            if x.id == "an":
                a.t.feuern(ST.B.A.Ausloeser("ziel", a.r.ziel))
            yield from (lauf(w, x) if x.id == "aus" else ())
        ein = Context(user_id="ich")
        alt = a._setzen(a.r.halten, "on", ein)  # noqa: SLF001
        a._setzen(a.r.merker, "on", Context(parent_id=ein.id))  # noqa: SLF001
        with mock.patch.object(a.t.kern, "lauf", merken):
            a.verbund._zustand(types.SimpleNamespace(data={"entity_id": a.r.halten, "old_state": alt, "new_state": a.st[a.r.halten]}))  # noqa: SLF001
            await a.fertig()
        self.assertEqual(gesehen, [("an", "off"), ("ziel", "on")])
        self.assertFalse(H._START.get())  # noqa: SLF001

    async def test_beobachten_andere_aenderung(self):
        """Nur was auf das Einschalten hin kam, bleibt außen vor: Nimmt die Karte „e“ zurück oder ändert eine andere Automation etwas, gilt das."""
        for wer, neu, reserve in (("Karte (Abbruch)", '{"o":90}', "90.0"), ("andere Automation", self.MIT_E.replace("90", "80"), None)):
            with self.subTest(wer):
                a = self.anlage("beobachten")
                a.aendern(a.r.werte, neu, Context(user_id="ich") if reserve else Context(parent_id="x"))
                await self.lauf(a)
                g = {k: s.zustand for k, s in a.verbund.schatten.items()}
                self.assertEqual((g.get(a.r.reserve), g.get(a.r.steuermodus)), (reserve, None if reserve else "block_discharging"))

    async def test_aktiv_nimmt_nur_was_dasteht(self):
        """Mit „Aktiv“ zählt allein, was in Home Assistant steht."""
        a = self.anlage("aktiv")
        ein = Context(user_id="ich")
        alt = a._setzen(a.r.halten, "on", ein)  # noqa: SLF001
        a.aendern(a.r.werte, '{"o":90}', Context(parent_id=ein.id))
        sleep = asyncio.sleep
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
            a.verbund._zustand(types.SimpleNamespace(data={"entity_id": a.r.halten, "old_state": alt, "new_state": a.st[a.r.halten]}))  # noqa: SLF001
            await a.fertig()
        self.assertEqual((a.st[a.r.steuermodus].state, a.st[a.r.reserve].state), ("auto", "90"))

    def test_felder_fuer_die_karte(self):
        """„reserve_max“, „sperre“, „ausfall“ wie im Treiber gelesen; die Karte prüft auf ganze Zahl bzw. echtes ``true``."""
        self.assertEqual(H.halten_felder({}), {"reserve_max": 95, "sperre": False, "ausfall": False})
        self.assertEqual(H.halten_felder({"lh_reserve_max": 100.0, "lh_sperre": True, "lh_backup": ["binary_sensor.x"]}),
                         {"reserve_max": 100, "sperre": True, "ausfall": True})
        self.assertEqual([H.halten_felder({"lh_reserve_max": x})["reserve_max"] for x in (20, 80.9, "90", None, "x", 130)], [50, 80, 90, 95, 95, 100])
        self.assertIs(H.halten_felder({"lh_netzstatus": "sensor.netz"})["ausfall"], True)
        self.assertIs(H.halten_felder({"lh_backup": [], "lh_netzstatus": " "})["ausfall"], False)
        self.assertIs(type(H.halten_felder({"lh_reserve_max": 80.0})["reserve_max"]), int)


if __name__ == "__main__":
    unittest.main()
