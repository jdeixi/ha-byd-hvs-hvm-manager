"""Fehlerprobe für S-1 „Akku-Steuerung“ – der Block „Leistung“ (ab Blueprint v1.44.6, B-083).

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
 ('art = t["art_laden"] if l_modus == LADEN else t["art_entladen"]', 'art = t["art_laden"]'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_ok and l_korrektur and not l_frisch:'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_ok and l_korrektur and l_ist is not None:'),
 ('if l_ok and l_korrektur and not l_frisch and l_ist is not None:', 'if l_korrektur and not l_frisch and l_ist is not None:'),
 ('text = t["l_korrektur"].format(art=art, ist=runden(l_ist), soll=l_soll)', 'text = t["l_korrektur"].format(art=art, ist=l_ist, soll=l_soll)'),
 ('text = t["l_fehler"].format(art=art, soll=l_soll, jetzt=w.zustand(l_ent), modus=l_modus)',
  'text = t["l_fehler"].format(art=art, soll=l_soll, jetzt=runden(w.zustand(l_ent)), modus=l_modus)'),
 ('            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:\n                yield self._melde("fehler", t["fehler_titel"], text)\n\n    def _sperre',
  '            if a.id != "pruefung" or w.jetzt().minute % 15 < 5:\n                yield self._melde("fehler", t["fehler_titel"], text)\n\n    def _sperre'),
 ('            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:\n                yield self._melde("fehler", t["fehler_titel"], text)\n\n    def _sperre',
  '            yield self._melde("fehler", t["fehler_titel"], text)\n\n    def _sperre'),
 # Aufruf am Ende des Laufs
 ('        yield from self._leistung(w, a, gesperrt)\n', '        yield from self._leistung(w, a, False)\n'),
]

GLEICHWERTIG = {
 # nur Zahl gegen Gleitkommazahl im Dienstaufruf: der Prüfstand speichert den Wert als Text, die Spur vergleicht als JSON
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    liste = M
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        liste = M[k::n]
    sys.exit(0 if probe("steuerung_kern.py", "steuerung_s1.py", liste, GLEICHWERTIG) else 1)
