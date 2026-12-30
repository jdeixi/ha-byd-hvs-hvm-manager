"""S-1 für die „Kalibrierhilfe“ (Baustein 5): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/kalibrierhilfe_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/kalibrierhilfe_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Zeitfenster 15:00–17:00 (Eingabe), Stufe „Aktiv“, Akku-Modus „Automatik“,
Ladestand 25 %, tiefste Zelle 3,200 V, Akkuspannung 409,6 V, 2 Türme (→ Grenze 1300 W), Haus zieht 2000 W aus dem Akku,
Wechselrichter „auto“, letzter Durchgang vor 10 Tagen. Wechselrichter wie fronius_modbus: Modus und Grenze stehen eine
Sekunde nach dem Schreiben; die Akku-Leistung folgt (Last, höchstens die Entladebegrenzung bei „discharge_limit“; 0 W,
wenn der Akku die Reserve erreicht hat). ``seit``: wie lange eine Entität schon so steht (Sekunden vor dem Start).
``p_einheit="kW"``: Akku-Leistung in kW; ``p_weg``: Zeiten, in denen sie nicht verfügbar ist.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

KH = B.kern_laden("kalibrierhilfe_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "kalibrierhilfe.json"

SOC, POWER, ZMIN, UBAT, TUERME = "sensor.byd_soc", "sensor.byd_power", "sensor.zelle_min", "sensor.akkuspannung", "sensor.tuerme"
STUFE, EINGRIFF, ZULETZT = "input_select.akku_kalibrierhilfe", "input_boolean.akku_kalibrierhilfe_eingriff", "input_datetime.akku_kalibrierhilfe_zuletzt"
WERTE, MODUS, BREMSE, HALTEN = "input_text.akku_kalibrierhilfe_werte", "input_select.akku_modus", "input_boolean.akku_bremse_eingriff", "input_boolean.akku_laden_halten"
STM, EGR = "select.steuermodus", "number.entladegrenze"
LAST, LEER = "sim.hauslast", "sim.reserve_erreicht"  # nachgebildet: was das Haus aus dem Akku will (− = Laden), Reserve erreicht
GRENZE = "discharge_limit"
T0S = int(B.T0.timestamp())
TAG, STD = 86400, 3600
VORGABE = {"soc_entity": SOC, "power_entity": POWER, "cell_min_entity": ZMIN, "voltage_entity": UBAT, "towers_entity": TUERME,
           "cal_mode_entity": STUFE, "cal_active_entity": EINGRIFF, "last_run_entity": ZULETZT, "values_entity": WERTE,
           "mode_entity": MODUS, "brake_active_entity": BREMSE, "hold_entity": HALTEN, "storage_mode_entity": STM,
           "discharge_limit_entity": EGR, "start_time": "15:00:00", "end_time": "17:00:00"}


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        ohne = set(k.get("ohne", ()))
        werte = {SOC: k.get("soc", "25.0"), ZMIN: k.get("zmin", "3.2"), UBAT: k.get("ubat", "409.6"), TUERME: k.get("tuerme", "2"),
                 STUFE: k.get("stufe", "Aktiv"), EINGRIFF: k.get("eingriff", "off"), WERTE: k.get("werte", ""),
                 MODUS: k.get("modus", "Automatik"), BREMSE: k.get("bremse", "off"), HALTEN: k.get("halten", "off"),
                 STM: k.get("wr", "auto"), EGR: k.get("egr", "12800.0"), LAST: str(k.get("last", 2000)), LEER: k.get("leer", "off")}
        for e, v in werte.items():
            if e not in ohne:
                self.set(e, v, None, init=True)
        if POWER not in ohne:
            self.set(POWER, self._p(), None, init=True)
        zv = k.get("zuletzt", T0S - 10 * TAG)
        if isinstance(zv, str):  # Text wie „2026-12-09 00:00:00“ (neuer Helfer)
            self.set(ZULETZT, zv, None, init=True, attrs={"timestamp": datetime.strptime(zv, "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc).timestamp()})
        elif ZULETZT not in ohne:
            self._zeit(ZULETZT, zv, init=True)
        self.attrs[POWER] = {"unit_of_measurement": k.get("p_einheit", "W")}
        self.attrs[STM] = {"options": ["auto", GRENZE, "charge_from_grid", "discharge_to_grid", "block_charging"]}
        if "egr_max" in k:  # 1.x B-151 (1.68.0): Höchstwert der Zahl „Entladebegrenzung“
            self.attrs[EGR] = {"min": 0.0, "max": float(k["egr_max"])}
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.grenze_verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("grenze_verloren", ())]
        seit = {POWER: STD, EINGRIFF: STD, HALTEN: TAG}
        seit.update(k.get("seit", {}))
        for e, x in seit.items():
            if e in self.changed:
                self.changed[e] = B.T0 - timedelta(seconds=x)

    def eingaben_vorgabe(self):
        return dict(VORGABE)

    def _zeit(self, e, ts, init=False, parent=None):
        self.set(e, ts_text(ts), None, init=init, parent=parent, attrs={"timestamp": ts})

    def _p(self):
        if any(B.zeit(a) <= self.now < B.zeit(b) for a, b in self.kw.get("p_weg", ())):
            return "unavailable"
        if self.st.get(LEER) == "on":
            p = 0.0
        else:
            p = float(self.st[LAST])
            if p > 0 and self.st.get(STM) == GRENZE:
                p = min(p, B._flt(self.st.get(EGR), p))
        return str(round(p) / 1000 if self.kw.get("p_einheit") == "kW" else float(round(p)))

    def physik(self):
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent="kh")
        if POWER in self.st and self.st[POWER] != self._p():
            self.set(POWER, self._p(), None)

    def _dienst(self, a, ent, data):
        if a in ("select.select_option", "number.set_value"):
            assert ent in (STM, EGR), f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return  # HA überspringt nicht verfügbare Entitäten ohne Fehler
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if a == "number.set_value" and any(x <= self.now < y for x, y in self.grenze_verloren):
                raise TimeoutError("Modbus: Grenze nicht geschrieben")
            wert = data["option"] if a.startswith("select") else str(float(data["value"]))
            if a.startswith("select") and wert not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {wert} is not valid")
            self.pending.append((self.now + timedelta(seconds=1), ent, wert))
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            assert ent == EINGRIFF, (a, ent)
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="kh")
        elif a == "input_datetime.set_datetime":
            assert ent == ZULETZT and isinstance(data["timestamp"], int), (a, ent, data)
            self._zeit(ent, data["timestamp"], parent="kh")
        elif a.startswith("script."):
            pass
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    e = {**VORGABE, **e}
    r = KH.KalibRollen(soc=SOC, leistung=POWER, zelle_min=ZMIN, spannung=UBAT, tuerme=TUERME, stufe=STUFE, eingriff=EINGRIFF,
                       zuletzt=ZULETZT, modus=MODUS, bremse=BREMSE, steuermodus=STM, entladegrenze=EGR, werte=WERTE, halten=HALTEN)
    v = KH.KalibEinstellungen()
    skript = e["release_actions"][0]["action"] if e.get("release_actions") else None
    return KH.Kalibrierhilfe(r, KH.KalibEinstellungen(
        opt_auto=e.get("option_auto", v.opt_auto), opt_grenze=e.get("option_limit", v.opt_grenze),
        freigabe=e.get("release_power", v.freigabe), start=e.get("start_time", v.start), ende=e.get("end_time", v.ende),
        start_soc=e.get("start_soc", v.start_soc), strom=e.get("current_per_tower", v.strom), stopp=e.get("stop_voltage", v.stopp),
        tage=e.get("min_days", v.tage), skript=skript, sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[0], x[2], x[3], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def begrenzt(s):
    return [d for d in dienste(s, "select.select_option") if d[3] == {"option": GRENZE}]


def geloest(s):
    return [d for d in dienste(s, "input_boolean.turn_off")]


LAEUFT = dict(eingriff="on", wr=GRENZE, egr="1300.0")  # Eingriff läuft (Grenze 1300 W)


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def c_nichts(s):
        return not s.spur, f"Spur {s.spur[:4]}"

    def c_begrenzt(s):
        return len(begrenzt(s)) == 1 and s.st[EINGRIFF] == "on" and s.st[POWER] == "1300.0", f"Spur {s.spur[:6]}, Leistung {s.st[POWER]}"

    # ---- Begrenzen ----
    def c1(s):
        d = dienste(s)
        return (c_begrenzt(s)[0] and [x[:3] for x in d] == [(60, "select.select_option", STM), (60, "input_boolean.turn_on", EINGRIFF),
                                                          (62, "number.set_value", EGR)]
                and d[2][3] == {"value": 1300}
                and logs(s) in (["begrenzt Entladen auf 1300 W (1.7 A je Turm) bis 17:00 Uhr · Ladestand 25 % · tiefste Zelle 3.200 V"],
                                ["limits discharging to 1300 W (1.7 A per tower) until 17:00 · state of charge 25 % · lowest cell 3.200 V"])), \
            f"Spur {s.spur}"
    add("1 im Fenster, Ladestand 25 %: begrenzt auf 1300 W", 3, c1)
    add("2 Ladestand 31 %: nichts", 3, c_nichts, soc="31.0")
    add("3 Ladestand genau 30 %: begrenzt", 3, c_begrenzt, soc="30.0")
    add("4 außerhalb des Fensters (bis 15:20): nichts", 3, c_nichts, eingaben={"end_time": "15:20:00"})
    add("5 Fenster über Mitternacht 22:00–16:00: begrenzt", 3, c_begrenzt, eingaben={"start_time": "22:00:00", "end_time": "16:00:00"})
    add("6 Fenster über Mitternacht 22:00–15:00: nichts", 3, c_nichts, eingaben={"start_time": "22:00:00", "end_time": "15:00:00"})
    add("7 Akku-Modus „Laden aus Netz“: nichts", 3, c_nichts, modus="Laden aus Netz")
    add("8 Lade-Bremse greift ein: nichts", 3, c_nichts, bremse="on")
    add("9 Laden & Halten an: nichts", 3, c_nichts, halten="on")

    def c10(s):
        return c_begrenzt(s)[0] and begrenzt(s)[0][0] == 180, f"Spur {s.spur[:3]}"
    add("10 Laden & Halten vor 2 min aus: begrenzt erst nach 5 min (15:33)", 5, c10, seit={HALTEN: 120})
    add("11 Akku entlädt nur 49 W: nichts", 3, c_nichts, last=49)
    add("12 Akku entlädt genau 50 W: begrenzt (Grenze höher als Last)", 3,
        lambda s: (len(begrenzt(s)) == 1 and s.st[EINGRIFF] == "on", f"Spur {s.spur[:3]}"), last=50)
    add("13 tiefste Zelle unter 3,14 V: nichts", 3, c_nichts, zmin="3.13")
    add("14 tiefste Zelle genau 3,14 V: begrenzt", 3, c_begrenzt, zmin="3.14")
    add("15 Akkuspannung nicht lesbar: nichts", 3, c_nichts, ubat="unavailable")
    add("16 Wechselrichter auf „charge_from_grid“: nichts", 3, c_nichts, wr="charge_from_grid")

    def c17(s):
        return c_begrenzt(s)[0] and begrenzt(s)[0][0] == 1800, f"Spur {s.spur[:3]}"
    add("17 Eingriff vor 30 min gelöst: erst nach einer Stunde wieder (16:00)", 32, c17, seit={EINGRIFF: 1800})
    add("18 letzter Durchgang vor 1 Tag (Pause 3 Tage): nichts", 3, c_nichts, zuletzt=T0S - TAG)
    add("19 letzter Durchgang vor genau 3 Tagen + 1 min: begrenzt", 3, c_begrenzt, zuletzt=T0S - 3 * TAG + 60)
    add("20 letzter Durchgang 00:00:00 (neuer Helfer, heute): begrenzt", 3, c_begrenzt, zuletzt="2026-12-09 00:00:00")
    add("21 Feinwert Start-Ladestand 20 %: nichts", 3, c_nichts, werte='{"s":20}')
    add("22 Feinwert Start-Ladestand 2 → 5 %: nichts", 3, c_nichts, werte='{"s":2}')
    add("23 Feinwert Start-Ladestand 99 → 60 %, Ladestand 55 %: begrenzt", 3, c_begrenzt, werte='{"s":99}', soc="55.0")
    add("24 Feinwert Start-Ladestand als Text „40“, Ladestand 35 %: begrenzt", 3, c_begrenzt, werte='{"s":"40"}', soc="35.0")

    def c_grenze(w, i):
        def c(s):
            d = dienste(s, "number.set_value")
            return (len(d) == 1 and d[0][3] == {"value": w} and len(logs(s, f"auf {w} W ({i} A je Turm)", f"to {w} W ({i} A per tower)")) == 1), \
                f"Spur {s.spur[:3]}, Logbuch {logs(s)}"
        return c
    add("25 Feinwert Strom 1,0 A: 800 W", 3, c_grenze(800, "1.0"), werte='{"i":1.0}')
    add("26 Feinwert Strom „3“ → 1,9 A: 1500 W", 3, c_grenze(1500, "1.9"), werte='{"i":"3"}')
    add("27 Feinwert Strom 0,1 → 0,5 A: 400 W", 3, c_grenze(400, "0.5"), werte='{"i":0.1}')
    add("28 Eingabe Strom 1 A (ganze Zahl): 800 W", 3, c_grenze(800, "1"), eingaben={"current_per_tower": 1})
    add("29 ein Turm: 600 W", 3, c_grenze(600, "1.7"), tuerme="1")
    add("30 Türme nicht lesbar → 1: 600 W", 3, c_grenze(600, "1.7"), tuerme="unavailable")
    add("31 Türme 0 → 1: 600 W", 3, c_grenze(600, "1.7"), tuerme="0")
    add("32 Akkuspannung 10 V: nie unter 100 W", 3, c_grenze(100, "1.7"), ubat="10.0")
    add("33 drei Türme, 1,8 A (Feinwert), 409,6 V: 2200 W", 3, c_grenze(2200, "1.8"), tuerme="3", werte='{"i":1.8}')

    def c34(s):
        return (begrenzt(s) and begrenzt(s)[0][0] == 600 and len(logs(s, "bis 16:00 Uhr", "until 16:00")) == 1), f"Spur {s.spur[:3]}, {logs(s)}"
    add("34 Feinwerte Fenster 15:40–16:00: begrenzt um 15:40 bis 16:00", 12, c34, werte='{"a":"15:40","e":"16:00"}')
    add("35 Feinwert Fenster „9:00“ (ungültig): Eingabe gilt", 3, c_begrenzt, werte='{"a":"9:00","e":"9:30"}')
    add("36 Feinwert Fertig-Spannung 3,3 → 3,25 V (Zelle 3,200 V darunter): nichts", 3, c_nichts, werte='{"f":3.3}')
    add("37 Feinwert Fertig-Spannung 2,9 → 3,0 V, Zelle 3,05 V: begrenzt", 3, c_begrenzt, werte='{"f":2.9}', zmin="3.05")
    add("38 Feinwert Pause 0 Tage, letzter Durchgang vor 1 h: begrenzt", 3, c_begrenzt, werte='{"t":0}', zuletzt=T0S - STD)
    add("39 Feinwert Pause 50 → 30 Tage, letzter vor 20 Tagen: nichts", 3, c_nichts, werte='{"t":50}', zuletzt=T0S - 20 * TAG)
    add("40 Feinwerte kein JSON: Eingaben gelten", 3, c_begrenzt, werte='{"s":20')
    add("41 Feinwert Wahrheitswert (s: true): Eingabe gilt", 3, c_begrenzt, werte='{"s":true}')
    add("42 Eingabe Fenster 15:00–15:45 und Pause 5 Tage, letzter vor 4 Tagen: nichts", 3, c_nichts,
        eingaben={"end_time": "15:45:00", "min_days": 5}, zuletzt=T0S - 4 * TAG)
    add("43 Eingaben Optionen „automatic“/„limit“: begrenzt nur bei „automatic“", 3,
        lambda s: (len(dienste(s, "select.select_option")) == 1 and dienste(s, "select.select_option")[0][3] == {"option": "block_charging"}
                   and s.st[EINGRIFF] == "on", f"Spur {s.spur[:3]}"),
        wr="charge_from_grid", eingaben={"option_auto": "charge_from_grid", "option_limit": "block_charging"})

    # ---- Stufen und Auslöser ----
    def c44(s):
        return (not dienste(s) and logs(s) in (["würde Entladen auf 1300 W begrenzen (nur beobachtet) · jetzt 2000 W · Ladestand 25 % · tiefste Zelle 3.200 V"],
                                               ["would limit discharging to 1300 W (observed only) · now 2000 W · state of charge 25 % · lowest cell 3.200 V"])
                and [x[0] for x in s.spur] == [1800]), f"Spur {s.spur}"
    add("44 Nur beobachten: einmal zur vollen Stunde ins Logbuch", 35, c44, stufe="Nur beobachten")
    add("45 Nur beobachten, Ladestand 40 %: nichts", 35, c_nichts, stufe="Nur beobachten", soc="40.0")
    add("46 Nur beobachten, Laden & Halten an: nichts", 35, c_nichts, stufe="Nur beobachten", halten="on")
    add("47 Nur beobachten, Lade-Bremse: nichts", 35, c_nichts, stufe="Nur beobachten", bremse="on")
    add("48 Nur beobachten, außerhalb des Fensters: nichts", 35, c_nichts, stufe="Nur beobachten", eingaben={"end_time": "15:50:00"})
    add("49 Nur beobachten, letzter Durchgang vor 1 Tag: nichts", 35, c_nichts, stufe="Nur beobachten", zuletzt=T0S - TAG)
    add("50 Nur beobachten, Akku-Modus anders: nichts", 35, c_nichts, stufe="Nur beobachten", modus="Entladen")
    add("51 Nur beobachten, Akku entlädt 30 W: nichts", 35, c_nichts, stufe="Nur beobachten", last=30)

    def c52(s):
        return len(logs(s)) == 1 and not dienste(s), f"Spur {s.spur}"
    add("52 auf Nur beobachten genau zur vollen Stunde: einmal (nur der Takt)", 32, c52, stufe="Aus",
        ereignisse=[(1800, STUFE, "Nur beobachten", B.U)])
    add("53 Stufe Aus: nichts", 35, c_nichts, stufe="Aus")

    def c54(s):
        return c_begrenzt(s)[0] and begrenzt(s)[0][0] == 10, f"Spur {s.spur[:3]}"
    add("54 Stufe auf Aktiv (15:30:10): sofort", 2, c54, stufe="Aus", ereignisse=[(10, STUFE, "Aktiv", B.U)])

    def c55(s):
        return c_begrenzt(s)[0] and begrenzt(s)[0][0] == 5, f"Spur {s.spur[:3]}"
    add("55 Start von Home Assistant (15:30:05): sofort", 2, c55, neustart=[5])
    add("56 Stufe auf Aktiv außerhalb des Fensters: nichts", 3, c_nichts, stufe="Aus", eingaben={"end_time": "15:20:00"},
        ereignisse=[(10, STUFE, "Aktiv", B.U)])

    def c57(s):
        return (len(begrenzt(s)) == 1 and len([x for x in s.spur if x[1] == "logbuch"]) == 1), f"Spur {s.spur}"
    add("57 Stufe auf Aktiv genau zum Takt: zwei Läufe, einmal begrenzt", 3, c57, stufe="Nur beobachten",
        ereignisse=[(60, STUFE, "Aktiv", B.U)])

    # ---- Lösen ----
    def c_geloest(grund_de, grund_en, wr=True, fertig=False):
        def c(s):
            d = dienste(s)
            n = [x[1] for x in d]
            soll = (["input_datetime.set_datetime"] if fertig else []) + (["number.set_value", "select.select_option"] if wr else []) + \
                ["input_boolean.turn_off"]
            ok = (n == soll and s.st[EINGRIFF] == "off" and len(logs(s, f"gelöst ({grund_de})", f"released ({grund_en})")) == 1
                  and len([x for x in s.spur if x[1] == "meldung"]) == (1 if fertig else 0))
            if wr:
                d = d[1:] if fertig else d
                ok = ok and d[0][3] == {"value": 12800} and d[1][3] == {"option": "auto"} and d[1][0] - d[0][0] == 2
            return ok, f"Spur {s.spur}"
        return c
    add("58 Zelle unter 3,14 V nach weniger als 2 h: gelöst, kein Durchgang", 3,
        c_geloest("tiefste Zelle unter 3.14 V nach weniger als 2 h", "lowest cell below 3.14 V after less than 2 h"), **LAEUFT,
        seit={EINGRIFF: 7100}, ereignisse=[(30, ZMIN, "3.13", None)])

    def c59(s):
        d = dienste(s, "input_datetime.set_datetime")
        m = [x for x in s.spur if x[1] == "meldung"]
        return (c_geloest("Durchgang vollständig", "run complete", fertig=True)(s)[0] and d[0][3] == {"timestamp": T0S + 60}
                and s.st[ZULETZT] == ts_text(T0S + 60)
                and m[0][3] in ("Akku: Kalibrierhilfe-Durchgang vollständig", "Battery: calibration aid run complete")
                and ("2.0 h Entladen mit höchstens 1300 W; die tiefste Zelle ist durch alle Kalibrierfenster gelaufen – tiefste Zelle 3.130 V" in m[0][4]
                     or "2.0 h of discharging with at most 1300 W; the lowest cell has passed all calibration windows – lowest cell 3.130 V" in m[0][4])), \
            f"Spur {s.spur}"
    add("59 Zelle unter 3,14 V nach 2 h: Durchgang vollständig, Datum, Meldung", 3, c59, **LAEUFT, seit={EINGRIFF: 7140},
        ereignisse=[(30, ZMIN, "3.13", None)])
    add("60 Eingriff seit genau 2 h (zum Takt), Zelle 3,13 V: Durchgang vollständig", 3,
        c_geloest("Durchgang vollständig", "run complete", fertig=True), **LAEUFT, seit={EINGRIFF: 7140}, zmin="3.13")
    add("61 Eingriff seit 2 h − 1 s zum Takt, Zelle 3,13 V: kein Durchgang", 3,
        c_geloest("tiefste Zelle unter 3.14 V nach weniger als 2 h", "lowest cell below 3.14 V after less than 2 h"), **LAEUFT,
        seit={EINGRIFF: 7139}, zmin="3.13")

    def c62(s):
        m = [x for x in s.spur if x[1] == "meldung"]
        return (c_geloest("Durchgang vollständig, Akku entlädt nicht mehr", "run complete, battery no longer discharging", fertig=True)(s)[0]
                and ("der Akku entlädt nicht mehr (Reserve erreicht)" in m[0][4] or "the battery is no longer discharging (reserve reached)" in m[0][4])
                and ("3.0 h" in m[0][4])), f"Spur {s.spur}"
    add("62 Akku entlädt nicht mehr nach 3 h: Durchgang vollständig (Reserve)", 3, c62, **LAEUFT, seit={EINGRIFF: 3 * STD - 60},
        leer="on")
    add("63 Akku steht seit 10 min nach 1 h: gelöst (steht), kein Durchgang", 13,
        c_geloest("Akku steht nach weniger als 2 h", "battery at rest after less than 2 h"), **LAEUFT, seit={EINGRIFF: STD},
        ereignisse=[(5, LEER, "on", None)])
    add("64 Akku steht erst 9 min: nichts", 10, c_nichts, **LAEUFT, seit={EINGRIFF: STD}, ereignisse=[(5, LEER, "on", None)])
    add("65 Zeitfenster vorbei (bis 15:35): gelöst", 6, c_geloest("Zeitfenster vorbei", "time window over"), **LAEUFT,
        eingaben={"end_time": "15:35:00"})
    add("66 Stufe auf Nur beobachten: gelöst sofort", 1, c_geloest("Stufe Nur beobachten", "stage Observe"), **LAEUFT,
        ereignisse=[(20, STUFE, "Nur beobachten", B.U)])
    add("67 Stufe auf Aus: gelöst", 1, c_geloest("Stufe Aus", "stage Off"), **LAEUFT, ereignisse=[(20, STUFE, "Aus", B.U)])
    add("68 Akku lädt (−500 W): gelöst", 2, c_geloest("Akku lädt", "battery is charging"), **LAEUFT, ereignisse=[(20, LAST, "-500", None)])
    add("69 Akku lädt nur 100 W: nichts", 2, c_nichts, **LAEUFT, ereignisse=[(20, LAST, "-100", None)])

    def c70(s):
        return c_geloest("Laden & Halten läuft", "charge & hold is running")(s)[0] and dienste(s)[0][0] == 360, f"Spur {s.spur}"
    add("70 Laden & Halten an (15:30:10): nach 5 min gelöst (15:36)", 7, c70, **LAEUFT, ereignisse=[(10, HALTEN, "on", None)])
    add("71 Laden & Halten an, Eingriff seit 3 h, Akku steht: gelöst als Laden & Halten, kein Durchgang", 7,
        c_geloest("Laden & Halten läuft", "charge & hold is running"), **LAEUFT, seit={EINGRIFF: 3 * STD},
        ereignisse=[(10, HALTEN, "on", None), (15, LEER, "on", None)])
    add("72 Akku-Modus „Entladen“: gelöst", 2, c_geloest("anderer Akku-Modus", "other battery mode"), **LAEUFT,
        ereignisse=[(20, MODUS, "Entladen", B.U)])
    add("73 Lade-Bremse greift ein: gelöst", 2, c_geloest("Lade-Bremse greift ein", "charge brake is intervening"), **LAEUFT,
        ereignisse=[(20, BREMSE, "on", None)])
    add("74 Wechselrichter von außen auf auto: Merker aus, nichts geschrieben", 2,
        c_geloest("Wechselrichter anderweitig umgestellt (auto)", "inverter changed by something else (auto)", wr=False), **LAEUFT,
        ereignisse=[(20, STM, "auto", None)])
    add("75 Wechselrichter nicht erreichbar: wartet, dann gelöst", 6, c_geloest("Stufe Aus", "stage Off"), eingriff="on",
        wr="unavailable", stufe="Aus", ereignisse=[(200, STM, GRENZE, None)])
    add("76 letzter Durchgang inzwischen gesetzt: gelöst (Pause)", 2, c_geloest("Pause nach einem Durchgang", "pause after a run"),
        **LAEUFT, ereignisse=[(20, ZULETZT, {"state": ts_text(T0S), "attrs": {"timestamp": T0S}}, B.U)])

    def c77(s):
        n = [x[1] for x in dienste(s)]
        return n == ["number.set_value", "select.select_option", "script.raten_zuruecksetzen", "input_boolean.turn_off"], f"Spur {s.spur}"
    add("77 Lösen mit Aktion danach (Skript)", 2, c77, **LAEUFT, stufe="Aus", neustart=[3],
        eingaben={"release_actions": [{"action": "script.raten_zuruecksetzen"}]})

    def c78(s):
        return (len(s.fehlversuche) == 1 and s.st[STM] == "auto" and s.st[EINGRIFF] == "off"), f"Spur {s.spur}"
    add("78 Grenze lässt sich beim Lösen nicht schreiben: weiter", 2, c78, **LAEUFT, stufe="Aus", neustart=[3],
        grenze_verloren=[(0, 30)])

    def c79(s):
        return (len(s.errors) >= 1 and s.st[EINGRIFF] == "on" and not logs(s)), f"Spur {s.spur}"
    add("79 Modbus weg beim Lösen: Abbruch, Merker bleibt", 2, c79, **LAEUFT, stufe="Aus", neustart=[3], modbus_verloren=[(0, 200)])

    def c80(s):
        return (len(s.errors) == 4 and s.st[EINGRIFF] == "on" and s.st[STM] == GRENZE and not logs(s)), f"Spur {s.spur}"
    add("80 Grenze lässt sich beim Begrenzen nicht schreiben: gemerkt ist sie, jede Minute ein neuer Versuch (1.x B-251)", 4, c80, grenze_verloren=[(0, 300)])

    def c81(s):
        d = dienste(s, "input_datetime.set_datetime")
        return (len(d) == 1 and d[0][3] == {"timestamp": int(datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc).timestamp()) + 1}), \
            f"Spur {s.spur[-4:]}"
    add("81 Durchgang vollständig genau um 00:00:00: Datum eine Sekunde später", 8 * 60 + 31, c81, eingriff="on", wr="unavailable",
        zmin="3.13", seit={EINGRIFF: 3 * STD}, eingaben={"start_time": "15:00:00", "end_time": "02:00:00"},
        ereignisse=[(8 * STD + 29 * 60 + 59, STM, "auto", None)])

    def c82(s):
        return (c_geloest("Durchgang vollständig", "run complete", fertig=True)(s)[0]
                and "2.5 h" in [x for x in s.spur if x[1] == "meldung"][0][4]), f"Spur {s.spur}"
    add("82 Durchgang mit Text-Feinwert Fertig-Spannung „3.2“: Zelle 3,19 V", 3, c82, **LAEUFT, seit={EINGRIFF: int(2.5 * STD) - 60},
        werte='{"f":"3.2"}', zmin="3.19")
    add("83 Zelle unter Feinwert 3,0 V nach 1 h: Grund nennt 3.0 V", 3,
        c_geloest("tiefste Zelle unter 3.0 V nach weniger als 2 h", "lowest cell below 3.0 V after less than 2 h"), **LAEUFT,
        seit={EINGRIFF: STD}, werte='{"f":2.5}', zmin="2.99")
    add("84 Zelle nicht lesbar (0): kein Grund zu lösen", 3, c_nichts, **LAEUFT, zmin="unavailable")
    add("85 Ladestand nicht lesbar: begrenzt nicht (100 %)", 3, c_nichts, soc="unavailable")

    def c86(s):
        return (c_geloest("Stufe Aus", "stage Off")(s)[0] and len(logs(s, "Ladestand 26 % · tiefste Zelle 3.188 V",
                                                                 "state of charge 26 % · lowest cell 3.188 V")) == 1), f"{logs(s)}"
    add("86 Lösen: Ladestand gerundet, Zelle mit 3 Stellen", 1, c86, **LAEUFT, soc="25.5", zmin="3.1875",
        ereignisse=[(20, STUFE, "Aus", B.U)])
    add("87 Laden & Halten ohne Entität: begrenzt (gilt als lange aus)", 3, c_begrenzt, ohne=[HALTEN])
    add("88 Leistung ohne Entität: nichts (0 W)", 3, c_nichts, ohne=[POWER])
    add("89 Eingriff an, Merker vor 30 s, Akku steht seit langem: gelöst (steht)", 2,
        c_geloest("Akku steht nach weniger als 2 h", "battery at rest after less than 2 h"), **LAEUFT, seit={EINGRIFF: 30, POWER: 2 * STD},
        leer="on")
    # ---- aus der Fehlerprobe ----
    add("90 Eingabe Start-Ladestand 20 %, Ladestand 25 %: nichts", 3, c_nichts, eingaben={"start_soc": 20})
    add("91 Feinwert Pause 50 → 30 Tage, letzter vor 40 Tagen: begrenzt", 3, c_begrenzt, werte='{"t":50}', zuletzt=T0S - 40 * TAG)
    add("92 Feinwert Fenster-Ende 15:00 = Start: leeres Fenster, nichts", 3, c_nichts, werte='{"e":"15:00"}')

    def c93(s):
        return c_begrenzt(s)[0] and begrenzt(s)[0][0] == 60, f"Spur {s.spur[:3]}"
    add("93 Fenster über Mitternacht ab genau 15:31: begrenzt um 15:31", 3, c93, eingaben={"start_time": "15:31:00", "end_time": "10:00:00"})
    add("94 Eingabe Fertig-Spannung 3 (ganze Zahl), Zelle 2,99 V nach 1 h: Grund nennt 3 V", 2,
        c_geloest("tiefste Zelle unter 3 V nach weniger als 2 h", "lowest cell below 3 V after less than 2 h"), **LAEUFT,
        zmin="2.99", eingaben={"stop_voltage": 3})
    add("95 Feinwert Fertig-Spannung 3,3 → 3,25 V, Zelle 3,27 V: begrenzt", 3, c_begrenzt, werte='{"f":3.3}', zmin="3.27")

    def c96(s):
        return not dienste(s) and [x[0] for x in s.spur] == [1800], f"Spur {s.spur}"
    add("96 Nur beobachten, Eingriff an, Wechselrichter weg: nur zur vollen Stunde", 31, c96, stufe="Nur beobachten", eingriff="on",
        wr="unavailable")
    add("97 Feinwert Start-Ladestand 2 → 5 %, Ladestand 4 %: begrenzt", 3, c_begrenzt, werte='{"s":2}', soc="4.0")
    add("98 Feinwerte mit Liste (kein Muster): Eingaben gelten", 3, c_begrenzt, werte='{"s":20,"x":[1]}')
    add("99 Laden & Halten vor 2 min aus, Akku steht, Eingriff seit 3 h: gelöst (steht), kein Durchgang", 2,
        c_geloest("Akku steht nach weniger als 2 h", "battery at rest after less than 2 h"), **LAEUFT,
        seit={EINGRIFF: 3 * STD, HALTEN: 120}, leer="on")

    def c100(s):
        return (c_geloest("Durchgang vollständig, Akku entlädt nicht mehr", "run complete, battery no longer discharging", fertig=True)(s)[0]
                and dienste(s)[0][0] == 60), f"Spur {s.spur}"
    add("100 Akku hört nach 3 h auf zu entladen (15:30:30): Durchgang zum nächsten Takt", 2, c100, **LAEUFT, seit={EINGRIFF: 3 * STD},
        ereignisse=[(30, LEER, "on", None)])

    def c101(s):
        d = dienste(s, "number.set_value")
        return len(d) == 1 and d[0][3] == {"value": 10000}, f"Spur {s.spur}"
    add("101 Lösen mit Eingabe Freigabe 10000 W", 1, c101, **LAEUFT, stufe="Aus", neustart=[3], eingaben={"release_power": 10000})
    add("102 Nur beobachten, Eingriff an, Wechselrichter weg, Fenster vorbei: nichts", 31, c_nichts, stufe="Nur beobachten",
        eingriff="on", wr="unavailable", eingaben={"end_time": "15:50:00"})
    add("103 Feinwert Start-Ladestand 99 → 60 %, Ladestand 70 %: nichts", 3, c_nichts, werte='{"s":99}', soc="70.0")
    add("104 tiefste Zelle nicht lesbar: begrenzt nicht", 3, c_nichts, zmin="unavailable")

    def c105(s):
        return (c_geloest("Akku steht nach weniger als 2 h", "battery at rest after less than 2 h")(s)[0]
                and dienste(s)[0][0] == 660), f"Spur {s.spur}"
    add("105 Akku steht genau 10 min zum Takt: gelöst", 12, c105, **LAEUFT, ereignisse=[(59, LEER, "on", None)])

    # 1.x B-151 (1.68.0): Lösen höchstens auf den Höchstwert der Zahl (kleinere Akkus)
    def c106(s):
        d = dienste(s, "number.set_value")
        return len(d) == 1 and d[0][3] == {"value": 10000.0}, f"Spur {s.spur}"
    add("106 Lösen, Höchstwert der Zahl 10000 W unter der Freigabe 12800 W: 10000 W", 1, c106, **LAEUFT, stufe="Aus",
        neustart=[3], egr_max=10000)

    def c107(s):
        d = dienste(s, "number.set_value")
        return len(d) == 1 and d[0][3] == {"value": 12800.0}, f"Spur {s.spur}"
    add("107 Lösen, Höchstwert der Zahl 20000 W über der Freigabe: 12800 W", 1, c107, **LAEUFT, stufe="Aus", neustart=[3],
        egr_max=20000)

    # 1.x B-196 (1.74.0): Akku-Leistung in kW
    def c108(s):
        return len(begrenzt(s)) == 1 and s.st[EINGRIFF] == "on" and s.st[POWER] == "1.3", f"Spur {s.spur[:6]}, Leistung {s.st[POWER]}"
    add("108 Akku-Leistung in kW: begrenzt auf 1300 W", 3, c108, p_einheit="kW")
    add("109 Akku-Leistung in kW, Eingriff seit 3 h, entlädt mit 1,3 kW: nichts", 3, c_nichts, **LAEUFT, seit={EINGRIFF: 3 * STD}, p_einheit="kW")
    add("110 Akku-Leistung in kW, Akku lädt (−0,5 kW): gelöst", 2, c_geloest("Akku lädt", "battery is charging"), **LAEUFT,
        p_einheit="kW", ereignisse=[(20, LAST, "-500", None)])
    add("111 Akku-Leistung in kW, Nur beobachten: Logbuch nennt W, wie 44", 35, c44, stufe="Nur beobachten", p_einheit="kW")

    # 1.x B-191 (1.74.0): Zellspannung zählt nur zwischen 2,5 und 4,0 V, eine fehlende Leistung ist kein „entlädt nicht mehr“
    add("112 tiefste Zelle 2,5 V (unmöglich) nach 3 h: kein Durchgang", 3, c_nichts, **LAEUFT, seit={EINGRIFF: 3 * STD}, zmin="2.5")
    add("113 tiefste Zelle 0,5 V (unmöglich) nach 1 h: kein Grund zu lösen", 3, c_nichts, **LAEUFT, seit={EINGRIFF: STD}, zmin="0.5")

    def c114(s):
        return (c_geloest("Durchgang vollständig", "run complete", fertig=True)(s)[0]
                and "2.501 V" in [x for x in s.spur if x[1] == "meldung"][0][4]), f"Spur {s.spur}"
    add("114 tiefste Zelle 2,501 V nach 3 h: Durchgang vollständig", 3, c114, **LAEUFT, seit={EINGRIFF: 3 * STD}, zmin="2.501")
    add("115 tiefste Zelle 4,0 V (unmöglich): begrenzt nicht", 3, c_nichts, zmin="4.0")
    add("116 tiefste Zelle 3,999 V: begrenzt", 3, c_begrenzt, zmin="3.999")
    add("117 Nur beobachten, tiefste Zelle 4,1 V (unmöglich): nichts", 35, c_nichts, stufe="Nur beobachten", zmin="4.1")
    add("118 Akku-Leistung fällt nach 3 h aus: kein Durchgang", 3, c_nichts, **LAEUFT, seit={EINGRIFF: 3 * STD}, p_weg=[(30, 9999)])

    def c_fehlt(s):
        return (c_geloest("Akku-Leistung fehlt seit 15 Minuten", "battery power missing for 15 minutes")(s)[0]
                and dienste(s)[0][0] == 960), f"Spur {s.spur}"
    add("119 Akku-Leistung fehlt 15 min, Eingriff seit 3 h: gelöst, kein Durchgang", 18, c_fehlt, **LAEUFT, seit={EINGRIFF: 3 * STD},
        p_weg=[(30, 9999)])
    add("120 Akku-Leistung fehlt 15 min, Eingriff seit 1 h: gelöst", 18, c_fehlt, **LAEUFT, seit={EINGRIFF: STD}, p_weg=[(30, 9999)])
    add("121 Akku-Leistung fehlt 5 min und kommt wieder: nichts", 13, c_nichts, **LAEUFT, seit={EINGRIFF: 3 * STD}, p_weg=[(30, 330)])
    add("121b … 14 min (eine gescheiterte Abfrage alle 10 min): nichts", 18, c_nichts, **LAEUFT, seit={EINGRIFF: 3 * STD}, p_weg=[(30, 870)])
    add("122 Akku-Leistung fehlt, Zelle unter 3,14 V nach 3 h: Durchgang vollständig", 3,
        c_geloest("Durchgang vollständig", "run complete", fertig=True), **LAEUFT, seit={EINGRIFF: 3 * STD}, zmin="3.13", p_weg=[(30, 9999)])

    def c123(s):
        return (c_geloest("Stufe Aus", "stage Off")(s)[0] and len(logs(s, "tiefste Zelle 0.000 V", "lowest cell 0.000 V")) == 1), f"{logs(s)}"
    add("123 Lösen, tiefste Zelle nicht lesbar: Logbuch nennt 0.000 V", 1, c123, **LAEUFT, zmin="unavailable", ereignisse=[(20, STUFE, "Aus", B.U)])

    # ---- 1.x 1.79.0 (B-251): der Merker steht vor der Leistung – kam sie nicht an, noch einmal, und nie als vollständig zählen ----
    HOCH = {**LAEUFT, "egr": "12800.0"}

    def c_nochmal(*sek, wert=1300):
        def c(s):
            d = [x[0] for x in dienste(s, "number.set_value") if x[3] == {"value": wert}]
            n = logs(s, f"Entladen war noch nicht begrenzt – stellt noch einmal auf {wert} W", f"discharging was not limited yet – setting it to {wert} W again")
            return d == list(sek) and len(n) <= len(d) and s.st[EINGRIFF] == "on", f"{d} {n}"
        return c
    add("124 die Leistung kam beim Beginn nicht an: eine Minute später noch einmal", 5, lambda s: (
        c_nochmal(62, 120)(s)[0] and s.st[EGR] == "1300.0" and len(logs(s, "noch einmal", "again")) == 1, f"{s.spur}"), grenze_verloren=[(0, 70)])
    add("125 … klappt nie: nach 10 Minuten keine Versuche mehr", 14, c_nochmal(62, *range(120, 660, 60)), grenze_verloren=[(0, 9999)])
    add("126 nach 3 h stellt sich heraus, dass nichts begrenzt war: gelöst, kein Durchgang", 3,
        c_geloest("Entladen war nicht begrenzt", "discharging was not limited"), **HOCH, seit={EINGRIFF: 3 * STD}, zmin="3.13")
    add("127 … der Akku steht", 13, c_geloest("Entladen war nicht begrenzt", "discharging was not limited"), **HOCH, seit={EINGRIFF: 3 * STD},
        ereignisse=[(30, LEER, "on", None)])
    add("128 … Laden & Halten beginnt gerade: nicht noch einmal", 3, c_nichts, **HOCH, seit={EINGRIFF: 60, HALTEN: 30}, halten="on")
    KURZ = {EINGRIFF: 60}
    add("129 Grenze 2500 W bei zwei Türmen: nicht zu hoch", 3, c_nichts, **{**LAEUFT, "egr": "2500.0"}, seit=KURZ)
    add("129b 2600 W: zu hoch", 2, c_nochmal(60), **{**LAEUFT, "egr": "2600.0"}, seit=KURZ)
    for nr, n in (("130", "unavailable"), ("131", "7")):
        add(f"{nr} Zahl der Türme „{n}“: es zählen vier, 4800 W sind nicht zu hoch", 3, c_nichts, **{**LAEUFT, "egr": "4800.0"}, seit=KURZ, tuerme=n)
    add("130b … 4900 W schon", 2, c_nochmal(60, wert=600), **{**LAEUFT, "egr": "4900.0"}, seit=KURZ, tuerme="unavailable")
    add("132 Akku-Spannung nicht lesbar: nichts gilt als zu hoch", 3, c_nichts, **HOCH, seit=KURZ, ubat="unavailable")
    add("132b Akku-Spannung 90 V (unglaubhaft): ebenso", 3, c_nichts, **HOCH, seit=KURZ, ubat="90.0")
    add("133 Entladebegrenzung nicht lesbar: ebenso", 3, c_nichts, **{**LAEUFT, "egr": "unavailable"}, seit=KURZ)
    add("134 Merker erst 29 s alt: noch nicht", 1, c_nichts, **HOCH, seit={EINGRIFF: -31})
    add("134b 30 s: noch einmal", 1, c_nochmal(60), **HOCH, seit={EINGRIFF: -30})
    add("134c 600 s: nicht mehr", 1, c_nichts, **HOCH, seit={EINGRIFF: 540})
    add("134d der Merker ist aus, „Entladen begrenzen“ von Hand gestellt: Finger weg", 3, c_nichts, **{**HOCH, "eingriff": "off"}, seit=KURZ)
    add("134e die Lade-Bremse greift ein: das ist der Grund, nicht die Begrenzung", 2, c_geloest("Lade-Bremse greift ein", "charge brake is intervening"),
        **HOCH, seit={EINGRIFF: 3 * STD}, bremse="on")
    add("135 Durchgang vollständig, „auto“ scheitert: das Datum steht, der nächste Takt löst wegen der Pause", 3, lambda s: (
        [x[0] for x in dienste(s, "input_datetime.set_datetime")] == [60] and s.st[EINGRIFF] == "off" and s.st[STM] == "auto"
        and len(logs(s, "gelöst (Pause", "released (pause", "released (break")) == 1, f"{s.spur}"), **LAEUFT, seit={EINGRIFF: 3 * STD}, zmin="3.13",
        modbus_verloren=[(61, 70)])

    # ---- 1.x 1.79.5 (B-262): Auch nach 10 Minuten nimmt der Wechselrichter die Leistung nicht an: einmal melden, nicht lösen ----
    def c_gemeldet(*sek, w=1300, ist=12800):
        def c(s):
            m = [x for x in s.notes if any(t in x[2] for t in ("nimmt die Entladeleistung nicht an", "does not accept the discharge power"))]
            return ([round((x[0] - B.T0).total_seconds()) for x in m] == list(sek) and {x[1] for x in s.notes} <= {"fehler"} and len(m) == len(s.notes)
                    and all(any(t in " ".join(x[2].split()) for t in (f"sollten {w} W, die Entladebegrenzung steht auf {ist} W",
                                                                      f"should be {w} W, but the discharge limit is at {ist} W")) for x in m)
                    and len(logs(s, "nimmt die Entladeleistung", "does not accept")) == len(m) and not geloest(s)), f"{s.notes} {logs(s)}"
        return c
    NIE = dict(grenze_verloren=[(0, 9999)])
    add("136 Die Leistung kommt nie an: nach gut 10 min einmal gemeldet, nicht gelöst", 40, c_gemeldet(720), **NIE)
    add("137 … Laden & Halten beginnt nach 9 min: keine Meldung", 14, c_gemeldet(), **NIE, ereignisse=[(610, HALTEN, "on", B.U)])
    add("138 … beim letzten Versuch kommt sie doch an: keine Meldung", 14, c_gemeldet(), grenze_verloren=[(0, 590)])
    add("139 … Home Assistant lädt die Automationen in dieser Minute neu: nur eine Meldung", 14, c_gemeldet(720), neustart=[735], **NIE)
    add("140 Merker am Ende einer Minute gesetzt: die 11. Minute danach", 13, c_gemeldet(660), **HOCH, seit={EINGRIFF: -59}, **NIE)
    add("141 … Merker schon 11 min alt: keine Meldung mehr", 5, c_gemeldet(), **HOCH, seit={EINGRIFF: 660}, **NIE)
    add("142 Türme nicht lesbar, 4900 W: gemeldet mit den Werten dieses Laufs", 13, c_gemeldet(660, w=600, ist=4900), **{**LAEUFT, "egr": "4900.4"},
        seit={EINGRIFF: 0}, tuerme="unavailable", **NIE)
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
    import json
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "szenarien": []}
    fehlt = 0
    for sz in szenarien():
        eintrag = {"name": sz["name"], "minuten": sz["minuten"], "welt": json.loads(json.dumps(sz["welt"]))}
        for sprache, pfad in (("de", de), ("en", en)):
            w = lauf(B.BlueprintAusfuehrer(pfad), sz)
            ok, msg = sz["check"](w)
            fehlt += not ok
            print(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}"[:900], flush=True)
            eintrag[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        out["szenarien"].append(eintrag)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(out['szenarien'])} Szenarien eingefroren, Erwartungen mit dem Blueprint verfehlt: {fehlt}")
    return fehlt == 0


def pruefen(laut=False):
    import json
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
                    print(f"ok  {sz['name']} [{sprache}]: {msg}"[:300])
                continue
            print(f"FEHLER {sz['name']} [{sprache}]" + ("" if e_ok else f" – Erwartung verfehlt: {msg}"[:600]))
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
