"""Kennung der Logbuch-Zeilen (logbuch_kern.py, Z-183): dieselben Regeln wie die mitgelieferte Karte, in beiden Sprachen
dieselbe Art, und lesen aus einer Datenbank mit den Tabellen des Recorders.

    python3 -m unittest discover -s tests -p "test_logbuch_kern.py" -v
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import types
import unittest

_WURZEL = Path(__file__).resolve().parent.parent
_ORDNER = _WURZEL / "custom_components" / "byd_hvs_manager"
_spec = importlib.util.spec_from_file_location("fbm_logbuch_kern", _ORDNER / "logbuch_kern.py")
LK = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LK)
KARTE = (_ORDNER / "frontend" / "akku-steuerung-card.js").read_text(encoding="utf-8")
GOLDEN = _WURZEL / "dev" / "s1" / "golden"


def _regex(js: str) -> list[tuple[str, str]]:
    """Alle /…/i in einem Stück der Karte → (Muster, Schalter)"""
    return re.findall(r"/((?:\\.|[^/\\\n])+)/([a-z]*)", js)


def _kern(modul: str, **rollen: str):
    """Attrappe eines Ablaufs aus diesem Modul."""
    klasse = type("Kern", (), {"__module__": f"paket.{modul}"})
    k = klasse()
    k.r = types.SimpleNamespace(**rollen)
    return k


def _zeilen(name: str):
    """(Szenario, Schlüssel, deutsche Zeile, englische Zeile) aus dem Prüfstand."""
    rollen = LK.AUTOMATIKEN[f"{name}_kern"]
    golden = json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))
    if "szenarien" not in golden:  # Spitzen kappen ohne Web-Zugang: eigener Aufbau; Englisch gibt es nur für einen Teil
        for n, welten in golden["en"].items():
            for de, en in zip(golden["de"][n], welten, strict=True):
                for a, b in zip(de["logbuch"], en["logbuch"], strict=True):
                    yield n, rollen["stufe"], a[1], b[1]
        return
    for s in golden["szenarien"]:
        de, en = ([x for x in s[sp]["spur"] if x[1] == "logbuch"] for sp in ("de", "en"))
        for a, b in zip(de, en, strict=True):
            k = rollen["stufe"] if "stufe" in rollen else rollen["stufe_f" if "einspeis" in a[4] else "stufe_k"]
            yield s["name"], k, a[3], b[3]


class WieDieKarteTest(unittest.TestCase):
    """Weicht eine Regel ab, zählte dieselbe Zeile mit 2.0 anders als vorher."""

    def setUp(self) -> None:
        self.rev = re.search(r"^const AKS_REV = \{\n(.*?)^\};", KARTE, re.S | re.M).group(1)

    def test_warnung_und_haette(self) -> None:
        for name, unser in (("warn", LK.WARN_RE), ("would", LK.HAETTE_RE)):
            zeile = re.search(rf"^  {name}: .*$", self.rev, re.M).group()
            self.assertEqual(_regex(zeile), [(unser.pattern, "i")], name)
            self.assertTrue(unser.flags & re.I)

    def test_eingriff_je_automatik(self) -> None:
        did = self.rev[self.rev.index("did:"):]
        karte = {k: m for k, m, _ in re.findall(r"(\w+): /((?:\\.|[^/\\\n])+)/([a-z]*)", did)}
        self.assertEqual(karte, {k: r.pattern for k, r in LK.EINGRIFF_RE.items()})

    def test_reserve(self) -> None:
        zeile = re.search(r"^const aksRevRes = .*$", KARTE, re.M).group()
        self.assertEqual([m for m, _ in _regex(zeile)], [r.pattern for r in LK.RESERVE_RE])

    def test_reihenfolge(self) -> None:
        self.assertRegex(KARTE, r"AKS_REV\.warn\.test\(m\) \? \"warn\" : AKS_REV\.would\.test\(m\) \? \"would\" : ")
        self.assertEqual(LK.art("brk", "bremst nicht, ließ sich nicht stellen (nur beobachtet)"), LK.WARNUNG)
        self.assertEqual(LK.art("brk", "bremst auf 3 kW (nur beobachtet)"), LK.HAETTE)


class PruefstandTest(unittest.TestCase):
    """Alle Zeilen aus dev/s1/golden."""

    def test_beide_sprachen_gleich(self) -> None:
        for modul in LK.AUTOMATIKEN:
            name = modul.removesuffix("_kern")
            arten: dict[str, set[str]] = {}
            for szenario, k, de, en in _zeilen(name):
                a = (LK.art(k, de), LK.reserve(k, de))
                self.assertEqual(a, (LK.art(k, en), LK.reserve(k, en)), f"{name} {szenario}: {de} / {en}")
                arten.setdefault(k, set()).add(a[0])
            with self.subTest(name):
                self.assertEqual(set(arten), set(LK.AUTOMATIKEN[modul].values()))
                for k, da in arten.items():
                    self.assertIn(LK.EINGRIFF, da, k)
                    self.assertIn(LK.INFO, da, k)

    def test_reserve(self) -> None:
        for name in ("reserve", "entlade_bremse"):
            for szenario, k, de, _ in _zeilen(name):
                if LK.art(k, de) in (LK.HAETTE, LK.EINGRIFF):  # die Karte zeichnet „würde“ als Linie
                    self.assertIsNotNone(LK.reserve(k, de), f"{name} {szenario}: {de}")
        self.assertEqual(LK.reserve("res", "senkt Reserve 40 → 39 % · Ladestand 45 %"), 39)
        self.assertEqual(LK.reserve("res", "Reserve wieder auf den Startwert 40 % · Ladestand 45 %"), 40)
        self.assertIsNone(LK.reserve("gr", "senkt Netz-Ladeleistung 40 → 39 %"))

    def test_keine_vergessen(self) -> None:
        """Alle, die die Karte zählt. Fehlt ein Ablauf, nähme sie für ihn still wieder den Wortlaut."""
        self.assertEqual({k for rollen in LK.AUTOMATIKEN.values() for k in rollen.values()}, set(LK.EINGRIFF_RE))
        self.assertEqual({m.removesuffix("_kern") for m in LK.AUTOMATIKEN}, {
            "ausgleich", "entlade_bremse", "kalibrierhilfe", "lade_bremse", "lade_grenze", "lastspitzen", "netzladen_sanft", "netzziel",
            "reserve", "spitzen_modbus", "vollladen", "winter_schonung", "zeitplan"})

    def test_jede_rolle_gibt_es(self) -> None:
        for modul, rollen in LK.AUTOMATIKEN.items():
            code = (_ORDNER / f"{modul}.py").read_text(encoding="utf-8")
            for rolle in rollen:
                self.assertRegex(code, rf"r\.{rolle}\b", f"{modul}: {rolle}")


class KennungTest(unittest.TestCase):
    STUFE = "input_select.akku_lade_bremse"

    def setUp(self) -> None:
        self.kern = _kern("lade_bremse_kern", stufe=self.STUFE)

    def test_aktiv(self) -> None:
        for text, soll in (("bremst auf 3.2 kW · Zelle M3", "eingriff"), ("würde bremsen (nur beobachtet) auf 3 kW", "haette"),
                           ("gelöst (Bremse ausgeschaltet)", "info"), ("Achtung: ließ sich nicht stellen", "warnung")):
            self.assertEqual(LK.kennung(self.kern, self.STUFE, text, True), {"art": soll}, text)

    def test_beobachtet(self) -> None:
        """2.0 hat nichts getan: weder Eingriff noch Warnung, aber „gelöst“ bleibt ohne Wertung."""
        for text, soll in (("bremst auf 3.2 kW · Zelle M3", "haette"), ("Achtung: ließ sich nicht stellen", "haette"),
                           ("gelöst (Bremse ausgeschaltet)", "info")):
            self.assertEqual(LK.kennung(self.kern, self.STUFE, text, False), {"art": soll}, text)

    def test_eigene_zeile_des_treibers(self) -> None:
        """„Nur beobachten – würde melden: … ließ sich nicht …“ zählt nicht (nach dem Wortlaut war es eine Warnung)."""
        self.assertEqual(LK.kennung(self.kern, self.STUFE, None, False), {"art": "info"})
        self.assertEqual(LK.kennung(self.kern, self.STUFE, None, False, "start"), {"art": "info"})

    def test_vollladen_gedachter_start(self) -> None:
        """Vollladen meldet den Start nur; im Probelauf zählt genau diese Zeile, sonst hieße es „kein Eingriff“ (Z-188)."""
        k = _kern("vollladen_kern", stufe=self.STUFE)
        for anlass, aktiv, soll in (("start", False, "haette"), ("start", True, "info"), (None, False, "info"), ("ende", False, "info"),
                                    ("vorschau", False, "info"), ("erinnerung", False, "info"), ("fehler", False, "info")):
            self.assertEqual(LK.kennung(k, self.STUFE, None, aktiv, anlass), {"art": soll}, (anlass, aktiv))
        code = (_ORDNER / "vollladen_kern.py").read_text(encoding="utf-8")
        self.assertEqual(code.count('_meldung("start"'), 1)  # sonst zählte ein Start mehrmals
        for name in ("zeitplan", "winter_schonung", "ausgleich"):  # die anderen, die selbst laden, schreiben „startet: …“
            self.assertTrue(any(LK.art(schluessel, de) == LK.EINGRIFF for _, schluessel, de, _ in _zeilen(name) if de.startswith("startet:")), name)

    def test_reserve(self) -> None:
        k = _kern("reserve_kern", stufe="input_select.res")
        self.assertEqual(LK.kennung(k, "input_select.res", "senkt Reserve 40 → 39 % · Ladestand 45 %", False),
                         {"art": "haette", "reserve": 39})

    def test_nur_am_stufen_helfer(self) -> None:
        text = "bremst auf 3 kW"
        self.assertEqual(LK.kennung(self.kern, "input_boolean.anders", text, True), {})
        self.assertEqual(LK.kennung(self.kern, None, text, True), {})
        self.assertEqual(LK.kennung(None, self.STUFE, text, True), {})
        self.assertEqual(LK.kennung(_kern("steuerung_kern", modus="input_select.akku_modus"), "input_select.akku_modus", text, True), {})

    def test_netzziel_hat_zwei(self) -> None:
        k = _kern("netzziel_kern", stufe_k="input_select.k", stufe_f="input_select.f", merker="input_text.m")
        self.assertEqual([LK.automatik(k, e) for e in ("input_select.k", "input_select.f", "input_text.m")], ["peaks", "feed_in", None])


class LesenTest(unittest.TestCase):
    """Die Abfrage gegen die Tabellen des Recorders (nur die Spalten, die sie braucht)."""

    ID, FREMD = "input_select.akku_lade_bremse", "input_select.akku_vollladen"

    def setUp(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("CREATE TABLE event_types (event_type_id INTEGER PRIMARY KEY, event_type TEXT);"
                              "CREATE TABLE event_data (data_id INTEGER PRIMARY KEY, shared_data TEXT);"
                              "CREATE TABLE events (event_id INTEGER PRIMARY KEY, event_type_id INTEGER, data_id INTEGER,"
                              " time_fired_ts REAL);"
                              "INSERT INTO event_types VALUES (1, 'logbook_entry'), (2, 'anderes');")

    def _dazu(self, zeit: float, daten: str | None, typ: int = 1) -> None:
        nr = None
        if daten is not None:
            nr = self.db.execute("INSERT INTO event_data (shared_data) VALUES (?)", (daten,)).lastrowid
        self.db.execute("INSERT INTO events (event_type_id, data_id, time_fired_ts) VALUES (?, ?, ?)", (typ, nr, zeit))

    def _lesen(self, von: float, ids: set[str]) -> list[dict]:
        return LK.eintraege(self.db.execute(LK.SQL, {"typ": "logbook_entry", "von": von}).fetchall(), ids, "byd_hvs_manager")

    def test_lesen(self) -> None:
        def j(**x) -> str:
            return json.dumps({"name": "Lade-Bremse", "message": "bremst", "domain": "byd_hvs_manager", "entity_id": self.ID, **x},
                              separators=(",", ":"))
        self._dazu(300.654321, j(art="info"))
        self._dazu(200.123456, j(art="haette", reserve=39))
        self._dazu(99.9, j(art="eingriff"))  # vor dem Zeitraum
        self._dazu(201, j(art="eingriff", entity_id=self.FREMD))
        self._dazu(202, j())  # ohne Kennung: vor dem Update
        self._dazu(203, j(art="eingriff", domain="automation"))
        self._dazu(204, j(art="eingriff"), typ=2)
        self._dazu(205, '{"art": kaputt')
        self._dazu(206, None)
        self._dazu(207, j(art=5))
        self._dazu(208, '["art"]')
        self.assertEqual(self._lesen(100, {self.ID}), [
            {"when": 200.123456, "entity_id": self.ID, "art": "haette", "reserve": 39},
            {"when": 300.654321, "entity_id": self.ID, "art": "info"}])
        self.assertEqual([x["entity_id"] for x in self._lesen(100, {self.ID, self.FREMD})], [self.ID, self.FREMD, self.ID])
        self.assertEqual(self._lesen(400, {self.ID}), [])
        for art in ("info", "eingriff", "haette", "warnung"):  # genau gleiche Zeit: in der Reihenfolge des Schreibens
            self._dazu(500.5, j(art=art))
        self.assertEqual([x["art"] for x in self._lesen(500, {self.ID})], ["info", "eingriff", "haette", "warnung"])


if __name__ == "__main__":
    unittest.main()
