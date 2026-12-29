"""S-1 für den Vollladen-Wächter (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/vollladen_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/vollladen_s1.py pruefen [-v]

Die Welt: Start 15:30 (UTC), Prüfzeit 15:32. Im Akku-Modus „Laden aus Netz“ steigt der Ladestand um ``rate`` Punkte je
Sekunde (Vorgabe 0,05); die Akku-Steuerung (hier nachgebildet) schaltet auf „Automatik“, sobald der Ziel-Ladestand
erreicht ist. Die Helfer übernehmen Werte sofort; ``haengt`` nennt Helfer, die das Schreiben still verlieren (``klemmt`` nur in einem
Zeitraum: Helfer, von, bis). Werte außerhalb von min/max eines input_number beenden den Lauf wie in HA. Fehlende und nicht verfügbare Helfer und
zu lange Texte (``merker_max``) schreibt Home Assistant nicht und meldet es nur im Protokoll.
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

VL = B.kern_laden("vollladen_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "vollladen.json"
U = B.U

STUFE, TAGE, ZULETZT = "input_select.akku_vollladen", "input_number.akku_vollladen_tage", "input_datetime.akku_zuletzt_voll"
EINGRIFF, MERKER, MODUS = "input_boolean.akku_vollladen_eingriff", "input_text.akku_vollladen_merker", "input_select.akku_modus"
ZIEL, LEISTUNG, DAUER = "input_number.akku_ziel_ladestand", "input_number.akku_ladeleistung", "input_number.akku_hochstdauer"
SANFT, HALTEN, WERTE = "input_select.akku_netzladen_sanft", "input_boolean.akku_laden_halten", "input_text.akku_vollladen_werte"
AUSSETZEN, SOC, ZMAX = "input_datetime.akku_vollladen_aussetzen", "sensor.byd_soc", "sensor.zelle_max"
VORHER, SPERRE = "input_number.akku_halten_reserve_vorher", "input_boolean.akku_halten_sperre_eingriff"  # Laden & Halten (B-189)
ST = (None, "steuerung")  # Änderung durch die Akku-Steuerung

# Eingaben des Blueprints in den Szenarien (Prüfzeit kurz nach dem Start, keine Vorankündigung)
VORGABE = {"check_time": "15:32:00", "announce_hours": 0, "full_soc": 99.5, "capacity_kwh": 12.8, "charge_power": 1500,
           "taper_voltage": 3.45, "taper_power": 500, "cutoff_voltage": 3.7, "max_hours": 10, "retry_days": 3}


def ts_text(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def vor_tagen(n, stunden=3):
    return (B.T0 - timedelta(days=n, hours=stunden)).timestamp()


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.soc = 0.0 if k.get("soc") == "unknown" else float(k.get("soc", 90))
        self.rate = float(k.get("rate", 0.05))
        z = k.get("zuletzt", 20)
        zts = vor_tagen(z) if isinstance(z, (int, float)) else datetime.strptime(z, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
        werte = {STUFE: k.get("stufe", "Aktiv"), TAGE: str(float(k.get("tage", 14))), EINGRIFF: k.get("eingriff", "off"),
                 MERKER: k.get("merker", ""), MODUS: k.get("modus", "Automatik"), ZIEL: str(float(k.get("ziel", 80))),
                 LEISTUNG: str(float(k.get("leistung", 2000))), DAUER: str(float(k.get("dauer", 2))), HALTEN: k.get("halten", "off"),
                 WERTE: k.get("werte", ""), SOC: self._soc_text(), ZMAX: str(k.get("zelle", 3.35))}
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        self.set(ZULETZT, ts_text(zts) if isinstance(z, (int, float)) else z, None, init=True)
        self.attrs[ZULETZT] = {"timestamp": zts}
        self.attrs[ZIEL] = {"min": 0.0, "max": float(k.get("ziel_max", 100))}
        self.attrs[LEISTUNG] = {"min": float(k.get("leistung_min", 0)), "max": float(k.get("leistung_max", 12800))}
        self.attrs[DAUER] = {"min": float(k.get("dauer_min", 0)), "max": float(k.get("dauer_max", 12))}
        for name, e in (("sanft", SANFT), ("vorher", VORHER), ("sperre", SPERRE)):
            if name in k:
                self.set(e, k[name], None, init=True)
        if "aussetzen" in k:
            a = B.T0.timestamp() + k["aussetzen"]
            self.set(AUSSETZEN, ts_text(a), None, init=True)
            self.attrs[AUSSETZEN] = {"timestamp": a}
        for e in k.get("ohne", ()):  # diese Entitäten gibt es nicht
            for d in (self.st, self.attrs, self.changed, self.updated, self.reported, self.ctx):
                d.pop(e, None)
        self.haengt = set(k.get("haengt", ()))
        self.klemmt = [(e, B.zeit(a), B.zeit(b)) for e, a, b in k.get("klemmt", ())]
        self.steuerung = k.get("steuerung", True)

    def _soc_text(self):
        return "unknown" if self.kw.get("soc") == "unknown" else str(int(round(self.soc)))

    def eingaben_vorgabe(self):
        return {"stage_entity": STUFE, "days_entity": TAGE, "last_entity": ZULETZT, "marker_entity": EINGRIFF, "memo_entity": MERKER,
                "mode_entity": MODUS, "target_entity": ZIEL, "power_entity": LEISTUNG, "duration_entity": DAUER,
                "gentle_entity": SANFT, "hold_entity": HALTEN, "values_entity": WERTE, "skip_entity": AUSSETZEN,
                "before_entity": VORHER, "block_marker_entity": SPERRE, "soc_entity": SOC, "cell_max_entity": ZMAX, **VORGABE}

    def physik(self):
        if self.kw.get("soc") == "unknown":
            return
        if self.st[MODUS] == "Laden aus Netz":
            self.soc = min(100.0, self.soc + self.rate)
            t = self._soc_text()
            if t != self.st[SOC]:
                self.set(SOC, t, None)
            if self.steuerung and B._flt(self.st[SOC], -1) >= B._flt(self.st.get(ZIEL), 1e9):
                self.set(MODUS, "Automatik", None, parent="steuerung")

    def _dienst(self, a, ent, data):
        if ent in self.haengt or any(e == ent and a <= self.now < b for e, a, b in self.klemmt) or self.st.get(ent, "unavailable") == "unavailable":
            return  # auch: gibt es nicht oder gerade nicht verfügbar
        if a == "input_number.set_value":
            v = float(data["value"])
            at = self.attrs.get(ent, {})
            if not at.get("min", -1e9) <= v <= at.get("max", 1e9):
                raise B.HartFehler(f"ValueError: Invalid value for {ent}: {v} (range {at.get('min')} - {at.get('max')})")
            self.set(ent, str(v), None, parent="vl")
        elif a == "input_datetime.set_datetime":
            ts = float(data["timestamp"])
            self.attrs[ent] = {"timestamp": ts}
            self.set(ent, ts_text(ts), None, parent="vl")
        elif a == "input_select.select_option":
            self.set(ent, data["option"], None, parent="vl")
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="vl")
        elif a == "input_text.set_value":
            assert isinstance(data["value"], str) and len(data["value"]) <= 100, data  # so lang ist der Helfer im Paket
            if len(data["value"]) <= self.kw.get("merker_max", 100):  # zu lang: HA schreibt nichts, nur eine Warnung
                self.set(ent, data["value"], None, parent="vl")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    e = {**VORGABE, **e}
    r = VL.VollladenRollen(stufe=STUFE, tage=TAGE, zuletzt=ZULETZT, eingriff=EINGRIFF, merker=MERKER, modus=MODUS, ziel=ZIEL,
                           leistung=LEISTUNG, dauer=DAUER, soc=SOC, zelle_max=ZMAX, sanft=SANFT, halten=HALTEN, werte=WERTE,
                           aussetzen=AUSSETZEN, halten_vorher=VORHER, halten_sperre=SPERRE)
    return VL.Vollladen(r, VL.VollladenEinstellungen(
        voll_soc=e["full_soc"], kapazitaet=e["capacity_kwh"], pruefzeit=e["check_time"], ladeleistung=e["charge_power"],
        end_spannung=e["taper_voltage"], endleistung=e["taper_power"], abbruch=e["cutoff_voltage"], hoechstdauer=e["max_hours"],
        neuer_versuch=e["retry_days"], ankuendigen=e["announce_hours"], sprache=sprache, link=e.get("dashboard_url", "")))


def anlaesse(s):
    return [x[2] for x in s.spur if x[1] == "meldung"]


def meldung(s, anlass):
    return next((x[4] for x in s.spur if x[1] == "meldung" and x[2] == anlass), "")


def logs(s):
    return [m for _, m in s.logbuch]


def schreib(s, ent):
    return [x[4].get("value", x[4].get("timestamp", x[4].get("option"))) for x in s.spur if x[1] == "dienst" and x[3] == ent]


def szenarien():
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def c1(s):
        return (anlaesse(s) == ["start", "ende"] and s.st[ZIEL] == "80.0" and s.st[LEISTUNG] == "2000.0" and s.st[DAUER] == "2.0"
                and s.st[EINGRIFF] == "off" and s.st[MODUS] == "Automatik" and s.st[MERKER].startswith('{"t":')
                and ("ist voll (100 %)" in meldung(s, "ende") or "is full (100 %)" in meldung(s, "ende"))
                and ("mit 1500 W, höchstens 10 h" in meldung(s, "start") or "with 1500 W, at most 10 h" in meldung(s, "start"))), \
            f"Meldungen {anlaesse(s)}, Zustände {s.st}"
    add("1 Aktiv: fällig, lädt bis voll, Werte zurück", 12, c1)

    def c2(s):
        return (anlaesse(s) == ["start", "ende"] and len(schreib(s, ZULETZT)) == 1 and s.st[MODUS] == "Automatik"
                and ("ist voll" in meldung(s, "ende") or "is full" in meldung(s, "ende"))), f"Spur {s.spur}"
    add("2 Akku-Steuerung endet nicht selbst: „voll“ beendet", 12, c2, steuerung=False)

    def c3(s):
        return (anlaesse(s) == ["erinnerung"] and not schreib(s, ZIEL)
                and ("seit 20 Tagen nicht voll (eingestellt: alle 14 Tage)" in meldung(s, "erinnerung")
                     or "not been full for 20 days (set: every 14 days)" in meldung(s, "erinnerung"))), f"Spur {s.spur}"
    add("3 Nur erinnern", 3, c3, stufe="Nur erinnern")

    def c4(s):
        return (not anlaesse(s) and any("Akku-Modus „Entladen“" in m or "battery mode “Discharge”" in m for m in logs(s))), f"Logbuch {logs(s)}"
    add("4 anderer Akku-Modus: heute nicht", 3, c4, modus="Entladen")

    def c5(s):
        return any("Laden & Halten läuft" in m or "charge & hold is running" in m for m in logs(s)), f"Logbuch {logs(s)}"
    add("5 Laden & Halten läuft: heute nicht", 8, c5, halten="on")

    def c6(s):
        return any("weniger als 3 Tagen" in m or "less than 3 days ago" in m for m in logs(s)), f"Logbuch {logs(s)}"
    add("6 letzter Versuch vor einem Tag: heute nicht", 3, c6, merker='{"t":%d}' % int(vor_tagen(1)))

    def c7(s):
        return (not anlaesse(s) and any("ausgesetzt bis 10.12. 15:00" in m or "skipped until 10 Dec 15:00" in m for m in logs(s))), \
            f"Logbuch {logs(s)}"
    add("7 ausgesetzt bis morgen", 3, c7, aussetzen=84600)

    def c8(s):
        m = meldung(s, "vorschau")
        return (anlaesse(s) == ["vorschau"] and ("Um 18:31" in m or "At 18:31" in m) and ("etwa 5.1 kWh" in m or "about 5.1 kWh" in m)
                and ("seit 20 Tagen" in m or "for 20 days" in m)), f"Meldungen {anlaesse(s)} {m!r}"
    add("8 Vorankündigung 3 h vorher", 3, c8, soc=60, eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c9(s):
        m = meldung(s, "vorschau")
        return anlaesse(s) == ["vorschau"] and "kWh" not in m, f"{m!r}"
    add("9 Vorankündigung 2,5 h vorher, Ladestand unbekannt", 3, c9, soc="unknown",
        eingaben={"check_time": "18:01:00", "announce_hours": 2.5})

    def c10(s):
        return not anlaesse(s), f"Meldungen {anlaesse(s)}"
    add("10 keine Vorankündigung, wenn ausgesetzt", 3, c10, aussetzen=4 * 3600, eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c11(s):
        return (500.0 in [float(x) for x in schreib(s, LEISTUNG)] and any("Ladeleistung auf 500 W gesenkt" in m or "lowered to 500 W" in m
                                                                       for m in logs(s)) and s.st[LEISTUNG] == "2000.0"), \
            f"Leistung {schreib(s, LEISTUNG)}, Logbuch {logs(s)}"
    add("11 höchste Zelle hoch: Endleistung, danach zurück", 12, c11, ereignisse=[(200, ZMAX, "3.47", None)])

    def c12(s):
        return (500.0 not in [float(x) for x in schreib(s, LEISTUNG)]
                and ("Gegen Ende senkt" in meldung(s, "start") or "Towards the end" in meldung(s, "start"))), f"Leistung {schreib(s, LEISTUNG)}"
    add("12 Sanftes Netzladen aktiv: der Wächter senkt nicht", 12, c12, sanft="Aktiv", ereignisse=[(200, ZMAX, "3.47", None)])

    def c13(s):
        return (any(m.startswith("beendet: höchste Zelle 3.72 V über 3.7 V") or m.startswith("ended: highest cell 3.72 V above 3.7 V")
                    for m in logs(s)) and ("ohne 100 %" in meldung(s, "ende") or "without reaching 100 %" in meldung(s, "ende"))
                and s.st[LEISTUNG] == "2000.0"), f"Logbuch {logs(s)}, Meldung {meldung(s, 'ende')!r}"
    add("13 über der Abbruchspannung: beendet, ohne 100 %", 8, c13, rate=0.01, ereignisse=[(200, ZMAX, "3.72", None)])

    def c14(s):
        return (anlaesse(s) == ["start", "ende"] and ("ohne 100 %" in meldung(s, "ende") or "without reaching" in meldung(s, "ende"))), \
            f"{anlaesse(s)} {meldung(s, 'ende')!r}"
    add("14 jemand stellt auf Automatik", 6, c14, rate=0.01, ereignisse=[(200, MODUS, "Automatik", U)])

    def c15(s):
        return (anlaesse(s) == ["fehler"] and s.st[EINGRIFF] == "off" and s.st[MODUS] == "Automatik" and set(json.loads(s.st[MERKER])) == {"t"}
                and (s.st[ZIEL], s.st[LEISTUNG], s.st[DAUER]) == ("80.0", "2000.0", "2.0")), \
            f"{anlaesse(s)} {s.st}"
    add("15 Höchstdauer lässt sich nicht setzen: nicht gestartet", 11, c15, haengt=[DAUER])

    def c16(s):
        return (len(schreib(s, ZULETZT)) == 1 and not anlaesse(s)), f"Spur {s.spur}"
    add("16 „zuletzt voll“ unbekannt: der Takt setzt es", 11, c16, zuletzt="2026-12-01 00:00:00")

    def c17(s):
        return len(schreib(s, ZULETZT)) == 1 and schreib(s, ZULETZT)[0] == int(B.T0.timestamp()) + 5, f"Spur {s.spur}"
    add("17 „zuletzt voll“ unbekannt: Neustart setzt es", 1, c17, zuletzt="2026-12-01 00:00:00", neustart=[5])

    def c18(s):
        return (anlaesse(s) == ["start", "ende"] and s.st[EINGRIFF] == "off"), f"{anlaesse(s)} {s.st}"
    add("18 HA aus während des Ladens, Modus inzwischen Automatik: beim Start beenden", 9, c18, rate=0.01,
        ha_aus=[(200, 400)], ereignisse=[(300, MODUS, "Automatik", ST)])

    def c19(s):
        m = meldung(s, "start")
        return (anlaesse(s)[:1] == ["start"] and ("mit 2000 W, höchstens 8.0 h" in m or "with 2000 W, at most 8.0 h" in m)
                and ("Nur noch 300 W, sobald" in m or "Only 300 W once" in m)
                and [x[0] for x in s.spur if x[1] == "dienst"][0] == 180), f"{m!r} {s.spur[:2]}"
    add("19 Feinwerte der Karte: 15:33, 2000 W, 8 h, Endleistung 300 W", 4, c19, werte='{"u": "15:33", "p": 2000, "h": 8, "q": 300, "n": 2}')

    def c20(s):
        return (schreib(s, ZULETZT) and not anlaesse(s) and s.st[MODUS] == "Automatik"), f"Spur {s.spur}"
    add("20 voll ohne Eingriff (PV): nur merken", 5, c20, zuletzt=2, ereignisse=[(60, SOC, "100", None)])

    def c21(s):
        return not s.errors and anlaesse(s) == ["start", "ende"], f"Fehler {s.errors} {anlaesse(s)}"
    add("21 Merker kein JSON: gilt als leer, startet (1.x B-264)", 11, c21, merker="{kaputt")

    def c22(s):
        return (s.st[LEISTUNG] == "1800.0" and anlaesse(s) == ["start", "ende"]), f"{s.st[LEISTUNG]} {anlaesse(s)}"
    add("22 Leistung vom Nutzer geändert: bleibt", 12, c22, ereignisse=[(200, LEISTUNG, "1800.0", U)])

    def c23(s):
        m = meldung(s, "start")
        return (("höchstens 6.0 h" in m or "at most 6.0 h" in m) and s.st[DAUER] == "2.0"), f"{m!r} {s.st[DAUER]}"
    add("23 Höchstdauer höchstens 6 h (Helfer)", 12, c23, dauer_max=6)

    def c24(s):
        return (600.0 in [float(x) for x in schreib(s, LEISTUNG)] and s.st[LEISTUNG] == "2000.0"), f"{schreib(s, LEISTUNG)}"
    add("24 Leistungs-Helfer mindestens 600 W: Endleistung 600, danach zurück", 12, c24, leistung_min=600,
        ereignisse=[(200, ZMAX, "3.47", None)])

    def c25(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("25 Stufe Aus: nichts", 3, c25, stufe="Aus")

    def c26(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("26 nicht fällig (vor 5 Tagen voll)", 3, c26, zuletzt=5)

    def c27(s):
        return anlaesse(s)[:1] == ["start"] and [x[0] for x in s.spur if x[1] == "dienst"][0] == 120, f"{s.spur[:2]}"
    add("27 Feinwert Uhrzeit ungültig: Eingabe gilt", 3, c27, werte='{"u": "25:00"}')

    def c28(s):
        return not anlaesse(s), f"{anlaesse(s)}"
    add("28 keine Vorankündigung: letzter Versuch zu kurz her", 3, c28, merker='{"t":%d}' % int(vor_tagen(1)),
        eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c29(s):
        return not anlaesse(s), f"{anlaesse(s)}"
    add("29 keine Vorankündigung: zur Prüfzeit noch nicht fällig", 3, c29, zuletzt=13.5,
        eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c30(s):
        return (anlaesse(s) == ["start", "ende"] and ("ist voll" in meldung(s, "ende") or "is full" in meldung(s, "ende"))
                and len(schreib(s, ZULETZT)) == 2), f"{anlaesse(s)} {schreib(s, ZULETZT)}"
    add("30 Ziel erreicht vor „voll“ (2 min): beim Ende merken", 12, c30)

    def c31(s):
        return (anlaesse(s) == ["start", "ende"] and s.st[EINGRIFF] == "off"), f"{anlaesse(s)}"
    add("31 Neustart während des Ladens: läuft weiter", 12, c31, neustart=[200], ha_aus=[(195, 200)])

    def c32(s):
        m = meldung(s, "vorschau")
        return ("Um 18:31" in m or "At 18:31" in m), f"{anlaesse(s)} {m!r}"
    add("32 Feinwert Uhrzeit 18:31: Vorankündigung nennt sie", 3, c32, werte='{"u": "18:31"}', eingaben={"announce_hours": 3})

    def c33(s):
        m = meldung(s, "erinnerung")
        return ("seit 21 Tagen" in m or "for 21 days" in m), f"{m!r}"
    add("33 Tage gerundet (20,6 → 21)", 3, c33, stufe="Nur erinnern", zuletzt=20.5)

    def c34(s):
        return not any("gesenkt" in m or "lowered" in m for m in logs(s)), f"Logbuch {logs(s)}"
    add("34 Ladeleistung schon unter der Endleistung: nicht senken", 6, c34, rate=0.01, eingaben={"charge_power": 400},
        ereignisse=[(200, ZMAX, "3.47", None)])

    def c35(s):
        return not any(m.startswith("beendet") or m.startswith("ended") for m in logs(s)), f"Logbuch {logs(s)}"
    add("35 Abbruchspannung, aber Modus nicht „Laden aus Netz“: nichts", 3, c35, eingriff="on", modus="Entladen",
        ereignisse=[(30, ZMAX, "3.72", None)])

    def c36(s):
        return ("ist voll" in meldung(s, "ende") or "is full" in meldung(s, "ende")), f"{meldung(s, 'ende')!r}"
    t36 = B.T0.timestamp() + 200
    add("36 „zuletzt voll“ von außen gesetzt: beim Ende als voll gemeldet", 6, c36, rate=0.01,
        ereignisse=[(200, ZULETZT, {"state": ts_text(t36), "attrs": {"timestamp": t36}}, U), (250, MODUS, "Automatik", U)])

    def c37(s):
        return s.st[ZIEL] == "90.0" and anlaesse(s) == ["start", "ende"], f"{s.st[ZIEL]} {anlaesse(s)}"
    add("37 Ziel vom Nutzer geändert: bleibt", 6, c37, rate=0.01, ereignisse=[(200, ZIEL, "90.0", U)])

    def c38(s):
        return s.st[LEISTUNG] == "2000.0", f"{s.st[LEISTUNG]} {schreib(s, LEISTUNG)}"
    add("38 Feinwert Leistung während des Ladens geändert: trotzdem zurück", 12, c38, werte='{"p": 2000}',
        ereignisse=[(200, WERTE, '{"p": 1000}', U)])

    def c39(s):
        return not s.fehlversuche and not s.errors and s.st[EINGRIFF] == "off" and s.st[ZIEL] == "100.0", f"{s.fehlversuche} {s.errors} {s.st[ZIEL]}"
    add("39 Ziel vorher 150 (ungültig): auf die Grenze des Helfers begrenzt (1.x B-264)", 6, c39, ziel=150, rate=0.01,
        ereignisse=[(200, MODUS, "Automatik", U)])

    def c40(s):  # bis 1.x 1.78.1: keine (B-194)
        m = meldung(s, "vorschau")
        return anlaesse(s) == ["vorschau"] and ("sofern Laden & Halten" in m or "provided charge & hold" in m), f"{anlaesse(s)} {m!r}"
    add("40 Vorankündigung mit Vorbehalt, wenn Laden & Halten läuft", 3, c40, halten="on", eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c41(s):
        m = meldung(s, "vorschau")
        return ("seit 21 Tagen" in m or "for 21 days" in m), f"{m!r}"
    add("41 Vorankündigung zählt die Tage bis zur Prüfzeit", 3, c41, zuletzt=20.32, eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c42(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("42 Stufe nicht lesbar: nichts", 3, c42, stufe="unavailable")

    def c43(s):
        m = meldung(s, "start")
        return ("mit 1000 W" in m or "with 1000 W" in m), f"{m!r}"
    add("43 Leistungs-Helfer höchstens 1000 W", 3, c43, leistung_max=1000)

    def c44(s):
        m = meldung(s, "start")
        return ("höchstens 10 h" in m or "at most 10 h" in m), f"{m!r}"
    add("44 Höchstdauer-Helfer höchstens 10 h (gleich der Eingabe)", 3, c44, dauer_max=10)

    # ---- Knöpfe und Link der Push-Meldung (ab Baustein 5) ----
    def zusatz(s, anlass):
        return next((x[5:] for x in s.spur if x[1] == "meldung" and x[2] == anlass), None)

    def c45(s):
        z = zusatz(s, "vorschau")
        ok = (z is not None and len(z) == 2 and z[1] == "/lovelace/steuerung?aks=full#akku" and len(z[0]) == 2
              and z[0][0]["action"].startswith("AKKU_VOLL_AUSSETZEN_") and z[0][0]["title"] in ("Heute nicht", "Not tonight")
              and z[0][1]["action"] == "URI" and z[0][1]["uri"] == z[1])
        return ok, f"{z!r}"
    add("45 Vorankündigung mit Link: „Heute nicht“ und Seite (aks vor #)", 3, c45, soc=60,
        eingaben={"check_time": "18:31:00", "announce_hours": 3, "dashboard_url": "/lovelace/steuerung#akku"})

    def c46(s):
        z = zusatz(s, "vorschau")
        ok = z is not None and len(z) == 2 and z[1] == "" and [k["title"] for k in z[0]] in (["Heute nicht"], ["Not tonight"])
        return ok, f"{z!r}"
    add("46 Vorankündigung ohne Link: nur „Heute nicht“", 3, c46, soc=60, eingaben={"check_time": "18:31:00", "announce_hours": 3})

    def c47(s):
        z = zusatz(s, "start")
        ok = (z is not None and z[1] == "/dash?a=1&aks=full" and [k["action"] for k in z[0]] == ["URI"])
        return ok, f"{z!r}"
    add("47 Start mit Link (?a=1): nur die Seite, &aks=full", 3, c47, eingaben={"dashboard_url": "/dash?a=1"})

    def c48(s):
        return all(len(x) == 5 for x in s.spur if x[1] == "meldung") and anlaesse(s) == ["start"], f"{s.spur!r}"[:300]
    add("48 Start ohne Link: Meldung ohne Knöpfe (wie vorher)", 3, c48)

    # ---- 1.x B-155 (1.70.0): Tage ab dem Start der eigenen Ladung, Sperre nur nach Fehlversuch, „1 Tag“ ----
    P = int(B.T0.timestamp()) + 120  # Prüfzeit 15:32 heute

    def versuch(sek_vor_pruefzeit, voll_danach=None, **kw):
        """Letzter Versuch des Wächters ``sek_vor_pruefzeit`` vor der Prüfzeit; „zuletzt voll“ ``voll_danach`` s danach."""
        v = P - sek_vor_pruefzeit
        welt = {"merker": '{"t":%d}' % v, **kw}
        if voll_danach is not None:
            welt["zuletzt"] = ts_text(v + voll_danach)
        return welt

    def seit_1(m):
        return "seit 1 Tag nicht" in m or ("for 1 day" in m and "for 1 days" not in m)

    def c49(s):
        m = meldung(s, "start")
        return anlaesse(s) == ["start"] and seit_1(m), f"{anlaesse(s)} {m!r} {logs(s)}"
    add("49 alle 1 Tag, eigene Ladung gestern (voll 3 h nach Start): startet", 3, c49, tage=1,
        **versuch(86400, 3 * 3600))

    def c50(s):
        return (not anlaesse(s) and any(("fällig (seit 1 Tag nicht voll)" in m and "weniger als 3 Tagen" in m)
                                        or ("due (not full for 1 day)" in m and "less than 3 days ago" in m) for m in logs(s))), \
            f"{anlaesse(s)} {logs(s)}"
    add("50 alle 1 Tag, gestern Fehlversuch: Sperre greift, „seit 1 Tag“", 3, c50, tage=1, **versuch(86400, -2 * 3600))

    def c51(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("51 alle 1 Tag, durch PV voll vor 12,5 h: nicht fällig", 3, c51, tage=1, zuletzt=ts_text(P - 45000))

    def c52(s):
        m = meldung(s, "start")
        return anlaesse(s) == ["start"] and seit_1(m), f"{anlaesse(s)} {m!r}"
    add("52 voll 12:59 h nach dem Start der Ladung: zählt ab Start, startet („seit 1 Tag“ statt 0)", 3, c52, tage=1,
        **versuch(86400, 46740))

    def c53(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("53 voll 13:01 h nach dem Start der Ladung: zählt ab voll, nicht fällig", 3, c53, tage=1, **versuch(86400, 46860))

    def c54(s):
        m = meldung(s, "erinnerung")
        return (anlaesse(s) == ["erinnerung"] and seit_1(m) and ("(eingestellt: jeden Tag)" in m or "(set: every day)" in m)), \
            f"{m!r}"
    add("54 Nur erinnern, alle 1 Tag: „seit 1 Tag … jeden Tag“", 3, c54, stufe="Nur erinnern", tage=1, zuletzt=1)

    def c55(s):
        m = meldung(s, "start")
        return anlaesse(s) == ["start"] and ("seit 7 Tagen" in m or "for 7 days" in m), f"{anlaesse(s)} {m!r}"
    add("55 alle 7 Tage, Ladeende 3 h nach der Prüfzeit: startet am 7. Tag", 3, c55, tage=7, **versuch(7 * 86400, 3 * 3600))

    def c56(s):
        return anlaesse(s) == ["start"], f"{anlaesse(s)} {logs(s)}"
    add("56 gestern 20 min später geprüft (30 min Spielraum): startet", 3, c56, tage=1, **versuch(86400 - 1200, 3 * 3600))

    def c57(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("57 gestern 40 min später geprüft: noch nicht fällig", 3, c57, tage=1, **versuch(86400 - 2400, 3 * 3600))

    def c58(s):
        return anlaesse(s) == ["start"], f"{anlaesse(s)} {logs(s)}"
    add("58 „zuletzt voll“ 30 s vor dem Versuch: zählt als voll, keine Sperre", 3, c58, tage=1, **versuch(86400, -30))

    def c59(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("59 „zuletzt voll“ 40 s vor dem Versuch, Versuch 20 s zu kurz her: nicht fällig", 3, c59, tage=1,
        **versuch(84600 - 20, -40))

    def c60(s):
        m = meldung(s, "vorschau")
        return anlaesse(s) == ["vorschau"] and seit_1(m), f"{anlaesse(s)} {m!r}"
    add("60 Vorankündigung nach eigener Ladung (voll 11 h vor der Prüfzeit): „seit 1 Tag“", 3, c60, tage=1,
        merker='{"t":%d}' % (P + 3 * 3600 - 86400), zuletzt=ts_text(P + 3 * 3600 - 11 * 3600 - 120),
        eingaben={"check_time": "18:32:00", "announce_hours": 3})

    def c61(s):
        m = meldung(s, "ende")
        return ("frühestens in 1 Tag." in m or "in 1 day at the earliest" in m), f"{m!r}"
    add("61 Neuer Versuch nach 1 Tag: „frühestens in 1 Tag“", 8, c61, rate=0.01, eingaben={"retry_days": 1},
        ereignisse=[(200, ZMAX, "3.72", None)])

    def c62(s):
        return any("weniger als 1 Tag" in m and "Tagen" not in m.split("weniger als")[1] or "less than 1 day ago" in m
                   for m in logs(s)), f"{logs(s)}"
    add("62 Sperre 1 Tag, Fehlversuch vor 23:50 h: „weniger als 1 Tag“", 3, c62, tage=1, eingaben={"retry_days": 1},
        **versuch(86400 - 600, -2 * 3600))

    def c63(s):
        m = meldung(s, "start")
        return anlaesse(s) == ["start"] and ("seit 2 Tagen" in m or "for 2 days" in m), f"{anlaesse(s)} {m!r}"
    add("63 alle 2 Tage, Sperre 3 Tage, voll beim letzten Versuch: startet", 3, c63, tage=2, **versuch(2 * 86400, 3 * 3600))

    # ---- 1.x B-189 (1.74.0): Laden & Halten endet erst kurz nach der Prüfzeit (Sekunde 120) ----
    def gestartet(sek, kwh=None):
        """Startet zur Sekunde ``sek``; der Versuch im Merker zählt ab der Prüfzeit."""
        def c(s):
            m = meldung(s, "start")
            memo = next((x for x in s.spur if x[1] == "dienst" and x[3] == MERKER), None)
            ok = (anlaesse(s) == ["start"] and memo is not None and memo[0] == sek and json.loads(memo[4]["value"])["t"] == P
                  and s.st[MODUS] == "Laden aus Netz" and not any("heute nicht" in x or "not started" in x for x in logs(s))
                  and (kwh is None or f"etwa {kwh} kWh" in m or f"about {kwh} kWh" in m))
            return ok, f"{memo} {m!r} {logs(s)}"
        return c

    def nicht(sek, de, en):
        """Genau ein Eintrag „heute nicht gestartet“ zur Sekunde ``sek`` mit diesem Grund, kein Start."""
        def c(s):
            z = [(x[0], x[3]) for x in s.spur if x[1] == "logbuch"]
            ok = len(z) == 1 and z[0][0] == sek and z[0][1].endswith((": " + de, ": " + en)) and not anlaesse(s) and not schreib(s, ZIEL)
            return ok, f"{z} {anlaesse(s)}"
        return c

    H_AUS = (122, HALTEN, "off", ST)
    add("64 Halten endet 2 s nach der Prüfzeit: startet 6 s danach, Versuch ab der Prüfzeit", 4, gestartet(128), halten="on", ereignisse=[H_AUS])
    add("65 Halten endet 5 s vor der Prüfzeit: startet pünktlich", 4, gestartet(120), halten="on", ereignisse=[(115, HALTEN, "off", ST)])
    add("66 Halten aus, gemerkte Reserve steht noch: wartet auf unter 5", 4, gestartet(156), vorher="20.0",
        ereignisse=[(130, VORHER, "5.0", ST), (150, VORHER, "0.0", ST)])
    add("67 gemerkte Reserve genau 5: wartet", 4, gestartet(136), vorher="5.0", ereignisse=[(130, VORHER, "0.0", ST)])
    add("68 gemerkte Reserve 4.9: startet pünktlich", 4, gestartet(120), vorher="4.9")
    add("69 Halten aus, Entladesperre noch nicht gelöst: wartet auf den Merker", 4, gestartet(146), sperre="on",
        ereignisse=[(140, SPERRE, "off", ST)])
    add("70 Halten endet, dann Reserve, dann Entladesperre: wartet auf alle", 4, gestartet(151), halten="on", vorher="10.0", sperre="on",
        ereignisse=[H_AUS, (135, VORHER, "0.0", ST), (145, SPERRE, "off", ST)])
    # beim Warten lädt Laden & Halten noch: Der Ladestand steigt um 9 Punkte, die Meldung nennt den Rest danach (4,0 statt 5,1 kWh)
    add("71 Laden & Halten lädt noch aus dem Netz: wartet auch auf „Automatik“, Ladestand danach neu", 6, gestartet(196, "4.0"),
        halten="on", modus="Laden aus Netz", soc=60, ereignisse=[(180, HALTEN, "off", ST), (190, MODUS, "Automatik", ST)])
    add("72 Halten bleibt an: nach 5 Minuten und 6 s „läuft“", 8, nicht(426, "Laden & Halten läuft", "charge & hold is running"), halten="on")
    add("73 gemerkte Reserve bleibt stehen: nach 5 Minuten trotzdem gestartet", 8, gestartet(426), vorher="20.0")
    add("74 lädt nach 5 Minuten immer noch aus dem Netz: Akku-Modus", 8,
        nicht(426, "Akku-Modus „Laden aus Netz“", "battery mode “Charge from grid”"), halten="on", modus="Laden aus Netz", soc=60, rate=0.01,
        ereignisse=[H_AUS])
    add("75 Halten in den 6 s wieder an: „läuft“", 4, nicht(128, "Laden & Halten läuft", "charge & hold is running"), halten="on",
        ereignisse=[H_AUS, (126, HALTEN, "on", U)])
    add("76 Stufe beim Warten auf „Aus“: nicht gestartet, Stufe „Aus“", 4, nicht(128, "Stufe „Aus“", "stage “Off”"), halten="on",
        ereignisse=[(121, STUFE, "Aus", U), H_AUS])
    add("77 Stufe beim Warten nicht mehr lesbar: Stufe „unavailable“", 4, nicht(128, "Stufe „unavailable“", "stage “unavailable”"),
        halten="on", ereignisse=[(121, STUFE, "unavailable", None), H_AUS])

    def c78(s):
        return anlaesse(s) == ["erinnerung"] and not schreib(s, ZIEL) and s.spur[0][0] == 128, f"{s.spur}"
    add("78 Stufe beim Warten auf „Nur erinnern“: erinnert danach", 4, c78, halten="on",
        ereignisse=[(121, STUFE, "Nur erinnern", U), H_AUS])

    def c79(s):
        return (not anlaesse(s) and len(logs(s)) == 1 and s.spur[0][0] == 128
                and ("ausgesetzt bis 09.12. 18:30" in logs(s)[0] or "skipped until 09 Dec 18:30" in logs(s)[0])), f"{s.spur}"
    t79 = B.T0.timestamp() + 3 * 3600
    add("79 beim Warten ausgesetzt: nur ins Logbuch", 4, c79, halten="on",
        ereignisse=[(121, AUSSETZEN, {"state": ts_text(t79), "attrs": {"timestamp": t79}}, U), H_AUS])
    add("80 beim Warten springt der Eingriff an: „läuft schon“", 4, nicht(128, "läuft schon", "already running"), halten="on",
        ereignisse=[(121, EINGRIFF, "on", U), H_AUS])
    add("81 beim Warten auf „Entladen“: nach 5 Minuten Akku-Modus", 8,
        nicht(426, "Akku-Modus „Entladen“", "battery mode “Discharge”"), halten="on", ereignisse=[(121, MODUS, "Entladen", U), H_AUS])

    # gerade voll: „zuletzt voll“ zur Sekunde 128 (nicht erst durch den Auslöser nach 2 min – der Ladestand fällt vorher wieder)
    def c82(s):
        z = [(x[0], x[3]) for x in s.spur if x[1] == "logbuch"]
        zv = [(x[0], x[4]["timestamp"]) for x in s.spur if x[1] == "dienst" and x[3] == ZULETZT]
        return (not anlaesse(s) and not schreib(s, ZIEL) and zv == [(128, P + 8)] and s.spur[0][1] == "dienst" and len(z) == 1
                and z[0][0] == 128 and z[0][1].endswith((": Akku ist gerade voll", ": the battery is full right now"))), f"{s.spur}"
    add("82 nach dem Warten gerade voll: merken, nicht starten", 6, c82, halten="on",
        ereignisse=[(100, SOC, "100", None), H_AUS, (190, SOC, "99", None)])

    def c83(s):
        return anlaesse(s)[:1] == ["start"] and s.spur[0][0] == 120, f"{s.spur[:2]}"
    add("83 zur Prüfzeit voll, ohne Warten: startet wie bisher", 3, c83, ereignisse=[(60, SOC, "100", None)])

    def c84(s):
        zv = [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZULETZT]
        return zv == [426] and any(m.endswith((": Laden & Halten läuft", ": charge & hold is running")) for m in logs(s)), f"{s.spur}"
    add("84 Halten bleibt an und gerade voll: merken, Grund „Laden & Halten läuft“", 9, c84, halten="on",
        ereignisse=[(400, SOC, "100", None), (450, SOC, "99", None)])

    # kein Warten, wenn ohnehin nicht gestartet wird
    add("85 anderer Akku-Modus und Halten an: sofort", 3, nicht(120, "Akku-Modus „Entladen“", "battery mode “Discharge”"), modus="Entladen",
        halten="on")
    add("86 „Laden aus Netz“ von Hand, ohne Halten: sofort", 3,
        nicht(120, "Akku-Modus „Laden aus Netz“", "battery mode “Charge from grid”"), modus="Laden aus Netz", soc=60, rate=0.01)
    add("87 läuft schon und Halten an: sofort", 3, nicht(120, "läuft schon", "already running"), eingriff="on", halten="on")
    add("88 Sperre „Neuer Versuch“ und Halten an: sofort, Grund Halten", 3,
        nicht(120, "Laden & Halten läuft", "charge & hold is running"), halten="on", merker='{"t":%d}' % int(vor_tagen(1)))
    add("89 Sperre „Neuer Versuch“ und gemerkte Reserve: sofort, Grund Versuch", 3,
        nicht(120, "letzter Versuch vor weniger als 3 Tagen", "last attempt less than 3 days ago"), vorher="20.0",
        merker='{"t":%d}' % int(vor_tagen(1)))

    def c90(s):
        return len(s.spur) == 1 and s.spur[0][0] == 120 and s.spur[0][1] == "logbuch" and ("ausgesetzt" in logs(s)[0] or "skipped" in logs(s)[0]), \
            f"{s.spur}"
    add("90 ausgesetzt und Halten an: sofort", 3, c90, halten="on", aussetzen=84600)

    def c91(s):
        return anlaesse(s) == ["erinnerung"] and s.spur[0][0] == 120, f"{s.spur}"
    add("91 Nur erinnern und Halten an: sofort", 3, c91, halten="on", stufe="Nur erinnern")

    def c92(s):
        return len(logs(s)) == 1 and s.spur[0][0] == 128 and ("(seit 20 Tagen" in logs(s)[0] or "for 20 days" in logs(s)[0]), f"{s.spur}"
    add("92 schon voll, Halten endet: Tage wie zur Prüfzeit, Grund „gerade voll“, danach der Auslöser „voll“", 4, c92, halten="on", soc=100,
        ereignisse=[H_AUS])

    # ---- Was nicht der Wächter lädt, fasst er nicht an ----
    def c93(s):
        return ([x[3] for x in s.spur] == [ZULETZT] and s.st[MODUS] == "Laden aus Netz" and s.st[LEISTUNG] == "2000.0"), f"Spur {s.spur}"
    add("93 Netzladen von Hand: Zelle hoch, über der Abbruchspannung, voll – nur merken", 8, c93, zuletzt=2, modus="Laden aus Netz",
        steuerung=False, ereignisse=[(30, ZMAX, "3.72", None)])

    def ohne_vorschau(s):
        return not anlaesse(s), f"{anlaesse(s)}"
    for nr, was, kw in ((94, "die Stufe auf „Nur erinnern“ steht", {"stufe": "Nur erinnern"}),
                        (95, "ein anderer Akku-Modus gewählt ist", {"modus": "Entladen"}),
                        (96, "der Eingriff noch an ist", {"eingriff": "on"})):
        add(f"{nr} keine Vorankündigung, wenn {was}", 3, ohne_vorschau, **kw, eingaben={"check_time": "18:31:00", "announce_hours": 3})

    # ---- 1.x B-164 (1.78.0): Die Akku-Steuerung endet bei 100 % des Wechselrichters, das BMS zeigt sie erst später ----
    def enden(s):  # [(Sekunde, „voll“/„nicht“/„offen“/„war“/„unlesbar“/„dann“, Ladestand in der Meldung)]
        def art(m):  # offen = nicht bekannt, ob das BMS noch 100 % gemeldet hat; war = war voll, ist es aber nicht mehr (B-229)
            # unlesbar = Ladestand noch immer nicht lesbar; dann = am Ende nicht lesbar, jetzt schon (B-233)
            return ("unlesbar" if "ist nicht lesbar" in m or "cannot be read" in m
                    else "dann" if "war dabei nicht lesbar" in m or "could not be read" in m
                    else "nicht" if "ohne 100 %" in m or "without reaching" in m else "offen" if "nicht bekannt" in m or "not known" in m
                    else "war" if "Der Akku war voll" in m or "The battery was full" in m else "voll")
        return [(x[0], art(x[4]),
                 next((z for z in ("89", "94", "95", "96", "97", "98", "99", "100") if f" {z} %" in x[4].replace("(", " ").replace(
                     "ohne 100 %", "").replace("reaching 100 %", "").replace("noch 100 %", "").replace("dazwischen 100 %", "").replace("report 100 %", "").replace("reported 100 %", "")), "?")) for x in s.spur if x[1] == "meldung" and x[2] == "ende"]

    def c_ende(*soll, voll=None, frei=10, danach=()):
        """Meldungen ``soll``; „zuletzt voll“ gesetzt zur Sekunde ``voll`` (None = nie); aufgeräumt zur Sekunde ``frei``."""
        def c(s):
            zv = [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZULETZT]
            weg = {}  # beim ersten Mal (die offene Meldung nimmt der Text-Merker am Ende wieder heraus)
            for x in s.spur:
                if x[1] == "dienst" and x[3] in (ZIEL, LEISTUNG, DAUER, MERKER, EINGRIFF):
                    weg.setdefault(x[3], x[0])
            werte = (s.st[ZIEL], s.st[LEISTUNG], s.st[DAUER], s.st[EINGRIFF], s.st[MODUS])
            return (enden(s) == list(soll) and zv == ([] if voll is None else [voll]) and set(weg.values()) == {frei} and len(weg) == 5
                    and list(json.loads(s.st[MERKER])) == ["t"] and werte == (tuple(danach) or ("80.0", "2000.0", "2.0", "off", "Automatik"))), \
                f"{enden(s)}, zuletzt voll {zv}, aufgeräumt {weg}, {werte}"
        return c
    LAEDT = dict(modus="Laden aus Netz", eingriff="on", ziel=100, leistung=1500, dauer=10, rate=0, steuerung=False,
                 merker=json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": int(B.T0.timestamp()) - 7200, "ps": 1500.0, "ds": 10.0}),
                 eingaben={"check_time": "03:00:00"})
    FERTIG = (10, MODUS, "Automatik", ST)  # die Akku-Steuerung endet (kein Benutzer)

    def spaeter(*ereignisse, soc=98, **kw):
        return {**LAEDT, "soc": soc, "ereignisse": [FERTIG, *ereignisse], **kw}
    for i, d in enumerate((1, 19, 179, 180)):
        add(f"97{'abcd'[i]} BMS erst {d} s nach dem Ende bei 100 %: eine Meldung, „voll“", 9, c_ende((10 + d, "voll", "100"), voll=10 + d),
            **spaeter((10 + d, SOC, "100", None), (70 + d, SOC, "99", None)))
    add("98 BMS steigt in Schritten, der Sensor fällt kurz aus: „voll“", 9, c_ende((150, "voll", "100"), voll=150),
        **spaeter((50, SOC, "98", None), (100, SOC, "99", None), (110, SOC, "unavailable", None), (150, SOC, "100", None),
                  (200, SOC, "99", None), soc=97))
    add("99 nach 3 Minuten noch 99 %: Meldung mit dem Ladestand von dann", 9, c_ende((190, "nicht", "99")), **spaeter((90, SOC, "99", None)))
    add("99b 100 % erst nach 200 s: gemeldet ist schon, „zuletzt voll“ setzt der Auslöser „voll“", 9, c_ende((190, "nicht", "98"), voll=330),
        **spaeter((210, SOC, "100", None)))
    add("100 Benutzer beendet bei 98 %: gleich melden", 9, c_ende((10, "nicht", "98")),
        **{**LAEDT, "soc": 98, "ereignisse": [(10, MODUS, "Automatik", U)]})
    add("100b Benutzer wählt bei 98 % „Entladen“: gleich melden", 9, c_ende((10, "nicht", "98"), danach=("80.0", "2000.0", "2.0", "off", "Entladen")),
        **{**LAEDT, "soc": 98, "ereignisse": [(10, MODUS, "Entladen", U)]})
    add("100c Benutzer beendet, BMS schon voll", 1, c_ende((10, "voll", "100"), voll=10),
        **{**LAEDT, "soc": 98, "ereignisse": [(10, SOC, "100", None), (10, MODUS, "Automatik", U)]})
    add("101 bei 94 %: gleich melden", 9, c_ende((10, "nicht", "94")), **spaeter(soc=94))
    add("101b bei 95 %: 3 Minuten warten", 9, c_ende((190, "nicht", "95")), **spaeter(soc=95))
    # bis 1.x 1.78.1: gleich gemeldet, „Ladestand unknown“ (B-233)
    add("101c Ladestand nicht lesbar: aufgeräumt, aber noch keine Meldung", 9, lambda s: (
        not enden(s) and s.st[EINGRIFF] == "off" and s.st[ZIEL] == "80.0" and list(json.loads(s.st[MERKER])) == ["t", "w", "c"],
        f"{enden(s)} {s.st[MERKER]}"), **spaeter(soc="unknown"))
    add("101d „Voll ab“ 95 %: bei 90 % warten", 9, c_ende((41, "voll", "96"), voll=41),
        **spaeter((41, SOC, "96", None), (100, SOC, "94", None), soc=90, eingaben={"check_time": "03:00:00", "full_soc": 95}))
    add("101e „Voll ab“ 95 %: bei 89 % nicht", 9, c_ende((10, "nicht", "89")), **spaeter(soc=89, eingaben={"check_time": "03:00:00", "full_soc": 95}))
    add("102 BMS vor dem Wechselrichter voll: „voll“ beendet, eine Meldung", 9, c_ende((126, "voll", "100"), voll=126, frei=126),
        **{**LAEDT, "soc": 99, "rate": 0.1})
    add("103 über der Abbruchspannung bei 97 %, danach 100 %: wartet, „voll“", 9, c_ende((91, "voll", "100"), voll=91, frei=70),
        **{**LAEDT, "soc": 97, "ereignisse": [(10, ZMAX, "3.72", None), (91, SOC, "100", None), (150, SOC, "99", None)]})
    # Die Zelle entspannt sich ohne Ladestrom: In der Meldung steht die Spannung vom Ende, nicht die 3 Minuten danach
    def c_zelle(s):
        txt = [x[4] for x in s.spur if x[1] == "meldung" and x[2] == "ende"]
        return c_ende((250, "nicht", "97"), frei=70)(s)[0] and "3.72 V" in txt[0] and "3.41" not in txt[0], f"{enden(s)} {txt}"
    add("103a über der Abbruchspannung, wird nicht voll: die Meldung nennt die Zelle vom Abbruch", 9, c_zelle,
        **{**LAEDT, "soc": 97, "ereignisse": [(10, ZMAX, "3.72", None), (80, ZMAX, "3.62", None), (130, ZMAX, "3.48", None), (190, ZMAX, "3.41", None)]})
    add("103b schon als voll gemerkt, die Anzeige steht wieder bei 99 %: gleich melden", 9, c_ende((10, "voll", "99")),
        **spaeter(soc=99, zuletzt=ts_text(B.T0.timestamp() - 600)))
    # während des Wartens
    add("104 Benutzer lädt neu (Ziel 90): bleibt unberührt", 12, c_ende((100, "voll", "100"), voll=100, danach=("90.0", "2000.0", "2.0", "off", "Laden aus Netz")),
        **spaeter((20, ZIEL, "90.0", U), (21, MODUS, "Laden aus Netz", U), (100, SOC, "100", None), (150, SOC, "99", None)))
    add("105 Prüfzeit fällt ins Warten: kein zweites Vollladen", 9, c_ende((130, "voll", "100"), voll=130),
        **spaeter((130, SOC, "100", None), (200, SOC, "99", None), eingaben={}))
    add("105b … auch nicht, wenn es bei 98 % bleibt", 9, lambda s: (c_ende((190, "nicht", "98"))(s)[0] and len(logs(s)) == 1, f"{enden(s)} {logs(s)}"),
        **spaeter(eingaben={}))
    # Neustart: Aufgeräumt ist schon, die Meldung kommt danach (1.x B-229, 1.78.1)
    add("106 Neustart während des Wartens: Meldung danach", 9, lambda s: (
        enden(s) == [(75, "voll", "100")] and [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZULETZT] == [75, 195]
        and json.loads(s.st[MERKER]).keys() == {"t"}, f"{s.spur}"), **spaeter((75, SOC, "100", None)), ha_aus=[(40, 60)])
    add("107 Ende, während Home Assistant aus ist: wartet beim Start ebenso", 9, c_ende((80, "voll", "100"), voll=80, frei=60),
        **spaeter((80, SOC, "100", None), (150, SOC, "99", None)), ha_aus=[(5, 60)])
    add("107b … auch wenn ein Benutzer beendet hat (beim Start nicht zu erkennen)", 9, c_ende((80, "voll", "100"), voll=80, frei=60),
        **{**LAEDT, "soc": 98, "ereignisse": [(10, MODUS, "Automatik", U), (80, SOC, "100", None), (150, SOC, "99", None)]}, ha_aus=[(5, 60)])

    # ---- 1.x B-229 (1.78.1): Neustart oder Neuladen unterbricht das Warten – die Meldung wird nachgeholt ----
    def c_nach(*soll, voll=(), offen=None, zelle=None, anders=()):
        """Meldungen ``soll``; „zuletzt voll“ gesetzt in den Sekunden ``voll``; ``offen`` = „w“ steht am Ende noch im Text-Merker."""
        def c(s):
            zv = [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZULETZT]
            txt = [x[4] for x in s.spur if x[1] == "meldung" and x[2] == "ende"]
            fremd = [x for x in s.spur if x[1] == "dienst" and x[3] in (ZIEL, LEISTUNG, DAUER, MODUS) and x[0] > 10]
            werte = (s.st[ZIEL], s.st[LEISTUNG], s.st[DAUER], s.st[EINGRIFF], s.st[MODUS])
            return (enden(s) == list(soll) and zv == list(voll) and ("w" in json.loads(s.st[MERKER])) == bool(offen) and not fremd
                    and all(zelle in x for x in txt if zelle) and werte == (tuple(anders) or ("80.0", "2000.0", "2.0", "off", "Automatik"))), \
                f"{enden(s)} {txt}, zuletzt voll {zv}, Merker {s.st[MERKER]}, {werte}, danach geschrieben {fremd}"
        return c
    ZELLE = ((9, ZMAX, "3.512", None), (14, ZMAX, "3.41", None))
    add("108 Neustart, BMS wird nicht voll: eine Meldung mit den Werten vom Ende", 9, c_nach((240, "offen", "98"), zelle="3.512 V"),
        **spaeter(*ZELLE, (45, SOC, "97", None)), ha_aus=[(40, 60)])
    add("108b zweimal neu gestartet: trotzdem nur eine", 12, c_nach((330, "offen", "98"), zelle="3.512 V"), **spaeter(*ZELLE),
        ha_aus=[(40, 60), (100, 150)])
    add("108c Sensor nach dem Start noch weg, kommt mit 100 %", 9, c_nach((90, "voll", "100"), voll=(90,)),
        **spaeter((41, SOC, "unavailable", None), (90, SOC, "100", None), (150, SOC, "99", None)), ha_aus=[(40, 60)])
    add("108d Sensor bleibt 4 Minuten weg: erst der nächste Takt meldet", 13, c_nach((600, "voll", "100"), voll=(420,)),
        **spaeter((41, SOC, "unavailable", None), (300, SOC, "100", None)), ha_aus=[(40, 60)])
    add("108e Sensor kommt nicht wieder: keine Meldung, sie bleibt offen", 13, c_nach(offen=True),
        **spaeter((41, SOC, "unavailable", None)), ha_aus=[(40, 60)])
    add("108f ohne Neustart, Sensor fällt aus: nach 3 Minuten mit dem Stand vom Ende", 9, c_ende((190, "nicht", "98")),
        **spaeter((20, SOC, "unavailable", None)))

    def rest(alter, soc=98, neustart=(), ereignisse=(), **kw):
        """Meldung offen, das Laden endete ``alter`` Sekunden vor dem Start der Welt; der erste Takt kommt nach 600 s."""
        e = int(B.T0.timestamp()) - alter
        return {"soc": soc, "rate": 0, "steuerung": False, "neustart": list(neustart), "ereignisse": list(ereignisse),
                "eingaben": {"check_time": "03:00:00"},
                "merker": kw.pop("merker", json.dumps({"t": e - 7200, "w": e, "s": 98, "c": "3.512 V"})), **kw}
    add("109 nur neu geladen (kein Start): der Takt holt nach und wartet noch einmal", 15, c_nach((780, "offen", "98"), zelle="3.512 V"),
        **rest(60, soc=97))
    add("109b … BMS wird dabei voll", 15, c_nach((650, "voll", "100"), voll=(650,)),
        **rest(60, ereignisse=[(650, SOC, "100", None), (700, SOC, "99", None)]))
    add("109c … BMS war inzwischen voll, die Anzeige steht wieder bei 99 %", 15, c_nach((600, "war", "?"), voll=(130,)),
        **rest(60, ereignisse=[(10, SOC, "100", None), (300, SOC, "99", None)]))
    add("109d … BMS ist noch voll", 15, c_nach((600, "voll", "100"), voll=(130,)), **rest(60, ereignisse=[(10, SOC, "100", None)]))
    add("109e das Ende ist 899 s her: noch einmal warten", 15, c_nach((780, "offen", "98")), **rest(299))
    add("109f 900 s: gleich melden", 15, c_nach((600, "offen", "98")), **rest(300))
    add("109g nach 5 Stunden beim Start: gleich melden, mit dem Ladestand vom Ende", 9, c_nach((30, "offen", "98"), zelle="3.512 V"),
        **rest(5 * 3600, soc=60, neustart=[30]))
    add("109h 16 Minuten her, Sensor noch weg: nicht urteilen, der nächste Takt meldet", 22, c_nach((1200, "offen", "98")),
        **rest(360, soc="unknown", ereignisse=[(700, SOC, "95", None)]))
    add("109i Neustart kurz nach dem Ende, Sensor weg: wartet, bleibt offen, dann der Takt", 13, c_nach((600, "voll", "100"), voll=(430,)),
        **rest(60, soc="unknown", neustart=[30], ereignisse=[(310, SOC, "100", None)]))
    add("109j 12 Stunden her: gerade noch melden", 12, c_nach((600, "offen", "98")), **rest(43200 - 600, soc=60))
    add("109k länger her: nur aufräumen", 12, c_nach(), **rest(43201 - 600, soc=60))
    add("109l … auch wenn der Ladestand nicht lesbar ist", 12, c_nach(), **rest(43201 - 600, soc="unknown"))
    add("109m … und auch, wenn der Akku voll ist: „zuletzt voll“ gemerkt, keine Meldung", 12, c_nach(voll=(121,)), **rest(43201 - 600, soc=100))
    add("109n keine offene Meldung: Start und Takt melden nichts", 12, lambda s: (not s.spur, f"{s.spur}"),
        **rest(60, soc=60, neustart=[30], merker=json.dumps({"t": int(B.T0.timestamp()) - 9000})))
    add("109o Benutzer lädt inzwischen selbst: Meldung ja, sonst nichts anfassen", 9,
        c_nach((30, "offen", "98"), anders=("90.0", "3000.0", "4.0", "off", "Laden aus Netz")),
        **rest(4000, soc=60, neustart=[30], modus="Laden aus Netz", ziel=90, leistung=3000, dauer=4))
    # bis 1.x 1.78.1: „Beendet bei 97 % (höchste Zelle –)“ (B-233)
    add("109p Text-Merker ohne Ladestand und Zelle: war nicht lesbar, Ladestand von jetzt", 9, c_nach((30, "dann", "97")),
        **rest(4000, soc=97, neustart=[30], merker=json.dumps({"t": int(B.T0.timestamp()) - 9000, "w": int(B.T0.timestamp()) - 4000})))
    add("109r Ladestand mit Kommastelle: unverändert in der Meldung", 9, c_nach((30, "offen", "?"), zelle=" 98.5 % "),
        **rest(4000, soc=60, neustart=[30], merker=json.dumps({"t": int(B.T0.timestamp()) - 9000, "w": int(B.T0.timestamp()) - 4000, "s": 98.5, "c": "3.5 V"})))
    add("109s Absturz genau zwischen Text-Merker und Eingriff-Schalter: räumt beim Start fertig auf, wie ein neues Ende", 9,
        c_nach((210, "nicht", "98")), **rest(60, neustart=[30], eingriff="on"))
    add("109q zur Prüfzeit fällig: der neue Start räumt die alte offene Meldung weg", 9, lambda s: (
        anlaesse(s) == ["start"] and set(json.loads(s.st[MERKER])) == {"z", "p", "d", "t", "ps", "ds", "r"}, f"{anlaesse(s)} {s.st[MERKER]}"),
        **{**rest(5 * 86400, soc=60), "eingaben": {}})

    # ---- 1.x B-233 (1.79.0): Ladestand am Ende des Ladens nicht lesbar – warten statt „Ladestand unavailable“ melden ----
    def c_ohne(*soll, merk="twc", text=(), stelle=0, **kw):
        """Wie ``c_ende``; ``merk`` = Schlüssel im Text-Merker beim Aufräumen, ``text`` = einer davon steht in der Meldung."""
        def c(s):
            ok, was = c_ende(*soll, **kw)(s)
            erst = json.loads(schreib(s, MERKER)[stelle])
            m = meldung(s, "ende")
            return (ok and "".join(erst) == merk and (not text or any(x in m for x in text)) and "–" not in m.split(".")[0]
                    and not any(x in m for x in ("unknown", "unavailable", "None"))), f"{was}, gemerkt {erst}, {m!r}"
        return c

    def unlesbar(*ereignisse, **kw):  # die Akku-Steuerung endet zur Sekunde 10, der Ladestand fehlt schon vorher
        return spaeter(*ereignisse, **{"soc": "unknown", **kw})
    add("110 Ladestand am Ende nicht lesbar, nach 30 s bei 100 %: „voll“", 9, c_ohne((40, "voll", "100"), voll=40),
        **unlesbar((40, SOC, "100", None), (90, SOC, "99", None)))
    add("110b … nach 30 s bei 98 %: nach 3 Minuten „ohne 100 %“", 9, c_ohne((190, "nicht", "98"), text=("98 %, höchste Zelle 3.35 V)", "98 %, highest cell 3.35 V)")),
        **unlesbar((40, SOC, "98", None)))
    add("110c … nach 30 s bei 60 %: ebenso", 9, c_ohne((190, "nicht", "?"), text=("Ladestand 60 %", "charge 60 %")), **unlesbar((40, SOC, "60", None)))
    add("110d … nach 8 Minuten bei 100 %: der nächste Takt meldet „voll“", 13, c_ohne((600, "voll", "100"), voll=600),
        **unlesbar((490, SOC, "100", None), (605, SOC, "99", None)))
    add("110e … nach 8 Minuten bei 97 %: der Takt wartet noch einmal, dann der Ladestand von jetzt", 15,
        c_ohne((780, "dann", "97"), text=("in 3 Tagen", "in 3 days")), **unlesbar((490, SOC, "97", None)))
    add("110f … nach 25 Minuten bei 97 %: gleich mit dem nächsten Takt", 32, c_ohne((1800, "dann", "97")), **unlesbar((1500, SOC, "97", None)))
    add("110g … kommt nicht wieder: nach einer halben Stunde ohne ihn, einmal", 62, c_ohne((2400, "unlesbar", "?"), text=("in 3 Tagen", "in 3 days")), **unlesbar())
    add("110h … kommt im Warten nur kurz: bleibt offen, der Takt meldet den Stand von dann", 22, c_ohne((1200, "dann", "96")),
        **unlesbar((50, SOC, "98", None), (150, SOC, "unavailable", None), (1000, SOC, "96", None)))
    add("110i … höchste Zelle auch nicht lesbar: ohne sie gemerkt, die Klammer entfällt", 9, c_ohne((190, "nicht", "98"), merk="tw", text=("(Ladestand 98 %).", "(state of charge 98 %).")),
        **unlesbar((40, SOC, "98", None), zelle="unavailable"))
    add("110j nur die höchste Zelle nicht lesbar: ohne sie melden", 9, c_ohne((190, "nicht", "98"), merk="tws", text=("(Ladestand 98 %).", "(state of charge 98 %).")),
        **spaeter(zelle="unknown"))
    add("110k … und Neustart im Warten: „Beendet bei 98 %“ ohne Zelle", 9, lambda s: (
        enden(s) == [(240, "offen", "98")] and meldung(s, "ende").startswith(("Beendet bei 98 %. ", "Ended at 98 %. ")), f"{meldung(s, 'ende')!r}"),
        **spaeter(zelle="unavailable"), ha_aus=[(40, 60)])
    add("110l Benutzer beendet, Ladestand nicht lesbar: gleich melden, nicht bekannt, ob voll", 9, c_ohne((10, "unlesbar", "?"), merk="t"),
        **{**LAEDT, "soc": "unknown", "ereignisse": [(10, MODUS, "Automatik", U)]})
    # 1.x nennt hier „( %)“: schon als voll gemerkt, der Ladestand aber gerade nicht lesbar
    add("110m schon als voll gemerkt, Ladestand nicht lesbar: gleich „voll“, ohne Zahl", 9, c_ohne((10, "voll", "?"), merk="t"),
        **unlesbar(zuletzt=ts_text(B.T0.timestamp() - 600)))
    add("110n über der Abbruchspannung, Ladestand nicht lesbar: wartet, die Zelle vom Abbruch", 9,
        c_ohne((250, "nicht", "97"), stelle=1, frei=70, text=("höchste Zelle 3.72 V)", "highest cell 3.72 V)")),
        **{**LAEDT, "soc": "unknown", "ereignisse": [(10, ZMAX, "3.72", None), (100, ZMAX, "3.41", None), (130, SOC, "97", None)]})
    add("110o Ende, während Home Assistant aus ist, Sensor beim Start noch weg: wartet", 9, c_ohne((80, "voll", "100"), voll=80, frei=60),
        **unlesbar((80, SOC, "100", None), (150, SOC, "99", None)), ha_aus=[(5, 60)])
    add("110p Neustart im Warten: der Start wartet weiter", 9, c_ohne((90, "voll", "100"), voll=90),
        **unlesbar((90, SOC, "100", None), (150, SOC, "99", None)), ha_aus=[(40, 60)])
    # Takt und Prüfzeit warten in der Schlange hinter dem Warten auf den Ladestand
    IM_TAKT = {**LAEDT, "soc": "unknown"}
    add("110q der Takt fällt ins Warten: danach gleich noch einmal warten, 100 % dabei – eine Meldung", 15, c_ohne((700, "voll", "100"), voll=700, frei=500),
        **{**IM_TAKT, "ereignisse": [(500, MODUS, "Automatik", ST), (700, SOC, "100", None), (750, SOC, "99", None)]})
    add("110r … er kommt nicht wieder: eine Meldung", 42, c_ohne((2400, "unlesbar", "?"), frei=500),
        **{**IM_TAKT, "ereignisse": [(500, MODUS, "Automatik", ST)]})
    add("110s Prüfzeit fällt ins Warten: kein zweites Vollladen", 15, lambda s: (
        c_ohne((780, "dann", "98"))(s)[0] and anlaesse(s) == ["ende"] and len(logs(s)) == 1, f"{enden(s)} {logs(s)}"),
        **unlesbar((300, SOC, "98", None), eingaben={}))

    def ohne_s(alter, soc="unknown", **kw):
        """Offene Meldung ohne Ladestand („s“ fehlt), das Laden endete ``alter`` Sekunden vor dem Start der Welt."""
        e = int(B.T0.timestamp()) - alter
        return rest(alter, soc=soc, merker=kw.pop("merker", json.dumps({"t": e - 7200, "w": e, "c": "3.512 V"})), **kw)
    add("111 nach genau 30 Minuten (Sensor seit genau 10 Minuten weg): melden", 22, c_nach((600, "unlesbar", "?")), **ohne_s(1200))
    add("111b 1 s früher: erst der nächste Takt", 22, c_nach((1200, "unlesbar", "?")), **ohne_s(1199))
    add("111c Sensor erst seit 9:59 min weg: erst der nächste Takt", 22, c_nach((1200, "unlesbar", "?")),
        **ohne_s(2400, soc=97, ereignisse=[(1, SOC, "unavailable", None)]))
    add("111d Neustart nach 40 Minuten, Sensor noch weg, dann 96 %: nicht gleich „nicht lesbar“", 12, c_nach((600, "dann", "96")),
        **ohne_s(2400, neustart=[30], ereignisse=[(40, SOC, "96", None)]))
    add("111e … dann 100 %: „voll“", 12, c_nach((600, "voll", "100"), voll=(160,)), **ohne_s(2400, neustart=[30], ereignisse=[(40, SOC, "100", None)]))
    add("111f den Sensor gibt es nicht mehr: gleich beim Start melden", 12, c_nach((30, "unlesbar", "?")), **ohne_s(2400, neustart=[30], ohne=[SOC]))
    add("111g … vor Ablauf der 30 Minuten nicht", 12, c_nach(offen=True), **ohne_s(1000, neustart=[30], ohne=[SOC]))
    add("111h mehr als 12 Stunden her: nur aufräumen", 12, c_nach(), **ohne_s(43201 - 600))
    add("111i genau 12 Stunden her: gerade noch melden", 12, c_nach((600, "unlesbar", "?")), **ohne_s(43200 - 600))
    add("111j Ladestand vom Ende bekannt: auch nach 30 Minuten weiter warten", 22, c_nach(offen=True), **rest(2400, soc="unknown"))
    add("111k … dann der Ladestand vom Ende, nicht der von jetzt", 22, c_nach((1200, "offen", "98"), zelle="3.512 V"),
        **rest(2400, soc="unknown", ereignisse=[(700, SOC, "96", None)]))
    add("111l inzwischen als voll gemerkt, Ladestand weg: „war voll“", 12, c_nach((600, "war", "?")), **ohne_s(2400, zuletzt=ts_text(B.T0.timestamp() - 3000)))
    add("111m nur neu geladen: der Takt wartet noch einmal, „s“ fehlt weiter", 15, lambda s: (
        c_nach((780, "dann", "97"))(s)[0] and [list(json.loads(x)) for x in schreib(s, MERKER)] == [["t", "w", "c"], ["t"]], f"{enden(s)} {schreib(s, MERKER)}"),
        **ohne_s(60, soc=97))
    add("111n „s“ ist keine Zahl: gilt als nicht lesbar", 15, lambda s: (
        c_nach((780, "dann", "97"))(s)[0] and [list(json.loads(x)) for x in schreib(s, MERKER)] == [["t", "w", "c"], ["t"]], f"{enden(s)} {schreib(s, MERKER)}"),
        **ohne_s(60, soc=97, merker=json.dumps({"t": int(B.T0.timestamp()) - 9000, "w": int(B.T0.timestamp()) - 60, "s": "unavailable", "c": "3.5 V"})))
    add("111o Benutzer lädt inzwischen selbst: Meldung ja, sonst nichts anfassen", 12,
        c_nach((600, "unlesbar", "?"), anders=("90.0", "3000.0", "4.0", "off", "Laden aus Netz")),
        **ohne_s(2400, modus="Laden aus Netz", ziel=90, leistung=3000, dauer=4))
    add("111p höchste Zelle am Ende nicht lesbar, jetzt schon: die Klammer entfällt trotzdem", 9, lambda s: (
        c_nach((30, "offen", "98"))(s)[0] and "3.35" not in meldung(s, "ende"), f"{meldung(s, 'ende')!r}"),
        **rest(4000, neustart=[30], merker=json.dumps({"t": int(B.T0.timestamp()) - 9000, "w": int(B.T0.timestamp()) - 4000, "s": 98, "c": "–"}, ensure_ascii=False)))  # so schrieb es 1.79.3
    add("111q … dasselbe ohne „c“ im Text-Merker", 9, lambda s: (
        c_nach((30, "offen", "98"))(s)[0] and "3.35" not in meldung(s, "ende"), f"{meldung(s, 'ende')!r}"),
        **rest(4000, neustart=[30], merker=json.dumps({"t": int(B.T0.timestamp()) - 9000, "w": int(B.T0.timestamp()) - 4000, "s": 98})))
    add("111r … umgekehrt: die Zelle vom Ende steht in der Meldung", 9, c_nach((30, "offen", "98"), zelle="3.512 V"),
        **rest(4000, neustart=[30], zelle="unavailable"))

    # ---- 1.x B-194 (1.79.0): Vorankündigung auch bei Laden & Halten und „Laden aus Netz“, mit Vorbehalt ----
    def c_vor(kwh, vorbehalt=None):
        """Vorankündigung; ``kwh`` = genannte Menge (None = keine), ``vorbehalt`` = None, „halten“ oder „netz“."""
        def c(s):
            m = meldung(s, "vorschau")
            soll = [("" if kwh is None else f" – {etwa} {kwh} kWh") + (texte[vorbehalt] if vorbehalt else "") + weiter for etwa, texte, weiter in (
                ("etwa", {"halten": ", sofern Laden & Halten bis dahin beendet ist", "netz": ", sofern „Laden aus Netz“ bis dahin beendet ist"}, ". Wenn bis"),
                ("about", {"halten": ", provided charge & hold has ended by then", "netz": ", provided “Charge from grid” has ended by then"}, ". If enough"))]
            return anlaesse(s) == ["vorschau"] and any("100 %" + x in m for x in soll), f"{anlaesse(s)} {m!r}"
        return c
    ANK = {"check_time": "18:31:00", "announce_hours": 3}  # zur Sekunde 60
    NETZ = {"modus": "Laden aus Netz", "soc": 50, "rate": 0}
    add("112 Vorankündigung: Laden & Halten lädt aus dem Netz auf 60 %: Vorbehalt Laden & Halten", 3, c_vor("6.4", "halten"), halten="on", **NETZ, ziel=60, eingaben=ANK)
    add("112b von Hand „Laden aus Netz“ auf 80 %: Vorbehalt „Laden aus Netz“", 3, c_vor("6.4", "netz"), **NETZ, eingaben=ANK)
    add("112c … auf 99 %: ebenso", 3, c_vor("6.4", "netz"), **NETZ, ziel=99, eingaben=ANK)
    add("112d … auf 100 %: keine", 3, ohne_vorschau, **NETZ, ziel=100, eingaben=ANK)
    add("112e Laden & Halten lädt auf 100 %: keine", 3, ohne_vorschau, halten="on", **NETZ, ziel=100, eingaben=ANK)
    add("112f „Laden aus Netz“, Ziel nicht lesbar: keine", 3, ohne_vorschau, **NETZ, steuerung=False, ereignisse=[(30, ZIEL, "unavailable", None)], eingaben=ANK)
    add("112g Laden & Halten hält den vollen Akku: keine", 3, ohne_vorschau, halten="on", soc=100, eingaben=ANK)
    add("112h … genau „voll ab“ (99.5 %) ist noch nicht voll: mit Vorbehalt", 3, c_vor("0.1", "halten"), halten="on", ereignisse=[(30, SOC, "99.5", None)], eingaben=ANK)
    add("112i voll ohne Laden & Halten: wie bisher, ohne Vorbehalt", 3, c_vor("0.0"), soc=100, eingaben=ANK)
    add("112j Laden & Halten, Ziel 100 % ohne Netzladen: mit Vorbehalt", 3, c_vor("1.3", "halten"), halten="on", ziel=100, eingaben=ANK)
    add("112k Laden & Halten, Ladestand nicht lesbar: ohne Menge, mit Vorbehalt", 3, c_vor(None, "halten"), halten="on", soc="unknown", eingaben=ANK)
    add("112l weder das eine noch das andere: kein Vorbehalt", 3, c_vor("1.3"), eingaben=ANK)
    for nr, was, kw in (("112m", "„Entladen“ und Laden & Halten", {"modus": "Entladen", "halten": "on"}),
                        ("112n", "Akku-Modus nicht lesbar", {"modus": "unavailable"}),
                        ("112o", "der Wächter lädt selbst, Ziel inzwischen 90 %", {**NETZ, "ziel": 90, "eingriff": "on"}),
                        ("112p", "Laden & Halten an, aber ausgesetzt", {"halten": "on", "aussetzen": 4 * 3600}),
                        ("112q", "Laden & Halten an, letzter Versuch zu kurz her", {"halten": "on", "merker": '{"t":%d}' % int(vor_tagen(1))})):
        add(f"{nr} keine Vorankündigung: {was}", 3, ohne_vorschau, **kw, eingaben=ANK)
    KURZ = {"check_time": "15:35:00", "announce_hours": 0.05}  # Vorankündigung zur Sekunde 120, Prüfzeit 300
    add("112r Laden & Halten endet nach der Vorankündigung: startet zur Prüfzeit", 6, lambda s: (
        anlaesse(s) == ["vorschau", "start"] and [x[0] for x in s.spur if x[1] == "meldung"] == [120, 300], f"{s.spur[:2]} {anlaesse(s)}"),
        halten="on", rate=0, ereignisse=[(200, HALTEN, "off", ST)], eingaben=KURZ)
    add("112s … endet nicht: angekündigt, aber nicht gestartet", 11, lambda s: (
        anlaesse(s) == ["vorschau"] and len(logs(s)) == 1 and logs(s)[0].endswith((": Laden & Halten läuft", ": charge & hold is running")), f"{anlaesse(s)} {logs(s)}"),
        halten="on", eingaben=KURZ)
    # 24 h vorher = dieselbe Minute wie die Prüfzeit: Die Vorankündigung wartet hinter ihr in der Schlange und liest erst dann
    IN_SCHLANGE = {"check_time": "15:32:00", "announce_hours": 24}
    add("112t Vorankündigung wartet hinter der Prüfzeit, die danach startet: keine", 4, lambda s: (
        anlaesse(s) == ["start"], f"{anlaesse(s)} {logs(s)}"), halten="on", ereignisse=[H_AUS], eingaben=IN_SCHLANGE)
    add("112u … Laden & Halten bleibt an: nicht gestartet, danach mit Vorbehalt angekündigt", 8, lambda s: (
        c_vor("1.3", "halten")(s)[0] and [(x[0], x[1]) for x in s.spur] == [(426, "logbuch"), (426, "meldung")], f"{s.spur}"),
        halten="on", eingaben=IN_SCHLANGE)
    # ---- 1.x 1.79.0: voll, aber der Ladestand ist beim Ende gerade nicht lesbar: ohne leere Klammer; Ende und „zuletzt voll“ gleich sichern ----
    def c_voll(*sek):
        def c(s):
            m = meldung(s, "ende")
            t = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN]
            return (anlaesse(s) == ["ende"] and m.startswith(("Der Akku ist voll. Der", "The battery is full. The")) and t == list(sek)), f"{m!r}, gesichert {t}"
        return c
    add("113 zuletzt voll gerade gemerkt, Ladestand beim Ende nicht lesbar: „Der Akku ist voll.“ ohne Klammer", 3, c_voll(10),
        **{**LAEDT, "soc": "unknown", "zuletzt": "2026-12-09 15:00:00", "ereignisse": [FERTIG]})
    add("113b Ende bei 94 %: einmal gesichert", 3, lambda s: ([x[0] for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN] == [10], f"{s.spur}"),
        **spaeter(soc=94))
    add("113c Ende bei 98 %, 100 % nach 60 s: zweimal gesichert", 3, lambda s: (
        [x[0] for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN] == [10, 70], f"{s.spur}"), **spaeter((70, SOC, "100", None), soc=98))

    # ---- 1.x B-246 (1.79.4): Der Start misslingt – was schon eingestellt war, kommt zurück ----
    WIEDER = ("sind wieder wie vorher", "are back to what they were")
    OFFEN = ("Noch nicht zurückgestellt: ", "Not restored yet: ")
    HAND = ("Achtung: nicht zurückgestellt: ", "Warning: not restored: ")
    NACH = ("nachträglich zurückgestellt", "restored afterwards")
    VORHER3, WACHE3 = ("80.0", "2000.0", "2.0"), ("100.0", "1500.0", "10.0")
    T = int(B.T0.timestamp())

    def drei(s):
        return tuple(s.st.get(e) for e in (ZIEL, LEISTUNG, DAUER))

    def hat(m, teile):
        return any(x in m for x in teile)

    def schluessel(s):
        try:
            return "".join(json.loads(s.st.get(MERKER) or "{}"))
        except ValueError:
            return "kaputt"

    def c_fehler(sek, *, text=WIEDER, werte=VORHER3, merk="t", zeilen=0, ziel=None):
        """Nicht gestartet: eine Meldung zur Sekunde ``sek``, am Ende ``werte`` und die Schlüssel ``merk`` im Merker."""
        def c(s):
            m = [x for x in s.spur if x[1] == "meldung"]
            return (len(m) == 1 and m[0][0] == sek and m[0][2] == "fehler" and hat(m[0][4], text) and drei(s) == werte and schluessel(s) == merk
                    and s.st[EINGRIFF] == "off" and not schreib(s, MODUS) and len(logs(s)) == zeilen and not s.errors
                    and (ziel is None or schreib(s, ZIEL) == ziel)), f"{m} {drei(s)} {s.st.get(MERKER)} {logs(s)} {s.errors} {schreib(s, ZIEL)}"
        return c
    add("114 Ziel-Helfer geht nur bis 95 %: gar nicht erst schreiben, Meldung, alles wie vorher", 11, c_fehler(150, ziel=[]), ziel_max=95)
    add("114b Leistung lässt sich nicht einstellen: Ziel und Höchstdauer zurück", 11, c_fehler(150, ziel=[100, 80.0]), haengt=[LEISTUNG])
    add("114c Ziel lässt sich nicht einstellen", 11, c_fehler(150), haengt=[ZIEL])
    add("114d keiner lässt sich einstellen", 11, c_fehler(150), haengt=[ZIEL, LEISTUNG, DAUER])
    KLEMMT = [[DAUER, 0, 3600], [ZIEL, 140, 700]]
    add("114e auch das Zurückstellen klemmt: sagt es und merkt es sich", 9, c_fehler(150, text=[o + z + "." for o, z in zip(OFFEN, ("Ziel", "target"))],
        werte=("100.0", "2000.0", "2.0"), merk="ztpsdsr"), klemmt=KLEMMT)
    add("114f … der zweite Takt danach holt es nach", 21, c_fehler(150, text=OFFEN, zeilen=1), klemmt=KLEMMT)
    HALB = dict(klemmt=[[DAUER, 0, 130]], ha_aus=[[130, 200]])  # Neustart, während der Wächter auf die Werte wartet

    def c_halb(sek, werte=VORHER3, merk="t"):
        return lambda s: (drei(s) == werte and schluessel(s) == merk and not anlaesse(s) and s.st[EINGRIFF] == "off" and not schreib(s, MODUS)
                          and [x[0] for x in s.spur if x[1] == "logbuch" and hat(x[3], NACH)] == ([sek] if sek else []) and len(logs(s)) == bool(sek),
                          f"{drei(s)} {s.st[MERKER]} {s.spur}")
    add("114g Neustart mitten im Einstellen: der Start stellt zurück", 11, c_halb(200), **HALB)
    add("114h … nur neu geladen (kein Start): der Takt", 11, c_halb(600), klemmt=[[ZIEL, 130, 599]], ziel=100, leistung=1500, dauer=10, zuletzt=1,
        merker=json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 60, "ps": 1500.0, "ds": 10.0, "r": T - 60}))
    add("114i … nicht während Laden & Halten, danach schon", 21, c_halb(1200), **HALB, ereignisse=[(190, HALTEN, "on", U), (900, HALTEN, "off", U)])
    add("114j … nicht während „Entladen“", 11, c_halb(None, ("100.0", "1500.0", "2.0"), "zpdtpsdsr"), **HALB, ereignisse=[(190, MODUS, "Entladen", U)])

    def nachholen(alter, **kw):
        return {**dict(ziel=100, leistung=1500, dauer=10, zuletzt=1,
                       merker=json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - alter, "ps": 1500.0, "ds": 10.0, "r": T - alter})), **kw}
    add("114k genau 12 Stunden alt: noch zurückstellen", 11, c_halb(600), **nachholen(42600))
    add("114l älter als 12 Stunden: nichts mehr verstellen, nur sagen", 21, lambda s: (
        drei(s) == WACHE3 and schluessel(s) == "t" and len(logs(s)) == 1 and hat(logs(s)[0], [h + x for h, x in zip(
            HAND, ("Ziel, Leistung, Höchstdauer – bitte von Hand", "target, power, maximum duration – please set by hand"))]), f"{drei(s)} {logs(s)}"), **nachholen(42601))
    add("114m … alles schon von Hand gerichtet: still", 21, lambda s: (
        drei(s) == ("90.0", "3000.0", "4.0") and schluessel(s) == "t" and not logs(s), f"{drei(s)} {logs(s)}"), **nachholen(50000, ziel=90, leistung=3000, dauer=4))
    add("114n nicht zu alt, alles schon von Hand gerichtet: still", 11, lambda s: (
        drei(s) == ("90.0", "3000.0", "4.0") and schluessel(s) == "t" and not logs(s) and not schreib(s, ZIEL), f"{drei(s)} {logs(s)}"),
        **nachholen(60, ziel=90, leistung=3000, dauer=4))
    add("114o … oder schon wie vorher: still", 11, lambda s: (
        drei(s) == VORHER3 and schluessel(s) == "t" and not logs(s) and not schreib(s, ZIEL), f"{drei(s)} {logs(s)}"), **nachholen(60, ziel=80, leistung=2000, dauer=2))
    add("114p Merker von früher ohne „r“: bleibt liegen", 21, lambda s: (not s.spur, f"{s.spur}"), ziel=100, zuletzt=1, neustart=[30],
        merker=json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 60, "ps": 1500.0, "ds": 10.0}))
    add("114q „r“ im Merker, der Eingriff steht noch: der Zweig für das Ende räumt auf", 11, lambda s: (
        drei(s) == VORHER3 and anlaesse(s) == ["ende"] and s.st[EINGRIFF] == "off", f"{drei(s)} {anlaesse(s)}"), **nachholen(60, eingriff="on"))
    add("114r „zuletzt voll“ noch leer und etwas offen: erst das eine, dann das andere", 21, lambda s: (
        drei(s) == VORHER3 and [x[0] for x in s.spur if x[3] == ZULETZT] == [1200], f"{s.spur}"), **nachholen(60, zuletzt="2026-12-01 00:00:00"))

    add("114s Ziel war schon vorher 100 %, der Rest von Hand gerichtet: still", 11, lambda s: (
        drei(s) == ("100.0", "3000.0", "4.0") and schluessel(s) == "t" and not logs(s), f"{drei(s)} {logs(s)}"),
        **nachholen(60, leistung=3000, dauer=4, merker=json.dumps({"z": 100.0, "p": 2000.0, "d": 2.0, "t": T - 60, "ps": 1500.0, "ds": 10.0, "r": T - 60})))

    # ---- 1.x B-264 (1.79.4): Werte von vorher nicht lesbar oder nicht zu merken – nicht starten ----
    LESEN, MERKEN = ("sind nicht lesbar – nichts gestartet. Neuer Versuch frühestens in 3 Tagen", "cannot be read – nothing started. New attempt in 3 days"), \
        ("lassen sich nicht merken – nichts gestartet. Dafür muss der Helfer input_text.akku_vollladen_merker (mindestens 100 Zeichen)",
         "cannot be stored – nothing started. The helper input_text.akku_vollladen_merker (at least 100 characters)")
    for nr, ent, name in (("115", ZIEL, "Ziel"), ("115b", LEISTUNG, "Leistung"), ("115c", DAUER, "Höchstdauer")):
        w3 = tuple("unavailable" if e == ent else v for e, v in zip((ZIEL, LEISTUNG, DAUER), VORHER3))
        add(f"{nr} {name} zur Prüfzeit nicht lesbar: nach 1 Minute Meldung, nicht gestartet", 11, c_fehler(180, text=LESEN, werte=w3, ziel=[]),
            ereignisse=[(60, ent, "unavailable", None)])
        add(f"{nr}x Helfer {name} fehlt: ebenso", 11, c_fehler(180, text=LESEN, werte=tuple(None if x == "unavailable" else x for x in w3), ziel=[]), ohne=[ent])
    WEG = (60, LEISTUNG, "unavailable", None)

    def c_spaet(sek):
        return lambda s: (anlaesse(s) == ["start"] and [x[0] for x in s.spur if x[1] == "meldung"] == [sek] and drei(s) == WACHE3
                          and json.loads(s.st[MERKER])["p"] == 2100 and json.loads(s.st[MERKER])["t"] == T + 120, f"{s.spur}")
    add("115d Leistung nach 30 s wieder da: startet mit dem echten Wert", 5, c_spaet(150), rate=0, ereignisse=[WEG, (150, LEISTUNG, "2100.0", None)])
    add("115e … nach 59 s", 5, c_spaet(179), rate=0, ereignisse=[WEG, (179, LEISTUNG, "2100.0", None)])
    for nr, was, ev in (("115f", "Laden & Halten beginnt", (140, HALTEN, "on", U)), ("115g", "„Entladen“ gewählt", (140, MODUS, "Entladen", U)),
                        ("115h", "Stufe Aus", (140, STUFE, "Aus", U)), ("115i", "Stufe „Nur erinnern“", (140, STUFE, "Nur erinnern", U)),
                        ("115j", "jemand lädt selbst", (140, MODUS, "Laden aus Netz", U))):
        add(f"{nr} Leistung kurz nicht lesbar, inzwischen {was}: nicht gestartet", 5, lambda s: (
            s.st[EINGRIFF] == "off" and "fehler" not in anlaesse(s) and "start" not in anlaesse(s) and drei(s) == VORHER3 and not schreib(s, MERKER), f"{s.spur}"),
            rate=0, soc=60, ereignisse=[WEG, ev, (150, LEISTUNG, "2000.0", None)])
    add("115k „Nur erinnern“: Die Meldung wartet nicht auf die Helfer", 4, lambda s: (
        [(x[0], x[2]) for x in s.spur if x[1] == "meldung"] == [(120, "erinnerung")], f"{s.spur}"), stufe="Nur erinnern", ereignisse=[WEG])
    add("115l noch gesperrt und Leistung nicht lesbar: keine Meldung, Abstand bleibt", 5, lambda s: (
        not anlaesse(s) and s.st[MERKER] == '{"t":%d}' % int(vor_tagen(1)) and len(logs(s)) == 1, f"{s.spur}"), ereignisse=[WEG], merker='{"t":%d}' % int(vor_tagen(1)))
    add("116 Merker-Helfer fehlt: nicht gestartet, nichts verstellt", 11, c_fehler(120, text=MERKEN, merk="", ziel=[]), ohne=[MERKER])
    add("116b Merker-Helfer zu kurz", 11, c_fehler(120, text=MERKEN, merk="", ziel=[]), merker_max=40)
    laenge = len('{"z":80.0,"p":2000.0,"d":2.0,"t":1796830320,"ps":1500.0,"ds":10.0,"r":1796830320}')
    add("116c … um ein Zeichen zu kurz", 11, c_fehler(120, text=MERKEN, merk="", ziel=[]), merker_max=laenge - 1)
    add("116d … gerade lang genug", 5, lambda s: (anlaesse(s) == ["start"] and schluessel(s) == "zpdtpsdsr", f"{s.spur}"), rate=0, merker_max=laenge)
    add("116e nicht lesbar und zu kurz: die Meldung nennt das Lesen", 11, c_fehler(180, text=LESEN, werte=("80.0", "unavailable", "2.0")), ereignisse=[WEG], merker_max=40)

    # ---- 1.x B-264: Das Zurückstellen am Ende misslingt ----
    def c_ende2(*texte_, werte=VORHER3, merk="t", zeilen=(), minus=()):
        """Eine Ende-Meldung mit einem der Texte, am Ende ``werte``, ``merk`` und Logbuch-Zeilen zu ``zeilen``."""
        def c(s):
            m = meldung(s, "ende")
            z = [x[0] for x in s.spur if x[1] == "logbuch"]
            return (anlaesse(s) == ["ende"] and hat(m, texte_) and not (minus and hat(m, minus)) and drei(s) == werte and schluessel(s) == merk
                    and z == list(zeilen) and s.st[EINGRIFF] == "off" and not s.errors), f"{m!r} {drei(s)} {s.st[MERKER]} {z} {logs(s)} {s.errors}"
        return c

    def grenzen(ent, wert, lo, hi, sek=5):
        return (sek, ent, {"state": wert, "attrs": {"min": lo, "max": hi}}, U)

    def endet(*ereignisse, **kw):
        return {**LAEDT, "soc": 60, "ereignisse": [FERTIG, *ereignisse], **kw}
    add("117 Leistung geht nur noch bis 1800 W: darauf begrenzt statt abgebrochen", 4, c_ende2(*WIEDER, werte=("80.0", "1800.0", "2.0")), **endet(grenzen(LEISTUNG, "1500.0", 0.0, 1800.0)))
    add("117b Mindestwert der Höchstdauer inzwischen 3 h: ebenso", 4, c_ende2(*WIEDER, werte=("80.0", "2000.0", "3.0")), **endet(grenzen(DAUER, "10.0", 3.0, 12.0)))
    nur = lambda de, en: [OFFEN[0] + de + ". Das wird alle 10 Minuten versucht, höchstens 12 Stunden lang.",  # noqa: E731
                          OFFEN[1] + en + ". This is tried again every 10 minutes, for 12 hours at most."]
    ZWEG = (5, ZIEL, "unavailable", None)
    add("117c Ziel am Ende nicht lesbar: ehrliche Meldung, gemerkt", 9, c_ende2(*nur("Ziel", "target"), werte=("unavailable", "2000.0", "2.0"), merk="zpsdstr", minus=WIEDER), **endet(ZWEG))
    add("117d … bei 100 % wieder da: der nächste Takt holt es nach", 21, c_ende2(*OFFEN, zeilen=(1200,)), **endet(ZWEG, (700, ZIEL, "100.0", None)))
    add("117e … mit einem anderen Wert wieder da: der gilt", 21, c_ende2(*OFFEN, werte=("90.0", "2000.0", "2.0")), **endet(ZWEG, (700, ZIEL, "90.0", None)))
    add("117f alle drei nicht lesbar", 9, c_ende2(*nur("Ziel, Leistung, Höchstdauer", "target, power, maximum duration"), werte=("unavailable",) * 3, merk="zpdpsdstr"),
        **endet(ZWEG, (5, LEISTUNG, "unavailable", None), (5, DAUER, "unavailable", None)))
    LWEG = (5, LEISTUNG, "unavailable", None)
    add("117g nur die Leistung ist offen: ein neues Ziel von 100 % bleibt", 41, c_ende2(*nur("Leistung", "power"), werte=("100.0", "2000.0", "2.0"), zeilen=(2400,)),
        **endet(LWEG, (300, ZIEL, "100.0", U), (2000, LEISTUNG, "1500.0", None)))
    add("117h zwei offen, einer kommt früher zurück: danach gilt für ihn, was jemand einstellt", 41, c_ende2(
        *nur("Ziel, Leistung", "target, power"), werte=("100.0", "2000.0", "2.0"), zeilen=(2400,)),
        **endet(ZWEG, LWEG, (300, ZIEL, "100.0", None), (900, ZIEL, "100.0", U), (2000, LEISTUNG, "1500.0", None)))
    add("117i … der Merker kennt danach nur noch den Rest", 11, c_ende2(*OFFEN, werte=("80.0", "unavailable", "2.0"), merk="ppsdstr"), **endet(ZWEG, LWEG, (300, ZIEL, "100.0", None)))
    add("117j Zurückstellen geht still verloren: offen, der Takt holt es nach", 21, c_ende2(*nur("Leistung, Höchstdauer", "power, maximum duration"), zeilen=(1200,)),
        **endet(), klemmt=[[LEISTUNG, 0, 700], [DAUER, 0, 700]])
    add("117k Helfer für die Höchstdauer gibt es nicht mehr: nicht offen", 11, c_ende2(*WIEDER, werte=("80.0", "2000.0", None)), **endet(), ohne=[DAUER])
    add("117l von Hand Verstelltes bleibt und ist nicht offen", 11, c_ende2(*WIEDER, werte=("90.0", "3000.0", "2.0")), **endet((5, ZIEL, "90.0", U), (6, LEISTUNG, "3000.0", U)))
    add("117m Ziel war schon vorher 100 %: nicht offen", 11, c_ende2(*WIEDER, werte=("100.0", "2000.0", "2.0")),
        **endet(merker=json.dumps({"z": 100.0, "p": 2000.0, "d": 2.0, "t": T - 7200, "ps": 1500.0, "ds": 10.0})))
    add("117n offen und auf die 100 % des BMS warten: beides", 9, c_ende2(*OFFEN, werte=("unavailable", "2000.0", "2.0"), merk="zpsdstr"), **endet(ZWEG, soc=98))
    add("117o … BMS nach 60 s bei 100 %", 9, lambda s: (
        c_ende2(*OFFEN, werte=("unavailable", "2000.0", "2.0"), merk="zpsdstr")(s)[0] and hat(meldung(s, "ende"), ("ist voll (100 %)", "is full (100 %)")), f"{s.spur}"),
        **endet(ZWEG, (70, SOC, "100", None), soc=98))
    add("117p … Neustart im Warten: Die Werte kommen zurück, die Meldung entfällt", 21, lambda s: (
        drei(s) == VORHER3 and not anlaesse(s) and schluessel(s) == "t" and len(logs(s)) == 1, f"{drei(s)} {s.spur}"),
        **endet(ZWEG, (700, ZIEL, "100.0", None), soc=98), ha_aus=[[60, 90]])
    add("117q offen und Ladestand nicht lesbar: nach 3 Minuten trotzdem melden", 9, lambda s: (
        c_ende2(*OFFEN, werte=("unavailable", "2000.0", "2.0"), merk="zpsdstr")(s)[0] and hat(meldung(s, "ende"), ("ist nicht lesbar", "cannot be read"))
        and [x[0] for x in s.spur if x[1] == "meldung"] == [190], f"{s.spur}"), **endet(ZWEG, soc="unknown"))
    add("117r bleibt nicht lesbar: nach 12 Stunden aufgeben", 11, lambda s: (
        len(logs(s)) == 1 and hat(logs(s)[0], HAND) and schluessel(s) == "t", f"{s.spur}"), **nachholen(43000, ereignisse=[ZWEG]))

    add("117s … nur noch das Ziel offen, nicht lesbar: ebenso, nennt nur das Ziel", 11, lambda s: (
        len(logs(s)) == 1 and hat(logs(s)[0], [HAND[0] + "Ziel –", HAND[1] + "target –"]) and schluessel(s) == "t", f"{logs(s)} {s.st[MERKER]}"),
        **nachholen(43000, leistung=2000, dauer=2, ereignisse=[ZWEG]))
    # Leistung und Höchstdauer stehen auf dem heute eingestellten Wert, gemerkt ist der vom Beginn (Einstellung inzwischen geändert)
    add("117t Einstellung im Laden geändert: auch die neuen Werte sind eigene", 4, c_ende2(*WIEDER), **endet(
        merker=json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 7200, "ps": 1800.0, "ds": 8.0})))
    add("117u Leistung steht auf der Endleistung, der Helfer geht inzwischen erst ab 800 W: zurückstellen", 4, c_ende2(*WIEDER),
        **endet(grenzen(LEISTUNG, "500.0", 800.0, 12800.0)))

    # ---- 1.x B-264: Merker im Laden beschädigt oder leer ----
    PRUEFEN = ("Bitte Ziel, Leistung und Höchstdauer der Akku-Steuerung prüfen: Die Werte von vorher sind nicht bekannt.",
               "Please check target, power and maximum duration of the battery control: the previous values are not known.")
    VOLL = ("ist voll", "war voll", "is full", "was full")
    for i, kaputt in enumerate(('{"z": 80.0, "p"', "", "{kaputt}", '{"z":80.0,"p":2000.0,}', "[1, 2]")):
        add(f"118{'abcde'[i]} Merker im Laden verloren ({kaputt or 'leer'}): räumt auf, ohne falsche Aussagen", 6, lambda s: (
            c_ende2(*PRUEFEN, werte=WACHE3, minus=(*WIEDER, *VOLL))(s)[0] and json.loads(s.st[MERKER])["t"] == T + 10, f"{s.spur}"), **endet(merker=kaputt, zuletzt=2))
    add("118f … über der Abbruchspannung endet es trotzdem", 6, lambda s: (
        anlaesse(s) == ["ende"] and schreib(s, MODUS) == ["Automatik"] and hat(meldung(s, "ende"), PRUEFEN), f"{s.spur}"),
        **{**LAEDT, "soc": 60, "merker": '{"z": 80.0, "p"', "ereignisse": [(10, ZMAX, "3.72", None)]})
    add("118g … und der Akku ist voll: „zuletzt voll“ stimmt", 6, lambda s: (
        anlaesse(s) == ["ende"] and hat(meldung(s, "ende"), VOLL) and schreib(s, ZULETZT)[:1] == [T + 10], f"{s.spur}"), **endet(merker="", soc=100, ereignisse=[FERTIG]))
    add("118h Merker nur mit dem Ziel: der Rest bleibt, wie er ist", 6, c_ende2(*WIEDER, werte=("80.0", "1500.0", "10.0")), **endet(merker=json.dumps({"z": 80.0, "t": T - 7200})))
    add("118i Merker mit Text statt Zahl: gilt nicht als Wert von vorher", 6, c_ende2(*PRUEFEN, werte=WACHE3), **endet(merker=json.dumps({"z": "80", "t": T - 7200})))
    add("118j nach dem Verlust erst wieder nach dem Abstand", 5, lambda s: (
        not anlaesse(s) and len(logs(s)) == 1 and hat(logs(s)[0], ("weniger als 3 Tagen", "less than 3 days")), f"{s.spur}"), merker='{"t":%d}' % (T - 86400))

    # ---- 1.x B-264: höchste Zelle schon vor dem Laden über einer Schwelle ----
    def c_zelle(watt, sek=(), modus="Laden aus Netz", texte_=("Ladeleistung auf 500 W gesenkt", "charging power lowered to 500 W"), q=True):
        def c(s):
            z = [(x[0], x[3]) for x in s.spur if x[1] == "logbuch"]
            return (s.st[LEISTUNG] == watt and s.st[MODUS] == modus and [x[0] for x in z] == list(sek) and all(hat(x[1], texte_) for x in z)
                    and ("q" in schluessel(s)) == (q and bool(sek))), f"{s.st[LEISTUNG]} {s.st[MODUS]} {z} {s.st[MERKER]}"
        return c
    HOCH = dict(rate=0, zelle=3.5)
    add("119 über der Bremsspannung: 1 Minute nach dem Beginn nachsehen, nach 1 weiteren senken", 21, c_zelle("500.0", (240,)), **HOCH)
    add("119b unter der Schwelle: nichts", 21, c_zelle("1500.0"), rate=0, zelle=3.45)
    add("119c „Sanftes Netzladen“ aktiv: nicht senken", 21, c_zelle("1500.0"), **HOCH, sanft="Aktiv")
    add("119d über der Abbruchspannung: beenden, auch bei „Sanftes Netzladen“", 9, lambda s: (
        c_zelle("2000.0", (240,), "Automatik", ("beendet: höchste Zelle 3.72 V über 3.7 V", "ended: highest cell 3.72 V above 3.7 V"), q=False)(s)[0]
        and anlaesse(s) == ["start", "ende"], f"{s.spur}"), rate=0, zelle=3.72, sanft="Aktiv")
    add("119e fällt in der Minute unter die Schwelle: nichts", 9, c_zelle("1500.0"), **HOCH, ereignisse=[(220, ZMAX, "3.44", None)])
    add("119f in der Minute jemand auf Automatik: nur das Ende", 9, lambda s: (
        anlaesse(s) == ["start", "ende"] and not logs(s) and s.st[LEISTUNG] == "2000.0", f"{s.spur}"), **HOCH, ereignisse=[(220, MODUS, "Automatik", U)])
    add("119g Leistung schon von Hand geändert: bleibt", 21, c_zelle("1800.0"), **HOCH, ereignisse=[(150, LEISTUNG, "1800.0", U)])
    add("119h … erst in der Minute geändert: bleibt", 21, c_zelle("1800.0"), **HOCH, ereignisse=[(220, LEISTUNG, "1800.0", U)])
    add("119i nach dem Senken von Hand wieder auf den Startwert: bleibt, keine Zeile je Takt", 41, c_zelle("1500.0", (240,)), **HOCH, ereignisse=[(400, LEISTUNG, "1500.0", U)])
    add("119j … gesenkt hat der Auslöser „zelle“: ebenso", 41, c_zelle("1500.0", (260,)), rate=0, zelle=3.4,
        ereignisse=[(200, ZMAX, "3.5", None), (400, LEISTUNG, "1500.0", U)])
    add("119k … am Ende alles wie vorher", 21, lambda s: (drei(s) == VORHER3 and hat(meldung(s, "ende"), WIEDER) and schluessel(s) == "t", f"{s.spur}"),
        **HOCH, ereignisse=[(400, LEISTUNG, "1500.0", U), (900, MODUS, "Automatik", ST)])
    add("119l Mindestwert des Helfers über der Endleistung: keine Wiederholung", 41, c_zelle("1500.0"), **HOCH, leistung_min=1500)
    add("119m Mindestwert dazwischen: darauf senken, einmal", 41, c_zelle("800.0", (240,)), **HOCH, leistung_min=800)
    add("119n steigt in der Minute über die Abbruchspannung: erst senken, dann beendet der Auslöser", 9, lambda s: (
        [x[0] for x in s.spur if x[1] == "logbuch"] == [240, 270] and anlaesse(s) == ["start", "ende"], f"{s.spur}"), **HOCH, ereignisse=[(210, ZMAX, "3.72", None)])
    add("119o erst beim Takt: „Sanftes Netzladen“ inzwischen aus", 21, c_zelle("500.0", (660,)), **HOCH, sanft="Aktiv", ereignisse=[(400, SANFT, "Aus", U)])
    add("119p Merker ohne „ps“ (von früher): nicht senken", 21, c_zelle("1500.0"), **{**LAEDT, "soc": 60, "zelle": 3.4,
        "merker": json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 60}), "sanft": "Aktiv", "ereignisse": [(5, ZMAX, "3.5", None), (400, SANFT, "Aus", U)]})
    add("119q … der Auslöser „zelle“ senkt trotzdem, ohne „q“", 9, lambda s: (
        s.st[LEISTUNG] == "500.0" and schluessel(s) == "zpdt" and len(logs(s)) == 1, f"{s.spur}"), **{**LAEDT, "soc": 60, "zelle": 3.4,
        "merker": json.dumps({"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 60}), "ereignisse": [(5, ZMAX, "3.5", None)]})
    add("119r Zelle nicht lesbar: nichts", 21, c_zelle("1500.0"), rate=0, zelle="unavailable")
    add("119s lädt nicht (mehr): nachsehen tut nichts", 11, lambda s: (not logs(s), f"{s.spur}"), rate=0, zelle=3.72, stufe="Aus")
    add("119t beide Schwellen gleich hoch: beenden geht vor", 9, lambda s: (
        anlaesse(s) == ["start", "ende"] and len(logs(s)) == 1 and hat(logs(s)[0], ("beendet:", "ended:")), f"{s.spur}"), rate=0, zelle=3.58, werte='{"w": 3.55, "v": 3.55}')

    add("119u Zelle über der Abbruchspannung, aber es lädt nicht mehr: Der Takt räumt auf", 21, c_ende2(*WIEDER), **{**LAEDT, "soc": 60, "zelle": 3.72, "modus": "Automatik"})

    # ---- Zufallsfolgen (fest vorgegeben): Helfer fallen aus, klemmen, jemand stellt um, Merker kaputt, Neustarts ----
    for i in range(70):
        z = random.Random(900 + i)
        ereig, sek = [], 0
        while sek < 44 * 60:
            sek += z.randint(5, 260)
            art = z.random()
            if art < 0.3:
                ent = z.choice([ZIEL, LEISTUNG, DAUER])
                ereig.append([sek, ent, z.choice(["unavailable", "unavailable", *{ZIEL: ["100.0", "80.0", "90.0"], LEISTUNG: ["1500.0", "500.0", "2000.0"],
                                                                                 DAUER: ["10.0", "2.0", "4.0"]}[ent]]), z.choice([None, U])])
            elif art < 0.45:
                ereig.append([sek, ZMAX, z.choice(["3.3", "3.44", "3.5", "3.5", "3.72", "unavailable"]), None])
            elif art < 0.6:
                ereig.append([sek, SOC, z.choice(["60", "95", "98", "99", "100", "unavailable"]), None])
            elif art < 0.75:
                ereig.append([sek, MODUS, z.choice(["Automatik", "Automatik", "Automatik", "Laden aus Netz", "Entladen"]), z.choice([None, U])])
            elif art < 0.83:
                ereig.append([sek, HALTEN, z.choice(["on", "off", "off"]), U])
            elif art < 0.88:
                ereig.append([sek, STUFE, z.choice(["Aktiv", "Aktiv", "Aus", "Nur erinnern"]), U])
            elif art < 0.92:
                ereig.append([sek, MERKER, z.choice(["", "{kaputt", '{"z": 80.0, "p"']), U])
            elif art < 0.96:
                ereig.append([sek, SANFT, z.choice(["Aktiv", "Aus"]), U])
            else:
                ereig.append([sek, EINGRIFF, "off", U])
        kw = dict(rate=0, soc=z.choice([60, 95, 98]), zelle=z.choice([3.4, 3.4, 3.5]), sanft=z.choice(["Aus", "Aus", "Aktiv"]), ereignisse=ereig,
                  zuletzt=z.choice([20, 20, 2]))
        if z.random() < 0.5:
            kw["klemmt"] = [[z.choice([ZIEL, LEISTUNG, DAUER]), a, a + z.randint(20, 1500)] for a in (z.randint(100, 1800), z.randint(100, 1800))]
        if z.random() < 0.3:
            kw["ha_aus"] = [[a, a + z.randint(20, 400)] for a in (z.randint(100, 2000),)]
        if z.random() < 0.5:  # lädt schon
            kw.update(modus="Laden aus Netz", eingriff="on", ziel=100, leistung=1500, dauer=10, steuerung=False, merker=json.dumps(
                {"z": 80.0, "p": 2000.0, "d": 2.0, "t": T - 7200, "ps": 1500.0, "ds": 10.0, **({"r": T - 7200} if z.random() < 0.7 else {})}))
        elif z.random() < 0.4:
            kw.update(nachholen(z.choice([60, 40000, 42000]), zuletzt=2))
        add(f"z{i} Zufallsfolge", 45, lambda s: (not s.errors, f"{drei(s)} {anlaesse(s)} {s.errors}"), **kw)
    return R


# In 2.0 führt keine Automation das Vollladen, und unterbrochen wird das Warten dort auch ohne Neustart (alte Automation aus,
# Stufe gewechselt): ein anderer Satz in derselben Meldung. Sonst muss alles gleich sein
ERSATZ = (("Home Assistant oder die Automation wurde danach neu gestartet, deshalb ist nicht bekannt, ob das BMS noch 100 % gemeldet hat.",
           "Ob das BMS danach noch 100 % gemeldet hat, ist nicht bekannt: Das Warten darauf wurde unterbrochen, etwa durch einen "
           "Neustart."),
          ("Home Assistant or the automation was restarted afterwards, so it is not known whether the BMS went on to report 100 %.",
           "It is not known whether the BMS went on to report 100 %: waiting for it was interrupted, for example by a restart."))


def ersetzt(soll):
    t = json.dumps(soll, ensure_ascii=False)
    for a, b in ERSATZ:
        t = t.replace(a, b)
    return json.loads(t)


# ---- Golden und Prüfung (wie entlade_bremse_s1.py) ----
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
            soll = ersetzt(eintrag[sprache])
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
