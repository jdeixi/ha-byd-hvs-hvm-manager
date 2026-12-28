"""S-1 für die „Knöpfe in Meldungen“ (Baustein 5): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/knoepfe_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/knoepfe_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Laden & Halten an, „Vollladen aussetzen bis“ vor 30 Tagen, zwei Personen mit
Benutzer (person.ich → u-ich, person.andere → u-andere); eingetragen ist nur person.ich. Die Knöpfe kommen als Ereignis
``mobile_app_notification_action`` mit ``action`` und dem Benutzer des Kontexts.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

KN = B.kern_laden("knoepfe_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "knoepfe.json"

HALTEN, SKIP = "input_boolean.akku_laden_halten", "input_datetime.akku_vollladen_aussetzen"
ICH, ANDERE, OHNE = "person.ich", "person.andere", "person.ohne"
U_ICH, U_ANDERE = "u-ich", "u-andere"
EV = "mobile_app_notification_action"
T0S = int(B.T0.timestamp())
TAG, STD = 86400, 3600


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def voll(ts):
    return f"AKKU_VOLL_AUSSETZEN_{ts}"


def halten(ts):
    return f"AKKU_HALTEN_BEENDEN_{ts}"


def knopf(t, aktion, user=U_ICH, **mehr):
    """Ein Knopf zur Sekunde t (nach T0)."""
    d = dict(mehr)
    if aktion is not None:
        d["action"] = aktion
    return (t, EV, d, user)


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.set(HALTEN, k.get("halten", "on"), None, init=True)
        self._zeit(SKIP, k.get("skip", T0S - 30 * TAG), init=True)
        self.set(ICH, "home", None, init=True, attrs={"user_id": U_ICH})
        self.set(ANDERE, "not_home", None, init=True, attrs={"user_id": U_ANDERE})
        self.set(OHNE, "home", None, init=True, attrs={})

    def _zeit(self, e, ts, init=False, parent=None):
        self.set(e, ts_text(ts), None, init=init, parent=parent, attrs={"timestamp": ts})

    def eingaben_vorgabe(self):
        return {"people": [ICH], "hold_entity": HALTEN, "skip_entity": SKIP}

    def _dienst(self, a, ent, data):
        if a == "input_datetime.set_datetime":
            assert ent == SKIP, (a, ent)
            self._zeit(ent, int(data["timestamp"]), parent="kn")
        elif a == "input_boolean.turn_off":
            assert ent == HALTEN, (a, ent)
            self.set(ent, "off", None, parent="kn")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = KN.KnoepfeRollen(halten=e.get("hold_entity", HALTEN), aussetzen=e.get("skip_entity", SKIP),
                         personen=tuple(e.get("people", [ICH])))
    return KN.Knoepfe(r, KN.KnoepfeEinstellungen(sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[2], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def szenarien():  # noqa: PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def nichts(s):
        return not s.spur, f"Spur {s.spur[:2]}"

    # ---- „Heute nicht“ (Vollladen) ----
    P = T0S + 3 * STD + 1800  # angekündigte Prüfzeit 19:00 (UTC)

    def c1(s):
        return (dienste(s) == [("input_datetime.set_datetime", {"timestamp": P + 60})]
                and s.attrs[SKIP]["timestamp"] == P + 60 and s.st[HALTEN] == "on"
                and logs(s) == [l for l in logs(s) if "19:00" in l] and len(logs(s, "Vollladen um 19:00 ausgesetzt",
                                                                                "Full charge at 19:00 skipped")) == 1), \
            f"Spur {s.spur}"
    add("1 Heute nicht: Prüfzeit + 1 min ausgesetzt, Logbuch", 2, c1, bus=[knopf(10, voll(P))])
    add("2 Heute nicht von einer anderen Person: nichts", 2, nichts, bus=[knopf(10, voll(P), U_ANDERE)])
    add("3 Heute nicht ohne Benutzer (von außen): nichts", 2, nichts, bus=[knopf(10, voll(P), None)])
    add("4 Heute nicht, Prüfzeit vorbei: nichts", 2, nichts, bus=[knopf(10, voll(T0S - 60))])
    add("5 Heute nicht, Prüfzeit genau jetzt: nichts", 2, nichts, bus=[knopf(10, voll(T0S + 10))])

    def c_voll(s):
        return len(dienste(s, "input_datetime.set_datetime")) == 1 and len(logs(s)) == 1, f"Spur {s.spur}"
    add("6 Heute nicht, Prüfzeit in 1 s: ausgesetzt", 2, c_voll, bus=[knopf(10, voll(T0S + 11))])
    add("7 Heute nicht, Prüfzeit in genau 12 h: ausgesetzt", 2, c_voll, bus=[knopf(10, voll(T0S + 10 + 12 * STD))])
    add("8 Heute nicht, Prüfzeit in 12 h + 1 s: nichts", 2, nichts, bus=[knopf(10, voll(T0S + 11 + 12 * STD))])

    def c9(s):
        return not dienste(s) and len(logs(s, "Vollladen um 19:00 ausgesetzt", "Full charge at 19:00 skipped")) == 1, f"Spur {s.spur}"
    add("9 schon länger ausgesetzt: nur Logbuch", 2, c9, bus=[knopf(10, voll(P))], skip=P + 60)
    add("10 ausgesetzt bis Prüfzeit + 59 s: neu setzen", 2, c_voll, bus=[knopf(10, voll(P))], skip=P + 59)
    add("11 ausgesetzt bis Prüfzeit + 2 Tage: nur Logbuch", 2, c9, bus=[knopf(10, voll(P))], skip=P + 2 * TAG)

    def c12(s):
        return [d["timestamp"] for _, d in dienste(s)] == [P + 60, P + 3660], f"Spur {s.spur}"
    add("12 zweimal Heute nicht (zweite Prüfzeit später): beide", 3, c12, bus=[knopf(10, voll(P)), knopf(70, voll(P + 3600))])

    def c13(s):
        return [d["timestamp"] for _, d in dienste(s)] == [P + 3660] and len(logs(s)) == 2, f"Spur {s.spur}"
    add("13 zweimal Heute nicht (zweite Prüfzeit früher): nur Logbuch", 3, c13,
        bus=[knopf(10, voll(P + 3600)), knopf(70, voll(P))])
    add("14 Heute nicht, Laden & Halten aus: trotzdem ausgesetzt", 2, c_voll, bus=[knopf(10, voll(P))], halten="off")

    # ---- „Jetzt beenden“ (Laden & Halten) ----
    def c20(s):
        return (dienste(s) == [("input_boolean.turn_off", {})] and s.st[HALTEN] == "off"
                and len(logs(s, "ausgeschaltet (Knopf „Jetzt beenden“ in der Meldung)",
                             "switched off (button “Stop now” in the notification)")) == 1), f"Spur {s.spur}"
    add("20 Jetzt beenden: Laden & Halten aus, Logbuch", 2, c20, bus=[knopf(10, halten(T0S - STD))])
    add("21 Jetzt beenden, Laden & Halten schon aus: nichts", 2, nichts, bus=[knopf(10, halten(T0S - STD))], halten="off")
    add("22 Jetzt beenden, Laden & Halten nicht lesbar: nichts", 2, nichts, bus=[knopf(10, halten(T0S - STD))], halten="unavailable")
    add("23 Jetzt beenden, Meldung vor genau 12 h: aus", 2, c20, bus=[knopf(10, halten(T0S + 10 - 12 * STD))])
    add("24 Jetzt beenden, Meldung vor 12 h + 1 s: nichts", 2, nichts, bus=[knopf(10, halten(T0S + 9 - 12 * STD))])
    add("25 Jetzt beenden, Zeit 60 s voraus: aus", 2, c20, bus=[knopf(10, halten(T0S + 70))])
    add("26 Jetzt beenden, Zeit 61 s voraus: nichts", 2, nichts, bus=[knopf(10, halten(T0S + 71))])
    add("27 Jetzt beenden von einer anderen Person: nichts", 2, nichts, bus=[knopf(10, halten(T0S), U_ANDERE)])
    add("28 Jetzt beenden ohne Benutzer: nichts", 2, nichts, bus=[knopf(10, halten(T0S), None)])

    def c29(s):
        return len(dienste(s, "input_boolean.turn_off")) == 2 and len(logs(s)) == 2, f"Spur {s.spur}"
    add("29 zweimal Jetzt beenden in derselben Sekunde: beide laufen (Bedingung beim Auslösen)", 2, c29,
        bus=[knopf(10, halten(T0S)), knopf(10, halten(T0S))])

    def c30(s):
        return len(dienste(s, "input_boolean.turn_off")) == 1 and len(logs(s)) == 1, f"Spur {s.spur}"
    add("30 zweimal Jetzt beenden nacheinander: nur der erste", 2, c30, bus=[knopf(10, halten(T0S)), knopf(12, halten(T0S))])

    # ---- welche Knöpfe, wer darf ----
    add("40 fremder Knopf: nichts", 2, nichts, bus=[knopf(10, "AKKU_ANDERES_1")])
    add("41 ohne action: nichts", 2, nichts, bus=[knopf(10, None)])
    add("42 action mit Text davor: nichts", 2, nichts, bus=[knopf(10, "X" + halten(T0S))])
    add("43 action mit Text danach: nichts", 2, nichts, bus=[knopf(10, halten(T0S) + "x")])
    add("44 Zeit keine Zahl: nichts", 2, nichts, bus=[knopf(10, "AKKU_HALTEN_BEENDEN_abc")])
    add("45 Kleinbuchstaben: nichts", 2, nichts, bus=[knopf(10, halten(T0S).lower())])
    add("46 action als Zahl: nichts", 2, nichts, bus=[knopf(10, 12345)])
    add("47 niemand eingetragen: nichts", 2, nichts, bus=[knopf(10, halten(T0S))], eingaben={"people": []})
    add("48 Person ohne Benutzer eingetragen: nichts", 2, nichts, bus=[knopf(10, halten(T0S), None)], eingaben={"people": [OHNE]})
    add("49 beide eingetragen: die andere darf", 2, c20, bus=[knopf(10, halten(T0S), U_ANDERE)], eingaben={"people": [ICH, ANDERE]})
    add("50 eingetragene Person fehlt: nichts", 2, nichts, bus=[knopf(10, halten(T0S))], eingaben={"people": ["person.weg"]})
    add("51 andere Ereignis-Daten dabei: zählt nur action", 2, c20, bus=[knopf(10, halten(T0S), tag="x", reply_text="y")])

    def c52(s):
        return len(dienste(s)) == 2 and s.st[HALTEN] == "off" and len(logs(s)) == 2, f"Spur {s.spur}"
    add("52 Heute nicht und Jetzt beenden kurz nacheinander", 2, c52, bus=[knopf(10, voll(P)), knopf(11, halten(T0S))])
    add("53 Benutzer-ID als andere Schreibweise: nichts", 2, nichts, bus=[knopf(10, halten(T0S), "U-ICH")])
    # aus der Fehlerprobe: nach der Zahl darf nichts mehr kommen (sonst zählt die letzte Zahl), Großbuchstaben genau so
    add("54 Heute nicht mit zwei Zeiten (…_P_P): nichts", 2, nichts, bus=[knopf(10, voll(P) + f"_{P}")])
    add("55 Jetzt beenden mit zwei Zeiten (…_T_T): nichts", 2, nichts, bus=[knopf(10, halten(T0S) + f"_{T0S}")])
    add("56 Heute nicht in Kleinbuchstaben: nichts", 2, nichts, bus=[knopf(10, voll(P).lower())])

    def c_sichern(s):
        d = [(x[0], x[2]) for x in s.spur if x[1] == "dienst"]
        return [x[1] for x in d] == ["input_datetime.set_datetime", B.SICHERN] and d[0][0] == d[1][0], f"{d}"
    erste = next(x for x in R if x["name"].startswith("1 "))
    add("20 „Heute nicht“ gleich sichern (1.x B-251)", erste["minuten"], c_sichern, **erste["welt"])
    return R


# ---- Golden und Prüfung (wie winter_schonung_s1.py) ----
def lauf(aus, sz):
    w = Welt(aus, **sz["welt"])
    for _ in range(sz["minuten"] * 60):
        w.step()
    return w


def spur(w):
    return {"spur": [list(x) for x in w.spur], **w.ende()}


def golden(de, en):
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "szenarien": []}
    fehlt = 0
    for sz in szenarien():
        eintrag = {"name": sz["name"], "minuten": sz["minuten"], "welt": json.loads(json.dumps(sz["welt"]))}
        for sprache, pfad in (("de", de), ("en", en)):
            w = lauf(B.BlueprintAusfuehrer(pfad), sz)
            ok, msg = sz["check"](w)
            fehlt += not ok
            print(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}", flush=True)
            eintrag[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        out["szenarien"].append(eintrag)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(out['szenarien'])} Szenarien eingefroren, Erwartungen mit dem Blueprint verfehlt: {fehlt}")
    return fehlt == 0


def pruefen(laut=False):
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    liste = {sz["name"]: sz for sz in szenarien()}
    ok = gesamt = 0
    for eintrag in g["szenarien"]:
        sz = liste.get(eintrag["name"])
        if sz is None or json.loads(json.dumps(sz["welt"])) != eintrag["welt"] or sz["minuten"] != eintrag["minuten"]:
            print(f"VERALTET {eintrag['name']}: Szenario geändert – Golden neu erzeugen")
            gesamt += 2
            continue
        for sprache in ("de", "en"):
            gesamt += 1
            w = lauf(B.KernAusfuehrer(fabrik, sprache), sz)
            e_ok, msg = sz["check"](w)
            ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            soll = eintrag[sprache]
            if ist == soll and e_ok:
                ok += 1
                if laut:
                    print(f"ok  {sz['name']} [{sprache}]: {msg}")
                continue
            print(f"FEHLER {sz['name']} [{sprache}]" + ("" if e_ok else f" – Erwartung verfehlt: {msg}"))
            if ist["zustaende"] != soll["zustaende"]:
                print(f"   Zustände: Kern {ist['zustaende']}\n             Blueprint {soll['zustaende']}")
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
        sys.exit(0 if golden(sys.argv[2], sys.argv[3]) else 1)
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
