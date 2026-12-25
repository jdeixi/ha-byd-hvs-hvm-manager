"""Sprache der Wechselrichter (steuern_kern, kostal_steuern, sma_steuern, wr_befehle, wr_lesen, wr_steuern, uebersetzer):
eine dritte Sprache durch jeden Text und durch den Ablauf des Steuerns. Ohne pytest:

    python3 -m unittest discover -s tests -p "test_sprache_wechselrichter.py" -v

- Texte: jeder Code von Kostal und SMA, mit und ohne ``ende`` und ``nur_grund``; ein falscher Platzhalter führt auf den
  englischen Satz mit dem richtigen Namen zurück.
- Ablauf: gegen die Nachbauten, mit der Anlage aus ``test_wr_steuern``. Gleiche Schritte, gleiche Register und gleiche Codes
  wie auf Englisch, jeder angezeigte Text übersetzt.
- Was „Nur beobachten“ an die Zeile einer Automatik hängt, bleibt Deutsch oder Englisch.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import json
import os
from pathlib import Path
import re
import sys
import types
import unittest
from unittest import mock

_HIER = Path(__file__).resolve().parent
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _HIER.parent / "custom_components" / "byd_hvs_manager")
sys.path[:0] = [str(_HIER)]
import test_sprachen as TS  # noqa: E402 – die Prüfsprache ⟦…⟧
import test_wr_steuern as W  # noqa: E402 – Home Assistant und die Anlage; nur als Modul, sonst liefen seine Tests doppelt

_PAKET = "fbm_wrsprache"
PRUEF = TS.PRUEF
MODULE = ("steuern_kern", "kostal_steuern", "sma_steuern", "wr_befehle", "wr_lesen", "wr_steuern", "uebersetzer", "treiber")


def _kerne():
    paket = types.ModuleType(_PAKET)
    paket.__path__ = [str(_ORDNER)]
    sys.modules[_PAKET] = paket
    return [importlib.import_module(f"{_PAKET}.{n}") for n in ("sprachen", "steuern_kern", "kostal_steuern", "sma_steuern",
                                                               "wr_befehle", "kostal_befehle", "sma_befehle")]


SPR, SK, KS, MS, WB, KB, SB = _kerne()
HERSTELLER = {"Kostal": KS, "SMA": MS}


def _katalog() -> dict[str, dict[str, str]]:
    """Sprachdatei der Prüfsprache aus dem Quelltext: So fehlt kein Text, auch nicht aus einem „satz((…), …)“."""
    aus = {}
    for modul in MODULE:
        sicher, moeglich = TS._texte_lesen((_ORDNER / f"{modul}.py").read_text(encoding="utf-8"))  # noqa: SLF001
        aus[modul] = {en: TS._klammern(en) for _, en in sicher + moeglich}  # noqa: SLF001
    return aus


def _ohne(text):
    """Ohne Klammern; der erste Buchstabe klein (in der Meldung wird er groß, hinter einer Klammer geht das nicht)."""
    text = re.sub("[⟦⟧]", "", text)
    return text[:1].lower() + text[1:]


class MitPruefsprache(unittest.TestCase):
    sprachen = SPR

    def setUp(self):
        self.katalog = _katalog()
        p = mock.patch.dict(self.sprachen._GELADEN, {PRUEF: self.katalog})  # noqa: SLF001
        p.start()
        self.addCleanup(p.stop)

    def uebersetzt(self, qps, en, namen=("Kostal", "SMA")):
        """Der englische Text, ganz in Klammern; außerhalb steht höchstens der Name des Herstellers."""
        self.assertIn("⟦", qps)
        self.assertEqual(_ohne(qps), _ohne(en))
        self.assertLessEqual(TS._aussen(qps), set(namen), qps)  # noqa: SLF001


# ---- Texte ------------------------------------------------------------------------------------------------------------

class Texte(MitPruefsprache):
    def jeder(self):
        """→ (Modul, Name, Code, wie) für jeden Code und jede Art zu fragen"""
        for name, modul in HERSTELLER.items():
            for code in sorted({*SK.TEXTE, *modul.TEXTE}):
                for ende in (False, True):
                    for nur_grund in (False, True):
                        yield modul, name, code, {"ende": ende, "nur_grund": nur_grund}

    def test_jeder_code(self):
        n = 0
        for modul, name, code, wie in self.jeder():
            with self.subTest(modul=name, code=code, **wie):
                en = modul.text(code, "en", **wie)
                self.uebersetzt(modul.text(code, PRUEF, **wie), en, {name})
                self.assertNotRegex(en, "[{}⟦]")
                n += 1
        self.assertGreater(n, 600)

    def test_deutsch_und_englisch_wie_bisher(self):
        """True/False ist weiter Deutsch/Englisch; was es nicht gibt oder nicht geladen ist, kommt auf Englisch."""
        for modul, name, code, wie in self.jeder():
            with self.subTest(modul=name, code=code, **wie):
                de, en = modul.text(code, True, **wie), modul.text(code, False, **wie)
                self.assertNotEqual(de, en)
                self.assertEqual([modul.text(code, sp, **wie) for sp in ("de", "de-AT", "en", "en-GB", "sv", "it", None)],
                                 [de, de, en, en, en, en, en])
                self.assertEqual(modul.text(code, **wie), de)

    def test_ohne_text(self):
        for modul in HERSTELLER.values():
            for sp in (True, False, "de", "en", PRUEF):
                for ende in (False, True):
                    self.assertEqual(modul.text(None, sp, ende=ende, nur_grund=ende), "")
                    for code in ("neuer_code", "neu {x}", "{wr}"):  # nie als Vorlage lesen
                        self.assertEqual(modul.text(code, sp, ende=ende, nur_grund=ende), code)

    def test_falscher_platzhalter(self):
        """Der Name des Herstellers fehlt dann nicht, und es steht keine Klammer da: Es kommt der englische Satz."""
        en = SK.TEXTE["abgelehnt"][1]
        for kaputt in ("{name} ha rifiutato", "{wr ha rifiutato", "wr} ha rifiutato", "{} ha rifiutato", "{0} ha rifiutato",
                       "{wr.nome} ha rifiutato", "{wr:d} ha rifiutato", {"one": "{n} {wer}", "other": "{n} {wer}"}):
            self.katalog["steuern_kern"][en] = kaputt
            for name, modul in HERSTELLER.items():
                with self.subTest(kaputt=kaputt, modul=name):
                    self.assertEqual(modul.text("abgelehnt", PRUEF), en.replace("{wr}", name))
        self.katalog["steuern_kern"][en] = "{wr}: comando rifiutato da {wr}"
        self.assertEqual(MS.text("abgelehnt", PRUEF), "SMA: comando rifiutato da SMA")

    def test_mehrzahl(self):
        """Hier zählt nichts. Stünde doch eine Mehrzahl in einer Sprachdatei, stimmte der Satz trotzdem."""
        self.katalog["steuern_kern"][SK.TEXTE["abgelehnt"][1]] = {"one": "{wr} uno", "other": "{wr} altro"}
        self.assertEqual([m.text("abgelehnt", PRUEF) for m in HERSTELLER.values()], ["Kostal altro", "SMA altro"])
        for modul in (SK, KS, MS):
            for code, paar in modul.TEXTE.items():
                for text in paar:
                    self.assertLessEqual(set(re.findall(r"\{[^{}]*\}", text)), {"{wr}"} if modul is SK else set(), code)

    def test_was_schriebe_er(self):
        """Hängt an „Nur beobachten – würde …“ einer Automatik: Deutsch oder Englisch."""
        n = 0
        for name, B in (("Kostal", KB), ("SMA", SB)):
            for schreiben in ([], [(1034, "f32", -500.0)]):
                for s in (None, 15):
                    for hinweis in (None, *WB.HINWEISE):
                        v = WB.Vorgabe(schreiben, s, hinweis)
                        de, en, *rest = (WB.beschreiben(v, name, B.EINHEITEN, sp)
                                         for sp in ("de", "en", "de-AT", PRUEF, "it", None))
                        with self.subTest(v=v):
                            self.assertEqual(rest, [de, en, en, en])
                            self.assertRegex(de, f"^{name}: würde ")
                            self.assertRegex(en, f"^{name}: would ")
                            n += 1
        self.assertEqual(n, 56)


# ---- Ablauf -----------------------------------------------------------------------------------------------------------

TEXT_FELDER, ZEIT_FELDER = ("grund", "gruende", "gesperrt"), ("seit", "letztes_schreiben")


@unittest.skipIf(W.M is None, "braucht Python 3.10 (wie Home Assistant)")
class Ablauf(MitPruefsprache):
    sprachen = W._MODULE.get(f"{W._PAKET}.sprachen")  # noqa: SLF001 – das Modul, das WrSteuern wirklich fragt

    @contextlib.asynccontextmanager
    async def anlage(self, typ, sp, **kw):
        async with W.Anlage(typ, stufe="aktiv", helfer=W.H_LADEN, **kw) as a:
            a.hass.config.language = sp
            a.hass.zeilen, a.spur = [], []
            a.steuern.sensor("sensor.wr_steuerung")
            a.hass.kennungen["sensor", f"{W.EINTRAG}_{typ}_probe"] = "sensor.wr_probe"
            yield a

    async def stand(self, a, was):
        """Nach jedem Schritt: Takt, Attribute, was gestellt, geschrieben, gemeldet und ins Logbuch geschrieben wurde."""
        await W.bis(lambda: a.takt.zustand == "steuert" or not a.takt.beschaeftigt, was, a)
        await W.bis(lambda: not a.steuern._aufgaben, "alles gemeldet und gesichert", a)  # noqa: SLF001
        x = a.steuern.attribute()
        json.dumps(x)
        t = a.takt
        a.spur.append({
            "schritt": was, "codes": [t.zustand, t.modus, t.leistung_w, t.sperre, t.grund, t.sperr_code],
            "attribute": {k: v for k, v in x.items() if k not in (*TEXT_FELDER, *ZEIT_FELDER)},
            "register": list(a.nb.folge), "helfer": a.helfer_gestellt(),
            "auf der Platte": (a.sperre_auf_platte() or {}).get("code"),
            "gemerkt": sorted(str(k[1]) for k in a.hass.data.get("byd_hvs_manager_steuern_gemeldet", {})),
            "text": {**{k: x[k] for k in TEXT_FELDER}, "meldungen": list(a.hass.meldungen),
                     "logbuch": [(name, text) for name, text, _eid in a.hass.zeilen]},
            "logbuch an": [eid for _name, _text, eid in a.hass.zeilen]})

    async def ablehnen(self, a, coro):
        with self.assertRaises(W.ServiceValidationError) as c:
            await coro
        self.assertEqual((c.exception.translation_key, set(c.exception.translation_placeholders)),
                         ("wr_steuern_abgelehnt", {"grund"}))
        await self.stand(a, "abgelehnt")
        a.spur[-1]["text"]["abgelehnt"] = c.exception.translation_placeholders["grund"]

    async def bedienen(self, typ, sp):
        """Ablehnungen, ein Ende von selbst, der Knopf, neu laden."""
        automatik, hand = W.Context(parent_id=W.AKKU_STEUERUNG), W.Context(user_id="ich")
        async with self.anlage(typ, sp, werte={"lesen_s": 0.1}) as a:
            await self.stand(a, "bereit")
            await self.ablehnen(a, a.steuern.async_modus("pv_charge_limit", hand))
            await self.ablehnen(a, a.steuern.async_leistung("netz_laden", 99999, hand))
            await a.laeuft_schon(W.LADEN, 1500, automatik)
            await W.bis(lambda: "1500" in (a.steuern.attribute()["register"] or ""), "der Satz ist fertig", a)
            await self.stand(a, "lädt")
            await a.ende_von_selbst("soc_oben")
            await W.bis(lambda: not a.takt.beschaeftigt and a.hass.meldungen and a.helfer_gestellt(), "das Ende", a)
            await self.stand(a, "voll")
            a.hass.states.async_set(W.HELFER, W.H_LADEN)
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN, automatik))  # gesperrt bis „Automatik“
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN, automatik))  # noch ein Versuch desselben Laufs
            await a.steuern.async_beenden("knopf")
            await W.bis(lambda: a.takt.sperre == "bis_freigabe" and len(a.hass.meldungen) > 2, "der Knopf", a)
            await self.stand(a, "Knopf")
            voll, kurz = (a.steuern.weg.regelwerk.text("knopf", sp, ende=True, nur_grund=x) for x in (False, True))
            self.assertNotEqual(voll, kurz)
            self.assertEqual(a.steuern.attribute()["grund"], voll)
            a.hass.states.async_set(W.HELFER, W.H_LADEN)
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN, automatik))  # gesperrt bis zur Freigabe
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN, hand))
            await a.steuern.async_freigeben()
            await self.stand(a, "frei gegeben")
            self.assertEqual(a.steuern.attribute()["grund"], kurz)  # nicht mehr gesperrt: ohne die Aufforderung
            with mock.patch.object(a.wr, "_test_laeuft", lambda: True):
                await self.ablehnen(a, a.steuern.async_modus(W.LADEN, hand))
            await a.steuern.async_beenden("neu_laden")
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN, hand))
            return a.spur

    async def neue_firmware(self, typ, sp):
        """2.0 darf nicht mehr steuern; die Testergebnisse gelten nicht mehr. Danach der Knopf, der nichts schreibt."""
        async with self.anlage(typ, sp) as a:
            a.neue_firmware()
            await a.wr.async_probe()
            await a.wr.async_probe()
            await W.bis(lambda: a.hass.meldungen, "gemeldet", a)
            await self.stand(a, "neue Firmware")
            await self.ablehnen(a, a.steuern.async_modus(W.LADEN))
            await a.steuern.async_beenden("knopf")
            await W.bis(lambda: len(a.hass.meldungen) > 1, "der Knopf", a)
            await self.stand(a, "Knopf")
            return a.spur

    def lauf(self, ablauf, typ):
        def eintrag(hass, name, text, _domain=None, eid=None, **_kw):
            hass.zeilen.append((name, text, eid))

        async def alle():
            return await asyncio.gather(*(ablauf(typ, sp) for sp in ("de", "en", PRUEF)))
        with mock.patch.object(W.M.WS, "async_log_entry", eintrag), mock.patch.object(W.M.WL, "async_log_entry", eintrag):
            return W.lauf(alle())

    def vergleichen(self, ablauf, *muss):
        """``muss``: Felder, in denen auf jeden Fall ein Text gestanden haben muss."""
        for typ in W.TYPEN:
            de, en, qps = self.lauf(ablauf, typ)
            self.assertEqual(len(en), len(qps))
            gesehen = set()
            for d, e, q in zip(de, en, qps):
                with self.subTest(typ=typ, schritt=e["schritt"]):
                    texte = [x.pop("text") for x in (d, e, q)]
                    self.assertEqual(q, e, "andere Schritte, Register oder Codes")
                    self.assertEqual(d, e, "andere Schritte, Register oder Codes")
                    self.assertEqual(texte[2].keys(), texte[1].keys())
                    for feld in texte[1]:
                        ts, es, qs = (list(_blaetter(t[feld])) for t in texte)
                        self.assertEqual((len(qs), len(ts)), (len(es), len(es)), feld)
                        for t, x, y in zip(ts, es, qs):
                            gesehen.add(feld)
                            self.uebersetzt(y, x)
                            self.assertNotEqual(t, x)
            self.assertLessEqual(set(muss), gesehen, typ)
        return de, en

    def test_bedienen(self):
        self.vergleichen(self.bedienen, "abgelehnt", "grund", "gesperrt", "meldungen", "logbuch")

    def test_neue_firmware(self):
        de, en = self.vergleichen(self.neue_firmware, "abgelehnt", "grund", "gruende", "gesperrt", "meldungen", "logbuch")
        for spur, an_der_probe in ((de, "sensor.wr_probe"), (en, "sensor.wr_probe")):
            self.assertEqual(spur[0]["logbuch an"], [an_der_probe, "sensor.wr_steuerung"])

    def test_satzende_der_sperre(self):
        """Nur die Sperr-Art „bis zur Freigabe“ ist ein Satzteil ohne Punkt. Was gilt, sagt der Code, nicht der Text."""
        def text(sperre, sp):
            self.katalog["steuern_kern"].update({W.M.SK.TEXTE[s][1]: f"{s}…" for s in ("bis_automatik", "bis_freigabe")})
            s = object.__new__(W.M.WS.WrSteuern)
            s.weg, s.hass = types.SimpleNamespace(regelwerk=W.M.KS), types.SimpleNamespace(
                config=types.SimpleNamespace(language=sp))
            s.entry = types.SimpleNamespace(runtime_data=None)
            return s._abgelehnt(W.M.SK.Abgelehnt("gesperrt", sperre=sperre, grund="soc_oben"),  # noqa: SLF001
                                None).translation_placeholders["grund"]
        for sperre, punkt in (("bis_automatik", ""), ("bis_freigabe", ".")):
            for sp in ("de", "en"):
                self.assertTrue(text(sperre, sp).startswith(W.M.KS.text(sperre, sp) + punkt + " "))
            self.assertTrue(text(sperre, PRUEF).startswith(f"{sperre}…{punkt} ⟦"))

    def test_keine_antwort(self):
        """Dass ein Register schwieg, steht als Merkmal an ihm. Der Text daneben entscheidet nichts."""
        async def los(typ):
            async with W.Anlage(typ) as a:
                luecken = []
                with mock.patch.object(a.steuern, "luecke", lambda: luecken.append(1)):
                    for stumm, text in ((False, "soc: NaN"), (True, "soc: nessuna risposta"), (False, "soc: Ausnahme 2")):
                        f = W.M.SL.Unlesbar(text)
                        f.stumm = stumm
                        a.wr._uebernehmen({}, None, [f])  # noqa: SLF001
                        self.assertEqual((a.wr._stumm_seit is not None, len(luecken)), (stumm, int(stumm)))  # noqa: SLF001
                        luecken.clear()
        for typ in W.TYPEN:
            with self.subTest(typ=typ):
                W.lauf(los(typ))


def _blaetter(x):
    if isinstance(x, dict):
        x = list(x.values())
    if isinstance(x, (list, tuple)):
        for v in x:
            yield from _blaetter(v)
    elif x is not None:
        yield x


@unittest.skipIf(W.M is None, "braucht Python 3.10 (wie Home Assistant)")
class NurBeobachten(MitPruefsprache):
    """Trockene Steuer-Entitäten: Was 2.0 an den Wechselrichter schriebe, steht an der Zeile einer Automatik."""

    sprachen = W._MODULE.get(f"{W._PAKET}.sprachen")  # noqa: SLF001
    WERTE = (("select.wr_steuermodus", {"option": W.LADEN}), ("select.wr_steuermodus", {"option": W.AUTO}),
             ("select.wr_steuermodus", {"option": "pv_charge_limit"}), ("number.wr_netz_laden", {"value": 700}))

    async def zeilen(self, typ, sp):
        """→ (Zeilen einer Automatik, Zeilen an der Entität selbst)"""
        async with W.Anlage(typ, frei=False, options={"wr_steuern_erlaubt": False}) as a:
            a.hass.config.language = sp
            a.hass.zeilen = []
            zustand = {"select.wr_steuermodus": W.LADEN, "number.wr_netz_laden": 500, "number.wr_netz_entladen": 400}
            for eid, wert in zustand.items():
                a.hass.states.async_set(eid, str(wert))
            t = object.__new__(self.treiber.Treiber)
            t.hass, t.entry, t.welt = a.hass, a.entry, types.SimpleNamespace(zustand=zustand.get)
            automatik = [t._wuerde(self.ablauf.Aufruf(  # noqa: SLF001
                "number.set_value" if "value" in w else "select.select_option", eid, w)) for eid, w in self.WERTE]
            for eid, w in self.WERTE:
                self.uebersetzer._melden(a.hass, a.entry, eid, w)  # noqa: SLF001
            return automatik, a.hass.zeilen

    def test_deutsch_oder_englisch(self):
        def eintrag(hass, name, text, _domain=None, eid=None, **_kw):
            hass.zeilen.append((name, text, eid))
        with W.ersatz():
            self.treiber, self.ablauf, self.uebersetzer = (
                importlib.import_module(f"{W._PAKET}.{n}") for n in ("treiber", "ablauf", "uebersetzer"))  # noqa: SLF001
        for typ, name in (("kostal", "Kostal"), ("sma", "SMA")):
            with mock.patch.object(self.uebersetzer, "async_log_entry", eintrag):
                de, en, *rest = (W.lauf(self.zeilen(typ, sp)) for sp in ("de", "en", "de-AT", PRUEF, "sv"))
            with self.subTest(typ=typ):
                self.assertEqual(rest, [de, en, en])
                self.assertEqual([len(x) for x in en], [4, 4])
                for (automatik, selbst), kopf, wer, ende, wuerde in (
                        (de, "Nur beobachten – würde ", "Übersetzer", " – Stufe 3, nichts geschrieben", "würde"),
                        (en, "Observe only – would ", "Translator", " – stage 3, nothing written", "would")):
                    for zeile, (n, text, eid), (soll, _w) in zip(automatik, selbst, self.WERTE):
                        self.assertTrue(zeile.startswith(kopf), zeile)
                        self.assertIn(f" – {name}: {wuerde} ", zeile)
                        self.assertEqual((n, eid), (wer, soll))
                        self.assertEqual(text, zeile.partition(f" – {name}: ")[1][3:] + zeile.partition(f" – {name}: ")[2]
                                         + ende)


if __name__ == "__main__":
    unittest.main()
