"""Fehlerprobe für S-1 „Akku-Steuerung“ – der Block „Leistung“ (ab Blueprint v1.44.6, B-083), der Rückfall-Hinweis
(ab v1.47.0, B-073), der Handbetrieb (ab v1.56.0, B-118), „erst Wechselrichter, dann Meldung“ (ab v1.73.2, B-175/B-176) und die
Änderungen aus v1.74.0 (B-178, B-180, B-182, B-183, B-184).

  python3 dev/s1/steuerung_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/steuerung_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Was und wohin
 ('l_ent = r.netz_laden if l_modus == LADEN else r.netz_entladen if l_modus == ENTLADEN else ""',
  'l_ent = r.netz_laden if l_modus in (LADEN, ENTLADEN) else ""'),
 ('l_steuer = o.laden if l_modus == LADEN else o.entladen if l_modus == ENTLADEN else ""',
  'l_steuer = o.laden if l_modus in (LADEN, ENTLADEN) else ""'),
 ('l_soll = int(min([p, zahl(m, p)]) if isinstance(m, numbers.Number) else p)', 'l_soll = int(p)'),
 ('l_soll = int(min([p, zahl(m, p)]) if isinstance(m, numbers.Number) else p)',
  'l_soll = int(max([p, zahl(m, p)]) if isinstance(m, numbers.Number) else p)'),
 ('l_ist = zahl(w.zustand(l_ent)) if l_ent else None', 'l_ist = zahl(w.zustand(l_ent), 0) if l_ent else None'),
 # passt
 ('return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))',
  'return g is not None and (abs(g - soll) < 20 or min(soll, 100) <= g <= max(soll, 100))'),
 ('return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))',
  'return g is not None and (abs(g - soll) <= 20 or min(soll, 100) < g <= max(soll, 100))'),
 ('return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))',
  'return g is not None and (abs(g - soll) <= 20 or 0 < g <= max(soll, 100))'),
 ('return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))',
  'return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g)'),
 ('return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))',
  'return g is not None and abs(g - soll) <= 20'),
 # wann
 ('l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 60',
  'l_ruhig = s_modus is not None and s_modus > 60 and s_leistung is not None and s_leistung > 60'),
 ('l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 60',
  'l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 120'),
 ('l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 60',
  'l_ruhig = s_modus is not None and s_modus > 120'),
 ('l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 60', 'l_ruhig = True'),
 ('l_korrektur = a.id in ("pruefung", "start") and l_ruhig and not _passt(l_ist, l_soll)',
  'l_korrektur = a.id == "pruefung" and l_ruhig and not _passt(l_ist, l_soll)'),
 ('l_korrektur = a.id in ("pruefung", "start") and l_ruhig and not _passt(l_ist, l_soll)',
  'l_korrektur = a.id in ("pruefung", "start") and l_ruhig'),
 ('l_frisch = s_steuer is not None and s_steuer < 90', 'l_frisch = False'),
 ('l_frisch = s_steuer is not None and s_steuer < 90', 'l_frisch = s_steuer is not None'),
 ('if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):',
  'if l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):'),
 ('if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):',
  'if gesperrt or l_ent == "" or not (a.id in ("modus", "leistung") or l_korrektur):'),
 ('if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):',
  'if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id == "modus" or l_korrektur):'),
 ('if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):',
  'if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung", "pruefung") or l_korrektur):'),
 # schreiben, warten, wiederholen
 ('yield Warte(lambda: w.zustand(l_ent) not in FEHLT, 30)', 'yield Warte(lambda: w.zustand(l_ent) not in FEHLT, 10)'),
 ('yield Warte(lambda: w.zustand(l_ent) not in FEHLT, 30)', 'pass'),
 ('yield Aufruf("number.set_value", l_ent, {"value": l_soll}, weiter=True)',
  'yield Aufruf("number.set_value", l_ent, {"value": l_soll}, weiter=False)'),
 ('yield Aufruf("number.set_value", l_ent, {"value": l_soll}, weiter=True)',
  'yield Aufruf("number.set_value", l_ent, {"value": float(l_soll)}, weiter=True)'),
 ('            yield Warte(ok, 10)\n', '            yield Warte(ok, 5)\n'),
 ('            if not ok() and i < 3:\n', '            if not ok() and i < 2:\n'),
 ('                yield Pause(i * 10)\n            if ok() or i >= 3:', '                yield Pause(10)\n            if ok() or i >= 3:'),
 ('            if ok() or i >= 3:\n', '            if ok() or i >= 2:\n'),
 ('            if ok() or i >= 3:\n', '            if i >= 3:\n'),
 # melden
 ('art = "art_laden" if l_modus == LADEN else "art_entladen"', 'art = "art_laden"'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_ok and l_korrektur and not l_frisch:'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_ok and l_korrektur and l_ist is not None:'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_korrektur and not l_frisch and l_ist is not None:'),
 ('x["l_korrektur"].format(art=x[art], ist=runden(l_ist), soll=l_soll)',
  'x["l_korrektur"].format(art=x[art], ist=l_ist, soll=l_soll)'),
 ('x["l_fehler_hand" if hand else "l_fehler"].format(art=x[art], soll=l_soll, jetzt=w.zustand(l_ent),',
  'x["l_fehler_hand" if hand else "l_fehler"].format(art=x[art], soll=l_soll, jetzt=runden(w.zustand(l_ent)),'),
 ('            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:\n                yield self._melde("fehler", '
  '"fehler_titel", text, log_text)\n\n    def _automatik',
  '            if a.id != "pruefung" or w.jetzt().minute % 15 < 5:\n                yield self._melde("fehler", '
  '"fehler_titel", text, log_text)\n\n    def _automatik'),
 ('            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:\n                yield self._melde("fehler", '
  '"fehler_titel", text, log_text)\n\n    def _automatik',
  '            yield self._melde("fehler", "fehler_titel", text, log_text)\n\n    def _automatik'),
 # Aufruf am Ende des Laufs
 ('        yield from self._leistung(w, a, gesperrt, hand)\n', '        yield from self._leistung(w, a, False, hand)\n'),
 # ---- ab 1.47.0 (B-073): Rückfall-Hinweis ----
 ('rf_soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(rf_modus, "")',
  'rf_soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.laden}.get(rf_modus, "")'),
 ('rf_vorher = w.zustand(r.steuermodus)\n', 'rf_vorher = o.auto\n'),
 ('rf_start = w.jetzt().timestamp()\n', 'rf_start = w.jetzt().timestamp() + 5\n'),
 ('rf_melden = a.id != "pruefung" or w.jetzt().minute % 30 < 5', 'rf_melden = True'),
 ('rf_melden = a.id != "pruefung" or w.jetzt().minute % 30 < 5', 'rf_melden = a.id != "pruefung"'),
 ('rf_korrektur = (a.id in ("pruefung", "start") and not gesperrt', 'rf_korrektur = (a.id == "pruefung" and not gesperrt'),
 ('rf_korrektur = (a.id in ("pruefung", "start") and not gesperrt', 'rf_korrektur = (a.id in ("pruefung", "start", "modus") and not gesperrt'),
 ('and not gesperrt and not hand and rf_soll != "" and w.gibt_es(r.modus)', 'and not hand and rf_soll != "" and w.gibt_es(r.modus)'),
 ('and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120', 'and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 60'),
 ('and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120', 'and rf_seit is not None'),
 ('.total_seconds() > 120 and rf_vorher in rf_abw)', '.total_seconds() > 120)'),
 ('rf_gesetzt = rf_korrektur and w.zustand(r.steuermodus) == rf_soll', 'rf_gesetzt = rf_korrektur'),
 ('if rf_gesetzt and w.zustand(r.modus) == rf_modus:', 'if rf_gesetzt:'),
 ('rest = 60 - (w.jetzt().timestamp() - rf_start)', 'rest = 70 - (w.jetzt().timestamp() - rf_start)'),
 ('rest = 60 - (w.jetzt().timestamp() - rf_start)', 'rest = 50 - (w.jetzt().timestamp() - rf_start)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll or w.zustand(r.modus) != rf_modus, int(round(max(rest, 1))))',
  'yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll, int(round(max(rest, 1))))'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll or w.zustand(r.modus) != rf_modus, int(round(max(rest, 1))))',
  'yield Warte(lambda: w.zustand(r.modus) != rf_modus, int(round(max(rest, 1))))'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll or w.zustand(r.modus) != rf_modus, int(round(max(rest, 1))))',
  'yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll or w.zustand(r.modus) != rf_modus, 60)'),
 ('if w.zustand(r.modus) == rf_modus and w.zustand(r.steuermodus) == rf_vorher:', 'if w.zustand(r.steuermodus) == rf_vorher:'),
 ('if w.zustand(r.modus) == rf_modus and w.zustand(r.steuermodus) == rf_vorher:',
  'if w.zustand(r.modus) == rf_modus and w.zustand(r.steuermodus) != rf_soll:'),
 ('x["rueckfall"].format(vorher=rf_vorher, soll=rf_soll,', 'x["rueckfall"].format(vorher=rf_soll, soll=rf_vorher,'),
 ('                if rf_melden:\n                    yield self._melde("fehler", "fehler_titel", text, log_text)',
  '                if rf_melden:\n                    yield self._melde("korrektur", "fehler_titel", text, log_text)'),
 ('                if rf_melden:\n                    yield self._melde("fehler", "fehler_titel", text, log_text)',
  '                yield self._melde("fehler", "fehler_titel", text, log_text)'),
 ('modus=self._modus(x, rf_modus))\n                                  for x in (t, tl))\n'
  '                yield self._log(log_text)\n',
  'modus=self._modus(x, rf_modus))\n                                  for x in (t, tl))\n'),
 # B-118 Handbetrieb
 ('hand = isinstance(hb_ts, numbers.Number) and hb_ts > w.jetzt().timestamp()', 'hand = False'),
 ('hand = isinstance(hb_ts, numbers.Number) and hb_ts > w.jetzt().timestamp()',
  'hand = isinstance(hb_ts, numbers.Number) and hb_ts >= w.jetzt().timestamp()'),
 ('hand = isinstance(hb_ts, numbers.Number) and hb_ts > w.jetzt().timestamp()', 'hand = hb_ts is not None'),
 ('hb_ts = w.attribut(r.handbetrieb, "timestamp") if r.handbetrieb else None', 'hb_ts = None'),
 ('            korrektur = abweichung and not hand\n', '            korrektur = abweichung\n'),
 ('and l_ruhig and not _passt(l_ist, l_soll) and not hand', 'and l_ruhig and not _passt(l_ist, l_soll)'),
 ('if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):',
  'if hand and abweichung and soll != "":'),
 ('if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):',
  'if hand and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):'),
 ('if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):',
  'if False:'),
 ('if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):',
  'if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 10):'),
 ('yield self._log(tl["hand"].format(bis=zeit_text(w, hb_ts, tl["hand_zeit"]), ist=ist, modus=self._modus(tl, modus)))',
  'yield self._log(tl["hand"].format(bis=zeit_text(w, hb_ts, tl["hand_zeit"]), ist=soll, modus=self._modus(tl, modus)))'),
 ('yield from self._leistung(w, a, gesperrt, hand)', 'yield from self._leistung(w, a, gesperrt)'),
 ('and not gesperrt and not hand and rf_soll != ""', 'and not gesperrt and rf_soll != ""'),
 # B-175 (ab 1.73.2): „auto“ vor der Meldung, nur solange der beendete Modus noch eingestellt ist
 ('if w.zustand(r.modus) == AUTOMATIK and (\n                    w.zustand(r.steuermodus) == beendet\n',
  'if False and (\n                    w.zustand(r.steuermodus) == beendet\n'),
 ('if w.zustand(r.modus) == AUTOMATIK and (\n                    w.zustand(r.steuermodus) == beendet\n',
  'if (\n                    w.zustand(r.steuermodus) == beendet\n'),
 ('beendet = o.laden if war == LADEN else o.entladen', 'beendet = o.laden'),
 ('beendet = o.laden if war == LADEN else o.entladen', 'beendet = o.entladen'),
 ('                    w.zustand(r.steuermodus) == beendet\n', '                    w.zustand(r.steuermodus) != o.auto\n'),
 ('                yield Aufruf("select.select_option", r.steuermodus, {"option": o.auto}, weiter=True)\n',
  '                yield Aufruf("select.select_option", r.steuermodus, {"option": o.auto}, weiter=False)\n'),
 # Laden & Halten endet, während die Entladesperre geschrieben wird: sie darf nicht bleiben
 ('or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren and not self._haelt(w))', ''),
 ('or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren and not self._haelt(w))',
  'or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren)'),
 ('or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren and not self._haelt(w))',
  'or (w.zustand(r.steuermodus) == o.sperren and not self._haelt(w))'),
 ('return self._an(w, self.r.halten) and self._an(w, self.r.merker)', 'return self._an(w, self.r.halten)'),
 ('return self._an(w, self.r.halten) and self._an(w, self.r.merker)', 'return self._an(w, self.r.merker)'),
 ('direkt_gesperrt = sperre_direkt and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)',
  'direkt_gesperrt = sperre_direkt and w.zustand(r.steuermodus) == o.sperren'),
 ('direkt_gesperrt = sperre_direkt and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)',
  'direkt_gesperrt = sperre_direkt and self._haelt(w)'),
 ('o.entladen, o.sperren, "unavailable"', 'o.entladen, "unavailable"'),
 # B-175: was eine andere Funktion seither gestellt hat, bleibt
 ('and not sperre_bleibt and not seither_gestellt and not ende_fertig:', 'and not sperre_bleibt and not ende_fertig:'),
 # „auto“ steht schon, Laden & Halten hält wieder (w17, w18, Lade-Bremse 18, ohne Option 19)
 ('or (ist == o.auto and a.alt == LADEN and not self._an(w, r.bremse)', 'or (False and a.alt == LADEN and not self._an(w, r.bremse)'),
 ('or (ist == o.auto and a.alt == LADEN and not self._an(w, r.bremse)', 'or (ist == o.auto and not self._an(w, r.bremse)'),
 ('or (ist == o.auto and a.alt == LADEN and not self._an(w, r.bremse)', 'or (ist == o.auto and a.alt == LADEN'),
 ('\n                                      and o.sperren in (w.attribut(r.steuermodus, "options") or []))))', ')))'),
 ('and modus == AUTOMATIK and self._haelt(w)\n', 'and modus == AUTOMATIK and self._an(w, r.merker)\n'),
 ('and modus == AUTOMATIK and self._haelt(w)\n', 'and modus == AUTOMATIK and self._an(w, r.halten)\n'),
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.alt == LADEN'),
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None'),
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == ENTLADEN'),
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (a.id == "modus" and a.user_id is None and a.alt == LADEN'),
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (modus == AUTOMATIK and a.user_id is None and a.alt == LADEN'),
 ('and ist not in (o.auto, o.laden, o.entladen, o.sperren, "unavailable", "unknown", "")', 'and ist not in (o.auto,)'),
 ('and seit is not None and gestellt is not None and gestellt > seit)', ')'),
 # ---- ab 1.74.0 ----
 # B-178: der Lauf, der den Modus beendet, stellt einmal um
 ('and not seither_gestellt and not ende_fertig:', 'and not seither_gestellt:'),
 ('if w.zustand(r.steuermodus) in FEHLT:\n                yield Warte(', 'if False:\n                yield Warte('),
 ('w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 15)', 'w.zustand(r.steuermodus) not in FEHLT, 15)'),
 ('w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 15)',
  'w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 14)'),
 ('w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 15)',
  'w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 20)'),
 ('or (w.zustand(r.steuermodus) == o.auto and not self._haelt(w))\n', ''),
 ('or (w.zustand(r.steuermodus) == o.auto and not self._haelt(w))\n', 'or w.zustand(r.steuermodus) == o.auto\n'),
 ('if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):', 'if False:'),
 ('if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):',
  'if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) != o.auto:'),
 ('if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):',
  'if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) == beendet:'),
 ('if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):',
  'if w.zustand(r.steuermodus) in (beendet, *FEHLT):'),
 ('rest = 16 - (w.jetzt() - (w.geaendert(r.modus) or w.jetzt())).total_seconds()', 'rest = 16'),
 ('rest = 16 - (w.jetzt() - (w.geaendert(r.modus) or w.jetzt())).total_seconds()',
  'rest = 14 - (w.jetzt() - (w.geaendert(r.modus) or w.jetzt())).total_seconds()'),
 ('w.zustand(r.steuermodus) == o.auto or w.zustand(r.modus) != AUTOMATIK, int(round(max(rest, 1))))',
  'w.zustand(r.steuermodus) == o.auto, int(round(max(rest, 1))))'),
 ('w.zustand(r.steuermodus) == o.auto or w.zustand(r.modus) != AUTOMATIK, int(round(max(rest, 1))))',
  'w.zustand(r.modus) != AUTOMATIK, int(round(max(rest, 1))))'),
 ('w.zustand(r.steuermodus) == o.auto and nach is not None and nach <= 15\n', 'w.zustand(r.steuermodus) == o.auto\n'),
 ('w.zustand(r.steuermodus) == o.auto and nach is not None and nach <= 15\n',
  'w.zustand(r.steuermodus) == o.auto and nach is not None and nach < 15\n'),
 ('ende_auto = (w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) == o.auto and',
  'ende_auto = (w.zustand(r.modus) == AUTOMATIK and'),
 ('nach <= 15\n                         and not self._haelt(w))', 'nach <= 15)'),
 ('ende_auto = (w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus)', 'ende_auto = (w.zustand(r.steuermodus)'),
 ('a.id == "modus" and a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None',
  'a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None'),
 ('a.id == "modus" and a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None',
  'a.id == "modus" and a.daten != NACHHOLEN and modus == AUTOMATIK and a.neu is not None'),
 ('                           and a.user_id is None and a.alt in (LADEN, ENTLADEN) and nach is not None\n',
  '                           and a.alt in (LADEN, ENTLADEN) and nach is not None\n'),
 ('                           and a.user_id is None and a.alt in (LADEN, ENTLADEN) and nach is not None\n',
  '                           and a.user_id is None and nach is not None\n'),
 ('                           and a.user_id is None and a.alt in (LADEN, ENTLADEN) and nach is not None\n',
  '                           and a.user_id is None and a.alt == LADEN and nach is not None\n'),
 ('and (nach >= 0 or self._beendet == seit) and nach <= 15', 'and nach >= 0 and nach <= 15'),
 ('and (nach >= 0 or self._beendet == seit) and nach <= 15', 'and self._beendet == seit and nach <= 15'),
 ('and (nach >= 0 or self._beendet == seit) and nach <= 15', 'and nach <= 15'),
 ('and (nach >= 0 or self._beendet == seit) and nach <= 15', 'and (nach >= 0 or self._beendet == seit)'),
 ('and (nach >= 0 or self._beendet == seit) and nach <= 15 and not self._haelt(w))',
  'and (nach >= 0 or self._beendet == seit) and nach <= 15)'),
 ('                yield from self._automatik(w, eid)\n',
  '                yield Aufruf("input_select.select_option", eid, {"option": AUTOMATIK})\n'),
 ('            yield from self._automatik(w, r.modus)\n',
  '            yield Aufruf("input_select.select_option", r.modus, {"option": AUTOMATIK})\n'),
 # B-178/B-180: Zusatz-Aktionen und Meldung nebeneinander
 ('yield Zugleich(zweige=((self._skript(w, sperre_gilt=True),) if ende_auto else ()) + (self._nur(meldung),))',
  'yield from self._skript(w, sperre_gilt=True) if ende_auto else ()\n            yield meldung'),
 ('yield Zugleich(zweige=((self._skript(w, sperre_gilt=True),) if ende_auto else ()) + (self._nur(meldung),))',
  'yield meldung\n            yield from self._skript(w, sperre_gilt=True) if ende_auto else ()'),
 ('yield Zugleich(zweige=((self._skript(w, sperre_gilt=True),) if ende_auto else ()) + (self._nur(meldung),))',
  'yield Zugleich(zweige=(self._skript(w, sperre_gilt=True), self._nur(meldung)))'),
 ('self._skript(w, sperre_gilt=True)', 'self._skript(w)'),
 ('((self._skript(w),) if modus == AUTOMATIK else ())', '(self._skript(w),)'),
 ('((self._skript(w),) if modus == AUTOMATIK else ())', '((self._skript(w, sperre_gilt=True),) if modus == AUTOMATIK else ())'),
 ('                    yield Zugleich(zweige=((self._skript(w),) if modus == AUTOMATIK else ())\n'
  '                                   + ((self._korrigiert(ist, modus, soll),) if korrektur else ()))\n',
  '                    yield from self._skript(w) if modus == AUTOMATIK else ()\n'
  '                    yield from self._korrigiert(ist, modus, soll) if korrektur else ()\n'),
 ('                    yield Zugleich(zweige=((self._skript(w),) if modus == AUTOMATIK else ())\n'
  '                                   + ((self._korrigiert(ist, modus, soll),) if korrektur else ()))\n',
  '                    yield from self._korrigiert(ist, modus, soll) if korrektur else ()\n'
  '                    yield from self._skript(w) if modus == AUTOMATIK else ()\n'),
 ('        yield Pause(3)\n        if w.zustand(self.r.steuermodus) in', '        yield Pause(4)\n        if w.zustand(self.r.steuermodus) in'),
 ('if w.zustand(self.r.steuermodus) in (self.o.auto, *FEHLT) and', 'if'),
 ('if w.zustand(self.r.steuermodus) in (self.o.auto, *FEHLT) and', 'if w.zustand(self.r.steuermodus) == self.o.auto and'),
 # B-180: „gesetzt“ gleich nach den Versuchen, nicht erst nach Meldung und Zusatz-Aktionen
 ('                elif not sperre_da():\n', '                if w.zustand(r.steuermodus) != soll and not sperre_da():\n'),
 # B-182: Ziel und Ende frisch gelesen
 ('and ((w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not self._altes_ende(w, a))',
  'and (a.id in ("ziel", "ende") or (w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not self._altes_ende(w, a))'),
 ('and ((w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not self._altes_ende(w, a))',
  'and (a.id == "ziel" or (w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not self._altes_ende(w, a))'),
 ('zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not', 'zahl(w.attribut(r.ende, "timestamp"), 0) and not'),
 ('zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not', 'zahl(w.attribut(r.ende, "timestamp"), 0) - 3 and not'),
 ('                   or self._ziel_erreicht(w))):\n', '                   )):\n'),
 ('- 2 and not self._altes_ende(w, a))', '- 2)'),
 ('return (a.id != "start" and w.gibt_es(self.r.modus)', 'return (w.gibt_es(self.r.modus)'),
 ('(m - e).total_seconds() > 5 and', '(m - e).total_seconds() >= 5 and'),
 ('(m - e).total_seconds() > 5 and', '(m - e).total_seconds() > 6 and'),
 ('and (w.jetzt() - m).total_seconds() < 600)', 'and (w.jetzt() - m).total_seconds() <= 600)'),
 ('and (w.jetzt() - m).total_seconds() < 600)', 'and (w.jetzt() - m).total_seconds() < 599)'),
 ('and (w.jetzt() - m).total_seconds() < 600)', ')'),
 ('grund = "grund_ziel" if a.id != "ende" and self._ziel_erreicht(w) else', 'grund = "grund_ziel" if self._ziel_erreicht(w) else'),
 ('grund = "grund_ziel" if a.id != "ende" and self._ziel_erreicht(w) else',
  'grund = "grund_ziel" if a.id == "ziel" or (a.id != "ende" and self._ziel_erreicht(w)) else'),
 # B-182/B-183: was Prüfung und Neustart richtigstellen
 ('rf_abw = {AUTOMATIK: (o.laden, o.entladen),', 'rf_abw = {AUTOMATIK: (o.laden,),'),
 ('rf_abw = {AUTOMATIK: (o.laden, o.entladen),', 'rf_abw = {AUTOMATIK: (o.laden, o.entladen, o.sperren),'),
 ('LADEN: (o.auto, o.entladen, o.sperren),\n', 'LADEN: (o.auto, o.sperren),\n'),
 ('LADEN: (o.auto, o.entladen, o.sperren),\n', 'LADEN: (o.auto, o.entladen),\n'),
 ('LADEN: (o.auto, o.entladen, o.sperren),\n', 'LADEN: (o.entladen, o.sperren),\n'),
 ('ENTLADEN: (o.auto, o.laden, o.sperren)}', 'ENTLADEN: (o.auto, o.sperren)}'),
 ('ENTLADEN: (o.auto, o.laden, o.sperren)}', 'ENTLADEN: (o.auto, o.laden)}'),
 ('ENTLADEN: (o.auto, o.laden, o.sperren)}', 'ENTLADEN: (o.laden, o.sperren)}'),
 ('and modus == rf_modus and ist in rf_abw)', ')'),
 # B-183: was die Warnung verspricht
 ('(("fehler_hand" if hand else "fehler") if jetzt_auf in rf_abw\n', '("fehler" if jetzt_auf in rf_abw\n'),
 ('(("fehler_hand" if hand else "fehler") if jetzt_auf in rf_abw\n', '(("fehler_hand" if hand else "fehler") if True\n'),
 ('else "fehler_weg" if jetzt_auf in FEHLT else "fehler_sonst")', 'else "fehler_sonst")'),
 ('else "fehler_weg" if jetzt_auf in FEHLT else "fehler_sonst")', 'else "fehler_weg")'),
 ('x["l_fehler_hand" if hand else "l_fehler"]', 'x["l_fehler"]'),
 # B-184: vor jedem Versuch neu lesen
 ('                    if not sperre_da():\n', '                    if True:\n'),
 ('or i >= 5 or sperre_da():', 'or i >= 5:'),
 ('                elif not sperre_da():\n', '                else:\n'),
 ('soll == o.auto and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)  # noqa', 'soll == o.auto and w.zustand(r.steuermodus) == o.sperren  # noqa'),
 ('soll == o.auto and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)  # noqa', 'w.zustand(r.steuermodus) == o.sperren and self._haelt(w)  # noqa'),
 # B-208: der Akku-Modus heißt auch im Text englisch
 ('else helferwert(modus, self.e.sprache)', 'else modus'),
 # B-176: Bedingung vor dem Einreihen
 ('return a.id not in ("einstellung", "direkt") or (len(self.e.erlaubt) > 0', 'return True or (len(self.e.erlaubt) > 0'),
 ('return a.id not in ("einstellung", "direkt") or (len(self.e.erlaubt) > 0', 'return a.id != "direkt" or (len(self.e.erlaubt) > 0'),
 ('return a.id not in ("einstellung", "direkt") or (len(self.e.erlaubt) > 0', 'return a.id not in ("einstellung", "direkt") and (len(self.e.erlaubt) > 0'),
 # 1.x 1.79.0: kurze Ausfälle (B-238), Helfer gleich sichern (B-251)
 ('            yield SICHERN\n            # ab 1.74.0 (B-178)', '            # ab 1.74.0 (B-178)'),
 ('if (a.id == "modus" and not gesperrt and a.alt is not None', 'if (not gesperrt and a.alt is not None'),
 ('if (a.id == "modus" and not gesperrt and a.alt is not None', 'if (a.id == "modus" and a.alt is not None'),
 ('and a.alt != a.neu\n                and a.neu not in ("unavailable", "unknown")):', 'and a.alt != a.neu):'),
 ('and a.alt is not None and a.neu is not None and a.alt != a.neu\n', 'and a.neu is not None and a.alt != a.neu\n'),
 ('and a.alt is not None and a.neu is not None and a.alt != a.neu\n', 'and a.alt is not None and a.alt != a.neu\n'),
 ('and a.alt is not None and a.neu is not None and a.alt != a.neu\n', 'and a.alt is not None and a.neu is not None\n'),
]

GLEICHWERTIG = {
 # nur Zahl gegen Gleitkommazahl im Dienstaufruf: der Prüfstand speichert den Wert als Text, die Spur vergleicht als JSON
 # B-073: „gesperrt“ gibt es nur bei modus/leistung/einstellung/direkt, rf_korrektur verlangt pruefung/start (wie im Blueprint)
 ('and not gesperrt and not hand and rf_soll != "" and w.gibt_es(r.modus)', 'and not hand and rf_soll != "" and w.gibt_es(r.modus)'),
 # B-073: rf_korrektur weiter gefasst ändert nichts – rf_gesetzt verlangt, dass der Abgleich im selben Lauf den Steuermodus
 # gesetzt hat, und der setzt bei Prüfung/Start nur unter derselben Bedingung (korrektur); bei „modus“ steht der Akku-Modus
 # keine 120 s
 ('rf_korrektur = (a.id in ("pruefung", "start") and not gesperrt', 'rf_korrektur = (a.id in ("pruefung", "start", "modus") and not gesperrt'),
 ('and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120', 'and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 60'),
 ('and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120', 'and rf_seit is not None'),
 # B-073: ohne die Modus-Prüfung vor dem Warten endet das Warten sofort (Modus anders), und die Prüfung danach verlangt ihn
 ('if rf_gesetzt and w.zustand(r.modus) == rf_modus:', 'if rf_gesetzt:'),
 # B-118: rf_korrektur ohne „not hand“ ändert nichts – im Handbetrieb setzt der Abgleich bei Prüfung/Start nichts, also
 # gilt rf_gesetzt nie (der Steuermodus steht dann nicht auf rf_soll, sonst gäbe es nichts zu korrigieren)
 ('and not gesperrt and not hand and rf_soll != ""', 'and not gesperrt and rf_soll != ""'),
 # B-175: Prüfung und Neustart korrigieren bei „Automatik“ nur „Laden“ und „Entladen“ – die schließt die nächste Zeile aus
 ('seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN', 'seither_gestellt = (modus == AUTOMATIK and a.user_id is None and a.alt == LADEN'),
 # B-178: Hat inzwischen jemand einen anderen Modus gewählt, endet das Warten sofort (dieselbe Bedingung steht im Warten)
 ('if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):',
  'if w.zustand(r.steuermodus) in (beendet, *FEHLT):'),
 # B-178: Prüfung und Neustart haben keinen neuen Zustand („a.neu“), andere Auslöser kommen nicht bis hierher
 ('a.id == "modus" and a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None',
  'a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None'),
 # B-184: „nicht schreiben“ und „Schluss“ prüfen im selben Augenblick dasselbe – eines genügt, wie im Blueprint stehen beide da
 ('                    if not sperre_da():\n', '                    if True:\n'),
 ('or i >= 5 or sperre_da():', 'or i >= 5:'),
 # B-176: „einstellung“ (Ziel, Höchstdauer) kommt beim Verbindungsabbruch nicht vor; ein Lauf ohne Sperre tut nichts
 ('return a.id not in ("einstellung", "direkt") or (len(self.e.erlaubt) > 0', 'return a.id != "direkt" or (len(self.e.erlaubt) > 0'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    liste = M
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        liste = M[k::n]
    sys.exit(0 if probe("steuerung_kern.py", "steuerung_s1.py", liste, GLEICHWERTIG) else 1)
