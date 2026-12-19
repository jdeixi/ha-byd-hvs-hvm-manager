"""Fehlerprobe für S-1 Lade-Bremse (Baustein 2).

  python3 dev/s1/lade_bremse_fehlerprobe.py

Stand 12.12. (mit B-102 aus 1.53.0): alle gefangen oder gleichwertig (siehe ``GLEICHWERTIG``).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 ('MODUS, MAX = "single", 1', 'MODUS, MAX = "queued", 10'),
 ('AufTakt("takt", 0, sekunden=30)', 'AufTakt("takt", 0, sekunden=20)'),
 ('AufZustand("einstellung", (r.stufe, r.modus)),', 'AufZustand("einstellung", (r.stufe,)),'),
 ('AufStart("start"),', ''),
 ('if (a.id != "takt" or zahl(w.zustand(r.zelle_max), 0) >= zahl(w.zustand(r.start), 3.45)', 'if (zahl(w.zustand(r.zelle_max), 0) >= zahl(w.zustand(r.start), 3.45)'),
 ('or zahl(w.zustand(r.grenze), 0) > 0 or w.zustand(r.eingriff) == "on"):', 'or w.zustand(r.eingriff) == "on"):'),
 ('or zahl(w.zustand(r.grenze), 0) > 0 or w.zustand(r.eingriff) == "on"):', 'or zahl(w.zustand(r.grenze), 0) > 0):'),
 ('frei_v = zahl(w.zustand(r.frei), 3.37)', 'frei_v = zahl(w.zustand(r.frei), 3.37) + 0.01'),
 ('laden = max([0, 0 - zahl(w.zustand(r.leistung), 0)])', 'laden = max([0, zahl(w.zustand(r.leistung), 0)])'),
 ('c = zellen if zellen > 0 else 32', 'c = zellen if zellen > 0 else 16'),
 ('zelle = f"M{(nr - 1) // c + 1}.{(nr - 1) % c + 1}" if nr > 0 else "?"', 'zelle = f"M{nr // c + 1}.{nr % c + 1}" if nr > 0 else "?"'),
 ('neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100])', 'neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.75) / 100) * 100])'),
 ('neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100])', 'neu = max([minp, runden((laden * 0.8) / 100) * 100])'),
 ('neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100])', 'neu = max([runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100, minp])'),
 ('if grenze > 0 and wr_da and (stufe == AUS or', 'if grenze > 0 and (stufe == AUS or'),
 ('(stufe == BEOBACHTEN and eingriff) or not automatik or umax < frei_v', '(stufe == BEOBACHTEN) or not automatik or umax < frei_v'),
 ('or soc >= 99.5 or laden < 50):', 'or soc >= 99 or laden < 50):'),
 ('or soc >= 99.5 or laden < 50):', 'or soc >= 99.5 or laden < 20):'),
 ('elif stufe == BEOBACHTEN and eingriff:\n                grund', 'elif stufe == BEOBACHTEN:\n                grund'),
 ('if eingriff and automatik and wr == e.opt_pv_grenze:', 'if eingriff and wr == e.opt_pv_grenze:'),
 ('if eingriff and automatik and wr == e.opt_pv_grenze:', 'if automatik and wr == e.opt_pv_grenze:'),
 ('{"value": hoechstens_max(w, r.pv_grenze, e.freigabe)},\n                                 weiter=True)',
  '{"value": hoechstens_max(w, r.pv_grenze, e.freigabe)})'),
 # 1.x B-151 (1.68.0): Höchstwert der Zahl
 ('{"value": hoechstens_max(w, r.pv_grenze, e.freigabe)}', '{"value": e.freigabe}'),
 ('    if m is not None and m > 0:\n        return _nativ(min(', '    if m is not None:\n        return _nativ(min('),
 ('        return _nativ(min(zahl(wert, 12800.0), m))', '        return _nativ(max(zahl(wert, 12800.0), m))'),
 ('yield Pause(3)\n                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})', 'yield Pause(2)\n                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})'),
 ('yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})\n                    yield Pause(3)', 'yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)\n                    yield Pause(3)'),
 ('if e.skript:\n                        yield Aufruf(e.skript)', 'if False:\n                        yield Aufruf(e.skript)'),
 ('t["geloest"].format(grund=grund, zelle=zelle, umax=f"{umax:.3f}", soc=runden(soc))', 't["geloest"].format(grund=grund, zelle=zelle, umax=f"{umax:.2f}", soc=runden(soc))'),
 ('if (stufe != AUS and automatik and umax >= start_v and laden > minp', 'if (stufe != AUS and umax >= start_v and laden > minp'),
 ('if (stufe != AUS and automatik and umax >= start_v and laden > minp', 'if (stufe != AUS and automatik and umax > start_v and laden > minp'),
 ('if (stufe != AUS and automatik and umax >= start_v and laden > minp', 'if (stufe != AUS and automatik and umax >= start_v and laden >= minp'),
 ('and neu < (grenze if grenze > 0 else 99999) - 50):', 'and neu < (grenze if grenze > 0 else 99999)):'),
 ('if wr != e.opt_pv_grenze:\n                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_pv_grenze})', 'if True:\n                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_pv_grenze})'),
 ('yield Aufruf("input_boolean.turn_on", r.eingriff)\n                    yield Pause(2)', 'yield Aufruf("input_boolean.turn_on", r.eingriff)\n                    yield Pause(1)'),
 ('kw=_runden1(neu / 1000)', 'kw=runden(neu / 1000)'),
 ('laden=_runden1(laden / 1000), soc=runden(soc)), r.stufe)', 'laden=_runden1(laden / 1000), soc=runden(soc)), r.steuermodus)'),
 ('if eingriff and wr_da and (wr != e.opt_pv_grenze or not automatik):', 'if eingriff and (wr != e.opt_pv_grenze or not automatik):'),
 ('if eingriff and wr_da and (wr != e.opt_pv_grenze or not automatik):', 'if eingriff and wr_da and wr != e.opt_pv_grenze:'),
 ('"g_laedt": "no longer charging"', '"g_laedt": "not charging any more"'),
 ('"wuerde": "würde bremsen (nur beobachtet)"', '"wuerde": "würde bremsen (beobachtet)"'),
 ('"aussen": "Inverter was changed by something else ({wr}) – brake reset"', '"aussen": "Inverter was changed elsewhere ({wr}) – brake reset"'),
 # ab 1.53.0 (B-102): zurück an die Lade-Grenze
 ('grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)',
  'grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" else 0)'),
 ('grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)',
  'grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg_stufe == AKTIV else 0)'),
 ('grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)',
  'grenze_lg = _nativ(ganz(lg.get("w", 5000), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)'),
 ('lg = json.loads(lg_text) if lg_text.startswith("{") else {}', 'lg = {}'),
 ('wert = _nativ(min([grenze_lg, zahl(w.attribut(r.pv_grenze, "max"), grenze_lg)]))', 'wert = grenze_lg'),
 ('yield Aufruf("number.set_value", r.pv_grenze, {"value": wert}, weiter=True)', 'yield Aufruf("number.set_value", r.pv_grenze, {"value": wert}, weiter=True)\n                    yield Pause(3)'),
 ('if grenze_lg > 0:\n                    # an die Lade-Grenze', 'if False:\n                    # an die Lade-Grenze'),
 ('zurueck = grenze_lg > 0 and eingriff and automatik and wr == e.opt_pv_grenze', 'zurueck = grenze_lg > 0'),
 ('"zurueck": " · zurück an die Lade-Grenze ({kw} kW)"', '"zurueck": " · zurück an die Lade-Grenze {kw} kW"'),
 ('kw.replace(".", ",").replace(",0", "") if self.e.sprache == "de"', 'kw.replace(".", ",") if self.e.sprache == "de"'),
 ('else kw.replace(".0", ""))', 'else kw)'),
 ('if wr == e.opt_pv_grenze and not eingriff:\n                    yield Aufruf("input_boolean.turn_on", r.eingriff)', 'if False:\n                    yield Aufruf("input_boolean.turn_on", r.eingriff)'),
 ('if wr == e.opt_pv_grenze and not eingriff:\n                    yield Aufruf("input_boolean.turn_on", r.eingriff)', 'if wr == e.opt_pv_grenze:\n                    yield Aufruf("input_boolean.turn_on", r.eingriff)'),
]

# Die Bedingung gilt für alle Auslöser: Ohne hohe Zelle, Grenze oder Merker greift ohnehin kein Zweig des Ablaufs, und der
# leere Lauf dauert keine Sekunde (belegt „single“ also nicht).
# Bei Gleichstand liefert max() einmal 1800.0, einmal 1800 – in Helfer, Wechselrichter und Logbuch dasselbe.
GLEICHWERTIG = {'if (a.id != "takt" or zahl(w.zustand(r.zelle_max), 0) >= zahl(w.zustand(r.start), 3.45)',
                ('neu = max([minp, runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100])',
                 'neu = max([runden(((grenze if grenze > 0 else laden) * 0.8) / 100) * 100, minp])')}

if __name__ == "__main__":
    sys.exit(0 if probe("lade_bremse_kern.py", "lade_bremse_s1.py", M, GLEICHWERTIG) else 1)
