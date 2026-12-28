"""Fehlerprobe für S-1 „Knöpfe in Meldungen“ (Baustein 5).

  python3 dev/s1/knoepfe_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/knoepfe_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('EREIGNIS = "mobile_app_notification_action"', 'EREIGNIS = "mobile_app_notification_clicked"'),
 ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "queued", 1'),
 ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "single", 5'),
 # welche Knöpfe
 ('VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+$")', 'VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+")'),
 ('VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+$")', 'VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_.+$")'),
 ('VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+$")', 'VOLL = re.compile(r"^AKKU_VOLL_AUSSETZEN_[0-9]+$", re.I)'),
 ('HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+$")', 'HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+")'),
 ('HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+$")', 'HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_.+$")'),
 ('HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+$")', 'HALTEN = re.compile(r"^AKKU_HALTEN_BEENDEN_[0-9]+$", re.I)'),
 ('art = "voll" if VOLL.match(aktion) else "halten" if HALTEN.match(aktion) else ""',
  'art = "halten" if VOLL.match(aktion) else "voll" if HALTEN.match(aktion) else ""'),
 ('knopf_ts = ganz(aktion.split("_")[-1], 0) if art else 0', 'knopf_ts = ganz(aktion.split("_")[-1], 0) + 1 if art else 0'),
 # wer darf
 ('benutzer = [u for p in r.personen if (u := w.attribut(p, "user_id"))]',
  'benutzer = [w.attribut(p, "user_id") for p in r.personen]'),
 ('erlaubt = a.user_id is not None and a.user_id in benutzer', 'erlaubt = a.user_id in benutzer'),
 ('erlaubt = a.user_id is not None and a.user_id in benutzer', 'erlaubt = a.user_id is not None'),
 ('erlaubt = a.user_id is not None and a.user_id in benutzer', 'erlaubt = True'),
 ('erlaubt = a.user_id is not None and a.user_id in benutzer',
  'erlaubt = a.user_id is not None and a.user_id.lower() in [b.lower() for b in benutzer]'),
 # gültig
 ('(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)', '(art == "voll" and jetzt <= knopf_ts <= jetzt + GUELTIG_S)'),
 ('(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)', '(art == "voll" and jetzt < knopf_ts < jetzt + GUELTIG_S)'),
 ('(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)', '(art == "voll" and jetzt < knopf_ts)'),
 ('(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)', '(art == "voll" and knopf_ts <= jetzt + GUELTIG_S)'),
 ('(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S)',
  '(art == "voll" and jetzt < knopf_ts <= jetzt + GUELTIG_S and w.zustand(r.halten) == "on")'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 60 < jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 61 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 60 <= jetzt < knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 60 <= jetzt and w.zustand(r.halten) == "on"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) != "off"))):'),
 ('or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S and w.zustand(r.halten) == "on"))):',
  'or (art == "halten" and knopf_ts - 60 <= jetzt <= knopf_ts + GUELTIG_S))):'),
 ('GUELTIG_S = 12 * 3600', 'GUELTIG_S = 12 * 3600 + 1'),
 ('GUELTIG_S = 12 * 3600', 'GUELTIG_S = 12 * 3600 - 1'),
 # Ablauf
 ('if zahl(w.attribut(r.aussetzen, "timestamp"), 0) < s.knopf_ts + 60:', 'if zahl(w.attribut(r.aussetzen, "timestamp"), 0) <= s.knopf_ts + 60:'),
 ('if zahl(w.attribut(r.aussetzen, "timestamp"), 0) < s.knopf_ts + 60:', 'if zahl(w.attribut(r.aussetzen, "timestamp"), 0) < s.knopf_ts + 59:'),
 ('if zahl(w.attribut(r.aussetzen, "timestamp"), 0) < s.knopf_ts + 60:', 'if True:'),
 ('yield Aufruf("input_datetime.set_datetime", r.aussetzen, {"timestamp": s.knopf_ts + 60})',
  'yield Aufruf("input_datetime.set_datetime", r.aussetzen, {"timestamp": s.knopf_ts})'),
 ('yield Logbuch(t["log"], t["voll"].format(uhr=zeit_text(w, s.knopf_ts, "%H:%M")), r.aussetzen)',
  'yield Logbuch(t["log"], t["voll"].format(uhr=zeit_text(w, s.knopf_ts + 60, "%H:%M")), r.aussetzen)'),
 ('yield Logbuch(t["log"], t["voll"].format(uhr=zeit_text(w, s.knopf_ts, "%H:%M")), r.aussetzen)',
  'yield Logbuch(t["log"], t["voll"].format(uhr=zeit_text(w, s.knopf_ts, "%H:%M")), r.halten)'),
 ('yield Aufruf("input_boolean.turn_off", r.halten)', 'yield Aufruf("input_boolean.toggle", r.halten)'),
 ('yield Logbuch(t["log"], t["halten"], r.halten)', 'yield Logbuch(t["log"], t["halten"], r.aussetzen)'),
 ('"log": "Akku Knöpfe",', '"log": "Akku-Knöpfe",'),
 ('"log": "Battery buttons",', '"log": "Battery Buttons",'),
 # 1.x 1.79.0: kurze Ausfälle (B-238), Helfer gleich sichern (B-251)
 ('                yield SICHERN  # sonst', '                pass  # sonst'),
]

GLEICHWERTIG = {
    # Ein Lauf ist im Prüfstand sofort fertig (keine Pause): „single“ verwirft nur, solange einer läuft – das sieht der
    # Prüfstand nicht; der Test in Home Assistant drückt zweimal kurz hintereinander
    ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "single", 5'),
    ('MODUS, MAX = "queued", 5', 'MODUS, MAX = "queued", 1'),
    # „ohne Benutzer nie“ steht wie im Blueprint doppelt (Personen ohne Benutzer fallen weg, und None zählt nie): fällt
    # eine Hälfte weg, hält die andere
    ('benutzer = [u for p in r.personen if (u := w.attribut(p, "user_id"))]',
     'benutzer = [w.attribut(p, "user_id") for p in r.personen]'),
    ('erlaubt = a.user_id is not None and a.user_id in benutzer', 'erlaubt = a.user_id in benutzer'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("knoepfe_kern.py", "knoepfe_s1.py", M, GLEICHWERTIG) else 1)
