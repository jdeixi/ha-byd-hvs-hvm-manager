"""S-1 für die Akku-Steuerung: Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/steuerung_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint und schreibt dev/s1/golden/steuerung.json
  python3 dev/s1/steuerung_s1.py pruefen [-v]
      fährt dieselben Szenarien mit steuerung_kern.py und vergleicht jede Spur mit der eingefrorenen

Die Szenarien sind die aus ``dev/akku-steuerung/test_blueprint.py`` von 1.x (v1.44.2), dazu „neu“ markierte für Wege,
die dort fehlen (n13–n23: Leistung mit Kontrolle, ab Blueprint v1.44.6; r1–r16: Rückfall-Hinweis, ab v1.47.0;
h1–h8: Handbetrieb, ab v1.56.0; m1, m2: Akku-Modus fehlt, ab v1.73.0; w1–w19: erst Wechselrichter, dann Meldung, und
Verbindungsabbrüche in der Schlange, ab v1.73.2; ab v1.74.0 e1–e26: das Ende stellt einmal um, B-178, p1–p7: Zusatz-Aktionen und
Meldung nebeneinander, B-180, z1–z9: Ziel und Ende erst im Lauf gelesen, B-182, b1–b13: was als liegen geblieben gilt und was die
Warnung dann sagt, B-182/B-183, v1–v4: vor jedem Versuch neu lesen, B-184; ab v1.79.5 f1–f20: eine
Entladesperre, die niemand mehr kennt, B-261; ab v1.80.0 g1–g10: nach „Entladen“ stellt gleich jemand anderes, B-276). Zeitpunkte, die der alte Test aus einem Probelauf nahm
(wann ist das Ziel erreicht?), stehen nach dem Probelauf mit dem Blueprint fest in der Datei – beide Seiten bekommen also genau
dieselben Fehler-Fenster. Die Kennung „stand“ hält fest, mit welchen Blueprints und welcher Welt eingefroren wurde.
"""
from __future__ import annotations

from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import welt as W  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "steuerung.json"
M, ADMIN, GAST = W.E["modus"], W.ADMIN, W.GAST
HOLD, MERKER, BREMSE = W.E["halten"], W.E["merker"], W.E["bremse"]
HAELT = {HOLD: "on", MERKER: "on", BREMSE: "off"}


def at(m, s=0):
    return m * 60 + s


START = [(at(1), M, "Laden aus Netz", ADMIN)]
DAUER_ZIEL = [(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(0, 40), W.E["ziel"], "100", ADMIN)]


def lauf(ausfuehrer, sz, bis=None):
    """Ein Szenario fahren. ``bis(welt)`` beendet früher (für Probeläufe)."""
    p = dict(sz["welt"])
    w = W.Welt(ausfuehrer, **p)
    if sz.get("start", True):
        w.queue.append(ausfuehrer.ausloesen({"id": "start"}))
    for t in sz.get("queue", []):
        w.queue.append(ausfuehrer.ausloesen(dict(t)))
    for _ in range(sz["minuten"] * 60):
        w.step()
        if bis and bis(w):
            return w
    return w


def szenarien(probe):
    """``probe(sz, bis)`` fährt ein Szenario mit dem Blueprint (nur beim Einfrieren) und gibt die Welt zurück."""
    s = []

    def add(name, minuten, **kw):
        sz = {"name": name, "minuten": minuten, "welt": {k: v for k, v in kw.items() if k not in ("start", "queue", "ausfuehrer")}}
        for k in ("start", "queue", "ausfuehrer"):
            if k in kw:
                sz[k] = kw[k]
        s.append(sz)
        return sz

    add("1 normal", 60, user_events=START)
    tz = probe({"minuten": 60, "welt": {"user_events": START}},
               lambda w: w.st[M] == "Automatik" and w.now > W.T0 + timedelta(minutes=2)).zeit()
    add("2 Aussetzer 5 s beim Zurückstellen", 90, user_events=START, fail=[(tz - 1, tz + 5)])
    add("3 Ausfall 8 min beim Zurückstellen", 90, user_events=START, fail=[(tz - 1, tz + 480)])
    add("4 Wechselrichter 10 min nicht verfügbar", 90, user_events=START, unavail=[(tz - 1, tz + 600)])
    add("5 extern hängengeblieben", 40, soc=50, extern=[(at(17), W.E["steuermodus"], "charge_from_grid", None)])
    add("6 andere Modi unberührt", 60, soc=50, extern=[(at(3), W.E["steuermodus"], "block_charging", None),
                                                       (at(20), W.E["steuermodus"], "pv_charge_limit", None),
                                                       (at(35), W.E["steuermodus"], "discharge_limit", None)])
    add("7 Start lässt sich 6 min nicht setzen", 100, user_events=START, fail=[(at(1), at(7))])
    add("8 Sperre (Gast)", 20, user_events=[(at(1), M, "Laden aus Netz", GAST)])
    add("9 Höchstdauer", 50, user_events=DAUER_ZIEL + START)
    add("10 Ziel-Auslöser verpasst", 90, user_events=START, drop_template=[(at(2), at(90))])
    add("11 Neustart mit hängendem Modus", 10, soc=98, st={W.E["steuermodus"]: "charge_from_grid"}, changed={M: -8 * 3600})
    add("12 Prüfung kurz nach Wechsel", 10, user_events=[(at(4, 50), M, "Laden aus Netz", ADMIN)])
    add("13 Integration weg beim Ablauf der Höchstdauer", 50, user_events=DAUER_ZIEL + START, gone=[(at(30, 30), at(34, 30))])
    add("15 Laden & Halten: am Ziel direkt Entladen sperren", 60, user_events=START, halten=HAELT)
    add("16 Laden & Halten über Notstromreserve (Merker aus)", 60, user_events=START, halten={HOLD: "on", MERKER: "off", BREMSE: "off"})
    add("17 Schalter Laden & Halten aus, Merker an", 60, user_events=START, halten={HOLD: "off", MERKER: "on", BREMSE: "off"})
    add("18 Lade-Bremse greift ein", 60, user_events=START, halten={HOLD: "on", MERKER: "on", BREMSE: "on"})
    add("19 Steuermodus ohne block_discharging", 60, user_events=START, halten=HAELT,
        optionen=["auto", "charge_from_grid", "discharge_to_grid"])
    add("20 ohne Bremse-Helfer, Merker aus", 60, user_events=START, halten={HOLD: "on", MERKER: "off"})
    tz15 = probe({"minuten": 60, "welt": {"user_events": START, "halten": HAELT}},
                 lambda w: w.st[W.E["steuermodus"]] == "block_discharging").zeit()
    add("21 Laden & Halten: Aussetzer 5 s am Ziel", 60, user_events=START, halten=HAELT, fail=[(tz15 - 1, tz15 + 5)])
    add("22 Laden & Halten: Ausfall 8 min am Ziel", 90, user_events=START, halten=HAELT, fail=[(tz15 - 1, tz15 + 480)])
    add("23 Laden & Halten endet während des Sperrens", 60, user_events=START, halten=HAELT, fail=[(tz15 - 1, tz15 + 10)],
        extern=[(tz15 + 3, HOLD, "off", None), (tz15 + 4, MERKER, "off", None)])
    for name, merker in (("hält noch", "on"), ("hält nicht mehr", "off")):
        add(f"24 Abgleich nach Automatik, Laden & Halten {name}", 2, soc=60, halten={HOLD: "on", MERKER: merker, BREMSE: "off"},
            st={W.E["steuermodus"]: "block_discharging"}, start=False,
            queue=[{"id": "modus", "entity_id": M, "from": "Laden aus Netz", "to": "Automatik", "user": None}])
    add("25 Prüfung und Neustart lassen die Sperre stehen", 30, soc=60, halten=HAELT, st={W.E["steuermodus"]: "block_discharging"},
        changed={M: -2 * 3600})
    # ---- neu (nicht im Test von 1.x) ----
    add("n1 Sperre: Gast ändert die Leistung beim Laden", 30, user_events=START + [(at(5), W.E["leistung"], "4000", GAST)])
    add("n2 Sperre: Gast stellt den Steuermodus direkt", 20, soc=50, user_events=[(at(5), W.E["steuermodus"], "charge_from_grid", GAST)])
    add("n3 Leistung beim Laden geändert (Admin)", 30, user_events=START + [(at(5), W.E["leistung"], "3200", ADMIN)])
    add("n4 Entladen bis Höchstdauer", 40, soc=60, user_events=[(at(0, 30), W.E["dauer"], "0.5", ADMIN),
                                                               (at(1), M, "Entladen", ADMIN), (at(6), W.E["leistung"], "1800", ADMIN)])
    add("n5 Neustart: Laden aus Netz, Ende schon vorbei", 10, soc=40,
        st={M: "Laden aus Netz", W.E["steuermodus"]: "charge_from_grid"}, changed={M: -3 * 3600})
    add("n6 ohne Sperre: Gast darf laden", 60, user_events=[(at(1), M, "Laden aus Netz", GAST)], ausfuehrer={"erlaubt": ""})
    add("n7 ohne Skript nach auto", 60, user_events=START, ausfuehrer={"skript": None})
    add("n8 Gast stellt Automatik (abbrechen darf jeder)", 20, user_events=START + [(at(5), M, "Automatik", GAST)])
    add("n9 Ziel beim Laden gesenkt", 30, user_events=START + [(at(5), W.E["ziel"], "12", ADMIN)])
    # aus der Fehlerprobe (Lücken, die keine Szenario-Spur zeigte)
    add("n10 Prüfung 122 s nach dem Wechsel, Wechselrichter zurückgefallen", 12,
        user_events=[(at(2, 58), M, "Laden aus Netz", ADMIN)], extern=[(at(3, 30), W.E["steuermodus"], "auto", None)])
    add("n11 Höchstdauer unbekannt: 3 h", 5, st={W.E["dauer"]: "unknown"}, user_events=START)
    add("n12 Netz-Ladeleistung 25 s nicht verfügbar", 10, user_events=START,
        extern=[(at(0, 50), W.E["netz_laden"], "unavailable", None), (at(1, 25), W.E["netz_laden"], "0", None)])
    # ---- ab 1.44.6 (B-083): Netz-Lade-/Entladeleistung mit Kontrolle ----
    NL, NE, LS = W.E["netz_laden"], W.E["netz_entladen"], W.E["leistung"]
    add("n13 Leistung: Schreiben scheitert 3× beim Start", 4, user_events=START, fail_zahl=[(at(1), at(3))])
    add("n14 Leistung still verworfen, Prüfung findet 0 W", 12, user_events=START, stumm=[(at(1), at(2, 30))])
    add("n15 Prüfung: weniger als eingestellt bleibt", 12, user_events=START, extern=[(at(3), NL, "1200", None)])
    add("n16 Prüfung: mehr als eingestellt wird korrigiert", 12, user_events=START, extern=[(at(3), NL, "3000", None)])
    add("n17 Höchstwert der Zahl kleiner als die Leistung", 8, user_events=START, attrs={NL: {"max": 2000}},
        extern=[(at(3), NL, "0", None)])
    add("n18 Wechselrichter liest gerundet zurück (±20 W)", 12, user_events=START + [(at(3), LS, "3300", ADMIN)], rueck=32)
    add("n19 Prüfung: Schreiben scheitert, Meldung nur zur halben Stunde", 32, user_events=START,
        extern=[(at(3), NL, "0", None)], fail_zahl=[(at(4), at(31))])
    add("n20 Entladen: Netz-Entladeleistung geprüft", 12, soc=60, user_events=[(at(1), M, "Entladen", ADMIN)],
        extern=[(at(3), NE, "0", None)])
    add("n21 Leistung gerade geändert: Prüfung wartet", 12, user_events=START + [(at(4, 10), LS, "3000", ADMIN)],
        extern=[(at(4, 30), NL, "0", None)])
    ende_spaeter = {W.E["ende"]: {"timestamp": (W.T0 + timedelta(hours=3)).timestamp()}}
    add("n22 Neustart: Laden aus Netz mit 0 W", 3, st={M: "Laden aus Netz", W.E["steuermodus"]: "charge_from_grid", NL: "0"},
        changed={M: -3600, LS: -600, W.E["steuermodus"]: -600}, attrs=ende_spaeter)
    add("n23 Neustart: Steuermodus und Leistung falsch – eine Meldung", 3, st={M: "Laden aus Netz", NL: "0"},
        changed={M: -3600, LS: -600}, attrs=ende_spaeter)
    # Grenzen (aus der Fehlerprobe)
    add("n24 Prüfung: Zahl gerade nicht verfügbar", 8, user_events=START,
        extern=[(at(4, 50), NL, "unavailable", None), (at(5, 10), NL, "0", None)])
    add("n25 Prüfung: genau 100 W bleibt", 8, user_events=START, extern=[(at(3), NL, "100", None)])
    add("n26 Leistung vor 90 s geändert: Prüfung korrigiert", 8, user_events=START + [(at(3, 30), LS, "3000", ADMIN)],
        extern=[(at(4, 30), NL, "0", None)])
    add("n27 Moduswechsel vor 90 s: Prüfung wartet", 12, user_events=[(at(3, 30), M, "Laden aus Netz", ADMIN)],
        stumm=[(at(3, 30), at(4, 30))])
    add("n28 Wechselrichter liest 20 W mehr zurück", 8, user_events=START, rueck=60)
    add("n29 Wechselrichter weg: Zahl nicht verfügbar, Schreiben scheitert", 9, user_events=START,
        extern=[(at(4, 50), NL, "unavailable", None), (at(8), NL, "0", None)], fail_zahl=[(at(4, 50), at(8))])
    add("n30 Prüfung: 50 W wird korrigiert", 8, user_events=START, extern=[(at(3), NL, "50", None)])
    # ---- ab 1.47.0 (B-073): Rückfall gleich nach der Korrektur (Fälle wie dev/b073 r1–r6 von 1.x, dazu Grenzen) ----
    SM = W.E["steuermodus"]
    add("r1 Laden aus Netz, zweites Programm schreibt auto 9 s nach jedem Setzen", 34, user_events=START,
        rueckfall=[(at(1), at(34), 9, "auto")])
    add("r2 einmaliger Rückfall: korrigiert, kein Hinweis", 10, user_events=START, extern=[(at(3), SM, "auto", None)])
    add("r3 während der Beobachtung „Automatik“", 12, user_events=START + [(at(5, 20), M, "Automatik", ADMIN)],
        extern=[(at(3), SM, "auto", None)])
    add("r4 während der Beobachtung block_discharging", 10, user_events=START,
        extern=[(at(3), SM, "auto", None), (at(5, 20), SM, "block_discharging", None)])
    add("r6 Korrektur scheitert ganz, Steuermodus dabei kurz nicht verfügbar", 10, user_events=START,
        extern=[(at(3), SM, "auto", None)], verloren=[(at(4, 50), at(8))])
    add("r5 Automatik, zweites Programm schreibt charge_from_grid", 12, soc=50, extern=[(at(3), SM, "charge_from_grid", None)],
        rueckfall=[(at(3, 10), at(12), 9, "charge_from_grid")])
    add("r7 Rückfall schon während der eigenen Aktionen (2 s)", 12, soc=50, extern=[(at(3), SM, "charge_from_grid", None)],
        rueckfall=[(at(3, 10), at(12), 2, "charge_from_grid")])
    add("r8 Rückfall erst nach 70 s: kein Hinweis", 11, user_events=START, extern=[(at(3), SM, "auto", None)],
        rueckfall=[(at(4, 50), at(6), 70, "auto")])
    add("r9 Rückfall nach 50 s: Hinweis", 8, user_events=START, extern=[(at(3), SM, "auto", None)],
        rueckfall=[(at(4, 50), at(6), 50, "auto")])
    add("r10 Neustart mit hängendem Modus, Rückfall: Hinweis als Meldung", 3, soc=60, st={SM: "charge_from_grid"},
        changed={M: -8 * 3600}, rueckfall=[(at(0), at(1), 9, "charge_from_grid")])
    # aus der Fehlerprobe (Lücken, die r1–r10 nicht zeigten)
    add("r11 Entladen, zweites Programm schreibt auto", 10, soc=60, user_events=[(at(1), M, "Entladen", ADMIN)],
        extern=[(at(3), SM, "auto", None)], rueckfall=[(at(4, 50), at(6), 9, "auto")])
    add("r12 Rückfall nach 57 s: Hinweis", 8, user_events=START, extern=[(at(3), SM, "auto", None)],
        rueckfall=[(at(4, 50), at(6), 57, "auto")])
    add("r13 Rückfall nach 64 s: kein Hinweis", 8, user_events=START, extern=[(at(3), SM, "auto", None)],
        rueckfall=[(at(4, 50), at(6), 64, "auto")])
    add("r14 Automatik, zweites Programm schreibt discharge_to_grid", 8, soc=60, extern=[(at(3), SM, "discharge_to_grid", None)],
        rueckfall=[(at(4, 50), at(6), 9, "discharge_to_grid")])
    add("r15 Korrektur erst im zweiten Versuch, Rückfall 71 s nach Beginn: kein Hinweis", 9, user_events=START,
        extern=[(at(3), SM, "auto", None)], fail=[(at(4, 50), at(5, 15))], rueckfall=[(at(5, 15), at(6), 50, "auto")])
    add("r16 Rückfall und „Automatik“ in derselben Sekunde: kein Hinweis", 10, user_events=START + [(at(5, 9), M, "Automatik", ADMIN)],
        extern=[(at(3), SM, "auto", None)], rueckfall=[(at(4, 50), at(5, 5), 9, "auto")])
    # ---- ab 1.56.0 (B-118): Handbetrieb – bis „Handbetrieb bis“ keine Korrektur durch Prüfung und Neustart ----
    HB = W.E["handbetrieb"]

    def hand(minuten):
        ts = W.T0 + timedelta(minutes=minuten)
        return {"st": {HB: ts.strftime("%Y-%m-%d %H:%M:%S")}, "attrs": {HB: {"timestamp": ts.timestamp()}}}

    h2 = hand(120)
    add("h1 Handbetrieb: extern hängengeblieben, nicht zurückgestellt (Logbuch zur halben Stunde)", 40, soc=50,
        extern=[(at(17), SM, "charge_from_grid", None)], **h2)
    add("h2 Handbetrieb endet: die nächste Prüfung korrigiert", 30, soc=50, extern=[(at(3), SM, "charge_from_grid", None)],
        **hand(20))
    add("h3 Handbetrieb: Laden aus Netz, Netz-Ladeleistung 0 W bleibt", 12, user_events=START,
        extern=[(at(3), NL, "0", None)], **h2)
    add("h4 Handbetrieb: Neustart mit hängendem Modus (Logbuch sofort)", 10, soc=98, st={SM: "charge_from_grid", **h2["st"]},
        changed={M: -8 * 3600}, attrs=h2["attrs"])
    add("h5 Handbetrieb schon vorbei: wie ohne", 40, soc=50, extern=[(at(17), SM, "charge_from_grid", None)], **hand(-60))
    add("h6 Handbetrieb-Helfer ohne Zeit", 25, soc=50, extern=[(at(3), SM, "charge_from_grid", None)],
        st={HB: "unknown"})
    add("h7 Handbetrieb: Moduswechsel und Höchstdauer gelten weiter", 50, user_events=DAUER_ZIEL + START, **h2)
    add("h8 Handbetrieb: Laden aus Netz, Wechselrichter fällt auf auto", 12, user_events=START,
        extern=[(at(3), SM, "auto", None)], **h2)
    # ---- ab 1.73.0 (B-154): ohne den Helfer „Akku-Modus“ läuft nichts, das enden könnte ----
    for fehlt in ("unavailable", "unknown"):
        add(f"m1 Akku-Modus {fehlt}: Prüfung und Höchstdauer melden nichts", 12, soc=50, st={M: fehlt}, attrs={W.E["ende"]: {
            "timestamp": (W.T0 + timedelta(minutes=7)).timestamp()}})
    add("m2 Akku-Modus fällt beim Laden 10 min aus", 40, user_events=START, extern=[(at(3), M, "unavailable", None),
                                                                                (at(13), M, "Laden aus Netz", None)])
    # ---- ab 1.73.2 (B-175): „auto“ vor der Meldung; (B-176): „direkt“ und „einstellung“ nur für die Sperre in die Schlange ----
    zd = at(30, 1) + at(1)  # Höchstdauer 30 min nach dem Start um 0:01 (DAUER_ZIEL)
    add("w1 Ziel erreicht, die Meldung dauert 40 s", 60, user_events=START, meldung_s=40)
    add("w2 Höchstdauer, die Meldung dauert 40 s", 50, user_events=DAUER_ZIEL + START, meldung_s=40)
    add("w3 Entladen: Höchstdauer, die Meldung dauert 40 s", 40, soc=60, meldung_s=40,
        user_events=[(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(1), M, "Entladen", ADMIN)])
    add("w4 während der Meldung stellt eine andere Funktion den Steuermodus", 50, user_events=DAUER_ZIEL + START, meldung_s=40,
        extern=[(zd + 15, SM, "block_charging", None)])
    add("w5 andere Funktion hat den Steuermodus schon vor dem Ende gestellt", 50, user_events=DAUER_ZIEL + START, meldung_s=40,
        extern=[(at(20), SM, "block_charging", None)])
    for wer, name in ((ADMIN, "ein Mensch"), (None, "eine Automation")):
        add(f"w6 „Automatik“ durch {name}, während eine Meldung dauert, dann andere Funktion", 12, meldung_s=60,
            user_events=START + [(at(5, 20), M, "Automatik", wer)],
            extern=[(at(3), SM, "auto", None), (at(5, 25), SM, "block_charging", None)])
    add("w7 „auto“ scheitert am Ende, die Meldung dauert 40 s", 50, user_events=DAUER_ZIEL + START, meldung_s=40, fail=[(zd - 5, zd + 60)])
    add("w8 Verbindung bricht 4× ab, während eine Meldung dauert, dann neuer Modus", 50, user_events=DAUER_ZIEL + START + [
        (zd + 100, M, "Laden aus Netz", ADMIN)], meldung_s=120,
        extern=[(zd + 10 + i * 10 + d, e, v, None) for i in range(4) for e, w in ((SM, "auto"), (NL, "2500"), (NE, "0"))
                for d, v in ((0, "unavailable"), (4, w))])
    add("w9 Laden & Halten: am Ziel direkt Entladen sperren, die Meldung dauert 40 s", 60, user_events=START, halten=HAELT, meldung_s=40)
    # aus der Fehlerprobe
    add("w10 „Laden aus Netz“ durch eine Automation, während eine Meldung dauert, dann andere Funktion: Laden gilt", 50, meldung_s=60,
        user_events=DAUER_ZIEL + START + [(zd + 20, M, "Laden aus Netz", None)], extern=[(zd + 25, SM, "block_charging", None)])
    add("w11 Wechselrichter lädt während der Meldung von selbst weiter: wieder auf auto", 34, meldung_s=40, user_events=DAUER_ZIEL + START,
        extern=[(zd + 15, SM, "charge_from_grid", None)])
    add("w12 Wechselrichter nach der Meldung nicht verfügbar: auto wird gesetzt", 34, meldung_s=40, user_events=DAUER_ZIEL + START,
        extern=[(zd + 15, SM, "unavailable", None), (zd + 60, SM, "auto", None)])
    # nach „Entladen“ gilt immer „auto“
    add("w13 Entladen: während der Meldung stellt eine andere Funktion den Steuermodus: auto wird gesetzt", 40, soc=60, meldung_s=40,
        user_events=[(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(1), M, "Entladen", ADMIN)], extern=[(zd + 15, SM, "block_charging", None)])
    for wer, name in ((ADMIN, "einen Menschen"), (None, "eine Automation")):
        add(f"w14 Wechselrichter nimmt „Entladen“ nicht an und fällt auf pv_charge_limit, „Automatik“ durch {name}, ein Lauf wartet", 12,
            soc=60, meldung_s=60, user_events=[(at(1), M, "Entladen", ADMIN), (at(5, 20), M, "Automatik", wer)],
            extern=[(at(3), SM, "auto", None), (at(5, 25), SM, "pv_charge_limit", None)])
    # ab 1.80.0 (B-276): „Entladen“ endet, und jemand anderes begrenzt, bevor der Lauf für den Moduswechsel drankommt. Das bleibt, wenn sich
    # nachweisen lässt, wer es war; springt der Wechselrichter von selbst um, gilt wie bisher „auto“ (w13, w14)
    ENTLADEN = [(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(1), M, "Entladen", ADMIN)]
    for nr, name, wer, wert in (
            ("1", "eine Automation reagiert auf das Ende", [None, "folge"], "pv_charge_limit"), ("2", "eine Automation im Takt", [None, "takt"], "discharge_limit"),
            ("3", "eine Automation im Takt, schon fertig: auto", [None, "fertig"], "discharge_limit"), ("4", "jemand von Hand", ADMIN, "block_charging"),
            ("5", "Laden & Halten sperrt: auto", [None, "folge"], "block_discharging"), ("6", "eine Automation lädt: auto", [None, "folge"], "charge_from_grid")):
        for meldung, sek in ((40, 15), (0, 0)):
            add(f"g{nr} Entladen endet, dann stellt eine andere Funktion den Steuermodus: {name}" + ("" if meldung else " (gleiche Sekunde)"), 40, soc=60, meldung_s=meldung,
                user_events=ENTLADEN, extern=[(zd + sek, SM, wert, wer)])
    for wer, name in ((ADMIN, "ein Mensch"), (None, "eine Automation")):
        add(f"g7 Entladen: „Automatik“ durch {name}, während eine Meldung dauert, dann begrenzt eine Automation", 12, soc=60, meldung_s=60,
            user_events=[(at(1), M, "Entladen", ADMIN), (at(5, 20), M, "Automatik", wer)],
            extern=[(at(3), SM, "auto", None), (at(5, 25), SM, "pv_charge_limit", [None, "folge"])])
    add("g8 Entladen: schon vor dem Ende begrenzt: auto", 40, soc=60, meldung_s=40, user_events=ENTLADEN, extern=[(at(20), SM, "pv_charge_limit", [None, "takt"])])
    add("g9 Entladen läuft, eine Automation begrenzt: die Prüfung lässt es", 24, soc=60, user_events=ENTLADEN[1:], extern=[(at(12), SM, "pv_charge_limit", [None, "takt"])])
    add("g10 Entladen: Der Akku-Modus fällt kurz aus und kommt mit „Automatik“ wieder, dann begrenzt eine Automation: auto", 12, soc=60, meldung_s=60,
        user_events=[(at(1), M, "Entladen", ADMIN), (at(5, 20), M, "Automatik", None)],
        extern=[(at(3), SM, "auto", None), (at(5, 10), M, "unavailable", None), (at(5, 25), SM, "pv_charge_limit", [None, "takt"])])
    # Laden & Halten endet, während der Wechselrichter die Entladesperre gerade annimmt (Antwort nach 3 s): Sie darf nicht bleiben
    lang = {"user_events": START, "halten": HAELT, "antwort_s": 3}
    zs = probe({"minuten": 60, "welt": lang}, lambda w: w.st[SM] == "block_discharging").zeit()
    weg = [(HOLD, "off"), (MERKER, "off")]
    for name, ev, fail in (("", [(M, "Automatik"), *weg], []), (", „Akku-Modus“ stellt die Steuerung", weg, []),
                           (", erst nur der Schalter", weg[:1], []), (", nur der Merker", weg[1:], []),
                           (", das erste „auto“ scheitert", [(M, "Automatik"), *weg], [(zs + 1, zs + 6)]),
                           (", der Wechselrichter ist danach 8 min weg", [(M, "Automatik"), *weg], [(zs + 1, zs + 480)])):
        add(f"w15 Laden & Halten endet, während die Entladesperre geschrieben wird{name}", 60, **lang, fail=fail,
            extern=[(zs - 2, e, v, None) for e, v in ev])
    add("w16 Laden & Halten hält: langsame Antwort, die Entladesperre bleibt", 60, **lang, meldung_s=10)
    # … und gleich wieder eingeschaltet: Laden & Halten sperrt selbst neu, ein zweites „auto“ darf das nicht aufheben
    add("w17 Laden & Halten am Ziel aus und gleich wieder an: die neue Entladesperre bleibt", 60, **lang,
        extern=[(zs - 2, e, v, None) for e, v in [(M, "Automatik"), *weg]] + [(zs + 1, HOLD, "on", None), (zs + 1, MERKER, "on", None),
                                                                             (zs + 4, SM, "block_discharging", None)])
    add("w18 Entladen endet, Laden & Halten hält: „auto“ und die Zusatz-Aktionen wie immer", 40, soc=60, halten=HAELT,
        user_events=[(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(1), M, "Entladen", ADMIN)])
    # Nimmt der Wechselrichter die Sperre dreimal nicht an, „auto“ danach aber schon: Laden & Halten sperrt selbst, darum kein
    # zweites „auto“ und keine Zusatz-Aktionen
    ziel = probe({"minuten": 60, "welt": {"user_events": START, "halten": HAELT}}, lambda w: w.st[SM] == "block_discharging").zeit()
    add("w19 Laden & Halten hält: Sperre dreimal nicht angenommen, „auto“ schon", 60, user_events=START, halten=HAELT,
        fail=[(ziel - 1, ziel + 55)])
    _ab_1_74(add, zd, DAUER_ZIEL + START, hand)
    return s


def _ab_1_74(add, zd, E30, hand):
    """Szenarien für 1.74.0 (B-178, B-180, B-182, B-183, B-184). ``E30``: „Laden aus Netz“ endet nach 30 min, ``zd`` 1 s danach."""
    SM, NL, ENDE = W.E["steuermodus"], W.E["netz_laden"], W.E["ende"]
    ZIEL = W.E["ziel"]
    EL = [(at(0, 30), W.E["dauer"], "0.5", ADMIN), (at(1), M, "Entladen", ADMIN)]
    # ---- B-178: Der Lauf, der den Modus beendet, stellt einmal um; Zusatz-Aktionen und Meldung nebeneinander ----
    add("e1 Ende: die Zusatz-Aktionen hängen 40 s, die Meldung kommt gleich", 34, user_events=E30, skript_s=40)
    add("e2 Ende: die Zusatz-Aktionen scheitern, die Meldung dauert 40 s, danach gilt der neue Modus", 34, meldung_s=40,
        user_events=E30 + [(zd + 10, M, "Laden aus Netz", ADMIN)], skript_fehler=[(zd - 5, zd + 60)])
    add("e3 Ende: neuer Modus, während die Zusatz-Aktionen hängen", 34, skript_s=40,
        user_events=E30 + [(zd + 10, M, "Laden aus Netz", ADMIN)])
    for n in (8, 15, 16, 20):
        add(f"e4 „auto“ steht erst {n} s nach dem Befehl", 34, user_events=E30, spaet_s=n, meldung_s=5)
    for n in (8, 14, 15, 16, 30):
        add(f"e5 Wechselrichter am Ende nicht erreichbar, nach {n} s wieder da", 34, user_events=E30, unavail=[(zd - 10, zd - 1 + n)])
    add("e6 Wechselrichter am Ende nicht erreichbar, inzwischen neuer Modus", 34, unavail=[(zd - 10, zd + 12)],
        user_events=E30 + [(zd + 5, M, "Laden aus Netz", ADMIN)])
    add("e7 „auto“ scheitert am Ende, inzwischen neuer Modus", 34, fail=[(zd - 5, zd + 12)],
        user_events=E30 + [(zd + 5, M, "Laden aus Netz", ADMIN)])
    add("e8 der Befehl am Ende scheitert erst nach 8 s: die Meldung wartet nicht länger als 16 s", 34, antwort_s=8, user_events=E30,
        fail=[(zd - 5, zd + 40)])
    von_selbst = [(at(30, 30), SM, "auto", None)]
    add("e9 „auto“ stand schon vor dem eigenen Ende: einmal nachschreiben", 34, user_events=E30, extern=von_selbst)
    for wer, name in ((None, "eine Automation"), (ADMIN, "ein Mensch")):
        add(f"e10 „auto“ stand schon, {name} stellt „Automatik“: noch einmal schreiben", 34, extern=von_selbst,
            user_events=E30 + [(at(30, 45), M, "Automatik", wer)])
        add(f"e11 „Automatik“ durch {name}, während eine Meldung dauert, dann steht „auto“", 12, meldung_s=60,
            user_events=START + [(at(5, 20), M, "Automatik", wer)], extern=[(at(3), SM, "auto", None), (at(5, 25), SM, "auto", None)])
    add("e12 Sperre in den 3 s nach „auto“: keine Zusatz-Aktionen", 34, user_events=E30, extern=[(zd + 1, SM, "block_charging", None)])
    add("e13 Laden & Halten in den 3 s nach „auto“ wieder an: keine Zusatz-Aktionen", 34, user_events=E30,
        halten={HOLD: "off", MERKER: "off", BREMSE: "off"}, extern=[(zd + 1, HOLD, "on", None), (zd + 1, MERKER, "on", None)])
    add("e14 Wechselrichter 3 s nach „auto“ nicht verfügbar: Zusatz-Aktionen trotzdem", 34, user_events=E30,
        extern=[(zd + 2, SM, "unavailable", None)])
    add("e15 Akku-Modus kommt nach einem Ausfall auf „Automatik“ zurück: noch einmal schreiben", 12, user_events=START,
        extern=[(at(6), M, "unavailable", None), (at(6, 30), M, "Automatik", None), (at(6, 30), SM, "auto", None)])
    add("e16 Entladen endet: „auto“ und Zusatz-Aktionen einmal", 34, soc=60, user_events=EL, meldung_s=40)
    add("e17 andere Funktion lädt am Ende von „Entladen“: bleibt bis zum Abgleich", 34, soc=60, user_events=EL, meldung_s=40,
        extern=[(at(30, 30), SM, "charge_from_grid", None)])
    add("e18 Laden & Halten hält und „auto“ steht schon vor dem Ende von „Entladen“", 34, soc=60, halten=HAELT, user_events=EL,
        extern=von_selbst, meldung_s=20)
    add("e19 Sperre (Gast), die Meldung dauert 40 s", 5, user_events=[(at(1), M, "Laden aus Netz", GAST)], meldung_s=40)
    add("e20 der Wechselrichter nimmt „auto“ am Ende an, fällt aber während der Meldung zurück", 34, user_events=E30, meldung_s=40,
        rueckfall=[(zd - 5, zd + 5, 9, "charge_from_grid")])
    add("e21 Prüfung sieht den abgelaufenen Modus: ein Befehl, eine Meldung", 12, start=False, st={M: "Laden aus Netz", SM: "charge_from_grid"},
        changed={M: -3600, ENDE: -3600})
    add("e22 „auto“ stand schon vor dem eigenen Ende, der Befehl scheitert: die Zusatz-Aktionen laufen", 34, user_events=E30,
        extern=von_selbst, fail=[(zd - 5, zd + 1)])
    # aus der Fehlerprobe
    add("e23 Abgleich nach „Automatik“, nur der Merker von Laden & Halten ist an", 2, soc=60, start=False,
        halten={HOLD: "off", MERKER: "on", BREMSE: "off"}, st={SM: "block_discharging"},
        queue=[{"id": "modus", "entity_id": M, "from": "Laden aus Netz", "to": "Automatik", "user": None}])
    add("e24 neuer Modus, während der Befehl „auto“ läuft: keine Zusatz-Aktionen", 34, antwort_s=8,
        user_events=E30 + [(zd + 3, M, "Laden aus Netz", ADMIN)])
    add("e25 fremde Entladesperre am Ende: erst der Abgleich stellt um", 34, user_events=E30, meldung_s=40,
        extern=[(at(30, 30), SM, "block_discharging", None)])
    add("e26 Wechselrichter wieder da und neuer Modus in derselben Sekunde: kein „auto“", 34, unavail=[(zd - 10, zd + 5)],
        user_events=E30 + [(zd + 5, M, "Laden aus Netz", ADMIN)])
    # ---- B-180: Korrektur – Zusatz-Aktionen und Meldung nebeneinander ----
    haengt = [(at(3), SM, "charge_from_grid", None)]
    add("p1 Korrektur auf „auto“: die Meldung dauert 40 s, die Zusatz-Aktionen warten nicht", 8, soc=50, extern=haengt, meldung_s=40)
    add("p2 Korrektur auf „auto“: die Zusatz-Aktionen hängen 40 s", 8, soc=50, extern=haengt, skript_s=40)
    add("p3 Korrektur auf „auto“: die Zusatz-Aktionen scheitern", 8, soc=50, extern=haengt, skript_fehler=[(at(4), at(6))], meldung_s=20)
    add("p4 während der Meldung stellt eine andere Funktion um: keine Warnung", 8, soc=50, meldung_s=40,
        extern=haengt + [(at(5, 10), SM, "block_charging", None)])
    add("p5 Sperre in den 3 s nach der Korrektur: keine Zusatz-Aktionen", 8, soc=50,
        extern=haengt + [(at(5, 1), SM, "block_charging", None)])
    add("p6 Korrektur, während Laden & Halten hält: die Zusatz-Aktionen laufen", 8, soc=50, extern=haengt, halten=HAELT)
    add("p7 „Automatik“ von Hand: die Zusatz-Aktionen hängen, die Leistung wartet", 8, skript_s=40,
        user_events=START + [(at(3), M, "Automatik", ADMIN), (at(3, 10), M, "Laden aus Netz", ADMIN)])
    # ---- B-182: Ziel und Ende erst im Lauf gelesen ----
    lang = [(at(28), SM, "auto", None)]  # Korrektur um 30:00, deren Meldung dauert: Die Läufe danach warten
    add("z1 „Ziel“ wartet, inzwischen „Entladen“: läuft weiter", 12, soc=12, meldung_s=60, extern=[(at(3), SM, "auto", None)],
        user_events=START + [(at(5, 10), ZIEL, "11", ADMIN), (at(5, 20), M, "Entladen", ADMIN)])
    add("z2 „Höchstdauer“ wartet, inzwischen neu gestartet: das alte Ende zählt nicht", 40, meldung_s=90, extern=lang,
        user_events=E30 + [(at(31, 5), M, "Automatik", ADMIN), (at(31, 10), M, "Laden aus Netz", ADMIN)])
    add("z3 „Ziel“ wartet, Ziel wieder höher, Höchstdauer vorbei: der Grund stimmt", 34, meldung_s=90, extern=lang,
        user_events=E30 + [(at(30, 10), ZIEL, "12", ADMIN), (at(30, 20), ZIEL, "100", ADMIN)])
    add("z4 „Höchstdauer“ wartet, inzwischen ist das Ziel erreicht: Grund bleibt die Höchstdauer", 34, meldung_s=90, extern=lang,
        user_events=E30 + [(at(31, 10), ZIEL, "12", ADMIN)])
    alt = {"st": {M: "Laden aus Netz", SM: "charge_from_grid"}, "attrs": {ENDE: {"timestamp": (W.T0 - timedelta(hours=2)).timestamp()}}}
    add("z5 „Ende“ lässt sich nicht setzen: das alte gilt erst nach 10 Minuten", 12, start=False, changed={M: -200, ENDE: -7200}, **alt)
    add("z6 Neustart: das alte „Ende“ gilt gleich", 3, changed={M: -200, ENDE: -7200}, **alt)
    for d in (4, 5, 6):  # Entladen mit Ziel weit unten: nur das Ende zählt
        add(f"z7 „Ende“ {d} s vor dem Akku-Modus gesetzt", 7, start=False, soc=60, st={M: "Entladen", SM: "discharge_to_grid"},
            attrs=alt["attrs"], changed={M: -200, ENDE: -200 - d})
    for n in (300, 302, 303):
        add(f"z8 Prüfung um 5:00, Ende {n - 300} s danach", 7, start=False, st=alt["st"], changed={M: -600, ENDE: -600},
            attrs={ENDE: {"timestamp": (W.T0 + timedelta(seconds=n)).timestamp()}})
    for d in (299, 300):
        add(f"z9 Prüfung {d + 300} s nach dem Wechsel mit altem „Ende“", 7, start=False, changed={M: -d, ENDE: -7200}, **alt)
    # ---- B-182/B-183: was Prüfung und Neustart richtigstellen, und was die Warnung verspricht ----
    ENT = [(at(1), M, "Entladen", ADMIN)]
    add("b1 Laden aus Netz, Steuermodus entlädt: korrigiert", 8, user_events=START, extern=[(at(3), SM, "discharge_to_grid", None)])
    add("b2 Entladen, Steuermodus lädt: korrigiert", 8, soc=60, user_events=ENT, extern=[(at(3), SM, "charge_from_grid", None)])
    add("b3 Laden aus Netz, Entladesperre steht: korrigiert", 8, user_events=START, extern=[(at(3), SM, "block_discharging", None)])
    add("b4 Entladen, Entladesperre steht: korrigiert", 8, soc=60, user_events=ENT, extern=[(at(3), SM, "block_discharging", None)])
    add("b5 Entladen, andere Sperre bleibt", 8, soc=60, user_events=ENT, extern=[(at(3), SM, "block_charging", None)])
    add("b6 Handbetrieb: Laden aus Netz, Entladesperre steht: nur ins Logbuch", 32, user_events=START,
        extern=[(at(3), SM, "block_discharging", None)], **hand(120))
    add("b7 Handbetrieb: Start scheitert, die Warnung nennt den Handbetrieb", 8, user_events=START, fail=[(at(1), at(4))], **hand(120))
    add("b8 Handbetrieb: „Automatik“ scheitert, es lädt weiter", 8, soc=50, st={M: "Laden aus Netz", SM: "charge_from_grid",
        **hand(120)["st"]}, changed={M: -300}, start=False, user_events=[(at(1), M, "Automatik", ADMIN)], fail=[(at(1), at(4))],
        attrs={**hand(120)["attrs"], ENDE: {"timestamp": (W.T0 + timedelta(hours=3)).timestamp()}})
    add("b9 Start scheitert, der Wechselrichter ist nicht erreichbar", 8, user_events=START, unavail=[(at(0, 50), at(4))])
    add("b10 Start scheitert, eine andere Sperre steht", 8, user_events=START, st={SM: "block_charging"}, fail=[(at(1), at(4))])
    add("b11 Start scheitert, die Entladesperre steht: es wird wieder versucht", 8, user_events=START, st={SM: "block_discharging"},
        fail=[(at(1), at(4))])
    add("b12 „Automatik“ scheitert, die Entladesperre steht", 8, user_events=START + [(at(3), M, "Automatik", ADMIN)],
        extern=[(at(2), SM, "block_discharging", None)], fail=[(at(3), at(7))])
    add("b13 Handbetrieb: Leistung lässt sich nicht schreiben", 8, user_events=START, fail_zahl=[(at(1), at(3))], **hand(120))
    # ---- B-184: vor jedem Versuch neu lesen ----
    aus = START + [(at(5, 10), M, "Automatik", ADMIN)]
    add("v1 Wechselrichter bei „Automatik“ nicht erreichbar, danach steht die Entladesperre von Laden & Halten: sie bleibt", 8,
        user_events=aus, halten=HAELT, unavail=[(at(5, 5), at(5, 25))], extern=[(at(5, 25), SM, "block_discharging", None)])
    add("v2 … und Laden & Halten hält nicht: weiter mit „auto“", 8, user_events=aus, halten={HOLD: "on", MERKER: "off", BREMSE: "off"},
        unavail=[(at(5, 5), at(5, 25))], extern=[(at(5, 25), SM, "block_discharging", None)])
    add("v3 Entladesperre von Laden & Halten kommt im Warten auf „auto“", 8, user_events=aus, halten=HAELT,
        unavail=[(at(5, 5), at(5, 15))], extern=[(at(5, 15), SM, "block_discharging", None)])
    add("v4 Laden aus Netz beginnt, während Laden & Halten hält: die Entladesperre weicht", 8, user_events=START, halten=HAELT,
        st={SM: "block_discharging"})
    add("v5 Entladesperre von Laden & Halten kommt im Warten auf „auto“, gleich danach „Laden aus Netz“ gewählt", 8, halten=HAELT,
        user_events=aus + [(at(5, 16), M, "Laden aus Netz", ADMIN)], unavail=[(at(5, 5), at(5, 15))],
        extern=[(at(5, 15), SM, "block_discharging", None)])
    add("v6 Entladesperre von Laden & Halten kommt, während vor „auto“ gesichert wird", 8, user_events=aus, halten=HAELT, sichern_s=6,
        unavail=[(at(5, 5), at(5, 12))], extern=[(at(5, 12), SM, "block_discharging", None)])
    # ---- 1.x 1.79.0 (B-251): den Wechsel des Akku-Modus gleich sichern – nur einen echten ----
    for nr, was, von, nach in (("x1", "nur ein Attribut geändert", "Automatik", "Automatik"), ("x2", "gerade erst entstanden", None, "Automatik"),
                               ("x3", "gerade entfernt", "Automatik", None), ("x4", "nicht verfügbar", "Automatik", "unavailable")):
        add(f"{nr} Akku-Modus {was}: nicht sichern", 3, queue=[{"id": "modus", "entity_id": M, "from": von, "to": nach, "user": None}])
    # ---- 1.x 1.79.1 (B-274): Das Sichern dauert, und eine andere Funktion stellt inzwischen schon um: kein zweites „auto“ ----
    # 2.0 sichert, während es auf den Modus wartet; wo das etwas ändert, prüft es tests/test_steuerung_sichern.py
    for modus in ("pv_charge_limit", "block_charging"):
        for wer, kw in (("von Hand", {"user_events": START + [(at(20), M, "Automatik", ADMIN)], "extern": []}),
                        ("von einer Automation", {"user_events": START, "extern": [(at(20), M, "Automatik", None)]})):
            add(f"y1 {wer} beendet, das Sichern dauert 3 s, inzwischen {modus}", 24, sichern_s=3, user_events=kw["user_events"],
                extern=kw["extern"] + [(at(20, 1), SM, modus, None)])
    add("y2 „auto“ kommt erst in der Pause an, dann begrenzt die Lade-Bremse: kein zweites „auto“", 24,
        user_events=START + [(at(20), M, "Automatik", ADMIN)], fail=[(at(19, 58), at(20, 5))],
        extern=[(at(20, 13), SM, "auto", None), (at(20, 14), SM, "pv_charge_limit", None)])
    add("y3 „auto“ kommt erst nach dem Sichern an, dann begrenzt die Lade-Bremse", 24, sichern_s=3, spaet_s=5,
        user_events=START + [(at(20), M, "Automatik", ADMIN)], extern=[(at(20, 7), SM, "pv_charge_limit", None)])
    # ---- 1.x 1.79.5 (B-261): Eine Entladesperre, die niemand mehr kennt, meldet die Prüfung nach gut 6 Stunden einmal, gelöst wird nichts ----
    # Die Sperre steht seit 15:33 (5 h 57 min vor dem Start), gemeldet wird also um 21:35. ``f1`` fährt die ganze Zeit aus.
    FREI, SPITZE = {HOLD: "off", MERKER: "off", BREMSE: "off"}, W.E["spitzen"]
    SEIT = dict(soc=50, st={SM: "block_discharging"}, changed={SM: -at(357)})
    add("f1 niemand kennt die Entladesperre: nach gut 6 h einmal gemeldet", 800, soc=50, halten=FREI, extern=[(at(3), SM, "block_discharging", None)])
    add("f2 … ohne die Helfer von Laden & Halten", 25, **SEIT)
    add("f3 … kurz vorher wieder frei: nichts", 25, halten=FREI, extern=[(at(4), SM, "auto", None)], **SEIT)
    add("f4 … Laden & Halten hält: nichts", 25, halten=HAELT, **SEIT)
    add("f5 … nur der Schalter „Laden & Halten“ ist an: nichts", 25, halten={**FREI, HOLD: "on"}, **SEIT)
    add("f6 … Laden & Halten löst noch (nur der Merker an): nichts", 25, halten={**FREI, MERKER: "on"}, **SEIT)
    add("f7 … Merker von Laden & Halten nicht lesbar: nichts", 25, halten={**FREI, MERKER: "unavailable"}, **SEIT)
    add("f8 … Schalter „Laden & Halten“ nicht lesbar: gemeldet", 25, halten={**FREI, HOLD: "unavailable"}, **SEIT)
    for nr, wert, was in (("f9", '{"s": "an", "m": "r", "w": 0, "t": 1}', "sperrt: nichts"), ("f10", '{"s":"an"}', "sperrt (ohne Leerzeichen): nichts"),
                          ("f11", '{"s":"beob","m":"r","w":0,"t":1}', "beobachtet nur: gemeldet"), ("f12", "unavailable", "ist nicht lesbar: nichts"),
                          ("f13", "unknown", "ist noch leer: gemeldet"), ("f14", '{"m": "an", "s": "aus"}', "ist aus: gemeldet")):
        add(f"{nr} … Spitzenkappen ohne Web-Zugang {was}", 25, halten={**FREI, SPITZE: wert}, **SEIT)
    add("f15 … Handbetrieb: nichts", 25, halten={**FREI, **hand(600)["st"]}, attrs=hand(600)["attrs"], **SEIT)
    add("f16 Wechselrichter kurz weg: zählt neu", 25, halten=FREI, unavail=[(at(2), at(2, 5))], **SEIT)
    add("f17 Laden gesperrt statt Entladen: nichts", 25, soc=50, halten=FREI, st={SM: "block_charging"}, changed={SM: -at(357)})
    add("f18 Akku-Modus „Entladen“ …: die Prüfung stellt um, keine Meldung", 25, soc=50, halten=FREI, st={SM: "block_discharging", M: "Entladen"},
        attrs={W.E["ende"]: {"timestamp": W.T0.timestamp() + 7200}}, changed={SM: -at(357), M: -at(400)})
    add("f18b Akku-Modus nicht lesbar: nichts", 25, soc=50, halten=FREI, st={SM: "block_discharging", M: "unavailable"}, changed={SM: -at(357)})
    add("f19 Neustart in dieser Minute: „start“ meldet nicht", 4, halten=FREI, soc=50, st={SM: "block_discharging"}, changed={SM: -at(362)})
    add("f20 Ziel ändert sich in diesen 5 Minuten: keine zweite Meldung", 25, halten=FREI,
        user_events=[(at(6), W.E["ziel"], "40", ADMIN), (at(7), W.E["leistung"], "1500", ADMIN)], **SEIT)


def spur(w):
    return {"spur": [list(x) for x in w.spur], **w.ende()}


def _gleich(a, b):
    return all(a.get(k) == b.get(k) for k in ("name", "minuten", "welt", "start", "queue", "ausfuehrer"))


def golden(de, en):
    """Nur Szenarien neu fahren, die noch fehlen oder sich geändert haben – mit anderen Blueprints oder anderer Welt alle."""
    alt = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    stand = hashlib.sha256(Path(de).read_bytes() + Path(en).read_bytes() + Path(W.__file__).read_bytes()).hexdigest()[:16]
    alt = alt["szenarien"] if alt.get("stand") == stand else []
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "stand": stand, "szenarien": []}

    def probe(sz, bis):
        return lauf(W.BlueprintAusfuehrer(de), sz, bis)

    liste = szenarien(probe)
    assert len({sz["name"] for sz in liste}) == len(liste), "doppelter Name"
    for sz in liste:
        roh = json.loads(json.dumps(sz, ensure_ascii=False, default=str))
        frueher = next((g for g in alt if _gleich(g, roh)), None)
        if frueher:
            out["szenarien"].append(frueher)
            continue
        eintrag = dict(sz)
        for sprache, pfad in (("de", de), ("en", en)):
            w = lauf(W.BlueprintAusfuehrer(pfad, **sz.get("ausfuehrer", {})), sz)
            eintrag[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            print(f"{sz['name']} [{sprache}]: {sum(1 for x in w.spur if x[1] == 'dienst')} Aufrufe, "
                  f"{sum(1 for x in w.spur if x[1] == 'meldung')} Meldungen", flush=True)
        out["szenarien"].append(eintrag)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def pruefen(laut=False):
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    ok = gesamt = 0
    for sz in g["szenarien"]:
        for sprache in ("de", "en"):
            gesamt += 1
            w = lauf(W.KernAusfuehrer(sprache=sprache, **sz.get("ausfuehrer", {})), sz)
            ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            soll = sz[sprache]
            if ist == soll:
                ok += 1
                if laut:
                    print(f"ok  {sz['name']} [{sprache}]")
                continue
            print(f"FEHLER {sz['name']} [{sprache}]")
            for k in ("zustaende", "spitze", "soc"):
                if ist[k] != soll[k]:
                    print(f"   {k}: Kern {ist[k]} / Blueprint {soll[k]}")
            a, b = ist["spur"], soll["spur"]
            for i in range(max(len(a), len(b))):
                x = a[i] if i < len(a) else None
                y = b[i] if i < len(b) else None
                if x != y:
                    print(f"   erster Unterschied bei Eintrag {i}:\n     Kern      {x}\n     Blueprint {y}")
                    break
    print(f"\n{ok}/{gesamt} Spuren gleich ({len(g['szenarien'])} Szenarien, je Deutsch und Englisch)")
    return ok == gesamt


if __name__ == "__main__":
    if sys.argv[1] == "golden":
        golden(sys.argv[2], sys.argv[3])
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
