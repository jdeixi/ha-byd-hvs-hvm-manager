"""Ergebnisse und Gründe von Tagesarchiv, Tageslogs und BMS-Log in jeder Sprache (meldetexte.py), ohne Home Assistant:

    python3 -m unittest discover -s tests -v

Die echten Läufe (archiv_reader, bmslog_reader, recorder_lesen) über erfundene Datenbanken und einen nachgebauten Akku.
Deutsch muss Zeichen für Zeichen kommen wie vor der Umstellung: meldetexte_vorher.json, erzeugt mit dem Stand davor:

    FBM_KOMPONENTE=<alter Stand>/custom_components/byd_hvs_manager python3 tests/test_meldetexte.py golden
"""

from __future__ import annotations

import ast
import asyncio
from contextlib import contextmanager
import copy
from datetime import date, datetime, timedelta, timezone
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import types
from types import SimpleNamespace
import unittest
from unittest import mock

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "dev" / "s1"))
from welt import KOMPONENTE, kern_laden  # noqa: E402

VORHER = Path(__file__).with_name("meldetexte_vorher.json")
CORE, READER = kern_laden("archiv_core"), kern_laden("archiv_reader")
BCORE, BREADER = kern_laden("bmslog_core"), kern_laden("bmslog_reader")
REC = kern_laden("recorder_lesen")
ZAEHLER = ("sensor.akku_geladen", "sensor.akku_entladen")


# ---- erfundene Datenbank von Home Assistant -----------------------------------------------------------------------------
class Db:
    """Zwei Stunden eines Tages, jede Minute eine Abfrage. ``tuerme``: {Turm: Zahl der Module}."""

    def __init__(self, ordner, tuerme=None, tage=(1,), zellen=32, typ="HVS", ohne=(), leer=(), zaehler="kWh", summe=1):
        self.pfad = str(Path(ordner) / "ha.db")
        heute = datetime.now(timezone.utc).date()
        con = sqlite3.connect(self.pfad)
        con.executescript("""
            CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
            CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
            CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, state TEXT, last_updated_ts REAL,
                                 attributes_id INTEGER);
            CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, unit_of_measurement TEXT,
                has_sum INTEGER);
            CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INTEGER, start_ts REAL, sum REAL);""")
        ids = {}

        def zeile(eid, t, state, attrs=None):
            if eid not in ids:
                ids[eid] = con.execute("INSERT INTO states_meta (entity_id) VALUES (?)", (eid,)).lastrowid
            aid = attrs and con.execute("INSERT INTO state_attributes (shared_attrs) VALUES (?)",
                                        (json.dumps(attrs),)).lastrowid
            con.execute("INSERT INTO states (metadata_id, state, last_updated_ts, attributes_id) VALUES (?, ?, ?, ?)",
                        (ids[eid], state, t, aid))

        tuerme = {1: 2} if tuerme is None else tuerme
        werte = {"soc": "55", "p": "-500", "u": "210.0", "i": "-2.4", "tmin": "18", "tmax": "20", "lo": "3300", "hi": "3310",
                 "ulink": "211.0", "ech": "100.0", "edis": "90.0", "typ": typ}
        for vor in tage:
            t0 = datetime(*(heute - timedelta(days=vor)).timetuple()[:3], 10, tzinfo=timezone.utc).timestamp()
            for k in range(120):
                t = t0 + 60 * k
                for turm, module in tuerme.items():
                    for m in range(1, module + 1):
                        zeile(f"sensor.byd_tower_{turm}_module_{m}", t, "3.305",
                              {"cell_voltages": [3300 + k // 10] * zellen})
                    if k == 0:
                        sensoren = CORE.logs_entities("byd", turm, len(tuerme) > 1)[0]
                        for schluessel, eid in sensoren.items():
                            if schluessel in werte and schluessel not in ohne and werte[schluessel] is not None:
                                zeile(eid, t, "unknown" if schluessel in leer else werte[schluessel])
                if k == 0:
                    zeile("sensor.byd_state_of_charge", t, "55")
        for eid in ZAEHLER if zaehler else ():
            mid = con.execute("INSERT INTO statistics_meta (statistic_id, unit_of_measurement, has_sum) VALUES (?, ?, ?)",
                              (eid, zaehler, summe)).lastrowid
            beginn = datetime(*(heute - timedelta(days=3)).timetuple()[:3], tzinfo=timezone.utc).timestamp()
            con.executemany("INSERT INTO statistics (metadata_id, start_ts, sum) VALUES (?, ?, ?)",
                            [(mid, beginn + 3600 * h, 5 + h / 10) for h in range(72)])
        con.commit()
        con.close()

    def __call__(self, _pfad):
        return sqlite3.connect(self.pfad)


class Ort:
    """Konfigurationsordner auf Zeit: Archiv und Tageslogs wie in Home Assistant."""

    def __init__(self, **kw):
        self.tmp = tempfile.mkdtemp()
        self.conf = Path(self.tmp).resolve() / "config"
        self.daten = self.conf / "byd"
        self.out, self.logs = self.daten / "archiv", self.daten / "tage"
        self.daten.mkdir(parents=True)
        self.db = Db(self.conf, **kw)

    def run(self, energy=None, logs=None, con=None, catchup=2):
        r = READER.run(str(self.conf / "home-assistant_v2.db"), str(self.out), "UTC", catchup, energy,
                       str(logs) if logs else None, None, con=con or self.db)
        return r["result"]

    def heute(self, logs=None):
        return READER.logs_today(str(self.conf / "home-assistant_v2.db"), str(self.out), "UTC", str(logs or self.logs),
                                 con=self.db)["result"]

    def check(self, energy=ZAEHLER, con=None):
        r = READER.check(str(self.conf / "home-assistant_v2.db"), str(self.out), energy, "UTC", con=con or self.db)
        return r["fehler"]

    def merkliste(self, aendern):
        led = CORE._logs_ledger(str(self.out))
        aendern(led)
        CORE._logs_save(str(self.out), led)

    def index(self, **neu):
        pfad = self.out / "index.json"
        pfad.write_text(json.dumps([dict(e, **neu) for e in json.loads(pfad.read_text())]))


@contextmanager
def ort(**kw):
    o = Ort(**kw)
    try:
        yield o
    finally:
        shutil.rmtree(o.tmp, ignore_errors=True)


def _wirft(err):
    def con(_pfad):
        raise err
    return con


def archiv():  # noqa: PLR0915
    """→ (Name, Text) für jeden Ausgang von Tagesarchiv, Tageslogs und Zählerprüfung"""
    with ort(tage=(1, 2)) as o:
        yield "archiv", o.run()
        yield "archiv, nichts neu", o.run()
        o.index(ix=0)
        yield "archiv, nachgerechnet", o.run()
        yield "archiv, Zähler", o.run(ZAEHLER)
        yield "archiv, Zähler fehlt", o.run(("sensor.a", "sensor.b"))
        yield "archiv und Tageslogs", o.run(ZAEHLER, o.logs)
        yield "Tageslogs, nichts neu", o.run(None, o.logs)
        yield "Tageslogs, Ordner fehlt", o.run(None, "/gibt/es/nicht")
        yield "Zähler und Tageslogs gehen nicht", o.run(("sensor.a", "sensor.b"), o.conf / "www" / "x")
        yield "Prüfung, Zähler fehlt", o.check(("sensor.a", "sensor.b"))
        yield "Prüfung, Datenbank", o.check(con=_wirft(REC.LeseFehler("zu")))
        yield "Prüfung, unerwartet", o.check(con=_wirft(RuntimeError("x")))
        yield "Prüfung, ein Zähler", o.check(("sensor.a", ""))
        with mock.patch.object(READER, "_RUN", SimpleNamespace(acquire=lambda **_: False)):
            yield "Prüfung, läuft gerade", o.check()

        def alt(led):
            for tag in led["dirs"][str(o.logs)].values():
                tag.update(r=1, n=9999)
        o.merkliste(alt)
        yield "Tageslogs, alter Stand", o.run(None, o.logs)
        for f in o.logs.glob("*_SEC.log"):
            f.write_text("fremd")
        yield "Tageslogs, fremd", o.run(None, o.logs)
        o.merkliste(lambda led: led.setdefault("mnt", {}).update({str(o.logs): str(o.conf / "nas")}))
        yield "Tageslogs, Speicher weg", o.run(None, o.logs)
    with ort(tage=(1, 2)) as o:
        with mock.patch.object(CORE, "CONNECT", o.db):
            r = CORE.run(str(o.out), CORE.DEFAULT_DB, tzname="UTC", catchup=2, logs=str(o.logs), logs_budget=-1)
        yield "Tageslogs, Zeit um", r["text"]
    with ort(tage=(0,)) as o:
        yield "Tageslogs heute", o.heute()
        yield "Tageslogs heute, www", o.heute(o.conf / "www")
        yield "Tageslogs heute, kein Ordner", READER.logs_check(str(o.conf / "x.db"), str(o.out), "/gibt/es/nicht")
        with mock.patch.object(CORE, "logs_target", side_effect=RuntimeError("x")):
            yield "Ordner, unerwartet", READER.logs_check("", "", "")
        with mock.patch.object(CORE, "open", side_effect=PermissionError, create=True):
            yield "Ordner gesperrt", READER.logs_check(str(o.conf / "x.db"), str(o.out), str(o.logs))
        with mock.patch.object(CORE, "discover", side_effect=ValueError("x")):
            yield "Tageslogs, Fehler", o.heute()
        with mock.patch.object(CORE, "discover", side_effect=REC.LeseFehler("zu")):
            yield "Tageslogs, Datenbank", o.heute()
        with READER._RUN:
            yield "Tageslogs, läuft schon", o.heute()
            yield "Archiv, läuft schon", o.run()
        with mock.patch.object(CORE, "take_lock", return_value=None):
            yield "Tageslogs, gesperrt", o.heute()
            yield "Archiv, gesperrt", o.run()
        (o.out / CORE.LOCK / "x").mkdir(parents=True)
        yield "Sperrdatei", o.run()
        yield "Sperrdatei, Tageslogs", o.heute()
    for name, kw in (("vier Türme", {"tuerme": {1: 1, 2: 1, 3: 1, 4: 1}}), ("Lücke", {"tuerme": {1: 1, 3: 1}}),
                     ("ungleich", {"tuerme": {1: 1, 2: 2}}), ("Sensoren fehlen", {"ohne": ("soc", "p")}),
                     ("HVM", {"typ": "HVM"}), ("16 Zellen", {"zellen": 16, "typ": None}),
                     ("ohne Werte", {"leer": ("soc", "p")}),
                     ("keine Module", {"tuerme": {}})):
        with ort(tage=(0,), **kw) as o:
            yield f"Tageslogs, {name}", o.heute()
            if name == "keine Module":
                yield "Archiv, keine Module", o.run()
    for name, kw in (("Einheit", {"zaehler": "MJ"}), ("ohne Summe", {"summe": 0})):
        with ort(**kw) as o:
            yield f"Zähler, {name}", o.run(ZAEHLER)
            yield f"Prüfung, {name}", o.check()
    with ort() as o:
        yield "Zähler, nur einer", o.run((ZAEHLER[0], ""))
        yield "Zähler, zweimal derselbe", o.run((ZAEHLER[0], ZAEHLER[0]))
        yield "Datenbank zu", o.run(con=_wirft(REC.LeseFehler("OperationalError: zu")))
        yield "unerwartet", o.run(con=_wirft(RuntimeError("x")))
        with mock.patch.object(CORE, "logs_today", side_effect=RuntimeError("x")):
            yield "Tageslogs, unerwartet", o.heute()
        yield "ohne Recorder", READER.run(str(o.conf / "x.db"), str(o.out), "UTC", 2)["result"]
        CORE.STOP.set()
        try:
            yield "Archiv, Abbruch", o.run(con=lambda _p: CORE._sleep(1))
        finally:
            CORE.STOP.clear()


# ---- nachgebauter Akku --------------------------------------------------------------------------------------------------
class Leitung:
    """Antwortet wie der Akku auf Modbus; ``art`` bestimmt, was beim Lesen des Logs schiefgeht."""

    def __init__(self, art="ok", uhr=True):
        self.art, self.uhr, self.rest, self.log = art, uhr, b"", False

    def settimeout(self, _s):
        pass

    def close(self):
        pass

    def sendall(self, frame):
        fc, addr, zahl = frame[1], frame[2] << 8 | frame[3], frame[4] << 8 | frame[5]
        self.log = self.log or fc == 16
        if fc == 16:
            antwort = frame[:6]
        elif addr == 0x0063:
            j = datetime.now(timezone.utc)
            antwort = bytes([1, 3, 6, j.year - 2000, j.month, j.day, j.hour, j.minute, j.second])
            if not self.uhr:
                self.rest = b""
                return
        elif addr == 0x05A1:
            antwort = bytes([1, 3, 2]) + (b"\x00\x00" if self.art == "ohne Log" else b"\x88\x01")
        else:
            antwort = bytes([1, 3, 2 * zahl]) + bytes(2 * zahl)
        antwort += BCORE.crc16(antwort)
        if self.log and self.art == "getrennt":
            antwort = b""
        elif self.log and self.art == "Modbus":
            antwort = bytes([1, 0x80 | fc, 2, 0, 0])
        elif self.log and self.art == "Prüfsumme":
            antwort = antwort[:-1] + bytes([antwort[-1] ^ 1])
        self.rest = antwort

    def recv(self, n):
        teil, self.rest = self.rest[:n], self.rest[n:]
        return teil


def bmslog():
    """→ (Name, Text) für jeden Ausgang beim Lesen des BMS-Logs"""
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "bms.db"

    def lesen(**kw):
        return BREADER.read(str(db), str(tmp / "e.json"), "192.0.2.1", 8080, [1], "UTC", **kw)["result"]
    uhr = SimpleNamespace(time=itertools.count().__next__)  # je Blick auf die Uhr eine Sekunde weiter
    try:
        with mock.patch.object(BCORE, "_sleep"), mock.patch.object(BCORE, "time", uhr), \
                mock.patch.object(BCORE.socket, "create_connection") as verbinden:
            verbinden.side_effect = OSError("keine Route")
            yield "nicht erreichbar", lesen()
            verbinden.side_effect = lambda *_a, **_k: Leitung(uhr=False)
            yield "Uhr", lesen()
            for art in ("ok", "getrennt", "Modbus", "Prüfsumme", "ohne Log"):
                verbinden.side_effect = lambda *_a, art=art, **_k: Leitung(art)
                yield art, lesen()
            with mock.patch.object(BCORE, "cmd_read", side_effect=ValueError("x")):
                yield "unerwartet", lesen()
        BCORE.STOP.set()
        try:
            with mock.patch.object(BCORE.socket, "create_connection", side_effect=OSError):
                yield "Abbruch", lesen()
        finally:
            BCORE.STOP.clear()
        with BREADER._RUN:
            yield "läuft schon", lesen()
        # Irgendein anderer Prozess, der lebt: Der Elternprozess taugt dafür nicht, im Container hat Python keinen (PID 0)
        (tmp / "bms.db.lock").write_text(str(os.getpid() + 1))
        with mock.patch.object(BCORE.os, "kill"):
            yield "Skript liest", lesen()
        (tmp / "bms.db.lock").unlink()
        db.unlink()
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, code INTEGER, ts_utc TEXT)")
        con.close()
        yield "Vorabversion", lesen()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def recorder():
    """→ (Name, Text) für jeden Fehler der Lese-Verbindung"""
    namen = ("homeassistant", "homeassistant.helpers", "homeassistant.helpers.recorder", "sqlalchemy")
    ha, helpers, rec, sql = (types.ModuleType(n) for n in namen)
    sql.text = str
    schleife = asyncio.new_event_loop()
    faden = threading.Thread(target=schleife.run_forever, daemon=True)
    faden.start()

    def fragen(warten=5, stop=False, loop=schleife, job=None):
        ereignis = threading.Event()
        if stop is True:
            ereignis.set()
        rec.session_scope = None
        rec.get_instance = lambda _h: SimpleNamespace(async_add_executor_job=job)
        hass = SimpleNamespace(loop=loop, loop_thread_id=None)
        try:
            REC.fuer_recorder(hass, ereignis, warten)(None).execute("SELECT 1")
        except REC.LeseFehler as err:
            return err.args[0]
        raise AssertionError("kein Fehler")

    async def ewig(_f):
        await asyncio.sleep(60)

    async def weg(_f):
        raise asyncio.CancelledError

    async def kaputt(_f):
        raise RuntimeError("zu")
    with mock.patch.dict(sys.modules, {n: None for n in namen}):
        yield "ohne Recorder", fragen()
    with mock.patch.dict(sys.modules, dict(zip(namen, (ha, helpers, rec, sql)))):
        yield "Abbruch", fragen(stop=True)
        yield "Zeit um", fragen(warten=0, job=ewig)
        yield "abgebrochen", fragen(job=weg)
        yield "Datenbank", fragen(job=kaputt)
        zu = asyncio.new_event_loop()
        zu.close()
        yield "Home Assistant zu", fragen(loop=zu)
    schleife.call_soon_threadsafe(schleife.stop)
    faden.join()
    schleife.close()


def alle():
    """{„Bereich: Name“: Text}, der Text noch mit seinem Code."""
    return {f"{f.__name__}: {name}": text for f in (archiv, bmslog, recorder) for name, text in f()}


def fest(text):
    """Ohne das, was von Lauf zu Lauf anders ist: Ordner, Tage, Uhrzeit, Prozess, Dauer."""
    heute = datetime.now(timezone.utc).date()
    text = re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d", "<Zeit>", str(text))
    text = re.sub(r"\d{4}-\d\d-\d\d", lambda m: f"<Tag −{(heute - date.fromisoformat(m[0])).days}>", text)
    text = re.sub(r"(?:/private)?(?:/[\w.-]+)+/(config|tmp\w+)(?=/|\b)", "<Ordner>", text)
    return re.sub(r"\d+(?= s$)", "<n>", re.sub(r"(?<=PID )\d+", "<n>", text))


if __name__ == "__main__" and sys.argv[1:] == ["golden"]:
    VORHER.write_text(json.dumps({k: fest(v) for k, v in alle().items()}, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    sys.exit(0)

MT, S = kern_laden("meldetexte"), kern_laden("sprachen")
PRUEF = "qps"
# Außerhalb der Klammern der Prüfsprache steht nur, was in keiner Sprache anders heißt: Namen, Ordner, Trennzeichen und
# die Fehler anderer Programme
FREI = re.compile(r"<Tag −\d>|<Zeit>|<Ordner>[\w/.]*|/gibt/es/nicht|sensor\.[\w<>]+|RuntimeError: \w+|ValueError: x|"
                  r"LeseFehler: zu|PermissionError|OperationalError: zu|import of [\w.]+ halted; None in sys.modules|"
                  r"Event loop is closed|keine Route|'MJ'|1005a0|HVM|\bha\b|\bzu\b|<n>|\d+|[ ,;:()]")


def _klammern(text):
    """„noch {n} min“ → „⟦noch ⟧{n}⟦ min⟧“: Eingesetztes steht außerhalb."""
    return "".join(x if re.fullmatch(r"\{\w+\}", x) else f"⟦{x}⟧" for x in re.split(r"(\{\w+\})", text) if x)


class LaeufeTest(unittest.TestCase):
    """Jeder Ausgang der echten Läufe, dreimal angezeigt: deutsch, englisch und in der Prüfsprache."""

    @classmethod
    def setUpClass(cls):
        with mock.patch.object(READER, "_LOGGER"), mock.patch.object(BREADER, "_LOGGER"):
            cls.texte = alle()

    def setUp(self):
        S._GELADEN[PRUEF] = {"meldetexte": {x: _klammern(x) for x in MT.TEXTE["en"].values()}}
        self.addCleanup(S._GELADEN.pop, PRUEF)

    def test_deutsch_wie_vorher(self):
        """Der Text selbst (Protokoll, gespeicherte Datei) und seine deutsche Anzeige."""
        soll = json.loads(VORHER.read_text(encoding="utf-8"))
        # Seither bewusst geändert: der Name der Einstellung in byd_hvs
        soll = {k: v.replace("„Module zusammenfassen“", "„Zelldaten pro Modul aggregieren“") for k, v in soll.items()}
        self.assertEqual({k: fest(v) for k, v in self.texte.items()}, soll)
        self.assertEqual({k: fest(MT.in_sprache(v, "de")) for k, v in self.texte.items()}, soll)

    def test_jede_andere_sprache(self):
        for name, text in self.texte.items():
            with self.subTest(name):
                en, qps = fest(MT.in_sprache(text, "en")), MT.in_sprache(text, PRUEF)
                self.assertEqual(fest(re.sub("[⟦⟧]", "", qps)), en)
                self.assertEqual(FREI.sub("", fest(re.sub("⟦[^⟦⟧]*⟧", " ", qps))), "", qps)
                self.assertEqual(fest(MT.in_sprache(text, "sv")), en)  # gibt es nicht: Englisch
                self.assertEqual(fest(MT.in_sprache(text, "fr")), en)  # nicht geladen: Englisch
                for wort in ("Fehler ", "nicht", "Akku", "Tag:", " und "):
                    self.assertNotIn(wort, re.sub("<[^>]*>|/gibt/es/nicht", "", en))

    def test_speichern(self):
        """Gespeichert wird der deutsche Text mit Code und Werten; danach lässt er sich wieder in jeder Sprache zeigen."""
        for name, text in self.texte.items():
            with self.subTest(name):
                neu = MT.aus_json(MT.als_json(text), str(text))
                self.assertEqual((neu, type(MT.in_sprache(neu, "en"))), (text, str))
                for sp in ("de", "en", PRUEF):
                    self.assertEqual(MT.in_sprache(neu, sp), MT.in_sprache(text, sp))

    def test_alle_codes_kommen_vor(self):
        """Jeder Code mindestens einmal in einem echten Lauf; was nur __init__.py und pruefung.py brauchen, prüft
        dev/test_meldetexte_ha.py mit Home Assistant."""
        def codes(t):
            if isinstance(t, MT.Meldetext):
                return {t.code}.union(*map(codes, t.werte.values()))
            return set().union(*map(codes, t)) if isinstance(t, tuple) else set()
        gesehen = set().union(*map(codes, self.texte.values())) - {MT._KETTE}
        self.assertEqual(set(MT.TEXTE["de"]) - gesehen, {
            "archiv_aktion_fehlt", "archiv_belegt", "archiv_rueckgabe", "bms_adresse", "bms_aktion_fehlt", "bms_belegt",
            "logs_kein_ordner", "logs_nur_intern", "recorder_aus"})


class QuelleTest(unittest.TestCase):
    MODULE = ("__init__", "archiv_core", "archiv_reader", "bmslog_core", "bmslog_reader", "pruefung", "recorder_lesen")

    def test_codes_und_platzhalter(self):
        """Jeder Aufruf nennt einen Code der Tabelle mit genau dessen Platzhaltern, und jeder Code wird gebraucht."""
        platz = {c: set(re.findall(r"\{(\w+)\}", x)) for c, x in MT.TEXTE["de"].items()}
        self.assertEqual({c: set(re.findall(r"\{(\w+)\}", x)) for c, x in MT.TEXTE["en"].items()}, platz)
        benutzt = set()
        for modul in self.MODULE:
            for n in ast.walk(ast.parse((KOMPONENTE / f"{modul}.py").read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "Meldetext":
                    a = n.args[0]
                    for c in [x.value for x in (a, *(ast.walk(a) if isinstance(a, ast.IfExp) else ()))
                              if isinstance(x, ast.Constant) and isinstance(x.value, str)]:
                        with self.subTest(modul=modul, zeile=n.lineno):
                            self.assertEqual({k.arg for k in n.keywords}, platz[c])
                        benutzt.add(c)
        self.assertEqual(benutzt, set(platz))


class MeldetextTest(unittest.TestCase):
    def test_wert_und_anzeige(self):
        t = MT.Meldetext("fehler", fehler=MT.Meldetext("logs_luecke", liste=[1, 3]))
        self.assertEqual(t, "Fehler: Tageslogs: Türme nicht lückenlos ab 1 (1, 3)")
        self.assertEqual(MT.in_sprache(t, "en"),
                         "Error: Daily logs: the towers must be numbered from 1 without gaps (here 1, 3)")
        self.assertEqual([MT.in_sprache(x, "en") for x in (None, "", "Text vom Skript")], [None, "", "Text vom Skript"])
        self.assertFalse(MT.verbinden([]))

    def test_uebersetzung_mit_falschem_platzhalter(self):
        S._GELADEN[PRUEF] = {"meldetexte": {MT.TEXTE["en"]["bms_lesen"]: "[{falsch}]"}}
        self.addCleanup(S._GELADEN.pop, PRUEF)
        self.assertEqual(MT.in_sprache(MT.Meldetext("bms_lesen", fehler="x"), PRUEF), "reading failed (x)")

    def test_kopie(self):
        t = MT.verbinden([MT.Meldetext("bms_weg"), "x"])
        for k in (copy.copy(t), copy.deepcopy(t), copy.deepcopy({"a": [t]})["a"][0]):
            self.assertEqual((k, MT.in_sprache(k, "en")), (t, "battery cannot be reached; x"))

    def test_gespeichertes_passt_nicht(self):
        """Der Text ist jünger als sein Code (das Skript des Pakets schreibt in dieselbe Datenbank), oder der Code ist
        fremd."""
        code = MT.als_json(MT.Meldetext("bms_weg"))
        self.assertIsInstance(MT.aus_json(code, "Akku nicht erreichbar"), MT.Meldetext)
        for c, text in ((code, "2026-12-24 08:00 ok, 3 neu, 12 s"), (None, "alt"), ("kaputt", "alt"), ("[1]", "alt"),
                        ("{}", "alt"), ('{"code": "gibt es nicht", "werte": {}}', "alt"),
                        ('{"code": "bms_lesen", "werte": {}}', "alt"), ('{"code": "", "werte": {}}', "alt"), (code, None)):
            with self.subTest(c):
                self.assertIs(MT.aus_json(c, text), text)
        self.assertIsNone(MT.als_json("Text vom Skript"))

    def test_letzter_lauf_des_bms_logs(self):
        """In der Datenbank steht er wie bisher; die Zusammenfassung kennt dazu den Code, die Ereignisliste nicht."""
        with tempfile.TemporaryDirectory() as tmp:
            db, js = f"{tmp}/bms.db", Path(tmp) / "e.json"
            with mock.patch.object(BCORE, "_sleep"), \
                    mock.patch.object(BCORE.socket, "create_connection", side_effect=OSError):
                r = BREADER.read(db, str(js), "192.0.2.1", 8080, [1], "UTC")
            con = sqlite3.connect(db)
            gespeichert = con.execute("SELECT value FROM meta WHERE key = 'letzter_lauf'").fetchone()[0]
            self.assertRegex(gespeichert, r"^\d{4}-\d\d-\d\d \d\d:\d\d Fehler: Akku nicht erreichbar$")
            liste = json.loads(js.read_text(encoding="utf-8"))["zusammenfassung"]
            self.assertEqual(liste["letzter_lauf"], gespeichert)
            for s in (r["summary"], BREADER.summary_only(db, "UTC")):  # gleich danach und nach einem Neustart
                self.assertEqual((set(s), s["letzter_lauf"]), (set(liste), gespeichert))
                self.assertEqual(MT.in_sprache(s["letzter_lauf"], "en"),
                                 gespeichert[:16] + " error: battery cannot be reached")
            skript = "2026-12-24 08:00 ok, 3 neu, 12 s"
            con.execute("UPDATE meta SET value = ? WHERE key = 'letzter_lauf'", (skript,))
            con.commit()
            con.close()
            self.assertEqual(MT.in_sprache(BREADER.summary_only(db, "UTC")["letzter_lauf"], "en"), skript)


class DiagnoseTest(unittest.TestCase):
    def test_diagnose_zeigt_den_text_wie_im_protokoll(self):
        """Die Diagnose nimmt die gespeicherten deutschen Texte, nicht die in der Sprache von Home Assistant."""
        quelle = (_REPO / "custom_components" / "byd_hvs_manager" / "diagnostics.py").read_text(encoding="utf-8")
        for anzeige, roh in (("bms.result", "bms.ergebnis"), ("bms.cannot_run()", "bms.kann_nicht()"), ("ar.result", "ar.ergebnis"),
                             ("ar.cannot_run()", "ar.kann_nicht()"), ("ar.logs_cannot()", "ar.logs_kann_nicht()"),
                             ("ar.logs_today", "ar.ergebnis_heute")):
            with self.subTest(roh=roh):
                self.assertNotIn(anzeige, quelle)
                self.assertIn(f"sauber({roh})", quelle)


if __name__ == "__main__":
    unittest.main()
