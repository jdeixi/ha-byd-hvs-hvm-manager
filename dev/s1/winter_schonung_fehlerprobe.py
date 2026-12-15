"""Fehlerprobe für S-1 „Winter-Schonung“ (Baustein 4).

  python3 dev/s1/winter_schonung_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/winter_schonung_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('return [AufTakt("takt", 5)]', 'return [AufTakt("takt", 10)]'),
 ('return [AufTakt("takt", 5)]', 'return [AufTakt("takt", 1)]'),
 ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "queued", 1'),
 ('if aufgabe == "":  # Bedingung', 'if aufgabe == "x":  # Bedingung'),
 # Feineinstellungen
 ('if (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v)):',
  'if isinstance(v, (int, float)) or (isinstance(v, str) and ist_zahl(v)):'),
 ('if (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v)):',
  'if isinstance(v, (int, float)) and not isinstance(v, bool):'),
 ('return _nativ(min([max([float(v), lo]), hi]))', 'return _nativ(max([float(v), lo]))'),
 ('return _nativ(min([max([float(v), lo]), hi]))', 'return _nativ(min([float(v), hi]))'),
 ('spannung = _begrenzt(werte, "u", 2.9, 3.2, e.spannung)', 'spannung = _begrenzt(werte, "u", 2.9, 3.3, e.spannung)'),
 ('spannung = _begrenzt(werte, "u", 2.9, 3.2, e.spannung)', 'spannung = _begrenzt(werte, "v", 2.9, 3.2, e.spannung)'),
 ('max_soc = _begrenzt(werte, "s", 3, 15, e.max_soc)', 'max_soc = _begrenzt(werte, "s", 2, 15, e.max_soc)'),
 ('max_soc = _begrenzt(werte, "s", 3, 15, e.max_soc)', 'max_soc = _begrenzt(werte, "s", 3, 15, 5)'),
 ('stunden = _begrenzt(werte, "h", 1, 48, e.stunden)', 'stunden = _begrenzt(werte, "h", 0, 48, e.stunden)'),
 ('stunden = _begrenzt(werte, "h", 1, 48, e.stunden)', 'stunden = _begrenzt(werte, "h", 1, 48, 6)'),
 ('ziel_in = _begrenzt(werte, "z", 10, 30, e.ziel)', 'ziel_in = _begrenzt(werte, "z", 10, 35, e.ziel)'),
 ('ziel_in = _begrenzt(werte, "z", 10, 30, e.ziel)', 'ziel_in = _begrenzt(werte, "z", 10, 30, 10)'),
 ('halten_h = _begrenzt(werte, "d", 2, 72, e.halten)', 'halten_h = _begrenzt(werte, "d", 2, 48, e.halten)'),
 ('halten_h = _begrenzt(werte, "d", 2, 72, e.halten)', 'halten_h = _begrenzt(werte, "d", 2, 72, 24)'),
 ('    m = json.loads(t) if WERTE_MUSTER.match(t) else {}\n', '    m = json.loads(t) if t.startswith("{") and t.endswith("}") else {}\n'),
 # Prüfzeit des Vollladen-Wächters
 ('pruefzeit = _nativ(v + ":00" if isinstance(v, str) and UHR.match(v) else e.pruefzeit)',
  'pruefzeit = _nativ(v + ":00" if isinstance(v, str) else e.pruefzeit)'),
 ('pruefzeit = _nativ(v + ":00" if isinstance(v, str) and UHR.match(v) else e.pruefzeit)',
  'pruefzeit = _nativ(e.pruefzeit)'),
 ('UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")', 'UHR = re.compile(r"^([0-2][0-9]):[0-5][0-9]$")'),
 # Merker
 ('m_s = _nativ(merker.get("s", ""))', 'm_s = merker.get("s", "x")'),
 ('m_a = _nativ(ganz(merker.get("a", 0), 0))', 'm_a = _nativ(ganz(merker.get("t", 0), 0))'),
 ('m_a = _nativ(ganz(merker.get("a", 0), 0))', 'm_a = merker.get("a", 0) if isinstance(merker.get("a", 0), int) else 0'),
 ('m_t = _nativ(ganz(merker.get("t", 0), 0))', 'm_t = _nativ(ganz(merker.get("a", 0), 0))'),
 ('m_e = _nativ(ganz(merker.get("e", 0), 0))', 'm_e = _nativ(ganz(merker.get("e", 0), 0)) + 1'),
 ('m_z = _nativ(zahl(merker.get("z", 0), 0))', 'm_z = _nativ(zahl(merker.get("z", 80), 80))'),
 ('m_z = _nativ(zahl(merker.get("z", 0), 0))', 'm_z = _nativ(ganz(merker.get("z", 0), 0))'),
 ('m_g = _nativ(zahl(merker.get("g", 0), 0))', 'm_g = _nativ(zahl(merker.get("g", 10), 10))'),
 ('m_w = _nativ(merker.get("w", ""))', 'm_w = _nativ(merker.get("s", ""))'),
 # Ladestand und Zelle
 ('umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.6)', 'umin_ok = bool(_zahl(umin) and 2.0 < umin < 3.6)'),
 ('umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.6)', 'umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.01)'),
 ('umin_ok = bool(_zahl(umin) and 2.5 < umin < 3.6)', 'umin_ok = bool(_zahl(umin))'),
 ('tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))',
  'tief = bool(_zahl(soc) and soc < zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))'),
 ('tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))',
  'tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin <= zahl(spannung, 3.0))'),
 ('tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))',
  'tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and _zahl(umin) and umin < zahl(spannung, 3.0))'),
 ('tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))',
  'tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok)'),
 ('tief = bool(_zahl(soc) and soc <= zahl(max_soc, 5) and umin_ok and umin < zahl(spannung, 3.0))',
  'tief = bool(umin_ok and umin < zahl(spannung, 3.0))'),
 ('hoch = bool((_zahl(soc) and soc > zahl(max_soc, 5) + 1) or', 'hoch = bool((_zahl(soc) and soc >= zahl(max_soc, 5) + 1) or'),
 ('hoch = bool((_zahl(soc) and soc > zahl(max_soc, 5) + 1) or', 'hoch = bool((_zahl(soc) and soc > zahl(max_soc, 5)) or'),
 ('hoch = bool((_zahl(soc) and soc > zahl(max_soc, 5) + 1) or', 'hoch = bool(False or'),
 ('(umin_ok and umin >= zahl(spannung, 3.0) + 0.02))', '(umin_ok and umin > zahl(spannung, 3.0) + 0.02))'),
 ('(umin_ok and umin >= zahl(spannung, 3.0) + 0.02))', '(umin_ok and umin >= zahl(spannung, 3.0)))'),
 ('(umin_ok and umin >= zahl(spannung, 3.0) + 0.02))', '(False))'),
 ('lange = bool(m_a > 0 and jetzt - m_a >= zahl(stunden, 6) * 3600)', 'lange = bool(m_a > 0 and jetzt - m_a > zahl(stunden, 6) * 3600)'),
 ('lange = bool(m_a > 0 and jetzt - m_a >= zahl(stunden, 6) * 3600)', 'lange = bool(jetzt - m_a >= zahl(stunden, 6) * 3600)'),
 # Bereitschaft und frei
 ('bereit = bool(stufe in STUFEN and halten in ("on", "off")', 'bereit = bool(halten in ("on", "off")'),
 ('bereit = bool(stufe in STUFEN and halten in ("on", "off")', 'bereit = bool(stufe in STUFEN'),
 ('and w.gibt_es(r.merker) and st(r.merker) != "unavailable")', 'and st(r.merker) != "unavailable")'),
 ('and w.gibt_es(r.merker) and st(r.merker) != "unavailable")', 'and w.gibt_es(r.merker))'),
 ('frei = bool((halten == "on" or zahl(st(r.vorher), 0) < 5) and ist_zahl(st(r.reserve))',
  'frei = bool((zahl(st(r.vorher), 0) < 5) and ist_zahl(st(r.reserve))'),
 ('frei = bool((halten == "on" or zahl(st(r.vorher), 0) < 5) and ist_zahl(st(r.reserve))',
  'frei = bool((halten == "on" or zahl(st(r.vorher), 0) <= 7) and ist_zahl(st(r.reserve))'),
 ('frei = bool((halten == "on" or zahl(st(r.vorher), 0) < 5) and ist_zahl(st(r.reserve))',
  'frei = bool((halten == "on" or zahl(st(r.vorher), 0) < 5)'),
 ('and st(r.modus) not in ("unavailable", "unknown"))', 'and st(r.modus) != "unavailable")'),
 ('and st(r.modus) not in ("unavailable", "unknown"))', ')'),
 # Ziel und Dauer
 ('bis_ts = _nativ(jetzt + int(zahl(halten_h, 24) * 3600))', 'bis_ts = _nativ(jetzt + int(zahl(halten_h, 24) * 3000))'),
 ('ziel = _nativ(int(min([max([_rund0(zahl(ziel_in, 10) / 5) * 5, 10]), 100])))',
  'ziel = _nativ(int(min([max([round(zahl(ziel_in, 10) / 5 + 0.001) * 5, 10]), 100])))'),
 ('ziel = _nativ(int(min([max([_rund0(zahl(ziel_in, 10) / 5) * 5, 10]), 100])))',
  'ziel = _nativ(int(min([max([int(zahl(ziel_in, 10) / 5) * 5, 10]), 100])))'),
 ('ziel = _nativ(int(min([max([_rund0(zahl(ziel_in, 10) / 5) * 5, 10]), 100])))',
  'ziel = _nativ(int(zahl(ziel_in, 10)))'),
 # Notstrom, Gründe
 ('notstrom = (len([x for x in r.backup if st(x) == "on"]) > 0', 'notstrom = (False'),
 ('or len([x for x in r.netzstatus if st(x) in NETZ_AUS]) > 0)', ')'),
 ('or len([x for x in r.netzstatus if st(x) in NETZ_AUS]) > 0)', 'or len([x for x in r.netzstatus if st(x) == "off_grid"]) > 0)'),
 ('grund = ("halten" if halten == "on" else "modus" if st(r.modus) != AUTOMATIK',
  'grund = ("modus" if st(r.modus) != AUTOMATIK else "halten" if halten == "on"'),
 ('else "kalib" if st(r.kalib) == "on" else "voll" if voll else "")', 'else "voll" if voll else "kalib" if st(r.kalib) == "on" else "")'),
 ('else "kalib" if st(r.kalib) == "on" else "voll" if voll else "")', 'else "kalib" if st(r.kalib) == "on" else "")'),
 ('else "kalib" if st(r.kalib) == "on" else "voll" if voll else "")', 'else "voll" if voll else "")'),
 # Vollladen fällig?
 ('last = 0 if UNBEKANNT.search(self._st(w, r.voll_zuletzt)) else', 'last = 0 if False else'),
 ('tage = zahl(self._st(w, r.voll_tage), 14)', 'tage = 14'),
 ('skip = zahl(self._attr(w, r.voll_aussetzen, "timestamp"), 0)', 'skip = 0'),
 ('for d in (0, 1, 2, 3):', 'for d in (0, 1, 2):'),
 ('for d in (0, 1, 2, 3):', 'for d in (1, 2, 3):'),
 ('if jetzt <= c < bis_ts and c - last >= tage * 86400 and skip <= c:', 'if jetzt <= c <= bis_ts and c - last >= tage * 86400 and skip <= c:'),
 ('if jetzt <= c < bis_ts and c - last >= tage * 86400 and skip <= c:', 'if c < bis_ts and c - last >= tage * 86400 and skip <= c:'),
 ('if jetzt <= c < bis_ts and c - last >= tage * 86400 and skip <= c:', 'if jetzt <= c < bis_ts and c - last > tage * 86400 + 3600 and skip <= c:'),
 ('if jetzt <= c < bis_ts and c - last >= tage * 86400 and skip <= c:', 'if jetzt <= c < bis_ts and c - last >= tage * 86400:'),
 ('return x and last > 0 and self._st(w, r.voll_stufe) == AKTIV', 'return x and self._st(w, r.voll_stufe) == AKTIV'),
 ('return x and last > 0 and self._st(w, r.voll_stufe) == AKTIV', 'return x and last > 0'),
 # was ist zu tun
 ('aus_seit = ((w.jetzt() - geaendert).total_seconds() if halten == "off"', 'aus_seit = (100 if halten == "off"'),
 ('if halten == "off" and aus_seit >= 30 and not laedt:', 'if halten == "off" and aus_seit >= 0 and not laedt:'),
 ('if halten == "off" and aus_seit >= 30 and not laedt:', 'if halten == "off" and aus_seit >= 400 and not laedt:'),
 ('if halten == "off" and aus_seit >= 30 and not laedt:', 'if halten == "off" and aus_seit >= 30:'),
 ('if halten == "off" and aus_seit >= 30 and not laedt:', 'if halten == "off" and not laedt:'),
 ('if halten == "off" and aus_seit >= 30 and not laedt:', 'if halten == "off" and aus_seit >= 30 and st(r.modus) == AUTOMATIK:'),
 ('modus_seit = w.geaendert(r.modus) if w.gibt_es(r.modus) else None', 'modus_seit = None'),
 ('laedt = st(r.modus) == LADEN or (modus_seit', 'laedt = (modus_seit'),
 ('laedt = st(r.modus) == LADEN or (modus_seit', 'laedt = st(r.modus) != AUTOMATIK or (modus_seit'),
 ('(w.jetzt() - modus_seit).total_seconds() < 30)', '(w.jetzt() - modus_seit).total_seconds() <= 30)'),
 ('(w.jetzt() - modus_seit).total_seconds() < 30)', '(w.jetzt() - modus_seit).total_seconds() < 29)'),
 ('elif halten == "on" and stufe != AKTIV and jetzt < m_e - 60 and ganz(until, 0) == m_e:',
  'elif halten == "on" and stufe == AUS and jetzt < m_e - 60 and ganz(until, 0) == m_e:'),
 ('elif halten == "on" and stufe != AKTIV and jetzt < m_e - 60 and ganz(until, 0) == m_e:',
  'elif halten == "on" and stufe != AKTIV and jetzt < m_e and ganz(until, 0) == m_e:'),
 ('elif halten == "on" and stufe != AKTIV and jetzt < m_e - 60 and ganz(until, 0) == m_e:',
  'elif halten == "on" and stufe != AKTIV and jetzt < m_e - 60:'),
 ('elif halten == "on" and m_e + 600 <= jetzt < m_e + 900 and zahl(until, 0) <= jetzt:',
  'elif halten == "on" and m_e + 600 <= jetzt and zahl(until, 0) <= jetzt:'),
 ('elif halten == "on" and m_e + 600 <= jetzt < m_e + 900 and zahl(until, 0) <= jetzt:',
  'elif halten == "on" and m_e + 300 <= jetzt < m_e + 900 and zahl(until, 0) <= jetzt:'),
 ('elif halten == "on" and m_e + 600 <= jetzt < m_e + 900 and zahl(until, 0) <= jetzt:',
  'elif halten == "on" and m_e + 600 <= jetzt < m_e + 900:'),
 ('        elif stufe == AUS:\n            if st(r.merker) != "":', '        elif stufe == AUS:\n            if st(r.merker) not in ("", "unknown"):'),
 ('elif hoch and (m_a > 0 or m_s in ("beob", "aus", "fertig")):', 'elif hoch and m_a > 0:'),
 ('elif hoch and (m_a > 0 or m_s in ("beob", "aus", "fertig")):', 'elif hoch and (m_a > 0 or m_s in ("beob", "aus")):'),
 ('elif hoch and (m_a > 0 or m_s in ("beob", "aus", "fertig")):', 'elif hoch:'),
 ('elif tief and m_a == 0:', 'elif tief and m_a == 0 and m_s == "":'),
 ('elif tief and lange and frei:', 'elif tief and lange:'),
 ('elif tief and lange and frei:', 'elif lange and frei:'),
 ('aufgabe = "beobachten" if m_s != "beob" else ""', 'aufgabe = "beobachten"'),
 ('aufgabe = "aussetzen" if m_s != "aus" or m_w != grund else ""', 'aufgabe = "aussetzen" if m_s != "aus" else ""'),
 ('aufgabe = "aussetzen" if m_s != "aus" or m_w != grund else ""', 'aufgabe = "aussetzen"'),
 # Ablauf: Texte
 ('seit_txt = zeit_text(w, s.m_a, t["zeit"]) if s.m_a > 0 else "–"', 'seit_txt = zeit_text(w, s.jetzt, t["zeit"]) if s.m_a > 0 else "–"'),
 ('u="%.2f" % zahl(s.spannung, 3.0)', 'u="%.1f" % zahl(s.spannung, 3.0)'),
 ('jetzt=("%.3f" % s.umin) if s.umin_ok else "–"', 'jetzt=("%.2f" % s.umin) if s.umin_ok else "–"'),
 ('soc=_rund0(s.soc) if _zahl(s.soc) else "–")', 'soc=int(s.soc + 0.5) if _zahl(s.soc) else "–")'),
 ('soc=_rund0(s.soc) if _zahl(s.soc) else "–")', 'soc=s.soc if _zahl(s.soc) else "–")'),
 ('vorhaben = t["vorhaben"].format(ziel=s.ziel, bis=zeit_text(w, s.bis_ts, t["zeit"]))',
  'vorhaben = t["vorhaben"].format(ziel=s.ziel, bis=zeit_text(w, s.jetzt, t["zeit"]))'),
 ('grund_txt = grund_txt.format(modus=self._st(w, r.modus))', 'grund_txt = grund_txt.format(modus="Laden aus Netz")'),
 ('"zeit": "%d %b %H:%M",', '"zeit": "%d.%m. %H:%M",'),
 ('"zeit": "%d.%m. %H:%M",\n        "lage": "tiefste', '"zeit": "%d.%m.%y %H:%M",\n        "lage": "tiefste'),
 ('"abbruch": "ends charge & hold early (stage {stufe})"', '"abbruch": "ends charge & hold early"'),
 ('"haengt": "Warning: charge & hold did not end in time – is the automation running?"', '"haengt": "Warning: charge & hold did not end"'),
 ('"log": "Battery winter care"', '"log": "Battery winter"'),
 ('"log": "Akku Winter-Schonung"', '"log": "Akku Winter"'),
 ('"notstrom": "power outage detected"', '"notstrom": "outage detected"'),
 ('"kalib": "die Kalibrierhilfe greift ein"', '"kalib": "Kalibrierhilfe greift ein"'),
 ('"voll": "full charge is due"', '"voll": "full charge due"'),
 ('"wuerde_laden": "würde laden (nur beobachtet): {vorhaben} · {lage}"', '"wuerde_laden": "würde laden: {vorhaben} · {lage}"'),
 ('"zurueck": " · target back to {z} %"', '"zurueck": " · target back {z} %"'),
 # Ablauf: Aktionen
 ('zurueck = s.m_z >= 10 and zahl(self._st(w, r.ziel), 0) == s.m_g', 'zurueck = s.m_z >= 10'),
 ('zurueck = s.m_z >= 10 and zahl(self._st(w, r.ziel), 0) == s.m_g', 'zurueck = zahl(self._st(w, r.ziel), 0) == s.m_g'),
 ('yield Aufruf("input_number.set_value", r.ziel, {"value": s.m_z})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": int(s.m_z)})'),
 ('yield merke({"s": "fertig", "t": s.m_t})', 'yield merke({"s": "fertig"})'),
 ('yield log(t["beendet"] + (t["zurueck"].format(z=int(s.m_z)) if zurueck else ""))', 'yield log(t["beendet"])'),
 ('yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.jetzt})', 'yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.jetzt - 60})'),
 ('        elif aufgabe in ("leeren", "vorbei"):\n            yield merke("")', '        elif aufgabe in ("leeren",):\n            yield merke("")'),
 ('yield merke({"a": s.jetzt})', 'yield merke({"a": s.jetzt, "s": ""})'),
 ('yield merke({"a": s.m_a, "s": "beob", "w": s.grund})', 'yield merke({"a": s.m_a, "s": "beob"})'),
 ('yield merke({"a": s.m_a, "s": "aus", "w": s.grund})', 'yield merke({"s": "aus", "w": s.grund})'),
 ('            if s.grund:\n                yield log(t["wuerde_aus"]', '            if s.grund == "x":\n                yield log(t["wuerde_aus"]'),
 ('yield merke({"s": "an", "t": s.jetzt, "e": s.bis_ts, "z": zahl(self._st(w, r.ziel), 80), "g": s.ziel})',
  'yield merke({"s": "an", "t": s.jetzt, "e": s.bis_ts, "z": zahl(self._st(w, r.ziel), 80)})'),
 ('yield merke({"s": "an", "t": s.jetzt, "e": s.bis_ts, "z": zahl(self._st(w, r.ziel), 80), "g": s.ziel})',
  'yield merke({"s": "an", "t": s.jetzt, "e": s.bis_ts, "z": s.ziel, "g": s.ziel})'),
 ('yield Aufruf("input_number.set_value", r.ziel, {"value": s.ziel})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": float(s.ziel)})'),
 ('yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.bis_ts})', 'yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": s.bis_ts + 1})'),
 ('            yield Aufruf("input_boolean.turn_on", r.halten, {})\n', ''),
]

# Änderungen ohne sichtbaren Unterschied (Begründung je Zeile)
GLEICHWERTIG = {
    # ein Lauf hat weder Warten noch Pause: er ist fertig, bevor der nächste Takt kommt – nie einer in der Schlange
    ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "queued", 1'),
    # ein Lauf ohne Aufgabe schreibt nichts: ob er gar nicht startet oder leer läuft, sieht niemand
    ('if aufgabe == "":  # Bedingung', 'if aufgabe == "x":  # Bedingung'),
    # „s“ zählt nur als „an“, „beob“, „aus“ oder „fertig“ – „“ und „x“ sind beide nichts davon
    ('m_s = _nativ(merker.get("s", ""))', 'm_s = merker.get("s", "x")'),
    # input_number speichert eine Kommazahl: 10 und 10.0 ergeben denselben Zustand
    ('yield Aufruf("input_number.set_value", r.ziel, {"value": s.ziel})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": float(s.ziel)})'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("winter_schonung_kern.py", "winter_schonung_s1.py", M, GLEICHWERTIG) else 1)
