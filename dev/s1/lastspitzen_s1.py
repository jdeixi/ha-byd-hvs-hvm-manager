"""S-1 für „Lastspitzen“ (Monatsspitze, Netzladen begrenzen, Baustein 4): Blueprint und Python-Ablauf durch dieselben
Szenarien, Spuren vergleichen.

  python3 dev/s1/lastspitzen_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/lastspitzen_s1.py pruefen [-v]

Die Welt: Start Mittwoch 9. Dezember 15:30 (UTC, Beginn einer Viertelstunde), Akku-Modus „Automatik“, Steuermodus
„auto“, Stufe „Aus“, Merker leer, Haus 800 W. Lädt die Akku-Steuerung aus dem Netz (``laden=True``: Akku-Modus „Laden
aus Netz“ und Steuermodus „charge_from_grid“), zieht der Akku die Netz-Ladeleistung zusätzlich. Netzleistung und Zähler
(kWh mit drei Stellen, Wh mit zwei; zählt beim Einspeisen nicht) werden alle 5 s gemeldet; ``haus``: [(Sekunde, W), …] ändert die Hauslast. ``fehler``: Zeiträume, in
denen das Schreiben der Netz-Ladeleistung mit Fehler scheitert. ``p_einheit``: Einheit der Netzleistung (W, kW, MW);
``p_text``: fester Zustand der Netzleistung.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

LS = B.kern_laden("lastspitzen_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "lastspitzen.json"

Z, P, STEUER, NL = "sensor.netz_bezug", "sensor.netzleistung", "select.steuermodus", "number.netz_ladeleistung"
STUFE, WERTE = "input_select.akku_lastspitzen", "input_text.akku_lastspitzen_werte"
MONATE, MERKER = "input_text.akku_lastspitzen_monate", "input_text.akku_lastspitzen_merker"
MODUS, LEISTUNG = "input_select.akku_modus", "input_number.akku_ladeleistung"
S_STUFE, S_MERKER = "input_select.akku_netzladen_sanft", "input_text.akku_netzladen_sanft_merker"
T0S = int(B.T0.timestamp())
Z0 = 12345.678  # kWh am Anfang
FAKTOR = {"kWh": 1000, "MWh": 1000000, "Wh": 1}
WATT = {"kW": (1000, 3), "MW": (1000000, 6)}  # Einheit der Netzleistung → (Faktor, Stellen)


def js(**x):
    return json.dumps(x, separators=(",", ":"))


class Welt(B.Welt):
    def anfang(self):
        k = self.kw
        if "start" in k:  # andere Startzeit (Monatswechsel); Ereignisse zählen weiter ab 15:30
            self.now = datetime.fromisoformat(k["start"])
        self.wh = float(k.get("wh", Z0 * 1000))  # Zählerstand in Wh
        self.einheit = k.get("einheit", "kWh")
        self.haus = float(k.get("haus0", 800))
        laden = k.get("laden", False)
        werte = {STEUER: k.get("steuer", "charge_from_grid" if laden else "auto"), NL: k.get("nl", "2000.0"),
                 STUFE: k.get("stufe", "Aus"), WERTE: k.get("werte", ""), MONATE: k.get("monate", ""),
                 MERKER: k.get("merker", ""), MODUS: k.get("modus", "Laden aus Netz" if laden else "Automatik"),
                 LEISTUNG: k.get("leistung", "2000.0"), S_STUFE: k.get("s_stufe", "Aus"), S_MERKER: k.get("s_merker", "")}
        for e, v in werte.items():
            self.set(e, v, None, init=True)
        self.set(Z, self._z_text(), None, init=True, attrs={"unit_of_measurement": self.einheit})
        self.set(P, self._p_text(), None, init=True, attrs={"unit_of_measurement": k.get("p_einheit", "W")})
        self.fehler = [(B.zeit(a), B.zeit(b)) for a, b in k.get("fehler", [])]
        self.plan = {int(s): float(w) for s, w in k.get("haus", [])}

    def eingaben_vorgabe(self):
        return {"import_entity": Z, "grid_power_entity": P, "storage_mode_entity": STEUER, "grid_charge_entity": NL,
                "stage_entity": STUFE, "values_entity": WERTE, "months_entity": MONATE, "memo_entity": MERKER,
                "mode_entity": MODUS, "power_entity": LEISTUNG, "soft_stage_entity": S_STUFE, "soft_memo_entity": S_MERKER}

    def _z_text(self):
        if self.kw.get("z_weg") and any(B.zeit(a) <= self.now < B.zeit(b) for a, b in self.kw["z_weg"]):
            return "unavailable"
        return str(round(self.wh / FAKTOR[self.einheit], {"kWh": 3, "MWh": 6, "Wh": 2}[self.einheit]))

    def _p_text(self):
        if "p_text" in self.kw:
            return self.kw["p_text"]
        p, einheit = float(round(self._leistung())), self.kw.get("p_einheit", "W")
        return str(round(p / WATT[einheit][0], WATT[einheit][1]) if einheit in WATT else p)

    def _laedt(self):
        return self.st[MODUS] == "Laden aus Netz" and self.st[STEUER] == self.kw.get("option", "charge_from_grid")

    def _leistung(self):
        nl = self.st.get(NL)
        return self.haus + (float(nl) if self._laedt() and B._is_number(nl) else 0)

    def physik(self):
        s = self.zeit()
        if s in self.plan:
            self.haus = self.plan[s]
        self.wh += max(self._leistung(), 0) / 3600  # Bezugszähler: zählt nie rückwärts
        if s % 5 == 0:
            self.set(Z, self._z_text(), None)
            if not (self.kw.get("p_weg") and any(B.zeit(a) <= self.now < B.zeit(b) for a, b in self.kw["p_weg"])):
                self.set(P, self._p_text(), None)
            else:
                self.set(P, "unavailable", None)

    def _dienst(self, a, ent, data):
        if a == "number.set_value":
            assert ent == NL, (a, ent)
            if any(x <= self.now < y for x, y in self.fehler):
                raise RuntimeError("Writing to the inverter failed: ModbusConnectionError")
            self.set(NL, str(float(data["value"])), None, parent="ls")
        elif a == "input_text.set_value":
            assert ent in (MONATE, MERKER) and isinstance(data["value"], str), (ent, data)
            assert len(data["value"]) <= (255 if ent == MONATE else 100), (ent, data)
            self.set(ent, data["value"], None, parent="ls")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    r = LS.LastspitzenRollen(zaehler=Z, netzleistung=P, steuermodus=STEUER, netz_laden=NL, stufe=STUFE, werte=WERTE, monate=MONATE,
                             merker=MERKER, modus=MODUS, leistung=LEISTUNG, sanft_stufe=S_STUFE, sanft_merker=S_MERKER)
    return LS.Lastspitzen(r, LS.LastspitzenEinstellungen(option_laden=e.get("option_charge", "charge_from_grid"), sprache=sprache))


def logs(s, *teile):
    return [m for _, m in s.logbuch if not teile or any(t in m for t in teile)]


def merker(s):
    t = s.st[MERKER]
    return json.loads(t) if t.startswith("{") else t


def dienste(s, a=None):
    """Ohne das Sichern der Helfer (1.x B-251): Wo es steht, vergleicht die Spur mit dem Blueprint."""
    return [(x[2], x[4]) for x in s.spur if x[1] == "dienst" and (x[2] != B.SICHERN if a is None else x[2] == a)]


def sichert_monate(s):
    """So oft hat sich der Helfer der Monatsspitzen geändert (1.x B-265: danach wird einmal gesichert)"""
    return len({(x[0], x[4]["value"]) for x in s.spur if x[1] == "dienst" and x[2] == "input_text.set_value" and x[3] == MONATE})


def nl_werte(s):
    return [d["value"] for _, d in dienste(s, "number.set_value")]


BEOB = ("würde das Laden aus dem Netz begrenzen", "would limit charging from the grid")
LOS = ("begrenzt das Laden aus dem Netz", "limits charging from the grid")
ZURUECK = ("begrenzt nicht mehr", "no longer limiting")


def szenarien():  # noqa: C901, PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    # ---- Monatsspitze ----
    add("1 Stufe Aus, 800 W: nach der Viertelstunde 0,8 kW für 15:30", 17,
        lambda s: (s.st[MONATE] == "2612:0.8:091530" and merker(s)["g"] == 0 and merker(s)["t"] == T0S + 900,
                   f"Monate {s.st[MONATE]!r}, Merker {merker(s)}"))
    add("2 Monat schon höher (2,5 kW): bleibt", 17, lambda s: (s.st[MONATE] == "2612:2.5:011200", s.st[MONATE]), monate="2612:2.5:011200")
    add("3 Monat niedriger: ersetzt, andere bleiben, sortiert", 17,
        lambda s: (s.st[MONATE].split() == ["2610:2.0:011200", "2611:3.1:021800", "2612:0.8:091530"], s.st[MONATE]),
        monate="2612:0.5:011200 2611:3.1:021800 2610:2.0:011200")
    zwoelf = " ".join(["2512:1.5:011200"] + [f"26{m:02d}:1.5:011200" for m in range(1, 12)])
    add("4 Zwölf Monate voll: der älteste fällt weg", 17,
        lambda s: (len(s.st[MONATE].split()) == 12 and s.st[MONATE].split()[-1].startswith("2612:0.8") and "2512:" not in s.st[MONATE],
                   s.st[MONATE]), monate=zwoelf)
    add("5 Monatsspitzen „unavailable“: nichts geschrieben, Merker läuft weiter", 17,
        lambda s: (s.st[MONATE] == "unavailable" and merker(s)["t"] == T0S + 900, f"{s.st[MONATE]} {merker(s)}"), monate="unavailable")
    add("6 Zähler in Wh", 17, lambda s: (s.st[MONATE].startswith("2612:0.8"), s.st[MONATE]), einheit="Wh")
    add("7 Zähler in MWh", 17, lambda s: (s.st[MONATE].startswith("2612:0.8"), s.st[MONATE]), einheit="MWh")
    add("8 Zähler bei 15:45 nicht verfügbar: keine Spitze, neuer Beginn 15:47", 17,
        lambda s: (s.st[MONATE] == "" and merker(s)["t"] == T0S + 17 * 60, f"{s.st[MONATE]!r} {merker(s)}"), z_weg=[(880, 1000)])
    add("9 Merker von 15:20 (nach Ausfall): zählt für 15:15, gemessen 15:20–15:31", 3,
        lambda s: (s.st[MONATE].startswith("2612:5.") and s.st[MONATE].endswith(":091515"), s.st[MONATE]), merker=js(t=T0S - 600, e=Z0 * 1000 - 1000, g=0))
    add("10 Merker von zwei Viertelstunden vorher: keine Spitze", 3, lambda s: (s.st[MONATE] == "", s.st[MONATE]),
        merker=js(t=T0S - 1800, e=Z0 * 1000 - 1000, g=0))
    add("11 Sprung ≥ 100 kW: nicht gezählt", 3, lambda s: (s.st[MONATE] == "", s.st[MONATE]),
        merker=js(t=T0S - 600, e=Z0 * 1000 - 30000, g=0))
    add("12 Zähler zurückgesetzt (kleiner als gemerkt): nicht gezählt", 3, lambda s: (s.st[MONATE] == "", s.st[MONATE]),
        merker=js(t=T0S - 600, e=Z0 * 1000 + 100, g=0))
    add("13 Monatsspitzen mit Unsinn: nur gültige bleiben", 17,
        lambda s: (s.st[MONATE] == "2611:3.1:021800 2612:0.8:091530", s.st[MONATE]), monate="abc 2611:3.1:021800 26:1:2 2612:x:011200 2610:x:011200 2609:1.5:0112")
    add("14 Merker „unavailable“: nichts geschrieben", 17, lambda s: (s.st[MERKER] == "unavailable" and not dienste(s), s.spur[:3]),
        merker="unavailable")
    add("15 Merker kein JSON: läuft nie", 5, lambda s: (not s.spur, s.spur[:3]), merker="{x")
    add("16 Merker aus dieser Viertelstunde: nichts zu schreiben", 1, lambda s: (not dienste(s), s.spur), merker=js(t=T0S, e=1, g=0))

    # ---- Netzladen begrenzen ----
    L = {"laden": True}
    add("17 Netzladen, Stufe Aus: nur zählen, nichts begrenzt", 6, lambda s: (not nl_werte(s) and not s.logbuch, s.spur[:4]), **L)

    def c18(s):
        return (len(logs(s, *BEOB)) == 1 and not nl_werte(s) and merker(s)["g"] == -1), f"{logs(s)} {merker(s)}"
    add("18 Nur beobachten: einmal „würde begrenzen“, Merker g −1", 6, c18, stufe="Nur beobachten", werte=js(l=2000), **L)

    def c19(s):
        return (len(logs(s, *LOS)) == 1 and nl_werte(s) and merker(s)["g"] == nl_werte(s)[-1]), f"{logs(s)} {nl_werte(s)} {merker(s)}"
    add("19 Aktiv: begrenzt (Obergrenze 2000 W), dann nachstellen", 12, c19, stufe="Aktiv", werte=js(l=2000), **L)
    add("20 Aktiv, Haus springt auf 2500 W: auf 100 W herunter", 10,
        lambda s: (100 in nl_werte(s), nl_werte(s)), stufe="Aktiv", werte=js(l=2000), haus=[(240, 2500)], **L)
    add("21 Aktiv, Haus fällt auf 200 W: höchstens 500 W je Minute hinauf, bis zur Leistung der Steuerung", 14,
        lambda s: (nl_werte(s)[-1] <= 2000 and all(b - a <= 500 for a, b in zip(nl_werte(s), nl_werte(s)[1:])), nl_werte(s)),
        stufe="Aktiv", werte=js(l=2000), haus0=1500, haus=[(300, 200)], **L)

    def c22(s):
        return (nl_werte(s)[-1] == 2000 and len(logs(s, *ZURUECK)) == 1 and merker(s)["g"] == 0), f"{nl_werte(s)} {logs(s)} {merker(s)}"
    add("22 Aktiv, dann Stufe Aus: zurück auf die Leistung der Steuerung", 8, c22, stufe="Aktiv", werte=js(l=2000),
        ereignisse=[(250, STUFE, "Aus", B.U)], **L)
    add("23 Aktiv, dann „la“: 0 in den Einstellungen: zurück", 8, c22, stufe="Aktiv", werte=js(l=2000),
        ereignisse=[(250, WERTE, js(l=2000, la=0), B.U)], **L)

    def c24(s):
        spaet = [x for x in s.spur if x[1] == "dienst" and x[2] == "number.set_value" and x[0] > 250]
        return (merker(s)["g"] == 0 and nl_werte(s) and not spaet and not logs(s, *ZURUECK)), f"{nl_werte(s)} {logs(s)} {merker(s)}"
    add("24 Aktiv, dann Netzladen endet: Merker g 0, keine Rücknahme (macht die Steuerung)", 8, c24, stufe="Aktiv", werte=js(l=2000),
        ereignisse=[(250, MODUS, "Automatik", B.U)], **L)
    add("25 Sanftes Netzladen Aktiv mit Stufe 600 W: höchstens 600", 8, lambda s: (nl_werte(s) and max(nl_werte(s)) <= 600, nl_werte(s)),
        stufe="Aktiv", werte=js(l=4000), s_stufe="Aktiv", s_merker=js(p=600), haus0=300, **L)
    add("26 Sanftes Netzladen Aktiv, Merker leer: Leistung der Steuerung", 8, lambda s: (nl_werte(s) and max(nl_werte(s)) <= 2000, nl_werte(s)),
        stufe="Aktiv", werte=js(l=2500), s_stufe="Aktiv", s_merker="", **L)
    add("27 Leistung der Steuerung keine Zahl: 2000", 8, lambda s: (nl_werte(s)[:1] == [2000], nl_werte(s)), stufe="Aktiv", werte=js(l=4000),
        leistung="unknown", nl="3000.0", haus0=300, **L)
    add("28 Netz-Ladeleistung nicht lesbar: nichts", 6, lambda s: (not nl_werte(s), s.spur[:4]), stufe="Aktiv", werte=js(l=2000),
        nl="unavailable", **L)
    add("29 Netzleistung nicht lesbar: nichts", 6, lambda s: (not nl_werte(s), s.spur[:4]), stufe="Aktiv", werte=js(l=2000),
        p_weg=[(0, 9999)], nl="2500.0", **L)
    add("30 Obergrenze 300 W: gilt 500", 6, lambda s: (bool(nl_werte(s)), nl_werte(s)), stufe="Aktiv", werte=js(l=300), **L)
    add("31 Schreiben scheitert: Merker merkt trotzdem den Wert (wie 1.x)", 6,
        lambda s: (merker(s)["g"] > 0 and s.st[NL] == "2000.0", f"{merker(s)} {s.st[NL]}"), stufe="Aktiv", werte=js(l=2000),
        fehler=[(0, 9999)], **L)
    add("32 Steuermodus nicht „Laden aus Netz“: nichts", 6, lambda s: (not nl_werte(s), s.spur[:4]), stufe="Aktiv", werte=js(l=2000),
        steuer="auto", haus0=2500, laden=True)
    add("33 Eigene Option „Laden aus Netz“", 6, lambda s: (bool(nl_werte(s)), nl_werte(s)), stufe="Aktiv", werte=js(l=2000),
        steuer="laden", option="laden", laden=True, eingaben={"option_charge": "laden"})
    add("34 Nur beobachten, dann Aktiv: begrenzt", 8, lambda s: (len(logs(s, *BEOB)) == 1 and len(logs(s, *LOS)) == 1, logs(s)),
        stufe="Nur beobachten", werte=js(l=2000), ereignisse=[(200, STUFE, "Aktiv", B.U)], **L)
    add("35 Nur beobachten, dann Netzladen endet: Merker g 0", 8, lambda s: (merker(s)["g"] == 0 and len(logs(s, *BEOB)) == 1, f"{merker(s)} {logs(s)}"),
        stufe="Nur beobachten", werte=js(l=2000), ereignisse=[(200, MODUS, "Automatik", B.U)], **L)
    add("36 Aktiv über zwei Viertelstunden: Spitze unter der Obergrenze", 32,
        lambda s: (s.st[MONATE].startswith("2612:") and float(s.st[MONATE].split(":")[1]) <= 2.0, f"{s.st[MONATE]} {nl_werte(s)[-3:]}"),
        stufe="Aktiv", werte=js(l=2000), **L)
    add("37 Netz speist ein, Netz-Ladeleistung 300 W: nichts (würde nur erhöhen)", 6, lambda s: (True, nl_werte(s)), stufe="Aktiv", werte=js(l=2000),
        haus0=-1500, nl="300.0", **L)
    add("38 Aktiv, Merker mit Begrenzung aus voriger Ladung, Netzladen aus: g 0", 3,
        lambda s: (merker(s)["g"] == 0 and not nl_werte(s), f"{merker(s)} {nl_werte(s)}"), stufe="Aktiv", merker=js(t=T0S - 600, e=1, g=1200))
    add("39 Einstellungen kein JSON: wie leer", 6, lambda s: (True, nl_werte(s)), stufe="Aktiv", werte="abc", **L)
    add("40 Leistung der Steuerung 800 W: Deckel 800", 8, lambda s: (nl_werte(s) and max(nl_werte(s)) <= 800, nl_werte(s)),
        stufe="Aktiv", werte=js(l=3000), leistung="800.0", haus0=300, **L)
    add("41 Begrenzt, dann Netz-Ladeleistung unlesbar und Stufe Aus: keine Rücknahme, Merker g 0", 8,
        lambda s: (merker(s)["g"] == 0 and not logs(s, *ZURUECK), f"{merker(s)} {logs(s)}"), stufe="Aktiv", werte=js(l=2000),
        ereignisse=[(245, NL, "unavailable", None), (250, STUFE, "Aus", B.U)], **L)
    add("42 Merker „unavailable“ beim Netzladen: begrenzt, merkt sich nichts", 5,
        lambda s: (len(logs(s, *LOS)) == 1 and s.st[MERKER] == "unavailable", logs(s)), stufe="Aktiv", werte=js(l=2000), merker="unavailable", **L)
    add("43 Sanftes Netzladen nur beobachtet: seine Stufe zählt nicht", 8, lambda s: (nl_werte(s) and max(nl_werte(s)) > 600, nl_werte(s)),
        stufe="Aktiv", werte=js(l=2000), s_stufe="Nur beobachten", s_merker=js(p=600), **L)
    add("44 Merker „Sanftes Netzladen“ kein JSON: Lauf bricht ab", 3, lambda s: (bool(s.errors) and not nl_werte(s), s.spur[:3]),
        stufe="Aktiv", werte=js(l=2000), s_stufe="Aktiv", s_merker="{x", **L)
    add("45 Obergrenze als Text „1500“, la „1“", 6, lambda s: (bool(nl_werte(s)), nl_werte(s)), stufe="Aktiv", werte=js(l="1500", la="1"), **L)
    # ---- Lücken aus der Fehlerprobe ----
    add("46 HA bis 15:33 aus, Merker von 15:20: keine Spitze, Merker auf 0", 6,
        lambda s: (s.st[MONATE] == "" and merker(s)["t"] == 0, f"{s.st[MONATE]!r} {merker(s)}"),
        merker=js(t=T0S - 600, e=Z0 * 1000 - 300, g=0), ha_aus=[(0, 200)])
    add("47 Kein Bezug (Sonne deckt alles): 0,0 kW eingetragen", 17, lambda s: (s.st[MONATE] == "2612:0.0:091530", s.st[MONATE]), haus0=0)
    add("48 Obergrenze überschritten, dann Sonne: frei bleibt 0", 10, lambda s: (len(nl_werte(s)) >= 3, nl_werte(s)), stufe="Aktiv",
        werte=js(l=500), haus0=2500, haus=[(400, -1000)], **L)
    add("49 Aktiv, dann Nur beobachten: zurück, danach einmal „würde begrenzen“", 8,
        lambda s: (nl_werte(s)[-1] == 2000 and len(logs(s, *ZURUECK)) == 1 and len(logs(s, *BEOB)) == 1 and merker(s)["g"] == -1,
                   f"{nl_werte(s)} {logs(s)} {merker(s)}"), stufe="Aktiv", werte=js(l=2000), ereignisse=[(250, STUFE, "Nur beobachten", B.U)], **L)
    add("50 Genau 100 W unter der Netz-Ladeleistung: begrenzt", 3, lambda s: (nl_werte(s) == [1900], nl_werte(s)), stufe="Aktiv",
        werte=js(l=2000), haus0=0, **L)
    add("51 Von Hand 100 W höher gestellt: wieder nachgestellt", 3, lambda s: (nl_werte(s) == [1100, 1100], nl_werte(s)), stufe="Aktiv",
        werte=js(l=2000), ereignisse=[(100, NL, "1200.0", B.U)], **L)
    add("52 Knapp unter der Leistung der Steuerung (Sonne): hinauf bis 2000", 3, lambda s: (nl_werte(s) == [1100, 2000], nl_werte(s)),
        stufe="Aktiv", werte=js(l=2000), haus=[(100, -500)], ereignisse=[(100, NL, "1950.0", B.U)], **L)
    add("53 Ebenso mit 1994 W: hinauf bis 1990", 3, lambda s: (nl_werte(s) == [1100, 1990], nl_werte(s)), stufe="Aktiv",
        werte=js(l=2000), leistung="1994.0", haus=[(100, -500)], ereignisse=[(100, NL, "1950.0", B.U)], **L)
    add("54 Sanftes Netzladen 600 W, dann Stufe Aus: zurück auf 600", 8,
        lambda s: (nl_werte(s)[-1] == 600 and len(logs(s, *ZURUECK)) == 1, f"{nl_werte(s)} {logs(s)}"), stufe="Aktiv", werte=js(l=2000),
        s_stufe="Aktiv", s_merker=js(p=600), haus0=1500, ereignisse=[(250, STUFE, "Aus", B.U)], **L)
    add("55 Zurücknehmen scheitert: trotzdem Logbuch und Merker g 0", 8,
        lambda s: (len(logs(s, *ZURUECK)) == 1 and merker(s)["g"] == 0 and s.fehlversuche, f"{logs(s)} {merker(s)}"), stufe="Aktiv",
        werte=js(l=2000), ereignisse=[(250, STUFE, "Aus", B.U)], fehler=[(290, 400)], **L)
    add("56 Silvester: Viertelstunde 23:45 zählt für Dezember", 12,
        lambda s: (s.st[MONATE].startswith("2612:") and s.st[MONATE].endswith(":312345"), s.st[MONATE]),
        start="2026-12-31T23:50:00+00:00", merker=js(t=int(datetime.fromisoformat("2026-12-31T23:46:00+00:00").timestamp()),
                                                     e=Z0 * 1000 - 50, g=0))

    # ---- 1.x B-196 (1.74.0): Netzleistung in kW oder MW ----
    def c57(s):
        return (c19(s)[0] and nl_werte(s)[0] == 1100 and s.st[P] in ("1.9", "0.0019")
                and logs(s) in (["begrenzt das Laden aus dem Netz: 2000 → 1100 W · Netzbezug 2800 W, Obergrenze 2000 W"],
                                ["limits charging from the grid: 2000 → 1100 W · grid import 2800 W, limit 2000 W"])), \
            f"{logs(s)} {nl_werte(s)} {s.st[P]}"
    add("57 Netzleistung in kW: wie 19", 12, c57, stufe="Aktiv", werte=js(l=2000), p_einheit="kW", **L)
    add("58 Netzleistung in MW: wie 19", 12, c57, stufe="Aktiv", werte=js(l=2000), p_einheit="MW", **L)
    add("59 Netzleistung „nan“: nichts", 6, lambda s: (not nl_werte(s) and not logs(s) and not s.errors, s.spur[:4]), stufe="Aktiv",
        werte=js(l=2000), nl="2500.0", p_text="nan", **L)

    # ---- 1.x 1.79.0 (B-251): Steuermodus kurz nicht lesbar ist nicht das Ende der Ladung; beim Beginn erst merken und sichern ----
    for nr, weg in (("60", "unavailable"), ("60b", "unknown")):
        add(f"{nr} begrenzt, Steuermodus 90 s „{weg}“: der Merker bleibt, später „Aus“ stellt zurück", 9, c22, stufe="Aktiv",
            werte=js(l=2000), ereignisse=[(250, STEUER, weg, None), (340, STEUER, "charge_from_grid", None), (420, STUFE, "Aus", B.U)], **L)
    add("61 Steuermodus nicht lesbar, Akku-Modus schon „Automatik“: das ist das Ende", 7, lambda s: (
        merker(s)["g"] == 0 and not logs(s, *ZURUECK), f"{merker(s)} {logs(s)}"), stufe="Aktiv", werte=js(l=2000),
        ereignisse=[(250, STEUER, "unavailable", None), (250, MODUS, "Automatik", B.U)], **L)

    def c62(s):
        d = [(x[0], x[2], x[4].get("value")) for x in s.spur if x[1] == "dienst"]
        i = next(j for j, x in enumerate(d) if x[1] == "number.set_value")
        return (d[i - 1][1] == B.SICHERN and d[i - 2][1] == "input_text.set_value" and json.loads(d[i - 2][2])["g"] == d[i][2]
                and len([x for x in d if x[1] == B.SICHERN]) == 1 + sichert_monate(s)), f"{d[:i + 3]}"
    add("62 Beginn: erst merken, dann sichern, dann schreiben – und nur beim Beginn sichern", 12, c62, stufe="Aktiv", werte=js(l=2000), **L)
    add("64 Beginn: der Zählerstand im Merker mit einer Nachkommastelle", 2, lambda s: (
        bool(nl_werte(s)) and all(len(d["value"].split('"e":')[1].split(",")[0].split(".")[-1]) == 1 for _, d in dienste(s, "input_text.set_value")
                                  if '"g":0' not in d["value"].replace(" ", "")), f"{s.spur[:4]}"), stufe="Aktiv", werte=js(l=2000), einheit="Wh",
        wh=Z0 * 1000 + 0.26, haus0=2500, **L)
    add("63 Beginn, Merker nicht verfügbar: schreibt trotzdem, ohne zu sichern", 4, lambda s: (
        bool(nl_werte(s)) and not dienste(s, B.SICHERN) and not dienste(s, "input_text.set_value"), f"{s.spur[:4]}"), stufe="Aktiv", werte=js(l=2000),
        merker="unavailable", **L)

    # ---- 1.x 1.79.6 (B-265): Eine neue Monatsspitze gleich sichern, am Ende des Laufs ----
    Q0 = int(B.T0.timestamp()) // 900 * 900

    def c65(mal):
        def c(s):
            d = [(x[0], x[2], x[3]) for x in s.spur if x[1] == "dienst"]
            sich = [i for i, x in enumerate(d) if x[1] == B.SICHERN]
            return (len(sich) == mal and all(d[i - 1][1:] == ("input_text.set_value", MERKER) and d[i - 2][1:] == ("input_text.set_value", MONATE)
                                             and d[i - 2][0] == d[i][0] for i in sich)), f"{d}"
        return c
    M = dict(merker=js(t=Q0, e=Z0 * 1000 - 100, g=0))
    add("65 Neue Monatsspitze: erst Monate, dann Merker, dann sichern", 17, c65(1), **M)
    add("65b … kleiner als die bisherige: nichts zu sichern", 17, lambda s: (not dienste(s, B.SICHERN) and s.st[MONATE] == "2612:9.0:011200", s.st[MONATE]),
        monate="2612:9.0:011200", **M)
    add("65c … jede größere wieder", 47, lambda s: (len(dienste(s, B.SICHERN)) == sichert_monate(s) == 2, f"{s.spur}"), haus=[(900, 1500), (1800, 300)], **M)
    add("65d … Helfer nicht verfügbar: nichts", 17, lambda s: (not dienste(s, B.SICHERN), f"{s.spur}"), monate="unavailable", **M)
    add("65e … fällt mit dem Beginn der Begrenzung zusammen: nur einmal gesichert", 17, lambda s: (
        any(len([x for x in s.spur if x[0] == z and x[1] == "dienst" and x[2] == B.SICHERN]) == 1 and
            any(x[0] == z and x[2] == "input_text.set_value" and x[3] == MONATE for x in s.spur if x[1] == "dienst")
            for z in {x[0] for x in s.spur}), f"{[x for x in s.spur if x[1] == 'dienst'][:8]}"), stufe="Aktiv", werte=js(l=3000), haus0=200,
        haus=[(880, 1500)], **M, **L)
    return R


# ---- Golden und Prüfung (wie netzziel_s1.py) ----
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


def merker_kaputt():
    """Merker ohne gültiges JSON: Der Kern verwirft den Auslöser selbst. Ein Fehler gäbe dieselbe leere Spur (Szenario 15),
    stünde aber jede Minute mit Ablaufverfolgung im Protokoll; darum hier der Aufruf ohne Ausführer dazwischen."""
    ok, faelle = 0, (("{x", None), ("{", None), ('{"t": 1', None), ("", "takt"), (js(t=0, e=0, g=0), "takt"))
    for text, soll in faelle:
        aus = B.KernAusfuehrer(fabrik)
        Welt(aus, merker=text)  # 15:30, Beginn einer Viertelstunde: Mit lesbarem Merker löst der Takt aus
        try:
            a = aus.kern.schnappschuss(aus.kw, B.A.Ausloeser("takt"))
            ist = a and a.id
        except Exception as err:  # noqa: BLE001 – jeder Fehler ist hier der Fund
            ist = repr(err)
        ok += ist == soll
        if ist != soll:
            print(f"FEHLER Merker {text!r}: {ist}, erwartet {soll}")
    print(f"{ok}/{len(faelle)} Merker mit und ohne gültiges JSON richtig")
    return ok == len(faelle)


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
    return merker_kaputt() and ok == gesamt


if __name__ == "__main__":
    if sys.argv[1] == "golden":
        sys.exit(0 if golden(sys.argv[2], sys.argv[3]) else 1)
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
