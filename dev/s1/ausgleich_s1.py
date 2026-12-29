"""S-1 für das „Ausgleichs-Halten“ (Baustein 5): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/ausgleich_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/ausgleich_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Startzeit 18:00 (Eingabe; Start-Szenarien 15:31:30), Stufe „Aktiv“, Akku-Modus „Automatik“, Ladestand 40 %,
Zellen 3,300/3,340 V, Spreizung 40 mV, Ziel 50 %, Notstromreserve 5 %, Laden & Halten aus. Laden & Halten ist
nachgebildet, soweit das Ausgleichs-Halten es sieht (``lh=False``: es läuft nicht): jede Minute (Sekunde 30) lädt der
Akku 1 % bis zum Ziel; steht er dort, ist die Reserve das Ziel; sonst entlädt das Haus ihn um 1 % bis zur Reserve.
Zu „Halten bis“ geht der Schalter aus, 5 s danach ist die Reserve wieder 5 %. Die meisten Szenarien beginnen mitten in
einem Durchgang (Merker), damit nicht Stunden nachgespielt werden müssen.

„Ziel selbst suchen“ (ab 192): ``mod`` beschreibt die Modul-Sensoren von byd_hvs (sensor.byd_tower_T_module_M mit
``cell_voltages``): ``n`` Module in ``tuerme`` Türmen, das schwache (``schwach``, im letzten Turm) liegt beim Laden 3 mV,
sonst ``max(3, (73,6 − Ladestand) × 8)`` mV unter den anderen – ab 71 % sind es über 15. ``kurve`` ([[unter Ladestand, mV], …])
ersetzt das, ``abfrage`` ist der Takt von byd_hvs in s, ``weg`` ein Zeitraum ohne Werte, ``statt`` andere Werte je Modul,
``steht`` ({Turm oder „Turm.Modul“: s}): Dort hat sich seit so vielen Sekunden vor dem Start kein Wert mehr geändert.
``leistung`` ist die Akku-Leistung (+ = Entladen), ``sonne`` Zeiträume, in denen der Akku 1 % je Minute lädt.
Der Kern bekommt die Sensoren wie vom Treiber als Liste, der Blueprint findet sie über seine Eingabe „Präfix“.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

AG = B.kern_laden("ausgleich_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "ausgleich.json"

ZMIN, ZMAX, SPREAD, SOC = "sensor.tiefste_zelle", "sensor.hoechste_zelle", "sensor.spreizung", "sensor.ladestand"
STUFE, MERKER = "input_select.akku_ausgleich", "input_text.akku_ausgleich_merker"
HALTEN, BIS, VORHER = "input_boolean.akku_laden_halten", "input_datetime.akku_halten_bis", "input_number.akku_halten_reserve_vorher"
ZIEL, HWERTE, MODUS = "input_number.akku_ziel_ladestand", "input_text.akku_halten_werte", "input_select.akku_modus"
SPERRE, KALIB, RES = "input_boolean.akku_halten_sperre_eingriff", "input_boolean.akku_kalibrierhilfe_eingriff", "number.notstromreserve"
BACKUP, NETZ = "binary_sensor.notstrom", "sensor.netzstatus"
V_STUFE, V_ZULETZT, V_TAGE = "input_select.akku_vollladen", "input_datetime.akku_zuletzt_voll", "input_number.akku_vollladen_tage"
V_WERTE, V_AUSSETZEN = "input_text.akku_vollladen_werte", "input_datetime.akku_vollladen_aussetzen"
V_MERKER = "input_text.akku_vollladen_merker"
LEISTUNG = "sensor.byd_power"  # Akku-Leistung, + = Entladen (1.x: aus der Eingabe „Präfix“)
WERTE = "input_text.akku_ausgleich_werte"  # Feineinstellungen der Karte (1.x 1.76.0): f = Fenster, a = Ziel selbst suchen (1.77.0)
GELERNT, KAL = "input_text.akku_ausgleich_gelernt", "sensor.bms_letzte_kalibrierung"
T0S = int(B.T0.timestamp())
TAG, STD, MIN = 86400, 3600, 60
MORGEN_12 = int(datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc).timestamp())  # Endzeit des Durchgangs ab 15:31
MORGEN_01 = MORGEN_12 - 11 * 3600  # Prüfzeit des Vollladen-Wächters in der Nacht
VORGABE = {"cell_min_entity": ZMIN, "cell_max_entity": ZMAX, "spread_entity": SPREAD, "soc_entity": SOC,
           "backup_entities": [BACKUP], "grid_status_entities": [NETZ], "stage_entity": STUFE, "memo_entity": MERKER,
           "values_entity": WERTE, "learn_entity": GELERNT, "cal_last_entity": KAL,
           "hold_entity": HALTEN, "until_entity": BIS, "before_entity": VORHER, "target_entity": ZIEL,
           "hold_values_entity": HWERTE, "mode_entity": MODUS, "block_marker_entity": SPERRE, "cal_active_entity": KALIB,
           "reserve_entity": RES, "full_stage_entity": V_STUFE, "full_last_entity": V_ZULETZT, "full_days_entity": V_TAGE,
           "full_values_entity": V_WERTE, "full_skip_entity": V_AUSSETZEN,
                "full_memo_entity": V_MERKER, "start_time": "18:00:00"}
ST = {"start_time": "15:31:30"}  # Start-Szenarien: zwischen zwei Takten, damit der Takt nicht mitläuft
JETZT = T0S + 90  # Zeitpunkt der Startzeit in diesen Szenarien


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def mk(**x):
    """Merker wie vom Blueprint geschrieben."""
    return json.dumps(x, separators=(",", ":"))


def lauf_merker(s="laden", t=None, e=MORGEN_12, z=50.0, g=80, **x):
    """Merker eines laufenden Durchgangs (Start vor 10 min)."""
    return mk(s=s, t=T0S - 10 * MIN if t is None else t, e=e, z=z, g=g, **x)


def gelernt(*ziele, o=80, vor=TAG):
    """Der Helfer mit den zuletzt gefundenen Zielen, neueste zuerst."""
    d = {"o": o}
    for i, z in enumerate(ziele):
        d.update({"abc"[i]: z, "abc"[i] + "t": T0S - vor - i * TAG})
    return mk(**d)


class Welt(B.Welt):
    def __init__(self, aus, *a, **k):
        self.gestellt = []  # (Ziel, Ladestand, neuer Tiefststand seit oben) bei jedem neuen Ziel
        self.tief = self.tief_vor = 101.0  # tiefster angezeigter Ladestand seit oben: bis zu diesem Takt, bis zu dem davor
        super().__init__(aus, *a, **k)
        if isinstance(aus, B.KernAusfuehrer):  # im Betrieb gibt sie der Treiber (kennzahlen.modul_sensoren)
            aus.kern.module = self.module

    def module(self):
        soll = self.st.get("sensor.byd_modules", "")
        return int(soll) if soll.isdigit() else 0, {
            (t, m): e for t in range(1, 6) for m in range(1, 10) if (e := f"sensor.byd_tower_{t}_module_{m}") in self.st}

    def module_melden(self, init=False):
        self.zappel = getattr(self, "zappel", 0) + 1
        m, soc = self.kw["mod"], float(self.st[SOC]) if B._is_number(self.st[SOC]) else 50.0
        n, tuerme, zeit = m.get("n", 5), m.get("tuerme", 1), self.zeit()
        if any(a <= zeit < b for a, b in m.get("stumm", ())):  # byd_hvs meldet nichts (die Werte bleiben stehen)
            return
        weg = any(a <= zeit < b for a, b in m.get("weg", ()))  # nicht verfügbar
        unter = max(3.0, (73.6 - soc) * 8)
        if "kurve" in m:
            unter = next((mv for grenze, mv in m["kurve"] if soc < grenze), 3.0)
        if self.st.get(MODUS) == "Laden aus Netz":
            unter = 3.0
        if any(a <= zeit < b for a, b in m.get("ausreisser", ())):
            unter = 25.0
        if m.get("soll", n) is not None:
            self.set("sensor.byd_modules", str(m.get("soll", n)), None, init=init)
        steht = m.get("steht", {})
        for t in range(1, tuerme + 1):
            for x in range(1, n + 1):
                alt = steht.get(str(t), steht.get(f"{t}.{x}"))
                if alt is not None and not init:  # meldet sich, aber immer mit denselben Werten
                    self.reported[f"sensor.byd_tower_{t}_module_{x}"] = self.now
                    continue
                mitte = 3290.0 - (unter if (t, x) == (tuerme, m.get("schwach", 1)) else 0)
                zellen = [mitte + (z % 3 - 1) for z in range(32)]
                if not m.get("starr"):  # eine Zelle zappelt: neue Messwerte, gleicher Median
                    zellen[0] -= self.zappel % 2
                zellen = m.get("statt", {}).get(f"{t}.{x}", zellen)
                da = not weg and zellen is not None
                self.set(f"sensor.byd_tower_{t}_module_{x}", "3.29" if da else "unavailable", None, init=init,
                         attrs={"cell_voltages": zellen} if da else {})
                if alt is not None:
                    self.updated[f"sensor.byd_tower_{t}_module_{x}"] = B.T0 - timedelta(seconds=alt)
        alter = m.get("alter", 0)
        if alter:
            for e in self.reported:
                if "_tower_" in e:
                    self.reported[e] = self.now - timedelta(seconds=alter)

    def anfang(self):
        k = self.kw
        ohne = set(k.get("ohne", ()))
        werte = {ZMIN: k.get("zmin", "3.3"), ZMAX: k.get("zmax", "3.34"), SPREAD: k.get("spread", "40.0"), SOC: k.get("soc", "40.0"),
                 STUFE: k.get("stufe", "Aktiv"), MERKER: k.get("merker", ""), HALTEN: k.get("halten", "off"),
                 VORHER: "0.0", ZIEL: k.get("ziel", "50.0"), HWERTE: k.get("hwerte", ""), MODUS: k.get("modus", "Automatik"),
                 SPERRE: k.get("sperre", "off"), KALIB: k.get("kalib", "off"), RES: k.get("reserve", "5.0"),
                 BACKUP: k.get("backup", "off"), NETZ: k.get("netz", "on_grid"), V_STUFE: k.get("v_stufe", "Aus"),
                 V_TAGE: k.get("v_tage", "14.0"), V_WERTE: k.get("v_werte", ""),
                 V_MERKER: k.get("v_merker", ""), WERTE: k.get("werte", "")}
        if "gelernt" in k:
            werte[GELERNT] = k["gelernt"]
        if "kal" in k:  # Sekunden vor dem Start, sonst der Text
            werte[KAL] = k["kal"] if isinstance(k["kal"], str) else (B.T0 - timedelta(seconds=k["kal"])).isoformat()
        for e, v in werte.items():
            if e not in ohne:
                self.set(e, v, None, init=True)
        if "leistung" in k:
            self.set(LEISTUNG, k["leistung"], None, init=True, attrs={"unit_of_measurement": k["einheit"]} if "einheit" in k else None)
        if "mod" in k:
            self.module_melden(init=True)
        self._zeit(BIS, k.get("bis", T0S - TAG), init=True)
        zv = k.get("v_zuletzt", T0S - 20 * TAG)
        if isinstance(zv, str):  # Text wie „2026-11-19 00:00:00“
            self.set(V_ZULETZT, zv, None, init=True, attrs={"timestamp": datetime.strptime(zv, "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc).timestamp()})
        else:
            self._zeit(V_ZULETZT, zv, init=True)
        self._zeit(V_AUSSETZEN, k.get("v_aussetzen", T0S - 30 * TAG), init=True)
        self.lh = k.get("lh", True)
        seit = {HALTEN: TAG}
        seit.update(k.get("seit", {}))
        for e, x in seit.items():
            if e in self.changed:
                self.changed[e] = B.T0 - timedelta(seconds=x)

    def eingaben_vorgabe(self):
        return dict(VORGABE)

    def _zeit(self, e, ts, init=False, parent=None):
        self.set(e, ts_text(ts), None, init=init, parent=parent, attrs={"timestamp": ts})

    def physik(self):
        if self.now.second == 0 and not any(a <= self.zeit() < b for a, b in self.kw.get("ha_aus", ())):
            self.tief_vor = self.tief
            if SOC in self.st and B._is_number(self.st[SOC]):
                self.tief = 101.0 if float(self.st[SOC]) >= 80 else min(self.tief, float(self.st[SOC]))
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent=p[3])
        if "mod" in self.kw and self.zeit() % self.kw["mod"].get("abfrage", 30) == 0:
            self.module_melden()
        if "sonne" in self.kw:
            scheint = any(a <= self.zeit() < b for a, b in self.kw["sonne"])
            if LEISTUNG in self.st and self.now.second == 30:
                self.set(LEISTUNG, "-3000" if scheint else self.kw["leistung"], None)
            if scheint:
                if self.now.second == 30:
                    self.set(SOC, str(min(100.0, float(self.st[SOC]) + 1)), None)
                return
        if "entladen" in self.kw and self.now.second == 30 and self.zeit() // 60 % self.kw["entladen"] == 0:
            self.set(SOC, str(max(5.0, float(self.st[SOC]) - 1)), None)  # der Akku entlädt von selbst (nur beobachtet)
        if not self.lh or self.st.get(HALTEN) != "on":
            return
        ts = self.attrs.get(BIS, {}).get("timestamp")
        if ts is not None and self.now.timestamp() >= ts:  # Laden & Halten endet zu „Halten bis“
            self.set(HALTEN, "off", None, parent="lh")
            return
        if self.now.second != 30:
            return
        soc, z, res = float(self.st[SOC]), float(self.st[ZIEL]), float(self.st[RES])
        geladen = soc < z
        if geladen:
            soc = min(z, soc + 1)
        if soc >= z and res != z:
            res = z
            self.set(RES, str(res), None, parent="lh")
        if not geladen and soc > res:
            soc = max(res, soc - 1)
        if str(soc) != self.st[SOC]:
            self.set(SOC, str(soc), None)

    def nach_zustand(self, e, old, new, user, parent):
        if self.lh and e == HALTEN and new == "off":
            self.pending.append((self.now + timedelta(seconds=5), RES, "5.0", "lh"))

    def _dienst(self, a, ent, data):
        if a == "input_number.set_value":
            assert ent == ZIEL, (a, ent)
            self.gestellt.append((float(data["value"]), float(self.st[SOC]) if B._is_number(self.st[SOC]) else None,
                                  B._is_number(self.st[SOC]) and float(self.st[SOC]) < self.tief_vor))
            self.set(ent, str(float(data["value"])), None, parent="ag")
        elif a == "input_text.set_value":
            assert ent in (MERKER, GELERNT) and isinstance(data["value"], str) and len(data["value"]) <= 255, (ent, data)
            self.set(ent, data["value"], None, parent="ag")
        elif a == "input_datetime.set_datetime":
            assert ent == BIS and isinstance(data["timestamp"], int), (a, ent, data)
            self._zeit(ent, data["timestamp"], parent="ag")
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            assert ent == HALTEN, (a, ent)
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="ag")
        elif a == "input_select.select_option":
            assert ent == STUFE and data["option"] == "Nur beobachten", (a, ent, data)
            self.set(ent, data["option"], None, parent="ag")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    e = {**VORGABE, **e}
    r = AG.AusgleichRollen(zelle_min=ZMIN, zelle_max=ZMAX, spreizung=SPREAD, soc=SOC, stufe=STUFE, merker=MERKER, halten=HALTEN,
                           bis=BIS, ziel=ZIEL, modus=MODUS, sperre=SPERRE, kalib=KALIB, reserve=RES, werte=WERTE, halten_werte=HWERTE,
                           gelernt=e["learn_entity"] or None, kal_letzte=e["cal_last_entity"] or None,
                           leistung=LEISTUNG,
                           backup=(BACKUP,), netzstatus=(NETZ,), voll_stufe=V_STUFE, voll_zuletzt=V_ZULETZT, voll_tage=V_TAGE,
                           voll_werte=V_WERTE, voll_aussetzen=V_AUSSETZEN,
                          voll_merker=V_MERKER)
    v = AG.AusgleichEinstellungen()
    zu = {"start_time": "start", "end_time": "ende", "start_soc_max": "start_soc_max", "top": "oben", "window": "fenster",
          "window_cell_min": "fenster_zelle", "window_spread_min": "fenster_spreizung", "end_spread": "ende_spreizung",
          "end_minutes": "ende_minuten", "check_minutes": "pruef_minuten", "hold_cell_min": "halte_zelle",
          "cell_max_abort": "zelle_abbruch", "soc_abort": "soc_abbruch", "top_hours": "oben_stunden",
          "full_check_time": "pruefzeit", "full_retry_days": "neuer_versuch", "search": "suche",
          "search_mv": "such_mv", "search_minutes": "such_minuten", "search_low": "such_unten"}
    return AG.Ausgleich(r, AG.AusgleichEinstellungen(sprache=sprache, **{n: e.get(k, getattr(v, n)) for k, n in zu.items()}))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st.get(MERKER, "")
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[0], x[2], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def add_s(name, minuten, check, **kw):  # Szenario mit Startzeit 15:31:30
        add(name, minuten, check, **{**kw, "eingaben": {**ST, **kw.get("eingaben", {})}})

    def c_nichts(s):
        return not s.spur, f"Spur {s.spur[:4]}"

    LAGE = ("Ladestand 40 % · tiefste Zelle 3.300 V · höchste 3.340 V · Spreizung 40 mV",
            "state of charge 40 % · lowest cell 3.300 V · highest 3.340 V · spread 40 mV")

    # ---- Startzeit ----
    def c1(s):
        m = merker(s)
        return (m == {"s": "laden", "t": JETZT, "e": MORGEN_12, "z": 50.0, "g": 80} and s.st[ZIEL] == "80.0" and s.st[HALTEN] == "on"
                and s.attrs[BIS]["timestamp"] == MORGEN_12 and [d[1] for d in dienste(s)] == [
                    "input_text.set_value", "input_number.set_value", "input_datetime.set_datetime", "input_boolean.turn_on"]
                and logs(s) in ([f"startet: lädt bis 80 %, senkt dann auf 70 % und hält bis 10.12. 12:00 · {LAGE[0]}"],
                                [f"starts: charges to 80 %, then lowers to 70 % and holds until 10 Dec 12:00 · {LAGE[1]}"])), \
            f"Merker {m}, Logbuch {logs(s)}"
    add_s("1 Startzeit, Aktiv: startet (80 %, Fenster 70 %, bis morgen 12:00)", 2, c1, lh=False)

    def c2(s):
        m = merker(s)
        return (m == {"s": "beob", "w": "", "d": "2026-12-09"} and not dienste(s, "input_boolean.turn_on")
                and len(logs(s, "würde starten (nur beobachtet): lädt bis 80 %", "would start (observed only): charges to 80 %")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add_s("2 Startzeit, Nur beobachten: würde starten", 2, c2, stufe="Nur beobachten")

    def c_beob_aus(de, en, w):
        def c(s):
            m = merker(s)
            return (m == {"s": "beob", "w": w, "d": "2026-12-09"} and len(logs(s, f"würde aussetzen: {de}", f"would skip: {en}")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c
    add_s("3 Nur beobachten, Akku-Modus „Entladen“: würde aussetzen", 2,
        c_beob_aus("Akku-Modus ist „Entladen“", "battery mode is “Discharge”", "modus"), stufe="Nur beobachten", modus="Entladen")

    def c_aus(de, en, w):
        def c(s):
            m = merker(s)
            return (m == {"s": "aus", "w": w, "d": "2026-12-09"} and not dienste(s, "input_boolean.turn_on")
                    and len(logs(s, f"setzt heute aus: {de}", f"skips today: {en}")) == 1), f"Merker {m}, Logbuch {logs(s)}"
        return c
    add_s("4 Laden & Halten läuft schon: setzt aus", 2, c_aus("Laden & Halten läuft schon", "charge & hold is already running", "halten"),
        halten="on", bis=T0S + 5 * STD)
    add_s("5 Notstrom (Binärsensor): setzt aus", 2, c_aus("Stromausfall erkannt", "power outage detected", "notstrom"), backup="on")
    add_s("6 Netzstatus off_grid_operating: setzt aus", 2, c_aus("Stromausfall erkannt", "power outage detected", "notstrom"),
        netz="off_grid_operating")
    add_s("7 Laden & Halten über Entladesperre (s: 1): setzt aus", 2,
        c_aus("Laden & Halten hält über die Entladesperre", "charge & hold holds via the discharge block", "art"), hwerte='{"s":1}')
    add_s("8 Laden & Halten über Entladesperre (s: true): setzt aus", 2,
        c_aus("Laden & Halten hält über die Entladesperre", "charge & hold holds via the discharge block", "art"), hwerte='{"s":true}')
    add_s("9 Laden & Halten über Entladesperre (s: \"on\"): setzt aus", 2,
        c_aus("Laden & Halten hält über die Entladesperre", "charge & hold holds via the discharge block", "art"), hwerte='{"s":"on"}')
    add_s("10 Laden & Halten lädt nicht aus dem Netz (n: 0): setzt aus", 2,
        c_aus("Laden & Halten lädt nicht aus dem Netz", "charge & hold does not charge from the grid", "netz"), hwerte='{"n":0}')
    add_s("11 Laden & Halten lädt nicht aus dem Netz (n: false): setzt aus", 2,
        c_aus("Laden & Halten lädt nicht aus dem Netz", "charge & hold does not charge from the grid", "netz"), hwerte='{"n":false}')
    add_s("12 Laden & Halten lädt nicht aus dem Netz (n: \"off\"): setzt aus", 2,
        c_aus("Laden & Halten lädt nicht aus dem Netz", "charge & hold does not charge from the grid", "netz"), hwerte='{"n":"off"}')
    add_s("13 Feinwerte von Laden & Halten s: 0, n: 1: startet", 2,
        lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), hwerte='{"s":0,"n":1}', lh=False)
    add_s("14 Kalibrierhilfe greift ein: setzt aus", 2,
        c_aus("die Kalibrierhilfe greift ein", "the calibration aid is intervening", "kalib"), kalib="on")
    add_s("15 Vollladen fällig (Prüfzeit 01:00 vor Ende): setzt aus", 2, c_aus("Vollladen ist fällig", "full charge is due", "voll"),
        v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG)
    add_s("16 Vollladen-Prüfzeit nach dem Ende (Feinwert 13:00): startet", 2,
        lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG,
        v_werte='{"u":"13:00"}', lh=False)
    add_s("17 Vollladen ausgesetzt bis nach der Prüfzeit: startet", 2,
        lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG,
        v_aussetzen=T0S + 12 * STD, lh=False)
    add_s("18 Vollladen „zuletzt voll“ 00:00:00 (unbekannt): startet", 2,
        lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), v_stufe="Aktiv", v_zuletzt="2026-11-19 00:00:00", lh=False)
    add_s("19 Vollladen nur alle 30 Tage: startet", 2,
        lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG, v_tage="30.0", lh=False)
    add_s("20 höchste Zelle nicht lesbar: setzt aus (Sensoren)", 2,
        c_aus("Zell-Sensoren, Ladestand oder Notstromreserve nicht lesbar", "cell sensors, state of charge or backup reserve not readable",
              "sensor"), zmax="unavailable")
    add_s("21 Spreizung 1000 mV: setzt aus (Sensoren)", 2,
        c_aus("Zell-Sensoren", "cell sensors", "sensor"), spread="1000.0")
    add_s("22 tiefste Zelle 2,5 V: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), zmin="2.5")
    add_s("23 Notstromreserve nicht lesbar: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), reserve="unavailable")
    add_s("24 Ladestand 45 %: setzt aus", 2, c_aus("Ladestand nicht unter 45 %", "state of charge not below 45 %", "soc"), soc="45.0")
    add_s("25 Laden & Halten läuft und Akku-Modus anders: Grund Laden & Halten", 2,
        c_aus("Laden & Halten läuft schon", "charge & hold is already running", "halten"), halten="on", bis=T0S + 5 * STD, modus="Entladen")

    def c26(s):
        return (s.st[MERKER] == "" and [d[1] for d in dienste(s)] == ["input_text.set_value"] and not s.logbuch), f"Spur {s.spur}"
    add("26 Stufe Aus, Merker gefüllt: leert ihn (einmal)", 3, c26, stufe="Aus", merker=mk(s="fertig", t=T0S - TAG, w="hand"))
    add("27 Stufe Aus, Merker leer: nichts", 3, c_nichts, stufe="Aus")
    add_s("28 Stufe nicht lesbar: nichts", 2, c_nichts, stufe="unavailable")
    add_s("29 Merker fehlt: nichts", 2, c_nichts, ohne=[MERKER])
    add_s("30 Merker unavailable: nichts", 2, c_nichts, merker="unavailable")
    add_s("31 Laden & Halten nicht lesbar: nichts", 2, c_nichts, halten="unavailable")
    add_s("32 Merker frisch angelegt (unknown): startet", 2, lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"),
        merker="unknown", lh=False)
    add_s("33 Merker kein JSON: startet", 2, lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), merker="{kaputt", lh=False)

    # ---- Eingaben: oben, Fenster, Ende ----
    def c_ziele(oben, fenster, bis=MORGEN_12):
        def c(s):
            m = merker(s)
            return (m.get("g") == oben and m.get("e") == bis and s.st[ZIEL] == str(float(oben))
                    and len(logs(s, f"lädt bis {oben} %, senkt dann auf {fenster} %", f"charges to {oben} %, then lowers to {fenster} %")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c
    add_s("34 Eingabe oben 72, Fenster 70 → 67 (ganze Prozent)", 2, c_ziele(72, 67), eingaben={"top": 72}, lh=False)
    add_s("35 Eingabe oben 90 → 85, Fenster 85 → 80", 2, c_ziele(85, 80), eingaben={"top": 90, "window": 85}, lh=False)
    add_s("36 Eingabe oben 50 → 60, Fenster 40 → 50", 2, c_ziele(60, 50), eingaben={"top": 50, "window": 40}, lh=False)
    add_s("37 Eingabe Fenster 62 (ganze Prozent)", 2, c_ziele(80, 62), eingaben={"window": 62}, lh=False)
    add_s("38 Endzeit genau 6 h nach Start: heute", 2, c_ziele(80, 70, JETZT + 6 * STD), eingaben={"end_time": "21:31:30"}, lh=False)
    add_s("39 Endzeit 1 s weniger als 6 h nach Start: morgen", 2, c_ziele(80, 70, JETZT - 1 + 6 * STD + TAG),
        eingaben={"end_time": "21:31:29"}, lh=False)
    add_s("40 Eingabe Start-Ladestand höchstens 30 %: setzt aus", 2, c_aus("Ladestand nicht unter 30 %", "state of charge not below 30 %", "soc"),
        eingaben={"start_soc_max": 30})

    # ---- ein ganzer Durchgang ----
    def c41(s):
        ls = s.logbuch
        m = merker(s)
        txt = [x for _, x in ls]
        return (len(ls) == 7 and m == {"s": "fertig", "t": JETZT, "w": "ausgeglichen"} and s.st[ZIEL] == "50.0"
                and s.st[STUFE] == "Nur beobachten" and s.st[HALTEN] == "off"
                and (txt[-1].startswith("beendet · Ziel wieder 50 % · Stufe zurück auf „Nur beobachten“")
                     or txt[-1].startswith("ended · target back to 50 % · stage back to “Observe” (choose “Active” again for a new run) · "))), \
            f"Merker {m}, Logbuch {txt}"
    add_s("41 ganzer Durchgang: laden, senken, Fenster, geprüft, ausgeglichen, Ende", 130, c41,
          ereignisse=[(80 * MIN, SPREAD, "15.0", None)])

    # ---- laufender Durchgang ----
    def c42(s):
        m = merker(s)
        return (m.get("s") == "senken" and m.get("g") == 70 and s.st[ZIEL] == "70.0"
                and len(logs(s, "hält oben (80 %): Ziel 70 % – das Haus entlädt den Akku ins Fenster",
                             "holds at the top (80 %): target 70 %")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("42 laden: Akku hält oben (Reserve 80): senkt das Ziel", 2, c42, merker=lauf_merker(), ziel="80.0", halten="on", soc="79.0",
        bis=MORGEN_12)
    add("43 laden, Reserve erst 78: nichts", 2, c_nichts, merker=lauf_merker(), ziel="80.0", halten="on", soc="80.0", reserve="78.0",
        bis=MORGEN_12, lh=False)
    add("44 laden, Akku-Modus nicht Automatik: senkt nicht", 2, c_nichts, merker=lauf_merker(), ziel="80.0", halten="on", soc="80.0",
        reserve="80.0", bis=MORGEN_12, modus="Laden aus Netz", lh=False)

    def c45(s):
        m = merker(s)
        return (m.get("s") == "fenster" and m.get("f") == T0S + 60
                and len(logs(s, "im Fenster (70 %), hält bis 10.12. 13:00", "in the window (70 %), holds until 10 Dec 13:00")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("45 senken: Akku im Fenster (70,5 %): im Fenster (hält bis 13:00 aus dem Merker)", 2, c45,
        merker=lauf_merker("senken", g=70, e=MORGEN_12 + STD), ziel="70.0", halten="on", soc="70.5", reserve="70.0", bis=MORGEN_12 + STD,
        lh=False)
    add("46 senken, Ladestand 71 %: nichts", 2, c_nichts, merker=lauf_merker("senken", g=70), ziel="70.0", halten="on", soc="71.0",
        reserve="70.0", bis=MORGEN_12, lh=False)
    add("47 senken, Reserve noch 71 %: nichts", 2, c_nichts, merker=lauf_merker("senken", g=70), ziel="70.0", halten="on", soc="70.0",
        reserve="71.0", bis=MORGEN_12, lh=False)
    F = dict(ziel="70.0", halten="on", soc="70.0", reserve="70.0", bis=MORGEN_12, lh=False)

    def fenster_merker(f_vor=19 * MIN, **x):
        return lauf_merker("fenster", g=70, f=T0S - f_vor, **x)

    def c48(s):
        m = merker(s)
        return (m.get("c") == 1 and len(logs(s, "Fenster passt (tiefste Zelle und Spreizung hoch genug) – hält weiter",
                                             "window fits")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("48 Fenster seit 20 min, Zelle 3,30 V, Spreizung 40 mV: passt", 2, c48, merker=fenster_merker(), **F)
    add("49 Fenster seit 19:59 min: noch nichts", 1, c_nichts, merker=fenster_merker(19 * MIN - 1), **F)

    def c_ende(wort_de, wort_en, warum_de, warum_en, w):
        def c(s):
            m = merker(s)
            return (m.get("s") == "ende" and m.get("w") == w and s.attrs[BIS]["timestamp"] == T0S + 60
                    and len(logs(s, f"{wort_de}: {warum_de}", f"{wort_en}: {warum_en}")) == 1), f"Merker {m}, Logbuch {logs(s)}"
        return c
    VERFEHLT = ("Fenster verfehlt: nach 20 min tiefste Zelle nicht über 3.21 V oder Spreizung unter 25 mV – hier gleicht das BMS wohl nicht aus",
                "window missed: after 20 min lowest cell not above 3.21 V or spread below 25 mV – the BMS probably does not balance here")
    add("50 Fenster, Zelle 3,205 V: verfehlt", 2, c_ende("endet", "ends", *VERFEHLT, "verfehlt"), merker=fenster_merker(), zmin="3.205", **F)
    add("51 Fenster, Spreizung 24 mV: verfehlt", 2, c_ende("endet", "ends", *VERFEHLT, "verfehlt"), merker=fenster_merker(), spread="24.0", **F)
    UNLESBAR = ("Fenster verfehlt: tiefste Zelle oder Spreizung nicht lesbar", "window missed: lowest cell or spread not readable")
    WEG = {ZMIN: 900, SPREAD: 900}  # schon beim Start 15 min nicht lesbar
    add("52 Fenster, Spreizung seit 15 min nicht lesbar: verfehlt", 2, c_ende("endet", "ends", *UNLESBAR, "verfehlt"), merker=fenster_merker(),
        spread="unavailable", seit=WEG, **F)
    add("52b … erst kurz: wartet", 13, c_nichts, merker=fenster_merker(), spread="unavailable", seit={SPREAD: 60}, **F)
    add("52c … genau 15 min zum Takt: verfehlt", 1, c_ende("endet", "ends", *UNLESBAR, "verfehlt"), merker=fenster_merker(), spread="unavailable",
        seit={SPREAD: 840}, **F)
    add("52d … 1 s weniger: wartet", 1, c_nichts, merker=fenster_merker(), spread="unavailable", seit={SPREAD: 839}, **F)
    add("52e … kommt wieder und reicht: passt", 5, lambda s: (merker(s).get("c") == 1 and len(logs(s)) == 1, f"{merker(s)} {logs(s)}"), merker=fenster_merker(),
        spread="unavailable", ereignisse=[[150, SPREAD, "40.0", None]], seit={SPREAD: 60}, **F)
    add("52f Zelle kurz weg, Spreizung schon zu klein: wartet trotzdem", 5, c_nichts, merker=fenster_merker(), spread="10.0", zmin="unavailable",
        seit={ZMIN: 60}, **F)
    add("52g Spreizung kurz weg, Zelle schon zu tief: wartet trotzdem", 5, c_nichts, merker=fenster_merker(), zmin="3.205", spread="unknown",
        seit={SPREAD: 60}, **F)
    add("52h Spreizung 1200 mV (unmöglich, aber eine Zahl): verfehlt sofort, nicht lesbar", 2, c_ende("endet", "ends", *UNLESBAR, "verfehlt"),
        merker=fenster_merker(), spread="1200", **F)
    add("52i Zelle 2,1 V (unmöglich): ebenso", 2, c_ende("endet", "ends", *UNLESBAR, "verfehlt"), merker=fenster_merker(), zmin="2.1", **F)
    add("53 Fenster, Zelle genau 3,21 V und Spreizung 25 mV: passt", 2, c48, merker=fenster_merker(), zmin="3.21", spread="25.0", **F)
    add("54 Eingaben Prüfung 10 min, 3,25 V, 30 mV: verfehlt mit diesen Zahlen", 2,
        c_ende("endet", "ends", "Fenster verfehlt: nach 10 min tiefste Zelle nicht über 3.25 V oder Spreizung unter 30 mV",
               "window missed: after 10 min lowest cell not above 3.25 V or spread below 30 mV", "verfehlt"),
        merker=fenster_merker(9 * MIN), zmin="3.24", **F, eingaben={"check_minutes": 10, "window_cell_min": 3.25, "window_spread_min": 30})

    def c55(s):
        m = merker(s)
        return (m.get("n") == T0S + 60 and len(logs(s, "Spreizung unter 20 mV – bleibt sie 45 min darunter, endet der Durchgang · Ladestand",
                                                    "spread below 20 mV – if it stays below for 45 min, the run ends · state of charge")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("55 geprüft, Spreizung 15 mV: merkt sich die Zeit", 2, c55, merker=fenster_merker(c=1), spread="15.0", **F)
    add("56 geprüft, Spreizung 20 mV: nichts", 2, c_nichts, merker=fenster_merker(c=1), spread="20.0", **F)
    AUSGEGL = ("ausgeglichen: Spreizung 45 min unter 20 mV", "balanced: spread 45 min below 20 mV")
    add("57 Spreizung seit 45 min unter 20 mV: ausgeglichen", 2, c_ende("endet", "ends", *AUSGEGL, "ausgeglichen"),
        merker=fenster_merker(c=1, n=T0S - 44 * MIN), spread="15.0", **F)
    add("58 Spreizung seit 44 min unter 20 mV: noch nicht", 1, c_nichts, merker=fenster_merker(c=1, n=T0S - 43 * MIN - 1), spread="15.0", **F)

    def c59(s):
        m = merker(s)
        return (m.get("n") == 0 and not s.logbuch and len(dienste(s)) == 1), f"Merker {m}, Spur {s.spur}"
    add("59 Spreizung wieder 30 mV: vergisst die Zeit (still)", 2, c59, merker=fenster_merker(c=1, n=T0S - 10 * MIN), spread="30.0", **F)
    add("60 Spreizung nicht lesbar: nichts", 2, c_nichts, merker=fenster_merker(c=1, n=T0S - 10 * MIN), spread="unavailable", **F)
    add("61 Eingaben Ende 30 min unter 10 mV", 2,
        c_ende("endet", "ends", "ausgeglichen: Spreizung 30 min unter 10 mV", "balanced: spread 30 min below 10 mV", "ausgeglichen"),
        merker=fenster_merker(c=1, n=T0S - 29 * MIN), spread="9.0", **F, eingaben={"end_minutes": 30, "end_spread": 10})

    # ---- Abbrüche, Stufe, von Hand ----
    L = dict(merker=lauf_merker(), ziel="80.0", halten="on", bis=MORGEN_12, lh=False)
    add("62 Stufe auf Nur beobachten beim Laden: endet über „Halten bis“", 2,
        c_ende("endet", "ends", "Stufe „Nur beobachten“", "stage “Observe”", "stufe"), **L, stufe="Nur beobachten")
    add("63 Stufe Aus beim Laden: endet", 2, c_ende("endet", "ends", "Stufe „Aus“", "stage “Off”", "stufe"), **L, stufe="Aus")
    add("64 Zelle über 3,65 V: bricht ab", 2, c_ende("bricht ab", "aborts", "eine Zelle über 3.65 V", "a cell above 3.65 V", "zelle_hoch"),
        **L, zmax="3.66")
    add("65 Eingabe Abbruch 3,5 V: bricht ab bei 3,51 V", 2,
        c_ende("bricht ab", "aborts", "eine Zelle über 3.50 V", "a cell above 3.50 V", "zelle_hoch"), **L, zmax="3.51",
        eingaben={"cell_max_abort": 3.5})
    add("66 Ladestand 86 %: bricht ab", 2, c_ende("bricht ab", "aborts", "Ladestand über 85 %", "state of charge above 85 %", "soc_hoch"),
        **L, soc="86.0")
    add("67 Stromausfall: bricht ab", 2, c_ende("bricht ab", "aborts", "Stromausfall erkannt", "power outage detected", "notstrom"),
        **L, backup="on")
    add("68 Entladesperre greift: bricht ab", 2,
        c_ende("bricht ab", "aborts", "Laden & Halten hält über die Entladesperre", "charge & hold holds via the discharge block", "sperre"),
        **L, sperre="on")
    add("69 Akku-Modus anders beim Senken: bricht ab", 2,
        c_ende("bricht ab", "aborts", "Akku-Modus ist „Entladen“", "battery mode is “Discharge”", "modus"),
        merker=lauf_merker("senken", g=70), ziel="70.0", halten="on", soc="75.0", reserve="70.0", bis=MORGEN_12, lh=False, modus="Entladen")
    add("70 Akku-Modus anders beim Laden: kein Abbruch", 2, c_nichts, **L, modus="Entladen")
    add("71 tiefste Zelle 3,19 V im Fenster: bricht ab", 2,
        c_ende("bricht ab", "aborts", "tiefste Zelle im Halten unter 3.20 V", "lowest cell below 3.20 V while holding", "zelle_tief"),
        merker=fenster_merker(c=1), zmin="3.19", **F)
    add("72 tiefste Zelle 3,19 V beim Senken: kein Abbruch", 2, c_nichts, merker=lauf_merker("senken", g=70), ziel="70.0", halten="on",
        soc="75.0", reserve="70.0", bis=MORGEN_12, lh=False, zmin="3.19")
    add("73 nach 6 h noch nicht oben: bricht ab", 2,
        c_ende("bricht ab", "aborts", "nach 6 Stunden noch nicht bei 80 %", "after 6 hours still not at 80 %", "oben_nicht"),
        merker=lauf_merker(t=T0S + 60 - 6 * STD - 1), ziel="80.0", halten="on", bis=MORGEN_12, lh=False)
    add("74 nach genau 6 h: noch kein Abbruch", 1, c_nichts, merker=lauf_merker(t=T0S + 60 - 6 * STD), ziel="80.0", halten="on",
        bis=MORGEN_12, lh=False)
    add("75 Zelle hoch und Ladestand hoch: Grund Zelle", 2,
        c_ende("bricht ab", "aborts", "eine Zelle über 3.65 V", "a cell above 3.65 V", "zelle_hoch"), **L, zmax="3.7", soc="90.0")

    def c_hand(de, en):
        def c(s):
            m = merker(s)
            return (m == {"s": "fertig", "t": T0S - 10 * MIN, "w": "hand"} and len(dienste(s)) == 1
                    and len(logs(s, f"hält sich heraus: {de} von Hand geändert", f"stays out: {en} changed by hand")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c
    add("76 Ziel von Hand geändert: hält sich heraus", 2, c_hand("Ziel", "target"), **{**L, "ziel": "60.0"})
    add("77 „Halten bis“ von Hand geändert: hält sich heraus", 2, c_hand("„Halten bis“", "“Hold until”"), **{**L, "bis": MORGEN_12 + STD})

    def c78(s):
        m = merker(s)
        return (m == {"s": "fertig", "t": T0S - 10 * MIN, "w": "lh"} and s.st[HALTEN] == "off"
                and len(logs(s, "Laden & Halten hat 10 min nach „Halten bis“ nicht beendet", "charge & hold has not ended 10 min after")) == 1
                and len(logs(s, "beendet · Ziel wieder 50 %", "ended · target back to 50 %")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("78 Laden & Halten endet 10 min nach „Halten bis“ nicht: Schalter aus, dann Ende", 3, c78,
        merker=lauf_merker(e=T0S - 540), ziel="80.0", halten="on", bis=T0S - 540, lh=False)
    add("79 9:59 min nach „Halten bis“: noch nicht", 1, c_nichts, merker=lauf_merker(e=T0S - 539), ziel="80.0", halten="on",
        bis=T0S - 539, lh=False)

    def c80(s):
        m = merker(s)
        return (m.get("w") == "stufe" and s.st[HALTEN] == "off" and len(logs(s, "Schalter aus", "Switch off")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("80 nach Abbruch („ende“) endet Laden & Halten nicht: Schalter aus, Grund bleibt", 3, c80,
        merker=lauf_merker("ende", e=MORGEN_12, w="stufe"), ziel="80.0", halten="on", bis=T0S - 540, lh=False)
    add("81 nach Abbruch, „Halten bis“ erst vor 9:59 min: nichts", 1, c_nichts, merker=lauf_merker("ende", w="stufe"), ziel="80.0",
        halten="on", bis=T0S - 539, lh=False)

    # ---- Ende ----
    def c_beendet(ziel, stufe_zurueck, z_text=None):
        def c(s):
            m = merker(s)
            n = [d[1] for d in dienste(s)]
            soll = (["input_number.set_value"] if ziel else []) + ["input_text.set_value"] + \
                (["input_select.select_option"] if stufe_zurueck else [])
            de = "beendet" + (f" · Ziel wieder {z_text} %" if ziel else "") + (" · Stufe zurück" if stufe_zurueck else " · Ladestand")
            en = "ended" + (f" · target back to {z_text} %" if ziel else "") + (" · stage back" if stufe_zurueck else " · state of charge")
            return (n == soll and m.get("s") == "fertig" and len(logs(s, de, en)) == 1), f"Spur {s.spur}"
        return c
    E = dict(halten="off", seit={HALTEN: 40}, bis=T0S - 40, lh=False)
    add("82 Laden & Halten länger aus: Ende, Ziel zurück, Stufe zurück", 1, c_beendet(True, True, "50"),
        merker=lauf_merker("fenster", g=70, c=1), ziel="70.0", **E)
    add("83 Ende bei Nur beobachten: Stufe bleibt", 1, c_beendet(True, False, "50"), merker=lauf_merker("ende", g=70, w="stufe"),
        ziel="70.0", stufe="Nur beobachten", **E)
    add("84 Ende, Ziel inzwischen anders: nicht zurück", 1, c_beendet(False, True), merker=lauf_merker("ende", g=70, w="zelle_tief"),
        ziel="65.0", **E)
    add("85 Ende, Ziel vorher 5 %: nicht zurück", 1, c_beendet(False, True), merker=lauf_merker("ende", g=70, z=5.0, w="verfehlt"),
        ziel="70.0", **E)
    add("86 Ende, Ziel vorher 62,7 %: zurück auf 62.7, Text 62", 1, c_beendet(True, True, "62"),
        merker=lauf_merker("ende", g=70, z=62.7, w="verfehlt"), ziel="70.0", **E)
    add("87 Laden & Halten erst 29 s aus: noch kein Ende", 1, c_nichts, merker=lauf_merker("fenster", g=70), ziel="70.0", halten="off",
        seit={HALTEN: 29 - 60}, bis=T0S - 20, lh=False)
    add("87b Laden & Halten genau 30 s aus: Ende", 1, c_beendet(True, True, "50"), merker=lauf_merker("fenster", g=70), ziel="70.0",
        halten="off", seit={HALTEN: 30 - 60}, bis=T0S - 20, lh=False)

    def c88(s):
        return (merker(s) == {"s": "fertig", "t": T0S - 10 * MIN, "w": "verfehlt"}), f"Merker {merker(s)}"
    add("88 Ende: Merker behält Start und Grund", 1, c88, merker=lauf_merker("ende", g=70, w="verfehlt"), ziel="70.0", **E)

    # ---- Startzeit mitten im Durchgang, Takt zur Startzeit ----
    add_s("89 Startzeit während eines Durchgangs: kein neuer Start", 2, c_nichts, merker=lauf_merker(), ziel="80.0", halten="on",
        soc="60.0", bis=MORGEN_12, lh=False)
    add_s("90 Startzeit nach „fertig“: startet neu", 2, lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"),
        merker=mk(s="fertig", t=T0S - TAG, w="ausgeglichen"), lh=False)

    def c91(s):
        return (len(logs(s)) == 1 and merker(s).get("s") == "laden"), f"Logbuch {logs(s)}"
    add("91 Startzeit mit Sekunden (15:30:30): startet zur Sekunde", 1, c91, eingaben={"start_time": "15:30:30"}, lh=False)

    def c92(s):
        n = dienste(s, "input_text.set_value")
        return (len(n) == 2 and merker(s).get("n") == 0 and not s.logbuch), f"Spur {s.spur}"
    add("92 Startzeit fällt auf den Takt, Durchgang läuft: beide Auslöser laufen (wie 1.x)", 2, c92,
        merker=fenster_merker(c=1, n=T0S - 10 * MIN), spread="30.0", **F, eingaben={"start_time": "15:31:00"})

    def c93(s):
        n = dienste(s, "input_text.set_value")
        return (len(n) == 1 and merker(s).get("s") == "laden" and len(logs(s)) == 1), f"Spur {s.spur}"
    add("93 Startzeit fällt auf den Takt, kein Durchgang: nur der Start läuft", 2, c93, eingaben={"start_time": "15:31:00"}, lh=False)
    add_s("94 Endzeit ohne Sekunden (12:00)", 2, c_ziele(80, 70), eingaben={"end_time": "12:00"}, lh=False)
    add("95 Startzeit ohne Sekunden (15:32)", 3, lambda s: (merker(s).get("t") == T0S + 120, f"Merker {merker(s)}"),
        eingaben={"start_time": "15:32"}, lh=False)
    add_s("96 oben und Fenster leer: 80 und 70", 2, c_ziele(80, 70), eingaben={"top": "", "window": ""}, lh=False)
    add_s("97 Laden & Halten über Entladesperre (s: \"1\"): setzt aus", 2, c_aus("Laden & Halten hält über die Entladesperre",
          "charge & hold holds via the discharge block", "art"), hwerte='{"s":"1"}')
    add_s("98 Laden & Halten über Entladesperre (s: \"true\"): setzt aus", 2, c_aus("Laden & Halten hält über die Entladesperre",
          "charge & hold holds via the discharge block", "art"), hwerte='{"s":"true"}')
    add_s("99 Laden & Halten lädt nicht aus dem Netz (n: \"0\"): setzt aus", 2,
          c_aus("Laden & Halten lädt nicht aus dem Netz", "charge & hold does not charge from the grid", "netz"), hwerte='{"n":"0"}')
    add_s("100 Laden & Halten lädt nicht aus dem Netz (n: \"false\"): setzt aus", 2,
          c_aus("Laden & Halten lädt nicht aus dem Netz", "charge & hold does not charge from the grid", "netz"), hwerte='{"n":"false"}')
    VOLL = ("Vollladen ist fällig", "full charge is due", "voll")
    add_s("101 Vollladen-Prüfzeit 24:00 (ungültig): Vorgabe 01:00 gilt, setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv",
          v_zuletzt=MORGEN_01 - 14 * TAG, v_werte='{"u":"24:00"}')
    add_s("102 tiefste Zelle 3,8 V: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), zmin="3.8")
    add_s("103 höchste Zelle 3,8 V: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), zmax="3.8")
    add_s("104 Spreizung 0 mV: startet", 2, lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"), spread="0.0", lh=False)
    add_s("105 Vollladen-Prüfzeit genau zur Startzeit: setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG,
          eingaben={"full_check_time": "15:31:30"})
    add_s("106 Vollladen-Prüfzeit genau zur Endzeit: startet", 2, lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}"),
          v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG, eingaben={"full_check_time": "12:00:00"}, lh=False)
    add_s("107 zuletzt voll genau 14 Tage vor der Prüfzeit: setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv", v_zuletzt=MORGEN_01 - 14 * TAG)
    add_s("108 Vollladen ausgesetzt genau bis zur Prüfzeit: setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG,
          v_aussetzen=MORGEN_01)
    add_s("109 Ladestand nicht lesbar: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), soc="unavailable")
    add("110 laden, höchste Zelle genau 3,65 V: kein Abbruch", 2, c_nichts, **L, zmax="3.65")
    add("111 laden, höchste Zelle nicht lesbar: kein Abbruch", 2, c_nichts, **L, zmax="unavailable")
    add("112 laden, Ladestand genau 85 %: kein Abbruch", 2, c_nichts, **L, soc="85.0")
    add("113 Akku-Modus anders im Fenster: bricht ab", 2,
        c_ende("bricht ab", "aborts", "Akku-Modus ist „Entladen“", "battery mode is “Discharge”", "modus"), merker=fenster_merker(c=1),
        **{**F, "modus": "Entladen"})
    add("114 Fenster, tiefste Zelle genau 3,2 V: kein Abbruch", 2, c_nichts, merker=fenster_merker(c=1), **{**F, "zmin": "3.2"})
    add("115 Fenster, tiefste Zelle nicht lesbar: kein Abbruch", 2, c_nichts, merker=fenster_merker(c=1), **{**F, "zmin": "unavailable"})
    add("116 nach Abbruch, „Halten bis“ ohne Zeit (0): nichts", 2, c_nichts, merker=lauf_merker("ende", e=0, w="stufe"), ziel="80.0",
        halten="on", bis=0, lh=False)
    add("117 laden ohne Endzeit im Merker und in „Halten bis“: nichts", 2, c_nichts, merker=lauf_merker(e=0), ziel="80.0", halten="on",
        bis=0, lh=False)
    add("118 laden, Reserve und Ladestand genau 79 %: senkt", 2, c42, merker=lauf_merker(), ziel="80.0", halten="on", soc="79.0",
        reserve="79.0", bis=MORGEN_12, lh=False)
    add("119 senken, Reserve genau 70,5 %: im Fenster", 2,
        lambda s: (merker(s).get("s") == "fenster", f"Merker {merker(s)}"), merker=lauf_merker("senken", g=70), ziel="70.0",
        halten="on", soc="70.0", reserve="70.5", bis=MORGEN_12, lh=False)
    add("120 Fenster seit 20 min, tiefste Zelle nicht lesbar: verfehlt", 2, c_ende("endet", "ends", *UNLESBAR, "verfehlt"),
        merker=fenster_merker(), seit=WEG, **{**F, "zmin": "unavailable"})

    def c121(s):
        return (len(logs(s, "endet: Stufe „Nur beobachten“ · Ladestand – % · tiefste Zelle – V · höchste – V · Spreizung – mV",
                         "ends: stage “Observe” · state of charge – % · lowest cell – V · highest – V · spread – mV")) == 1), \
            f"Logbuch {logs(s)}"
    add("121 Stufe Nur beobachten, nichts lesbar: endet, Lage mit Strichen", 2, c121, **L, stufe="Nur beobachten", soc="unavailable",
        zmin="unavailable", zmax="unavailable", spread="unavailable")
    add("122 Ende, Ziel vorher genau 10 %: zurück auf 10", 1, c_beendet(True, True, "10"),
        merker=lauf_merker("ende", g=70, z=10.0, w="verfehlt"), ziel="70.0", **E)

    add_s("124 höchste Zelle 2,5 V: setzt aus (Sensoren)", 2, c_aus("Zell-Sensoren", "cell sensors", "sensor"), zmax="2.5")
    add("125 Eingabe 4 Stunden: nach 4 h noch nicht oben, bricht ab", 2,
        c_ende("bricht ab", "aborts", "nach 4 Stunden noch nicht bei 80 %", "after 4 hours still not at 80 %", "oben_nicht"),
        merker=lauf_merker(t=T0S + 60 - 4 * STD - 1), ziel="80.0", halten="on", bis=MORGEN_12, lh=False, eingaben={"top_hours": 4})
    add("126 Eingabe Ende unter 10 mV, Spreizung 15: merkt nichts", 2, c_nichts, merker=fenster_merker(c=1), spread="15.0", **F,
        eingaben={"end_spread": 10})
    add_s("127 Entladesperre und kein Netzladen zugleich: Grund Entladesperre", 2,
          c_aus("Laden & Halten hält über die Entladesperre", "charge & hold holds via the discharge block", "art"), hwerte='{"s":1,"n":0}')
    add("128 Eingabe Spreizung im Fenster 30 mV, Spreizung 28: verfehlt", 2,
        c_ende("endet", "ends", "Fenster verfehlt: nach 20 min tiefste Zelle nicht über 3.21 V oder Spreizung unter 30 mV",
               "window missed: after 20 min lowest cell not above 3.21 V or spread below 30 mV", "verfehlt"),
        merker=fenster_merker(), spread="28.0", **F, eingaben={"window_spread_min": 30})

    # ---- Ende des Haltens, während aus dem Netz geladen (1.61.3) oder entladen wird (1.61.5) ----
    def c_ende_bei(sek, ziel="50.0", stufe_zurueck=True):
        """Genau ein „beendet“, bei ``sek``; davor schreibt niemand."""
        def c(s):
            n = [d[1] for d in dienste(s)]
            soll = (["input_number.set_value"] if ziel else []) + ["input_text.set_value"] + \
                (["input_select.select_option"] if stufe_zurueck else [])
            return (n == soll and len(logs(s)) == 1 and len(logs(s, "beendet", "ended")) == 1 and s.spur[0][0] >= sek
                    and s.spur[-1][0] < sek + 10 and s.st[ZIEL] == (ziel or "65.0") and merker(s).get("s") == "fertig"
                    and s.st[STUFE] == ("Nur beobachten" if stufe_zurueck else "Aus")), \
                f"Ziel {s.st[ZIEL]}, Stufe {s.st[STUFE]}, Merker {merker(s)}, Spur {s.spur}"
        return c
    AN = dict(merker=lauf_merker("fenster", e=T0S + 60, g=70, f=T0S - STD, c=1), ziel="70.0", soc="70.0", reserve="70.0", halten="on",
              bis=T0S + 60)  # Laden & Halten endet bei Sekunde 60
    voll = lambda ende: [(62, ZIEL, "100.0", (None, "vl")), (63, MODUS, "Laden aus Netz", (None, "vl")),  # noqa: E731
                         (ende, MODUS, "Automatik", (None, "vl")), (ende + 1, ZIEL, "70.0", (None, "vl"))]
    add("129 Vollladen beginnt am Ende des Haltens: danach Ziel und Stufe zurück", 10, c_ende_bei(480), **AN, ereignisse=voll(400))
    add("130 ebenso, Stufe währenddessen auf Aus", 8, c_ende_bei(480, stufe_zurueck=False), **AN,
        ereignisse=voll(400) + [(200, STUFE, "Aus", B.U)])
    add("131 Vollladen endet genau 30 s vor dem Takt: beendet", 10, c_ende_bei(420), **AN, ereignisse=voll(390))
    add("132 Vollladen endet 29 s vor dem Takt: erst beim nächsten", 10, c_ende_bei(480), **AN, ereignisse=voll(391))
    add("133 Vollladen läuft noch: nichts", 10, lambda s: (not s.spur and s.st[ZIEL] == "100.0" and s.st[STUFE] == "Aktiv",
                                                           f"Ziel {s.st[ZIEL]}, Spur {s.spur}"), **AN, ereignisse=voll(400)[:2])
    add("134 gleich danach von Hand „Laden aus Netz“: lädt bis zum Ziel des Haltens, erst dann zurück", 10, c_ende_bei(480), **AN,
        ereignisse=[(80, MODUS, "Laden aus Netz", B.U), (400, MODUS, "Automatik", None)])
    add("135 Ziel beim Laden von Hand geändert: bleibt, Stufe zurück", 10, c_ende_bei(480, None), **AN,
        ereignisse=[(80, MODUS, "Laden aus Netz", B.U), (200, ZIEL, "65.0", B.U), (400, MODUS, "Automatik", None)])
    # nach dem Abbruch durch „Entladen“ von Hand: warten, solange das alte Ziel zurückkäme (1.61.5)
    HAND = dict(merker=lauf_merker("ende", g=70, w="modus"), ziel="70.0", modus="Entladen", halten="off", seit={HALTEN: 40, MODUS: 100},
                bis=T0S - 40, lh=False)
    add("136 nach Abbruch durch „Entladen“ von Hand: Ziel und Stufe erst danach zurück", 8, c_ende_bei(360), **HAND,
        ereignisse=[(300, MODUS, "Automatik", None)])
    EIGEN = {**HAND, "ziel": "65.0"}  # das Ziel hat jemand selbst geändert: Es bleibt, also gleich aufräumen
    add("137 eigenes Ziel, „Entladen“ genau 30 s vor dem Takt: räumt auf", 2, c_ende_bei(60, None),
        **{**EIGEN, "seit": {HALTEN: 40, MODUS: 30 - 60}})
    add("138 eigenes Ziel, „Entladen“ 29 s vor dem Takt: erst beim nächsten", 3, c_ende_bei(120, None),
        **{**EIGEN, "seit": {HALTEN: 40, MODUS: 29 - 60}})
    add("139 Akku-Modus nicht lesbar: räumt auf", 2, c_ende_bei(60), merker=lauf_merker("ende", g=70, w="stufe"), ziel="70.0",
        modus="unavailable", **{**E, "seit": {HALTEN: 40, MODUS: 40}})
    add("140 Akku-Modus fehlt: räumt auf", 2, c_ende_bei(60), merker=lauf_merker("ende", g=70, w="stufe"), ziel="70.0", **E, ohne=[MODUS])
    add("141 „Entladen“ läuft noch: nichts", 10, lambda s: (not s.spur and s.st[ZIEL] == "70.0" and s.st[STUFE] == "Aktiv",
                                                          f"Ziel {s.st[ZIEL]}, Spur {s.spur}"), **HAND)
    add("142 Ziel beim „Entladen“ von Hand geändert: beim nächsten Takt aufgeräumt, es bleibt", 5, c_ende_bei(180, None), **HAND,
        ereignisse=[(130, ZIEL, "65.0", B.U)])
    add("143 „Entladen“, kein altes Ziel gemerkt: räumt gleich auf", 2, lambda s: (
        [d[1] for d in dienste(s)] == ["input_text.set_value", "input_select.select_option"] and s.spur[0][0] == 60 and s.st[ZIEL] == "70.0",
        f"Ziel {s.st[ZIEL]}, Spur {s.spur}"), **{**HAND, "merker": lauf_merker("ende", z=9, g=70, w="modus")})
    add("144 „Entladen“, altes Ziel genau 10: wartet", 4, c_ende_bei(180, "10.0"), **{**HAND, "merker": lauf_merker("ende", z=10.0, g=70, w="modus")},
        ereignisse=[(130, MODUS, "Automatik", None)])
    add("145 nach dem „Entladen“ beginnt das Vollladen: erst nach ihm zurück", 12, c_ende_bei(540), **HAND,
        ereignisse=[(200, MODUS, "Automatik", None), (202, ZIEL, "100.0", (None, "vl")), (203, MODUS, "Laden aus Netz", (None, "vl")),
                    (500, MODUS, "Automatik", (None, "vl")), (501, ZIEL, "70.0", (None, "vl"))])

    def c146(s):
        n = [(x[0], x[2]) for x in s.spur if x[1] == "dienst" and x[3] in (ZIEL, STUFE)]
        return (len(logs(s, "beendet", "ended")) == 1 and [x[1] for x in n] == ["input_number.set_value", "input_select.select_option"]
                and 660 <= n[0][0] < 670 and s.st[ZIEL] == "50.0" and s.st[HALTEN] == "off" and merker(s).get("s") == "fertig"), \
            f"Ziel {s.st[ZIEL]}, Halten {s.st[HALTEN]}, Merker {merker(s)}, Spur {s.spur}"
    add("146 „Entladen“ von Hand mitten im Halten: bricht ab, wartet, räumt danach auf", 13, c146,
        merker=lauf_merker("fenster", g=70, f=T0S - STD, c=1), ziel="70.0", soc="75.0", reserve="70.0", halten="on", bis=MORGEN_12,
        ereignisse=[(100, MODUS, "Entladen", B.U), (620, MODUS, "Automatik", None)])

    # 1.x 1.70.1: „fällig“ wie der Wächter – ab dem Start seiner letzten Ladung, 30 min Spielraum
    def vm(t):
        return json.dumps({"t": t}, separators=(",", ":"))
    startet = lambda s: (merker(s).get("s") == "laden", f"Merker {merker(s)}")  # noqa: E731
    add_s("147 alle 1 Tag, der Wächter lud zuletzt (voll 3 h nach dem Start): setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv",
          v_tage="1.0", v_merker=vm(MORGEN_01 - TAG), v_zuletzt=MORGEN_01 - TAG + 3 * STD)
    add_s("148 dasselbe ohne Merker: startet", 2, startet, v_stufe="Aktiv", v_tage="1.0", v_zuletzt=MORGEN_01 - TAG + 3 * STD, lh=False)
    add_s("149 alle 1 Tag, PV voll vor 12,5 h, letzter Versuch vor 3 Tagen: startet", 2, startet, v_stufe="Aktiv", v_tage="1.0",
          v_merker=vm(MORGEN_01 - 3 * TAG), v_zuletzt=MORGEN_01 - 45000, lh=False)
    add_s("150 alle 7 Tage, Ladeende 3 h nach der Prüfzeit: setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv", v_tage="7.0",
          v_merker=vm(MORGEN_01 - 7 * TAG), v_zuletzt=MORGEN_01 - 7 * TAG + 3 * STD)
    add_s("151 alle 1 Tag, zuletzt voll vor 23 h 40 min (30 min Spielraum): setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv",
          v_tage="1.0", v_zuletzt=MORGEN_01 - TAG + 20 * MIN)
    add_s("152 alle 1 Tag, letzter Versuch vor 20 h schlug fehl: Sperre „Neuer Versuch“ (3 Tage), startet", 2, startet,
          v_stufe="Aktiv", v_tage="1.0", v_merker=vm(MORGEN_01 - 20 * STD), v_zuletzt=MORGEN_01 - 26 * STD, lh=False)
    # 1.x 1.79.5 (B-283): Ein beschädigter Merker des Wächters zählt wie keiner (vorher kein Lauf)
    GESTERN = dict(v_stufe="Aktiv", v_tage="1.0", v_zuletzt=MORGEN_01 - TAG + 3 * STD)
    add_s("153 Merker des Wächters kein JSON (beginnt mit „{“): zählt wie keiner, startet", 2, startet, v_merker="{kaputt", lh=False, **GESTERN)
    add_s("153a Merker des Wächters abgeschnitten: zählt wie keiner, startet", 2, startet,
          v_merker=f'{{"t": {MORGEN_01 - TAG}, "z"', lh=False, **GESTERN)
    add_s("153b Merker des Wächters mit einer Liste darin: zählt wie keiner, startet", 2, startet,
          v_merker=f'{{"t": {MORGEN_01 - TAG}, "x": [1]}}', lh=False, **GESTERN)
    add_s("153c Merker des Wächters mit allen Werten: zählt, setzt aus", 2, c_aus(*VOLL),
          v_merker=f'{{"z": 80.0, "p": 2000.0, "d": 2.0, "t": {MORGEN_01 - TAG}, "ps": 1500.0, "ds": 10.0, "r": {MORGEN_01 - TAG}, "q": 1}}', **GESTERN)
    add_s("154 alle 1 Tag, voll 30 s vor dem Start des Wächters: zählt ab dem Start (10 s zu kurz), startet", 2, startet,
          v_stufe="Aktiv", v_tage="1.0", v_merker=vm(MORGEN_01 - TAG + 1810), v_zuletzt=MORGEN_01 - TAG + 1780, lh=False)
    add_s("155 alle 1 Tag, voll 12 h 59 min nach dem Start des Wächters: zählt ab dem Start, setzt aus", 2, c_aus(*VOLL),
          v_stufe="Aktiv", v_tage="1.0", v_merker=vm(MORGEN_01 - TAG), v_zuletzt=MORGEN_01 - TAG + 46740)
    add_s("156 alle 1 Tag, zuletzt voll vor 23 h 20 min: startet", 2, startet, v_stufe="Aktiv", v_tage="1.0",
          v_zuletzt=MORGEN_01 - TAG + 2400, lh=False)
    add_s("157 alle 14 Tage, zuletzt voll genau 13 Tage 23 h 30 min vor der Prüfzeit: setzt aus", 2, c_aus(*VOLL), v_stufe="Aktiv",
          v_zuletzt=MORGEN_01 - 14 * TAG + 1800)

    # 1.x 1.71.1 (B-156): Sperre „Neuer Versuch“ nach einem Fehlversuch – wie der Wächter, gerechnet zur Prüfzeit
    def fehl(vor, n=None, tage="1.0", **kw):  # Fehlversuch „vor“ s vor der Prüfzeit morgen 01:00, voll 26 h davor (nie 00:00:00)
        x = dict(v_stufe="Aktiv", v_tage=tage, v_merker=vm(MORGEN_01 - vor), v_zuletzt=MORGEN_01 - vor - TAG - 2 * STD)
        if n is not None:
            x["v_werte"] = json.dumps({"n": n}, separators=(",", ":"))
        return {**x, **kw}
    add_s("158 alle 1 Tag, Fehlversuch genau 3 Tage vor der Prüfzeit: setzt aus", 2, c_aus(*VOLL), **fehl(3 * TAG))
    add_s("159 Sperre endet 1 s nach der Prüfzeit: startet", 2, startet, **fehl(3 * TAG - 1, lh=False))
    add_s("160 Sperre endet 1 h vor der Prüfzeit, aber erst nach dem Start: setzt aus", 2, c_aus(*VOLL), **fehl(3 * TAG + STD))
    add_s("161 „Neuer Versuch“ 5 Tage aus den Feineinstellungen, Fehlversuch vor 4 Tagen: startet", 2, startet,
          **fehl(4 * TAG, 5, lh=False))
    add_s("162 „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 2, c_aus(*VOLL), **fehl(25 * STD, 1))
    add_s("163 „Neuer Versuch“ Unsinn („x“) gilt als 3 Tage, Fehlversuch vor 2 Tagen: startet", 2, startet,
          **fehl(2 * TAG, "x", lh=False))
    add_s("164 „Neuer Versuch“ 20 gilt als 14, Fehlversuch vor 15 Tagen: setzt aus", 2, c_aus(*VOLL), **fehl(15 * TAG, 20, "14.0"))
    # 1.x 70ed7af: ohne Feinwert n gilt die Eingabe „Neuer Versuch“ (in 2.0 die Einstellung des Wächters)
    add_s("165 Eingabe „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 2, c_aus(*VOLL),
          **fehl(25 * STD, eingaben={"full_retry_days": 1}))
    add_s("166 Eingabe „Neuer Versuch“ 5 Tage, Fehlversuch vor 4 Tagen: startet", 2, startet,
          **fehl(4 * TAG, eingaben={"full_retry_days": 5}, lh=False))
    add_s("167 Feinwert n = 3 geht vor der Eingabe 1, Fehlversuch vor 2 Tagen: startet", 2, startet,
          **fehl(2 * TAG, 3, eingaben={"full_retry_days": 1}, lh=False))

    # 1.x 1.75.0 (B-208): Der englische Text nennt Akku-Modus und Stufe englisch, wie die Karte
    add_s("168 Akku-Modus „Laden aus Netz“: setzt aus, englisch “Charge from grid”", 2,
          c_aus("Akku-Modus ist „Laden aus Netz“ · Ladestand", "battery mode is “Charge from grid” · state of charge", "modus"),
          modus="Laden aus Netz")
    add_s("169 Akku-Modus mit fremdem Namen: steht in beiden Sprachen, wie er ist", 2,
          c_aus("Akku-Modus ist „Pause“", "battery mode is “Pause”", "modus"), modus="Pause")
    add("170 Akku-Modus „Laden aus Netz“ im Fenster: bricht ab", 2,
        c_ende("bricht ab", "aborts", "Akku-Modus ist „Laden aus Netz“", "battery mode is “Charge from grid”", "modus"),
        merker=fenster_merker(c=1), **{**F, "modus": "Laden aus Netz"})

    def c171(s):
        return (len(logs(s, "läuft die Automation „Laden & Halten“? Schalter aus · ",
                         "charge & hold has not ended 10 min after “Hold until” – is the “Charge & hold” automation running? Switch off · "))
                == 1 and len(logs(s, "· Stufe zurück auf „Nur beobachten“ (für einen neuen Durchgang wieder „Aktiv“ wählen) · ",
                                  "· stage back to “Observe” (choose “Active” again for a new run) · ")) == 1), f"Logbuch {logs(s)}"
    add("171 Laden & Halten endet nicht, dann Ende: beide Zeilen im Wortlaut", 3, c171, merker=lauf_merker(e=T0S - 540),
        ziel="80.0", halten="on", bis=T0S - 540, lh=False)

    # 1.x 1.76.0 (B-212): ganze Prozent, Fenster aus den Feineinstellungen der Karte, im laufenden Abschnitt gilt das gemerkte Ziel
    add_s("172 Karte: Fenster 74", 2, c_ziele(80, 74), werte='{"f":74}', lh=False)
    add_s("173 Karte: Fenster als Text „71“", 2, c_ziele(80, 71), werte='{"f":"71"}', lh=False)
    add_s("174 Karte: Fenster 90 → höchstens 5 unter dem oberen Ziel (75)", 2, c_ziele(80, 75), werte='{"f":90}', lh=False)
    add_s("175 Karte: Fenster 90, oben 85: höchstens 80", 2, c_ziele(85, 80), werte='{"f":90}', eingaben={"top": 85}, lh=False)
    add_s("176 Karte: Fenster 30 → 50", 2, c_ziele(80, 50), werte='{"f":30}', lh=False)
    add_s("177 Karte geht der Eingabe vor", 2, c_ziele(80, 73), werte='{"f":73}', eingaben={"window": 72}, lh=False)
    add_s("178 Karte: Fenster „true“ (Wahrheitswert): Eingabe 72", 2, c_ziele(80, 72), werte='{"f":true}', eingaben={"window": 72}, lh=False)
    add_s("179 Karte: Fenster „abc“: Eingabe 72", 2, c_ziele(80, 72), werte='{"f":"abc"}', eingaben={"window": 72}, lh=False)
    add_s("180 Karte: Helfer kaputt: Eingabe 72", 2, c_ziele(80, 72), werte="kaputt {", eingaben={"window": 72}, lh=False)
    add_s("181 Karte: Helfer fehlt: Eingabe 72", 2, c_ziele(80, 72), ohne=[WERTE], eingaben={"window": 72}, lh=False)
    add_s("182 krumme Werte 82,5 und 79,5: gerundet wie in 1.x (82 und 77)", 2, c_ziele(82, 77), eingaben={"top": 82.5, "window": 79.5}, lh=False)
    add_s("183 krumme Werte 83,5 und 72,5 (84 und 72)", 2, c_ziele(84, 72), eingaben={"top": 83.5, "window": 72.5}, lh=False)
    add_s("184 Karte: Fenster 71,6 → 72", 2, c_ziele(80, 72), werte='{"f":71.6}', lh=False)

    def c_senken(oben, ziel):
        def c(s):
            m = merker(s)
            return (m.get("s") == "senken" and m.get("g") == ziel and s.st[ZIEL] == str(float(ziel))
                    and len(logs(s, f"hält oben ({oben} %): Ziel {ziel} %", f"holds at the top ({oben} %): target {ziel} %")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c
    LD = dict(halten="on", bis=MORGEN_12, lh=False)
    add("185 oberes Ziel beim Laden von 75 auf 77 geändert: 75 gilt weiter, senkt", 2, c_senken(75, 70), merker=lauf_merker(g=75),
        ziel="75.0", soc="75.0", reserve="75.0", eingaben={"top": 77}, **LD)
    add("186 oberes Ziel beim Laden von 80 auf 75 geändert: hält erst ab 79 oben", 2, c_nichts, merker=lauf_merker(), ziel="80.0",
        soc="76.0", reserve="76.0", eingaben={"top": 75}, **LD)
    add("187 Karte vor dem Senken geändert: gilt noch in diesem Durchgang", 2, c_senken(80, 74), merker=lauf_merker(), ziel="80.0",
        soc="80.0", reserve="80.0", werte='{"f":74}', **LD)
    add("188 Karte beim Senken auf 75 gestellt: dieser Durchgang bleibt bei 70", 2, c_nichts, merker=lauf_merker("senken", g=70),
        ziel="70.0", soc="75.4", reserve="70.0", werte='{"f":75}', **LD)

    def c189(s):
        m = merker(s)
        return (m.get("s") == "fenster" and m.get("g") == 70 and len(logs(s, "im Fenster (70 %)", "in the window (70 %)")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("189 Karte beim Senken auf 60 gestellt: kommt trotzdem ins Fenster (70)", 2, c189, merker=lauf_merker("senken", g=70),
        ziel="70.0", soc="70.0", reserve="70.0", werte='{"f":60}', **LD)
    add("189b Eingaben Ende 30 min unter 18 mV: merkt sich die Zeit mit diesen Zahlen", 2, lambda s: (
        merker(s).get("n") == T0S + 60 and len(logs(s, "Spreizung unter 18 mV – bleibt sie 30 min darunter, endet der Durchgang · ",
                                                    "spread below 18 mV – if it stays below for 30 min, the run ends · ")) == 1,
        f"Merker {merker(s)}, Logbuch {logs(s)}"), merker=fenster_merker(c=1), spread="15.0", **F,
        eingaben={"end_minutes": 30, "end_spread": 18})
    add("190 Karte im Fenster geändert: hält weiter", 3, c_nichts, merker=fenster_merker(c=1), werte='{"f":60}', **F)
    add("191 Senken ohne gemerktes Ziel (g 0): „von Hand geändert“ wie bisher", 2, c_hand("Ziel", "target"),
        merker=lauf_merker("senken", g=0), ziel="70.0", soc="70.0", reserve="70.0", **LD)

    # ---- „Ziel selbst suchen“ (experimentell, 1.x B-213) ----
    AN = '{"a":1}'
    M = {}  # Modul-Sensoren wie oben beschrieben
    W = dict(halten="on", bis=MORGEN_12)
    # mitten in der Suche: oben gehalten, das Ziel steht auf der unteren Grenze
    SU = dict(ziel="65.0", reserve="65.0", werte=AN, **W)

    def such_merker(**x):
        return lauf_merker("senken", **{"g": 65, "x": 1, "u": 0, "v": 0, **x})

    def c_fund(ziel, name="1", *extra):
        def c(s):
            m = merker(s)
            return (m.get("g") == ziel and m.get("x") == 2 and s.st[ZIEL] == str(float(ziel))
                    and len(logs(s, f"Fenster gefunden: Modul {name} liegt", f"window found: module {name} is")) == 1
                    and len(logs(s, f"hält bei {ziel} %", f"holds at {ziel} %")) == 1
                    and all(logs(s, *x) for x in extra)), f"Merker {m}, Logbuch {logs(s)}"
        return c

    def c_kein_fund(s):
        return not logs(s, "Fenster gefunden", "window found", "festes Ziel", "fixed target") and merker(s).get("x") == 1, \
            f"Merker {merker(s)}, Logbuch {logs(s)}"

    def c_fest(ziel, de="Zellwerte der Module seit 15 min nicht lesbar", en="cell values of the modules unreadable for 15 min"):
        def c(s):
            m = merker(s)
            return (m.get("g") == ziel and m.get("x") == 0 and s.st[ZIEL] == str(float(ziel))
                    and len(logs(s, f"{de} – festes Ziel {ziel} %", f"{en} – fixed target {ziel} %")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c

    # Start und Senken
    def c_vorhaben(unten, blind):
        def c(s):
            zeile = " ".join(logs(s))
            return ((f"höchstens bis {unten} %) und hält" in zeile or f"down to {unten} % at most) and holds" in zeile)
                    and ("gerade nicht lesbar" in zeile or "cannot be read right now" in zeile) == blind), f"Logbuch {logs(s)}"
        return c
    add_s("192 Suche an (Karte): das Vorhaben sagt es", 2, c_vorhaben(65, False), werte=AN, mod=M, lh=False)
    add_s("193 Suche an (Eingabe): dasselbe", 2, c_vorhaben(65, False), eingaben={"search": True}, mod=M, lh=False)
    add_s("194 Suche an, keine Modul-Sensoren: sagt, welches feste Ziel gilt", 2, c_vorhaben(65, True), werte='{"a":1,"f":72}', lh=False)
    add_s("195 Eingabe an, Schalter der Karte aus: festes Ziel", 2, c_ziele(80, 70), eingaben={"search": True}, werte='{"a":0}', mod=M, lh=False)
    add_s("196 Schalter der Karte als Text „on“", 2, c_vorhaben(65, False), werte='{"a":"on"}', mod=M, lh=False)
    add_s("197 Schalter der Karte als Text „false“ geht der Eingabe vor", 2, c_ziele(80, 70), eingaben={"search": True}, werte='{"a":"false"}', mod=M, lh=False)
    add_s("198 Schalter der Karte unlesbar (7): die Eingabe gilt", 2, c_vorhaben(65, False), eingaben={"search": True}, werte='{"a":7}', mod=M, lh=False)
    add_s("199 Eingabe als Text „on“", 2, c_vorhaben(65, False), eingaben={"search": "on"}, mod=M, lh=False)
    add_s("200 untere Grenze 78 bei oben 80: höchstens 75", 2, c_vorhaben(75, False), eingaben={"search": True, "search_low": 78}, mod=M, lh=False)
    add_s("201 untere Grenze 40: 50", 2, c_vorhaben(50, False), eingaben={"search": True, "search_low": 40}, mod=M, lh=False)
    add_s("202 Suche an, nur beobachten: würde starten, mit Suche", 2, c_vorhaben(65, False), werte=AN, stufe="Nur beobachten", mod=M)

    def c203(s):
        m = merker(s)
        return (m == json.loads(lauf_merker("senken", g=65, x=1, u=0, v=0, l=0)) and s.st[ZIEL] == "65.0"
                and len(logs(s, "hält oben (80 %): sucht das Fenster, während das Haus den Akku entlädt – höchstens bis 65 %",
                             "holds at the top (80 %): looks for the window while the house discharges the battery – down to 65 % at most")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    OBEN = dict(merker=lauf_merker(), ziel="80.0", soc="80.0", reserve="80.0", halten="on", bis=MORGEN_12)
    add("203 oben gehalten: senkt auf die untere Grenze und sucht", 1, c203, werte=AN, mod=M, **OBEN, lh=False)
    add("204 ganzer Weg: senkt, findet Modul 1, hält, prüft das Fenster, merkt sich das Ziel", 55, lambda s: (
        merker(s).get("x") == 2 and merker(s).get("c") == 1 and json.loads(s.st[GELERNT]) == {
            "o": 80, "a": int(merker(s)["g"]), "at": json.loads(s.st[GELERNT])["at"]} and s.st[RES] == s.st[ZIEL]
        and 65 <= merker(s)["g"] <= 71 and len(logs(s, "im Fenster", "in the window")) == 1, f"Merker {merker(s)}, {s.st[GELERNT]}, {logs(s)}"),
        werte=AN, mod=M, gelernt="", **OBEN)
    add("205 ganzer Weg, nichts zu finden: endet bei 65, Ziel und Stufe zurück", 40, lambda s: (
        s.st[ZIEL] == "50.0" and s.st[STUFE] == "Nur beobachten" and len(logs(
            s, "endet: kein Fenster gefunden: bis 65 % lag kein Modul 3 min lang mindestens 15 mV unter den anderen",
            "ends: no window found: down to 65 % no module stayed for 3 min at least 15 mV below the others")) == 1 and s.st[GELERNT] == "",
        f"Ziel {s.st[ZIEL]}, Stufe {s.st[STUFE]}, Logbuch {logs(s)}"), werte=AN, mod={"kurve": [[90, 9.0]]}, gelernt="", **OBEN)

    # Fund
    def steht(soc, **x):
        return {**SU, "soc": soc, "reserve": soc, "lh": False, **x}
    WEIT = {"kurve": [[90, 20.0]]}
    add("206 Abstand 20 mV seit 3 min und neue Werte: gefunden bei 72", 2, c_fund(72), merker=such_merker(u=T0S - 170, l=72.3), mod=WEIT, **steht("72.0"))
    add("207 Abstand erst seit 1 min: wartet noch", 1, c_kein_fund, merker=such_merker(u=T0S - 60), mod=WEIT, **steht("72.0"))
    add("208 Abstand fängt an: merkt sich die Zeit", 1, lambda s: (merker(s).get("u") == T0S + 60 and not logs(s), f"{merker(s)}"),
        merker=such_merker(), mod=WEIT, **steht("72.0"))
    add("209 Abstand wieder weg: fängt neu an", 1, lambda s: (merker(s).get("u") == 0 and not logs(s), f"{merker(s)}"),
        merker=such_merker(u=T0S - 170, l=72.3), mod={"kurve": [[90, 14.0]]}, **steht("72.0"))
    add("210 genau 15 mV zählen", 2, c_fund(72), merker=such_merker(u=T0S - 170, l=72.3), mod={"kurve": [[90, 15.0]]}, **steht("72.0"))
    add("211 Abstand groß, aber Ladestand 80 (über oben − 1): zählt noch nicht", 2, lambda s: (merker(s).get("u") == 0 and not logs(s), f"{merker(s)}"),
        merker=such_merker(), mod=WEIT, **steht("80.0"))
    add("212 Abstand groß bei 78,9: hält höchstens bei 75", 2, c_fund(75), merker=such_merker(u=T0S - 170, l=79.0), mod=WEIT, **steht("78.9"))
    add("213 krummer Ladestand 72,9: hält bei 72", 2, c_fund(72), merker=such_merker(u=T0S - 170, l=73.2), mod=WEIT, **steht("72.9"))
    add("214 Ladestand schon unter der Grenze (64,4) mit Abstand: hält bei 65", 2, c_fund(65), merker=such_merker(u=T0S - 170), mod=WEIT, **steht("64.4"))
    add("215 zuletzt gefundene Ziele stehen dabei", 2, c_fund(72, "1", ("(zuletzt 75, 73 %)", "(before: 75, 73 %)")),
        merker=such_merker(u=T0S - 170, l=72.3), mod=WEIT, gelernt=gelernt(75, 73), **steht("72.0"))
    add("216 Eingaben 10 mV und 1 min", 2, c_fund(72), merker=such_merker(u=T0S - 60, l=72.3), mod={"kurve": [[90, 11.0]]},
        eingaben={"search_mv": 10, "search_minutes": 1}, **steht("72.0"))
    add("217 Eingabe 30 mV: 20 reichen nicht", 3, c_kein_fund, merker=such_merker(u=T0S - 170, l=72.3), mod=WEIT, eingaben={"search_mv": 30}, **steht("72.0"))
    add("218 zwei Türme, Modul 3 im zweiten hinkt", 2, c_fund(72, "T2.M3"), merker=such_merker(u=T0S - 170, l=72.3),
        mod={"kurve": [[90, 20.0]], "tuerme": 2, "schwach": 3}, **steht("72.0"))
    add("218b zwei Türme, Modul 2 im ersten hinkt", 2, c_fund(72, "T1.M2"), merker=such_merker(u=T0S - 170, l=72.3),
        mod={"kurve": [[90, 9.0]], "tuerme": 2, "statt": {"1.2": [3260] * 32}}, **steht("72.0"))
    add("219 zwei Module im Turm: genügt", 2, c_fund(72, "2"), merker=such_merker(u=T0S - 170, l=72.3), mod={"kurve": [[90, 20.0]], "n": 2, "schwach": 2}, **steht("72.0"))
    add("220 acht Module", 2, c_fund(72, "8"), merker=such_merker(u=T0S - 170, l=72.3), mod={"kurve": [[90, 20.0]], "n": 8, "schwach": 8}, **steht("72.0"))
    add("221 zwei gleich tiefe Module: das mit der kleineren Nummer", 2, c_fund(72, "2"), merker=such_merker(u=T0S - 170, l=72.3),
        mod={"statt": {"1.2": [3260] * 32, "1.4": [3260] * 32}}, **steht("72.0"))
    add("222 nur eine schwache Zelle: der Median merkt es nicht", 3, c_kein_fund, merker=such_merker(),
        mod={"kurve": [[90, 3.0]], "statt": {"1.4": [3200, *[3290] * 31]}}, **steht("72.0"))
    add("223 gerade Zahl Zellen, Median zwischen zwei Werten", 2, c_fund(72, "4"), merker=such_merker(u=T0S - 170, l=72.3),
        mod={"kurve": [[90, 3.0]], "statt": {"1.4": [3270, 3270, 3275, 3290]}}, **steht("72.0"))
    # seltene Abfrage: gleicher Messwert zählt nicht noch einmal
    add("224 seit dem ersten Abstand kein neuer Messwert: wartet", 4, c_kein_fund, merker=such_merker(), mod={**WEIT, "abfrage": 600}, **steht("72.0"))
    add("225 Abfrage alle 10 min: gefunden erst beim zweiten Messwert", 12, c_fund(71), merker=such_merker(), mod={**WEIT, "abfrage": 600}, **steht("72.0"),
        ereignisse=[[230, SOC, "71.9", None], [650, SOC, "71.7", None]])
    add("226 Abfrage alle 5 min, ein Ausreißer: sucht weiter", 14, c_kein_fund, merker=such_merker(),
        mod={"kurve": [[90, 9.0]], "abfrage": 300, "ausreisser": [[290, 310]]}, **steht("72.0"))
    add("227 Werte melden sich, ändern sich aber nie: zählen nicht als neu", 5, c_kein_fund, merker=such_merker(), mod={**WEIT, "starr": 1}, **steht("72.0"))

    # Zellwerte nicht lesbar
    kaputt = {"nicht verfügbar": None, "None zwischen den Werten": [3290, None] * 16, "Text statt Liste": "3290", "Texte in der Liste": ["3290"] * 32,
              "leere Liste": [], "Zahl statt Liste": 3290, "Wörterbuch": {"a": 3290}, "in Volt": [3.29] * 32, "Nullen": [0] * 32,
              "über 4000 mV": [4001] * 32}
    for i, (name, v) in enumerate(kaputt.items()):
        add(f"{228 + i} Zellwerte {name}: merkt sich, seit wann", 1, lambda s: (merker(s).get("v") == T0S + 60 and not logs(s), f"{merker(s)}"),
            merker=such_merker(), mod={"statt": {"1.3": v}}, **steht("72.0"))
    add("238 seit 15 min nicht lesbar: festes Ziel 70", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5), mod={"statt": {"1.3": None}}, **steht("72.0"))
    add("239 erst 14 min nicht lesbar: wartet", 1, c_kein_fund, merker=such_merker(v=T0S - 780, l=72.5), mod={"statt": {"1.3": None}}, **steht("72.0"))
    add("240 gar keine Modul-Sensoren: festes Ziel 70", 17, c_fest(70), merker=such_merker(), **steht("72.0"), ereignisse=[[950, SOC, "71.4", None]])
    add("241 festes Ziel nie über dem Ladestand (67,8 → 67)", 1, c_fest(67), merker=such_merker(v=T0S - 840, l=68.3), **steht("67.8"))
    add("242 Ladestand nicht lesbar: wartet mit dem festen Ziel", 2, c_kein_fund, merker=such_merker(v=T0S - 900), **{**steht("72.0"), "soc": "unknown"})
    add("243 wieder lesbar: vergisst, seit wann", 1, lambda s: (merker(s).get("v") == 0 and not logs(s), f"{merker(s)}"),
        merker=such_merker(v=T0S - 300), mod={"kurve": [[90, 9.0]]}, **steht("72.0"))
    add("244 nur ein Modul im Turm: nicht vergleichbar", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5), mod={"n": 1}, **steht("72.0"))
    add("245 zweiter Turm mit nur einem Modul-Sensor: nicht vergleichbar", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5), mod=WEIT,
        ereignisse=[[10, "sensor.byd_tower_2_module_1", {"state": "3.29", "attrs": {"cell_voltages": [3290] * 32}}, None]], **steht("72.0"))
    add("246 ein Modul fehlt (vier von fünf)", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5), mod={**WEIT, "n": 4, "soll": 5}, **steht("72.0"))
    add("247 Modulzahl unbekannt: die vorhandenen zählen", 2, c_fund(72), merker=such_merker(u=T0S - 170, l=72.3), mod={**WEIT, "soll": None}, **steht("72.0"))
    add("248 seit 20 min nicht gemeldet: gilt nicht", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5), mod={**WEIT, "alter": 1200}, **steht("72.0"))
    add("249 vor 14 min gemeldet: gilt noch", 1, lambda s: (merker(s).get("u") == T0S + 60, f"{merker(s)}"), merker=such_merker(), mod={**WEIT, "alter": 840}, **steht("72.0"))
    add("250 Abstand und Ausfall zugleich: der Abstand zählt nach dem Ausfall neu", 1, lambda s: (merker(s).get("u") == 0 and merker(s).get("v") == T0S + 60, f"{merker(s)}"),
        merker=such_merker(u=T0S - 120), mod={**WEIT, "statt": {"1.3": None}}, **steht("72.0"))

    add("250b ein Modul ohne Werte, Modulzahl unbekannt: gilt nicht", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=72.5),
        mod={**WEIT, "soll": None, "statt": {"1.3": None}}, **steht("72.0"))

    # Ersatz aus den gefundenen Zielen
    NL = dict(merker=such_merker(v=T0S - 840, l=78.5), **steht("78.0"))
    add("251 Ersatz: der mittlere von dreien", 1, c_fest(73), gelernt=gelernt(75, 73, 69), **NL)
    add("252 Ersatz: bei zweien der höhere", 1, c_fest(74), gelernt=gelernt(72, 74), **NL)
    add("253 Ersatz: einer", 1, c_fest(66), gelernt=gelernt(66), **NL)
    add("254 Ersatz: für ein anderes oberes Ziel gefunden: festes Fenster", 1, c_fest(70), gelernt=gelernt(75, 73, o=85), **NL)
    add("255 Ersatz: 61 Tage alt", 1, c_fest(70), gelernt=gelernt(75, 73, vor=61 * TAG), **NL)
    add("256 Ersatz: das BMS hat danach kalibriert", 1, c_fest(70), gelernt=gelernt(75, 73, 69), kal=3600, **NL)
    add("257 Ersatz: nur die älteren vor der Kalibrierung", 1, c_fest(75), gelernt=gelernt(75, 73, 69), kal=TAG + STD, **NL)
    add("258 Ersatz: Kalibrierung unbekannt: zählt nicht", 1, c_fest(73), gelernt=gelernt(75, 73, 69), kal="unknown", **NL)
    add("259 Ersatz: Helfer unlesbar", 1, c_fest(70), gelernt="{kaputt", **NL)
    add("260 Ersatz: zu tiefe Ziele (40 und 45) zählen nicht", 1, c_fest(71), gelernt=gelernt(40, 71, 45), **NL)
    add("260b Ersatz: zu hohe Ziele (95 und 90) zählen nicht", 1, c_fest(71), gelernt=gelernt(95, 71, 90), **NL)
    add("261 Ersatz: gefundenes Ziel 79 bei oben 80: höchstens 75", 1, c_fest(75), gelernt=gelernt(79), **NL)
    add("262 Ersatz: Fenster der Karte (74)", 1, c_fest(74), merker=such_merker(v=T0S - 840, l=78.5), **{**steht("78.0"), "werte": '{"a":1,"f":74}'})
    add("263 ohne Helfer für die gefundenen Ziele", 1, c_fest(70), eingaben={"learn_entity": "", "cal_last_entity": ""}, **NL)
    add_s("264 Vorhaben ohne lesbare Zellwerte nennt das gelernte Ziel", 2, lambda s: (
        len(logs(s, "bleibt das so, gilt 73 %", "if that stays so, 73 % applies")) == 1, f"{logs(s)}"), werte=AN, gelernt=gelernt(75, 73, 69), lh=False)

    add_s("264b Suche aus: die gefundenen Ziele gelten nicht, das Fenster bleibt 70", 2, c_ziele(80, 70), gelernt=gelernt(75, 73, 69), mod=M, lh=False)

    # Suche im Durchgang umgestellt
    add("265 beim Suchen ausgeschaltet: festes Ziel 70", 1, c_fest(70, "Suche ausgeschaltet", "search switched off"), merker=such_merker(l=76.5), mod=M,
        **{**steht("76.0"), "werte": '{"a":0}'})
    add("266 beim Suchen ausgeschaltet, Ladestand unbekannt: wartet", 2, c_kein_fund, merker=such_merker(), mod=M,
        **{**steht("76.0"), "werte": "", "soc": "unknown"})
    add("267 beim Senken eingeschaltet: dieser Durchgang bleibt beim festen Ziel", 2, c_nichts, merker=lauf_merker("senken", g=70), ziel="70.0",
        soc="75.0", reserve="75.0", werte=AN, mod=WEIT, **W, lh=False)
    add("268 untere Grenze beim Suchen geändert: die gemerkte gilt", 2, lambda s: (merker(s).get("s") == "senken" and not logs(s), f"{merker(s)} {logs(s)}"),
        merker=such_merker(), mod={"kurve": [[90, 9.0]]}, eingaben={"search_low": 70}, **steht("68.0"))
    add("269 unten angekommen, die Reserve noch nicht: wartet", 2, lambda s: (merker(s).get("s") == "senken" and not logs(s), f"{merker(s)} {logs(s)}"),
        merker=such_merker(), mod={"kurve": [[90, 9.0]]}, **{**steht("65.0"), "reserve": "66.0"})

    def c_leer(s):
        return (merker(s).get("w") == "leer" and len(logs(s, "endet: kein Fenster gefunden: bis 65 %", "ends: no window found: down to 65 %")) == 1), \
            f"Merker {merker(s)}, {logs(s)}"
    add("270 unten angekommen, nichts gefunden: endet", 1, c_leer, merker=such_merker(), mod={"kurve": [[90, 9.0]]}, **steht("65.0"))
    add("271 unten (65,5) mit Reserve 65,4: endet", 1, c_leer, merker=such_merker(), mod={"kurve": [[90, 9.0]]}, **{**steht("65.5"), "reserve": "65.4"})
    add("272 unten angekommen, Abstand gerade groß genug: wartet die Zeit ab", 1, lambda s: (merker(s).get("u") == T0S + 60 and not logs(s), f"{merker(s)}"),
        merker=such_merker(), mod=WEIT, **steht("65.0"))
    add("273 Abbruch geht vor: Stromausfall beim Suchen", 1, lambda s: (merker(s).get("s") == "ende" and len(logs(s, "bricht ab: Stromausfall", "aborts: power outage")) == 1,
        f"{merker(s)} {logs(s)}"), merker=such_merker(u=T0S - 170, l=72.3), mod=WEIT, backup="on", **steht("72.0"))
    add("274 Ziel beim Suchen von Hand geändert: hält sich heraus", 1, c_hand("Ziel", "target"), merker=such_merker(), mod=M, **{**steht("72.0"), "ziel": "60.0"})
    add("275 Stufe beim Suchen auf „Aus“: endet", 1, lambda s: (merker(s).get("s") == "ende" and merker(s).get("w") == "stufe", f"{merker(s)}"),
        merker=such_merker(), mod=M, stufe="Aus", **steht("72.0"))

    # Nach dem Fund: ins Fenster, prüfen, merken
    GF = dict(ziel="71.0", soc="71.0", reserve="71.0", werte=AN, mod=M, lh=False, **W)
    def nach_fund(s="senken", **x):
        return lauf_merker(s, **{"g": 71, "x": 2, "u": 0, "v": 0, **x})
    add("276 nach dem Fund: im Fenster", 1, lambda s: (merker(s).get("s") == "fenster" and merker(s).get("g") == 71 and merker(s).get("x") == 2, f"{merker(s)}"),
        merker=nach_fund(), **GF)
    add("277 nach dem Fund steht die Reserve noch auf der unteren Grenze: wartet", 2, c_nichts, merker=nach_fund(), **{**GF, "reserve": "65.0"})
    add("278 Reserve 70 bei Ziel 71: reicht", 1, lambda s: (merker(s).get("s") == "fenster", f"{merker(s)}"), merker=nach_fund(), **{**GF, "reserve": "70.0"})

    def c_merkt(*ziele, o=80):
        def c(s):
            g = json.loads(s.st[GELERNT]) if s.st.get(GELERNT) else {}
            return (tuple(g[k] for k in "abc" if k in g) == ziele and g.get("o") == o and merker(s).get("c") == 1), f"{g}, {merker(s)}"
        return c
    PF = dict(merker=nach_fund("fenster", f=T0S - 19 * MIN), **GF)
    add("279 Fenster geprüft: merkt sich 71", 2, c_merkt(71), gelernt="", **PF)
    add("280 … neueste zuerst, höchstens drei", 2, c_merkt(71, 75, 73), gelernt=gelernt(75, 73, 69), **PF)
    add("281 … für ein anderes oberes Ziel gefundene fallen weg", 2, c_merkt(71), gelernt=gelernt(75, 73, o=85), **PF)
    add("282 … Suche inzwischen aus: die älteren bleiben", 2, c_merkt(71, 75), gelernt=gelernt(75), **{**PF, "werte": ""})
    add("283 … Helfer fehlt: hält trotzdem weiter", 2, lambda s: (merker(s).get("c") == 1 and GELERNT not in s.st and len(dienste(s)) == 1, f"{merker(s)} {dienste(s)}"), **PF)
    add("284 … Helfer-Feld leer", 2, lambda s: (merker(s).get("c") == 1, f"{merker(s)}"), eingaben={"learn_entity": ""}, **PF)
    add("285 festes Ziel (x 0) im Fenster: merkt sich nichts", 2, lambda s: (s.st[GELERNT] == "" and merker(s).get("c") == 1, f"{s.st[GELERNT]} {merker(s)}"),
        gelernt="", **{**PF, "merker": nach_fund("fenster", f=T0S - 19 * MIN, x=0)})
    add("286 Fenster verfehlt: merkt sich nichts", 2, lambda s: (s.st[GELERNT] == "" and merker(s).get("w") == "verfehlt", f"{s.st[GELERNT]} {merker(s)}"),
        gelernt="", **PF, zmin="3.2")
    add("287 Neustart mitten in der Suche", 6, c_fund(71), merker=such_merker(), mod=WEIT, ha_aus=[[70, 150]], **steht("72.0"), ereignisse=[[230, SOC, "71.9", None]])
    add("288 Suche ohne Abstandszeit im Merker (u, v fehlen)", 1, lambda s: (merker(s).get("u") == T0S + 60, f"{merker(s)}"),
        merker=lauf_merker("senken", g=65, x=1), mod=WEIT, **steht("72.0"))

    # Nur beobachten: der Akku entlädt von selbst durch den Bereich
    BE = dict(stufe="Nur beobachten", werte=AN, lh=False)
    def beob_merker(**x):
        return mk(s="beob", w="", d="2026-12-09", **x)

    def c_o(o, **x):
        return lambda s: (all(merker(s).get(k) == v for k, v in {"o": o, **x}.items()) and not logs(s), f"{merker(s)} {logs(s)}")
    add("289 nur beobachtet: am oberen Ziel, merkt es sich", 1, c_o(1, u=0), soc="80.0", merker=beob_merker(), mod=M, **BE)
    add("290 nur beobachtet: ganz voll (99 %)", 1, c_o(2), soc="99.0", merker=beob_merker(), mod=M, **BE)
    add("291 nur beobachtet: war schon oben, wird ganz voll", 1, c_o(2), soc="100.0", merker=beob_merker(o=1, u=0), mod=M, **BE)
    add("292 nur beobachtet: war ganz voll, bleibt 2", 1, c_o(2, u=0), soc="85.0", merker=beob_merker(o=2, u=T0S - 60), mod=M, **BE)
    add("293 nur beobachtet: steht oben: schreibt nicht jede Minute", 3, c_nichts, soc="85.0", merker=beob_merker(o=1, u=0), mod=M, **BE)
    add("294 nur beobachtet: nie oben: sagt nichts", 3, c_nichts, soc="72.0", merker=beob_merker(), mod=WEIT, **BE)

    def c_wuerde(ziel, voll):
        def c(s):
            z = logs(s, f"würde hier anhalten (nur beobachtet): Ziel {ziel} %, Modul 1", f"would stop here (observed only): target {ziel} %, module 1")
            return (len(z) == 1 and ("kam von 100 %" in z[0] or "came from 100 %" in z[0]) == voll and merker(s).get("o") == 0
                    and {d[1] for d in dienste(s)} == {"input_text.set_value"}), f"{merker(s)} {logs(s)}"
        return c
    add("295 nur beobachtet: würde bei 72 anhalten", 2, c_wuerde(72, False), soc="72.0", merker=beob_merker(o=1, u=T0S - 170, l=72.3), mod=WEIT, **BE)
    add("296 nur beobachtet: kam von 100 %", 2, c_wuerde(72, True), soc="72.0", merker=beob_merker(o=2, u=T0S - 170, l=72.3), mod=WEIT, **BE)
    add("297 nur beobachtet: Abstand erst seit 1 min", 1, c_o(1), soc="72.0", merker=beob_merker(o=1, u=T0S - 60), mod=WEIT, **BE)
    add("298 nur beobachtet: Abstand fängt an", 1, c_o(1, u=T0S + 60), soc="72.0", merker=beob_merker(o=1, u=0), mod=WEIT, **BE)
    add("299 nur beobachtet: Abstand wieder weg", 1, c_o(1, u=0), soc="72.0", merker=beob_merker(o=1, u=T0S - 60), mod={"kurve": [[90, 9.0]]}, **BE)
    add("300 nur beobachtet: bis 65 nichts gefunden", 1, lambda s: (merker(s).get("o") == 0 and len(logs(
        s, "hätte bis 65 % kein Fenster gefunden · ", "would have found no window down to 65 % · ")) == 1, f"{merker(s)} {logs(s)}"),
        soc="64.0", merker=beob_merker(o=1, u=0), mod={"kurve": [[90, 9.0]]}, **BE)
    add("301 nur beobachtet: Zellwerte nicht lesbar", 1, lambda s: (merker(s).get("o") == 0 and len(logs(
        s, "hätte nicht suchen können: Zellwerte der Module nicht lesbar · kam von 100 %, nicht von 80 %",
        "would not have been able to search: cell values of the modules cannot be read · came from 100 %, not from 80 %")) == 1, f"{merker(s)} {logs(s)}"),
        soc="64.0", merker=beob_merker(o=2, u=0), **BE)
    add("302 nur beobachtet: Abstand begann oberhalb, jetzt 64,5: zählt noch", 2, c_wuerde(65, False), soc="64.5", merker=beob_merker(o=1, u=T0S - 170), mod=WEIT, **BE)
    add("303 nur beobachtet: Abstand erst unter 65: kein Fund", 1, lambda s: (merker(s).get("o") == 0 and len(logs(s, "hätte bis 65 %", "would have found no window")) == 1,
        f"{merker(s)} {logs(s)}"), soc="64.0", merker=beob_merker(o=1, u=0), mod=WEIT, **BE)
    add("303b nur beobachtet: nie oben gewesen, unter 65: sagt nichts", 2, c_nichts, soc="64.0", merker=beob_merker(o=0, u=0), mod=WEIT, **BE)
    add("303c nur beobachtet: bei 65 noch nicht vorbei", 2, c_nichts, soc="65.0", merker=beob_merker(o=1, u=0, l=65.0), mod={"kurve": [[90, 9.0]]}, **BE)
    add("304 nur beobachtet: Suche aus: vergisst „war oben“", 1, c_o(0, u=0), soc="72.0", merker=beob_merker(o=2, u=5), mod=WEIT, **{**BE, "werte": ""})
    add("305 nur beobachtet: Suche aus, nichts gemerkt: schreibt nichts", 2, c_nichts, soc="80.0", merker=beob_merker(), mod=WEIT, **{**BE, "werte": ""})
    add("306 nur beobachtet: Ladestand unbekannt: nichts", 2, c_nichts, soc="unknown", merker=beob_merker(o=1, u=0), mod=WEIT, **BE)
    add("307 nur beobachtet: Akku lädt wieder über 80: fängt neu an", 1, c_o(1, u=0), soc="81.0", merker=beob_merker(o=1, u=T0S - 60), mod=WEIT, **BE)
    add("308 nur beobachtet, ganzer Weg von 100 % herunter: ein Eintrag", 45, lambda s: (
        len(logs(s, "würde hier anhalten", "would stop here")) == 1 and len(logs(s)) == 1 and s.st[HALTEN] == "off" and s.st[ZIEL] == "50.0", f"{logs(s)}"),
        soc="100.0", merker=beob_merker(), mod=M, entladen=1, gelernt="", **BE)
    add("309 Stufe Aktiv, kein Durchgang: die Suche beobachtet nicht", 2, c_nichts, soc="72.0", merker=mk(s="fertig", o=1, u=T0S - 170), mod=WEIT, werte=AN, lh=False)
    add_s("310 Startzeit, nur beobachten, Suche: behält „war oben“", 2, lambda s: (merker(s).get("o") == 2 and merker(s).get("d") == "2026-12-09", f"{merker(s)}"),
        soc="90.0", merker=mk(s="beob", w="", d="2026-12-08", o=2, u=0), mod=M, **BE)
    add_s("311 Startzeit, nur beobachten, Suche aus: Merker wie bisher", 2, lambda s: (merker(s) == {"s": "beob", "w": "", "d": "2026-12-09"}, f"{merker(s)}"),
        soc="40.0", merker=mk(s="beob", w="", d="2026-12-08", o=0, u=0), mod=M, **{**BE, "werte": ""})
    add("312 Startzeit gleich nach dem Ausschalten der Suche: „war oben“ fällt weg", 1, lambda s: (merker(s) == {"s": "beob", "w": "", "d": "2026-12-09"}, f"{merker(s)}"),
        soc="40.0", merker=mk(s="beob", w="", d="2026-12-08", o=2, u=0), mod=M, eingaben={"start_time": "15:30:30"}, **{**BE, "werte": ""})

    # ---- Laden zwischendurch: Der Abstand zählt nur beim Entladen von oben (Paket 1.77.0, f1980fd) ----
    KEIN = {"kurve": [[90, 9.0]]}
    LAD = {"leistung": "-300"}

    def c_m(**x):  # so steht der Merker am Ende, nichts im Logbuch
        return lambda s: (all(merker(s).get(k) == v for k, v in x.items()) and not logs(s), f"{merker(s)} {logs(s)}")
    add("313 Akku lädt, Abstand groß: fängt nicht zu zählen an", 3, c_nichts, merker=such_merker(l=72.0), mod=WEIT, **LAD, **steht("72.0"))
    add("314 ein kurzer Ausschlag ins Laden: hält nicht an, zählt aber weiter", 1, c_m(u=T0S - 170, l=72.0), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, **LAD, **steht("72.0"))
    add("314b … und danach gleich gefunden", 2, c_fund(71), merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **LAD, **steht("72.0"),
        ereignisse=[[70, LEISTUNG, "400", None], [80, SOC, "71.9", None]])
    add("315 lädt lange, der Ladestand bleibt: die Zeit läuft weiter", 2, c_nichts, merker=such_merker(u=T0S - 3000, l=72.0), mod=WEIT, **LAD, **steht("72.0"))
    add("315b … entlädt danach und fällt: gefunden", 2, c_fund(71), merker=such_merker(u=T0S - 3000, l=72.0), mod=WEIT, **LAD, **steht("72.0"),
        ereignisse=[[70, LEISTUNG, "400", None], [80, SOC, "71.9", None]])
    add("315c … steigt der Ladestand dabei um 0,5: zählt neu", 1, c_m(u=0, v=0, l=72.0), merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **LAD, **steht("72.5"))
    # ganze Prozent (byd_hvs ab Werk), Abläufe wie in test_ausgleich.py von 1.x
    add("315d ganze Prozent: ein einzelner Ladetakt, kurz bevor die Anzeige fällt, kostet keine Stufe", 3, c_fund(71),
        merker=such_merker(u=T0S - 1500, l=72.0), mod=WEIT, leistung="400", **steht("72.0"),
        ereignisse=[[70, LEISTUNG, "-100", None], [130, LEISTUNG, "400", None], [140, SOC, "71.0", None]])
    add("315e ganze Prozent, Wolken: die Anzeige kippt dreimal um 1 % hoch, bei 71 gefunden", 14, c_fund(71),
        merker=such_merker(l=72.0), mod=WEIT, leistung="400", **steht("72.0"),
        ereignisse=[e for a in (70, 250, 430) for e in ([a, LEISTUNG, "-300", None], [a + 10, SOC, "73.0", None],
                                                        [a + 60, LEISTUNG, "400", None], [a + 70, SOC, "72.0", None])]
        + [[790, SOC, "71.0", None]])
    add("315f ganze Prozent, Zwischenladen um 2 % ohne Leistungs-Sensor: hält erst unter dem alten Tiefststand", 16,
        lambda s: c_fund(70)(s) if s.gestellt else (False, "nichts gestellt"), merker=such_merker(u=T0S - 60, l=71.0), mod=WEIT, **steht("71.0"),
        ereignisse=[[70, SOC, "72.0", None], [130, SOC, "73.0", None], [310, SOC, "72.0", None], [490, SOC, "71.0", None],
                    [850, SOC, "70.0", None]])
    add("316 genau −50 W: gilt nicht als Laden", 1, c_fund(72), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="-50", **steht("72.0"))
    add("316b −50,1 W: lädt", 1, c_m(u=T0S - 170, l=72.0), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="-50.1", **steht("72.0"))
    add("317 −0,06 kW: lädt", 1, c_m(u=T0S - 170, l=72.0), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="-0.06", einheit="kW", **steht("72.0"))
    add("317b −0,04 kW: lädt nicht", 1, c_fund(72), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="-0.04", einheit="kW", **steht("72.0"))
    add("317c −0,001 MW: lädt", 1, c_m(u=T0S - 170, l=72.0), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="-0.001", einheit="MW", **steht("72.0"))
    add("318 Leistung unbekannt: lädt nicht", 1, c_fund(72), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="unavailable", **steht("72.0"))
    add("318b Akku entlädt mit 3 kW: lädt nicht", 1, c_fund(72), merker=such_merker(u=T0S - 170, l=72.1), mod=WEIT, leistung="3000", **steht("72.0"))
    add("319 lädt, Zellwerte waren vorher weg: vergisst, seit wann", 1, c_m(u=0, v=0, l=72.0), merker=such_merker(v=T0S - 60, l=72.0), mod=WEIT, **LAD, **steht("72.0"))

    # nach dem Laden: erst wieder so tief wie davor
    add("319z lädt zwischen oben − 1 und oben: die Zeit beginnt gleich neu", 1, c_m(u=0, l=79.2), merker=such_merker(u=T0S - 60, l=79.2), mod=WEIT,
        **LAD, **steht("79.4"))
    add("320 nach dem Laden 2 % höher: zählt nicht", 3, c_nichts, merker=such_merker(l=72.4), mod=WEIT, **steht("74.3"))
    add("320b … und eine laufende Zeit beginnt neu", 1, c_m(u=0, l=72.4), merker=such_merker(u=T0S - 170, l=72.4), mod=WEIT, **steht("74.3"))
    add("321 0,2 über dem tiefsten Stand: zählt", 1, c_m(u=T0S + 60, l=72.0), merker=such_merker(l=72.0), mod=WEIT, **steht("72.2"))
    add("321b 0,3 darüber: noch nicht", 3, c_nichts, merker=such_merker(l=72.0), mod=WEIT, **steht("72.3"))
    add("321c läuft die Zeit schon, stören 0,4 darüber nicht: wartet auf den nächsten Tiefststand", 1, c_nichts, merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT,
        **steht("72.4"))
    add("321e … und findet ihn dann", 2, c_fund(71), merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.4"), ereignisse=[[70, SOC, "71.9", None]])
    add("321d 0,5 nicht mehr", 1, c_m(u=0, l=72.0), merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.5"))
    add("322 noch kein tiefster Stand gemerkt: zählt und merkt ihn sich", 1, c_m(u=T0S + 60, l=72.3), merker=such_merker(l=0), mod=WEIT, **steht("72.3"))

    # der tiefste Stand läuft mit
    add("323 0,4 tiefer: merkt sich nichts Neues", 3, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **steht("71.6"))
    add("323b 0,5 tiefer: läuft mit", 1, c_m(l=71.5, u=0, v=0), merker=such_merker(l=72.0), mod=KEIN, **steht("71.5"))
    add("323c auch während die 3 Minuten laufen", 1, c_m(l=71.2, u=T0S - 60), merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **steht("71.2"))
    add("323d auch wenn der Akku lädt (Ladestand hinkt nach)", 1, c_m(l=71.2, u=T0S - 60), merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **LAD, **steht("71.2"))
    add("323e auch ohne lesbare Zellwerte", 1, c_m(l=71.2, v=T0S - 60), merker=such_merker(v=T0S - 60, l=72.0), **steht("71.2"))
    add("323f beim Neubeginn gilt der tiefere: 71,8 statt 72", 1, c_m(l=71.8, u=T0S + 60), merker=such_merker(l=72.0), mod=WEIT, **steht("71.8"))
    add("323g mit zwei Kommastellen: gerundet", 1, c_m(l=71.3), merker=such_merker(l=72.0), mod=KEIN, **steht("71.26"))
    add("323h über oben − 1 läuft er noch nicht mit", 2, c_nichts, merker=such_merker(l=0), mod=KEIN, **steht("79.4"))
    add("323i genau bei oben − 1 schon", 1, c_m(l=79.0), merker=such_merker(l=0), mod=KEIN, **steht("79.0"))
    add("323j während der 3 Minuten in Schritten von 0,1", 1, c_m(l=71.9, u=T0S - 60), merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **steht("71.9"))
    add("323k 0,04 tiefer: noch nicht", 1, c_nichts, merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **steht("71.96"))
    add("323l ohne laufende Zeit 0,44 tiefer: noch nicht", 1, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **steht("71.56"))
    add("323n genau 0,05 tiefer: noch nicht", 1, c_nichts, merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **steht("71.95"))
    add("323o ohne laufende Zeit genau 0,45 tiefer: noch nicht", 1, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **steht("71.55"))
    add("323m … 0,46 tiefer schon", 1, c_m(l=71.5), merker=such_merker(l=72.0), mod=KEIN, **steht("71.54"))
    add("324 Ladestand unbekannt: der tiefste Stand bleibt", 1, c_m(l=72.0, v=T0S + 60), merker=such_merker(l=72.0), **{**steht("72.0"), "soc": "unknown"})

    # Ladestand nur in ganzen Prozent: nach dem Laden läuft bei derselben Zahl die Zeit, gehalten wird erst bei der nächsten darunter
    add("325 ganze Prozent, 2 % höher: der tiefste Stand bleibt", 2, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **steht("74.0"))
    add("325b ganze Prozent, 1 % höher und lädt: bleibt", 2, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **LAD, **steht("73.0"))
    add("325c ganze Prozent, 1 % höher ohne Laden: bleibt", 2, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **steht("73.0"))
    add("325d ganze Prozent, wieder 72 nach dem Laden: hält noch nicht an", 3, c_nichts, merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.0"))
    add("325e … bei 71 schon", 1, c_fund(71), merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("71.0"))
    add("325f Kommastelle beim Ladestand: 73,6 ändert nichts", 2, c_nichts, merker=such_merker(l=72.0), mod=KEIN, **LAD, **steht("73.6"))

    # wieder ganz oben: von vorn
    add("326 lädt bis oben: der tiefere Stand davor zählt nicht mehr", 1, c_m(l=0, u=0), merker=such_merker(u=T0S - 60, l=74.0), mod=WEIT, **steht("80.0"))
    add("326b bei 79,9 noch nicht", 2, c_nichts, merker=such_merker(l=74.0), mod=KEIN, **steht("79.9"))
    add("326c oben ohne tiefsten Stand: nichts", 2, c_nichts, merker=such_merker(l=0), mod=KEIN, **steht("80.0"))

    # unten angekommen
    add("327 unten angekommen, lädt gerade: endet noch nicht", 2, c_nichts, merker=such_merker(l=65.0), mod=KEIN, **LAD, **steht("65.0"))
    add("327b … danach schon", 2, c_leer, merker=such_merker(l=65.0), mod=KEIN, **LAD, **steht("65.0"), ereignisse=[[70, LEISTUNG, "0", None]])

    # Ein höheres Ziel als die untere Grenze nur in dem Takt, in dem die Anzeige einen neuen Tiefststand meldet: Steht sie still,
    # während der Akku weiter entlädt, lüde der Wechselrichter sonst aus dem Netz
    AUSSETZER = [[70, SOC, "unavailable", None], [130, SOC, "72.0", None]]  # danach sieht der alte Wert frisch aus
    BLIND = dict(merker=such_merker(v=T0S - 840, l=72.0))
    LEER_STEHT = lambda s: (merker(s).get("x") == 1 and not logs(s) and s.st[ZIEL] == "65.0", f"{merker(s)} {logs(s)}")
    add("328 Zellwerte 15 min weg, Anzeige steht: wartet", 2, LEER_STEHT, **BLIND, **steht("72.0"))
    add("328b … auch nach 40 min und mit gelernten Zielen", 2, LEER_STEHT, merker=such_merker(v=T0S - 2340, l=72.0), gelernt=gelernt(75, 74), **steht("72.0"))
    add("328c … auch wenn der Sensor kurz ausfällt", 4, LEER_STEHT, **BLIND, **steht("72.0"), ereignisse=AUSSETZER)
    add("328d … auch nach einem Neustart", 5, LEER_STEHT, **BLIND, **steht("72.0"), ha_aus=[[70, 150]])
    add("328e … auch wenn sie höher steht als der tiefste Stand", 2, LEER_STEHT, **BLIND, **steht("78.0"))
    add("328f fällt nur um 0,4: wartet", 2, LEER_STEHT, **BLIND, **steht("71.6"))
    add("328g fällt um 0,5: festes Ziel 70", 1, c_fest(70), **BLIND, **steht("71.5"))
    add("328h 65,9 (weniger als 1 % über der unteren Grenze): festes Ziel auch ohne neuen Tiefststand", 1, c_fest(65), merker=such_merker(v=T0S - 840, l=65.9), **steht("65.9"))
    add("328i bei 66,0 noch nicht", 2, LEER_STEHT, merker=such_merker(v=T0S - 840, l=66.0), **steht("66.0"))
    add("328j noch kein tiefster Stand gemerkt: merkt ihn sich nur", 2, c_m(l=72.0, v=T0S - 840, x=1), merker=such_merker(v=T0S - 840, l=0), **steht("72.0"))
    add("328k untere Grenze 70: bei 70,9 festes Ziel 70", 1, c_fest(70), merker=such_merker(v=T0S - 840, l=70.9, g=70), **{**steht("70.9"), "ziel": "70.0"})
    add("328l … auch wenn er gerade lädt: wartet", 2, LEER_STEHT, **BLIND, **LAD, **steht("72.0"))
    add("329 Abstand reicht, Anzeige steht: hält noch nicht an", 2, c_nichts, merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.0"))
    add("329b … sobald sie fällt, schon", 2, c_fund(71), merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.0"), ereignisse=[[70, SOC, "71.8", None]])
    add("329c … nicht, wenn der Sensor nur kurz ausfällt", 5, lambda s: (merker(s).get("x") == 1 and not logs(s) and s.st[ZIEL] == "65.0", f"{merker(s)} {logs(s)}"),
        merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.0"), ereignisse=AUSSETZER)
    add("329d … nicht nach einem Neustart", 6, LEER_STEHT, merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("72.0"), ha_aus=[[70, 150]])
    add("329e bei 65,9 auch ohne neuen Tiefststand: hält bei 65", 1, c_fund(65), merker=such_merker(u=T0S - 170, l=65.9), mod=WEIT, **steht("65.9"))
    add("329f bei 66,0 nicht", 2, c_nichts, merker=such_merker(u=T0S - 170, l=66.0), mod=WEIT, **steht("66.0"))
    add("329g 0,04 tiefer ist kein neuer Tiefststand", 2, c_nichts, merker=such_merker(u=T0S - 170, l=72.0), mod=WEIT, **steht("71.96"))
    AUS_76 = {**steht("76.0"), "werte": '{"a":0}'}
    add("330 Suche aus, Anzeige steht: Ziel bleibt", 2, c_nichts, merker=such_merker(l=76.0), mod=M, **AUS_76)
    add("330b … sobald sie fällt: festes Ziel 70", 2, c_fest(70, "Suche ausgeschaltet", "search switched off"), merker=such_merker(l=76.0), mod=M,
        **AUS_76, ereignisse=[[70, SOC, "75.5", None]])
    add("330c … fällt sie nur um 0,4, noch nicht", 2, c_nichts, merker=such_merker(l=76.4), mod=M, **AUS_76)
    add("330d noch kein tiefster Stand gemerkt: merkt ihn sich nur", 2, c_m(l=76.0, x=1), merker=such_merker(l=0), mod=M, **AUS_76)
    add("330e bei 65,9 gleich: festes Ziel 65", 1, c_fest(65, "Suche ausgeschaltet", "search switched off"), merker=such_merker(l=65.9), mod=M,
        **{**steht("65.9"), "werte": '{"a":0}'})

    # Zellwerte eines Turms stehen still
    add("331 Zellwerte seit 30 min dieselben: nicht lesbar", 1, c_m(v=T0S + 60), merker=such_merker(l=72.0), mod={**WEIT, "steht": {"1": 1741}}, **steht("72.0"))
    add("331b genau 30 min: gilt noch", 1, c_m(u=T0S + 60), merker=such_merker(l=72.0), mod={**WEIT, "steht": {"1": 1740}}, **steht("72.0"))
    add("331c zwei Türme, der gesunde steht still: nicht lesbar", 1, c_m(v=T0S + 60), merker=such_merker(l=72.0),
        mod={**WEIT, "tuerme": 2, "steht": {"1": 1800}}, **steht("72.0"))
    add("332 zwei Türme, der mit dem Abstand ohne neue Werte: hält nicht an", 2, c_m(u=T0S - 170, l=72.0), merker=such_merker(u=T0S - 170, l=72.1),
        mod={**WEIT, "tuerme": 2, "steht": {"2": 200}}, **steht("72.0"))
    add("332b … der andere ohne neue Werte: hält an", 2, c_fund(72, "T2.M1"), merker=such_merker(u=T0S - 170, l=72.1),
        mod={**WEIT, "tuerme": 2, "steht": {"1": 200}}, **steht("72.0"))
    add("332c ein Modul seit 1 h unverändert, die anderen zappeln: gilt", 2, c_fund(72), merker=such_merker(u=T0S - 170, l=72.1),
        mod={**WEIT, "steht": {"1.5": 3600}}, **steht("72.0"))
    add("333 Zeit im Merker unter 0 (von Hand)", 1, c_fund(72), merker=such_merker(u=-5, l=72.5), mod=WEIT, **steht("72.0"))

    # Nur beobachten
    add("334 nur beobachtet: lädt, Abstand groß: zählt nicht", 2, c_nichts, soc="72.0", merker=beob_merker(o=1, u=0, l=72.0), mod=WEIT, **LAD, **BE)
    add("334b nur beobachtet: lädt, der tiefste Stand läuft mit", 1, c_o(1, u=0, l=71.4), soc="71.4", merker=beob_merker(o=1, u=0, l=72.0), mod=WEIT, **LAD, **BE)
    add("334c nur beobachtet: lädt lange, der Ladestand bleibt: die Zeit läuft weiter", 2, c_nichts, soc="72.0", merker=beob_merker(o=1, u=T0S - 3000, l=72.0), mod=WEIT, **LAD, **BE)
    add("334d nur beobachtet: lädt, die Zeit ist um, die Anzeige fällt: kein Eintrag", 1, c_o(1, u=T0S - 170, l=71.9), soc="71.9",
        merker=beob_merker(o=1, u=T0S - 170, l=72.0), mod=WEIT, **LAD, **BE)
    add("335 nur beobachtet: nach dem Laden höher: zählt nicht", 2, c_nichts, soc="74.3", merker=beob_merker(o=1, u=0, l=72.0), mod=WEIT, **BE)
    add("335b nur beobachtet: … tiefer als davor: zählt", 2, c_wuerde(71, False), soc="71.9", merker=beob_merker(o=1, u=T0S - 170, l=72.0), mod=WEIT, **BE)
    add("336 nur beobachtet: wieder oben: der tiefste Stand fällt weg", 1, c_o(1, u=0, l=0), soc="80.0", merker=beob_merker(o=1, u=0, l=74.0), mod=M, **BE)
    add("337 nur beobachtet: unter 65, lädt kurz, Zeit läuft: wartet", 1, c_o(1), soc="64.8", merker=beob_merker(o=1, u=T0S - 60, l=65.0), mod=WEIT, **LAD, **BE)
    add("337b nur beobachtet: unter 65, lädt, keine Zeit läuft: nichts gefunden", 1, lambda s: (merker(s).get("o") == 0 and len(logs(
        s, "hätte bis 65 %", "would have found no window")) == 1, f"{merker(s)} {logs(s)}"), soc="64.0", merker=beob_merker(o=1, u=0, l=65.0), mod=KEIN, **LAD, **BE)
    add("337c nur beobachtet: unter 65, lädt, Zeit läuft, kein Abstand mehr: erst die Zeit weg", 1, c_o(1, u=0, l=64.8), soc="64.8",
        merker=beob_merker(o=1, u=T0S - 60, l=65.0), mod=KEIN, **LAD, **BE)
    add("338 nur beobachtet: Anzeige steht: kein Eintrag", 2, c_nichts, soc="72.0", merker=beob_merker(o=1, u=T0S - 170, l=72.0), mod=WEIT, **BE)
    add("338b nur beobachtet: Anzeige steht bei 65,9: würde bei 65 anhalten", 2, c_wuerde(65, False), soc="65.9", merker=beob_merker(o=1, u=T0S - 170, l=65.9), mod=WEIT, **BE)
    add("338c nur beobachtet: … auch nach einem Aussetzer kein Eintrag bei 72", 5, lambda s: (merker(s).get("o") == 1 and not logs(s), f"{merker(s)} {logs(s)}"),
        soc="72.0", merker=beob_merker(o=1, u=T0S - 170, l=72.0), mod=WEIT, ereignisse=AUSSETZER, **BE)
    add("339 nur beobachtet: kein Abstand: der tiefste Stand läuft mit", 1, c_o(1, u=0, l=70.0), soc="70.0", merker=beob_merker(o=1, u=0, l=72.0), mod=KEIN, **BE)
    add("339b nur beobachtet: war nie oben: kein tiefster Stand", 2, c_nichts, soc="70.0", merker=beob_merker(o=0, u=0), mod=KEIN, **BE)
    add_s("340 Startzeit, nur beobachten: behält auch den tiefsten Stand", 2, lambda s: (merker(s).get("o") == 1 and merker(s).get("l") == 70.0
        and merker(s).get("d") == "2026-12-09", f"{merker(s)}"), soc="70.0", merker=mk(s="beob", w="", d="2026-12-08", o=1, u=0, l=70.0), mod=KEIN, **BE)

    # ganze Wege mit Sonne: 80 → entlädt, lädt zwischendurch, entlädt wieder
    def c_sonne(s):
        m = merker(s)
        return (m.get("x") == 2 and 65 <= m["g"] <= 71 and len(logs(s, "Fenster gefunden", "window found")) == 1
                and all(z <= max(65, l or 0) for z, l, _ in s.gestellt[1:])), f"Merker {m}, gestellt {s.gestellt}, {logs(s)}"
    for i, (von, bis) in enumerate(((180, 300), (420, 720), (600, 660), (690, 840))):
        add(f"34{1 + i} ganzer Weg, Sonne von Minute {von // 60} bis {bis // 60}", 60, c_sonne, werte=AN, mod=M, gelernt="", sonne=[[von, bis]],
            leistung="400", **OBEN)
    add("345 ganzer Weg, Sonne lädt wieder bis oben", 60, c_sonne, werte=AN, mod=M, gelernt="", sonne=[[300, 600]], leistung="400", **OBEN)
    add("346 ganzer Weg ohne Leistungs-Sensor", 60, c_sonne, werte=AN, mod=M, gelernt="", sonne=[[420, 720]], **OBEN)

    # ---- 1.78.0 (1.x B-221, B-223): einzelne falsche Werte des Ladestands und Lücken in den Takten ----
    # Beim Senken gilt ein Wert mehr als 3 % unter dem Ziel erst, wenn er 15 min derselbe ist. Er kommt erst nach dem Start
    # („ereignisse“) oder steht schon („seit“: Sekunden vor dem Start)
    def falsch(wert, ab=10, bis=None, danach="71.4"):
        return [[ab, SOC, wert, None]] + ([[bis, SOC, danach, None]] if bis else [])
    FEST_AN = dict(merker=such_merker(v=T0S - 900, l=72.0))  # Zellwerte fehlen seit 15 min: das feste Ziel steht an
    add("350 festes Ziel steht an, 1 min lang 0 %: stellt nichts, danach 70", 2, lambda s: (c_fest(70)(s)[0] and [g[:2] for g in s.gestellt] == [(70.0, 71.4)], f"{s.gestellt} {merker(s)}"),
        **FEST_AN, **steht("72.0"), ereignisse=falsch("0.0", 10, 70))
    add("350b … 40 % für 12 min: ebenso", 14, lambda s: (c_fest(70)(s)[0] and [g[0] for g in s.gestellt] == [70.0], f"{s.gestellt} {merker(s)}"),
        **FEST_AN, **steht("72.0"), ereignisse=falsch("40.0", 10, 730))
    add("351 sucht, 1 min lang 0 %: kein „kein Fenster gefunden“, sucht weiter", 3, c_m(x=1, l=71.4), merker=such_merker(l=72.0), mod=KEIN, **steht("72.0"),
        ereignisse=falsch("0.0", 10, 70))
    add("351b … während die 3 Minuten laufen: Sie beginnen neu, danach gefunden", 6, c_fund(71), merker=such_merker(u=T0S - 60, l=72.0), mod=WEIT, **steht("72.0"),
        ereignisse=[*falsch("0.0", 10, 70), [250, SOC, "71.2", None]])
    add("352 ohne Suche, 1 min lang 40 % bei Reserve 70: noch nicht im Fenster", 1, c_nichts, merker=lauf_merker("senken", g=70), ziel="70.0", reserve="70.0", lh=False,
        soc="74.0", **W, ereignisse=falsch("40.0"))
    add("353 genau 3 % unter dem Ziel: gilt sofort", 1, c_leer, merker=such_merker(l=65.0), mod=KEIN, **{**steht("65.0"), "ereignisse": falsch("62.0")})
    add("353b 3,1 % darunter: noch nicht", 1, c_nichts, merker=such_merker(l=65.0), mod=KEIN, **{**steht("65.0"), "ereignisse": falsch("61.9")})
    add("354 55 % seit 14:59 min: gilt noch nicht", 1, c_nichts, merker=such_merker(l=66.0), mod=KEIN, **{**steht("55.0"), "seit": {SOC: 839}})
    add("354b seit genau 15 min: gilt, der tiefste Stand springt mit, endet noch nicht", 1, c_m(x=1, l=55.0), merker=such_merker(l=66.0), mod=KEIN,
        **{**steht("55.0"), "seit": {SOC: 840}})
    add("354c … und endet im Takt darauf", 2, c_leer, merker=such_merker(l=66.0), mod=KEIN, **{**steht("55.0"), "seit": {SOC: 840}})
    add("355 im Fenster gilt die Regel nicht: 0 % ändert nichts", 2, c_nichts, merker=lauf_merker("fenster", g=70, f=T0S - 60, c=0), ziel="70.0", soc="70.0",
        reserve="70.0", lh=False, **W, ereignisse=falsch("0.0"))
    # Lücke: Der tiefste Stand springt um mehr als 4 % – gehalten wird erst beim nächsten Fallen
    add("356 genau 4 % tiefer: gefunden bei 72", 1, c_fund(72), merker=such_merker(u=T0S - 600, l=76.0), mod=WEIT, **steht("72.0"))
    add("356b 4,1 % tiefer: merkt sich nur den Stand", 1, c_m(x=1, u=T0S - 600, l=71.9), merker=such_merker(u=T0S - 600, l=76.0), mod=WEIT, **steht("71.9"))
    add("356c … steht die Anzeige danach, bleibt es dabei", 5, c_m(x=1, u=T0S - 600, l=71.9), merker=such_merker(u=T0S - 600, l=76.0), mod=WEIT, **steht("71.9"))
    add("356d … beim nächsten Fallen gefunden", 3, c_fund(71), merker=such_merker(u=T0S - 600, l=76.0), mod=WEIT, **steht("71.9"),
        ereignisse=[[130, SOC, "71.6", None]])
    add("357 Sprung ans untere Ende: endet erst im Takt darauf", 1, c_m(x=1, l=65.0), merker=such_merker(l=72.0), mod=KEIN, **steht("65.0"))
    add("357b … dann „kein Fenster gefunden“", 2, c_leer, merker=such_merker(l=72.0), mod=KEIN, **steht("65.0"))
    add("358 festes Ziel nach einem Sprung: erst beim nächsten Fallen", 1, c_m(x=1, l=67.0), merker=such_merker(v=T0S - 900, l=75.0), **steht("67.0"))
    add("358b … dann 66", 3, c_fest(66), merker=such_merker(v=T0S - 900, l=75.0), **steht("67.0"), ereignisse=[[130, SOC, "66.5", None]])
    # Oberes Ziel im Durchgang gesenkt: Der tiefste Stand läuft auch über „oben − 1“ mit, aber er beginnt dort nicht
    T76 = dict(eingaben={"top": 76})
    add("359 oben im Durchgang auf 76, Ladestand 75,5: der tiefste Stand läuft mit", 1, c_m(x=1, l=75.5), merker=such_merker(l=76.2), mod=KEIN, **T76, **steht("75.5"))
    add("359b … ohne gemerkten Stand nicht", 2, c_nichts, merker=such_merker(l=0), mod=KEIN, **T76, **steht("75.5"))
    add("359c … Suche ausgeschaltet, die Anzeige steht: Ziel bleibt bei 65", 3, c_nichts, merker=such_merker(l=75.5), mod=KEIN, **T76, **{**steht("75.5"), "werte": '{"a":0}'})
    # nur beobachtet: Die 15 Minuten gelten nicht, ein Sprung sagt aber nie gleich „kein Fenster“
    add("360 nur beobachtet, 1 min lang 0 %: kein Eintrag", 4, lambda s: (merker(s).get("o") == 1 and not logs(s), f"{merker(s)} {logs(s)}"), soc="72.0",
        merker=beob_merker(o=1, u=0, l=72.0), mod=KEIN, ereignisse=falsch("0.0", 10, 70), **BE)
    add("360b nur beobachtet, Sprung auf 64: Eintrag erst im Takt darauf", 1, c_o(1, l=64.0), soc="64.0", merker=beob_merker(o=1, u=0, l=70.0), mod=KEIN, **BE)
    add("360c … dann „hätte kein Fenster gefunden“", 2, lambda s: (merker(s).get("o") == 0 and len(logs(s, "hätte bis 65 %", "would have found no window")) == 1,
        f"{merker(s)} {logs(s)}"), soc="64.0", merker=beob_merker(o=1, u=0, l=70.0), mod=KEIN, **BE)
    # Nur der Ablauf war aus, die Anzeige steht seither höchstens 4 % unter dem gemerkten Stand: Auch dann erst beim nächsten
    # Fallen. Der Takt kommt 60 s nach dem Start, „seit“ 90 heißt dort 150 s
    LANG = such_merker(u=T0S - 600, l=75.0)
    def alt(soc, s=1200, **x):
        return {**steht(soc), "seit": {SOC: s}, **x}
    add("361 3 % tiefer, die Anzeige steht seit genau 150 s: gefunden bei 72", 1, c_fund(72), merker=LANG, mod=WEIT, **alt("72.0", 90))
    add("361b … seit 151 s: merkt sich nur den Stand", 1, c_m(x=1, u=T0S - 600, l=72.0), merker=LANG, mod=WEIT, **alt("72.0", 91))
    add("361c … bleibt sie stehen, bleibt es dabei", 5, c_m(x=1, u=T0S - 600, l=72.0), merker=LANG, mod=WEIT, **alt("72.0"))
    add("361d … beim nächsten Fallen gefunden", 3, c_fund(71), merker=LANG, mod=WEIT, **alt("72.0", ereignisse=[[130, SOC, "71.6", None]]))
    add("361e derselbe Wert noch einmal gemeldet zählt nicht als Fallen", 3, c_m(x=1, u=T0S - 600, l=72.0), merker=LANG, mod=WEIT,
        **alt("72.0", ereignisse=[[50, SOC, "72.0", None], [130, SOC, "72.0", None]]))
    add("362 an der unteren Grenze zählt das Alter nicht: gefunden bei 65", 1, c_fund(65), merker=such_merker(u=T0S - 600, l=68.0), mod=WEIT, **alt("65.4"))
    add("363 festes Ziel nach einer Pause: erst beim nächsten Fallen", 1, c_m(x=1, l=72.0), merker=such_merker(v=T0S - 900, l=75.0), **alt("72.0"))
    add("363b … dann 70", 3, c_fest(70), merker=such_merker(v=T0S - 900, l=75.0), **alt("72.0", ereignisse=[[130, SOC, "71.5", None]]))
    add("364 Suche nach einer Pause ausgeschaltet: Ziel bleibt bei 65", 1, c_m(x=1, l=72.0), merker=such_merker(l=75.0), mod=KEIN,
        **{**alt("72.0"), "werte": '{"a":0}'})
    add("365 nur beobachtet, nach einer Pause: noch kein Fund", 1, lambda s: (merker(s).get("o") == 1 and not logs(s), f"{merker(s)} {logs(s)}"), soc="72.0",
        merker=beob_merker(o=1, u=T0S - 600, l=75.0), mod=WEIT, seit={SOC: 1200}, **BE)

    # Zufallsfolgen (fest vorgegeben): Ladestand, Leistung, Zellwerte und Neustarts durcheinander. Geprüft wird die eine
    # Regel, auf die es ankommt: Über die untere Grenze geht das Ziel nur, wenn die Anzeige gerade so tief ist wie noch nie seit
    # oben, und nie über sie. Bleibt sie stehen, fällt der Sensor dabei auch einmal aus
    def c_zufall(s):
        return all(z <= 65 or (f and z <= l) for z, l, f in s.gestellt), f"gestellt {s.gestellt}, {merker(s)}, {logs(s)}"
    for i in range(48):
        z = random.Random(1000 + i).random
        stelle, soc, zeit, ereig, mv = i % 3, 79.0 - 8 * z(), 0, [], 9.0
        folge = 1 if z() < 0.75 else -1  # entlädt oder lädt
        steht_bis, ereig_soc = 0, "79.0"
        while zeit < 75 * 60:
            zeit += 20 + int(z() * 100)
            if z() < 0.12:
                folge = -folge
                ereig.append([zeit, LEISTUNG, ("%d" % (folge * (30 + int(z() * 900)))) if z() < 0.9 else "unavailable", None])
            if zeit < steht_bis:
                if z() < 0.1:
                    ereig += [[zeit, SOC, "unavailable", None], [zeit + 15, SOC, ereig_soc, None]]
                continue
            if z() < 0.03:
                steht_bis = zeit + int(z() * 3000)
            soc = min(84.0, max(60.0, soc - folge * z() * 0.7))
            ereig_soc = str(float([round(soc, 1), int(soc), round(soc)][stelle]))
            ereig.append([zeit, SOC, ereig_soc if z() < 0.98 else "unavailable", None])
        weg = [[a, a + int(z() * 1500)] for a in (int(z() * 4000),)] if z() < 0.4 else []
        mod = {"kurve": [[66 + 9 * z(), 15.0 + 10 * z()], [72 + 6 * z(), 12 + 6 * z()], [90, 9.0]], "weg": weg,
               "abfrage": [30, 60, 300, 600][int(z() * 4)], "tuerme": 1 + int(z() * 2)}
        mod["kurve"].sort()
        wk = dict(mod=mod, ereignisse=ereig, leistung="300", lh=False, werte=AN, gelernt=gelernt(74, 72))
        if z() < 0.3:
            a = 60 * int(5 + z() * 40)
            wk["ha_aus"] = [[a, a + 60 * int(2 + z() * 10)]]
        if i % 4 == 3:
            wk.update(soc="80.0", merker=beob_merker(o=1 + int(z() * 2), u=0, l=0), stufe="Nur beobachten")
        else:
            wk.update(soc="79.0", reserve="65.0", ziel="65.0", merker=such_merker(l=0), **W)
        add(f"Z{i + 1:02d} Zufallsfolge", 80, c_zufall, **wk)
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
            print(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}"[:1500], flush=True)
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
                    print(f"ok  {sz['name']} [{sprache}]: {msg}"[:300])
                continue
            print(f"FEHLER {sz['name']} [{sprache}]" + ("" if e_ok else f" – Erwartung verfehlt: {msg}"[:800]))
            if os.environ.get("FP_KURZ"):  # Fehlerprobe: ein Unterschied genügt
                return False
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
