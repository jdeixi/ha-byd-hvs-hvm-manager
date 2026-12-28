"""S-1 für die Lade-Bremse (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/lade_bremse_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/lade_bremse_s1.py pruefen [-v]

Die Welt: PV liefert ``pv`` Watt zum Laden; steht der Steuermodus auf „PV-Ladebegrenzung“, lädt der Akku höchstens mit
der Grenze. Höchste Zelle und Ladestand setzen die Szenarien. Der Wechselrichter übernimmt Steuermodus und Grenze nach
1 s; ein nicht verfügbarer Steuermodus überspringt Aufrufe ohne Fehler (wie Home Assistant). ``einheit`` (kW, MW): der
Leistungssensor liefert in dieser Einheit. ``leistung_weg``: in diesen Zeiten ist er nicht verfügbar. ``schwankt`` (Zeit,
Watt): ab dann wechselt die PV-Leistung alle 20 s zwischen diesem Wert und der Hälfte. ``ohne``: diese Entitäten gibt es
nicht.
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

LB = B.kern_laden("lade_bremse_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "lade_bremse.json"
U = B.U

ZMAX, POWER, SOC, ZNR, ZJM = "sensor.zelle_max", "sensor.byd_power", "sensor.byd_soc", "sensor.zelle_nr", "sensor.zellen_je_modul"
STUFE, START, FREI = "input_select.akku_lade_bremse", "input_number.akku_bremse_start", "input_number.akku_bremse_freigabe"
MINP, GRENZE, EINGRIFF = "input_number.akku_bremse_mindestleistung", "input_number.akku_bremse_grenze", "input_boolean.akku_bremse_eingriff"
MODUS, STM, PVL = "input_select.akku_modus", "select.steuermodus", "number.pv_ladegrenze"
PVLIM = "pv_charge_limit"
LGSTUFE, LGMERKER = "input_select.akku_lade_grenze", "input_text.akku_lade_grenze_merker"  # ab 1.53.0 (Vorgaben im Blueprint)
LH = (None, "lh")


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.pv, self.pvl = float(k.get("pv", 0)), 0.0
        for e, v in {ZMAX: k.get("zelle", 3.30), SOC: k.get("soc", 60), ZNR: k.get("nr", 40), ZJM: k.get("zellen", 32),
                     STUFE: k.get("stufe", "Aktiv"), START: "3.45", FREI: "3.37", MINP: "1800.0",
                     GRENZE: str(float(k.get("grenze", 0))), EINGRIFF: k.get("eingriff", "off"), MODUS: k.get("modus", "Automatik"),
                     STM: k.get("wr", "auto"), PVL: str(float(k.get("pvl", 12800))), POWER: "0"}.items():
            self.set(e, v, None, init=True)
        self.attrs[STM] = {"options": ["auto", PVLIM, "charge_from_grid", "discharge_to_grid", "block_charging"]}
        # Lade-Grenze (ab 1.53.0): nur wenn das Szenario sie nennt – sonst gibt es die Helfer nicht (wie vor 1.53.0)
        for e, key in ((LGSTUFE, "lg_stufe"), (LGMERKER, "lg_merker")):
            if key in k:
                self.set(e, k[key], None, init=True)
        if "pvl_max" in k:
            self.attrs[PVL] = {"min": 0.0, "max": float(k["pvl_max"])}
        if "einheit" in k:
            self.attrs[POWER] = {"unit_of_measurement": k["einheit"]}
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.leistung_weg = [(B.zeit(a), B.zeit(b)) for a, b in k.get("leistung_weg", ())]
        self._leistung()
        for e in k.get("ohne", ()):
            del self.st[e]

    def eingaben_vorgabe(self):
        return {"cell_max_entity": ZMAX, "power_entity": POWER, "soc_entity": SOC, "cell_max_no_entity": ZNR,
                "cells_per_module_entity": ZJM, "brake_mode_entity": STUFE, "brake_start_entity": START,
                "brake_release_entity": FREI, "brake_min_power_entity": MINP, "brake_limit_entity": GRENZE,
                "brake_active_entity": EINGRIFF, "mode_entity": MODUS, "storage_mode_entity": STM, "pv_limit_entity": PVL}

    def _leistung(self):
        laden = self.pv
        if self.st[STM] == PVLIM:
            self.pvl = B._flt(self.st[PVL], self.pvl)  # nicht lesbar: der Wechselrichter begrenzt weiter wie zuletzt
            laden = min(laden, self.pvl)
        neu = str(float(-round(laden)) / {"kW": 1000, "MW": 1000000}.get(self.kw.get("einheit"), 1))
        if any(a <= self.now < b for a, b in self.leistung_weg):
            neu = "unavailable"
        if self.st.get(POWER) != neu and self.aus is not None:
            self.set(POWER, neu, None)
        else:
            self.st[POWER] = neu

    def physik(self):
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent="lb")
        for t, pv in self.kw.get("pv_ab", ()):
            if B.zeit(t) == self.now:
                self.pv = float(pv)
        if "schwankt" in self.kw and self.zeit() >= self.kw["schwankt"][0]:
            self.pv = float(self.kw["schwankt"][1]) / (1 + (self.zeit() // 20) % 2)
        self._leistung()

    def _dienst(self, a, ent, data):
        if a in ("select.select_option", "number.set_value"):
            assert ent in (STM, PVL), f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return  # HA überspringt nicht verfügbare Entitäten ohne Fehler
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            wert = data["option"] if a.startswith("select") else str(float(data["value"]))
            if a.startswith("select") and wert not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {wert} is not valid")
            self.pending.append((self.now + timedelta(seconds=1), ent, wert))
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="lb")
        elif a == "input_number.set_value":
            self.set(ent, float(data["value"]), None, parent="lb")
        elif a.startswith("script."):
            pass
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = LB.LadeBremseRollen(zelle_max=ZMAX, leistung=POWER, soc=SOC, stufe=STUFE, start=START, frei=FREI, mindest=MINP, grenze=GRENZE,
                            eingriff=EINGRIFF, modus=MODUS, steuermodus=STM, pv_grenze=PVL,
                            zelle_nr=e.get("cell_max_no_entity", ZNR), zellen_je_modul=e.get("cells_per_module_entity", ZJM),
                            lg_stufe=e.get("cap_mode_entity", LGSTUFE), lg_merker=e.get("cap_memo_entity", LGMERKER))
    skript = None
    if e.get("release_actions"):
        skript = e["release_actions"][0]["action"]
    return LB.LadeBremse(r, LB.LadeBremseEinstellungen(freigabe=e.get("release_power", 12800), opt_auto=e.get("option_auto", "auto"),
                                                       opt_pv_grenze=e.get("option_pv_limit", PVLIM), skript=skript, sprache=sprache,
                                                       umgestellt=("charge_from_grid", "discharge_to_grid")))


def logs(s, teil):
    return [m for _, m in s.logbuch if teil in m]


def geloest(s):
    return [x[0] for x in s.spur if x[1] == "logbuch" and ("gelöst" in x[3] or "released" in x[3])]


def grenzen(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value" and x[3] == PVL]


HEISS = dict(stufe="Aktiv", pv=4000)


def szenarien():
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def c1(s):
        g = grenzen(s)
        return (g[:4] == [3200, 2600, 2100, 1800] and g[-1] == 12800 and s.st[STM] == "auto" and s.st[EINGRIFF] == "off"
                and s.st[GRENZE] == "0.0" and bool(logs(s, "gelöst") or logs(s, "released"))), f"Grenzen {g}, Logbuch {s.logbuch[-1:]}"
    add("1 Zelle steigt: bremsen, weiter senken, unter Freigabe lösen", 6, c1, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c2(s):
        return (not grenzen(s) and s.st[STM] == "auto" and bool(logs(s, "würde bremsen") or logs(s, "would brake"))
                and s.st[GRENZE] == "0.0"), f"Logbuch {s.logbuch[:2]}"
    add("2 Nur beobachten: Grenze im Helfer, Wechselrichter unberührt", 5, c2, stufe="Nur beobachten", pv=4000,
        ereignisse=[(20, ZMAX, "3.47", None), (200, ZMAX, "3.30", None)])

    def c3(s):
        return (s.st[STM] == "auto" and bool(logs(s, "Bremse ausgeschaltet") or logs(s, "brake switched off"))), f"Logbuch {s.logbuch[-1:]}"
    add("3 Stufe auf Aus während des Bremsens", 3, c3, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (100, STUFE, "Aus", U)])

    def c4(s):
        return (s.st[STM] == "auto" and bool(logs(s, "auf Beobachten umgestellt") or logs(s, "changed to observing"))), f"Logbuch {s.logbuch[-1:]}"
    add("4 Aktiv → Nur beobachten während des Bremsens", 3, c4, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (100, STUFE, "Nur beobachten", U)])

    def c5(s):
        return (s.st[STM] == PVLIM and s.st[EINGRIFF] == "off" and bool(logs(s, "anderer Akku-Modus") or logs(s, "other battery mode"))), \
            f"Steuermodus {s.st[STM]}"
    add("5 anderer Akku-Modus: Merker weg, Wechselrichter bleibt", 3, c5, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, MODUS, "Laden aus Netz", LH)])

    # 1.x B-190 (1.74.0): Ein voller Akku oder eine Wolke allein löst nicht mehr, eine laufende Bremse senkt weiter
    def c6(s):
        return (not geloest(s) and grenzen(s) == [3200, 2600, 2100, 1800] and s.st[STM] == PVLIM
                and bool(logs(s, "Ladestand 100 %") or logs(s, "state of charge 100 %"))), f"Grenzen {grenzen(s)}, Logbuch {s.logbuch[-1:]}"
    add("6 Akku voll: löst nicht, senkt weiter", 3, c6, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (70, SOC, "99.6", None)])

    def c7(s):
        return (not geloest(s) and grenzen(s) == [3200, 2600, 2100, 1800] and s.st[EINGRIFF] == "on"), f"Grenzen {grenzen(s)}, Logbuch {s.logbuch[-1:]}"
    add("7 Wolke: löst nicht, danach geht es mit der alten Grenze weiter", 6, c7, **HEISS, ereignisse=[(20, ZMAX, "3.46", None)],
        pv_ab=[(100, 20), (250, 4000)])

    def c8(s):
        return (bool(logs(s, "anderweitig umgestellt (auto)") or logs(s, "changed by something else (auto)")) and s.st[STM] == PVLIM), \
            f"Logbuch {s.logbuch}"
    add("8 Wechselrichter von außen umgestellt (Grenze schon am Minimum): zurücksetzen, neu bremsen", 6, c8, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (200, STM, "auto", (None, "steuerung"))])

    def c9(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("9 Zelle niedrig: der Takt läuft gar nicht", 3, c9, **HEISS)

    def c10(s):
        return (grenzen(s)[:2] == [3200, 2600] and s.st[STM] == PVLIM), f"Grenzen {grenzen(s)}"
    add("10 Neustart während des Bremsens", 3, c10, **HEISS, ereignisse=[(20, ZMAX, "3.46", None)], ha_aus=[(40, 80)])

    def c11(s):
        return (bool(s.errors) and s.st[STM] == PVLIM and s.st[EINGRIFF] == "on"), f"Abbrüche {s.errors[:1]}, Steuermodus {s.st[STM]}"
    add("11 Modbus weg beim Umschalten: Lauf bricht ab, nächster Takt holt nach", 3, c11, **HEISS, modbus_verloren=[(25, 50)],
        ereignisse=[(20, ZMAX, "3.46", None)])

    def c12(s):
        return (bool(s.fehlversuche) and s.st[STM] == "auto" and s.st[EINGRIFF] == "off"), f"Fehlversuche {s.fehlversuche[:1]}"
    add("12 Lösen: Freigabeleistung scheitert, auto klappt trotzdem", 4, c12, **HEISS, modbus_verloren=[(119, 121)],
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None)])

    def c13(s):
        return any(x[1] == "dienst" and x[2] == "script.raten_zuruecksetzen" for x in s.spur), f"Spur {[x[2] for x in s.spur if x[1] == 'dienst']}"
    add("13 Lösen mit Aktion danach (Skript)", 4, c13, **HEISS, eingaben={"release_actions": [{"action": "script.raten_zuruecksetzen"}]},
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None)])

    def c14(s):
        return (bool(logs(s, "Zelle M2.9 ") or logs(s, "cell M2.9 ")) and bool(logs(s, "Zelle ? ") or logs(s, "cell ? "))), f"Logbuch {s.logbuch}"
    add("14 Zellnummer: 25 bei 16 je Modul, dann unbekannt", 3, c14, **HEISS, nr=25, zellen=16,
        ereignisse=[(20, ZMAX, "3.46", None), (50, ZNR, "unknown", None), (100, ZMAX, "3.30", None)])

    def c15(s):
        g = geloest(s)
        return (not s.verworfen and len(g) == 1 and g[0] < 50 and s.st[STM] == "auto"), f"gelöst {g}, verworfen {s.verworfen}"
    add("15 Stufe auf Aus, während ein Lauf läuft: kommt gleich danach dran", 2, c15, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (31, STUFE, "Aus", U)])

    def c16(s):
        return (s.st[STM] == "unavailable" and s.st[EINGRIFF] == "on" and s.st[GRENZE] == "1800.0"), f"Grenze {s.st[GRENZE]}, Spur {[x[2] for x in s.spur][:4]}"
    add("16 Steuermodus nicht verfügbar: bremst trotzdem (Aufruf wird übersprungen)", 3, c16, **HEISS, wr="unavailable", ereignisse=[(20, ZMAX, "3.46", None)])

    def c17(s):
        return not grenzen(s) and not s.st[GRENZE] != "0.0", f"Spur {s.spur[:2]}"
    add("17 lädt nur mit Mindestleistung: keine Bremse", 3, c17, stufe="Aktiv", pv=1800, ereignisse=[(20, ZMAX, "3.46", None)])

    def c18(s):
        return (grenzen(s)[:1] == [3200] and s.st[STM] == PVLIM), f"Grenzen {grenzen(s)}"
    add("18 Start mit hoher Zelle: Start-Auslöser bremst sofort", 2, c18, **HEISS, zelle=3.46, neustart=[5])

    def c19(s):
        return (grenzen(s)[:1] == [1800] and s.st[STM] == PVLIM), f"Grenzen {grenzen(s)}"
    add("19 lädt knapp über Mindestleistung: gleich auf Minimum", 2, c19, stufe="Aktiv", pv=2000, ereignisse=[(20, ZMAX, "3.46", None)])

    def c20(s):
        return (bool(logs(s, "höchste Zelle unter 3.4 V") or logs(s, "highest cell below 3.4 V"))), f"Logbuch {s.logbuch[-1:]}"
    add("20 eigener Freigabewert", 3, c20, **HEISS, ereignisse=[(10, FREI, "3.4", U), (20, ZMAX, "3.46", None), (100, ZMAX, "3.39", None)])

    def c21(s):
        return (s.st[STM] == PVLIM and s.st[EINGRIFF] == "on" and grenzen(s)[:1] == [3200]), f"Steuermodus {s.st[STM]}"
    add("21 Bremse greift, Grenze 0 im Helfer: Takt läuft weiter", 3, c21, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (80, GRENZE, "0.0", U)])

    def c22(s):
        return (s.st[EINGRIFF] == "off" and bool(logs(s, "anderweitig umgestellt (auto)") or logs(s, "changed by something else (auto)"))), \
            f"Logbuch {s.logbuch}"
    add("22 Merker liegengeblieben, Zelle niedrig: Takt setzt zurück", 2, c22, **dict(HEISS, eingriff="on"))

    def c23(s):
        return bool(logs(s, "Zelle M2.8 ") or logs(s, "cell M2.8 ")), f"Logbuch {s.logbuch[:1]}"
    add("23 Zellen je Modul unbekannt: 32 angenommen", 2, c23, **HEISS, zellen="unknown", ereignisse=[(20, ZMAX, "3.46", None)])

    def c24(s):
        return grenzen(s)[:1] == [1800.0], f"Grenzen {grenzen(s)}"
    add("24 80 % sind genau die Mindestleistung", 2, c24, stufe="Aktiv", pv=2250, ereignisse=[(20, ZMAX, "3.46", None)])

    def c25(s):
        g = [x[0] for x in s.spur if x[1] == "logbuch" and ("gelöst" in x[3] or "released" in x[3])]
        return (g and g[0] >= 250 and s.st[STM] == "auto"), f"gelöst {g}"
    add("25 Steuermodus beim Lösen nicht verfügbar: erst danach lösen", 6, c25, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, STM, "unavailable", (None, "fronius")), (130, ZMAX, "3.30", None),
                    (250, STM, PVLIM, (None, "fronius"))])

    def c26(s):
        return (not grenzen(s) and s.st[STM] == PVLIM and s.st[GRENZE] == "0.0"), f"Grenzen {grenzen(s)}"
    add("26 Nur beobachten, Steuermodus steht schon auf PV-Ladebegrenzung", 4, c26, stufe="Nur beobachten", pv=4000, wr=PVLIM,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None)])

    def c27(s):
        return (bool(s.errors) and s.st[STM] == "auto" and s.st[EINGRIFF] == "off"), f"Abbrüche {s.errors[:1]}"
    add("27 Lösen: auto scheitert, der nächste Takt löst", 4, c27, **HEISS, modbus_verloren=[(122, 125)],
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None)])

    def c28(s):
        b = [x[0] for x in s.spur if x[1] == "logbuch"]
        return (b[:1] == [122] and grenzen(s)[:1] == [3200]), f"Logbuch bei {b}"
    add("28 Ladestand 99,5 %: fängt nicht neu an, bei 99,4 % schon", 3, c28, **dict(HEISS, soc=99.5),
        ereignisse=[(20, ZMAX, "3.46", None), (100, SOC, "99.4", None)])

    def c29(s):
        return grenzen(s)[:1] == [3200], f"Grenzen {grenzen(s)}"
    add("29 Zelle genau auf dem Startwert", 2, c29, **HEISS, ereignisse=[(20, ZMAX, "3.45", None)])

    def c30(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("30 Grenze 40 W über dem Minimum: nicht weiter senken", 2, c30, **HEISS, zelle=3.46, grenze=1840, eingriff="on", wr=PVLIM, pvl=1840)

    def c31(s):
        return (s.st[EINGRIFF] == "off" and bool(logs(s, f"({PVLIM})"))), f"Logbuch {s.logbuch}"
    add("31 Merker an, Grenze 0, anderer Akku-Modus: zurücksetzen", 2, c31, **HEISS, zelle=3.46, eingriff="on", wr=PVLIM,
        modus="Laden aus Netz")

    # ---- ab 1.53.0 (B-102): zurück an die Lade-Grenze ----
    LG = dict(HEISS, wr=PVLIM, pvl=5000, lg_stufe="Aktiv", lg_merker='{"s":"an","w":5000,"t":1}')

    def c32(s):
        an = [x for x in s.spur if x[1] == "dienst" and x[2] == "input_boolean.turn_on"]
        return (bool(an) and grenzen(s)[:1] == [3200] and grenzen(s)[-1:] == [5000] and s.st[STM] == PVLIM
                and not [x for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]
                and bool(logs(s, "zurück an die Lade-Grenze (5 kW)") or logs(s, "back to the charge limit (5 kW)"))), \
            f"Grenzen {grenzen(s)}, Logbuch {s.logbuch[-1:]}"
    add("32 Lade-Grenze begrenzt: Bremse setzt den Merker, gibt beim Lösen an sie zurück", 6, c32, **LG,
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c33(s):
        return (s.st[STM] == "auto" and grenzen(s)[-1:] == [12800] and not logs(s, "Lade-Grenze") and not logs(s, "charge limit (")), f"Logbuch {s.logbuch[-1:]}"
    add("33 Lade-Grenze nur beobachtet: normal lösen", 6, c33, **dict(LG, lg_stufe="Nur beobachten"),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c34(s):
        return s.st[STM] == "auto", f"Logbuch {s.logbuch[-1:]}"
    add("34 Merker der Lade-Grenze „beob“: normal lösen", 6, c34, **dict(LG, lg_merker='{"s":"beob","b":1,"w":5000,"t":1}'),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c35(s):
        return (grenzen(s)[-1:] == [4500] and bool(logs(s, "Lade-Grenze (4,5 kW)") or logs(s, "charge limit (4.5 kW)"))), f"Logbuch {s.logbuch[-1:]}"
    add("35 Grenze der Lade-Grenze 4,5 kW: Text mit Komma", 6, c35, **dict(LG, lg_merker='{"s":"an","w":4500,"t":1}'),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c36(s):
        return grenzen(s)[-1:] == [10000.0], f"Grenzen {grenzen(s)}"
    add("36 Grenze der Lade-Grenze über dem Maximum der Zahl: das Maximum", 6, c36,
        **dict(LG, lg_merker='{"s":"an","w":12000,"t":1}', pvl_max=10000), ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c37(s):
        return (s.st[STM] == PVLIM and grenzen(s)[-1:] == [5000] and bool(logs(s, "Bremse ausgeschaltet") or logs(s, "brake switched off"))), \
            f"Logbuch {s.logbuch[-1:]}"
    add("37 Stufe der Bremse auf Aus, Lade-Grenze begrenzt: an sie zurück", 4, c37, **LG,
        ereignisse=[(20, ZMAX, "3.46", None), (100, STUFE, "Aus", U)])

    def c38(s):
        return (s.st[STM] == PVLIM and not [x for x in s.spur if x[1] == "dienst" and x[3] == PVL and x[0] > 100]), f"Spur {s.spur[-4:]}"
    add("38 anderer Akku-Modus, Lade-Grenze begrenzt: nichts an den Wechselrichter", 4, c38, **LG,
        ereignisse=[(20, ZMAX, "3.46", None), (100, MODUS, "Laden aus Netz", LH)])

    def c39(s):
        return bool(s.errors), f"Abbrüche {s.errors[:1]}"
    add("39 Merker der Lade-Grenze kein JSON: Lauf bricht ab (wie HA)", 2, c39, **dict(LG, lg_merker="{kaputt"),
        ereignisse=[(20, ZMAX, "3.46", None)])

    def c40(s):
        return s.st[STM] == "auto" and grenzen(s)[-1:] == [12800], f"Grenzen {grenzen(s)}"
    add("40 Lade-Grenze Aktiv, Merker an, aber w 0: normal lösen", 6, c40, **dict(LG, lg_merker='{"s":"an","t":1}'),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c41(s):
        an = [x for x in s.spur if x[1] == "dienst" and x[2] == "input_boolean.turn_on"]
        return (len(an) == 1 and not [x for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]), f"Spur {[x[:3] for x in s.spur]}"
    add("41 PV-Ladebegrenzung ohne Lade-Grenze, Merker aus: Bremse setzt den Merker", 3, c41, **dict(HEISS, wr=PVLIM, pvl=12800),
        ereignisse=[(20, ZMAX, "3.46", None)])

    # 1.x B-151 (1.68.0): Lösen höchstens auf den Höchstwert der Zahl (kleinere Akkus)
    def c42(s):
        return s.st[STM] == "auto" and grenzen(s)[-1:] == [10000.0], f"Grenzen {grenzen(s)}"
    add("42 Lösen, Höchstwert der Zahl 10000 W unter der Freigabe 12800 W: 10000 W", 6, c42, **dict(HEISS, pvl_max=10000),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c43(s):
        return s.st[STM] == "auto" and grenzen(s)[-1:] == [12800.0], f"Grenzen {grenzen(s)}"
    add("43 Lösen, Höchstwert der Zahl 20000 W über der Freigabe: 12800 W", 6, c43, **dict(HEISS, pvl_max=20000),
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    # ---- 1.x B-190 (1.74.0): erst nach 10 Minuten ohne Ladung oder ohne gültige Zellspannung lösen ----
    MITTE = "3.41"  # zwischen Freigabewert und Startwert: weder lösen noch bremsen

    def ruht(s):
        return bool(logs(s, "gelöst (lädt seit 10 Minuten nicht)") or logs(s, "released (not charging for 10 minutes)"))

    def zelle_weg(s):
        return bool(logs(s, "gelöst (höchste Zellspannung fehlt seit 15 Minuten) · Ladestand 60 %")
                    or logs(s, "released (highest cell voltage missing for 15 minutes) · state of charge 60 %"))

    def c44(s):
        g = geloest(s)
        return (len(g) == 1 and 700 <= g[0] < 710 and ruht(s) and s.st[STM] == "auto" and grenzen(s)[-1:] == [12800]), f"gelöst {g}, Logbuch {s.logbuch[-1:]}"
    add("44 10 Minuten nicht geladen, die Leistung schwankt: der Auslöser löst", 13, c44, **HEISS, schwankt=(100, 40),
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, MITTE, None)])

    def c45(s):
        return not geloest(s) and s.st[EINGRIFF] == "on", f"Logbuch {s.logbuch[-1:]}"
    add("45 lädt mit 50 W weiter: löst nicht", 13, c45, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, MITTE, None)],
        pv_ab=[(90, 50)])

    def c46(s):
        g = geloest(s)
        return (len(g) == 1 and 720 <= g[0] < 730 and ruht(s)), f"gelöst {g}"
    add("46 Neustart in den 10 Minuten: der Takt löst, weil sich die Leistung so lange nicht ändert", 13, c46, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, MITTE, None)], pv_ab=[(100, 0)], ha_aus=[(200, 250)])

    def c47(s):
        return not geloest(s) and grenzen(s)[-1:] == [1800] and s.st[EINGRIFF] == "on", f"Grenzen {grenzen(s)}, Logbuch {s.logbuch[-1:]}"
    add("47 Akku-Leistung fehlt 12 Minuten: das ist nicht „lädt nicht“", 15, c47, **HEISS, leistung_weg=[(100, 820)],
        ereignisse=[(20, ZMAX, "3.46", None)])

    def c48(s):
        return (not geloest(s) and grenzen(s) == [3200, 2600, 2100, 1800]
                and not [x for x in s.spur if 100 <= x[0] < 200]), f"Grenzen {grenzen(s)}, gelöst {geloest(s)}"
    add("48 Zellspannung kurz weg: weder lösen noch senken", 5, c48, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "unavailable", None), (200, ZMAX, "3.46", None)])

    def c49(s):
        g = geloest(s)
        return (len(g) == 1 and 1020 <= g[0] < 1030 and zelle_weg(s) and s.st[STM] == "auto"), f"gelöst {g}, Logbuch {s.logbuch[-1:]}"
    add("48b Zellspannung 14 Minuten weg (eine gescheiterte Abfrage alle 10 Minuten): nicht lösen, danach weiter senken", 18, lambda s: (
        not geloest(s) and grenzen(s) == [3200, 2600, 2100, 1800] and not [x for x in s.spur if 100 <= x[0] < 940],
        f"Grenzen {grenzen(s)}, gelöst {geloest(s)}"), **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "unavailable", None), (940, ZMAX, "3.46", None)])
    add("49 Zellspannung 15 Minuten weg: lösen, ohne Zelle im Text", 18, c49, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "unavailable", None)])

    def c50(s):
        return (not geloest(s) and grenzen(s) == [3200, 2600]), f"Grenzen {grenzen(s)}, gelöst {geloest(s)}"
    add("50 Zellspannung unmöglich (4,0 V, 2,5 V, 0 V): weder lösen noch senken", 6, c50, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (70, ZMAX, "4.0", None), (160, ZMAX, "2.5", None), (250, ZMAX, "0", None)])

    def c51(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("51 Zellspannung 4,2 V ohne laufende Bremse: nicht bremsen", 3, c51, **HEISS, zelle=4.2)

    def c52(s):
        return (geloest(s) and geloest(s)[0] < 40 and bool(logs(s, "fehlt seit 15 Minuten") or logs(s, "missing for 15 minutes"))), f"gelöst {geloest(s)}"
    add("52 den Sensor der höchsten Zelle gibt es nicht: gleich lösen", 2, c52, **HEISS, eingriff="on", grenze=2600, wr=PVLIM, pvl=2600,
        ohne=[ZMAX])

    def c53(s):
        return (len(geloest(s)) == 1 and bool(logs(s, "höchste Zelle unter 3.37 V") or logs(s, "highest cell below 3.37 V"))), f"Logbuch {s.logbuch}"
    add("53 Steuermodus 11 Minuten weg, Zelle niedrig und keine Ladung: Grund ist die Zelle", 13, c53, stufe="Aktiv", pv=0,
        eingriff="on", grenze=1800, wr="unavailable", pvl=1800, zelle=3.30, ereignisse=[(660, STM, PVLIM, (None, "fronius"))])

    def c54(s):
        return len(geloest(s)) == 1 and ruht(s), f"Logbuch {s.logbuch}"
    add("54 wie 53, Zellspannung fehlt: Grund ist „lädt nicht“", 13, c54, stufe="Aktiv", pv=0, eingriff="on", grenze=1800,
        wr="unavailable", pvl=1800, zelle="unavailable", ereignisse=[(660, STM, PVLIM, (None, "fronius"))])

    def c55(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("55 10 Minuten nicht geladen, keine Bremse: „ruhe“ läuft gar nicht", 12, c55, stufe="Aktiv", pv=0, zelle=3.46, nr=40,
        ereignisse=[(5, ZMAX, "3.40", None)])

    # ---- 1.x B-190, zweiter Teil: die gemerkte Grenze zählt auf „Aktiv“ nur im Eingriff ----
    def c56(s):
        return (grenzen(s)[:2] == [3200, 2600] and s.st[EINGRIFF] == "on"), f"Grenzen {grenzen(s)}, Logbuch {s.logbuch[-2:]}"
    add("56 Nur beobachten bis zur Mindestleistung, dann Aktiv: bremst ab der jetzigen Ladeleistung", 6, c56, stufe="Nur beobachten",
        pv=4000, ereignisse=[(20, ZMAX, "3.46", None), (200, STUFE, "Aktiv", U)])

    def c57(s):
        d = [x[2:5] for x in s.spur]
        return (d == [("input_number.set_value", GRENZE, {"value": 0})]), f"Spur {s.spur}"
    add("57 Rest in der Grenze auf Aktiv, Zelle in der Mitte: auf 0, ohne Logbuch", 3, c57, **HEISS, zelle=MITTE, grenze=1800)

    def c58(s):
        return not s.spur and s.st[GRENZE] == "1800.0", f"Spur {s.spur}"
    add("58 dasselbe auf Nur beobachten: die Grenze bleibt", 3, c58, stufe="Nur beobachten", pv=4000, zelle=MITTE, grenze=1800)

    def c59(s):
        return not grenzen(s) and s.st[GRENZE] == "0.0", f"Spur {s.spur}"
    add("59 Rest in der Grenze, Ladestand 99,6 %: fängt nicht neu an", 3, c59, **dict(HEISS, soc=99.6), zelle=3.46, grenze=1800)

    def c60(s):
        return (bool(s.errors) and grenzen(s) == [3200, 2600, 2100, 1800, 1800] and s.st[PVL] == "1800.0"), f"Grenzen {grenzen(s)}, Abbrüche {s.errors[:1]}"
    add("60 letzter Schritt kommt nicht an: noch einmal schreiben, auch bei der Mindestleistung", 5, c60, **HEISS,
        modbus_verloren=[(119, 122)], ereignisse=[(20, ZMAX, "3.46", None)])

    def c61(s):
        return not s.spur, f"Spur {s.spur[:2]}"
    add("61 Wechselrichter zeigt 200 W mehr als gewollt: nicht noch einmal schreiben", 2, c61, **HEISS, zelle=3.46, grenze=1800,
        eingriff="on", wr=PVLIM, pvl=2000)

    def c62(s):
        a = logs(s, "anderweitig umgestellt (auto)") or logs(s, "changed by something else (auto)")
        return (bool(a) and grenzen(s)[:1] == [3200]), f"Logbuch {s.logbuch}"
    add("62 Mindestleistung erreicht, Steuermodus steht auf auto: zurücksetzen statt noch einmal schreiben", 2, c62, **HEISS, zelle=3.46,
        grenze=1800, eingriff="on", pvl=12800)

    def c63(s):
        w = logs(s, "würde bremsen") or logs(s, "would brake")
        return len(w) == 4 and not grenzen(s), f"Logbuch {s.logbuch}"
    add("63 Nur beobachten, die Lade-Grenze begrenzt auf 5 kW: an der Mindestleistung ist Schluss", 5, c63,
        **dict(HEISS, stufe="Nur beobachten", wr=PVLIM, pvl=5000), ereignisse=[(20, ZMAX, "3.46", None)])

    # ---- Abstand der Schritte und Schlange ----
    def c64(s):
        return ([x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"][:3] == [32, 60, 90]), f"Spur {[x[:3] for x in s.spur]}"
    add("64 Start-Auslöser 5 s nach einem Schritt: kein weiterer Schritt", 2, c64, **HEISS, neustart=[35, 65],
        ereignisse=[(20, ZMAX, "3.46", None)])

    def c65(s):
        return ([x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"][:2] == [32, 55]), f"Spur {[x[:3] for x in s.spur]}"
    add("65 Start-Auslöser 25 s nach einem Schritt: senkt", 2, c65, **HEISS, neustart=[55], ereignisse=[(20, ZMAX, "3.46", None)])

    def c66(s):
        return ([x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"][:2] == [62, 90]), f"Spur {[x[:3] for x in s.spur]}"
    add("66 der Abstand zählt auch ab dem Merker", 2, c66, **HEISS, modbus_verloren=[(29, 31)], neustart=[75],
        ereignisse=[(20, ZMAX, "3.46", None)])

    def c67(s):
        return (len(s.verworfen) == 1 and s.verworfen[0][0] == B.zeit(123) and len(geloest(s)) == 1), f"verworfen {s.verworfen}"
    add("67 drei Änderungen während des Lösens: die dritte verfällt", 3, c67, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None), (121, MODUS, "Entladen", U), (122, MODUS, "Automatik", U),
                    (123, MODUS, "Entladen", U)])

    # ---- 1.x B-196 (1.74.0): Leistungssensor in kW oder MW ----
    def c68(s):
        g = grenzen(s)
        return (g[:4] == [3200, 2600, 2100, 1800] and g[-1] == 12800 and s.st[STM] == "auto"
                and bool(logs(s, "Ladeleistung 4.0 kW") or logs(s, "charging power 4.0 kW"))), f"Grenzen {g}, Logbuch {s.logbuch[:1]}"
    add("68 wie 1, Leistungssensor in kW", 6, c68, **HEISS, einheit="kW",
        ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])

    def c69(s):
        g = geloest(s)
        return (len(g) == 1 and 1300 <= g[0] < 1310 and ruht(s)), f"gelöst {g}, Logbuch {s.logbuch[-1:]}"
    add("69 kW: „ruhe“ zählt erst ab dem Ende der Ladung", 23, c69, **HEISS, einheit="kW", schwankt=(700, 40),
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, MITTE, None)])

    def c70(s):
        return grenzen(s) == [3200, 2600, 2100, 1800], f"Grenzen {grenzen(s)}"
    add("70 Leistungssensor in MW", 3, c70, **HEISS, einheit="MW", ereignisse=[(20, ZMAX, "3.46", None)])

    def c71(s):
        g = geloest(s)
        return (len(g) == 1 and 1000 <= g[0] < 1010 and ruht(s)), f"gelöst {g}"
    add("71 Akku-Leistung fehlt 5 Minuten, danach keine Ladung: die 10 Minuten zählen ab dem ersten Wert", 18, c71, **HEISS,
        leistung_weg=[(100, 400)], schwankt=(100, 40), ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, MITTE, None)])

    # ---- Lösen schreibt nur an den Wechselrichter, wenn die Bremse dort noch eingestellt ist ----
    def c72(s):
        nach = [x for x in s.spur if x[1] == "dienst" and x[0] > 95 and x[2] in ("number.set_value", "select.select_option")]
        return (not nach and len(geloest(s)) == 1 and s.st[STM] == "block_discharging" and s.st[EINGRIFF] == "off"
                and s.st[GRENZE] == "0.0" and not logs(s, "zurück an") and not logs(s, "back to the")), f"danach {nach}, Logbuch {s.logbuch[-1:]}"
    add("72 Lösen, kurz davor hat jemand „Entladen sperren“ gesetzt: nichts an den Wechselrichter", 3, c72, **LG,
        ereignisse=[(20, ZMAX, "3.46", None), (95, STM, "block_discharging", LH), (95, ZMAX, "3.30", None)])

    def c73(s):
        return (not grenzen(s) and len(geloest(s)) == 1 and s.st[STM] == PVLIM and not logs(s, "zurück an") and not logs(s, "back to the")), \
            f"Logbuch {s.logbuch[-1:]}"
    add("73 Nur beobachten, die Lade-Grenze begrenzt: beim Lösen kein „zurück an die Lade-Grenze“", 3, c73, **dict(LG, stufe="Nur beobachten"),
        ereignisse=[(20, ZMAX, "3.46", None), (95, ZMAX, "3.30", None)])

    # ---- 1.x 1.79.0 (B-251): nach einem Absturz ab der wirklichen Grenze weiter; Beginn und Ende gleich sichern ----
    def erste(*soll):
        return lambda s: (grenzen(s)[:len(soll)] == list(soll) and len(grenzen(s)) >= len(soll), f"Grenzen {grenzen(s)}")
    NACH = dict(HEISS, eingriff="on", grenze=3200, wr=PVLIM, zelle=3.46)
    add("74 gemerkt 3200 W, der Wechselrichter steht auf 2600 W: weiter mit 2100 W", 2, erste(2100), **NACH, pvl=2600)
    add("75 … steht schon auf der Mindestleistung: nichts zu senken", 2, lambda s: (not grenzen(s), f"Grenzen {grenzen(s)}"), **NACH, pvl=1800)
    add("76 … die Begrenzung ist nicht lesbar: weiter mit dem gemerkten Wert", 2, lambda s: (
        "2600.0" in [str(float(x[4]["value"])) for x in s.spur if x[2] == "input_number.set_value"], f"{s.spur}"), **NACH, pvl=3200,
        ereignisse=[(5, PVL, "unavailable", None)])
    add("77 … steht höher als gemerkt: 2600 W", 2, erste(2600), **NACH, pvl=4000)
    add("77b … der Wechselrichter steht von außen auf „auto“: seine Begrenzung zählt nicht, 2600 W", 2, erste(2600), **dict(NACH, wr="auto"), pvl=1900)
    add("77c Zelle und Laden fehlen beide schon lange: Grund ist das Laden", 18, lambda s: (len(geloest(s)) == 1 and ruht(s), f"{s.logbuch}"),
        stufe="Aktiv", pv=0, eingriff="on", grenze=3200, wr="unavailable", zelle="unavailable", ereignisse=[(1000, STM, PVLIM, U)])
    add("78 „Nur beobachten“, die Lade-Grenze begrenzt auf 2400 W: gerechnet wird mit dem gemerkten Wert", 2, lambda s: (
        not grenzen(s) and bool(logs(s, "auf 2.6 kW") or logs(s, "to 2.6 kW")), f"{s.st[GRENZE]} {s.logbuch}"),
        **dict(NACH, stufe="Nur beobachten", eingriff="off"), pvl=2400)

    def c_sichern(*soll):
        """An diesen Stellen wird gesichert: was davor steht."""
        def c(s):
            d = [(x[2], x[3]) for x in s.spur if x[1] == "dienst"]
            n = [(d[i - 1], d[i + 1][0] if i + 1 < len(d) else None) for i, x in enumerate(d) if x[0] == B.SICHERN]
            return n == list(soll), f"{n}"
        return c
    AN, ENDE = (("input_boolean.turn_on", EINGRIFF), "number.set_value"), (("input_number.set_value", GRENZE), None)
    add("79 Beginn und Ende sichern, dazwischen nicht", 6, c_sichern(AN, ENDE), **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (250, ZMAX, "3.36", None)])
    add("80 … auch, wenn der Steuermodus schon steht", 2, c_sichern(AN), **LG, ereignisse=[(20, ZMAX, "3.46", None)])
    add("81 Wechselrichter von außen umgestellt: sichert", 3, c_sichern(AN, ENDE), **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (95, ZMAX, "3.40", None), (100, STM, "block_discharging", U)])
    add("82 „Nur beobachten“: sichert nicht", 5, c_sichern(), stufe="Nur beobachten", pv=4000,
        ereignisse=[(20, ZMAX, "3.47", None), (200, ZMAX, "3.30", None)])

    # ---- ab 1.79.1 (B-273): „Laden aus Netz“ oder „Entladen“ endet bei hoher Zelle: erst „auto“ der Akku-Steuerung, höchstens 10 s warten ----
    def wahl(s):
        return [(x[0], x[4]["option"]) for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]

    def c_ende(von, bis, zuletzt=PVLIM):
        """Einmal „PV-Ladebegrenzung“ gewählt, zwischen ``von`` und ``bis`` Sekunden, und sie steht am Ende noch."""
        return lambda s: (len(wahl(s)) == 1 and von <= wahl(s)[0][0] <= bis and s.st[STM] == zuletzt and s.st[EINGRIFF] == "on", f"{wahl(s)}, {s.st[STM]}")
    netz = dict(HEISS, zelle=3.46, modus="Laden aus Netz", wr="charge_from_grid")
    for nach in (1, 3, 8):
        add(f"83 Netzladen endet, „auto“ kommt nach {nach} s: erst dann bremsen", 3, c_ende(95 + nach, 95 + nach + 1), **netz,
            ereignisse=[(95, MODUS, "Automatik", None), (95 + nach, STM, "auto", None)])
    add("84 „auto“ bleibt aus: nach 10 s trotzdem bremsen", 3, c_ende(105, 105), **netz, ereignisse=[(95, MODUS, "Automatik", None)])
    add("85 „Entladen“ endet: ebenso", 3, c_ende(98, 99), **dict(netz, modus="Entladen", wr="discharge_to_grid"),
        ereignisse=[(95, MODUS, "Automatik", None), (98, STM, "auto", None)])
    add("86 beim Warten wieder „Laden aus Netz“ gewählt: bremst nicht", 3, lambda s: (not wahl(s) and s.st[EINGRIFF] == "off", f"{wahl(s)}"), **netz,
        ereignisse=[(95, MODUS, "Automatik", None), (98, MODUS, "Laden aus Netz", None)])
    add("87 Wechselrichter steht schon auf „auto“: gleich bremsen", 2, c_ende(95, 95), **dict(netz, wr="auto"), ereignisse=[(95, MODUS, "Automatik", None)])
    add("88 Takt während des Wartens: nur ein Eingriff", 3, c_ende(115, 125), **netz, ereignisse=[(113, MODUS, "Automatik", None), (122, STM, "auto", None)])
    add("89 kühle Zelle: wartet, tut nichts", 3, lambda s: (not wahl(s), f"{wahl(s)}"), **dict(netz, zelle=3.40),
        ereignisse=[(95, MODUS, "Automatik", None), (98, STM, "auto", None)])
    add("90 Steuermodus hängt, die Zelle ist erst später hoch: gleich bremsen", 4, c_ende(150, 150), **dict(netz, zelle=3.40),
        ereignisse=[(95, MODUS, "Automatik", None), (140, ZMAX, "3.46", None)])
    add("91 beim Bremsen „Laden aus Netz“ gewählt: gibt gleich frei, ohne zu warten", 4, lambda s: (s.st[EINGRIFF] == "off", s.st[EINGRIFF]), **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, STM, "charge_from_grid", None), (100, MODUS, "Laden aus Netz", None)])
    return R


# ---- Golden und Prüfung (wie halten_s1.py) ----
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
