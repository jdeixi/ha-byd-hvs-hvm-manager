"""Fehlerprobe für S-1 „Lastspitzen“ (Baustein 4).

  python3 dev/s1/lastspitzen_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/lastspitzen_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('return [AufTakt("takt", 1)]', 'return [AufTakt("takt", 2)]'),
 ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "single", 1'),
 # Bedingung
 ('        except ValueError:  # kein JSON: die Bedingung scheitert', '        except KeyError:  # kein JSON: die Bedingung scheitert'),
 ('if jetzt - q < 180 or ganz(m.get("g", 0), 0) != 0', 'if jetzt - q < 120 or ganz(m.get("g", 0), 0) != 0'),
 ('if jetzt - q < 180 or ganz(m.get("g", 0), 0) != 0 or', 'if jetzt - q < 180 or'),
 ('or (t > 0 and t < q) or self._netz(w):', 'or self._netz(w):'),
 ('or (t > 0 and t < q) or self._netz(w):', 'or (t > 0 and t < q):'),
 ('or (t > 0 and t < q) or self._netz(w):', 'or (t >= 0 and t < q) or self._netz(w):'),
 ('return w.zustand(self.r.modus) == LADEN_AUS_NETZ and', 'return'),
 ('and w.zustand(self.r.steuermodus) == self.e.option_laden', ''),
 ('LADEN_AUS_NETZ = "Laden aus Netz"', 'LADEN_AUS_NETZ = "Laden aus dem Netz"'),
 # Zähler
 ('f = {"kWh": 1000, "MWh": 1000000}.get(', 'f = {"kWh": 1000, "MWh": 1000}.get('),
 ('f = {"kWh": 1000, "MWh": 1000000}.get(', 'f = {"MWh": 1000000}.get('),
 ('.get(w.attribut(self.r.zaehler, "unit_of_measurement"), 1)', '.get(w.attribut(self.r.zaehler, "unit_of_measurement"), 1000)'),
 ('        if not ist_zahl(v):\n            return None', '        if not ist_zahl(v):\n            return 0.0'),
 # Merker
 ('m_t = ganz(merker.get("t", 0), 0)', 'm_t = 0'),
 ('m_e = _nativ(zahl(merker.get("e", 0), 0))', 'm_e = 0'),
 ('m_g = ganz(merker.get("g", 0), 0)', 'm_g = 0'),
 # Viertelstunde
 ('fertig = (_zahl_wie(zaehler) and m_t > 0 and', 'fertig = (_zahl_wie(zaehler) and'),
 ('and m_t // 900 * 900 == q - 900 and', 'and m_t < q and'),
 ('and jetzt - q < 180 and zaehler >= m_e)', 'and zaehler >= m_e)'),
 ('and jetzt - q < 180 and zaehler >= m_e)', 'and jetzt - q < 180)'),
 ('kw = _nativ(round((zaehler - m_e) * 3.6 / (jetzt - m_t), 2)) if fertig else 0',
  'kw = _nativ(round((zaehler - m_e) * 3.6 / (jetzt - m_t), 1)) if fertig else 0'),
 ('kw = _nativ(round((zaehler - m_e) * 3.6 / (jetzt - m_t), 2)) if fertig else 0',
  'kw = _nativ(round((zaehler - m_e) * 3.6 / (q - m_t), 2)) if fertig else 0'),
 ('neu_t = m_t if m_t >= q else jetzt if', 'neu_t = m_t if m_t > q else jetzt if'),
 ('else jetzt if _zahl_wie(zaehler) and jetzt - q < 180 else 0', 'else jetzt if _zahl_wie(zaehler) else 0'),
 ('else jetzt if _zahl_wie(zaehler) and jetzt - q < 180 else 0', 'else jetzt if jetzt - q < 180 else 0'),
 ('neu_e = _nativ(m_e if m_t >= q else zaehler if neu_t > 0 else 0)', 'neu_e = _nativ(zaehler if neu_t > 0 else 0)'),
 ('neu_e = _nativ(m_e if m_t >= q else zaehler if neu_t > 0 else 0)', 'neu_e = _nativ(m_e if m_t >= q else zaehler)'),
 # Monatsspitzen
 ('if fertig and kw < 100 and w.zustand(r.monate) != "unavailable":', 'if fertig and w.zustand(r.monate) != "unavailable":'),
 ('if fertig and kw < 100 and w.zustand(r.monate) != "unavailable":', 'if fertig and kw < 100:'),
 ('monat = _nativ(zeit_text(w, q - 900, "%y%m"))', 'monat = _nativ(zeit_text(w, q, "%y%m"))'),
 ('liste = [x for x in w.zustand(r.monate).split() if _MONAT.match(x)]', 'liste = w.zustand(r.monate).split()'),
 ('_MONAT = re.compile(r"^[0-9]{4}:[0-9.]+:[0-9]{6}$")', '_MONAT = re.compile(r"^[0-9]{4}:")'),
 ('bisher = _nativ(zahl(l_[0].split(":")[1], 0)) if l_ else -1', 'bisher = _nativ(zahl(l_[0].split(":")[1], 0)) if l_ else 0'),
 ('bisher = _nativ(zahl(l_[0].split(":")[1], 0)) if l_ else -1', 'bisher = -1'),
 ('            if kw > bisher:', '            if kw >= bisher:'),
 ('neu = sorted([x for x in liste if not re.match(vor, x)] + ', 'neu = ([x for x in liste if not re.match(vor, x)] + '),
 ('neu = sorted([x for x in liste if not re.match(vor, x)] + ', 'neu = sorted([x for x in liste] + '),
 ('{zeit_text(w, q - 900, \'%d%H%M\')}', '{zeit_text(w, q, \'%d%H%M\')}'),
 ('{"value": " ".join(neu[-12:])}', '{"value": " ".join(neu[:12])}'),
 ('{"value": " ".join(neu[-12:])}', '{"value": " ".join(neu)}'),
 # Netzladen begrenzen
 ('an = stufe in (AKTIV, BEOBACHTEN) and ganz(werte.get("la", 1), 1) == 1', 'an = stufe in (AKTIV, BEOBACHTEN)'),
 ('an = stufe in (AKTIV, BEOBACHTEN) and ganz(werte.get("la", 1), 1) == 1', 'an = stufe == AKTIV and ganz(werte.get("la", 1), 1) == 1'),
 ('an = stufe in (AKTIV, BEOBACHTEN) and ganz(werte.get("la", 1), 1) == 1', 'an = stufe in (AKTIV, BEOBACHTEN) and werte.get("la", 1) == 1'),
 ('grenze = _nativ(max([zahl(werte.get("l", 2000), 2000), 500]))', 'grenze = _nativ(zahl(werte.get("l", 2000), 2000))'),
 ('grenze = _nativ(max([zahl(werte.get("l", 2000), 2000), 500]))', 'grenze = _nativ(max([zahl(werte.get("l", 2500), 2000), 500]))'),
 ('grenze = _nativ(max([zahl(werte.get("l", 2000), 2000), 500]))', 'grenze = _nativ(max([werte.get("l", 2000), 500]))'),
 ('ist = _nativ(zahl(w.zustand(r.netz_laden), None))', 'ist = _nativ(zahl(w.zustand(r.netz_laden), 0))'),
 ('bezug = _nativ(watt(w, r.netzleistung, None))', 'bezug = _nativ(watt(w, r.netzleistung, 0))'),
 # 1.x B-196 (1.74.0): Netzleistung in kW
 ('bezug = _nativ(watt(w, r.netzleistung, None))', 'bezug = _nativ(zahl(w.zustand(r.netzleistung), None))'),
 ('_objekt(st) if w.zustand(r.sanft_stufe) == AKTIV and st.startswith("{") else {}', '_objekt(st) if st.startswith("{") else {}'),
 ('_objekt(st) if w.zustand(r.sanft_stufe) == AKTIV and st.startswith("{") else {}',
  '_objekt(st) if w.zustand(r.sanft_stufe) == AKTIV and st.startswith("{") and st.endswith("}") else {}'),
 ('p = zahl(w.zustand(r.leistung), 2000)', 'p = zahl(w.zustand(r.leistung), 2500)'),
 ('deckel = _nativ(min([p, zahl(sanft.get("p", p), p)]) if', 'deckel = _nativ(min([p, p]) if'),
 ('rest = max([q + 900 - jetzt, 60])', 'rest = q + 900 - jetzt'),
 ('rest = max([q + 900 - jetzt, 60])', 'rest = max([q + 900 - jetzt, 120])'),
 ('frei = _nativ(min([max([(grenze * 900 - (zaehler - neu_e) * 3600) / rest, 0])',
  'frei = _nativ(min([max([(grenze * 900 - (zaehler - neu_e) * 3600) / rest, 100])'),
 ('frei = _nativ(min([max([(grenze * 900 - (zaehler - neu_e) * 3600) / rest, 0])',
  'frei = _nativ(min([max([(grenze * 900 - (zaehler - m_e) * 3600) / rest, 0])'),
 ('if _zahl_wie(zaehler) and neu_t > 0 else grenze, grenze * 0.95]))', 'if _zahl_wie(zaehler) and neu_t > 0 else grenze, grenze]))'),
 ('if _zahl_wie(zaehler) and neu_t > 0 else grenze, grenze * 0.95]))', 'if _zahl_wie(zaehler) else grenze, grenze * 0.95]))'),
 ('if _zahl_wie(zaehler) and neu_t > 0 else grenze, grenze * 0.95]))', 'if _zahl_wie(zaehler) and neu_t > 0 else 0, grenze * 0.95]))'),
 ('x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 100]) / 10',
  'x = max([min([min([ist + frei - bezug, ist + 600]), deckel]), 100]) / 10'),
 ('x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 100]) / 10',
  'x = max([min([ist + frei - bezug, deckel]), 100]) / 10'),
 ('x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 100]) / 10',
  'x = max([min([ist + frei - bezug, ist + 500]), 100]) / 10'),
 ('x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 100]) / 10',
  'x = max([min([min([ist + frei - bezug, ist + 500]), deckel]), 0]) / 10'),
 ('soll = _nativ(ganz(int(round(float(x), 0)), 0) * 10)', 'soll = _nativ(ganz(int(float(x) + 0.5), 0) * 10)'),
 ('soll = _nativ(ganz(int(round(float(x), 0)), 0) * 10)', 'soll = _nativ(ganz(int(float(x)), 0) * 10)'),
 ('if _zahl_wie(ist) and _zahl_wie(bezug):\n            x =', 'if _zahl_wie(ist):\n            x ='),
 # was zu tun ist
 ('tat = "ende" if m_g != 0 and not unklar else ""', 'tat = "ende" if m_g > 0 and not unklar else ""'),
 ('tat = "ende" if m_g != 0 and not unklar else ""', 'tat = ""'),
 ('elif m_g > 0 and not (an and stufe == AKTIV):', 'elif m_g > 0 and not an:'),
 ('elif m_g > 0 and not (an and stufe == AKTIV):', 'elif m_g != 0 and not (an and stufe == AKTIV):'),
 ('elif not an or not _zahl_wie(soll):', 'elif not _zahl_wie(soll):'),
 ('elif m_g <= 0 and soll <= ist - 100:', 'elif m_g <= 0 and soll < ist - 100:'),
 ('elif m_g <= 0 and soll <= ist - 100:', 'elif m_g <= 0 and soll <= ist:'),
 ('elif m_g <= 0 and soll <= ist - 100:', 'elif m_g == 0 and soll <= ist - 100:'),
 ('tat = "los" if stufe == AKTIV else "beob" if m_g == 0 else ""', 'tat = "los" if stufe == AKTIV else "beob"'),
 ('tat = "los" if stufe == AKTIV else "beob" if m_g == 0 else ""', 'tat = "los" if stufe == AKTIV and m_g == 0 else "beob" if m_g == 0 else ""'),
 ('elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel - 10)):',
  'elif m_g > 0 and (abs(soll - ist) > 100 or (ist < soll and soll >= deckel - 10)):'),
 ('elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel - 10)):', 'elif m_g > 0 and abs(soll - ist) >= 100:'),
 ('elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel - 10)):',
  'elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel)):'),
 ('elif m_g > 0 and (abs(soll - ist) >= 100 or (ist < soll and soll >= deckel - 10)):',
  'elif m_g > 0 and (abs(soll - ist) >= 100 or (soll >= deckel - 10)):'),
 # Ausführen
 ('        if tat == "beob":\n            yield Logbuch(t["log"], text("beob"), r.stufe)', '        if tat == "beob":\n            pass'),
 ('yield Aufruf("number.set_value", r.netz_laden, {"value": soll}, weiter=True)', 'yield Aufruf("number.set_value", r.netz_laden, {"value": soll})'),
 ('yield Aufruf("number.set_value", r.netz_laden, {"value": soll}, weiter=True)',
  'yield Aufruf("number.set_value", r.netz_laden, {"value": float(soll)}, weiter=True)'),
 ('            if tat == "los":\n                yield Logbuch(t["log"], text("los"), r.stufe)', '            yield Logbuch(t["log"], text("los"), r.stufe)'),
 ('elif tat == "zurueck" and _zahl_wie(ist):', 'elif tat == "zurueck":'),
 ('yield Aufruf("number.set_value", r.netz_laden, {"value": ganz(deckel)}, weiter=True)',
  'yield Aufruf("number.set_value", r.netz_laden, {"value": ganz(p)}, weiter=True)'),
 ('yield Aufruf("number.set_value", r.netz_laden, {"value": ganz(deckel)}, weiter=True)',
  'yield Aufruf("number.set_value", r.netz_laden, {"value": ganz(deckel)})'),
 ('            yield Logbuch(t["log"], t["zurueck"].format(w=ganz(deckel)), r.stufe)', '            pass'),
 ('return t[k].format(ist=ganz(ist), soll=soll, bezug=ganz(bezug), grenze=ganz(grenze))',
  'return t[k].format(ist=ist, soll=soll, bezug=ganz(bezug), grenze=ganz(grenze))'),
 ('return t[k].format(ist=ganz(ist), soll=soll, bezug=ganz(bezug), grenze=ganz(grenze))',
  'return t[k].format(ist=ganz(ist), soll=soll, bezug=bezug, grenze=ganz(grenze))'),
 ('return t[k].format(ist=ganz(ist), soll=soll, bezug=ganz(bezug), grenze=ganz(grenze))',
  'return t[k].format(ist=ganz(ist), soll=soll, bezug=ganz(bezug), grenze=grenze)'),
 # neuer Merker
 ('neu_g = soll if tat in ("los", "weiter") else -1 if tat == "beob"', 'neu_g = soll if tat == "los" else -1 if tat == "beob"'),
 ('else -1 if tat == "beob" else 0 if tat in ("ende", "zurueck") else m_g', 'else 0 if tat in ("ende", "zurueck") else m_g'),
 ('else -1 if tat == "beob" else 0 if tat in ("ende", "zurueck") else m_g', 'else -1 if tat == "beob" else 0 if tat == "ende" else m_g'),
 ('else -1 if tat == "beob" else 0 if tat in ("ende", "zurueck") else m_g', 'else -1 if tat == "beob" else 0'),
 ('if tat != "los" and (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":', 'if tat != "los" and (neu_t != m_t or neu_g != m_g):'),
 ('if tat != "los" and (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":', 'if tat != "los" and neu_g != m_g and w.zustand(r.merker) != "unavailable":'),
 ('if tat != "los" and (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":', 'if tat != "los" and neu_t != m_t and w.zustand(r.merker) != "unavailable":'),
 ('{"value": _json({"t": neu_t, "e": round(float(neu_e), 1), "g": neu_g})}', '{"value": _json({"t": neu_t, "e": round(float(neu_e), 2), "g": neu_g})}'),
 ('{"value": _json({"t": neu_t, "e": round(float(neu_e), 1), "g": neu_g})}', '{"value": _json({"t": neu_t, "e": neu_e, "g": neu_g})}'),
 ('return json.dumps(d, ensure_ascii=False, separators=(",", ":"))', 'return json.dumps(d, ensure_ascii=False)'),
 # Texte
 ('"log": "Akku Lastspitzen",', '"log": "Akku-Lastspitzen",'),
 ('"log": "Battery peak loads",', '"log": "Battery peaks",'),
 ('"zurueck": "begrenzt nicht mehr · Netz-Ladeleistung wieder {w} W",', '"zurueck": "begrenzt nicht mehr, Netz-Ladeleistung wieder {w} W",'),
 ('"zurueck": "no longer limiting · grid charging power back to {w} W",', '"zurueck": "no longer limiting, grid charging power back to {w} W",'),
 ('"Obergrenze {grenze} W",\n        "los"', '"Grenze {grenze} W",\n        "los"'),
 ('"los": "limits charging from the grid: {ist}', '"los": "limits grid charging: {ist}'),
 # 1.x 1.79.0: kurze Ausfälle (B-238), Helfer gleich sichern (B-251)
 ('if tat != "los" and (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":', 'if (neu_t != m_t or neu_g != m_g) and w.zustand(r.merker) != "unavailable":'),
 ('"ende" if m_g != 0 and not unklar', '"ende" if m_g != 0'),
 ('unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) in ("unavailable", "unknown")', 'unklar = w.zustand(r.steuermodus) in ("unavailable", "unknown")'),
 ('unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) in ("unavailable", "unknown")', 'unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) == "unavailable"'),
 ('unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) in ("unavailable", "unknown")', 'unklar = w.zustand(r.modus) == LADEN_AUS_NETZ and w.zustand(r.steuermodus) == "unknown"'),
 ('if tat == "los" and w.zustand(r.merker) != "unavailable":', 'if tat == "los":'),
 ('if tat == "los" and w.zustand(r.merker) != "unavailable":', 'if w.zustand(r.merker) != "unavailable":'),
 ('                yield SICHERN\n', ''),
 ('"e": round(float(neu_e), 1), "g": soll})})', '"e": round(float(neu_e), 1), "g": m_g})})'),
 ('"e": round(float(neu_e), 1), "g": soll})})', '"e": round(float(neu_e), 2), "g": soll})})'),
 # 1.x 1.79.6 (B-265): neue Monatsspitze gleich sichern
 ('if w.zustand(r.monate) != monate_vor and tat != "los":', 'if False:'),
 ('if w.zustand(r.monate) != monate_vor and tat != "los":', 'if tat != "los":'),
 ('if w.zustand(r.monate) != monate_vor and tat != "los":', 'if w.zustand(r.monate) != monate_vor:'),
]

# Änderungen ohne sichtbaren Unterschied (Begründung je Zeile)
GLEICHWERTIG = {
    # Der Ablauf wartet nie: ein Lauf ist fertig, bevor der nächste Takt kommt
    ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "single", 1'),
    # mit t = 0 und sonst nichts zu tun schreibt ein Lauf nichts (neu_t bleibt 0, keine Spitze, nichts zu begrenzen)
    ('or (t > 0 and t < q) or self._netz(w):', 'or (t >= 0 and t < q) or self._netz(w):'),
    # m_t = 0 trifft nie den Beginn der vorigen Viertelstunde (q − 900 ist eine heutige Zeit)
    ('fertig = (_zahl_wie(zaehler) and m_t > 0 and', 'fertig = (_zahl_wie(zaehler) and'),
    # Läufe beginnen zur vollen Minute, Viertelstunden auch: q + 900 − jetzt ist nie unter 60
    ('rest = max([q + 900 - jetzt, 60])', 'rest = q + 900 - jetzt'),
    # number.set_value: 1100 und 1100.0 sind derselbe Wert (Home Assistant prüft mit vol.Coerce(float))
    ('yield Aufruf("number.set_value", r.netz_laden, {"value": soll}, weiter=True)',
     'yield Aufruf("number.set_value", r.netz_laden, {"value": float(soll)}, weiter=True)'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("lastspitzen_kern.py", "lastspitzen_s1.py", M, GLEICHWERTIG) else 1)
