"""S-1 für „Reserve nachführen“ (Baustein 4): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/reserve_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/reserve_s1.py pruefen [-v]

Die Welt: Start Mittwoch 9. Dezember 15:30 (UTC), Stufe „Aktiv“, Startwert 40 %, Untergrenze 5 %, Ladestand 45 %,
Notstromreserve 40 % (``min`` 0, ``max`` 100), Merker leer, Akku-Modus „Automatik“, keine Pause, kein Notstrom. Der Takt
läuft alle 5 Minuten (erstmals nach 300 s). Ladestand, Schalter und Helfer setzen die Szenarien. Der Wechselrichter
übernimmt die Reserve nach ``verzug`` Sekunden (1); in ``verloren`` scheitert das Schreiben mit Fehler, in ``haengt``
geht es still verloren; Werte außerhalb von ``min``/``max`` lehnt er mit Fehler ab.
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

RN = B.kern_laden("reserve_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "reserve.json"

SOC, RES = "sensor.byd_soc", "number.notstromreserve"
STUFE, START, UNTER = "input_select.akku_reserve_nachfuhren", "input_number.akku_reserve_start", "input_number.akku_reserve_untergrenze"
MERKER, WERTE = "input_text.akku_reserve_merker", "input_text.akku_reserve_werte"
MODUS, HALTEN, VORHER = "input_select.akku_modus", "input_boolean.akku_laden_halten", "input_number.akku_halten_reserve_vorher"
BREMSE, KALIB = "input_text.akku_entlade_bremse_merker", "input_boolean.akku_kalibrierhilfe_eingriff"
BACKUP, NETZ = "binary_sensor.notstrom", "sensor.netzstatus"
T0S = int(B.T0.timestamp())
IMMER = [(0, 99999)]


def js(**x):
    return json.dumps(x, separators=(",", ":"))


def mk(m="a", v=40, g=40, s=0, q=0, i=0, lt=0, ht=0, f=0, n=0, **w):
    """Merker wie der Blueprint ihn schreibt (``w`` erst ab 1.62.0; ohne = Merker von vorher)."""
    return js(m=m, v=v, g=g, s=s, q=q, i=i, lt=lt, ht=ht, f=f, n=n, **w)


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        werte = {SOC: k.get("soc", "45.0"), RES: k.get("res", "40.0"), STUFE: k.get("stufe", "Aktiv"),
                 START: k.get("start", "40.0"), UNTER: k.get("unter", "5.0"), MERKER: k.get("merker", ""),
                 WERTE: k.get("werte", ""), MODUS: k.get("modus", "Automatik"), HALTEN: k.get("halten", "off"),
                 VORHER: k.get("vorher", "0.0"), BREMSE: k.get("bremse", ""), KALIB: k.get("kalib", "off"),
                 BACKUP: k.get("backup", "off"), NETZ: k.get("netz", "on_grid")}
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        ra = k.get("r_attrs", {"min": 0.0, "max": 100.0, "step": 1.0})
        if ra is not None:
            self.attrs[RES] = dict(ra)
        self.verloren = [(B.zeit(a), B.zeit(b)) for a, b in k.get("verloren", ())]
        self.haengt = [(B.zeit(a), B.zeit(b)) for a, b in k.get("haengt", ())]
        self.verzug = int(k.get("verzug", 1))

    def eingaben_vorgabe(self):
        return {"soc_entity": SOC, "reserve_entity": RES, "stage_entity": STUFE, "start_entity": START,
                "floor_entity": UNTER, "memo_entity": MERKER, "values_entity": WERTE, "mode_entity": MODUS,
                "hold_entity": HALTEN, "hold_before_entity": VORHER, "dis_memo_entity": BREMSE,
                "cal_active_entity": KALIB, "backup_entities": [BACKUP], "grid_status_entities": [NETZ]}

    def physik(self):
        for p in [p for p in self.pending if p[0] <= self.now]:
            self.pending.remove(p)
            self.set(p[1], p[2], None, parent="rn")

    def _dienst(self, a, ent, data):
        if a == "number.set_value":
            assert ent == RES, f"{a} auf {ent!r}"
            if self.st[ent] in ("unavailable", "unknown"):
                return  # HA überspringt nicht verfügbare Entitäten still
            if any(x <= self.now < y for x, y in self.verloren):
                raise TimeoutError("Modbus: keine Antwort")
            if any(x <= self.now < y for x, y in self.haengt):
                return
            v = float(data["value"])
            g = self.attrs.get(RES, {})
            if ("min" in g and v < float(g["min"])) or ("max" in g and v > float(g["max"])):
                raise ValueError(f"Wert {v} außerhalb von {g.get('min')}–{g.get('max')}")
            self.pending.append((self.now + timedelta(seconds=self.verzug), ent, str(v)))
        elif a == "input_text.set_value":
            assert ent == MERKER and isinstance(data["value"], str), (ent, data)
            assert len(data["value"]) <= 120, data  # Helfer von 1.x: max 120
            self.set(ent, data["value"], None, parent="rn")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = RN.ReserveRollen(soc=SOC, reserve=RES, stufe=STUFE, start=START, untergrenze=UNTER, merker=MERKER, modus=MODUS,
                         halten=HALTEN, halten_vorher=VORHER, bremse_merker=BREMSE, kalib=KALIB, werte=WERTE,
                         backup=tuple(e.get("backup_entities", [BACKUP])), netzstatus=tuple(e.get("grid_status_entities", [NETZ])))
    return RN.Reserve(r, RN.ReserveEinstellungen(abstand=e.get("margin", 1), bestaetigung=e.get("confirm_minutes", 10),
                                                 reserve_max=e.get("reserve_max", 95), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else t


def reserven(s):
    return [x[4]["value"] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]


def achtung(s):
    return len(logs(s, "Achtung: Der Akku entlädt trotz Reserve weiter", "Warning: the battery keeps discharging despite the reserve"))


def pushs(s):
    return [x for x in s.spur if x[1] == "meldung"]


def zeiten(s):
    return [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value"]


def merker_schreiben(s):
    return [x for x in s.spur if x[1] == "dienst" and x[2] == "input_text.set_value"]


def info(s):
    return f"Reserven {reserven(s)} bei {zeiten(s)}, Merker {s.st[MERKER]}, Logbuch {[m for _, m in s.logbuch]}"


def szenarien():  # noqa: C901 – eine lange Liste
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    M0 = '{"m":0}'  # Feineinstellung: keine Bestätigungszeit

    # ---------- Einschalten ----------
    def c(s):
        m = merker(s)
        return (not reserven(s) and m == {"m": "a", "v": 40, "g": 40, "s": 0, "q": 0, "i": 0, "lt": 0, "ht": 0, "f": 0, "n": 0, "w": 0}
                and logs(s) in (["eingeschaltet · Reserve 40 %, Startwert 40 %, Untergrenze 5 % · Ladestand 45 %"],
                                ["switched on · reserve 40 %, start value 40 %, lower limit 5 % · state of charge 45 %"])), info(s)
    add("1 Einschalten über dem Startwert (merken, nichts schreiben)", 12, c)

    def c(s):
        return (reserven(s) == [39] and zeiten(s) == [1200] and merker(s)["g"] == 39 and merker(s)["s"] == T0S + 300
                and len(logs(s, "senkt Reserve 40 → 39 % · Ladestand 38,5 %", "lowers reserve 40 → 39 % · state of charge 38.5 %")) == 1), info(s)
    add("2 Senken nach 10 Minuten Bestätigung (Wechselrichter braucht 3 s)", 25, c, soc="38.5", verzug=3)

    def c(s):
        return (reserven(s) == [9, 8, 7] and len(logs(s, "Untergrenze erreicht", "lower limit reached")) == 1
                and merker(s)["g"] == 7), info(s)
    add("3 Sinkt weiter bis zur Untergrenze (ohne Bestätigung)", 32, c, soc="8.6", res="10.0", unter="7.0", werte=M0,
        ereignisse=[(1000, SOC, "7.4", None), (1300, SOC, "6.2", None)])

    def c(s):
        return (reserven(s) == [40] and merker(s)["s"] == 0 and merker(s)["q"] == 0
                and bool(logs(s, "Reserve wieder auf den Startwert 40 % · Ladestand 41 %", "Reserve back to the start value 40 % · state of charge 41 %"))), info(s)
    add("4 PV hebt über den Startwert: Reserve wieder auf den Startwert", 7, c, soc="41.0", res="35.0", werte=M0,
        merker=mk(g=35, s=T0S - 86400, q=38.5))

    def c(s):
        return reserven(s) == [40] and bool(logs(s, "Reserve auf den Startwert 40 %", "Reserve to the start value 40 %")), info(s)
    add("5 Startwert ohne vorheriges Senken", 7, c, soc="50.0", res="30.0", werte=M0, merker=mk(v=30, g=30))

    def c(s):
        return (reserven(s) == [42] and zeiten(s) == [900] and merker_schreiben(s)[0][0] == 30
                and merker(s)["ht"] == 0 and bool(logs(s, "Reserve auf den Startwert 42 %", "Reserve to the start value 42 %"))), info(s)
    add("6 Startwert verstellt: läuft sofort, schreibt nach der Bestätigung", 16, c, merker=mk(),
        ereignisse=[(30, START, "42.0", B.U)])

    def c(s):
        return (reserven(s) == [30] and zeiten(s) == [1200] and merker(s)["s"] == T0S + 300 and merker(s)["q"] == 30.4
                and bool(logs(s, "hält ab jetzt: Reserve 10 → 30 % · Ladestand 30,4 %", "holding from now on: reserve 10 → 30 % · state of charge 30.4 %"))), info(s)
    add("7 Einschalten unter dem Startwert: hält ab jetzt", 22, c, soc="30.4", res="10.0")

    def c(s):
        return (not reserven(s) and merker(s)["g"] == 35 and merker(s)["m"] == "b"
                and len(logs(s, "würde (nur beobachtet)", "would (observed only)")) == 2
                and bool(logs(s, "beobachtet ab jetzt · Reserve 40 %", "observing from now on · reserve 40 %"))), info(s)
    add("8 Nur beobachten: rechnet mit, schreibt nichts, Logbuch nur erster Schritt und jeder 5. Punkt", 32, c,
        stufe="Nur beobachten", soc="40.5", werte=M0,
        ereignisse=[(400, SOC, "38.6", None), (700, SOC, "37.6", None), (1000, SOC, "36.6", None), (1300, SOC, "35.6", None),
                    (1600, SOC, "34.6", None)])

    def c(s):
        return (not reserven(s) and merker(s)["g"] == 5
                and bool(logs(s, "würde (nur beobachtet): senkt Reserve 6 → 5 % · Ladestand 4,6 % · Untergrenze erreicht",
                              "would (observed only): lowers reserve 6 → 5 % · state of charge 4.6 % · lower limit reached"))), info(s)
    add("9 Nur beobachten: Untergrenze kommt ins Logbuch", 7, c, stufe="Nur beobachten", soc="4.6", res="40.0", werte=M0,
        merker=mk(m="b", g=6, s=T0S - 3600, q=30.2))

    def c(s):
        return s.st[MERKER] == "" and len(logs(s)) == 1 and bool(logs(s, "Beobachten beendet", "Observing ended")), info(s)
    add("10 Beobachten beendet (Stufe „Aus“)", 2, c, stufe="Nur beobachten", merker=mk(m="b", g=38),
        ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (not reserven(s) and merker(s)["m"] == "a" and len(logs(s)) == 2
                and bool(logs(s, "Beobachten beendet", "Observing ended")) and bool(logs(s, "eingeschaltet", "switched on"))), info(s)
    add("11 Beobachten → Aktiv: erst beendet, beim nächsten Takt eingeschaltet", 6, c, stufe="Nur beobachten",
        merker=mk(m="b", g=38), ereignisse=[(30, STUFE, "Aktiv", B.U)])

    # ---------- Ausschalten ----------
    def c(s):
        return (reserven(s) == [38] and s.st[MERKER] == "" and s.st[RES] == "38.0"
                and bool(logs(s, "ausgeschaltet · Reserve wieder 38 % (vorher 40 %, höchstens der Ladestand) · Ladestand 38,5 %",
                              "switched off · reserve back to 38 % (before 40 %, at most the state of charge) · state of charge 38.5 %"))), info(s)
    add("12 Aus: Reserve zurück, höchstens der Ladestand", 2, c, soc="38.5", res="36.0", merker=mk(g=36, s=T0S - 7200, q=39.2),
        ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (not reserven(s) and s.st[MERKER] == ""
                and logs(s) in (["ausgeschaltet · Reserve wieder 40 % · Ladestand 45 %"], ["switched off · reserve back to 40 % · state of charge 45 %"])), info(s)
    add("13 Aus: Reserve steht schon auf dem alten Wert (nichts schreiben)", 2, c, merker=mk(), ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (not reserven(s) and s.st[MERKER] == ""
                and bool(logs(s, "Reserve bleibt 30 % (inzwischen von außen geändert)", "reserve stays at 30 % (changed from outside"))), info(s)
    add("14 Aus: inzwischen von außen geändert – so lassen", 2, c, res="30.0", merker=mk(g=36), ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return reserven(s) == [40] and zeiten(s) == [600] and s.st[MERKER] == "", info(s)
    add("15 Aus während Laden & Halten: erst nach der Pause", 12, c, res="36.0", merker=mk(g=36), halten="on",
        ereignisse=[(30, STUFE, "Aus", B.U), (400, HALTEN, "off", B.U)])

    def c(s):
        return not reserven(s) and not s.spur and merker(s)["m"] == "a", info(s)
    add("16 Aus ohne Ladestand: nichts, Merker bleibt", 11, c, soc="unavailable", res="36.0", merker=mk(g=36),
        ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (len(logs(s, "ließ sich nicht auf 40 % stellen (steht auf 36.0)", "could not be set to 40 % (it is 36.0)")) == 2
                and len(logs(s, "seit 1 h, neuer Versuch in einer Stunde", "for 1 h, retrying in an hour")) == 1
                and zeiten(s) == [30, 300, 600, 900, 1200, 1500, 1800, 3900] and merker(s)["f"] == -(T0S + 30)), info(s)
    add("17 Aus scheitert (Modbus): 30 Minuten alle 5 Minuten, dann einmal je Stunde (ab 1.62.6)", 66, c, res="36.0",
        merker=mk(g=36), verloren=IMMER, ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (len(logs(s, "Reserve ließ sich nicht auf 39 % stellen (steht auf 40.0)", "Reserve could not be set to 39 % (it is 40.0)")) == 2
                and zeiten(s) == [300, 600, 900, 1200, 1500, 1800, 3900] and merker(s)["g"] == 40
                and merker(s)["lt"] == T0S + 300 and merker(s)["f"] == -(T0S + 300)), info(s)
    add("18 Senken geht still verloren: Merker hält die Bestätigung, 30 Minuten alle 5 Minuten, dann einmal je Stunde", 72, c,
        soc="38.5", werte=M0, merker=mk(s=T0S - 600, q=38.5), haengt=IMMER)

    def c(s):
        return (not reserven(s) and merker(s)["g"] == 30
                and len(logs(s, "Reserve von außen auf 30 % gestellt (war 39 %) – übernommen", "Reserve set to 30 % from outside (was 39 %) – adopted")) == 1), info(s)
    add("19 Reserve von außen geändert: übernommen", 12, c, soc="38.5", res="39.0", merker=mk(g=39, s=T0S - 600, q=38.5),
        ereignisse=[(100, RES, "30.0", B.U)])

    def c(s):
        return (reserven(s) == [40] and merker(s)["s"] == 0
                and bool(logs(s, "Reserve auf den Startwert 40 % · Ladestand 45 %", "Reserve to the start value 40 % · state of charge 45 %"))), info(s)
    add("20 Startwert und Senken zugleich: Startwert gewinnt", 7, c, res="50.0", werte=M0, merker=mk(v=50, g=50))

    def c(s):
        return (reserven(s) == [35, 31, 26, 23, 24] and len(logs(s, "· Notstrom", "· backup power")) == 4
                and bool(logs(s, "hält ab jetzt: Reserve 23 → 24 % · Ladestand 24,6 %", "holding from now on: reserve 23 → 24 % · state of charge 24.6 %"))
                and merker(s)["n"] == 0), info(s)
    add("21 Notstrom: folgt ohne Bestätigung (bis 5 Punkte), danach hält es auf dem Ladestand", 37, c,
        merker=mk(s=T0S - 600, q=38.5),
        ereignisse=[(100, BACKUP, "on", None), (100, SOC, "30.2", None), (700, SOC, "22.4", None),
                    (1300, BACKUP, "off", None), (1300, SOC, "24.6", None)])

    def c(s):
        return reserven(s) == [35] and bool(logs(s, "· Notstrom", "· backup power")), info(s)
    add("22 Notstrom über den Netzstatus (off_grid)", 7, c, merker=mk(), ereignisse=[(100, NETZ, "off_grid", None), (100, SOC, "33.0", None)])

    # ---------- Pausen ----------
    for nr, name, kw in (("23", "Laden & Halten an", {"halten": "on"}), ("24", "Halten hat die Reserve noch nicht zurückgestellt (5)", {"vorher": "5.0"}),
                         ("25", "Entlade-Bremse hat angehoben", {"bremse": '{"v":5,"g":12}'}), ("26", "Kalibrierhilfe greift ein", {"kalib": "on"}),
                         ("27", "Akku-Modus „Laden aus Netz“", {"modus": "Laden aus Netz"}), ("28", "Akku-Modus „Entladen“", {"modus": "Entladen"})):
        def c(s):
            return not s.spur, info(s)
        add(f"{nr} Pause: {name}", 7, c, soc="38.0", werte=M0, merker=mk(s=T0S - 600, q=38.0), **kw)

    def c(s):
        return reserven(s) == [39], info(s)
    add("29 Keine Pause: Halten-Reserve 4,9", 7, c, soc="38.0", werte=M0, merker=mk(s=T0S - 600, q=38.0), vorher="4.9")

    def c(s):
        return (not reserven(s) and zeiten(s) == [] and merker(s)["m"] == "a" and merker_schreiben(s)[0][0] == 600
                and bool(logs(s, "eingeschaltet", "switched on"))), info(s)
    add("30 Einschalten während der Pause wartet", 12, c, halten="on", ereignisse=[(400, HALTEN, "off", B.U)])

    # ---------- Werte, die nicht passen ----------
    def c(s):
        return not s.spur, info(s)
    add("31 Ladestand über 100: nichts (auch nicht einschalten)", 7, c, soc="101.0")
    add("32 Reserve nicht verfügbar beim Einschalten: nichts", 7, c, res="unavailable")

    def c(s):
        return (reserven(s) == [94] and bool(logs(s, "Startwert 94 %, Untergrenze 6 %", "start value 94 %, lower limit 6 %"))), info(s)
    add("33 Grenzen der Entität (min 5,5 / max 94,9) begrenzen Startwert und Untergrenze", 12, c, soc="96.0", start="99.0",
        werte=M0, r_attrs={"min": 5.5, "max": 94.9})

    def c(s):
        return bool(logs(s, "Startwert 40 %, Untergrenze 3 %", "start value 40 %, lower limit 3 %")), info(s)
    add("34 Ohne min/max-Attribute, Untergrenze 2,3 aufgerundet", 7, c, unter="2.3", r_attrs=None)

    def c(s):
        return reserven(s) == [90], info(s)
    add("35 Obergrenze der Eingabe (reserve_max 90)", 12, c, soc="97.0", start="95.0", werte=M0, eingaben={"reserve_max": 90})

    def c(s):
        return reserven(s) == [39] and zeiten(s) == [600], info(s)
    add("36 Feinwerte: Abstand 1,5 (erst ab 38,4)", 12, c, soc="38.6", werte='{"a": 1.5, "m": 0}', merker=mk(),
        ereignisse=[(400, SOC, "38.4", None)])
    add("37 Feinwerte als Text: Abstand 3 → 1,5, Bestätigung 2 Minuten", 12, c, soc="38.4", werte='{"a": "3", "m": "2"}', merker=mk())

    def c(s):
        return reserven(s) == [39] and zeiten(s) == [300], info(s)
    add("38 Feinwerte: Abstand true zählt nicht, Minuten −5 → 0", 7, c, soc="38.8", werte='{"a": true, "m": -5}', merker=mk())

    def c(s):
        return reserven(s) == [39] and zeiten(s) == [900], info(s)
    add("39 Feinwerte kein JSON: Vorgaben", 16, c, soc="38.8", werte='{"a": 1.5, "m": 0', merker=mk())

    def c(s):
        return not reserven(s), info(s)
    add("40 Eingaben margin 1,5 und confirm_minutes 0", 7, c, soc="38.6", merker=mk(), eingaben={"margin": 1.5, "confirm_minutes": 0})

    def c(s):
        return len([x for x in s.spur if x[1] == "abbruch"]) == 2 and not merker_schreiben(s), info(s)
    add("41 Merker kein JSON: jeder Lauf bricht ab", 11, c, merker="{kaputt")

    def c(s):
        return merker(s)["m"] == "a" and bool(logs(s, "eingeschaltet", "switched on")), info(s)
    add("42 Merker ohne „{“ gilt als leer: einschalten", 7, c, merker="alt")

    # ---------- Warteschlange, Schnappschuss, Neustart ----------
    def c(s):
        return len([x for x in s.spur if x[1] == "verworfen"]) == 1 and len(reserven(s)) == 3, info(s)
    add("43 Warteschlange (max 3): der vierte Auslöser während des Wartens wird verworfen", 7, c, soc="38.5", werte=M0,
        merker=mk(s=T0S - 600, q=38.5), haengt=IMMER,
        ereignisse=[(310, START, "41.0", B.U), (320, START, "42.0", B.U), (330, START, "43.0", B.U)])

    def c(s):
        return reserven(s) == [39, 39] and zeiten(s) == [300, 360] and s.st[RES] == "39.0", info(s)
    add("44 Wartender Lauf rechnet mit dem Abstand beim Auslösen (nicht dem neuen)", 11, c, soc="38.8", werte=M0,
        merker=mk(s=T0S - 600, q=38.8), haengt=[(0, 340)],
        ereignisse=[(310, START, "41.0", B.U), (320, WERTE, '{"a":1.5,"m":0}', B.U)])

    def c(s):
        return reserven(s) == [39] and zeiten(s) == [160], info(s)
    add("45 Neustart von HA: läuft beim Start", 4, c, soc="38.5", werte=M0, merker=mk(s=T0S - 600, q=38.5), ha_aus=[(100, 160)])

    def c(s):
        return bool(logs(s, "Reserve wieder auf den Startwert 40 % · Ladestand 100 %", "Reserve back to the start value 40 % · state of charge 100 %")), info(s)
    add("46 Ladestand 100 % im Text", 7, c, soc="100.0", res="35.0", werte=M0, merker=mk(g=35, s=T0S - 86400, q=38.5))

    def c(s):
        return (merker_schreiben(s)[0][0] == 30
                and bool(logs(s, "Startwert 40 %, Untergrenze 6 % · Ladestand 45 %", "start value 40 %, lower limit 6 % · state of charge 45 %"))), info(s)
    add("47 Untergrenze verstellt: läuft sofort", 2, c, ereignisse=[(30, UNTER, "6.0", B.U)])

    def c(s):
        return not logs(s, "von außen", "from outside") and not reserven(s), info(s)
    add("48 Reserve 38,5 gilt als 38 (gerundet wie HA)", 7, c, res="38.5", soc="45.0", merker=mk(g=38))

    def c(s):
        return (reserven(s) == [40] and s.st[MERKER] != "" and merker(s)["m"] == "b"
                and bool(logs(s, "ausgeschaltet · Reserve wieder 40 % · Ladestand 45 %", "switched off · reserve back to 40 % · state of charge 45 %"))
                and bool(logs(s, "beobachtet ab jetzt", "observing from now on"))), info(s)
    add("49 Aktiv → Nur beobachten: Reserve zurück, dann beobachten", 7, c, res="36.0", merker=mk(g=36),
        ereignisse=[(30, STUFE, "Nur beobachten", B.U)])

    def c(s):
        return reserven(s) == [39, 38, 37], info(s)
    add("50 Senken je Lauf nur 1 Punkt", 22, c, soc="36.5", werte=M0, merker=mk(s=T0S - 600, q=36.5))

    def c(s):
        return not reserven(s) and merker(s)["ht"] > 0 and merker(s)["i"] == 1, info(s)
    add("51 Anheben nie über den Ladestand (Mindestwert der Entität 35)", 12, c, soc="30.4", res="10.0", werte=M0,
        r_attrs={"min": 35.0, "max": 100.0}, merker=mk(v=10, g=10, i=1, s=T0S - 600, q=30.4))

    def c(s):
        return (not reserven(s) and merker(s)["g"] == 39 and merker(s)["m"] == "b"
                and bool(logs(s, "würde (nur beobachtet): senkt Reserve 40 → 39 % · Ladestand 38,5 %",
                              "would (observed only): lowers reserve 40 → 39 % · state of charge 38.5 %"))), info(s)
    add("52 Nur beobachten: erster Schritt (s = 0) kommt ins Logbuch", 7, c, stufe="Nur beobachten", soc="38.5", werte=M0,
        merker=mk(m="b"))

    def c(s):
        return reserven(s) == [] and len(logs(s, "· Notstrom", "· backup power")) == 0 and merker(s)["n"] == 1, info(s)
    add("53 Notstrom ohne Senken: n merken", 7, c, merker=mk(), ereignisse=[(100, BACKUP, "on", None)])
    # ---------- Lücken aus der Fehlerprobe ----------
    def c(s):
        return (reserven(s) == [5] and bool(logs(s, "Startwert 5 %, Untergrenze 5 %", "start value 5 %, lower limit 5 %"))
                and not logs(s, "Untergrenze erreicht", "lower limit reached")), info(s)
    add("54 Startwert unter der Untergrenze gilt als Untergrenze; dort kein „Untergrenze erreicht“", 12, c, start="3.0",
        unter="5.0", res="6.0", soc="4.5", werte=M0)

    def c(s):
        return reserven(s) == [40] and bool(logs(s, "Ladestand 40 %", "state of charge 40 %")), info(s)
    add("55 Ladestand genau am Startwert hebt an", 7, c, soc="40.0", res="35.0", werte=M0, merker=mk(g=35, s=T0S - 3600, q=36.0))

    def c(s):
        return s.st[MERKER] == "" and bool(logs(s, "Beobachten beendet", "Observing ended")), info(s)
    add("56 Beobachten beendet auch während einer Pause", 2, c, stufe="Nur beobachten", merker=mk(m="b", g=38), halten="on",
        ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return merker(s)["n"] == 1 and json.loads(merker_schreiben(s)[0][4]["value"])["n"] == 1, info(s)
    add("57 Einschalten im Notstrom merkt n", 12, c, backup="on")

    def c(s):
        return (reserven(s) == [40] and not logs(s, "wieder auf den Startwert", "back to the start value")
                and bool(logs(s, "Reserve auf den Startwert 40 %", "Reserve to the start value 40 %"))), info(s)
    add("58 Startwert von oben: nicht „wieder“", 7, c, res="50.0", werte=M0, merker=mk(v=50, g=50, s=T0S - 3600, q=38.0))

    def c(s):
        return reserven(s) == [39] and zeiten(s) == [300], info(s)
    add("59 Feinwert Abstand als Text ohne Zahl: Eingabe", 7, c, soc="38.8", werte='{"a": "x", "m": 0}', merker=mk())

    def c(s):
        return not s.spur, info(s)
    add("60 Reserve 39,6 gilt als 40 (gerundet, nicht abgeschnitten)", 7, c, res="39.6", merker=mk())

    def c(s):
        return not reserven(s) and not logs(s) and len(merker_schreiben(s)) == 1 and merker(s)["w"] == [65, 3.5, 0], info(s)
    add("61 Reserve an der Untergrenze, Ladestand darunter: nichts stellen, nur die Suche beginnt", 7, c, res="5.0", soc="3.5", werte=M0, merker=mk(g=5, s=T0S - 3600, q=6.0))

    def c(s):
        return not s.spur, info(s)
    add("62 Notstrom ohne Änderung: n bleibt, kein Anheben im Notstrom", 7, c, backup="on", res="23.0", soc="24.6", werte=M0,
        merker=mk(g=23, s=T0S - 3600, q=22.0, n=1))
    add("63 Merker mit unbekanntem m: nichts", 7, c, soc="38.5", werte=M0, merker='{"m":"x","v":40,"g":40}')
    add("64 Ladestand genau einen Punkt unter der Reserve: noch nicht senken", 7, c, soc="39.0", werte=M0, merker=mk())

    def c(s):
        return merker(s)["lt"] == 0 and merker_schreiben(s)[0][0] == 300, info(s)
    add("65 Ladestand erholt sich: Bestätigung verfällt", 7, c, merker=mk(lt=T0S + 100))

    def c(s):
        return merker(s)["s"] == 0 and merker(s)["q"] == 0, info(s)
    add("66 Einschalten genau am Startwert: nicht „darunter“", 7, c, soc="40.0")

    def c(s):
        return (len(reserven(s)) == 1 and merker(s)["lt"] == T0S + 300
                and bool(logs(s, "Reserve ließ sich nicht auf 39 % stellen (steht auf 40.0)", "Reserve could not be set to 39 % (it is 40.0)"))), info(s)
    add("67 Senken scheitert mit Fehler (Modbus): Lauf geht weiter, Merker und Meldung", 7, c, soc="38.5", werte=M0,
        merker=mk(s=T0S - 600, q=38.5), verloren=IMMER)

    def c(s):
        return reserven(s) == [39] and s.st[MERKER].startswith('{"m":"a","v":40,"g":39,"s":'), info(s)
    add("68 Merker ohne g/s/…: Schlüssel werden in fester Reihenfolge angehängt", 7, c, soc="38.5", werte=M0, merker='{"m":"a","v":40}')

    def c(s):
        return (not reserven(s) and bool(logs(s, "würde (nur beobachtet): senkt Reserve 8 → 7 % · Ladestand 6,6 % · Untergrenze erreicht",
                                              "would (observed only): lowers reserve 8 → 7 % · state of charge 6.6 % · lower limit reached"))), info(s)
    add("69 Nur beobachten: Untergrenze 7 kommt ins Logbuch", 7, c, stufe="Nur beobachten", unter="7.0", soc="6.6", werte=M0,
        merker=mk(m="b", g=8, s=T0S - 3600, q=30.0))

    def c(s):
        return (not reserven(s) and bool(logs(s, "würde (nur beobachtet): Reserve wieder auf den Startwert 42 %",
                                              "would (observed only): Reserve back to the start value 42 %"))), info(s)
    add("70 Nur beobachten: Anheben kommt immer ins Logbuch", 7, c, stufe="Nur beobachten", start="42.0", soc="43.0", werte=M0,
        merker=mk(m="b", g=36, s=T0S - 3600, q=30.0))

    def c(s):
        return reserven(s) == [40] and s.st[MERKER] == "", info(s)
    add("71 Stufen-Helfer nicht verfügbar: Reserve zurück", 2, c, res="36.0", merker=mk(g=36), ereignisse=[(30, STUFE, "unavailable", None)])

    def c(s):
        return reserven(s) == [97], info(s)
    add("72 Ohne max-Attribut: zurück bis 97", 2, c, r_attrs=None, res="90.0", soc="98.0", merker=mk(v=97, g=90),
        ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return (reserven(s) == [44] and bool(logs(s, "Reserve von außen auf 45 % gestellt (war 39 %)", "Reserve set to 45 % from outside (was 39 %)"))
                and bool(logs(s, "senkt Reserve 45 → 44 %", "lowers reserve 45 → 44 %"))), info(s)
    add("73 Von außen höher gestellt: senkt ab dem neuen Wert", 7, c, soc="38.5", res="39.0", werte=M0,
        merker=mk(g=39, s=T0S - 600, q=38.5), ereignisse=[(100, RES, "45.0", B.U)])

    def c(s):
        return merker(s)["g"] == 45 and bool(logs(s, "ließ sich nicht auf 44 %", "could not be set to 44 %")), info(s)
    add("74 Von außen höher gestellt, Senken scheitert: Merker übernimmt den neuen Wert", 7, c, soc="38.5", res="39.0", werte=M0,
        merker=mk(g=39, s=T0S - 600, q=38.5), haengt=IMMER, ereignisse=[(100, RES, "45.0", B.U)])

    def c(s):
        return merker(s)["i"] == 0 and len(merker_schreiben(s)) == 1, info(s)
    add("75 Einschalten: Ladestand schon auf der Reserve (nichts anzuheben)", 7, c, res="30.0", soc="30.4",
        merker=mk(v=30, g=30, i=1, s=T0S - 600, q=30.4))

    def c(s):
        return reserven(s) == [5] and bool(logs(s, "· Notstrom · Untergrenze erreicht", "· backup power · lower limit reached")), info(s)
    add("76 Notstrom nahe der Untergrenze: nicht darunter", 7, c, backup="on", res="8.0", soc="2.0", merker=mk(g=8, s=T0S - 3600, q=3.0))

    def c(s):
        return reserven(s) == [95] and bool(logs(s, "senkt Reserve 98 → 95 %", "lowers reserve 98 → 95 %")), info(s)
    add("77 Reserve über der Obergrenze: senkt höchstens auf 95", 7, c, res="98.0", start="96.0", soc="90.0", werte=M0,
        merker=mk(v=98, g=98))

    def c(s):
        return reserven(s) == [40] and zeiten(s) == [900], info(s)
    add("78 Notstrom: Anheben wartet die Bestätigung ab", 16, c, backup="on", res="35.0", soc="45.0",
        merker=mk(g=35, s=T0S - 3600, q=33.0))

    # ---------- Akku entlädt trotz Reserve (1.x B-136, Z-061) ----------
    def c(s):
        return (achtung(s) == 1 and len(pushs(s)) == 1 and merker(s)["w"] == [15, 35.8, 2] and reserven(s)[:4] == [39, 38, 37, 36]
                and bool(logs(s, "(Ladestand 35,8 %, Reserve 36 %)", "(state of charge 35.8 %, reserve 36 %)"))), info(s)
    add("79 Entlädt trotz Reserve: Suche, Verdacht, genau eine Meldung; die Reserve folgt weiter", 37, c, soc="38.5", werte=M0, merker=mk(),
        ereignisse=[(400, SOC, "36.9", None), (700, SOC, "36.2", None), (1000, SOC, "35.8", None), (1300, SOC, "33.0", None),
                    (1600, SOC, "30.0", None)])

    def wfall(name, soc, minuten, w, soll, meldet=False, **kw):
        """Ein Lauf bei 300 s, ``minuten`` nach ``s``: Was steht danach in ``w``?"""
        def c(s):
            return merker(s).get("w") == soll and (achtung(s), len(pushs(s))) == ((1, 1) if meldet else (0, 0)), info(s)
        kw = {"res": "39.0", "werte": M0, **kw}
        m = {"g": int(float(kw["res"])), "s": T0S + 300 - minuten * 60, "q": 38.5, **({} if w is None else {"w": w}), **kw.pop("mk", {})}
        add(name, 7, c, soc=soc, merker=mk(**m), **kw)

    wfall("80 Suche: genau 2 Punkte in genau 120 min → Verdacht", "36.5", 120, [0, 38.5, 0], [120, 36.5, 1])
    wfall("81 Suche: 2 Punkte in 121 min → beginnt neu", "36.5", 121, [0, 38.5, 0], [121, 36.5, 0])
    wfall("82 Suche: 1,9 Punkte → bleibt", "36.6", 30, [0, 38.5, 0], [0, 38.5, 0])
    wfall("83 Suche: auf eine Stelle gerundet sind es 2 Punkte", "36.54", 30, [0, 38.5, 0], [30, 36.5, 1])
    wfall("84 Verdacht: genau 1 Punkt in genau 60 min → Meldung", "35.5", 90, [30, 36.5, 1], [90, 35.5, 2], True)
    wfall("85 Verdacht: 1 Punkt in 61 min → beginnt neu", "35.5", 91, [30, 36.5, 1], [91, 35.5, 0])
    wfall("86 Verdacht: 0,9 Punkte → bleibt", "35.6", 60, [30, 36.5, 1], [30, 36.5, 1])
    wfall("87 Gemeldet: ruht bis 1439 min", "30.5", 1469, [30, 36.5, 2], [30, 36.5, 2])
    wfall("88 Gemeldet: ab 1440 min beginnt die Suche neu", "30.5", 1470, [30, 36.5, 2], [1470, 30.5, 0])
    wfall("89 Uhr zurückgestellt: beginnt neu", "36.5", 10, [30, 38.5, 0], [10, 36.5, 0])
    wfall("90 Uhr zurückgestellt nach einer Meldung: beginnt neu", "36.5", 10, [30, 38.5, 2], [10, 36.5, 0])
    wfall("91 Merker von vorher (ohne w), mitten im Halten: Suche beginnt", "38.5", 600, None, [600, 38.5, 0])
    wfall("92 Ladestand genau auf der Reserve: Prüfung vergessen", "39.0", 30, [0, 39.5, 1], 0)
    wfall("93 Ladestand über der Reserve, unter dem Startwert: Prüfung vergessen", "39.4", 30, [0, 39.5, 1], 0)
    wfall("94 Ladestand über der Reserve: eine Meldung bleibt stehen", "39.4", 30, [0, 35.5, 2], [0, 35.5, 2])
    wfall("95 Ladestand am Startwert: auch eine Meldung ist erledigt", "40.0", 30, [0, 35.5, 2], 0)
    wfall("96 Notstrom: laufende Prüfung vergessen", "35.0", 30, [0, 36.5, 1], 0, backup="on")
    wfall("97 Notstrom: eine Meldung bleibt stehen", "35.0", 30, [0, 36.5, 2], [0, 36.5, 2], backup="on")
    wfall("98 An der Untergrenze: meldet auch ohne Senken", "2.5", 30, [0, 3.5, 1], [30, 2.5, 2], True, res="5.0")
    wfall("99 Senken geht verloren: w und Meldung trotzdem, mit der echten Reserve", "35.0", 30, [0, 36.5, 1], [30, 35.0, 2], True,
          haengt=IMMER)
    wfall("100 Pause: laufende Prüfung vergessen", "35.0", 30, [0, 36.5, 1], 0, modus="Entladen")
    wfall("101 Pause: Suche vergessen", "35.0", 30, [0, 36.5, 0], 0, halten="on")
    wfall("102 Pause: eine Meldung bleibt stehen", "35.0", 30, [0, 36.5, 2], [0, 36.5, 2], modus="Entladen")
    wfall("103 Pause, Stufe „Nur beobachten“: nichts anfassen", "35.0", 30, [0, 36.5, 1], [0, 36.5, 1], modus="Entladen",
          stufe="Nur beobachten")
    wfall("104 Nur beobachten: entlädt normal, nie eine Prüfung", "35.0", 30, [0, 36.5, 1], 0, stufe="Nur beobachten", mk={"m": "b"})
    wfall("105 Ohne Ladestand: nichts", "unavailable", 30, [0, 36.5, 1], [0, 36.5, 1])
    wfall("106 w ist ein Text mit drei Zeichen: Suche beginnt", "36.5", 30, "abc", [30, 36.5, 0])
    wfall("107 w hat nur zwei Werte: Suche beginnt", "36.5", 30, [1, 2], [30, 36.5, 0])
    wfall("108 w ohne Zahl: der Lauf bricht ab", "36.5", 30, ["a", 38.5, 0], ["a", 38.5, 0])
    wfall("109 s = 0 (hält noch nicht): keine Prüfung", "39.4", 30, [0, 39.5, 1], 0, mk={"s": 0})
    wfall("110 Von außen höher gestellt: Prüfung läuft weiter", "35.0", 30, [0, 36.5, 1], [30, 35.0, 2], True, mk={"g": 35}, res="45.0")

    def c(s):
        return merker(s)["w"] == [0, 39, 0] and '"w":[0,39,0]' in s.st[MERKER] and merker(s)["q"] == 39.0, info(s)
    add("111 Erstes Senken zählt ab der bisherigen Reserve (Gleichstand 39 und 39,0)", 7, c, soc="38.96", werte=M0, merker=mk())

    def c(s):
        return reserven(s) == [40, 39, 38] and merker(s)["w"] == [5, 10.0, 1] and not pushs(s), info(s)
    add("112 Reserve weit über dem Ladestand: Zählung ab dem Startwert, keine Meldung", 17, c, soc="10.0", res="41.0", werte=M0,
        merker=mk(v=41, g=41))

    def c(s):
        return merker(s)["q"] == 38.5 and merker(s)["w"] == [5, 38.5, 0], info(s)
    add("113 Einschalten unter dem Startwert: Ladestand mit einer Nachkommastelle, Suche beginnt", 12, c, soc="38.54", res="39.0")

    def c(s):
        return achtung(s) == 2 and len(pushs(s)) == 2 and 40 in reserven(s) and merker(s)["w"][2] == 2, info(s)
    add("114 Nach PV über den Startwert beginnt die Prüfung neu und meldet wieder", 52, c, soc="35.5", res="37.0", werte=M0,
        merker=mk(g=37, s=T0S - 1800, q=38.5, w=[0, 36.5, 1]),
        ereignisse=[(700, SOC, "45.0", None), (1300, SOC, "38.5", None), (1600, SOC, "36.5", None), (1900, SOC, "35.0", None)])

    def c(s):
        return reserven(s) == [30] and merker(s)["w"] == 0 and merker(s)["s"] == T0S + 300, info(s)
    add("115 Nach dem Notstrom auf den Ladestand angehoben: noch keine Zählung", 7, c, soc="30.4", res="20.0", werte=M0,
        merker=mk(v=40, g=20, n=1))

    # ---- 1.62.1 (B-139, Z-062): unter dem Startwert und noch nicht gehalten (s = 0) → nach der Bestätigung auf den Ladestand ----
    def setzt(*werte, ab=None, **soll):
        """Genau diese Reserven, die erste bei ``ab`` s, und im Merker ``soll``."""
        def c(s):
            m = merker(s)
            return (reserven(s) == list(werte) and (ab is None or zeiten(s)[:1] == [ab])
                    and all(m.get(k) == v for k, v in soll.items()) and not pushs(s)), info(s)
        return c
    add("116 Knapp über dem Startwert eingeschaltet, vor der Bestätigung darunter: hält beim Ladestand", 22,
        setzt(38, ab=1200, g=38, s=T0S + 1200, q=38.7, w=0), soc="41.0", res="10.0",
        ereignisse=[(700, SOC, "39.4", None), (1000, SOC, "38.7", None)])
    add("117 Startwert im Betrieb höher gestellt (15 → 40 bei 33,4): hält beim Ladestand", 17,
        setzt(33, ab=900, g=33, s=T0S + 900, q=33.4), start="15.0", res="15.0", soc="33.4", merker=mk(v=15, g=15),
        ereignisse=[(30, START, "40.0", B.U)])
    add("118 Merker aus 1.62.0, der festhängt, heilt nach der Bestätigung", 17, setzt(28, ab=900, g=28, s=T0S + 900),
        soc="28.4", res="5.0", merker=mk(v=5, g=5, w=0))
    add("119 Beim Halten lädt die Sonne unter dem Startwert: hebt nicht an", 17, setzt(g=30, s=T0S - 3600), soc="35.0", res="30.0",
        werte=M0, merker=mk(v=5, g=30, s=T0S - 3600, q=30.5, w=0))
    add("120 Noch nicht gehalten, Notstrom: hebt nicht an", 17, setzt(g=15, s=0, n=1), soc="33.4", res="15.0", werte=M0,
        merker=mk(v=15, g=15), backup="on")
    add("121 Noch nicht gehalten, Notstrom endet: hebt danach an", 12, setzt(33, ab=600, g=33, s=T0S + 600, n=0), soc="33.4", res="15.0",
        werte=M0, merker=mk(v=15, g=15), backup="on", ereignisse=[(400, BACKUP, "off", None)])
    add("122 Nur beobachten, noch nicht gehalten: rechnet das Anheben mit, schreibt nichts", 7, setzt(m="b", g=33, s=T0S + 300), soc="33.4",
        res="15.0", werte=M0, stufe="Nur beobachten", merker=mk(m="b", v=15, g=15))
    add("123 Noch nicht gehalten, Pause: hebt erst danach an", 12, setzt(33, ab=600, g=33), soc="33.4", res="15.0", werte=M0,
        merker=mk(v=15, g=15), modus="Entladen", ereignisse=[(400, MODUS, "Automatik", B.U)])
    add("124 Beim Halten von Hand gesenkt: bleibt so", 12, setzt(g=20, s=T0S - 3600), soc="30.0", res="20.0", werte=M0,
        merker=mk(v=5, g=36, s=T0S - 3600, q=39.0, w=0))
    add("125 Von Hand gesenkt, gerade unter dem Startwert: hebt wieder an", 7, setzt(38, ab=300, g=38, s=T0S + 300), soc="38.5", res="20.0",
        werte=M0, merker=mk())

    def c(s):
        return zeiten(s) == [300, 600, 900] and merker(s)["g"] == 15 and merker(s)["s"] == 0 and len(logs(s)) == 1, info(s)
    add("126 Anheben geht still verloren: versucht es alle 5 Minuten weiter, Meldung einmal je Stunde", 17, c, soc="33.4", res="15.0",
        werte=M0, merker=mk(v=15, g=15), haengt=IMMER)
    add("127 Noch nicht gehalten, Ladestand schon auf der Reserve: nichts anzuheben", 12, setzt(g=33, s=0, ht=0), soc="33.4", res="33.0",
        werte=M0, merker=mk(v=15, g=33))

    # ---------- Schreibversuche begrenzt (1.x 1.62.6, Z-070) ----------
    def c(s):
        return (zeiten(s) == [300, 600, 900, 1200, 1500, 1800, 2500, 3900, 7500] and merker(s)["f"] == -(T0S + 300)
                and len(logs(s, "seit 1 h, neuer Versuch in einer Stunde", "for 1 h, retrying in an hour")) == 2
                and len(logs(s, "seit 2 h", "for 2 h")) == 1), info(s)
    add("128 Fehlerserie über zwei Stunden: geänderte Untergrenze versucht sofort, danach wieder stündlich", 130, c, soc="38.5",
        werte=M0, merker=mk(s=T0S - 600, q=38.5), haengt=IMMER, ereignisse=[(2500, UNTER, "4.0", B.U)])

    def c(s):
        return (merker(s)["f"] == -(T0S + 300) and zeiten(s) == [300, 600, 900, 1200, 1500, 1800]
                and len(logs(s, "nach 30 Minuten nur noch einmal je Stunde", "after 30 minutes only once an hour")) == 1), info(s)
    add("129 Alter Merker von 1.62.5 (f > 0): zählt nicht, die Serie beginnt neu", 40, c, soc="38.5", werte=M0,
        merker=mk(s=T0S - 600, q=38.5, f=T0S - 100), haengt=IMMER)

    def c(s):
        return (zeiten(s)[-1] == 3900 and reserven(s)[-1] == 39 and merker(s)["g"] == 39 and merker(s)["f"] == 0
                and s.st[RES] == "39.0"), info(s)
    add("130 Wechselrichter nimmt nach 40 Minuten wieder an: nächster Versuch zur vollen Stunde, Serie endet", 70, c, soc="38.5",
        werte=M0, merker=mk(s=T0S - 600, q=38.5), haengt=[(0, 2400)])

    def c(s):
        return zeiten(s)[-1] == 3900 and s.st[RES] == "40.0", info(s)
    add("131 Aus scheitert 30 Minuten, dann klappt es: Reserve zurück zur vollen Stunde", 70, c, res="36.0",
        merker=mk(g=36), verloren=[(0, 2000)], ereignisse=[(30, STUFE, "Aus", B.U)])

    def c(s):
        return merker(s)["f"] == 0 and zeiten(s) == [300, 600, 900], info(s)
    add("132 Fehlerserie, dann ist nichts mehr zu schreiben: Serie endet (f = 0)", 30, c, soc="38.5", werte=M0,
        merker=mk(s=T0S - 600, q=38.5), haengt=IMMER, ereignisse=[(1000, SOC, "45.0", None)])

    def c(s):
        return zeiten(s) == [300, 600, 900, 1200, 1500, 1800, 2700, 3900] and merker(s)["f"] == -(T0S + 300), info(s)
    add("133 Fehlerserie, Neustart von Home Assistant: versucht sofort, danach wieder stündlich", 70, c, soc="38.5", werte=M0,
        merker=mk(s=T0S - 600, q=38.5), haengt=IMMER, neustart=[2700])

    def c(s):
        return not reserven(s) and not merker_schreiben(s) and merker(s)["f"] == T0S - 100, info(s)
    add("134 Alter Merker von 1.62.5 (f > 0), nichts zu schreiben: Merker bleibt", 12, c, merker=mk(f=T0S - 100))

    def c(s):
        return zeiten(s) == [300, 600, 900] and merker(s)["f"] == 0 and merker(s)["i"] == 1, info(s)
    add("135 Fehlerserie beim Anheben, dann Mindestwert der Reserve über dem Ladestand: nichts mehr zu schreiben, Serie endet", 22,
        c, soc="33.4", res="15.0", werte=M0, merker=mk(v=15, g=15, i=1), haengt=IMMER,
        ereignisse=[(1000, RES, {"state": "15.0", "attrs": {"min": 35.0, "max": 100.0, "step": 1.0}}, None)])

    # 1.x 1.75.0 (B-208): Logbuch und Meldung nennen das Feld im Englischen, wie es heißt: “State of charge”
    def c(s):
        return (len(logs(s, "Steht als „Ladestand“ der Sensor, mit dem er rechnet?", "Is the “State of charge” sensor the one it uses?")) == 1
                and len(pushs(s)) == 1
                and any(x in pushs(s)[0][4] for x in ("Ist als „Ladestand“ der Sensor eingetragen, mit dem",
                                                      "Is the sensor entered as “State of charge” the one"))), f"{info(s)}, Meldungen {pushs(s)}"
    add("136 Entlädt trotz Reserve: Logbuch und Meldung nennen den Sensor „Ladestand“ (“State of charge”)", 7, c, soc="35.5",
        res="39.0", werte=M0, merker=mk(g=39, s=T0S + 300 - 90 * 60, q=38.5, w=[30, 36.5, 1]))
    # ---------- 1.x 1.79.0 (B-251): nur die erste eigene Änderung sichern, und nur, wenn sie vom gemerkten Wert weggeht ----------
    add("90 von außen gesenkt, geht zurück auf den gemerkten Wert: nichts zu sichern", 8, lambda s: (
        reserven(s) == [40] and not [x for x in s.spur if x[1] == "dienst" and x[2] == B.SICHERN], info(s)), res="35.0", merker=mk(g=40, v=40), werte=M0)
    return R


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
