"""Fehlerprobe für S-1 „Reserve nachführen“ (Baustein 4).

  python3 dev/s1/reserve_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/reserve_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('AufZustand("einstellung", (r.stufe, r.start, r.untergrenze))', 'AufZustand("einstellung", (r.stufe, r.start))'),
 ('AufZustand("einstellung", (r.stufe, r.start, r.untergrenze))', 'AufZustand("einstellung", (r.stufe, r.untergrenze))'),
 ('AufZustand("einstellung", (r.stufe, r.start, r.untergrenze))', 'AufZustand("einstellung", (r.start, r.untergrenze))'),
 ('AufStart("start"), AufTakt("takt", 5)]', 'AufTakt("takt", 5)]'),
 ('AufStart("start"), AufTakt("takt", 5)]', 'AufStart("start"), AufTakt("takt", 10)]'),
 ('MODUS, MAX = "queued", 3', 'MODUS, MAX = "queued", 4'),
 ('MODUS, MAX = "queued", 3', 'MODUS, MAX = "single", 1'),
 # Schnappschuss
 ('abstand = _nativ(min([max([float(v), 1]), 1.5]) if', 'abstand = _nativ(min([max([float(v), 1]), 3]) if'),
 ('abstand = _nativ(min([max([float(v), 1]), 1.5]) if', 'abstand = _nativ(min([max([float(v), 0]), 1.5]) if'),
 ('if _zahlwert(v) else self.e.abstand)', 'if v is not None else self.e.abstand)'),
 ('minuten = _nativ(min([max([float(v), 0]), 60]) if', 'minuten = _nativ(min([float(v), 60]) if'),
 ('if _zahlwert(v) else self.e.bestaetigung)', 'if ist_zahl(v) else self.e.bestaetigung)'),
 ('        if not WERTE_MUSTER.match(t):\n            return {}', '        if not t.startswith("{"):\n            return {}'),
 ('margin, confirm_minutes = a.daten if a.daten is not None', 'margin, confirm_minutes = self.schnappschuss(w, a).daten if a.daten is not None'),
 # Stufe, Ladestand, Reserve
 ('aktiv = stufe == AKTIV', 'aktiv = stufe != AUS and stufe != BEOBACHTEN and stufe != "x"'),
 ('beob = stufe == BEOBACHTEN', 'beob = stufe != AKTIV'),
 ('soc_ok = _nummer(soc) and 0 <= soc <= 100', 'soc_ok = _nummer(soc) and 0 <= soc'),
 ('soc_ok = _nummer(soc) and 0 <= soc <= 100', 'soc_ok = soc is not None'),
 ('return (t.replace(".", ",").replace(",0", "") if', 'return (t.replace(".", ",") if'),
 ('else t.replace(".0", "")) + " %"', 'else t) + " %"'),
 ('fs = _unten(soc) if soc_ok else None', 'fs = _rund(soc) if soc_ok else None'),
 ('res = _nativ(_rund(x) if _nummer(x) else None)', 'res = _nativ(int(x) if _nummer(x) else None)'),
 ('res = _nativ(_rund(x) if _nummer(x) else None)', 'res = _nativ(int(x + 0.5) if _nummer(x) else None)'),
 ('rmin = _oben(zahl(w.attribut(r.reserve, "min"), 0))', 'rmin = _unten(zahl(w.attribut(r.reserve, "min"), 0))'),
 ('rmin = _oben(zahl(w.attribut(r.reserve, "min"), 0))', 'rmin = 0'),
 ('rmax = _unten(zahl(w.attribut(r.reserve, "max"), 100))', 'rmax = _oben(zahl(w.attribut(r.reserve, "max"), 100))'),
 ('rmax = _unten(zahl(w.attribut(r.reserve, "max"), 100))', 'rmax = _unten(zahl(w.attribut(r.reserve, "max"), 95))'),
 ('roben = min([rmax, min([max([_int(zahl(self.e.reserve_max, 95)), 50]), 100])])', 'roben = min([max([_int(zahl(self.e.reserve_max, 95)), 50]), 100])'),
 ('roben = min([rmax, min([max([_int(zahl(self.e.reserve_max, 95)), 50]), 100])])', 'roben = rmax'),
 ('unter = max([_oben(zahl(st(r.untergrenze), 5)), rmin, 0])', 'unter = max([_rund(zahl(st(r.untergrenze), 5)), rmin, 0])'),
 ('unter = max([_oben(zahl(st(r.untergrenze), 5)), rmin, 0])', 'unter = max([_oben(zahl(st(r.untergrenze), 5)), 0])'),
 ('start = min([max([_rund(zahl(st(r.start), 0)), unter]), roben])', 'start = max([_rund(zahl(st(r.start), 0)), unter])'),
 ('start = min([max([_rund(zahl(st(r.start), 0)), unter]), roben])', 'start = min([_rund(zahl(st(r.start), 0)), roben])'),
 ('confirm_s = _int(zahl(confirm_minutes, 10) * 60)', 'confirm_s = _int(zahl(confirm_minutes, 10) * 30)'),
 ('confirm_s = _int(zahl(confirm_minutes, 10) * 60)', 'confirm_s = 600'),
 # Pausen, Notstrom
 ('halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 5', 'halten = st(r.halten) == "on"'),
 ('halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 5', 'halten = zahl(st(r.halten_vorher), 0) >= 5'),
 ('halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 5', 'halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) > 5'),
 ('halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 5', 'halten = st(r.halten) == "on" or zahl(st(r.halten_vorher), 0) >= 4'),
 ('bremse = st(r.bremse_merker).startswith("{")', 'bremse = False'),
 ('pause = halten or bremse or st(r.kalib) == "on" or modus in PAUSE_MODI', 'pause = halten or bremse or modus in PAUSE_MODI'),
 ('PAUSE_MODI = ("Laden aus Netz", "Entladen")', 'PAUSE_MODI = ("Laden aus Netz",)'),
 ('PAUSE_MODI = ("Laden aus Netz", "Entladen")', 'PAUSE_MODI = ("Entladen",)'),
 ('notstrom = (len([e for e in r.backup if st(e) == "on"]) > 0', 'notstrom = (False'),
 ('or len([e for e in r.netzstatus if st(e) in NETZ_AUS]) > 0)', 'or False)'),
 # Merker
 ('merker = _nativ(json.loads(m_text, parse_constant=_kein_json) if m_text.startswith("{") else {})',
  'merker = _nativ(json.loads(m_text, parse_constant=_kein_json) if m_text.startswith("{\\"") else {})'),
 ('m_m = _nativ(merker.get("m", ""))', 'm_m = _nativ(merker.get("m", "a"))'),
 ('m_v = _nativ(merker.get("v"))', 'm_v = _nativ(merker.get("g"))'),
 ('m_g = _nativ(merker.get("g"))', 'm_g = _nativ(merker.get("v"))'),
 ('m_s = ganz(merker.get("s", 0), 0)', 'm_s = 0'),
 ('m_q = _nativ(merker.get("q", 0))', 'm_q = 0'),
 ('m_i = ganz(merker.get("i", 0), 0)', 'm_i = 0'),
 ('m_lt = ganz(merker.get("lt", 0), 0)', 'm_lt = 0'),
 ('m_ht = ganz(merker.get("ht", 0), 0)', 'm_ht = 0'),
 ('m_f = ganz(merker.get("f", 0), 0)', 'm_f = 0'),
 ('m_n = ganz(merker.get("n", 0), 0)', 'm_n = 0'),
 ('n_neu = 1 if notstrom else 0', 'n_neu = 0'),
 # Rechnen
 ('cur = _nativ(res if aktiv else (m_g if _nummer(m_g) else res))', 'cur = _nativ(res)'),
 ('cur = _nativ(res if aktiv else (m_g if _nummer(m_g) else res))', 'cur = _nativ(m_g if _nummer(m_g) else res)'),
 ('fremd = bool(aktiv and m_m == "a" and', 'fremd = bool(m_m == "a" and'),
 ('and res != _int(m_g))', 'and res != _int(m_g) + 0 and False)'),
 ('tief = bool(soc_ok and _nummer(cur) and cur > unter and', 'tief = bool(soc_ok and _nummer(cur) and cur >= unter and'),
 ('soc < cur - max([zahl(margin, 1), 1]))', 'soc < cur - 1)'),
 ('soc < cur - max([zahl(margin, 1), 1]))', 'soc <= cur - max([zahl(margin, 1), 1]))'),
 ('hoch = bool(soc_ok and _nummer(cur) and soc >= start and cur != start)', 'hoch = bool(soc_ok and _nummer(cur) and soc > start and cur != start)'),
 ('hoch = bool(soc_ok and _nummer(cur) and soc >= start and cur != start)', 'hoch = bool(soc_ok and _nummer(cur) and soc >= start and cur < start)'),
 ('auf = bool((m_i == 1 or (m_n == 1 and not notstrom)) and', 'auf = bool((m_i == 1 or m_n == 1) and'),
 ('auf = bool((m_i == 1 or (m_n == 1 and not notstrom)) and', 'auf = bool((m_i == 1) and'),
 ('auf = bool((m_i == 1 or (m_n == 1 and not notstrom)) and', 'auf = bool((m_n == 1 and not notstrom) and'),
 ('soc_ok and _nummer(cur) and soc < start and fs > cur)', 'soc_ok and _nummer(cur) and fs > cur)'),
 ('soc_ok and _nummer(cur) and soc < start and fs > cur)', 'soc_ok and _nummer(cur) and soc < start and fs >= cur)'),
 ('        if hoch:\n            n: Any = start\n        elif tief:', '        if tief:\n            n: Any = start\n        elif hoch:'),
 ('n = max([unter, fs + 1, cur - (5 if notstrom else 1)])', 'n = max([unter, fs, cur - (5 if notstrom else 1)])'),
 ('n = max([unter, fs + 1, cur - (5 if notstrom else 1)])', 'n = max([unter, fs + 1, cur - 1])'),
 ('n = max([unter, fs + 1, cur - (5 if notstrom else 1)])', 'n = max([unter, cur - (5 if notstrom else 1)])'),
 ('n = max([unter, fs + 1, cur - (5 if notstrom else 1)])', 'n = max([fs + 1, cur - (5 if notstrom else 1)])'),
 ('n = max([unter, fs + 1, cur - (5 if notstrom else 1)])', 'n = max([unter, fs + 1, cur - (4 if notstrom else 1)])'),
 ('        elif auf:\n            n = fs', '        elif auf:\n            n = fs + 1'),
 ('neu = _nativ(min([max([n, rmin]), roben]) if _nummer(n) else None)', 'neu = _nativ(min([n, roben]) if _nummer(n) else None)'),
 ('neu = _nativ(min([max([n, rmin]), roben]) if _nummer(n) else None)', 'neu = _nativ(max([n, rmin]) if _nummer(n) else None)'),
 ('lt_neu = (m_lt if m_lt > 0 else jetzt) if tief else 0', 'lt_neu = jetzt if tief else 0'),
 ('lt_neu = (m_lt if m_lt > 0 else jetzt) if tief else 0', 'lt_neu = (m_lt if m_lt > 0 else jetzt) if tief else m_lt'),
 ('ht_neu = (m_ht if m_ht > 0 else jetzt) if (hoch or auf) else 0', 'ht_neu = (m_ht if m_ht > 0 else jetzt) if hoch else 0'),
 ('ht_neu = (m_ht if m_ht > 0 else jetzt) if (hoch or auf) else 0', 'ht_neu = jetzt if (hoch or auf) else 0'),
 ('and ((tief and (notstrom or jetzt - lt_neu >= confirm_s))', 'and ((tief and (jetzt - lt_neu >= confirm_s))'),
 ('and ((tief and (notstrom or jetzt - lt_neu >= confirm_s))', 'and ((tief and (notstrom or jetzt - lt_neu > confirm_s))'),
 ('or ((hoch or auf) and jetzt - ht_neu >= confirm_s)))', 'or ((hoch or auf) and jetzt - ht_neu > confirm_s)))'),
 ('or ((hoch or auf) and jetzt - ht_neu >= confirm_s)))', 'or ((hoch or auf) and (notstrom or jetzt - ht_neu >= confirm_s))))'),
 ('reif = bool(_nummer(neu) and _nummer(cur) and neu != cur', 'reif = bool(_nummer(neu) and _nummer(cur)'),
 ('darf = bool(reif and (neu < cur or (_nummer(fs) and neu <= fs)))', 'darf = reif'),
 ('darf = bool(reif and (neu < cur or (_nummer(fs) and neu <= fs)))', 'darf = bool(reif and (neu < cur or (_nummer(fs) and neu < fs)))'),
 # Aus
 ('if m_m == "a" and not aktiv and not pause:', 'if m_m == "a" and not aktiv:'),
 ('if _nummer(res) and _nummer(m_g) and res == _int(m_g) and _nummer(m_v) and _nummer(fs):', 'if _nummer(res) and _nummer(m_g) and res == _int(m_g) and _nummer(m_v):'),
 ('zurueck = _nativ(min([max([min([_int(m_v), fs]), rmin]), rmax]))', 'zurueck = _nativ(min([max([_int(m_v), rmin]), rmax]))'),
 ('                if zurueck != res:\n                    yield Aufruf', '                if True:\n                    yield Aufruf'),
 ('                    yield Warte(lambda: self._reserve_ist(w) == zurueck, 60)', '                    yield Warte(lambda: self._reserve_ist(w) == zurueck, 30)'),
 ('vorher = t["vorher"].format(v=_int(m_v)) if zurueck < _int(m_v) else ""', 'vorher = ""'),
 ('                elif jetzt - m_f > 3600:\n                    yield merke(f=jetzt)', '                elif jetzt - m_f > 0:\n                    yield merke(f=jetzt)'),
 ('                    yield merke(f=jetzt)\n                    yield log', '                    yield merke(f=0)\n                    yield log'),
 ('            elif _nummer(res) and _nummer(m_g) and res != _int(m_g):', '            elif False:'),
 # Beobachten beendet, Einschalten
 ('        elif m_m == "b" and not beob:', '        elif m_m == "b" and not beob and not pause:'),
 ('        elif m_m == "b" and not beob:', '        elif m_m == "b" and stufe == AUS:'),
 ('elif (aktiv or beob) and m_m == "" and not pause and soc_ok and _nummer(res):', 'elif (aktiv or beob) and m_m == "" and soc_ok and _nummer(res):'),
 ('elif (aktiv or beob) and m_m == "" and not pause and soc_ok and _nummer(res):', 'elif (aktiv or beob) and m_m == "" and not pause and _nummer(res):'),
 ('elif (aktiv or beob) and m_m == "" and not pause and soc_ok and _nummer(res):', 'elif (aktiv or beob) and m_m == "" and not pause and soc_ok:'),
 ('"s": jetzt if soc < start else 0,', '"s": jetzt if soc <= start else 0,'),
 ('"q": soc if soc < start else 0, "i": 1,', '"q": soc, "i": 1,'),
 ('"q": soc if soc < start else 0, "i": 1,', '"q": soc if soc < start else 0, "i": 0,'),
 ('"lt": 0, "ht": 0, "f": 0, "n": n_neu}', '"lt": 0, "ht": 0, "f": 0, "n": 0}'),
 # Betrieb
 ('elif ((aktiv and m_m == "a") or (beob and m_m == "b")) and not pause and soc_ok and _nummer(cur):', 'elif ((aktiv and m_m == "a") or (beob and m_m == "b")) and soc_ok and _nummer(cur):'),
 ('elif ((aktiv and m_m == "a") or (beob and m_m == "b")) and not pause and soc_ok and _nummer(cur):', 'elif (aktiv or beob) and not pause and soc_ok and _nummer(cur):'),
 ('            if fremd:\n                yield log', '            if False:\n                yield log'),
 ('                if aktiv:\n                    yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)', '                if True:\n                    yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)'),
 ('yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)', 'yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=False)'),
 ('                    yield Warte(lambda: self._reserve_ist(w) == neu, 60)', '                    yield Warte(lambda: self._reserve_ist(w) == neu, 5)'),
 ('ok = (not aktiv) or self._reserve_ist(w) == neu', 'ok = True'),
 ('s_neu = _nativ((m_s if m_s > 0 else jetzt) if neu < start else 0)', 's_neu = _nativ(jetzt if neu < start else 0)'),
 ('s_neu = _nativ((m_s if m_s > 0 else jetzt) if neu < start else 0)', 's_neu = _nativ((m_s if m_s > 0 else jetzt) if neu <= start else 0)'),
 ('q_neu = _nativ((m_q if m_s > 0 else soc) if neu < start else 0)', 'q_neu = _nativ(soc if neu < start else 0)'),
 ('q_neu = _nativ((m_q if m_s > 0 else soc) if neu < start else 0)', 'q_neu = _nativ((m_q if m_s > 0 else soc) if neu < start else m_q)'),
 ('if hoch and neu > cur and m_s > 0:', 'if hoch and m_s > 0:'),
 ('if hoch and neu > cur and m_s > 0:', 'if hoch and neu > cur:'),
 ('yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, n=n_neu)', 'yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, n=0)'),
 ('yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, n=n_neu)', 'yield merke(g=neu, s=s_neu, q=q_neu, i=m_i, lt=0, ht=0, n=n_neu)'),
 ('yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, n=n_neu)', 'yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=lt_neu, ht=0, n=n_neu)'),
 ('yield merke(g=neu, s=s_neu, q=q_neu, i=0, lt=0, ht=0, n=n_neu)', 'yield merke(s=s_neu, g=neu, q=q_neu, i=0, lt=0, ht=0, n=n_neu)'),
 ('if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:', 'if aktiv or m_s == 0 or neu % 5 == 0 or neu <= unter:'),
 ('if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:', 'if aktiv or not tief or neu % 5 == 0 or neu <= unter:'),
 ('if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:', 'if aktiv or not tief or m_s == 0 or neu % 10 == 0 or neu <= unter:'),
 ('if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:', 'if aktiv or not tief or m_s == 0 or neu % 5 == 0:'),
 ('if aktiv or not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:', 'if not tief or m_s == 0 or neu % 5 == 0 or neu <= unter:'),
 ('                        if notstrom:\n                            zeile += t["notstrom"]', '                        if False:\n                            zeile += t["notstrom"]'),
 ('                        if neu <= unter and neu < start:', '                        if neu <= unter:'),
 ('                        if neu <= unter and neu < start:', '                        if neu < start:'),
 ('yield merke(g=(res if fremd else m_g), lt=lt_neu, ht=ht_neu, n=n_neu,', 'yield merke(g=m_g, lt=lt_neu, ht=ht_neu, n=n_neu,'),
 ('yield merke(g=(res if fremd else m_g), lt=lt_neu, ht=ht_neu, n=n_neu,', 'yield merke(g=(res if fremd else m_g), lt=0, ht=ht_neu, n=n_neu,'),
 ('f=(jetzt if jetzt - m_f > 3600 else m_f))', 'f=jetzt)'),
 ('                    if jetzt - m_f > 3600:\n                        yield log(t["fehler"]', '                    if True:\n                        yield log(t["fehler"]'),
 ('                i_neu = 1 if auf else 0', '                i_neu = 0'),
 ('if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:', 'if lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:'),
 ('if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:', 'if fremd or lt_neu != m_lt or ht_neu != m_ht or n_neu != m_n:'),
 ('if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:', 'if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i:'),
 ('if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:', 'if fremd or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:'),
 ('if fremd or lt_neu != m_lt or ht_neu != m_ht or i_neu != m_i or n_neu != m_n:', 'if fremd or lt_neu != m_lt or i_neu != m_i or n_neu != m_n:'),
 ('yield merke(g=(res if fremd else m_g), lt=lt_neu, ht=ht_neu, i=i_neu, n=n_neu)', 'yield merke(g=m_g, lt=lt_neu, ht=ht_neu, i=i_neu, n=n_neu)'),
 # Texte
 ('"aus_ok": "ausgeschaltet · Reserve wieder {z} %{vorher} · Ladestand {soc}"', '"aus_ok": "ausgeschaltet · Reserve wieder {z} % · Ladestand {soc}"'),
 ('"ein": "{wer} · Reserve {res} %, Startwert {start} %, Untergrenze {unter} % · Ladestand {soc}"', '"ein": "{wer} · Reserve {res} %, Startwert {start} % · Ladestand {soc}"'),
 ('"ein_beob": "beobachtet ab jetzt"', '"ein_beob": "beobachtet"'),
 ('"fremd": "Reserve von außen auf {res} % gestellt (war {g} %) – übernommen"', '"fremd": "Reserve von außen auf {res} % gestellt – übernommen"'),
 ('"wieder": "Reserve wieder auf den Startwert {neu} %"', '"wieder": "Reserve zurück auf den Startwert {neu} %"'),
 ('"auf": "hält ab jetzt: Reserve {cur} → {neu} %"', '"auf": "hält: Reserve {cur} → {neu} %"'),
 ('"unten": " · Untergrenze erreicht"', '"unten": " · Untergrenze"'),
 ('"beob_ende": "Observing ended"', '"beob_ende": "Observation ended"'),
 ('"aus_fremd": "switched off · reserve stays at {res} % (changed from outside in the meantime)"', '"aus_fremd": "switched off · reserve stays at {res} %"'),
 ('"fehler": "Reserve could not be set to {neu} % (it is {ist}) – retrying every 5 minutes"', '"fehler": "Reserve could not be set to {neu} % – retrying every 5 minutes"'),
 ('"log": "Battery follow-down reserve"', '"log": "Battery reserve"'),
]

# Änderungen ohne sichtbaren Unterschied (Begründung je Zeile)
GLEICHWERTIG = {
    # „tief“ nimmt den Abstand noch einmal mindestens 1: ein Abstand unter 1 wirkt wie 1
    ('abstand = _nativ(min([max([float(v), 1]), 1.5]) if', 'abstand = _nativ(min([max([float(v), 0]), 1.5]) if'),
    # eine negative Bestätigungszeit wirkt wie 0 (die vergangene Zeit ist nie negativ)
    ('minuten = _nativ(min([max([float(v), 0]), 60]) if', 'minuten = _nativ(min([float(v), 60]) if'),
    # Feinwerte sind JSON-Werte ohne NaN/unendlich: is_number und „Zahl oder Text mit Zahl“ sagen dasselbe
    ('if _zahlwert(v) else self.e.bestaetigung)', 'if ist_zahl(v) else self.e.bestaetigung)'),
    # „fremd“ zählt nur im Betrieb, und dort heißt m = 'a' schon „Aktiv“
    ('fremd = bool(aktiv and m_m == "a" and', 'fremd = bool(m_m == "a" and'),
    # mit „hoch“, „tief“ oder „auf“ ist neu nie gleich cur (Startwert ≠ cur, Senken < cur, Anheben auf fs > cur)
    ('reif = bool(_nummer(neu) and _nummer(cur) and neu != cur', 'reif = bool(_nummer(neu) and _nummer(cur)'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("reserve_kern.py", "reserve_s1.py", M, GLEICHWERTIG) else 1)
