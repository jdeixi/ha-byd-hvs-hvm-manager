"""S-1 für die Ladesperre (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/ladesperre_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint, prüft die Erwartungen und schreibt dev/s1/golden/ladesperre.json
  python3 dev/s1/ladesperre_s1.py pruefen [-v]
      fährt dieselben Szenarien mit ladesperre_kern.py und vergleicht jede Spur mit der eingefrorenen

1.x hat für die Ladesperre keinen Ablauf-Test. Die Szenarien hier decken jeden Zweig des Blueprints ab (sperren, erneut
sperren, lösen bei Ende, lösen bei Schalter aus / anderem Modus, „lädt trotz Sperre“), dazu Fehler am Wechselrichter,
Neustart, liegengebliebene Schalter, eine volle Schlange, das Ende, während geladen oder entladen wird (ab 34), und die
Akku-Leistung in kW (ab 52; ``einheit``, ohne Angabe hat der Sensor keine).
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

LS = B.kern_laden("ladesperre_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "ladesperre.json"
U = B.U

HOLD, FLAG, MARKER = "input_boolean.akku_laden_halten", "input_boolean.akku_halten_ladesperre", "input_boolean.akku_ladesperre_eingriff"
HBM, MODUS = "input_boolean.akku_halten_sperre_eingriff", "input_select.akku_modus"
ZIEL, ZV, STM, POWER = "input_number.akku_ziel_ladestand", "input_number.akku_halten_ziel_vorher", "select.steuermodus", "sensor.byd_power"
OPTIONEN = ("auto", "charge_from_grid", "discharge_to_grid", "block_discharging", "block_charging", "pv_charge_limit")
SOLL = {"Automatik": "auto", "Laden aus Netz": "charge_from_grid", "Entladen": "discharge_to_grid"}
BLOCK = "block_charging"
LH = (None, "lh")  # von einer Automation (Laden & Halten) geschaltet


class Welt(B.Welt):
    """Helfer von 1.x, Speicher-Steuermodus (1 s bis er steht), vereinfachte Akku-Steuerung (Akku-Modus → Steuermodus)."""

    def anfang(self):
        k = self.kw
        for e, v in {HOLD: k.get("halten", "off"), FLAG: k.get("sperre", "off"), MARKER: k.get("merker", "off"),
                     HBM: k.get("halten_merker", "off"), MODUS: k.get("modus", "Automatik"), ZIEL: "50.0",
                     ZV: str(float(k.get("vorher", 0))), STM: k.get("wr", "auto"), POWER: "0"}.items():
            self.set(e, v, None, init=True)
        self.attrs[STM] = {"options": list(k.get("optionen") or OPTIONEN)}
        if "einheit" in k:
            self.attrs[POWER] = {"unit_of_measurement": k["einheit"]}
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("modbus_verloren", ())]
        self.haengt = [(B.zeit(a), B.zeit(b)) for a, b in k.get("haengt", ())]

    def eingaben_vorgabe(self):
        return {"storage_mode_entity": STM}

    def physik(self):
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(STM, p[1], None, parent=p[2])

    def nach_zustand(self, e, old, new, user, parent):
        if e == MODUS and new in SOLL:  # Akku-Steuerung (vereinfacht): nach 1 s den Steuermodus setzen
            self.pending.append((self.now + timedelta(seconds=1), SOLL[new], "steuerung"))

    def _dienst(self, a, ent, data):
        if a == "select.select_option":
            assert ent == STM, f"select.select_option auf {ent!r}"
            if data["option"] not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {data['option']} is not valid")
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if any(x <= self.now < y for x, y in self.haengt):
                return
            self.pending.append((self.now + timedelta(seconds=1), data["option"], "ls"))
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent="ls")
        elif a == "input_number.set_value":
            self.set(ent, float(data["value"]), None, parent="ls")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = LS.LadesperreRollen(halten=HOLD, sperre=FLAG, merker=MARKER, modus=MODUS, ziel=ZIEL, ziel_vorher=ZV, steuermodus=STM,
                            halten_merker=e.get("hold_block_marker_entity", HBM), leistung=e.get("power_entity", POWER))
    einst = LS.LadesperreEinstellungen(vorzeichen=e.get("power_positive", "discharge"), opt_sperren=e.get("option_block", BLOCK),
                                       opt_auto=e.get("option_auto", "auto"), sprache=sprache)
    return LS.Ladesperre(r, einst)


# ---- Hilfen für die Erwartungen ----
def anlaesse(s):
    return [a for _, a, _ in s.notes]


def gesperrt(s):
    """Sekunden, in denen „Laden sperren“ geschrieben wurde."""
    return [x[0] for x in s.spur if x[1] == "dienst" and x[4].get("option") == BLOCK]


def log_mit(s, teil):
    return [m for _, m in s.logbuch if teil in m]


GESPERRT = dict(halten="on", sperre="on", merker="on", wr=BLOCK)


def szenarien():
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def c1(s):
        return (anlaesse(s) == ["sperre", "ende"] and s.st[STM] == "auto" and s.st[MARKER] == "off" and s.st[FLAG] == "off"
                and s.st[ZIEL] == "40.0" and s.st[ZV] == "0.0" and gesperrt(s)[:1] == [47]), f"Meldungen {anlaesse(s)}, gesperrt {gesperrt(s)}"
    add("1 Karte: sperren, am Ende lösen", 30, c1,
        ereignisse=[(30, ZV, "40.0", U), (31, ZIEL, "30.0", U), (32, FLAG, "on", U), (35, HOLD, "on", U), (1200, HOLD, "off", U)])

    def c2(s):
        g = gesperrt(s)
        return (anlaesse(s) == ["sperre"] and g and g[0] >= 601 and s.st[STM] == BLOCK), f"gesperrt {g}, Meldungen {anlaesse(s)}"
    add("2 erst Laden aus Netz, dann sperren", 20, c2,
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U), (13, MODUS, "Laden aus Netz", LH), (600, MODUS, "Automatik", LH)])

    def c3(s):
        return (log_mit(s, "erneut") or log_mit(s, "again")) and not s.notes and s.st[STM] == BLOCK, f"Logbuch {s.logbuch}"
    add("3 Steuermodus von außen auf auto: erneut sperren", 10, c3, **GESPERRT, ereignisse=[(307, STM, "auto", (None, "steuerung"))])

    def c4(s):
        return (s.st[STM] == "auto" and s.st[MARKER] == "off" and bool(log_mit(s, "Ladesperre ausgeschaltet") or log_mit(s, "switched off"))
                and not s.notes), f"Logbuch {s.logbuch}"
    add("4 Ladesperre aus, Halten läuft weiter", 10, c4, **GESPERRT, ereignisse=[(120, FLAG, "off", U)])

    def c5(s):
        return (s.st[STM] == "discharge_to_grid" and s.st[MARKER] == "off" and bool(log_mit(s, "Akku-Modus „Entladen“") or log_mit(s, "battery mode “Discharge”"))), \
            f"Logbuch {s.logbuch}"
    add("5 Akku-Modus Entladen", 10, c5, **GESPERRT, ereignisse=[(120, MODUS, "Entladen", U)])

    def c6(s):
        g = gesperrt(s)
        return (g and g[0] >= 600 and anlaesse(s) == ["sperre"]), f"gesperrt {g}"
    add("6 Laden & Halten hält über Entladesperre: erst danach sperren", 15, c6, halten_merker="on",
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U), (400, HBM, "off", LH)])

    def c7(s):
        return (anlaesse(s) == ["fehler", "fehler", "sperre"] and s.st[STM] == BLOCK and len(s.fehlversuche) >= 3), \
            f"Meldungen {anlaesse(s)}, Fehlversuche {len(s.fehlversuche)}"
    add("7 Modbus weg beim Sperren", 15, c7, modbus_verloren=[(0, 500)], ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U)])

    def c8(s):
        return (anlaesse(s)[:1] == ["fehler"] and s.st[MARKER] == "off"), f"Meldungen {anlaesse(s)}"
    add("8 Wechselrichter übernimmt nicht", 8, c8, haengt=[(0, 9999)], ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U)])

    def c9(s):
        return (anlaesse(s) == ["fehler", "ende"] and s.st[STM] == "auto" and s.st[MARKER] == "off" and s.st[ZIEL] == "40.0"), \
            f"Meldungen {anlaesse(s)}, Steuermodus {s.st[STM]}"
    add("9 Lösen scheitert, der Takt holt es nach", 35, c9, **GESPERRT, vorher=40, modbus_verloren=[(1190, 1620)],
        ereignisse=[(1200, HOLD, "off", U)])

    def c10(s):
        return anlaesse(s) == ["laedt"], f"Meldungen {anlaesse(s)}"
    add("10 lädt trotz Sperre", 12, c10, **GESPERRT, ereignisse=[(300, POWER, "-500.0", None)])

    def c11(s):
        g = [x[0] for x in s.spur if x[1] == "dienst" and x[4].get("option") == "auto"]
        return (anlaesse(s) == ["ende"] and g and g[0] >= 600 and s.st[STM] == "auto"), f"gelöst {g}"
    add("11 Ende während HA aus: der Takt löst nach dem Start", 15, c11, **GESPERRT, ha_aus=[(300, 360)],
        ereignisse=[(330, HOLD, "off", U)])

    def c12(s):
        return (not s.notes and s.st[FLAG] == "off" and s.st[ZIEL] == "40.0" and s.st[ZV] == "0.0"), f"Meldungen {anlaesse(s)}"
    add("12 liegengebliebener Schalter wird still aufgeräumt", 8, c12, sperre="on", vorher=40)

    def c13(s):
        return (s.st[ZIEL] == "100.0" and anlaesse(s) == ["ende"]
                and any(x[1] == "dienst" and x[3] == ZIEL and x[4]["value"] == 100 and isinstance(x[4]["value"], int) for x in s.spur)), \
            f"Ziel {s.st[ZIEL]}"
    add("13 Ziel vorher 100", 4, c13, **GESPERRT, vorher=100, ereignisse=[(60, HOLD, "off", U)])

    def c14(s):
        return (s.st[ZIEL] == "50.0" and anlaesse(s) == ["ende"]), f"Ziel {s.st[ZIEL]}"
    add("14 Ziel vorher unter 10", 4, c14, **GESPERRT, vorher=5, ereignisse=[(60, HOLD, "off", U)])

    def c15(s):
        return (anlaesse(s)[:1] == ["fehler"] and s.st[STM] == "auto"), f"Meldungen {anlaesse(s)}"
    add("15 Option „Laden sperren“ fehlt", 4, c15, optionen=[o for o in OPTIONEN if o != BLOCK],
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U)])

    def c16(s):
        g = gesperrt(s)
        return (g and g[0] >= 400 and anlaesse(s) == ["sperre"]), f"gesperrt {g}"
    add("16 Steuermodus nicht verfügbar, dann wieder da", 10, c16, wr="unavailable",
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U), (400, STM, "auto", (None, "fronius"))])

    def c17(s):
        return (not s.notes and not gesperrt(s) and s.st[FLAG] == "off" and s.st[ZIEL] == "40.0"), f"Meldungen {anlaesse(s)}"
    add("17 Laden & Halten aus während der Wartezeit", 3, c17, vorher=40,
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U), (17, HOLD, "off", U)])

    def c18(s):
        return (anlaesse(s) == ["sperre"] and s.st[STM] == BLOCK and bool(log_mit(s, "Akku-Modus „Laden aus Netz“")
                                                                              or log_mit(s, "battery mode “Charge from grid”"))), \
            f"Logbuch {s.logbuch}"
    add("18 Laden aus Netz bei laufender Sperre, danach wieder sperren", 15, c18, **GESPERRT,
        ereignisse=[(60, MODUS, "Laden aus Netz", LH), (600, MODUS, "Automatik", LH)])

    def c19(s):
        return anlaesse(s) == ["laedt"], f"Meldungen {anlaesse(s)}"
    add("19 Vorzeichen „+ = Laden“", 10, c19, **GESPERRT, eingaben={"power_positive": "charge"}, ereignisse=[(60, POWER, "500.0", None)])

    def c20(s):
        return (s.st[STM] == "auto" and s.st[MARKER] == "off" and not s.notes and len(s.fehlversuche) >= 2), \
            f"Steuermodus {s.st[STM]}, Fehlversuche {len(s.fehlversuche)}"
    add("20 Ladesperre aus, Lösen scheitert bis zum Takt", 12, c20, **GESPERRT, modbus_verloren=[(100, 500)],
        ereignisse=[(120, FLAG, "off", U)])

    def c21(s):
        return (bool(s.verworfen) and s.st[MARKER] == "off"), f"verworfen {len(s.verworfen)}"
    add("21 volle Schlange", 4, c21, haengt=[(0, 9999)],
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U)]
        + [(40 + i, STM, ("pv_charge_limit", "auto")[i % 2], (None, "fronius")) for i in range(14)])

    def c22(s):
        return (anlaesse(s) == ["sperre", "ende"] and s.st[STM] == "Auto"), f"Meldungen {anlaesse(s)}"
    add("22 Optionsnamen aus den Eingaben", 4, c22, optionen=["Auto", "Sperre Laden"],
        eingaben={"option_block": "Sperre Laden", "option_auto": "Auto"}, wr="Auto",
        ereignisse=[(10, FLAG, "on", U), (12, HOLD, "on", U), (120, HOLD, "off", U)])

    def c23(s):
        z = [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZIEL]
        return (z and z[0] >= 600 and s.st[ZIEL] == "40.0" and s.st[FLAG] == "off"), f"Ziel zurück {z}"
    add("23 Karte merkt das Ziel kurz vor dem Takt", 11, c23, sperre="on", ereignisse=[(250, ZV, "40.0", U)])

    def c24(s):
        return (anlaesse(s) == ["ende"] and not [x for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]), \
            f"Meldungen {anlaesse(s)}"
    add("24 Ende, Steuermodus steht schon auf auto", 3, c24, halten="on", sperre="on", merker="on", wr="auto",
        ereignisse=[(60, HOLD, "off", U)])

    def c25(s):
        return (anlaesse(s) == ["fehler"] and s.st[STM] == BLOCK and bool(log_mit(s, "erneut") or log_mit(s, "again"))), \
            f"Meldungen {anlaesse(s)}, Logbuch {s.logbuch}"
    add("25 erneut sperren scheitert, der Takt holt es nach", 16, c25, **GESPERRT, modbus_verloren=[(300, 900)],
        ereignisse=[(307, STM, "auto", (None, "steuerung"))])

    def c26(s):
        return (s.st[STM] == "auto" and s.st[MARKER] == "off"), f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}"
    add("26 Ladesperre aus, Steuermodus erst nicht verfügbar", 8, c26, **dict(GESPERRT, wr="unavailable"),
        ereignisse=[(60, FLAG, "off", U), (400, STM, BLOCK, (None, "fronius"))])

    def c27(s):
        return not s.notes, f"Meldungen {anlaesse(s)}"
    add("27 lädt knapp unter der Schwelle", 10, c27, **GESPERRT, ereignisse=[(60, POWER, "-120.0", None)])

    def c28(s):
        return not s.notes and not s.spur, f"Spur {s.spur[:3]}"
    add("28 fremde Sperre ohne Merker", 10, c28, wr=BLOCK, ereignisse=[(60, POWER, "-500.0", None)])

    def c29(s):
        g = [x[0] for x in s.spur if x[1] == "dienst" and x[4].get("option") == "auto"]
        return (g and g[0] >= 300 and s.st[MARKER] == "off"), f"gelöst {g}, Logbuch {s.logbuch}"
    add("29 Akku-Modus nicht verfügbar", 7, c29, **GESPERRT, ereignisse=[(60, MODUS, "unavailable", None)])

    def c30(s):
        g = [x[0] for x in s.spur if x[1] == "dienst" and x[4].get("option") == "auto"]
        return (anlaesse(s) == ["ende"] and g[:1] == [480]), f"gelöst {g}"
    add("30 Ende während langem HA-Ausfall: der Start löst", 10, c30, **GESPERRT, ha_aus=[(300, 480)],
        ereignisse=[(330, HOLD, "off", U)])

    def c31(s):
        return (anlaesse(s) == ["fehler"] and s.st[MARKER] == "on" and s.st[FLAG] == "off"), f"Meldungen {anlaesse(s)}"
    add("31 Ende, Wechselrichter übernimmt nicht", 12, c31, **GESPERRT, haengt=[(50, 9999)], ereignisse=[(60, HOLD, "off", U)])

    def c32(s):
        return (anlaesse(s) == ["ende"] and s.st[STM] == "auto" and s.st[MARKER] == "off"), f"Meldungen {anlaesse(s)}"
    add("32 erst Ladesperre aus, gleich danach Halten aus", 3, c32, **GESPERRT, ereignisse=[(60, FLAG, "off", U), (62, HOLD, "off", U)])

    def c33(s):
        return (not s.notes and s.st[ZIEL] == "15.0" and s.st[ZV] == "0.0"), f"Ziel {s.st[ZIEL]}"
    add("33 nur das alte Ziel ist liegengeblieben", 6, c33, vorher=15)

    # ---- Ende, während aus dem Netz geladen (1.61.4) oder entladen wird (1.61.5): Sperre gleich lösen, Ziel erst danach ----
    def ziel_auf(s, v=80):
        """Sekunden, in denen die Ladesperre das alte Ziel zurückstellt."""
        return [x[0] for x in s.spur if x[1] == "dienst" and x[3] == ZIEL and x[4]["value"] == v]

    def nachgeholt(s):
        return log_mit(s, "wieder 80 % (Laden & Halten war schon beendet)") + log_mit(s, "back to 80 % (charge & hold had already ended)")

    LAEDT, ENTLAEDT = ("lädt der Akku aus dem Netz", "charging from the grid"), ("entlädt der Akku", "is discharging")

    def c_spaeter(sek, woerter=LAEDT, ziel="80.0", los=215):
        """Sperre bei ``los`` gelöst und gemeldet (mit „danach wieder auf 80“), Ziel einmal zurück bei ``sek`` (None = noch nicht)."""
        def c(s):
            aus = [x[0] for x in s.spur if x[1] == "dienst" and x[3] in (MARKER, FLAG) and x[2].endswith("off")]
            m = [x[2] for x in s.notes]
            return (anlaesse(s) == ["ende"] and any(w in m[0] for w in woerter) and ("danach wieder auf 80 %" in m[0] or "at 80 % afterwards" in m[0])
                    and len(aus) == 2 and aus[0] == aus[1] == los and s.st[STM] != BLOCK and s.st[FLAG] == "off"
                    and ziel_auf(s) == ([sek] if sek else []) and s.st[ZV] == ("0.0" if sek else "80.0")
                    and len(nachgeholt(s)) == (1 if sek else 0) and s.st[ZIEL] == ziel), \
                f"Ziel {s.st[ZIEL]} (bei {ziel_auf(s)}), vorher {s.st[ZV]}, aus {aus}, Meldungen {s.notes}, Logbuch {s.logbuch}"
        return c
    ENDE = dict(**GESPERRT, vorher=80)
    voll = lambda ende=None: ([(200, HOLD, "off", LH), (202, ZIEL, "100.0", (None, "vl")), (203, MODUS, "Laden aus Netz", (None, "vl"))]  # noqa: E731
                              + ([(ende, MODUS, "Automatik", (None, "vl")), (ende + 1, ZIEL, "50.0", (None, "vl"))] if ende else []))
    add("34 Vollladen beginnt am Ende des Haltens: Ziel 15 s nach dem Laden zurück", 20, c_spaeter(1015), **ENDE, ereignisse=voll(1000))
    add("35 Vollladen läuft noch: Ziel bleibt 100", 20, c_spaeter(None, ziel="100.0"), **ENDE, ereignisse=voll())
    add("36 gleich danach von Hand „Laden aus Netz“", 20, c_spaeter(915), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, MODUS, "Laden aus Netz", U), (900, MODUS, "Automatik", None)])
    add("37 gleich danach von Hand „Entladen“", 20, c_spaeter(915, ENTLAEDT), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, MODUS, "Entladen", U), (900, MODUS, "Automatik", None)])
    add("38 „Entladen“ läuft noch: Ziel bleibt", 20, c_spaeter(None, ENTLAEDT, "50.0"), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, MODUS, "Entladen", U)])
    add("39 kurz: Laden zu Ende, bevor es eine Minute ruhig ist – erst der Takt holt das Ziel nach", 12, c_spaeter(300), **ENDE, ereignisse=voll(235))

    def c40(s):
        return (not s.notes and ziel_auf(s) == [915] and len(nachgeholt(s)) == 1 and s.st[FLAG] == "off"
                and bool(log_mit(s, "Akku-Modus „Entladen“") or log_mit(s, "battery mode “Discharge”"))
                and s.st[ZV] == "0.0"), f"Ziel bei {ziel_auf(s)}, Meldungen {anlaesse(s)}, Logbuch {s.logbuch}"
    add("40 „Entladen“ schon vor dem Ende: keine Meldung, Ziel danach", 20, c40, **ENDE,
        ereignisse=[(60, MODUS, "Entladen", U), (200, HOLD, "off", U), (900, MODUS, "Automatik", None)])
    # der Modus wechselt, während die Sperre gelöst wird: Es zählt der Modus danach
    add("41 Laden beginnt, während das Lösen noch dauert", 20, c_spaeter(1015, los=231), **ENDE, haengt=[(200, 9999)],
        ereignisse=[(200, HOLD, "off", LH), (230, MODUS, "Laden aus Netz", (None, "vl")), (1000, MODUS, "Automatik", (None, "vl"))])

    def c42(s):
        return (anlaesse(s) == ["ende"] and ziel_auf(s) == [232] and not nachgeholt(s) and s.st[ZV] == "0.0"
                and ("wieder 80 %" in s.notes[0][2] or "back to 80 %" in s.notes[0][2])), f"Ziel bei {ziel_auf(s)}, Meldungen {s.notes}"
    add("42 Laden endet, während das Lösen noch dauert: Ziel gleich zurück", 10, c42, **ENDE, haengt=[(200, 9999)],
        ereignisse=[(200, HOLD, "off", LH), (203, MODUS, "Laden aus Netz", (None, "vl")), (210, STM, BLOCK, (None, "fronius")),
                    (231, MODUS, "Automatik", (None, "vl"))])

    def c_still(s):
        return not s.spur and not s.notes and s.st[ZV] == "80.0", f"Spur {s.spur[:3]}"
    add("43 Ziel gemerkt, es wird noch geladen: nichts", 12, c_still, vorher=80, modus="Laden aus Netz", wr="charge_from_grid")
    add("44 Ziel gemerkt, es wird noch entladen: nichts", 12, c_still, vorher=80, modus="Entladen", wr="discharge_to_grid")

    def c_holt_nach(sek):
        return lambda s: (ziel_auf(s) == [sek] and not s.notes and len(nachgeholt(s)) == 1 and s.st[ZIEL] == "80.0" and s.st[ZV] == "0.0",
                          f"Ziel bei {ziel_auf(s)}, Logbuch {s.logbuch}")
    add("45 Akku-Modus nicht lesbar: wartet nicht", 6, c_holt_nach(300), vorher=80, modus="unavailable")
    add("46 Laden endet während HA aus: der Start holt das Ziel nach", 12, c_holt_nach(480), vorher=80, modus="Laden aus Netz", wr="charge_from_grid",
        ha_aus=[(310, 480)], ereignisse=[(400, MODUS, "Automatik", None)])

    def c47(s):
        return (anlaesse(s) == ["ende"] and not ziel_auf(s) and s.st[ZIEL] == "50.0" and not any("%" in x[2] for x in s.notes)
                and ("darf wieder laden" in s.notes[0][2] or "may charge again" in s.notes[0][2])), f"Meldungen {s.notes}"
    add("47 „Entladen“ ohne gemerktes Ziel: Meldung wie bisher", 6, c47, **GESPERRT, vorher=9,
        ereignisse=[(60, HOLD, "off", U), (65, MODUS, "Entladen", U)])

    def c48(s):
        m = [x[2] for x in s.notes]
        return (anlaesse(s) == ["fehler", "ende"] and ("steht noch auf" in m[0] or "is still" in m[0]) and any(w in m[1] for w in LAEDT)
                and ziel_auf(s) == [1015] and s.st[MARKER] == "off"), f"Ziel bei {ziel_auf(s)}, Meldungen {s.notes}"
    add("48 Lösen scheitert beim Laden: erst „Fehler“, dann „steht danach wieder auf“", 20, c48, **ENDE, haengt=[(200, 590)],
        ereignisse=[(200, HOLD, "off", LH), (203, MODUS, "Laden aus Netz", (None, "vl")), (210, STM, BLOCK, (None, "fronius")),
                    (1000, MODUS, "Automatik", (None, "vl"))])
    add("49 Ziel beim Entladen von Hand geändert: am Ende kommt trotzdem das alte", 20, c_spaeter(915, ENTLAEDT), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, MODUS, "Entladen", U), (500, ZIEL, "20.0", U), (900, MODUS, "Automatik", None)])

    def c50(s):
        return ziel_auf(s, 10) == [300] and s.st[ZV] == "0.0", f"Ziel bei {ziel_auf(s, 10)}"
    add("50 altes Ziel genau 10", 6, c50, vorher=10)

    def c51(s):
        return (anlaesse(s) == ["ende"] and ziel_auf(s) == [91] and not nachgeholt(s)), f"Ziel bei {ziel_auf(s)}, Logbuch {s.logbuch}"
    add("51 erst Ladesperre aus, gleich danach Halten aus: Ziel mit der Meldung zurück, kein Nachholen", 3, c51, **ENDE,
        ereignisse=[(60, FLAG, "off", U), (62, HOLD, "off", U)])

    # ---- Akku-Leistung in kW oder MW (1.x B-196, 1.74.0): Schwelle in W, der Text nennt Wert und Einheit des Sensors ----
    def c_laedt(leistung):
        return lambda s: (anlaesse(s) == ["laedt"] and f"({leistung})" in s.notes[0][2], f"Meldungen {s.notes}")
    add("52 Akku-Leistung in kW: lädt trotz Sperre", 12, c_laedt("-0.5 kW"), **GESPERRT, einheit="kW", ereignisse=[(300, POWER, "-0.5", None)])
    add("53 Akku-Leistung in kW: lädt knapp unter der Schwelle", 10, c27, **GESPERRT, einheit="kW", ereignisse=[(60, POWER, "-0.15", None)])
    add("54 Akku-Leistung in kW, + = Laden", 10, c_laedt("0.151 kW"), **GESPERRT, einheit="kW", eingaben={"power_positive": "charge"},
        ereignisse=[(60, POWER, "0.151", None)])
    add("55 Akku-Leistung in MW", 10, c_laedt("-0.0005 MW"), **GESPERRT, einheit="MW", ereignisse=[(60, POWER, "-0.0005", None)])
    add("56 Akku-Leistung mit Einheit W", 10, c_laedt("-500.0 W"), **GESPERRT, einheit="W", ereignisse=[(60, POWER, "-500.0", None)])
    add("57 Akku-Leistung ohne Einheit gilt als W", 10, c_laedt("-500.0 W"), **GESPERRT, ereignisse=[(60, POWER, "-500.0", None)])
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


def pruefen(laut=False, fabrik_=None):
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
            w = lauf(B.KernAusfuehrer(fabrik_ or fabrik, sprache), sz)
            e_ok, msg = sz["check"](w)
            ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            soll = eintrag[sprache]
            if ist == soll and e_ok:
                ok += 1
                if laut:
                    print(f"ok  {sz['name']} [{sprache}]: {msg}")
                continue
            if fabrik_ is None:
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
    if fabrik_ is None:
        print(f"\n{ok}/{gesamt} Spuren gleich ({len(g['szenarien'])} Szenarien, je Deutsch und Englisch)")
    return ok == gesamt


if __name__ == "__main__":
    if sys.argv[1] == "golden":
        sys.exit(0 if golden(sys.argv[2], sys.argv[3]) else 1)
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
