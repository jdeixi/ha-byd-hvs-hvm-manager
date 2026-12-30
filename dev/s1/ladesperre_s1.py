"""S-1 für die Ladesperre (Baustein 2): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/ladesperre_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint, prüft die Erwartungen und schreibt dev/s1/golden/ladesperre.json
  python3 dev/s1/ladesperre_s1.py pruefen [-v]
      fährt dieselben Szenarien mit ladesperre_kern.py und vergleicht jede Spur mit der eingefrorenen

1.x hat für die Ladesperre erst ab 1.79.0 einen Ablauf-Test (``dev/akku-steuerung/test_ladesperre.py``). Die Szenarien hier
decken jeden Zweig des Blueprints ab (sperren, erneut sperren, lösen bei Ende, lösen bei Schalter aus / anderem Modus, „lädt
trotz Sperre“), dazu Fehler am Wechselrichter, Neustart, liegengebliebene Schalter, eine volle Schlange, das Ende, während
geladen oder entladen wird (ab 34), die Akku-Leistung in kW (ab 52; ``einheit``, ohne Angabe hat der Sensor keine) und „keine
Sperre ohne Merker“ (1.x B-215, ab 58): abgebrochene Läufe, verspätete Befehle, ein nicht lesbarer Steuermodus und ein neuer
Start, während das Ende noch löst. Ab 1.79.5 gehen Schalter und Ziel gleich beim Ende zurück (B-244, B-245, B-286, ab 102): neuer
Start in den 15 s danach, Neustart von Home Assistant in dieser Zeit, der Schalter „Laden & Halten“ wird gelöscht (``geloescht``).

``ha_aus`` ist ein Neustart von Home Assistant („seit wann“ beginnt bei allen Entitäten neu, darum räumt erst der Takt auf),
``neustart`` allein heißt: Die Funktion wurde neu eingehängt, da zählt „seit wann“ weiter.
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
    """Helfer von 1.x, Speicher-Steuermodus (1 s bis er steht), vereinfachte Akku-Steuerung (Akku-Modus → Steuermodus).

    Zeiträume, in denen ein Befehl an den Wechselrichter anders läuft: ``modbus_verloren`` (Fehler), ``haengt`` (kein Fehler, kommt
    nie an), ``spaet`` (kommt erst am Ende des Zeitraums an). ``auto_aus``: Nur diese Automation läuft nicht („Automationen neu
    laden“): laufende und wartende Läufe weg, danach kein „start“."""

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
        self.spaet = [(B.zeit(a), B.zeit(b)) for a, b in k.get("spaet", ())]
        self.auto_aus = [(B.zeit(a), B.zeit(b)) for a, b in k.get("auto_aus", ())]
        for e in k.get("ohne", ()):  # diese Helfer gibt es nicht
            del self.st[e]
        self.geloescht = [(B.zeit(t), e) for t, e in k.get("geloescht", ())]

    def eingaben_vorgabe(self):
        return {"storage_mode_entity": STM}

    def _ruht(self):
        return any(a <= self.now < b for a, b in self.auto_aus)

    def neu(self, items):
        if not self._ruht():
            super().neu(items)

    def _befehl(self, option, wer):
        """Ein Befehl an den Wechselrichter: wirkt nach 1 s, in ``spaet`` erst am Ende des Zeitraums."""
        an = max([self.now + timedelta(seconds=1)] + [b for a, b in self.spaet if a <= self.now < b])
        self.pending.append((an, option, wer))

    def physik(self):
        if self._ruht():
            self.queue, self.cur = [], None
            self.aus.ha_aus()
        for t, e in self.geloescht:
            if t == self.now:  # der Auslöser hat dann keinen neuen Zustand
                self.neu(self.aus.auf_zustand(e, self.st.pop(e), None, None, None))
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(STM, p[1], None, parent=p[2])

    def nach_zustand(self, e, old, new, user, parent):
        if e == MODUS and new in SOLL:  # Akku-Steuerung (vereinfacht): nach 1 s den Steuermodus setzen
            self._befehl(SOLL[new], "steuerung")

    def _dienst(self, a, ent, data):
        if a == "select.select_option":
            assert ent == STM, f"select.select_option auf {ent!r}"
            if data["option"] not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {data['option']} is not valid")
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if any(x <= self.now < y for x, y in self.haengt):
                return
            self._befehl(data["option"], "ls")
        elif ent not in self.st:
            return  # Home Assistant übergeht fehlende Entitäten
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


def befehle(s):
    """(Sekunde, Option) – alles, was an den Steuermodus ging."""
    return [(x[0], x[4]["option"]) for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]


def merker(s):
    """(Sekunde, on/off) – jedes Schalten des Merkers."""
    return [(x[0], x[2].rsplit("_", 1)[1]) for x in s.spur if x[1] == "dienst" and x[3] == MARKER]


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
        m = [x for _, x in merker(s)]  # an vor jedem Versuch, danach wieder aus; am Ende läuft gerade einer (1.79.0)
        return (bool(s.verworfen) and len(m) > 2 and m == ["on", "off"] * (len(m) // 2) + ["on"]), \
            f"verworfen {len(s.verworfen)}, Merker {merker(s)}"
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
        return (anlaesse(s) == ["ende"] and befehle(s) == [(75, "auto")]), f"Meldungen {anlaesse(s)}, Befehle {befehle(s)}"  # 1.79.0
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
        return (anlaesse(s) == ["ende"] and g[:1] == [600]), f"gelöst {g}"
    add("30 Ende während langem HA-Ausfall: der Takt löst", 12, c30, **GESPERRT, ha_aus=[(300, 480)],
        ereignisse=[(330, HOLD, "off", U)])
    add("30b Ende, während die Funktion nicht lief: der Start löst", 10, lambda s: (
        anlaesse(s) == ["ende"] and befehle(s) == [(480, "auto")], f"{befehle(s)}"), **GESPERRT, auto_aus=[(300, 480)], neustart=[480],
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

    def c_spaeter(sek, woerter=LAEDT, ziel="80.0", los=228):
        """Schalter 15 s davor aus, Sperre bei ``los`` gelöst und gemeldet (mit „danach wieder auf 80“), Ziel einmal zurück bei ``sek`` (None = noch nicht)."""
        def c(s):
            aus = [x[0] for x in s.spur if x[1] == "dienst" and x[3] in (MARKER, FLAG) and x[2].endswith("off")]
            m = [x[2] for x in s.notes]
            return (anlaesse(s) == ["ende"] and any(w in m[0] for w in woerter) and ("danach wieder auf 80 %" in m[0] or "at 80 % afterwards" in m[0])
                    and aus == [los - 15, los] and s.st[STM] != BLOCK and s.st[FLAG] == "off"
                    and ziel_auf(s) == ([sek] if sek else []) and s.st[ZV] == ("0.0" if sek else "80.0")
                    and len(nachgeholt(s)) == (1 if sek else 0) and s.st[ZIEL] == ziel), \
                f"Ziel {s.st[ZIEL]} (bei {ziel_auf(s)}), vorher {s.st[ZV]}, aus {aus}, Meldungen {s.notes}, Logbuch {s.logbuch}"
        return c
    ENDE = dict(**GESPERRT, vorher=80)
    # Lädt oder entlädt der Akku beim Ende schon, kommt das alte Ziel erst danach zurück. Der Lauf „modus“ (198) steht davor in der
    # Schlange, darum beginnt der Lauf „halten“ erst bei 213
    voll = lambda ende=None: ([(197, ZIEL, "100.0", (None, "vl")), (198, MODUS, "Laden aus Netz", (None, "vl")), (200, HOLD, "off", LH)]  # noqa: E731
                              + ([(ende, MODUS, "Automatik", (None, "vl")), (ende + 1, ZIEL, "50.0", (None, "vl"))] if ende else []))
    add("34 Vollladen beginnt kurz vor dem Ende des Haltens: Ziel 15 s nach dem Laden zurück", 20, c_spaeter(1015), **ENDE, ereignisse=voll(1000))
    add("35 Vollladen läuft noch: Ziel bleibt 100", 20, c_spaeter(None, ziel="100.0"), **ENDE, ereignisse=voll())
    add("36 kurz davor von Hand „Laden aus Netz“", 20, c_spaeter(915), **ENDE,
        ereignisse=[(198, MODUS, "Laden aus Netz", U), (200, HOLD, "off", U), (900, MODUS, "Automatik", None)])
    add("37 kurz davor von Hand „Entladen“", 20, c_spaeter(915, ENTLAEDT), **ENDE,
        ereignisse=[(198, MODUS, "Entladen", U), (200, HOLD, "off", U), (900, MODUS, "Automatik", None)])
    add("38 „Entladen“ läuft noch: Ziel bleibt", 20, c_spaeter(None, ENTLAEDT, "50.0"), **ENDE,
        ereignisse=[(198, MODUS, "Entladen", U), (200, HOLD, "off", U)])
    add("39 kurz: Laden zu Ende, bevor es eine Minute ruhig ist – erst der Takt holt das Ziel nach", 12, c_spaeter(300), **ENDE, ereignisse=voll(235))

    # Beginnt es erst nach dem Ende, steht das alte Ziel schon wieder; was danach gewählt wird, bleibt (1.x B-244)
    def c_danach(ziel, genannt):
        def c(s):
            m = " ".join(x[2] for x in s.notes)
            return (anlaesse(s) == ["ende"] and ziel_auf(s) == [200] and s.st[ZIEL] == ziel and s.st[ZV] == "0.0" and not nachgeholt(s)
                    and ("80 %" in m) == genannt and "Gerade" not in m and "right now" not in m), f"Ziel {s.st[ZIEL]} (bei {ziel_auf(s)}), {s.notes}"
        return c
    add("39b Vollladen beginnt gleich nach dem Ende: sein Ziel bleibt, die Meldung nennt keines", 20, c_danach("50.0", False), **ENDE,
        ereignisse=[(200, HOLD, "off", LH), (202, ZIEL, "100.0", (None, "vl")), (203, MODUS, "Laden aus Netz", (None, "vl")),
                    (1000, MODUS, "Automatik", (None, "vl")), (1001, ZIEL, "50.0", (None, "vl"))])
    for nr, m in (("39c", "Laden aus Netz"), ("39d", "Entladen")):
        add(f"{nr} gleich nach dem Ende von Hand „{m}“: das alte Ziel steht schon wieder", 20, c_danach("80.0", True), **ENDE,
            ereignisse=[(200, HOLD, "off", U), (205, MODUS, m, U), (900, MODUS, "Automatik", None)])
    add("39e gleich nach dem Ende ein anderes Ziel gewählt: es bleibt", 12, c_danach("40.0", False), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, ZIEL, "40.0", U)])

    def c40(s):
        return (not s.notes and ziel_auf(s) == [915] and len(nachgeholt(s)) == 1 and s.st[FLAG] == "off"
                and bool(log_mit(s, "Akku-Modus „Entladen“") or log_mit(s, "battery mode “Discharge”"))
                and s.st[ZV] == "0.0"), f"Ziel bei {ziel_auf(s)}, Meldungen {anlaesse(s)}, Logbuch {s.logbuch}"
    add("40 „Entladen“ schon vor dem Ende: keine Meldung, Ziel danach", 20, c40, **ENDE,
        ereignisse=[(60, MODUS, "Entladen", U), (200, HOLD, "off", U), (900, MODUS, "Automatik", None)])
    # der Modus wechselt, während die Sperre gelöst wird: Es zählt der Modus beim Ende (Schalter und Ziel kommen zuerst)
    def c41(s):
        return (anlaesse(s) == ["ende"] and ziel_auf(s) == [200] and not nachgeholt(s) and s.st[ZV] == "0.0" and merker(s) == [(231, "off")]
                and ("wieder 80 %" in s.notes[0][2] or "back to 80 %" in s.notes[0][2])), f"Ziel bei {ziel_auf(s)}, Meldungen {s.notes}"
    add("41 Laden beginnt, während das Lösen noch dauert", 20, c41, **ENDE, haengt=[(200, 9999)],
        ereignisse=[(200, HOLD, "off", LH), (230, MODUS, "Laden aus Netz", (None, "vl")), (1000, MODUS, "Automatik", (None, "vl"))])

    def c42(s):
        return (anlaesse(s) == ["ende"] and ziel_auf(s) == [277] and len(nachgeholt(s)) == 1 and s.st[ZV] == "0.0" and merker(s) == [(262, "off")]
                and ("steht gleich wieder auf 80 %" in s.notes[0][2] or "about to go back to 80 %" in s.notes[0][2])), f"Ziel bei {ziel_auf(s)}, Meldungen {s.notes}"
    add("42 Laden endet, während das Lösen noch dauert: Ziel, sobald es eine Minute ruhig ist", 10, c42, **ENDE, haengt=[(200, 9999)],
        ereignisse=[(198, MODUS, "Laden aus Netz", (None, "vl")), (200, HOLD, "off", LH), (210, STM, BLOCK, (None, "fronius")),
                    (261, MODUS, "Automatik", (None, "vl"))])

    def c_still(s):
        return not s.spur and not s.notes and s.st[ZV] == "80.0", f"Spur {s.spur[:3]}"
    add("43 Ziel gemerkt, es wird noch geladen: nichts", 12, c_still, vorher=80, modus="Laden aus Netz", wr="charge_from_grid")
    add("44 Ziel gemerkt, es wird noch entladen: nichts", 12, c_still, vorher=80, modus="Entladen", wr="discharge_to_grid")

    def c_holt_nach(sek):
        return lambda s: (ziel_auf(s) == [sek] and not s.notes and len(nachgeholt(s)) == 1 and s.st[ZIEL] == "80.0" and s.st[ZV] == "0.0",
                          f"Ziel bei {ziel_auf(s)}, Logbuch {s.logbuch}")
    add("45 Akku-Modus nicht lesbar: wartet nicht", 6, c_holt_nach(300), vorher=80, modus="unavailable")
    add("46 Laden endet während HA aus: der Takt holt das Ziel nach", 12, c_holt_nach(600), vorher=80, modus="Laden aus Netz", wr="charge_from_grid",
        ha_aus=[(310, 480)], ereignisse=[(400, MODUS, "Automatik", None)])
    add("46b Laden endet, während die Funktion nicht lief: der Start holt das Ziel nach", 12, c_holt_nach(480), vorher=80, modus="Laden aus Netz",
        wr="charge_from_grid", auto_aus=[(310, 480)], neustart=[480], ereignisse=[(400, MODUS, "Automatik", None)])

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
        ereignisse=[(198, MODUS, "Laden aus Netz", (None, "vl")), (200, HOLD, "off", LH), (210, STM, BLOCK, (None, "fronius")),
                    (1000, MODUS, "Automatik", (None, "vl"))])
    add("49 Ziel beim Entladen von Hand geändert: am Ende kommt trotzdem das alte", 20, c_spaeter(915, ENTLAEDT), **ENDE,
        ereignisse=[(198, MODUS, "Entladen", U), (200, HOLD, "off", U), (500, ZIEL, "20.0", U), (900, MODUS, "Automatik", None)])

    def c50(s):
        return ziel_auf(s, 10) == [300] and s.st[ZV] == "0.0", f"Ziel bei {ziel_auf(s, 10)}"
    add("50 altes Ziel genau 10", 6, c50, vorher=10)

    def c51(s):
        return (anlaesse(s) == ["ende"] and ziel_auf(s) == [75] and not nachgeholt(s)), f"Ziel bei {ziel_auf(s)}, Logbuch {s.logbuch}"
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

    # ---- Keine Sperre ohne Merker (1.x B-215, 1.79.0) ----
    START = [(8, ZV, "80.0", U), (10, FLAG, "on", U), (12, HOLD, "on", U)]  # wie die Karte; gesperrt wird bei 25
    WR = (None, "fronius")

    def erwarte(meldungen, wr=None, mk=None, ende="frei", worte=((), ()), logs=None, ziel="80.0"):
        """``wr``: alle Befehle an den Steuermodus, ``mk``: jedes Schalten des Merkers; ``worte``: Teile der ersten Meldung (de, en);
        ``ende``: „frei“ (alles aufgeräumt, Ziel zurück), „gesperrt“ (mit Merker) oder None."""
        def c(s):
            zust = [s.st[x] for x in (STM, MARKER, FLAG, ZIEL, ZV)]
            ok = {"frei": zust == ["auto", "off", "off", ziel, "0.0"], "gesperrt": zust[:3] == [BLOCK, "on", "on"], None: True}[ende]
            erste = s.notes[0][2] if s.notes else ""
            return (ok and anlaesse(s) == meldungen and (wr is None or befehle(s) == wr) and (mk is None or merker(s) == mk)
                    and any(all(x in erste for x in w) for w in worte) and (logs is None or len(s.logbuch) == logs)), \
                f"Ende {zust}, Befehle {befehle(s)}, Merker {merker(s)}, Meldungen {s.notes}, Logbuch {s.logbuch}"
        return c
    UNKLAR = (("vielleicht noch gesperrt",), ("may still be blocked",))

    # der Lauf bricht gleich nach dem Sperren ab
    add("58 Neustart gleich nach dem Sperren, Ende während HA aus: der Takt löst", 22,
        erwarte(["ende"], [(25, BLOCK), (1200, "auto")], [(25, "on"), (1201, "off")]), ha_aus=[(26, 900)], ereignisse=START + [(500, HOLD, "off", U)])
    add("58b … nur die Funktion lief nicht: der Start löst", 17, erwarte(["ende"], [(25, BLOCK), (900, "auto")], [(25, "on"), (901, "off")]),
        auto_aus=[(26, 900)], neustart=[900], ereignisse=START + [(500, HOLD, "off", U)])
    add("59 Neustart gleich nach dem Sperren, Halten läuft weiter", 14,
        erwarte(["ende"], [(25, BLOCK), (715, "auto")], [(25, "on"), (716, "off")]), ha_aus=[(26, 60)], ereignisse=START + [(700, HOLD, "off", U)])
    add("60 Automationen neu geladen gleich nach dem Sperren, Ende noch vor dem nächsten Takt", 6,
        erwarte(["ende"], [(25, BLOCK), (135, "auto")], [(25, "on"), (136, "off")]), auto_aus=[(26, 27)], ereignisse=START + [(120, HOLD, "off", U)])

    # der Befehl kommt an, als kein Lauf mehr auf ihn wartet
    add("61 Befehl kommt verspätet an: Merker nachgesetzt, am Ende gelöst", 17,
        erwarte(["fehler", "fehler", "sperre", "ende"], [(25, BLOCK), (100, BLOCK), (300, BLOCK), (915, "auto")],
                [(25, "on"), (85, "off"), (100, "on"), (160, "off"), (300, "on"), (360, "off"), (400, "on"), (916, "off")]),
        spaet=[(20, 400)], ereignisse=START + [(900, HOLD, "off", U)])
    add("62 Befehl kommt erst nach dem Ende an: „auto“ hinterher", 12,
        erwarte(["fehler", "fehler"], [(25, BLOCK), (100, BLOCK), (215, "auto")]), spaet=[(20, 400)], ereignisse=START + [(200, HOLD, "off", U)])
    add("63 Ende, während der Lauf noch auf die Sperre wartet, Befehl kommt danach an", 12,
        erwarte(["fehler"], [(25, BLOCK), (115, "auto")], [(25, "on"), (85, "off"), (100, "on"), (115, "off")]), spaet=[(20, 400)], ereignisse=START + [(40, HOLD, "off", U)])
    add("64 Ladesperre aus, bevor der Befehl ankommt: „auto“ hinterher", 12,
        lambda s: (befehle(s) == [(25, BLOCK), (100, BLOCK), (215, "auto")] and s.st[STM] == "auto" and s.st[MARKER] == "off" and s.st[HOLD] == "on"
                   and not s.logbuch, f"Befehle {befehle(s)}, Steuermodus {s.st[STM]}, Logbuch {s.logbuch}"),
        spaet=[(20, 400)], ereignisse=START + [(200, FLAG, "off", U)])
    c_nichts = lambda s: (not s.spur, f"Spur {s.spur[:3]}")  # noqa: E731
    add("65 Ladesperre aus, nicht gesperrt, Akku-Modus „Entladen“: kein „auto“", 4, c_nichts, halten="on", sperre="on", modus="Entladen",
        ereignisse=[(60, FLAG, "off", U)])
    add("66 Ladesperre aus, nicht gesperrt, Steuermodus steht auf etwas anderem: kein „auto“", 4, c_nichts, halten="on", sperre="on",
        wr="pv_charge_limit", ereignisse=[(60, FLAG, "off", U)])
    add("67 Ladesperre aus, Merker an, Steuermodus steht schon auf auto: nur der Merker geht aus", 6,
        lambda s: (not befehle(s) and merker(s) == [(75, "off")] and len(s.logbuch) == 1 and not s.notes, f"Spur {s.spur}"),
        **dict(GESPERRT, wr="auto"), ereignisse=[(60, FLAG, "off", U)])

    # die Sperre steht schon ohne Merker da
    add("68 „Laden sperren“ stand schon vor dem Start: übernommen, am Ende gelöst", 12,
        erwarte(["sperre", "ende"], [(615, "auto")], [(25, "on"), (616, "off")], logs=0), wr=BLOCK, ereignisse=START + [(600, HOLD, "off", U)])
    add("69 Sperre ohne Merker im Halten: der Takt setzt ihn nach", 11, erwarte(["sperre"], [], [(300, "on")], "gesperrt", logs=0),
        halten="on", sperre="on", wr=BLOCK)

    # Steuermodus beim Sperren nicht lesbar: Der Merker bleibt an
    add("70 beim Sperren nicht lesbar, dann gesperrt: eigene Meldung, danach nur das Logbuch", 7,
        erwarte(["fehler"], [(25, BLOCK), (200, BLOCK)], [(25, "on")], "gesperrt", (("gerade nicht lesbar", "sobald er wieder da ist"),
                ("cannot be read right now", "as soon as it is back")), 1),
        modbus_verloren=[(0, 30)], ereignisse=START + [(40, STM, "unavailable", WR), (200, STM, "auto", WR)])
    add("71 im Takt beim Sperren nicht lesbar: keine Meldung, Merker bleibt", 10,
        erwarte([], [(300, BLOCK), (500, BLOCK)], [(300, "on")], "gesperrt", logs=1), halten="on", sperre="on", haengt=[(290, 330)],
        ereignisse=[(320, STM, "unknown", WR), (500, STM, "auto", WR)])
    add("72 beim Sperren leerer Steuermodus: gilt als nicht lesbar, Merker bleibt an", 4,
        erwarte(["fehler"], [(25, BLOCK)], [(25, "on")], None, (("gerade nicht lesbar",), ("cannot be read right now",))),
        modbus_verloren=[(0, 30)], ereignisse=START + [(40, STM, "", WR)])

    # Steuermodus am Ende nicht lesbar: nicht gelöst, aber Schalter und Ziel sind schon zurück
    def zuerst(c, sek=60):
        """dazu: Schalter aus und Ziel zurück bei ``sek``, vor jedem Befehl"""
        def d(s):
            ok, msg = c(s)
            aus = [x[0] for x in s.spur if x[1] == "dienst" and x[3] == FLAG]
            return ok and aus == [sek] and ziel_auf(s) == [sek] and s.spur[0][3] == FLAG, f"Schalter aus {aus}, Ziel {ziel_auf(s)}, {msg}"
        return d
    add("73 am Ende kurz nicht lesbar, dann noch gesperrt", 6, zuerst(erwarte(["ende"], [(100, "auto")], [(101, "off")])), **ENDE,
        ereignisse=[(60, HOLD, "off", U), (65, STM, "unavailable", WR), (100, STM, BLOCK, WR)])
    add("74 am Ende kurz nicht lesbar, dann auf auto", 6, zuerst(erwarte(["ende"], [(100, "auto")], [(100, "off")])), **ENDE,
        ereignisse=[(60, HOLD, "off", U), (65, STM, "unknown", WR), (100, STM, "auto", WR)])
    add("75 am Ende lange nicht lesbar: eine Meldung, gelöst, sobald er wieder da ist", 9,
        zuerst(erwarte(["fehler", "ende"], [(400, "auto")], [(401, "off")], worte=UNKLAR)), **ENDE,
        ereignisse=[(60, HOLD, "off", U), (65, STM, "unavailable", WR), (400, STM, BLOCK, WR)])
    add("76 Lösen kommt nicht an, dann nicht lesbar: nicht gelöst", 9,
        zuerst(erwarte(["fehler", "ende"], [(75, "auto"), (400, "auto")], [(400, "off")], worte=UNKLAR)), **ENDE, haengt=[(70, 80)],
        ereignisse=[(60, HOLD, "off", U), (90, STM, "unknown", WR), (400, STM, "auto", WR)])
    add("77 beim Lösen kurz nicht lesbar: wartet auf „auto“", 6, zuerst(erwarte(["ende"], [(75, "auto")], [(100, "off")])), **ENDE,
        spaet=[(70, 100)], ereignisse=[(60, HOLD, "off", U), (80, STM, "unavailable", WR)])
    add("78 am Ende leerer Steuermodus: wartet, nicht gelöst", 4, erwarte(["fehler"], [], [], None, UNKLAR), **ENDE,
        ereignisse=[(60, HOLD, "off", U), (65, STM, "none", WR)])
    add("79 der Start kann nicht lösen: Meldung, danach still bis zum Ende", 12,
        erwarte(["fehler", "ende"], [(480, "auto"), (555, "auto"), (615, "auto")], [(616, "off")], worte=(("lädt NICHT",), ("is NOT charging",))),
        **ENDE, auto_aus=[(100, 480)], neustart=[480], haengt=[(470, 590)], ereignisse=[(200, HOLD, "off", U)])

    # neu gestartet, während das Ende noch löst: Schalter und Ziel gehören dem neuen Lauf
    NEU = [(90, FLAG, "on", U), (90, ZIEL, "30.0", U), (90, ZV, "80.0", U), (94, HOLD, "on", U)]

    def c_neu(meldungen, wr):
        def c(s):
            return (erwarte(meldungen, wr, None, "gesperrt")(s)[0] and s.st[HOLD] == "on" and s.st[ZIEL] == "30.0" and s.st[ZV] == "80.0"
                    and ziel_auf(s) == [60]), erwarte([])(s)[1]
        return c
    add("80 neu gestartet, während am Ende nicht lesbar", 8, c_neu(["sperre"], [(110, "auto"), (126, BLOCK)]), **ENDE,
        ereignisse=[(60, HOLD, "off", U), (65, STM, "unavailable", WR), (110, STM, BLOCK, WR)] + NEU)
    add("81 neu gestartet, während das Lösen hängt", 8, c_neu(["sperre"], [(75, "auto"), (135, BLOCK)]), **ENDE, spaet=[(70, 120)],
        ereignisse=[(60, HOLD, "off", U)] + NEU)
    add("82 neu gestartet, das Lösen kam nicht an: keine Meldung, die Sperre gilt weiter", 8, c_neu([], [(75, "auto")]), **ENDE,
        haengt=[(70, 130)], ereignisse=[(60, HOLD, "off", U)] + NEU)

    # „auto“ am Ende nur hinterher, wenn der Steuermodus schon darauf steht und der Akku-Modus „Automatik“ ist
    c_schalter = lambda s: ([x[2:4] for x in s.spur] == [("input_boolean.turn_off", FLAG), (B.SICHERN, None)], f"Spur {s.spur}")  # noqa: E731
    add("83 liegengebliebener Schalter, Akku-Modus „Entladen“: kein „auto“", 6, c_schalter, sperre="on", modus="Entladen")
    add("84 liegengebliebener Schalter, Steuermodus steht auf etwas anderem: kein „auto“", 6, c_schalter, sperre="on", wr="pv_charge_limit")
    add("85 Ende mit Merker, Steuermodus steht auf etwas anderem: kein „auto“", 4, erwarte(["ende"], [], [(75, "off")], None),
        **dict(ENDE, wr="pv_charge_limit"), ereignisse=[(60, HOLD, "off", U)])

    # Takt mitten in einem anderen Lauf
    add("86 Takt mitten im ersten Sperren", 10,
        erwarte(["fehler", "sperre"], [(300, BLOCK), (375, BLOCK)], [(300, "on"), (360, "off"), (375, "on")], "gesperrt"),
        haengt=[(290, 350)], ereignisse=[(285, FLAG, "on", U), (287, HOLD, "on", U)])
    add("87 Takt mitten im Lösen", 10, zuerst(erwarte(["fehler", "ende"], [(265, "auto"), (340, "auto")], [(341, "off")]), 250), **ENDE,
        haengt=[(260, 330)], ereignisse=[(250, HOLD, "off", U)])

    # Ladesperre im Halten aus, Steuermodus nicht lesbar
    def c_aus(sek, wr):
        return lambda s: (merker(s) == [(sek, "off")] and befehle(s) == wr and len(s.logbuch) == 1 and not s.notes and s.st[STM] == "auto",
                          f"Befehle {befehle(s)}, Merker {merker(s)}, Logbuch {s.logbuch}")
    add("88 Ladesperre aus, nach dem Befehl nicht lesbar: nicht gelöst", 9, c_aus(401, [(75, "auto"), (400, "auto")]), **GESPERRT,
        haengt=[(70, 80)], ereignisse=[(60, FLAG, "off", U), (90, STM, "unavailable", WR), (400, STM, BLOCK, WR)])
    add("89 Ladesperre aus, beim Lösen kurz nicht lesbar: wartet auf „auto“", 6, c_aus(100, [(75, "auto")]), **GESPERRT, spaet=[(70, 100)],
        ereignisse=[(60, FLAG, "off", U), (80, STM, "unknown", WR)])

    # Der Befehl kommt in den 15 s zwischen dem Ausschalten und dem Lauf dazu an: Der Merker ist schon aus, der Steuermodus nicht mehr
    # „auto“. Beim Ende wird diese Sperre gelöst. Lücke in 1.x (gemeldet, nicht behoben): beim Ausschalten im Halten bleibt sie stehen
    def c_bleibt(s):
        return s.st[STM] == BLOCK and s.st[MARKER] == "off" and s.st[HOLD] == "off", f"Steuermodus {s.st[STM]}, Merker {merker(s)}"
    add("90 Befehl kommt gleich nach dem Ende an: auch diese Sperre wird gelöst", 12, lambda s: (
        s.st[STM] == "auto" and merker(s)[-2:] == [(200, "on"), (216, "off")] and befehle(s)[-1] == (215, "auto") and anlaesse(s)[-1] == "ende", f"{s.spur}"), spaet=[(20, 205)],
        ereignisse=START + [(200, HOLD, "off", U)])
    add("91 Befehl kommt gleich nach „Ladesperre aus“ an: Die Sperre bleibt stehen (wie 1.x)", 17, c_bleibt, spaet=[(20, 205)],
        ereignisse=START + [(200, FLAG, "off", U), (700, HOLD, "off", U)])

    # Randfälle: wann gelesen und worauf gewartet wird
    add("92 Ladesperre aus, leerer Steuermodus: nichts", 4, c_nichts, **dict(GESPERRT, wr="none"), ereignisse=[(60, FLAG, "off", U)])
    add("93 liegengebliebener Schalter, Steuermodus nicht lesbar: wartet nicht, kein „auto“ danach", 8, c_schalter, sperre="on", wr="unavailable",
        ereignisse=[(320, STM, "auto", WR)])
    add("94 am Ende kurz nicht lesbar, dabei von Hand „Entladen“: kein „auto“ hinterher", 6,
        zuerst(erwarte(["ende"], [], [(100, "off")], None, (("darf wieder laden",), ("may charge again",)))), **ENDE, spaet=[(95, 130)],
        ereignisse=[(60, HOLD, "off", U), (65, STM, "unavailable", WR), (99, MODUS, "Entladen", U), (100, STM, "auto", WR)])
    add("95 Ladesperre aus, an und wieder aus, während das Lösen hängt: Der erste Lauf löst", 6,
        c_aus(110, [(75, "auto"), (125, "auto"), (140, "auto")]), **GESPERRT, spaet=[(70, 110)],
        ereignisse=[(60, FLAG, "off", U), (80, STM, "unknown", WR), (82, FLAG, "on", U), (84, FLAG, "off", U)])
    add("96 „auto“ am Ende hinterher scheitert: der Lauf geht weiter", 4,
        lambda s: (len(s.fehlversuche) == 1 and erwarte(["ende"], [(75, "auto")], [(75, "off")])(s)[0], f"Spur {s.spur}"),
        **dict(ENDE, wr="auto"), modbus_verloren=[(60, 90)], ereignisse=[(60, HOLD, "off", U)])
    add("97 Ladesperre aus, „auto“ hinterher scheitert: kein Abbruch", 4,
        lambda s: (befehle(s) == [(75, "auto")] and len(s.fehlversuche) == 1 and not s.errors and not s.notes, f"Spur {s.spur}"),
        halten="on", sperre="on", modbus_verloren=[(60, 90)], ereignisse=[(60, FLAG, "off", U)])

    # Sperre ohne Merker, Halten schon aus, der Schalter ist noch an: Das ist unsere (im Takt ab 1.79.5, B-286)
    LIEGT = dict(sperre="on", wr=BLOCK, vorher=80)
    add("98 Start: Sperre ohne Merker, Schalter noch an: gelöst", 4, erwarte(["ende"], [(100, "auto")], [(100, "on"), (101, "off")]), **LIEGT, neustart=[100])
    add("98b … im Takt: ebenso", 7, erwarte(["ende"], [(300, "auto")], [(300, "on"), (301, "off")]), **LIEGT)
    add("98c … Start, Steuermodus auf etwas anderem: nicht unsere", 4, lambda s: (not befehle(s) and not merker(s) and not s.notes, f"{s.spur}"),
        **dict(LIEGT, wr="block_discharging"), neustart=[100])
    add("98d … der Schalter ist aus: nicht unsere", 4, lambda s: (not befehle(s) and not merker(s) and not s.notes, f"{s.spur}"),
        **dict(LIEGT, sperre="off"), neustart=[100])
    add("98e Start mitten im Halten, Sperre ohne Merker: nur der Merker", 4, erwarte(["sperre"], [], [(100, "on")], "gesperrt"), halten="on", sperre="on", wr=BLOCK, neustart=[100])

    # Der Helfer für den Merker fehlt: nicht sperren, einmal melden
    OHNE = dict(ohne=[MARKER])

    def c_fehlt(*sek):
        def c(s):
            return (not befehle(s) and [int((x[0] - B.T0).total_seconds()) for x in s.notes] == list(sek) and all(a == "fehler" for a in anlaesse(s))
                    and all(("„" + MARKER + "“ fehlt" in x[2]) or ("“" + MARKER + "” is missing" in x[2]) for x in s.notes)), f"{s.spur}"
        return c
    add("99 Helfer fehlt: eine Meldung beim Start von Laden & Halten, keine Sperre", 11, c_fehlt(40), **OHNE, ereignisse=START)
    add("99b … Ladesperre erst im Halten an: eine Meldung", 11, c_fehlt(75), **OHNE, halten="on", ereignisse=[(60, FLAG, "on", U)])
    add("99c … beides in derselben Sekunde", 4, c_fehlt(75, 90), **OHNE, ereignisse=[(60, FLAG, "on", U), (60, HOLD, "on", U)])
    add("99d … beim Start von Home Assistant", 4, c_fehlt(100), **OHNE, halten="on", sperre="on", neustart=[100])
    add("99e … ohne Ladesperre: nichts", 4, c_nichts, **OHNE, ereignisse=[(60, HOLD, "on", U)])
    add("99f … Laden & Halten hält über die Entladesperre: nichts", 4, c_nichts, **OHNE, halten_merker="on", ereignisse=START[1:])
    add("99g … Akku-Modus „Entladen“: nichts", 4, c_nichts, **OHNE, modus="Entladen", ereignisse=START[1:])
    add("99h … Ladesperre wieder aus, ohne dass etwas geschah", 4, lambda s: (not s.notes, f"{s.spur}"), **OHNE, halten="on", sperre="on", ereignisse=[(60, FLAG, "off", U)])
    add("99i Helfer nicht verfügbar: ebenso", 4, c_fehlt(40), merker="unavailable", ereignisse=START)

    # „auto“ nicht hinterher, wenn Laden & Halten selbst über die Entladesperre hält
    add("100 liegengebliebener Schalter, Entladesperre aktiv: kein „auto“", 6, c_schalter, sperre="on", halten_merker="on")
    add("100b … sie beginnt erst, während der Steuermodus nicht lesbar ist", 5, lambda s: (not befehle(s) and merker(s) == [(100, "off")], f"{s.spur}"),
        **dict(ENDE, wr="unavailable"), ereignisse=[(60, HOLD, "off", U), (90, HBM, "on", LH), (100, STM, "auto", WR)])
    add("100c Ladesperre aus, bevor sie angekommen ist, Entladesperre aktiv: kein „auto“", 4, c_nichts, halten="on", sperre="on", halten_merker="on",
        ereignisse=[(60, FLAG, "off", U)])

    # Wann gleich gesichert wird (1.x B-251)
    def c_sichern(*sek):
        def c(s):
            ist = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN]
            return ist == list(sek), f"gesichert {ist}, Spur {s.spur}"
        return c
    add("101 der Wechselrichter nimmt die Sperre nie an: nur die Versuche beim Beginn werden gesichert", 16, c_sichern(25, 100), haengt=[(0, 9999)], ereignisse=START)
    add("101b … im Takt gelingt sie: auch das", 11, c_sichern(25, 100, 301), haengt=[(0, 290)], ereignisse=START)
    add("101c … im Takt ist er nach dem Befehl leer: auch das", 7, c_sichern(360), halten="on", sperre="on", haengt=[(290, 330)], ereignisse=[(320, STM, "none", WR)])
    add("101d erneut sperren: nicht", 7, c_sichern(), **GESPERRT, ereignisse=[(100, STM, "auto", WR)])
    add("101e Ende: Schalter und Ziel gleich, das misslungene Lösen im Takt nicht noch einmal", 12, c_sichern(135), **ENDE, haengt=[(50, 9999)], ereignisse=[(60, HOLD, "off", U)])
    add("101f Ende ohne Schalter und Ziel: das Lösen", 4, c_sichern(76), **dict(GESPERRT, sperre="off"), ereignisse=[(60, HOLD, "off", U)])
    add("101g nur das Ziel nachgeholt: auch das", 6, c_sichern(300), vorher=80)

    # ---- 1.x 1.79.5: Schalter und Ziel gehen gleich beim Ende zurück ----
    # B-286: Der Befehl zum Sperren kommt in den 15 s nach dem Ende an, und Home Assistant startet neu
    def c_takt_frei(sek):
        return lambda s: (erwarte([])(s)[1] and befehle(s)[-1] == (sek, "auto") and anlaesse(s).count("ende") == 1
                          and [s.st[x] for x in (STM, MARKER, FLAG, ZIEL, ZV)] == ["auto", "off", "off", "80.0", "0.0"], erwarte([])(s)[1])
    BIS600 = START + [(600, HOLD, "off", U)]
    add("102 Befehl kommt nach dem Ende an, dann startet Home Assistant neu: im Takt frei", 17, c_takt_frei(900), spaet=[(20, 605)], ha_aus=[(607, 720)], ereignisse=BIS600)
    add("102b … der Befehl kommt erst nach dem Neustart an", 17, c_takt_frei(900), spaet=[(20, 740)], ha_aus=[(603, 720)], ereignisse=BIS600)
    add("102c Befehl kommt an, Ende ohne diese Funktion: im Takt frei", 17, c_takt_frei(900), spaet=[(20, 605)], auto_aus=[(590, 660)], ereignisse=BIS600)

    # B-244: gleich danach wieder Laden & Halten, diesmal ohne Ladesperre
    def c_ohne(*wr, ziel="80.0"):
        return lambda s: ([s.st[x] for x in (STM, MARKER, FLAG, HOLD, ZIEL, ZV)] == ["auto", "off", "off", "on", ziel, "0.0"]
                          and (not wr or befehle(s) == list(wr)), f"{erwarte([])(s)[1]}, Halten {s.st[HOLD]}")
    for sek in (1, 3, 14, 15, 16):
        add(f"103 neu gestartet {sek} s nach dem Ende, ohne Ladesperre: Der neue Lauf erbt nichts", 12, c_ohne((215, "auto"), (231, "auto")), **ENDE,
            ereignisse=[(200, HOLD, "off", U), (200 + sek, HOLD, "on", U)])
    add("103b … die Ladesperre kam vorher nie an: danach auch nicht mehr", 15, c_ohne(), spaet=[(20, 608)], ereignisse=BIS600 + [(603, HOLD, "on", U)])
    add("103c … mit anderem Ziel: es bleibt am Ende stehen", 15, lambda s: (
        [s.st[x] for x in (STM, MARKER, FLAG, HOLD, ZIEL, ZV)] == ["auto", "off", "off", "off", "60.0", "0.0"], erwarte([])(s)[1]), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (202, ZIEL, "60.0", U), (203, HOLD, "on", U), (700, HOLD, "off", U)])

    # B-245: „Modul nachrüsten“ gleich noch einmal – die Karte setzt „Ziel vorher“, Ziel und Ladesperre, 4 s später Laden & Halten
    def wieder(ab, halten=True, bis=700):
        t = 200 + ab
        return ([(200, HOLD, "off", U), (t, ZV, "80.0", U), (t, ZIEL, "30.0", U), (t, FLAG, "on", U)]
                + ([(t + 4, HOLD, "on", U)] if halten else []) + ([(bis, HOLD, "off", U)] if halten and bis else []))

    def c_wieder(s):
        zust = [s.st[x] for x in (STM, MARKER, FLAG, ZIEL, ZV)]
        return zust == [BLOCK, "on", "on", "30.0", "80.0"] and s.st[HOLD] == "on", f"{zust}, Befehle {befehle(s)}"
    for ab in (1, 8, 12, 14, 15, 16, 20):
        add(f"104 „Modul nachrüsten“ {ab} s nach dem Ende neu gestartet: sperrt wieder", 10, c_wieder, **ENDE, ereignisse=wieder(ab, bis=None))
        add(f"104b … nach {ab} s, am Ende frei mit dem Ziel von ganz vorher", 15, lambda s: (
            erwarte(anlaesse(s))(s)[0] and befehle(s)[-1] == (715, "auto") and ziel_auf(s) == [200, 700], erwarte([])(s)[1]), **ENDE, ereignisse=wieder(ab))
    add("104c … nach 8 s begonnen und abgebrochen: der Takt räumt auf", 12, lambda s: (
        erwarte(["ende"])(s)[0] and befehle(s)[-1] == (300, "auto"), erwarte([])(s)[1]), **ENDE, ereignisse=wieder(8, halten=False))
    add("104d … erst „Ziel vorher“ gesetzt, sonst noch nichts: auch das gehört dem neuen Lauf", 12, lambda s: (
        ziel_auf(s, 70) == [300] and merker(s) == [(301, "off")] and anlaesse(s) == ["ende"], erwarte([])(s)[1]), **ENDE,
        ereignisse=[(200, HOLD, "off", U), (205, ZV, "70.0", U)])

    add("105 Schalter „Laden & Halten“ mitten im Halten gelöscht: gelöst", 8, erwarte(["ende"], [(215, "auto")], [(216, "off")]), **ENDE, geloescht=[(200, HOLD)])
    add("105b … „Ziel vorher“ gerade erst geändert: ebenso", 8, erwarte(["ende"], [(215, "auto")], [(216, "off")], ziel="70.0"), **ENDE,
        ereignisse=[(170, ZV, "70.0", U)], geloescht=[(200, HOLD)])
    add("105c … dabei der Merker aus: nur der Schalter und das Ziel (wie 1.x)", 8, lambda s: (
        not befehle(s) and not merker(s) and s.st[FLAG] == "off" and s.st[STM] == BLOCK, f"{s.spur}"), **dict(ENDE, merker="off"),
        ereignisse=[(170, ZV, "70.0", U)], geloescht=[(200, HOLD)])
    add("106 Sperren misslang bis zum Ende: still aufgeräumt", 14, lambda s: (erwarte(anlaesse(s))(s)[0] and set(anlaesse(s)) == {"fehler"}, erwarte([])(s)[1]),
        modbus_verloren=[(0, 660)], ereignisse=BIS600)

    # nur das Ziel war zurückzustellen (keine Ladesperre): eine Zeile im Logbuch, keine Meldung
    def c_nur_ziel(sek, neu):
        return lambda s: (ziel_auf(s) == [sek] and not s.notes and not befehle(s) and len(s.logbuch) == 1 and len(nachgeholt(s)) == (0 if neu else 1)
                          and s.st[ZV] == "0.0", f"Ziel bei {ziel_auf(s)}, Meldungen {s.notes}, Logbuch {s.logbuch}")
    add("107 Ende ohne Ladesperre, Ziel gemerkt: gleich zurück, nur Logbuch", 7, c_nur_ziel(60, True), halten="on", vorher=80, ereignisse=[(60, HOLD, "off", U)])
    add("107b … der Akku entlädt gerade: erst danach", 12, c_nur_ziel(415, False), halten="on", vorher=80, modus="Entladen", wr="discharge_to_grid",
        ereignisse=[(60, HOLD, "off", U), (400, MODUS, "Automatik", U)])
    add("107c … Ziel vorher unter 10: nichts", 7, c_nichts, halten="on", vorher=9, ereignisse=[(60, HOLD, "off", U)])
    add("107d … Ziel vorher über 100: höchstens 100", 7, lambda s: (ziel_auf(s, 100) == [60] and s.st[ZIEL] == "100.0", f"{s.spur}"), **dict(GESPERRT, vorher=120),
        ereignisse=[(60, HOLD, "off", U)])

    add("107e … über 100 und erst vom Takt nachgeholt: höchstens 100", 6, lambda s: (ziel_auf(s, 100) == [300] and s.st[ZIEL] == "100.0", f"{s.spur}"), vorher=120)
    add("107f „Ziel vorher“ in derselben Sekunde gesetzt, der Akku lädt aus dem Netz: gehört zum alten Lauf", 8, erwarte(["ende"], [], [(228, "off")], None), **ENDE,
        ereignisse=[(198, MODUS, "Laden aus Netz", U), (200, HOLD, "off", U), (200, ZV, "70.0", U)])
    add("108b Der Merker fehlt, gesperrt ist nichts: nur Schalter und Ziel", 7, lambda s: (
        [x[2:4] for x in s.spur if x[1] == "dienst"] == [("input_boolean.turn_off", FLAG), ("input_number.set_value", ZIEL), ("input_number.set_value", ZV), (B.SICHERN, None)]
        and not s.notes, f"{s.spur}"), **dict(OHNE, halten="on", sperre="on", vorher=80, modus="Automatik", halten_merker="on"), ereignisse=[(60, HOLD, "off", U)])
    add("108 Der Merker fehlt inzwischen, gesperrt ist noch: gelöst und gemeldet", 12, lambda s: (
        befehle(s) == [(75, "auto")] and anlaesse(s) == ["ende"] and s.st[STM] == "auto" and s.st[FLAG] == "off", f"{s.spur}"),
        **dict(OHNE, halten="on", sperre="on", wr=BLOCK, vorher=80), ereignisse=[(60, HOLD, "off", U)])
    add("110 „Laden & Halten“ war nicht verfügbar und kommt als „aus“ zurück, der Merker geht erst dann an: gemeldet", 8,
        erwarte(["ende"], [(215, "auto")], [(215, "off")], None), halten="unavailable", ereignisse=[(200, HOLD, "off", None), (205, MARKER, "on", U)])
    add("109 Schalter „Laden & Halten“ kurz nicht verfügbar: nichts geht zurück", 8, lambda s: (
        not ziel_auf(s) and not befehle(s) and s.st[STM] == BLOCK and s.st[FLAG] == "on", f"{s.spur}"), **ENDE,
        ereignisse=[(200, HOLD, "unavailable", None), (205, HOLD, "on", None)])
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
