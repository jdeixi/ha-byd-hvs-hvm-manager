"""S-1 für die „Winter-Schonung“ (Baustein 4): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/winter_schonung_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/winter_schonung_s1.py pruefen [-v]

Die Welt: Start Mittwoch 15:30 (UTC), Stufe „Aktiv“, Akku-Modus „Automatik“, Ladestand 4 %, tiefste Zelle 2,95 V, Ziel
80 %, Laden & Halten aus, Notstromreserve lesbar. Laden & Halten ist nachgebildet, soweit die Winter-Schonung es sieht:
Schalter an → nach 2 s ist die Notstromreserve gemerkt („Reserve vorher“ 7); zu „Halten bis“ geht der Schalter aus, 5 s
danach ist die Reserve zurück („Reserve vorher“ 0). ``lh=False``: Laden & Halten läuft nicht (nichts beendet es). Den
Merker „hält über Entladesperre“ gibt es nur, wo ein Szenario ihn nennt (``sperre``). Die meisten Szenarien beginnen mit
einer laufenden Zählung im Merker (``a`` Stunden zurück), damit nicht 6 Stunden nachgespielt werden müssen.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

WS = B.kern_laden("winter_schonung_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "winter_schonung.json"

ZMIN, SOC, RES = "sensor.tiefste_zelle", "sensor.ladestand", "number.notstromreserve"
STUFE, MERKER, WERTE = "input_select.akku_winter_schonung", "input_text.akku_winter_schonung_merker", "input_text.akku_winter_schonung_werte"
HALTEN, BIS, VORHER = "input_boolean.akku_laden_halten", "input_datetime.akku_halten_bis", "input_number.akku_halten_reserve_vorher"
ZIEL, MODUS, KALIB = "input_number.akku_ziel_ladestand", "input_select.akku_modus", "input_boolean.akku_kalibrierhilfe_eingriff"
BACKUP, NETZ = "binary_sensor.notstrom", "sensor.netzstatus"
V_STUFE, V_ZULETZT, V_TAGE = "input_select.akku_vollladen", "input_datetime.akku_zuletzt_voll", "input_number.akku_vollladen_tage"
V_WERTE, V_AUSSETZEN = "input_text.akku_vollladen_werte", "input_datetime.akku_vollladen_aussetzen"
V_MERKER = "input_text.akku_vollladen_merker"
SPERRE = "input_boolean.akku_halten_sperre_eingriff"
T0S = int(B.T0.timestamp())
TAG, STD = 86400, 3600


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def mk(**x):
    """Merker wie vom Blueprint geschrieben."""
    return json.dumps(x, separators=(",", ":"))


def zaehlt(stunden):
    """Merker: die Zählung läuft seit ``stunden`` Stunden (vor T0)."""
    return mk(a=T0S - int(stunden * STD))


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        ohne = set(k.get("ohne", ()))
        werte = {ZMIN: k.get("zmin", "2.95"), SOC: k.get("soc", "4.0"), RES: k.get("reserve", "5.0"), STUFE: k.get("stufe", "Aktiv"),
                 MERKER: k.get("merker", ""), WERTE: k.get("werte", ""), HALTEN: k.get("halten", "off"),
                 VORHER: k.get("vorher", "0.0"), ZIEL: k.get("ziel", "80.0"), MODUS: k.get("modus", "Automatik"),
                 KALIB: k.get("kalib", "off"), BACKUP: k.get("backup", "off"), NETZ: k.get("netz", "on_grid"),
                 V_STUFE: k.get("v_stufe", "Aus"), V_TAGE: k.get("v_tage", "14.0"), V_WERTE: k.get("v_werte", ""),
                 V_MERKER: k.get("v_merker", "")}
        if "sperre" in k:
            werte[SPERRE] = k["sperre"]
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

    def _zeit(self, e, ts, init=False, parent=None):
        self.set(e, ts_text(ts), None, init=init, parent=parent, attrs={"timestamp": ts})

    def eingaben_vorgabe(self):
        return {"cell_min_entity": ZMIN, "soc_entity": SOC, "backup_entities": [BACKUP], "grid_status_entities": [NETZ],
                "stage_entity": STUFE, "memo_entity": MERKER, "values_entity": WERTE, "hold_entity": HALTEN, "until_entity": BIS,
                "before_entity": VORHER, "target_entity": ZIEL, "mode_entity": MODUS, "cal_active_entity": KALIB,
                "reserve_entity": RES, "full_stage_entity": V_STUFE, "full_last_entity": V_ZULETZT, "full_days_entity": V_TAGE,
                "full_values_entity": V_WERTE, "full_skip_entity": V_AUSSETZEN,
                "full_memo_entity": V_MERKER, "block_marker_entity": SPERRE}

    def physik(self):
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent=p[3])
        if self.lh and self.st.get(HALTEN) == "on":  # Laden & Halten endet zu „Halten bis“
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
            self.set(ent, str(float(data["value"])), None, parent="ws")
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str) and len(data["value"]) <= 255, (ent, data)
            self.set(ent, data["value"], None, parent="ws")
        elif a == "input_datetime.set_datetime":
            assert ent == BIS, (a, ent)
            self._zeit(ent, int(data["timestamp"]), parent="ws")
        elif a == "input_boolean.turn_on":
            assert ent == HALTEN, (a, ent)
            self.set(ent, "on", None, parent="ws")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = WS.WinterRollen(zelle_min=ZMIN, soc=SOC, stufe=STUFE, merker=MERKER, halten=HALTEN, bis=BIS, vorher=VORHER, ziel=ZIEL,
                        modus=MODUS, kalib=KALIB, reserve=RES, werte=WERTE, backup=(BACKUP,), netzstatus=(NETZ,),
                        voll_stufe=V_STUFE, voll_zuletzt=V_ZULETZT, voll_tage=V_TAGE, voll_werte=V_WERTE, voll_aussetzen=V_AUSSETZEN,
                          voll_merker=V_MERKER, sperre=e.get("block_marker_entity", SPERRE) or None)
    vorgabe = WS.WinterEinstellungen()
    return WS.WinterSchonung(r, WS.WinterEinstellungen(
        spannung=e.get("cell_voltage", vorgabe.spannung), max_soc=e.get("max_soc", vorgabe.max_soc),
        stunden=e.get("low_hours", vorgabe.stunden), ziel=e.get("target", vorgabe.ziel), halten=e.get("hold_hours", vorgabe.halten),
        pruefzeit=e.get("full_check_time", vorgabe.pruefzeit), neuer_versuch=e.get("full_retry_days", vorgabe.neuer_versuch),
        sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st.get(MERKER, "")
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[2], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def an(s):
    """Wie oft die Winter-Schonung Laden & Halten gestartet hat."""
    return len(dienste(s, "input_boolean.turn_on"))


def merker_schreiben(s):
    return [d["value"] for _, d in dienste(s, "input_text.set_value")]


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    # ---- Zählen und Starten ----
    def c1(s):
        m = merker(s)
        return (isinstance(m, dict) and set(m) == {"a"} and m["a"] % 300 == 0 and len(merker_schreiben(s)) == 1
                and not s.logbuch), f"Merker {m}, Spur {s.spur[:2]}"
    add("1 tief, keine Zählung: Zählung beginnt (nur Merker)", 11, c1)

    def c2(s):
        m = merker(s)
        return (an(s) == 1 and m["s"] == "an" and m["z"] == 80.0 and m["g"] == 10 and m["e"] - m["t"] == 24 * STD
                and s.st[ZIEL] == "10.0" and len(logs(s, "startet: lädt bis 10 % und hält bis", "starts: charges to 10 %")) == 1
                and len(logs(s, "unter 3.00 V (jetzt 2.950 V) · Ladestand 4 %", "below 3.00 V (now 2.950 V) · state of charge 4 %")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("2 seit 7 h tief: startet Laden & Halten (Ziel 10 %, 24 h)", 11, c2, merker=zaehlt(7))

    def c3(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "beob" and m["w"] == "" and m["a"] == T0S - 7 * STD
                and len(logs(s, "würde laden (nur beobachtet)", "would charge (observed only)")) == 1), f"Merker {m}, Logbuch {logs(s)}"
    add("3 Nur beobachten: würde laden, einmal", 16, c3, merker=zaehlt(7), stufe="Nur beobachten")

    def c4(s):
        return (an(s) == 0 and len(logs(s, "würde aussetzen: Akku-Modus ist „Laden aus Netz“", "would skip: battery mode is “Charge from grid”")) == 1), \
            f"Logbuch {logs(s)}"
    add("4 Nur beobachten, Akku-Modus nicht Automatik: würde aussetzen", 11, c4, merker=zaehlt(7), stufe="Nur beobachten",
        modus="Laden aus Netz")

    def c5(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "modus" and len(logs(s, "setzt aus: Akku-Modus ist „Entladen“",
                                                                                     "skips: battery mode is “Discharge”")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("5 Akku-Modus „Entladen“: setzt aus, nur einmal", 16, c5, merker=zaehlt(7), modus="Entladen")

    def c6(s):
        m = merker(s)
        return (an(s) == 0 and m["s"] == "aus" and m["w"] == "halten" and len(logs(s, "Laden & Halten läuft schon",
                                                                                      "charge & hold is already running")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("6 Laden & Halten läuft schon (von Hand): setzt aus", 11, c6, merker=zaehlt(7), halten="on", vorher="7.0", bis=T0S + 5 * STD)

    def c7(s):
        return (an(s) == 1 and len(logs(s, "setzt aus", "skips")) == 1 and len(logs(s, "startet", "starts")) == 1), f"Logbuch {logs(s)}"
    add("7 setzt aus (Modus), dann Automatik: startet", 16, c7, merker=zaehlt(7), modus="Laden aus Netz",
        ereignisse=[(400, MODUS, "Automatik", None)])

    def c8(s):
        return (an(s) == 0 and len(logs(s, "Stromausfall erkannt", "power outage detected")) == 1), f"Logbuch {logs(s)}"
    add("8 Notstrom aktiv: setzt aus", 11, c8, merker=zaehlt(7), backup="on")
    add("9 Netzstatus off_grid_operating: setzt aus", 11, c8, merker=zaehlt(7), netz="off_grid_operating")

    def c10(s):
        return (an(s) == 0 and len(logs(s, "die Kalibrierhilfe greift ein", "the calibration aid is intervening")) == 1), f"Logbuch {logs(s)}"
    add("10 Kalibrierhilfe greift ein: setzt aus", 11, c10, merker=zaehlt(7), kalib="on")

    def c11(s):
        return (an(s) == 0 and len(logs(s, "Vollladen ist fällig", "full charge is due")) == 1), f"Logbuch {logs(s)}"
    add("11 Vollladen fällig (morgen 01:00): setzt aus", 11, c11, merker=zaehlt(7), v_stufe="Aktiv")

    def c_start(s):
        return an(s) == 1, f"Logbuch {logs(s)}"
    add("12 Vollladen „zuletzt voll“ unbekannt (00:00:00): startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv",
        v_zuletzt="2026-11-19 00:00:00")
    add("13 Vollladen ausgesetzt bis übermorgen: startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv", v_aussetzen=T0S + 3 * TAG)
    add("14 Vollladen erst in 30 Tagen fällig: startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv", v_tage="30.0")
    add("15 Vollladen-Stufe „Nur beobachten“: startet", 11, c_start, merker=zaehlt(7), v_stufe="Nur beobachten")
    add("16 Vollladen fällig erst am 4. Tag (Halten 72 h, zuletzt vor 12 Tagen): setzt aus", 11, c11, merker=zaehlt(7),
        v_stufe="Aktiv", v_zuletzt=T0S - 12 * TAG, werte='{"d":72}')
    add("17 dasselbe mit Halten 48 h: startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv", v_zuletzt=T0S - 12 * TAG,
        werte='{"d":48}')
    add("18 Prüfzeit aus der Karte heute 16:00 (zuletzt vor 14 Tagen, Halten 2 h): setzt aus", 11, c11, merker=zaehlt(7),
        v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG, v_werte='{"u":"16:00"}', werte='{"d":2}')
    add("19 Prüfzeit der Karte ungültig (25:00): Eingabe 01:00 liegt nach 2 h Halten: startet", 11, c_start, merker=zaehlt(7),
        v_stufe="Aktiv", v_zuletzt=T0S - 14 * TAG, v_werte='{"u":"25:00"}', werte='{"d":2}')
    add("20 Prüfzeit als Eingabe 16:00:00: setzt aus", 11, c11, merker=zaehlt(7), v_stufe="Aktiv",
        v_zuletzt=T0S - 14 * TAG, werte='{"d":2}', eingaben={"full_check_time": "16:00:00"})

    # ---- Zählung beenden ----
    def c_leer(s):
        return s.st[MERKER] == "" and not s.logbuch and an(s) == 0, f"Merker {s.st[MERKER]}, Spur {s.spur[:2]}"
    add("21 Ladestand 6,5 % (über 5 + 1): Zählung vorbei", 6, c_leer, merker=zaehlt(3), soc="6.5")
    add("22 Zelle 3,02 V: Zählung vorbei", 6, c_leer, merker=zaehlt(3), zmin="3.02")

    def c_bleibt(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("23 Ladestand 6 %, Zelle 3,019 V: weder tief noch hoch – nichts", 11, c_bleibt, merker=zaehlt(3), soc="6.0", zmin="3.019")
    add("24 „fertig“ und hoch: Merker leer", 6, c_leer, merker=mk(s="fertig", t=T0S - 30 * STD), soc="20.0")
    add("25 „setzt aus“ und hoch: Merker leer", 6, c_leer, merker=mk(a=T0S - 7 * STD, s="aus", w="modus"), zmin="3.1")

    def c26(s):
        m = merker(s)
        return isinstance(m, dict) and set(m) == {"a"} and not s.logbuch, f"Merker {m}"
    add("26 „fertig“ und wieder tief: neue Zählung", 6, c26, merker=mk(s="fertig", t=T0S - 30 * STD))

    # ---- Stufe „Aus“ und Bereitschaft ----
    add("27 Stufe Aus mit Zählung: Merker leer", 6, c_leer, merker=zaehlt(3), stufe="Aus")
    add("28 Stufe Aus mit frischem Merker „unknown“: Merker leer", 6, c_leer, merker="unknown", stufe="Aus")
    add("29 Stufe Aus, Merker leer: nichts", 11, c_bleibt, stufe="Aus")
    add("30 Stufe nicht lesbar: nichts", 11, c_bleibt, merker=zaehlt(7), stufe="unavailable")
    add("31 Laden & Halten nicht lesbar: nichts", 11, c_bleibt, merker=zaehlt(7), halten="unavailable")
    add("32 Merker nicht lesbar: nichts", 11, c_bleibt, stufe="Aus", merker="unavailable")
    add("33 Merker fehlt: nichts", 11, c_bleibt, ohne=[MERKER])
    add("34 Reserve vorher noch 7 (Laden & Halten nicht frei): nichts", 11, c_bleibt, merker=zaehlt(7), vorher="7.0")
    add("35 Notstromreserve nicht lesbar: nichts", 11, c_bleibt, merker=zaehlt(7), reserve="unavailable")
    add("36 Akku-Modus unbekannt: nichts", 11, c_bleibt, merker=zaehlt(7), modus="unknown")
    add("37 Zelle nicht lesbar: nichts (die Zählung bleibt)", 11, c_bleibt, merker=zaehlt(7), zmin="unavailable")
    add("38 Zelle 2,4 V (unplausibel): nichts", 11, c_bleibt, merker=zaehlt(7), zmin="2.4")
    add("39 Ladestand nicht lesbar: nichts", 11, c_bleibt, merker=zaehlt(7), soc="unknown")
    add("40 erst 5 h tief: nichts", 11, c_bleibt, merker=zaehlt(5))

    def c41(s):
        return an(s) == 1 and dienste(s)[0][1]["value"].startswith('{"s":"an"') and s.spur[0][0] >= 360, f"Spur {s.spur[:1]}"
    add("41 Reserve vorher geht auf 0: startet beim nächsten Takt", 16, c41, merker=zaehlt(7), vorher="7.0",
        ereignisse=[(360, VORHER, "0.0", None)])

    def c42(s):
        return an(s) == 1 and s.spur[0][0] >= 300, f"Spur {s.spur[:1]}"
    add("42 genau 6 h tief erst beim zweiten Takt: startet dann", 11, c42, merker=mk(a=T0S + 300 - 6 * STD))

    def c43(s):
        m = merker(s)
        return isinstance(m, dict) and set(m) == {"a"} and not s.logbuch, f"Merker {m}"
    add("43 Merker kaputt („{kein json“): wie leer – neue Zählung", 6, c43, merker="{kein json")
    add("44 Merker Text „abc“: wie leer – neue Zählung", 6, c43, merker="abc")
    add("45 Merker mit a als Text („a“: „123“): Zählung läuft – nichts", 11, c_bleibt, merker='{"a":"' + str(T0S - STD) + '"}')
    add("46 Merker mit a als Kommazahl: startet", 11, c_start, merker='{"a":' + str(T0S - 7 * STD) + '.7}')

    # ---- Feineinstellungen der Karte ----
    def c47(s):
        m = merker(s)
        return (an(s) == 1 and m["g"] == 20 and m["e"] - m["t"] == 3 * STD and s.st[ZIEL] == "20.0"
                and len(logs(s, "unter 3.10 V (jetzt 3.050 V) · Ladestand 7 %", "below 3.10 V (now 3.050 V) · state of charge 7 %")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("47 Feineinstellungen u 3,1 / s 8 / h 2 / z 20 / d 3", 11, c47, merker=zaehlt(2.5), soc="7.0", zmin="3.05",
        werte='{"u":3.1,"s":8,"h":2,"z":20,"d":3}')

    def c48(s):
        m = merker(s)
        return (an(s) == 1 and m["g"] == 30 and m["e"] - m["t"] == 72 * STD and len(logs(s, "unter 3.20 V", "below 3.20 V")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("48 Feineinstellungen außerhalb: auf die Grenzen (u 3,2, s 3, z 30, d 72)", 11, c48, merker=zaehlt(7), soc="3.0", zmin="3.1",
        werte='{"u":5,"s":1,"z":99,"d":100}')

    def ziel_ist(z):
        def c(s):
            m = merker(s)
            return an(s) == 1 and m["g"] == z, f"Merker {m}"
        return c
    add("49 z 12,5 → 12 (gerundet wie in 1.x)", 11, ziel_ist(12), merker=zaehlt(7), werte='{"z":12.5}')
    add("50 z 17,5 → 18", 11, ziel_ist(18), merker=zaehlt(7), werte='{"z":17.5}')
    add("51 z als Text „22.5“ → 22", 11, ziel_ist(22), merker=zaehlt(7), werte='{"z":"22.5"}')
    add("52 z „abc“ → Eingabe 10", 11, ziel_ist(10), merker=zaehlt(7), werte='{"z":"abc"}')
    add("53 z true → Eingabe", 11, ziel_ist(15), merker=zaehlt(7), werte='{"z":true}', eingaben={"target": 15})
    add("54 Feineinstellungen kaputt: Eingaben", 11, ziel_ist(25), merker=zaehlt(7), werte='{"z":20,}', eingaben={"target": 25})

    add("54b z 13: ganze Prozent (1.x 1.76.0)", 11, ziel_ist(13), merker=zaehlt(7), werte='{"z":13}')
    add("54c Eingabe 13: ganze Prozent", 11, ziel_ist(13), merker=zaehlt(7), eingaben={"target": 13})

    def c55(s):
        return an(s) == 0 and not s.spur, f"Spur {s.spur[:2]}"
    add("55 Eingabe Schwelle 2,9 V: Zelle 2,95 ist hoch (ab 2,92) – Zählung vorbei", 11, c_leer, merker=zaehlt(7),
        eingaben={"cell_voltage": 2.9})
    add("56 Eingabe höchstens 3 %: Ladestand 4 nicht tief – nichts", 11, c55, merker=zaehlt(7), eingaben={"max_soc": 3})
    add("57 Eingabe 8 h: nach 7 h nichts", 11, c55, merker=zaehlt(7), eingaben={"low_hours": 8})

    def c58(s):
        m = merker(s)
        return an(s) == 1 and m["e"] - m["t"] == 2 * STD, f"Merker {m}"
    add("58 Eingabe Halten 2 h", 11, c58, merker=zaehlt(7), eingaben={"hold_hours": 2})

    # ---- Ende, Abbruch, hängt ----
    an_merker = lambda t, e, z=80.0, g=10: mk(s="an", t=t, e=e, z=z, g=g)  # noqa: E731

    def c59(s):
        m = merker(s)
        return (m == {"s": "fertig", "t": T0S - 2 * STD} and s.st[ZIEL] == "80.0" and len(logs(s)) == 1
                and len(logs(s, "beendet · Ziel wieder 80 %", "ended · target back to 80 %")) == 1), \
            f"Merker {m}, Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("59 Halten bis erreicht: Laden & Halten aus, Ziel wieder 80 %", 6, c59, merker=an_merker(T0S - 2 * STD, T0S + 200),
        halten="on", vorher="7.0", ziel="10.0", bis=T0S + 200)

    def c60(s):
        return (s.st[ZIEL] == "50.0" and len(logs(s, "beendet", "ended")) == 1 and not logs(s, "Ziel wieder", "target back")), \
            f"Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("60 Ziel inzwischen geändert (50): bleibt", 16, c60, merker=an_merker(T0S - 2 * STD, T0S + 200), halten="on", vorher="7.0",
        ziel="50.0", bis=T0S + 200)

    def c61(s):
        return s.st[ZIEL] == "10.0" and not logs(s, "Ziel wieder", "target back") and len(logs(s)) == 1, f"Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("61 gemerktes Ziel unter 10: bleibt", 16, c61, merker=an_merker(T0S - 2 * STD, T0S + 200, z=5.0), halten="on", vorher="7.0",
        ziel="10.0", bis=T0S + 200)

    def c62(s):
        x = [d[0] for d in s.spur if d[1] == "dienst"]
        return len(logs(s)) == 1 and x and x[0] >= 600, f"Spur {s.spur[:2]}"
    add("62 Laden & Halten erst 10 s vor dem Takt aus: Ende erst beim nächsten Takt", 16, c62,
        merker=an_merker(T0S - 2 * STD, T0S + 290), halten="on", vorher="7.0", ziel="10.0", bis=T0S + 290)

    def c63(s):
        return (len(dienste(s, "input_datetime.set_datetime")) == 1 and len(logs(s, "beendet Laden & Halten vorzeitig (Stufe Aus)",
                                                                                 "ends charge & hold early (stage Off)")) == 1
                and len(logs(s, "beendet · Ziel wieder 80 %", "ended · target back to 80 %")) == 1 and s.st[MERKER] == ""
                and s.st[ZIEL] == "80.0"), f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("63 Stufe Aus während des Haltens: über „Halten bis“ beenden, Ziel zurück, Merker leer", 16, c63,
        merker=an_merker(T0S - STD, T0S + 5 * STD), halten="on", vorher="7.0", ziel="10.0", bis=T0S + 5 * STD, stufe="Aus")

    def c64(s):
        return len(logs(s, "(Stufe Nur beobachten)", "(stage Observe)")) == 1, f"Logbuch {logs(s)}"
    add("64 Stufe „Nur beobachten“ während des Haltens: beendet", 16, c64, merker=an_merker(T0S - STD, T0S + 5 * STD), halten="on",
        vorher="7.0", ziel="10.0", bis=T0S + 5 * STD, stufe="Nur beobachten")
    add("65 „Halten bis“ von anderen geändert: Stufe Aus beendet nicht", 16, c_bleibt, merker=an_merker(T0S - STD, T0S + 5 * STD),
        halten="on", vorher="7.0", ziel="10.0", bis=T0S + 6 * STD, stufe="Aus")
    add("66 Stufe Aus, aber Ende in unter 60 s: beendet nicht vorzeitig", 6, c_bleibt, merker=an_merker(T0S - STD, T0S + 50),
        halten="on", vorher="7.0", ziel="10.0", bis=T0S + 50, stufe="Aus", lh=False)

    def c67(s):
        return len(logs(s, "Achtung: Laden & Halten hat am Ende nicht beendet", "Warning: charge & hold did not end in time")) == 1, \
            f"Logbuch {logs(s)}"
    add("67 Laden & Halten endet nicht (läuft die Automation?): einmal Achtung", 21, c67, merker=an_merker(T0S - 3 * STD, T0S - 500),
        halten="on", vorher="7.0", ziel="10.0", bis=T0S - 500, lh=False)
    add("68 „an“, Laden & Halten läuft, alles gut: nichts", 11, c_bleibt, merker=an_merker(T0S - STD, T0S + 5 * STD), halten="on",
        vorher="7.0", ziel="10.0", bis=T0S + 5 * STD)

    # ---- ganzer Ablauf ----
    def c69(s):
        m = merker(s)
        texte = logs(s)
        return (an(s) == 1 and m.get("s") == "fertig" and s.st[ZIEL] == "80.0" and len(texte) == 2
                and texte[0].startswith(("startet", "starts")) and texte[1].startswith(("beendet · Ziel wieder 80 %", "ended · target back to 80 %"))), \
            f"Merker {m}, Logbuch {texte}"
    add("69 ganz: Zählung reif → startet, hält 2 h, beendet, Ziel zurück", 132, c69, merker=mk(a=T0S + 300 - 6 * STD), werte='{"d":2}')

    def c70(s):
        m = merker(s)
        return (an(s) == 0 and m.get("s") == "beob" and len(logs(s)) == 1
                and len(logs(s, "tiefste Zelle seit 09.12. 08:30 unter", "lowest cell since 09 Dec 08:30 below")) == 1), f"Logbuch {logs(s)}"
    add("70 Beobachten: Text mit Beginn der Zählung (Ortszeit)", 6, c70, merker=zaehlt(7), stufe="Nur beobachten")

    def c71(s):
        return len(logs(s, "Ladestand 4 %", "state of charge 4 %")) == 1, f"Logbuch {logs(s)}"
    add("71 Ladestand 4,5 im Text: 4 (kaufmännisch)", 6, c71, merker=zaehlt(7), stufe="Nur beobachten", soc="4.5")

    def c72(s):
        return len(logs(s, "setzt aus: Laden & Halten läuft schon", "skips: charge & hold is already running")) == 1 and \
            len(logs(s, "setzt aus: Akku-Modus", "skips: battery mode")) == 1, f"Logbuch {logs(s)}"
    add("72 Grund wechselt (Modus → Laden & Halten): neuer Eintrag", 16, c72, merker=zaehlt(7), modus="Entladen",
        ereignisse=[(400, MODUS, "Automatik", None), (401, HALTEN, "on", None)], bis=T0S + 5 * STD)

    # ---- aus der Fehlerprobe ----
    add("73 h 0,5 → 1 h (untere Grenze): nach 45 min nichts", 11, c_bleibt, merker=zaehlt(0.75), werte='{"h":0.5}')

    def c74(s):
        return s.st[ZIEL] == "10.0" and len(logs(s)) == 1 and not logs(s, "Ziel wieder", "target back"), f"Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("74 Merker „an“ ohne z: Ziel bleibt", 6, c74, merker=mk(s="an", t=T0S - 2 * STD, e=T0S + 200, g=10), halten="on", vorher="7.0",
        ziel="10.0", bis=T0S + 200)
    add("75 Merker „an“ ohne g: Ziel bleibt", 6, c74, merker=mk(s="an", t=T0S - 2 * STD, e=T0S + 200, z=80.0), halten="on", vorher="7.0",
        ziel="10.0", bis=T0S + 200)

    def c76(s):
        return s.st[ZIEL] == "55.5" and len(logs(s, "Ziel wieder 55 %", "target back to 55 %")) == 1, f"Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    add("76 gemerktes Ziel 55,5: genau so zurück (Text 55)", 6, c76, merker=an_merker(T0S - 2 * STD, T0S + 200, z=55.5), halten="on",
        vorher="7.0", ziel="10.0", bis=T0S + 200)
    add("77 Zelle genau 3,00 V: nicht tief – nichts", 11, c_bleibt, merker=zaehlt(7), zmin="3.0")
    add("78 Merker mit negativem a: nichts", 11, c_bleibt, merker=mk(a=-5))

    def c79(s):
        return len(logs(s, "setzt aus: Laden & Halten läuft schon", "skips: charge & hold is already running")) == 1, f"Logbuch {logs(s)}"
    add("79 Laden & Halten läuft und Akku-Modus „Entladen“: Grund ist Laden & Halten", 6, c79, merker=zaehlt(7), modus="Entladen",
        halten="on", vorher="7.0", bis=T0S + 5 * STD)
    add("80 Kalibrierhilfe und Vollladen fällig: Grund ist die Kalibrierhilfe", 6, c10, merker=zaehlt(7), kalib="on", v_stufe="Aktiv")
    add("81 Prüfzeit genau am Ende des Haltens (17:35 bei 2 h ab 15:35): startet", 6, c_start, merker=zaehlt(7), v_stufe="Aktiv",
        v_zuletzt=T0S - 14 * TAG, v_werte='{"u":"17:35"}', werte='{"d":2}')
    add("82 Prüfzeit heute schon vorbei (01:00), Halten 2 h: startet", 6, c_start, merker=zaehlt(7), v_stufe="Aktiv", werte='{"d":2}')
    add("83 Stufe Aus 30 s vor dem Ende: beendet nicht vorzeitig", 6, c_bleibt, merker=an_merker(T0S - STD, T0S + 330), halten="on",
        vorher="7.0", ziel="10.0", bis=T0S + 330, stufe="Aus", lh=False)

    def c84(s):
        return c67(s)[0] and [d[0] for d in s.spur if d[1] == "logbuch"] == [600], f"Spur {s.spur}"
    add("84 Laden & Halten endet nicht: Achtung erst 10 min nach dem Ende", 11, c84, merker=an_merker(T0S - 3 * STD, T0S - 100),
        halten="on", vorher="7.0", ziel="10.0", bis=T0S - 100, lh=False)
    add("85 „Halten bis“ inzwischen später: kein Achtung", 6, c_bleibt, merker=an_merker(T0S - 3 * STD, T0S - 500), halten="on",
        vorher="7.0", ziel="10.0", bis=T0S + 3 * STD, lh=False)

    # ---- Ende des Haltens, während aus dem Netz geladen (1.61.3) oder entladen wird (1.61.5) ----
    def c_ende(sek, ziel="80.0", merker_soll=None):
        """Genau ein „beendet“, bei ``sek``; davor schreibt niemand."""
        def c(s):
            n = [(x[0], x[2]) for x in s.spur if x[1] == "dienst" and x[2] != B.SICHERN]
            sicher = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN]
            soll = ([(sek, "input_number.set_value")] if ziel else [])
            return (len(logs(s)) == 1 and len(logs(s, "beendet", "ended")) == 1 and s.spur[0][0] >= sek and s.spur[-1][0] < sek + 10
                    and [x[1] for x in n] == [x[1] for x in soll] + ["input_text.set_value"] and len(sicher) == 1
                    and s.st[ZIEL] == (ziel or "50.0") and merker(s) == (merker_soll or {"s": "fertig", "t": T0S - 2 * STD})), \
                f"Ziel {s.st[ZIEL]}, Merker {merker(s)}, Spur {s.spur}"
        return c
    AN = dict(merker=an_merker(T0S - 2 * STD, T0S + 200), halten="on", vorher="7.0", ziel="10.0", bis=T0S + 200)
    voll = lambda ende: [(202, ZIEL, "100.0", (None, "vl")), (203, MODUS, "Laden aus Netz", (None, "vl")),  # noqa: E731
                         (ende, MODUS, "Automatik", (None, "vl")), (ende + 1, ZIEL, "10.0", (None, "vl"))]
    add("86 Vollladen beginnt am Ende des Haltens: danach Ziel wieder 80", 26, c_ende(1500), **AN, ereignisse=voll(1400))
    add("87 ebenso, Stufe währenddessen auf Aus", 26, c_ende(1500), **AN, ereignisse=voll(1400) + [(700, STUFE, "Aus", B.U)])
    add("88 Vollladen endet genau 30 s vor dem Takt: beendet", 26, c_ende(1500), **AN, ereignisse=voll(1470))
    add("89 Vollladen endet 29 s vor dem Takt: erst beim nächsten", 31, c_ende(1800), **AN, ereignisse=voll(1471))
    add("90 Vollladen läuft noch: nichts", 31, lambda s: (not s.spur and s.st[ZIEL] == "100.0", f"Ziel {s.st[ZIEL]}, Spur {s.spur}"),
        **AN, ereignisse=voll(1400)[:2])
    add("91 gleich danach von Hand „Laden aus Netz“: lädt bis zum Ziel des Haltens, erst dann zurück", 16, c_ende(900), **AN,
        ereignisse=[(220, MODUS, "Laden aus Netz", B.U), (800, MODUS, "Automatik", None)])
    add("92 Ziel beim Laden von Hand geändert: bleibt", 16, c_ende(900, None), **AN,
        ereignisse=[(220, MODUS, "Laden aus Netz", B.U), (500, ZIEL, "50.0", B.U), (800, MODUS, "Automatik", None)])
    # „Entladen“ von Hand: warten, solange das alte Ziel zurückkäme (1.61.5)
    add("93 gleich danach von Hand „Entladen“: Ziel erst danach zurück", 16, c_ende(900), **AN,
        ereignisse=[(220, MODUS, "Entladen", B.U), (800, MODUS, "Automatik", None)])
    add("94 eigenes Ziel, „Entladen“ erst seit 20 s: beim nächsten Takt", 11, c_ende(600, None), **AN,
        ereignisse=[(215, ZIEL, "50.0", B.U), (280, MODUS, "Entladen", B.U)])
    add("95 Akku-Modus nicht lesbar: wartet nicht", 6, c_ende(300), **AN, ereignisse=[(220, MODUS, "unavailable", None)])
    add("96 Akku-Modus fehlt: wartet nicht", 6, c_ende(300), **AN, ohne=[MODUS])
    add("97 „Entladen“ läuft noch: nichts", 31, lambda s: (not s.spur and s.st[ZIEL] == "10.0", f"Ziel {s.st[ZIEL]}, Spur {s.spur}"),
        **AN, ereignisse=[(220, MODUS, "Entladen", B.U)])
    add("98 Ziel beim „Entladen“ von Hand geändert: beim nächsten Takt aufgeräumt, es bleibt", 11, c_ende(600, None), **AN,
        ereignisse=[(220, MODUS, "Entladen", B.U), (400, ZIEL, "50.0", B.U)])
    add("99 „Entladen“, kein altes Ziel gemerkt: räumt gleich auf", 6, lambda s: (
        [x[2] for x in s.spur if x[1] == "dienst"] == ["input_text.set_value", B.SICHERN] and s.spur[0][0] == 300 and s.st[ZIEL] == "10.0",
        f"Ziel {s.st[ZIEL]}, Spur {s.spur}"), **{**AN, "merker": an_merker(T0S - 2 * STD, T0S + 200, z=9)}, ereignisse=[(220, MODUS, "Entladen", B.U)])
    add("100 „Entladen“, altes Ziel genau 10: wartet", 16, c_ende(900, "10.0"), **{**AN, "ziel": "15.0", "merker": an_merker(T0S - 2 * STD, T0S + 200, z=10, g=15)},
        ereignisse=[(220, MODUS, "Entladen", B.U), (800, MODUS, "Automatik", None)])

    # 1.x 1.70.1: „fällig“ wie der Wächter – ab dem Start seiner letzten Ladung, 30 min Spielraum
    PZ = int(datetime(2026, 12, 10, 1, 0, tzinfo=timezone.utc).timestamp())  # Prüfzeit morgen 01:00

    def vm(t):
        return json.dumps({"t": t}, separators=(",", ":"))
    add("101 alle 1 Tag, der Wächter lud zuletzt (voll 3 h nach dem Start): setzt aus", 11, c11, merker=zaehlt(7), v_stufe="Aktiv",
        v_tage="1.0", v_merker=vm(PZ - TAG), v_zuletzt=PZ - TAG + 3 * STD)
    add("102 dasselbe ohne Merker: startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv", v_tage="1.0",
        v_zuletzt=PZ - TAG + 3 * STD)
    add("103 alle 1 Tag, PV voll vor 12,5 h, letzter Versuch vor 3 Tagen: startet", 11, c_start, merker=zaehlt(7),
        v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - 3 * TAG), v_zuletzt=PZ - 45000)
    add("104 alle 7 Tage, Ladeende 3 h nach der Prüfzeit: setzt aus", 11, c11, merker=zaehlt(7), v_stufe="Aktiv", v_tage="7.0",
        v_merker=vm(PZ - 7 * TAG), v_zuletzt=PZ - 7 * TAG + 3 * STD)
    add("105 alle 1 Tag, zuletzt voll vor 23 h 40 min (30 min Spielraum): setzt aus", 11, c11, merker=zaehlt(7),
        v_stufe="Aktiv", v_tage="1.0", v_zuletzt=PZ - TAG + 1200)
    add("106 alle 1 Tag, letzter Versuch vor 20 h schlug fehl: Sperre „Neuer Versuch“ (3 Tage), startet", 11, c_start,
        merker=zaehlt(7), v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - 20 * STD), v_zuletzt=PZ - 26 * STD)

    # 1.x 1.79.5 (B-283): Ein beschädigter Merker des Wächters zählt wie keiner (vorher kein Lauf)
    GESTERN = dict(merker=zaehlt(7), v_stufe="Aktiv", v_tage="1.0", v_zuletzt=PZ - TAG + 3 * STD)
    add("107 Merker des Wächters kein JSON (beginnt mit „{“): zählt wie keiner, startet", 11, c_start, v_merker="{kaputt", **GESTERN)
    add("107a Merker des Wächters abgeschnitten: zählt wie keiner, startet", 11, c_start, v_merker=f'{{"t": {PZ - TAG}, "z"', **GESTERN)
    add("107b Merker des Wächters mit einer Liste darin: zählt wie keiner, startet", 11, c_start,
        v_merker=f'{{"t": {PZ - TAG}, "x": [1]}}', **GESTERN)
    add("107c Merker des Wächters mit allen Werten: zählt, setzt aus", 11, c11,
        v_merker=f'{{"z": 80.0, "p": 2000.0, "d": 2.0, "t": {PZ - TAG}, "ps": 1500.0, "ds": 10.0, "r": {PZ - TAG}, "q": 1}}', **GESTERN)
    add("108 alle 1 Tag, voll 30 s vor dem Start des Wächters: zählt ab dem Start (10 s zu kurz), startet", 11, c_start,
        merker=zaehlt(7), v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - TAG + 1810), v_zuletzt=PZ - TAG + 1780)
    add("109 alle 1 Tag, voll 12 h 59 min nach dem Start des Wächters: zählt ab dem Start, setzt aus", 11, c11, merker=zaehlt(7),
        v_stufe="Aktiv", v_tage="1.0", v_merker=vm(PZ - TAG), v_zuletzt=PZ - TAG + 46740)
    add("110 alle 1 Tag, zuletzt voll vor 23 h 20 min: startet", 11, c_start, merker=zaehlt(7), v_stufe="Aktiv", v_tage="1.0",
        v_zuletzt=PZ - TAG + 2400)
    add("111 alle 14 Tage, zuletzt voll genau 13 Tage 23 h 30 min vor der Prüfzeit: setzt aus", 11, c11, merker=zaehlt(7),
        v_stufe="Aktiv", v_zuletzt=PZ - 14 * TAG + 1800)

    # 1.x 1.71.1 (B-156): Sperre „Neuer Versuch“ nach einem Fehlversuch – wie der Wächter, gerechnet zu jeder Prüfzeit
    def fehl(vor, n=None, tage="1.0", **kw):  # Fehlversuch „vor“ s vor der Prüfzeit morgen 01:00, voll 26 h davor (nie 00:00:00)
        x = dict(merker=zaehlt(7), v_stufe="Aktiv", v_tage=tage, v_merker=vm(PZ - vor), v_zuletzt=PZ - vor - TAG - 2 * STD)
        if n is not None:
            x["v_werte"] = json.dumps({"n": n}, separators=(",", ":"))
        return {**x, **kw}
    add("112 alle 1 Tag, Fehlversuch genau 3 Tage vor der Prüfzeit: setzt aus", 11, c11, **fehl(3 * TAG))
    add("113 Sperre endet 1 s nach der Prüfzeit: startet", 11, c_start, **fehl(3 * TAG - 1))
    add("114 Sperre endet 1 h vor der Prüfzeit, aber erst nach dem Start: setzt aus", 11, c11, **fehl(3 * TAG + STD))
    add("115 Halten 72 h, Sperre endet vor der zweiten Prüfzeit: setzt aus", 11, c11, **fehl(TAG + 60, werte='{"d":72}'))
    add("116 dasselbe mit Halten 24 h (nur eine Prüfzeit): startet", 11, c_start, **fehl(TAG + 60, werte='{"d":24}'))
    add("117 Halten 72 h, Sperre endet 1 s nach der dritten Prüfzeit: startet", 11, c_start,
        **fehl(TAG - 1, werte='{"d":72}'))
    add("118 „Neuer Versuch“ 5 Tage aus den Feineinstellungen, Fehlversuch vor 4 Tagen: startet", 11, c_start, **fehl(4 * TAG, 5))
    add("119 „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 11, c11, **fehl(25 * STD, 1))
    add("120 „Neuer Versuch“ Unsinn („x“) gilt als 3 Tage, Fehlversuch vor 2 Tagen: startet", 11, c_start, **fehl(2 * TAG, "x"))
    add("121 „Neuer Versuch“ 20 gilt als 14, Fehlversuch vor 15 Tagen: setzt aus", 11, c11, **fehl(15 * TAG, 20, "14.0"))
    # 1.x 70ed7af: ohne Feinwert n gilt die Eingabe „Neuer Versuch“ (in 2.0 die Einstellung des Wächters)
    add("122 Eingabe „Neuer Versuch“ 1 Tag, Fehlversuch vor 25 h: setzt aus", 11, c11, **fehl(25 * STD, eingaben={"full_retry_days": 1}))
    add("123 Eingabe „Neuer Versuch“ 5 Tage, Fehlversuch vor 4 Tagen: startet", 11, c_start,
        **fehl(4 * TAG, eingaben={"full_retry_days": 5}))
    add("124 Feinwert n = 3 geht vor der Eingabe 1, Fehlversuch vor 2 Tagen: startet", 11, c_start,
        **fehl(2 * TAG, 3, eingaben={"full_retry_days": 1}))

    # 1.x 1.75.0 (B-208): Der englische Text nennt Akku-Modus und Stufe englisch, wie die Karte
    def c_modus(de, en):
        def c(s):
            m = merker(s)
            return (an(s) == 0 and m["s"] == "aus" and m["w"] == "modus" and logs(s) and len(logs(s)) == 1
                    and len(logs(s, f"setzt aus: Akku-Modus ist „{de}“ · ", f"skips: battery mode is “{en}” · ")) == 1), \
                f"Merker {m}, Logbuch {logs(s)}"
        return c
    add("125 Akku-Modus „Laden aus Netz“: setzt aus, englisch “Charge from grid”", 11, c_modus("Laden aus Netz", "Charge from grid"),
        merker=zaehlt(7), modus="Laden aus Netz")
    add("126 Akku-Modus mit fremdem Namen: steht in beiden Sprachen, wie er ist", 11, c_modus("Pause", "Pause"), merker=zaehlt(7),
        modus="Pause")

    # ---- 1.x 1.79.0 (B-236): Laden & Halten hat seine Entladesperre noch nicht gelöst (Merker an) ----
    def startet_um(sek):
        """Startet genau einmal, bei ``sek``; davor schreibt niemand."""
        def c(s):
            return (an(s) == 1 and s.spur[0][0] == sek and len(logs(s)) == 1), f"Spur {s.spur[:1]}, Logbuch {logs(s)}"
        return c
    add("127 Entladesperre hängt: wartet, die Zählung bleibt", 21, c_bleibt, merker=zaehlt(7), sperre="on")
    add("128 Entladesperre löst sich nach 6 min: startet beim nächsten Takt", 16, startet_um(600), merker=zaehlt(7), sperre="on",
        ereignisse=[(360, SPERRE, "off", None)])
    add("129 Merker aus: startet", 6, startet_um(300), merker=zaehlt(7), sperre="off")
    add("130 Merker nicht lesbar: startet", 6, startet_um(300), merker=zaehlt(7), sperre="unavailable")
    add("131 Merker „unknown“: startet", 6, startet_um(300), merker=zaehlt(7), sperre="unknown")
    add("132 Eingabe leer, der Helfer steht auf an: startet", 6, startet_um(300), merker=zaehlt(7), sperre="on",
        eingaben={"block_marker_entity": ""})
    add("133 anderer Merker als Eingabe: der zählt", 11, c_bleibt, merker=zaehlt(7), sperre="off",
        eingaben={"block_marker_entity": "input_boolean.eigener"}, ereignisse=[(30, "input_boolean.eigener", "on", None)])
    add("134 Laden & Halten läuft und hält über die Entladesperre: setzt aus wie sonst", 11, c6, merker=zaehlt(7), halten="on",
        vorher="0.0", bis=T0S + 5 * STD, sperre="on")
    add("135 Entladesperre gelöst, Reserve noch nicht zurück: wartet weiter", 21, startet_um(900), merker=zaehlt(7), vorher="7.0",
        sperre="on", ereignisse=[(360, SPERRE, "off", None), (660, VORHER, "0.0", None)])
    add("136 Reserve zurück, Entladesperre noch nicht gelöst: wartet weiter", 21, startet_um(900), merker=zaehlt(7), vorher="7.0",
        sperre="on", ereignisse=[(360, VORHER, "0.0", None), (660, SPERRE, "off", None)])

    def c137(s):
        return (c3(s)[0] and s.spur[0][0] == 600), f"Spur {s.spur[:1]}, Logbuch {logs(s)}"
    add("137 Nur beobachten: wartet ebenso, dann „würde laden“", 16, c137, merker=zaehlt(7), stufe="Nur beobachten", sperre="on",
        ereignisse=[(360, SPERRE, "off", None)])

    def c138(s):
        return (c5(s)[0] and s.spur[0][0] == 600), f"Spur {s.spur[:1]}, Logbuch {logs(s)}"
    add("138 Akku-Modus „Entladen“ und Entladesperre hängt: setzt erst danach aus", 16, c138, merker=zaehlt(7), modus="Entladen",
        sperre="on", ereignisse=[(360, SPERRE, "off", None)])
    add("139 ausgesetzt (Modus), dann Automatik, Entladesperre hängt noch: startet danach", 21, startet_um(900),
        merker=mk(a=T0S - 7 * STD, s="aus", w="modus"), sperre="on", ereignisse=[(660, SPERRE, "off", None)])

    # Zählen, aufräumen und beenden geht auch mit hängender Entladesperre
    add("140 Entladesperre hängt, tief: die Zählung beginnt trotzdem", 11, c1, sperre="on")
    add("141 Entladesperre hängt, Ladestand wieder höher: Zählung vorbei", 6, c_leer, merker=zaehlt(7), soc="6.5", sperre="on")
    add("142 Entladesperre hängt, Stufe Aus: Merker leer", 6, c_leer, merker=zaehlt(7), stufe="Aus", sperre="on")
    add("143 Halten bis erreicht, Entladesperre löst sich nicht: Ziel wieder 80 %", 6, c59, **{**AN, "vorher": "0.0"}, sperre="on")
    add("144 Stufe Aus, während über die Entladesperre gehalten wird: beendet vorzeitig, räumt auf", 16, c63,
        merker=an_merker(T0S - STD, T0S + 5 * STD), halten="on", ziel="10.0", bis=T0S + 5 * STD, stufe="Aus", sperre="on")

    add("145 Home Assistant beim Takt aus, Entladesperre hängt noch: startet erst, wenn sie gelöst ist", 21, startet_um(1200),
        merker=zaehlt(7), sperre="on", ha_aus=[(250, 700)], ereignisse=[(950, SPERRE, "off", None)])
    add("146 Merker geht genau zum Takt aus: startet in diesem Takt", 11, startet_um(600), merker=zaehlt(7), sperre="on",
        ereignisse=[(600, SPERRE, "off", None)])
    add("147 Merker geht genau zum Takt an: wartet", 11, c_bleibt, merker=zaehlt(7), sperre="off", ereignisse=[(300, SPERRE, "on", None)])
    return R


# ---- Golden und Prüfung (wie zeitplan_s1.py) ----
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
