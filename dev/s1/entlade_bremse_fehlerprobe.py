"""Fehlerprobe für S-1 Entlade-Bremse (Baustein 2).

  python3 dev/s1/entlade_bremse_fehlerprobe.py
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "single", 1'),
 ('AufVorlage("tief", self._tief, 60),', 'AufVorlage("tief", self._tief, 30),'),
 ('AufVorlage("erholt", self._erholt, 120),', 'AufVorlage("erholt", self._erholt, 60),'),
 ('AufZustand("einstellung", (r.stufe, r.modus, r.halten)),', 'AufZustand("einstellung", (r.stufe, r.modus)),'),
 ('AufVorlage("notstrom", self._notstrom, 30),', 'AufVorlage("notstrom", self._notstrom, 0),'),
 ('AufVorlage("leck", self._leck, 300),', 'AufVorlage("leck", self._leck, 120),'),
 ('AufStart("start"),', ''),
 ('AufTakt("takt", 10),', 'AufTakt("takt", 15),'),
 ('g = float(_grenze(self._werte(w).get("u"), 2.9, 3.2, self.e.schwelle))', 'g = float(self.e.schwelle)'),
 ('return ist_zahl(s) and float(s) < g', 'return ist_zahl(s) and float(s) <= g'),
 ('return w.zustand(self.r.eingriff) == "on" and _nummer(g) and zahl(w.zustand(self.r.soc), 0) >= g + 3',
  'return w.zustand(self.r.eingriff) == "on" and _nummer(g) and zahl(w.zustand(self.r.soc), 0) >= g + 2'),
 ('return watt(w, self.r.leistung) > 200', 'return watt(w, self.r.leistung) > 100'),
 ('max_soc = _grenze(werte.get("s"), 5, 50, e.max_soc)', 'max_soc = e.max_soc'),
 ('tage = _grenze(werte.get("l"), 0, 90, e.ausnahme_tage)', 'tage = e.ausnahme_tage'),
 ('raise _Fehler from err\n        m_vorher', 'merker = {}\n        m_vorher'),
 ('c = zellen if zellen > 0 else 32', 'c = zellen if zellen > 0 else 16'),
 ('if leer_zeit and len(z) >= 10:', 'if leer_zeit and len(z) >= 7:'),
 ('ausnahme = ganz(tage, 0) > 0 and _nummer(leer_tage) and leer_tage >= ganz(tage, 0)',
  'ausnahme = _nummer(leer_tage) and leer_tage >= ganz(tage, 0)'),
 ('ausnahme = ganz(tage, 0) > 0 and _nummer(leer_tage) and leer_tage >= ganz(tage, 0)',
  'ausnahme = ganz(tage, 0) > 0 and _nummer(leer_tage) and leer_tage > ganz(tage, 0)'),
 ('umin_ok=umin is not None and 2.5 < umin < 3.6', 'umin_ok=umin is not None and 2.0 < umin < 3.6'),
 ('if s.eingriff and (s.stufe != AKTIV or not s.automatik or s.halten or s.notstrom',
  'if s.eingriff and (s.stufe == "Aus" or not s.automatik or s.halten or s.notstrom'),
 ('or (soc_num and s.soc > zahl(s.max_soc, 25) + 5)):', '):'),
 ('if s.notstrom:\n                grund = t["g_notstrom"]\n            elif s.halten:', 'if s.halten:\n                grund = t["g_halten"]\n            elif s.notstrom:'),
 ('grund = t["g_modus"].format(modus=helferwert(w.zustand(r.modus), logsprache(self.e.sprache)))', 'grund = t["g_modus"].format(modus=AUTOMATIK)'),
 # 1.x B-208: Akku-Modus und Stufe auf Englisch
 ('grund = t["g_modus"].format(modus=helferwert(w.zustand(r.modus), logsprache(self.e.sprache)))', 'grund = t["g_modus"].format(modus=w.zustand(r.modus))'),
 ('grund = t["g_stufe"].format(stufe=helferwert(s.stufe, logsprache(self.e.sprache)))', 'grund = t["g_stufe"].format(stufe=s.stufe)'),
 # 1.x B-196: Leistungssensor in kW oder MW
 ('return watt(w, self.r.leistung) > 200', 'return zahl(w.zustand(self.r.leistung), 0) > 200'),
 ('leistung=watt(w, r.leistung), soc=soc,', 'leistung=zahl(w.zustand(r.leistung), 0), soc=soc,'),
 ('if (not s.halten and _nummer(s.m_vorher) and _nummer(s.reserve)\n                    and ganz(s.reserve) == ganz(s.m_gesetzt, -1)):',
  'if (_nummer(s.m_vorher) and _nummer(s.reserve)\n                    and ganz(s.reserve) == ganz(s.m_gesetzt, -1)):'),
 ('if (not s.halten and _nummer(s.m_vorher) and _nummer(s.reserve)\n                    and ganz(s.reserve) == ganz(s.m_gesetzt, -1)):',
  'if (not s.halten and _nummer(s.m_vorher) and _nummer(s.reserve)):'),
 ('yield Aufruf("number.set_value", r.reserve, {"value": vorher}, weiter=True)\n                yield Warte(lambda: self._reserve_ist(w) == vorher, 60)\n            zurueck',
  'yield Aufruf("number.set_value", r.reserve, {"value": vorher})\n                yield Warte(lambda: self._reserve_ist(w) == vorher, 60)\n            zurueck'),
 ('if zurueck or not _nummer(s.m_vorher):', 'if zurueck:'),
 ('zusatz = t["z_zurueck"].format(v=ganz(s.m_vorher)) if zurueck else (t["z_halten"] if s.halten else "")',
  'zusatz = t["z_zurueck"].format(v=ganz(s.m_vorher)) if zurueck else ""'),
 ('if s.eingriff and a.id == "leck" and s.leistung > 200:', 'if a.id == "leck" and s.leistung > 200:'),
 ('if (not s.eingriff and not s.halten and a.id in ("takt", "start", "einstellung") and _nummer(s.m_vorher)',
  'if (not s.eingriff and not s.halten and a.id in ("takt", "start") and _nummer(s.m_vorher)'),
 ('            if self._reserve_ist(w) == vorher:\n                yield Aufruf("input_text.set_value", r.merker, {"value": ""})\n                yield self._log(t["aufgeraeumt"]',
  '            if True:\n                yield Aufruf("input_text.set_value", r.merker, {"value": ""})\n                yield self._log(t["aufgeraeumt"]'),
 ('and ganz(s.reserve) != ganz(s.m_gesetzt, -1)\n', '\n'),
 ('or w.jetzt().timestamp() - zahl(s.merker.get("t", 0), 0) > 3 * 86400)):', 'or w.jetzt().timestamp() - zahl(s.merker.get("t", 0), 0) > 5 * 86400)):'),
 ('and not s.kalib and a.id in ("tief", "takt", "einstellung") and s.umin_ok', 'and a.id in ("tief", "takt", "einstellung") and s.umin_ok'),
 ('and not s.kalib and a.id in ("tief", "takt", "einstellung") and s.umin_ok', 'and not s.kalib and a.id in ("tief", "takt") and s.umin_ok'),
 ('and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 100 and soc_num and s.soc < zahl(s.max_soc, 25)):',
  'and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 0 and soc_num and s.soc < zahl(s.max_soc, 25)):'),
 ('and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 100 and soc_num and s.soc < zahl(s.max_soc, 25)):',
  'and s.umin < zahl(s.schwelle, 3.0) and s.leistung > 100 and soc_num and s.soc <= zahl(s.max_soc, 25)):'),
 ('neu = max([5, int(math.ceil(s.soc))])', 'neu = max([5, runden(s.soc)])'),
 ('neu = max([5, int(math.ceil(s.soc))])', 'neu = max([4, int(math.ceil(s.soc))])'),
 ('            if s.ausnahme:\n                if a.id == "tief":', '            if s.ausnahme:\n                if True:'),
 ('            elif s.stufe == BEOBACHTEN:\n                if a.id == "tief":', '            elif s.stufe == BEOBACHTEN:\n                if True:'),
 ('            elif _nummer(s.reserve) and neu <= ganz(s.reserve):\n                if a.id == "tief":',
  '            elif _nummer(s.reserve) and neu <= ganz(s.reserve):\n                if True:'),
 ('elif _nummer(s.reserve) and neu <= ganz(s.reserve):', 'elif _nummer(s.reserve) and neu < ganz(s.reserve):'),
 ('yield Aufruf("number.set_value", r.reserve, {"value": neu}, weiter=True)', 'yield Aufruf("number.set_value", r.reserve, {"value": neu})'),
 ('yield Warte(lambda: self._reserve_ist(w) == neu, 60)', 'yield Warte(lambda: self._reserve_ist(w) == neu, 30)'),
 ('                else:\n                    yield Aufruf("input_text.set_value", r.merker, {"value": ""})\n                kopf',
  '                kopf'),
 ('{"value": \'{"v": %d, "g": %d, "t": %d}\' % (ganz(s.reserve), neu, int(w.jetzt().timestamp()))}',
  '{"value": \'{"v": %d, "g": %d}\' % (ganz(s.reserve), neu)}'),
 ('return round(float(leistung) / 1000, 1)', 'return round(float(leistung) / 1000, 2)'),
 ('"z_halten": " · Reserve bleibt bei Laden & Halten",', '"z_halten": " · Reserve bleibt bei Laden und Halten",'),
 ('"g_stufe": "stage “{stufe}”",', '"g_stufe": "level “{stufe}”",'),
 # wann die Bremse die Reserve nicht anfasst
 ('and s.automatik and not s.halten and not s.notstrom\n', 'and s.automatik and not s.halten\n'),
 ('and s.automatik and not s.halten and not s.notstrom\n', 'and s.automatik and not s.notstrom\n'),
 ('if (not s.eingriff and s.stufe in (AKTIV, BEOBACHTEN) and', 'if (not s.eingriff and'),
 ('if (not s.eingriff and s.stufe in (AKTIV, BEOBACHTEN) and', 'if (s.stufe in (AKTIV, BEOBACHTEN) and'),
 ('if (not s.eingriff and not s.halten and a.id in ("takt", "start", "einstellung")', 'if (not s.eingriff and a.id in ("takt", "start", "einstellung")'),
]

# Steht die Reserve auf dem gesetzten Wert, greift vorher immer das Aufräumen (gleiche Bedingungen, gleiche Auslöser):
# die Bedingung „Reserve ≠ gesetzt“ beim Leeren des Merkers ist darum ohne Wirkung.
GLEICHWERTIG = {("and ganz(s.reserve) != ganz(s.m_gesetzt, -1)\n", "\n")}

if __name__ == "__main__":
    sys.exit(0 if probe("entlade_bremse_kern.py", "entlade_bremse_s1.py", M, GLEICHWERTIG) else 1)
