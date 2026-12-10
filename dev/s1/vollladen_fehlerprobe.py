"""Fehlerprobe für S-1 Vollladen-Wächter (Baustein 2).

  python3 dev/s1/vollladen_fehlerprobe.py
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 ('MODUS, MAX = "queued", 10', 'MODUS, MAX = "single", 1'),
 ('AufVorlage("voll", self._voll, 120),', 'AufVorlage("voll", self._voll, 60),'),
 ('AufVorlage("zelle", self._zelle, 60),', 'AufVorlage("zelle", self._zelle, 30),'),
 ('AufVorlage("grenze", self._grenze, 60),', 'AufVorlage("grenze", self._grenze, 30),'),
 ('AufZustand("modus", (self.r.modus,), nicht_nach=("unavailable", "unknown")),', ''),
 ('AufStart("start"),', ''),
 ('AufTakt("takt", 10),', 'AufTakt("takt", 15),'),
 ('return v if isinstance(v, str) and UHR.match(v) else str(self.e.pruefzeit)[:5]', 'return str(self.e.pruefzeit)[:5]'),
 ('m = (ganz(c[:2]) * 60 + ganz(c[3:5]) - runden(a * 60)) % 1440', 'm = (ganz(c[:2]) * 60 + ganz(c[3:5]) - ganz(a) * 60) % 1440'),
 ('return x is not None and x > float(self.e.voll_soc)', 'return x is not None and x >= 99'),
 ('return self._zelle_ueber(w, "w", 3.35, 3.6, self.e.end_spannung)', 'return self._zelle_ueber(w, "w", 3.35, 3.6, 3.5)'),
 ('return self._zelle_ueber(w, "v", 3.5, 3.75, self.e.abbruch)', 'return self._zelle_ueber(w, "v", 3.5, 3.75, 3.75)'),
 ('check_time=u + ":00" if isinstance(u, str) and UHR.match(u) else e.pruefzeit,', 'check_time=e.pruefzeit,'),
 ('charge_power=_grenze(werte.get("p"), 300, 12800, e.ladeleistung),', 'charge_power=e.ladeleistung,'),
 ('taper_power=_grenze(werte.get("q"), 100, 5000, e.endleistung),', 'taper_power=e.endleistung,'),
 ('max_hours=_grenze(werte.get("h"), 1, 12, e.hoechstdauer),', 'max_hours=float(_grenze(werte.get("h"), 1, 12, e.hoechstdauer)),'),
 ('return round((100 - soc) / 100 * float(self.e.kapazitaet), 1)', 'return round((100 - soc) / 100 * float(self.e.kapazitaet))'),
 ('last_ts = 0 if UNBEKANNT.search(w.zustand(r.zuletzt)) else zahl(w.attribut(r.zuletzt, "timestamp"), 0)',
  'last_ts = zahl(w.attribut(r.zuletzt, "timestamp"), 0)'),
 ('seit_tagen = runden((jetzt - last_ts) / 86400) if last_ts > 0 else -1', 'seit_tagen = ganz((jetzt - last_ts) / 86400) if last_ts > 0 else -1'),
 ('faellig = last_ts > 0 and (jetzt - last_ts) >= tage * 86400', 'faellig = (jetzt - last_ts) >= tage * 86400'),
 ('memo = json.loads(roh) if roh.startswith("{") else {}  #', 'memo = {}  #'),
 ('            if eingriff and modus == LADEN:\n                yield Aufruf("input_select.select_option", r.modus, {"option": AUTOMATIK})\n            return',
  '            return'),
 ('and not self._an(w, r.sanft, AKTIV)\n', '\n'),
 ('and zahl(w.zustand(r.leistung), 0) > s.taper_power):', '):'),
 ('yield Aufruf("input_number.set_value", r.leistung, {"value": self._endleistung(w, s)})', 'yield Aufruf("input_number.set_value", r.leistung, {"value": s.taper_power})'),
 ('if a.id == "grenze" and eingriff and modus == LADEN:', 'if a.id == "grenze" and eingriff:'),
 ('if eingriff and modus != LADEN and a.id in ("modus", "start", "takt"):', 'if eingriff and modus != LADEN and a.id in ("modus", "takt"):'),
 ('erreicht = (last_ts > 0 and last_ts >= versuch_ts - 60) or soc > voll_soc', 'erreicht = soc > voll_soc'),
 ('erreicht = (last_ts > 0 and last_ts >= versuch_ts - 60) or soc > voll_soc', 'erreicht = last_ts > 0 and last_ts >= versuch_ts - 60'),
 ('            if soc > voll_soc and not (last_ts >= versuch_ts - 60):\n                yield self._jetzt_setzen(w)\n', ''),
 ('if "z" in memo and zahl(w.zustand(r.ziel), -1) == 100:', 'if "z" in memo:'),
 ('float(s.taper_power),\n                    float(self._endleistung(w, s))]:', 'float(s.taper_power)]:'),
 ('float(memo["ps"] if "ps" in memo else s.charge_power), float(s.charge_power), float(s.taper_power),', 'float(s.charge_power), float(s.taper_power),'),
 ('if "d" in memo and zahl(w.zustand(r.dauer), -1) in [float(memo["ds"] if "ds" in memo else s.max_hours),',
  'if "d" in memo and zahl(w.zustand(r.dauer), -1) in [float(s.max_hours),'),
 ('yield Aufruf("input_number.set_value", r.ziel, {"value": _vorlage(memo["z"])}, weiter=True)', 'yield Aufruf("input_number.set_value", r.ziel, {"value": _vorlage(memo["z"])})'),
 ('yield Aufruf("input_text.set_value", r.merker, {"value": _json({"t": ganz(versuch_ts)})})', 'yield Aufruf("input_text.set_value", r.merker, {"value": ""})'),
 ('if last_ts == 0 and (a.id == "start" or (a.id == "takt" and UNBEKANNT.search(w.zustand(r.zuletzt)))):', 'if last_ts == 0 and a.id == "start":'),
 ('if last_ts == 0 and (a.id == "start" or (a.id == "takt" and UNBEKANNT.search(w.zustand(r.zuletzt)))):', 'if last_ts == 0 and a.id == "takt":'),
 ('and last_ts > 0 and pruef_ts - last_ts >= tage * 86400\n', 'and last_ts > 0\n'),
 ('and not (versuch_ts > 0 and pruef_ts - versuch_ts < s.retry_days * 86400) and skip_ts <= pruef_ts):', 'and skip_ts <= pruef_ts):'),
 ('and not (versuch_ts > 0 and pruef_ts - versuch_ts < s.retry_days * 86400) and skip_ts <= pruef_ts):',
  'and not (versuch_ts > 0 and pruef_ts - versuch_ts < s.retry_days * 86400)):'),
 ('if (a.id == "ankuendigen" and stufe == AKTIV and not eingriff and modus == AUTOMATIK and not self._an(w, r.halten, "on")',
  'if (a.id == "ankuendigen" and stufe == AKTIV and not eingriff and modus == AUTOMATIK'),
 ('t["vorschau"].format(tage=runden((pruef_ts - last_ts) / 86400), uhr=uhr, kwh=kwh)', 't["vorschau"].format(tage=seit_tagen, uhr=uhr, kwh=kwh)'),
 ('if not (a.id == "pruefen" and faellig and stufe in (ERINNERN, AKTIV)):', 'if not (a.id == "pruefen" and faellig and stufe != "Aus"):'),
 ('if skip_ts > w.jetzt().timestamp():  # ausgesetzt', 'if skip_ts > pruef_ts:  # ausgesetzt'),
 ('or (versuch_ts > 0 and w.jetzt().timestamp() - versuch_ts < s.retry_days * 86400)):', '):'),
 ('p_soll = max([min([s.charge_power, zahl(w.attribut(r.leistung, "max"), 99999)]), zahl(w.attribut(r.leistung, "min"), 0)])',
  'p_soll = s.charge_power'),
 ('d_soll = max([min([s.max_hours, zahl(w.attribut(r.dauer, "max"), 99)]), zahl(w.attribut(r.dauer, "min"), 0)])', 'd_soll = s.max_hours'),
 ('d_soll = max([min([s.max_hours, zahl(w.attribut(r.dauer, "max"), 99)]), zahl(w.attribut(r.dauer, "min"), 0)])',
  'd_soll = max([min([zahl(w.attribut(r.dauer, "max"), 99), s.max_hours]), zahl(w.attribut(r.dauer, "min"), 0)])'),
 ('"t": int(w.jetzt().timestamp()), "ps": float(p_soll), "ds": float(d_soll)})})', '"t": int(w.jetzt().timestamp())})})'),
 ('and zahl(w.zustand(r.dauer), 0) == float(d_soll)), 30)', '), 30)'),
 ('        if not fertig:\n            yield self._meldung("fehler", t["t_fehler"], t["fehler"])\n            return\n', ''),
 ('ende = t["start_sanft"] if self._an(w, r.sanft, AKTIV) else', 'ende = t["start_sanft"] if False else'),
 ('return json.dumps(v, ensure_ascii=False, separators=(",", ":"))', 'return json.dumps(v, ensure_ascii=False)'),
 ('"ausgesetzt_fmt": "%d.%m. %H:%M",', '"ausgesetzt_fmt": "%d.%m. %H:%M:%S",'),
 ('"g_versuch": "last attempt less than {n} days ago",', '"g_versuch": "last attempt fewer than {n} days ago",'),
]

GLEICHWERTIG: set = set()

if __name__ == "__main__":
    sys.exit(0 if probe("vollladen_kern.py", "vollladen_s1.py", M, GLEICHWERTIG) else 1)
