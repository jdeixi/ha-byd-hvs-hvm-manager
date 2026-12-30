"""S-1 für „Sanftes Netzladen“ (Baustein 3): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/netzladen_sanft_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/netzladen_sanft_s1.py pruefen [-v]

Die Welt: Start 15:30 (UTC) mitten in einer Netzladung (Akku-Modus „Laden aus Netz“, Steuermodus ``charge_from_grid``,
2.000 W). Der Wechselrichter übernimmt die Netz-Ladeleistung nach 1 s; ``haengt`` = er verliert sie still,
``modbus_verloren`` = Fehler. Die Akku-Steuerung ist nachgebildet, soweit sie die Netz-Ladeleistung schreibt: beim
Wechsel auf „Laden aus Netz“ (Steuermodus nach 1 s, Leistung nach 2 s), bei „Automatik“ (Steuermodus „auto“ nach 1 s)
und wenn sich ihre Leistung während der Ladung ändert (nach 1 s). Die höchste Zelle setzen die Szenarien; mit ``rate``
steigt sie je Sekunde um ``rate`` V je kW Netz-Ladeleistung, beim Senken der Leistung sackt sie um ``sag`` V je kW ab.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

NS = B.kern_laden("netzladen_sanft_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "netzladen_sanft.json"
U = B.U

ZMAX, ZNR, ZJM = "sensor.zelle_max", "sensor.zelle_nr", "sensor.zellen_je_modul"
STUFE, MERKER, WERTE = "input_select.akku_netzladen_sanft", "input_text.akku_netzladen_sanft_merker", "input_text.akku_netzladen_sanft_werte"
MODUS, LEISTUNG, ENDE = "input_select.akku_modus", "input_number.akku_ladeleistung", "input_datetime.akku_steuerung_ende"
STM, NETZ = "select.steuermodus", "number.netz_ladeleistung"
TUERME = "sensor.byd_towers"  # Vorgabe des Blueprints (ab 1.63.0); in allen Szenarien 2 Türme, wenn nicht anders gesetzt
LADEN, CFG = "Laden aus Netz", "charge_from_grid"
FR = (None, "fronius")
T0S = int(B.T0.timestamp())


def mk(s, p, alter=600):
    """Merker wie vom Blueprint geschrieben, ``alter`` Sekunden vor dem Start."""
    return json.dumps({"s": s, "p": p, "t": T0S - alter})


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _t(v):
    return v if isinstance(v, str) else str(float(v))


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        modus = k.get("modus", LADEN)
        werte = {ZMAX: k.get("zelle", "3.350"), ZNR: str(k.get("nr", 40)), ZJM: str(k.get("zellen", 32)),
                 STUFE: k.get("stufe", "Aktiv"), MERKER: k.get("merker", ""), WERTE: k.get("werte", ""), MODUS: modus,
                 LEISTUNG: _t(k.get("leistung", 2000)), STM: k.get("wr", CFG if modus == LADEN else "auto"),
                 NETZ: _t(k.get("netz", k.get("leistung", 2000))), TUERME: k.get("tuerme", "2")}
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        if k.get("ende", 10800) is not None:
            ts = B.T0.timestamp() + k.get("ende", 10800)
            self.set(ENDE, ts_text(ts), None, init=True)
            self.attrs[ENDE] = {"timestamp": ts}
        self.attrs[STM] = {"options": ["auto", "pv_charge_limit", CFG, "discharge_to_grid", "block_charging"]}
        if "netz_max" in k:  # 1.x B-151 (1.68.0): Höchstwert der Zahl „Netz-Ladeleistung“
            self.attrs[NETZ] = {"min": 0.0, "max": float(k["netz_max"])}
        self.rate, self.sag = float(k.get("rate", 0)), float(k.get("sag", 0))
        self.z = B._flt(self.st[ZMAX], None)
        self.letzt = B._flt(self.st[NETZ], None)
        self.haengt = bool(k.get("haengt", False))
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.steuerung = k.get("steuerung", True)

    def eingaben_vorgabe(self):
        return {"cell_max_entity": ZMAX, "cell_max_no_entity": ZNR, "cells_per_module_entity": ZJM, "stage_entity": STUFE,
                "memo_entity": MERKER, "values_entity": WERTE, "mode_entity": MODUS, "power_entity": LEISTUNG,
                "end_entity": ENDE, "storage_mode_entity": STM, "grid_charge_entity": NETZ, "towers_entity": TUERME}

    def physik(self):
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent=p[3])
        netz = B._flt(self.st[NETZ], None)
        if self.z is not None and (self.rate or self.sag):
            z = self.z
            if self.sag and netz is not None and self.letzt is not None and netz < self.letzt:
                z -= self.sag * (self.letzt - netz) / 1000
            if self.rate and netz is not None and self.st[MODUS] == LADEN and self.st[STM] == CFG:
                z += self.rate * netz / 1000
            self.z = z
            if f"{z:.3f}" != self.st[ZMAX]:
                self.set(ZMAX, f"{z:.3f}", None)
        self.letzt = netz

    def nach_zustand(self, e, old, new, user, parent):
        if e == ZMAX:
            self.z = B._flt(new, None)
        if not self.steuerung:
            return
        if e == MODUS and new == LADEN:
            self.pending.append((self.now + timedelta(seconds=1), STM, CFG, "steuerung"))
            p = B._flt(self.st[LEISTUNG], 2000)
            self.pending.append((self.now + timedelta(seconds=2), NETZ, str(float(round(p))), "steuerung"))
        elif e == MODUS and new == "Automatik":
            self.pending.append((self.now + timedelta(seconds=1), STM, "auto", "steuerung"))
        elif e == LEISTUNG and self.st[MODUS] == LADEN and B._flt(new, None) is not None:
            self.pending.append((self.now + timedelta(seconds=1), NETZ, str(float(round(float(new)))), "steuerung"))

    def _dienst(self, a, ent, data):
        if a == "number.set_value":
            assert ent == NETZ, f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return  # HA überspringt nicht verfügbare Entitäten ohne Fehler
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if not self.haengt:  # ``abweichung``: der Wechselrichter liest anders zurück (W)
                v = float(data["value"]) + float(self.kw.get("abweichung", 0))
                self.pending.append((self.now + timedelta(seconds=1), ent, str(v), "ns"))
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str) and len(data["value"]) <= 40, (ent, data)
            self.set(ent, data["value"], None, parent="ns")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = NS.SanftRollen(zelle_max=ZMAX, stufe=STUFE, merker=MERKER, modus=MODUS, leistung=LEISTUNG, steuermodus=STM, netz_leistung=NETZ,
                       ende=ENDE, werte=WERTE, zelle_nr=ZNR, zellen_je_modul=ZJM, tuerme=e.get("towers_entity", TUERME))
    return NS.NetzladenSanft(r, NS.SanftEinstellungen(
        opt_laden=e.get("option_charge", CFG), stufe1_spannung=e.get("stage1_voltage", 3.4), stufe1_leistung=e.get("stage1_power", 1200),
        stufe2_spannung=e.get("stage2_voltage", 3.41), stufe2_leistung=e.get("stage2_power", 600), hinweis_min=e.get("hint_minutes", 45),
        je_turm=e.get("per_tower", False),
        sprache=sprache))


def netz(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else t


def szenarien():  # noqa: C901
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    STUFEN = [(20, ZMAX, "3.400", None), (100, ZMAX, "3.410", None)]

    def c1(s):
        m = merker(s)
        return (netz(s) == [1200.0, 600.0] and s.st[NETZ] == "600.0" and m["s"] == 2 and m["p"] == 600
                and len(logs(s, "senkt", "lowers")) == 2), f"Netz {netz(s)}, Merker {m}, Logbuch {logs(s)}"
    add("1 Aktiv: Stufe 1, dann Stufe 2", 4, c1, ereignisse=STUFEN)

    def c2(s):
        m = merker(s)
        return (not netz(s) and m["s"] == 2 and len(logs(s, "würde senken", "would lower")) == 2), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("2 Nur beobachten: Logbuch und Merker, Leistung bleibt", 4, c2, stufe="Nur beobachten", ereignisse=STUFEN)

    def c3(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("3 Aus: nichts", 4, c3, stufe="Aus", ereignisse=STUFEN)

    def c4(s):
        return (netz(s) == [1200.0] and s.st[MERKER] == "" and s.st[STM] == "auto"), f"Merker {s.st[MERKER]!r}, Netz {netz(s)}"
    add("4 Ladung endet: Merker leeren", 4, c4, ereignisse=[(20, ZMAX, "3.400", None), (120, MODUS, "Automatik", U)])

    def c5(s):
        return (netz(s) == [1200.0, 1200.0] and s.st[NETZ] == "1200.0" and bool(logs(s, "stand auf 2500", "was 2500"))), \
            f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("5 Akku-Steuerung schreibt höher: wieder senken", 4, c5, ereignisse=[(20, ZMAX, "3.400", None), (150, LEISTUNG, "2500.0", U)])

    def c6(s):
        return (netz(s) == [1200.0, 2000.0] and s.st[MERKER] == "" and bool(logs(s, "(Akku-Steuerung)", "(battery control)"))), \
            f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("6 Aktiv → Aus während der Ladung: Leistung zurück, Merker leer", 4, c6,
        ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Aus", U)])

    def c7(s):
        return (netz(s) == [1200.0, 2000.0] and merker(s)["s"] == 1), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("7 Aktiv → Nur beobachten: Leistung zurück, Merker bleibt", 4, c7,
        ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Nur beobachten", U)])

    def c8(s):
        return (netz(s) == [1200.0] and bool(logs(s, "wieder 1200 W", "back to 1200 W"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("8 Nur beobachten → Aktiv: jetzt senken", 4, c8, stufe="Nur beobachten",
        ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Aktiv", U)])

    def c9(s):
        return (len(logs(s, "nicht auf 1200", "could not be set")) == 1 and len(netz(s)) == 3 and s.st[NETZ] == "2000.0"), \
            f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("9 Wechselrichter nimmt nicht an: einmal melden, der Takt still", 11, c9, haengt=True, ereignisse=[(20, ZMAX, "3.400", None)])

    def c10(s):
        return (bool(s.fehlversuche) and s.st[NETZ] == "1200.0" and bool(logs(s, "nicht auf 1200", "could not be set"))
                and bool(logs(s, "stand auf 2000", "was 2000"))), f"Fehlversuche {s.fehlversuche[:1]}, Logbuch {logs(s)}"
    add("10 Modbus-Fehler beim Senken: Fehlversuch, Meldung, der Takt schafft es", 6, c10, modbus_verloren=[(45, 90)],
        ereignisse=[(20, ZMAX, "3.400", None)])

    def c11(s):
        return (not netz(s) and bool(logs(s, "schon nicht höher", "not higher anyway")) and merker(s)["p"] == 1000), \
            f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("11 Leistung der Steuerung unter der Stufe: nur vermerken", 3, c11, leistung=1000, ereignisse=[(20, ZMAX, "3.400", None)])

    def c12(s):
        lg = logs(s)
        return (len(lg) == 2 and ("30 min" in lg[0]) and "min" not in lg[1].split("V")[-1]), f"Logbuch {lg}"
    add("12 Hinweis bei knapper Höchstdauer (nur bei Stufe 1, gerundet)", 4, c12, ende=1826, ereignisse=STUFEN)

    def c13(s):
        return (not logs(s, "Achtung", "Note:")), f"Logbuch {logs(s)}"
    add("13 Hinweis aus über die Feineinstellungen (m: 0), Ende vorbei", 3, c13, ende=-600, werte='{"m": 0}', ereignisse=[(20, ZMAX, "3.400", None)])

    def c13b(s):
        return (bool(logs(s, "Achtung", "Note:"))), f"Logbuch {logs(s)}"
    add("13b Hinweis über die Eingabe (60 min) bei 50 min Rest", 3, c13b, ende=3000, eingaben={"hint_minutes": 60},
        ereignisse=[(20, ZMAX, "3.400", None)])

    def c14(s):
        return netz(s) == [1500.0], f"Netz {netz(s)}"
    add("14 Feineinstellungen: früher und mit mehr Leistung", 3, c14, werte='{"u": 3.38, "p": 1500}', ereignisse=[(20, ZMAX, "3.385", None)])

    def c15(s):
        return (netz(s) == [100.0] and bool(logs(s, "100 W ist schon", "100 W is not"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("15 Feineinstellungen außerhalb des Bereichs: begrenzt", 4, c15, werte='{"u": 3.0, "p": 50, "q": "700", "v": 9}',
        ereignisse=[(20, ZMAX, "3.360", None), (100, ZMAX, "3.560", None)])

    def c16(s):
        return netz(s) == [1200.0], f"Netz {netz(s)}"
    add("16 Feineinstellungen kein JSON: die Eingaben gelten", 3, c16, werte="{kaputt", ereignisse=[(20, ZMAX, "3.400", None)])

    def c16b(s):
        return netz(s) == [1300.0, 700.0], f"Netz {netz(s)}"
    add("16b Eingaben statt Vorgaben (Stufen 3,39/3,40 V, 1300/700 W)", 4, c16b,
        eingaben={"stage1_voltage": 3.39, "stage1_power": 1300, "stage2_voltage": 3.4, "stage2_power": 700},
        ereignisse=[(20, ZMAX, "3.390", None), (100, ZMAX, "3.400", None)])

    def c17(s):
        return (netz(s) == [1200.0] and merker(s)["t"] > T0S and len(logs(s)) == 1), f"Merker {s.st[MERKER]}, Logbuch {logs(s)}"
    add("17 Merker älter als ein Tag zählt nicht", 6, c17, merker=mk(1, 1200, 90000), ereignisse=[(20, ZMAX, "3.400", None)])

    def c17b(s):
        return (netz(s) == [1200.0] and bool(logs(s, "wieder 1200", "back to 1200"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("17b Merker von heute: der Takt senkt wieder", 6, c17b, merker=mk(1, 1200, 3600), zelle="3.300")

    def c18(s):
        return (bool(s.errors) and not netz(s)), f"Abbrüche {s.errors[:1]}"
    add("18 Merker kein JSON: der Lauf endet mit Fehler", 6, c18, merker="{kaputt")

    def c19(s):
        return (netz(s) == [1200.0] and bool(logs(s, "– V"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("19 Zelle nicht verfügbar, Merker Stufe 1: weiter gesenkt", 6, c19, zelle="unavailable", merker=mk(1, 1200))

    def c20(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("20 Zelle unplausibel (4,5 V): keine Stufe", 6, c20, ereignisse=[(20, ZMAX, "4.500", None)])

    def c21(s):
        return (netz(s) == [1200.0] and bool(logs(s, "wieder 1200", "back to 1200"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("21 Neustart während der Ladung, Wechselrichter wieder auf 2000 W: senken", 2, c21, merker=mk(1, 1200), zelle="3.380",
        neustart=[30])

    def c22(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("22 Neustart mit Nur beobachten: nichts zurückzustellen", 2, c22, stufe="Nur beobachten", merker=mk(1, 1200), neustart=[30])

    def c23(s):
        return (netz(s) == [2000.0] and s.st[MERKER] == ""), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("23 Neustart mit Aus, Leistung noch gesenkt: zurück", 2, c23, stufe="Aus", merker=mk(1, 1200), netz=1200, neustart=[30])

    def c24(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("24 Steuermodus nicht charge_from_grid: keine Stufe", 6, c24, wr="auto", steuerung=False, ereignisse=[(20, ZMAX, "3.400", None)])

    def c25(s):
        return (netz(s) == [1200.0] and len(logs(s)) == 1), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("25 HA aus während der 30 s: der Neustart erkennt die Stufe", 4, c25, ha_aus=[(30, 60)], ereignisse=[(20, ZMAX, "3.400", None)])

    def c26(s):
        return (netz(s) == [600.0] and len(logs(s)) == 1 and merker(s)["s"] == 2), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("26 Beide Stufen zugleich: direkt Stufe 2", 3, c26, ereignisse=[(20, ZMAX, "3.420", None)])

    def c27(s):
        return (netz(s) == [1200.0] and s.st[ZMAX] == "3.389"), f"Netz {netz(s)}, Zelle {s.st[ZMAX]}"
    add("27 Zelle sackt nach dem Senken ab: Stufe bleibt", 6, c27, sag=0.02, ereignisse=[(20, ZMAX, "3.405", None)])

    def c28(s):
        return netz(s) == [1200.0], f"Netz {netz(s)}"
    add("28 Leistung der Steuerung unbekannt: die Stufe gilt", 3, c28, leistung="unknown", netz=2000, ereignisse=[(20, ZMAX, "3.400", None)])

    def c29(s):
        return (netz(s) == [1200.0] and s.st[NETZ] == "1000.0"), f"Netz {netz(s)}, steht {s.st[NETZ]}"
    add("29 Steuerung senkt selbst unter die Stufe: bleibt", 4, c29, ereignisse=[(20, ZMAX, "3.400", None), (150, LEISTUNG, "1000.0", U)])

    def c30(s):
        return (not netz(s) and bool(logs(s, "– W"))), f"Logbuch {logs(s)}"
    add("30 Netz-Ladeleistung nicht lesbar beim Erreichen (Zelle 48 bei 24 je Modul)", 3, c30, netz="unavailable", zellen=24, nr=48, ereignisse=[(20, ZMAX, "3.400", None)])

    def c31(s):
        return s.st[MERKER] == "", f"Merker {s.st[MERKER]!r}"
    add("31 Stufe auf Aus ohne Ladung: Merker leeren", 2, c31, modus="Automatik", merker=mk(2, 600), ereignisse=[(30, STUFE, "Aus", U)])

    def c32(s):
        return (len(logs(s)) == 1 and not logs(s, "Achtung", "Note:")), f"Logbuch {logs(s)}"
    add("32 Ende der Steuerung unbekannt: kein Hinweis", 3, c32, ende=None, ereignisse=[(20, ZMAX, "3.400", None)])

    def c33(s):
        return netz(s) == [600.0], f"Netz {netz(s)}"
    add("33 Stufe 2 unter Stufe 1 (Feineinstellungen)", 3, c33, werte='{"v": 3.36, "u": 3.45}', ereignisse=[(20, ZMAX, "3.400", None)])

    def c34(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("34 Akku-Modus Entladen: nichts", 6, c34, modus="Entladen", wr="discharge_to_grid", zelle="3.420")

    def c35(s):
        return (netz(s) == [1200.0, 1200.0] and len(logs(s)) == 2), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("35 Zwei Ladungen: der Merker ist dazwischen leer", 6, c35,
        ereignisse=[(20, ZMAX, "3.400", None), (120, MODUS, "Automatik", U), (125, ZMAX, "3.300", None),
                    (200, MODUS, LADEN, U), (260, ZMAX, "3.400", None)])

    def c36(s):
        return (netz(s) == [1200.0, 900.0] and bool(logs(s, "wieder 900", "back to 900"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("36 Feineinstellung ändert sich während der Ladung: der Takt nimmt sie", 6, c36,
        ereignisse=[(20, ZMAX, "3.400", None), (150, WERTE, '{"p": 900}', U)])

    def c37(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("37 Takt ohne Stufe: nichts", 11, c37)

    def c38(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("38 Stufe auf Aktiv ohne Ladung: nichts", 2, c38, modus="Automatik", stufe="Aus", ereignisse=[(30, STUFE, "Aktiv", U)])

    def c39(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("39 Merker mit Stufe 5 (fremd): nichts", 6, c39, merker=mk(5, 100))

    def c40(s):
        return (netz(s) == [600.0] and bool(logs(s, "wieder 600", "back to 600"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("40 Merker mit Stufe als Text", 6, c40, merker=json.dumps({"s": "2", "p": 600, "t": T0S - 60}))

    def c41(s):
        return (netz(s) == [1200.0] and s.st[MERKER] == ""), f"Merker {s.st[MERKER]!r}"
    add("41 Steuermodus von außen auf auto: Merker leer", 4, c41, ereignisse=[(20, ZMAX, "3.400", None), (150, STM, "auto", FR)])

    def c42(s):
        return (netz(s) == [1200.0, 600.0]), f"Netz {netz(s)}, Zelle {s.st[ZMAX]}"
    add("42 Zelle steigt mit der Leistung, sackt beim Senken ab", 12, c42, zelle="3.380", rate=0.00005, sag=0.01)

    def c43(s):
        return (netz(s) == [1200.0] and s.st[NETZ] == "1200.0" and len(logs(s)) == 1), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("43 Steuerung schreibt kurz nach dem Senken die alte Leistung: queued", 3, c43,
        ereignisse=[(20, ZMAX, "3.400", None), (50, NETZ, "2000.0", (None, "steuerung"))])

    def c44(s):
        return (netz(s) == [1200.0] and merker(s)["s"] == 1), f"Netz {netz(s)}, Merker {s.st[MERKER]}"
    add("44 Zelle fällt vor Ablauf der 30 s zurück: erst beim zweiten Mal", 4, c44,
        ereignisse=[(20, ZMAX, "3.400", None), (40, ZMAX, "3.390", None), (60, ZMAX, "3.401", None)])

    def c45(s):
        return (netz(s) == [1200.0] and merker(s)["s"] == 1 and len(logs(s)) == 2), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("45 Nur beobachten, dann Aktiv, dann Netz-Ladeleistung nicht verfügbar", 4, c45, stufe="Nur beobachten",
        ereignisse=[(20, ZMAX, "3.400", None), (60, STUFE, "Aktiv", U), (100, NETZ, "unavailable", FR), (101, ZMAX, "3.380", None)])

    def c46(s):
        return (netz(s) == [1200.0] and s.st[NETZ] == "1215.0" and len(logs(s)) == 1), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("46 Wechselrichter liest 15 W mehr zurück: innerhalb der Toleranz", 11, c46, abweichung=15, ereignisse=[(20, ZMAX, "3.400", None)])

    def c47(s):
        return netz(s) == [1200.0], f"Netz {netz(s)}"
    add("47 Stufe 2 über 3,55 V begrenzt: 3,52 V bleibt Stufe 1", 3, c47, werte='{"v": 9}', ereignisse=[(20, ZMAX, "3.520", None)])

    def c48(s):
        return len(logs(s, "nicht auf", "could not")) == 1, f"Logbuch {logs(s)}"
    add("48 Stufe 2 begrenzt, Wechselrichter hängt: keine zweite Meldung", 6, c48, haengt=True, werte='{"v": 9}',
        ereignisse=[(20, ZMAX, "3.400", None), (200, ZMAX, "3.520", None)])

    def c49(s):
        return netz(s) == [1200.0], f"Netz {netz(s)}"
    add("49 Beide Stufen über dem Bereich: Stufe 1 bei 3,50 V", 3, c49, werte='{"u": 9, "v": 9}', ereignisse=[(20, ZMAX, "3.520", None)])

    def c50(s):
        return (not netz(s) and s.st[MERKER] == ""), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("50 Neustart mit Aus, Leistung nicht die gemerkte: nicht anfassen", 2, c50, stufe="Aus", merker=mk(1, 1200), netz=2000,
        leistung=2500, neustart=[30])

    def c51(s):
        return (not netz(s) and s.st[MERKER] == ""), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("51 Neustart mit Aus, Leistung der Steuerung nicht höher: nicht anfassen", 2, c51, stufe="Aus", merker=mk(1, 1000), netz=1000,
        leistung=1000, neustart=[30])

    def c52(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("52 Stufen-Helfer nicht verfügbar: nichts", 3, c52, stufe="unavailable", ereignisse=[(20, ZMAX, "3.400", None)])

    def c53(s):
        return (not netz(s) and bool(logs(s, "1210 W ist schon", "1210 W is not"))), f"Logbuch {logs(s)}"
    add("53 Leistung knapp über der Stufe (10 W): nur vermerken", 3, c53, leistung=1210, ereignisse=[(20, ZMAX, "3.400", None)])

    def c54(s):
        return bool(logs(s, "in 0 min")), f"Logbuch {logs(s)}"
    add("54 Höchstdauer schon vorbei: Hinweis „0 min“", 3, c54, ende=-600, ereignisse=[(20, ZMAX, "3.400", None)])

    def c55(s):
        return netz(s) == [1151.0], f"Netz {netz(s)}"
    add("55 Leistung der Steuerung mit Nachkommastelle: gerundet geschrieben", 3, c55, leistung=1150.6, netz=2000,
        ereignisse=[(20, ZMAX, "3.400", None)])

    def c56(s):
        return (bool(s.fehlversuche) and s.st[MERKER] == "" and bool(logs(s, "(Akku-Steuerung)", "(battery control)"))), \
            f"Fehlversuche {s.fehlversuche[:1]}, Merker {s.st[MERKER]!r}"
    add("56 Aus während der Ladung, Modbus-Fehler beim Zurückstellen", 4, c56, modbus_verloren=[(115, 130)],
        ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Aus", U)])

    def c57(s):
        return (netz(s) == [1200.0] and bool(logs(s, "– V"))), f"Netz {netz(s)}, Logbuch {logs(s)}"
    add("57 Zelle „nan“, Merker Stufe 1", 6, c57, zelle="nan", merker=mk(1, 1200))

    # ---- Leistung je Turm (1.x 1.63.0, Z-070): Akku-Steuerung lädt mit 5 kW ----
    def stufen(*soll):
        def c(s):
            return netz(s) == list(soll), f"Netz {netz(s)}, Logbuch {logs(s)}"
        return c
    G = {"leistung": 5000, "netz": 5000, "ereignisse": STUFEN}
    add("58 je Turm (Karte, t = 1), 2 Türme: 2400 W, dann 1200 W", 4, stufen(2400.0, 1200.0), werte='{"t": 1}', **G)
    add("59 je Turm (Eingabe), 2 Türme: 2400 W, dann 1200 W", 4, stufen(2400.0, 1200.0), eingaben={"per_tower": True}, **G)
    add("60 Eingabe je Turm, Karte t = 0: wie bisher", 4, stufen(1200.0, 600.0), eingaben={"per_tower": True}, werte='{"t": 0}', **G)
    # 1.x 1.79.0 (B-238): Anzahl kurz nicht lesbar – eine neue Stufe wartet, eine erreichte rechnet mit der Anzahl aus dem Merker weiter
    T1 = '{"t": 1}'
    H = {"leistung": 5000, "netz": 5000}
    add("61 je Turm, Anzahl kurz nicht verfügbar: wartet", 14, stufen(), werte=T1, tuerme="unavailable", **G)
    add("61b … nach 15 Minuten: ein Turm", 16, stufen(600.0), werte=T1, tuerme="unavailable", **G)
    add("61c … Anzahl kommt vorher wieder: der Takt holt es nach", 11, stufen(1200.0), werte=T1, tuerme="unavailable", leistung=5000,
        netz=5000, ereignisse=[*STUFEN, (400, TUERME, "2", None)])
    add("61d Anzahl fällt nach Stufe 1 weg: Stufe 2 mit den zwei Türmen aus dem Merker", 21, stufen(2400.0, 1200.0), werte=T1, **H,
        ereignisse=[STUFEN[0], (60, TUERME, "unavailable", None), STUFEN[1]])
    add("61e … auch, wenn sie schon über 15 Minuten weg ist", 21, stufen(2400.0, 1200.0), werte=T1, **H,
        ereignisse=[STUFEN[0], (60, TUERME, "unavailable", None), (1100, ZMAX, "3.410", None)])
    add("61f Merker von 1.78.1 (ohne n), Anzahl kurz weg: Stufe 2 wartet, Stufe 1 gilt mit einem Turm", 6, stufen(1200.0), werte=T1, **H,
        tuerme="unavailable", zelle="3.410", merker=mk(1, 1200))
    add("61g … nach 15 Minuten: Stufe 2 mit einem Turm", 16, stufen(1200.0, 600.0), werte=T1, **H, tuerme="unavailable", zelle="3.410",
        merker=mk(1, 1200))
    add("61h Merker mit n = 7: zählt als ein Turm", 6, stufen(600.0), werte=T1, **H, tuerme="unavailable", zelle="3.410",
        merker=json.dumps({**json.loads(mk(1, 1200)), "n": 7}))
    add("61i den Sensor gibt es nicht: gleich ein Turm", 4, stufen(1200.0, 600.0), werte=T1, eingaben={"towers_entity": "sensor.fehlt"}, **G)
    add("61j ohne „je Turm“ zählt die Anzahl nicht: wartet nie", 4, stufen(1200.0, 600.0), tuerme="unavailable", **G)
    add("61k Anzahl lesbar, Merker nennt eine andere: die lesbare gilt", 4, stufen(1800.0), werte=T1, **H, tuerme="3", zelle="3.410",
        merker=json.dumps({**json.loads(mk(1, 1200)), "n": 2}))
    add("61n Merker von vorgestern mit n = 2: zählt nicht, nach 15 Minuten ein Turm", 16, stufen(1200.0), werte=T1, **H, tuerme="unavailable",
        zelle="3.400", merker=json.dumps({"s": 1, "p": 2400, "t": int(B.T0.timestamp()) - 90000, "n": 2}))
    add("61m Ladung vorbei, während die Anzahl kurz fehlt: Merker leeren", 6, lambda s: (s.st[MERKER] == "" and not netz(s), f"{s.st[MERKER]!r}"),
        werte=T1, **H, tuerme="unavailable", merker=mk(1, 1200), modus="Automatik")
    add("62 je Turm, Anzahl 5: ein Turm", 4, stufen(1200.0, 600.0), werte='{"t": 1}', tuerme="5", **G)
    add("63 je Turm, 2 Türme, Stufe 1 50 W: erst mindestens 100 W, dann mal 2 (Stufe 2 mit 1200 W senkt nicht mehr)", 4, stufen(200.0),
        werte='{"t": 1, "p": 50}', **G)
    add("64 je Turm als Text „1“, Anzahl „3.0“: 3600 W, dann 1800 W", 4, stufen(3600.0, 1800.0), werte='{"t": "1"}', tuerme="3.0",
        **G)
    add("65 t = true (keine Zahl): die Eingabe gilt (aus)", 4, stufen(1200.0, 600.0), werte='{"t": true}', **G)
    add("65b je Turm, Anzahl „2.5“: abgeschnitten auf 2 Türme", 4, stufen(2400.0, 1200.0), werte='{"t": 1}', tuerme="2.5", **G)
    add("66 je Turm, 4 Türme, Stufe 1 2000 W: 8000 W senkt die 5 kW nicht, erst Stufe 2 mit 2400 W", 4, stufen(2400.0),
        werte='{"t": 1, "p": 2000}', tuerme="4", **G)

    # 1.x B-151 (1.68.0): Zurückstellen höchstens auf den Höchstwert der Zahl (kleinere Akkus)
    def c67(s):
        return (netz(s) == [1200.0, 1600.0] and s.st[MERKER] == ""), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("67 Aktiv → Aus, Höchstwert der Zahl 1600 W unter den 2000 W der Akku-Steuerung: 1600 W zurück", 4, c67,
        netz_max=1600, ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Aus", U)])

    def c68(s):
        return (netz(s) == [1200.0, 2000.0] and s.st[MERKER] == ""), f"Netz {netz(s)}, Merker {s.st[MERKER]!r}"
    add("68 Aktiv → Aus, Höchstwert der Zahl 5000 W über den 2000 W: 2000 W zurück", 4, c68,
        netz_max=5000, ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, "Aus", U)])

    # 1.x 1.75.0 (B-208): Der englische Text nennt die Stufe englisch, wie die Karte
    def c_stufe(de, en):
        def c(s):
            return (netz(s) == [1200.0, 2000.0] and len(logs(s, f"Stufe „{de}“ · Netz-Ladeleistung wieder 2000 W (Akku-Steuerung)",
                                                             f"Stage “{en}” · grid charge power back to 2000 W (battery control)")) == 1), \
                f"Netz {netz(s)}, Logbuch {logs(s)}"
        return c
    for nr, de, en in (("69", "Aus", "Off"), ("70", "Nur beobachten", "Observe"), ("71", "unavailable", "unavailable")):
        add(f"{nr} Aktiv → {de} während der Ladung: englisch “{en}”", 4, c_stufe(de, en),
            ereignisse=[(20, ZMAX, "3.400", None), (120, STUFE, de, U)])

    # ---- 1.x 1.79.6 (B-265): Steuermodus während der Ladung kurz nicht lesbar – das ist nicht ihr Ende ----
    EIN, SACKT = (20, ZMAX, "3.400", None), (60, ZMAX, "3.390", None)  # die Zelle sackt: Eine vergessene Stufe käme nicht wieder

    def weg(s, wie="unavailable"):
        return [(s, STM, wie, FR), (s, NETZ, wie, FR)]

    def da(s, w="1200.0"):
        return [(s, NETZ, w, FR), (s, STM, CFG, FR)]

    def c72(soll, s_=1, zeilen=None):
        def c(s):
            m = merker(s)
            return (netz(s) == soll and (m["s"] if isinstance(m, dict) else 0) == s_ and (zeilen is None or len(logs(s)) == zeilen)), \
                f"Netz {netz(s)}, Merker {m}, Logbuch {logs(s)}"
        return c
    for nr, wie in (("72", "unavailable"), ("72b", "unknown")):
        add(f"{nr} Steuermodus 1 min „{wie}“: die Stufe bleibt gemerkt", 11, c72([1200.0], zeilen=1), ereignisse=[EIN, SACKT, *weg(120, wie), *da(180)])
        add(f"{nr}x … danach „Aus“: Leistung kommt zurück", 11, c72([1200.0, 2000.0], 0), ereignisse=[EIN, SACKT, *weg(120, wie), *da(180), (400, STUFE, "Aus", U)])
    add("72c … danach „Nur beobachten“: Leistung kommt zurück", 11, c72([1200.0, 2000.0]),
        ereignisse=[EIN, SACKT, *weg(120), *da(180), (400, STUFE, "Nur beobachten", U)])
    add("72d … über zwei Takte weg, danach „Aus“", 21, c72([1200.0, 2000.0], 0), ereignisse=[EIN, SACKT, *weg(120), *da(840), (1000, STUFE, "Aus", U)])
    for nr, ziel, s_ in (("73", "Aus", 0), ("74", "Nur beobachten", 1)):
        add(f"{nr} „{ziel}“, während der Steuermodus fehlt: kommt zurück, sobald er da ist", 6, c72([1200.0, 2000.0], s_),
            ereignisse=[EIN, SACKT, *weg(120), (150, STUFE, ziel, U), *da(180)])
        add(f"{nr}b … die Leistung kommt erst 20 s nach dem Steuermodus", 6, c72([1200.0, 2000.0], s_),
            ereignisse=[EIN, SACKT, *weg(120), (150, STUFE, ziel, U), (180, STM, CFG, FR), (200, NETZ, "1200.0", FR)])
        add(f"{nr}c … oder gar nicht: nach einer Minute ohne zu schreiben", 6, c72([1200.0], s_),
            ereignisse=[EIN, SACKT, *weg(120), (150, STUFE, ziel, U), (180, STM, CFG, FR)])
    add("74d „Nur beobachten“ genau 10 s nach dem Ausfall: gilt noch als Neustart, nichts", 6, c72([1200.0]),
        ereignisse=[EIN, SACKT, *weg(120), (130, STUFE, "Nur beobachten", U), *da(180)])
    add("74e … 11 s danach: kommt zurück", 6, c72([1200.0, 2000.0]),
        ereignisse=[EIN, SACKT, *weg(120), (131, STUFE, "Nur beobachten", U), *da(180)])
    add("75 Ladung endet im Ausfall: Merker leer, nächste Ladung ohne Stufe", 11, c72([1200.0], 0),
        ereignisse=[EIN, SACKT, *weg(120), (150, MODUS, "Automatik", U), (400, MODUS, LADEN, U)])
    add("76 Steuermodus geht auf „auto“: Merker leer wie bisher", 6, c72([1200.0], 0), ereignisse=[EIN, SACKT, (120, STM, "auto", FR)])
    add("77 Nur beobachten, von Hand 1200 W, Ausfall: schreibt nichts", 11, c72([], zeilen=1), stufe="Nur beobachten",
        ereignisse=[EIN, SACKT, (90, NETZ, "1200.0", U), *weg(120), *da(180)])
    add("77b … nach dem Merker von vorher, der Steuermodus war „unknown“", 6, c72([], zeilen=0), stufe="Nur beobachten", merker=mk(1, 1200), netz=1200,
        zelle="3.390", ereignisse=[(1, STM, "unknown", FR), (60, STM, CFG, FR)])
    add("77d … Home Assistant startet neu, der Wechselrichter kommt eine Minute später: schreibt nichts", 6, c72([], zeilen=0), stufe="Nur beobachten",
        merker=mk(1, 1200), netz=1200, zelle="3.390", ereignisse=[(100, STM, "unavailable", FR), (180, STM, CFG, FR)], ha_aus=[[110, 120]])
    add("77e … dieselbe Stufe „Aus“: kommt zurück", 6, c72([2000.0], 0), stufe="Aus", merker=mk(1, 1200), netz=1200, zelle="3.390",
        ereignisse=[(100, STM, "unavailable", FR), (180, STM, CFG, FR)], ha_aus=[[110, 120]])
    add("77f Stufe war 5 s nicht verfügbar und kommt als „Nur beobachten“ wieder: Das ist eine Umstellung", 4, c72([2000.0]), stufe="unavailable",
        merker=mk(1, 1200), netz=1200, zelle="3.390", ereignisse=[(5, STUFE, "Nur beobachten", None)])
    add("77c … Steuermodus wechselt von „auto“: jemand hat umgestellt", 6, c72([2000.0]), stufe="Nur beobachten", merker=mk(1, 1200), netz=1200,
        zelle="3.390", ereignisse=[(1, STM, "unavailable", FR), (2, STM, "auto", FR), (10, MERKER, mk(1, 1200), None), (12, STM, CFG, FR)])
    return R


# ---- Golden und Prüfung (wie lade_bremse_s1.py) ----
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
