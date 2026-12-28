"""S-1 für die Lade-Grenze (1.x B-102): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/lade_grenze_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/lade_grenze_s1.py pruefen [-v]

Blueprint aus 1.x ``a2f6ff9`` (Paket 1.79.0): ``git show a2f6ff9:blueprints/automation/fronius_akku_lade_grenze.yaml``.

Die Welt: PV liefert ``pv`` Watt zum Laden; steht der Steuermodus auf „PV-Ladebegrenzung“ oder „Entladen sperren“ und
ist die Zahl „PV-Ladebegrenzung“ lesbar, lädt der Akku höchstens damit. Der Wechselrichter übernimmt Steuermodus und Zahl
nach 1 s. Die Zahl wie fronius_modbus laut Blueprint (``zahl_modell="nur_pv"``, Vorgabe): nur in „PV-Ladebegrenzung“ und
„Entladen sperren“ lesbar, sonst „unavailable“; beim Wählen von „PV-Ladebegrenzung“ steht sie erst auf dem Maximum (mit
``block_max`` auch beim Wechsel auf „Entladen sperren“). ``zahl_modell="immer"``: immer lesbar, behält ihren Wert (wie der
Nachbau im Wegwerf-HA). Nicht verfügbare Entitäten überspringt HA ohne Fehler. ``verloren``: Schreiben scheitert
(Modbus); ``stumm``: Schreiben „gelingt“, ändert aber nichts (je Entität oder alle). ``einheit="kW"``: Akku-Leistung in kW.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

LG = B.kern_laden("lade_grenze_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "lade_grenze.json"
U = B.U

SOC, POWER = "sensor.byd_soc", "sensor.byd_power"
STUFE, WERTE, MERKER = "input_select.akku_lade_grenze", "input_text.akku_lade_grenze_werte", "input_text.akku_lade_grenze_merker"
MODUS, EINGRIFF = "input_select.akku_modus", "input_boolean.akku_bremse_eingriff"
BSTUFE, BGRENZE = "input_select.akku_lade_bremse", "input_number.akku_bremse_grenze"
STM, PVL = "select.steuermodus", "number.pv_ladegrenze"
BACKUP, NETZ = "binary_sensor.notstrom", "sensor.netzstatus"
TUERME = "sensor.byd_towers"  # Vorgabe des Blueprints (ab 1.63.0); in allen Szenarien 2 Türme, wenn nicht anders gesetzt
PV, BLOCK, AUTO = "pv_charge_limit", "block_discharging", "auto"
OPTIONEN = [AUTO, PV, "charge_from_grid", "discharge_to_grid", BLOCK, "block_charging"]
ST = (None, "steuerung")  # von einer anderen Automation geschaltet
FREMD = (None, "fremd")


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.pv = float(k.get("pv", 6000))
        self.modell = k.get("zahl_modell", "nur_pv")
        self.maxw = float(k.get("max", 12800))
        wr = k.get("wr", AUTO)
        pvl = k.get("pvl")
        if pvl is None:
            pvl = self.maxw if (self.modell == "immer" or wr in (PV, BLOCK)) else "unavailable"
        for e, v in {SOC: k.get("soc", 85), POWER: "0", STUFE: k.get("stufe", "Aktiv"), WERTE: k.get("werte", ""),
                     MERKER: k.get("merker", ""), MODUS: k.get("modus", "Automatik"), EINGRIFF: k.get("eingriff", "off"),
                     BSTUFE: k.get("bstufe", "Aus"), BGRENZE: str(float(k.get("bgrenze", 0))), STM: wr,
                     PVL: str(float(pvl)) if pvl != "unavailable" else pvl, BACKUP: k.get("backup", "off"),
                     NETZ: k.get("netz", "on_grid"), TUERME: k.get("tuerme", "2")}.items():
            self.set(e, v, None, init=True)
        self.attrs[POWER] = {"unit_of_measurement": k.get("einheit", "W")}
        self.attrs[STM] = {"options": list(OPTIONEN)}
        self.attrs[PVL] = {"min": 0.0, "max": self.maxw, "step": 100.0}
        self.verloren = [(B.zeit(a), B.zeit(b), x) for a, b, *x in k.get("verloren", ())]
        self.p_weg = [(B.zeit(a), B.zeit(b)) for a, b in k.get("p_weg", ())]
        self.stumm = [(B.zeit(a), B.zeit(b), x) for a, b, *x in k.get("stumm", ())]
        self._leistung()
        for e, x in k.get("seit", {}).items():  # Sekunden seit der letzten Änderung (sonst 0)
            self.changed[e] = B.T0 - B.timedelta(seconds=x)

    def eingaben_vorgabe(self):
        return {"soc_entity": SOC, "power_entity": POWER, "cap_mode_entity": STUFE, "cap_values_entity": WERTE,
                "cap_memo_entity": MERKER, "mode_entity": MODUS, "brake_active_entity": EINGRIFF, "brake_mode_entity": BSTUFE,
                "brake_limit_entity": BGRENZE, "storage_mode_entity": STM, "pv_limit_entity": PVL,
                "backup_entities": [BACKUP], "grid_status_entities": [NETZ], "towers_entity": TUERME}

    def _leistung(self):
        laden = self.pv
        if self.st[STM] in (PV, BLOCK) and B._is_number(self.st[PVL]):
            laden = min(laden, float(self.st[PVL]))
        neu = str(-round(laden) / 1000 if self.kw.get("einheit") == "kW" else float(-round(laden)))
        if any(a <= self.now < b for a, b in self.p_weg):
            neu = "unavailable"
        if self.st.get(POWER) != neu and self.aus is not None:
            self.set(POWER, neu, None)
        else:
            self.st[POWER] = neu

    def nach_zustand(self, e, old, new, user, parent):
        """fronius_modbus: Die Zahl folgt dem Steuermodus (auch wenn ihn jemand anderes umstellt). Ist der Wechselrichter
        kurz nicht erreichbar, ist es auch die Zahl; danach hat sie wieder ihren alten Wert."""
        if e != STM or self.modell != "nur_pv":
            return
        if new in ("unavailable", "unknown"):
            self.zahl_vorher = self.st[PVL]
            self.set(PVL, "unavailable", None, parent="fronius")
        elif old in ("unavailable", "unknown") and getattr(self, "zahl_vorher", None) is not None:
            self.set(PVL, self.zahl_vorher, None, parent="fronius")
            self.zahl_vorher = None
        elif new == PV:
            self.set(PVL, str(self.maxw), None, parent="fronius")
        elif new == BLOCK:
            if self.kw.get("block_max") or not B._is_number(self.st[PVL]):
                self.set(PVL, str(self.maxw), None, parent="fronius")
        elif self.st[PVL] != "unavailable":
            self.set(PVL, "unavailable", None, parent="fronius")

    def physik(self):
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent="lg")
        for t, pv in self.kw.get("pv_ab", ()):
            if B.zeit(t) == self.now:
                self.pv = float(pv)
        self._leistung()

    def _fenster(self, liste, ent):
        return any(a <= self.now < b and (not x or ent in x) for a, b, x in liste)

    def _dienst(self, a, ent, data):
        if a in ("select.select_option", "number.set_value"):
            assert ent in (STM, PVL), f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return  # HA überspringt nicht verfügbare Entitäten ohne Fehler
            if self._fenster(self.verloren, ent):
                raise TimeoutError("Modbus: keine Antwort")
            wert = data["option"] if a.startswith("select") else str(float(data["value"]))
            if a.startswith("select") and wert not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {wert} is not valid")
            if a.startswith("number") and not 0 <= float(wert) <= self.maxw:
                raise ValueError(f"Value {wert} is outside valid range")
            if self._fenster(self.stumm, ent):
                return
            self.pending.append((self.now + B.timedelta(seconds=1), ent, wert))
        elif a == "input_text.set_value":
            assert ent == MERKER, ent
            assert len(str(data["value"])) <= 120, data
            self.set(ent, data["value"], None, parent="lg")
        elif a.startswith("script."):
            pass
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = LG.LadeGrenzeRollen(soc=SOC, leistung=POWER, stufe=STUFE, merker=MERKER, modus=MODUS, steuermodus=STM, pv_grenze=PVL,
                            werte=e.get("cap_values_entity", WERTE), bremse_eingriff=EINGRIFF, bremse_stufe=BSTUFE,
                            bremse_grenze=BGRENZE, backup=tuple(e.get("backup_entities", [BACKUP])),
                            netzstatus=tuple(e.get("grid_status_entities", [NETZ])), tuerme=e.get("towers_entity", TUERME))
    skript = e["release_actions"][0]["action"] if e.get("release_actions") else None
    return LG.LadeGrenze(r, LG.LadeGrenzeEinstellungen(opt_auto=e.get("option_auto", AUTO), opt_pv_grenze=e.get("option_pv_limit", PV),
                                                       opt_sperren=e.get("option_block", BLOCK), skript=skript, sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if any(t in m for t in teile)]


def zahlen(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value" and x[3] == PVL]


def modi(s):
    return [x[4]["option"] for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else {}


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    SKRIPT = {"eingaben": {"release_actions": [{"action": "script.raten_zuruecksetzen"}]}}

    # ---- begrenzen ----
    def c1(s):
        m = merker(s)
        return (zahlen(s) == [5000] and modi(s) == [PV] and s.st[STM] == PV and s.st[PVL] == "5000.0" and m.get("s") == "an"
                and m.get("w") == 5000 and s.st[POWER] == "-5000.0" and bool(logs(s, "auf 5 kW ·", "to 5 kW ·"))), \
            f"Zahlen {zahlen(s)}, Merker {s.st[MERKER]}, Logbuch {s.logbuch}"
    add("1 lädt 6 kW ab 85 %: begrenzen auf 5 kW, danach ruhig", 4, c1)

    def c2(s):
        return (s.st[STM] == AUTO and s.st[MERKER] == "" and zahlen(s)[-1:] == [12800.0] and bool(logs(s, "lädt nicht mehr", "no longer"))
                and any(x[2] == "script.raten_zuruecksetzen" for x in s.spur if x[1] == "dienst")), f"Logbuch {s.logbuch}"
    add("2 Wolke: 2 min ohne Laden → lösen (Maximum, auto, Skript)", 8, c2, **SKRIPT, pv_ab=[(120, 20)])

    def c3(s):
        return s.st[STM] == AUTO and bool(logs(s, "Ladestand unter 77 %", "below 77 %")), f"Logbuch {s.logbuch}"
    add("3 Ladestand fällt unter Start − 3: lösen", 4, c3, ereignisse=[(100, SOC, "76.5", None)])

    def c4(s):
        return s.st[STM] == PV and not logs(s, "gelöst", "released"), f"Logbuch {s.logbuch}"
    add("4 Ladestand 78 % (zwischen Start − 3 und Start): bleibt begrenzt", 4, c4, ereignisse=[(100, SOC, "78", None)])

    def c5(s):
        return not s.spur or all(x[1] != "dienst" for x in s.spur), f"Spur {s.spur[:3]}"
    add("5 Ladestand 79 %: nicht begrenzen", 3, c5, soc=79)

    def c6(s):
        return zahlen(s)[-1:] == [5000] and s.st[STM] == PV, f"Zahlen {zahlen(s)}"
    add("6 immer: begrenzt auch bei 10 %", 3, c6, soc=10, werte='{"p":5000,"s":80,"a":1}')

    def c7(s):
        return s.st[STM] == AUTO and not modi(s), f"Spur {s.spur[:3]}"
    add("7 lädt 3,9 kW (unter 80 % der Grenze): nicht begrenzen", 3, c7, pv=3900)

    def c8(s):
        return zahlen(s) == [5000] and s.st[POWER] == "-4000.0", f"Zahlen {zahlen(s)}"
    add("8 lädt genau 4 kW (80 %): begrenzen", 3, c8, pv=4000)

    # ---- Stufen ----
    def c9(s):
        return (s.st[STM] == AUTO and s.st[MERKER] == "" and bool(logs(s, "Stufe „Aus“", "stage “Off”"))), f"Logbuch {s.logbuch}"
    add("9 Stufe auf Aus während der Grenze: sofort lösen", 4, c9, ereignisse=[(100, STUFE, "Aus", U)])

    def c10(s):
        m = merker(s)
        return (s.st[STM] == AUTO and m.get("s") == "beob" and bool(logs(s, "Stufe „Nur beobachten“", "stage “Observe”"))
                and bool(logs(s, "nur beobachtet", "observed only"))), f"Merker {s.st[MERKER]}, Logbuch {s.logbuch}"
    add("10 Aktiv → Nur beobachten: lösen, dann beobachten", 5, c10, ereignisse=[(100, STUFE, "Nur beobachten", U)])

    def c11(s):
        return (not modi(s) and not zahlen(s) and len(logs(s, "würde die Ladeleistung", "would limit")) == 1
                and len(logs(s, "würde lösen", "would release")) == 1 and s.st[STM] == AUTO), f"Logbuch {s.logbuch}"
    add("11 Nur beobachten: würde begrenzen, Wolke → würde lösen", 5, c11, stufe="Nur beobachten", pv_ab=[(150, 3000)])

    def c12(s):
        return (len(logs(s, "würde die Ladeleistung", "would limit")) == 1 and merker(s).get("b") == 1), f"Logbuch {s.logbuch}"
    add("12 Nur beobachten: 5,05 kW noch nicht (Grenze + 100 W), 5,2 kW dann schon", 4, c12, stufe="Nur beobachten", pv=5050,
        pv_ab=[(100, 5200)])

    def c13(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("13 Stufe Aus, Merker leer: der Takt läuft gar nicht", 3, c13, stufe="Aus")

    def c14(s):
        return (s.st[MERKER] == "" and bool(logs(s, "wieder auf „auto“", "on “auto” again"))), f"Logbuch {s.logbuch}"
    add("14 Stufe Aus, Merker liegengeblieben: aufräumen", 2, c14, stufe="Aus", merker='{"s":"an","w":5000,"t":1}')

    def c15(s):
        return s.st[MERKER] == "" and not s.logbuch, f"Merker {s.st[MERKER]}, Logbuch {s.logbuch}"
    add("15 Merker „beob“, Stufe Aktiv, lädt nicht: Merker leeren", 2, c15, pv=0, merker='{"s":"beob","b":0,"w":5000,"t":1}')

    # ---- Stromausfall ----
    def c16(s):
        return s.st[STM] == AUTO and bool(logs(s, "Stromausfall", "power outage")), f"Logbuch {s.logbuch}"
    add("16 Notstrom (Schalt-Sensor) während der Grenze: lösen", 4, c16, ereignisse=[(100, BACKUP, "on", None)])

    def c17(s):
        return s.st[STM] == AUTO and bool(logs(s, "Stromausfall", "power outage")), f"Logbuch {s.logbuch}"
    add("17 Netzstatus off_grid_operating: lösen", 4, c17, ereignisse=[(100, NETZ, "off_grid_operating", None)])

    def c18(s):
        return not modi(s), f"Spur {s.spur[:3]}"
    add("18 Notstrom von Anfang an: nicht begrenzen", 2, c18, backup="on")

    # ---- andere Modi ----
    def c19(s):
        return (s.st[MERKER] == "" and bool(logs(s, "Pause: Speicher-Steuermodus steht auf „charge_from_grid“",
                                                  "Pause: storage control mode is “charge_from_grid”"))
                and modi(s) == [PV]), f"Logbuch {s.logbuch}, Modi {modi(s)}"
    add("19 Laden aus Netz übernimmt: Pause, Merker leer", 4, c19,
        ereignisse=[(100, MODUS, "Laden aus Netz", U), (102, STM, "charge_from_grid", ST)])

    def c20(s):
        return modi(s) == [PV, PV] and s.st[STM] == PV, f"Modi {modi(s)}, Logbuch {s.logbuch}"
    add("20 nach Laden aus Netz zurück auf Automatik: greift wieder", 6, c20,
        ereignisse=[(100, MODUS, "Laden aus Netz", U), (102, STM, "charge_from_grid", ST), (200, MODUS, "Automatik", None),
                    (202, STM, AUTO, ST)])

    def c21(s):
        return (s.st[MERKER] == "" and bool(logs(s, "wieder auf „auto“", "on “auto” again")) and modi(s) == [PV]), \
            f"Logbuch {s.logbuch}, Modi {modi(s)}"
    add("21 jemand stellt auf auto, Akku lädt nur 3 kW: Merker leer", 5, c21, ereignisse=[(100, STM, AUTO, FREMD)],
        pv_ab=[(100, 3000)])

    def c21b(s):
        return (merker(s).get("s") == "an" and modi(s) == [PV, PV] and not logs(s, "wieder auf", "again")), \
            f"Logbuch {s.logbuch}, Modi {modi(s)}"
    add("21b jemand stellt auf auto (Zurücksetzen), Akku lädt weiter stark: gleich neu begrenzen", 5, c21b,
        ereignisse=[(100, STM, AUTO, FREMD)])

    def c22(s):
        return not s.logbuch[1:] and merker(s).get("s") == "an", f"Logbuch {s.logbuch}"
    add("22 Steuermodus kurz nicht verfügbar: nichts tun", 4, c22,
        ereignisse=[(100, STM, "unavailable", (None, "fronius")), (160, STM, PV, (None, "fronius"))])

    def c23(s):
        return modi(s) == [PV] and not logs(s, "Pause", "wieder auf", "again"), f"Logbuch {s.logbuch}"
    add("23 auto und gleich wieder PV-Ladebegrenzung (unter 10 s): kein Auslöser „wr“", 4, c23,
        ereignisse=[(100, STM, AUTO, FREMD), (105, STM, PV, FREMD)], zahl_modell="immer")

    # ---- Laden & Halten (Entladen sperren) ----
    def c24(s):
        return (s.st[STM] == BLOCK and merker(s).get("s") == "an" and "g" not in merker(s) and zahlen(s) == [5000]), \
            f"Merker {s.st[MERKER]}, Zahlen {zahlen(s)}"
    add("24 Laden & Halten sperrt, Zahl bleibt 5 kW: nichts zu tun", 5, c24, ereignisse=[(100, STM, BLOCK, ST)])

    def c25(s):
        m = merker(s)
        return (s.st[STM] == BLOCK and m.get("g") == "halten" and zahlen(s) == [5000, 5000]
                and bool(logs(s, "während das Entladen gesperrt ist", "while discharging is blocked"))), f"Merker {s.st[MERKER]}, Zahlen {zahlen(s)}"
    add("25 Laden & Halten sperrt, Zahl springt aufs Maximum: Grenze in der Sperre", 5, c25, block_max=True,
        ereignisse=[(100, STM, BLOCK, ST)])

    def c26(s):
        return (s.st[STM] == BLOCK and s.st[MERKER] == "" and zahlen(s)[-1:] == [12800.0]
                and bool(logs(s, "das Entladen bleibt gesperrt", "discharging stays blocked"))), f"Logbuch {s.logbuch}"
    add("26 in der Sperre unter Start − 3: Maximum, Sperre bleibt", 6, c26, block_max=True,
        ereignisse=[(100, STM, BLOCK, ST), (200, SOC, "70", None)])

    def c27(s):
        return (s.st[STM] == BLOCK and bool(logs(s, "gelöst (anderer Akku-Modus)", "released (other battery mode)"))), \
            f"Logbuch {s.logbuch}"
    add("27 in der Sperre, Akku-Modus nicht Automatik: lösen mit „anderer Akku-Modus“", 6, c27, block_max=True,
        ereignisse=[(100, STM, BLOCK, ST), (200, MODUS, "Entladen", U)])

    def c28(s):
        return (modi(s) == [PV, PV] and s.st[STM] == PV and not merker(s).get("g")), f"Modi {modi(s)}, Merker {s.st[MERKER]}"
    add("28 Laden & Halten endet (auto): greift wieder", 7, c28, block_max=True,
        ereignisse=[(100, STM, BLOCK, ST), (220, STM, AUTO, ST)])

    def c29(s):
        return s.st[STM] == BLOCK and merker(s).get("g") == "halten" and zahlen(s) == [5000], f"Zahlen {zahlen(s)}"
    add("29 Sperre von Anfang an, Zahl auf dem Maximum: begrenzt in der Sperre", 3, c29, wr=BLOCK)

    # ---- Lade-Bremse ----
    def c30(s):
        return not s.spur[1:] or all(x[1] != "dienst" or x[3] == MERKER for x in s.spur), f"Spur {s.spur[:4]}"
    add("30 Lade-Bremse greift (Merker an, PV-Ladebegrenzung): nichts schreiben", 3, c30, wr=PV, pvl=3000, eingriff="on",
        bstufe="Aktiv", bgrenze=3000)

    def c31(s):
        return not modi(s), f"Modi {modi(s)}"
    add("31 Lade-Bremse Aktiv mit Grenze, Merker aus, auto: nicht begrenzen", 3, c31, bstufe="Aktiv", bgrenze=3200)

    def c32(s):
        return (zahlen(s)[-1:] == [5000] and s.st[STM] == PV and merker(s).get("s") == "an"), f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
    add("32 Lade-Bremse gibt zurück (Zahl auf w, Merker aus): Takt prüft nach", 5, c32,
        merker='{"s":"an","w":5000,"t":1}', wr=PV, pvl=3000, eingriff="on", bstufe="Aktiv", bgrenze=3000,
        ereignisse=[(100, PVL, "4600.0", (None, "lade_bremse")), (101, EINGRIFF, "off", (None, "lade_bremse")),
                    (102, BGRENZE, "0.0", (None, "lade_bremse"))])

    def c33(s):
        return modi(s) == [PV] and zahlen(s) == [5000], f"Spur {[x[:3] for x in s.spur]}"
    add("33 Lade-Bremse löst ganz auf auto: 10 s später begrenzt „bremse_frei“", 3, c33, wr=PV, pvl=3000, eingriff="on",
        bstufe="Aktiv", bgrenze=3000,
        ereignisse=[(40, STM, AUTO, (None, "lade_bremse")), (41, EINGRIFF, "off", (None, "lade_bremse")),
                    (41, BGRENZE, "0.0", (None, "lade_bremse"))])

    def c34(s):
        return (merker(s).get("s") == "an" and not modi(s)), f"Merker {s.st[MERKER]}, Spur {s.spur[:3]}"
    add("34 PV-Ladebegrenzung ohne Merker, Lade-Bremse aus: Grenze übernehmen", 3, c34, wr=PV, pvl=5000)

    # ---- Zahl nachstellen und Werte ----
    def c35(s):
        return (zahlen(s)[-1:] == [5000] and bool(logs(s, "stand auf 3000 W", "was 3000 W"))), f"Logbuch {s.logbuch}"
    add("35 jemand stellt die Zahl auf 3 kW: nachstellen", 4, c35, ereignisse=[(100, PVL, "3000.0", FREMD)])

    def c36(s):
        return (zahlen(s)[-1:] == [4000] and merker(s).get("w") == 4000 and bool(logs(s, "jetzt auf 4 kW (geändert)", "to 4 kW now"))), \
            f"Logbuch {s.logbuch}"
    add("36 Grenze in der Karte auf 4 kW: sofort nachstellen (Auslöser „einstellung“)", 4, c36,
        ereignisse=[(100, WERTE, '{"p":4000,"s":80,"a":0}', U)])

    def c37(s):
        return zahlen(s) == [12800], f"Zahlen {zahlen(s)}"
    add("37 Grenze 20 kW: höchstens das Maximum der Zahl", 3, c37, pv=13000, werte='{"p":20000}')

    def c38(s):
        return zahlen(s) == [10000] and bool(logs(s, "auf 10 kW ·", "to 10 kW ·")), f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
    add("38 Maximum der Zahl 10 kW, Grenze 12 kW: nach dem Wählen gekürzt", 4, c38, pv=13000, max=10000, werte='{"p":12000}')

    def c39(s):
        return zahlen(s) == [5000], f"Zahlen {zahlen(s)}"
    add("39 Werte kaputt (p = Text): 5 kW", 3, c39, werte='{"p":"viel","s":"x"}')

    def c40(s):
        return zahlen(s) == [100] and bool(logs(s, "auf 0,1 kW", "to 0.1 kW")), f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
    add("40 Grenze 0 W: mindestens 100 W", 3, c40, werte='{"p":0}')

    def c41(s):
        return zahlen(s) == [4500] and bool(logs(s, "auf 4,5 kW", "to 4.5 kW")), f"Logbuch {s.logbuch}"
    add("41 Grenze 4,5 kW: Text mit Komma", 3, c41, werte='{"p":4500}')

    # ---- Fehler beim Schreiben ----
    def c42(s):
        return (s.st[STM] == AUTO and len([x for x in s.spur if x[1] == "meldung"]) == 1
                and len(logs(s, "lädt ohne Grenze", "without a limit")) == 1 and len(modi(s)) >= 9), \
            f"Merker {s.st[MERKER]}, Modi {len(modi(s))}, Logbuch {s.logbuch}"
    add("42 PV-Ladebegrenzung lässt sich nicht wählen (Modbus): Warnung einmal, Versuche still", 5, c42, verloren=[(0, 400, STM)])

    def c43(s):
        return (s.st[STM] == AUTO and len([x for x in s.spur if x[1] == "meldung"]) == 1), f"Spur {[x[:3] for x in s.spur][:12]}"
    add("43 Wählen „gelingt“, ändert nichts: Warnung", 3, c43, stumm=[(0, 400, STM)])

    def c44(s):
        return (s.st[STM] == PV and s.st[PVL] == "5000.0" and bool(logs(s, "neuer Versuch", "next attempt"))
                and bool(logs(s, "auf 5 kW nachgestellt", "set back to 5 kW"))), f"Logbuch {s.logbuch}"
    add("44 Zahl lässt sich nach dem Wählen nicht stellen: nächster Takt stellt nach", 4, c44, verloren=[(0, 60, PVL)])

    def c45(s):
        m = merker(s)
        return (s.st[STM] == PV and m.get("s") == "an" and m.get("f", 0) > 0 and len([x for x in s.spur if x[1] == "meldung"]) == 1), \
            f"Merker {s.st[MERKER]}, Logbuch {s.logbuch}"
    add("45 Lösen: auto lässt sich nicht stellen → Warnung, Merker bleibt „an“", 6, c45, ereignisse=[(100, SOC, "70", None)],
        stumm=[(100, 900, STM)])

    def c46(s):
        return (s.st[STM] == AUTO and s.st[MERKER] == "" and len([x for x in s.spur if x[1] == "meldung"]) == 1), f"Logbuch {s.logbuch}"
    add("46 Lösen: erst klappt auto nicht, später schon", 8, c46, ereignisse=[(100, SOC, "70", None)], stumm=[(100, 200, STM)])

    def c47(s):
        return (s.st[STM] == BLOCK and bool(logs(s, "ließ sich nicht auf 5000 W", "could not be set to 5000 W"))
                and merker(s).get("f", 0) > 0), f"Logbuch {s.logbuch}, Merker {s.st[MERKER]}"
    add("47 in der Sperre: Zahl lässt sich nicht stellen → Achtung", 4, c47, block_max=True, verloren=[(100, 400, PVL)],
        ereignisse=[(100, STM, BLOCK, ST)])

    # ---- Neustart, Lauf verworfen, Leerlauf ----
    def c48(s):
        return s.st[STM] == PV and zahlen(s) == [5000], f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
    add("48 Neustart während der Grenze: Start prüft, nichts zu tun", 4, c48, ha_aus=[(100, 140)])

    def c49(s):
        return s.st[STM] == PV and zahlen(s)[-1:] == [5000], f"Spur {[x[:3] for x in s.spur]}"
    add("49 Neustart mitten im Begrenzen (Merker schon da): nächster Lauf macht weiter", 4, c49, ha_aus=[(16, 40)])

    def c50(s):
        return bool(s.verworfen), f"verworfen {s.verworfen[:2]}"
    add("50 Einstellung geändert, während ein Lauf läuft: verfällt", 3, c50, ereignisse=[(16, WERTE, '{"p":4800}', U)])

    def c51(s):
        m = merker(s)
        return (s.st[STM] == PV and "q" not in m and not logs(s, "gelöst", "released")), f"Merker {s.st[MERKER]}"
    add("51 kurze Wolke (60 s): Leerlauf gemerkt und wieder vergessen", 5, c51, pv_ab=[(100, 20), (160, 6000)])

    def c52(s):
        return s.st[STM] == PV and merker(s).get("q", 0) > 0 and not logs(s, "gelöst", "released"), f"Merker {s.st[MERKER]}"
    add("52 lädt nicht, aber erst 60 s: bleibt", 3, c52, pv_ab=[(100, 0)])

    def c53(s):
        return s.st[STM] == AUTO and zahlen(s)[-1:] == [12800], f"Zahlen {zahlen(s)}"
    add("53 Zahl immer lesbar (Nachbau): lösen schreibt das Maximum", 7, c53, zahl_modell="immer", ereignisse=[(100, SOC, "70", None)])

    def c54(s):
        return not modi(s) and not s.logbuch, f"Spur {s.spur[:3]}"
    add("54 ohne Notstrom-Sensoren, anderer Akku-Modus: nichts", 2, c54, modus="Laden aus Netz",
        eingaben={"backup_entities": [], "grid_status_entities": []})

    def c55(s):
        return s.st[STM] == AUTO and bool(logs(s, "Stufe „unavailable“", "stage “unavailable”")), f"Logbuch {s.logbuch}"
    add("55 Stufen-Helfer nicht verfügbar während der Grenze: lösen", 4, c55, ereignisse=[(100, STUFE, "unavailable", None)])

    # ---- gezielt aus der Fehlerprobe ----
    def c56(s):
        return bool(logs(s, "würde lösen", "would release")) and s.logbuch[-1][0].second == 26, f"Logbuch {s.logbuch}"
    add("56 Nur beobachten: Merker der Bremse geht aus, 10 s später ein Lauf („bremse_frei“)", 2, c56, stufe="Nur beobachten",
        eingriff="on", ereignisse=[(16, EINGRIFF, "off", (None, "lade_bremse"))], pv_ab=[(16, 3000)])

    def c57(s):
        return bool(logs(s, "würde lösen", "would release")) and s.logbuch[-1][0].second == 45, f"Logbuch {s.logbuch}"
    add("57 Nur beobachten: Merker der Bremse geht an – kein Lauf vor dem Takt", 2, c57, stufe="Nur beobachten",
        ereignisse=[(16, EINGRIFF, "on", (None, "lade_bremse"))], pv_ab=[(16, 3000)])

    def c58(s):
        zeile = [(int((z - B.T0).total_seconds()), m) for z, m in s.logbuch if "gelöst" in m or "released" in m]
        return (s.st[STM] == AUTO and len(zeile) == 1 and 1005 <= zeile[0][0] < 1040
                and zeile[0][1] in ("gelöst (Ladestand nicht lesbar) · lädt 5 kW · Ladestand –",
                                    "released (state of charge not readable) · charging 5 kW · state of charge –")), f"{zeile}"
    add("58 Ladestand seit 15 min nicht verfügbar während der Grenze: lösen", 18, c58, ereignisse=[(100, SOC, "unavailable", None)])

    def c59(s):
        return zahlen(s) == [5000], f"Zahlen {zahlen(s)}"
    add("59 Lade-Bremse beobachtet nur (Grenze im Helfer): begrenzen", 3, c59, bstufe="Nur beobachten", bgrenze=3200)

    def c60(s):
        return zahlen(s) == [5000], f"Zahlen {zahlen(s)}"
    add("60 Ladestand genau 80 %: begrenzen", 3, c60, soc=80)

    def c61(s):
        return s.st[STM] == PV and not logs(s, "gelöst", "released"), f"Logbuch {s.logbuch}"
    add("61 anderer Akku-Modus und Stufe Aus: Lade-Grenze schreibt nicht (Steuerung übernimmt)", 4, c61,
        ereignisse=[(100, MODUS, "Laden aus Netz", U), (101, STUFE, "Aus", U)])

    def c62(s):
        return s.st[STM] == AUTO and not [x for x in s.spur if x[2] == "number.set_value" and x[0] > 60], f"Spur {[x[:3] for x in s.spur]}"
    add("62 Zahl nicht verfügbar, Steuermodus PV-Ladebegrenzung: lösen ohne Zahl", 2, c62, wr=PV, pvl="unavailable", soc=70,
        merker='{"s":"an","w":5000,"t":1}')

    def c63(s):
        return s.st[STM] == AUTO and bool(s.fehlversuche) and not s.errors, f"Fehlversuche {s.fehlversuche[:2]}, Abbrüche {s.errors[:1]}"
    add("63 Lösen: auto scheitert einmal (Modbus), zweiter Versuch klappt", 5, c63, ereignisse=[(100, SOC, "70", None)],
        verloren=[(100, 115, STM)])

    def c64(s):
        return s.st[STM] == PV and not logs(s, "gelöst", "released"), f"Merker {s.st[MERKER]}"
    add("64 lädt 80 W (über 50 W): kein Leerlauf", 5, c64, pv_ab=[(100, 80)])

    def c65(s):
        return zahlen(s) == [5000] and s.st[PVL] == "3000.0", f"Zahlen {zahlen(s)}"
    add("65 anderer Akku-Modus, Zahl verstellt: nicht nachstellen", 4, c65,
        ereignisse=[(100, MODUS, "Laden aus Netz", U), (101, PVL, "3000.0", FREMD)])

    def c66(s):
        return zahlen(s) == [5000] and s.st[PVL] == "5040.0", f"Zahlen {zahlen(s)}"
    add("66 Zahl 40 W daneben: in Ordnung", 4, c66, ereignisse=[(100, PVL, "5040.0", FREMD)])

    def c67(s):
        return len(logs(s, "ließ sich nicht auf 5 kW", "could not be set to 5 kW")) == 1, f"Logbuch {s.logbuch}"
    add("67 Nachstellen scheitert mehrmals: Achtung nur einmal in 30 min", 6, c67, verloren=[(100, 900, PVL)],
        ereignisse=[(100, PVL, "3000.0", FREMD)])

    def c68(s):
        return "g" not in merker(s) and merker(s).get("s") == "an", f"Merker {s.st[MERKER]}"
    add("68 PV-Ladebegrenzung mit Merker „halten“: Merker ohne g", 2, c68, wr=PV, pvl=5000,
        merker='{"s":"an","w":5000,"t":1,"g":"halten"}')

    def c69(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("69 Entladen sperren, Zahl nicht verfügbar: nichts", 2, c69, wr=BLOCK, pvl="unavailable")

    def c70(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("70 Entladen sperren, Zahl 3 kW (fremd), Ladestand 50 %, Merker leer: nichts", 2, c70, wr=BLOCK, pvl=3000, soc=50)

    def c71(s):
        return zahlen(s)[-1:] == [10000.0] and s.st[STM] == BLOCK, f"Zahlen {zahlen(s)}"
    add("71 in der Sperre lösen bei Maximum 10 kW", 6, c71, block_max=True, max=10000,
        ereignisse=[(100, STM, BLOCK, ST), (200, SOC, "70", None)])

    def c72(s):
        return not logs(s, "würde lösen", "would release"), f"Logbuch {s.logbuch}"
    add("72 Nur beobachten, würde begrenzen, lädt dann 4,5 kW: bleibt dabei", 4, c72, stufe="Nur beobachten", pv_ab=[(100, 4500)])

    def c73(s):
        return not logs(s, "würde lösen", "would release"), f"Logbuch {s.logbuch}"
    add("73 Nur beobachten, würde begrenzen, Ladestand 78 %: bleibt dabei", 4, c73, stufe="Nur beobachten",
        ereignisse=[(100, SOC, "78", None)])

    # 1.x dev/b102 g15: eine eigene Lade-Bremse ohne den Merker „greift ein“ senkt die Zahl. Die Grenze wartet, solange die
    # Bremse eine Grenze hat (Stufe Aktiv und Grenze > 0), und stellt danach selbst wieder p ein (Zweig 3, ± 60 W).
    def c74(s):
        z = [x for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value" and x[3] == PVL]
        return (zahlen(s) == [5000] and z[0][0] >= 100 and not modi(s) and s.st[PVL] == "5000.0"
                and bool(logs(s, "stand auf 3000 W", "was 3000 W"))), f"Spur {[x[:4] for x in s.spur]}, Logbuch {s.logbuch}"
    add("74 eigene Lade-Bremse ohne Merker senkt die Zahl (1.x g15): warten, solange sie eine Grenze hat, dann nachstellen",
        4, c74, merker='{"s":"an","w":5000,"t":1}', wr=PV, pvl=5000, bstufe="Aktiv",
        ereignisse=[(20, BGRENZE, "3000.0", (None, "lade_bremse")), (20, PVL, "3000.0", (None, "lade_bremse")),
                    (100, BGRENZE, "0.0", (None, "lade_bremse"))])

    # ---- Grenze je Turm (1.x 1.63.0, Z-070) ----
    def je_turm(soll, kw_text):
        def c(s):
            return zahlen(s)[-1:] == [soll] and s.st[STM] == PV, f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
        return c
    add("75 je Turm, 2 Türme, 3 kW: 6 kW", 3, je_turm(6000, ""), pv=13000, werte='{"p":3000,"t":1}')
    add("76 je Turm, 4 Türme, 4 kW: 16 kW, höchstens das Maximum der Zahl", 3, je_turm(12800, ""), pv=13000, tuerme="4",
        werte='{"p":4000,"t":1}')
    add("77 je Turm, Anzahl nicht verfügbar: ein Turm", 3, je_turm(3000, ""), pv=13000, tuerme="unavailable", seit={TUERME: 900}, werte='{"p":3000,"t":1}')
    add("78 je Turm, Anzahl 5: ein Turm", 3, je_turm(3000, ""), pv=13000, tuerme="5", werte='{"p":3000,"t":1}')
    add("79 je Turm, Anzahl 0: ein Turm", 3, je_turm(3000, ""), pv=13000, tuerme="0", werte='{"p":3000,"t":1}')
    add("80 nicht je Turm (t = 0), 2 Türme: 3 kW", 3, je_turm(3000, ""), pv=13000, werte='{"p":3000,"t":0}')
    add("81 je Turm als Text „1“, Anzahl „3.0“: 9 kW", 3, je_turm(9000, ""), pv=13000, tuerme="3.0", werte='{"p":3000,"t":"1"}')
    add("82 je Turm, 3 Türme, 30 W: erst mal 3, dann mindestens 100 W", 3, je_turm(100, ""), pv=13000, tuerme="3",
        werte='{"p":30,"t":1}')
    add("83 je Turm, 1 Turm, 40 W: mindestens 100 W", 3, je_turm(100, ""), pv=13000, tuerme="1", werte='{"p":40,"t":1}')
    add("83b je Turm, Anzahl „2.5“: abgeschnitten auf 2 Türme", 3, je_turm(6000, ""), pv=13000, tuerme="2.5", werte='{"p":3000,"t":1}')

    def c84(s):
        return zahlen(s) == [10000] and bool(logs(s, "auf 10 kW ·", "to 10 kW ·")), f"Zahlen {zahlen(s)}, Logbuch {s.logbuch}"
    add("84 je Turm, 2 Türme, 6 kW, Maximum der Zahl 10 kW: nach dem Wählen gekürzt", 4, c84, pv=13000, max=10000,
        werte='{"p":6000,"t":1}')

    def c85(s):
        return zahlen(s)[-1:] == [6000] and bool(logs(s, "jetzt auf 6 kW (geändert)", "to 6 kW now")), f"Logbuch {s.logbuch}"
    add("85 je Turm in der Karte eingeschaltet: sofort nachstellen", 4, c85, pv=13000, werte='{"p":3000,"t":0}',
        ereignisse=[(100, WERTE, '{"p":3000,"s":80,"a":0,"t":1}', U)])

    # ---- Akku-Leistung in kW (1.x B-196, 1.74.0) ----
    def c86(s):
        return (c2(s)[0] and s.st[POWER] == "-0.02" and modi(s) == [PV, AUTO]
                and bool(logs(s, "auf 5 kW · lädt 6 kW", "to 5 kW · charging 6 kW"))), f"Leistung {s.st[POWER]}, Logbuch {s.logbuch}"
    add("86 Akku-Leistung in kW, wie 2: begrenzen, 2 min ohne Laden → lösen", 8, c86, **SKRIPT, pv_ab=[(120, 20)], einheit="kW")

    def c87(s):
        return zahlen(s) == [5000] and s.st[POWER] == "-4.0", f"Zahlen {zahlen(s)}"
    add("87 Akku-Leistung in kW, lädt genau 4 kW (80 %): begrenzen", 3, c87, pv=4000, einheit="kW")
    add("88 Akku-Leistung in kW, Nur beobachten, wie 11", 5, c11, stufe="Nur beobachten", pv_ab=[(150, 3000)], einheit="kW")

    # ---- 1.x 1.79.0: kurze Ausfälle der BYD-Sensoren (B-238) ----
    WEG = "unavailable"

    def wann(s, *teile):
        return [int((z - B.T0).total_seconds()) for z, m in s.logbuch if any(t in m for t in teile)]

    def c_ruhig(s):  # weder geschrieben noch gemeldet
        return not s.spur, f"Spur {s.spur[:4]}"

    def c_bleibt(s):
        return s.st[STM] == PV and s.st[PVL] == "5000.0" and merker(s).get("s") == "an" and not logs(s, "gelöst", "released"), f"{s.st[MERKER]} {s.logbuch}"

    def c_loest(sek, *grund):
        def c(s):
            return (wann(s, *(f"{'gelöst' if i == 0 else 'released'} ({g})" for i, g in enumerate(grund))) == [sek] and s.st[STM] == AUTO), f"{s.logbuch}"
        return c
    UNLESBAR = ("Ladestand nicht lesbar", "state of charge not readable")
    AN = dict(wr=PV, pvl=5000, merker='{"s":"an","w":5000,"t":1}')
    add("90 Ladestand 14 min nicht verfügbar: bleibt begrenzt", 18, c_bleibt, ereignisse=[(100, SOC, WEG, None), (940, SOC, "85", None)])
    add("90b … kommt mit 70 % wieder: löst erst dann", 10, lambda s: (s.st[STM] == AUTO and 400 <= wann(s, "gelöst", "released")[0] < 440, f"{s.logbuch}"),
        ereignisse=[(100, SOC, WEG, None), (400, SOC, "70", None)])
    add("90c genau 15 min zum Takt: löst", 1, c_loest(19, *UNLESBAR), **AN, soc=WEG, seit={SOC: 885})
    add("90d … 1 s weniger: erst im Takt darauf", 2, c_loest(49, *UNLESBAR), **AN, soc=WEG, seit={SOC: 884})
    add("91 auto, Ladestand kurz weg: begrenzt nicht neu", 3, c_ruhig, soc=WEG)
    add("91b … „immer“: begrenzt", 3, c1, soc=WEG, werte='{"p":5000,"s":80,"a":1}')
    add("91c … Merker „an“, aber der Wechselrichter steht auf auto: räumt auf, begrenzt nicht", 2, lambda s: (not modi(s) and s.st[MERKER] == "", f"{s.spur}"),
        soc=WEG, merker='{"s":"an","w":5000,"t":1}')
    add("92 eigene Grenze ohne Merker, Ladestand kurz weg, Zahl passt: übernimmt", 2, lambda s: (merker(s).get("w") == 5000 and not zahlen(s) and s.st[STM] == PV, f"{s.spur}"),
        wr=PV, pvl=5060, soc=WEG)
    add("92b … Zahl 61 W daneben: nicht ihre, löst", 2, lambda s: (s.st[STM] == AUTO and bool(logs(s, *UNLESBAR)), f"{s.spur}"), wr=PV, pvl=5061, soc=WEG)
    add("92c … 61 W darunter: ebenso", 2, lambda s: (s.st[STM] == AUTO and bool(logs(s, *UNLESBAR)), f"{s.spur}"), wr=PV, pvl=4939, soc=WEG)
    add("92d … mit Merker, Zahl weit daneben: stellt nach", 2, lambda s: (zahlen(s) == [5000] and s.st[STM] == PV, f"{s.spur}"), **{**AN, "pvl": 3000}, soc=WEG)
    # Leistung
    add("93 Wolke, dann die Leistung kurz weg: gelöst wird erst, wenn sie wieder da ist", 9, lambda s: (
        400 <= wann(s, "gelöst (lädt nicht mehr)", "released (no longer charging)")[0] < 435, f"{s.logbuch}"), pv_ab=[(100, 20)], p_weg=[(130, 400)])
    add("93b Leistung beim Laden kurz weg: kein Leerlauf gemerkt", 9, lambda s: (c_bleibt(s)[0] and "q" not in merker(s), f"{s.st[MERKER]}"), p_weg=[(130, 500)])
    add("93c … 15 min weg: zählt als 0 W, 2 min später gelöst", 21, lambda s: (
        s.st[STM] == AUTO and 1140 <= wann(s, "gelöst (lädt nicht mehr)", "released (no longer charging)")[0] < 1190, f"{s.logbuch}"), p_weg=[(130, 1300)])
    add("93d Leerlauf gemerkt, lädt inzwischen wieder: löst nicht", 2, lambda s: (c_bleibt(s)[0] and "q" not in merker(s), f"{s.spur}"),
        **{**AN, "merker": '{"s":"an","w":5000,"t":1,"q":%d}' % (int(B.T0.timestamp()) - 600)})
    add("93e auto, Leistung weg: begrenzt nicht", 3, c_ruhig, p_weg=[(0, 200)])
    # Zahl der Türme
    TURM = '{"p":3000,"t":1}'
    AN2 = dict(wr=PV, pvl=6000, merker='{"s":"an","w":6000,"t":1}', pv=13000, werte=TURM)
    add("94 je Turm, Anzahl kurz weg: die Grenze bleibt bei 6 kW", 5, lambda s: (s.st[PVL] == "6000.0" and not zahlen(s) and merker(s).get("w") == 6000, f"{s.spur}"),
        **AN2, ereignisse=[(20, TUERME, WEG, None)])
    add("94b … verstellt: zurück auf 6 kW", 5, lambda s: (zahlen(s) == [6000], f"{s.spur}"), **AN2, ereignisse=[(20, TUERME, WEG, None), (100, PVL, "9000.0", FREMD)])
    add("94c … 15 min weg: ein Turm, 3 kW", 18, lambda s: (zahlen(s) == [3000] and merker(s).get("w") == 3000, f"{s.spur}"), **AN2, ereignisse=[(20, TUERME, WEG, None)])
    add("94d … Merker „beob“: zählt nicht als Grenze", 3, c_ruhig, **{**AN2, "wr": AUTO, "merker": '{"s":"beob","b":1,"w":6000,"t":1}'}, stufe="Nur beobachten", tuerme=WEG)
    add("94e … Merker „beob“, dann „Aktiv“: begrenzt nicht, der Merker geht weg", 3, lambda s: (not zahlen(s) and s.st[STM] == AUTO and s.st[MERKER] == "", f"{s.spur}"),
        **{**AN2, "wr": AUTO, "merker": '{"s":"beob","b":1,"w":6000,"t":1}'}, tuerme=WEG)
    add("95 je Turm, Anzahl kurz weg, auto: begrenzt nicht", 3, c_ruhig, pv=13000, werte=TURM, tuerme=WEG)
    add("95b … nicht je Turm: begrenzt", 3, c1, tuerme=WEG)
    add("95c … PV-Ladebegrenzung ohne Merker, 9 kW: Finger weg", 3, c_ruhig, pv=13000, werte=TURM, tuerme=WEG, wr=PV, pvl=9000)
    add("95d … und der Ladestand ist auch weg: ebenso", 3, c_ruhig, pv=13000, werte=TURM, tuerme=WEG, soc=WEG, wr=PV, pvl=9000)
    add("95e … Entladen gesperrt, Zahl auf dem Maximum: ebenso", 3, c_ruhig, pv=13000, werte=TURM, tuerme=WEG, wr=BLOCK)
    add("95f … mit Merker: 6 kW auch in der Sperre", 3, lambda s: (zahlen(s) == [6000] and merker(s).get("g") == "halten", f"{s.spur}"), pv=13000, werte=TURM,
        tuerme=WEG, wr=BLOCK, merker='{"s":"an","w":6000,"t":1}')
    # Nur beobachten: Ein kurzer Ausfall schaltet nicht um
    BEOB = dict(stufe="Nur beobachten", merker='{"s":"beob","b":1,"w":5000,"t":1}')
    NICHT = dict(stufe="Nur beobachten", merker='{"s":"beob","b":0,"w":5000,"t":1}')
    add("96 würde begrenzen, Ladestand kurz weg: bleibt dabei", 5, c_ruhig, **BEOB, soc=WEG)
    add("96b … 15 min: würde lösen", 17, lambda s: (merker(s).get("b") == 0 and wann(s, "würde lösen", "would release") == [915]
                                                    and bool(logs(s, "Ladestand –", "state of charge –")), f"{s.logbuch}"), **BEOB, soc=WEG)
    add("96c … Leistung kurz weg: bleibt dabei", 5, c_ruhig, **BEOB, p_weg=[(0, 9999)])
    add("96d … 15 min: würde lösen", 17, lambda s: (merker(s).get("b") == 0, f"{s.logbuch}"), **BEOB, p_weg=[(0, 9999)])
    add("96e … Anzahl der Türme kurz weg, lädt nur noch 1 kW: bleibt dabei", 5, c_ruhig, **{**BEOB, "werte": TURM}, tuerme=WEG, pv=1000)
    add("97 würde nicht begrenzen, Ladestand kurz weg: bleibt dabei", 5, c_ruhig, **NICHT, soc=WEG)
    add("97b … Anzahl der Türme kurz weg, lädt 13 kW: bleibt dabei", 5, c_ruhig, **{**NICHT, "werte": TURM}, tuerme=WEG, pv=13000)

    # ---- 1.x 1.79.0: Beginn und Ende gleich sichern (B-251) ----
    def c_sichern(*vor):
        def c(s):
            d = [x for x in s.spur if x[1] == "dienst"]
            ist = [d[i - 1][4]["value"][:9] for i, x in enumerate(d) if x[2] == B.SICHERN]
            return ist == list(vor), f"{ist} {d}"
        return c
    AN_, ENDE = '{"s":"an"', ""
    add("98 Beginn sichert, das Lösen von selbst nicht", 8, c_sichern(AN_), pv_ab=[(120, 20)])
    add("98b ausgeschaltet: auch das Ende", 4, c_sichern(AN_, ENDE), ereignisse=[(100, STUFE, "Aus", U)])
    add("98c Beginn und Ende in der Sperre", 6, c_sichern(AN_, ENDE), wr=BLOCK, ereignisse=[(200, SOC, "70", None)])
    add("98d in der Sperre nachgestellt: nicht noch einmal", 5, c_sichern(AN_), block_max=True, ereignisse=[(100, STM, BLOCK, ST)])
    add("98e neuer Versuch bald nach einer Warnung: sichert nicht", 3, c_sichern(), merker='{"f":%d}' % (int(B.T0.timestamp()) - 600))
    add("98f … nach 30 Minuten wieder", 3, c_sichern(AN_), merker='{"f":%d}' % (int(B.T0.timestamp()) - 1785))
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
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "quelle": "1.x a2f6ff9", "szenarien": []}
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
