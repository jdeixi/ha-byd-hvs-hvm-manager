"""Fehlerprobe für S-1 Laden & Halten: Jede absichtliche Änderung am Kern muss mindestens eine Spur kippen.

  python3 dev/s1/halten_fehlerprobe.py [ab [bis]]     (mit Nummern: nur diese Änderungen, z. B. „137“ oder „0 70“)

Kopiert die Integration in einen Ordner auf Zeit, baut je eine Änderung ein und fährt ``halten_s1.py pruefen`` damit.
Stand 27.12. (1.x d9b92de, Paket 1.79.0): 266 von 272 gefangen, 6 gleichwertig (Gründe bei ``GLEICHWERTIG``).
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "custom_components" / "byd_hvs_manager"
GLEICHWERTIG = {
    # ein Lauf bei „unavailable“ tut nichts
    'AufZustand("geladen", (r.modus,), von=LADEN, nicht_nach=FEHLT)',
    # B-088: ohne eingetragenen Merker liefert zustand("")/zustand(None) „unknown“, nie „off“ – die Abfrage
    # spiegelt nur den Blueprint (t_brake not in ['', none])
    'lambda w: r.bremse not in ("", None) and w.zustand(r.bremse) == "off"',
    # B-088: ohne Merker der Sperre nimmt kein Zweig „bremse_frei“ (die Zweige der Notstromreserve nennen nur
    # ihre eigenen Auslöser) – anders nur, wenn der Merker zwischen Auslösen und Lauf angeht
    '"entladen", "bremse_frei") and not s.merker_an:',
    # B-184: das Warten danach hört bei „aus“ oder anderem Akku-Modus sofort auf
    ('and i < 5 and w.zustand(r.halten) == "on" and w.zustand(r.modus) == AUTOMATIK:', 'and i < 5:'),
    # B-216: Holt der Takt nur noch die Reserve nach, obwohl der Schalter beim Auslösen an war, dann ist er bei Beginn des Laufs schon aus – und
    # bis zur Abfrage wartet dieser Lauf nie
    ('not s.an or (a.id == "nachholen" and not verpasst)) and', 'not s.an) and'),
    # B-214: ``_vorbei`` prüft den Akku-Modus gleich danach selbst, und hinter diesem Zweig nimmt keiner mehr „nachholen“ oder „start“
    ('and modus == AUTOMATIK and s.nachzuholen)', 'and s.nachzuholen)'),
}
M = [
 ('m_bis <= jetzt + 60)', 'm_bis <= jetzt + 30)'),
 ('fall = "laden"', 'fall = "abgleich"'),
 ('if w.zustand(r.steuermodus) == e.opt_sperren and i < 5:', 'if w.zustand(r.steuermodus) == e.opt_sperren and i < 4:'),
 ('yield Pause(i * 10)\n            if w.zustand(r.steuermodus) != e.opt_sperren or i >= 5', 'yield Pause(i * 5)\n            if w.zustand(r.steuermodus) != e.opt_sperren or i >= 5'),
 ('(s.minute if a.id == "abgleich" else w.jetzt().minute) % 30 < 5', '(s.minute if a.id == "abgleich" else w.jetzt().minute) % 30 < 4'),
 ('if m_bis <= w.jetzt().timestamp() + 300:', 'if m_bis <= w.jetzt().timestamp() + 200:'),
 ('yield Warte(lambda: w.zustand(r.halten) != "on" or self._ausfall(w), 20)', 'yield Warte(lambda: w.zustand(r.halten) != "on" or self._ausfall(w), 15)'),
 ('(w.jetzt() - seit).total_seconds() > 120', '(w.jetzt() - seit).total_seconds() > 100'),
 # ab 1.44.6 (B-079)
 ('return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)', 'return True'),
 ('return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)', 'return a.user_id is not None'),
 ('return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)', 'return a.user_id is None or (s.ausgeloest_ts < bis_ts and not s.eigen)'),
 ('return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)', 'return a.user_id is not None or (s.ausgeloest_ts > bis_ts and not s.eigen)'),
 ('ausgeloest_ts=ausgeloest.timestamp()', 'ausgeloest_ts=0.0'),
 ('or (a.id == "ausfall" and s.an)', 'or (a.id == "ausfall" and s.an and False)'),
 ('yield Pause(20)\n        # Während des Wartens', 'yield Pause(25)\n        # Während des Wartens'),
 ('yield Warte(lambda: self._reserve_gleich(w, s.vorher), 120)', 'yield Warte(lambda: self._reserve_gleich(w, s.vorher), 60)'),
 ('if a.id != "nachholen" or ok or verpasst:', 'if True:'),
 ('hoch = not ok and halten > 95 and ist_zahl(w.zustand(r.reserve))\n        gekappt = halten < min(ganz(s.ziel), '
  'ganz(s.soc if s.soc >= 0 else s.ziel))\n\n        def text(t: Any) -> str:\n            if not ok:\n                '
  'return t["r_nicht"].format(h=halten, res=w.zustand(r.reserve),\n                                           '
  'hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])\n',
  'hoch = not ok and halten > 94 and ist_zahl(w.zustand(r.reserve))\n        gekappt = halten < min(ganz(s.ziel), '
  'ganz(s.soc if s.soc >= 0 else s.ziel))\n\n        def text(t: Any) -> str:\n            if not ok:\n                '
  'return t["r_nicht"].format(h=halten, res=w.zustand(r.reserve),\n                                           '
  'hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])\n'),
 ('if ok or a.id not in ("nachholen", "start"):', 'if True:'),
 ('return min(max(ganz(zahl(wert, 95)), 50), 100)', 'return min(max(ganz(zahl(wert, 95)), 40), 100)'),
 ('AufVorlage("ausfall", lambda w: w.zustand(r.halten) == "on" and self._ausfall(w), 30)', 'AufVorlage("ausfall", lambda w: w.zustand(r.halten) == "on" and self._ausfall(w), 20)'),
 ('AufVorlage("entlaedt", self._entlaedt, 300)', 'AufVorlage("entlaedt", self._entlaedt, 240)'),
 ('and (p if e.vorzeichen == "discharge" else 0 - p) > 150)', 'and (p if e.vorzeichen == "discharge" else p) > 150)'),
 ('AufTakt("nachholen", 15)', 'AufTakt("nachholen", 10)'),
 ('if a.id in ("abgleich", "entlaedt", "ausfall_sofort", "entladen", "bremse_frei") and not s.merker_an:', 'if a.id in ("abgleich", "entlaedt", "ausfall_sofort", "bremse_frei") and not s.merker_an:'),
 ('max_tage = min(max(float(v), 1), 14)', 'max_tage = min(max(float(v), 2), 14)'),
 ('yield self._melde("halten" if ok else "fehler", "titel", text, s)\n\n    # ---------- Laden beendet',
  'yield self._melde("halten", "titel", text, s)\n\n    # ---------- Laden beendet'),
 ('vor = t["vor_ziel"] if a.id == "geladen" and s.soc < s.ziel - 0.5 else ""', 'vor = t["vor_ziel"] if a.id == "geladen" and s.soc < s.ziel - 1 else ""'),
 ('"s_bremse": "wartet mit der Entladesperre', '"s_bremse": "wartet auf die Entladesperre'),
 ('yield Pause(3)\n            yield from self._skript()\n\n    def _geloest', 'yield Pause(2)\n            yield from self._skript()\n\n    def _geloest'),
 ('if umgestellt:\n                yield self._modus(w, AUTOMATIK)\n            if m_wr_da', 'if umgestellt and False:\n                yield self._modus(w, AUTOMATIK)\n            if m_wr_da'),
 ('stop_charge = a.id in ("aus", "ende", "bis", "ausfall") or (a.id == "start" and s.an)', 'stop_charge = a.id in ("aus", "ende", "ausfall") or (a.id == "start" and s.an)'),
 ('or (a.id == "geladen" and s.an and a.neu == ENTLADEN)', 'or (a.id == "geladen" and a.neu == ENTLADEN)'),
 ('if a.id == "bis" and s.an and s.bis_ts > s.grenze_ts:\n            yield self._bis_setzen(s.grenze_ts)', 'if a.id == "bis" and s.an and s.bis_ts > s.grenze_ts + 1e9:\n            yield self._bis_setzen(s.grenze_ts)'),
 ('"r_bei": " at {max} % (highest backup reserve)"', '"r_bei": " at {max} % (highest reserve)"'),
 ('"datum": "%d %b %H:%M"', '"datum": "%d.%m. %H:%M"'),
 ('return Logbuch(self.tl["log"], text, self.r.halten)', 'return Logbuch(self.tl["log"], text, self.r.modus)'),
 ('return r.steuermodus in ("", None) or w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT)', 'return r.steuermodus in ("", None) or w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)'),
 ('halten_soll = max(5, min(ganz(ziel), ganz(soc if soc >= 0 else ziel), reserve_max))', 'halten_soll = max(5, min(ganz(ziel), ganz(soc if soc >= 0 else ziel), reserve_max)) + 1'),
 ('if not WERTE_MUSTER.match(t):', 'if False:'),
 ('netzladen = _schalter(werte.get("n"), e.netzladen)', 'netzladen = e.netzladen'),
 ('sperre=_schalter(werte.get("s"), e.sperre)', 'sperre=e.sperre'),
 ('yield Aufruf("input_number.set_value", r.vorher, {"value": max(5, ganz(zahl(w.zustand(r.reserve), 5), 5))})', 'yield Aufruf("input_number.set_value", r.vorher, {"value": max(5, ganz(zahl(w.zustand(r.reserve), 5), 5)) + 1})'),
 ('bei=t["r_bei"].format(max=s.reserve_max) if ganz(s.ziel) > s.reserve_max else ""',
  'bei=t["r_bei"].format(max=s.reserve_max) if ganz(s.ziel) >= s.reserve_max else ""'),
 ('yield Warte(lambda: self._steuermodus_fertig(w), 180)\n            yield Pause(20)\n            if w.zustand(r.halten) != "on":', 'yield Warte(lambda: self._steuermodus_fertig(w), 150)\n            yield Pause(20)\n            if w.zustand(r.halten) != "on":'),
 ('if m_wr_da and not m_ausfall and (umgestellt or a.id in ("geladen", "entladen")):', 'if m_wr_da and (umgestellt or a.id in ("geladen", "entladen")):'),
 ('if bremse:\n            if ist != e.opt_sperren:', 'if bremse:\n            if True:'),
 ('elif a.id == "geladen":\n            fall = "halten"', 'elif a.id in ("geladen", "nachholen"):\n            fall = "halten"'),
 ('nachgeholt = not m_an and a.id != "aus"', 'nachgeholt = not m_an'),
 ('if m_an and w.zustand(r.halten) == "on":', 'if w.zustand(r.halten) == "on":'),
 ('AufZustand("ziel", (r.ziel,), nicht_nach=FEHLT)', 'AufZustand("ziel", (r.ziel,))'),
 ('AufZustand("geladen", (r.modus,), von=LADEN, nicht_nach=FEHLT)', 'AufZustand("geladen", (r.modus,), von=LADEN)'),
 ('(m_merker and m_wr_da and not sperre_steht and w.zustand(r.steuermodus) == e.opt_auto',
  '(m_merker and m_wr_da and not sperre_steht and w.zustand(r.steuermodus) != e.opt_sperren'),
 # ab 1.45.1 (B-085): aus und gleich wieder ein
 ('if (a.id == "aus" or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "on":', 'if False:'),
 ('if (a.id == "aus" or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "on":', 'if w.zustand(r.halten) == "on":'),
 ('if (a.id == "aus" or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "on":',
  'if (a.id == "aus" or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "off":'),
 ('if a.id != "aus" and s.an and (a.id != "nachholen" or verpasst) and w.zustand(r.halten) == "on":', 'if w.zustand(r.halten) == "on":'),
 ('if a.id != "aus" and s.an and (a.id != "nachholen" or verpasst) and w.zustand(r.halten) == "on":', 'if a.id != "aus":'),
 ('if a.id != "aus" and s.an and (a.id != "nachholen" or verpasst) and w.zustand(r.halten) == "on":', 'if a.id not in ("aus", "ende") and s.an and w.zustand(r.halten) == "on":'),
 ('if w.zustand(r.halten) != "on":\n            return\n        s = replace', 'if False:\n            return\n        s = replace'),
 ('s = replace(s, vorher=zahl(w.zustand(r.vorher), 0))', 's = s'),
 ('s = replace(s, vorher=zahl(w.zustand(r.vorher), 0))', 's = replace(s, vorher=max(s.vorher, zahl(w.zustand(r.vorher), 0)))'),
 ('elif r.merker in ("", None) or w.zustand(r.merker) in FEHLT:', 'elif r.merker in ("", None):'),
 # ab 1.47.1 (B-088): Lade-Bremse gelöst → Sperre nach 10 s
 ('w.zustand(r.bremse) == "off", 10),', 'w.zustand(r.bremse) == "off", 3),'),
 ('w.zustand(r.bremse) == "off", 10),', 'w.zustand(r.bremse) == "off", 20),'),
 ('AufVorlage("bremse_frei", lambda w: r.bremse not in ("", None) and w.zustand(r.bremse) == "off", 10),',
  'AufVorlage("bremse_frei", lambda w: False, 10),'),
 ('AufVorlage("bremse_frei", lambda w:', 'AufVorlage("abgleich", lambda w:'),
 ('lambda w: r.bremse not in ("", None) and w.zustand(r.bremse) == "off"', 'lambda w: w.zustand(r.bremse) == "off"'),
 ('"entladen", "bremse_frei") and not s.merker_an:', '"entladen") and not s.merker_an:'),
 ('or (a.id in ("abgleich", "bremse_frei") and (s.minute', 'or (a.id == "abgleich" and (s.minute'),
 ('elif ok and a.id == "bremse_frei":', 'elif ok and a.id == "frei":'),
 ('or a.id not in ("abgleich", "bremse_frei")\n', 'or a.id != "abgleich"\n'),
 ('and not (ok and a.id == "bremse_frei"))', ')'),
 ('and not (ok and a.id == "bremse_frei"))', 'and not ok)'),
 ('(w.jetzt().minute % 30 < 5 and not (ok', '(w.jetzt().minute % 30 < 59 and not (ok'),
 # ab 1.74.0 (B-187): wer schaltet aus?
 ('return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)',
  'return a.user_id is not None or s.ausgeloest_ts < bis_ts'),
 ('and (a.user_id is not None or not erledigt)', 'and True'),
 ('and (a.user_id is not None or not erledigt)', 'and not erledigt'),
 ('erledigt = s.laeuft and (', 'erledigt = ('),
 ('(modus == ENTLADEN or (self._ausfall(w) and modus != LADEN))', '(self._ausfall(w) and modus != LADEN)'),
 ('(modus == ENTLADEN or (self._ausfall(w) and modus != LADEN))', '(modus == ENTLADEN)'),
 ('(modus == ENTLADEN or (self._ausfall(w) and modus != LADEN))', '(modus == ENTLADEN or self._ausfall(w))'),
 ('spielraum = 0 if w.kontext(self.r.modus) == s.kontext else 5', 'spielraum = 5'),
 ('spielraum = 0 if w.kontext(self.r.modus) == s.kontext else 5', 'spielraum = 0'),
 ('spielraum = 0 if w.kontext(self.r.modus) == s.kontext else 5',
  'spielraum = 0 if w.kontext(self.r.modus) == s.kontext else 15'),
 ('and w.zustand(r.modus) == LADEN and (a.id != "aus" or self._lief_schon(w, s))', 'and w.zustand(r.modus) == LADEN'),
 ('and w.zustand(r.modus) == LADEN and (a.id != "aus" or self._lief_schon(w, s))',
  'and w.zustand(r.modus) == LADEN and a.id != "aus"'),
 ('m_modus == LADEN and (m_an or (a.id == "aus" and self._lief_schon(w, s)))',
  'm_modus == LADEN and (m_an or a.id == "aus")'),
 ('m_modus == LADEN and (m_an or (a.id == "aus" and self._lief_schon(w, s)))', 'm_modus == LADEN and m_an'),
 # ab 1.74.0 (B-179): Läufe, die gewartet haben
 ('if a.id != "aus" and s.an and (a.id != "nachholen" or verpasst) and w.zustand(r.halten) == "on":', 'if a.id != "aus" and w.zustand(r.halten) == "on":'),
 ('if (a.id == "aus" or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "on":',
  'if a.id == "aus" and w.zustand(r.halten) == "on":'),
 ('        if self._vorbei(w):\n            return\n        nachholen =', '        nachholen ='),
 ('            if self._vorbei(w):\n                return\n',
  '            if w.zustand(r.halten) != "on":\n                return\n'),
 ('or zahl(w.zustand(r.vorher), 0) < 5 or w.zustand(r.modus) != AUTOMATIK\n', 'or w.zustand(r.modus) != AUTOMATIK\n'),
 ('elif (a.id == "nachholen" and not verpasst) or (a.id == "start" and not s.an):', 'elif a.id == "nachholen" and not verpasst:'),
 ('            if not ok:\n                text = "r_nein"\n            elif (a.id == "nachholen" and not verpasst) or (a.id == "start" and not s.an):\n                text = "r_nachgeholt"',
  '            if (a.id == "nachholen" and not verpasst) or (a.id == "start" and not s.an):\n                text = "r_nachgeholt"\n            elif not ok:\n                text = "r_nein"'),
 # ab 1.74.0 (B-183): Ende, während die Akku-Steuerung noch umstellt
 ('erstes = m_an or a.id == "start" or (a.id == "aus" and self._von_anderen(a, s, m_bis))', 'erstes = True'),
 ('erstes = m_an or a.id == "start" or (a.id == "aus" and self._von_anderen(a, s, m_bis))',
  'erstes = m_an or (a.id == "aus" and self._von_anderen(a, s, m_bis))'),
 ('erstes = m_an or a.id == "start" or (a.id == "aus" and self._von_anderen(a, s, m_bis))',
  'erstes = m_an or a.id == "start"'),
 ('erstes = m_an or a.id == "start" or (a.id == "aus" and self._von_anderen(a, s, m_bis))',
  'erstes = m_an or a.id in ("start", "aus")'),
 ('if m_wr_da and (erstes or a.id == "abgleich") and w.zustand(r.steuermodus) in FEHLT:\n                yield Warte',
  'if False:\n                yield Warte'),
 ('laedt_noch = (m_wr_da and', 'laedt_noch = (False and'),
 ('w.zustand(r.steuermodus) == "charge_from_grid"\n                          and self._seit_modus(w) < 900)',
  'w.zustand(r.steuermodus) == "charge_from_grid")'),
 ('w.zustand(r.steuermodus) == "charge_from_grid"\n                          and self._seit_modus(w) < 900)',
  'w.zustand(r.steuermodus) == "charge_from_grid"\n                          and self._seit_modus(w) < 600)'),
 ('w.zustand(r.modus) == AUTOMATIK and self._seit_modus(w) < 900))', 'w.zustand(r.modus) == AUTOMATIK))'),
 ('w.zustand(r.modus) == AUTOMATIK and self._seit_modus(w) < 900))', 'w.zustand(r.modus) == AUTOMATIK and self._seit_modus(w) < 600))'),
 ('and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK and self', 'and not (False and self'),
 ('                if m_an and w.zustand(r.halten) == "on":\n                    yield Aufruf("input_boolean.turn_off", r.halten)\n                yield Warte',
  '                yield Warte'),
 ('yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)\n                                     or w.zustand(r.modus) != AUTOMATIK), 60)',
  'yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)\n                                     or w.zustand(r.modus) != AUTOMATIK), 30)'),
 ('yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)\n                                     or w.zustand(r.modus) != AUTOMATIK), 60)',
  'yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid",)\n                                     or w.zustand(r.modus) != AUTOMATIK), 60)'),
 ('yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)\n                                     or w.zustand(r.modus) != AUTOMATIK), 60)',
  'yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)\n                                     ), 60)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 15)', 'yield Pause(0)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 15)',
  'yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 5)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) not in (e.opt_sperren, *FEHLT), 10)',
  'yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 10)'),
 ('and not sperre_steht and w.zustand', 'and not sperre_steht and not laedt_noch and w.zustand'),
 ('w.zustand(r.steuermodus) == e.opt_auto\n                    and w.zustand(r.modus) == AUTOMATIK):',
  'w.zustand(r.steuermodus) == e.opt_auto):'),
 ('            if m_wr_da and w.zustand(r.steuermodus) in FEHLT:\n                yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 15)\n            frei',
  '            frei'),
 ('return (w.zustand(r.steuermodus) not in (self.e.opt_sperren, *FEHLT)', 'return (w.zustand(r.steuermodus) not in (self.e.opt_sperren,)'),
 ('if m_an and not laedt_noch and w.zustand(r.halten) == "on":', 'if m_an and w.zustand(r.halten) == "on":'),
 ('if m_an and not laedt_noch and w.zustand(r.halten) == "on":', 'if not laedt_noch and w.zustand(r.halten) == "on":'),
 ('(w.jetzt() - seit).total_seconds() > 600)', '(w.jetzt() - seit).total_seconds() > 60)'),
 ('(s.minute if a.id == "abgleich" else w.jetzt().minute) % 30 < 5', 'w.jetzt().minute % 30 < 5'),
 ('text = "s_laedt" if ist == "charge_from_grid" else "s_nicht_frei" if ist == e.opt_sperren else "s_vielleicht"',
  'text = "s_nicht_frei" if ist == e.opt_sperren else "s_vielleicht"'),
 ('text = "s_laedt" if ist == "charge_from_grid" else "s_nicht_frei" if ist == e.opt_sperren else "s_vielleicht"',
  'text = "s_laedt" if ist == "charge_from_grid" else "s_nicht_frei"'),
 ('text = "s_nachgeholt" if sperre_steht else "s_auto" if ist == e.opt_auto else "s_weg"', 'text = "s_nachgeholt"'),
 ('text = "s_nachgeholt" if sperre_steht else "s_auto" if ist == e.opt_auto else "s_weg"',
  'text = "s_nachgeholt" if sperre_steht else "s_auto"'),
 ('text = "s_nachgeholt" if sperre_steht else "s_auto" if ist == e.opt_auto else "s_weg"',
  'text = "s_nachgeholt" if sperre_steht else "s_weg"'),
 ('t["modi"].get(w.zustand(r.modus), w.zustand(r.modus))', 'w.zustand(r.modus)'),
 # ab 1.74.0 (B-184): Akku-Modus gewechselt oder ausgeschaltet, während die Sperre noch versucht wird
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)\n            if',
  'yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 10)\n            if'),
 ('and i < 5 and w.zustand(r.halten) == "on" and w.zustand(r.modus) == AUTOMATIK:', 'and i < 5:'),
 ('yield Warte(lambda: w.zustand(r.halten) != "on" or w.zustand(r.modus) != AUTOMATIK, i * 10)', 'yield Pause(i * 10)'),
 ('yield Warte(lambda: w.zustand(r.halten) != "on" or w.zustand(r.modus) != AUTOMATIK, i * 10)',
  'yield Warte(lambda: w.zustand(r.halten) != "on" or w.zustand(r.modus) != AUTOMATIK, i * 5)'),
 ('or i >= 5 or w.zustand(r.halten) != "on"\n                    or w.zustand(r.modus) != AUTOMATIK):', 'or i >= 5):'),
 ('        if w.zustand(r.modus) != AUTOMATIK or w.zustand(r.halten) != "on":\n            return\n        ok = w',
  '        ok = w'),
 # ab 1.74.0 (B-196): Akku-Leistung in kW
 ('p = watt(w, r.leistung, 0) if', 'p = zahl(w.zustand(r.leistung), 0) if'),
 ('"einheit": w.attribut(r.leistung, "unit_of_measurement") or "W"', '"einheit": "W"'),
 ('"einheit": w.attribut(r.leistung, "unit_of_measurement") or "W"',
  '"einheit": w.attribut(r.leistung, "unit_of_measurement") or "kW"'),
 # ab 1.78.0 (B-206): Entladesperre nur für einen Lauf („e“)
 ('sperre = sperre or (werte.get("e") == w.zustand(r.bis) and', 'sperre = sperre or ("e" in werte and'),
 ('and zahl(w.zustand(r.ziel), 0) > s.reserve_max)', ')'),
 ('and zahl(w.zustand(r.ziel), 0) > s.reserve_max)', 'and zahl(w.zustand(r.ziel), 0) >= s.reserve_max)'),
 ('and zahl(w.zustand(r.ziel), 0) > s.reserve_max)', 'and s.ziel > s.reserve_max)'),
 ('and zahl(w.zustand(r.ziel), 0) > s.reserve_max)', 'and zahl(w.zustand(r.ziel), 0) > self.e.reserve_max)'),
 ('            if "e" in werte:\n', '            if "e" in werte and sperre:\n'),
 ('            if "e" in werte:\n', '            if False:\n'),
 ('for k, v in werte.items() if k != "e"', 'for k, v in werte.items() if k == "e"'),
 ('separators=(",", ":"))\n\n\ndef reserve_grenze', 'separators=(", ", ": "))\n\n\ndef reserve_grenze'),
 ('        if a.id == "an":\n            # Neu gelesen', '        if a.id in ("an", "start"):\n            # Neu gelesen'),
 ('            if not sperre:\n                yield from self._alte_sperre(w)', '            if False:\n                yield from self._alte_sperre(w)'),
 ('            if not sperre:\n                yield from self._alte_sperre(w)', '            if True:\n                yield from self._alte_sperre(w)'),
 ('            if not sperre:\n                yield from self._alte_sperre(w)', '            if not s.sperre:\n                yield from self._alte_sperre(w)'),
 ('(a.id == "an" and sperre and zahl(', '(a.id == "an" and s.sperre and zahl('),
 ('sperre and zahl(w.zustand(r.vorher), 0) < 5 and not self._an(w, r.ladesperre))', 'sperre and zahl(w.zustand(r.vorher), 0) < 5)'),
 ('sperre and zahl(w.zustand(r.vorher), 0) < 5 and not self._an(w, r.ladesperre))', 'sperre and not self._an(w, r.ladesperre))'),
 ('            elif not sperre:\n                hindernis = "h_alt"\n', ''),
 ('            elif not sperre:\n', '            elif not s.sperre:\n'),
 # … und die alte Sperre zuerst lösen
 ('if not (w.zustand(r.halten) == "on" and r.steuermodus', 'if not (r.steuermodus'),
 ('and self._an(w, r.merker)):\n            return', '):\n            return'),
 ('yield Warte(lambda: (w.zustand(r.steuermodus) not in FEHLT\n', 'yield Warte(lambda: (True\n'),
 ('and (w.zustand(r.steuermodus) != e.opt_sperren or w.zustand(r.modus) == AUTOMATIK)\n', '\n'),
 ('and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK)), 60)', '), 60)'),
 ('and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK)), 60)',
  'and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK)), 30)'),
 ('if w.zustand(r.steuermodus) == e.opt_sperren or (w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK):',
  'if w.zustand(r.steuermodus) == e.opt_sperren:'),
 ('if w.zustand(r.steuermodus) == e.opt_sperren or (w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK):',
  'if w.zustand(r.steuermodus) in (e.opt_sperren, e.opt_auto):'),
 ('if w.zustand(r.steuermodus) == e.opt_sperren or (w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK):', 'if True:'),
 ('        if self._geloest(w):\n', '        if True:\n'),
 ('        if self._geloest(w):\n', '        if w.zustand(r.steuermodus) != e.opt_sperren:\n'),
 # beim Gegenlesen aufgefallen (n55–n60)
 ('if "e" in werte:', 'if werte.get("e"):'),
 ('            elif not sperre:\n                hindernis = "h_alt"\n            elif e.opt_sperren not in (w.attribut(r.steuermodus, "options") or []):\n                hindernis = "h_option"',
  '            elif e.opt_sperren not in (w.attribut(r.steuermodus, "options") or []):\n                hindernis = "h_option"\n            elif not sperre:\n                hindernis = "h_alt"'),
 ('w.zustand(r.halten) == "on" and r.steuermodus not in ("", None) and self._an(w, r.merker)', 'w.zustand(r.halten) == "on" and self._an(w, r.merker)'),
 ('sperre and zahl(w.zustand(r.vorher), 0) < 5 and not self._an(w, r.ladesperre))', 'sperre and s.vorher < 5 and not self._an(w, r.ladesperre))'),
 # ab 1.79.0 (B-237): „vorher“ und Ladesperre von jetzt, 20 s nach dem Zurückstellen
 ('if gewechselt or (fall == "start" and s.vorher >= 5):', 'if gewechselt:'),
 ('if gewechselt or (fall == "start" and s.vorher >= 5):', 'if gewechselt or fall == "start":'),
 ('if gewechselt or (fall == "start" and s.vorher >= 5):', 'if gewechselt or s.vorher >= 5:'),
 ('if gewechselt or (fall == "start" and s.vorher >= 5):', 'if gewechselt or (fall == "start" and zahl(w.zustand(r.vorher), 0) >= 5):'),
 ('            if vorher >= 5 and self._reserve_gleich(w, vorher):', '            if False:'),
 ('            if vorher >= 5 and self._reserve_gleich(w, vorher):', '            if vorher >= 5:'),
 ('            if vorher >= 5 and self._reserve_gleich(w, vorher):', '            if self._reserve_gleich(w, vorher):'),
 ('            vorher = zahl(w.zustand(r.vorher), 0)\n            if vorher', '            vorher = s.vorher\n            if vorher'),
 # B-217: die späte Sperre der Akku-Steuerung
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)\n                yield Warte',
  'yield Warte'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)\n                yield Warte',
  'yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 5)\n                yield Warte'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)\n                yield Warte',
  'yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 10)\n                yield Warte'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)\n                yield Warte',
  'yield Pause(10)\n                yield Warte'),
 # B-216: die verpasste Uhrzeit
 ('(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60) or (not s.an', '(not s.an'),
 ('(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60)', '(s.an and jetzt >= s.bis_ts + 60)'),
 ('(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60)', '(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts)'),
 ('(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60)', '(s.an and s.bis_ts > 0 and jetzt > s.bis_ts + 60)'),
 ('(s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60)', '(s.bis_ts > 0 and jetzt >= s.bis_ts + 60)'),
 ('jetzt >= s.bis_ts + 60) or (not s.an and s.vorher >= 5))', 'jetzt >= s.bis_ts + 60))'),
 ('verpasst = a.id == "nachholen" and s.an and w.zustand(r.halten) == "on"', 'verpasst = a.id == "nachholen" and s.an'),
 ('verpasst = a.id == "nachholen" and s.an and w.zustand(r.halten) == "on"', 'verpasst = a.id == "nachholen" and w.zustand(r.halten) == "on"'),
 ('verpasst = a.id == "nachholen" and s.an and w.zustand(r.halten) == "on"', 'verpasst = s.an and w.zustand(r.halten) == "on"'),
 ('if (((s.an or (a.id in ("nachholen", "start") and s.vorher >= 5)) and w', 'if ((s.an and w'),
 ('if (((s.an or (a.id in ("nachholen", "start") and s.vorher >= 5)) and w', 'if (((s.an or (a.id == "nachholen" and s.vorher >= 5)) and w'),
 ('if (((s.an or (a.id in ("nachholen", "start") and s.vorher >= 5)) and w', 'if (((a.id in ("nachholen", "start") and (s.an or s.vorher >= 5)) and w'),
 ('if (((s.an or (a.id in ("nachholen", "start") and s.vorher >= 5)) and w', 'if (((a.id in ("nachholen", "start") and s.vorher >= 5) and w'),
 ('if (((s.an or (a.id in ("nachholen", "start") and s.vorher >= 5)) and w', 'if ((True and w'),
 (' and w.zustand(r.halten) != "on" and zahl(w.zustand(r.vorher), 0) < 5)\n', ' and w.zustand(r.halten) != "on")\n'),
 (' and w.zustand(r.halten) != "on" and zahl(w.zustand(r.vorher), 0) < 5)\n', ' and zahl(w.zustand(r.vorher), 0) < 5)\n'),
 (' and w.zustand(r.halten) != "on" and zahl(w.zustand(r.vorher), 0) < 5)\n', ' and w.zustand(r.halten) != "on" and s.vorher < 5)\n'),
 ('or (verpasst and w.jetzt().timestamp() < zahl(w.attribut(r.bis, "timestamp"), 0))):', '):'),
 ('or (verpasst and w.jetzt().timestamp() < zahl(w.attribut(r.bis, "timestamp"), 0))):', 'or (verpasst and w.jetzt().timestamp() < s.bis_ts)):'),
 ('grund = "verpasst" if verpasst else "sonst"', 'grund = "sonst"'),
 ('or (a.id == "start" and s.an) or verpasst\n', 'or (a.id == "start" and s.an)\n'),
 ('not s.an or (a.id == "nachholen" and not verpasst)) and', 'not s.an) and'),
 ('and s.an and (a.id != "nachholen" or verpasst) and', 'and s.an and'),
 ('and s.an and (a.id != "nachholen" or verpasst) and', 'and s.an and a.id != "nachholen" and'),
 ('if a.id != "nachholen" or ok or verpasst:', 'if a.id != "nachholen" or ok:'),
 ('elif (a.id == "nachholen" and not verpasst) or', 'elif a.id == "nachholen" or'),
 # B-214: Reserve im Halten nachziehen – beim Auslösen …
 ('and modus == AUTOMATIK and s.nachzuholen)', 'and s.nachzuholen)'),
 ('and modus == AUTOMATIK and s.nachzuholen)', 'and modus == AUTOMATIK)'),
 ('(a.id in ("nachholen", "start") and modus == AUTOMATIK and s', '(a.id == "nachholen" and modus == AUTOMATIK and s'),
 ('        oben = min(ganz(ziel), reserve_max)\n', '        oben = ganz(ziel)\n'),
 ('if reserve < 0 or ziel < 5:', 'if ziel < 5:'),
 ('if reserve < 0 or ziel < 5:', 'if reserve < 0:'),
 ('if reserve < 0 or ziel < 5:', 'if reserve < 0 or ziel < 4:'),
 ('if reserve < 0 or ziel < 5:', 'if reserve < 0 or ziel <= 5:'),
 ('if reserve <= vorher:', 'if reserve < vorher:'),
 ('return soc >= 0 and soll > ganz(vorher)', 'return soll > ganz(vorher)'),
 ('return soc >= 0 and soll > ganz(vorher)', 'return soc >= 0'),
 ('return soc >= 0 and soll > ganz(vorher)', 'return soc >= 0 and soll > ganz(vorher) + 1'),
 ('if reserve > oben + 1:', 'if reserve > oben:'),
 ('if reserve > oben + 1:', 'if reserve > oben + 2:'),
 ('if reserve > oben + 1:', 'if reserve > soll + 1:'),
 ('if reserve > oben + 1:\n            return True', 'if reserve > oben + 1:\n            return soc >= 0'),
 ('return netzladen and soc >= 0 and reserve', 'return soc >= 0 and reserve'),
 ('return netzladen and soc >= 0 and reserve', 'return netzladen and reserve'),
 ('and reserve + 1 < soll and', 'and reserve < soll and'),
 ('and reserve + 1 < soll and', 'and reserve + 2 < soll and'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', 'True'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll >= oben - 5)'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll - reserve >= 10)'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll > oben - 5 or soll - reserve >= 10)'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll >= oben - 6 or soll - reserve >= 10)'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll >= oben - 5 or soll - reserve > 10)'),
 ('(soll >= oben - 5 or soll - reserve >= 10)', '(soll >= oben - 5 or soll - reserve >= 9)'),
 # … und noch einmal, wenn der Lauf drankommt
 ('        if nachholen:\n            res, oben', '        if False:\n            res, oben'),
 ('        if nachholen:\n            res, oben', '        if True:\n            res, oben'),
 ('        if nachholen:\n            res, oben', '        if a.id == "nachholen":\n            res, oben'),
 ('-1), min(ganz(s.ziel), s.reserve_max)\n', '-1), ganz(s.ziel)\n'),
 ('if res < 0 or (s.vorher < res', 'if (s.vorher < res'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(res <= oben + 1 and res + 1 >= s.halten_soll)'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(s.vorher < res and res + 1 >= s.halten_soll)'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(s.vorher < res <= oben and res + 1 >= s.halten_soll)'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(s.vorher < res <= oben + 1)'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(s.vorher < res <= oben + 1 and res >= s.halten_soll)'),
 ('(s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll)', '(s.vorher < res <= oben + 1 and res + 2 >= s.halten_soll)'),
 (' or (s.soc < 0 and res <= oben + 1):', ':'),
 (' or (s.soc < 0 and res <= oben + 1):', ' or s.soc < 0:'),
 # Meldung: nachgeholt oder nachgezogen, und was sie verspricht
 ('zieht_nach = nachholen and ganz(s.vorher) <', 'zieht_nach = ganz(s.vorher) <'),
 ('zieht_nach = nachholen and ganz(s.vorher) < ganz', 'zieht_nach = nachholen and ganz'),
 ('zieht_nach = nachholen and ganz(s.vorher) < ganz(zahl(w.zustand(r.reserve), 0)) < halten',
  'zieht_nach = nachholen and ganz(s.vorher) < ganz(zahl(w.zustand(r.reserve), 0))'),
 ('zieht_nach = nachholen and', 'zieht_nach = a.id == "nachholen" and'),
 ('nur_ziel = (ganz(s.vorher) < ganz(steht) < halten', 'nur_ziel = (ganz(steht) < halten'),
 ('nur_ziel = (ganz(s.vorher) < ganz(steht) < halten', 'nur_ziel = (ganz(s.vorher) < ganz(steht)'),
 ('and (not s.netzladen or (halten < min(', 'and ((halten < min('),
 ('and (not s.netzladen or (halten < min(ganz(s.ziel), s.reserve_max) - 5 and halten - steht < 10)))', 'and not s.netzladen)'),
 ('halten < min(ganz(s.ziel), s.reserve_max) - 5 and halten', 'halten < ganz(s.ziel) - 5 and halten'),
 ('halten < min(ganz(s.ziel), s.reserve_max) - 5 and halten', 'halten <= min(ganz(s.ziel), s.reserve_max) - 5 and halten'),
 ('halten < min(ganz(s.ziel), s.reserve_max) - 5 and halten', 'halten < min(ganz(s.ziel), s.reserve_max) - 6 and halten'),
 ('halten < min(ganz(s.ziel), s.reserve_max) - 5 and halten', 'halten'),
 ('- 5 and halten - steht < 10)', '- 5)'),
 ('- 5 and halten - steht < 10)', '- 5 and halten - steht <= 10)'),
 ('- 5 and halten - steht < 10)', '- 5 and halten - steht < 9)'),
 ('t["r_zu_hoch"] if steht > halten + 1 else', 't["r_zu_hoch"] if steht > halten else'),
 ('t["r_zu_hoch"] if steht > halten + 1 else', 't["r_zu_hoch"] if steht > halten + 2 else'),
 ('t["r_zu_hoch"] if steht > halten + 1 else', 't["r_zu_hoch"] if False else'),
 ('steht = zahl(w.zustand(r.reserve), 0)', 'steht = zahl(w.zustand(r.reserve), 999)'),
 ('"r_ziel": " Danach das Ziel', '"r_ziel": " Dann das Ziel'),
 ('"r_ziel": " Then change', '"r_ziel": " Now change'),
 ('"nachgezogen": "Raised: "', '"nachgezogen": "Raised to: "'),
 ('is held too high until "', 'is held too high "'),
 ('"verpasst": "time is up – missed, caught up"', '"verpasst": "time is up – caught up"'),
]


def probe(i, a, b):
    d = tempfile.mkdtemp()
    try:
        shutil.copytree(SRC, d + "/k")
        p = Path(d) / "k" / "laden_halten_kern.py"
        t = p.read_text(encoding="utf-8")
        if t.count(a) != 1:
            return False, f"{i:3d} PASST NICHT ({t.count(a)}×): {a[:60]!r}"
        p.write_text(t.replace(a, b), encoding="utf-8")
        r = subprocess.run([sys.executable, str(REPO / "dev" / "s1" / "halten_s1.py"), "pruefen"],
                           env=dict(os.environ, FBM_KOMPONENTE=d + "/k"), capture_output=True, text=True)
        gefangen, gleich = r.returncode != 0, bool({a, (a, b)} & GLEICHWERTIG)
        wort = "gefangen" if gefangen else "ÜBERLEBT" + (" (gleichwertig)" if gleich else "")
        return gefangen or gleich, f"{i:3d} {wort}  ← {a[:60]!r} → {b[:60]!r}"
    finally:
        shutil.rmtree(d)


def main(ab=0, bis=len(M)):
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        gut = 0
        for ok, text in pool.map(lambda x: probe(x[0], *x[1]), list(enumerate(M))[ab:bis]):
            print(text, flush=True)
            gut += ok
    print(f"\n{gut}/{len(M[ab:bis])} gefangen oder gleichwertig")
    return gut == len(M[ab:bis])


if __name__ == "__main__":
    sys.exit(0 if main(*map(int, sys.argv[1:3])) else 1)
