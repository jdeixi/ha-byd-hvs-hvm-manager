"""Übersetzungen der Integration und das Werkzeug dazu (werkzeuge/uebersetzen.py). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

- Quellen: Deutsch und Englisch haben dieselben Schlüssel und Platzhalter, jede Beschriftung in einem Satz hat ihre
  Quelle, und kein Text im Code bleibt ohne Weg in die Liste.
- Sprachdateien: Was eingetragen ist, ist fehlerfrei; eine begonnene Sprache ist vollständig.
- Fehlproben: Zu jeder Fehlerart gibt es eine falsche Übersetzung, und die Prüfung meldet genau diese Art.
- Prüfsprache: Eine erzeugte Übersetzung geht ganz durch Liste, Eintragen und Prüfen.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.dont_write_bytecode, _vorher = True, sys.dont_write_bytecode  # kein __pycache__ in werkzeuge/


def _laden(name: str, datei: Path):
    spec = importlib.util.spec_from_file_location(name, datei)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[name] = modul  # dataclass schlägt dort nach
    spec.loader.exec_module(modul)
    return modul


U = _laden("uebersetzen", WURZEL / "werkzeuge" / "uebersetzen.py")
S = _laden("sprachen_fuer_uebersetzungen", WURZEL / U.CC / "sprachen.py")
sys.dont_write_bytecode = _vorher
NODE = bool(shutil.which("node"))
TEILE = U.SCHICHTEN if NODE else ("dialog", "python")
PROBEN = ("sl", "fr", "pl")  # sl: vier Formen; fr: schmale Leerzeichen; pl: „many“ statt „other“
_FERTIG: dict[str, tuple] = {}


def quellen():
    """Texte und Festlegungen aus dem Repository; einmal gelesen."""
    if not _FERTIG:
        daten = U.daten_lesen(WURZEL)
        q = U.quellen_lesen(WURZEL, daten, TEILE)
        _FERTIG["q"] = (q, U.Beschriftungen(q, daten))
    return _FERTIG["q"]


# ---- Prüfsprache -------------------------------------------------------------------------------------------------------
# Übersetzt einen Eintrag der Liste ohne Wörterbuch: Wörter umgedreht, alles andere bleibt. Benutzt wird nur, was in der
# Liste steht – was einem Übersetzer dort fehlte, fehlte auch hier.

FEST = re.compile(r"\{[^{}\s]*\}|`[^`\n]*`|\]\([^)\s]*\)|https?://[^\s)]+|%[A-Za-z]|"
                  + "|".join(map(re.escape, sorted(U.MARKEN + U.EINHEITEN, key=len, reverse=True))))
ERSATZ = 0xE000  # Zeichen ohne Bedeutung, stehen vorübergehend für fertige Stellen


def _umgedreht(m: re.Match[str]) -> str:
    w = m.group(0)
    neu = w[::-1].capitalize() if w[0].isupper() else w[::-1].lower()
    return neu if neu != w else neu + "o"


def pruefsprache(text: str, sp: str, zitate: dict[str, str | None]) -> str:
    fertig: list[str] = []

    def merken(s: str) -> str:
        fertig.append(s)
        return chr(ERSATZ + len(fertig) - 1)

    def name(s: str) -> str:
        return zitate.get(s) or pruefsprache(s, sp, {})

    auf, zu = U.ANFUEHRUNG[sp]
    stellen: Counter[str] = Counter()

    def stelle(x: str) -> str:
        stellen[x] += 1
        return zitate.get(f"{x} ({stellen[x]}. Stelle)") or name(x)
    text = re.sub(r"„([^“]*)“", lambda m: merken(auf + stelle(m.group(1)) + zu), text)
    text = re.sub(r"\*\*([^*]+)\*\*", lambda m: merken(f"**{zitate.get(m[1] + ' (fett)') or name(m[1])}**")
                  if m[1] in zitate else m[0], text)
    for k in sorted(zitate, key=len, reverse=True):
        text = re.sub(rf"(?<=→ ){re.escape(k)}(?!\w)|(?<!\w){re.escape(k)}(?= →)", lambda m: merken(name(m[0])), text)
    text = FEST.sub(lambda m: merken(m.group(0)), text)
    text = U.WORT.sub(_umgedreht, text)
    while re.search(r"[\ue000-\uf8ff]", text):
        text = re.sub(r"[\ue000-\uf8ff]", lambda m: fertig[ord(m.group(0)) - ERSATZ], text)
    return text


def uebersetzt(e: dict, sp: str):
    """Ein Eintrag der Liste in der Prüfsprache."""
    if "vorgabe" in e:
        return e["vorgabe"]
    zitate = e.get("zitate", {})
    if "mehrzahl" not in e:
        text = pruefsprache(e["de"], sp, zitate)
        if "anfang" in e and not e["anfang"].startswith("wie "):
            text = e["anfang"] + text[text.rindex(" ("):]
        return text
    formen = {f: pruefsprache(U.ganz(e["de"]), sp, zitate) for f in e["mehrzahl"]["formen"]}
    if e["id"].startswith("python:") and e["mehrzahl"]["nach"] != "n":
        formen["zahl"] = e["mehrzahl"]["nach"]
    return formen


# ---- Der Leser für die Python-Texte ------------------------------------------------------------------------------------

class LeserTest(unittest.TestCase):
    """Jede Form, in der ein Text heute im Code steht oder nach dem Umbau stehen wird."""

    def _lesen(self, ausnahmen: dict | None = None, **module: str):
        with tempfile.TemporaryDirectory() as o:
            (Path(o) / U.CC).mkdir(parents=True)
            for name, quelle in module.items():
                (Path(o) / U.CC / f"{name}.py").write_text(quelle, encoding="utf-8")
            q = U.Quellen()
            U.python_lesen(Path(o), q, ausnahmen or {})
        return q

    def _texte(self, **module: str) -> dict[str, str]:
        return {t.id.partition(":")[2]: t.de for t in self._lesen(**module).texte if not t.offen}

    def test_tabelle(self) -> None:
        quelle = ('T = {"de": {"a": "Der Akku", "b": {"c": "ist " "voll", "d": ("eins", "zwei")}},\n'
                  '     "en": {"a": "The battery", "b": {"c": "is full", "d": ("one", "two")}}}\n')
        self.assertEqual(self._texte(m=quelle), {
            "m:The battery": "Der Akku", "m:is full": "ist voll", "m:one": "eins", "m:two": "zwei"})

    def test_paare(self) -> None:
        for quelle in ('GRUND = {"x": ("Der Akku ist voll", "The battery is full")}\n'
                       'def f(c, de): return GRUND[c][0 if de else 1]\n',
                       'GRUND = ("Der Akku ist voll", "The battery is full")\n',
                       'def f(sp): return satz(("Der Akku ist voll", "The battery is full"), __name__, sp)\n',
                       'def f(sp, x): return satz(("Der Akku ist voll", "The battery is full") if x else P, "a", sp)\n'):
            self.assertEqual(self._texte(m=quelle), {"m:The battery is full": "Der Akku ist voll"}, quelle)
        self.assertEqual(self._texte(m='FRIST = ("Wartezeit", "timeout")\n'), {"m:timeout": "Wartezeit"})
        self.assertEqual(self._texte(m='A = ("laden_w", "entladen_w")\nB = {"x": ("soc", "min_soc")}\n'), {}, "Codes")

    def test_kurze_paare_mit_ausgabe(self) -> None:
        """„läuft“ steht unter lauter Codes: Text ist es, weil der Code es über satz() ausgibt."""
        paar = 'ZUSTAND = {"x": ("lief", "ran"), "y": ("steht", "stopped")}\n'
        self.assertEqual(self._texte(m=paar), {})
        self.assertEqual(self._texte(m=paar + "def f(c, sp): return satz(ZUSTAND[c], __name__, sp)\n"),
                         {"m:ran": "lief", "m:stopped": "steht"})

    def test_bedingter_text(self) -> None:
        quelle = 'def f(de, sp):\n    return ("Der Akku" if de else "The battery") + ("voll" if sp == "de" else "full")\n'
        self.assertEqual(self._texte(m=quelle), {"m:The battery": "Der Akku", "m:full": "voll"})

    def test_f_string_ist_offen(self) -> None:
        """Einen f-String kann niemand nachschlagen: Er steht in keiner Liste, und die Prüfung meldet ihn."""
        q = self._lesen(m='def f(de, n):\n    return f"noch {n:.0f} Tage" if de else f"{n:.0f} days left"\n')
        self.assertEqual([(t.en, t.offen) for t in q.texte], [("{n:.0f} days left", "f-String")])
        b = U.Beschriftungen(q, U.Daten({}, {}, {}, {}, {}))
        self.assertIn("steht in keiner Liste", "\n".join(U.quellen_pruefen(q, b)[0]))
        b.daten.ausnahmen["noch_offen"] = {"m": ["{} days left"]}
        self.assertEqual(U.quellen_pruefen(q, b)[0], [])

    def test_ohne_weg(self) -> None:
        quelle = ('"""Der Kopf zählt nicht."""\n_LOGGER.warning("Die Datei fehlt noch")\n'
                  'def f():\n    raise HomeAssistantError("Der Akku ist nicht da")\n'
                  'def g(): return {"info": "please restart the integration"}\n')
        q = self._lesen(m=quelle)
        self.assertEqual([(m, z, t) for m, z, t, _ in q.ohne_weg],
                         [("m", 4, "Der Akku ist nicht da"), ("m", 5, "please restart the integration")])
        b = U.Beschriftungen(q, U.Daten({}, {}, {}, {}, {}))
        self.assertEqual(len(U.quellen_pruefen(q, b)[0]), 2)
        b.daten.ausnahmen["ohne_weg"] = {"grund": {"m": ["Der Akku ist nicht da", "please restart the integration"]}}
        self.assertEqual(U.quellen_pruefen(q, b)[0], [])

    def test_modul_nennt_der_aufruf(self) -> None:
        """sprachen.py sucht unter dem Modul des Aufrufs, nicht unter dem der Tabelle."""
        kern = 'T = {"de": {"a": "Der Akku"}, "en": {"a": "The battery"}}\nU2 = {"de": "Das Netz", "en": "The grid"}\n'
        treiber = ("from .sprachen import texte\nfrom . import kern\nfrom .kern import U2\n"
                   "def f(sp):\n    return texte(kern.T, __name__, sp), texte(U2, kern.__name__, sp)\n")
        self.assertEqual(self._texte(kern=kern, treiber=treiber),
                         {"treiber:The battery": "Der Akku", "kern:The grid": "Das Netz"})

    def test_laufvariable(self) -> None:
        q = self._lesen(m='A = {"de": "Der Akku", "en": "The battery"}\nB = {"de": "Das Netz", "en": "The grid"}\n'
                          "def f(sp): return [texte(x, __name__, sp) for x in (A, B)]\n")
        self.assertEqual([t.weg for t in q.texte], [True, True])

    def test_nur_logbuch(self) -> None:
        """Was der Code nur in der Sprache des Logbuchs liest, bleibt deutsch oder englisch."""
        quelle = ('T = {"de": {"log": "Die Bremse", "zu": "an und aus", "titel": "Der Akku"},\n'
                  '     "en": {"log": "The brake", "zu": "on and off", "titel": "The battery"}}\n'
                  "class K:\n    def __init__(self, sp):\n        self.t = texte(T, __name__, sp)\n"
                  "        self.tl = texte(T, __name__, logsprache(sp))\n"
                  '    def f(self): return self.tl["log"], self.t["titel"], self.t["zu"], self.tl["zu"]\n'
                  'def g(sp): return satz(("Nur im Logbuch", "Only in the logbook"), __name__, logsprache(sp))\n')
        q = self._lesen(m=quelle)
        self.assertEqual({t.en for t in q.texte}, {"on and off", "The battery"})
        self.assertEqual({en for _, en in q.nur_logbuch}, {"The brake", "Only in the logbook"})


# ---- Quellen: Deutsch, Englisch, Festlegungen --------------------------------------------------------------------------

class QuellenTest(unittest.TestCase):
    def test_dialoge_gleich_gebaut(self) -> None:
        o = WURZEL / U.CC
        de, en = (dict(U.flach(U.lesen_json(o / "translations" / f"{sp}.json"))) for sp in ("de", "en"))
        self.assertEqual(list(de), list(en))
        self.assertEqual((o / "strings.json").read_text(encoding="utf-8"),
                         (o / "translations" / "en.json").read_text(encoding="utf-8"))

    def test_festlegungen(self) -> None:
        """Beschriftungen mit Quelle, Platzhalter mit Beispiel, Satzstücke mit Satz, kein Text ohne Weg in die Liste."""
        q, b = quellen()
        self.assertEqual(U.quellen_pruefen(q, b)[0], [])
        self.assertGreater(Counter(t.schicht for t in q.texte)["dialog"], 500)  # nicht leer durchgelaufen
        self.assertGreater(Counter(t.schicht for t in q.texte)["python"], 300)

    def test_beispiele_der_meldungen(self) -> None:
        """Was in diesen Texten an der Stelle von {name}, {fehler} oder {liste} steht, ist etwas anderes als sonst: Das
        allgemeine Beispiel („Modul 2 (Turm 1) fehlt“) führte die Übersetzer in die Irre."""
        q, b = quellen()
        d, gesehen = b.daten.beispiele, 0
        for t in q.texte:
            if t.schicht != "python" or t.gruppe not in ("meldetexte", "wr_steuern"):
                continue
            eigene = {**d["je_gruppe"].get(f"python:{t.gruppe}", {}), **d["je_text"].get(t.id, {})}
            for klammer in U.KLAMMER.findall(" ".join(U.alle_formen(t.de))):
                gesehen += 1
                self.assertIn(klammer.strip("{}").split(":")[0], eigene, t.id)
        self.assertGreater(gesehen, 40)

    def test_andere_platzhalter(self) -> None:
        q = U.Quellen([U.Text("dialog:a", "dialog", "", "a", "seit {n} Tagen", "for {t} days")])
        b = U.Beschriftungen(q, U.Daten({}, {}, {}, {"platzhalter": {"n": "3", "t": "3"}}, {}))
        self.assertEqual(U.quellen_pruefen(q, b)[0], ["dialog:a: Deutsch und Englisch haben andere Platzhalter"])

    def test_unbekannte_beschriftung(self) -> None:
        """Ein Satz nennt etwas, das nirgends steht: in Anführungszeichen, fett und als Menüpfad."""
        q, b = quellen()
        for satz in ("Drücke „Gibt es nicht“.", "**Gibt es nicht** drücken.", "Einstellungen → Gibt es nicht → Akku"):
            neu = copy.copy(q)
            neu.texte = [U.Text("dialog:probe", "dialog", "", "probe", satz, satz)]
            neu.ohne_weg = []
            fehler = U.quellen_pruefen(neu, U.Beschriftungen(neu, b.daten))[0]
            self.assertTrue(any("ohne Quelle" in f and "Gibt es nicht" in f for f in fehler), (satz, fehler))

    @unittest.skipUnless(NODE, "Node fehlt")
    def test_original_nennt_beschriftungen_richtig(self) -> None:
        """Wo der deutsche oder englische Text eine Beschriftung anders nennt, steht der Grund in ausnahmen.json. Und nur
        dort: Eine Ausnahme, die niemand mehr braucht, ließe den nächsten falschen Namen an dieser Stelle durch."""
        q, b = quellen()
        for sp in ("de", "en"):
            anders = {i: m for s, i, m in U.zitate_im_original(q, b) if s == sp}
            erlaubt = b.daten.ausnahmen[f"zitat_{sp}"]
            self.assertEqual({i: m for i, m in anders.items() if i not in erlaubt}, {}, sp)
            self.assertEqual([i for i in erlaubt if i not in anders], [], f"{sp}: überflüssig")

    @unittest.skipUnless(NODE, "Node fehlt")
    def test_original_schreibt_beschriftungen_genau(self) -> None:
        """Dialoge und eigene Karten nennen jede Beschriftung so, wie sie auf dem Schirm steht, auch groß und klein."""
        q, b = quellen()
        falsch = []
        for t in (t for t in q.texte if t.schicht in ("dialog", "karte")):
            for sp in ("de", "en"):
                text = " ".join(U.alle_formen(getattr(t, sp)))
                da = Counter(x.rstrip(":") for x in [*U.zitate_finden(text, sp), *U.FETT.findall(text)])
                for z, quelle in b.finden(t)[0]:
                    soll = "" if quelle == "frei" else (b.wortlaut(quelle, z.inhalt, sp, {}) or "").rstrip(":")
                    if soll and (soll not in text if z.form == "pfad" else not da[soll]):
                        falsch.append(f"{sp} {t.id}: {soll}")
                    da[soll] -= z.form != "pfad"
        self.assertEqual(falsch, [])

    @unittest.skipUnless(NODE, "Node fehlt")
    def test_genannte_beschriftungen_zuerst(self) -> None:
        """Was ein Satz nennt, muss in Runde A liegen – sonst fehlt der Wortlaut, wenn der Satz an der Reihe ist."""
        q, b = quellen()
        spaet = {i for i in b.genannt if i in q.nach_id and U.runde_von(q.nach_id[i], b) == "B"}
        self.assertEqual({i for i in spaet if not b.finden(q.nach_id[i])[0]}, set())

    def test_sprachen_wie_in_der_integration(self) -> None:
        self.assertEqual(U.SPRACHEN, S.SPRACHEN)
        for sp in U.NEUE:
            formen = [S.form(sp, n) for n in range(200)]
            self.assertEqual(set(formen), set(U.formen_von("python", sp)), sp)
            self.assertEqual(sp in U.EINS_GENAU, [n for n, f in enumerate(formen) if f == "one"] == [1], sp)
        for name, je in U.daten_lesen(WURZEL).ha_namen.items():
            self.assertLessEqual(set(U.SPRACHEN), set(je), name)

    @unittest.skipUnless((HIER / "texte_de_en.json").exists(), "kein Abzug")
    def test_leser_findet_alles_aus_dem_abzug(self) -> None:
        """Der Abzug von test_sprachen.py kommt von einem anderen Leser: Was dort steht, kennt auch das Werkzeug."""
        q, b = quellen()
        abzug = json.loads((HIER / "texte_de_en.json").read_text(encoding="utf-8"))
        da = {(t.ort.partition(".py:")[0], U.geruest(t.en)) for t in q.texte if t.schicht == "python"}
        da |= {(m, U.geruest(en)) for m, en in q.nur_logbuch}
        weg = {(x["modul"], U.geruest(x["alt"][1])) for x in abzug.get("bewusst", ()) if "alt" in x}
        soll = {(m, U.geruest(en)) for m, liste in abzug["texte"].items() for _, en in liste
                if U.WORT.search(U.KLAMMER.sub("", en))}
        self.assertEqual({x for x in soll - da - weg if (WURZEL / U.CC / f"{x[0]}.py").exists()}, set())
        self.assertGreater(len(soll), 300)


# ---- Die Sprachdateien im Repository -----------------------------------------------------------------------------------

@unittest.skipUnless(NODE, "Node fehlt")
class SprachdateienTest(unittest.TestCase):
    def test_eingetragenes_ist_fehlerfrei(self) -> None:
        q, b = quellen()
        for sp in U.NEUE:
            stand = U.stand_lesen(WURZEL, sp, q)
            if stand.texte or stand.fehler or sp in U.PFLICHT:
                funde = U.stand_pruefen(stand, q, b, U.SCHICHTEN)
                funde += U.dateien_pruefen(WURZEL, WURZEL, stand, q, U.SCHICHTEN)
                self.assertEqual([f"{art} – {U.ARTEN[art]}: {wo} {m}" for art, wo, m in funde], [], sp)

    def test_keine_fremde_datei(self) -> None:
        """Eine Datei, die niemand liest (Tippfehler im Namen), fiele sonst nicht auf."""
        o = WURZEL / U.CC
        self.assertLessEqual({d.stem for d in (o / "translations").glob("*")}, {*U.SPRACHEN, *U.KOPIEN})
        self.assertLessEqual({d.name for d in (o / "uebersetzungen").glob("*")}, {f"{sp}.json" for sp in U.NEUE})


# ---- Fehlproben --------------------------------------------------------------------------------------------------------

MINI_DE = {
    "title": "BYD HVS/HVM Manager",
    "options": {"step": {
        "voll": {
            "title": "Vollladen",
            "description": "Lädt den Akku mit {p} W bis 95 % und meldet „{name} voll“. **Vorher einrichten:** die Stufe "
                           "„Aktiv“ und das Attribut „zeit“, siehe [Anleitung]({l_hilfe}).\n\n"
                           "- Einstellungen → Geräte\n- `sensor.akku`: BYD · 2,5 kWh"},
        "rand": {"title": "Zellen angleichen"}, "menue": {"title": "Vollladen (BMS genau halten)"}},
        "error": {"kurz": "Der Akku fehlt noch."}},
    "selector": {"stufe": {"options": {"aus": "Aus geschaltet", "aktiv": "Aktiv"}}}}
MINI_EN = {
    "title": "BYD HVS/HVM Manager",
    "options": {"step": {
        "voll": {
            "title": "Full charge",
            "description": "Charges the battery with {p} W up to 95% and reports “{name} full”. **Set up first:** the stage "
                           "“Active” and the attribute “zeit”, see the [guide]({l_hilfe}).\n\n"
                           "- Settings → Devices\n- `sensor.akku`: BYD · 2.5 kWh"},
        "rand": {"title": "Balance the cells"}, "menue": {"title": "Full charge (keep the BMS accurate)"}},
        "error": {"kurz": "The battery is still missing."}},
    "selector": {"stufe": {"options": {"aus": "Switched off", "aktiv": "Active"}}}}
MINI_KERN = '''from .sprachen import texte
TEXTE = {"de": {"rest": " seit {tage} Tagen (Neustart nötig)", "zeit": "%d.%m. %H:%M", "log": "Der Akku ist voll: {soc} %."},
         "en": {"rest": " for {tage} days (restart needed)", "zeit": "%d %b %H:%M", "log": "The battery is full: {soc} %."}}
def f(sp): return texte(TEXTE, __name__, sp)
'''
MINI_KARTE = '''const MINI_I18N = {
  "de": {"kurz": "Ertrag", "fehlt": "Der Akku fehlt noch.", "naechte": {"one": "{n} Nacht", "other": "{n} Nächte"}},
  "en": {"kurz": "Yield", "fehlt": "The battery is still missing.", "naechte": {"one": "{n} night", "other": "{n} nights"}},
};
'''
MINI_DATEN = {
    "glossar": {"Vollladen": {"de": "Vollladen", "en": "Full charge", **{sp: "Plenokargo" for sp in U.NEUE}}},
    "ha_namen": {"namen": {"Einstellungen": {"de": "Einstellungen", "en": "Settings", **{sp: "Agordoj" for sp in U.NEUE}}}},
    "zitate": {"quellen": {"Aktiv": "dialog:selector/stufe/options/aktiv", "zeit": "wert", "Vorher einrichten:": "frei",
                           "{name} voll": "frei", "Einstellungen": "ha:Einstellungen"}, "pfad_frei": ["Geräte"]},
    "beispiele": {"platzhalter": {"p": "2500", "name": "Akku", "l_hilfe": "https://…", "tage": "3", "soc": "80", "n": "3"},
                  "stuecke": {"python:kern: for {tage} days (restart needed)": "Nicht voll seit 3 Tagen (Neustart nötig)."},
                  "mehrzahl": {"python:kern: for {tage} days (restart needed)": "tage"}, "eng": ["karte:mini-card:kurz"]},
    "ausnahmen": {}}
VOLL, RAND = "dialog:options/step/voll/description", "dialog:options/step/rand/title"
KURZ, REST = "dialog:options/error/kurz", "python:kern: for {tage} days (restart needed)"
VOLL_LOG, ZEIT = "python:kern:The battery is full: {soc} %.", "python:kern:%d %b %H:%M"
NAECHTE, ERTRAG = "karte:mini-card:naechte", "karte:mini-card:kurz"


def _ersetzt(i: str, alt: str, neu: str) -> Callable[[dict], None]:
    def f(texte: dict) -> None:
        assert alt in texte[i], (alt, texte[i])
        texte[i] = texte[i].replace(alt, neu, 1)
    return f


def _gesetzt(i: str, wert: object) -> Callable[[dict], None]:
    return lambda texte: texte.update({i: wert})


def _form_ohne_zahl(texte: dict, sp: str) -> None:
    """„one“ heißt auf Polnisch genau 1; auf Slowenisch auch 101 und auf Französisch auch 0, dort fehlte die Zahl."""
    texte[NAECHTE]["few" if sp in U.EINS_GENAU else "one"] = "ena ičon"


def _ohne_form(texte: dict) -> None:
    texte[NAECHTE].popitem()


def _zahl_falsch(texte: dict) -> None:
    del texte[REST]["zahl"]  # „tage“ zählt, nicht „n“


def _zitat(alt: str, neu: str) -> Callable[[dict, str], None]:
    """Eine Beschriftung in den Anführungszeichen der Sprache austauschen."""
    def f(texte: dict, sp: str) -> None:
        auf, zu = U.ANFUEHRUNG[sp]
        _ersetzt(VOLL, auf + alt + zu, neu.format(auf=auf, zu=zu))(texte)
    return f


# Fehlerart → was an der guten Übersetzung geändert wird; ``json``, ``form`` und ``kopie`` prüft DateiprobenTest
TEXTPROBEN: dict[str, list[Callable]] = {
    "fehlt": [lambda t: t.pop(KURZ)],
    "unbekannt": [_gesetzt("dialog:options/error/weg", "Ovon"), _gesetzt("python:kern:Old text", "Ovon")],
    "leer": [_gesetzt(KURZ, " "), _gesetzt(KURZ, "")],
    "typ": [_gesetzt(KURZ, 5), _gesetzt(KURZ, ["a"]), _gesetzt(NAECHTE, {"einige": "{n} a"}), _gesetzt(NAECHTE, {})],
    "mehrzahl": [_ohne_form, _zahl_falsch, lambda t: t[NAECHTE].update(zahl="n"), _gesetzt(NAECHTE, "{n} ičon"),
                 _gesetzt(KURZ, {"one": "Red Ukka.", "other": "Red Ukka."})],
    "platzhalter": [_ersetzt(VOLL, "{p}", "{w}"), _ersetzt(VOLL, "{p} ", ""),
                    _ersetzt(VOLL, "{p}", "{p} {p}"), _form_ohne_zahl],
    "format": [_ersetzt(VOLL_LOG, "{soc}", "{ {soc}")],
    "zahlen": [_ersetzt(VOLL, "95", "90"), _ersetzt(VOLL, "2,5", "25")],
    "prozent": [_ersetzt(VOLL, "95 %", "95%"), _ersetzt(VOLL, "95 %", "95"), _ersetzt(VOLL_LOG, "} %", "}%")],
    "fett": [_ersetzt(VOLL, "**", ""), lambda t: t.update({VOLL: t[VOLL].replace("**", "")})],
    "link": [_ersetzt(VOLL, "]({l_hilfe})", "] ({l_hilfe})"), _ersetzt(VOLL, "({l_hilfe})", "({l_hilfe}/)")],
    "absatz": [_ersetzt(VOLL, "\n\n", "\n"), _ersetzt(VOLL, ".\n", ".  \n")],
    "liste": [_ersetzt(VOLL, "- ", "* ")],
    "code": [_ersetzt(VOLL, "`sensor.akku`", "`sensor.ukka`"), _ersetzt(VOLL, "`sensor.akku`", "sensor.akku")],
    "zeichen": [_ersetzt(VOLL, "·", "-"), _ersetzt(VOLL, "→", "–")],
    "rand": [lambda t: t.update({VOLL_LOG: t[VOLL_LOG] + " "})],
    "datum": [_gesetzt(ZEIT, "%d %b %H:%M"), _gesetzt(ZEIT, "%d.%m. %H")],
    "marke": [_ersetzt(VOLL, "BYD", "Byd"), _ersetzt(VOLL, "kWh", "KWh")],
    "gerade": [_ersetzt(KURZ, " ", " l'"), _ersetzt(KURZ, " ", ' "a" ')],
    "anfuehrung": [_ersetzt(KURZ, " ", " ‹a› "), lambda t, sp: t.update({KURZ: U.ANFUEHRUNG[sp][0] + t[KURZ]}),
                   _zitat("{name} llov", "‘{{name}} llov’"), _zitat("{name} llov", "{{name}} llov")],
    "spitz": [_ersetzt(KURZ, " ", " <b> "), _ersetzt(KURZ, " ", " & ")],
    "zitat": [_zitat("Vitka", "{auf}Aktivno{zu}"), _ersetzt(VOLL, "Agordoj", "Agordo")],
    "helferwert": [_zitat("zeit", "{auf}tiez{zu}")],
    "vorgabe": [_gesetzt("dialog:options/step/voll/title", "Alia nomo"),
                _gesetzt("dialog:options/step/menue/title", "Alia nomo (tenu la BMS)")],
    "englisch": [_gesetzt(KURZ, "The battery is still missing."), _gesetzt(RAND, "Balance the cells")],
    "deutsch": [_ersetzt(KURZ, " ", " nicht ")],
    "laenge": [_gesetzt(ERTRAG, "Gartre letni")],
    "doppelt": [lambda t: t.update({"dialog:selector/stufe/options/aus": t["dialog:selector/stufe/options/aktiv"]})],
}


class Mini:
    """Ein winziges Repository: je Schicht ein paar Texte, dazu eigene Festlegungen."""

    def __init__(self, ordner: str) -> None:
        self.wurzel = Path(ordner)
        cc = self.wurzel / U.CC
        for o in (cc / "translations", self.wurzel / "karten", self.wurzel / U.DATEN):
            o.mkdir(parents=True)
        for name, inhalt in (("de", MINI_DE), ("en", MINI_EN)):
            (cc / "translations" / f"{name}.json").write_text(U.als_json(inhalt), encoding="utf-8")
        (cc / "kern.py").write_text(MINI_KERN, encoding="utf-8")
        (self.wurzel / "karten" / "mini-card.js").write_text(MINI_KARTE, encoding="utf-8")
        for name, inhalt in MINI_DATEN.items():
            (self.wurzel / U.DATEN / f"{name}.json").write_text(U.als_json(inhalt), encoding="utf-8")
        self.lesen()

    def lesen(self) -> None:
        daten = U.daten_lesen(self.wurzel)
        self.q = U.quellen_lesen(self.wurzel, daten)
        self.b = U.Beschriftungen(self.q, daten)

    def gut(self, sp: str) -> dict:
        """Fehlerfreie Übersetzung in der Prüfsprache, beide Runden."""
        texte: dict = {}
        for runde in "AB":
            for g in U.gruppen_bilden(self.q, self.b, U.SCHICHTEN):
                if U.runde_von(g[0], self.b) == runde:
                    texte.update({t.id: uebersetzt(U.eintrag(g, sp, self.b, texte), sp) for t in g})
        return texte

    def arten(self, sp: str, texte: dict) -> set[str]:
        return {art for art, _, _ in U.stand_pruefen(U.Stand(sp, texte), self.q, self.b, U.SCHICHTEN)}


@unittest.skipUnless(NODE, "Node fehlt")
class FehlprobenTest(unittest.TestCase):
    def setUp(self) -> None:
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.mini = Mini(ordner.name)

    def test_das_original_ist_in_ordnung(self) -> None:
        self.assertEqual(U.quellen_pruefen(self.mini.q, self.mini.b)[0], [])

    def test_jede_art_hat_ihre_probe(self) -> None:
        self.assertEqual({*TEXTPROBEN, "json", "form", "kopie"}, set(U.ARTEN))

    def test_genau_diese_art(self) -> None:
        for sp in PROBEN:
            gut = self.mini.gut(sp)
            self.assertEqual(self.mini.arten(sp, gut), set(), sp)
            for art, proben in TEXTPROBEN.items():
                for i, probe in enumerate(proben):
                    with self.subTest(sprache=sp, art=art, probe=i):
                        texte = copy.deepcopy(gut)
                        probe(texte, sp) if probe.__code__.co_argcount == 2 else probe(texte)
                        self.assertNotEqual(texte, gut)
                        self.assertEqual(self.mini.arten(sp, texte), {art})

    def test_erlaubt(self) -> None:
        """Was richtig ist, aber leicht als Fehler durchginge."""
        gut = self.mini.gut("pl")
        for i, aendern in enumerate((
                _ersetzt(VOLL, "2,5", "2.5"), _ersetzt(VOLL, "95 %", "95\u00a0%"), _gesetzt(ZEIT, "%m/%d %H:%M"),
                lambda t: t[NAECHTE].update(one="ena ičon"), lambda t: t[NAECHTE].update(one="1 ičon"),
                lambda t: t[REST].update(one=" en nad (nortsen)"))):
            texte = copy.deepcopy(gut)
            aendern(texte)
            self.assertNotEqual(texte, gut)
            self.assertEqual(self.mini.arten("pl", texte), set(), i)
        gut = self.mini.gut("fr")  # „many“ gibt es dort erst ab einer Million
        gut[NAECHTE]["many"] = gut[NAECHTE]["other"]
        self.assertEqual(self.mini.arten("fr", gut), set())

    def test_seltene_faelle(self) -> None:
        """Was in den Texten von heute nicht vorkommt: „<“ im Original, Monatsnamen, Anführungszeichen ohne schmales
        Leerzeichen, ein Begriff des Glossars klein geschrieben oder mit anderem Englisch."""
        for sp, schicht, de, en, neu, arten in (
                ("sl", "karte", "x < 5", "x < 5", "ž < 5", set()), ("sl", "karte", "x < 5", "x < 5", "ž <b> 5", {"spitz"}),
                ("sl", "python", "%d. %b", "%b %d", "%d. %b", {"datum"}),
                ("sl", "python", "%d.%m.", "%d %b", "%d.%m.", set()),
                ("fr", "karte", "das „X“", "the “X”", "le «X»", {"anfuehrung"}),
                ("sl", "karte", "vollladen", "full charge", "plenokargo", set()),
                ("sl", "karte", "vollladen", "full charge", "Plenokargo", {"vorgabe"}),
                ("sl", "karte", "Vollladen", "Fill it up", "Napolni", set()),
                # Der Name einer Funktion darf Anführungszeichen haben, auch wo das Deutsche keine braucht
                ("sl", "karte", "Vollladen beendet", "Full charge ended", "„Plenokargo“: končano", set()),
                ("sl", "karte", "Vollladen beendet", "Full charge ended", "„Napolni“: končano", {"anfuehrung"}),
                ("sl", "karte", "Beendet", "Ended", "„Plenokargo“: končano", {"anfuehrung"}),
                ("fr", "karte", "Uhr", "", "", set()), ("fr", "karte", "Uhr", "", "h", set()),  # „22 Uhr“, englisch „22“
                ("fr", "karte", "1.200 W", "1,200 W", "1\u202f200 W", set()),
                ("fr", "karte", "1.200 W", "1,200 W", "1 200 W", {"zahlen"}),
                ("fr", "karte", ": so", ": so", "\u00a0: ainsi", set()),
                ("fr", "karte", "so", "so", "\u00a0ainsi", {"rand"}),
                ("fr", "karte", "Uhr", "hour", "", {"leer"}), ("fr", "karte", "Uhr", "", " ", {"leer"})):
            with self.subTest(sprache=sp, de=de, neu=neu):
                t = U.Text("x:y", schicht, "y", "z", de, en)
                self.assertEqual({art for art, _ in U.text_pruefen(t, sp, neu, self.mini.b, {})}, arten)

    def _dateien(self, sp: str) -> list[Path]:
        """Gute Übersetzung eintragen → die geschriebenen Dateien."""
        liste = self.mini.wurzel / "neu.json"
        liste.write_text(json.dumps(self.mini.gut(sp)), encoding="utf-8")
        zahl, fehler = U.eintragen(sp, [liste], self.mini.wurzel, self.mini.wurzel, self.mini.q, self.mini.b)
        self.assertEqual((zahl, fehler), (len(self.mini.q.texte), []))
        cc = self.mini.wurzel / U.CC
        kopien = [cc / "translations" / f"{k}.json" for k, v in U.KOPIEN.items() if v == sp]
        return [cc / "translations" / f"{sp}.json", cc / "uebersetzungen" / f"{sp}.json",
                self.mini.wurzel / "karten" / "mini-card.i18n.json", *kopien]

    def _arten_der_dateien(self, sp: str) -> set[str]:
        w, q, b = self.mini.wurzel, self.mini.q, self.mini.b
        stand = U.stand_lesen(w, sp, q)
        funde = U.stand_pruefen(stand, q, b, U.SCHICHTEN) + U.dateien_pruefen(w, w, stand, q, U.SCHICHTEN)
        return {art for art, _, _ in funde}

    def test_dateien(self) -> None:
        """Kaputte Datei, andere Einrückung oder Reihenfolge, Umbruch am Ende, Kopie anders oder nicht da."""
        for sp in ("pt", "es"):
            dateien = self._dateien(sp)
            self.assertEqual(self._arten_der_dateien(sp), set())
            for i, datei in enumerate(dateien):
                gut = datei.read_text(encoding="utf-8")
                verdreht = dict(reversed(list(json.loads(gut).items())))
                proben = {gut[:-3]: "json", gut.rstrip("\n"): "form", json.dumps(json.loads(gut), indent=4) + "\n": "form"}
                if len(verdreht) > 1:
                    proben[U.als_json(verdreht)] = "form"
                for inhalt, art in proben.items():
                    with self.subTest(sprache=sp, datei=datei.name, art=art):
                        datei.write_text(inhalt, encoding="utf-8")
                        self.assertLessEqual({"kopie"} if i > 2 else {art}, self._arten_der_dateien(sp))
                if i > 2:
                    datei.unlink()
                    self.assertEqual(self._arten_der_dateien(sp), {"kopie"})
                datei.write_text(gut, encoding="utf-8")
                self.assertEqual(self._arten_der_dateien(sp), set())

    def test_eintragen_nimmt_nur_gute(self) -> None:
        """Ein falscher Text kommt nicht in die Datei, die übrigen schon; die Meldung nennt id und Art."""
        neu = self.mini.gut("fr")
        neu[KURZ] = "Der Akku fehlt nicht."
        neu["dialog:options/error/weg"] = "Ovon"
        liste = self.mini.wurzel / "neu.json"
        liste.write_text(json.dumps(neu), encoding="utf-8")
        zahl, fehler = U.eintragen("fr", [liste], self.mini.wurzel, self.mini.wurzel, self.mini.q, self.mini.b)
        self.assertEqual(zahl, len(self.mini.q.texte) - 1)
        self.assertEqual([f.split(" ")[0] for f in fehler], ["dialog:options/error/weg:", f"{KURZ}:"])
        self.assertNotIn(KURZ, U.stand_lesen(self.mini.wurzel, "fr", self.mini.q).texte)
        self.assertEqual(self._arten_der_dateien("fr"), {"fehlt"})
        stand = U.stand_lesen(self.mini.wurzel, "fr", self.mini.q)
        self.assertEqual(U.stand_pruefen(stand, self.mini.q, self.mini.b, U.SCHICHTEN, unfertig=True), [])

    def test_eintragen_bricht_ab(self) -> None:
        """Eine leere Datei, eine Liste, Neo 3 ohne Pfad oder eine kaputte Zieldatei: Nichts wird geschrieben."""
        m, liste = self.mini, self.mini.wurzel / "neu.json"
        neo = f"karte:{U.NEO3}:x"
        m.q.nach_id[neo] = U.Text(neo, "karte", U.NEO3, "x", "Zellen", "Cells")
        for inhalt, meldung in (({}, "erwartet"), ([KURZ], "erwartet"), ({neo: "Ččlj"}, "--neo3 PFAD")):
            liste.write_text(json.dumps(inhalt), encoding="utf-8")
            with self.assertRaisesRegex(U.Fehler, meldung):
                U.eintragen("nl", [liste], m.wurzel, m.wurzel, m.q, m.b)
        self.assertFalse((m.wurzel / U.CC / "translations" / "nl.json").exists())
        datei = m.wurzel / U.CC / "uebersetzungen" / "nl.json"
        datei.parent.mkdir(exist_ok=True)
        datei.write_text("{", encoding="utf-8")
        liste.write_text(json.dumps({KURZ: "Pa."}), encoding="utf-8")
        with self.assertRaisesRegex(U.Fehler, "nl.json"):
            U.eintragen("nl", [liste], m.wurzel, m.wurzel, m.q, m.b)

    def test_gleichzeitig_eintragen(self) -> None:
        """Mehrere Übersetzer tragen zugleich ein: Der zweite wartet und liest erst dann, was der erste geschrieben hat."""
        m, a, b = self.mini, self.mini.wurzel / "a.json", self.mini.wurzel / "b.json"
        a.write_text(json.dumps({ERTRAG: "Pa"}), encoding="utf-8")
        b.write_text(json.dumps({"karte:mini-card:fehlt": "Pb."}), encoding="utf-8")
        zweiter = threading.Thread(target=U.eintragen, args=("nl", [b], m.wurzel, m.wurzel, m.q, m.b))
        with U._allein(m.wurzel):
            zweiter.start()
            zweiter.join(0.3)
            self.assertTrue(zweiter.is_alive())
            U._eintragen("nl", [a], m.wurzel, m.wurzel, m.q, m.b, None)
        zweiter.join(10)
        texte = U.stand_lesen(m.wurzel, "nl", m.q).texte
        self.assertEqual((texte[ERTRAG], texte["karte:mini-card:fehlt"]), ("Pa", "Pb."))

    def test_zwei_uebersetzungen(self) -> None:
        m, a, b = self.mini, self.mini.wurzel / "a.json", self.mini.wurzel / "b.json"
        a.write_text(json.dumps({KURZ: "Pa."}), encoding="utf-8")
        for text, meldungen in (("Pa.", 0), ("Pb.", 1)):
            b.write_text(json.dumps({KURZ: text}), encoding="utf-8")
            fehler = U.eintragen("nl", [a, b], m.wurzel, m.wurzel, m.q, m.b)[1]
            self.assertEqual(len([f for f in fehler if "zwei Übersetzungen" in f]), meldungen, fehler)

    def test_gleiche_texte(self) -> None:
        """Ein Text, der mehrmals vorkommt, steht einmal in der Liste und kommt überall an; eine eigene Fassung geht vor,
        und wer nur eine Schicht übersetzt, ändert die anderen nicht."""
        m, liste, auch = self.mini, self.mini.wurzel / "neu.json", "karte:mini-card:fehlt"
        self.assertIn([KURZ, auch], [[t.id for t in g] for g in U.gruppen_bilden(m.q, m.b, U.SCHICHTEN)])
        for neu, soll in (({KURZ: "Pa."}, ("Pa.", "Pa.")), ({auch: "Pb."}, ("Pa.", "Pb.")),
                          ({KURZ: "Pc.", auch: "Pd."}, ("Pc.", "Pd.")), ({KURZ: "Pe."}, ("Pe.", "Pe."))):
            liste.write_text(json.dumps(neu), encoding="utf-8")
            self.assertEqual(U.eintragen("nl", [liste], m.wurzel, m.wurzel, m.q, m.b)[1], [])
            texte = U.stand_lesen(m.wurzel, "nl", m.q).texte
            self.assertEqual((texte[KURZ], texte[auch]), soll)
        liste.write_text(json.dumps({auch: "Pb."}), encoding="utf-8")  # der erste fehlt noch: Er bekommt den Text mit
        U.eintragen("sk", [liste], m.wurzel, m.wurzel, m.q, m.b)
        self.assertEqual(U.stand_lesen(m.wurzel, "sk", m.q).texte[KURZ], "Pb.")

    def test_wirklich_gleich_dem_englischen(self) -> None:
        """„Firmware“ heißt vielerorts so: Wer es bestätigt, trägt es ein, und das Werkzeug merkt es sich."""
        m, liste = self.mini, self.mini.wurzel / "neu.json"
        for zusatz, zahl in (({}, 0), ({"_englisch": [RAND]}, 1), ({}, 1)):
            liste.write_text(json.dumps({RAND: "Balance the cells", **zusatz}), encoding="utf-8")
            self.assertEqual(U.eintragen("nl", [liste], m.wurzel, m.wurzel, m.q, m.b)[0], zahl)
            m.lesen()
        # ein zweiter Lauf, der noch den alten Stand kennt, wirft die erste Sprache nicht hinaus
        m.b.daten.ausnahmen.clear()
        liste.write_text(json.dumps({RAND: "Balance the cells", "_englisch": [RAND]}), encoding="utf-8")
        U.eintragen("hr", [liste], m.wurzel, m.wurzel, m.q, m.b)
        m.lesen()
        self.assertEqual(m.b.daten.ausnahmen["englisch_gleich"], {sp: ["Balance the cells"] for sp in ("nl", "hr")})

    def test_runde_b_braucht_runde_a(self) -> None:
        """Ohne die Beschriftungen gibt es keine Liste mit Sätzen: Der Übersetzer erfände sonst eigene."""
        m, aus = self.mini, self.mini.wurzel / "listen"
        with self.assertRaisesRegex(U.Fehler, "Runde A fehlt noch: 1 Beschriftung.*Aktiv"):
            U.liste_schreiben("fr", "B", aus, m.q, m.b, U.Stand("fr"), U.SCHICHTEN)
        U.liste_schreiben("fr", "A", aus, m.q, m.b, U.Stand("fr"), U.SCHICHTEN)
        a = [e["id"] for e in json.loads((aus / "fr-A-dialog.json").read_text(encoding="utf-8"))["texte"]]
        self.assertIn("dialog:selector/stufe/options/aktiv", a)
        self.assertNotIn(VOLL, a)
        stand = U.Stand("fr", {"dialog:selector/stufe/options/aktiv": "Actif"})
        U.liste_schreiben("fr", "B", aus, m.q, m.b, stand, U.SCHICHTEN)
        texte = {e["id"]: e for d in aus.glob("fr-B-*.json") for e in json.loads(d.read_text(encoding="utf-8"))["texte"]}
        self.assertEqual(texte[VOLL]["zitate"], {"Aktiv": "Actif", "zeit": "zeit", "Einstellungen": "Agordoj"})
        self.assertEqual(texte[VOLL]["platzhalter"]["p"], "2500")
        self.assertEqual((texte[REST]["art"], texte[REST]["beispielsatz"], texte[REST]["mehrzahl"]["nach"]),
                         ("stück", "Nicht voll seit 3 Tagen (Neustart nötig).", "tage"))


# ---- Prüfsprache: einmal ganz durch ------------------------------------------------------------------------------------

@unittest.skipUnless(NODE, "Node fehlt")
class DurchlaufTest(unittest.TestCase):
    maxDiff = None
    def _runde(self, sp: str, runde: str, ziel: Path, neo3: Path) -> int:
        q, b = quellen()
        listen = ziel / f"listen-{runde}"
        stand = U.stand_lesen(ziel, sp, q, neo3)
        U.liste_schreiben(sp, runde, listen, q, b, stand, U.SCHICHTEN, je=200)
        antworten = []
        for liste in sorted(listen.glob("*.json")):
            texte = {e["id"]: uebersetzt(e, sp) for e in json.loads(liste.read_text(encoding="utf-8"))["texte"]}
            antworten.append(liste.with_suffix(".neu"))
            antworten[-1].write_text(json.dumps(texte, ensure_ascii=False), encoding="utf-8")
        zahl, fehler = U.eintragen(sp, antworten, WURZEL, ziel, q, b, neo3)
        self.assertEqual(fehler, [])
        return zahl

    def test_liste_eintragen_pruefen(self) -> None:
        q, b = quellen()
        alle = sum(not t.offen for t in q.texte)
        for sp in PROBEN:
            with self.subTest(sprache=sp), tempfile.TemporaryDirectory() as o:
                ziel, neo3 = Path(o), Path(o) / "neo3.json"
                neo3.write_text(json.dumps({s: {t.schluessel: getattr(t, s) for t in q.texte if t.gruppe == U.NEO3}
                                            for s in ("de", "en")}), encoding="utf-8")
                self.assertEqual(self._runde(sp, "A", ziel, neo3) + self._runde(sp, "B", ziel, neo3), alle)
                stand = U.stand_lesen(ziel, sp, q, neo3)
                funde = U.stand_pruefen(stand, q, b, U.SCHICHTEN)
                funde += U.dateien_pruefen(WURZEL, ziel, stand, q, U.SCHICHTEN, neo3)
                self.assertEqual((len(stand.texte), funde), (alle, []))
                self.assertEqual(U.liste_schreiben(sp, "AB", ziel / "rest", q, b, stand, U.SCHICHTEN), [])
                self._wie_die_integration(sp, ziel)

    def _wie_die_integration(self, sp: str, ziel: Path) -> None:
        """sprachen.py liest die geschriebene Datei und findet jeden Text unter dem Modul, das der Code nennt."""
        ordner, S.ORDNER = S.ORDNER, ziel / U.CC / "uebersetzungen"
        try:
            self.assertEqual(S.laden(sp), sp)
            for t in quellen()[0].texte:
                if t.schicht == "python" and not t.offen:
                    neu = S.satz((t.de, t.en), f"custom_components.byd_hvs_manager.{t.gruppe}", sp)
                    self.assertIsInstance(neu, S.Uebersetzung, t.id)
        finally:
            S.ORDNER = ordner
            S._GELADEN.clear()

    def test_aufruf(self) -> None:
        """Die Befehlszeile: Rückgabe 0 ohne Fehler, 1 mit Fehlern – auch, wenn eine Pflicht-Sprache ganz fehlt."""
        with tempfile.TemporaryDirectory() as o, contextlib.redirect_stdout(io.StringIO()) as aus:
            Mini(o)
            self.assertEqual(U.main(["--pruefen", "--wurzel", o]), 1)
            self.assertIn("nl: 0 von 14 Texten", aus.getvalue())
        with tempfile.TemporaryDirectory() as o, mock.patch.object(U, "PFLICHT", ()):
            Mini(o)
            for argv, rueckgabe, ausgabe in (
                    (["--pruefen"], 0, "Quellen: 0 Fehler"),
                    (["--liste", "fr", "--runde", "A", "--aus", f"{o}/listen"], 0, "Runde A dialog: 6 Texte"),
                    (["--eintragen", "fr", f"{o}/falsch.json"], 1, "gibt es im Original nicht"),
                    (["--pruefen", "fr"], 0, "fr: 0 von 14 Texten")):
                (Path(o) / "falsch.json").write_text('{"dialog:weg": "a"}', encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()) as aus:
                    self.assertEqual(U.main([*argv, "--wurzel", o]), rueckgabe, argv)
                self.assertIn(ausgabe, aus.getvalue(), argv)


if __name__ == "__main__":
    unittest.main()
