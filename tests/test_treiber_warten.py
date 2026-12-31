"""Warten auf einen Zustand (``Treiber._warte``) wie ``wait_template`` in Home Assistant (Z-237).

Home Assistant prüft im Ereignis selbst, und einmal erfüllt bleibt erfüllt. Prüfte 2.0 erst, wenn der Lauf wieder drankommt, konnte
eine andere Funktion den Steuermodus schon weitergestellt haben: Die Akku-Steuerung sah ihr „auto“ dann nie und schrieb es noch
einmal, über die Lade-Bremse hinweg.

    python3 -m unittest discover -s tests -p "test_treiber_warten.py" -v
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_sprache_treiber as TT  # noqa: E402 – lädt die Treiber mit nachgestelltem Home Assistant

LAUF: ContextVar[bool] = ContextVar("lauf", default=False)


class WartenTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.modus = "charge_from_grid"

    def _treiber(self):
        t = object.__new__(TT.T.Treiber)
        t.hass = SimpleNamespace(loop=asyncio.get_running_loop())
        t._wach = set()  # noqa: SLF001
        return t

    def _stellen(self, modus: str, *treiber) -> None:
        """Neuer Zustand, und alle erfahren es im selben Ereignis (``Verbund._zustand``)."""
        self.modus = modus
        for t in treiber:
            t._wecken()  # noqa: SLF001

    async def _warten(self, t, modus: str = "auto", timeout: float = 5):
        aufgabe = asyncio.ensure_future(t._warte(lambda: self.modus == modus, timeout))  # noqa: SLF001
        await asyncio.sleep(0)
        return aufgabe

    async def test_andere_funktion_stellt_gleich_weiter(self) -> None:
        bremse, steuerung = self._treiber(), self._treiber()

        async def bremsen() -> None:
            await bremse._warte(lambda: self.modus == "auto", 5)  # noqa: SLF001
            self._stellen("pv_charge_limit", bremse, steuerung)

        lauf = asyncio.ensure_future(bremsen())  # wartet zuerst und kommt darum zuerst dran
        await asyncio.sleep(0)
        aufgabe = await self._warten(steuerung)
        self._stellen("auto", bremse, steuerung)
        self.assertTrue(await asyncio.wait_for(aufgabe, 1))
        await lauf
        self.assertEqual(self.modus, "pv_charge_limit")
        self.assertEqual((bremse._wach, steuerung._wach), (set(), set()))  # noqa: SLF001

    async def test_ohne_treffer_laeuft_die_zeit_ab(self) -> None:
        t = self._treiber()
        aufgabe = await self._warten(t, timeout=0.05)
        self._stellen("block_charging", t)
        self.assertFalse(await aufgabe)
        self.assertEqual(t._wach, set())  # noqa: SLF001
        self.assertFalse(await t._warte(lambda: False, 0))  # noqa: SLF001

    async def test_gleich_erfuellt(self) -> None:
        self.assertTrue(await self._treiber()._warte(lambda: True, 0))  # noqa: SLF001

    async def test_bedingung_sieht_den_lauf(self) -> None:
        """Laden & Halten merkt sich im Lauf, dass gerade eingeschaltet wird (``halten._START``). Das Ereignis weiß davon nichts."""
        t, gesehen = self._treiber(), []

        async def lauf() -> bool:
            LAUF.set(True)
            return await t._warte(lambda: gesehen.append(LAUF.get()) or self.modus == "auto", 5)  # noqa: SLF001

        aufgabe = asyncio.ensure_future(lauf())
        await asyncio.sleep(0)
        self._stellen("block_charging", t)
        self._stellen("auto", t)
        self.assertTrue(await aufgabe)
        self.assertEqual(gesehen, [True] * 3)

    async def test_fehler_landet_im_lauf(self) -> None:
        t, andere = self._treiber(), self._treiber()

        def kaputt() -> bool:
            if self.modus == "auto":
                raise ValueError("kaputt")
            return False

        aufgabe = asyncio.ensure_future(t._warte(kaputt, 5))  # noqa: SLF001
        gut = await self._warten(andere)
        self._stellen("auto", t, andere)
        with self.assertRaisesRegex(ValueError, "kaputt"):
            await aufgabe
        self.assertTrue(await gut)

    async def test_abgebrochen(self) -> None:
        t = self._treiber()
        aufgabe = await self._warten(t)
        aufgabe.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await aufgabe
        self._stellen("auto", t)
        self.assertEqual(t._wach, set())  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
