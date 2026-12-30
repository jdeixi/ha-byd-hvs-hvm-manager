"""S-1 für „Spitzen kappen ohne Web-Zugang“ (Z-117): derselbe Ablauf mit Blueprint und Kern muss dieselbe Spur geben.

  python3 dev/s1/spitzen_modbus_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/spitzen_modbus_s1.py pruefen [-v] [Suchwort]                          Kern gegen die eingefrorenen Spuren
  … zufall <ab> <Anzahl>                                                              mehr Zufallsabläufe, nur die Regeln (ohne Vorlage)

Die Abläufe stammen aus dem Ablauf-Test von 1.x (``dev/akku-steuerung/test_spitzen_modbus.py``, Stand 7ff9eae). Jeder Ablauf hat eine
Erwartung und muss die Regeln aus ``spitzen_welt.Welt.regeln`` einhalten; dazu kommt der Vergleich mit der Spur des Blueprints. Die langen
Gruppen „Zu spät“ und „Zufall“ laufen nur auf Deutsch (die Texte sind in den anderen).
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spitzen_welt as SW  # noqa: E402
from spitzen_welt import (ALLE, AN, AUS, AUTO, BACKUP, BLOCK, BREMSE, ENTLADEN, HAND, HMARK, HOLD, KALIB, LADEN, LIMIT, MERKER,  # noqa: E402
                          MODUS, MONATE, NETZ, NETZZIEL, OPT, POWER, PV, SOC, STATUS, STUFE, T0, WERTE, WR, Blueprint, Kern, Welt, art)

GOLDEN = Path(__file__).resolve().parent / "golden" / "spitzen_modbus.json"
TEILE = 16
ZUFALL = 320


class Lauf:
    """Ein Durchlauf durch alle Abläufe mit einem Ausführer. ``teil`` = nur jeder n-te Ablauf (zum Aufteilen auf Prozesse)."""

    def __init__(self, aus, teil=None, suche="", kurz=False, zufall=None):
        self.aus, self.teil, self.suche, self.kurz = aus, teil, suche.lower(), kurz
        self.zufall = zufall or (0, 40 if kurz else ZUFALL)
        self.nr, self.erg = -1, []
        self.spaeter, self.tat = {}, dict(sperren=0, begrenzen=0, loesen=0, uebernahme=0, spaet=0)

    def dran(self, name):
        self.nr += 1
        return (not self.teil or self.nr % self.teil[1] == self.teil[0]) and self.suche in name.lower()

    def zeige(self, ok, name, welten, mehr=""):
        self.erg.append((name, bool(ok), mehr, [w.spur() for w in welten]))


L: Lauf = None  # der laufende Durchlauf


def welt(dauer=300, **kw):
    w = Welt(L.aus, **kw)
    for _ in range(dauer):
        w.schritt()
    return w


def fall(name, check, **kw):
    if not L.dran(name):
        return
    w = welt(**kw)
    schlecht = w.regeln()
    try:
        gut = bool(check(w))
    except (IndexError, KeyError, StopIteration) as e:
        gut, schlecht = False, schlecht + [type(e).__name__]
    L.zeige(gut and not schlecht and not w.fehler, name, [w], str((schlecht or w.fehler)[:2]) if schlecht or w.fehler else "Erwartung verfehlt" if not gut else "")


# ---- Ausgangslagen und Eingriffe ----
def merk(**kw):
    return json.dumps(kw, separators=(",", ":"))


TS = int(T0.timestamp())
RUHE = dict(wr=BLOCK, merker=merk(s="an", m="r", t=TS - 3000))
SPITZE = dict(wr=LIMIT, zahl=1500, bedarf=3200, merker=merk(s="an", m="k", w=1500, t=TS - 3000))
K = dict(wr=BLOCK, merker=RUHE["merker"])
AB = 20  # erster Takt


def st(e, v):
    return lambda w: w.setze(e, v)


def modus(neu):
    return lambda w: (w.setze(MODUS, neu), w.st_jobs.append("modus"))


def halten_an(w):  # Laden & Halten über die Entladesperre
    w.setze(HOLD, "on"), w.lh_jobs.append("start")


def halten_aus(w):
    w.setze(HOLD, "off"), w.lh_jobs.append("aus")


def bremse(zaeh=False):
    return lambda w: (setattr(w, "bremse_will", True), setattr(w, "bremse_zaeh", zaeh))


def bremse_aus(w):
    w.bremse_will = False


def kalib(an):
    return lambda w: setattr(w, "kalib_will", an)


def hand(sek):
    def f(w):
        w.hand = w.jetzt.timestamp() + sek
        w.setze(HAND, (w.jetzt + timedelta(seconds=sek)).strftime("%Y-%m-%d %H:%M:%S"))
    return f


def wr_weg(weg):
    def f(w):
        w.wr_weg = weg
        w.zeige_wr()
    return f


def von_aussen(option, wer="hand"):
    return lambda w: w.stelle(option, wer)


def stufig(*paare):
    """(ab Sekunde, Wert), …"""
    return lambda t: [v for a, v in paare if a <= t][-1]


B1, L1, A1 = ("modus", BLOCK), ("modus", LIMIT), ("modus", AUTO)
Z = lambda v: ("zahl", float(v))
nichts = lambda w: not w.befehle


def ablaeufe():  # noqa: C901, PLR0912, PLR0915 – alle Abläufe aus 1.x, der Reihe nach
    # ==== 1. Beginn, Ende, Einstellungen ====
    fall("Beginn: 19 % → gesperrt, Merker vor dem Befehl", lambda w: w.befehle == [(AB, *B1)] and w.ruhe() and w.merker[0][0] == AB and w.m() == dict(s="an", m="r", t=TS + AB)
         and len(w.log) == 1 and "20 %" in w.log[0][1] and "19 %" in w.log[0][1], soc=19)
    fall("Beginn: genau 20 % nicht", nichts, soc=20)
    fall("Beginn: 19,9 %", lambda w: w.b() == [B1], soc=19.9)
    fall("Beginn: Vorrat 30 %", lambda w: w.b() == [B1], soc=29, werte=AN.replace('"s":20', '"s":30'))
    fall("Vorrat 80 % gilt als 50 %, 3 % als 10 %", lambda w: w.b() == [B1], soc=49, werte=AN.replace('"s":20', '"s":80'))
    fall("Vorrat 3 % gilt als 10 %", lambda w: w.b() == [B1], soc=9.5, werte=AN.replace('"s":20', '"s":3'))
    fall("Vorrat 3 % gilt als 10 %: bei 10 % nicht", nichts, soc=10, werte=AN.replace('"s":20', '"s":3'))
    fall("Ohne „s“ gilt 20 %", lambda w: w.b() == [B1], soc=19, werte='{"kd":1}')
    fall("Ohne „s“ gilt 20 %: bei 21 % nicht", nichts, soc=21, werte='{"kd":1}')
    fall("Ende: 22,9 % bleibt gesperrt", lambda w: nichts(w) and w.ruhe(), soc=22.9, dauer=700, **RUHE)
    fall("Ende: 23 % löst im nächsten Takt", lambda w: w.b() == [A1] and w.frei() and w.befehle[0][0] == 140 and len(w.raten) == 1 and len(w.log) == 1 and "23 %" in w.log[0][1],
         soc=stufig((0, 22), (100, 23)), **RUHE)
    fall("Ende in der Spitze: erst die Zahl auf das Maximum, dann „auto“", lambda w: w.b() == [Z(12800), A1] and w.befehle[1][0] - w.befehle[0][0] == 2 and w.frei(), soc=23, **SPITZE)
    fall("Ende in der Spitze: Maximum der Zahl 10000", lambda w: w.b() == [Z(10000), A1] and w.frei(), soc=23, zahl_max=10000, **SPITZE)
    fall("Nach dem Lösen frühestens nach 5 min wieder", lambda w: w.b() == [A1, B1] and w.befehle[1][0] - w.befehle[0][0] >= 300, soc=stufig((0, 23), (60, 15)), dauer=700, **RUHE)
    for name, werte in (("kd = 0", AUS), ("ohne kd", '{"l":2000,"s":20}'), ("leer", ""), ("unknown", "unknown"), ("abgeschnitten", AN[:-1]), ("abgeschnitten nach kd", '{"kd":1,"l":'),
                        ("kein JSON", "{kd:1}"), ("Liste", '[1,2]'), ("kd als Text", AN.replace('"kd":1', '"kd":"1"')), ("ka = 1", AN.replace('"ka":0', '"ka":1')),
                        ("Monat nicht dabei", AN.replace('"m":[1,2,3,10,11,12]', '"m":[1,2]')), ("keine Monate", AN.replace('"m":[1,2,3,10,11,12]', '"m":[]'))):
        fall(f"Einstellungen {name}: beginnt nicht", lambda w: nichts(w) and not w.log, werte=werte)
        fall(f"Einstellungen {name}: löst eine laufende Sperre", lambda w: w.b() == [A1] and w.frei() and w.befehle[0][0] <= 61, ereignisse=[(60, st(WERTE, werte))], **RUHE)
    fall("Einstellungen: m ist keine Liste → Vorgabe (Oktober bis März)", lambda w: w.b() == [B1], werte=AN.replace("[1,2,3,10,11,12]", "7"))
    fall("Einstellungen: m ist keine Liste → Vorgabe, im Mai nicht", nichts, werte=AN.replace("[1,2,3,10,11,12]", "7"), t0=datetime(2026, 5, 5, 17, 0, tzinfo=timezone.utc))
    fall("Einstellungen: l ist ein Text → 2000 W", lambda w: w.spitze(1500), werte=AN.replace('"l":2000', '"l":"x"'), bedarf=3200, wr=BLOCK, merker=RUHE["merker"])
    fall("Einstellungen mit Leerzeichen", lambda w: w.b() == [B1], werte='{ "kd" : 1 , "s" : 20 , "m" : [ 1, 12 ] }')
    fall("Stufe „Aus“: beginnt nicht", nichts, stufe="Aus")
    for name, kw in (("Akku-Modus erst seit 90 s „Automatik“", dict(seit={MODUS: 100})), ("Laden & Halten erst seit 200 s aus", dict(seit={HOLD: 200})),
                     ("Steuermodus erst seit 30 s „auto“", dict(seit={WR: 30})), ("Merker erst seit 100 s leer", dict(seit={MERKER: 100}))):
        fall(f"Beginn wartet: {name}", lambda w: nichts(w), dauer=25, **kw)
        fall(f"Beginn wartet: {name}, dann beginnt er", lambda w: w.b() == [B1], dauer=300, **kw)
    for name, kw in (("Akku-Modus „Laden aus Netz“", dict(modus="Laden aus Netz")), ("Laden & Halten an", dict(st={HOLD: "on"})), ("Sperr-Merker an", dict(st={HMARK: "on"}, fehlt=())),
                     ("Lade-Bremse", dict(st={BREMSE: "on"}, wr=PV, ereignisse=[(1, bremse(True))])), ("Kalibrierhilfe", dict(st={KALIB: "on"}, wr=LIMIT, kalib_will=True)), ("Netzziel gesetzt", dict(st={NETZZIEL: '{"w":-500,"s":"ok"}'})),
                     ("Backup-Modus", dict(st={BACKUP: "on"})), ("Netzstatus", dict(st={STATUS: "off_grid"})), ("Handbetrieb", dict(hand=TS + 9999)),
                     ("fremde Entladesperre", dict(wr=BLOCK)), ("im Mai", dict(t0=datetime(2026, 5, 5, 17, 0, tzinfo=timezone.utc))), ("fremde Begrenzung", dict(wr=LIMIT)), ("PV-Ladebegrenzung", dict(wr=PV))):
        dauer = 200 if name == "Sperr-Merker an" else 700
        fall(f"Beginnt nicht: {name}", lambda w: nichts(w) and not w.log and w.ist(MERKER) == "", dauer=dauer, **kw)
    fall("Netzziel mit w = 0 stört nicht", lambda w: w.b() == [B1], st={NETZZIEL: '{"w":0,"s":"","p":0,"k":0,"f":0,"b":0,"r":0}'})
    fall("Fehlen die Helfer der anderen, geht es trotzdem", lambda w: w.b() == [B1], fehlt=[NETZZIEL, HAND, KALIB, HMARK, BREMSE, MONATE])

    for name, kw in (("Ladestand 50 %", dict(soc=50)), ("im Mai", dict(t0=datetime(2026, 5, 5, 17, 0, tzinfo=timezone.utc))), ("kd = 0", dict(werte=AUS)), ("Laden & Halten", dict(st={HOLD: "on"})),
                     ("Akku-Modus „Entladen“", dict(modus="Entladen", wr=ENTLADEN)), ("Stufe „Aus“", dict(stufe="Aus"))):
        fall(f"Kein Lauf im Takt, solange nichts zu tun ist: {name}", lambda w: not w.laeufe, dauer=700, **kw)
    fall("Ruhe: nur alle 5 min ein Lauf", lambda w: len(w.laeufe) == 4 and w.ruhe(), dauer=1200, **RUHE)

    # ==== 2. Spitze ====
    fall("Spitze: 3200 W bei Grenze 2000 → 1500 W, erst nach 40 s", lambda w: w.b() == [L1, Z(1500)] and w.befehle[0][0] == 60 and w.spitze(1500) and "1,5 kW" in w.log[0][1].replace("1.5", "1,5"),
         bedarf=3200, dauer=130, **K)
    fall("Spitze: 30 s Wasserkocher wird nicht gekappt", lambda w: nichts(w) and w.ruhe(), bedarf=stufig((0, 500), (15, 3200), (45, 500)), **K)
    fall("Spitze: beginnt aus „frei“ über die Sperre", lambda w: w.b() == [B1, L1, Z(1500)] and w.spitze(1500), bedarf=3200, dauer=200)
    fall("Spitze: genau an der Grenze nicht", nichts, bedarf=2000, **K)
    fall("Spitze: 1 W darüber → 500 W", lambda w: w.spitze(500), bedarf=2001, **K)
    fall("Spitze: höher im nächsten Takt", lambda w: w.b() == [Z(3000)] and w.befehle[0][0] == 80 and w.spitze(3000), **{**SPITZE, "bedarf": stufig((0, 3200), (70, 4600))})
    fall("Spitze: bleibt, wenn der Akku liefert (kein Pendeln)", lambda w: nichts(w) and w.spitze(1500), dauer=1200, **SPITZE)
    fall("Spitze: tiefer erst nach 2 min", lambda w: w.b() == [Z(500)] and 180 <= w.befehle[0][0] - 20 <= 200 and w.spitze(500), **{**SPITZE, "bedarf": stufig((0, 3200), (70, 2300))}, dauer=400)
    fall("Spitze: 1 min tiefer, dann wieder: nichts", lambda w: nichts(w) and "u" not in w.m(), **{**SPITZE, "bedarf": stufig((0, 3200), (70, 2300), (130, 3200))}, dauer=400)
    fall("Spitze vorbei: nach 2 min direkt gesperrt", lambda w: w.b() == [B1] and w.befehle[0][0] == 200 and w.ruhe() and len(w.log) == 1, **{**SPITZE, "bedarf": stufig((0, 3200), (70, 800))}, dauer=400)
    fall("Spitze: höchstens das Maximum der Zahl (steht nach dem Wählen schon dort)", lambda w: w.b() == [L1] and w.spitze(2600), bedarf=9000, zahl_max=2600, dauer=500, **K)
    fall("Spitze: Sensoren in kW", lambda w: w.b() == [L1, Z(1500)] and w.spitze(1500), bedarf=3200, kw=True, **K)
    fall("Spitze: nach dem ersten Wert frühestens 1 min später höher", lambda w: w.b() == [L1, Z(1500), Z(3000)] and w.befehle[2][0] - w.befehle[1][0] >= 59, bedarf=stufig((0, 3200), (62, 4600)), **K)
    fall("Spitze: Zahl von außen verstellt: nachgestellt", lambda w: w.b() == [Z(1500)] and w.spitze(1500), ereignisse=[(70, lambda w: w.stelle_zahl(9000))], **SPITZE)
    fall("Spitze am Tag: Sonne lädt, kein Entladen nötig", lambda w: nichts(w) and w.ruhe(), bedarf=-3000, dauer=700, **K)
    fall("Monatsspitze 3,1 kW über der Obergrenze: 3200 W → 500 W", lambda w: w.spitze(500), bedarf=3200, monate="2611:4.2:030715 2612:3.1:011815", **K)
    fall("Monatsspitze unter der Obergrenze zählt nicht", lambda w: w.spitze(1500), bedarf=3200, monate="2612:1.1:011815", **K)
    fall("Monatsspitze nur vom Vormonat zählt nicht", lambda w: w.spitze(1500), bedarf=3200, monate="2611:4.2:030715", **K)
    for name, m in (("kaputt", "2612:abc 2612:9"), ("unknown", "unknown"), ("leer", ""), ("mit zwei Punkten", "2612:1.2.3:011815"), ("unmöglich hoch", "2612:140.5:011815"), ("nicht verfügbar", "unavailable")):
        fall(f"Monatsspitze {name}: Obergrenze gilt", lambda w: w.spitze(1500), bedarf=3200, monate=m, **K)
    NACHT = datetime(2026, 11, 30, 23, 58, tzinfo=timezone.utc)
    fall("Monatswechsel: die alte Monatsspitze gilt nicht mehr", lambda w: not w.b(0, 120) and w.b(120) == [L1, Z(1500)], bedarf=3200, monate="2611:4.2:030715", t0=NACHT, dauer=400, **K)
    fall("Monatswechsel in einen Monat ohne Haken: löst", lambda w: w.b() == [A1] and 120 <= w.befehle[0][0] <= 440 and w.frei(), werte=AN.replace("[1,2,3,10,11,12]", "[11]"), t0=NACHT, dauer=600, **K)

    # ==== 3. und 4. Sensoren kurz und lange weg, Neustart ====
    for lage, kw, steht in (("Ruhe", RUHE, lambda w: w.ruhe()), ("Spitze", SPITZE, lambda w: w.spitze(1500))):
        for name, e in (("Ladestand", [SOC]), ("Akku-Leistung", [POWER]), ("Netzleistung", [NETZ]), ("alle BYD-Sensoren", ALLE), ("alle", (SOC, NETZ, POWER))):
            for von, dauer in ((100, 30), (75, 40), (100, 840)):
                fall(f"{lage}: {name} {dauer} s weg: bleibt", lambda w: nichts(w) and steht(w), ausfall=[(von, von + dauer, e)], dauer=von + dauer + 130, **kw)
        for name, e in (("Ladestand", SOC), ("Netzleistung", NETZ)):
            fall(f"{lage}: {name} 16 min weg: löst nach 15 min, einmal im Logbuch", lambda w: w.b(0, 1060) == ([A1] if lage == "Ruhe" else [Z(12800), A1]) and 1000 <= w.befehle[0][0] <= 1160
                 and len([1 for _, m in w.log if art(m) == ""]) == 1, ausfall=[(100, 9999, [e])], dauer=1300, **kw)
            fall(f"{lage}: {name} gibt es nicht: löst", lambda w: w.b()[-1] == A1 and w.befehle[0][0] <= 300 and w.frei(), fehlt=[e], dauer=500, **kw)
    fall("Ruhe: Akku-Leistung 16 min weg: bleibt gesperrt", lambda w: nichts(w) and w.ruhe(), ausfall=[(100, 9999, [POWER])], dauer=1300, **RUHE)
    fall("Ruhe: Akku-Leistung kurz weg, Spitze beginnt: gekappt über die Netzleistung", lambda w: w.b() == [L1, Z(1500)] and w.spitze(1500), bedarf=stufig((0, 500), (110, 3200)), ausfall=[(100, 400, [POWER])],
         dauer=400, **K)
    fall("Ruhe: Akku-Leistung schon 15 min weg: keine neue Spitze", lambda w: nichts(w) and w.ruhe(), bedarf=stufig((0, 500), (1100, 3200)), ausfall=[(100, 9999, [POWER])], dauer=1500, **K)
    fall("Spitze: Akku-Leistung 16 min weg: nach 15 min gesperrt, keine neue Spitze", lambda w: w.b() == [B1] and 1000 <= w.befehle[0][0] <= 1060 and w.ruhe(), ausfall=[(100, 9999, [POWER])], dauer=1500, **SPITZE)
    fall("Ruhe: Ladestand kurz weg, Spitze beginnt: wird gekappt", lambda w: w.b() == [L1, Z(1500)] and w.spitze(1500), bedarf=stufig((0, 500), (110, 3200)), ausfall=[(100, 400, [SOC])], dauer=400, **K)
    fall("Frei: Ladestand kurz weg: beginnt erst danach", lambda w: w.b() == [B1] and w.befehle[0][0] >= 200, ausfall=[(1, 200, [SOC])])
    fall("Frei: Netzleistung weg: beginnt nicht", nichts, ausfall=[(1, 9999, [NETZ])])
    fall("Ladestand eingefroren (über 1 h alt): löst", lambda w: w.b() == [A1] and w.frei(), ereignisse=[(30, lambda w: setattr(w, "fuehler", lambda: None)), (31, lambda w: setattr(w.z[SOC], "last_reported", T0 - timedelta(hours=2)))], dauer=400, **RUHE)
    fall("Spitze steigt, während die Akku-Leistung kurz fehlt: hält, danach höher", lambda w: not w.b(0, 200) and w.b() == [Z(3000)], **{**SPITZE, "bedarf": stufig((0, 3200), (110, 4600))}, ausfall=[(100, 200, [POWER])], dauer=400)
    for lage, kw, steht in (("Ruhe", RUHE, lambda w: w.ruhe()), ("Spitze", SPITZE, lambda w: w.spitze(1500))):
        fall(f"{lage}: Neustart von Home Assistant, Sensoren kommen 2:30 min später: bleibt", lambda w: nichts(w) and steht(w), neustart=[(60, 120)], ausfall=[(60, 270, (SOC, NETZ, POWER))], dauer=600, **kw)
        fall(f"{lage}: Neustart, inzwischen Stufe „Aus“: löst gleich", lambda w: w.b()[-1] == A1 and w.befehle[0][0] == 120 and w.frei(), neustart=[(60, 120)], ereignisse=[(90, st(STUFE, "Aus"))], dauer=300, **kw)
        fall(f"{lage}: Wechselrichter 5 min weg: nichts geschrieben, Merker bleibt", lambda w: nichts(w) and steht(w), ereignisse=[(50, wr_weg(True)), (350, wr_weg(False))], dauer=500, **kw)
        fall(f"{lage}: Wechselrichter weg, inzwischen Stufe „Aus“: löst, sobald er da ist", lambda w: w.befehle[0][0] >= 350 and w.b()[-1] == A1 and w.frei(),
             ereignisse=[(50, wr_weg(True)), (100, st(STUFE, "Aus")), (350, wr_weg(False))], dauer=600, **kw)
    fall("Neustart zwischen Merker und Befehl: wird nachgeholt", lambda w: w.ruhe(), verzug=lambda nr, was, v: None if nr == 0 else 1, neustart=[(21, 60)], dauer=700, soc=15)
    fall("Neustart in der Spitze zwischen Merker und Befehl: Sperre ist nicht verwaist", lambda w: w.ruhe() or w.spitze(1500), wr=BLOCK, bedarf=3200, merker=merk(s="an", m="k", w=1500, t=TS), besitzer="wir",
         neustart=[(2, 60)], dauer=900)
    for e, name in ((STUFE, "Stufe"), (WERTE, "Einstellungen"), (MODUS, "Akku-Modus")):
        fall(f"Helfer {name} kurz nicht verfügbar: bleibt", lambda w: nichts(w) and w.ruhe(), ereignisse=[(70, st(e, "unavailable")), (200, st(e, {STUFE: "Aktiv", WERTE: AN, MODUS: "Automatik"}[e]))], dauer=400, **RUHE)
        fall(f"Helfer {name} bleibt weg: löst", lambda w: w.b() == [A1] and w.frei(), ereignisse=[(70, st(e, "unavailable"))], dauer=1200, **RUHE)

    # Absturz: Die Helfer kommen aus der letzten Sicherung. Die eigene Sperre darf nie ohne Merker dastehen, eine fremde nie als eigene gelten.
    for ab in (21, 22, 25, 60, 300, 890):
        fall(f"Absturz {ab - 20} s nach dem Beginn: Sperre gehört weiter dieser Automation", lambda w: w.ruhe() and not w.notiz, absturz=[(ab, ab + 60)], dauer=ab + 700)
        fall(f"Absturz {ab - 20} s nach dem Beginn, danach ist der Vorrat voll: löst", lambda w: w.b()[-1] == A1 and w.frei(), absturz=[(ab, ab + 60)], soc=stufig((0, 15), (ab + 5, 90)), dauer=ab + 700)
        fall(f"Absturz {ab - 20} s nach dem Beginn, danach Stufe „Aus“: löst", lambda w: w.b()[-1] == A1 and w.frei(), absturz=[(ab, ab + 60)], ereignisse=[(ab + 100, st(STUFE, "Aus"))], dauer=ab + 700)
    for ab in (61, 63, 100, 400):
        fall(f"Absturz in der Spitze ({ab} s), der gesicherte Merker sagt noch Ruhe: regelt weiter", lambda w: w.spitze(1500) and not w.notiz, bedarf=3200, absturz=[(ab, ab + 60)], dauer=ab + 500, **K)
        fall(f"Absturz in der Spitze ({ab} s), danach ist der Vorrat voll: löst", lambda w: w.b()[-1] == A1 and w.frei(), bedarf=3200, absturz=[(ab, ab + 60)], soc=stufig((0, 15), (ab + 5, 90)), dauer=ab + 700, **K)
    fall("Absturz nach dem Lösen, danach sperrt jemand von Hand: bleibt stehen", lambda w: w.b() == [A1] and w.echt == BLOCK and w.besitzer == "hand", soc=24, absturz=[(400, 460)], ereignisse=[(430, von_aussen(BLOCK))], dauer=1200, **RUHE)
    fall("Gesichert wird nur am Beginn und am Ende", lambda w: len(w.gesichert_um) == 2 and w.frei(), bedarf=stufig((0, 500), (100, 3200), (400, 500)), soc=stufig((0, 15), (900, 24)), dauer=1400)
    fall("Gesichert wird vor dem ersten Befehl", lambda w: w.gesichert_um == [AB] and w.befehle[0][0] == AB)
    fall("Nur beobachten: nichts gesichert", lambda w: not w.gesichert_um, stufe="Nur beobachten", dauer=700)
    fall("Sperre ohne Merker nach einem Neustart: einmal gesagt, nichts geschrieben", lambda w: nichts(w) and len(w.notiz) == 1 and BLOCK in w.notiz[0][2] and w.echt == BLOCK, wr=BLOCK, neustart=[(60, 120)], dauer=900)
    fall("Sperre ohne Merker, Stufe wird „Aktiv“: gesagt", lambda w: nichts(w) and len(w.notiz) == 1 and LIMIT in w.notiz[0][2], wr=LIMIT, stufe="Aus", ereignisse=[(30, st(STUFE, "Aktiv"))], dauer=300)
    for name, kw in (("Laden & Halten hält", dict(st={HOLD: "on", HMARK: "on"}, wr=BLOCK)), ("Kalibrierhilfe läuft", dict(st={KALIB: "on"}, wr=LIMIT, kalib_will=True)), ("Laden aus Netz", dict(modus="Laden aus Netz", wr=LADEN))):
        fall(f"Neustart, {name}: keine Meldung", lambda w: nichts(w) and not w.notiz, neustart=[(60, 120)], dauer=400, **kw)

    # ==== 5. Rangfolge: ein anderer übernimmt (ohne Verspätung) ====
    # Lösen aus der Spitze und Laden & Halten fast zugleich: Es sperrt ohne Vorlauf, der Steuermodus zeigt noch die eigene Begrenzung
    for g_name, tun in (("Stufe „Aus“", st(STUFE, "Aus")), ("kd = 0", st(WERTE, AUS)), ("Handbetrieb", hand(9999)), ("Ladestand 24 %", lambda w: setattr(w, "soc", 24))):
        for d in (1, 3, 5, 8):
            name = f"Zugleich: {g_name} und Laden & Halten, Befehle brauchen {d} s: Entladesperre bleibt"
            if not L.dran(name):
                continue
            schlecht, welten = [], []
            for abstand in range(-3, 13):
                ab = 80 if g_name.startswith("Lade") else 70
                w = welt(dauer=400, verzug=d, nach=d, halt_warte=0, ereignisse=[(65, tun), (ab + abstand, halten_an)], **SPITZE)
                welten.append(w)
                bl = [i for i, x in enumerate(w.verlauf) if x[1:] == (BLOCK, "halten")]
                if w.regeln() or w.fehler or w.echt != BLOCK or not bl or any(x[1] == AUTO for x in w.verlauf[bl[0]:]):
                    schlecht.append((abstand, w.befehle, w.verlauf[-6:], w.regeln()[:1]))
            L.zeige(not schlecht, name, welten, str(schlecht[:1]) if schlecht else "")
    for lage, kw in (("Ruhe", RUHE), ("Spitze", SPITZE)):
        fall(f"{lage}: Laden & Halten über die Entladesperre: übernimmt, nichts geschrieben", lambda w: nichts(w) and w.echt == BLOCK and w.besitzer in ("halten", "wir") and w.an(HMARK) and w.ist(MERKER) == "" and len(w.log) == 1,
             ereignisse=[(70, halten_an)], dauer=400, **kw)
        fall(f"{lage}: … und endet: Laden & Halten löst selbst", lambda w: nichts(w) and w.frei(), ereignisse=[(70, halten_an), (400, halten_aus)], dauer=500, **kw)
        fall(f"{lage}: Laden & Halten nach 10 s wieder aus", lambda w: w.b(0, 120) == [] and (w.echt == AUTO or w.m().get("s") == "an"), ereignisse=[(70, halten_an), (80, halten_aus)], dauer=600, **kw)
        fall(f"{lage}: Laden & Halten über die Reserve: löst nach 5 min", lambda w: w.b()[-1] == A1 and 370 <= w.befehle[0][0] <= 440 and w.frei(), ereignisse=[(70, st(HOLD, "on"))], dauer=600, **kw)
        for m, s in (("Laden aus Netz", LADEN), ("Entladen", ENTLADEN)):
            fall(f"{lage}: „{m}“: nichts geschrieben, Merker leer", lambda w: nichts(w) and w.echt == s and w.ist(MERKER) == "" and len(w.log) == 1, ereignisse=[(70, modus(m))], dauer=400, **kw)
        fall(f"{lage}: Lade-Bremse: nichts geschrieben, Merker leer", lambda w: nichts(w) and w.echt == PV and w.ist(MERKER) == "", ereignisse=[(70, bremse())], dauer=400, **kw)
        fall(f"{lage}: Handbetrieb: löst sofort", lambda w: w.b()[-1] == A1 and w.befehle[0][0] == 70 and w.frei(), ereignisse=[(70, hand(3600))], dauer=400, **kw)
        fall(f"{lage}: Steuermodus von außen „auto“: Merker leer, 5 min Pause, dann neu", lambda w: w.echt != AUTO and w.befehle[0][0] - w.merker[0][0] >= 300 and w.merker[0][1] == "" and len(w.log) >= 2,
             ereignisse=[(70, von_aussen(AUTO))], dauer=700, **kw)
        for name, s in (("Laden sperren (Ladesperre)", "block_charging"), ("PV-Laden begrenzen (Lade-Grenze)", PV)):
            fall(f"{lage}: Steuermodus von außen auf {name}: gehört einem anderen", lambda w: nichts(w) and w.echt == s and w.ist(MERKER) == "", ereignisse=[(70, von_aussen(s))], **kw)
    fall("Kalibrierhilfe beginnt unter der Sperre nicht", lambda w: nichts(w) and w.ruhe() and not w.an(KALIB), kalib_will=True, dauer=400, **RUHE)
    fall("Kalibrierhilfe läuft schon: wartet, bis sie fertig ist", lambda w: w.b() == [B1] and w.befehle[0][0] > 360, wr=LIMIT, st={KALIB: "on"}, kalib_will=True, ereignisse=[(300, kalib(False))], dauer=700)
    fall("Entladesperre von Hand, bevor sie beginnt: bleibt stehen", lambda w: nichts(w) and w.echt == BLOCK, wr=BLOCK, ereignisse=[(100, st(STUFE, "Aus"))], dauer=400)

    fall("Lade-Bremse greift ein, ihr Befehl braucht 25 s: kein eigenes „auto“ dazwischen", lambda w: nichts(w) and w.echt == PV and w.an(BREMSE) and w.ist(MERKER) == "", verzug=10, nach=25, ereignisse=[(50, bremse())], dauer=400, **RUHE)
    fall("Kalibrierhilfe meldet sich mitten im Lösen: kein „auto“ mehr", lambda w: w.b() == [Z(12800)] and w.frei(), ereignisse=[(70, st(STUFE, "Aus")), (71, st(KALIB, "on"))], dauer=500, **SPITZE)
    for l in ("1e16", "1e20", "9999999999999999", "-5"):
        fall(f"Obergrenze {l}: beginnt trotzdem", lambda w: w.b()[:1] == [B1], werte=AN.replace('"l":2000', f'"l":{l}'))
        fall(f"Obergrenze {l}: Stufe „Aus“ löst", lambda w: w.b()[-1] == A1 and w.frei(), werte=AN.replace('"l":2000', f'"l":{l}'), ereignisse=[(100, st(STUFE, "Aus"))], dauer=400, **RUHE)

    # ==== 6. Schreiben scheitert ====
    def verloren(bis, ab=0):  # Befehle in dieser Zeit kommen nie an
        return lambda nr, was, v: None if ab <= SW.WELT.t < bis else 1


    fall("Lösen: erster Versuch geht verloren, dann beginnt Laden & Halten: kein zweites „auto“", lambda w: w.b() == [A1] and w.echt == BLOCK and w.an(HMARK) and w.ist(MERKER) == "", soc=24, verzug=verloren(24),
         ereignisse=[(25, halten_an)], dauer=400, **RUHE)
    fall("Lösen: erster Versuch geht verloren, dann „Laden aus Netz“: kein zweites „auto“", lambda w: w.b() == [A1] and w.echt == LADEN and w.ist(MERKER) == "", soc=24, verzug=verloren(24),
         ereignisse=[(25, st(MODUS, "Laden aus Netz")), (45, modus("Laden aus Netz"))], dauer=400, **RUHE)

    fall("Sperren scheitert: 3 Versuche je Takt, eine Meldung", lambda w: w.echt == AUTO and len(w.notiz) == 1 and len(w.b(0, 80)) == 3 and w.m().get("m") == "r" and len(w.log) == 1, verzug=None, dauer=1500)
    fall("Sperren scheitert: nach 30 min die nächste Meldung", lambda w: len(w.notiz) == 2 and w.notiz[1][0] - w.notiz[0][0] >= 1800, verzug=None, dauer=2400)
    fall("Sperren scheitert 5 min, dann klappt es", lambda w: w.ruhe() and len(w.notiz) == 1 and art(w.log[-1][1]) == "did", verzug=verloren(300), dauer=600)
    fall("Sperren scheitert, danach Stufe „Aus“: Merker leer", lambda w: w.frei() and len(w.log) == 2, verzug=None, ereignisse=[(200, st(STUFE, "Aus"))], dauer=600)
    fall("Begrenzen scheitert: bleibt gesperrt, gemeldet", lambda w: w.echt == BLOCK and w.m()["s"] == "an" and len(w.notiz) == 1 and set(w.b()) == {L1}, bedarf=3200, verzug=None, dauer=500, **K)
    fall("Zahl lässt sich nicht setzen: zurück auf Sperren und melden", lambda w: w.b(0, 140) == [L1, Z(1500), Z(1500), Z(1500), B1] and w.echt == BLOCK and len(w.notiz) == 1, bedarf=3200,
         verzug=lambda nr, was, v: None if was == "zahl" else 1, dauer=140, **K)
    fall("Zahl lässt sich nicht setzen: 30 min lang keine neue Spitze, dann wieder", lambda w: w.b(140, 1860) == [] and w.b(1860)[:1] == [L1] and len(w.notiz) == 2, bedarf=3200,
         verzug=lambda nr, was, v: None if was == "zahl" else 1, dauer=2150, **K)
    fall("Zahl lässt sich nicht setzen: höchstens alle 30 min eine Meldung", lambda w: len(w.notiz) == 1 and w.m().get("s") == "an", bedarf=3200, verzug=lambda nr, was, v: None if was == "zahl" else 1, dauer=1500, **K)
    fall("Zahl wird nicht verfügbar: zurück auf Sperren", lambda w: w.b(0, 200)[-1] == B1 and len(w.notiz) == 1, bedarf=3200, zahl_da=False, dauer=300, **K)
    fall("Lösen scheitert: Merker bleibt, eine Meldung, später gelöst", lambda w: w.frei() and len(w.notiz) == 1 and len(w.b(0, 80)) == 3, soc=24, verzug=verloren(400), dauer=700, **RUHE)
    for name, tun in (("Netzstatus", st(STATUS, "off_grid")), ("Handbetrieb", hand(9999)), ("Monat zu Ende", st(WERTE, AN.replace("[1,2,3,10,11,12]", "[1]")))):
        fall(f"Lösen scheitert 90 s lang ({name}): danach jede Minute ein Versuch", lambda w: w.echt == AUTO and w.befehle[-1][0] <= 205, verzug=lambda nr, was, v: None if SW.WELT.t < 190 else 1, ereignisse=[(100, tun)], dauer=280, **RUHE)
    fall("Dienst meldet einen Fehler: der Lauf geht weiter", lambda w: w.ruhe(), verzug=lambda nr, was, v: "fehler" if nr < 2 else 1)
    for fehlt_opt in (BLOCK, LIMIT):
        fall(f"Option {fehlt_opt} fehlt: beginnt nicht, einmal gemeldet", lambda w: nichts(w) and len(w.notiz) == 1 and fehlt_opt in w.notiz[0][2], optionen=[o for o in OPT if o != fehlt_opt], stufe="Aus",
             ereignisse=[(30, st(STUFE, "Aktiv"))], dauer=700)
    fall("Merker-Helfer fehlt: beginnt nicht, einmal gemeldet", lambda w: nichts(w) and len(w.notiz) == 1 and MERKER in w.notiz[0][2], fehlt=[MERKER], stufe="Aus", ereignisse=[(30, st(STUFE, "Aktiv"))], dauer=700)
    fall("Merker-Helfer leer angelegt (unknown): beginnt", lambda w: w.b() == [B1], merker="unknown", besitzer="fremd")
    fall("Rückfall des Wechselrichters in der Ruhe: gemeldet, nach 5 min neu", lambda w: w.b() == [B1] and w.befehle[0][0] >= 370 and "auto" in w.log[0][1], ereignisse=[(70, von_aussen(AUTO, "wechselrichter"))], dauer=700, **RUHE)

    # ==== 7. Stufe Aus, Stromausfall, Nur beobachten ====
    for lage, kw in (("Ruhe", RUHE), ("Spitze", SPITZE)):
        for name, e, v in (("Stufe „Aus“", STUFE, "Aus"), ("Stufe „Nur beobachten“", STUFE, "Nur beobachten"), ("Backup-Modus", BACKUP, "on"), ("Netzstatus", STATUS, "off_grid_operating")):
            fall(f"{lage}: {name}: löst sofort", lambda w: w.b() == ([A1] if lage == "Ruhe" else [Z(12800), A1]) and w.befehle[0][0] == 70 and w.echt == AUTO and '"an"' not in w.ist(MERKER), ereignisse=[(70, st(e, v))], **kw)
    fall("Stufe „Aus“ während der 40 s Warten: sofort gelöst, keine Spitze", lambda w: w.b() == [A1] and w.befehle[0][0] == 35, bedarf=3200, ereignisse=[(35, st(STUFE, "Aus"))], **K)
    fall("Laden & Halten während der 40 s Warten: nichts geschrieben", lambda w: nichts(w), bedarf=3200, ereignisse=[(35, halten_an)], **K)
    SIEHT = dict(stufe="Nur beobachten")
    fall("Nur beobachten: schreibt nur Merker und Logbuch", lambda w: nichts(w) and w.m()["s"] == "beob" and w.m()["m"] == "r" and [art(m) for _, m in w.log] == ["would"], dauer=900, **SIEHT)
    fall("Nur beobachten: Spitze mit Zahl, dann vorbei", lambda w: nichts(w) and [art(m) for _, m in w.log] == ["would"] * 3 and "1,5 kW" in w.log[1][1].replace("1.5", "1,5") and w.m()["m"] == "r",
         bedarf=stufig((0, 500), (70, 3200), (400, 500)), dauer=700, **SIEHT)
    fall("Nur beobachten: Ende still", lambda w: nichts(w) and w.ist(MERKER) == "" and len(w.log) == 1, soc=stufig((0, 15), (200, 23)), dauer=700, **SIEHT)
    fall("Nur beobachten → „Aktiv“: beginnt gleich", lambda w: w.b() == [B1] and w.befehle[0][0] == 200, ereignisse=[(190, st(STUFE, "Aktiv"))], dauer=300, **SIEHT)
    fall("Nur beobachten: Stromausfall, Laden aus Netz: Merker leer, nichts geschrieben", lambda w: nichts(w) and w.ist(MERKER) == "", ereignisse=[(100, modus("Laden aus Netz")), (110, st(BACKUP, "on"))], dauer=400, **SIEHT)
    fall("Nur beobachten: Sensoren 40 s weg: bleibt", lambda w: nichts(w) and len(w.log) == 1 and w.m()["s"] == "beob", ausfall=[(100, 140, (SOC, NETZ, POWER))], dauer=400, **SIEHT)
    fall("Nur beobachten: fremde Entladesperre bleibt", lambda w: nichts(w) and w.echt == BLOCK, wr=BLOCK, dauer=400, **SIEHT)

    # ==== Pflichtfälle: Der eigene Befehl kommt erst an, wenn schon ein anderer übernommen hat ====
    # Pflichtfall: „Laden aus Netz“ beginnt, das eigene „discharge_limit“ kommt danach an – der Akku lüde sonst nicht
    fall("Pflichtfall: eigenes „discharge_limit“ kommt nach „Laden aus Netz“ an: „auto“, danach lädt er", lambda w: (LIMIT, "wir") in [x[1:] for x in w.verlauf] and A1 in w.b() and w.echt == LADEN and w.ist(MERKER) == "",
         verzug=lambda nr, was, v: 15 if v == LIMIT else 1, ereignisse=[(62, modus("Laden aus Netz"))], bedarf=3200, dauer=700, **K)
    fall("Eigenes „discharge_limit“ kommt nach „Laden aus Netz“ mit Laden & Halten an: lädt nach wenigen Minuten", lambda w: w.echt == LADEN and w.ist(MERKER) == "", verzug=lambda nr, was, v: 20 if v == LIMIT else 1,
         ereignisse=[(62, lambda w: (w.setze(HOLD, "on"), w.setze(HMARK, "on"), modus("Laden aus Netz")(w)))], bedarf=3200, dauer=620, **K)
    fall("Eigene Sperre kommt nach „Laden aus Netz“ an, Handbetrieb: wird selbst gelöst", lambda w: A1 in w.b() and w.echt != BLOCK and w.ist(MERKER) == "", verzug=lambda nr, was, v: 15 if v == BLOCK else 1,
         ereignisse=[(22, lambda w: (hand(9999)(w), modus("Laden aus Netz")(w)))], dauer=700)
    fall("Eigenes „auto“ kommt spät an: danach ist alles frei", lambda w: w.frei(), verzug=18, soc=24, dauer=500, **SPITZE)
    fall("Alle Befehle 20 s zu spät: Spitze wird gekappt und endet", lambda w: w.ruhe() and Z(1500) in w.b(), bedarf=stufig((0, 500), (100, 3200), (500, 500)), verzug=20, dauer=1000, **K)


def dazu():
    """Zusätzlich zu 1.x: Lücken aus der Fehlerprobe."""
    fall("Obergrenze 600 W gilt", lambda w: w.spitze(500), werte=AN.replace('"l":2000', '"l":600'), bedarf=900, **K)
    fall("Obergrenze 300 W gilt als 500 W", lambda w: w.spitze(500), werte=AN.replace('"l":2000', '"l":300'), bedarf=900, **K)
    fall("Wartezeit vor der Spitze durch den Handbetrieb-Helfer beendet (Zeit liegt zurück): wartet neu", lambda w: w.befehle[0][0] == 120 and w.spitze(1500), bedarf=3200,
         ereignisse=[(30, hand(-100))], **K)
    # Der Akku-Modus ist umgestellt, der Befehl der Akku-Steuerung aber (noch) nicht da
    fall("Laden aus Netz beginnt, gleich danach Stromausfall: löst sofort", lambda w: w.b() == [A1] and w.befehle[0][0] == 75, ereignisse=[(70, st(MODUS, "Laden aus Netz")), (75, st(BACKUP, "on"))], **RUHE)
    fall("Eigenes „discharge_limit“ kommt 60 s zu spät, inzwischen „Laden aus Netz“: noch 60 s Vorrang, dann gelöst",
         lambda w: w.b()[-1] == A1 and w.befehle[-1][0] >= 180 and w.echt == LADEN, bedarf=3200, verzug=lambda nr, was, v: 60 if v == LIMIT else 1,
         ereignisse=[(62, st(MODUS, "Laden aus Netz"))], dauer=400, **K)
    fall("Lösen bei „Laden aus Netz“ geht verloren, dann der Sperr-Merker von Laden & Halten: kein zweites „auto“", lambda w: w.b(0, 130) == [A1], verzug=None,
         ereignisse=[(10, st(MODUS, "Laden aus Netz")), (85, st(HMARK, "on"))], dauer=130, **RUHE)
    fall("Spitze: Sperr-Merker von Laden & Halten steht seit 700 s, ohne dass es sperrt: löst", lambda w: w.b() == [Z(12800), A1] and w.echt == AUTO and not w.raten,
         st={HMARK: "on"}, seit={HMARK: 700}, dauer=60, **SPITZE)
    fall("Beobachtet, dann „Aktiv“ bei 21 %: Merker leer, beginnt nicht", lambda w: nichts(w) and w.ist(MERKER) == "" and len(w.log) == 1, soc=stufig((0, 19), (100, 21)),
         ereignisse=[(190, st(STUFE, "Aktiv"))], dauer=400, stufe="Nur beobachten")
    fall("Beobachtet eine Spitze, dann „Aktiv“: sperrt zuerst, ohne „Spitze vorbei“", lambda w: w.b()[0] == B1 and [x for x in w.log if "begrenzt das Entladen: gesperrt (Vorrat 20 %) ·" in x[1]
         or "limits discharging: blocked (20 % kept for peaks) ·" in x[1]] and w.m().get("s") == "an", bedarf=3200, ereignisse=[(250, st(STUFE, "Aktiv"))], dauer=330, stufe="Nur beobachten")
    fall("Sperren nach der Spitze geht verloren, dann Stufe „Aus“: löst sofort", lambda w: w.b() == [B1, Z(12800), A1] and w.befehle[1][0] == 203 and w.echt == AUTO,
         **{**SPITZE, "bedarf": stufig((0, 3200), (70, 800))}, verzug=lambda nr, was, v: None if v == BLOCK else 1, ereignisse=[(203, st(STUFE, "Aus"))], dauer=300)
    for name, tun in (("kd = 0", st(WERTE, AUS)), ("Laden aus Netz", st(MODUS, "Laden aus Netz")), ("Netzstatus", st(STATUS, "off_grid")), ("Backup-Modus", st(BACKUP, "on"))):
        fall(f"Sperren: erster Versuch geht verloren, dann {name}: kein zweiter", lambda w: w.b() == [B1] and w.echt == AUTO, verzug=None, ereignisse=[(25, tun)], dauer=140)


# ==== Der eigene Befehl kommt erst an, wenn schon ein anderer übernommen hat ====
def dezember_ende(w):  # Monat zu Ende: ab jetzt ist der Januar nicht ausgewählt
    w.setze(WERTE, AN.replace("[1,2,3,10,11,12]", "[1]"))


def halten_sofort(w):  # so sperrt Laden & Halten beim einfachen Start
    w.halt_warte = 0
    halten_an(w)


UEBER = {"Laden & Halten (sperrt sofort)": (halten_sofort, lambda w: w.echt == BLOCK and w.an(HMARK) and w.ist(MERKER) == "", halten_aus),
         "Laden & Halten (Entladesperre)": (halten_an, lambda w: w.echt == BLOCK and w.an(HMARK) and w.ist(MERKER) == "", halten_aus),
         "Laden & Halten (Reserve)": (st(HOLD, "on"), lambda w: w.frei(), st(HOLD, "off")),
         "Laden aus Netz": (modus("Laden aus Netz"), lambda w: w.echt == LADEN and w.ist(MERKER) == "", modus("Automatik")),
         "Entladen": (modus("Entladen"), lambda w: w.echt == ENTLADEN and w.ist(MERKER) == "", modus("Automatik")),
         "Laden aus Netz im Handbetrieb": (lambda w: (hand(9999)(w), modus("Laden aus Netz")(w)), lambda w: w.echt in (LADEN, AUTO) and w.ist(MERKER) == "", lambda w: (hand(0)(w), modus("Automatik")(w))),
         "Lade-Bremse": (bremse(), lambda w: w.echt == PV or w.m().get("s") == "an", bremse_aus),
         "Lade-Bremse, bremst gleich wieder": (bremse(True), lambda w: w.echt == PV and w.ist(MERKER) == "", bremse_aus),
         "Kalibrierhilfe": (kalib(True), lambda w: w.an(KALIB) and w.echt == LIMIT and w.besitzer == "kalib" or w.m().get("s") == "an", kalib(False)),
         "Stufe „Aus“": (st(STUFE, "Aus"), lambda w: w.frei(), None), "Stufe „Nur beobachten“": (st(STUFE, "Nur beobachten"), lambda w: w.echt == AUTO and '"an"' not in w.ist(MERKER), None),
         "kd = 0": (st(WERTE, AUS), lambda w: w.frei(), None), "Monat zu Ende": (dezember_ende, lambda w: w.frei(), None),
         "Stromausfall (Backup-Modus)": (st(BACKUP, "on"), lambda w: w.frei(), None), "Stromausfall (Netzstatus)": (st(STATUS, "off_grid"), lambda w: w.frei(), None),
         "Handbetrieb": (hand(9999), lambda w: w.frei(), None)}
# (Lage, wann geht der Befehl hinaus, welcher) – die Spitze beginnt nach 40 s Warten, die Ruhe nach der Spitze zwei Minuten nach ihrem Ende
WEGE = {"Sperren am Beginn": (dict(), 20), "Begrenzen am Beginn der Spitze": (dict(bedarf=3200, **K), 60), "Zahl in der Spitze": (dict(SPITZE, bedarf=stufig((0, 3200), (10, 4600))), 20),
        "Sperren nach der Spitze": (dict(SPITZE, bedarf=stufig((0, 3200), (15, 500))), 140)}


def zu_spaet():
    for u_name, (tun, danach, ende) in UEBER.items():
        for w_name, (kw, ab) in WEGE.items():
            for spaet in (4, 12, 20):
                for nach in sorted({1, spaet - 2}):
                    t_ab, kalibriert = ab, u_name == "Kalibrierhilfe"
                    if kalibriert:  # Sie beginnt nur zur vollen Minute und nur aus „auto“: Zwei Versuche gehen verloren, der dritte (Sekunde 50) kommt danach an
                        if w_name != "Sperren am Beginn" or nach > 1 or spaet < 12:
                            continue
                        t_ab = 50
                    # alle Befehle bis zur Übernahme kommen um „spaet“ Sekunden zu spät, die danach schnell (sie überholen also)
                    name = f"Zu spät: {w_name}, {spaet} s, {u_name} nach {nach} s"
                    if not L.dran(name):
                        continue
                    w = Welt(L.aus, verzug=lambda nr, was, v, g=t_ab + nach, s=spaet, k=kalibriert: None if k and nr < 2 else s if SW.WELT.t <= g else 1, ereignisse=[(t_ab + nach, tun)], **kw)
                    for _ in range(t_ab + 780):
                        w.schritt()
                    traf, zwischen = any(t <= t_ab + nach for t, _, _ in w.befehle), bool(danach(w))
                    # ab wann hat der andere umgestellt? (Lade-Bremse und Kalibrierhilfe erst zu ihrem Takt)
                    ab_wann = {"Lade": -(-(t_ab + nach) // 30) * 30, "Kali": 60}.get(u_name[:4] if "Bremse" in u_name or kalibriert else "", t_ab + nach)
                    L.spaeter[u_name] = L.spaeter.get(u_name, 0) + any(t > ab_wann and v != AUTO and t <= t_ab + nach + spaet for t, _, v in w.ankunft)
                    (ende or (lambda w: None))(w)
                    w.setze(STUFE, "Aus")
                    for _ in range(700):
                        w.schritt()
                    schlecht = w.regeln()
                    L.zeige(traf and zwischen and w.frei() and not schlecht and not w.fehler, name, [w],
                            str(schlecht[:2]) if schlecht else "Befehl nicht getroffen" if not traf else "" if zwischen else "Lage nach der Übernahme stimmt nicht")


# ==== Zufall ====
def fremde_sperre(w):  # jemand sperrt von Hand, während diese Automation nichts eingestellt hat: Das bleibt stehen
    if w.echt == AUTO and w.ist(MERKER) == "" and not w.offen:
        w.stelle(BLOCK, "hand")


def zufall(nr):
    z = random.Random(nr)
    n = 2100  # 35 Minuten, davon die letzten 13 zum Ausklingen
    ruhig = n - 780
    stufen = [z.choice([-1500, 300, 600, 900, 1900, 2100, 2600, 3300, 4700, 7200]) for _ in range(40)]
    raster = z.choice([35, 90, 240])
    stand = [z.choice([12, 15, 18, 19.5, 19.9, 21, 22.9, 23, 26]) for _ in range(12)] if z.random() < 0.5 else [z.choice([12, 16, 19])] * 12
    aktiv = z.random() < 0.85
    spaet, weg = z.choice([1, 8, 20]), z.choice([0, 0, 0.1, 0.4])
    lage = z.choice([{}, {}, RUHE, dict(SPITZE)]) if aktiv else {}
    lage = {k: v for k, v in lage.items() if k != "bedarf"}
    zurueck = {STUFE: ["Aktiv", "Aktiv", "Nur beobachten", "Aus"], WERTE: [AN, AN, AUS, "", AN[:-3], AN.replace('"l":2000', '"l":900'), AN.replace('"s":20', '"s":35')]}
    tun = [lambda w: w.setze(STUFE, z.choice(zurueck[STUFE])), lambda w: w.setze(WERTE, z.choice(zurueck[WERTE])),
           modus("Laden aus Netz"), modus("Entladen"), modus("Automatik"), modus("Automatik"), halten_an, halten_aus, halten_aus, st(HOLD, "on"), bremse(), bremse(True), bremse_aus, bremse_aus,
           kalib(True), kalib(False), st(BACKUP, "on"), st(BACKUP, "off"), st(STATUS, "off_grid"), st(STATUS, "on_grid"), hand(200), hand(0),
           wr_weg(True), wr_weg(False), wr_weg(False), von_aussen(AUTO), fremde_sperre, st(NETZZIEL, '{"w":-500}'), st(NETZZIEL, "")]
    ereignisse = [(z.randrange(5, ruhig), z.choice(tun)) for _ in range(z.randrange(1, 9))]
    ausfall = [(a, a + z.choice([20, 40, 300, 700]), z.choice([ALLE, (SOC,), (NETZ,), (POWER,), (SOC, NETZ, POWER)])) for a in (z.randrange(5, ruhig) for _ in range(z.randrange(0, 3)))]
    kw = dict(bedarf=lambda t: stufen[t // raster % 40], soc=lambda t: stand[t // 180], stufe="Aktiv" if aktiv else z.choice(["Nur beobachten", "Aus"]), ereignisse=ereignisse, ausfall=ausfall,
              verzug=lambda nr, was, v: None if SW.WELT.t < ruhig and z.random() < weg else z.randrange(1, spaet + 1), kw=z.random() < 0.2, zahl_max=z.choice([12800, 12800, 10240, 3300]),
              monate=z.choice(["", "", "2612:2.7:011815"]), **{z.choice(["neustart", "absturz"]): z.choice([[], [], [], [(a := z.randrange(100, ruhig - 100), a + z.choice([5, 60]))]])}, halt_warte=z.choice([0, 20]),
              t0=T0 + timedelta(seconds=z.randrange(300)), kalib_will=z.random() < 0.15, **lage)
    if "merker" in lage:
        kw["merker"] = lage["merker"]
    w = Welt(L.aus, **kw)
    for _ in range(ruhig):
        w.schritt()
    # Ausklingen: Der Wechselrichter ist wieder da, alle Befehle kommen an. Ein Teil endet mit „Aus“, ein Teil mit einer Übernahme.
    schluss = z.choice(["aus", "kd", "halten", "laden", "strom", "beob"])
    w.wr_weg = False
    w.zeige_wr()
    w.ausfall = []
    if schluss in ("aus", "kd", "beob"):
        w.setze(*{"aus": (STUFE, "Aus"), "kd": (WERTE, AUS), "beob": (STUFE, "Nur beobachten")}[schluss])
    elif schluss == "strom":
        w.setze(BACKUP, "on")
    if schluss != "strom":
        w.setze(BACKUP, "off"), w.setze(STATUS, "on_grid")
    w.bremse_will = w.kalib_will = False
    hand(0)(w)
    if schluss == "halten":
        if w.ist(MODUS) != "Automatik":
            modus("Automatik")(w)
        if not w.an(HMARK):
            halten_an(w)
        w.setze(HOLD, "on")
    else:
        halten_aus(w)
        if w.ist(MODUS) != ("Laden aus Netz" if schluss == "laden" else "Automatik"):
            modus("Laden aus Netz" if schluss == "laden" else "Automatik")(w)
    for _ in range(n - ruhig):
        w.schritt()
    w.stufen = (1, 2)
    gut = {"halten": w.echt == BLOCK and w.an(HMARK), "laden": w.echt == LADEN}.get(schluss, w.echt == AUTO or w.besitzer == "hand" or w.besitzer in w.verloren)  # B-251: Die anderen können ihren Merker beim Absturz verlieren, ihre Einstellung bleibt dann stehen
    if w.absturz and w.besitzer not in ("wir", "") and not any(t >= w.absturz[0][1] for t, _, _ in w.befehle):
        gut = True  # nach dem Absturz haben nur noch die anderen etwas gestellt
    gut = gut and '"an"' not in w.ist(MERKER)
    if not aktiv and not any(m.startswith('{"s":"an"') for _, m in w.merker):
        gut = gut and not w.befehle
    return w, gut, schluss


def zufall_alle():
    ab, zahl = L.zufall
    for nr in range(ab, ab + zahl):
        name = f"Zufall {nr}"
        if not L.dran(name):
            continue
        w, gut, schluss = zufall(nr)
        schlecht = w.regeln()
        L.zeige(gut and not schlecht and not w.fehler, name, [w], f"Ende: {schluss} {(schlecht or w.fehler)[:2] or ''}")
        b, tat = w.b(), L.tat
        tat["sperren"] += B1 in b
        tat["begrenzen"] += L1 in b
        tat["loesen"] += A1 in b
        tat["uebernahme"] += any(x[2] not in ("wir", "") for x in w.verlauf)
        tat["spaet"] += any(a[2] not in ("wir", "") and b_[2] == "wir" and b_[1] != AUTO for a, b_ in zip(w.verlauf, w.verlauf[1:]))


# ---------------------------------------------------------------------------------------------------------------------
# Ablauf


def fabrik(_welt, sprache):
    """Der Ablauf wie im Prüfstand (für tests/test_sprache_treiber.py)."""
    return Kern(sprache).kern


def _ausfuehrer(art_, sprache, pfad):
    return Blueprint(pfad) if art_ == "blueprint" else Kern(sprache)


def _teil(x):
    global L
    art_, sprache, pfad, k, n, suche, kurz, zufall_ = x
    L = Lauf(_ausfuehrer(art_, sprache, pfad), (k, n), suche, kurz, zufall_)
    if zufall_ is None:
        ablaeufe()
        dazu()
        if sprache == "de" and not kurz:
            zu_spaet()
    if sprache == "de":
        zufall_alle()
    return L.erg, L.spaeter, L.tat


def durchlauf(art_, sprache, pfad=None, suche="", kurz=False, zufall_=None):
    """Alle Abläufe auf mehrere Prozesse verteilt → {Name: (bestanden, Bemerkung, Spuren)}."""
    aus, spaeter, tat = {}, {}, {}
    n = int(os.environ.get("S1_PROZESSE") or (1 if kurz else min(8, os.cpu_count() or 1)))
    auftraege = [(art_, sprache, pfad, k, TEILE if n > 1 else 1, suche, kurz, zufall_) for k in range(TEILE if n > 1 else 1)]
    teile = map(_teil, auftraege) if n == 1 else ProcessPoolExecutor(n).map(_teil, auftraege)
    for erg, sp, t in teile:
        for name, ok, mehr, spuren in erg:
            assert name not in aus, f"Name doppelt: {name}"
            aus[name] = (ok, mehr, json.loads(json.dumps(spuren)))
        for d, x in ((spaeter, sp), (tat, t)):
            for k, v in x.items():
                d[k] = d.get(k, 0) + v
    if not suche and not kurz and sprache == "de" and zufall_ is None:
        aus["Zu spät: bei jeder Übernahme kam ein eigener Befehl wirklich erst danach an"] = (set(spaeter) == set(UEBER) and all(spaeter.values()), str(spaeter), [])
        aus["Zufall: genug Abläufe mit Wirkung"] = (tat["sperren"] > 150 and tat["begrenzen"] > 80 and tat["loesen"] > 100 and tat["uebernahme"] > 80
                                                    and tat["spaet"] > 5, str(tat), [])
    return aus


def golden(de, en):
    g, schlecht = {}, 0
    for sprache, pfad in (("de", de), ("en", en)):
        erg = durchlauf("blueprint", sprache, pfad)
        for name, (ok, mehr, _s) in erg.items():
            if not ok:
                schlecht += 1
                print(f"FEHLER {name} [{sprache}]: {mehr}", flush=True)
        print(f"{sprache}: {len(erg)} Abläufe", flush=True)
        g[sprache] = {n: s for n, (_ok, _m, s) in sorted(erg.items())}
    zeilen = [f"{json.dumps(sprache)}: {{\n" + ",\n".join(f"{json.dumps(n, ensure_ascii=False)}: {json.dumps(s, ensure_ascii=False, separators=(',', ':'))}"
                                                          for n, s in g[sprache].items()) + "\n}" for sprache in g]
    GOLDEN.write_text("{\n" + ",\n".join(zeilen) + "\n}\n", encoding="utf-8")
    print(f"eingefroren, Erwartungen mit dem Blueprint verfehlt: {schlecht}")
    return schlecht == 0


def unterschied(ist, soll):
    if len(ist) != len(soll):
        return f"{len(ist)} statt {len(soll)} Welten"
    for i, (a, b) in enumerate(zip(ist, soll)):
        for k in b:
            if a.get(k) != b[k]:
                x, y = a.get(k), b[k]
                j = next((j for j in range(max(len(x), len(y))) if j >= len(x) or j >= len(y) or x[j] != y[j]), 0)
                return f"{k}[{j}] (Welt {i}):\n     Kern      {x[j:j + 3]}\n     Blueprint {y[j:j + 3]}"
    return ""


def pruefen(laut=False, suche=""):
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    kurz = bool(os.environ.get("FP_KURZ"))
    gut = gesamt = 0
    for sprache in ("de", "en"):
        erg = durchlauf("kern", sprache, suche=suche, kurz=kurz)
        if not suche and not kurz and set(erg) != set(g[sprache]):
            print(f"VERALTET [{sprache}]: andere Abläufe als in der Vorlage – Golden neu erzeugen: {sorted(set(erg) ^ set(g[sprache]))[:4]}")
            gesamt += 1
        for name, (ok, mehr, spuren) in erg.items():
            gesamt += 1
            u = unterschied(spuren, g[sprache].get(name, []))
            if ok and not u:
                gut += 1
                if laut:
                    print(f"ok  {name} [{sprache}]")
                continue
            print(f"FEHLER {name} [{sprache}]" + ("" if ok else f" – {mehr}") + (f"\n   erster Unterschied bei {u}" if u else ""))
            if kurz:
                return False
    for name, ok, mehr in nur_20():
        if suche and suche.lower() not in name.lower():
            continue
        gesamt += 1
        gut += ok
        if not ok or laut:
            print(f"{'ok ' if ok else 'FEHLER'} {name}" + ("" if ok else f" – {mehr}"))
    print(f"\n{gut}/{gesamt} Abläufe gleich wie im Blueprint und nach den Regeln")
    return gut == gesamt


# ---- Schalter und Vorrat aus dem Dialog (nur in 2.0) ----


def nur_20():
    """``ein`` und ``vorrat`` ersetzen „kd“ und „s“ im Helfer: dieselben Spuren wie der Blueprint mit kd = 1, auch wenn der Helfer sie nicht hat."""
    global L
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))["de"]
    ohne = '{"l":2000,"la":0,"ka":0,"k":[[24,500],[15,1200],[10,1900]],"m":[1,2,3,10,11,12]}'
    egal = ohne[:-1] + ',"kd":0,"s":45}'
    L = Lauf(None)

    def lauf(dauer=300, einst=None, **kw):
        L.aus = Kern("de", **{"ein": True, "vorrat": 20, **(einst or {})})
        return welt(dauer, **kw)

    def gleich(name, vorlage, **kw):
        for was, werte in (("ohne kd und s", ohne), ("kd = 0, s = 45 im Helfer zählen nicht", egal)):
            w = lauf(werte=werte, **kw)
            u = unterschied(json.loads(json.dumps([w.spur()])), g[vorlage])
            yield f"2.0: {name}, {was}", not u and not w.fehler and not w.regeln(), u or str((w.fehler or w.regeln())[:1])

    yield from gleich("Beginn", "Beginn: 19 % → gesperrt, Merker vor dem Befehl", soc=19)
    yield from gleich("Beginn erst unter dem Vorrat", "Beginn: genau 20 % nicht", soc=20)
    yield from gleich("Vorrat 30 %", "Beginn: Vorrat 30 %", soc=29, einst={"vorrat": 30})
    yield from gleich("Vorrat 80 % gilt als 50 %", "Vorrat 80 % gilt als 50 %, 3 % als 10 %", soc=49, einst={"vorrat": 80})
    yield from gleich("Ruhe: nur alle 5 min ein Lauf", "Ruhe: nur alle 5 min ein Lauf", dauer=1200, **RUHE)
    yield from gleich("Spitze", "Spitze: 3200 W bei Grenze 2000 → 1500 W, erst nach 40 s", bedarf=3200, dauer=130, wr=BLOCK, merker=RUHE["merker"])
    yield from gleich("Ende", "Ende: 23 % löst im nächsten Takt", soc=stufig((0, 22), (100, 23)), **RUHE)

    def sagt(name, ok, w):
        return f"2.0: {name}", bool(ok) and not w.fehler and not w.regeln(), str(w.regeln()[:2]) + str(w.spur())[:600]

    w = lauf(einst={"ein": False}, werte=AN)
    yield sagt("Häkchen weg, kd = 1 im Helfer: beginnt nicht", not w.befehle and not w.log, w)
    w = lauf(einst={"ein": False}, werte=AN, neustart=[(10, 15)], **RUHE)
    yield sagt("Häkchen weg: löst beim nächsten Einhängen die eigene Sperre", w.b() == [A1] and w.frei() and w.befehle[0][0] == 15 and "ausgeschaltet" in w.log[0][1], w)
    w = lauf(einst={"ein": False}, werte=AN, neustart=[(10, 15)], **SPITZE)
    yield sagt("Häkchen weg: löst auch die Begrenzung", w.b() == [Z(12800), A1] and w.frei(), w)
    for leer in ("", "unknown", "{}"):
        w = lauf(werte=leer, soc=19, bedarf=3200)
        yield sagt(f"Helfer noch leer („{leer}“): Vorgaben der Karte gelten", w.b() == [B1, L1, Z(1500)] and not w.regeln(), w)
    w = lauf(werte=ohne.replace('"ka":0', '"ka":1'))
    yield sagt("„Spitzen kappen“ über den Web-Zugang an: beginnt nicht", not w.befehle and not w.log, w)
    w = lauf(werte=ohne, ereignisse=[(60, st(WERTE, ohne.replace('"ka":0', '"ka":1')))], **RUHE)
    yield sagt("„Spitzen kappen“ über den Web-Zugang eingeschaltet: löst", w.b() == [A1] and w.frei() and w.befehle[0][0] == 60, w)
    w = lauf(dauer=700, werte=ohne, fehlt=[MERKER], stufe="Aus", ereignisse=[(30, st(STUFE, "Aktiv"))])
    yield sagt("Merker-Helfer fehlt: beginnt nicht, die Meldung verweist auf den Dialog, nicht auf die Karte",
               not w.befehle and len(w.notiz) == 1 and MERKER in w.notiz[0][2] and "im Dialog" in w.notiz[0][2] and "Helfer anlegen" not in w.notiz[0][2], w)
    w = lauf(werte=ohne[:-3])
    yield sagt("Helfer abgeschnitten: beginnt nicht", not w.befehle, w)
    w = lauf(werte=ohne, dauer=1500, ereignisse=[(70, st(WERTE, "unavailable"))], **RUHE)
    yield sagt("Helfer bleibt weg: löst nach 15 bis 20 min", w.b() == [A1] and w.frei() and 970 <= w.befehle[0][0] <= 1270, w)


if __name__ == "__main__":
    was, rest = sys.argv[1], [x for x in sys.argv[2:] if not x.startswith("-")]
    if was == "golden":
        sys.exit(0 if golden(sys.argv[2], sys.argv[3]) else 1)
    if was == "zufall":
        erg_ = durchlauf("kern", "de", zufall_=(int(rest[0]), int(rest[1])))
        for name_, (ok_, mehr_, _s) in erg_.items():
            if not ok_:
                print(f"FEHLER {name_}: {mehr_}")
        print(f"{sum(x[0] for x in erg_.values())}/{len(erg_)} Zufallsabläufe ok")
        sys.exit(0 if all(x[0] for x in erg_.values()) else 1)
    sys.exit(0 if pruefen("-v" in sys.argv, rest[0] if rest else "") else 1)
