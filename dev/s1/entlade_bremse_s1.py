"""S-1 für die Entlade-Bremse (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/entlade_bremse_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/entlade_bremse_s1.py pruefen [-v]

Die Welt: Der Akku entlädt mit ``last`` Watt, solange der Ladestand über der Notstromreserve liegt (sonst 0 W – die
Reserve hält; mit ``leckt`` entlädt er trotzdem weiter). Tiefste Zelle, Ladestand und Schalter setzen die Szenarien.
Der Wechselrichter übernimmt die Reserve nach 1 s; in ``modbus_verloren`` scheitert das Schreiben, in ``haengt`` geht es
still verloren. Mit ``einheit`` (kW, MW) liefert der Leistungssensor seine Werte in dieser Einheit.
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

EB = B.kern_laden("entlade_bremse_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "entlade_bremse.json"
U = B.U

ZMIN, POWER, SOC, ZNR, ZJM = "sensor.zelle_min", "sensor.byd_power", "sensor.byd_soc", "sensor.zelle_min_nr", "sensor.zellen_je_modul"
LEER, BACKUP, NETZ = "sensor.soc_sprung_unten", "binary_sensor.notstrom", "sensor.netzstatus"
STUFE, EINGRIFF = "input_select.akku_entlade_bremse", "input_boolean.akku_entlade_bremse_eingriff"
MERKER, WERTE = "input_text.akku_entlade_bremse_merker", "input_text.akku_entlade_bremse_werte"
MODUS, HALTEN, KALIB = "input_select.akku_modus", "input_boolean.akku_laden_halten", "input_boolean.akku_kalibrierhilfe_eingriff"
RES = "number.notstromreserve"
LH = (None, "lh")


def tage_her(n):
    return (B.T0 - timedelta(days=n)).isoformat()


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.last = float(k.get("last", 800))
        for e, v in {ZMIN: k.get("zelle", 3.05), SOC: k.get("soc", 12), ZNR: k.get("nr", 40), ZJM: k.get("zellen", 32),
                     STUFE: k.get("stufe", "Aktiv"), EINGRIFF: k.get("eingriff", "off"), MERKER: k.get("merker", ""),
                     WERTE: k.get("werte", ""), MODUS: k.get("modus", "Automatik"), HALTEN: k.get("halten", "off"),
                     KALIB: k.get("kalib", "off"), RES: str(k.get("reserve", "5.0")), BACKUP: "off", NETZ: "on_grid",
                     LEER: "0", POWER: "0"}.items():
            self.set(e, v, None, init=True)
        self.attrs[LEER] = {"zeit": k.get("leer", tage_her(3))}
        if "einheit" in k:
            self.attrs[POWER] = {"unit_of_measurement": k["einheit"]}
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.haengt = [(B.zeit(a), B.zeit(b)) for a, b in k.get("haengt", ())]
        self._leistung()

    def eingaben_vorgabe(self):
        return {"cell_min_entity": ZMIN, "power_entity": POWER, "soc_entity": SOC, "cell_min_no_entity": ZNR,
                "cells_per_module_entity": ZJM, "last_empty_entity": LEER, "backup_entities": [BACKUP],
                "grid_status_entities": [NETZ], "stage_entity": STUFE, "active_entity": EINGRIFF, "memo_entity": MERKER,
                "values_entity": WERTE, "mode_entity": MODUS, "hold_entity": HALTEN, "cal_active_entity": KALIB,
                "reserve_entity": RES}

    def _leistung(self):
        p = self.last
        soc, res = B._flt(self.st[SOC], None), B._flt(self.st[RES], None)
        if p > 0 and not self.kw.get("leckt") and soc is not None and res is not None and soc <= res:
            p = 0.0  # die Reserve hält
        neu = str(float(p) / {"kW": 1000, "MW": 1000000}.get(self.kw.get("einheit"), 1))
        if self.st.get(POWER) != neu and self.aus is not None:
            self.set(POWER, neu, None)
        else:
            self.st[POWER] = neu

    def physik(self):
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent="eb")
        for t, w in self.kw.get("last_ab", ()):
            if B.zeit(t) == self.now:
                self.last = float(w)
        self._leistung()

    def _dienst(self, a, ent, data):
        if a == "number.set_value":
            assert ent == RES, f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if any(x <= self.now < y for x, y in self.haengt):
                return
            self.pending.append((self.now + timedelta(seconds=1), ent, str(float(data["value"]))))
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="eb")
        elif a == "input_text.set_value":
            assert isinstance(data["value"], str), data
            self.set(ent, data["value"], None, parent="eb")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = EB.EntladeBremseRollen(zelle_min=ZMIN, leistung=POWER, soc=SOC, stufe=STUFE, eingriff=EINGRIFF, merker=MERKER, modus=MODUS,
                               halten=HALTEN, kalib=KALIB, reserve=RES, zelle_nr=ZNR, zellen_je_modul=ZJM, leer=LEER, werte=WERTE,
                               backup=tuple(e.get("backup_entities", [BACKUP])), netzstatus=tuple(e.get("grid_status_entities", [NETZ])))
    return EB.EntladeBremse(r, EB.EntladeBremseEinstellungen(schwelle=e.get("stop_voltage", 3.0), max_soc=e.get("max_soc", 25),
                                                             ausnahme_tage=e.get("exception_days", 14), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if any(t in m for t in teile)]


def reserven(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]


def merker(s):
    return s.st[MERKER]


TIEF = [(20, ZMIN, "2.98", None)]  # tiefste Zelle fällt; „tief“ nach 60 s (t = 80), gebremst ab t = 81


def szenarien():
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def c1(s):
        return (reserven(s) == [12, 5] and s.st[RES] == "5.0" and s.st[EINGRIFF] == "off" and merker(s) == ""
                and bool(logs(s, "bremst: Notstromreserve 5 → 12 %", "brakes: backup reserve 5 → 12 %"))
                and bool(logs(s, "gelöst (Ladestand 15 % – wieder über der Reserve) · Notstromreserve wieder 5 %",
                              "released (state of charge 15 % – above the reserve again) · backup reserve back to 5 %"))), \
            f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("1 bremsen, Ladestand steigt, lösen", 12, c1,
        ereignisse=TIEF + [(300, SOC, "15", None), (300, ZMIN, "3.10", None)], last_ab=[(300, -500)])

    def c2(s):
        return (not reserven(s) and bool(logs(s, "würde bremsen (nur beobachtet): Notstromreserve 5 → 12 %",
                                              "would brake (observed only): backup reserve 5 → 12 %"))), f"Logbuch {s.logbuch}"
    add("2 Nur beobachten (der Takt meldet nichts)", 11, c2, stufe="Nur beobachten", ereignisse=TIEF)

    def c3(s):
        return (not reserven(s) and bool(logs(s, "vor 20 Tagen", "20 days ago"))), f"Logbuch {s.logbuch}"
    add("3 Ausnahme: Leer-Kalibrierung vor 20 Tagen (der Takt meldet nichts)", 11, c3, leer=tage_her(20), ereignisse=TIEF)

    def c4(s):
        return reserven(s)[:1] == [12], f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("4 Feinwerte: Schwelle 3.05 V, Ausnahme nie", 4, c4, leer=tage_her(20), werte='{"u": 3.05, "l": 0}',
        ereignisse=[(20, ZMIN, "3.03", None)])

    def c5(s):
        return (not reserven(s) and bool(logs(s, "nichts zu tun: Notstromreserve steht schon auf 15 %",
                                              "nothing to do: backup reserve is already at 15 %"))), f"Logbuch {s.logbuch}"
    add("5 Reserve steht schon höher (der Takt meldet nichts)", 11, c5, reserve="15.0", soc=14.2, leckt=True, ereignisse=TIEF)

    def c6(s):
        return (reserven(s) == [12, 5] and merker(s) == "" and bool(logs(s, "Reserve bleibt bei Laden & Halten", "reserve stays with charge & hold"))
                and bool(logs(s, "aufgeräumt · Notstromreserve wieder 5 %", "cleaned up · backup reserve back to 5 %"))), \
            f"Reserven {reserven(s)}, Merker {merker(s)!r}, Logbuch {s.logbuch}"
    add("6 Laden & Halten übernimmt, danach aufräumen", 10, c6,
        ereignisse=TIEF + [(200, HALTEN, "on", U), (450, ZMIN, "3.10", None), (500, HALTEN, "off", U)])

    def c7(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Stromausfall erkannt", "power outage detected"))), f"Logbuch {s.logbuch}"
    add("7 Stromausfall (Notstrom-Sensor)", 6, c7, ereignisse=TIEF + [(200, BACKUP, "on", None)])

    def c8(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Stromausfall erkannt", "power outage detected"))), f"Logbuch {s.logbuch}"
    add("8 Stromausfall (Netzstatus off_grid)", 6, c8, ereignisse=TIEF + [(200, NETZ, "off_grid", None)])

    def c9(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Akku-Modus „Laden aus Netz“", "battery mode “Charge from grid”"))), f"Logbuch {s.logbuch}"
    add("9 anderer Akku-Modus", 6, c9, ereignisse=TIEF + [(200, MODUS, "Laden aus Netz", U)])

    def c10(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Stufe „Aus“", "stage “Off”"))), f"Logbuch {s.logbuch}"
    add("10 Stufe auf Aus", 6, c10, ereignisse=TIEF + [(200, STUFE, "Aus", U)])

    def c11(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Stufe „Nur beobachten“", "stage “Observe”"))), f"Logbuch {s.logbuch}"
    add("11 Stufe auf Nur beobachten während des Eingriffs", 6, c11, ereignisse=TIEF + [(200, STUFE, "Nur beobachten", U)])

    def c12(s):
        return bool(logs(s, "Achtung: Der Akku entlädt trotz", "Warning: the battery keeps discharging")), f"Logbuch {s.logbuch}"
    add("12 Reserve hält nicht: Warnung im Logbuch", 8, c12, leckt=True, ereignisse=TIEF)

    def c13(s):
        return (bool(s.fehlversuche) and bool(logs(s, "ließ sich nicht auf 12 % setzen (steht auf 5.0)", "could not be set to 12 % (it is 5.0)"))
                and s.st[EINGRIFF] == "on" and s.st[RES] == "12.0"), f"Logbuch {s.logbuch}"
    add("13 Modbus weg beim Anheben, der Takt holt nach", 12, c13, modbus_verloren=[(70, 200)], ereignisse=TIEF)

    def c14(s):
        return (not s.fehlversuche and bool(logs(s, "ließ sich nicht auf 12 % setzen", "could not be set to 12 %"))
                and merker(s) == ""), f"Logbuch {s.logbuch}"
    add("14 Schreiben geht still verloren", 4, c14, haengt=[(70, 200)], ereignisse=TIEF)

    def c15(s):
        g = [m for m in logs(s, "gelöst", "released")]
        return (reserven(s) == [12] and merker(s) == "" and len(g) == 1 and "wieder 5 %" not in g[0] and "back to 5 %" not in g[0]), \
            f"Reserven {reserven(s)}, Merker {merker(s)!r}, Logbuch {s.logbuch}"
    add("15 Reserve von außen geändert: nicht zurückstellen, Merker später leeren", 12, c15,
        ereignisse=TIEF + [(200, RES, "8.0", U), (300, SOC, "15", None), (300, ZMIN, "3.10", None), (450, RES, "5.0", U)],
        last_ab=[(300, -500)])

    def c16(s):
        return merker(s) == "" and not reserven(s), f"Merker {merker(s)!r}"
    alt = '{"v": 5, "g": 12, "t": %d}' % int((B.T0 - timedelta(days=4)).timestamp())
    add("16 Merker älter als 3 Tage: der Takt leert ihn", 11, c16, merker=alt, reserve="7.0", soc=40)

    def c17(s):
        return (reserven(s) == [5] and merker(s) == "" and bool(logs(s, "aufgeräumt", "cleaned up"))), f"Logbuch {s.logbuch}"
    frisch = '{"v": 5, "g": 12, "t": %d}' % int((B.T0 - timedelta(hours=1)).timestamp())
    add("17 Neustart mit liegengebliebener Reserve: aufräumen", 3, c17, merker=frisch, reserve="12.0", soc=40, neustart=[5])

    def c18(s):
        b = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]
        return (b and b[0] >= 600), f"Schreiben bei {b}"
    add("18 Kalibrierhilfe greift: erst der Takt bremst", 12, c18, kalib="on", ereignisse=TIEF + [(200, KALIB, "off", (None, "kalib"))])

    def c19(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("19 Ladestand über der Feinwert-Grenze (10 %)", 4, c19, werte='{"s": 10}', ereignisse=TIEF)

    def c20(s):
        return not reserven(s), f"Spur {s.spur[:3]}"
    add("20 Zellwert ungültig, dann unplausibel tief", 4, c20, ereignisse=[(20, ZMIN, "unavailable", None), (60, ZMIN, "2.4", None)])

    def c21(s):
        return not reserven(s), f"Spur {s.spur[:3]}"
    add("21 Akku lädt: keine Bremse", 4, c21, last=-500, ereignisse=TIEF)

    def c22(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("22 Merker kein JSON: die Automation läuft nicht", 4, c22, merker="{kaputt", ereignisse=TIEF)

    def c23(s):
        b = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]
        return (b == [200]), f"Schreiben bei {b}"
    add("23 zurück auf Automatik: bremst sofort", 6, c23, modus="Laden aus Netz", ereignisse=TIEF + [(200, MODUS, "Automatik", LH)])

    def c24(s):
        return (bool(logs(s, "Zelle M4.2 ", "cell M4.2 ")) and bool(logs(s, "Zelle ? ", "cell ? "))), f"Logbuch {s.logbuch}"
    add("24 Zellnummer: 50 bei 16 je Modul, dann unbekannt", 9, c24, nr=50, zellen=16,
        ereignisse=TIEF + [(250, ZNR, "unknown", None), (300, SOC, "15", None)], last_ab=[(300, -500)])

    def c25(s):
        return (reserven(s) == [12, 5] and s.st[EINGRIFF] == "off"), f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("25 HA aus während des Eingriffs, Ladestand gestiegen: beim Start lösen", 8, c25,
        ereignisse=TIEF + [(200, SOC, "15", None)], last_ab=[(200, -500)], ha_aus=[(150, 400)])

    def c26(s):
        return not reserven(s), f"Spur {s.spur[:3]}"
    add("26 Notstromreserve nicht verfügbar", 4, c26, reserve="unavailable", ereignisse=TIEF)

    def c27(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("27 Datum der Leer-Kalibrierung kaputt: die Automation läuft nicht", 4, c27, leer="kaputt-datum-x", ereignisse=TIEF)

    def c28(s):
        return reserven(s)[:1] == [12], f"Reserven {reserven(s)}"
    add("28 Datum zu kurz: keine Ausnahme", 4, c28, leer="2026-11", ereignisse=TIEF)

    def c29(s):
        return reserven(s)[:1] == [5] and s.st[RES] == "5.0", f"Reserven {reserven(s)}"
    add("29 Ladestand 3 %: mindestens 5 %", 4, c29, soc=3, reserve="2.0", ereignisse=TIEF)

    def c30(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "gelöst (Ladestand 31 %", "released (state of charge 31 %"))), f"Logbuch {s.logbuch}"
    add("30 Ladestand springt über die Grenze + 5: der Takt löst", 12, c30,
        ereignisse=TIEF + [(200, SOC, "31", None), (200, ZMIN, "3.10", None)], last_ab=[(200, 0)])

    def c31(s):
        return [x[2] for x in s.spur if x[1] == "verworfen"] == [], f"Spur {s.spur}"
    add("31 Stufe wechselt während des Wartens: Lauf kommt in die Schlange", 4, c31, haengt=[(70, 200)],
        ereignisse=TIEF + [(100, STUFE, "Nur beobachten", U)])

    def c32(s):
        b = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value" and x[4]["value"] == 5]
        return (reserven(s) == [12, 5] and b and b[0] < 600), f"Reserven {reserven(s)} bei {b}"
    add("32 erholt erst bei Reserve + 3 Punkten", 12, c32,
        ereignisse=TIEF + [(300, SOC, "14", None), (300, ZMIN, "3.10", None), (450, SOC, "15", None)], last_ab=[(300, -500)])

    def c33(s):
        return len(logs(s, "Achtung", "Warning")) == 1, f"Logbuch {s.logbuch}"
    add("33 Leck erst über 200 W", 13, c33, leckt=True, last=150, ereignisse=TIEF, last_ab=[(400, 250)])

    def c34(s):
        return (reserven(s) == [] and s.st[EINGRIFF] == "off" and merker(s) == ""
                and bool(logs(s, "gelöst (Ladestand 31 % – wieder über der Reserve) · tiefste Zelle M2.8 3.050 V",
                              "released (state of charge 31 % – above the reserve again) · lowest cell M2.8 3.050 V"))), \
            f"Logbuch {s.logbuch}"
    add("34 Eingriff ohne Merker, Ladestand 31 %: lösen", 1, c34, eingriff="on", soc=31, neustart=[5])

    def c35(s):
        return (bool(s.fehlversuche) and reserven(s) == [12, 5, 5] and merker(s) == ""
                and bool(logs(s, "aufgeräumt", "cleaned up"))), f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("35 Modbus weg beim Lösen: der Takt räumt auf", 11, c35, modbus_verloren=[(400, 500)],
        ereignisse=TIEF + [(300, SOC, "15", None), (300, ZMIN, "3.10", None)], last_ab=[(300, -500)])

    def c36(s):
        return (reserven(s) == [5] and merker(s) != "" and not logs(s, "aufgeräumt", "cleaned up")), f"Logbuch {s.logbuch}"
    add("36 Aufräumen, aber die Reserve hängt", 2, c36, merker=frisch, reserve="12.0", soc=40, neustart=[5], haengt=[(0, 100)])

    def c37(s):
        return (reserven(s)[:1] == [12] and bool(logs(s, "Zelle M2.8 2.980 V · Entladen 1.2 kW · Ladestand 11 %",
                                                       "cell M2.8 2.980 V · discharging 1.2 kW · state of charge 11 %"))), \
            f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("37 Ladestand 11,3 %, 1234 W, Zellen je Modul unbekannt", 4, c37, soc=11.3, last=1234, zellen="unknown", ereignisse=TIEF)

    def c38(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("38 Entladen nur 80 W: keine Bremse", 4, c38, last=80, ereignisse=TIEF)

    def c39(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("39 Ladestand genau 25 %: keine Bremse", 4, c39, soc=25, ereignisse=TIEF)

    def c40(s):
        return (not reserven(s) and bool(logs(s, "vor 14 Tagen", "14 days ago"))), f"Logbuch {s.logbuch}"
    add("40 Leer-Kalibrierung genau vor 14 Tagen: Ausnahme", 4, c40, leer=tage_her(14), ereignisse=TIEF)

    # ---- 1.x B-196 (1.74.0): Leistungssensor in kW oder MW ----
    def c41(s):
        return (reserven(s) == [12, 5] and s.st[EINGRIFF] == "off"
                and bool(logs(s, "Entladen 0.8 kW", "discharging 0.8 kW"))), f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("41 wie 1, Leistungssensor in kW", 12, c41, einheit="kW",
        ereignisse=TIEF + [(300, SOC, "15", None), (300, ZMIN, "3.10", None)], last_ab=[(300, -500)])

    def c42(s):
        a = [x[0] for x in s.spur if x[1] == "logbuch" and ("Achtung" in x[3] or "Warning" in x[3])]
        return (a == [301] and bool(logs(s, "(0.8 kW, Reserve 12 %", "(0.8 kW, reserve 12 %"))), f"Achtung bei {a}, Logbuch {s.logbuch}"
    add("42 wie 12, Leistungssensor in kW: Warnung im Logbuch", 8, c42, einheit="kW", leckt=True, ereignisse=TIEF)

    def c43(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("43 Leistungssensor in kW, Entladen nur 0,08 kW: keine Bremse", 4, c43, einheit="kW", last=80, ereignisse=TIEF)

    def c44(s):
        return len(logs(s, "Achtung", "Warning")) == 1 and reserven(s)[:1] == [12], f"Logbuch {s.logbuch}"
    add("44 Leistungssensor in MW: Leck erst über 200 W", 13, c44, einheit="MW", leckt=True, last=150, ereignisse=TIEF,
        last_ab=[(400, 250)])

    def c45(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Akku-Modus „Entladen“", "battery mode “Discharge”"))), f"Logbuch {s.logbuch}"
    add("45 Akku-Modus Entladen", 6, c45, ereignisse=TIEF + [(200, MODUS, "Entladen", U)])

    def c46(s):
        return (reserven(s) == [12, 5] and bool(logs(s, "Akku-Modus „unavailable“", "battery mode “unavailable”"))), f"Logbuch {s.logbuch}"
    add("46 Akku-Modus nicht verfügbar: der Text nennt ihn unverändert", 6, c46, ereignisse=TIEF + [(200, MODUS, "unavailable", None)])

    # ---- Wann die Bremse die Reserve nicht anfasst (über den Takt nach 10 Minuten hinaus) ----
    def nichts(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("47 Zelle tief bei Stromausfall: greift nicht ein", 12, nichts, ereignisse=[(10, BACKUP, "on", None)] + TIEF)
    add("48 Zelle tief bei Laden & Halten: greift nicht ein", 12, nichts, halten="on", ereignisse=TIEF)
    add("49 Zelle tief, Stufe Aus: nichts", 12, nichts, stufe="Aus", ereignisse=TIEF)

    def c50(s):
        return reserven(s) == [12] and s.st[RES] == "5.0" and s.st[EINGRIFF] == "on", f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("50 jemand senkt die Reserve während des Eingriffs: die Bremse hebt sie nicht noch einmal an", 12, c50,
        ereignisse=TIEF + [(200, RES, "5.0", U)])

    def c51(s):
        return reserven(s) == [12] and s.st[RES] == "12.0" and merker(s) != "", f"Reserven {reserven(s)}, Merker {merker(s)!r}"
    add("51 Laden & Halten übernimmt und läuft weiter: der Takt räumt noch nicht auf", 12, c51, ereignisse=TIEF + [(200, HALTEN, "on", U)])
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
