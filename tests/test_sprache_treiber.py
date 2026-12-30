"""Sprache der Treiber (treiber.py und je Ablauf ``_log_ziel``): Was sie selbst ins Logbuch schreiben, bleibt Deutsch oder
Englisch, auch wenn Home Assistant in einer dritten Sprache läuft. Die Meldung selbst kommt in dieser Sprache.
Ohne Home Assistant, ohne pytest; mit ihm prüft es dev/test_sprache_ha.mjs.

    python3 -m unittest discover -s tests -p "test_sprache_treiber.py" -v
"""

from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timezone
import importlib
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

_HIER = Path(__file__).resolve().parent
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _HIER.parent / "custom_components" / "byd_hvs_manager")
sys.path[:0] = [str(_HIER), str(_HIER.parent / "dev" / "s1")]
import b2_welt as B  # noqa: E402
import test_preisladen_kern as PL  # noqa: E402 – baut den Ablauf ohne Vorbild in 1.x
import test_sprachen as TS  # noqa: E402 – die Prüfsprache ⟦…⟧

_PAKET = "fbm_treiber"
PRUEF = TS.PRUEF
LOGBUCH: list[tuple] = []


# ---- Die Treiber mit nachgestelltem Home Assistant -------------------------------------------------------------------

class _Irgendwas(types.ModuleType):
    """Modul von Home Assistant, von dem nur die Namen gebraucht werden: jeder ist eine leere Klasse."""

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


def _laden() -> dict[str, types.ModuleType]:
    namen = ("", ".components", ".components.logbook", ".config_entries", ".const", ".core", ".exceptions", ".helpers",
             ".helpers.device_registry", ".helpers.entity_registry", ".helpers.event", ".helpers.start", ".util",
             ".util.dt", ".util.ulid")
    ha = {f"homeassistant{n}": _Irgendwas(f"homeassistant{n}") for n in namen}
    for n in ha.values():
        n.__path__ = []
    ha["homeassistant.core"].callback = lambda f: f
    ha["homeassistant.components.logbook"].async_log_entry = lambda _h, *a: LOGBUCH.append(a)
    ha["homeassistant.const"].EVENT_LOGBOOK_ENTRY = "logbook_entry"
    ha["homeassistant.const"].STATE_UNAVAILABLE, ha["homeassistant.const"].STATE_UNKNOWN = "unavailable", "unknown"
    ha["homeassistant.util"].dt = ha["homeassistant.util.dt"]
    ha["homeassistant.util.dt"].utc_from_timestamp = lambda t: datetime.fromtimestamp(t, timezone.utc)
    ha["homeassistant.util.dt"].as_local = lambda d: d
    paket = types.ModuleType(_PAKET)
    paket.__path__ = [str(_ORDNER)]
    vorher = {k for k in sys.modules if k.startswith(_PAKET)}
    with mock.patch.dict(sys.modules, {**ha, _PAKET: paket}):
        module = {d.stem: importlib.import_module(f"{_PAKET}.{d.stem}") for d in sorted(_ORDNER.glob("*.py"))
                  if d.stem != "treiber" and "def _log_ziel" in d.read_text(encoding="utf-8")}
        module["treiber"] = importlib.import_module(f"{_PAKET}.treiber")
        module["sprachen"] = importlib.import_module(f"{_PAKET}.sprachen")
        module["logbuch_kern"] = importlib.import_module(f"{_PAKET}.logbuch_kern")
        bleiben = {k: m for k, m in sys.modules.items() if k.startswith(_PAKET) and k not in vorher}
    sys.modules.update(bleiben)
    return module


MODULE = _laden()
T, SPR, LK = MODULE.pop("treiber"), MODULE.pop("sprachen"), MODULE.pop("logbuch_kern")


def _kern(modul: str, sprache: str):
    """Der echte Ablauf, gebaut wie im Prüfstand."""
    if modul == "preisladen":
        return PL.kern(sprache=sprache)
    M = importlib.import_module(f"{modul}_s1")
    if hasattr(M, "fabrik"):
        return M.fabrik({}, sprache)
    return M.W.Welt(M.W.KernAusfuehrer(sprache=sprache), soc=50).aus.kern


def _treiber(modul: str, sprache: str, kern=None, wirksam: str = "beobachten", dienste=None):
    klasse, = [k for k in vars(MODULE[modul]).values() if isinstance(k, type) and issubclass(k, T.Treiber)
               and k.__module__ == f"{_PAKET}.{modul}"]
    t = object.__new__(klasse)
    zustaende = {"input_number.ziel": types.SimpleNamespace(name="Ziel {n}")}
    t.hass = types.SimpleNamespace(config=types.SimpleNamespace(language=sprache), services=dienste,
                                   states=types.SimpleNamespace(get=zustaende.get))
    t.entry = types.SimpleNamespace(options={}, runtime_data=None)
    t.kern = kern
    t.wirksam = lambda: wirksam
    return t


class TreiberTest(unittest.TestCase):
    def setUp(self):
        LOGBUCH.clear()
        katalog = TS._katalog()  # noqa: SLF001
        sicher, moeglich = TS._texte_lesen((_ORDNER / "treiber.py").read_text(encoding="utf-8"))  # noqa: SLF001
        katalog["treiber"] = {en: TS._klammern(en) for _, en in sicher + moeglich}  # noqa: SLF001
        for sprachen in (SPR, TS.S):
            p = mock.patch.dict(sprachen._GELADEN, {PRUEF: katalog})  # noqa: SLF001
            p.start()
            self.addCleanup(p.stop)

    def test_prueflinge(self):
        self.assertEqual(len(MODULE), 19)
        # die Prüfsprache wirkt hier, auch auf die Vorlagen
        for en, soll in (("on", "⟦on⟧"), ("Observe only – would run {name}", "⟦Observe only – would run ⟧{name}")):
            self.assertEqual(SPR.satz(("", en), f"{_PAKET}.treiber", PRUEF), soll)

    def test_name_im_logbuch(self):
        for modul in MODULE:
            with self.subTest(modul):
                de, en, dritte = (_treiber(modul, sp, _kern(modul, sp))._log_ziel() for sp in ("de", "en", PRUEF))
                self.assertTrue(en[0] and de[0] and en[1])
                self.assertEqual(dritte, en)
                self.assertEqual(de[1], en[1])
                self.assertEqual(_treiber(modul, "de-AT", _kern(modul, "de"))._log_ziel(), de)

    def test_wuerde(self):
        A = B.A.Aufruf
        uhr = datetime(2026, 12, 9, 7, 5, 3, tzinfo=timezone.utc).timestamp()
        faelle = (
            (A("script.raten"), "Nur beobachten – würde script.raten ausführen", "Observe only – would run script.raten"),
            (A("input_number.set_value", "input_number.ziel", {"value": 95}),
             "Nur beobachten – würde Ziel {n} auf „95“ stellen", "Observe only – would set Ziel {n} to “95”"),
            (A("select.select_option", "select.modus", {"option": "auto {x}"}),
             "Nur beobachten – würde select.modus auf „auto {x}“ stellen",
             "Observe only – would set select.modus to “auto {x}”"),
            (A("input_boolean.turn_on", "input_boolean.halten"),
             "Nur beobachten – würde input_boolean.halten auf „an“ stellen",
             "Observe only – would set input_boolean.halten to “on”"),
            (A("input_boolean.turn_off", "input_boolean.halten"),
             "Nur beobachten – würde input_boolean.halten auf „aus“ stellen",
             "Observe only – would set input_boolean.halten to “off”"),
            (A("input_datetime.set_datetime", "input_datetime.bis", {"timestamp": uhr}),
             "Nur beobachten – würde input_datetime.bis auf „09.12. 07:05:03“ stellen",
             "Observe only – would set input_datetime.bis to “09.12. 07:05:03”"))
        for aufruf, de, en in faelle:
            with self.subTest(aufruf.dienst):
                self.assertEqual([_treiber("halten", sp)._wuerde(aufruf) for sp in ("de", "de-AT", "en", PRUEF, "sv")],
                                 [de, de, en, en, en])

    def test_wuerde_melden(self):
        """Eine Meldung in der dritten Sprache steht im Logbuch auf Englisch."""
        m = B.A.Meldung("start", "Titolo", "Testo {n}", log=("Title", "Text {n}"))
        alt = B.A.Meldung("start", "Titel", "Text")
        for sp, meldung, soll in ((PRUEF, m, "Observe only – would notify: Title: Text {n}"),
                                  ("de", alt, "Nur beobachten – würde melden: Titel: Text"),
                                  ("en", alt, "Observe only – would notify: Titel: Text")):
            t = _treiber("halten", sp, _kern("halten", sp))
            LOGBUCH.clear()
            asyncio.run(t._melde(meldung))
            with self.subTest(sp):
                self.assertEqual([(a[0], a[1], a[3]) for a in LOGBUCH], [(t.kern.tl["log"], soll, t.kern.r.halten)])

    def test_meldung_in_der_ganzen_sprache(self):
        gerufen = []

        async def rufen(*a, **_kw):
            gerufen.append(a)

        t = _treiber("halten", PRUEF, _kern("halten", PRUEF), "aktiv", types.SimpleNamespace(async_call=rufen))
        asyncio.run(t._melde(B.A.Meldung("start", "Titolo", "Testo", log=("Title", "Text"))))
        self.assertEqual([(a[2]["title"], a[2]["message"]) for a in gerufen], [("Titolo", "Testo")])
        self.assertEqual(LOGBUCH, [])


class KennungTest(unittest.TestCase):
    """Die Zeilen der Automatiken tragen ihre Kennung im Ereignis (Z-183), alle anderen gehen den gewöhnlichen Weg."""

    def _log(self, modul: str, stufe: str, *a) -> tuple[list, list]:
        t = _treiber(modul, "de", _kern(modul, "de"), stufe)
        ereignisse: list = []
        t.hass.bus = types.SimpleNamespace(async_fire=lambda typ, daten: ereignisse.append((typ, daten)))
        LOGBUCH.clear()
        t._log(*(getattr(t.kern.r, x[1:]) if isinstance(x, str) and x.startswith("@") else x for x in a))
        self.addCleanup(LOGBUCH.clear)
        return ereignisse, list(LOGBUCH)

    def test_jeder_ablauf_mit_seinem_helfer(self):
        """Die echten Abläufe: Jede Rolle ist gesetzt und wird erkannt."""
        self.assertLessEqual({m.removesuffix("_kern") for m in LK.AUTOMATIKEN}, set(MODULE))
        for modul, rollen in LK.AUTOMATIKEN.items():
            kern = _kern(modul.removesuffix("_kern"), "de")
            for rolle, k in rollen.items():
                with self.subTest(modul, rolle=rolle):
                    self.assertEqual(LK.automatik(kern, getattr(kern.r, rolle)), k)
        for modul in set(MODULE) - {m.removesuffix("_kern") for m in LK.AUTOMATIKEN}:
            with self.subTest(modul):
                kern = _kern(modul, "de")
                self.assertIsNone(LK.automatik(kern, _treiber(modul, "de", kern)._log_ziel()[1]))

    def test_im_ereignis(self):
        text = "bremst auf 3.2 kW · Zelle M3"
        for stufe, voll, art in (("aktiv", text, "eingriff"), ("beobachten", text + " (nur beobachtet)", "haette")):
            with self.subTest(stufe):
                ereignisse, log = self._log("lade_bremse", stufe, "Lade-Bremse", voll, "@stufe", text)
                self.assertEqual(log, [])
                (typ, d), = ereignisse
                eid = _kern("lade_bremse", "de").r.stufe
                self.assertEqual((typ, d), ("logbook_entry", {"name": "Lade-Bremse", "message": voll, "domain": T.DOMAIN,
                                                              "entity_id": eid, "art": art}))

    def test_eigene_zeile(self):
        ereignisse, _ = self._log("lade_bremse", "beobachten", "Lade-Bremse", "Nur beobachten – würde melden: ließ sich nicht",
                                  "@stufe")
        self.assertEqual([d["art"] for _, d in ereignisse], ["info"])

    def test_ohne_kennung(self):
        ereignisse, log = self._log("halten", "aktiv", "Laden & Halten", "hält", "@halten", "hält")
        self.assertEqual((ereignisse, len(log)), ([], 1))

    def test_der_ablauf_reicht_seine_zeile_weiter(self):
        """In ``_lauf``: die Zeile ohne Zusatz des Treibers, sonst zählte „(nur beobachtet)“ statt des Wortlauts."""
        code = (_ORDNER / "treiber.py").read_text(encoding="utf-8")
        self.assertIn("self._log(schritt.name, self._zeile(schritt.text), schritt.entity_id, schritt.text)", code)


# ---- Wer die Sprachdatei lädt ----------------------------------------------------------------------------------------

def _funktion(datei: str, name: str) -> list[ast.AsyncFunctionDef]:
    baum = ast.parse((_ORDNER / datei).read_text(encoding="utf-8"))
    return [k for k in ast.walk(baum) if isinstance(k, ast.AsyncFunctionDef) and k.name == name]


class LadenTest(unittest.TestCase):
    """Ohne geladene Datei käme alles still auf Englisch."""

    LADEN = "hass.async_add_executor_job(sprachen.laden, "

    def test_vor_den_ablaeufen(self):
        setup, = _funktion("__init__.py", "async_setup_entry")
        rufe = [ast.unparse(a) for a in setup.body]  # nur die oberste Ebene: Hinter einem „if“ zählte es nicht
        self.assertIn("await _sprache_laden(hass)", rufe)
        erster = min(i for i, a in enumerate(rufe) if any(x in a for x in ("Treiber(", "Steuerung(", "Warnungen(",
                                                                            "WrLesen(", "umzug.", "repairs.")))
        self.assertLess(rufe.index("await _sprache_laden(hass)"), erster)
        laden, = _funktion("__init__.py", "_sprache_laden")
        self.assertIn(self.LADEN + "hass.config.language)", ast.unparse(laden))

    def test_beim_umstellen_der_sprache_ohne_neu_zu_laden(self):
        setup, = _funktion("__init__.py", "async_setup_entry")
        self.assertIn("entry.async_on_unload(hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, "
                      "partial(_sprache_laden, hass)))", [ast.unparse(a) for a in setup.body])
        laden, = _funktion("__init__.py", "_sprache_laden")
        self.assertNotIn("reload", ast.unparse(laden))

    def test_im_dialog(self):
        """Der Eintrag läuft vor dem Einrichten noch nicht, nach einem Fehler beim Einrichten auch nicht."""
        for name in ("async_step_user", "async_step_init"):
            schritt, = _funktion("config_flow.py", name)
            with self.subTest(name):
                self.assertIn(f"await self.{self.LADEN}self.hass.config.language)", [ast.unparse(a) for a in schritt.body])


if __name__ == "__main__":
    unittest.main()
