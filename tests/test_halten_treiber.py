"""Wer hat „Laden & Halten“ ausgeschaltet (halten.py, B-187)? Das eigene Ausschalten zählt nicht, das einer anderen Funktion von 2.0
(gleiche ``parent_id``, etwa der Knopf „Jetzt beenden“) schon – echt und im Schatten von „Nur beobachten“.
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
            ziel="input_number.ziel", soc="sensor.soc", reserve="number.reserve", steuermodus="select.steuermodus", merker="input_boolean.merker")
        self.t._kern_setzen(H.LH.LadenHalten(rollen, H.halten_einstellungen({}, "de")))  # noqa: SLF001
        self.r = r = self.t.kern.r
        for eid, wert in ((r.halten, "off"), (r.vorher, "5"), (r.modus, "Automatik"), (r.ziel, "50"), (r.soc, "60"), (r.reserve, "50"),
                          (r.steuermodus, "auto"), (r.merker, "off"), (r.bis, "2026-12-25 12:02:00")):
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
        if domain in ("input_boolean", "number", "input_number", "input_select", "select"):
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


if __name__ == "__main__":
    unittest.main()
