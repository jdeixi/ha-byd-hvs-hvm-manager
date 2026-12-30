"""S-1 für die Entlade-Bremse (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/entlade_bremse_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/entlade_bremse_s1.py pruefen [-v]

Die Welt: Der Akku entlädt mit ``last`` Watt, solange der Ladestand über der Notstromreserve liegt (sonst 0 W – die
Reserve hält; mit ``leckt`` entlädt er trotzdem weiter). Tiefste Zelle, Ladestand und Schalter setzen die Szenarien.
Der Wechselrichter übernimmt die Reserve nach 1 s; in ``modbus_verloren`` scheitert das Schreiben, in ``haengt`` geht es
still verloren. Mit ``einheit`` (kW, MW) liefert der Leistungssensor seine Werte in dieser Einheit.
``ohne`` nennt Helfer, die es nicht gibt, ``merker_max`` die Länge des Text-Helfers. In beiden Fällen schreibt Home Assistant nichts und
meldet es nur im Protokoll (1.x B-253).
"""
from __future__ import annotations

from datetime import timedelta
import json
import os
from pathlib import Path
import random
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
VORHER = "input_number.akku_halten_reserve_vorher"  # Reserve, die sich Laden & Halten gemerkt hat (1.x B-239)
LH = (None, "lh")


def mk(v=5, g=12, vor=3600, **x):
    """Merker, wie ihn die Bremse schreibt; ``vor``: Sekunden vor dem Beginn des Ablaufs."""
    return json.dumps({"v": v, "g": g, **x, "t": int(B.T0.timestamp()) - vor})


def tage_her(n):
    return (B.T0 - timedelta(days=n)).isoformat()


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.last = float(k.get("last", 800))
        for e, v in {ZMIN: k.get("zelle", 3.05), SOC: k.get("soc", 12), ZNR: k.get("nr", 40), ZJM: k.get("zellen", 32),
                     STUFE: k.get("stufe", "Aktiv"), EINGRIFF: k.get("eingriff", "off"), MERKER: k.get("merker", ""),
                     WERTE: k.get("werte", ""), MODUS: k.get("modus", "Automatik"), HALTEN: k.get("halten", "off"),
                     KALIB: k.get("kalib", "off"), VORHER: k.get("vorher", "0.0"), RES: str(k.get("reserve", "5.0")), BACKUP: "off", NETZ: "on_grid",
                     LEER: "0", POWER: "0"}.items():
            self.set(e, v, None, init=True)
        self.attrs[LEER] = {"zeit": k.get("leer", tage_her(3))}
        if "einheit" in k:
            self.attrs[POWER] = {"unit_of_measurement": k["einheit"]}
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.haengt = [(B.zeit(a), B.zeit(b)) for a, b in k.get("haengt", ())]
        self._leistung()
        for e, x in k.get("seit", {}).items():  # Sekunden seit der letzten Änderung (sonst 0)
            self.changed[e] = B.T0 - timedelta(seconds=x)
        for e in k.get("ohne", ()):
            del self.st[e]

    def eingaben_vorgabe(self):
        return {"cell_min_entity": ZMIN, "power_entity": POWER, "soc_entity": SOC, "cell_min_no_entity": ZNR,
                "cells_per_module_entity": ZJM, "last_empty_entity": LEER, "backup_entities": [BACKUP],
                "grid_status_entities": [NETZ], "stage_entity": STUFE, "active_entity": EINGRIFF, "memo_entity": MERKER,
                "values_entity": WERTE, "mode_entity": MODUS, "hold_entity": HALTEN, "hold_before_entity": VORHER, "cal_active_entity": KALIB,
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
        if ent not in self.st:  # gibt es nicht: nur eine Warnung im Protokoll
            assert ent in (RES, EINGRIFF, MERKER), (a, ent)
            return
        if a == "number.set_value":
            assert ent == RES, f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if any(x <= self.now < y for x, y in self.haengt):
                return
            self.pending.append((self.now + timedelta(seconds=self.kw.get("traege", 1)), ent, str(float(data["value"]))))
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="eb")
        elif a == "input_text.set_value":
            assert isinstance(data["value"], str) and len(data["value"]) <= 60, data  # so lang ist der Helfer im Paket
            if len(data["value"]) <= self.kw.get("merker_max", 60):  # zu lang: HA schreibt nichts, nur eine Warnung
                self.set(ent, data["value"], None, parent="eb")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = EB.EntladeBremseRollen(zelle_min=ZMIN, leistung=POWER, soc=SOC, stufe=STUFE, eingriff=EINGRIFF, merker=MERKER, modus=MODUS,
                               halten=HALTEN, kalib=KALIB, reserve=RES, zelle_nr=ZNR, zellen_je_modul=ZJM, leer=LEER, werte=WERTE, halten_vorher=VORHER,
                               backup=tuple(e.get("backup_entities", [BACKUP])), netzstatus=tuple(e.get("grid_status_entities", [NETZ])))
    return EB.EntladeBremse(r, EB.EntladeBremseEinstellungen(schwelle=e.get("stop_voltage", 3.0), max_soc=e.get("max_soc", 25),
                                                             ausnahme_tage=e.get("exception_days", 14), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if any(t in m for t in teile)]


def reserven(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]


def merker(s):
    return s.st.get(MERKER, "")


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
    add("1 bremsen, Ladestand steigt, lösen", 21, c1,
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
    add("6 Laden & Halten übernimmt, danach aufräumen", 21, c6,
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
                and '"v": 5, "g": 12' in merker(s)), f"Logbuch {s.logbuch}"
    add("14 Schreiben geht still verloren: der Merker bleibt", 4, c14, haengt=[(70, 200)], ereignisse=TIEF)

    def c15(s):
        g = [m for m in logs(s, "gelöst", "released")]
        return (reserven(s) == [12] and merker(s) == "" and len(g) == 1 and "wieder 5 %" not in g[0] and "back to 5 %" not in g[0]), \
            f"Reserven {reserven(s)}, Merker {merker(s)!r}, Logbuch {s.logbuch}"
    add("15 Reserve von außen geändert: nicht zurückstellen, Merker später leeren", 21, c15,
        ereignisse=TIEF + [(200, RES, "8.0", U), (300, SOC, "15", None), (300, ZMIN, "3.10", None), (450, RES, "5.0", U)],
        last_ab=[(300, -500)])

    def c16(s):
        return merker(s) == "" and not reserven(s), f"Merker {merker(s)!r}"
    alt = '{"v": 5, "g": 12, "t": %d}' % int((B.T0 - timedelta(days=4)).timestamp())
    add("16 Merker älter als 3 Tage: der Takt leert ihn", 11, c16, merker=alt, reserve="7.0", soc=40)

    def c17(s):
        return (reserven(s) == [5] and merker(s) == "" and bool(logs(s, "aufgeräumt", "cleaned up"))), f"Logbuch {s.logbuch}"
    frisch = '{"v": 5, "g": 12, "t": %d}' % int((B.T0 - timedelta(hours=1)).timestamp())
    add("17 Neustart mit liegengebliebener Reserve: aufräumen", 11, c17, merker=frisch, reserve="12.0", soc=40, neustart=[5])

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
        return reserven(s)[:1] == [12] and merker(s).startswith('{"v": 5, "g": 12, "t"'), f"Spur {s.spur[:3]}"
    add("22 Merker kein JSON: gilt als leer, bremst (1.x B-253)", 4, c22, merker="{kaputt", ereignisse=TIEF)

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
    add("35 Modbus weg beim Lösen: der Takt räumt auf", 21, c35, modbus_verloren=[(400, 500)],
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
        return reserven(s) == [12, 12] and s.st[RES] == "12.0" and s.st[EINGRIFF] == "on", f"Reserven {reserven(s)}, Logbuch {s.logbuch}"
    add("50 jemand senkt die Reserve während des Eingriffs: Der Takt hebt sie neu an (seit 1.x 1.79.6, B-263)", 12, c50,
        ereignisse=TIEF + [(200, RES, "5.0", U)])

    def c51(s):
        return reserven(s) == [12] and s.st[RES] == "12.0" and merker(s) != "", f"Reserven {reserven(s)}, Merker {merker(s)!r}"
    add("51 Laden & Halten übernimmt und läuft weiter: der Takt räumt noch nicht auf", 12, c51, ereignisse=TIEF + [(200, HALTEN, "on", U)])

    # ---- 1.x 1.79.0 (B-239): Wann ist der Merker erledigt? ----
    def leer(*sek):
        """Zu diesen Sekunden leert die Bremse den Merker (und stellt nichts)."""
        def c(s):
            ist = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "input_text.set_value" and x[4]["value"] == ""]
            return ist == list(sek) and not reserven(s), f"geleert {ist}, Spur {s.spur}"
        return c
    ALT = dict(merker=mk(), soc=40, zelle=3.1)
    add("52 Reserve steht seit langem auf „vorher“: der Takt leert", 11, leer(600), **ALT, seit={RES: 3600})
    add("52b … Reserve erst seit 5 min anders: noch nicht", 21, leer(1200), **ALT, ereignisse=[(300, RES, "7.0", U)])
    add("52c … 1 s länger: leert", 11, leer(600), **ALT, ereignisse=[(299, RES, "7.0", U)])
    add("52d … letztes Bremsen vor 5 min: noch nicht", 11, leer(), **{**ALT, "merker": mk(vor=-300)}, seit={RES: 3600})
    add("52e … 1 s länger: leert", 11, leer(600), **{**ALT, "merker": mk(vor=-299)}, seit={RES: 3600})
    add("52f Laden & Halten will noch 20 % zurückstellen (seit 50 min aus): nicht leeren", 11, leer(), **ALT, vorher="20.0", seit={RES: 3600, HALTEN: 3000})
    add("52g … seit 2 h aus: seine Automation ist wohl aus, leert", 11, leer(600), **ALT, vorher="20.0", seit={RES: 3600, HALTEN: 6600})
    add("52h … 1 s weniger: nicht", 11, leer(), **ALT, vorher="20.0", seit={RES: 3600, HALTEN: 6599})
    add("52i … gemerkt sind nur 4: zählt nicht, leert", 11, leer(600), **ALT, vorher="4.0", seit={RES: 3600, HALTEN: 3000})
    add("52j … den Schalter gibt es nicht: leert", 11, leer(600), **ALT, vorher="20.0", seit={RES: 3600}, ohne=[HALTEN])
    add("52k Reserve nicht verfügbar: nicht leeren", 11, leer(), **ALT, reserve="unavailable", seit={RES: 3600})
    add("52l nur der Takt und der Start leeren, eine Einstellung nicht", 5, leer(), **ALT, seit={RES: 3600}, ereignisse=[(30, STUFE, "Nur beobachten", U)])
    add("52m beim Start", 1, leer(5), **ALT, seit={RES: 3600}, neustart=[5])
    add("52n Laden & Halten läuft: nicht leeren", 11, leer(), **ALT, seit={RES: 3600}, halten="on")
    add("52o derselbe Takt leert und bremst", 14, lambda s: (
        [x[0] for x in s.spur if x[1] == "dienst"][:2] == [600, 600] and reserven(s) == [12] and '"v": 6, "g": 12' in merker(s) and s.st[EINGRIFF] == "on", f"{s.spur}"),
        merker=mk(), reserve="6.0", seit={RES: 3600}, ereignisse=[(570, ZMIN, "2.95", None)])

    # ---- Laden & Halten ist aus, stellt seine Reserve aber noch zurück ----
    HAENGT = dict(merker=mk(), reserve="12.0", soc=40, zelle=3.1, vorher="20.0")
    add("53 noch nicht aufräumen", 11, lambda s: (not s.spur, f"{s.spur}"), **HAENGT, seit={HALTEN: 600})
    add("53b … nach 30 min doch", 11, lambda s: (reserven(s) == [5] and bool(logs(s, "aufgeräumt", "cleaned up")), f"{s.spur}"), **HAENGT, seit={HALTEN: 1200})
    add("53c … 1 s weniger: nicht", 11, lambda s: (not s.spur, f"{s.spur}"), **HAENGT, seit={HALTEN: 1199})
    add("53d … gemerkt sind genau 5: wartet", 11, lambda s: (not s.spur, f"{s.spur}"), **{**HAENGT, "vorher": "5.0"}, seit={HALTEN: 600})
    add("53e … den Schalter gibt es nicht: räumt auf", 11, lambda s: (reserven(s) == [5], f"{s.spur}"), **HAENGT, ohne=[HALTEN])
    add("54 Zelle tief: bremst erst nach 30 min und merkt sich die 20 % von Laden & Halten", 34, lambda s: (
        reserven(s) == [12] and '"v": 20, "g": 12, "t"' in merker(s) and [x[0] for x in s.spur][0] == 1800, f"{s.spur}"), vorher="20.0", ereignisse=TIEF, leckt=True)
    add("54b … Nur beobachten: sagt es gleich", 3, c2, vorher="20.0", stufe="Nur beobachten", ereignisse=TIEF)

    # ---- Erneut bremsen, solange die eigene Reserve noch steht: das alte „vorher“ gilt weiter ----
    def c_wieder(teil, res=(14,)):
        return lambda s: (reserven(s) == list(res) and teil in merker(s) and s.st[EINGRIFF] == "on", f"{s.spur}")
    NOCH = dict(merker=mk(), reserve="12.0", soc=14, leckt=True, ereignisse=TIEF)
    add("55 Reserve noch 12 %, Ladestand 14 %: merkt sich 5 und 12", 4, c_wieder('"v": 5, "g": 14, "a": 12, "t"'), **NOCH)
    add("55b … auch, wenn 12 der Wert davor war", 4, c_wieder('"v": 5, "g": 14, "a": 12, "t"'), **{**NOCH, "merker": mk(g=13, a=12)})
    add("55c … Laden & Halten hat sich die 12 gemerkt", 4, c_wieder('"v": 5, "g": 14, "a": 12, "t"'), **{**NOCH, "reserve": "9.0"}, vorher="12.0", seit={HALTEN: 3000})
    add("55d … jemand hat 9 eingestellt: das gilt", 4, c_wieder('"v": 9, "g": 14, "t"'), **{**NOCH, "reserve": "9.0"})
    add("55e danach lösen: zurück auf 5", 8, lambda s: (reserven(s) == [14, 5] and s.st[EINGRIFF] == "off", f"{s.spur}"),
        **{**NOCH, "ereignisse": TIEF + [(200, STUFE, "Aus", U)]})
    add("55f … steht wieder der Wert davor (12): beim Lösen zurück auf 5", 8, lambda s: (reserven(s) == [14, 5], f"{s.spur}"),
        **{**NOCH, "ereignisse": TIEF + [(190, RES, "12.0", U), (200, STUFE, "Aus", U)]})
    add("55g nach dem Lösen kommt der Wert davor (12) zurück: räumt auf", 11, lambda s: (reserven(s) == [14, 5, 5] and s.st[RES] == "5.0", f"{s.spur}"),
        **{**NOCH, "ereignisse": TIEF + [(200, STUFE, "Aus", U), (400, RES, "12.0", LH)]})

    # ---- Der Web-Zugang schreibt spät ----
    add("56 Reserve kommt nach 90 s an: gebremst", 5, lambda s: (s.st[EINGRIFF] == "on" and bool(logs(s, "bremst:", "brakes:")), f"{s.logbuch}"), traege=90, ereignisse=TIEF)
    add("56b … erst nach 130 s: misslungen, der Takt räumt sie weg", 24, lambda s: (
        reserven(s)[:2] == [12, 5] and bool(logs(s, "ließ sich nicht auf 12 %", "could not be set to 12 %")) and s.st[RES] == "5.0", f"{s.spur}"),
        traege=130, ereignisse=TIEF + [(230, ZMIN, "3.10", None)])
    add("56c lösen, die alte Reserve kommt nach 90 s an", 9, lambda s: (bool(logs(s, "· Notstromreserve wieder 5 %", "· backup reserve back to 5 %")), f"{s.logbuch}"),
        traege=90, ereignisse=TIEF + [(300, STUFE, "Aus", U)])
    add("56d aufräumen, die alte Reserve kommt nach 90 s an", 4, lambda s: (bool(logs(s, "aufgeräumt", "cleaned up")), f"{s.logbuch}"),
        traege=90, merker=mk(), reserve="12.0", soc=40, neustart=[5])

    # ---- Läufe, die gewartet haben, rechnen mit alten Werten ----
    add("57 zweimal gleich nacheinander umgestellt: gelöst wird einmal", 8, lambda s: (reserven(s) == [12, 5] and len(logs(s, "gelöst", "released")) == 1, f"{s.spur}"),
        traege=20, ereignisse=TIEF + [(200, STUFE, "Aus", U), (205, MODUS, "Entladen", U)])
    add("57b der Takt wartet hinter dem Bremsen: bremst nicht noch einmal", 14, lambda s: (reserven(s) == [12] and s.st[EINGRIFF] == "on", f"{s.spur}"),
        traege=40, leckt=True, ereignisse=[(520, ZMIN, "2.95", None)])
    add("57c … und leert den Merker nicht", 14, lambda s: (reserven(s) == [12] and '"v": 6, "g": 12' in merker(s), f"{s.spur}"),
        traege=40, leckt=True, merker=mk(), reserve="6.0", seit={RES: 3600}, ereignisse=[(520, ZMIN, "2.95", None)])
    add("57d der Takt wartet hinter dem Aufräumen: räumt nicht noch einmal auf", 14, lambda s: (reserven(s) == [5], f"{s.spur}"),
        traege=40, merker=mk(), reserve="12.0", soc=40, ereignisse=[(580, STUFE, "Nur beobachten", U)])
    add("57e Laden & Halten beginnt, während der Takt wartet: nicht mehr aufräumen", 14, lambda s: (True, f"{s.spur}"),
        traege=100, merker=mk(), reserve="12.0", soc=40, haengt=[(570, 620)], ereignisse=[(580, STUFE, "Nur beobachten", U), (650, HALTEN, "on", U)])
    add("57f … und nicht mehr bremsen", 14, lambda s: (True, f"{s.spur}"),
        traege=200, leckt=True, ereignisse=[(520, ZMIN, "2.95", None), (650, HALTEN, "on", U)])
    add("57g der Takt bremst nach einem misslungenen Versuch mit dem frischen Merker", 14, lambda s: (s.st[EINGRIFF] == "on" and '"v": 5, "g": 12, "t"' in merker(s), f"{s.spur}"),
        leckt=True, haengt=[(570, 700)], ereignisse=[(520, ZMIN, "2.95", None)])
    add("57h … inzwischen steht die Reserve anders", 14, lambda s: (True, f"{s.spur}"),
        leckt=True, haengt=[(570, 700)], ereignisse=[(520, ZMIN, "2.95", None), (690, RES, "8.0", U)])
    # Drei Läufe räumen vergeblich auf (je 2 min), der Takt von 600 s kommt erst um 920 s dran und sieht dann schon anderes
    DREI = [(560, STUFE, "Nur beobachten", U), (565, STUFE, "Aus", U), (570, STUFE, "Nur beobachten", U), (594, RES, "7.0", U)]
    WART = dict(merker=mk(), reserve="12.0", soc=40, haengt=[(0, 1100)])

    def geleert(*sek):
        def c(s):
            ist = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "input_text.set_value" and x[4]["value"] == ""]
            return ist == list(sek), f"geleert {ist}, Spur {s.spur}"
        return c
    add("59 der Takt kommt spät dran und leert", 17, geleert(920), **WART, ereignisse=DREI)
    add("59b … beim Auslösen lief Laden & Halten: nicht", 17, geleert(), **WART, ereignisse=DREI + [(590, HALTEN, "on", U), (650, HALTEN, "off", U)])
    add("59c … beim Auslösen stand der Eingriff: nicht", 17, geleert(), **WART, ereignisse=DREI + [(595, EINGRIFF, "on", U), (650, EINGRIFF, "off", U)])
    add("59d … inzwischen steht der Eingriff: nicht", 17, geleert(), **WART, ereignisse=DREI + [(900, EINGRIFF, "on", U)])
    add("59e … inzwischen läuft Laden & Halten: nicht", 17, geleert(), **WART, ereignisse=DREI + [(900, HALTEN, "on", U)])
    add("60 beim Auslösen lief Laden & Halten, jetzt nicht mehr: erst der Lauf vom Ausschalten bremst", 14, lambda s: (
        reserven(s) == [12, 12] and bool(logs(s, "2.940 V")), f"{s.spur}"), haengt=[(570, 690)], leckt=True,
        ereignisse=[(520, ZMIN, "2.95", None), (590, HALTEN, "on", U), (610, ZMIN, "2.94", None), (620, HALTEN, "off", U)])
    add("60b … aufräumen auch nicht, solange es zurückstellt", 14, lambda s: (reserven(s) == [5], f"{s.spur}"), merker=mk(), reserve="12.0", soc=40,
        haengt=[(570, 690)], ereignisse=[(580, STUFE, "Nur beobachten", U), (590, HALTEN, "on", U), (591, VORHER, "20.0", LH), (620, HALTEN, "off", U)])
    add("60c der Takt wartet hinter dem erneuten Bremsen: räumt dessen Reserve nicht weg", 14, lambda s: (
        reserven(s) == [14] and s.st[RES] == "14.0" and s.st[EINGRIFF] == "on", f"{s.spur}"),
        **{**NOCH, "ereignisse": [(520, ZMIN, "2.95", None)]}, traege=40)
    add("60d … der Merker ist inzwischen ein anderer: er zählt, wie er jetzt ist", 14, lambda s: ('"v": 12, "g": 14, "t"' in merker(s), f"{s.spur}"),
        merker=mk(), reserve="12.0", soc=13.5, leckt=True, stufe="Aus", haengt=[(0, 735)],
        ereignisse=[(500, STUFE, "Aktiv", U), (520, ZMIN, "2.95", None), (595, RES, "9.0", U), (700, RES, "12.0", LH)])
    add("60e Laden & Halten hat sich 5 % gemerkt: die gelten als vorher", 4, c_wieder('"v": 5, "g": 14, "t"'), reserve="9.0", soc=14, leckt=True,
        ereignisse=TIEF, vorher="5.0", seit={HALTEN: 3000})
    add("58 viele Umstellungen während des Wartens: keine geht verloren", 9, lambda s: (s.st[EINGRIFF] == "off", f"{s.spur}"), traege=100,
        ereignisse=TIEF + [(200, STUFE, "Aus", U)] + [(205 + 5 * i, STUFE, ("Aktiv", "Aus")[i % 2], U) for i in range(9)] + [(255, ZMIN, "3.05", None)])

    # ---- Ohne Merker kein Eingriff, beschädigter Merker (1.x B-253, 1.79.4) ----
    KEIN = ("Achtung: bremst nicht", "Warning: not braking")
    HAND = ("Bitte von Hand einstellen", "Please set it by hand")

    def c_nicht(n=1, merker_="", am=(80,)):
        def pruef(s):
            wann = [x[0] for x in s.spur if x[1] == "logbuch" and any(k in x[3] for k in KEIN)]
            return (not reserven(s) and s.st[RES] == "5.0" and s.st.get(EINGRIFF, "off") == "off" and merker(s) == merker_ and len(wann) == n
                    and tuple(wann) == tuple(am) and not logs(s, "bremst:", "brakes:")), f"{wann} {s.spur}"
        return pruef
    add("61 Merker-Helfer fehlt: bremst nicht und sagt es", 9, c_nicht(), ereignisse=TIEF, ohne=[MERKER])
    add("61b Merker-Helfer zu kurz", 9, c_nicht(), ereignisse=TIEF, merker_max=20)
    add("61c … einer passt noch gerade", 4, lambda s: (reserven(s) == [12] and s.st[EINGRIFF] == "on", f"{s.spur}"), ereignisse=TIEF, merker_max=34)
    add("61d Helfer für den Eingriff fehlt: auch der Merker bleibt leer", 9, c_nicht(), ereignisse=TIEF, ohne=[EINGRIFF])
    add("61e beide fehlen", 9, c_nicht(), ereignisse=TIEF, ohne=[EINGRIFF, MERKER])
    add("61f ohne Eingriff-Helfer: Eine Reserve von Hand räumt niemand weg", 31, lambda s: (
        not reserven(s) and s.st[RES] == "12.0" and merker(s) == "", f"{s.spur}"), ereignisse=TIEF + [(300, RES, "12.0", U)], ohne=[EINGRIFF])
    add("61g Zelle schon beim Beginn tief: Der Takt sagt es einmal je Stunde", 125, c_nicht(3, am=(61, 1800, 5400)), zelle=2.95, ohne=[MERKER])  # Beginn 15:30
    add("61h Umstellung auf Aktiv bei tiefer Zelle: sagt es sofort", 9, c_nicht(am=(200,)), zelle=2.95, stufe="Aus", ohne=[MERKER],
        ereignisse=[(200, STUFE, "Aktiv", U)])
    alt_ = mk(g=9, vor=600)
    add("61i Helfer zu kurz, der Merker von vorher steht noch da: bremst nicht, er bleibt", 4, c_nicht(merker_=alt_), merker=alt_, merker_max=20,
        ereignisse=TIEF)
    add("61j Merker schon mit denselben Werten da, der Helfer nimmt nichts mehr an: bremst", 4, lambda s: (
        reserven(s) == [12] and s.st[EINGRIFF] == "on" and merker(s) == mk(vor=100), f"{s.spur}"), merker=mk(vor=100), merker_max=20, ereignisse=TIEF)
    add("61k Merker beginnt nur ähnlich (12 statt 120)", 4, c_nicht(merker_=mk(g=120, vor=100)), merker=mk(g=120, vor=100), merker_max=20, ereignisse=TIEF)
    for i, kaputt in enumerate(('{"v": 5, "g"', "", "{kaputt}", '{"v": 5, "g": 12, "t": }', '["v", 5]', '{"v": 5, "g": 12,}', '{"v": 5 "g": 12}', "unbekannt")):
        leer_ = kaputt if kaputt and not kaputt.startswith("{") else ""
        add(f"62{'abcdefgh'[i]} Merker geht im Eingriff verloren ({kaputt or 'leer'}): löst bei steigendem Ladestand und bittet um Einstellen von Hand", 21, lambda s: (
            reserven(s) == [12] and s.st[EINGRIFF] == "off" and merker(s) == "" and len(logs(s, "gelöst", "released")) == 1
            and len(logs(s, *HAND)) == 1 and bool(logs(s, "Sie steht jetzt auf 12 %.", "It is now at 12 %.")), f"{s.logbuch}"),
            ereignisse=TIEF + [(200, MERKER, kaputt, U), (300, ZMIN, "3.10", None), (301, SOC, "15", None)], last_ab=[(300, -500)])
    add("62i … bei 14 % noch nicht (die Reserve steht auf 12 %)", 11, lambda s: (
        s.st[EINGRIFF] == "on" and not logs(s, "gelöst", "released"), f"{s.logbuch}"),
        ereignisse=TIEF + [(200, MERKER, "", U), (300, ZMIN, "3.10", None), (301, SOC, "14.9", None)], last_ab=[(300, -500)])
    add("62j … Laden & Halten übernimmt: der Hinweis kommt mit „Nach Laden & Halten“", 9, lambda s: (
        reserven(s) == [12] and s.st[EINGRIFF] == "off" and len(logs(s, "Nach Laden & Halten bitte von Hand", "After charge & hold, please set it by hand")) == 1,
        f"{s.logbuch}"), ereignisse=TIEF + [(200, MERKER, "", U), (300, HALTEN, "on", U)])
    add("62k … Reserve nicht lesbar: ohne ihren Wert", 9, lambda s: (
        s.st[EINGRIFF] == "off" and len(logs(s, *HAND)) == 1 and not logs(s, "Sie steht jetzt", "It is now at"), f"{s.logbuch}"),
        ereignisse=TIEF + [(200, MERKER, "", U), (250, RES, "unavailable", None), (300, STUFE, "Aus", U)])
    add("62l … Reserve nicht lesbar, Ladestand steigt: bleibt im Eingriff", 11, lambda s: (
        s.st[EINGRIFF] == "on" and not logs(s, *HAND), f"{s.logbuch}"),
        ereignisse=TIEF + [(200, MERKER, "", U), (250, RES, "unavailable", None), (300, ZMIN, "3.10", None), (301, SOC, "15", None)], last_ab=[(300, -500)])
    add("62n … Reserve nicht lesbar, Ladestand über 30 %: löst trotzdem", 11, lambda s: (
        s.st[EINGRIFF] == "off" and len(logs(s, *HAND)) == 1, f"{s.logbuch}"),
        ereignisse=TIEF + [(200, MERKER, "", U), (250, RES, "unavailable", None), (300, ZMIN, "3.10", None), (301, SOC, "31", None)], last_ab=[(300, -500)])
    add("62m Merker heil: kein Hinweis beim Lösen", 21, lambda s: (
        reserven(s) == [12, 5] and not logs(s, *HAND), f"{s.logbuch}"), ereignisse=TIEF + [(300, ZMIN, "3.10", None), (300, SOC, "15", None)], last_ab=[(300, -500)])
    add("63 beschädigter Merker ohne Eingriff: Der Takt leert ihn", 11, lambda s: (merker(s) == "" and not reserven(s), f"{s.spur}"), merker='{"v": 7, "g"')
    add("63b … auch während Laden & Halten", 11, lambda s: (merker(s) == "", f"{s.spur}"), merker='{"v": 7, "g"', halten="on")
    add("63c … beim Start sofort", 4, lambda s: (merker(s) == "" and s.spur[0][0] == 5, f"{s.spur}"), merker='{"v": 7, "g"', neustart=[5])
    add("63d … ein anderer Text ohne Klammer bleibt liegen", 11, lambda s: (merker(s) == "notiz" and not s.spur, f"{s.spur}"), merker="notiz")
    add("63e … und bremst danach mit richtigem Merker", 15, lambda s: (
        reserven(s) == [12] and merker(s).startswith('{"v": 5, "g": 12, "t"'), f"{s.spur}"), merker='{"v": 7, "g"', ereignisse=[(700, ZMIN, "2.98", None)])
    add("63f … im selben Takt leeren und bremsen", 11, lambda s: (
        reserven(s) == [12] and s.spur[0][4]["value"] == "" and merker(s).startswith('{"v": 5, "g": 12, "t"'), f"{s.spur}"), merker='{"v": 7, "g"', zelle=2.95, kalib="on",
        ereignisse=[(500, KALIB, "off", None)])
    add("63g … im Eingriff leert ihn der Takt nicht", 11, lambda s: (
        merker(s) == '{"v": 7, "g"' and s.st[EINGRIFF] == "on", f"{s.spur}"), merker='{"v": 7, "g"', eingriff="on", reserve="12.0")
    add("63h ein leeres Wörterbuch gilt ebenso als beschädigt", 11, lambda s: (merker(s) == "", f"{s.spur}"), merker="{}")
    add("64 Merker mit Abständen und Zahl als Text: lesbar", 11, lambda s: (reserven(s) == [5] and bool(logs(s, "aufgeräumt", "cleaned up")), f"{s.spur}"),
        merker='  { "v" : 5 , "g" : 12, "t" : "%d" } ' % (int(B.T0.timestamp()) - 3600), reserve="12.0", soc=40)

    # ---- 1.x 1.79.6 (B-263): Reserve im Eingriff umgestellt – die Bremse darf neu eingreifen, der neue Wert gilt als „vorher“ ----
    ANDERS = ("die Reserve wurde im Eingriff umgestellt", "the reserve was changed while the brake was holding")

    def c65(soll, zeilen=1, vor=None):
        def c(s):
            return (reserven(s) == soll and len(logs(s, *ANDERS)) == zeilen and (vor is None or f'"v": {vor},' in merker(s))), \
                f"Reserven {reserven(s)}, Merker {merker(s)!r}, Logbuch {s.logbuch}"
        return c
    AUF8, HELL = (300, RES, "8.0", U), [(700, SOC, "15", None), (700, ZMIN, "3.10", None)]
    add("65 Reserve im Eingriff auf 8 gestellt: bremst wieder, löst auf 8", 17, c65([12, 12, 8]), ereignisse=TIEF + [AUF8] + HELL, last_ab=[(700, -500)])
    add("65b … der Merker nennt 8 als Reserve von vorher", 11, c65([12, 12], vor=8), ereignisse=TIEF + [AUF8])
    add("65c … zweimal umgestellt: jedes Mal", 22, c65([12, 12, 12], 2, vor=6), ereignisse=TIEF + [AUF8, (800, RES, "6.0", U)])
    add("65d … 59 s vor dem Takt: noch nicht", 11, c65([12], 0, vor=5), ereignisse=TIEF + [(541, RES, "8.0", U)])
    add("65e … 60 s vor dem Takt: schon", 11, c65([12, 12], vor=8), ereignisse=TIEF + [(540, RES, "8.0", U)])
    add("65f … Zelle nicht mehr tief: bleibt so", 21, c65([12], 0), ereignisse=TIEF + [(290, ZMIN, "3.10", None), AUF8])
    add("65g … auf 20 gestellt: nichts zu tun, bleibt 20", 21, c65([12], 0), ereignisse=TIEF + [(300, RES, "20.0", U)], leckt=True)
    add("65h … gleich danach Stufe „Aus“: bleibt 8", 21, c65([12], 0), ereignisse=TIEF + [AUF8, (330, STUFE, "Aus", U)])
    add("65i Reserve nicht lesbar und wieder da: kein zweites Mal", 21, c65([12], 0, vor=5),
        ereignisse=TIEF + [(300, RES, "unavailable", None), (700, RES, "12.0", None)])
    add("65j … beim Takt noch nicht lesbar: kein zweites Mal", 11, c65([12], 0, vor=5), ereignisse=TIEF + [(300, RES, "unavailable", None)])
    add("65k Zwei Läufe hintereinander, der zweite wartet: bremst nur einmal neu", 11, c65([12, 12], vor=8), traege=10,
        ereignisse=TIEF + [AUF8, (400, ZMIN, "3.10", None), (535, ZMIN, "2.98", None)])
    add("65r … andersherum, erst der Takt, dann die Zelle: keine Zeile „nichts zu tun“", 11, lambda s: (
        reserven(s) == [12, 12] and not logs(s, "nichts zu tun", "nothing to do"), f"{s.logbuch}"), traege=10,
        ereignisse=TIEF + [AUF8, (400, ZMIN, "3.10", None), (545, ZMIN, "2.98", None)])
    add("65l Der erste Lauf löst, der zweite hat gewartet: bremst nicht noch einmal", 11, c65([12], 0),
        ereignisse=TIEF + [AUF8, (480, SOC, "15", None)])
    add("65m Neustart nach dem Umstellen: erst der nächste Takt nach einer Minute", 21, c65([12, 12], vor=8), ereignisse=TIEF + [AUF8], ha_aus=[[580, 590]])
    add("65n Neu bremsen misslingt: Zeile nennt beides, der Takt holt nach", 22, lambda s: (
        len(logs(s, *ANDERS)) == 2 and bool(logs(s, "ließ sich nicht auf 12 % setzen (steht auf 8.0) · die Reserve", "could not be set to 12 % (it is 8.0) · the reserve"))
        and s.st[RES] == "12.0" and s.st[EINGRIFF] == "on", f"{s.logbuch}"), ereignisse=TIEF + [AUF8], modbus_verloren=[(590, 700)])
    add("65o Merker nennt die Reserve als Text: gilt nicht als umgestellt oder wie im Blueprint", 11, lambda s: (True, f"{reserven(s)} {merker(s)}"),
        merker='{"v": 5, "g": "12", "t": 1}', reserve="8.0", eingriff="on", zelle=2.95, seit={RES: 600})
    add("65p Merker ohne g: nicht umgestellt", 11, lambda s: (not logs(s, *ANDERS), f"{reserven(s)} {merker(s)}"),
        merker='{"v": 5, "t": 1}', reserve="8.0", eingriff="on", zelle=2.95, seit={RES: 600})
    add("65q schon beim Beginn umgestellt, Stufe wechselt: bremst sofort", 9, c65([12], vor=8), merker=mk(vor=600), reserve="8.0", eingriff="on",
        zelle=2.95, seit={RES: 600}, stufe="Aus", ereignisse=[(30, STUFE, "Aktiv", U)])

    # ---- Zufallsfolgen (fest vorgegeben): Zelle, Ladestand, Laden & Halten, Umstellungen und träge Schreibwege durcheinander ----
    # ab 70: im Eingriff stellt öfter jemand die Reserve um (B-263)
    for i in range(110):
        z = random.Random(500 + i)
        ereig, zeit_, halten = [], 0, False
        while zeit_ < 95 * 60:
            zeit_ += z.randint(5, 420)
            art = z.random()
            if art < 0.28:
                ereig.append([zeit_, ZMIN, z.choice(["2.95", "2.95", "2.98", "3.05", "3.10", "unavailable"]), None])
            elif art < 0.5:
                ereig.append([zeit_, SOC, str(z.choice([6, 11.4, 12, 14.2, 15, 18, 23, 26, 31])), None])
            elif art < 0.68:  # Laden & Halten: beim Beginn merkt es sich die Reserve, nach dem Ende stellt es sie (manchmal spät) zurück
                halten = not halten
                if halten:
                    gemerkt = z.choice(["5.0", "12.0", "15.0", "20.0"])
                    ereig += [[zeit_, HALTEN, "on", None], [zeit_ + 1, VORHER, gemerkt, None], [zeit_ + 4, RES, "60.0", None]]
                else:
                    spaet = z.choice([2, 2, 40, 900, 2500])
                    ereig += [[zeit_, HALTEN, "off", None], [zeit_ + spaet, RES, gemerkt, None], [zeit_ + spaet + 1, VORHER, "0.0", None]]
            elif art < 0.8:
                ereig.append([zeit_, STUFE, z.choice(["Aktiv", "Aktiv", "Aktiv", "Nur beobachten", "Aus"]), None])
            elif art < 0.86:
                ereig.append([zeit_, MODUS, z.choice(["Automatik", "Automatik", "Laden aus Netz"]), None])
            elif art < 0.92:
                ereig.append([zeit_, RES, z.choice(["5.0", "8.0", "12.0", "unavailable"]), None])
            elif art < 0.96:
                ereig.append([zeit_, BACKUP, z.choice(["on", "off"]), None])
            else:
                ereig.append([zeit_, KALIB, z.choice(["on", "off"]), None])
        if i >= 70:
            ereig += [[60 * z.randint(3, 90) + z.randint(0, 59), RES, z.choice(["5.0", "6.0", "8.0", "10.0", "20.0"]), U] for _ in range(5)]
        kw = dict(zelle=z.choice([2.95, 3.05]), soc=z.choice([11.4, 12, 15]), last=z.choice([300, 800, 2500]), traege=z.choice([1, 1, 20, 90, 130]),
                  ereignisse=sorted(ereig, key=lambda x: x[0]), leckt=z.random() < 0.2)
        if z.random() < 0.3:
            kw.update(merker=mk(vor=z.choice([60, 3600, 400000]), **({"a": 15} if z.random() < 0.5 else {})), reserve=z.choice(["5.0", "12.0", "15.0"]))
        if z.random() < 0.3:
            kw["haengt"] = [[a, a + z.randint(30, 900)] for a in (z.randint(60, 4000),)]
        if z.random() < 0.25:
            kw["ha_aus"] = [[a, a + z.randint(20, 400)] for a in (60 * z.randint(5, 80),)]
        add(f"z{i} Zufallsfolge", 100, lambda s: (True, f"Reserven {reserven(s)}, Merker {merker(s)!r}"), **kw)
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
            if os.environ.get("FP_KURZ"):  # Fehlerprobe: Der erste Unterschied genügt
                return False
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
