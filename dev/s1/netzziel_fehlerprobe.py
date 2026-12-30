"""Fehlerprobe für S-1 „Netzziel“ (Baustein 3).

  python3 dev/s1/netzziel_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/netzziel_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('return [AufTakt("takt", 1)]', 'return [AufTakt("takt", 2)]'),
 ('MODUS, MAX = "single", 1', 'MODUS, MAX = "queued", 10'),
 # Bedingungen
 ('if not (w.zustand(r.optimierung) in ("auto", "manual") and', 'if not (w.zustand(r.optimierung) in ("auto", "manual", "unavailable") and'),
 ('and w.zustand(r.stufe_k) in STUFEN and w.zustand(r.stufe_f) in STUFEN):', 'and w.zustand(r.stufe_f) in STUFEN):'),
 ('            return None\n        m = m if isinstance(m, dict) else {}', '            m = {}\n        m = m if isinstance(m, dict) else {}'),
 ('or w.zustand(r.stufe_f) != AUS or len(m) < 7', 'or w.zustand(r.stufe_f) != AUS or len(m) < 6'),
 ('                or ganz(m.get("w", 0), 0) != 0 or ganz(m.get("p", 0), 0) != 0', '                or ganz(m.get("p", 0), 0) != 0'),
 ('or ganz(m.get("p", 0), 0) != 0 or ganz(m.get("k", 0), 0) != 0', 'or ganz(m.get("k", 0), 0) != 0'),
 ('or ganz(m.get("k", 0), 0) != 0\n', '\n'),
 ('                or ganz(m.get("r", 0), 0) != 0):', '                ):'),
 # Ladestand frisch
 ('(w.jetzt() - gemeldet).total_seconds() < 3600', '(w.jetzt() - gemeldet).total_seconds() <= 3600'),
 ('gemeldet = w.gemeldet(r.soc)', 'gemeldet = w.geaendert(r.soc)'),
 ('if ist_zahl(s) and gemeldet is not None and', 'if gemeldet is not None and'),
 # Mindest-Vorhersage
 ('f_prog_min: float = min(max(float(v), 0), 200)', 'f_prog_min: float = max(float(v), 0)'),
 ('(isinstance(v, (int, float)) and not isinstance(v, bool))', '(isinstance(v, (int, float)))'),
 ('(isinstance(v, str) and ist_zahl(v))', '(isinstance(v, str))'),
 ('            f_prog_min = self.e.prognose_min', '            f_prog_min = 25'),
 # Vorhersage: nur der Beginn (B-248)
 ('or (m_p == 1 and m_k == 0 and s_f == AKTIV))', ')'),
 ('or (m_p == 1 and m_k == 0 and s_f == AKTIV))', 'or (m_p == 1 and s_f == AKTIV))'),
 # Merker lesen
 ('m_s = _nativ(merker.get("s", ""))', 'm_s = merker.get("s", "")'),
 ('m_w = ganz(merker.get("w", 0), 0)', 'm_w = ganz(merker.get("w", 1), 0)'),
 ('m_f = ganz(merker.get("f", 0), 0)', 'm_f = 0'),
 ('m_b = ganz(merker.get("b", 0), 0)', 'm_b = 0'),
 ('m_r = ganz(merker.get("r", 0), 0)', 'm_r = 0'),
 ('m_k = ganz(merker.get("k", 0), 0)', 'm_k = 0'),
 ('wert = zahl(w.zustand(r.einspeisung), None)', 'wert = zahl(w.zustand(r.einspeisung), 0)'),
 # Sperren
 ('sperre = ((soc is None and not kurz) or w.zustand(r.halten) == "on" or', 'sperre = ((soc is None and not kurz) or'),
 ('or w.zustand(r.modus) != AUTOMATIK\n', '\n'),
 ('or (steuer != "auto" and not (m_w != 0 and steuer in ("unavailable", "unknown"))))',
  'or (steuer != "auto" and not (steuer in ("unavailable", "unknown"))))'),
 ('or (steuer != "auto" and not (m_w != 0 and steuer in ("unavailable", "unknown"))))', ')'),
 # Spitzen kappen
 ('stufen = wk.get("k", K_STUFEN)', 'stufen = wk.get("k", [[24, 500], [15, 1200], [10, 1800]])'),
 ('ganz(wk.get("ka", 0), 0) == 1', 'ganz(wk.get("ka", 0), 0) != 0'),
 ('and w.jetzt().month in wk.get("m", K_MONATE)', ''),
 ('K_MONATE = [1, 2, 3, 10, 11, 12]', 'K_MONATE = [1, 2, 3, 10, 11]'),
 ('            if soc < s[0]:\n', '            if soc <= s[0]:\n'),
 ('if soc < s[0] + 4:', 'if soc < s[0] + 5:'),
 ('return max(lo, min(m_k, hi))', 'return max(lo, hi)'),
 ('return max(lo, min(m_k, hi))', 'return max(lo, min(m_k, lo))'),
 ('k_w = 0 if k_neu == 0 else', 'k_w = 0 if k_neu <= 1 else'),
 # Einspeisen
 ("f_von = f\"{wf.get('a', '20:00')}:00\"", "f_von = f\"{wf.get('a', '19:00')}:00\""),
 ("f_bis = f\"{wf.get('e', '23:00')}:00\"", "f_bis = f\"{wf.get('e', '22:00')}:00\""),
 ('f_ziel = max(ganz(wf.get("s", 45), 45), 10)', 'f_ziel = max(ganz(wf.get("s", 40), 45), 10)'),
 ('f_ziel = max(ganz(wf.get("s", 45), 45), 10)', 'f_ziel = ganz(wf.get("s", 45), 45)'),
 ('for d in (0, 1):\n            a = _heute_um', 'for d in (0,):\n            a = _heute_um'),
 ('b = _heute_um(j, f_bis) - timedelta(days=(d if f_bis > f_von else d - 1))', 'b = _heute_um(j, f_bis) - timedelta(days=d)'),
 ('if a <= j < b and a.month in', 'if a < j < b and a.month in'),
 ('if a <= j < b and a.month in', 'if a <= j <= b and a.month in'),
 ('and a.month in wf.get("m", F_MONATE):', ':'),
 ('F_MONATE = [5, 6, 7, 8]', 'F_MONATE = [5, 6, 7, 8, 12]'),
 ('sonne = (not r.prognose or zahl(w.zustand(r.prognose), 0) >= zahl(f_prog_min, 0) or m_w > 0\n',
  'sonne = (zahl(w.zustand(r.prognose), 0) >= zahl(f_prog_min, 0) or m_w > 0\n'),
 ('>= zahl(f_prog_min, 0) or m_w > 0\n', '> zahl(f_prog_min, 0) or m_w > 0\n'),
 ('>= zahl(f_prog_min, 0) or m_w > 0\n', '>= zahl(f_prog_min, 0)\n'),
 ('else ganz(wf.get("p", 1500), 0)) if s_f', 'else ganz(wf.get("p", 1000), 0)) if s_f'),
 ('and fenster[0] > 0 and fenster[0] != m_f\n', 'and fenster[0] > 0\n'),
 ('(soc > f_ziel if soc is not None', '(soc >= f_ziel if soc is not None'),
 ('m_p == 1)) and sonne else 0)', 'm_p == 1)) else 0)'),
 ('and (soc > f_ziel if soc is not None else kurz and (m_w > 0 or m_p == 1)) and sonne else 0)', 'and (soc is None or soc > f_ziel) and sonne else 0)'),
 # Ergebnis
 ('wer = "f" if s_f == AKTIV and f_w > 0 else "k" if s_k == AKTIV and k_w < 0 else ""',
  'wer = "k" if s_k == AKTIV and k_w < 0 else "f" if s_f == AKTIV and f_w > 0 else ""'),
 ('else "k" if s_k == AKTIV and k_w < 0 else ""', 'else "k" if s_k == AKTIV and k_w <= 0 else ""'),
 ('soll = 0 if sperre or wer == "" else f_w if wer == "f" else k_w', 'soll = 0 if wer == "" else f_w if wer == "f" else k_w'),
 ('neu_f = fenster[0] if m_w > 0 and fenster[0] > 0 and soc is not None and soc <= f_ziel else m_f',
  'neu_f = fenster[0] if m_w > 0 and fenster[0] > 0 and soc is not None and soc < f_ziel else m_f'),
 ('neu_f = fenster[0] if m_w > 0 and fenster[0] > 0 and soc is not None and soc <= f_ziel else m_f',
  'neu_f = fenster[0] if fenster[0] > 0 and soc is not None and soc <= f_ziel else m_f'),
 # Von Hand
 ('anders = (m_w != 0 and m_s == "ok"\n', 'anders = (m_w != 0\n'),
 ('and (sco == "auto" or (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) > 15)))',
  'and (sco == "auto" or (wert is not None and 0 <= wert and abs(wert - m_w) > 15)))'),
 ('and (sco == "auto" or (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) > 15)))',
  'and (sco == "auto" or (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) >= 15)))'),
 ('and (sco == "auto" or (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) > 15)))',
  'and (wert is not None and 0 <= wert <= 200 and abs(wert - m_w) > 15))'),
 ('hand = anders and m_r > 0 and jetzt - m_r >= 170', 'hand = anders and jetzt - m_r >= 170'),
 ('hand = anders and m_r > 0 and jetzt - m_r >= 170', 'hand = anders and m_r > 0 and jetzt - m_r >= 240'),
 ('neu_p = 1 if hand else m_p if wer != "" else 0', 'neu_p = 1 if hand else m_p'),
 ('neu_p = 1 if hand else m_p if wer != "" else 0', 'neu_p = 1 if hand else 0'),
 # Tat
 ('        elif anders:\n            tat = ""\n', ''),
 ('elif m_w != 0 and (soll == 0 or m_s == "weg"):', 'elif m_w != 0 and soll == 0:'),
 ('elif soll != 0 and neu_p == 0 and (soll != m_w or m_s != "ok") and (m_w != 0 or sco == "auto"):',
  'elif soll != 0 and (soll != m_w or m_s != "ok") and (m_w != 0 or sco == "auto"):'),
 ('elif soll != 0 and neu_p == 0 and (soll != m_w or m_s != "ok") and (m_w != 0 or sco == "auto"):',
  'elif soll != 0 and neu_p == 0 and (soll != m_w) and (m_w != 0 or sco == "auto"):'),
 ('elif soll != 0 and neu_p == 0 and (soll != m_w or m_s != "ok") and (m_w != 0 or sco == "auto"):',
  'elif soll != 0 and neu_p == 0 and (soll != m_w or m_s != "ok"):'),
 ('and f_w > 0 and not sperre and not kurz and m_b != fenster[0]', 'and f_w > 0 and not sperre and not kurz'),
 ('and f_w > 0 and not sperre and not kurz and m_b != fenster[0]', 'and f_w > 0 and not kurz and m_b != fenster[0]'),
 ('log_k = s_k == BEOBACHTEN and k_neu > m_k and not sperre', 'log_k = s_k == BEOBACHTEN and k_neu >= m_k and k_neu > 0 and not sperre'),
 ('log_k = s_k == BEOBACHTEN and k_neu > m_k and not sperre', 'log_k = s_k == BEOBACHTEN and k_neu > m_k'),
 # Merker
 ('neu = {"w": 0 if hand else soll if tat == "setzen" else m_w,', 'neu = {"w": soll if tat == "setzen" else m_w,'),
 ('"s": "" if hand else "neu" if tat == "setzen"', '"s": "neu" if tat == "setzen"'),
 ('"p": neu_p, "k": k_neu, "f": neu_f, "b": fenster[0] if log_f else m_b,', '"p": neu_p, "k": k_neu, "f": neu_f, "b": m_b,'),
 ('"r": (m_r if m_r > 0 else jetzt) if tat == "weg" or (anders and not hand) else r_fremd}',
  '"r": jetzt if tat == "weg" or (anders and not hand) else r_fremd}'),
 ('"r": (m_r if m_r > 0 else jetzt) if tat == "weg" or (anders and not hand) else r_fremd}',
  '"r": (m_r if m_r > 0 else jetzt) if tat == "weg" or anders else r_fremd}'),
 ('"r": (m_r if m_r > 0 else jetzt) if tat == "weg" or (anders and not hand) else r_fremd}',
  '"r": (m_r if m_r > 0 else jetzt) if anders and not hand else r_fremd}'),
 ('if neu != merker:', 'if True:'),
 ('name_m, ent_m = (t["log_f"], r.stufe_f) if m_w > 0 else', 'name_m, ent_m = (t["log_f"], r.stufe_f) if m_w != 0 else'),
 # Setzen
 ('            if sco == "auto":\n                yield Aufruf("select.select_option", r.optimierung, {"option": "manual"}',
  '            if True:\n                yield Aufruf("select.select_option", r.optimierung, {"option": "manual"}'),
 ('{"option": "manual"}, weiter=True)', '{"option": "manual"})'),
 ('yield Warte(lambda: ist_zahl(w.zustand(r.einspeisung)), 90)', 'yield Warte(lambda: ist_zahl(w.zustand(r.einspeisung)), 60)'),
 ('            if not ist_zahl(w.zustand(r.einspeisung)):\n                return\n', ''),
 ('{"value": soll}, weiter=True)', '{"value": soll})'),
 ('and abs(zahl(w.zustand(r.einspeisung), 999999) - soll) <= 15, 60)', 'and abs(zahl(w.zustand(r.einspeisung), 999999) - soll) < 15, 60)'),
 ('and abs(zahl(w.zustand(r.einspeisung), 999999) - soll) <= 15, 60)', 'and abs(zahl(w.zustand(r.einspeisung), 999999) - soll) <= 15, 30)'),
 ('yield Warte(lambda: w.zustand(r.optimierung) == "manual"\n', 'yield Warte(lambda: True\n'),
 # ab 1.44.7 (B-082): gesetzt nur, wenn der Wert passt oder sich bewegt hat und nicht harmlos ist
 ('if not (ws * soll > 0 and', 'if not (ws * soll >= 0 and'),
 ('if not (ws * soll > 0 and (abs(ws - soll) <= 15', 'if not (ws * soll > 0 and (abs(ws - soll) < 15'),
 ('or not (0 <= ws <= 200 or', 'or not (0 <= ws <= 199 or'),
 ('or not (0 <= ws <= 200 or', 'or not (0 <= ws <= 210 or'),
 ('or not (0 <= ws <= 200 or', 'or not (-200 <= ws <= 200 or'),
 ('or not (0 <= ws <= 200 or (vorher is not None and abs(ws - vorher) <= 15))', 'or not ((vorher is not None and abs(ws - vorher) <= 15))'),
 ('or not (0 <= ws <= 200 or (vorher is not None and abs(ws - vorher) <= 15))', 'or not (0 <= ws <= 200)'),
 ('(vorher is not None and abs(ws - vorher) <= 15)', '(vorher is not None and abs(ws - vorher) < 15)'),
 ('(vorher is not None and abs(ws - vorher) <= 15)', '(vorher is not None and abs(ws - vorher) <= 16)'),
 ('(vorher is not None and abs(ws - vorher) <= 15)', '(abs(ws - vorher) <= 15)'),
 ('vorher = zahl(w.zustand(r.einspeisung))', 'vorher = None'),
 ('yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "s": "ok"})})',
  'yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "s": "ok", "r": 0})})'),
 ('            if wer == "f":\n                yield Logbuch(t["log_f"], f_txt, r.stufe_f)',
  '            if soll > 0:\n                yield Logbuch(t["log_f"], f_txt, r.stufe_f)'),
 # Zurück auf „auto“
 ('if sco == "manual" and wert is not None:', 'if sco == "manual":'),
 ('if sco == "manual" and wert is not None:', 'if wert is not None:'),
 ('{"value": 20}, weiter=True)', '{"value": 20})'),
 ('yield Warte(lambda: abs(zahl(w.zustand(r.einspeisung), 999999) - 20) <= 15, 30)',
  'yield Warte(lambda: abs(zahl(w.zustand(r.einspeisung), 999999) - 20) <= 15, 10)'),
 ('{"option": "auto"}, weiter=True)', '{"option": "auto"})'),
 ('ok = yield Warte(lambda: w.zustand(r.optimierung) == "auto", 60)', 'ok = yield Warte(lambda: w.zustand(r.optimierung) == "auto", 30)'),
 ('ok = yield Warte(lambda: w.zustand(r.optimierung) == "auto", 60)', 'ok = True\n            yield Warte(lambda: w.zustand(r.optimierung) == "auto", 60)'),
 ('{"value": _json({**neu, "w": 0, "s": "", "r": 0})})', '{"value": _json({**neu, "w": 0, "s": ""})})'),
 ('elif m_r > 1 and jetzt - m_r >= 600:', 'elif m_r > 0 and jetzt - m_r >= 600:'),
 ('elif m_r > 1 and jetzt - m_r >= 600:', 'elif m_r > 1 and jetzt - m_r >= 540:'),
 ('yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "r": 1})})', 'pass'),
 # 1.x 1.79.0: kurze Ausfälle (B-238), Helfer gleich sichern (B-251)
 ('and not sperre and not kurz and m_b', 'and not sperre and m_b'),
 ('kurz = kurz_weg(w, r.soc)', 'kurz = False'),
 ('kurz = kurz_weg(w, r.soc)', 'kurz = soc is None'),
 ('min([m_k, len(stufen)]) if k_an and kurz else', 'm_k if k_an and kurz else'),
 ('min([m_k, len(stufen)]) if k_an and kurz else', 'min([m_k, len(stufen)]) if kurz else'),
 ('else m_w if kurz and m_w < 0 else 0 - ganz', 'else 0 - ganz'),
 ('else m_w if kurz and m_w < 0 else 0 - ganz', 'else m_w if m_w < 0 else 0 - ganz'),
 ('else m_w if kurz and m_w < 0 else 0 - ganz', 'else m_w if kurz else 0 - ganz'),
 ('(m_w if kurz and m_w > 0 else ganz', '(m_w if m_w > 0 else ganz'),
 ('(m_w if kurz and m_w > 0 else ganz', '(m_w if kurz else ganz'),
 ('((m_w if kurz and m_w > 0 else ganz(wf.get("p", 1500), 0)) if', '((ganz(wf.get("p", 1500), 0)) if'),
 ('else kurz and (m_w > 0 or m_p == 1))', 'else kurz and m_w > 0)'),
 ('else kurz and (m_w > 0 or m_p == 1))', 'else kurz and m_p == 1)'),
 ('else kurz and (m_w > 0 or m_p == 1))', 'else kurz)'),
 ('else kurz and (m_w > 0 or m_p == 1))', 'else m_w > 0 or m_p == 1)'),
 ('        if kurz and soll != m_w:\n            soll = 0\n', ''),
 ('if kurz and soll != m_w:', 'if soll != m_w:'),
 ('elif kurz and sco != "manual":', 'elif False:'),
 ('elif kurz and sco != "manual":', 'elif kurz:'),
 ('                yield SICHERN\n', '                pass\n'),
 ('if (tat == "setzen" and m_w == 0) or tat == "hand" or', 'if tat == "setzen" or tat == "hand" or'),
 ('if (tat == "setzen" and m_w == 0) or tat == "hand" or', 'if (tat == "setzen" and m_w == 0) or'),
 ('or (tat == "weg" and m_s != "weg"):', 'or tat == "weg":'),
 ('or (tat == "weg" and m_s != "weg"):', ':'),
 ('if (tat == "setzen" and m_w == 0) or', 'if'),
 # 1.x 1.79.5: fremder Zielwert (B-265)
 ('if tat == "weg" or (anders and not hand) else r_fremd}', 'if tat == "weg" or (anders and not hand) else 0}'),
 ('fremd = m_w == 0 and neu_p == 0 and sco', 'fremd = neu_p == 0 and sco'),
 ('fremd = m_w == 0 and neu_p == 0 and sco', 'fremd = m_w == 0 and sco'),
 ('and sco == "manual" and AKTIV in (s_f, s_k)', 'and AKTIV in (s_f, s_k)'),
 ('and sco == "manual" and AKTIV in (s_f, s_k)', 'and sco == "manual"'),
 ('and sco == "manual" and AKTIV in (s_f, s_k)', 'and sco == "manual" and s_f == AKTIV'),
 ('and sco == "manual" and AKTIV in (s_f, s_k)', 'and sco == "manual" and s_k == AKTIV'),
 ('melden = fremd and soll != 0 and m_r > 1 and', 'melden = soll != 0 and m_r > 1 and'),
 ('melden = fremd and soll != 0 and m_r > 1 and', 'melden = fremd and m_r > 1 and'),
 ('melden = fremd and soll != 0 and m_r > 1 and', 'melden = fremd and soll != 0 and m_r > 0 and'),
 ('melden = fremd and soll != 0 and m_r > 1 and jetzt - m_r >= 600', 'melden = fremd and soll != 0 and m_r > 1 and jetzt - m_r > 600'),
 ('melden = fremd and soll != 0 and m_r > 1 and jetzt - m_r >= 600', 'melden = fremd and soll != 0 and m_r > 1 and jetzt - m_r >= 540'),
 ('elif melden or m_r == 1:', 'elif melden:'),
 ('elif melden or m_r == 1:', 'elif m_r == 1:'),
 ('r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0', 'r_fremd = jetzt if soll != 0 or (kurz and m_r > 0) else 0'),
 ('r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0', 'r_fremd = (m_r if m_r > 0 else jetzt)'),
 ('r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0', 'r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 else 0'),
 ('r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0', 'r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or kurz else 0'),
 ('r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or (kurz and m_r > 0) else 0', 'r_fremd = (m_r if m_r > 0 else jetzt) if soll != 0 or m_r > 0 else 0'),
 ('W)" if wert is not None else "")', 'W)")'),
 ('r.stufe_f if wer == "f" else r.stufe_k)\n            yield Meldung', 'r.stufe_f)\n            yield Meldung'),
]

# Änderungen ohne sichtbaren Unterschied (Begründung je Zeile)
GLEICHWERTIG = {
    # Die Ziel-Einspeisung ist bei „auto“ nie lesbar (wie am echten Wechselrichter): lesbar heißt „manual“
    ('yield Warte(lambda: w.zustand(r.optimierung) == "manual"\n', 'yield Warte(lambda: True\n'),
    ('if sco == "manual" and wert is not None:', 'if wert is not None:'),
    # beim Setzen ist r im neuen Merker immer 0 (r gibt es nur bei „weg“ oder „anders“)
    ('yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "s": "ok"})})',
     'yield Aufruf("input_text.set_value", r.merker, {"value": _json({**neu, "s": "ok", "r": 0})})'),
    # vorher ist nie None: direkt davor bricht der Lauf ab, wenn die Ziel-Einspeisung keine Zahl ist
    ('(vorher is not None and abs(ws - vorher) <= 15)', '(abs(ws - vorher) <= 15)'),
    # beim Setzen ist soll > 0 genau dann, wenn Einspeisen gewählt ist (Lastspitzen setzt nur Werte unter 0)
    ('            if wer == "f":\n                yield Logbuch(t["log_f"], f_txt, r.stufe_f)',
     '            if soll > 0:\n                yield Logbuch(t["log_f"], f_txt, r.stufe_f)'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("netzziel_kern.py", "netzziel_s1.py", M, GLEICHWERTIG) else 1)
