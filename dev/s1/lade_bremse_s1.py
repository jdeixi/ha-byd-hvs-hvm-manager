"""S-1 für die Lade-Bremse (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/lade_bremse_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/lade_bremse_s1.py pruefen [-v]

Die Welt: PV liefert ``pv`` Watt zum Laden; steht der Steuermodus auf „PV-Ladebegrenzung“, lädt der Akku höchstens mit
der Grenze. Höchste Zelle und Ladestand setzen die Szenarien. Der Wechselrichter übernimmt Steuermodus und Grenze nach
1 s; ein nicht verfügbarer Steuermodus überspringt Aufrufe ohne Fehler (wie Home Assistant).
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
        self.pv = float(k.get("pv", 0))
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
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self._leistung()

    def eingaben_vorgabe(self):
        return {"cell_max_entity": ZMAX, "power_entity": POWER, "soc_entity": SOC, "cell_max_no_entity": ZNR,
                "cells_per_module_entity": ZJM, "brake_mode_entity": STUFE, "brake_start_entity": START,
                "brake_release_entity": FREI, "brake_min_power_entity": MINP, "brake_limit_entity": GRENZE,
                "brake_active_entity": EINGRIFF, "mode_entity": MODUS, "storage_mode_entity": STM, "pv_limit_entity": PVL}

    def _leistung(self):
        laden = self.pv
        if self.st[STM] == PVLIM:
            laden = min(laden, B._flt(self.st[PVL], 0))
        neu = str(float(-round(laden)))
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
                                                       opt_pv_grenze=e.get("option_pv_limit", PVLIM), skript=skript, sprache=sprache))


def logs(s, teil):
    return [m for _, m in s.logbuch if teil in m]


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

    def c6(s):
        return bool(logs(s, "Akku voll") or logs(s, "battery full")) and s.st[STM] == "auto", f"Logbuch {s.logbuch[-1:]}"
    add("6 Akku voll", 3, c6, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (100, SOC, "99.5", None)])

    def c7(s):
        return bool(logs(s, "lädt nicht mehr") or logs(s, "no longer charging")) and s.st[STM] == "auto", f"Logbuch {s.logbuch[-1:]}"
    add("7 lädt nicht mehr (Wolke)", 3, c7, **HEISS, ereignisse=[(20, ZMAX, "3.46", None)], pv_ab=[(100, 20)])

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
        return bool(s.verworfen), f"verworfen {s.verworfen[:2]}"
    add("15 Einstellung geändert, während ein Lauf läuft: verfällt", 3, c15, **HEISS,
        ereignisse=[(20, ZMAX, "3.46", None), (100, ZMAX, "3.30", None), (121, MODUS, "Entladen", U)])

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
        return (not logs(s, "Akku voll") and not logs(s, "battery full") and s.st[STM] == PVLIM), f"Logbuch {s.logbuch[-1:]}"
    add("28 Ladestand 99,2 %: bremst weiter", 3, c28, **HEISS, ereignisse=[(20, ZMAX, "3.46", None), (100, SOC, "99.2", None)])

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
