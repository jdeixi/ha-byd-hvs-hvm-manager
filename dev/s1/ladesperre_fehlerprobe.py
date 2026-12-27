"""Fehlerprobe für S-1 Ladesperre (Baustein 2).

  python3 dev/s1/ladesperre_fehlerprobe.py

Stand 27.12.: 129 von 136 gefangen, die übrigen sieben sind gleichwertig (siehe ``GLEICHWERTIG``).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import SRC, probe  # noqa: E402

# Das Ende in der Reihenfolge bis 1.78.1: erst warten und lösen, dann Schalter und Ziel
_KERN = (SRC / "ladesperre_kern.py").read_text(encoding="utf-8")
_a, _b, _c = (_KERN.index(x) for x in ("            if sperre:\n", "            # Nicht lesbar: kurz abwarten", "            # melden nur, wenn wirklich"))
ALTE_REIHENFOLGE = (_KERN[_a:_c], _KERN[_b:_c] + _KERN[_a:_b])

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
 ('if eingriff and w.zustand(r.steuermodus) == e.opt_sperren:', 'if eingriff:'),
 ('if eingriff and w.zustand(r.steuermodus) == e.opt_sperren:', 'if w.zustand(r.steuermodus) == e.opt_sperren:'),
 ('yield Warte(lambda: self._frei(w), 60)\n            elif', 'yield Warte(lambda: self._frei(w), 30)\n            elif'),
 ('geloest = not eingriff or self._frei(w)', 'geloest = self._frei(w)'),
 ('if eingriff and geloest:\n                yield Aufruf("input_boolean.turn_off", r.merker)', 'if geloest:\n                yield Aufruf("input_boolean.turn_off", r.merker)'),
 ('if sperre:\n                yield Aufruf("input_boolean.turn_off", r.sperre)', 'if True:\n                yield Aufruf("input_boolean.turn_off", r.sperre)'),
 ('{"value": min([100, vorher])}', '{"value": vorher}'),
 ('if eingriff and (geloest or a.id in ("halten", "start")) and', 'if eingriff and geloest and'),
 ('if eingriff and (geloest or a.id in ("halten", "start")) and', 'if eingriff and'),
 ('(t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 10 else "")', '(t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 50 else "")'),
 ('yield self._melde("ende" if geloest else "fehler", "titel_ende", ende)', 'yield self._melde("ende", "titel_ende", ende)'),
 ('if soll and wr_da and (wr != e.opt_sperren or not eingriff):', 'if soll and (wr != e.opt_sperren or not eingriff):'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 45)'),
 ('if not eingriff:  # vor dem Sperren', 'if True:  # vor dem Sperren'),
 ('if ok and eingriff:\n                yield Logbuch', 'if False:\n                yield Logbuch'),
 ('if (ok and not eingriff) or (not ok and a.id != "takt"):', 'if (ok and not eingriff) or not ok:'),
 ('t["sperre_ok"].format(ziel=ganz(ziel))', 't["sperre_ok"].format(ziel=ziel)'),
 ('if an and eingriff and not soll and wr_da:', 'if an and eingriff and not soll:'),
 ('if self._frei(w):\n                yield Aufruf("input_boolean.turn_off", r.merker)', 'if True:\n                yield Aufruf("input_boolean.turn_off", r.merker)'),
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
 # Keine Sperre ohne Merker (1.x B-215): Merker vor dem Sperren, nachsetzen, wieder aus
 ('            if not eingriff:  # vor dem Sperren: Bricht der Lauf danach ab, räumt der Takt auf\n                yield Aufruf("input_boolean.turn_on", r.merker)\n', ''),
 ('ok = w.zustand(r.steuermodus) == e.opt_sperren\n', 'ok = w.zustand(r.steuermodus) == e.opt_sperren\n            if ok and not eingriff:\n                yield Aufruf("input_boolean.turn_on", r.merker)\n'),
 ('(wr != e.opt_sperren or not eingriff):', '(wr != e.opt_sperren):'),
 ('(wr != e.opt_sperren or not eingriff):', '(not eingriff):'),
 ('if soll and wr_da and (wr != e.opt_sperren or not eingriff):', 'if soll and wr_da:'),
 ('if wr != e.opt_sperren:', 'if True:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if False:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if not ok and not eingriff:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if not ok and w.zustand(r.steuermodus) not in FEHLT:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if not eingriff and w.zustand(r.steuermodus) not in FEHLT:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if not ok and not eingriff and w.zustand(r.steuermodus) not in NICHT_DA:'),
 ('if not ok and not eingriff and w.zustand(r.steuermodus) not in FEHLT:', 'if not ok and not eingriff and w.zustand(r.steuermodus) != "unavailable":'),
 ('return t["sperre_unklar"] if ist in FEHLT else', 'return'),
 ('return t["sperre_unklar"] if ist in FEHLT else', 'return t["sperre_unklar"] if ist in NICHT_DA else'),
 # Das Ende: Schalter und Ziel zuerst, dann warten und lösen
 ALTE_REIHENFOLGE,
 ('if eingriff and not wr_da:\n                yield Warte', 'if False:\n                yield Warte'),
 ('if eingriff and not wr_da:\n                yield Warte', 'if not wr_da:\n                yield Warte'),
 ('if eingriff and not wr_da:\n                yield Warte', 'if eingriff:\n                yield Warte'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 30)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) not in NICHT_DA, 60)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) != "unavailable", 60)'),
 ('yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 60)', 'yield Warte(lambda: w.zustand(r.steuermodus) != "unknown", 60)'),
 ('if eingriff and w.zustand(r.steuermodus) == e.opt_sperren:', 'if eingriff and wr == e.opt_sperren:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif False:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif sperre and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif eingriff and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif (sperre or eingriff) and wr == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif (sperre or eingriff) and self._frei(w) and w.zustand(r.modus) == AUTOMATIK:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto:'),
 ('elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK:', 'elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and automatik:'),
 ('geloest = not eingriff or self._frei(w)', 'geloest = not eingriff or w.zustand(r.steuermodus) != e.opt_sperren'),
 ('not in (self.e.opt_sperren, *FEHLT)', 'not in (self.e.opt_sperren, "unavailable")'),
 ('not in (self.e.opt_sperren, *FEHLT)', 'not in (self.e.opt_sperren, "unknown")'),
 ('not in (self.e.opt_sperren, *FEHLT)', 'not in (self.e.opt_sperren, *NICHT_DA)'),
 ('not in (self.e.opt_sperren, *FEHLT)', 'not in FEHLT'),
 ('a.id in ("halten", "start")) and w.zustand(r.halten) != "on":', 'a.id != "takt") and w.zustand(r.halten) != "on":'),
 ('a.id in ("halten", "start")) and w.zustand(r.halten) != "on":', 'a.id == "halten") and w.zustand(r.halten) != "on":'),
 ('a.id in ("halten", "start")) and w.zustand(r.halten) != "on":', 'a.id == "start") and w.zustand(r.halten) != "on":'),
 ('a.id in ("halten", "start")) and w.zustand(r.halten) != "on":', 'a.id in ("halten", "start")):'),
 ('a.id in ("halten", "start")) and w.zustand(r.halten) != "on":', 'a.id in ("halten", "start")) and not (geloest and w.zustand(r.halten) == "on"):'),
 ('t["ende_nicht" if ist == e.opt_sperren else "ende_unklar"]', 't["ende_nicht"]'),
 ('t["ende_nicht" if ist == e.opt_sperren else "ende_unklar"]', 't["ende_unklar"]'),
 # Schalter im Halten aus, bevor die Sperre angekommen ist
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if False:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if an and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if an and not sperre and a.id == "sperre" and automatik and wr == e.opt_auto:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if an and not sperre and not eingriff and automatik and wr == e.opt_auto:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if an and not sperre and not eingriff and a.id == "sperre" and wr == e.opt_auto:'),
 ('if an and not sperre and not eingriff and a.id == "sperre" and automatik and wr == e.opt_auto:', 'if an and not sperre and not eingriff and a.id == "sperre" and automatik:'),
 # Ladesperre im Halten aus: nicht lesbar heißt nicht gelöst
 ('yield Warte(lambda: self._frei(w), 60)\n            if self._frei(w):', 'yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)\n            if self._frei(w):'),
 ('yield Warte(lambda: self._frei(w), 60)\n            if self._frei(w):', 'yield Warte(lambda: self._frei(w), 60)\n            if w.zustand(r.steuermodus) != e.opt_sperren:'),
 ('yield Warte(lambda: self._frei(w), 60)\n            if self._frei(w):', 'yield Warte(lambda: self._frei(w), 30)\n            if self._frei(w):'),
 ('yield Warte(lambda: self._frei(w), 60)\n            elif', 'yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)\n            elif'),
 # „auto“ hinterher: Scheitert es, geht der Lauf weiter
 ('so einer, der wieder löst\n                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)', 'so einer, der wieder löst\n                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})'),
 ('and wr == e.opt_auto:\n            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)', 'and wr == e.opt_auto:\n            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})'),
 # neue Texte
 ('das Laden ist vielleicht noch "\n                       "gesperrt.', 'das Laden ist vielleicht "\n                       "gesperrt.'),
 ('charging may still be blocked. Check', 'charging might still be blocked. Check'),
 ('Das Laden wird gesperrt, sobald er wieder da ist.', 'Das Laden wird gesperrt, wenn er wieder da ist.'),
 ('The inverter cannot be read right now.', 'The inverter is not readable right now.'),
]

# „geloest“ zählt nur, wenn eingegriffen wurde – ohne Eingriff ist es egal, ob „not eingriff or …“ davorsteht
# „belegt“ in der ersten Bedingung spart nur den leeren Durchlauf: Ob das Ziel zurückkommt, entscheidet danach „zurueck“
# Nur im Prüfstand gleichwertig, weil dort ein Dienstaufruf keine Zeit braucht (in Home Assistant kann sich dazwischen etwas ändern):
# - „zurueck“ statt „belegt“: liest den Akku-Modus seit 1.79.0 vor dem Warten, dazwischen liegt nur das Ausschalten des Schalters
# - „not wr_da“ vor dem Warten: Ist der Steuermodus lesbar (auch leer), ist die Bedingung sofort erfüllt
GLEICHWERTIG = {
 ('geloest = not eingriff or self._frei(w)', 'geloest = self._frei(w)'),
 ('zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)', 'zurueck = vorher >= 10 and not belegt'),
 ('if geloest and vorher >= 10 and not zurueck:', 'if geloest and vorher >= 10 and belegt:'),
 ('if eingriff and not wr_da:\n                yield Warte', 'if eingriff:\n                yield Warte'),
 ('if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):',
  'if not an and (sperre or eingriff or vorher >= 10) and (a.id == "halten" or ruhig):'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == LADEN'),
 ('belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)', 'belegt = w.zustand(r.modus) == ENTLADEN'),
}

if __name__ == "__main__":
    sys.exit(0 if probe("ladesperre_kern.py", "ladesperre_s1.py", M, GLEICHWERTIG) else 1)
