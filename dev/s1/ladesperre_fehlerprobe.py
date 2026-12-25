"""Fehlerprobe für S-1 Ladesperre (Baustein 2).

  python3 dev/s1/ladesperre_fehlerprobe.py

Stand 25.12.: 71 von 75 gefangen, die übrigen vier sind gleichwertig (siehe ``GLEICHWERTIG``).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 ('MODUS, MAX = "queued", 10', 'MODUS, MAX = "queued", 9'),
 ('MODUS, MAX = "queued", 10', 'MODUS, MAX = "single", 10'),
 ('NICHT_DA = ("unavailable", "unknown", "none", "")', 'NICHT_DA = ("unknown", "none", "")'),
 ('AufZustand("halten", (r.halten,)),', ''),
 ('AufZustand("sperre", (r.sperre,)),', ''),
 ('AufZustand("modus", (r.modus,), nicht_nach=FEHLT)', 'AufZustand("modus", (r.modus,))'),
 ('AufZustand("wr", (r.steuermodus,)),', ''),
 ('AufStart("start"),', ''),
 ('AufTakt("takt", 5)', 'AufTakt("takt", 10)'),
 ('AufVorlage("laedt", self._laedt, 300)', 'AufVorlage("laedt", self._laedt, 240)'),
 ('(0 - p if e.vorzeichen == "discharge" else p) > 150', '(p if e.vorzeichen == "discharge" else p) > 150'),
 ('(0 - p if e.vorzeichen == "discharge" else p) > 150', '(0 - p if e.vorzeichen == "discharge" else p) > 100'),
 ('(0 - p if e.vorzeichen == "discharge" else p) > 150', '(0 - p if e.vorzeichen == "discharge" else p) >= 150'),
 # Akku-Leistung in kW oder MW, Akku-Modus im englischen Text (1.x B-196, B-208)
 ('p = watt(w, r.leistung, 0) if', 'p = zahl(w.zustand(r.leistung), 0) if'),
 ('einheit = w.attribut(r.leistung, "unit_of_measurement") or "W"', 'einheit = "W"'),
 ('einheit = w.attribut(r.leistung, "unit_of_measurement") or "W"', 'einheit = w.attribut(r.leistung, "unit_of_measurement")'),
 ('p: Any = w.zustand(r.leistung) if', 'p: Any = watt(w, r.leistung) if'),
 ('modus=helferwert(w.zustand(r.modus), e.sprache)', 'modus=w.zustand(r.modus)'),
 ('modus=helferwert(w.zustand(r.modus), e.sprache)', 'modus=helferwert(w.zustand(r.modus), "en")'),
 ('return len(lc) > 0 and (w.jetzt() - max(lc)).total_seconds() > 60', 'return len(lc) > 0 and (w.jetzt() - max(lc)).total_seconds() > 30'),
 ('return len(lc) > 0 and (w.jetzt() - max(lc)).total_seconds() > 60', 'return len(lc) > 0 and (w.jetzt() - min(lc)).total_seconds() > 60'),
 ('for e in (self.r.halten, self.r.sperre, self.r.ziel_vorher) if e)', 'for e in (self.r.halten, self.r.sperre) if e)'),
 ('if a.id in ("halten", "sperre", "modus"):\n            yield Pause(15)', 'if a.id in ("halten", "sperre"):\n            yield Pause(15)'),
 ('if a.id in ("halten", "sperre", "modus"):\n            yield Pause(15)', 'if a.id in ("halten", "sperre", "modus"):\n            yield Pause(10)'),
 ('automatik = w.zustand(r.modus) == AUTOMATIK', 'automatik = w.zustand(r.modus) != "Entladen"'),
 ('entladesperre = r.halten_merker not in ("", None) and w.zustand(r.halten_merker) == "on"', 'entladesperre = False'),
 ('soll = an and sperre and automatik and not entladesperre', 'soll = an and sperre and automatik'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and (sperre or eingriff or (vorher >= 20 and not belegt)) and (a.id == "halten" or ruhig):'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and ruhig:'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and (sperre or eingriff) and (a.id == "halten" or ruhig):'),
 ('if eingriff and wr == e.opt_sperren:\n                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)\n                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)\n            geloest',
  'if eingriff:\n                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)\n                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)\n            geloest'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)\n            geloest', 'yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 30)\n            geloest'),
 ('geloest = not eingriff or w.zustand(r.steuermodus) != e.opt_sperren', 'geloest = w.zustand(r.steuermodus) != e.opt_sperren'),
 ('if eingriff and geloest:\n                yield Aufruf("input_boolean.turn_off", r.merker)', 'if geloest:\n                yield Aufruf("input_boolean.turn_off", r.merker)'),
 ('if sperre:\n                yield Aufruf("input_boolean.turn_off", r.sperre)', 'if True:\n                yield Aufruf("input_boolean.turn_off", r.sperre)'),
 ('{"value": min([100, vorher])}', '{"value": vorher}'),
 ('if eingriff and (geloest or a.id != "takt"):', 'if eingriff and geloest:'),
 ('if eingriff and (geloest or a.id != "takt"):', 'if eingriff:'),
 ('(t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 10 else "")', '(t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 50 else "")'),
 ('yield self._melde("ende" if geloest else "fehler", "titel_ende", ende)', 'yield self._melde("ende", "titel_ende", ende)'),
 ('if soll and wr_da and wr != e.opt_sperren:', 'if soll and wr != e.opt_sperren:'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 45)'),
 ('if ok and not eingriff:\n                yield Aufruf("input_boolean.turn_on", r.merker)', 'if ok:\n                yield Aufruf("input_boolean.turn_on", r.merker)'),
 ('if ok and eingriff:\n                yield Logbuch', 'if False:\n                yield Logbuch'),
 ('if (ok and not eingriff) or (not ok and a.id != "takt"):', 'if (ok and not eingriff) or not ok:'),
 ('t["sperre_ok"].format(ziel=ganz(ziel))', 't["sperre_ok"].format(ziel=ziel)'),
 ('if an and eingriff and not soll and wr_da:', 'if an and eingriff and not soll:'),
 ('if w.zustand(r.steuermodus) != e.opt_sperren:\n                yield Aufruf("input_boolean.turn_off", r.merker)', 'if True:\n                yield Aufruf("input_boolean.turn_off", r.merker)'),
 ('grund = tl["grund_aus"] if not sperre else', 'grund = tl["grund_aus"] if sperre else'),
 ('yield Logbuch(tl["log"], tl["geloest"].format(grund=grund), r.sperre)',
  'yield Logbuch(tl["log"], tl["geloest"].format(grund=grund), r.halten)'),
 ('if a.id == "laedt":', 'if a.id in ("laedt", "takt"):'),
 # Ende, während geladen oder entladen wird
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and (sperre or eingriff or vorher >= 10) and (a.id == "halten" or ruhig):'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and (sperre or eingriff or (vorher > 10 and not belegt)) and (a.id == "halten" or ruhig):'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):', 'if not an and not belegt and (sperre or eingriff or vorher >= 10) and (a.id == "halten" or ruhig):'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == LADEN'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == ENTLADEN'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = not automatik'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10 and not belegt'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher > 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10 and w.zustand(r.modus) != LADEN'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10 and w.zustand(r.modus) != ENTLADEN'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10 and w.zustand(r.modus) == AUTOMATIK'),
 ('if not sperre and not eingriff:', 'if True:'),
 ('if not sperre and not eingriff:', 'if not eingriff:'),
 ('if not sperre and not eingriff:', 'if not sperre:'),
 ('if geloest and vorher >= 10 and not zurueck:', 'if geloest and not zurueck:'),
 ('if geloest and vorher >= 10 and not zurueck:', 'if vorher >= 10 and not zurueck:'),
 ('if geloest and vorher >= 10 and not zurueck:', 'if geloest and vorher >= 10 and belegt:'),
 ('was = t["ende_entladen"] if w.zustand(r.modus) == ENTLADEN else t["ende_laden"]', 'was = t["ende_laden"]'),
 ('"nachgeholt": "target state of charge back to {v} %', '"nachgeholt": "target SOC back to {v} %'),
 ('"ende_entladen": "entlädt der Akku"', '"ende_entladen": "entladen"'),
 ('"titel_laedt": "Battery – charge block has no effect"', '"titel_laedt": "Battery – charge block not effective"'),
 ('"erneut": "erneut gesperrt (Steuermodus stand auf „{wr}“)"', '"erneut": "erneut gesperrt (Steuermodus war „{wr}“)"'),
 ('" Target state of charge back to {v} %."', '" Target SOC back to {v} %."'),
]

# „geloest“ zählt nur, wenn eingegriffen wurde – ohne Eingriff ist es egal, ob „not eingriff or …“ davorsteht
# „belegt“ in der ersten Bedingung spart nur den leeren Durchlauf: Ob das Ziel zurückkommt, entscheidet danach „zurueck“
GLEICHWERTIG = {
 'geloest = not eingriff or w.zustand(r.steuermodus) != e.opt_sperren',
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):',
  'if not an and (sperre or eingriff or vorher >= 10) and (a.id == "halten" or ruhig):'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == LADEN'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == ENTLADEN'),
}

if __name__ == "__main__":
    sys.exit(0 if probe("ladesperre_kern.py", "ladesperre_s1.py", M, GLEICHWERTIG) else 1)
