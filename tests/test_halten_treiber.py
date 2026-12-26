"""Wer hat „Laden & Halten“ ausgeschaltet (halten.py, B-187)? Das eigene Ausschalten zählt nicht, das einer anderen Funktion von 2.0
(gleiche ``parent_id``, etwa der Knopf „Jetzt beenden“) schon – echt und im Schatten von „Nur beobachten“.
Dazu „Entladesperre nur für einen Lauf“ (Z-150 / 1.x B-206): „e“ in den Feineinstellungen und was die Karte dazu erfährt.
Treiber und Kern sind echt, Home Assistant ist nachgestellt; den Ablauf selbst prüft dev/s1/halten_s1.py.

    python3 -m unittest discover -s tests -p "test_halten_treiber.py" -v
"""

from __future__ import annotations

import asyncio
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

    def _setzen(self, eid, wert, ctx):
        alt = self.st.get(eid)
        self.st[eid] = types.SimpleNamespace(state=wert, name=eid, context=ctx, last_changed=JETZT, last_reported=JETZT,
                                             attributes=dict(alt.attributes) if alt else {})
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
        """„Halten bis“ zu nah: Der Start schaltet selbst wieder aus, die gemerkte Reserve bleibt, wie sie ist (wie 1.x)."""
        a = Anlage("aktiv")
        a.aendern(a.r.halten, "on", Context(user_id="ich"))
        await a.fertig()
        aus, = [c for d, e, c in a.dienste if (d, e) == ("input_boolean.turn_off", a.r.halten)]
        self.assertEqual((a.st[a.r.halten].state, aus.parent_id), ("off", "2.0"))
        self.assertIn(aus.id, a.t.eigene)
        self.assertFalse(a.reserve())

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
        a = Anlage("beobachten")
        a.aendern(a.r.halten, "on", Context(user_id="ich"))
        await a.fertig()
        self.assertEqual((a.verbund.schatten[a.r.halten].zustand, a.reserve(), a.dienste), ("off", False, []))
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
        return a

    async def lauf(self, a):
        sleep = asyncio.sleep
        with mock.patch.object(asyncio, "sleep", lambda _s: sleep(0)):
            a.aendern(a.r.halten, "on", Context(user_id="ich"))
            await a.fertig()

    async def test_aktiv(self):
        a = self.anlage("aktiv")
        await self.lauf(a)
        self.assertEqual([(d, e) for d, e, _c in a.dienste][:3],
                         [("input_text.set_value", a.r.werte), ("input_boolean.turn_on", a.r.merker), ("select.select_option", a.r.steuermodus)])
        self.assertEqual((a.st[a.r.werte].state, a.st[a.r.steuermodus].state, a.st[a.r.reserve].state, a.st[a.r.halten].state),
                         ('{"o":90}', "block_discharging", "50", "on"))

    async def test_aktiv_ohne_e(self):
        a = self.anlage("aktiv")
        a._setzen(a.r.werte, '{"o":90}', Context())  # noqa: SLF001
        await self.lauf(a)
        self.assertEqual((a.st[a.r.steuermodus].state, a.st[a.r.reserve].state, a.st[a.r.merker].state), ("auto", "90", "off"))
        self.assertNotIn("input_text.set_value", [d for d, _e, _c in a.dienste])

    def gedacht(self, a):
        return {k: s.zustand for k, s in a.verbund.schatten.items()}

    async def test_beobachten(self):
        """Schreibt nichts, denkt aber dasselbe – auch wenn die alte Automation „e“ schon herausgenommen hat, bevor 2.0 den Start sieht."""
        for wer, warten, eltern, gesperrt in (("noch da", 0, None, True), ("alte Automation", 0, "x", True), ("alte Automation, zu lange her", 4, "x", False),
                                              ("Karte (Abbruch)", 0, "", False)):
            with self.subTest(wer):
                self.uhr = JETZT
                a = self.anlage("beobachten")
                if eltern is not None:
                    a.aendern(a.r.werte, '{"o":90}', Context(user_id="ich", parent_id=eltern or None))
                    self.uhr = JETZT + timedelta(seconds=warten)
                await self.lauf(a)
                g = self.gedacht(a)
                self.assertEqual(a.dienste, [])
                self.assertEqual((g.get(a.r.steuermodus), g.get(a.r.merker), g.get(a.r.reserve)),
                                 ("block_discharging", "on", None) if gesperrt else (None, None, "90.0"))
                self.assertEqual(g.get(a.r.werte), '{"o":90}' if gesperrt else None)
                self.assertEqual(a.t.welt.zustand(a.r.werte), '{"o":90}')  # auch in den Sekunden danach: nur für einen Start

    async def test_beobachten_andere_aenderung(self):
        """Eine Automation ändert etwas anderes, „e“ bleibt: Es gilt, was jetzt dasteht."""
        a = self.anlage("beobachten")
        a.aendern(a.r.werte, self.MIT_E.replace("90", "80"), Context(parent_id="x"))
        await self.lauf(a)
        self.assertEqual((self.gedacht(a)[a.r.werte], self.gedacht(a)[a.r.steuermodus]), ('{"o":80}', "block_discharging"))

    async def test_aktiv_nimmt_nur_was_dasteht(self):
        """Mit „Aktiv“ zählt allein, was in Home Assistant steht."""
        a = self.anlage("aktiv")
        a.aendern(a.r.werte, '{"o":90}', Context(parent_id="x"))
        await self.lauf(a)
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
