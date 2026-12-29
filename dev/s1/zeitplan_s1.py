"""S-1 für den „Zeitplan“ (Baustein 3): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/zeitplan_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/zeitplan_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Akku-Modus „Automatik“, Ladestand 40 %, Ziel 80 %, Laden & Halten aus. Laden &
Halten ist nachgebildet, soweit der Zeitplan es sieht: Schalter an → nach 2 s ist die Notstromreserve gemerkt
(„Reserve vorher“ 7); zu „Halten bis“ geht der Schalter aus, 5 s danach ist die Reserve zurück („Reserve vorher“ 0).
``lh=False``: Laden & Halten läuft nicht (nichts beendet es). Die Zeiten der Karte setzen die Szenarien. Den Merker „hält
über Entladesperre“ gibt es nur, wo ein Szenario ihn nennt (``sperre``).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

ZP = B.kern_laden("zeitplan_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "zeitplan.json"
U = B.U

RES, SOC = "number.notstromreserve", "sensor.ladestand"
STUFE, PLAN, MERKER = "input_select.akku_zeitplan", "input_text.akku_zeitplan_zeiten", "input_text.akku_zeitplan_merker"
HALTEN, BIS, VORHER = "input_boolean.akku_laden_halten", "input_datetime.akku_halten_bis", "input_number.akku_halten_reserve_vorher"
ZIEL, MODUS = "input_number.akku_ziel_ladestand", "input_select.akku_modus"
V_STUFE, V_ZULETZT, V_TAGE = "input_select.akku_vollladen", "input_datetime.akku_zuletzt_voll", "input_number.akku_vollladen_tage"
V_WERTE, V_AUSSETZEN = "input_text.akku_vollladen_werte", "input_datetime.akku_vollladen_aussetzen"
V_MERKER = "input_text.akku_vollladen_merker"
SPERRE = "input_boolean.akku_halten_sperre_eingriff"
T0S = int(B.T0.timestamp())
TAG = 86400


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def um(hhmm, tage=0):
    """Zeitstempel heute (Tag von T0) um hh:mm, ``tage`` später."""
    h, m = (int(x) for x in hhmm.split(":"))
    return int(B.T0.replace(hour=h, minute=m, second=0).timestamp()) + tage * TAG


def mk(t, e, s, **x):
    """Merker wie vom Blueprint geschrieben."""
    return json.dumps({"t": t, "e": e, "s": s, **x}, separators=(",", ":"))


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        werte = {RES: k.get("reserve", "5.0"), SOC: k.get("soc", "40.0"), STUFE: k.get("stufe", "Aktiv"), PLAN: k.get("plan", ""),
                 MERKER: k.get("merker", ""), HALTEN: k.get("halten", "off"), VORHER: k.get("vorher", "0.0"),
                 ZIEL: k.get("ziel", "80.0"), MODUS: k.get("modus", "Automatik"), V_STUFE: k.get("v_stufe", "Aus"),
                 V_TAGE: k.get("v_tage", "14.0"), V_WERTE: k.get("v_werte", ""),
                 V_MERKER: k.get("v_merker", "")}
        if "sperre" in k:
            werte[SPERRE] = k["sperre"]
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        self._zeit(BIS, k.get("bis", T0S - TAG), init=True)
        zv = k.get("v_zuletzt", T0S - 20 * TAG)
        if isinstance(zv, str):  # Text wie „2026-11-19 00:00:00“
            self.set(V_ZULETZT, zv, None, init=True, attrs={"timestamp": datetime.strptime(zv, "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc).timestamp()})
        else:
            self._zeit(V_ZULETZT, zv, init=True)
        self._zeit(V_AUSSETZEN, k.get("v_aussetzen", T0S - 30 * TAG), init=True)
        self.lh = k.get("lh", True)

    def _zeit(self, e, ts, init=False, parent=None):
        self.set(e, ts_text(ts), None, init=init, parent=parent, attrs={"timestamp": ts})

    def eingaben_vorgabe(self):
        return {"reserve_entity": RES, "soc_entity": SOC, "stage_entity": STUFE, "plan_entity": PLAN, "memo_entity": MERKER,
                "hold_entity": HALTEN, "until_entity": BIS, "before_entity": VORHER, "target_entity": ZIEL, "mode_entity": MODUS,
                "full_stage_entity": V_STUFE, "full_last_entity": V_ZULETZT, "full_days_entity": V_TAGE,
                "full_values_entity": V_WERTE, "full_skip_entity": V_AUSSETZEN,
                "full_memo_entity": V_MERKER, "block_marker_entity": SPERRE}

    def physik(self):
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent=p[3])
        if self.lh and self.st[HALTEN] == "on":  # Laden & Halten endet zu „Halten bis“
            ts = self.attrs.get(BIS, {}).get("timestamp")
            if ts is not None and self.now.timestamp() >= ts:
                self.set(HALTEN, "off", None, parent="lh")

    def nach_zustand(self, e, old, new, user, parent):
        if not self.lh or e != HALTEN:
            return
        if new == "on":
            self.pending.append((self.now + timedelta(seconds=2), VORHER, "7.0", "lh"))
        elif new == "off":
            self.pending.append((self.now + timedelta(seconds=5), VORHER, "0.0", "lh"))

    def _dienst(self, a, ent, data):
        if a == "input_number.set_value":
            assert ent == ZIEL, (a, ent)
            self.set(ent, str(float(data["value"])), None, parent="zp")
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str), (ent, data)
            self.set(ent, data["value"], None, parent="zp")
        elif a == "input_datetime.set_datetime":
            assert ent == BIS, (a, ent)
            self._zeit(ent, int(data["timestamp"]), parent="zp")
        elif a == "input_boolean.turn_on":
            assert ent == HALTEN, (a, ent)
            self.set(ent, "on", None, parent="zp")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = ZP.ZeitplanRollen(reserve=RES, soc=SOC, stufe=STUFE, plan=PLAN, merker=MERKER, halten=HALTEN, bis=BIS, vorher=VORHER,
                          ziel=ZIEL, modus=MODUS, voll_stufe=V_STUFE, voll_zuletzt=V_ZULETZT, voll_tage=V_TAGE,
                          voll_werte=V_WERTE, voll_aussetzen=V_AUSSETZEN,
                          voll_merker=V_MERKER, sperre=e.get("block_marker_entity", SPERRE) or None)
    return ZP.Zeitplan(r, ZP.ZeitplanEinstellungen(pruefzeit=e.get("full_check_time", "01:00:00"),
                                                     neuer_versuch=e.get("full_retry_days", 3), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    return [(x[2], x[4]) for x in s.spur if x[1] == "dienst" and (a is None or x[2] == a)]


def an(s):
    """Wie oft der Zeitplan Laden & Halten gestartet hat."""
    return len(dienste(s, "input_boolean.turn_on"))


def szenarien():  # noqa: C901
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    ALLE = "1234567"
    F1 = f"15:32-16:30 60 {ALLE}"

    def c1(s):
        m = merker(s)
        return (an(s) == 1 and s.st[ZIEL] == "80.0" and m["s"] == "fertig" and m["t"] == um("15:32") and m["e"] == um("16:30")
                and len(logs(s, "lädt bis 60 % und hält bis 16:30 (Ladestand 40 %)", "charges to 60 % and holds until 16:30")) == 1
                and len(logs(s, "Ziel wieder 80 %", "target back to 80 %")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("1 Aktiv: startet, hält bis zum Ende, Ziel zurück", 63, c1, plan=F1)

    def c2(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "beob" and m["w"] == "" and len(logs(s, "nur beobachtet", "observed only")) == 1
                and s.st[HALTEN] == "off"), f"Merker {m}, Logbuch {logs(s)}"
    add("2 Nur beobachten: Merker und Logbuch, sonst nichts", 8, c2, plan=F1, stufe="Nur beobachten")

    def c3(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("3 Aus: nichts", 8, c3, plan=F1, stufe="Aus")

    def c4(s):
        return (an(s) == 1 and s.st[ZIEL] == "62.0" and bool(logs(s, "hält bis 16:30 (Ladestand 63 %)", "holds until 16:30 (state of charge 63 %)"))), \
            f"Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("4 Nur halten („-“): Ziel = Ladestand abgeschnitten", 8, c4, plan=f"15:32-16:30 - {ALLE}", soc="62.7")

    def c5(s):
        return (an(s) == 1 and bool(logs(s, "hält 60 % bis", "holds 60 % until"))), f"Logbuch {logs(s)}"
    add("5 Ladestand schon über dem Ziel: „hält 60 %“", 8, c5, plan=F1, soc="59.6")

    def c6(s):
        return (an(s) == 1 and s.st[ZIEL] == "100.0"), f"Ziel {s.st[ZIEL]}"
    add("6 Ziel 120: höchstens 100", 8, c6, plan=f"15:32-16:30 120 {ALLE}")

    def c7(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "modus" and len(logs(s, "Akku-Modus ist „Laden aus Netz“",
                                                                                     "battery mode is “Charge from grid”")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("7 Akku-Modus nicht Automatik: setzt aus", 8, c7, plan=F1, modus="Laden aus Netz")

    def c8(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "halten"), f"Merker {m}, Logbuch {logs(s)}"
    add("8 Laden & Halten läuft schon (von Hand, lange): setzt aus", 8, c8, plan=F1, halten="on", vorher="7.0", bis=T0S + 3 * 3600)

    def c9(s):
        m = merker(s)
        return (an(s) == 1 and m["t"] == um("15:32") and s.st[ZIEL] == "60.0"), f"Merker {m}, Logbuch {logs(s)}"
    add("9 Laden & Halten endet gleich (< 5 min): warten, dann starten", 12, c9, plan=F1, halten="on", vorher="7.0", bis=T0S + 240)

    def c10(s):
        return (an(s) == 1 and dienste(s)[0][1]["value"].startswith('{"t":') and s.spur[0][0] >= 360), f"Spur {s.spur[:1]}"
    add("10 Reserve noch nicht zurück: warten", 12, c10, plan=F1, vorher="7.0",
        ereignisse=[(360, VORHER, "0.0", None)])

    W1 = f"15:32-02:00 60 {ALLE}"

    def c11(s):
        m = merker(s)
        return (an(s) == 0 and m["w"] == "voll" and bool(logs(s, "Vollladen ist fällig", "full charge is due"))), f"Merker {m}"
    add("11 Vollladen fällig in der Nacht: setzt aus", 5, c11, plan=W1, v_stufe="Aktiv")

    def c12(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("12 Vollladen nur erinnern: startet", 5, c12, plan=W1, v_stufe="Nur erinnern")

    def c13(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("13 Vollladen ausgesetzt: startet", 5, c13, plan=W1, v_stufe="Aktiv", v_aussetzen=um("03:00", 1))

    def c14(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("14 „zuletzt voll“ um 00:00:00 (unbekannt): startet", 5, c14, plan=W1, v_stufe="Aktiv", v_zuletzt="2026-11-19 00:00:00")

    def c15(s):
        m = merker(s)
        return (an(s) == 0 and m["w"] == "voll"), f"Merker {m}"
    add("15 Prüfzeit aus der Karte (15:50) im Zeitfenster: setzt aus", 5, c15, plan=F1, v_stufe="Aktiv", v_werte='{"u": "15:50"}')

    def c16(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("16 erst alle 30 Tage voll (vor 20 Tagen): startet", 5, c16, plan=W1, v_stufe="Aktiv", v_tage="30.0")

    def c17(s):
        m = merker(s)
        return (an(s) == 0 and m["w"] == "leer" and bool(logs(s, "Ladestand unter 10 %", "state of charge below 10 %"))), f"Merker {m}"
    add("17 nur halten unter 10 %: setzt aus", 5, c17, plan=f"15:32-16:30 - {ALLE}", soc="8.4")

    def c18(s):
        m = merker(s)
        return (an(s) == 0 and m["w"] == "kurz" and m["t"] == um("15:20")), f"Merker {m}"
    add("18 weniger als 15 min übrig: setzt aus", 5, c18, plan=f"15:20-15:44 60 {ALLE}")

    def c19(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("19 anderer Wochentag: nichts", 5, c19, plan="15:32-16:30 60 12")

    def c20(s):
        m = merker(s)
        return (an(s) == 1 and m["t"] == um("16:00", -1) and m["e"] == um("15:50")), f"Merker {m}"
    add("20 seit gestern (Dienstag) über Mitternacht: startet bis 15:50", 5, c20, plan="16:00-15:50 50 2")

    def c21(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("21 „aus“ am Ende: nichts", 5, c21, plan=F1 + " aus")

    def c22(s):
        starts = [x[1]["value"] for x in dienste(s, "input_text.set_value") if '"s":"an"' in x[1]["value"]]
        return (an(s) == 2 and len(starts) == 2 and json.loads(starts[1])["t"] == um("15:40")
                and json.loads(starts[1])["e"] == um("17:00")), f"Starts {starts}, Logbuch {logs(s)}"
    add("22 zweites Zeitfenster beginnt im ersten: danach startet es", 35, c22, plan=f"15:32-16:00 60 {ALLE};15:40-17:00 70 {ALLE}")

    def c23(s):
        return (bool(logs(s, "vorzeitig (Stufe Nur beobachten)", "early (stage Observe)")) and merker(s)["s"] == "fertig"
                and s.st[ZIEL] == "80.0" and an(s) == 1), f"Logbuch {logs(s)}"
    add("23 Stufe „Nur beobachten“ im Zeitfenster: beendet vorzeitig", 12, c23, plan=F1, ereignisse=[(330, STUFE, "Nur beobachten", U)])

    def c24(s):
        return (bool(logs(s, "vorzeitig (Stufe Aus)", "early (stage Off)")) and merker(s)["s"] == "fertig"), f"Logbuch {logs(s)}"
    add("24 Stufe „Aus“ im Zeitfenster: beendet vorzeitig, räumt auf", 12, c24, plan=F1, ereignisse=[(330, STUFE, "Aus", U)])

    def c25(s):
        return (bool(logs(s, "Zeitfenster geändert", "time slot changed")) and merker(s)["s"] == "fertig"), f"Logbuch {logs(s)}"
    add("25 Zeitfenster gelöscht: beendet vorzeitig", 12, c25, plan=F1, ereignisse=[(330, PLAN, "", U)])

    def c26(s):
        return (an(s) == 1 and merker(s)["s"] == "fertig" and s.st[ZIEL] == "80.0"), f"Logbuch {logs(s)}"
    add("26 von Hand beendet: Ziel zurück, kein neuer Start im selben Fenster", 15, c26, plan=F1, ereignisse=[(330, HALTEN, "off", U)])

    def c27(s):
        return (s.st[ZIEL] == "90.0" and bool(logs(s, "beendet", "ended")) and not logs(s, "Ziel wieder", "target back")), f"Logbuch {logs(s)}"
    add("27 Ziel inzwischen geändert: bleibt", 15, c27, plan=F1, ereignisse=[(300, ZIEL, "90.0", U), (330, HALTEN, "off", U)])

    def c28(s):
        return (an(s) == 1 and merker(s)["s"] == "an"), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("28 erst beobachtet, dann „Aktiv“ im selben Fenster: startet", 8, c28, plan=F1, stufe="Nur beobachten",
        ereignisse=[(200, STUFE, "Aktiv", U)])

    def c29(s):
        return (len(logs(s, "Achtung", "Warning")) == 1 and s.st[HALTEN] == "on"), f"Logbuch {logs(s)}"
    add("29 Laden & Halten beendet nicht: einmal warnen", 32, c29, plan=f"15:32-15:50 60 {ALLE}", lh=False)

    def c30(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("30 Merker kein JSON (beginnt mit „{“): nichts", 5, c30, plan=F1, merker="{kaputt")

    def c31(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("31 Merker reiner Text: wie leer", 5, c31, plan=F1, merker="x")

    def c32(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("32 Merker von gestern „fertig“: startet", 5, c32, plan=F1, merker=mk(um("15:32", -1), um("16:30", -1), "fertig"))

    def c33(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("33 Stufe nicht lesbar: nichts", 5, c33, plan=F1, stufe="unavailable")

    def c34(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("34 Schalter Laden & Halten nicht lesbar: nichts", 5, c34, plan=F1, halten="unavailable")

    def c35(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("35 Zeiten nicht lesbar: nichts", 5, c35, plan="unavailable")

    def c36(s):
        return (an(s) == 1 and s.spur[0][0] >= 300), f"Spur {s.spur[:1]}"
    add("36 Reserve nicht lesbar, dann wieder: startet", 8, c36, plan=F1, reserve="unavailable",
        ereignisse=[(300, RES, "5.0", None)])

    def c37(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("37 Ladestand nicht lesbar: wartet", 5, c37, plan=F1, soc="unknown")

    def c38(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("38 Akku-Modus nicht lesbar: wartet", 5, c38, plan=F1, modus="unavailable")

    def c39(s):
        return (an(s) == 1 and s.spur[0][0] >= 600), f"Spur {s.spur[:1]}"
    add("39 Home Assistant aus beim Beginn: entscheidet danach", 13, c39, plan=F1, ha_aus=[(60, 600)])

    def c40(s):
        return (bool(logs(s, "würde aussetzen: Akku-Modus ist „Entladen“", "would skip: battery mode is “Discharge”"))
                and merker(s)["w"] == "modus"), f"Logbuch {logs(s)}"
    add("40 beobachtet mit Grund: „würde aussetzen“", 5, c40, plan=F1, stufe="Nur beobachten", modus="Entladen")

    def c41(s):
        m = merker(s)
        return (m["e"] == um("16:00") and s.st[ZIEL] == "60.0"), f"Merker {m}"
    add("41 zwei Fenster mit gleichem Beginn: das erste zählt", 5, c41, plan=f"15:32-16:00 60 {ALLE};15:32-17:00 70 {ALLE}")

    def c42(s):
        m = merker(s)
        return (m["e"] == um("15:32", 1) and bool(logs(s, "bis 15:32", "until 15:32"))), f"Merker {m}"
    add("42 Beginn = Ende: 24 Stunden", 5, c42, plan=f"15:32-15:32 60 {ALLE}")

    def c43(s):
        return (an(s) == 1 and s.st[ZIEL] == "40.0"), f"Ziel {s.st[ZIEL]}"
    add("43 Ziel 9: nur halten", 5, c43, plan=f"15:32-16:30 9 {ALLE}")

    def c44(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("44 kaputte Einträge: nichts", 5, c44, plan="15:32-16:30 60;25:00-16:30 60 1234567;15:32-16:30 60% 1234567;15:32-16:30 x 1234567")

    def c45(s):
        return (not logs(s, "vorzeitig", "early") and merker(s)["s"] == "fertig" and merker(s)["e"] == um("15:50")
                and [x[0] for x in s.spur if x[1] == "logbuch"][-1] >= 1500 and not logs(s, "Achtung", "Warning")), f"Logbuch {logs(s)}"
    add("45 „Halten bis“ von Hand verlängert, dann Stufe Aus: läuft bis zum neuen Ende", 30, c45, plan=f"15:32-15:50 60 {ALLE}",
        ereignisse=[(240, BIS, {"state": ts_text(um("15:55")), "attrs": {"timestamp": um("15:55")}}, U), (300, STUFE, "Aus", U)])

    def c46(s):
        return (not logs(s, "vorzeitig", "early")), f"Logbuch {logs(s)}"
    add("46 Stufe Aus in der letzten Minute: nicht vorzeitig", 20, c46, plan=f"15:32-15:48 60 {ALLE}", ereignisse=[(1010, STUFE, "Aus", U)])

    def c47(s):
        return (an(s) == 0 and merker(s)["w"] == "voll"), f"Merker {merker(s)}"
    add("47 Prüfzeit aus der Eingabe (15:45): setzt aus", 5, c47, plan=F1, v_stufe="Aktiv", eingaben={"full_check_time": "15:45:00"})

    def c48(s):
        return (an(s) == 0 and merker(s)["w"] == "voll"), f"Merker {merker(s)}"
    add("48 Tage nicht lesbar: 14", 5, c48, plan=W1, v_stufe="Aktiv", v_tage="unavailable")

    def c49(s):
        m = [json.loads(x[1]["value"]) for x in dienste(s, "input_text.set_value") if '"s":"an"' in x[1]["value"]]
        return (an(s) == 1 and m and m[0]["z"] == 80 and s.st[ZIEL] == "80.0"), f"Merker {m}, Ziel {s.st[ZIEL]}"
    add("49 Ziel nicht lesbar beim Start: merkt 80", 63, c49, plan=F1, ziel="unknown")

    def c50(s):
        return (an(s) == 1 and s.spur[0][0] < 180), f"Spur {s.spur[:1]}"
    add("50 Fenster schon begonnen (vor T0): startet gleich", 5, c50, plan=f"15:10-16:30 60 {ALLE}")

    def c51(s):
        return (an(s) == 0 and merker(s)["w"] == "voll"), f"Merker {merker(s)}"
    add("51 Feineinstellung ungültig (25:00): Prüfzeit der Eingabe", 5, c51, plan=f"15:32-16:30 60 {ALLE}", v_stufe="Aktiv",
        v_werte='{"u": "25:00"}', eingaben={"full_check_time": "16:00:00"})

    def c52(s):
        return (an(s) == 1), f"Logbuch {logs(s)}"
    add("52 Feineinstellungen kein JSON: Prüfzeit der Eingabe (01:00, außerhalb)", 5, c52, plan=F1, v_stufe="Aktiv", v_werte="{u: 15:50}")

    def c53(s):
        return (an(s) == 1 and len(logs(s, "nur beobachtet", "observed only")) == 1), f"Logbuch {logs(s)}"
    add("53 beobachtet: nur einmal im Logbuch, später „Aktiv“: startet", 8, c53, plan=F1, stufe="Nur beobachten",
        ereignisse=[(400, STUFE, "Aktiv", U)])

    def c54(s):
        return (merker(s)["s"] == "fertig" and an(s) == 1 and s.st[ZIEL] == "80.0"), f"Logbuch {logs(s)}"
    add("54 Stufe „Aus“ nach dem Ende: räumt trotzdem auf", 63, c54, plan=F1, ereignisse=[(3605, STUFE, "Aus", U)])

    def c55(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("55 Feineinstellungen mit Liste (kein gültiger Text): Prüfzeit der Eingabe", 5, c55, plan=F1, v_stufe="Aktiv",
        v_werte='{"u": "15:50", "x": [1]}')

    def c56(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("56 Zeitfenster endet genau jetzt: nichts", 5, c56, plan=f"15:20-15:31 60 {ALLE}")

    def c57(s):
        m = merker(s)
        return (m["e"] == um("17:00") and s.st[ZIEL] == "70.0"), f"Merker {m}"
    add("57 zwei laufende Zeitfenster: das zuletzt begonnene zählt", 5, c57, plan=f"15:10-16:30 60 {ALLE};15:20-17:00 70 {ALLE}")

    def c58(s):
        return (not logs(s, "vorzeitig", "early") and s.st[HALTEN] == "on" and merker(s)["s"] == "an"), f"Logbuch {logs(s)}"
    add("58 Stufe kurz nicht lesbar im Zeitfenster: beendet nichts", 8, c58, plan=F1,
        ereignisse=[(330, STUFE, "unavailable", None), (400, STUFE, "Aktiv", None)])

    def c59(s):
        return (not logs(s, "vorzeitig", "early") and s.st[HALTEN] == "on" and merker(s)["s"] == "an"), f"Logbuch {logs(s)}"
    add("59 Zeiten kurz nicht lesbar im Zeitfenster: beendet nichts", 8, c59, plan=F1,
        ereignisse=[(330, PLAN, "unavailable", None), (400, PLAN, F1, None)])

    def c60(s):
        return (not dienste(s, "input_number.set_value") and merker(s)["s"] == "fertig" and logs(s) in (["beendet"], ["ended"])), \
            f"Spur {s.spur}"
    add("60 Merker mit Ziel 0: nichts zurückstellen", 3, c60, merker=mk(um("15:00"), um("15:20"), "an", z=0, g=80))

    def c61(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("61 Tage nicht lesbar (14), zuletzt voll vor 10 Tagen: startet", 5, c61, plan=W1, v_stufe="Aktiv", v_tage="unavailable",
        v_zuletzt=T0S - 10 * TAG)

    def c62(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("62 zuletzt voll vor 2 Tagen: startet", 5, c62, plan=W1, v_stufe="Aktiv", v_zuletzt=T0S - 2 * TAG)

    def c63(s):
        return merker(s)["w"] == "halten", f"Merker {merker(s)}"
    add("63 Laden & Halten läuft und Modus nicht Automatik: Grund „halten“", 5, c63, plan=F1, halten="on", vorher="7.0",
        bis=T0S + 3 * 3600, modus="Laden aus Netz")

    def c64(s):
        return (an(s) == 1 and bool(logs(s, "lädt bis 60 %", "charges to 60 %"))), f"Logbuch {logs(s)}"
    add("64 Ladestand unter 10 % mit Ziel: startet", 5, c64, plan=F1, soc="8.0")

    def c65(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("65 Prüfzeit genau am Ende des Zeitfensters: startet", 5, c65, plan=f"15:32-16:00 60 {ALLE}", v_stufe="Aktiv",
        eingaben={"full_check_time": "16:00:00"})

    # ---- 1.x 1.61.2 (B-130): Das Vollladen beginnt genau am Ende des Zeitfensters (16:00 = Sekunde 1800) ----
    def voll(ende, ziel):
        """Was der Vollladen-Wächter tut: Ziel 100, „Laden aus Netz“; am Ende „Automatik“, 4 s später sein gemerktes Ziel."""
        return [(1802, ZIEL, "100.0", "voll"), (1803, MODUS, "Laden aus Netz", "voll"), (ende, MODUS, "Automatik", "voll"),
                (ende + 4, ZIEL, ziel, "voll")]

    def zurueck(s):
        """Sekunden, in denen der Zeitplan das Ziel auf 80 stellt."""
        return [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "input_number.set_value" and float(x[4]["value"]) == 80]

    def setzt_aus(s):
        return logs(s, "setzt aus", "skips")

    def c66(s):
        return (merker(s)["s"] == "fertig" and s.st[ZIEL] == "80.0" and zurueck(s) == [3660] and an(s) == 1 and not setzt_aus(s)), \
            f"Ziel zurück bei {zurueck(s)}, Logbuch {logs(s)}"
    add("66 Vollladen ab dem Ende, Ziel 100: das Ziel bleibt bis zum Ende des Vollladens", 64, c66, plan=f"15:32-16:00 100 {ALLE}",
        ereignisse=voll(3600, "100.0"))

    def c67(s):
        return (s.st[ZIEL] == "80.0" and zurueck(s) == [3660] and merker(s)["s"] == "fertig"), f"Ziel zurück bei {zurueck(s)}, Logbuch {logs(s)}"
    add("67 ebenso mit Ziel 90; der Takt fällt zwischen „Automatik“ und das Zurückstellen", 64, c67, plan=f"15:32-16:00 90 {ALLE}",
        ereignisse=voll(3598, "90.0"))

    def c68(s):
        z = [json.loads(x[1]["value"]) for x in dienste(s, "input_text.set_value") if '"w"' in x[1]["value"]]
        m = merker(s)
        return (len(setzt_aus(s)) == 1 and len(z) == 2 and z[0] == {"t": um("16:10"), "e": um("17:30"), "s": "an", "z": 80, "g": 100, "w": "modus"}
                and m == {"t": um("16:10"), "e": um("17:30"), "s": "aus", "w": "modus"} and an(s) == 1 and zurueck(s) == [3660]
                and s.st[ZIEL] == "80.0"), f"Merker {z}, Logbuch {logs(s)}"
    add("68 nächstes Zeitfenster beginnt beim Vollladen: setzt einmal aus, startet auch danach nicht", 70, c68,
        plan=f"15:32-16:00 100 {ALLE};16:10-17:30 60 {ALLE}", ereignisse=voll(3600, "100.0"))

    def c69(s):
        return (an(s) == 2 and not setzt_aus(s) and s.st[ZIEL] == "70.0" and merker(s)["z"] == 80), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("69 direkt anschließendes Zeitfenster, Modus erst nach 70 s wieder „Automatik“: startet", 40, c69,
        plan=f"15:32-16:00 60 {ALLE};16:00-17:00 70 {ALLE}", ereignisse=[(200, MODUS, "Laden aus Netz", None), (1870, MODUS, "Automatik", None)])

    def c70(s):
        return (an(s) == 2 and not setzt_aus(s) and s.st[ZIEL] == "70.0"), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("70 Modus nach dem Ende nicht lesbar: wartet, dann startet das nächste Zeitfenster", 42, c70,
        plan=f"15:32-16:00 60 {ALLE};16:01-17:00 70 {ALLE}",
        ereignisse=[(1802, MODUS, "unavailable", None), (2030, MODUS, "unknown", None), (2210, MODUS, "Automatik", None)])

    def c71(s):
        m = merker(s)
        return (not setzt_aus(s) and zurueck(s) == [3660] and m["s"] == "beob" and m["t"] == um("16:10") and an(s) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("71 beim Vollladen auf „Nur beobachten“ gestellt: räumt danach auf, dann nur beobachtet", 64, c71,
        plan=f"15:32-16:00 100 {ALLE};16:10-17:30 60 {ALLE}", ereignisse=voll(3600, "100.0") + [(2000, STUFE, "Nur beobachten", U)])

    def c72(s):
        return (s.st[ZIEL] == "80.0" and zurueck(s) == [2460] and merker(s)["s"] == "fertig"), f"Ziel zurück bei {zurueck(s)}, Logbuch {logs(s)}"
    add("72 nach dem Ende von Hand „Entladen“: das Ziel kommt mit „Automatik“ zurück", 43, c72, plan=f"15:32-16:00 60 {ALLE}",
        ereignisse=[(1805, MODUS, "Entladen", U), (2430, MODUS, "Automatik", U)])

    def c73(s):
        m = merker(s)
        return (len(setzt_aus(s)) == 2 and m == {"t": um("16:25"), "e": um("17:30"), "s": "aus", "w": "modus"} and zurueck(s) == [3660]
                and an(s) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("73 zwei Zeitfenster beginnen beim Vollladen: beide setzen aus", 64, c73,
        plan=f"15:32-16:00 100 {ALLE};16:05-16:20 60 {ALLE};16:25-17:30 60 {ALLE}", ereignisse=voll(3600, "100.0"))

    def c74(s):
        return (not setzt_aus(s) and merker(s)["s"] == "an" and "w" not in merker(s) and not zurueck(s) and s.st[ZIEL] == "60.0"), \
            f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("74 von Hand beendet und „Laden aus Netz“ gewählt: dasselbe Zeitfenster setzt nicht noch einmal aus", 20, c74, plan=F1,
        ereignisse=[(330, HALTEN, "off", U), (335, MODUS, "Laden aus Netz", U)])

    def c75(s):
        return (s.st[ZIEL] == "95.0" and not zurueck(s) and merker(s)["s"] == "aus" and bool(logs(s, "beendet", "ended"))), \
            f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("75 ausgesetzt, Ziel beim Vollladen von Hand geändert: bleibt", 64, c75, plan=f"15:32-16:00 100 {ALLE};16:10-17:30 60 {ALLE}",
        ereignisse=voll(3600, "95.0"))

    def c76(s):
        return (zurueck(s) == [3660] and merker(s)["s"] == "fertig" and s.st[ZIEL] == "80.0" and not setzt_aus(s)), \
            f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("76 beim Vollladen ausgeschaltet: räumt danach trotzdem auf", 64, c76, plan=f"15:32-16:00 100 {ALLE};16:10-17:30 60 {ALLE}",
        ereignisse=voll(3600, "100.0") + [(2000, STUFE, "Aus", U)])

    # 1.x 1.70.1: „fällig“ wie der Wächter – ab dem Start seiner letzten Ladung, 30 min Spielraum
    PZ, PZE = um("15:45"), {"full_check_time": "15:45:00"}

    def vm(t):
        return json.dumps({"t": t}, separators=(",", ":"))

    def c_aus_voll(s):
        return (an(s) == 0 and merker(s)["w"] == "voll"), f"Merker {merker(s)}"

    def c_startet(s):
        return (an(s) == 1 and merker(s)["s"] == "an"), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("77 alle 1 Tag, der Wächter lud gestern (voll 3 h nach dem Start): setzt aus", 5, c_aus_voll, plan=F1, v_stufe="Aktiv",
        v_tage="1.0", v_merker=vm(PZ - TAG), v_zuletzt=PZ - TAG + 3 * 3600, eingaben=PZE)
    add("78 dasselbe ohne Merker: startet", 5, c_startet, plan=F1, v_stufe="Aktiv", v_tage="1.0", v_zuletzt=PZ - TAG + 3 * 3600,
        eingaben=PZE)
    add("79 alle 1 Tag, PV voll vor 12,5 h, letzter Versuch vor 3 Tagen: startet", 5, c_startet, plan=F1, v_stufe="Aktiv",
        v_tage="1.0", v_merker=vm(PZ - 3 * TAG), v_zuletzt=PZ - 45000, eingaben=PZE)
    add("80 alle 7 Tage, Ladeende 3 h nach der Prüfzeit: setzt aus", 5, c_aus_voll, plan=F1, v_stufe="Aktiv", v_tage="7.0",
        v_merker=vm(PZ - 7 * TAG), v_zuletzt=PZ - 7 * TAG + 3 * 3600, eingaben=PZE)
    add("81 alle 1 Tag, zuletzt voll vor 23 h 40 min (30 min Spielraum): setzt aus", 5, c_aus_voll, plan=F1, v_stufe="Aktiv",
        v_tage="1.0", v_zuletzt=PZ - TAG + 1200, eingaben=PZE)
    add("82 alle 1 Tag, letzter Versuch vor 20 h schlug fehl: Sperre „Neuer Versuch“ (3 Tage), startet", 5, c_startet, plan=F1,
        v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - 20 * 3600), v_zuletzt=PZ - 25 * 3600, eingaben=PZE)

    # 1.x 1.79.5 (B-283): Ein beschädigter Merker des Wächters zählt wie keiner (vorher brach der Lauf ab)
    GESTERN = dict(plan=F1, v_stufe="Aktiv", v_tage="1.0", v_zuletzt=PZ - TAG + 3 * 3600, eingaben=PZE)
    add("83 Merker des Wächters kein JSON (beginnt mit „{“): zählt wie keiner, startet", 5, c_startet, v_merker="{kaputt", **GESTERN)
    add("83a Merker des Wächters abgeschnitten: zählt wie keiner, startet", 5, c_startet, v_merker=f'{{"t": {PZ - TAG}, "z"', **GESTERN)
    add("83b Merker des Wächters mit einer Liste darin: zählt wie keiner, startet", 5, c_startet,
        v_merker=f'{{"t": {PZ - TAG}, "x": [1]}}', **GESTERN)
    add("83c Merker des Wächters mit allen Werten: zählt, setzt aus", 5, c_aus_voll,
        v_merker=f'{{"z": 80.0, "p": 2000.0, "d": 2.0, "t": {PZ - TAG}, "ps": 1500.0, "ds": 10.0, "r": {PZ - TAG}, "q": 1}}', **GESTERN)
    add("84 alle 1 Tag, voll 30 s vor dem Start des Wächters: zählt ab dem Start (10 s zu kurz), startet", 5, c_startet, plan=F1,
        v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - TAG + 1810), v_zuletzt=PZ - TAG + 1780, eingaben=PZE)
    add("85 alle 1 Tag, voll 12 h 59 min nach dem Start des Wächters: zählt ab dem Start, setzt aus", 5, c_aus_voll, plan=F1,
        v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - TAG), v_zuletzt=PZ - TAG + 46740, eingaben=PZE)
    add("86 alle 1 Tag, zuletzt voll vor 23 h 20 min: startet", 5, c_startet, plan=F1, v_stufe="Aktiv", v_tage="1.0",
        v_zuletzt=PZ - TAG + 2400, eingaben=PZE)
    add("87 alle 14 Tage, zuletzt voll genau 13 Tage 23 h 30 min vor der Prüfzeit: setzt aus", 5, c_aus_voll, plan=F1,
        v_stufe="Aktiv", v_zuletzt=PZ - 14 * TAG + 1800, eingaben=PZE)

    # 1.x 1.71.1 (B-156): Sperre „Neuer Versuch“ nach einem Fehlversuch – wie der Wächter, gerechnet zur Prüfzeit
    def fehl(vor, n=None, tage="1.0", **kw):  # Fehlversuch „vor“ s vor der Prüfzeit, voll einen Tag davor
        x = dict(plan=F1, v_stufe="Aktiv", v_tage=tage, v_merker=vm(PZ - vor), v_zuletzt=PZ - vor - TAG, eingaben=PZE)
        if n is not None:
            x["v_werte"] = json.dumps({"n": n}, separators=(",", ":"))
        return {**x, **kw}
    add("88 alle 1 Tag, Fehlversuch vor 2 Tagen: Sperre bis morgen, startet", 5, c_startet, **fehl(2 * TAG))
    add("89 Fehlversuch genau 3 Tage vor der Prüfzeit: Sperre vorbei, setzt aus", 5, c_aus_voll, **fehl(3 * TAG))
    add("90 Sperre endet 1 s nach der Prüfzeit: startet", 5, c_startet, **fehl(3 * TAG - 1))
    add("91 Sperre endet 10 min vor der Prüfzeit, aber erst nach dem Start: setzt aus", 5, c_aus_voll, **fehl(3 * TAG + 600))
    add("92 „Neuer Versuch“ 5 Tage und Prüfzeit aus den Feineinstellungen, Fehlversuch vor 4 Tagen: startet", 5, c_startet,
        **fehl(4 * TAG, eingaben={}, v_werte='{"u":"15:45","n":5}'))
    add("93 „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 5, c_aus_voll, **fehl(25 * 3600, 1))
    add("94 „Neuer Versuch“ als Text „5“, Fehlversuch vor 4 Tagen: startet", 5, c_startet, **fehl(4 * TAG, "5"))
    add("95 „Neuer Versuch“ Unsinn („x“) gilt als 3 Tage, Fehlversuch vor 2 Tagen: startet", 5, c_startet, **fehl(2 * TAG, "x"))
    add("96 „Neuer Versuch“ 20 gilt als 14, Fehlversuch vor 15 Tagen: setzt aus", 5, c_aus_voll, **fehl(15 * TAG, 20, "14.0"))
    add("97 „Neuer Versuch“ 0 gilt als 1, Fehlversuch vor 20 h: startet", 5, c_startet, **fehl(20 * 3600, 0))
    add("98 alle 2 Tage, „Neuer Versuch“ 1 Tag, Fehlversuch vor 26 h, voll vor 50 h: zählt ab „zuletzt voll“, setzt aus", 5,
        c_aus_voll, **fehl(26 * 3600, 1, "2.0", v_zuletzt=PZ - 50 * 3600))
    add("99 Fehlversuch vor 2 Tagen, Vollladen nur „Erinnern“: startet", 5, c_startet, **fehl(2 * TAG, v_stufe="Erinnern"))
    # 1.x 70ed7af: ohne Feinwert n gilt die Eingabe „Neuer Versuch“ (in 2.0 die Einstellung des Wächters)
    add("100 Eingabe „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 5, c_aus_voll,
        **fehl(25 * 3600, eingaben={**PZE, "full_retry_days": 1}))
    add("101 Eingabe „Neuer Versuch“ 5 Tage, Fehlversuch vor 4 Tagen: startet", 5, c_startet,
        **fehl(4 * TAG, eingaben={**PZE, "full_retry_days": 5}))
    add("102 Feinwert n = 3 geht vor der Eingabe 1, Fehlversuch vor 2 Tagen: startet", 5, c_startet,
        **fehl(2 * TAG, 3, eingaben={**PZE, "full_retry_days": 1}))

    # 1.x 1.75.0 (B-208): Der englische Text nennt Akku-Modus und Stufe englisch, wie die Karte
    def c103(s):
        return (setzt_aus(s) == logs(s, "setzt aus: Akku-Modus ist „Entladen“", "skips: battery mode is “Discharge”")
                and len(setzt_aus(s)) == 1 and merker(s)["w"] == "modus" and an(s) == 1), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("103 nächstes Zeitfenster beginnt beim „Entladen“ von Hand: setzt aus, englisch “Discharge”", 45, c103,
        plan=f"15:32-16:00 60 {ALLE};16:10-17:30 70 {ALLE}", ereignisse=[(1805, MODUS, "Entladen", U)])

    def c104(s):
        return (an(s) == 0 and len(logs(s)) == 1
                and len(logs(s, "setzt aus: Akku-Modus ist „Pause“", "skips: battery mode is “Pause”")) == 1), f"Logbuch {logs(s)}"
    add("104 Akku-Modus mit fremdem Namen: steht in beiden Sprachen, wie er ist", 5, c104, plan=F1, modus="Pause")

    # ---- 1.x 1.79.0 (B-236): Laden & Halten hat seine Entladesperre noch nicht gelöst (Merker an) ----
    def startet_um(sek):
        """Startet genau einmal, bei ``sek``; davor schreibt niemand."""
        def c(s):
            return (an(s) == 1 and s.spur[0][0] == sek and not setzt_aus(s)), f"Spur {s.spur[:1]}, Logbuch {logs(s)}"
        return c

    def nichts(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("105 Entladesperre löst sich im ganzen Zeitfenster nicht: wartet, dann fällt es ohne Eintrag aus", 33, nichts,
        plan=f"15:32-16:00 60 {ALLE}", sperre="on")
    add("106 Entladesperre löst sich nach 5 min: startet beim nächsten Takt", 9, startet_um(420), plan=F1, sperre="on",
        ereignisse=[(400, SPERRE, "off", None)])
    add("107 Merker aus: startet", 5, startet_um(120), plan=F1, sperre="off")
    add("108 Merker nicht lesbar: startet", 5, startet_um(120), plan=F1, sperre="unavailable")
    add("109 Merker „unknown“: startet", 5, startet_um(120), plan=F1, sperre="unknown")
    add("110 Eingabe leer, der Helfer steht auf an: startet", 5, startet_um(120), plan=F1, sperre="on",
        eingaben={"block_marker_entity": ""})
    add("111 anderer Merker als Eingabe: der zählt", 5, nichts, plan=F1, sperre="off",
        eingaben={"block_marker_entity": "input_boolean.eigener"}, ereignisse=[(30, "input_boolean.eigener", "on", None)])

    def c112(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "halten" and len(setzt_aus(s)) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("112 Laden & Halten läuft noch lange, hält über die Entladesperre: setzt aus wie sonst", 8, c112, plan=F1, halten="on",
        bis=T0S + 3 * 3600, sperre="on")
    add("113 Laden & Halten endet gleich, seine Entladesperre löst sich 3 min danach: startet dann", 12, startet_um(420), plan=F1,
        halten="on", bis=T0S + 200, sperre="on", ereignisse=[(380, SPERRE, "off", None)])
    add("114 Entladesperre gelöst, Reserve noch nicht zurück: wartet weiter", 12, startet_um(480), plan=F1, vorher="7.0", sperre="on",
        ereignisse=[(300, SPERRE, "off", None), (440, VORHER, "0.0", None)])
    add("115 Reserve zurück, Entladesperre noch nicht gelöst: wartet weiter", 12, startet_um(480), plan=F1, vorher="7.0", sperre="on",
        ereignisse=[(300, VORHER, "0.0", None), (440, SPERRE, "off", None)])

    def c116(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "beob" and s.spur[0][0] == 420 and len(logs(s, "nur beobachtet", "observed only")) == 1), \
            f"Merker {m}, Spur {s.spur[:1]}"
    add("116 Nur beobachten: wartet ebenso, dann „nur beobachtet“", 9, c116, plan=F1, stufe="Nur beobachten", sperre="on",
        ereignisse=[(400, SPERRE, "off", None)])

    def c117(s):
        x = [z[0] for z in s.spur if z[2] == "input_boolean.turn_on"]
        return (x == [420] and merker(s)["s"] == "an"), f"Starts {x}, Merker {merker(s)}"
    add("117 beobachtet, dann „Aktiv“, während die Entladesperre hängt: startet danach", 9, c117, plan=F1, stufe="Nur beobachten",
        sperre="off", ereignisse=[(150, SPERRE, "on", None), (200, STUFE, "Aktiv", U), (400, SPERRE, "off", None)])

    def c118(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "kurz" and s.spur[0][0] == 960), f"Merker {m}, Spur {s.spur[:1]}"
    add("118 Entladesperre löst sich erst 14 min vor dem Ende: setzt aus, zu kurz", 18, c118, plan=f"15:32-16:00 60 {ALLE}",
        sperre="on", ereignisse=[(930, SPERRE, "off", None)])

    def c119(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "modus" and s.spur[0][0] == 420), f"Merker {m}, Spur {s.spur[:1]}"
    add("119 Akku-Modus nicht Automatik und Entladesperre hängt: setzt erst danach aus", 9, c119, plan=F1, modus="Laden aus Netz",
        sperre="on", ereignisse=[(400, SPERRE, "off", None)])
    add("120 Home Assistant beim Beginn aus, Entladesperre hängt noch: startet erst, wenn sie gelöst ist", 16, startet_um(780),
        plan=F1, sperre="on", ha_aus=[(60, 600)], ereignisse=[(750, SPERRE, "off", None)])
    add("121 Merker geht genau zum Takt aus: startet in diesem Takt", 6, startet_um(240), plan=F1, sperre="on",
        ereignisse=[(240, SPERRE, "off", None)])
    add("122 Merker geht genau zum Beginn an: wartet", 6, nichts, plan=F1, sperre="off", ereignisse=[(120, SPERRE, "on", None)])

    # Laden & Halten hält über die Entladesperre (Merker an ab dem Start) und kann sie am Ende nicht lösen
    def c123(s):
        starts = [x[0] for x in s.spur if x[2] == "input_boolean.turn_on"]
        return (starts == [120, 2220] and zurueck(s) == [1860] and merker(s)["t"] == um("16:00") and s.st[ZIEL] == "70.0"
                and not setzt_aus(s)), f"Starts {starts}, Ziel zurück bei {zurueck(s)}, Merker {merker(s)}"
    add("123 Entladesperre hängt am Ende: räumt auf, das anschließende Zeitfenster startet erst danach", 40, c123,
        plan=f"15:32-16:00 60 {ALLE};16:00-17:00 70 {ALLE}", sperre="off", ereignisse=[(125, SPERRE, "on", None), (2200, SPERRE, "off", None)])

    def c124(s):
        return (bool(logs(s, "vorzeitig (Stufe Aus)", "early (stage Off)")) and merker(s)["s"] == "fertig" and s.st[ZIEL] == "80.0"), \
            f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("124 Stufe „Aus“, während über die Entladesperre gehalten wird: beendet vorzeitig, räumt auf", 12, c124, plan=F1, sperre="off",
        ereignisse=[(125, SPERRE, "on", None), (330, STUFE, "Aus", U)])

    def c125(s):
        m = merker(s)
        return (an(s) == 1 and len(setzt_aus(s)) == 1 and m["s"] == "an" and m["t"] == um("16:10") and m["w"] == "modus"), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("125 noch nicht aufgeräumt (Modus „Entladen“), Entladesperre hängt, nächstes Zeitfenster: setzt aus wie sonst", 45, c125,
        plan=f"15:32-16:00 60 {ALLE};16:10-17:30 70 {ALLE}", sperre="off",
        ereignisse=[(125, SPERRE, "on", None), (1805, MODUS, "Entladen", U)])
    return R


# ---- Golden und Prüfung (wie netzladen_sanft_s1.py) ----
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
