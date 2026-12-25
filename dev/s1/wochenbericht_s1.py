"""S-1 für den „Wochenbericht“ (Baustein 5): Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/wochenbericht_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
  python3 dev/s1/wochenbericht_s1.py pruefen [-v]

Die Welt: Start Mittwoch 9. Dezember 15:30 (UTC), Merker leer, Akku-Modus „Automatik“, Ladestand 50 %, Sonne über dem
Horizont, PV 1200 W (nur mit ``pv_entities``), Strompreis 0,30 EUR/kWh (nur mit ``price_entities``). Der Bericht kommt
in den Bericht-Szenarien am Mittwoch um 15:30:30 (sonst wartete jedes bis Mittwoch 09:00), sonst nie. Die Einträge ins Logbuch kommen als
Ereignis ``logbook_entry`` (wie ``logbook.log`` und die Treiber von 2.0 sie feuern).

**Einträge von 2.0, die nur beobachten** (``beobachtet`` in den Ereignis-Daten, setzt der Treiber): Der Blueprint kennt
den Fall nicht. Für ihn schreibt der Prüfstand die Regel des Kerns als Eintrag um, den er schon kennt: „Nur beobachten –
würde …“ fällt weg, ein Eintrag, der zählen würde (Eingriff, „würde“, Warnung), wird zu „… (nur beobachtet)“. Die
Spuren müssen dann gleich sein.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b2_welt as B  # noqa: E402

WB = B.kern_laden("wochenbericht_kern")
GOLDEN = Path(__file__).resolve().parent / "golden" / "wochenbericht.json"

MEMO, MODUS, SOC, KAL = "input_text.akku_wochenbericht_merker", "input_select.akku_modus", "sensor.byd_soc", "sensor.kal"
PV, PREIS, SONNE = "sensor.pv", "sensor.preis", "sun.sun"
# Vorgabe des Blueprints (golden prüft sie gegen den Blueprint, pruefen gegen die Vorgabe des Kerns)
STUFEN = ["input_select.akku_lade_bremse", "input_select.akku_kalibrierhilfe", "input_select.akku_entlade_bremse",
          "input_select.akku_netzladen_sanft", "input_select.akku_vollladen", "input_select.akku_reserve_nachfuhren",
          "input_select.akku_zeitplan", "input_select.akku_lastspitzen", "input_select.akku_einspeisen",
          "input_select.akku_winter_schonung", "input_select.akku_ausgleich", "input_select.akku_lade_grenze"]
LB, KH, EB, NS, VL, RN, ZP, LS, ES, WS, AG, LG = STUFEN
NAMEN = {LB: "Akku Lade-Bremse", KH: "Akku Kalibrierhilfe", EB: "Akku Entlade-Bremse", NS: "Akku Netzladen sanft",
         VL: "Akku Vollladen", RN: "Akku Reserve nachführen", ZP: "Akku Zeitplan", LS: "Akku Lastspitzen",
         ES: "Akku Einspeisen", WS: "Battery Winter-Schonung", AG: "Akku Ausgleich", LG: "Akku Lade-Grenze"}
T0S = int(B.T0.timestamp())
TAG, STD = 86400, 3600
BIT = 2 ** B.T0.weekday()  # Mittwoch: 4
VORGABE = {"memo_entity": MEMO, "stage_entities": STUFEN, "mode_entity": MODUS, "soc_entity": SOC,
           "calibration_entity": KAL, "pv_entities": [], "price_entities": [], "capacity_kwh": 12.8, "report_day": "2",
           "report_time": "09:00:00", "dashboard_url": ""}
BERICHT = {"report_time": "15:30:30"}  # Mittwoch 15:30:30: der Bericht kommt im Szenario

# Regel des Kerns für Einträge, die 2.0 nur beobachtet – hier unabhängig aus dem Blueprint abgeschrieben
_WARN = re.compile(r"ließ sich nicht|^Achtung|could not be set|^Warning", re.I)
_WOULD = re.compile(r"nur beobachtet|observed only", re.I)
_DID = re.compile(r"^(senkt|hält ab jetzt|Reserve (wieder )?auf den Startwert|bremst|begrenzt(?! nicht)|startet:|holt|speist|beendet:|"
                  r"lowers|holding from now on|Reserve (back )?to the start value|brakes|limits|starts:|draws|feeds|ended:)|"
                  r"Ladeleistung auf \d+ W gesenkt|charging power lowered to \d+ W")


def _fuer_blueprint(x):
    t, typ, d, u = x
    if not d.get("beobachtet"):
        return x
    msg = str(d.get("message", ""))
    if msg.startswith(("Nur beobachten – würde", "Observe only – would")):
        return None
    if _WARN.search(msg) or _WOULD.search(msg) or _DID.search(msg):
        return (t, typ, dict(d, message="(nur beobachtet)"), u)
    return x


def js(**x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False)


def eintrag(t, msg, ent=EB, beob=False, **mehr):
    """Ein Logbuch-Eintrag zur Sekunde t (nach T0)."""
    d = {"name": "Akku", "message": msg, "domain": "automation", **mehr}
    if ent is not None:
        d["entity_id"] = ent
    if beob:
        d["beobachtet"] = True
    return (t, "logbook_entry", d, None)


class Welt(B.Welt):
    def __init__(self, aus, **kw):
        super().__init__(aus, **kw)
        if isinstance(aus, B.BlueprintAusfuehrer):
            self.bus = [y for y in (_fuer_blueprint(x) for x in self.bus) if y is not None]

    def anfang(self):
        k = self.kw
        self.set(MEMO, k.get("memo", ""), None, init=True)
        self.set(MODUS, k.get("modus", "Automatik"), None, init=True)
        self.set(SOC, k.get("soc", "50.0"), None, init=True)
        self.set(KAL, k.get("kal", "2026-12-01T10:00:00+00:00"), None, init=True)
        self.set(SONNE, k.get("sonne", "above_horizon"), None, init=True)
        self.set(PV, k.get("pv", "1200.0"), None, init=True,
                 attrs={"unit_of_measurement": k["pv_einheit"]} if "pv_einheit" in k else {})
        self.set(PREIS, k.get("preis", "0.30"), None, init=True, attrs={"unit_of_measurement": k.get("einheit", "EUR/kWh")})
        for e in STUFEN:
            name = k.get("namen", {}).get(e, NAMEN[e])
            self.set(e, "Aktiv", None, init=True, attrs={"friendly_name": name} if e not in k.get("ohne_name", ()) else {})

    def eingaben_vorgabe(self):
        return dict(VORGABE)

    def _dienst(self, a, ent, data):
        if a == "input_text.set_value":
            assert ent == MEMO, (a, ent)
            assert len(str(data["value"])) <= 255, data
            self.set(ent, str(data["value"]), None, parent="wb")
        else:
            raise AssertionError("unbekannte Aktion " + a)


def fabrik(e, sprache):
    v = dict(VORGABE, **e)
    r = WB.WochenberichtRollen(merker=v["memo_entity"], modus=v["mode_entity"], soc=v["soc_entity"],
                               kalibrierung=v["calibration_entity"] or None, stufen=tuple(v["stage_entities"]),
                               pv=tuple(v["pv_entities"]), preis=tuple(v["price_entities"]))
    return WB.Wochenbericht(r, WB.WochenberichtEinstellungen(
        kapazitaet=float(v["capacity_kwh"]), tag=str(v["report_day"]), uhrzeit=v["report_time"], link=v["dashboard_url"],
        sprache=sprache))


def memo(s):
    try:
        return json.loads(s.st[MEMO])
    except ValueError:
        return s.st[MEMO]


def meldungen(s):
    return [x for x in s.spur if x[1] == "meldung"]


def szenarien():  # noqa: PLR0915
    R = []

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

    def m_ist(erwartet):
        def c(s):
            return memo(s) == erwartet, f"Merker {s.st[MEMO]} – erwartet {js(**erwartet) if isinstance(erwartet, dict) else erwartet}"
        return c

    def nichts(s):
        return not s.spur, f"Spur {s.spur[:3]}"

    # ---- Logbuch: Eingriff, „würde“, Warnung ----
    add("1 Eingriff (senkt): Bit des Tages", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        bus=[eintrag(10, "senkt die Entladeleistung auf 0 W")])
    add("2 würde (nur beobachtet): Bit + 7", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 128}}),
        bus=[eintrag(10, "würde die Entladeleistung senken (nur beobachtet)")])
    add("3 Warnung (Achtung): Bit + 14", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 16384}}),
        bus=[eintrag(10, "Achtung: Entladeleistung ließ sich nicht setzen")])
    add("4 Warnung (ließ sich nicht, mitten im Text)", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 16384}}),
        bus=[eintrag(10, "Reserve ließ sich nicht setzen")])
    add("5 Eintrag zu einer fremden Entität: nichts", 1, nichts, bus=[eintrag(10, "senkt", "input_boolean.x")])
    add("6 Eintrag ohne Entität: nichts", 1, nichts, bus=[eintrag(10, "senkt", None)])
    add("7 Text passt nicht: nichts", 1, nichts, bus=[eintrag(10, "Stufe auf Aktiv gestellt")])
    add("8 ohne Text: nichts", 1, nichts, bus=[(10, "logbook_entry", {"name": "x", "entity_id": EB}, None)])
    add("9 zweimal Eingriff am selben Tag: einmal gezählt", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        bus=[eintrag(10, "senkt …"), eintrag(20, "bremst …")])
    add("10 Eingriff, würde und Warnung am selben Tag", 1,
        m_ist({"s": T0S + 10, "f": {"2": BIT + BIT * 128 + BIT * 16384}}),
        bus=[eintrag(10, "begrenzt …"), eintrag(20, "x (nur beobachtet)"), eintrag(30, "Achtung y")])
    add("11 Englisch: lowers / observed only / could not be set", 1,
        m_ist({"s": T0S + 10, "f": {"0": BIT, "4": BIT * 128, "10": BIT * 16384}}),
        bus=[eintrag(10, "lowers the charging power", LB), eintrag(20, "would start (observed only)", VL),
             eintrag(30, "Reserve could not be set", AG)])
    add("12 Ladeleistung auf … W gesenkt (mitten im Text)", 1, m_ist({"s": T0S + 10, "f": {"4": BIT}}),
        bus=[eintrag(10, "höchste Zelle 3.47 V – Ladeleistung auf 500 W gesenkt", VL)])
    add("13 Senkt groß geschrieben: zählt nicht (Groß/klein gilt)", 1, nichts, bus=[eintrag(10, "Senkt die Leistung")])
    add("14 ACHTUNG groß: Warnung (Groß/klein egal)", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 16384}}),
        bus=[eintrag(10, "ACHTUNG – x")])
    add("15 Reserve wieder auf den Startwert / beendet: / startet:", 1,
        m_ist({"s": T0S + 10, "f": {"5": BIT, "6": BIT, "1": BIT}}),
        bus=[eintrag(10, "Reserve wieder auf den Startwert 40 %", RN), eintrag(20, "beendet: Ziel erreicht", ZP),
             eintrag(30, "startet: Entladen begrenzt", KH)])
    add("16 Warnung vor Eingriff (beides im Text)", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 16384}}),
        bus=[eintrag(10, "senkt … – Achtung? nein: ließ sich nicht")])
    add("17 beendet ohne Doppelpunkt: zählt nicht", 1, nichts, bus=[eintrag(10, "beendet, Ziel erreicht", ZP)])
    add("18 Achtung mitten im Text: Eingriff, keine Warnung", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        bus=[eintrag(10, "senkt die Leistung (Achtung: Zelle tief)")])
    add("19 senkt mitten im Text: zählt nicht", 1, nichts, bus=[eintrag(10, "Lade-Bremse senkt nicht")])
    add("16b nur beobachtet und senkt: würde vor Eingriff", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 128}}),
        bus=[eintrag(10, "senkt die Grenze (nur beobachtet)")])
    add("12b charging power lowered to … W (mitten im Text)", 1, m_ist({"s": T0S + 10, "f": {"4": BIT}}),
        bus=[eintrag(10, "cell 3.47 V – charging power lowered to 500 W", VL)])

    # ---- Merker ----
    alt = js(s=T0S - 2 * TAG, f={"2": 1}, k=1)
    add("20 vorhandener Merker: Reihenfolge bleibt, Neues hinten", 1,
        lambda s: (s.st[MEMO] == js(s=T0S - 2 * TAG, f={"2": 1 + BIT}, k=1), s.st[MEMO]),
        memo=alt, bus=[eintrag(10, "senkt …")])
    add("21 kaputter Merker: neu anfangen", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        memo="kaputt", bus=[eintrag(10, "senkt …")])
    add("22 Merker mit Leerzeichen und true/null", 1,
        lambda s: (s.st[MEMO] == '{"s":1,"a":true,"b":null,"f":{"2":4}}', s.st[MEMO]),
        memo='{ "s": 1, "a": true, "b": null }', bus=[eintrag(10, "senkt …")])
    add("23 f keine Tabelle: neu", 1, m_ist({"s": 1, "f": {"2": BIT}}), memo='{"s":1,"f":5}', bus=[eintrag(10, "senkt …")])
    add("24 Wert in f als Text: wie 0 gezählt", 1, m_ist({"s": 1, "f": {"2": BIT}}), memo='{"s":1,"f":{"2":"x"}}',
        bus=[eintrag(10, "senkt …")])
    # genau 255 Zeichen: k 99999 → 100000 wäre eins zu viel; 254 Zeichen: passt noch
    voll = js(s=T0S, k=99999, p="x" * (255 - len(js(s=T0S, k=99999, p=""))))
    fast = js(s=T0S, k=99999, p="x" * (254 - len(js(s=T0S, k=99999, p=""))))
    add("25 Merker voll (255 Zeichen): nicht mehr zählen statt Fehler", 1,
        lambda s: (s.st[MEMO] == voll and not s.spur, f"{len(voll)} Zeichen, Spur {s.spur[:2]}"),
        memo=voll, ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None)])
    add("28 Merker 254 Zeichen: zählt noch (255)", 1,
        lambda s: (len(s.st[MEMO]) == 255 and memo(s)["k"] == 100000, f"{len(s.st[MEMO])} Zeichen"),
        memo=fast, ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None)])
    add("26 Merker JSON als Liste: neu", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}), memo="[1,2]", bus=[eintrag(10, "senkt …")])
    add("27 Merker mit zu großer Zahl (17 Stellen): neu", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        memo='{"s":12345678901234567}', bus=[eintrag(10, "senkt …")])

    # ---- eigene Liste der Stufen ----
    add("30 eigene Liste (2 Stufen): Stelle in dieser Liste", 1, m_ist({"s": T0S + 10, "f": {"1": BIT}}),
        eingaben={"stage_entities": [VL, EB]}, bus=[eintrag(10, "senkt …", EB), eintrag(20, "senkt …", LB)])
    add("31 doppelte Stufe in der Liste: die letzte Stelle", 1, m_ist({"s": T0S + 10, "f": {"2": BIT}}),
        eingaben={"stage_entities": [EB, VL, EB]}, bus=[eintrag(10, "senkt …", EB)])

    # ---- Kalibrierung, Netzladen ----
    add("40 Kalibrierung: k + 1", 1, m_ist({"s": T0S + 10, "k": 1}), ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None)])
    add("41 Kalibrierung von unavailable: nichts", 1, nichts, kal="unavailable",
        ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None)])
    add("42 Kalibrierung nach unknown: nichts", 1, nichts, ereignisse=[(10, KAL, "unknown", None)])
    add("43 zwei Kalibrierungen: k = 2", 1, m_ist({"s": T0S + 10, "k": 2}),
        ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None), (20, KAL, "2026-12-09T15:10:00+00:00", None)])
    add("44 ohne Sensor „letzte Kalibrierung“ (2.0: leer): nichts", 1, nichts, eingaben={"calibration_entity": ""},
        ereignisse=[(10, KAL, "2026-12-09T15:00:00+00:00", None)], nur_kern=True)
    add("45 Modus auf Laden aus Netz: l + 1", 1, m_ist({"s": T0S + 10, "l": 1}),
        ereignisse=[(10, MODUS, "Laden aus Netz", None)])
    add("46 Modus von unavailable auf Laden aus Netz: nichts", 1, nichts, modus="unavailable",
        ereignisse=[(10, MODUS, "Laden aus Netz", None)])
    add("47 Netzladen endet: Zeit in e (B-169)", 1, m_ist({"s": T0S + 10, "e": T0S + 10}), modus="Laden aus Netz",
        ereignisse=[(10, MODUS, "Automatik", None)])
    add("47b Netzladen endet mit unavailable: nichts", 1, nichts, modus="Laden aus Netz", ereignisse=[(10, MODUS, "unavailable", None)])
    add("47c Laden aus Netz → Entladen: Zeit in e", 1, m_ist({"s": T0S + 10, "e": T0S + 10}), modus="Laden aus Netz",
        ereignisse=[(10, MODUS, "Entladen", None)])
    add("47d Entladen → Automatik: nichts", 1, nichts, modus="Entladen", ereignisse=[(10, MODUS, "Automatik", None)])

    # ---- Ladestand ----
    add("50 Nacht, Ladestand +1: einmal nachgeladen, 128 Wh", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        sonne="below_horizon", ereignisse=[(10, SOC, "51.0", None)])
    add("51 Tag, Ladestand +1: nichts", 1, nichts, ereignisse=[(10, SOC, "51.0", None)])
    add("52 Tag, PV unter 50 W: wie Nacht", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        pv="49.9", eingaben={"pv_entities": [PV]}, ereignisse=[(10, SOC, "51.0", None)])
    add("53 Tag, PV genau 50 W: nichts", 1, nichts, pv="50", eingaben={"pv_entities": [PV]}, ereignisse=[(10, SOC, "51.0", None)])
    add("54 Tag, PV nicht lesbar: nichts", 1, nichts, pv="unavailable", eingaben={"pv_entities": [PV]},
        ereignisse=[(10, SOC, "51.0", None)])
    # PV in kW oder MW (B-196)
    add("54b Tag, PV 1.2 kW: nichts", 1, nichts, pv="1.2", pv_einheit="kW", eingaben={"pv_entities": [PV]},
        ereignisse=[(10, SOC, "51.0", None)])
    add("54c Tag, PV genau 0.05 kW: nichts", 1, nichts, pv="0.05", pv_einheit="kW", eingaben={"pv_entities": [PV]},
        ereignisse=[(10, SOC, "51.0", None)])
    add("54d Tag, PV 0.049 kW: wie Nacht", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        pv="0.049", pv_einheit="kW", eingaben={"pv_entities": [PV]}, ereignisse=[(10, SOC, "51.0", None)])
    add("54e Tag, PV 0.0012 MW: nichts", 1, nichts, pv="0.0012", pv_einheit="MW", eingaben={"pv_entities": [PV]},
        ereignisse=[(10, SOC, "51.0", None)])
    add("54f Tag, PV 49 W mit Einheit: wie Nacht", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        pv="49", pv_einheit="W", eingaben={"pv_entities": [PV]}, ereignisse=[(10, SOC, "51.0", None)])
    add("54g Tag, PV in kW nicht lesbar: nichts", 1, nichts, pv="unavailable", pv_einheit="kW",
        eingaben={"pv_entities": [PV]}, ereignisse=[(10, SOC, "51.0", None)])
    add("55 Laden aus Netz, +2.5: lk 320, ohne Preis c 0", 1, m_ist({"s": T0S + 10, "lk": 320, "c": 0}), modus="Laden aus Netz",
        ereignisse=[(10, SOC, "52.5", None)])
    add("56 Sprung um 10: nichts", 1, nichts, sonne="below_horizon", ereignisse=[(10, SOC, "60.0", None)])
    add("57 Sprung um 9.9: zählt", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 1267, "c": 0, "t": T0S + 10}),
        sonne="below_horizon", ereignisse=[(10, SOC, "59.9", None)])
    add("58 Ladestand fällt: nichts", 1, nichts, sonne="below_horizon", ereignisse=[(10, SOC, "49.0", None)])
    add("59 Ladestand von unavailable: nichts", 1, nichts, sonne="below_horizon", soc="unavailable",
        ereignisse=[(10, SOC, "51.0", None)])
    add("59b Ladestand von unknown auf 5: nichts", 1, nichts, sonne="below_horizon", soc="unknown",
        ereignisse=[(10, SOC, "5.0", None)])
    add("61b Modus Laden & Halten, Tag, +1: nichts", 1, nichts, modus="Laden & Halten", ereignisse=[(10, SOC, "51.0", None)])
    add("65b Preis nan: c 0", 1, m_ist({"s": T0S + 10, "lk": 128, "c": 0}), modus="Laden aus Netz", preis="nan",
        eingaben={"price_entities": [PREIS]}, ereignisse=[(10, SOC, "51.0", None)])
    add("60 zweimal +1 nachts in einer Stunde: n = 1, 256 Wh", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 256, "c": 0, "t": T0S + 20}),
        sonne="below_horizon", ereignisse=[(10, SOC, "51.0", None), (20, SOC, "52.0", None)])
    add("61 +1 nachts, eine Stunde und 1 s später wieder: n = 2", 62,
        m_ist({"s": T0S + 10, "n": 2, "nk": 256, "c": 0, "t": T0S + 3611}),
        sonne="below_horizon", ereignisse=[(10, SOC, "51.0", None), (3611, SOC, "52.0", None)])
    add("62 +1 nachts, genau eine Stunde später: n = 1", 62,
        m_ist({"s": T0S + 10, "n": 1, "nk": 256, "c": 0, "t": T0S + 3610}),
        sonne="below_horizon", ereignisse=[(10, SOC, "51.0", None), (3610, SOC, "52.0", None)])
    add("63 Preis 0,30 EUR/kWh, Netz +5: 640 Wh, 192", 1, m_ist({"s": T0S + 10, "lk": 640, "c": 192}), modus="Laden aus Netz",
        eingaben={"price_entities": [PREIS]}, ereignisse=[(10, SOC, "55.0", None)])
    add("64 Preis 250 EUR/MWh, nachts +1: c 32", 1, m_ist({"s": T0S + 10, "n": 1, "nk": 128, "c": 32, "t": T0S + 10}),
        sonne="below_horizon", preis="250", einheit="EUR/MWh", eingaben={"price_entities": [PREIS]},
        ereignisse=[(10, SOC, "51.0", None)])
    add("65 Preis nicht lesbar: c 0", 1, m_ist({"s": T0S + 10, "lk": 128, "c": 0}), modus="Laden aus Netz", preis="unknown",
        eingaben={"price_entities": [PREIS]}, ereignisse=[(10, SOC, "51.0", None)])
    add("66 Nennkapazität 5 kWh, +3: 150 Wh", 1, m_ist({"s": T0S + 10, "lk": 150, "c": 0}), modus="Laden aus Netz",
        eingaben={"capacity_kwh": 5}, ereignisse=[(10, SOC, "53.0", None)])
    add("67 Ladestand +0.3 (gerundet): 38 Wh", 1, m_ist({"s": T0S + 10, "lk": 38, "c": 0}), modus="Laden aus Netz",
        ereignisse=[(10, SOC, "50.3", None)])
    add("69 Preis 0,30, Netz +0.3: lk 38, c 12 (gerundet, nicht abgeschnitten)", 1, m_ist({"s": T0S + 10, "lk": 38, "c": 12}),
        modus="Laden aus Netz", eingaben={"price_entities": [PREIS]}, ereignisse=[(10, SOC, "50.3", None)])
    add("69b Netz +0.7: lk 90 (gerundet)", 1, m_ist({"s": T0S + 10, "lk": 90, "c": 0}), modus="Laden aus Netz",
        ereignisse=[(10, SOC, "50.7", None)])
    add("68 Netzmodus beim Auslösen zählt (Modus danach Automatik)", 1, m_ist({"s": T0S + 10, "lk": 128, "c": 0, "e": T0S + 10}),
        modus="Laden aus Netz", ereignisse=[(10, SOC, "51.0", None), (10, MODUS, "Automatik", None)])

    # ---- letzter Schritt nach dem Ende des Netzladens (B-169, ab 1.73.0): bis unter 2 Minuten, nur bei „Automatik“ ----
    ende = (10, MODUS, "Automatik", None)
    add("110 nachts, 19 s nach dem Ende: noch Netzladen", 1, m_ist({"s": T0S + 10, "e": T0S + 10, "lk": 128, "c": 0}),
        sonne="below_horizon", modus="Laden aus Netz", ereignisse=[ende, (29, SOC, "51.0", None)])
    add("111 am Tag, 19 s nach dem Ende: noch Netzladen, mit Kosten", 1, m_ist({"s": T0S + 10, "e": T0S + 10, "lk": 128, "c": 38}),
        modus="Laden aus Netz", eingaben={"price_entities": [PREIS]}, ereignisse=[ende, (29, SOC, "51.0", None)])
    add("112 nachts, 119 s nach dem Ende: noch Netzladen", 3, m_ist({"s": T0S + 10, "e": T0S + 10, "lk": 128, "c": 0}),
        sonne="below_horizon", modus="Laden aus Netz", ereignisse=[ende, (129, SOC, "51.0", None)])
    add("113 nachts, genau 2 Minuten nach dem Ende: Nachladung", 3,
        m_ist({"s": T0S + 10, "e": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 130}),
        sonne="below_horizon", modus="Laden aus Netz", ereignisse=[ende, (130, SOC, "51.0", None)])
    add("114 am Tag, genau 2 Minuten nach dem Ende: nichts mehr", 3, m_ist({"s": T0S + 10, "e": T0S + 10}),
        modus="Laden aus Netz", ereignisse=[ende, (130, SOC, "51.0", None)])
    add("115 nachts, nach Entladen → Automatik: Nachladung", 1, m_ist({"s": T0S + 30, "n": 1, "nk": 128, "c": 0, "t": T0S + 30}),
        sonne="below_horizon", modus="Entladen", ereignisse=[ende, (30, SOC, "51.0", None)])
    add("116 am Tag, Laden aus Netz → Entladen, Anstieg im Entladen: kein Netzladen", 1, m_ist({"s": T0S + 10, "e": T0S + 10}),
        modus="Laden aus Netz", ereignisse=[(10, MODUS, "Entladen", None), (30, SOC, "51.0", None)])
    add("117 am Tag, Laden → Entladen → Automatik in 2 Minuten: Netzladen (e gilt)", 1,
        m_ist({"s": T0S + 10, "e": T0S + 10, "lk": 128, "c": 0}), modus="Laden aus Netz",
        ereignisse=[(10, MODUS, "Entladen", None), (20, MODUS, "Automatik", None), (30, SOC, "51.0", None)])
    add("118 e mit Leerzeichen im Merker, frisch: Netzladen", 1, m_ist({"s": 1, "e": T0S - 60, "lk": 128, "c": 0}),
        memo='{"s": 1, "e": %d}' % (T0S - 60), ereignisse=[(10, SOC, "51.0", None)])
    add("119 altes e im Merker, nachts: Nachladung", 1, m_ist({"s": 1, "e": T0S - 3600, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        sonne="below_horizon", memo=js(s=1, e=T0S - 3600), ereignisse=[(10, SOC, "51.0", None)])
    add("120 zweites Netzladen: e wird ersetzt", 2, m_ist({"s": T0S + 10, "e": T0S + 70, "l": 1}), modus="Laden aus Netz",
        ereignisse=[ende, (40, MODUS, "Laden aus Netz", None), (70, MODUS, "Automatik", None)])
    add("121 Bericht gleich nach dem Ende: Merker neu, der letzte Schritt fehlt (wie 1.x)", 1,
        lambda s: (len(meldungen(s)) == 1 and memo(s) == {"s": T0S + 30}, s.st[MEMO]), modus="Laden aus Netz",
        memo=js(s=1, l=1, lk=1280), eingaben=BERICHT, ereignisse=[(25, MODUS, "Automatik", None), (40, SOC, "51.0", None)])
    add("122 e im Bericht: keine eigene Zeile", 1,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][4].count("\n") == 0, meldungen(s)),
        memo=js(s=1, e=T0S - 60, l=1, lk=1280), eingaben=BERICHT)
    add("123 Merker ohne Platz für e: bleibt, kein Fehler", 1, lambda s: (s.st[MEMO] == voll and not s.spur, s.spur[:2]),
        memo=voll, modus="Laden aus Netz", ereignisse=[ende])
    # Modus und Ladestand mit derselben Zeit: wie 1.x eine Nachladung. Beendet dieser Ladestand selbst das Laden (Modus jünger),
    # zählt 2.0 ihn als Netzladen: tests/test_wochenbericht_kern.py und dev/test_wochenbericht_ha.mjs, Teil 6
    add("124 Ende und letzter Schritt im selben Augenblick: e fehlt noch", 1,
        m_ist({"s": T0S + 10, "e": T0S + 10, "n": 1, "nk": 128, "c": 0, "t": T0S + 10}),
        sonne="below_horizon", modus="Laden aus Netz", ereignisse=[ende, (10, SOC, "51.0", None)])

    # ---- Bericht ----
    m1 = js(s=T0S - 6 * TAG, f={"1": 3, "2": 4 + 128 * 2, "10": 16384 * 5}, k=2, n=3, nk=1234, l=1, lk=5600, c=1680)

    def c_bericht(s):
        m = meldungen(s)
        ok = (len(m) == 1 and m[0][2] == "woche" and memo(s) == {"s": T0S + 30}
              and ("Kalibrierhilfe: an 2 Tagen eingegriffen" in m[0][4] or "Kalibrierhilfe: stepped in on 2 days this week" in m[0][4])
              and ("etwa 1,7 EUR" in m[0][4] or "about 1.7 EUR" in m[0][4]))
        return ok, f"{m} {s.st[MEMO]}"
    add("70 Bericht mit allem (Preis-Sensor)", 1, c_bericht, memo=m1, eingaben=dict(BERICHT, price_entities=[PREIS]))
    add("71 Bericht ohne Preis-Sensor: ohne Kosten", 1,
        lambda s: (len(meldungen(s)) == 1 and "EUR" not in meldungen(s)[0][4], meldungen(s)), memo=m1, eingaben=BERICHT)
    add("72 Bericht, nichts passiert: keine Meldung, Merker neu", 1,
        lambda s: (not meldungen(s) and memo(s) == {"s": T0S + 30}, s.spur), memo=js(s=T0S - TAG), eingaben=BERICHT)
    add("73 Bericht, Merker leer: keine Meldung, Merker neu", 1,
        lambda s: (not meldungen(s) and memo(s) == {"s": T0S + 30}, s.spur), eingaben=BERICHT)
    add("74 falscher Wochentag: nichts", 1, nichts, memo=m1, eingaben=dict(BERICHT, report_day="0"))
    add("75 Bericht mit Link (Reiter): Knopf Prüfstand, ?aks=rev vor #", 1,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][-1] == "/lovelace/akku?aks=rev#steuerung", meldungen(s)),
        memo=m1, eingaben=dict(BERICHT, dashboard_url="/lovelace/akku#steuerung"))
    add("76 Bericht mit Link mit ?: &aks=rev", 1,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][-1] == "/dash?x=1&aks=rev", meldungen(s)),
        memo=m1, eingaben=dict(BERICHT, dashboard_url="/dash?x=1"))
    add("77 Kosten unter 50: keine Zeile", 1,
        lambda s: (len(meldungen(s)) == 1 and "EUR" not in meldungen(s)[0][4], meldungen(s)),
        memo=js(s=1, l=1, lk=100, c=49), eingaben=dict(BERICHT, price_entities=[PREIS]))
    add("78 Kosten genau 50, Einheit ct/kWh: 0,1 ct", 1,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][4].endswith((" 0,1 ct", " 0.1 ct")), meldungen(s)),
        memo=js(s=1, l=1, lk=100, c=50), einheit="ct/kWh", eingaben=dict(BERICHT, price_entities=[PREIS]))
    add("79 Name ohne friendly_name: die Entität", 1,
        lambda s: (len(meldungen(s)) == 1 and "input_select.akku_entlade_bremse:" in meldungen(s)[0][4], meldungen(s)),
        memo=js(s=1, f={"2": 1}), ohne_name=[EB], eingaben=BERICHT)
    add("80 Name mit Battery …: ohne Battery", 1,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][4].startswith("Winter-Schonung:"), meldungen(s)),
        memo=js(s=1, f={"9": 1}), eingaben=BERICHT)
    add("81 Schlüssel hinter der Liste: Bericht fällt aus, Merker bleibt", 1,
        lambda s: (not meldungen(s) and s.st[MEMO] == js(s=1, f={"12": 1}) and len(s.errors) == 1, s.spur),
        memo=js(s=1, f={"12": 1}), eingaben=BERICHT)
    add("82 Reihenfolge der Schlüssel als Text (1, 10, 2)", 1,
        lambda s: (len(meldungen(s)) == 1, meldungen(s)), memo=js(s=1, f={"2": 1, "10": 1, "1": 1}), eingaben=BERICHT)
    add("83 1 Tag / 7 Tage, nur würde und Warnung", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)),
        memo=js(s=1, f={"3": 1 + 127 * 128, "7": 64 * 16384}), eingaben=BERICHT)
    add("84 Mengen: 1000 Wh = 1 kWh, 50 Wh = 0,1, 0 kWh", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)),
        memo=js(s=1, n=1, nk=1000, l=2, lk=50), eingaben=BERICHT)
    add("85 nur Laden aus Netz gezählt, keine Menge", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)), memo=js(s=1, l=1), eingaben=BERICHT)
    add("86 Kosten nur mit Preis-Sensor, auch EUR/MWh", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)),
        memo=js(s=1, l=1, lk=5000, c=2000), einheit="EUR/MWh", eingaben=dict(BERICHT, price_entities=[PREIS]))
    add("87 Bericht und Eintrag in derselben Sekunde (Schlange)", 1, lambda s: (len(meldungen(s)) == 1, s.spur),
        memo=m1, bus=[eintrag(30, "senkt …")], eingaben=BERICHT)
    def zeile(teil):
        return lambda s: (len(meldungen(s)) == 1 and teil in meldungen(s)[0][4], meldungen(s))
    add("89 Bericht: einmal kalibriert", 1, zeile("1×"), memo=js(s=1, k=1), eingaben=BERICHT)
    add("89b Bericht: Menge aus dem Netz ohne Zählung (l 0)", 1, zeile(": 0×,"), memo=js(s=1, lk=500),
        eingaben=BERICHT)
    add("89c Bericht: Eingriff, würde und Warnung bei einer Automatik", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)),
        memo=js(s=1, f={"2": 1 + 2 * 128 + 4 * 16384}), eingaben=BERICHT)
    add("89d Bericht: Sonntag (Bit 6)", 1, lambda s: (len(meldungen(s)) == 1, meldungen(s)), memo=js(s=1, f={"2": 64}),
        eingaben=BERICHT)
    add("89e Name mit Akku in der Mitte bleibt", 1, zeile("Haus Akku Bremse:"), memo=js(s=1, f={"2": 1}),
        namen={EB: "Haus Akku Bremse"}, eingaben=BERICHT)
    add("88 Bericht um 15:31:30: erst dann", 2,
        lambda s: (len(meldungen(s)) == 1 and meldungen(s)[0][0] == 90, meldungen(s)), memo=m1, eingaben={"report_time": "15:31:30"})

    # ---- Schlange (queued, max 20) ----
    add("90 25 Einträge in einer Sekunde: 20 laufen, 5 verworfen", 1,
        lambda s: (sum(1 for x in s.spur if x[1] == "verworfen") == 5, s.spur[-3:]),
        bus=[eintrag(10, "senkt …", STUFEN[i % 11]) for i in range(25)])

    # ---- Lade-Grenze (ab 1.53.0): zwölfte Stufe, Schlüssel 11 ----
    add("95 Lade-Grenze begrenzt: Bit unter 11", 1, m_ist({"s": T0S + 10, "f": {"11": BIT}}),
        bus=[eintrag(10, "begrenzt die Ladeleistung auf 5 kW · lädt 5,2 kW · Ladestand 85 %", LG)])
    add("96 Lade-Grenze würde begrenzen: Bit + 7 unter 11", 1, m_ist({"s": T0S + 10, "f": {"11": BIT * 128}}),
        bus=[eintrag(10, "würde begrenzen (nur beobachtet) auf 5 kW · lädt 5,2 kW · Ladestand 85 %", LG)])
    add("97 Bericht mit Lade-Grenze", 1, zeile("Lade-Grenze:"), memo=js(s=1, f={"11": 1}), eingaben=BERICHT)

    # ---- Ende einer Begrenzung ist kein Eingriff (B-204) ----
    ende = "begrenzt nicht mehr · Netz-Ladeleistung wieder 5000 W"
    add("98 Lastspitzen „begrenzt nicht mehr“: nichts", 1, nichts, bus=[eintrag(10, ende, LS)])
    add("98b Lastspitzen begrenzt, dann nicht mehr: ein Eingriff", 1, m_ist({"s": T0S + 10, "f": {"7": BIT}}),
        bus=[eintrag(10, "begrenzt das Netzladen auf 2000 W", LS), eintrag(20, ende, LS)])
    add("98c „begrenzt nicht mehr … ließ sich nicht“: bleibt eine Warnung", 1, m_ist({"s": T0S + 10, "f": {"7": BIT * 16384}}),
        bus=[eintrag(10, "begrenzt nicht mehr · Netz-Ladeleistung ließ sich nicht zurückstellen", LS)])
    add("98d Englisch: limits zählt, no longer limiting nicht", 1, m_ist({"s": T0S + 10, "f": {"7": BIT}}),
        bus=[eintrag(10, "limits grid charging to 2000 W", LS), eintrag(20, "no longer limiting · grid charging power back to 5000 W", LS)])

    # ---- Einträge von 2.0, die nur beobachten ----
    add("99 2.0 beobachtet: „begrenzt nicht mehr“: nichts", 1, nichts, bus=[eintrag(10, ende, LS, beob=True)])
    add("99b 2.0 beobachtet: „begrenzt …“ → würde", 1, m_ist({"s": T0S + 10, "f": {"7": BIT * 128}}),
        bus=[eintrag(10, "begrenzt das Netzladen auf 2000 W", LS, beob=True)])
    add("100 2.0 beobachtet: senkt → würde", 1, m_ist({"s": T0S + 10, "f": {"2": BIT * 128}}),
        bus=[eintrag(10, "senkt die Entladeleistung auf 0 W", beob=True),
             eintrag(10, "Nur beobachten – würde Entladeleistung auf „0.0“ stellen", beob=True)])
    add("101 2.0 beobachtet: nur „würde …“: nichts", 1, nichts,
        bus=[eintrag(10, "Nur beobachten – würde Akku-Modus auf „Laden aus Netz“ stellen", beob=True)])
    add("102 2.0 beobachtet: „würde melden: … ließ sich nicht“: nichts", 1, nichts,
        bus=[eintrag(10, "Nur beobachten – würde melden: Akku: Reserve ließ sich nicht setzen", beob=True)])
    add("103 2.0 beobachtet: Achtung → würde", 1, m_ist({"s": T0S + 10, "f": {"6": BIT * 128}}),
        bus=[eintrag(10, "Achtung: Laden & Halten läuft noch", ZP, beob=True)])
    add("104 2.0 beobachtet: Text passt nicht: nichts", 1, nichts, bus=[eintrag(10, "Stufe geändert", beob=True)])
    add("105 2.0 beobachtet (Englisch): Observe only – would …: nichts, lowers → würde", 1,
        m_ist({"s": T0S + 20, "f": {"0": BIT * 128}}),
        bus=[eintrag(10, "Observe only – would set x to “1”", LB, beob=True), eintrag(20, "lowers the power", LB, beob=True)])
    add("105b 2.0 beobachtet (Englisch): Observe only – would notify: … could not be set: nichts", 1, nichts,
        bus=[eintrag(10, "Observe only – would notify: Battery: Reserve could not be set", AG, beob=True)])
    add("106 ohne Markierung: „würde melden: … ließ sich nicht“ wie 1.x (Warnung)", 1,
        m_ist({"s": T0S + 10, "f": {"2": BIT * 16384}}),
        bus=[eintrag(10, "Nur beobachten – würde melden: Akku: Reserve ließ sich nicht setzen")])
    add("107 2.0 beobachtet und 1.x aktiv am selben Tag: beide Bits", 1,
        m_ist({"s": T0S + 10, "f": {"2": BIT + BIT * 128}}),
        bus=[eintrag(10, "senkt …"), eintrag(20, "senkt …", beob=True)])
    return R


# ---- Golden und Prüfung (wie knoepfe_s1.py) ----
def lauf(aus, sz):
    w = Welt(aus, **{k: v for k, v in sz["welt"].items() if k != "nur_kern"})
    for _ in range(sz["minuten"] * 60):
        w.step()
    return w


def spur(w):
    return {"spur": [list(x) for x in w.spur], **w.ende()}


def golden(de, en):
    for pfad in (de, en):
        vorg = B.BlueprintAusfuehrer(pfad).vorg["stage_entities"]
        assert vorg == STUFEN, f"Vorgabe der Stufen im Blueprint {pfad}: {vorg}"
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "szenarien": []}
    fehlt = 0
    for sz in szenarien():
        eintrag_ = {"name": sz["name"], "minuten": sz["minuten"], "welt": json.loads(json.dumps(sz["welt"]))}
        for sprache, pfad in (("de", de), ("en", en)):
            if sz["welt"].get("nur_kern"):  # Eingabe, die der Blueprint nicht annimmt (leere Entität): erwartet „nichts“
                w = lauf(B.KernAusfuehrer(fabrik, sprache), sz)
            else:
                w = lauf(B.BlueprintAusfuehrer(pfad), sz)
            ok, msg = sz["check"](w)
            fehlt += not ok
            print(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}", flush=True)
            eintrag_[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        out["szenarien"].append(eintrag_)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(out['szenarien'])} Szenarien eingefroren, Erwartungen mit dem Blueprint verfehlt: {fehlt}")
    return fehlt == 0


def pruefen(laut=False):
    if tuple(STUFEN) != WB.STUFEN_1X:
        print(f"FEHLER Vorgabe der Stufen im Kern {WB.STUFEN_1X} – im Blueprint {STUFEN}")
        print("\n0/1 Spuren gleich")
        return False
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    liste = {sz["name"]: sz for sz in szenarien()}
    ok = gesamt = 0
    for eintrag_ in g["szenarien"]:
        sz = liste.get(eintrag_["name"])
        if sz is None or json.loads(json.dumps(sz["welt"])) != eintrag_["welt"] or sz["minuten"] != eintrag_["minuten"]:
            print(f"VERALTET {eintrag_['name']}: Szenario geändert – Golden neu erzeugen")
            gesamt += 2
            continue
        for sprache in ("de", "en"):
            gesamt += 1
            w = lauf(B.KernAusfuehrer(fabrik, sprache), sz)
            e_ok, msg = sz["check"](w)
            ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            soll = eintrag_[sprache]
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
