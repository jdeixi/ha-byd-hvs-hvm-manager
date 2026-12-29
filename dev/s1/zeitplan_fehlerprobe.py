"""Fehlerprobe für S-1 „Zeitplan“ (Baustein 3).

  python3 dev/s1/zeitplan_fehlerprobe.py
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Bedingung, Prüfzeit
 ('return [AufTakt("takt", 1)]', 'return [AufTakt("takt", 2)]'),
 ('pruefzeit = v + ":00" if isinstance(v, str) and UHR.match(v) else self.e.pruefzeit', 'pruefzeit = self.e.pruefzeit'),
 ('pruefzeit = v + ":00" if isinstance(v, str) and UHR.match(v) else self.e.pruefzeit', 'pruefzeit = v + ":00" if isinstance(v, str) else self.e.pruefzeit'),
 ('werte = json.loads(t) if WERTE_MUSTER.match(t) else {}', 'werte = json.loads(t) if t.startswith("{") and t.endswith("}") and ":" not in t[1:3] else {}'),
 ('UHR = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")', 'UHR = re.compile(r"^([0-2][0-9]):[0-5][0-9]$")'),
 ('            return None\n        if not (w.zustand(r.stufe) != AUS', '            m = {}\n        if not (w.zustand(r.stufe) != AUS'),
 ('if not (w.zustand(r.stufe) != AUS or (isinstance(m, dict) and m.get("s", "") == "an")):', 'if not (w.zustand(r.stufe) != AUS):'),
 ('if not (w.zustand(r.stufe) != AUS or (isinstance(m, dict) and m.get("s", "") == "an")):', 'if not (w.zustand(r.stufe) == AKTIV or (isinstance(m, dict) and m.get("s", "") == "an")):'),
 # Zeitfenster
 ('if not (len(p) >= 3 and "aus" not in p and FENSTER.match(p[0]) and ZIEL.match(p[1])):', 'if not (len(p) >= 3 and FENSTER.match(p[0]) and ZIEL.match(p[1])):'),
 ('if not (len(p) >= 3 and "aus" not in p and FENSTER.match(p[0]) and ZIEL.match(p[1])):', 'if not (len(p) >= 2 and "aus" not in p and FENSTER.match(p[0]) and ZIEL.match(p[1])):'),
 ('if not (len(p) >= 3 and "aus" not in p and FENSTER.match(p[0]) and ZIEL.match(p[1])):', 'if not (len(p) >= 3 and "aus" not in p and FENSTER.match(p[0])):'),
 ('FENSTER = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$")', 'FENSTER = re.compile(r"^([0-2][0-9]):[0-5][0-9]-([0-2][0-9]):[0-5][0-9]$")'),
 ('ZIEL = re.compile(r"^(-|[0-9]+)$")', 'ZIEL = re.compile(r"^(-|[0-9]+)")'),
 ('for d in (0, 1):\n                a = _heute_um(j, von)', 'for d in (0,):\n                a = _heute_um(j, von)'),
 ('b = _heute_um(j, ende) - timedelta(days=(d if ende > von else d - 1))', 'b = _heute_um(j, ende) - timedelta(days=(d if ende >= von else d - 1))'),
 ('b = _heute_um(j, ende) - timedelta(days=(d if ende > von else d - 1))', 'b = _heute_um(j, ende) - timedelta(days=d)'),
 ('if a <= j < b and str(a.isoweekday()) in p[2]:', 'if a <= j <= b and str(a.isoweekday()) in p[2]:'),
 ('if a <= j < b and str(a.isoweekday()) in p[2]:', 'if a <= j < b and str(j.isoweekday()) in p[2]:'),
 ('if a <= j < b and str(a.isoweekday()) in p[2]:', 'if a < j < b and str(a.isoweekday()) in p[2]:'),
 ('out.append([int(a.timestamp()), int(b.timestamp()), ganz(p[1], 0)])', 'out.append([int(a.timestamp()), int(b.timestamp()), ganz(p[1], 10)])'),
 ('von_ts = max(f[0] for f in fenster) if fenster else 0', 'von_ts = min(f[0] for f in fenster) if fenster else 0'),
 # bereit
 ('bereit = (stufe in (AUS, BEOBACHTEN, AKTIV) and halten in ("on", "off")', 'bereit = (halten in ("on", "off")'),
 ('bereit = (stufe in (AUS, BEOBACHTEN, AKTIV) and halten in ("on", "off")', 'bereit = (stufe in (AUS, BEOBACHTEN, AKTIV)'),
 ('and halten in ("on", "off") and plan not in ("unavailable", "unknown")', 'and halten in ("on", "off")'),
 # 1) gestartet
 ('if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:', 'if aus_seit >= 0 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:'),
 ('if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:', 'if aus_seit >= 60 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:'),
 ('if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:', 'if aus_seit >= 30 and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:'),
 ('if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:', 'if aus_seit >= 30 and modus == AUTOMATIK:'),
 ('if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 30:', 'if aus_seit >= 30 and modus == AUTOMATIK and (w.jetzt() - w.geaendert(r.modus)).total_seconds() >= 90:'),
 # während des Vollladens (1.x 1.61.2, B-130)
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 60 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 90 and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 90 and stufe == AKTIV and von_ts >= m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unknown"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in ("unavailable", "unknown"):'),
 ('elif aus_seit >= 90 and stufe == AKTIV and von_ts > m_t and modus not in (AUTOMATIK, "unavailable", "unknown"):', 'elif False:'),
 ('{"t": m_t, "e": m_e, "s": "aus", "w": m_w} if m_w else', '{"t": m_t, "e": m_e, "s": "aus"} if m_w else'),
 ('{"t": m_t, "e": m_e, "s": "aus", "w": m_w} if m_w else', '{"t": m_t, "e": m_e, "s": "fertig", "w": m_w} if m_w else'),
 ('neu_e = next(f[1] for f in fenster if f[0] == von_ts)', 'neu_e = m_e'),
 ('{"t": von_ts, "e": neu_e, "s": "an", "z": m_z, "g": m_g, "w": "modus"}', '{"t": von_ts, "e": neu_e, "s": "an", "z": m_z, "g": m_g}'),
 ('{"t": von_ts, "e": neu_e, "s": "an", "z": m_z, "g": m_g, "w": "modus"}', '{"t": von_ts, "e": neu_e, "s": "an", "z": zahl(w.zustand(r.ziel), 80), "g": m_g, "w": "modus"}'),
 ('{"t": von_ts, "e": neu_e, "s": "an", "z": m_z, "g": m_g, "w": "modus"}', '{"t": von_ts, "e": neu_e, "s": "aus", "w": "modus"}'),
 ('zurueck = m_z >= 10 and zahl(w.zustand(r.ziel), 0) == m_g', 'zurueck = m_z >= 10'),
 ('zurueck = m_z >= 10 and zahl(w.zustand(r.ziel), 0) == m_g', 'zurueck = zahl(w.zustand(r.ziel), 0) == m_g'),
 ('yield Aufruf("input_number.set_value", r.ziel, {"value": m_z})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": int(m_z)})'),
 ('else {"t": m_t, "e": m_e, "s": "fertig"}', 'else {"t": m_t, "s": "fertig"}'),
 ('t["beendet"] + (t["zurueck"].format(z=int(m_z)) if zurueck else "")', 't["beendet"] + t["zurueck"].format(z=int(m_z))'),
 ('elif (halten == "on" and (stufe != AKTIV or m_t not in [f[0] for f in fenster]) and jetzt < m_e - 60',
  'elif (halten == "on" and stufe != AKTIV and jetzt < m_e - 60'),
 ('elif (halten == "on" and (stufe != AKTIV or m_t not in [f[0] for f in fenster]) and jetzt < m_e - 60',
  'elif (halten == "on" and (stufe != AKTIV or m_t not in [f[0] for f in fenster]) and jetzt < m_e'),
 ('                  and ganz(bis_attr, 0) == m_e):', '                  ):'),
 ('yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": jetzt})', 'yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": jetzt + 1})'),
 ('grund = t["stufe"].format(stufe=helferwert(stufe, self.e.sprache)) if stufe != AKTIV else t["geaendert"]', 'grund = t["geaendert"]'),
 # 1.x 1.75.0 (B-208): Akku-Modus und Stufe im englischen Text englisch
 ('grund = t["stufe"].format(stufe=helferwert(stufe, self.e.sprache))', 'grund = t["stufe"].format(stufe=stufe)'),
 ('t["gruende"]["modus"].format(\n                    modus=helferwert(modus, self.e.sprache))', 't["gruende"]["modus"].format(modus=modus)'),
 ('t["gruende"].get(grund, "").format(modus=helferwert(modus, self.e.sprache))', 't["gruende"].get(grund, "").format(modus=modus)'),
 ('elif halten == "on" and m_e + 600 <= jetzt < m_e + 660 and zahl(bis_attr, 0) <= jetzt:', 'elif halten == "on" and m_e + 600 <= jetzt and zahl(bis_attr, 0) <= jetzt:'),
 ('elif halten == "on" and m_e + 600 <= jetzt < m_e + 660 and zahl(bis_attr, 0) <= jetzt:', 'elif halten == "on" and m_e + 540 <= jetzt < m_e + 600 and zahl(bis_attr, 0) <= jetzt:'),
 ('            return\n\n        # ---------- 2)', '\n        # ---------- 2)'),
 # 2) neues Zeitfenster
 ('if not (stufe in (BEOBACHTEN, AKTIV) and von_ts > 0', 'if not (stufe in (BEOBACHTEN, AKTIV, AUS) and von_ts > 0'),
 ('and (von_ts > m_t or (von_ts == m_t and m_s == "beob" and stufe == AKTIV))', 'and (von_ts > m_t)'),
 ('and (von_ts > m_t or (von_ts == m_t and m_s == "beob" and stufe == AKTIV))', 'and (von_ts >= m_t)'),
 ('and ist_zahl(w.zustand(r.reserve)) and ist_zahl(w.zustand(r.soc))', 'and ist_zahl(w.zustand(r.soc))'),
 ('and ist_zahl(w.zustand(r.reserve)) and ist_zahl(w.zustand(r.soc))', 'and ist_zahl(w.zustand(r.reserve))'),
 ('and w.zustand(r.modus) not in ("unavailable", "unknown")', ''),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and w.zustand(r.sperre) != "on")'),
 # 1.x 1.79.0 (B-236): wartet auf die Entladesperre von Laden & Halten
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5)'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and (zahl(w.zustand(r.vorher), 0) < 5 or w.zustand(r.sperre) != "on"))'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) == "off")'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) not in ("on", "unavailable"))'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) not in ("on", "unknown"))'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.halten) != "on")'),
 ('and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand(r.sperre) != "on")', 'and ((halten == "off" and zahl(w.zustand(r.vorher), 0) < 5 and w.zustand("input_boolean.akku_halten_sperre_eingriff") != "on")'),
 ('                and w.zustand(r.modus) not in ("unavailable", "unknown")\n', '                and w.zustand(r.modus) not in ("unavailable", "unknown") and w.zustand(r.sperre) != "on"\n'),
 ('        if not bereit:\n            return\n', '        if not bereit or w.zustand(r.sperre) == "on":\n            return\n'),
 ('        if not (w.zustand(r.stufe) != AUS or', '        if w.zustand(r.sperre) == "on" or not (w.zustand(r.stufe) != AUS or'),
 ('or (halten == "on" and zahl(bis_attr, 0) > jetzt + 300))):', 'or (halten == "on"))):'),
 ('wahl = next(f for f in fenster if f[0] == von_ts)', 'wahl = [f for f in fenster if f[0] == von_ts][-1]'),
 ('nur_halten = wahl[2] < 10', 'nur_halten = wahl[2] == 0'),
 ('ziel = ganz(soc, 0) if nur_halten else min([wahl[2], 100])', 'ziel = runden(soc, 0) if nur_halten else min([wahl[2], 100])'),
 ('ziel = ganz(soc, 0) if nur_halten else min([wahl[2], 100])', 'ziel = ganz(soc, 0) if nur_halten else wahl[2]'),
 # Vollladen
 ('last = 0 if UNBEKANNT.search(w.zustand(r.voll_zuletzt)) else', 'last = 0 if False else'),
 ('tage = zahl(w.zustand(r.voll_tage), 14)', 'tage = zahl(w.zustand(r.voll_tage), 7)'),
 ('skip = zahl(w.attribut(r.voll_aussetzen, "timestamp"), 0)', 'skip = 0'),
 ('for d in (0, 1):\n            c = ', 'for d in (0,):\n            c = '),
 ('if jetzt <= c < bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):', 'if jetzt <= c <= bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):'),
 ('if jetzt <= c < bis_ts and c - bezug >= tage * 86400 - 1800 and skip <= c and not gesperrt_zur(c, v, last, n):', 'if jetzt <= c < bis_ts and skip <= c and not gesperrt_zur(c, v, last, n):'),
 ('return x and last > 0 and w.zustand(r.voll_stufe) == AKTIV', 'return x and w.zustand(r.voll_stufe) == AKTIV'),
 # 1.x 1.70.1: ab dem Start der letzten Ladung des Wächters, 30 min Spielraum
 ('m = w.zustand(r.voll_merker) if r.voll_merker else "unknown"\n', 'm = "unknown"\n'),
 ('v = zahl((json.loads(m) if WERTE_MUSTER.match(m) else {}).get("t", 0), 0)', 'v = 0'),
 ('v = zahl((json.loads(m) if WERTE_MUSTER.match(m) else {}).get("t", 0), 0)', 'v = zahl((json.loads(m) if m.startswith("{") and m.endswith("}") else {}).get("t", 0), 0)'),
 ('v = zahl((json.loads(m) if WERTE_MUSTER.match(m) else {}).get("t", 0), 0)', 'v = zahl((json.loads(m) if m.startswith("{") else {}).get("t", 0), 0)'),
 ('bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last', 'bezug = last'),
 ('bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last', 'bezug = v if v > 0 else last'),
 ('bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last', 'bezug = v if v > 0 and v <= last <= v + 46800 else last'),
 ('bezug = v if v > 0 and v - 60 <= last <= v + 46800 else last', 'bezug = v if v > 0 and v - 60 <= last <= v + 36000 else last'),
 ('c - bezug >= tage * 86400 - 1800', 'c - bezug >= tage * 86400'),
 ('c - bezug >= tage * 86400 - 1800', 'c - bezug >= tage * 86400 - 3600'),
 ('return x and last > 0 and w.zustand(r.voll_stufe) == AKTIV', 'return x and last > 0 and w.zustand(r.voll_stufe) != AUS'),
 # Grund und Texte
 ('grund = ("halten" if halten == "on" else "modus" if modus != AUTOMATIK else "voll" if voll',
  'grund = ("modus" if modus != AUTOMATIK else "halten" if halten == "on" else "voll" if voll'),
 ('else "leer" if nur_halten and soc < 10 else "kurz" if bis_ts - jetzt < 900 else "")', 'else "leer" if soc < 10 else "kurz" if bis_ts - jetzt < 900 else "")'),
 ('else "leer" if nur_halten and soc < 10 else "kurz" if bis_ts - jetzt < 900 else "")', 'else "leer" if nur_halten and soc < 10 else "kurz" if bis_ts - jetzt < 600 else "")'),
 ('elif soc >= ziel - 0.5:', 'elif soc >= ziel:'),
 ('vorhaben += t["bis"].format(bis=zeit_text(w, bis_ts, "%H:%M"), soc=runden(soc))', 'vorhaben += t["bis"].format(bis=zeit_text(w, bis_ts, "%H:%M"), soc=ganz(soc))'),
 ('{"value": _json({"t": von_ts, "e": bis_ts, "s": "beob", "w": grund})})', '{"value": _json({"t": von_ts, "e": bis_ts, "s": "beob"})})'),
 ('yield Logbuch(t["log"], t["wuerde"].format(grund=grund_txt) if grund', 'yield Logbuch(t["log"], t["aussetzen"].format(grund=grund_txt) if grund'),
 ('{"value": _json({"t": von_ts, "e": bis_ts, "s": "aus", "w": grund})})', '{"value": _json({"t": von_ts, "e": bis_ts, "s": "aus", "w": grund_txt})})'),
 ('{"t": von_ts, "e": bis_ts, "s": "an", "z": zahl(w.zustand(r.ziel), 80), "g": ziel})})', '{"t": von_ts, "e": bis_ts, "s": "an", "z": zahl(w.zustand(r.ziel), 80.0), "g": ziel})})'),
 ('{"t": von_ts, "e": bis_ts, "s": "an", "z": zahl(w.zustand(r.ziel), 80), "g": ziel})})', '{"t": von_ts, "e": bis_ts, "s": "an", "g": ziel, "z": zahl(w.zustand(r.ziel), 80)})})'),
 ('yield Aufruf("input_number.set_value", r.ziel, {"value": ziel})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": float(ziel)})'),
 ('yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": bis_ts})', 'yield Aufruf("input_datetime.set_datetime", r.bis, {"timestamp": bis_ts - 60})'),
 ('return json.dumps(d, ensure_ascii=False, separators=(",", ":"))', 'return json.dumps(d, ensure_ascii=False)'),
 ('"modus": "Akku-Modus ist „{modus}“",', '"modus": "Akku-Modus ist {modus}",'),
 ('"laedt": "lädt bis {ziel} % und hält",', '"laedt": "lädt auf {ziel} % und hält",'),
 ('"bis": " until {bis} (state of charge {soc} %)",', '"bis": " until {bis} (SoC {soc} %)",'),
 ('"vorzeitig": "ends charge & hold early ({grund})",', '"vorzeitig": "ends charge & hold ({grund})",'),
 ('"zurueck": " · target back to {z} %",', '"zurueck": " · target back {z} %",'),
 ('"log": "Battery schedule",', '"log": "Akku Zeitplan",'),
 ('"kurz": "weniger als 15 Minuten übrig"},', '"kurz": "weniger als 15 min übrig"},'),
 ('"nicht_beendet": "Warning: charge & hold did not end in time – is the automation running?",',
  '"nicht_beendet": "Warning: charge & hold did not end – is the automation running?",'),
 # 1.x 1.71.1 (B-156): Sperre „Neuer Versuch“ zur Prüfzeit
 ('skip <= c and not gesperrt_zur(c, v, last, n):', 'skip <= c:'),
 ('skip <= c and not gesperrt_zur(c, v, last, n):', 'skip <= c and not gesperrt_zur(jetzt, v, last, n):'),
 ('skip <= c and not gesperrt_zur(c, v, last, n):', 'skip <= c and not gesperrt_zur(c, v, last, 3):'),
 ('neuer_versuch(werte, self.e.neuer_versuch)', '3'),
 ('neuer_versuch(werte, self.e.neuer_versuch)', 'neuer_versuch({}, 3)'),
 ('neuer_versuch(werte, self.e.neuer_versuch)', 'neuer_versuch(werte, 3)'),  # 1.x 70ed7af: ohne n gilt die Eingabe bzw. die Einstellung des Wächters
]

# Gleichwertig: Ohne lesbaren Schalter verlangt jeder Zweig ohnehin „on“ oder „off“; „Aus“ erreicht Zweig 2 nie (die
# Bedingung lässt „Aus“ nur mit Merker „an“ durch, und der nimmt Zweig 1); 80 und 80.0 sind für input_number dasselbe.
GLEICHWERTIG = {
    ('bereit = (stufe in (AUS, BEOBACHTEN, AKTIV) and halten in ("on", "off")', 'bereit = (stufe in (AUS, BEOBACHTEN, AKTIV)'),
    ('if not (stufe in (BEOBACHTEN, AKTIV) and von_ts > 0', 'if not (stufe in (BEOBACHTEN, AKTIV, AUS) and von_ts > 0'),
    ('yield Aufruf("input_number.set_value", r.ziel, {"value": m_z})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": int(m_z)})'),
    ('yield Aufruf("input_number.set_value", r.ziel, {"value": ziel})', 'yield Aufruf("input_number.set_value", r.ziel, {"value": float(ziel)})'),
}

# Die gemeinsamen Helfer im Wächter-Kern (B-156), geprüft mit den Szenarien des Zeitplans
M_HELFER = [
 ('and c - versuch_ts < zahl(tage, 3) * 86400', 'and c - versuch_ts <= zahl(tage, 3) * 86400'),
 ('and c - versuch_ts < zahl(tage, 3) * 86400', 'and c - versuch_ts < 3 * 86400'),
 ('return versuch_ts > 0 and last_ts < versuch_ts - 60 and', 'return versuch_ts > 0 and last_ts > versuch_ts - 60 and'),
 ('return versuch_ts > 0 and last_ts < versuch_ts - 60 and', 'return versuch_ts > 0 and last_ts < versuch_ts + 46800 and'),
 ('else None, 1, 14, sonst)', 'else None, 0, 14, sonst)'),
 ('else None, 1, 14, sonst)', 'else None, 1, 20, sonst)'),
 ('return _grenze(werte.get("n") if isinstance(werte, dict) else None, 1, 14, sonst)', 'return sonst'),
]

if __name__ == "__main__":
    ok = probe("zeitplan_kern.py", "zeitplan_s1.py", M, GLEICHWERTIG)
    ok = probe("vollladen_kern.py", "zeitplan_s1.py", M_HELFER) and ok
    sys.exit(0 if ok else 1)
