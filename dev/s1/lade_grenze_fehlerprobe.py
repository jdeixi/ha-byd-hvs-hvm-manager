"""Fehlerprobe für S-1 Lade-Grenze (1.x B-102).

  python3 dev/s1/lade_grenze_fehlerprobe.py

Jede Änderung am Kern muss mindestens eine Spur kippen; was überlebt und nicht in ``GLEICHWERTIG`` steht, ist eine Lücke
in den Szenarien.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Schlange, Bedingung
 ('MODUS, MAX = "single", 1', 'MODUS, MAX = "queued", 10'),
 ('AufTakt("takt", 0, sekunden=30, versatz=15)', 'AufTakt("takt", 0, sekunden=30)'),
 ('AufTakt("takt", 0, sekunden=30, versatz=15)', 'AufTakt("takt", 0, sekunden=60, versatz=15)'),
 ('AufZustand("einstellung", tuple(e for e in (r.stufe, r.werte, r.modus) if e), nur_zustand=True)',
  'AufZustand("einstellung", tuple(e for e in (r.stufe, r.modus) if e), nur_zustand=True)'),
 ('AufZustand("einstellung", tuple(e for e in (r.stufe, r.werte, r.modus) if e), nur_zustand=True)',
  'AufZustand("einstellung", tuple(e for e in (r.werte, r.modus) if e), nur_zustand=True)'),
 ('AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=10)', 'AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=5)'),
 ('AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=10)', 'AufZustand("wr", (r.steuermodus,), nur_zustand=True)'),
 ('AufZustand("wr", (r.steuermodus,), nur_zustand=True, dauer=10)', 'AufZustand("wr", (r.pv_grenze,), nur_zustand=True, dauer=10)'),
 ('AufZustand("bremse_frei", (r.bremse_eingriff,), nach="off", dauer=10)', 'AufZustand("bremse_frei", (r.bremse_eingriff,), nach="off", dauer=20)'),
 ('AufZustand("bremse_frei", (r.bremse_eingriff,), nach="off", dauer=10)', 'AufZustand("bremse_frei", (r.bremse_eingriff,), dauer=10)'),
 ('aus.append(AufStart("start"))', 'pass'),
 ('if a.id == "takt" and stufe in (AUS, "unavailable", "unknown") and merker.get("s", "") == "":',
  'if a.id == "takt" and stufe in (AUS, "unavailable", "unknown"):'),
 ('if a.id == "takt" and stufe in (AUS, "unavailable", "unknown") and merker.get("s", "") == "":',
  'if a.id == "takt" and stufe == AUS and merker.get("s", "") == "":'),
 # Variablen
 ('maxw = _nativ(zahl(w.attribut(r.pv_grenze, "max"), 12800) if zahl_da else 12800)', 'maxw = _nativ(zahl(w.attribut(r.pv_grenze, "max"), 12800))'),
 ('maxw = _nativ(zahl(w.attribut(r.pv_grenze, "max"), 12800) if zahl_da else 12800)', 'maxw = _nativ(12800.0 if zahl_da else 12800)'),
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 0]), maxw]))'),
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]))'),
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(min([max([zahl(werte.get("p", 4000), 4000) * tuerme, 100]), maxw]))'),
 # Grenze je Turm (1.x 1.63.0, Z-070)
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(min([max([zahl(werte.get("p", 5000), 5000), 100]), maxw]))'),
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(min([max([zahl(werte.get("p", 5000), 5000), 100]) * tuerme, maxw]))'),
 ('p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw]))', 'p = runden(min([max([zahl(werte.get("p", 5000), 5000) * tuerme, 100]), maxw * tuerme]))'),
 ('tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 4 else 1', 'tuerme = n if 1 <= n <= 4 else 1'),
 ('tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 4 else 1', 'tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 5 else 1'),
 ('tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 4 else 1', 'tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 0 <= n <= 4 else 1'),
 ('tuerme = n if ganz(werte.get("t", 0), 0) == 1 and 1 <= n <= 4 else 1', 'tuerme = n if werte.get("t", 0) == 1 and 1 <= n <= 4 else 1'),
 ('n = ganz(st(r.tuerme) if r.tuerme else "unknown", 0)', 'n = ganz(st(r.tuerme) if r.tuerme else "unknown", 2)'),
 ('n = ganz(st(r.tuerme) if r.tuerme else "unknown", 0)', 'n = ganz(st(r.soc) if r.tuerme else "unknown", 0)'),
 ('n = ganz(st(r.tuerme) if r.tuerme else "unknown", 0)', 'n = zahl(st(r.tuerme) if r.tuerme else "unknown", 0)'),
 ('ab = _nativ(min([max([zahl(werte.get("s", 80), 80), 0]), 100]))', 'ab = _nativ(min([max([zahl(werte.get("s", 75), 75), 0]), 100]))'),
 ('immer = ganz(werte.get("a", 0), 0) == 1', 'immer = False'),
 ('soc = _nativ(zahl(st(r.soc), -1))', 'soc = _nativ(zahl(st(r.soc), 0))'),
 ('laden = runden(max([0, 0 - watt(w, r.leistung, 0)]))', 'laden = runden(max([0, watt(w, r.leistung, 0)]))'),
 # 1.x B-196 (1.74.0): Akku-Leistung in kW
 ('laden = runden(max([0, 0 - watt(w, r.leistung, 0)]))', 'laden = runden(max([0, 0 - zahl(st(r.leistung), 0)]))'),
 ('notstrom = (len([x for x in r.backup if st(x) == "on"]) > 0', 'notstrom = (False'),
 ('or len([x for x in r.netzstatus if st(x) in INSELNETZ]) > 0)', 'or len([x for x in r.netzstatus if st(x) == "off_grid"]) > 0)'),
 ('bremse = st(r.bremse_eingriff) == "on" or (st(r.bremse_stufe) == AKTIV and zahl(st(r.bremse_grenze), 0) > 0)',
  'bremse = st(r.bremse_eingriff) == "on"'),
 ('bremse = st(r.bremse_eingriff) == "on" or (st(r.bremse_stufe) == AKTIV and zahl(st(r.bremse_grenze), 0) > 0)',
  'bremse = st(r.bremse_eingriff) == "on" or zahl(st(r.bremse_grenze), 0) > 0'),
 ('eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik and st(r.bremse_eingriff) != "on")', 'eigen = m_s == "an"'),
 ('eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik and st(r.bremse_eingriff) != "on")',
  'eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik)'),
 ('soc_ok = immer or (soc >= 0 and soc >= ab - (3 if eigen else 0))', 'soc_ok = immer or (soc >= 0 and soc >= ab)'),
 ('soc_ok = immer or (soc >= 0 and soc >= ab - (3 if eigen else 0))', 'soc_ok = immer or (soc >= 0 and soc > ab - (3 if eigen else 0))'),
 ('soll = stufe == AKTIV and automatik and not notstrom and soc_ok', 'soll = stufe == AKTIV and not notstrom and soc_ok'),
 ('elif m_q > 0 and jetzt - m_q >= 120:', 'elif m_q > 0 and jetzt - m_q >= 90:'),
 ('warnen = jetzt - m_f >= 1800', 'warnen = True'),
 # 1) Lade-Bremse
 ('if bremse and wr == e.opt_pv_grenze:\n            return', 'if False:\n            return'),
 # 2) Lösen
 ('if eigen and wr == e.opt_pv_grenze and automatik and loesen != "":', 'if eigen and wr == e.opt_pv_grenze and loesen != "":'),
 ('yield Aufruf("number.set_value", r.pv_grenze, {"value": maxw}, weiter=True)\n                yield Pause(3)',
  'yield Aufruf("number.set_value", r.pv_grenze, {"value": maxw}, weiter=True)\n                yield Pause(2)'),
 ('if zahl_da:\n                yield Aufruf("number.set_value", r.pv_grenze, {"value": maxw}, weiter=True)',
  'if True:\n                yield Aufruf("number.set_value", r.pv_grenze, {"value": maxw}, weiter=True)'),
 ('yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)',
  'yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})'),
 ('if w.zustand(r.steuermodus) != e.opt_auto and i < 3:\n                    yield Pause(i * 10)',
  'if w.zustand(r.steuermodus) != e.opt_auto and i < 3:\n                    yield Pause(10)'),
 ('if w.zustand(r.steuermodus) == e.opt_auto or i >= 3:', 'if w.zustand(r.steuermodus) == e.opt_auto or i >= 2:'),
 ('yield Pause(3)\n                if e.skript:', 'if e.skript:'),
 ('{"value": _json({**merker, "s": "an", "f": jetzt if warnen else m_f})}', '{"value": _json({"s": "an", "f": jetzt if warnen else m_f})}'),
 ('                if warnen:\n                    yield Logbuch(t["log"], log_text, r.stufe)\n                    yield '
  'Meldung("", self.t["titel"], text, log=(t["titel"], log_text))\n            return\n\n        # 3)',
  '                yield Logbuch(t["log"], log_text, r.stufe)\n                yield Meldung("", self.t["titel"], '
  'text)\n            return\n\n        # 3)'),
 # 3) Grenze steht
 ('q_neu = (m_q if m_q > 0 else jetzt) if laden < 50 else 0', 'q_neu = jetzt if laden < 50 else 0'),
 ('q_neu = (m_q if m_q > 0 else jetzt) if laden < 50 else 0', 'q_neu = (m_q if m_q > 0 else jetzt) if laden < 100 else 0'),
 ('nachstellen = automatik and zahl_da and abs(zahl_wert - p) > 60', 'nachstellen = zahl_da and abs(zahl_wert - p) > 60'),
 ('nachstellen = automatik and zahl_da and abs(zahl_wert - p) > 60', 'nachstellen = automatik and zahl_da and abs(zahl_wert - p) > 0'),
 ('if nachstellen and (ok or warnen):', 'if nachstellen:'),
 ('if ok and w_alt != ganz(p, 0):', 'if ok and False:'),
 ('text = t["nachgestellt"].format(zahl=ganz(runden(zahl_wert), 0), p=p_txt)', 'text = t["nachgestellt"].format(zahl=zahl_wert, p=p_txt)'),
 ('if m_s != "an" or q_neu != m_q or f_neu != m_f or w_alt != ganz(p, 0) or merker.get("g", "") != "":',
  'if m_s != "an" or q_neu != m_q or f_neu != m_f or w_alt != ganz(p, 0):'),
 ('if m_s != "an" or q_neu != m_q or f_neu != m_f or w_alt != ganz(p, 0) or merker.get("g", "") != "":',
  'if m_s != "an" or f_neu != m_f or w_alt != ganz(p, 0) or merker.get("g", "") != "":'),
 ('m: dict[str, Any] = {"s": "an", "w": ganz(p, 0), "t": merker.get("t", jetzt)}', 'm: dict[str, Any] = {"s": "an", "w": ganz(p, 0), "t": jetzt}'),
 # 4) Entladen sperren
 ('if wr == e.opt_sperren and zahl_da and ((soll and abs(zahl_wert - p) > 60)', 'if wr == e.opt_sperren and ((soll and abs(zahl_wert - p) > 60)'),
 ('or (not soll and m_s == "an" and zahl_wert < maxw - 60)):', 'or (not soll and zahl_wert < maxw - 60)):'),
 ('ziel = _nativ(p if soll else maxw)', 'ziel = _nativ(p if soll else 12800)'),
 ('m = {"s": "an", "w": ganz(p, 0), "t": merker.get("t", jetzt), "g": "halten"}', 'm = {"s": "an", "w": ganz(p, 0), "t": merker.get("t", jetzt)}'),
 ('if not (ok or warnen):\n                return', 'if not ok:\n                return'),
 ('text = t["halten_geloest"].format(grund=loesen if loesen != "" else t["anderer_modus"])', 'text = t["halten_geloest"].format(grund=loesen)'),
 # 5) Begrenzen
 ('if wr == e.opt_auto and soll and not bremse and laden >= 0.8 * p:', 'if wr == e.opt_auto and soll and not bremse and laden >= p:'),
 ('if wr == e.opt_auto and soll and not bremse and laden >= 0.8 * p:', 'if wr == e.opt_auto and soll and laden >= 0.8 * p:'),
 ('if wr == e.opt_auto and soll and not bremse and laden >= 0.8 * p:', 'if wr != e.opt_sperren and soll and not bremse and laden >= 0.8 * p:'),
 ('yield Aufruf("input_text.set_value", r.merker, {"value": _json({"s": "an", "w": ganz(p, 0), "t": jetzt})})\n            i = 0',
  'i = 0'),
 ('if w.zustand(r.steuermodus) != e.opt_pv_grenze and i < 3:\n                    yield Pause(i * 10)',
  'if w.zustand(r.steuermodus) != e.opt_pv_grenze and i < 3:\n                    yield Pause(5)'),
 ('wert = _json({"f": jetzt if warnen else m_f}) if (warnen or m_f > 0) else ""', 'wert = _json({"f": jetzt}) if (warnen or m_f > 0) else ""'),
 ('wert = _json({"f": jetzt if warnen else m_f}) if (warnen or m_f > 0) else ""', 'wert = ""'),
 ('yield Warte(lambda: ist_zahl(w.zustand(r.pv_grenze)), 10)', 'yield Pause(1)'),
 ('pw = runden(min([p, zahl(w.attribut(r.pv_grenze, "max"), p)]))', 'pw = p'),
 ('yield Logbuch(t["log"], t["begrenzt"].format(p=pw_txt, lage=lage), r.stufe)', 'yield Logbuch(t["log"], t["begrenzt"].format(p=p_txt, lage=lage), r.stufe)'),
 # 6) Nur beobachten
 ('and laden >= (0.8 * p if an else p + 100))', 'and laden >= (0.8 * p if an else p))'),
 ('and laden >= (0.8 * p if an else p + 100))', 'and laden >= p + 100)'),
 ('(immer or (soc >= 0 and soc >= ab - (3 if an else 0)))', '(immer or (soc >= 0 and soc >= ab))'),
 ('if m_s != "beob" or an != wuerde:', 'if m_s != "beob":'),
 ('if m_s == "beob" or wuerde:', 'if True:'),
 # 7) aufräumen
 ('if ((stufe == AUS and m_s != "") or (m_s == "an" and wr not in (e.opt_pv_grenze, e.opt_sperren, "unavailable", "unknown"))',
  'if ((stufe == AUS and m_s != "") or (m_s == "an" and wr not in (e.opt_pv_grenze, e.opt_sperren))'),
 ('if ((stufe == AUS and m_s != "") or (m_s == "an" and wr not in (e.opt_pv_grenze, e.opt_sperren, "unavailable", "unknown"))',
  'if ((stufe == AUS and m_s != "") or (m_s == "an" and wr not in (e.opt_pv_grenze, "unavailable", "unknown"))'),
 ('or (m_s == "beob" and stufe != BEOBACHTEN)):', '):'),
 ('if m_s == "an":\n                text = t["pause"]', 'if True:\n                text = t["pause"]'),
 # Texte
 ('return s.replace(".", ",").replace(",0", "") if self.komma else s.replace(".0", "")',
  'return s.replace(".", ",") if self.komma else s'),
 ('"lage": "lädt {kw} kW · Ladestand {soc} %"', '"lage": "lädt {kw} kW · Ladestand {soc}%"'),
 ('"l_soc": "state of charge below {soc} %"', '"l_soc": "state of charge under {soc} %"'),
 ('t["l_stufe"].format(stufe=helferwert(stufe, e.sprache))', 't["l_stufe"].format(stufe=stufe)'),
 ('"l_stufe": "Stufe „{stufe}“"', '"l_stufe": "Stufe {stufe}"'),
 ('"wieder_auto": "Inverter is on “{opt}” again', '"wieder_auto": "Inverter is “{opt}” again'),
 ('"halten": "begrenzt die Ladeleistung auf {p}, während Laden & Halten das Entladen sperrt · {lage}"',
  '"halten": "begrenzt die Ladeleistung auf {p} während Laden & Halten das Entladen sperrt · {lage}"'),
]

# Greift die Lade-Bremse ein (ihr Merker an), ist ``bremse`` wahr: Steht der Wechselrichter auf PV-Ladebegrenzung, endet
# der Lauf in Zweig 1, bevor ``eigen`` zählt; sonst ist der zweite Teil von ``eigen`` ohnehin falsch.
GLEICHWERTIG = {('eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik and st(r.bremse_eingriff) != "on")',
                 'eigen = m_s == "an" or (stufe == AKTIV and wr == e.opt_pv_grenze and automatik)')}

if __name__ == "__main__":
    sys.exit(0 if probe("lade_grenze_kern.py", "lade_grenze_s1.py", M, GLEICHWERTIG) else 1)
