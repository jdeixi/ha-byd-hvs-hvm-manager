"""Vollladen über einen Kostal oder SMA (Z-218): ``vollladen_wr.WrVollladen`` mit dem echten Schreib-Takt gegen die Nachbauten.

Der Prüfstand ist der aus ``test_wr_steuern``. Wächter und Akku-Steuerung sind hier nur nachgestellt (``laedt``); ihre eigenen
Tests stehen in ``test_vollladen_ohne_steuerung``. Was zusammen in Home Assistant geschieht, prüft dev/steuern_vollladen_ha.mjs.

    python3 -m unittest discover -s tests -p "test_vollladen_wr.py" -v
"""

from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_wr_steuern as B  # noqa: E402
from test_wr_steuern import (  # noqa: E402
    AKKU_STEUERUNG, AUTO, BEENDEN, H_AUTO, H_LADEN, HELFER, LADEN, SCHNELL, SOC, TYPEN, Anlage, Context, bis, faelle)

M = B.M
VR = B._MODULE.get(f"{B._PAKET}.vollladen_wr")
VW = B._MODULE.get(f"{B._PAKET}.vollladen_wr_kern")
EINGRIFF, ZIEL, ZELLE = "input_boolean.akku_vollladen_eingriff", "input_number.akku_ziel", "sensor.zelle_max"
R = types.SimpleNamespace(eingriff=EINGRIFF, ziel=ZIEL, soc=SOC, zelle_max=ZELLE, modus=HELFER)
AB = datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc)
VOLL = {"wr_steuern_voll": True}


def anlage(typ, **kw):
    return Anlage(typ, **{"stufe": "aktiv", "options": VOLL, "werte": SCHNELL, **kw})


def waechter(a, stufe="aktiv"):
    """Der Wächter, so weit ihn ``WrVollladen`` ansieht, und die Akku-Steuerung: Sie folgt dem Akku-Modus."""
    a.voll_stufe = stufe
    a.entry.runtime_data.vollladen = types.SimpleNamespace(kern=types.SimpleNamespace(r=R), wirksam=lambda: a.voll_stufe)
    for eid, wert in ((EINGRIFF, "off"), (ZIEL, "80.0"), (ZELLE, "3.35")):
        a.hass.states.async_set(eid, wert)

    async def folgen(ev):
        if ev.data["entity_id"] == HELFER and ev.data["new_state"].state == H_AUTO:
            await a.steuern.async_modus(AUTO, Context(parent_id=AKKU_STEUERUNG))
    a.hass.bus.async_listen("state_changed", folgen)


def aus(a):
    a.hass.states.async_set(HELFER, H_AUTO)
    a.hass.states.async_set(EINGRIFF, "off")
    a.steuern.voll.aufgeraeumt()


async def befehlen(a):
    ctx = Context(parent_id=AKKU_STEUERUNG)
    await a.steuern.async_modus(LADEN, ctx)
    await a.steuern.async_leistung("netz_laden", 1500, ctx)


async def laedt(a, soc=60, hand=False, lauf=True, ziel="100.0"):
    """Das Vollladen läuft: Eingriff an, Ziel 100, Akku-Modus auf Laden, der Befehl steht am Gerät."""
    waechter(a)
    a.ladestand(soc)
    a.hass.states.async_set(ZIEL, ziel)
    if lauf:
        a.steuern.voll.beginnt(hand)
    a.hass.states.async_set(EINGRIFF, "on")
    a.hass.states.async_set(HELFER, H_LADEN)
    await a.laeuft_schon(LADEN, 1500, Context(parent_id=AKKU_STEUERUNG))


async def runden(a, n=3):
    """Warten, bis der Takt so oft gelesen hat."""
    zahl = [0]
    original = a.takt.runde

    def gezaehlt(*args):
        zahl[0] += 1
        return original(*args)
    a.takt.runde = gezaehlt
    try:
        await bis(lambda: zahl[0] >= n, f"{n} Runden", a)
    finally:
        del a.takt.runde


class Fall(B.Fall):
    KURZ = {"STILL_S": 0.5, "ZELLE_WEG_S": 0.6}

    def setUp(self):
        for wer, name, wert in (*((VW, n, w) for n, w in self.KURZ.items()),
                                (VR, "get_astral_event_next", lambda _h, _was, ab: ab + timedelta(hours=self.STUNDEN))):
            p = mock.patch.object(wer, name, wert)
            p.start()
            self.addCleanup(p.stop)

    STUNDEN = 6

    def laeuft(self, a):
        self.assertEqual((a.takt.modus, a.takt.zustand, a.takt.sperre), (LADEN, "steuert", None), a.stand())
        self.assertEqual(a.hass.states.get(HELFER).state, H_LADEN)

    async def sauber_zu_ende(self, a):
        """2.0 stellte den Akku-Modus zurück, der Befehl ist weg, nichts ist gesperrt und nichts gemeldet."""
        ende = BEENDEN[a.typ]
        await bis(lambda: a.nb.folge[-len(ende):] == ende and a.takt.zustand == "bereit", "beendet", a)
        self.assertEqual((a.takt.modus, a.takt.sperre, a.hass.states.get(HELFER).state), (AUTO, None, H_AUTO), a.stand())
        self.assertEqual(a.hass.meldungen, [])

    async def endet_oben(self, a):
        """Es gelten wieder 95/90 %."""
        await bis(lambda: a.takt.sperr_code == "soc_oben", "Ende bei 95/90 %", a)
        await bis(lambda: a.hass.states.get(HELFER).state == H_AUTO, "Akku-Modus zurück", a)


class Karte(Fall):
    """Z-235: Ob 2.0 selbst lädt oder nur erinnert, wechselt ohne neuen Eintrag und ohne neue Freigabe. Die Karte erfährt es jedes Mal."""

    async def lauf(self, a, soc):
        """Ein erster Lauf von Hand. → was die Karte dabei nacheinander erfuhr"""
        folge = [a.steuern.voll.laedt_selbst]

        def erfahren():  # auch eine neue Freigabe meldet sich hier, dann ohne Wechsel
            if (neu := a.steuern.voll.laedt_selbst) != folge[-1]:
                folge.append(neu)
        a.steuern.bei_freigabe = erfahren
        await laedt(a, hand=True)
        a.ladestand(soc)
        await runden(a)
        self.laeuft(a)
        aus(a)
        await self.sauber_zu_ende(a)
        a.steuern.voll.abschliessen(R)
        return folge

    def test_erster_lauf_gelingt(self):
        async def los(typ):
            async with anlage(typ) as a:
                self.assertEqual(await self.lauf(a, 100), [False, True, False, True])  # lädt, zu Ende, gespeichert
                self.assertTrue(a.steuern.voll.laedt_selbst)
        self.je(los, faelle(typ=TYPEN))

    def test_erster_lauf_bricht_ab(self):
        async def los(typ):
            async with anlage(typ) as a:
                self.assertEqual(await self.lauf(a, 70), [False, True, False])  # wieder nur die Erinnerung
        self.je(los, faelle(typ=TYPEN))

    def test_nach_dem_neustart(self):
        """Gespeichert ist der Lauf schon, aber welches Gerät dranhängt, sagt erst die Lese-Probe."""
        async def los(typ):
            async with anlage(typ) as a:
                await self.lauf(a, 100)
                folge, rufen = [], a._rufen

                async def mit(namen):  # wie ``async_setup_entry``: erst das Signal, dann der Start
                    if "async_start" in namen:
                        voll = a.steuern.voll
                        folge.append(voll.laedt_selbst)
                        a.steuern.bei_freigabe = lambda: folge.append(voll.laedt_selbst)
                    return await rufen(namen)
                a._rufen = mit
                await a.neu_laden()
                await bis(lambda: folge[-1] is True, "nach der Lese-Probe", a)
                self.assertIs(folge[0], False)
        self.je(los, faelle(typ=TYPEN))

    def test_ohne_haekchen_nichts(self):
        async def los(typ):
            async with anlage(typ, options={}) as a:
                self.assertNotIn(a.steuern.voll.nachsehen, [*a.wr._hoerer, *a.steuern._hoerer])
        self.je(los, faelle(typ=TYPEN))


class Laden(Fall):
    def test_bis_100(self):
        async def los(typ):
            async with anlage(typ) as a:
                await laedt(a)
                for soc in (89, 90, 95, 97, 99, 100):
                    a.ladestand(soc)
                    await runden(a)
                    self.laeuft(a)
                a.hass.states.async_set(ZELLE, "3.48")
                await runden(a)
                aus(a)  # der Wächter sieht 100 % und räumt auf
                await self.sauber_zu_ende(a)
                self.assertEqual(a.steuern.voll.abschliessen(R), ["gespeichert"])
                e = a.steuern.voll.erster_lauf
                self.assertEqual((e["soc"], e["zelle_v"]), (100.0, 3.48))
                self.assertEqual(a.steuern.voll.abschliessen(R), [])  # nur einmal
        self.je(los, faelle(typ=TYPEN))

    def test_ohne_vollladen_wie_bisher(self):
        """95/90 % gelten weiter für alle, die nicht der Wächter sind, auch mit dem Häkchen."""
        async def los(typ, wer):
            async with anlage(typ, options={} if wer == "kein Häkchen" else VOLL) as a:
                if wer == "Mensch":
                    waechter(a)
                    a.hass.states.async_set(HELFER, H_LADEN)
                    await a.laeuft_schon(LADEN, 1500, Context(user_id="mensch"))
                elif wer == "Akku-Steuerung":  # Akku-Modus von Hand auf „Laden aus Netz“, der Wächter ruht
                    waechter(a)
                    a.hass.states.async_set(HELFER, H_LADEN)
                    await a.laeuft_schon(LADEN, 1500, Context(parent_id=AKKU_STEUERUNG))
                else:
                    await laedt(a, lauf=wer != "kein Häkchen", ziel="80.0" if wer == "Ziel 80" else "100.0")
                a.ladestand(97)
                await self.endet_oben(a)
        self.je(los, faelle(typ=TYPEN, wer=("Mensch", "Akku-Steuerung", "Ziel 80", "kein Häkchen")))

    def test_hand_uebernimmt(self):
        """Stellt jemand bei 97 % selbst um, gilt sofort wieder die Grenze."""
        async def los(typ, was):
            async with anlage(typ) as a:
                await laedt(a)
                a.ladestand(97)
                await runden(a)
                self.laeuft(a)
                if was == "Steuermodus":
                    await a.steuern.async_modus(LADEN, Context(user_id="mensch"))
                    await a.steuern.async_leistung("netz_laden", 1000, Context(user_id="mensch"))
                elif was == "Ziel":
                    a.hass.states.async_set(ZIEL, "90.0")
                elif was == "Eingriff":
                    a.hass.states.async_set(EINGRIFF, "off")
                else:
                    a.voll_stufe = "beobachten"
                await self.endet_oben(a)
        self.je(los, faelle(typ=TYPEN, was=("Steuermodus", "Ziel", "Eingriff", "Stufe")))

    def test_neu_laden(self):
        """Der Eintrag wird bei 97 % neu geladen: Die Akku-Steuerung nimmt wieder auf, der Lauf geht weiter."""
        async def los(typ, soc):
            async with anlage(typ) as a:
                await laedt(a)
                a.ladestand(soc)
                await runden(a)
                await a.neu_laden()
                waechter_r = a.entry.runtime_data.vollladen
                self.assertIsNotNone(waechter_r)
                await bis(lambda: a.takt.zustand == "bereit", "wieder bereit", a)
                await befehlen(a)
                await bis(lambda: a.takt.zustand == "steuert", "lädt wieder", a)
                await runden(a)
                self.laeuft(a)
                self.assertIsNone(a.steuern.voll.lauf.grund)
        self.je(los, faelle(typ=TYPEN, soc=(80, 97)))

    def test_verbindung_kurz_weg(self):
        async def los(typ):
            async with anlage(typ, werte={**SCHNELL, "verloren_s": 30.0}) as a:
                await laedt(a)
                a.ladestand(97)
                await runden(a)
                n = a.nb.verbindungen
                a.nb.weg = True
                a.nb.reisst = {514, 30845}
                await bis(lambda: a.nb.verbindungen > n + 1, "Runden ohne Antwort", a)
                a.nb.weg, a.nb.reisst = False, set()
                await runden(a)
                self.laeuft(a)
        self.je(los, faelle(typ=TYPEN))


class Schluss(Fall):
    def test_akku_nimmt_nichts_mehr(self):
        async def los(typ, soc, code):
            async with anlage(typ) as a:
                await laedt(a)
                a.ladestand(soc)
                a.nb.akku_voll = True
                await self.sauber_zu_ende(a)
                self.assertEqual(a.steuern.voll.lauf.grund, code)
                aus(a)
                self.assertEqual(a.steuern.voll.abschliessen(R), [f"ende_{code}", *(["gespeichert"] if code == "voll_genug" else [])])
        self.je(los, faelle(typ=TYPEN, soc=(97, 99), code=("voll_genug",)) + faelle(typ=TYPEN, soc=(96,), code=("steht",)))

    def test_sonnenaufgang(self):
        async def los(typ, hand):
            async with anlage(typ) as a:
                await laedt(a, soc=97, hand=hand)
                await runden(a)
                self.laeuft(a)
                if hand:
                    self.assertIsNone(a.steuern.voll.lauf.sonne)
                    return
                a.steuern.voll.lauf.sonne = B._jetzt()
                await self.sauber_zu_ende(a)
                aus(a)
                self.assertEqual(a.steuern.voll.abschliessen(R), ["ende_sonne"])
                self.assertIsNone(a.steuern.voll.erster_lauf)
        self.je(los, faelle(typ=TYPEN, hand=(False, True)))

    def test_zellwerte_fehlen(self):
        """Unter 95/90 % lädt es ohne Zellwerte weiter, darüber nicht."""
        async def los(typ):
            async with anlage(typ) as a:
                await laedt(a)
                a.hass.states.async_set(ZELLE, "unavailable")
                await bis(lambda: a.steuern.voll.lauf.grund == VW.ZELLEN, "Zellwerte fehlen", a)
                self.laeuft(a)
                a.hass.states.async_set(ZELLE, "3.40")
                a.ladestand(97)
                await runden(a)
                self.laeuft(a)
                a.hass.states.async_set(ZELLE, "unknown")
                await self.endet_oben(a)
                aus(a)
                self.assertEqual(a.steuern.voll.abschliessen(R), ["ende_zellen"])
        self.je(los, faelle(typ=TYPEN))

    def test_zelle_zu_hoch(self):
        async def los(typ):
            async with anlage(typ) as a:
                await laedt(a, hand=True)
                a.ladestand(98)
                await runden(a)
                a.steuern.voll.zelle_zu_hoch()
                aus(a)
                await self.sauber_zu_ende(a)
                self.assertEqual(a.steuern.voll.abschliessen(R), ["ende_zelle", "zaehlt_nicht"])
                self.assertIsNone(a.steuern.voll.erster_lauf)
        self.je(los, faelle(typ=TYPEN))

    def test_akku_entlaedt_statt_zu_laden(self):
        """Ein zweites Programm holt den Akku zurück: Das endet auch über 95/90 % wie sonst."""
        async def los(typ):
            async with anlage(typ, werte={**SCHNELL, "einschwingen_s": 0.1}) as a:
                await laedt(a)
                a.ladestand(97)
                await runden(a)
                if typ == "kostal":
                    a.nb.werte[582] = ("s16", 900)
                else:
                    a.nb.werte.update({31393: 0, 31395: 900})
                a.nb.folgt_nicht = True
                await bis(lambda: a.takt.sperr_code == "folgt_nicht", "folgt nicht", a)
                self.assertEqual(a.steuern.voll.lauf.takt_code, "folgt_nicht")
                aus(a)
                a.steuern.voll.lauf.hoch_soc = 100.0
                a.steuern.voll.abschliessen(R)
                self.assertIsNone(a.steuern.voll.erster_lauf)
        with mock.patch.object(VW, "STILL_S", 600.0):  # „folgt nicht“ zählt nach drei Runden, also lange davor
            self.je(los, faelle(typ=TYPEN))

    def test_haekchen_weg(self):
        async def los(typ):
            async with anlage(typ) as a:
                await laedt(a)
                await a.neu_laden(wr_steuern_voll=False)
                await bis(lambda: a.takt.zustand == "bereit", "wieder bereit", a)
                await befehlen(a)
                await self.sauber_zu_ende(a)
                self.assertEqual(a.steuern.voll.lauf.grund, VW.HAEKCHEN)
        self.je(los, faelle(typ=TYPEN))

    def test_haekchen_weg_raeumt_gleich_auf(self):
        """Nach dem Neuladen lädt niemand mehr. Der Akku-Modus steht aber noch auf Laden: Das stellt 2.0 gleich zurück."""
        async def los(typ, soc, haekchen, eingriff):
            async with anlage(typ) as a:
                await laedt(a, soc=60)
                a.ladestand(soc)
                if not eingriff:  # jemand anderes lädt, der Lauf ist nur noch ein Rest
                    a.hass.states.async_set(EINGRIFF, "off")
                await a.neu_laden(wr_steuern_voll=haekchen)
                a.steuern.voll.nach_dem_laden(R)
                await asyncio.sleep(0.05)
                weg = eingriff and not haekchen
                self.assertEqual(a.hass.states.get(HELFER).state, H_AUTO if weg else H_LADEN)
                self.assertEqual(a.steuern.voll.lauf.grund, VW.HAEKCHEN if weg else None)
                if weg:
                    await bis(lambda: a.takt.zustand == "bereit", "wieder bereit", a)
                    self.assertIsNone(a.takt.sperre)
                    aus(a)
                    self.assertEqual(a.steuern.voll.abschliessen(R)[0], "ende_haekchen")
        self.je(los, faelle(typ=TYPEN, soc=(60, 97), haekchen=(False, True), eingriff=(True, False)))

    def test_neustart(self):
        """Nach einem Neustart weiß niemand mehr, bis wann der Lauf dürfte: Schluss, auch unter 95/90 %."""
        async def los(typ, soc):
            vorher = anlage(typ)
            async with vorher:
                await laedt(vorher)
                vorher.ladestand(soc)
                await runden(vorher)
                await vorher.steuern.async_beenden("herunterfahren")
                vorher.bleibt = True
            async with anlage(typ, vorher=vorher, helfer=H_LADEN) as a:
                waechter(a)
                a.hass.states.async_set(EINGRIFF, "on")
                a.hass.states.async_set(ZIEL, "100.0")
                a.ladestand(soc)
                try:
                    await befehlen(a)
                except B.ServiceValidationError:  # über 95/90 % nimmt der Takt ihn gar nicht erst an
                    self.assertGreaterEqual(soc, a.takt.werte.laden_ende_soc)
                    await bis(lambda: a.hass.states.get(HELFER).state == H_AUTO, "Akku-Modus zurück", a)
                    return
                await bis(lambda: a.takt.modus == AUTO, "beendet", a)
                await bis(lambda: a.hass.states.get(HELFER).state == H_AUTO, "Akku-Modus zurück", a)
                if soc < 90:
                    self.assertEqual(a.steuern.voll.lauf.grund, VW.NEUSTART)
                    self.assertIsNone(a.takt.sperre)
                    self.assertEqual(a.hass.meldungen, [])
        self.je(los, faelle(typ=TYPEN, soc=(70, 97)))


class Hindernisse(Fall):
    def _was(self, a, **kw):
        return a.steuern.voll.hindernisse(R, **{"ab": AB, "leistung_w": 1500.0, "endleistung_w": 500.0, "kapazitaet": 10.0,
                                                "pruefzeit": "01:00", **kw})

    async def _belegen(self, a):
        """Ein erster Lauf ist gespeichert."""
        a.steuern.voll.beginnt(True)
        a.steuern.voll.lauf.hoch_soc = 100.0
        self.assertEqual(a.steuern.voll.abschliessen(R), ["gespeichert"])

    def test_haekchen(self):
        async def los(typ, options, soll):
            async with Anlage(typ, stufe="aktiv", options=options, frei=options.get("wr_steuern_erlaubt", True)) as a:
                waechter(a)
                self.assertEqual((self._was(a), self._was(a, pruefzeit=None)), (soll, soll))
                self.assertFalse(a.steuern.voll.laedt_selbst)
        self.je(los, [f for typ in TYPEN for f in (
            {"typ": typ, "options": {}, "soll": ["haekchen"]},
            {"typ": typ, "options": {**VOLL, "wr_steuern_erlaubt": False}, "soll": ["ohne"]})])

    def test_erst_der_knopf_dann_von_selbst(self):
        async def los(typ):
            async with anlage(typ, werte={}) as a:
                waechter(a)
                self.assertEqual((self._was(a), self._was(a, pruefzeit=None)), (["erster_lauf"], []))
                self.assertFalse(a.steuern.voll.laedt_selbst)
                await self._belegen(a)
                self.assertEqual(self._was(a), [])
                self.assertTrue(a.steuern.voll.laedt_selbst)
                self.assertEqual(a.steuern.voll.hoechstens_w, 3000)
                # Es gilt nur an diesem Gerät mit dieser Firmware
                a.neue_firmware()
                await a.wr.async_probe()
                self.assertIsNone(a.steuern.voll.erster_lauf)
                self.assertFalse(a.steuern.voll.laedt_selbst)
        self.je(los, faelle(typ=TYPEN))

    def test_jedes_einzeln(self):
        async def los(typ):
            async with anlage(typ, werte={}) as a:
                waechter(a)
                await self._belegen(a)
                beide = lambda **kw: (self._was(a, **kw), self._was(a, **{**kw, "pruefzeit": None}))  # noqa: E731
                self.assertEqual(beide(pruefzeit="12:00"), (["pruefzeit"], []))
                self.assertEqual(beide(kapazitaet=30.0), (["sonne"], []))
                self.assertEqual(beide(leistung_w=300.0), (["sonne"], []))
                a.hass.states.async_set(ZELLE, "unavailable")
                self.assertEqual(beide(), (["zelle"], ["zelle"]))
                a.hass.states.async_set(ZELLE, "3.35")
                a.hass.states.get(ZELLE).last_reported -= timedelta(seconds=5)  # ZELLE_WEG_S ist hier 0,6 s
                self.assertEqual(beide(), (["zelle"], ["zelle"]))
                a.hass.states.async_set(ZELLE, "3.35", force_update=True)
                a.hass.states.async_set(SOC, "unknown")
                self.assertEqual(beide(), (["soc"], ["soc"]))
                a.hass.states.async_set(SOC, "96")
                a.hass.states.async_set(ZELLE, "3.35")
                self.assertEqual(beide(), ([], ["soc_hoch"]))
                a.hass.states.async_set(SOC, "57")
                a.entry.runtime_data.steuerung.stufe = "beobachten"
                self.assertEqual(beide(), (["steuerung"], ["steuerung"]))
                a.entry.runtime_data.steuerung.stufe = "aktiv"
                a.takt.sperre = "bis_freigabe"
                self.assertEqual(beide(), (["gesperrt"], ["gesperrt"]))
                a.takt.sperre = None
                with mock.patch.object(a.wr, "_test_laeuft", lambda: True):
                    self.assertEqual(beide(), (["test"], ["test"]))
        self.je(los, faelle(typ=TYPEN))

    def test_ohne_sonnenaufgang(self):
        def nie(*_a):
            raise ValueError("Sun is always below the horizon")

        async def los(typ):
            async with anlage(typ, werte={}) as a:
                waechter(a)
                await self._belegen(a)
                self.assertEqual(self._was(a), ["sonne"])
        with mock.patch.object(VR, "get_astral_event_next", nie):
            self.je(los, faelle(typ=TYPEN))

    def test_alter_der_zellwerte(self):
        """Der Sensor von 2.0 schreibt nur, wenn sich die höchste Zelle ändert. Dann zählt, wann byd_hvs zuletzt etwas meldete."""
        async def los(typ):
            async with anlage(typ, werte={}) as a:
                waechter(a)
                hass, voll = a.hass, a.steuern.voll
                module = {n: f"sensor.modul_{n}" for n in (1, 2)}
                a.entry.runtime_data.kennzahlen = types.SimpleNamespace(modul_sensoren=lambda: (None, module))
                for eid in module.values():
                    hass.states.async_set(eid, "3.35", {"cell_voltages": [3.3, 3.35]})
                hass.states.get(ZELLE).last_reported -= timedelta(hours=1)
                v, alter = voll._zelle(R)
                self.assertEqual(v, 3.35)
                self.assertLess(alter, 5)
                hass.states.get(module[2]).last_reported -= timedelta(seconds=300)  # ein Modul allein steht: Der Wert ist alt
                self.assertGreater(voll._zelle(R)[1], 299)
                hass.states.async_set(module[2], "unavailable")
                self.assertLess(voll._zelle(R)[1], 5)
                hass.states.async_set(module[1], "unavailable")
                self.assertGreater(voll._zelle(R)[1], 3599)  # gar kein Modul: Dann zählt nur der Sensor selbst
        self.je(los, faelle(typ=TYPEN))


class BmsLog(unittest.TestCase):
    """Das geplante Lesen des BMS-Logs wartet, solange 2.0 so lädt: Dabei kämen minutenlang keine Zellwerte. Aus ``__init__.py``
    laufen hier nur die zwei Funktionen, die das entscheiden."""

    def gelesen(self, daten, in_minuten=-1):
        baum = ast.parse(Path(VR.__file__).with_name("__init__.py").read_text(encoding="utf-8"))
        klasse, = (k for k in baum.body if isinstance(k, ast.ClassDef) and k.name == "BmsScheduler")
        teile = [f for f in klasse.body if getattr(f, "name", "") in ("_check", "_vollladen")]
        self.assertEqual(len(teile), 2)
        welt = {"dt_util": types.SimpleNamespace(utcnow=lambda: AB)}
        exec(compile(ast.Module(teile, []), "__init__.py", "exec"), welt)  # noqa: S102
        lesen = mock.AsyncMock()
        plan = types.SimpleNamespace(entry=types.SimpleNamespace(runtime_data=daten), async_run=lesen,
                                     next_run=AB + timedelta(minutes=in_minuten))
        plan._vollladen = lambda: welt["_vollladen"](plan)
        asyncio.run(welt["_check"](plan, None))
        return lesen.await_count == 1

    def test_wartet_nur_waehrend_2_0_so_laedt(self):
        def wr(**kw):
            return types.SimpleNamespace(wr=types.SimpleNamespace(**kw))
        laedt = [wr(steuern=types.SimpleNamespace(voll=types.SimpleNamespace(laedt=x))) for x in (True, False)]
        self.assertFalse(self.gelesen(laedt[0]))
        for name, daten in (("lädt nicht", laedt[1]), ("Steuern nicht erlaubt", wr(steuern=None)), ("Fronius", wr()),
                            ("kein Wechselrichter", types.SimpleNamespace(wr=None)), ("lädt noch", None)):
            with self.subTest(name):
                self.assertTrue(self.gelesen(daten))
        self.assertFalse(self.gelesen(laedt[1], 5), "noch nicht dran")


if __name__ == "__main__":
    unittest.main()
