"""S-1 für die Akku-Steuerung: Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/steuerung_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint und schreibt dev/s1/golden/steuerung.json
  python3 dev/s1/steuerung_s1.py pruefen [-v]
      fährt dieselben Szenarien mit steuerung_kern.py und vergleicht jede Spur mit der eingefrorenen

Die Szenarien sind die aus ``dev/akku-steuerung/test_blueprint.py`` von 1.x (v1.44.2), dazu „neu“ markierte für Wege,
die dort fehlen. Zeitpunkte, die der alte Test aus einem Probelauf nahm (wann ist das Ziel erreicht?), stehen nach dem
Probelauf mit dem Blueprint fest in der Datei – beide Seiten bekommen also genau dieselben Fehler-Fenster.
"""
from __future__ import annotations

from datetime import timedelta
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
        w.queue.append({"id": "start"})
    for t in sz.get("queue", []):
        w.queue.append(dict(t))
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
    return s


def spur(w):
    return {"spur": [list(x) for x in w.spur], **w.ende()}


def _gleich(a, b):
    return all(a.get(k) == b.get(k) for k in ("name", "minuten", "welt", "start", "queue", "ausfuehrer"))


def golden(de, en):
    """Nur Szenarien neu fahren, die noch fehlen oder sich geändert haben (der Blueprint braucht Minuten)."""
    alt = json.loads(GOLDEN.read_text(encoding="utf-8"))["szenarien"] if GOLDEN.exists() else []
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "szenarien": []}

    def probe(sz, bis):
        return lauf(W.BlueprintAusfuehrer(de), sz, bis)

    liste = szenarien(probe)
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
