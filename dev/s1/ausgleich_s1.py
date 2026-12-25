"""S-1 für das „Ausgleichs-Halten“ (Baustein 5): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/ausgleich_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/ausgleich_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Startzeit 18:00 (Eingabe; Start-Szenarien 15:31:30), Stufe „Aktiv“, Akku-Modus „Automatik“, Ladestand 40 %,
Zellen 3,300/3,340 V, Spreizung 40 mV, Ziel 50 %, Notstromreserve 5 %, Laden & Halten aus. Laden & Halten ist
nachgebildet, soweit das Ausgleichs-Halten es sieht (``lh=False``: es läuft nicht): jede Minute (Sekunde 30) lädt der
Akku 1 % bis zum Ziel; steht er dort, ist die Reserve das Ziel; sonst entlädt das Haus ihn um 1 % bis zur Reserve.
Zu „Halten bis“ geht der Schalter aus, 5 s danach ist die Reserve wieder 5 %. Die meisten Szenarien beginnen mitten in
einem Durchgang (Merker), damit nicht Stunden nachgespielt werden müssen.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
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
WERTE = "input_text.akku_ausgleich_werte"  # Feineinstellungen der Karte (1.x 1.76.0): f = Fenster
T0S = int(B.T0.timestamp())
TAG, STD, MIN = 86400, 3600, 60
MORGEN_12 = int(datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc).timestamp())  # Endzeit des Durchgangs ab 15:31
MORGEN_01 = MORGEN_12 - 11 * 3600  # Prüfzeit des Vollladen-Wächters in der Nacht
VORGABE = {"cell_min_entity": ZMIN, "cell_max_entity": ZMAX, "spread_entity": SPREAD, "soc_entity": SOC,
           "backup_entities": [BACKUP], "grid_status_entities": [NETZ], "stage_entity": STUFE, "memo_entity": MERKER,
           "values_entity": WERTE,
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


class Welt(B.Welt):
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
        for e, v in werte.items():
            if e not in ohne:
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
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent=p[3])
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
            self.set(ent, str(float(data["value"])), None, parent="ag")
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str) and len(data["value"]) <= 255, (ent, data)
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
                           backup=(BACKUP,), netzstatus=(NETZ,), voll_stufe=V_STUFE, voll_zuletzt=V_ZULETZT, voll_tage=V_TAGE,
                           voll_werte=V_WERTE, voll_aussetzen=V_AUSSETZEN,
                          voll_merker=V_MERKER)
    v = AG.AusgleichEinstellungen()
    zu = {"start_time": "start", "end_time": "ende", "start_soc_max": "start_soc_max", "top": "oben", "window": "fenster",
          "window_cell_min": "fenster_zelle", "window_spread_min": "fenster_spreizung", "end_spread": "ende_spreizung",
          "end_minutes": "ende_minuten", "check_minutes": "pruef_minuten", "hold_cell_min": "halte_zelle",
          "cell_max_abort": "zelle_abbruch", "soc_abort": "soc_abbruch", "top_hours": "oben_stunden",
          "full_check_time": "pruefzeit", "full_retry_days": "neuer_versuch"}
    return AG.Ausgleich(r, AG.AusgleichEinstellungen(sprache=sprache, **{n: e.get(k, getattr(v, n)) for k, n in zu.items()}))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st.get(MERKER, "")
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    return [(x[0], x[2], x[4]) for x in s.spur if x[1] == "dienst" and (a is None or x[2] == a)]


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
    add("52 Fenster, Spreizung nicht lesbar: verfehlt", 2, c_ende("endet", "ends", *VERFEHLT, "verfehlt"), merker=fenster_merker(),
        spread="unavailable", **F)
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
    add("120 Fenster seit 20 min, tiefste Zelle nicht lesbar: verfehlt", 2, c_ende("endet", "ends", *VERFEHLT, "verfehlt"),
        merker=fenster_merker(), **{**F, "zmin": "unavailable"})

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
    add_s("153 Merker des Wächters kein JSON (beginnt mit „{“): kein Lauf", 2,
          lambda s: (not s.logbuch and s.st[MERKER] == "" and not dienste(s), f"Merker {s.st[MERKER]}, Spur {s.spur[:3]}"),
          v_stufe="Aktiv", v_merker="{kaputt", lh=False)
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
