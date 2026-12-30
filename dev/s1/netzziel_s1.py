"""S-1 für „Netzziel“ (Spitzen kappen und Einspeisen, Baustein 3): Blueprint und Python-Ablauf durch dieselben
Szenarien, Spuren vergleichen.

  python3 dev/s1/netzziel_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/netzziel_s1.py pruefen [-v]

Die Welt: Start Mittwoch 9. Dezember 15:30 (UTC), Akku-Modus „Automatik“, Steuermodus „auto“, Ladestand 60 %, beide
Stufen „Aus“, Merker leer. Der Wechselrichter wie in ``test_lastspitzen.py`` von 1.x: Die Ziel-Einspeisung ist nur bei
„manual“ lesbar (``nachlauf`` Sekunden nach dem Umschalten), behält ihren Wert (am Anfang 20 W), nimmt Werte auf 10 W
gerundet (``abweichung`` W daneben, ``rueck`` Sekunden bis der neue Wert zu lesen ist); ``tot``: Zeiträume, in denen der
Web-Zugang nichts annimmt (ohne Fehler); ``tot_zahl``: nur das Schreiben der Ziel-Einspeisung geht still verloren;
``max_wert``: der Wechselrichter nimmt höchstens so viel (Betrag). Golden aus dem Blueprint v1.44.7 (B-082: ein Wert gilt
nur als gesetzt, wenn er passt oder sich beim Schreiben bewegt hat und nicht harmlos ist; Szenarien 91–102). Der Ladestand wird alle 10 s neu gemeldet (``soc_still``: nie; ``soc_alt``:
zuletzt vor … s gemeldet). Achtung: Die Monate der Einspeise-Vorgabe sind Mai–August; die Szenarien setzen sie.
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

NZ = B.kern_laden("netzziel_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "netzziel.json"
U = B.U

SCO, ZIEL, STEUER = "select.eigenverbrauch", "number.ziel_einspeisung", "select.steuermodus"
SOC, PROG = "sensor.ladestand", "sensor.pv_morgen"
K_STUFE, K_WERTE = "input_select.akku_lastspitzen", "input_text.akku_lastspitzen_werte"
F_STUFE, F_WERTE = "input_select.akku_einspeisen", "input_text.akku_einspeisen_werte"
MERKER, MODUS, HALTEN = "input_text.akku_netzziel_merker", "input_select.akku_modus", "input_boolean.akku_laden_halten"
T0S = int(B.T0.timestamp())


def um(hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return int(B.T0.replace(hour=h, minute=m, second=0).timestamp())


def js(**x):
    return json.dumps(x, separators=(",", ":"))


M0 = js(w=0, s="", p=0, k=0, f=0, b=0, r=0)
FW = {"a": "15:31", "e": "17:00", "s": 45, "p": 1500, "m": [12]}  # Einspeisen ab der ersten Minute


def fw(**x):
    return js(**{**FW, **x})


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        self.wert = float(k.get("wert", 20.0))  # was der Wechselrichter als Ziel-Einspeisung gespeichert hat
        sco = k.get("sco", "auto")
        werte = {SCO: sco, ZIEL: k.get("ziel", str(self.wert) if sco == "manual" else "unavailable"), STEUER: k.get("steuer", "auto"),
                 SOC: k.get("soc", "60.0"), K_STUFE: k.get("k_stufe", "Aus"), K_WERTE: k.get("k_werte", ""),
                 F_STUFE: k.get("f_stufe", "Aus"), F_WERTE: k.get("f_werte", ""), MERKER: k.get("merker", ""),
                 MODUS: k.get("modus", "Automatik"), HALTEN: k.get("halten", "off")}
        if "prog" in k:
            werte[PROG] = k["prog"]
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        if "soc_alt" in k:
            self.reported[SOC] = B.T0 - timedelta(seconds=k["soc_alt"])
        self.tot = [(B.zeit(a), B.zeit(b)) for a, b in k.get("tot", [])]
        self.fehler = [(B.zeit(a), B.zeit(b)) for a, b in k.get("fehler", [])]  # Schreiben scheitert mit Fehler
        self.fehler_zahl = [(B.zeit(a), B.zeit(b)) for a, b in k.get("fehler_zahl", [])]  # nur die Ziel-Einspeisung
        # ab 1.44.7 (B-082): nur das Schreiben der Ziel-Einspeisung geht still verloren (tot_zahl); der Wechselrichter
        # nimmt höchstens max_wert W (Betrag)
        self.tot_zahl = [(B.zeit(a), B.zeit(b)) for a, b in k.get("tot_zahl", [])]

    def eingaben_vorgabe(self):
        return {"optimisation_entity": SCO, "feed_target_entity": ZIEL, "storage_mode_entity": STEUER, "soc_entity": SOC,
                "peak_stage_entity": K_STUFE, "peak_values_entity": K_WERTE, "feed_stage_entity": F_STUFE,
                "feed_values_entity": F_WERTE, "memo_entity": MERKER, "mode_entity": MODUS, "hold_entity": HALTEN}

    def physik(self):
        for p in sorted([p for p in self.pending if p[0] <= self.now], key=lambda p: p[0]):
            self.pending.remove(p)
            if p[1] == ZIEL and self.st[SCO] != "manual":
                continue  # inzwischen wieder „auto“: bleibt unlesbar
            self.set(p[1], p[2], None, parent=p[3])
        if not self.kw.get("soc_still") and "soc_alt" not in self.kw and int((self.now - B.T0).total_seconds()) % 10 == 0:
            self.set(SOC, self.st[SOC], None)  # gleicher Wert, neu gemeldet

    def nach_zustand(self, e, old, new, user, parent):
        if e == SCO:  # die Ziel-Einspeisung gibt es nur bei „manual“
            if new == "manual":
                self.pending.append((self.now + timedelta(seconds=self.kw.get("nachlauf", 4)), ZIEL, str(self.wert), "wr"))
            else:
                self.set(ZIEL, "unavailable", None, parent="wr")
        elif e == ZIEL and user is not None and B._is_number(new):
            self.wert = float(new)

    def _tot(self):
        return any(a <= self.now < b for a, b in self.tot)

    def _fehler(self, nur_zahl=False):
        if any(a <= self.now < b for a, b in self.fehler + (self.fehler_zahl if nur_zahl else [])):
            raise RuntimeError("Writing to the inverter failed: web API")

    def _dienst(self, a, ent, data):
        if a == "select.select_option":
            assert ent == SCO and data["option"] in ("auto", "manual"), (a, ent, data)
            self._fehler()
            if not self._tot():
                self.set(SCO, data["option"], None, parent="nz")
        elif a == "number.set_value":
            assert ent == ZIEL and self.st[SCO] == "manual" and self.st[ZIEL] != "unavailable", (a, ent, self.st[SCO], self.st[ZIEL])
            self._fehler(nur_zahl=True)
            if self._tot() or any(a <= self.now < b for a, b in self.tot_zahl):
                return
            self.wert = round(float(data["value"]) / 10) * 10 + self.kw.get("abweichung", 0)
            if "max_wert" in self.kw:
                self.wert = max(-self.kw["max_wert"], min(self.kw["max_wert"], self.wert))
            if self.kw.get("rueck"):
                self.pending.append((self.now + timedelta(seconds=self.kw["rueck"]), ZIEL, str(float(self.wert)), "nz"))
            else:
                self.set(ZIEL, str(float(self.wert)), None, parent="nz")
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str) and len(data["value"]) <= 160, (ent, data)
            self.set(ent, data["value"], None, parent="nz")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    prog = e.get("forecast_entity")
    r = NZ.NetzzielRollen(optimierung=SCO, einspeisung=ZIEL, steuermodus=STEUER, soc=SOC, stufe_k=K_STUFE, werte_k=K_WERTE,
                          stufe_f=F_STUFE, werte_f=F_WERTE, merker=MERKER, modus=MODUS, halten=HALTEN,
                          prognose=prog if isinstance(prog, str) and prog else None)
    return NZ.Netzziel(r, NZ.NetzzielEinstellungen(prognose_min=e.get("forecast_min", 25), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[2], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def werte(s):
    """Geschriebene Ziel-Einspeisungen."""
    return [d["value"] for _, d in dienste(s, "number.set_value")]


def optionen(s):
    return [d["option"] for _, d in dienste(s, "select.select_option")]


SPEIST = ("speist 1500 W ein, bis 45 % oder 17:00 (Ladestand 60 %)", "feeds in 1500 W until 45 % or 17:00 (state of charge 60 %)")
BEENDET = ("beendet, Eigenverbrauch wieder automatisch", "ended, self-consumption automatic again")
HAND = ("setzt aus: Zielwert wurde von Hand geändert", "pauses: target value was changed by hand")


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    # ---- Grundlagen ----
    def c1(s):
        return (merker(s) == json.loads(M0) and len(dienste(s)) == 1 and not s.logbuch), f"Merker {s.st[MERKER]}, Spur {s.spur}"
    add("1 Beide Aus, Merker leer: einmal den vollständigen Merker, dann nichts", 4, c1)
    add("2 Merker „unknown“ (neu angelegt): ebenso", 4, c1, merker="unknown")

    def c3(s):
        return not s.spur, f"Spur {s.spur[:3]}"
    add("3 Beide Aus, Merker vollständig: läuft nicht", 4, c3, merker=M0)

    # ---- Einspeisen ----
    def c4(s):
        m = merker(s)
        return (optionen(s) == ["manual"] and werte(s) == [1500] and s.st[ZIEL] == "1500.0" and m["w"] == 1500 and m["s"] == "ok"
                and len(logs(s, *SPEIST)) == 1), f"Merker {m}, Logbuch {logs(s)}, Werte {werte(s)}"
    add("4 Einspeisen Aktiv im Zeitfenster: manual, 1500 W, Merker ok, Logbuch", 5, c4, f_stufe="Aktiv", f_werte=fw())

    def c5(s):
        m = merker(s)
        return (optionen(s) == ["manual", "auto"] and werte(s) == [1500, 20] and m["w"] == 0 and m["f"] == um("15:31")
                and len(logs(s, *BEENDET)) == 1 and len(logs(s, *SPEIST)) == 1 and s.st[SCO] == "auto"), \
            f"Merker {m}, Logbuch {logs(s)}, Optionen {optionen(s)}"
    add("5 Einspeisen: Ladestand erreicht → 20 W, auto, Zeitfenster fertig (kein Neustart)", 12, c5, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(300, SOC, "45.0", None), (500, SOC, "50.0", None)])

    def c6(s):
        m = merker(s)
        return (optionen(s) == ["manual", "auto"] and m["w"] == 0 and m["f"] == 0 and len(logs(s, *BEENDET)) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("6 Einspeisen: Zeitfenster endet → zurück", 9, c6, f_stufe="Aktiv", f_werte=fw(e="15:36"))

    def c7(s):
        m = merker(s)
        return (not optionen(s) and len(logs(s, "nur beobachtet: speist 1500 W", "observed only: feeds in 1500 W")) == 1
                and m["b"] == um("15:31") and m["w"] == 0), f"Merker {m}, Logbuch {logs(s)}"
    add("7 Einspeisen Nur beobachten: einmal je Zeitfenster ins Logbuch, sonst nichts", 5, c7, f_stufe="Nur beobachten",
        f_werte=fw())

    def c_nichts(s):
        return not optionen(s) and not werte(s), f"Optionen {optionen(s)}, Logbuch {logs(s)}"
    add("8 Einspeisen: Monat nicht in der Vorgabe (Mai–August) → nichts", 4, c_nichts, f_stufe="Aktiv",
        f_werte=js(a="15:31", e="17:00", s=45, p=1500))
    add("9 Vorhersage unter dem Minimum (20 < 25) → nichts", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(), prog="20.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})

    def c_speist(s):
        return optionen(s) == ["manual"] and werte(s) == [1500], f"Optionen {optionen(s)}, Logbuch {logs(s)}"
    add("10 Vorhersage über dem Minimum (30 ≥ 25) → speist", 4, c_speist, f_stufe="Aktiv", f_werte=fw(), prog="30.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})
    add("11 Feineinstellung v=10 geht vor der Eingabe (25)", 4, c_speist, f_stufe="Aktiv", f_werte=fw(v=10), prog="20.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})
    add("12 v als Text „35“: 30 reicht nicht", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(v="35"), prog="30.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})
    add("13 v=true zählt nicht → Eingabe 25 (10 reicht nicht)", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(v=True), prog="10.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})
    add("14 v=500 → höchstens 200 (250 reicht)", 4, c_speist, f_stufe="Aktiv", f_werte=fw(v=500), prog="250.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})
    add("14b v=\"abc\" zählt nicht → Eingabe 25", 4, c_speist, f_stufe="Aktiv", f_werte=fw(v="abc"), prog="30.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})

    def c15(s):
        return (optionen(s) == ["manual"] and merker(s)["w"] == 1500), f"Optionen {optionen(s)}, Merker {merker(s)}"
    add("15 Vorhersage fällt während des Einspeisens: läuft weiter", 6, c15, f_stufe="Aktiv", f_werte=fw(), prog="30.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25}, ereignisse=[(200, PROG, "5.0", None)])

    def c16(s):
        return (werte(s) == [1500] and len(logs(s, "bis 45 % oder 01:00", "until 45 % or 01:00")) == 1), f"Logbuch {logs(s)}"
    add("16 Zeitfenster über Mitternacht (15:31–01:00)", 4, c16, f_stufe="Aktiv", f_werte=fw(e="01:00"))

    def c17(s):
        return (werte(s) == [1500] and len(logs(s, "bis 10 % oder", "until 10 % or")) == 1), f"Logbuch {logs(s)}"
    add("17 Ladestand-Ziel 5 → mindestens 10", 4, c17, f_stufe="Aktiv", f_werte=fw(s=5), soc="10.5")

    def c18(s):
        return werte(s) == [800] and s.st[ZIEL] == "800.0", f"Werte {werte(s)}"
    add("18 Leistung aus den Einstellungen (800 W)", 4, c18, f_stufe="Aktiv", f_werte=fw(p=800))

    def c18b(s):
        return bool(logs(s, "(Ladestand 62 %)", "(state of charge 62 %)")), f"Logbuch {logs(s)}"
    add("18b Ladestand 62,5 % im Text: gerundet wie HA (62)", 4, c18b, f_stufe="Aktiv", f_werte=fw(), soc="62.5")

    # ---- Spitzen kappen ----
    def c19(s):
        m = merker(s)
        return (werte(s) == [-500] and m["k"] == 1 and m["w"] == -500 and m["s"] == "ok"
                and len(logs(s, "holt 500 W aus dem Netz (Ladestand 20 %)", "draws 500 W from the grid (state of charge 20 %)")) == 1), \
            f"Merker {m}, Logbuch {logs(s)}"
    add("19 Lastspitzen Aktiv, Ladestand 20 %: Stufe 1, −500 W", 4, c19, k_stufe="Aktiv", k_werte=js(ka=1), soc="20.0")

    def c20(s):
        return werte(s) == [-500, -1200, -1900] and optionen(s) == ["manual"], f"Werte {werte(s)}, Logbuch {logs(s)}"
    add("20 Stufen nach unten: 20 → 14 → 9 %", 9, c20, k_stufe="Aktiv", k_werte=js(ka=1), soc="20.0",
        ereignisse=[(180, SOC, "14.0", None), (360, SOC, "9.0", None)])

    def c21(s):
        return (werte(s) == [-1200, -500, 20] and optionen(s) == ["manual", "auto"] and len(logs(s, *BEENDET)) == 1
                and merker(s)["k"] == 0), f"Werte {werte(s)}, Merker {merker(s)}, Logbuch {logs(s)}"
    add("21 Lösen erst 4 % darüber: 14 → 17 (bleibt) → 19,5 (Stufe 1) → 28,5 (aus)", 12, c21, k_stufe="Aktiv", k_werte=js(ka=1),
        soc="14.0", ereignisse=[(180, SOC, "17.0", None), (360, SOC, "19.5", None), (540, SOC, "28.5", None)])
    add("22 ka=0: nichts", 4, c_nichts, k_stufe="Aktiv", k_werte=js(ka=0), soc="20.0")

    def c23(s):
        return werte(s) == [-300], f"Werte {werte(s)}"
    add("23 eigene Stufen [[30, 300]]", 4, c23, k_stufe="Aktiv", k_werte=js(ka=1, k=[[30, 300]]), soc="25.0")
    add("24 Monate [1]: im Dezember nichts", 4, c_nichts, k_stufe="Aktiv", k_werte=js(ka=1, m=[1]), soc="20.0")

    def c25(s):
        return (not optionen(s) and len(logs(s, "nur beobachtet: holt 500 W", "observed only: draws 500 W")) == 1
                and len(logs(s, "nur beobachtet: holt 1200 W", "observed only: draws 1200 W")) == 1 and len(logs(s)) == 2), \
            f"Logbuch {logs(s)}"
    add("25 Lastspitzen Nur beobachten: nur bei steigender Stufe ins Logbuch", 8, c25, k_stufe="Nur beobachten", k_werte=js(ka=1),
        soc="20.0", ereignisse=[(180, SOC, "14.0", None), (360, SOC, "17.0", None)])

    def c26(s):
        return werte(s) == [1500], f"Werte {werte(s)}"
    add("26 Beide Aktiv: Einspeisen geht vor", 4, c26, k_stufe="Aktiv", k_werte=js(ka=1), f_stufe="Aktiv", f_werte=fw(s=15),
        soc="20.0")

    def c27(s):
        return werte(s) == [1500, -500] and optionen(s) == ["manual"], f"Werte {werte(s)}, Optionen {optionen(s)}"
    add("27 Einspeisen endet, Lastspitzen übernimmt ohne „auto“ dazwischen", 9, c27, k_stufe="Aktiv", k_werte=js(ka=1),
        f_stufe="Aktiv", f_werte=fw(s=15, e="15:35"), soc="20.0")

    # ---- Sperren ----
    def c_zurueck(s):
        return (optionen(s) == ["manual", "auto"] and werte(s) == [1500, 20] and len(logs(s, *BEENDET)) == 1), \
            f"Optionen {optionen(s)}, Werte {werte(s)}, Logbuch {logs(s)}"
    add("28 Akku-Modus „Laden aus Netz“ während des Einspeisens → zurück", 7, c_zurueck, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, MODUS, "Laden aus Netz", U)])
    add("29 Laden & Halten an → zurück", 7, c_zurueck, f_stufe="Aktiv", f_werte=fw(), ereignisse=[(200, HALTEN, "on", U)])
    add("30 Steuermodus charge_from_grid → zurück", 7, c_zurueck, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, STEUER, "charge_from_grid", None)])
    add("31 Steuermodus nicht lesbar während des Einspeisens: weiter", 7, c_speist, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, STEUER, "unavailable", None)])
    add("32 Steuermodus nicht lesbar vor dem Start: fängt nicht an", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(), steuer="unavailable")
    add("33 Ladestand seit über 1 h nicht gemeldet: fängt nicht an", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(), soc_alt=3700)

    def c34(s):
        t_auto = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option" and x[4].get("option") == "auto"]
        return (optionen(s) == ["manual", "auto"] and t_auto and 3600 <= t_auto[0] <= 3720), f"auto bei {t_auto}, Optionen {optionen(s)}"
    add("34 Ladestand friert ein (nicht mehr gemeldet): nach einer Stunde zurück", 64, c34, f_stufe="Aktiv", f_werte=fw(),
        soc_still=True)
    add("35 Ladestand gleich, aber gemeldet: über eine Stunde weiter", 64, c_speist, f_stufe="Aktiv", f_werte=fw())

    # ---- 1.x 1.79.0 (B-238): Ladestand kurz nicht lesbar – was läuft, läuft weiter, nichts Neues beginnt ----
    KS = dict(k_stufe="Aktiv", k_werte=js(ka=1))
    FS = dict(f_stufe="Aktiv", f_werte=fw())
    WEG = (200, SOC, "unavailable", None)

    def c_auto(ab, bis, *soll):
        def c(s):
            t = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option" and x[4].get("option") == "auto"]
            return len(t) == 1 and ab <= t[0] <= bis and werte(s) == list(soll), f"auto bei {t}, Werte {werte(s)}"
        return c

    def c_bleibt(*soll):
        return lambda s: (optionen(s) == ["manual"] and werte(s) == list(soll) and merker(s)["w"] == soll[-1] and merker(s)["f"] == 0,
                          f"Optionen {optionen(s)}, Werte {werte(s)}, Merker {merker(s)}")

    def c_ab(sek, *soll):
        def c(s):
            t = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "select.select_option"]
            return len(t) == 1 and sek <= t[0] < sek + 60 and werte(s) == list(soll), f"manual bei {t}, Werte {werte(s)}"
        return c
    add("35b Lastspitzen, Ladestand 10 min weg: läuft weiter", 16, c_bleibt(-500), **KS, soc="20.0", ereignisse=[WEG, (800, SOC, "20.0", None)])
    add("35c … nach 15 Minuten zurück", 21, c_auto(1100, 1160, -500, 20), **KS, soc="20.0", ereignisse=[WEG])
    add("35d Einspeisen, Ladestand 10 min weg: läuft weiter, das Zeitfenster ist nicht fertig", 16, c_bleibt(1500), **FS,
        ereignisse=[WEG, (800, SOC, "60.0", None)])
    add("35e … nach 15 Minuten zurück", 21, c_auto(1100, 1160, 1500, 20), **FS, ereignisse=[WEG])
    add("35f Einspeisen, Ladestand beim Beginn kurz weg: beginnt erst danach", 7, c_ab(240, 1500), **FS, soc="unavailable",
        ereignisse=[(230, SOC, "60.0", None)])
    add("35g Lastspitzen ebenso", 7, c_ab(240, -500), **KS, soc="unavailable", ereignisse=[(230, SOC, "20.0", None)])
    add("35h Stufe 2 bleibt im kurzen Ausfall, danach Stufe 3", 14, c_bleibt(-1200, -1900), **KS, soc="14.0",
        ereignisse=[WEG, (600, SOC, "9.0", None)])
    add("35i Ladestand kurz weg, das Zeitfenster endet: zurück", 9, c_auto(300, 360, 1500, 20), f_stufe="Aktiv", f_werte=fw(e="15:36"),
        ereignisse=[WEG])
    add("35j von Hand pausiert, dann Ladestand kurz weg: bleibt pausiert", 14, lambda s: (
        optionen(s) == ["manual"] and merker(s)["p"] == 1 and merker(s)["w"] == 0, f"{optionen(s)} {merker(s)}"), **FS,
        ereignisse=[(200, SCO, "auto", U), (560, SOC, "unavailable", None), (680, SOC, "60.0", None)])
    add("35k Lastspitzen von Hand pausiert, dann kurz weg: bleibt pausiert", 14, lambda s: (
        optionen(s) == ["manual"] and merker(s)["p"] == 1 and merker(s)["w"] == 0, f"{optionen(s)} {merker(s)}"), **KS, soc="20.0",
        ereignisse=[(200, SCO, "auto", U), (560, SOC, "unavailable", None), (680, SOC, "20.0", None)])
    # ---- 1.x 1.79.5 (B-248): Eine Pause „von Hand“ des Einspeisens endet mit dem Zeitfenster oder der Stufe, nicht mit der Vorhersage ----
    VS = dict(f_stufe="Aktiv", f_werte=fw(), prog="30.0", eingaben={"forecast_entity": PROG, "forecast_min": 25})
    HAND_AUTO = (200, SCO, "auto", U)

    def c_pause(s):
        return optionen(s) == ["manual"] and werte(s) == [1500] and merker(s)["p"] == 1, f"{optionen(s)} {werte(s)} {merker(s)}"
    for nr, was, wert in (("35ka", "fällt kurz aus", "unavailable"), ("35kb", "ist kurz unbekannt", "unknown"),
                          ("35kc", "sinkt kurz unter die Grenze", "10.0")):
        add(f"{nr} von Hand pausiert, Vorhersage {was}: bleibt pausiert", 16, c_pause, **VS,
            ereignisse=[HAND_AUTO, (560, PROG, wert, None), (740, PROG, "30.0", None)])
    add("35kd … Stufe dabei aus und wieder an: speist wieder ein", 18, lambda s: (
        optionen(s) == ["manual", "manual"] and werte(s) == [1500, 1500], f"{optionen(s)} {werte(s)}"), **VS,
        ereignisse=[HAND_AUTO, (560, PROG, "unavailable", None), (620, F_STUFE, "Aus", U), (740, PROG, "30.0", None),
                    (860, F_STUFE, "Aktiv", U)])
    add("35ke Lastspitzen von Hand pausiert, zu wenig Sonne zum Einspeisen: Pause endet mit der Stufe wie bisher", 16, lambda s: (
        optionen(s) == ["manual"] and werte(s) == [-500] and [merker(s)[k] for k in "wpk"] == [0, 0, 0], f"{optionen(s)} {merker(s)}"),
        **KS, **{**VS, "prog": "10.0", "f_werte": fw(s=15)}, soc="20.0", ereignisse=[HAND_AUTO, (560, SOC, "60.0", None)])
    add("35l Einspeisen „Nur beobachten“, Ladestand kurz weg: erst danach ins Logbuch", 7, lambda s: (
        len(logs(s)) == 1 and [x[0] for x in s.spur if x[1] == "logbuch"][0] >= 240, f"{s.spur}"), f_stufe="Nur beobachten", f_werte=fw(),
        soc="unavailable", ereignisse=[(230, SOC, "60.0", None)])
    add("35m Leistung geändert, während der Ladestand kurz weg ist: bis dahin die alte", 14, c_bleibt(1500, 800), **FS,
        ereignisse=[WEG, (300, F_WERTE, fw(p=800), U), (600, SOC, "60.0", None)])
    add("35n weniger Stufen eingestellt, während der Ladestand kurz weg ist: Wert bleibt", 10, c_bleibt(-1200, -300), **KS, soc="14.0",
        ereignisse=[WEG, (300, K_WERTE, js(ka=1, k=[[30, 300]]), U), (420, SOC, "14.0", None)])
    add("35o Spitzen kappen ausgeschaltet, während der Ladestand kurz weg ist: gleich zurück", 9, c_auto(300, 360, -500, 20), **KS, soc="20.0",
        ereignisse=[WEG, (290, K_WERTE, js(ka=0), U)])
    add("35p Laden & Halten beginnt, während der Ladestand kurz weg ist: gleich zurück", 9, c_auto(300, 360, 1500, 20), **FS,
        ereignisse=[WEG, (290, HALTEN, "on", U)])
    add("35q Merker nennt noch Stufe 1, aber kein Wert gesetzt, Ladestand kurz weg: nichts beginnt", 5, c_nichts, **KS, soc="unavailable",
        merker=js(w=0, s="", p=0, k=1, f=0, b=0, r=0))
    add("35r Merker mit Pause im Zeitfenster, Einspeisen endet vor dem Ausfall: nichts beginnt", 5, c_nichts, **FS, soc="unavailable",
        merker=js(w=0, s="", p=1, k=0, f=0, b=0, r=0))
    add("35s das Umstellen auf „manuell“ kam noch nicht an, dann Ladestand kurz weg: erst danach weiter", 12, lambda s: (
        werte(s) == [1500] and [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"][0] >= 600, f"{s.spur}"), **FS,
        tot=[(0, 400)], ereignisse=[(170, SOC, "unavailable", None), (590, SOC, "60.0", None)])

    add("35x Einspeisen läuft, Ladestand kurz weg, Stufe auf „Nur beobachten“: zurück, ins Logbuch erst mit Ladestand", 12, lambda s: (
        werte(s) == [1500, 20] and len(logs(s, "nur beobachtet", "observed only")) == 1
        and [x[0] for x in s.spur if x[1] == "logbuch"][-1] >= 600, f"{s.spur}"), **FS, ereignisse=[WEG, (290, F_STUFE, "Nur beobachten", U), (590, SOC, "60.0", None)])
    add("35y Einspeisen endet im kurzen Ausfall: Spitzen kappen übernimmt erst mit Ladestand", 14, lambda s: (
        werte(s) == [1500, 20, -500] and optionen(s) == ["manual", "auto", "manual"], f"{werte(s)} {optionen(s)}"), **KS, f_stufe="Aktiv",
        f_werte=fw(s=15, e="15:36"), soc="20.0", ereignisse=[WEG, (590, SOC, "20.0", None)])
    add("35z Spitzen kappen läuft, das Zeitfenster beginnt im kurzen Ausfall: Einspeisen übernimmt erst mit Ladestand", 14, lambda s: (
        werte(s) == [-500, 1500] and optionen(s) == ["manual"] and [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"][1] >= 600,
        f"{s.spur}"), **KS, f_stufe="Aktiv", f_werte=fw(s=15, a="15:36"), soc="20.0", ereignisse=[WEG, (590, SOC, "20.0", None)])
    add("35za von Hand pausiert, Ladestand über 15 Minuten weg: die Pause ist vorbei", 28, lambda s: (
        optionen(s) == ["manual"] and merker(s)["p"] == 0, f"{optionen(s)} {merker(s)}"), **FS,
        ereignisse=[(200, SCO, "auto", U), (560, SOC, "unavailable", None)])
    add("35zb Schreiben ging verloren, dann Ladestand kurz weg: der angefangene Wert kommt trotzdem an", 10, lambda s: (
        s.st[ZIEL] == "1500.0" and merker(s)["s"] == "ok" and set(werte(s)) == {1500} and len(werte(s)) >= 2, f"{werte(s)} {merker(s)}"), **FS,
        tot_zahl=[(0, 170)], ereignisse=[(120, SOC, "unavailable", None)])

    def c_sichern(*soll):
        def c(s):
            d = [x[2] for x in s.spur if x[1] == "dienst"]
            n = [d[i - 1] for i, x in enumerate(d) if x == B.SICHERN]
            return len(n) == soll[0] and all(x == "input_text.set_value" for x in n), f"{d}"
        return c
    add("35t Beginn und Ende gleich sichern, dazwischen nicht (1.x B-251)", 12, c_sichern(2), **FS, ereignisse=[(300, SOC, "45.0", None)])
    add("35u Stufenwechsel sichert nicht", 9, c_sichern(1), **KS, soc="20.0", ereignisse=[(180, SOC, "14.0", None)])
    add("35v von Hand geändert: sichert", 12, c_sichern(2), **FS, ereignisse=[(200, SCO, "auto", U)])
    add("35zc … auch, wenn sich im Merker inzwischen die Stufe ändert", 12, c_sichern(2), **FS, k_stufe="Nur beobachten", k_werte=js(ka=1),
        ereignisse=[(300, SOC, "45.0", None), (500, SOC, "20.0", None)], tot=[(295, 700)])
    add("35w Zurückstellen misslingt: nur einmal sichern", 12, c_sichern(2), **FS, ereignisse=[(300, SOC, "45.0", None)], tot=[(295, 700)])

    # ---- Von Hand ----
    def c36(s):
        m = merker(s)
        return (optionen(s) == ["manual"] and len(logs(s, *HAND)) == 1 and m["p"] == 1 and m["w"] == 0 and m["s"] == ""), \
            f"Merker {m}, Logbuch {logs(s)}, Optionen {optionen(s)}"
    add("36 Von Hand auf „auto“: nach 3 Minuten pausiert", 12, c36, f_stufe="Aktiv", f_werte=fw(), ereignisse=[(200, SCO, "auto", U)])
    add("37 Von Hand 100 W (harmlos): nach 3 Minuten pausiert", 12, c36, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, ZIEL, "100.0", U)])

    def c38(s):
        return (not logs(s, *HAND) and s.st[ZIEL] == "1000.0" and werte(s) == [1500] and merker(s)["s"] == "ok"), \
            f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("38 Von Hand 1000 W: gehört weiter Netzziel, es passiert nichts", 10, c38, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, ZIEL, "1000.0", U)])

    def c39(s):
        m = merker(s)
        return (not logs(s, *HAND) and m["r"] == 0 and m["s"] == "ok" and optionen(s) == ["manual"]), f"Merker {m}, Logbuch {logs(s)}"
    add("39 Von Hand auto und nach 70 s wieder manual: r wieder 0", 10, c39, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, SCO, "auto", U), (270, SCO, "manual", U)])

    def c40(s):
        return len(logs(s, *HAND)) == 1 and not optionen(s) and merker(s)["p"] == 1, f"Logbuch {logs(s)}, Merker {merker(s)}"
    add("40 Merker r=1 (schon gemeldet), steht auf auto: sofort pausiert", 4, c40, f_stufe="Aktiv", f_werte=fw(),
        merker=js(w=1500, s="ok", p=0, k=0, f=0, b=0, r=1))

    def c41(s):
        return (optionen(s) == ["manual", "manual"] and len(logs(s, *HAND)) == 1 and len(logs(s, *SPEIST)) == 2), \
            f"Optionen {optionen(s)}, Logbuch {logs(s)}"
    add("41 Pause endet, wenn nichts zu tun ist (Stufe Aus), dann wieder Aktiv", 15, c41, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, SCO, "auto", U), (600, F_STUFE, "Aus", U), (720, F_STUFE, "Aktiv", U)])

    # ---- Wechselrichter nimmt nichts oder anderes an ----
    def c42(s):
        m = merker(s)
        return (len(s.verworfen) > 0 and m["s"] == "ok" and werte(s) == [1500] and optionen(s)[-1] == "manual"
                and len(optionen(s)) >= 3), f"verworfen {len(s.verworfen)}, Optionen {optionen(s)}, Merker {m}"
    add("42 Web-Zugang nimmt 400 s nichts an: wartet 90 s, nächste Minute neu, Takte dazwischen verworfen", 10, c42,
        f_stufe="Aktiv", f_werte=fw(), tot=[(0, 400)])

    def c43(s):
        m = merker(s)
        return (len(s.notes) == 1 and m["w"] == 0 and m["r"] == 0 and len(logs(s, *BEENDET)) == 1
                and ("Achtung" in s.notes[0][2] or "Automatic" in s.notes[0][2] or "Automatisch" in s.notes[0][2])), \
            f"Meldungen {s.notes}, Merker {m}, Logbuch {logs(s)}"
    add("43 Zurückstellen klappt nicht: nach 10 Minuten einmal melden, dann weiter versuchen", 30, c43, f_stufe="Aktiv",
        f_werte=fw(), ereignisse=[(200, SOC, "45.0", None)], tot=[(190, 1500)])

    def c44(s):
        return (werte(s) == [1500, 1500] and merker(s)["s"] == "ok" and len(logs(s, *SPEIST)) == 1 and not logs(s, *HAND)), \
            f"Werte {werte(s)}, Merker {merker(s)}"
    # bis 1.44.6 galt hier der alte Parkwert 20 W als gesetzt; ab 1.44.7 (B-082) nicht mehr → noch einmal
    add("44 Wert kommt 70 s verzögert zurück: der alte Parkwert 20 W zählt nicht (ab 1.44.7), noch einmal", 5, c44,
        f_stufe="Aktiv", f_werte=fw(), rueck=70)

    def c45(s):
        return werte(s) == [-500, -500] and merker(s)["s"] == "ok", f"Werte {werte(s)}, Merker {merker(s)}"
    add("45 Wert kommt 70 s verzögert zurück: bei −500 W nächste Minute noch einmal", 6, c45, k_stufe="Aktiv", k_werte=js(ka=1),
        soc="20.0", rueck=70)

    def c46(s):
        return werte(s) == [1500] and s.st[ZIEL] == "1510.0" and merker(s)["s"] == "ok", f"Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("46 Wechselrichter nimmt 1510 statt 1500 (± 15 W): in Ordnung", 5, c46, f_stufe="Aktiv", f_werte=fw(), abweichung=10)

    def c47(s):
        return werte(s) == [1500] and s.st[ZIEL] == "1520.0" and merker(s)["s"] == "ok", f"Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("47 Wechselrichter weicht 20 W ab: Warten läuft ab, Vorzeichen passt → ok", 6, c47, f_stufe="Aktiv", f_werte=fw(),
        abweichung=20)

    # ---- Merker und Einstellungen ----
    add("48 Merker kein JSON („{x“): läuft nie", 4, c3, f_stufe="Aktiv", f_werte=fw(), merker="{x")

    def c49(s):
        return len(s.errors) >= 3 and not optionen(s), f"Fehler {s.errors[:2]}"
    add("49 Einstellungen kein JSON: jeder Lauf bricht ab", 4, c49, f_stufe="Aktiv", f_werte="{x")

    def c50(s):
        return merker(s) == json.loads(M0) and len(dienste(s)) == 1, f"Merker {s.st[MERKER]}"
    add("50 Merker mit Zusatzfeld: ohne neu geschrieben", 4, c50, f_stufe="Aktiv", f_werte=js(a="15:31", e="17:00", m=[1]),
        merker=js(w=0, s="", p=0, k=0, f=0, b=0, r=0, x=1))

    def c51(s):
        return not dienste(s), f"Spur {s.spur[:3]}"
    add("51 Merker in anderer Reihenfolge: nicht neu geschrieben", 4, c51, f_stufe="Nur beobachten",
        f_werte=js(a="15:31", e="17:00", m=[1]), merker=js(r=0, b=0, f=0, k=0, p=0, s="", w=0))

    def c52(s):
        return optionen(s) == ["manual"] and werte(s) == [1500] and merker(s)["s"] == "ok", f"Optionen {optionen(s)}, Werte {werte(s)}"
    add("52 Neustart während des Einspeisens: geht nach dem Merker weiter", 6, c52, f_stufe="Aktiv", f_werte=fw(), neustart=[200])
    add("53 HA 3 Minuten aus während des Wartens auf den Wert", 8, c52, f_stufe="Aktiv", f_werte=fw(), nachlauf=30,
        ha_aus=[(62, 250)])

    def c54(s):
        return len(s.verworfen) >= 1 and merker(s)["s"] == "ok" and werte(s) == [1500], f"verworfen {s.verworfen}, Merker {merker(s)}"
    add("54 Lauf über zwei Takte (Wert erst nach 75 s lesbar): Takt dazwischen fällt still weg", 5, c54, f_stufe="Aktiv",
        f_werte=fw(), nachlauf=75)

    # ---- Bedingungen ----
    add("55 Eigenverbrauchs-Optimierung nicht verfügbar: läuft nicht", 4, c3, f_stufe="Aktiv", f_werte=fw(), sco="unavailable")
    add("56 Stufen-Helfer unbekannt: läuft nicht", 4, c3, f_stufe="Aktiv", f_werte=fw(), k_stufe="unknown")

    def c57(s):
        letzte = max(x[0] for x in s.spur if x[1] == "dienst")
        return (optionen(s) == ["manual", "auto"] and letzte < 400 and merker(s) == json.loads(M0)), \
            f"letzter Dienst {letzte}, Merker {merker(s)}"
    add("57 Stufe Aus während des Einspeisens: zurück, danach Ruhe", 10, c57, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, F_STUFE, "Aus", U)])

    def c58(s):
        return (werte(s) == [20, 1500] and optionen(s) == ["auto", "manual"] and len(logs(s, *BEENDET)) == 1), \
            f"Werte {werte(s)}, Optionen {optionen(s)}, Logbuch {logs(s)}"
    add("58 Merker „weg“ erzwingt das Zurückstellen, auch wenn wieder etwas zu tun ist", 5, c58, f_stufe="Aktiv", f_werte=fw(),
        sco="manual", wert=1500.0, merker=js(w=1500, s="weg", p=0, k=0, f=0, b=0, r=T0S - 100))

    def c59(s):
        return werte(s) == [1500] and merker(s)["s"] == "ok", f"Werte {werte(s)}, Merker {merker(s)}"
    add("59 Nach Ausfall mit Merker „neu“ und manual: nur den Wert setzen", 4, c59, f_stufe="Aktiv", f_werte=fw(),
        sco="manual", wert=20.0, merker=js(w=1500, s="neu", p=0, k=0, f=0, b=0, r=0))

    def c60(s):
        return (optionen(s) == ["auto"] and not werte(s) and merker(s) == json.loads(M0) and len(logs(s, *BEENDET)) == 1
                and not s.notes), f"Werte {werte(s)}, Merker {merker(s)}, Optionen {optionen(s)}"
    add("60 Steht schon auf auto, Merker sagt Wert gesetzt: auto bestätigen, Merker aufräumen", 4, c60, f_stufe="Aus",
        merker=js(w=1500, s="weg", p=0, k=0, f=0, b=0, r=T0S - 100))
    # ---- Grenzen (für die Fehlerprobe) ----
    def c61(s):
        return (werte(s) == [20] and optionen(s) == ["auto"] and merker(s) == json.loads(M0)), f"Werte {werte(s)}, Merker {merker(s)}"
    add("61 Beide Aus, Merker mit gesetztem Wert (r=0): trotzdem zurückstellen", 4, c61, sco="manual", wert=1500.0,
        merker=js(w=1500, s="ok", p=0, k=0, f=0, b=0, r=0))

    def c_m0(s):
        return merker(s) == json.loads(M0) and len(dienste(s)) == 1, f"Merker {merker(s)}, Spur {s.spur[:2]}"
    add("62 Beide Aus, Pause im Merker: wird aufgehoben", 4, c_m0, merker=js(w=0, s="", p=1, k=0, f=0, b=0, r=0))
    add("63 Beide Aus, Stufe im Merker: wird gelöscht", 4, c_m0, merker=js(w=0, s="", p=0, k=2, f=0, b=0, r=0))
    add("64 Beide Aus, r im Merker: wird gelöscht", 4, c_m0, merker=js(w=0, s="", p=0, k=0, f=0, b=0, r=5))

    def c65(s):
        return len(dienste(s)) == 1 and '"s":1' in s.st[MERKER], f"Merker {s.st[MERKER]}"
    add("65 Merker s=\"1\" (Text): wird wie in HA zur Zahl", 4, c65, f_stufe="Nur beobachten",
        f_werte=js(a="15:31", e="17:00", m=[1]), merker='{"w":0,"s":"1","p":0,"k":0,"f":0,"b":0,"r":0}')

    def c66(s):
        m = merker(s)
        return (not logs(s, *HAND) and m["r"] == 0), f"Merker {m}, Logbuch {logs(s)}"
    add("66 Von Hand auto, dann manual: Wert 30 s nicht lesbar zählt nicht als „von Hand“", 10, c66, f_stufe="Aktiv",
        f_werte=fw(), nachlauf=30, ereignisse=[(200, SCO, "auto", U), (290, SCO, "manual", U)])
    add("67 ka=2 zählt nicht (nur 1)", 4, c_nichts, k_stufe="Aktiv", k_werte=js(ka=2), soc="20.0")
    add("68 Ladestand genau 24 %: noch keine Stufe", 4, c_nichts, k_stufe="Aktiv", k_werte=js(ka=1), soc="24.0")
    add("69 Ladestand 26 % (unter 24 + 4): keine neue Stufe", 4, c_nichts, k_stufe="Aktiv", k_werte=js(ka=1), soc="26.0")

    def c70(s):
        return (werte(s) == [1500] and len(logs(s, "bis 45 % oder 23:00", "until 45 % or 23:00")) == 1), f"Logbuch {logs(s)}"
    add("70 Einstellungen nur mit Beginn: Ende 23:00, 45 %, 1500 W aus der Vorgabe", 4, c70, f_stufe="Aktiv",
        f_werte=js(a="15:31", m=[12]))

    def c71(s):
        return (werte(s) == [1500] and len(logs(s, "bis 45 % oder 17:00", "until 45 % or 17:00")) == 1), f"Logbuch {logs(s)}"
    add("71 Einstellungen nur mit Ende 17:00: Beginn 20:00 von gestern → speist", 4, c71, f_stufe="Aktiv",
        f_werte=js(e="17:00", m=[12]))
    add("72 Vorhersage genau am Minimum (25): speist", 4, c_speist, f_stufe="Aktiv", f_werte=fw(), prog="25.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 25})

    def c73(s):
        return merker(s)["p"] == 0 and not werte(s), f"Merker {merker(s)}"
    add("73 Lastspitzen Aktiv ohne Stufe hebt die Pause auf", 4, c73, k_stufe="Aktiv", k_werte=js(ka=1),
        merker=js(w=0, s="", p=1, k=0, f=0, b=0, r=0))

    def c74(s):
        return not logs(s, *HAND) and merker(s)["s"] == "ok" and s.st[ZIEL] == "115.0", f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("74 Einspeisen 100 W, Wechselrichter zeigt 115: nicht „von Hand“", 8, c74, f_stufe="Aktiv", f_werte=fw(p=100),
        abweichung=15)

    def c75(s):
        return len(logs(s, *HAND)) == 1 and optionen(s) == ["manual"], f"Logbuch {logs(s)}, Optionen {optionen(s)}"
    add("75 Von Hand auto, dann Ladestand erreicht: erst „von Hand“, kein Zurückstellen", 9, c75, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, SCO, "auto", U), (250, SOC, "45.0", None)])
    add("76 Steht von Hand auf manual (eigener Wert), Merker leer: fängt nicht an", 4, c_nichts, f_stufe="Aktiv", f_werte=fw(),
        sco="manual", merker=M0)
    def c3_log(s):
        return not s.logbuch, f"Logbuch {logs(s)}"
    add("77 Einspeisen Nur beobachten, Akku-Modus „Laden aus Netz“: kein Logbuch", 4, c3_log,
        f_stufe="Nur beobachten", f_werte=fw(), modus="Laden aus Netz", merker=M0)
    add("78 Lastspitzen Nur beobachten, Laden & Halten an: kein Logbuch", 4, c3_log, k_stufe="Nur beobachten", k_werte=js(ka=1),
        soc="20.0", halten="on", merker=M0)

    def c79(s):
        return (len(s.fehlversuche) >= 2 and not s.errors and merker(s)["s"] == "ok" and werte(s) == [1500]), \
            f"Fehlversuche {len(s.fehlversuche)}, Abbrüche {s.errors[:1]}, Merker {merker(s)}"
    add("79 Web-Zugang meldet Fehler beim Umschalten: weiter wie bei Nichts-Annehmen", 10, c79, f_stufe="Aktiv", f_werte=fw(),
        fehler=[(0, 400)])

    def c80(s):
        m = merker(s)
        return (len(s.fehlversuche) >= 1 and not s.errors and m["p"] == 0 and m["w"] == 1500 and m["s"] == "ok"
                and not logs(s, *HAND) and len(logs(s, *SPEIST)) == 1 and s.st[ZIEL] == "1500.0"), \
            f"Fehlversuche {len(s.fehlversuche)}, Abbrüche {s.errors[:1]}, Merker {m}, Ziel {s.st[ZIEL]}, Logbuch {logs(s)}"
    # bis 1.44.6 galt der alte Parkwert 20 W nach dem Fehler als gesetzt, drei Minuten später „von Hand“ und Pause;
    # ab 1.44.7 (B-082) nicht mehr: neuer Versuch, sobald das Schreiben wieder geht
    add("80 Ziel-Einspeisung meldet Fehler, alter Wert 20 W: nicht gesetzt, neuer Versuch (ab 1.44.7)", 8, c80,
        f_stufe="Aktiv", f_werte=fw(), fehler_zahl=[(0, 200)])

    def c81(s):
        return (len(s.fehlversuche) >= 2 and not s.errors and merker(s)["w"] == 0 and len(logs(s, *BEENDET)) == 1), \
            f"Fehlversuche {len(s.fehlversuche)}, Abbrüche {s.errors[:1]}, Merker {merker(s)}"
    add("81 Zurückstellen meldet Fehler: weiter versuchen, bis es geht", 12, c81, f_stufe="Aktiv", f_werte=fw(),
        ereignisse=[(200, SOC, "45.0", None)], fehler=[(190, 400)])

    def c82(s):
        return werte(s) == [1500] and s.st[ZIEL] == "1515.0" and merker(s)["s"] == "ok", f"Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("82 Wechselrichter nimmt 1515 (genau 15 W daneben): sofort in Ordnung", 4, c82, f_stufe="Aktiv", f_werte=fw(),
        abweichung=15)

    def c83(s):
        return werte(s) == [1500, 1500] and merker(s)["s"] == "ok", f"Werte {werte(s)}, Merker {merker(s)}"
    add("83 Wechselrichter zeigt noch 0 W (verzögert): nächste Minute noch einmal", 6, c83, f_stufe="Aktiv", f_werte=fw(),
        wert=0.0, rueck=70)

    def c84(s):
        return (not werte(s) and optionen(s) == ["auto"] and merker(s) == json.loads(M0)), f"Werte {werte(s)}, Merker {merker(s)}"
    add("84 Zurückstellen, Ziel-Einspeisung gerade nicht lesbar: ohne 20 W", 4, c84, sco="manual", ziel="unavailable",
        merker=js(w=1500, s="weg", p=0, k=0, f=0, b=0, r=T0S - 100))

    def c85(s):
        return werte(s)[-1:] == [20] and optionen(s) == ["manual", "auto"] and len(logs(s, *BEENDET)) == 1, \
            f"Werte {werte(s)}, Optionen {optionen(s)}"
    add("85 Zurückstellen mit verzögertem Wert: wartet 30 s auf die 20 W", 10, c85, k_stufe="Aktiv", k_werte=js(ka=1), soc="20.0",
        rueck=70, ereignisse=[(300, SOC, "40.0", None)])
    add("86 Eingabe Mindest-Vorhersage 15: 20 reicht", 4, c_speist, f_stufe="Aktiv", f_werte=fw(), prog="20.0",
        eingaben={"forecast_entity": PROG, "forecast_min": 15})
    add("87 Merker mit nur 6 Feldern, beide Aus: wird vervollständigt", 4, c_m0, merker=js(w=0, s="", p=0, k=0, f=0, r=0))

    def c88(s):
        return merker(s)["b"] == um("20:00") - 86400 and len(logs(s)) == 1, f"Merker {merker(s)}, Logbuch {logs(s)}"
    add("88 Nur Ende 17:00, Nur beobachten: Beginn gestern 20:00 im Merker", 4, c88, f_stufe="Nur beobachten",
        f_werte=js(e="17:00", m=[12]))

    def c89(s):
        t = [x[0] for x in s.spur if x[1] == "meldung"]
        return len(t) == 1 and t[0] > 200, f"Meldungen bei {t}"
    add("89 Zurückstellen klappt seit 9½ Minuten nicht: erst nach 10 Minuten melden", 6, c89, sco="manual", wert=1500.0,
        merker=js(w=1500, s="weg", p=0, k=0, f=0, b=0, r=T0S - 510), tot=[(0, 3600)])

    def c90(s):
        return merker(s) == json.loads(M0) and not werte(s), f"Merker {merker(s)}"
    add("90 Einspeisen, Ladestand von Anfang an unter dem Ziel: Zeitfenster nicht als fertig gemerkt", 4, c90, f_stufe="Aktiv",
        f_werte=fw(), soc="40.0")

    # ---- ab 1.44.7 (B-082): ein Wert gilt nur als gesetzt, wenn er passt oder sich bewegt hat und nicht harmlos ist ----
    LAEUFT = js(w=1500, s="ok", p=0, k=0, f=0, b=0, r=0)

    def c91(s):
        m = merker(s)
        return (werte(s) == [1500, 1500] and s.st[ZIEL] == "1500.0" and m["s"] == "ok" and m["w"] == 1500 and m["p"] == 0
                and len(logs(s, *SPEIST)) == 1 and not logs(s, *HAND)), f"Werte {werte(s)}, Merker {m}, Logbuch {logs(s)}"
    add("91 Einspeisen vom Parkwert 20 W, erster Schreibbefehl geht verloren: noch einmal, 1500 W", 8, c91, f_stufe="Aktiv",
        f_werte=fw(), tot_zahl=[(0, 70)])

    def c92(s):
        m = merker(s)
        return (werte(s) == [1500] and s.st[ZIEL] == "1000.0" and m["s"] == "ok" and len(logs(s, *SPEIST)) == 1
                and not logs(s, *HAND)), f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {m}, Logbuch {logs(s)}"
    add("92 Wechselrichter nimmt höchstens 1000 W (vom Parkwert): in Ordnung, genau ein Schreibbefehl", 8, c92,
        f_stufe="Aktiv", f_werte=fw(), max_wert=1000)

    def c93(s):
        m = merker(s)
        return (werte(s) == [1000, 1000] and s.st[ZIEL] == "1000.0" and m["s"] == "ok" and m["w"] == 1000
                and not logs(s, *HAND)), f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {m}, Logbuch {logs(s)}"
    add("93 Einspeisen läuft mit 1500 W, Leistung → 1000 W, erster Schreibbefehl geht verloren: noch einmal", 8, c93,
        f_stufe="Aktiv", f_werte=fw(p=1000), sco="manual", wert=1500.0, merker=LAEUFT, tot_zahl=[(0, 70)])

    def c94(s):
        m = merker(s)
        return (len(logs(s, *HAND)) == 1 and m["p"] == 1 and s.st[ZIEL] == "0.0" and not werte(s)), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {m}, Logbuch {logs(s)}"
    add("94 Einspeisen läuft, von Hand 0 W: nach drei Minuten „setzt aus“, 0 W bleibt", 8, c94, f_stufe="Aktiv", f_werte=fw(),
        sco="manual", wert=1500.0, merker=LAEUFT, ereignisse=[(30, ZIEL, "0.0", U)])

    def c95(s):
        m = merker(s)
        return (optionen(s)[-1:] == ["auto"] and m["w"] == 0 and len(logs(s, *BEENDET)) == 1 and not logs(s, *SPEIST)
                and not s.notes), f"Optionen {optionen(s)}, Merker {m}, Logbuch {logs(s)}, Meldungen {s.notes}"
    add("95 Alle Schreibbefehle gehen verloren, dann Stufe Aus: zurück auf 20 W und auto, keine Warnung", 10, c95,
        f_stufe="Aktiv", f_werte=fw(), tot_zahl=[(0, 3600)], ereignisse=[(200, F_STUFE, "Aus", U)])

    def c96(s):
        m = merker(s)
        return (werte(s) == [-1200, -1200] and s.st[ZIEL] == "-1200.0" and m["s"] == "ok" and m["w"] == -1200), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {m}, Logbuch {logs(s)}"
    add("96 Spitzen kappen läuft mit −500 W, Ladestand 14 %, erster Schreibbefehl geht verloren: noch einmal −1200 W", 8,
        c96, k_stufe="Aktiv", k_werte=js(ka=1), soc="14.0", sco="manual", wert=-500.0,
        merker=js(w=-500, s="ok", p=0, k=1, f=0, b=0, r=0), tot_zahl=[(0, 70)])

    # Grenzen der neuen Regel (für die Fehlerprobe)
    def c97(s):
        return (len(werte(s)) >= 2 and s.st[ZIEL] == "200.0" and merker(s)["s"] != "ok" and not logs(s, *SPEIST)), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}, Logbuch {logs(s)}"
    add("97 Wechselrichter nimmt höchstens 200 W: harmlos, gilt nicht als gesetzt, versucht weiter", 8, c97, f_stufe="Aktiv",
        f_werte=fw(), max_wert=200)

    def c98(s):
        return (werte(s) == [1500] and s.st[ZIEL] == "210.0" and merker(s)["s"] == "ok"), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("98 Wechselrichter nimmt höchstens 210 W: nicht harmlos, bewegt → in Ordnung", 8, c98, f_stufe="Aktiv", f_werte=fw(),
        max_wert=210)

    def c99(s):
        return (len(werte(s)) >= 2 and s.st[ZIEL] == "1015.0" and merker(s)["s"] != "ok"), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("99 Steht auf 1000 W, Wechselrichter nimmt höchstens 1015: nur 15 W bewegt → nicht gesetzt, versucht weiter", 8, c99,
        f_stufe="Aktiv", f_werte=fw(), sco="manual", wert=1000.0, merker=js(w=1000, s="ok", p=0, k=0, f=0, b=0, r=0),
        max_wert=1015)

    def c100(s):
        return (werte(s) == [1500] and s.st[ZIEL] == "1016.0" and merker(s)["s"] == "ok"), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("100 Steht auf 1000 W, Wechselrichter nimmt höchstens 1016: 16 W bewegt → in Ordnung", 8, c100, f_stufe="Aktiv",
        f_werte=fw(), sco="manual", wert=1000.0, merker=js(w=1000, s="ok", p=0, k=0, f=0, b=0, r=0), max_wert=1016)

    def c101(s):
        return (werte(s) == [-500] and s.st[ZIEL] == "-200.0" and merker(s)["s"] == "ok" and not logs(s, *HAND)), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}, Logbuch {logs(s)}"
    add("101 Spitzen kappen, Wechselrichter nimmt höchstens 200 W: −200 W ist nicht harmlos → in Ordnung", 8, c101,
        k_stufe="Aktiv", k_werte=js(ka=1), soc="20.0", max_wert=200)

    def c102(s):
        return (len(werte(s)) >= 2 and s.st[ZIEL] == "0.0" and merker(s)["s"] != "ok"), \
            f"Werte {werte(s)}, Ziel {s.st[ZIEL]}, Merker {merker(s)}"
    add("102 Einspeisen 10 W, Wechselrichter zeigt 0 W: nah am Soll, aber 0 → nicht gesetzt, versucht weiter", 6, c102,
        f_stufe="Aktiv", f_werte=fw(p=10), abweichung=-10)

    # ---- Fremder Zielwert (1.x B-265, 1.79.5): Im Eigenverbrauch steht schon ein eigener, den dieser Ablauf nicht gesetzt hat ----
    WARTET = ("wartet: Im Eigenverbrauch steht", "is waiting: self-consumption")

    def nach(s):
        return [round((x[0] - B.T0).total_seconds() / 60) for x in s.notes]

    def wartet(*minuten, r=1, teile=()):
        """Gemeldet in diesen Minuten nach 15:30, mit demselben Text im Logbuch; an den Wechselrichter geht nichts."""
        def c(s):
            m, texte = merker(s), [" ".join(x[2].split()) for x in s.notes]
            return (nach(s) == list(minuten) and all(any(w in t for w in WARTET) for t in texte)
                    and [" ".join(x.split()) for x in logs(s, *WARTET)] == texte and not optionen(s) and not werte(s)
                    and [m["w"], m["r"]] == [0, r] and all(any(w in texte[0] for w in t) for t in teile)), \
                f"Meldungen {s.notes}, Logbuch {logs(s)}, Merker {m}"
        return c

    KAPPT = dict(k_stufe="Aktiv", k_werte=js(ka=1), soc="20.0", sco="manual")
    EIN = dict(f_stufe="Aktiv", f_werte=fw(), sco="manual")
    SPITZE, FEED = ("Das Spitzenkappen", "Capping peaks"), ("Das Einspeisen", "Feed-in")
    add("103 Kappen, fremder Zielwert -300 W: nach 10 min einmal gemeldet", 60, wartet(11, teile=(SPITZE, ("(-300 W)",))), wert=-300.0, **KAPPT)
    add("104 Einspeisen, fremder Zielwert 20 W: einmal gemeldet", 40, wartet(11, teile=(FEED, ("(20 W)",))), **EIN)
    add("105 Fremder Zielwert nicht lesbar: gemeldet ohne Wert", 14, wartet(11, teile=(("Zielwert, den", "target that"),)), ziel="unavailable", **EIN)

    def c106(s):
        return (len(s.notes) == 1 and optionen(s) == ["manual"] and werte(s) == [-500] and [merker(s)[k] for k in "wsr"] == [-500, "ok", 0]), \
            f"Meldungen {s.notes}, Merker {merker(s)}, Werte {werte(s)}"
    add("106 Fremder Zielwert gemeldet, danach auf automatisch: kappt", 24, c106, ereignisse=[(1230, SCO, "auto", U)], **KAPPT)

    def c107(s):
        return nach(s) == [11, 51] and not optionen(s), f"Meldungen {s.notes}, Optionen {optionen(s)}"
    add("107 Zweimal, dazwischen automatisch und Stufe aus: zweimal gemeldet", 54, c107, **KAPPT, ereignisse=[
        (1230, SCO, "auto", U), (1230, K_STUFE, "Aus", U), (2430, SCO, "manual", U), (2430, K_STUFE, "Aktiv", U)])

    def c108(s):
        return not s.notes and werte(s) == [-500] and merker(s)["r"] == 0, f"Meldungen {s.notes}, Werte {werte(s)}"
    add("108 Nach 8 min auf automatisch: nichts gemeldet", 14, c108, ereignisse=[(510, SCO, "auto", U)], **KAPPT)
    add("109 Fremder Zielwert, Akku voll genug: nichts gemeldet", 25, wartet(r=0), **{**KAPPT, "soc": "70.0"})
    add("110 Fremder Zielwert, nur beobachten: nichts gemeldet", 25, wartet(r=0), **{**KAPPT, "k_stufe": "Nur beobachten"})
    add("111 Fremder Zielwert, Laden & Halten läuft: nichts gemeldet", 25, wartet(r=0), halten="on", **KAPPT)
    add("112 Fremder Zielwert, Ladestand fällt kurz aus: Die Zeit läuft weiter", 25, wartet(11), **KAPPT,
        ereignisse=[(280, SOC, "unavailable", None), (380, SOC, "20.0", None)])
    add("113 Ladestand fehlt am Anfang kurz: Die Zeit beginnt erst danach", 25, wartet(13), **{**KAPPT, "soc": "unavailable"},
        ereignisse=[(130, SOC, "20.0", None)])
    add("114 Gemeldet, dann Stufe „Aus“: Der Merker wird leer", 25, wartet(11, r=0), ereignisse=[(930, K_STUFE, "Aus", U)], **KAPPT)
    add("115 Gemeldet, Akku kurz voll genug: nicht noch einmal", 60, wartet(11), **KAPPT,
        ereignisse=[(1200, SOC, "60.0", None), (2400, SOC, "20.0", None)])
    add("116 Akku nach 5 min voll genug, später wieder leer: Die Zeit zählt neu", 60, wartet(31), **KAPPT,
        ereignisse=[(330, SOC, "60.0", None), (1230, SOC, "20.0", None)])
    add("117 Merker eines eigenen Einspeisens verloren, 1500 W bleiben stehen: gemeldet", 14, wartet(11, teile=(FEED, ("(1500 W)",))), wert=1500.0, **EIN)

    def c118(s):
        return not s.notes and merker(s)["p"] == 1 and merker(s)["r"] == 0, f"Meldungen {s.notes}, Merker {merker(s)}"
    add("118 Pause „von Hand“, auf eigenem Zielwert: keine Meldung", 25, c118, merker=js(w=0, s="", p=1, k=0, f=0, b=0, r=0), **EIN)
    add("119 Beides Aktiv, Kappen wäre dran, Einspeisen nicht: nennt das Spitzenkappen", 14, wartet(11, teile=(SPITZE,)),
        **{**KAPPT, "f_stufe": "Aktiv", "f_werte": fw()})
    add("120 Ladestand fehlt gerade, wenn die 10 min um sind: gemeldet, sobald er wieder da ist", 25, wartet(13), **KAPPT,
        ereignisse=[(630, SOC, "unavailable", None), (750, SOC, "20.0", None)])

    def c121(s):
        return (len(s.notes) == 1 and not logs(s, *WARTET) and any(x in s.notes[0][2] for x in ("lässt sich nicht auf", "cannot be set to"))), \
            f"Meldungen {s.notes}, Merker {merker(s)}"
    add("121 Der eigene Zielwert lässt sich 10 min nicht zurückstellen, die Stufe ist wieder an: nur diese Meldung", 16, c121,
        f_stufe="Aktiv", f_werte=fw(), sco="manual", wert=1500.0, merker=js(w=1500, s="ok", p=0, k=0, f=0, b=0, r=0), tot=[(100, 9999)],
        ereignisse=[(150, F_STUFE, "Aus", U), (330, F_STUFE, "Aktiv", U)])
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
