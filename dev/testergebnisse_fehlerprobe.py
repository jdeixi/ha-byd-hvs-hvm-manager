"""Fehlerprobe für den Speicher der Gerätetest-Ergebnisse: Jede Regel einmal ausgebaut, jede Probe muss rot werden.

  python3 dev/testergebnisse_fehlerprobe.py            alle Proben
  python3 dev/testergebnisse_fehlerprobe.py richtung   nur Proben, in deren Namen das vorkommt

Kopiert den Code der Integration in einen Ordner auf Zeit, baut je eine Änderung ein und lässt die Unit-Tests damit laufen
(``FBM_KOMPONENTE`` zeigt auf die Kopie). Zuerst läuft die unveränderte Kopie, die muss grün sein. Was überlebt, zeigt eine
Lücke in den Tests; eine Probe, die nur am Namen oder an der Syntax scheitert, zählt als kaputt, nicht als gefangen.

Nicht dabei, weil es nichts Sichtbares ändert:
- „<“ statt „<=“ beim Wegnehmen höherer Leistungen: Der Eintrag derselben Leistung wird gleich danach neu geschrieben.
- „folgt nicht“ nimmt auch bei Befehlen ohne Leistung höhere weg: Dort gibt es nur den Schlüssel "0".
- „Rahmen vollständig“ beim Lesen: Ein gespeicherter Rahmen ist immer vollständig, ein unvollständiger also nie gleich.
- Speicher: „gelöscht“ und „nur lesen“ beim Ausmustern: ``daten`` ist dann leer, es gibt nichts auszumustern.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
SRC = Path(os.environ.get("FBM_KOMPONENTE") or REPO / "custom_components" / "byd_hvs_manager")
KERN, SPEICHER, INIT = "testergebnisse.py", "testspeicher.py", "__init__.py"
TESTS = {KERN: "test_testergebnisse.py", SPEICHER: "test_testspeicher.py", INIT: "test_testspeicher.py"}
KAPUTT = re.compile(r"NameError|UnboundLocalError|SyntaxError|ImportError|ModuleNotFoundError|_FailedTest|Ran 0 tests")

# (Regel, Text im Modul, Ersatz) – der Text muss genau einmal vorkommen
KERNREGELN = [
    # ---- Namen und Fassung ----
    ("Fassung auch je Befund", "for name in (*BEFEHLE, *BEFUNDE[h])}", "for name in BEFEHLE}"),
    ("Fassung je Hersteller", 'return eintrag["fassung"] == FASSUNG[hersteller][name]',
     'return eintrag["fassung"] == FASSUNG[KOSTAL].get(name, 1)'),
    ("Fassung von heute im Eintrag eines Befehls",
     '"fassung": FASSUNG[hersteller][x.befehl]}\n        block["befehle"]', '"fassung": 1}\n        block["befehle"]'),
    ("Fassung von heute im Rückfall",
     '"fassung": FASSUNG[hersteller][x.befehl]}\n        eintrag = _mit', '"fassung": 1}\n        eintrag = _mit'),
    ("Teil 1 nimmt ein „folgt nicht“ aus Teil 2 weg", "if x.urteil == FOLGT and genauer and", "if False and"),
    ("… das eine Ja aus Teil 1 zählt nicht mehr (SMA, Entladen)", "NUR_TEIL_1 = ((SMA, ENTLADEN),)", "NUR_TEIL_1 = ()"),
    ("… es zählt auch beim Kostal", "NUR_TEIL_1 = ((SMA, ENTLADEN),)",
     "NUR_TEIL_1 = ((SMA, ENTLADEN), (KOSTAL, ENTLADEN))"),
    ("… es zählt für jeden Befehl des SMA", "NUR_TEIL_1 = ((SMA, ENTLADEN),)",
     "NUR_TEIL_1 = tuple((SMA, b) for b in BEFEHLE)"),
    ("Teil 1 gegen Teil 2: falsches Urteil geprüft", "x.befehl, FOLGT_NICHT)", "x.befehl, FOLGT)"),
    ("Teil 1 bestätigt ein „folgt nicht“: danach eines aus Teil 1", '"teil": 2 if genauer and x.urteil == FOLGT_NICHT else',
     '"teil":'),
    ("… auch ein „folgt“ gilt dann als Teil 2", '"teil": 2 if genauer and x.urteil == FOLGT_NICHT else',
     '"teil": 2 if genauer else'),
    ("„folgt nicht“ aus Teil 2: jeder Lauf zählt als Teil 1",
     "genauer = lauf.teil == 1 and _genauer_verneint(da.get(schluessel)", "genauer = _genauer_verneint(da.get(schluessel)"),
    ("Teil 1 nimmt ein „fällt nicht zurück“ aus Teil 2 weg", "if x.urteil == FAELLT_ZURUECK and genauer:",
     "if False:"),
    ("… falsches Urteil geprüft", "x.befehl, FAELLT_NICHT_ZURUECK)", "x.befehl, FAELLT_ZURUECK)"),
    ("Teil 1 bestätigt ein „fällt nicht zurück“: danach eines aus Teil 1",
     '"teil": 2 if genauer and x.urteil == FAELLT_NICHT_ZURUECK else', '"teil":'),
    ("… seine Zeit geht dabei verloren", 'if eintrag["zeit_max_s"] == da.get("zeit_max_s"):', "if True:"),
    ("… der ganze Eintrag kommt aus Teil 1", 'eintrag = {**da, "zeit_max_s": eintrag["zeit_max_s"]}',
     'eintrag = {**da, **eintrag}'),
    ("… Teil 2 auch nicht", "genauer = lauf.teil == 1 and _genauer_verneint(da,", "genauer = _genauer_verneint(da,"),
    ("Nein aus Teil 2: jeder Teil zählt", 'eintrag["urteil"] == nein\n            and eintrag["teil"] == 2)',
     'eintrag["urteil"] == nein)'),
    ("SMA: Rückfälle, die sich widersprechen, gelten weiter", 'neu = True\n    if hersteller == SMA:',
     "neu = True\n    if False:"),
    ("Rückfälle, die sich widersprechen: auch beim Kostal", 'neu = True\n    if hersteller == SMA:',
     "neu = True\n    if True:"),
    ("… nur in eine Richtung", "for befehl, anderer in ((NETZLADEN, ENTLADEN), (ENTLADEN, NETZLADEN)):",
     "for befehl, anderer in ((NETZLADEN, ENTLADEN),):"),
    ("Fassung von heute im Befund", '"fassung": FASSUNG[hersteller][x.name]}', '"fassung": 1}'),
    # ---- Rahmen ----
    ("Rahmen: ui fehlt nur bei Kostal", 'and (k != "ui" or self.hersteller == KOSTAL))', "and True)"),
    ("Rahmen: ui fehlt bei Kostal", 'and (k != "ui" or self.hersteller == KOSTAL))', 'and k != "ui")'),
    ("Rahmen: Reihenfolge von fehlt()", 'for k in ("modell", "firmware", "ui", "anlage")\n',
     'for k in ("modell", "firmware", "anlage", "ui")\n'),
    ("Rahmen: ui nur aus Leerzeichen fehlt", "_text(self.ui) if self.hersteller == KOSTAL else None",
     "self.ui if self.hersteller == KOSTAL else None"),
    ("Rahmen: ui bei SMA ist None", "_text(self.ui) if self.hersteller == KOSTAL else None", "_text(self.ui)"),
    ("Rahmen: anlage ist eine ganze Zahl", '"anlage": self.anlage if _ganz(self.anlage) else None}',
     '"anlage": self.anlage}'),
    ("bool ist keine Zahl (ganze Zahlen)", "return isinstance(x, int) and not isinstance(x, bool) and",
     "return isinstance(x, int) and"),
    ("Zahlen nur, soweit sie in die Datei passen", " and abs(x) <= _GROESSTE_ZAHL", ""),
    ("Zeiten nur, soweit sie in die Datei passen", "and 0 <= x <= _GROESSTE_ZAHL // 2", "and 0 <= x"),
    ("bool ist keine Zahl (Leistungen)", "if isinstance(x, float) else _ganz(x)",
     "if isinstance(x, float) else _ganz(x) or isinstance(x, bool)"),
    ("NaN und unendlich sind keine Zahl", "return math.isfinite(x) if", "return True if"),
    ("riesige ganze Zahl wirft nicht", "if isinstance(x, float) else _ganz(x)",
     "if isinstance(x, (int, float)) and not isinstance(x, bool) else False"),
    ("sauber: Leistung ohne Anhang",
     "_LEISTUNG.fullmatch(schluessel) is not None", "_LEISTUNG.match(schluessel) is not None"),
    # ---- sauber ----
    ("sauber: alles andere als ein dict ist leer", "if not isinstance(roh, dict):\n        return {}\n",
     "if roh is None:\n        return {}\n"),
    ("sauber: unbekannter Hersteller", "if hersteller not in HERSTELLER or not isinstance(daten, dict)",
     "if not isinstance(daten, dict)"),
    ("sauber: ohne vollständigen Rahmen fällt der Hersteller weg",
     "if not rahmen.vollstaendig:\n        return None\n    aus:",
     "if False:\n        return None\n    aus:"),
    ("sauber: unbekannter Schlüssel im Hersteller", 'aus: dict[str, Any] = {"rahmen": rahmen.als_dict()}',
     'aus: dict[str, Any] = {**roh, "rahmen": rahmen.als_dict()}'),
    ("sauber: unbekannter Befehl", "if befehl not in BEFEHLE or not isinstance(eintraege, dict):",
     "if not isinstance(eintraege, dict):"),
    ("sauber: Einträge eines Befehls sind kein dict", "if befehl not in BEFEHLE or not isinstance(eintraege, dict):",
     "if befehl not in BEFEHLE:"),
    ("sauber: unbekannter Rückfall oder Befund", "if name in namen and (e :=", "if (e :="),
    ("sauber: Befunde nur vom eigenen Hersteller", "_bekannte(befunde, BEFUNDE[hersteller], _FELDER_BEFUND)",
     "_bekannte(befunde, BEFUNDE[KOSTAL] + BEFUNDE[SMA], _FELDER_BEFUND)"),
    ("sauber: unbekannter Schlüssel im Eintrag", "return {k: roh[k] for k in roh if k in felder}", "return dict(roh)"),
    ("sauber: Eintrag fällt einzeln weg", 'if gut:\n                aus["befehle"][befehl] = gut',
     'if len(gut) == len(eintraege):\n                aus["befehle"][befehl] = gut'),
    ("sauber: datum ist Text", 'felder = {"datum": lambda x: isinstance(x, str),', 'felder = {"datum": lambda x: True,'),
    ("sauber: teil ist eine ganze Zahl", '"teil": _ganz, "fassung": _ganz, **felder}',
     '"teil": lambda x: True, "fassung": _ganz, **felder}'),
    ("sauber: fassung ist eine ganze Zahl", '"teil": _ganz, "fassung": _ganz, **felder}',
     '"teil": _ganz, "fassung": lambda x: True, **felder}'),
    ("sauber: Urteil eines Befehls ist bekannt", '"urteil": lambda x: x in URTEILE,',
     '"urteil": lambda x: isinstance(x, str),'),
    ("sauber: grund ist Text oder None", '"grund": lambda x: x is None or isinstance(x, str),', '"grund": lambda x: True,'),
    ("sauber: gemessen_w ist eine Zahl oder None", '"gemessen_w": lambda x: x is None or _zahl(x)}',
     '"gemessen_w": lambda x: True}'),
    ("sauber: Urteil eines Rückfalls ist bekannt", '{"urteil": lambda x: x in RUECKFALL_URTEILE, ',
     '{"urteil": lambda x: isinstance(x, str), '),
    ("sauber: zeit_s ist eine ganze Zahl oder None", "return x is None or (_ganz(x) and x >= 0)", "return True"),
    ("sauber: Code eines Befunds ist Text", '{"code": lambda x: isinstance(x, str), ', '{"code": lambda x: True, '),
    ("sauber: Leistung ist eine Zahl > 0", "isinstance(schluessel, str) and _LEISTUNG.fullmatch(schluessel) is not None",
     "isinstance(schluessel, str)"),
    ('sauber: ohne Leistung nur Schlüssel "0"', "return schluessel == _OHNE_LEISTUNG", "return isinstance(schluessel, str)"),
    ("sauber: offen mit Datum", '(isinstance(roh, dict) and isinstance(roh.get("datum"), str)\n',
     "(isinstance(roh, dict)\n"),
    ("sauber: offen sind Zahlen", "all(_zahl(roh.get(k)) and roh[k] > 0 for k in",
     "all(roh.get(k) is not None for k in"),
    ("sauber: offen nur bei Kostal", "if hersteller == KOSTAL and _offen_ok(", "if _offen_ok("),
    # ---- uebernehmen: Rahmen (Regeln 1 und 2), Kopie ----
    ("uebernehmen 1: unvollständiger Rahmen ändert nichts", "or not rahmen.vollstaendig or not _ganz(lauf.teil):",
     "or not _ganz(lauf.teil):"),
    ("uebernehmen 2: anderer Rahmen beginnt neu", "neu, _geloescht = ausmustern(alt, rahmen)",
     'neu, _geloescht = _kopie(alt), True\n    if h in neu:\n        neu[h]["rahmen"] = rahmen.als_dict()'),
    ("uebernehmen 2: der andere Hersteller bleibt", "del neu[rahmen.hersteller]", "neu.clear()"),
    ("leerer Lauf ändert nichts", "if any(beitraege):", "if True:"),
    ("tiefe Kopie", "copy.deepcopy(daten) if", "copy.copy(daten) if"),
    ("datum in UTC", "jetzt.astimezone(timezone.utc).isoformat(", "jetzt.isoformat("),
    ("datum auf die Sekunde", '.isoformat(timespec="seconds")', ".isoformat()"),
    # ---- uebernehmen: Ergebnisse (Regel 3) ----
    ("Ergebnis: der Reihe nach", "for x in lauf.ergebnisse:", "for x in reversed(lauf.ergebnisse):"),
    ("Ergebnis: folgt ersetzt", "if x.urteil in OHNE_AUSSAGE and _bleibt(da.get(schluessel)",
     "if x.urteil != FOLGT_NICHT and _bleibt(da.get(schluessel)"),
    ("Ergebnis: folgt nicht ersetzt", "if x.urteil in OHNE_AUSSAGE and _bleibt(da.get(schluessel)",
     "if x.urteil != FOLGT and _bleibt(da.get(schluessel)"),
    ("Ergebnis: nicht prüfbar lässt Gültiges stehen", "if x.urteil in OHNE_AUSSAGE and _bleibt(da.get(schluessel)",
     "if False and _bleibt(da.get(schluessel)"),
    ("Ergebnis: übersprungen lässt Gültiges stehen", "OHNE_AUSSAGE = (NICHT_PRUEFBAR, UEBERSPRUNGEN)",
     "OHNE_AUSSAGE = (NICHT_PRUEFBAR,)"),
    ("Ergebnis: nicht prüfbar, wo nichts steht", "return eintrag is not None and _gilt(eintrag, hersteller, name) and ",
     "return eintrag is None or _gilt(eintrag, hersteller, name) and "),
    ("Ergebnis: nicht prüfbar ersetzt ein früheres",
     "_gilt(eintrag, hersteller, name) and eintrag[feld] not in ohne_aussage",
     "_gilt(eintrag, hersteller, name)"),
    ("Ergebnis: nicht prüfbar ersetzt eine andere Fassung", "eintrag is not None and _gilt(eintrag, hersteller, name) and ",
     "eintrag is not None and "),
    ("Ergebnis: folgt nicht nimmt höhere weg", "if x.urteil == FOLGT_NICHT and x.befehl in MIT_LEISTUNG:", "if False:"),
    ("Ergebnis: nur folgt nicht nimmt höhere weg", "if x.urteil == FOLGT_NICHT and x.befehl in MIT_LEISTUNG:",
     "if x.befehl in MIT_LEISTUNG:"),
    ("Ergebnis: niedrigere bleiben", "if int(s) <= int(schluessel) or", "if s == schluessel or"),
    ("Ergebnis: höher als Zahl, nicht als Text", "if int(s) <= int(schluessel) or", "if s <= schluessel or"),
    ("Ergebnis: Leistung zählt nur bei Netzladen und Entladen",
     "_watt(x.befohlen_w) if x.befehl in MIT_LEISTUNG else _OHNE_LEISTUNG",
     "_watt(x.befohlen_w) or (None if x.befehl in MIT_LEISTUNG else _OHNE_LEISTUNG)"),
    ("Ergebnis: unbekannter Befehl wird übergangen", "if x.befehl not in BEFEHLE or x.urteil not in URTEILE:",
     "if x.urteil not in URTEILE:"),
    ("Ergebnis: unbekanntes Urteil wird übergangen", "if x.befehl not in BEFEHLE or x.urteil not in URTEILE:",
     "if x.befehl not in BEFEHLE:"),
    ("Ergebnis: ohne Leistung > 0 wird übergangen", "if schluessel is None:\n            continue",
     'if schluessel is None:\n            schluessel = "0"'),
    ("Ergebnis: teil steht im Eintrag", "x.urteil == FOLGT_NICHT else lauf.teil,", "x.urteil == FOLGT_NICHT else 1,"),
    ("Ergebnis: Messwert bleibt JSON-tauglich", "x.gemessen_w if _zahl(x.gemessen_w) else None", "x.gemessen_w"),
    # ---- uebernehmen: Rückfall, Befunde, offen (Regeln 4 bis 6) ----
    ("Rückfall: unabhängig vom Eintrag des Befehls", 'block["befehle"][x.befehl] = da',
     'block["befehle"][x.befehl] = da\n        block["rueckfall"].pop(x.befehl, None)'),
    ("Rückfall: fällt zurück ersetzt", "if x.urteil == NICHT_GEMESSEN and _bleibt(",
     "if x.urteil != FAELLT_NICHT_ZURUECK and _bleibt("),
    ("Rückfall: fällt nicht zurück ersetzt", "if x.urteil == NICHT_GEMESSEN and _bleibt(",
     "if x.urteil != FAELLT_ZURUECK and _bleibt("),
    ("Rückfall: nicht gemessen lässt Gültiges stehen", "if x.urteil == NICHT_GEMESSEN and _bleibt(",
     "if False and _bleibt("),
    ("Rückfall: nicht gemessen ersetzt ein früheres", '_bleibt(da, hersteller, x.befehl, "urteil", (NICHT_GEMESSEN,))',
     '_bleibt(da, hersteller, x.befehl, "urteil", ())'),
    ("Rückfall: unbekannter Befehl wird übergangen", "if x.befehl not in BEFEHLE or x.urteil not in RUECKFALL_URTEILE:",
     "if x.urteil not in RUECKFALL_URTEILE:"),
    ("Rückfall: unbekanntes Urteil wird übergangen", "if x.befehl not in BEFEHLE or x.urteil not in RUECKFALL_URTEILE:",
     "if x.befehl not in BEFEHLE:"),
    ("Befund: neuer Code ersetzt", "if x.code == NICHT_PRUEFBAR and _bleibt(", "if _bleibt("),
    ("Befund: nicht prüfbar lässt Gültiges stehen", "if x.code == NICHT_PRUEFBAR and _bleibt(", "if False and _bleibt("),
    ("Befund: Namen nur vom eigenen Hersteller", "if x.name not in BEFUNDE[hersteller] or",
     "if x.name not in BEFUNDE[KOSTAL] + BEFUNDE[SMA] or"),
    ("offen: nur Kostal", "if hersteller != KOSTAL or not isinstance(lauf.offen", "if not isinstance(lauf.offen"),
    ("offen: beide Zahlen endlich und > 0", "if not _offen_ok(neu):\n        return False",
     "if False:\n        return False"),
    ("offen: 0 und kleiner zählt nicht", "all(_zahl(roh.get(k)) and roh[k] > 0 for k in", "all(_zahl(roh.get(k)) for k in"),
    ("offen: beide, nicht nur eine", 'for k in ("laden_w", "entladen_w")))\n', 'for k in ("laden_w",)))\n'),
    # ---- ausmustern, passt ----
    ("ausmustern: unvollständig löscht nie", "if block is None or not rahmen.vollstaendig or block",
     "if block is None or block"),
    ("ausmustern: gleicher Rahmen löscht nicht", ' or block["rahmen"] == rahmen.als_dict():', ":"),
    ("ausmustern: sagt, dass gelöscht wurde", "return neu, True", "return neu, False"),
    ("passt: nur mit gleichem Rahmen", 'return block if block["rahmen"] == rahmen.als_dict() else None', "return block"),
    # ---- belegt, hoechste_leistung ----
    ("belegt: nur mit gültiger Fassung", "\n            if _gilt(eintraege[s], rahmen.hersteller, befehl)}", "}"),
    ("belegt: nur folgt", "return _urteile(daten, rahmen, befehl).get(0) == FOLGT",
     "return _urteile(daten, rahmen, befehl).get(0) is not None"),
    ("belegt: mit Leistung zählt hoechste_leistung", "return hoechste_leistung(daten, rahmen, befehl) is not None",
     "return FOLGT in _urteile(daten, rahmen, befehl).values()"),
    ("hoechste_leistung: nur Netzladen und Entladen", "if befehl not in MIT_LEISTUNG:\n        return None\n    hoechste",
     "if False:\n        return None\n    hoechste"),
    ("hoechste_leistung: kein folgt nicht darunter", "if urteil == FOLGT_NICHT:\n            break",
     "if urteil == FOLGT_NICHT:\n            continue"),
    ("hoechste_leistung: nur folgt", "if urteil == FOLGT:\n            hoechste = watt",
     "if True:\n            hoechste = watt"),
    ("hoechste_leistung: als Zahl sortiert", "for s in sorted(eintraege, key=int)\n", "for s in sorted(eintraege)\n"),
    # ---- rueckfall, befund, offen ----
    ("rueckfall: Sekunden nur, wenn er zurückfällt", 'if e is not None and e["urteil"] == FAELLT_ZURUECK else None',
     "if e is not None else None"),
    ("rueckfall und befund: nur mit gültiger Fassung", "if e is not None and _gilt(e, rahmen.hersteller, name) else None",
     "if e is not None else None"),
    ("rueckfall und befund: nur mit passendem Rahmen", "e = ((_passend(daten, rahmen) or {}).get(art)",
     "e = ((_block(daten, rahmen.hersteller) or {}).get(art)"),
    ("rueckfall_urteil: nicht gemessen ist ein Urteil", 'return e["urteil"] if e is not None else None',
     'return e["urteil"] if e is not None and e["urteil"] != NICHT_GEMESSEN else None'),
    ("befund: nicht prüfbar ist None", 'return e["code"] if e is not None and e["code"] != NICHT_PRUEFBAR else None',
     'return e["code"] if e is not None else None'),
    ("offen(): nur mit passendem Rahmen", 'o = (_passend(daten, rahmen) or {}).get("offen")',
     'o = (_block(daten, rahmen.hersteller) or {}).get("offen")'),
    # ---- uebersicht ----
    ("uebersicht: Befehle in fester Reihenfolge", "for befehl in BEFEHLE:\n        eintraege",
     "for befehl in sorted(BEFEHLE):\n        eintraege"),
    ("uebersicht: Leistung steigend als Zahl", "for s in sorted(eintraege, key=int))]", "for s in sorted(eintraege))]"),
    ("uebersicht: Befunde in fester Reihenfolge", "for name in BEFUNDE[hersteller]:\n        if (b :=",
     "for name in reversed(BEFUNDE[hersteller]):\n        if (b :="),
    ("uebersicht: gilt am Befehl", '"gilt": _gilt(e, hersteller, befehl), ', '"gilt": True, '),
    ("uebersicht: gilt am Befund", '"gilt": _gilt(b, hersteller, name)})', '"gilt": True})'),
    ("uebersicht: gilt am Rückfall ohne Eintrag", '"teil": rf["teil"], "gilt": rf_gilt}',
     '"teil": rf["teil"], "gilt": True}'),
    ("uebersicht: der Rückfall hat eine eigene Fassung",
     "rueckfall_gilt=rf_gilt)", 'rueckfall_gilt=zeilen_befehl[0]["gilt"])'),
    ("uebersicht: Rückfall nur am ersten Eintrag",
     'zeilen_befehl[0].update(rueckfall=rf["urteil"], rueckfall_s=rf.get("zeit_s"), rueckfall_gilt=rf_gilt)',
     '[z.update(rueckfall=rf["urteil"], rueckfall_s=rf.get("zeit_s"), rueckfall_gilt=rf_gilt) for z in zeilen_befehl]'),
    ("uebersicht: Rückfall ohne Eintrag ist eine Zeile", "if rf is not None:", "if rf is not None and zeilen_befehl:"),
    # ---- abbruch_urteil ----
    ("Abbruch: leistung_zu_hoch", 'if grund in ("leistung_zu_hoch", "zurueckgelesen"):', 'if grund in ("zurueckgelesen",):'),
    ("Abbruch: zurueckgelesen", 'if grund in ("leistung_zu_hoch", "zurueckgelesen"):', 'if grund in ("leistung_zu_hoch",):'),
    ("Abbruch: schreiben_abgelehnt", 'if grund == "schreiben_abgelehnt" and', 'if grund == "" and'),
    ("Abbruch: Ausnahme 5", "_MODBUS_BESCHAEFTIGT = (5, 6)", "_MODBUS_BESCHAEFTIGT = (6,)"),
    ("Abbruch: Ausnahme 6", "_MODBUS_BESCHAEFTIGT = (5, 6)", "_MODBUS_BESCHAEFTIGT = (5,)"),
    ("Abbruch: alles andere ist nicht prüfbar", 'if grund == "schreiben_abgelehnt" and', "if"),
    # ---- richtung ----
    ("richtung: minus lädt, plus entlädt", "return laden if w < 0 else entladen", "return laden if w > 0 else entladen"),
    ("richtung: ab 100 W, darunter nicht", "RICHTUNG_W = 100.0", "RICHTUNG_W = 99.0"),
    ("richtung: genau 100 W zählt", "abs(w) < RICHTUNG_W", "abs(w) <= RICHTUNG_W"),
    ("richtung: anderes Urteil mit fester Richtung",
     "return [Ergebnis(davor, urteil, grund, gemessen_w=gemessen_w)] if davor is not None else []", "return []"),
    ("richtung: anderes Urteil geht vor „andere Richtung“", "if urteil not in (FOLGT, FOLGT_NICHT):\n",
     "if urteil not in (FOLGT, FOLGT_NICHT) and (davor is None or danach in (None, davor)):\n"),
    ("richtung: ohne Messung davor zählt die danach", "if davor_w is None and danach is not None else []",
     "if False else []"),
    ("richtung: davor klein ist nichts", "if davor_w is None and danach is not None else []",
     "if danach is not None else []"),
    ("richtung: andere Richtung ist nicht prüfbar", "if danach is not None and danach != davor:", "if False:"),
    ("richtung: Grund andere_richtung", 'return [Ergebnis(davor, NICHT_PRUEFBAR, "andere_richtung",',
     "return [Ergebnis(davor, NICHT_PRUEFBAR, grund,"),
    ("richtung: abgelehnt gilt für beide", "if urteil == FOLGT_NICHT and grund in _GILT_FUER_BEIDE:", "if False:"),
    ("richtung: nicht zurückgelesen gilt für beide", '_GILT_FUER_BEIDE = ("schreiben_abgelehnt", "zurueckgelesen")',
     '_GILT_FUER_BEIDE = ("schreiben_abgelehnt",)'),
    ("richtung: beschäftigt gilt nicht für beide", "if urteil == FOLGT_NICHT and grund in _GILT_FUER_BEIDE:",
     "if grund in _GILT_FUER_BEIDE:"),
    ("richtung: gebrochene Grenze zählt immer",
     "if urteil == FOLGT_NICHT and laden == LADEGRENZE and danach", "if False and danach"),
    ("richtung: eingehaltene Grenze zählt nur in der Richtung davor",
     "if urteil == FOLGT_NICHT and laden == LADEGRENZE and danach", "if laden == LADEGRENZE and danach"),
    ("richtung: „frei“ ist keine Grenze", "if urteil == FOLGT_NICHT and laden == LADEGRENZE and danach",
     "if urteil == FOLGT_NICHT and danach"),
    ("richtung: gebrochene Grenze, die andere bleibt offen",
     '[Ergebnis(davor, NICHT_PRUEFBAR, "andere_richtung", gemessen_w=gemessen_w)] if davor is not None else [])', "[])"),
    ("richtung: gemessene Leistung im Ergebnis", "    return [Ergebnis(davor, urteil, grund, gemessen_w=gemessen_w)]\n\n",
     "    return [Ergebnis(davor, urteil, grund)]\n\n"),
    # ---- Rahmen aus der Lese-Probe ----
    ("Probe: nur bestanden", 'if not isinstance(probe, dict) or probe.get("zustand") != BESTANDEN:',
     "if not isinstance(probe, dict):"),
    ("Probe: None wirft nicht", 'if not isinstance(probe, dict) or probe.get("zustand") != BESTANDEN:',
     'if probe.get("zustand") != BESTANDEN:'),
    ("Kostal: Firmware nur mit MC und IOC", "if mc and ioc else None", "if mc or ioc else None"),
    ("Kostal: ui einheitlich", "anlage, _ui(ui))", "anlage, _text(ui))"),
    ("Kostal: ui ohne Nullen am Ende", "while len(teile) > 1 and not teile[-1]:", "while False:"),
    ("SMA: Firmware roh", '_text(werte.get("firmware"))', '_text(p.get("firmware"))'),
    ("SMA: Typ vor Modell", 'f"Typ {typ}" if _ganz(typ) else _text(p.get("modell"))',
     '_text(p.get("modell")) or (f"Typ {typ}" if _ganz(typ) else None)'),
    ("SMA: Modell, wenn der Typ fehlt", 'f"Typ {typ}" if _ganz(typ) else _text(p.get("modell"))',
     'f"Typ {typ}" if _ganz(typ) else None'),
    ("SMA: kein Typ, wenn nicht lesbar", 'f"Typ {typ}" if _ganz(typ) else _text(p.get("modell"))', 'f"Typ {typ}"'),
]

GELOESCHT = "        self.geloescht, self.daten = True, {}\n"
LOESCHEN = """\
        if self.hass.data.get(SPEICHER) is self:
            self.hass.data.pop(SPEICHER)
        async with _sperre(self.hass):
            # HA 2024.11 wartet beim Löschen nicht auf ein gerade laufendes Schreiben – die Datei stünde danach wieder da.
            # Ein eigenes Schreiben wartet darauf (nur nicht, während HA herunterfährt; dann bliebe sie im schlimmsten Fall).
            await self.store.async_save({})
            await self.store.async_remove()
"""
SPEICHERREGELN = [
    ("Speicher: ein Objekt je Laufzeit", "if speicher is None:", "if True:"),
    ("Speicher: genau einmal laden", "if self._geladen or self.geloescht:", "if self.geloescht:"),
    ("Speicher: gleichzeitige Aufrufe warten", "async with _sperre(self.hass):\n            if self._geladen",
     "async with asyncio.Lock():\n            if self._geladen"),
    ("Speicher: Geladenes wird geprüft", "self.daten = TE.sauber(await self.store.async_load())",
     "self.daten = await self.store.async_load() or {}"),
    ("Speicher: Fehler jeder Art beim Laden", "except Exception as err:", "except (OSError, NotImplementedError) as err:"),
    ("Speicher: neuere Fassung wie HA 2024.11", "return isinstance(err, NotImplementedError) or any(", "return any("),
    ("Speicher: neuere Fassung wie HA 2026.12", 'k.__name__ == "UnsupportedStorageVersionError"', 'k.__name__ == ""'),
    ("Speicher: nicht lesbar meldet sich",
     '_LOGGER.warning("Gerätetest-Ergebnisse %s', '_LOGGER.debug("Gerätetest-Ergebnisse %s'),
    ("Speicher: nicht lesbar → nicht überschreiben", "self.daten, self.nur_lesen = {}, True",
     "self.daten, self.nur_lesen = {}, _andere_fassung(err)"),
    ("Speicher: abgebrochenes Laden wird wiederholt", "            try:\n                self.daten = TE.sauber(",
     "            self._geladen = True\n            try:\n                self.daten = TE.sauber("),
    ("Speicher: zweites Löschen lässt die Datei des Nachfolgers",
     "        if self.geloescht:\n            return  # die Datei",
     "        if False:\n            return  # die Datei"),
    ("Speicher: nur lesen → aus", "if self.geloescht or self.nur_lesen:\n            return AUS",
     "if self.geloescht:\n            return AUS"),
    ("Speicher: gelöscht → aus", "if self.geloescht or self.nur_lesen:\n            return AUS",
     "if self.nur_lesen:\n            return AUS"),
    ("Speicher: unvollständig wird gemeldet", "return UNVOLLSTAENDIG", "return NICHTS"),
    ("Speicher: nichts Neues wird nicht gespeichert", "if neu == self.daten:", "if False:"),
    ("Speicher: nach 1 s schreiben", "self.store.async_delay_save(lambda: self.daten, 1)",
     "self.store.async_delay_save(lambda: self.daten, 30)"),
    ("Speicher: geschrieben wird der Stand beim Schreiben", "async_delay_save(lambda: self.daten, 1)",
     "async_delay_save(lambda: daten, 1)"),
    ("Speicher: Ausmustern wird gespeichert", "if weg:\n            self._merken(neu)",
     "if weg:\n            self.daten = neu"),
    ("Speicher: Löschen nimmt die Datei mit", "await self.store.async_remove()", "pass"),
    ("Speicher: Löschen leert die Daten", "self.geloescht, self.daten = True, {}", "self.geloescht = True"),
    ("Speicher: gelöscht gilt sofort, nicht erst nach dem Löschen der Datei",
     GELOESCHT + LOESCHEN, LOESCHEN + GELOESCHT),
    ("Speicher: Löschen wartet auf ein laufendes Schreiben", "            await self.store.async_save({})\n", ""),
    ("Speicher: Löschen nimmt das Objekt aus hass.data", "self.hass.data.pop(SPEICHER)", "pass"),
    ("Speicher: neues Objekt lädt erst nach dem Löschen", "async with _sperre(self.hass):\n            # HA",
     "async with asyncio.Lock():\n            # HA"),
    ("Speicher: kein gelöschtes Objekt herausgeben", "if hass.data.get(SPEICHER) is speicher:\n            return speicher",
     "if True:\n            return speicher"),
]
INITREGELN = [("Integration löschen löscht den Speicher",
               "    await (await async_testspeicher(hass)).async_loeschen()", "    pass")]

PROBEN = [(KERN, *r) for r in KERNREGELN] + [(SPEICHER, *r) for r in SPEICHERREGELN] + [(INIT, *r) for r in INITREGELN]


def laufen(datei: str, code: str | None) -> tuple[str, str]:
    """(„grün“/„rot“/„kaputt“, erster gescheiterter Test) mit diesem Code in ``datei``; None: unverändert."""
    ordner = Path(tempfile.mkdtemp())  # je Probe ein frischer: In einem alten könnte eine .pyc der vorigen liegen
    try:
        kopie = ordner / "k"
        kopie.mkdir()
        for f in SRC.glob("*.py"):
            shutil.copy(f, kopie / f.name)
        if code is not None:
            (kopie / datei).write_text(code, encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-f", "-s", "tests", "-p", TESTS[datei]],
                               env=dict(os.environ, FBM_KOMPONENTE=str(kopie), PYTHONDONTWRITEBYTECODE="1"), cwd=REPO,
                               capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return "kaputt", "nicht fertig nach 60 s"
    finally:
        shutil.rmtree(ordner)
    aus = r.stdout + r.stderr
    if r.returncode == 0 and "Ran 0 tests" not in aus:
        return "grün", ""
    m = re.search(r"^(?:FAIL|ERROR): (\S+)", aus, re.M)
    if (k := KAPUTT.search(aus)) is not None:
        return "kaputt", f"{k.group()} in {m.group(1) if m else '?'}"
    fehler = re.search(r"^(?:\w+\.)*(\w*(?:Error|Exception|Exit))\b", aus, re.M)  # AssertionError oder eine Ausnahme im Code
    return "rot", f"{m.group(1) if m else aus[-200:]} ({fehler.group(1) if fehler else '?'})"


def pruefen(probe: tuple[str, str, str, str]) -> tuple[str, str]:
    datei, _regel, a, b = probe
    text = (SRC / datei).read_text(encoding="utf-8")
    if text.count(a) != 1:
        return "kaputt", f"Text kommt {text.count(a)}-mal vor"
    code = text.replace(a, b)
    try:
        compile(code, datei, "exec")
    except SyntaxError as err:
        return "kaputt", f"Syntax: {err}"
    return laufen(datei, code)


def main() -> int:
    beginn = time.monotonic()
    proben = [p for p in PROBEN if all(w.lower() in p[1].lower() for w in sys.argv[1:])]
    for datei in (KERN, SPEICHER):
        stand, wo = laufen(datei, None)
        if stand != "grün":
            print(f"Schon ohne Änderung nicht grün: {TESTS[datei]}: {stand} {wo}")
            return 1
    schlecht = 0
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        for (_datei, regel, _a, _b), (stand, wo) in zip(proben, pool.map(pruefen, proben)):
            schlecht += stand != "rot"
            print(f"{'gefangen' if stand == 'rot' else 'ÜBERLEBT' if stand == 'grün' else 'KAPUTT  '}  {regel}  ← {wo}",
                  flush=True)
    print(f"\n{len(proben) - schlecht}/{len(proben)} gefangen, {time.monotonic() - beginn:.0f} s")
    return 1 if schlecht or not proben else 0


if __name__ == "__main__":
    sys.exit(main())
