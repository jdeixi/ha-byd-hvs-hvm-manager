"""Netzladen nach Strompreis (preisladen_kern, Z-047). Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -v

Kein Blueprint als Vorbild – die Fälle prüfen die Regeln aus dem Kopf von preisladen_kern.py direkt an der Spur (was
geschrieben wird und was ins Logbuch kommt). ``FBM_KOMPONENTE`` zeigt auf eine andere Kopie (Fehlerprobe).
"""

from __future__ import annotations

from datetime import datetime, timedelta
import importlib
import json
import os
from pathlib import Path
import sys
import types
import unittest
from zoneinfo import ZoneInfo

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
               / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
A = importlib.import_module("fbm.ablauf")
P = importlib.import_module("fbm.preisladen_kern")

TZ = ZoneInfo("Europe/Vienna")
E = dict(preis="sensor.preis", merker="text.fbm_preisladen_merker", halten="input_boolean.akku_laden_halten",
         bis="input_datetime.akku_halten_bis", vorher="input_number.akku_halten_reserve_vorher",
         ziel="input_number.akku_ziel", modus="input_select.akku_modus", soc="sensor.soc", reserve="number.reserve",
         prognose_heute="sensor.prognose_heute", prognose_morgen="sensor.prognose_morgen", kalib="input_boolean.kalib", sperre="input_boolean.sperre",
         backup=("binary_sensor.notstrom",), netzstatus=("sensor.netzstatus",), voll_stufe="input_select.vollladen",
         voll_zuletzt="input_datetime.zuletzt_voll", voll_tage="input_number.voll_tage", voll_werte="input_text.voll_werte",
         voll_aussetzen="input_datetime.voll_aussetzen", voll_merker="input_text.voll_merker", zp_stufe="input_select.akku_zeitplan",
         zp_plan="input_text.akku_zeitplan_zeiten")


def ort(*a) -> datetime:
    return datetime(*a, tzinfo=TZ)


def stunden_preise(tag0: datetime, preise: list[float], schritt_min: int = 60) -> list[dict]:
    """Einträge wie EPEX Spot (``data``): start_time, end_time, price_per_kwh – ab ``tag0`` (Ortszeit)."""
    out = []
    for i, p in enumerate(preise):
        a = tag0 + timedelta(minutes=i * schritt_min)
        out.append({"start_time": a.isoformat(), "end_time": (a + timedelta(minutes=schritt_min)).isoformat(),
                    "price_per_kwh": p})
    return out


# Nacht 14./15.12.: 18:00 … 23:59 am 15. (30 h); am billigsten 01:00–04:00
NACHT = ([0.30] * 4  # 18:00 … 21:00
         + [0.25, 0.20, 0.15, 0.09, 0.08, 0.08, 0.12, 0.18, 0.22, 0.25, 0.28, 0.30]  # 22:00 … 09:00
         + [0.28] * 14)  # 10:00 … 23:00 am 15.
# Block 01–04: (0,09 + 0,08 + 0,08) / 3 = 0,0833; danach 04:00–24:00: (1,35 + 14 × 0,28) / 20 = 0,2635 → 68 % darunter


class Welt:
    """Zustände, Attribute, Uhr und Spur – genug für den Kern."""

    def __init__(self, jetzt: datetime) -> None:
        self.now = jetzt
        self.st: dict[str, str] = {}
        self.attrs: dict[str, dict] = {}
        self.changed: dict[str, datetime] = {}
        self.reported: dict[str, datetime] = {}
        self.spur: list[tuple] = []
        self.log: list[str] = []

    def set(self, e: str, v, attrs: dict | None = None) -> None:
        if self.st.get(e) != str(v):
            self.changed[e] = self.now
        self.st[e] = str(v)
        self.reported[e] = self.now
        if attrs is not None:
            self.attrs[e] = dict(attrs)

    # Welt-Schnittstelle
    def jetzt(self):
        return self.now

    def zustand(self, e):
        return self.st.get(e, "unknown") if e else "unknown"

    def gibt_es(self, e):
        return bool(e) and e in self.st

    def attribut(self, e, name):
        return self.attrs.get(e, {}).get(name) if e else None

    def geaendert(self, e):
        return self.changed.get(e) if e in self.st else None

    def gemeldet(self, e):
        return self.reported.get(e) if e in self.st else None

    def person(self, user_id):
        return None


def standard(w: Welt, preise=None, prog_morgen=4.2, soc=35, modus="Automatik") -> None:
    w.set(E["preis"], 0.25, {"unit_of_measurement": "EUR/kWh",
                             "data": stunden_preise(ort(2026, 12, 14, 18), NACHT if preise is None else preise)})
    w.set(E["merker"], "")
    w.set(E["halten"], "off")
    w.set(E["bis"], "2026-12-14 00:00:00", {"timestamp": ort(2026, 12, 14).timestamp()})
    w.set(E["vorher"], 0)
    w.set(E["ziel"], 50)
    w.set(E["modus"], modus)
    w.set(E["soc"], soc)
    w.set(E["reserve"], 10)
    w.set(E["prognose_heute"], 3.0)
    w.set(E["prognose_morgen"], prog_morgen)
    w.set(E["kalib"], "off")
    w.set("binary_sensor.notstrom", "off")
    w.set("sensor.netzstatus", "on_grid")
    w.set(E["voll_stufe"], "Aktiv")
    w.set(E["voll_zuletzt"], "2026-12-12 14:00:00", {"timestamp": ort(2026, 12, 12, 14).timestamp()})
    w.set(E["voll_tage"], 14)
    w.set(E["voll_werte"], "{}")
    w.set(E["voll_aussetzen"], "2026-01-01 00:00:00", {"timestamp": 0})
    w.set(E["voll_merker"], "")
    w.set(E["zp_stufe"], "Aus")
    w.set(E["zp_plan"], "")


def kern(**kw) -> P.Preisladen:
    rollen = {k: v for k, v in E.items()}
    return P.Preisladen(P.PreisRollen(**rollen), P.PreisEinstellungen(**kw))


def takt(k: P.Preisladen, w: Welt) -> list:
    """Ein Lauf; Aufrufe wirken auf die Welt (wie Home Assistant)."""
    schritte = []
    for s in k.lauf(w, A.Ausloeser("takt")):
        schritte.append(s)
        if isinstance(s, A.Aufruf):
            w.spur.append((w.now, s.dienst, s.entity_id, dict(s.daten)))
            d = s.daten
            if s.dienst == "text.set_value":
                w.set(s.entity_id, d["value"])
            elif s.dienst == "input_number.set_value":
                w.set(s.entity_id, float(d["value"]))
            elif s.dienst == "input_datetime.set_datetime":
                w.set(s.entity_id, datetime.fromtimestamp(d["timestamp"], TZ).strftime("%Y-%m-%d %H:%M:%S"),
                      {"timestamp": d["timestamp"]})
            elif s.dienst in ("input_boolean.turn_on", "input_boolean.turn_off"):
                w.set(s.entity_id, "on" if s.dienst.endswith("_on") else "off")
        elif isinstance(s, A.Logbuch):
            w.log.append(s.text)
    return schritte


def merker(w: Welt) -> dict:
    return json.loads(w.st[E["merker"]] or "{}")


def bis_ende(k, w, ende: datetime, schritt_s: int = 60) -> None:
    while w.now < ende:
        w.now += timedelta(seconds=schritt_s)
        takt(k, w)


class PreislisteTest(unittest.TestCase):
    def test_eintraege_mit_ende(self):
        s = P.preisliste({"data": stunden_preise(ort(2026, 12, 14, 0), [0.2, 0.1])}, None, ort(2026, 12, 14, 1))
        self.assertEqual([(x.a, x.e, x.p) for x in s], [(int(ort(2026, 12, 14, 0).timestamp()),
                                                          int(ort(2026, 12, 14, 1).timestamp()), 0.2),
                                                         (int(ort(2026, 12, 14, 1).timestamp()),
                                                          int(ort(2026, 12, 14, 2).timestamp()), 0.1)])

    def test_ohne_ende_bis_zum_naechsten_und_letzter_gleich_lang(self):
        roh = [{"start": ort(2026, 12, 14, 0, 0), "value": 1}, {"start": ort(2026, 12, 14, 0, 15), "value": 2}]
        s = P.preisliste({"raw_today": roh}, None, ort(2026, 12, 14, 1))
        self.assertEqual([x.e - x.a for x in s], [900, 900])

    def test_zahlenliste_zeitumstellung(self):
        # 29.03.2026: 23 Stunden (Sommerzeit), Nord Pool liefert 23 Werte; 25.10.2026: 25 Werte
        s = P.preisliste({"today": list(range(23))}, None, ort(2026, 3, 29, 12))
        self.assertEqual(len(s), 23)
        self.assertEqual(s[2].a, int(ort(2026, 3, 29, 3).timestamp()))  # 02:00 gibt es nicht
        s = P.preisliste({"today": list(range(25))}, None, ort(2026, 10, 25, 12))
        self.assertEqual(len(s), 25)
        self.assertEqual(s[-1].e, int(ort(2026, 10, 26).timestamp()))

    def test_zahlenliste_viertelstunden_und_morgen(self):
        s = P.preisliste({"today": [1.0] * 96, "tomorrow": [2.0] * 96}, None, ort(2026, 12, 14, 12))
        self.assertEqual(len(s), 192)
        self.assertEqual({x.e - x.a for x in s}, {900})
        self.assertEqual(s[96].a, int(ort(2026, 12, 15).timestamp()))

    def test_leere_und_kaputte_eintraege(self):
        self.assertEqual(P.preisliste({"data": [{"start_time": "kaputt", "price_per_kwh": 1}, "x", None]}, None,
                                      ort(2026, 12, 14)), [])
        self.assertEqual(P.preisliste({"tomorrow": []}, None, ort(2026, 12, 14)), [])
        self.assertEqual(P.preisliste({}, None, ort(2026, 12, 14)), [])

    def test_eingestelltes_attribut(self):
        attrs = {"meine": stunden_preise(ort(2026, 12, 14), [0.3]), "data": stunden_preise(ort(2026, 12, 14), [0.1])}
        self.assertEqual(P.preisliste(attrs, "meine", ort(2026, 12, 14))[0].p, 0.3)


def ts(*a) -> int:
    return int(ort(*a).timestamp())


class FormateTest(unittest.TestCase):
    """Formate wie im Quelltext der Integrationen (geprüft 14.12.2026, Fundstellen im Backlog Z-047). Abends um 20:00,
    morgen noch nicht veröffentlicht bzw. schon da. Je Format auch: findet die Blocksuche einen Block?"""

    J = ort(2026, 12, 14, 20)

    def block(self, s, von, bis, h):
        return P.guenstigster_block(s, ts(*von), ts(*bis), int(h * 3600))

    def test_nord_pool_hacs(self):
        # raw_today/raw_tomorrow: start/end als datetime (Ortszeit), value; 96 Viertelstunden; morgen vor 13 Uhr: []
        roh = [{"start": ort(2026, 12, 14) + timedelta(minutes=15 * i), "end": ort(2026, 12, 14) + timedelta(minutes=15 * i + 15),
                "value": 0.1} for i in range(96)]
        attrs = {"today": [0.1] * 96, "tomorrow": [], "raw_today": roh, "raw_tomorrow": [], "tomorrow_valid": False}
        s = P.preisliste(attrs, None, self.J)
        self.assertEqual((len(s), s[-1].e), (96, ts(2026, 12, 15)))
        attrs["raw_tomorrow"] = [{**x, "start": x["start"] + timedelta(days=1), "end": x["end"] + timedelta(days=1),
                                  "value": 0.05 if 2 <= x["start"].hour < 5 else 0.1} for x in roh]
        s = P.preisliste(attrs, None, self.J)
        self.assertEqual(len(s), 192)
        b = self.block(s, (2026, 12, 14, 22), (2026, 12, 15, 6), 3)
        self.assertEqual((b.a, b.e, b.p), (ts(2026, 12, 15, 2), ts(2026, 12, 15, 5), 0.05))

    def test_epex_spot(self):
        # data: start_time/end_time als ISO-Text, price_per_kwh
        s = P.preisliste({"data": stunden_preise(ort(2026, 12, 14), [0.1] * 25 + [0.04] * 3 + [0.1] * 20), "price_per_kwh": 0.1},
                         None, self.J)
        self.assertEqual((len(s), s[0].a, s[-1].e), (48, ts(2026, 12, 14), ts(2026, 12, 16)))
        b = self.block(s, (2026, 12, 14, 22), (2026, 12, 15, 6), 3)
        self.assertEqual((b.a, b.e, b.p), (ts(2026, 12, 15, 1), ts(2026, 12, 15, 4), 0.04))

    def test_epex_spot_zusammengefasst(self):
        # gleiche Preise zu einem langen Abschnitt zusammengefasst (Awattar, smartENERGY): 01–05 Uhr ein Abschnitt
        roh = [{"start_time": ort(2026, 12, 14, 22).isoformat(), "end_time": ort(2026, 12, 15, 1).isoformat(), "price_per_kwh": 0.2},
               {"start_time": ort(2026, 12, 15, 1).isoformat(), "end_time": ort(2026, 12, 15, 5).isoformat(), "price_per_kwh": 0.08},
               {"start_time": ort(2026, 12, 15, 5).isoformat(), "end_time": ort(2026, 12, 15, 8).isoformat(), "price_per_kwh": 0.25}]
        s = P.preisliste({"data": roh}, None, self.J)
        b = P.guenstigster_block(s, ts(2026, 12, 14, 22), ts(2026, 12, 15, 6), 3 * 3600)
        self.assertEqual((b.a, b.e, b.p), (ts(2026, 12, 15, 1), ts(2026, 12, 15, 4), 0.08))
        # Fenster endet mitten im langen Abschnitt: Block passt trotzdem hinein
        b = P.guenstigster_block(s, ts(2026, 12, 14, 22), ts(2026, 12, 15, 4, 30), 3 * 3600)
        self.assertEqual((b.a, b.e), (ts(2026, 12, 15, 1), ts(2026, 12, 15, 4)))

    def test_entsoe(self):
        # prices_today/prices_tomorrow: time als str(datetime) – mit Leerzeichen –, price, ohne Ende; morgen: []
        heute = [{"time": str(ort(2026, 12, 14, h)), "price": round(0.1 + h / 100, 2)} for h in range(24)]
        s = P.preisliste({"prices_today": heute, "prices_tomorrow": [], "prices": heute}, None, self.J)
        self.assertEqual((len(s), s[0].a, s[-1].e, s[5].p), (24, ts(2026, 12, 14), ts(2026, 12, 15), 0.15))
        b = self.block(s, (2026, 12, 14, 20), (2026, 12, 15, 6), 2)
        self.assertEqual((b.a, b.e), (ts(2026, 12, 14, 20), ts(2026, 12, 14, 22)))  # morgen fehlt: nur bis Mitternacht

    def test_energi_data_service(self):
        # raw_today: hour (datetime) und price; morgen vor der Veröffentlichung: None
        roh = [{"hour": ort(2026, 12, 14, h), "price": 1.5} for h in range(24)]
        s = P.preisliste({"today": [9.9] * 24, "tomorrow": None, "raw_today": roh, "raw_tomorrow": None}, None, self.J)
        self.assertEqual((len(s), {x.p for x in s}), (24, {1.5}))
        self.assertEqual(self.block(s, (2026, 12, 14, 21), (2026, 12, 15, 6), 3).a, ts(2026, 12, 14, 21))

    def test_amber(self):
        # forecasts: start_time/end_time (UTC), per_kwh vor spot_per_kwh, dazu date und duration
        # aufeinander folgende halbe Stunden: Beginn jeweils 1 s nach dem Ende davor
        a0 = datetime(2026, 12, 14, 19, tzinfo=ZoneInfo("UTC"))
        roh = [{"duration": 30, "date": "2026-12-15", "per_kwh": 0.1 if i in (2, 3) else 0.3, "spot_per_kwh": 0.1,
                "start_time": (a0 + timedelta(minutes=30 * i, seconds=1)).isoformat(),
                "end_time": (a0 + timedelta(minutes=30 * i + 30)).isoformat()} for i in range(8)]
        s = P.preisliste({"forecasts": roh, "channel_type": "general"}, None, self.J)
        self.assertEqual((len(s), s[0].p, s[0].e - s[0].a), (8, 0.3, 1799))
        b = self.block(s, (2026, 12, 14, 20), (2026, 12, 15, 0), 1)
        self.assertEqual((b.a, b.p), (int((a0 + timedelta(hours=1, seconds=1)).timestamp()), 0.1))

    def test_octopus(self):
        # Ereignis-Entität …_next_day_rates: rates mit start/end (datetime), value_inc_vat; halbe Stunden
        roh = [{"start": ort(2026, 12, 15) + timedelta(minutes=30 * i), "end": ort(2026, 12, 15) + timedelta(minutes=30 * i + 30),
                "value_inc_vat": 0.2, "is_capped": False} for i in range(48)]
        s = P.preisliste({"rates": roh, "min_rate": 0.2}, None, self.J)
        self.assertEqual(len(s), 48)
        self.assertEqual(self.block(s, (2026, 12, 15, 0), (2026, 12, 15, 7), 3).a, ts(2026, 12, 15))

    def test_frank_energie(self):
        # prices: from/till (datetime), price; morgen fehlt bzw. Fehler: Einträge ohne Zeit
        roh = [{"from": ort(2026, 12, 14, h), "till": ort(2026, 12, 14, h + 1), "price": 0.25} for h in range(23)]
        s = P.preisliste({"prices": roh, "tomorrow_prices": [{"message": "No prices for tomorrow."}]}, None, self.J)
        self.assertEqual(len(s), 23)
        self.assertEqual(self.block(s, (2026, 12, 14, 20), (2026, 12, 15, 6), 3).e, ts(2026, 12, 14, 23))
        self.assertEqual(P.preisliste({"prices": [{"error": "x"}]}, None, self.J), [])

    def test_tibber_hacs_diagramm(self):
        # Diagramm-Entität von tibber_prices: data mit start_time und price_per_kwh, ohne Ende
        roh = [{"start_time": (ort(2026, 12, 14, 20) + timedelta(minutes=15 * i)).isoformat(), "price_per_kwh": 0.2} for i in range(8)]
        s = P.preisliste({"data": roh}, None, self.J)
        self.assertEqual((len(s), {x.e - x.a for x in s}), (8, {900}))
        self.assertEqual(self.block(s, (2026, 12, 14, 20), (2026, 12, 15, 6), 1).a, ts(2026, 12, 14, 20))

    def test_awattar_roh_mit_attribut(self):
        # Rohdaten der aWATTar-API (z. B. per REST-Sensor): Millisekunden, marketprice – Attribut eingestellt
        roh = [{"start_timestamp": ts(2026, 12, 14, h) * 1000, "end_timestamp": ts(2026, 12, 14, h + 1) * 1000,
                "marketprice": 95.5, "unit": "Eur/MWh"} for h in range(20, 23)]
        s = P.preisliste({"data": roh}, "data", self.J)
        self.assertEqual((len(s), s[0].a, s[0].p), (3, ts(2026, 12, 14, 20), 95.5))
        self.assertEqual(self.block(s, (2026, 12, 14, 20), (2026, 12, 15, 6), 3).e, ts(2026, 12, 14, 23))

    def test_forecast_nur_mit_attribut(self):
        # „forecast“ wird nicht von selbst gelesen (Energi Data Service: Vorhersage; Zonneplan: 10⁻⁷ €)
        roh = [{"start_date": ort(2026, 12, 14, h), "electricity_price": 2500000} for h in range(20, 24)]
        self.assertEqual(P.preisliste({"forecast": roh}, None, self.J), [])
        self.assertEqual(len(P.preisliste({"forecast": roh}, "forecast", self.J)), 4)


class BlockTest(unittest.TestCase):
    def setUp(self):
        self.s = P.preisliste({"data": stunden_preise(ort(2026, 12, 14, 18), NACHT)}, None, ort(2026, 12, 14, 18))
        self.von, self.bis = int(ort(2026, 12, 14, 22).timestamp()), int(ort(2026, 12, 15, 6).timestamp())

    def test_guenstigster_block(self):
        b = P.guenstigster_block(self.s, self.von, self.bis, 3 * 3600)
        self.assertEqual((b.a, b.e), (int(ort(2026, 12, 15, 1).timestamp()), int(ort(2026, 12, 15, 4).timestamp())))
        self.assertAlmostEqual(b.p, (0.09 + 0.08 + 0.08) / 3)

    def test_gesperrt(self):
        sperre = [(int(ort(2026, 12, 15, 2).timestamp()), int(ort(2026, 12, 15, 3).timestamp()))]
        b = P.guenstigster_block(self.s, self.von, self.bis, 2 * 3600, sperre)
        self.assertEqual(b.a, int(ort(2026, 12, 15, 3).timestamp()))

    def test_fenster_zu_kurz(self):
        self.assertIsNone(P.guenstigster_block(self.s, self.von, self.von + 2 * 3600, 3 * 3600))

    def test_luecke(self):
        ohne = [x for x in self.s if x.a != int(ort(2026, 12, 15, 2).timestamp())]
        b = P.guenstigster_block(ohne, self.von, self.bis, 3 * 3600)
        self.assertTrue(b.e <= int(ort(2026, 12, 15, 2).timestamp()) or b.a >= int(ort(2026, 12, 15, 3).timestamp()))

    def test_langer_slot_begann_vor_dem_planen(self):
        # 20:00–03:00 billig (zusammengefasst), geplant um 22:00:50: zählt ab jetzt, nicht übersprungen
        s = [P.Slot(ts(2026, 12, 14, 20), ts(2026, 12, 15, 3), 0.08), P.Slot(ts(2026, 12, 15, 3), ts(2026, 12, 15, 6), 0.25)]
        von = ts(2026, 12, 14, 22, 0, 50)
        b = P.guenstigster_block(s, von, ts(2026, 12, 15, 6), 3 * 3600)
        self.assertEqual((b.a, b.e, b.p), (von, von + 3 * 3600, 0.08))

    def test_mittel_danach_mit_rest_eines_langen_slots(self):
        # Block endet im langen Slot: sein Rest zählt zum Mittel danach
        w = Welt(ort(2026, 12, 14, 22, 0, 50))
        standard(w)
        roh = [{"start_time": ort(2026, 12, 14, 22).isoformat(), "end_time": ort(2026, 12, 15, 1).isoformat(), "price_per_kwh": 0.3},
               {"start_time": ort(2026, 12, 15, 1).isoformat(), "end_time": ort(2026, 12, 15, 7).isoformat(), "price_per_kwh": 0.1},
               {"start_time": ort(2026, 12, 15, 7).isoformat(), "end_time": ort(2026, 12, 15, 10).isoformat(), "price_per_kwh": 0.4}]
        w.set(E["preis"], 0.3, {"unit_of_measurement": "EUR/kWh", "data": roh})
        takt(kern(), w)
        # danach: 04–07 zu 0,1 und 07–10 zu 0,4 → Mittel 0,25; Block 0,1 → 60 % darunter
        self.assertEqual(w.log, ["plant 01:00–04:00: lädt bis 80 % (Ø 0,100 EUR/kWh, 60 % unter dem Mittel danach; "
                                 "Prognose 4,2 kWh)"])

    def test_viertelstunden(self):
        s = P.preisliste({"data": stunden_preise(ort(2026, 12, 14, 22), [0.2] * 8 + [0.1] * 12 + [0.2] * 12, 15)},
                         None, ort(2026, 12, 14, 22))
        b = P.guenstigster_block(s, self.von, self.bis, 3 * 3600)
        self.assertEqual((b.a, b.e), (int(ort(2026, 12, 15, 0).timestamp()), int(ort(2026, 12, 15, 3).timestamp())))


class AblaufTest(unittest.TestCase):
    def setUp(self):
        self.w = Welt(ort(2026, 12, 14, 22, 0, 50))
        standard(self.w)

    def test_plant_einmal_je_fenster(self):
        k = kern()
        takt(k, self.w)
        m = merker(self.w)
        self.assertEqual(m["s"], "plan")
        self.assertEqual((m["a"], m["e"]), (int(ort(2026, 12, 15, 1).timestamp()), int(ort(2026, 12, 15, 4).timestamp())))
        self.assertEqual(self.w.log, ["plant 01:00–04:00: lädt bis 80 % (Ø 0,083 EUR/kWh, 68 % unter dem Mittel danach; "
                                      "Prognose 4,2 kWh)"])
        self.w.now += timedelta(minutes=1)
        self.w.set(E["prognose_morgen"], 30)  # spätere Änderung kippt den Plan nicht
        takt(k, self.w)
        self.assertEqual(len(self.w.log), 1)
        self.assertEqual(merker(self.w)["s"], "plan")

    def test_startet_und_beendet_mit_ziel_zurueck(self):
        k = kern()
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 0, 50))
        m = merker(self.w)
        self.assertEqual(m["s"], "an")
        self.assertEqual(self.w.st[E["halten"]], "on")
        self.assertEqual(self.w.st[E["ziel"]], "80.0")
        self.assertEqual(self.w.attrs[E["bis"]]["timestamp"], int(ort(2026, 12, 15, 4).timestamp()))
        self.assertEqual(self.w.log[-1], "startet: lädt bis 80 % bis 04:00 (Ladestand 35 %)")
        # Laden & Halten endet um 04:00 selbst
        bis_ende(k, self.w, ort(2026, 12, 15, 4, 0, 5))
        self.w.set(E["halten"], "off")
        bis_ende(k, self.w, ort(2026, 12, 15, 4, 2))
        self.assertEqual(merker(self.w)["s"], "fertig")
        self.assertEqual(self.w.st[E["ziel"]], "50.0")
        self.assertEqual(self.w.log[-1], "beendet · Ziel wieder 50 %")
        anzahl = len(self.w.log)
        bis_ende(k, self.w, ort(2026, 12, 15, 9))
        self.assertEqual(len(self.w.log), anzahl)

    def test_vollladen_beginnt_am_blockende(self):
        """Z-051: Das Ziel gehört dem Vollladen, bis „Automatik“ seit 30 s wieder steht."""
        for ziel in (100, 90):
            with self.subTest(ziel=ziel):
                w = Welt(ort(2026, 12, 14, 22, 0, 50))
                standard(w)
                k = kern(ziel=ziel)
                takt(k, w)
                bis_ende(k, w, ort(2026, 12, 15, 4, 0, 0), 10)
                self.assertEqual(merker(w)["s"], "an")
                w.set(E["halten"], "off")  # 04:00: Laden & Halten endet, das Vollladen übernimmt
                w.set(E["ziel"], 100)
                w.set(E["modus"], "Laden aus Netz")
                bis_ende(k, w, ort(2026, 12, 15, 5, 30), 10)
                self.assertEqual((w.st[E["ziel"]], merker(w)["s"]), ("100", "an"))
                w.set(E["modus"], "unavailable")  # kurz nicht lesbar: weiter warten
                bis_ende(k, w, ort(2026, 12, 15, 5, 32), 10)
                self.assertEqual(merker(w)["s"], "an")
                w.set(E["modus"], "Automatik")
                bis_ende(k, w, w.now + timedelta(seconds=20), 10)
                self.assertEqual(merker(w)["s"], "an")
                w.set(E["ziel"], ziel)  # das Vollladen stellt sein gemerktes Ziel zurück
                bis_ende(k, w, w.now + timedelta(seconds=10), 10)
                self.assertEqual((w.st[E["ziel"]], merker(w)["s"]), ("50.0", "fertig"))
                self.assertEqual(w.log[-1], "beendet · Ziel wieder 50 %")

    def test_ziel_von_hand_geaendert_bleibt(self):
        k = kern()
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 0, 50))
        self.w.set(E["ziel"], 90)
        self.w.set(E["halten"], "off")
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 2))
        self.assertEqual(self.w.st[E["ziel"]], "90")
        self.assertEqual(self.w.log[-1], "beendet")

    def test_naechste_nacht_neu(self):
        k = kern()
        takt(k, self.w)
        self.w.now = ort(2026, 12, 15, 22, 0, 50)
        standard(self.w, preise=[0.3] * 52)
        self.w.set(E["merker"], json.dumps({"f": int(ort(2026, 12, 14, 22).timestamp()), "s": "fertig"}))
        takt(k, self.w)
        self.assertEqual(merker(self.w)["f"], int(ort(2026, 12, 15, 22).timestamp()))

    def test_gruende_beim_planen(self):
        faelle = [
            (dict(prog_morgen=12.5), {}, "setzt aus: Prognose 12,5 kWh (lädt erst unter 10 kWh)", "sonnig"),
            (dict(preise=[0.2] * 30), {}, "setzt aus: günstigster Block Ø 0,200 EUR/kWh, nur 0 % unter dem Mittel "
                                          "danach (0,200 EUR/kWh; nötig 20 %)", "abstand"),
            (dict(), dict(preis_max=0.05), "setzt aus: günstigster Block Ø 0,083 EUR/kWh, über dem höchsten Preis "
                                           "0,050 EUR/kWh", "teuer"),
            (dict(), dict(stunden=12), "setzt aus: keine 12 h am Stück mit Preisen im Fenster", "luecke"),
        ]
        for welt_kw, kern_kw, text, w_grund in faelle:
            with self.subTest(w_grund):
                w = Welt(ort(2026, 12, 14, 22, 0, 50))
                standard(w, **welt_kw)
                takt(kern(**kern_kw), w)
                self.assertEqual(w.log, [text])
                self.assertEqual(merker(w)["s"], "aus")
                self.assertEqual(merker(w)["w"], w_grund)

    def test_keine_preisliste_und_keine_prognose(self):
        self.w.attrs[E["preis"]] = {"unit_of_measurement": "EUR/kWh"}
        takt(kern(), self.w)
        self.assertEqual(self.w.log, ["setzt aus: keine Preisliste am Preis-Sensor"])
        w = Welt(ort(2026, 12, 14, 22, 0, 50))
        standard(w)
        w.set(E["prognose_morgen"], "unavailable")
        takt(kern(), w)
        self.assertEqual(w.log, ["setzt aus: keine PV-Prognose für morgen"])

    def test_vergleich_fehlt(self):
        standard(self.w, preise=NACHT[:10])  # nur bis 04:00 = Blockende
        takt(kern(), self.w)
        self.assertEqual(self.w.log, ["setzt aus: keine Preise nach dem Block zum Vergleich"])

    def test_vollladen_faellig(self):
        self.w.set(E["voll_zuletzt"], "2026-11-20 14:00:00", {"timestamp": ort(2026, 11, 20, 14).timestamp()})
        takt(kern(), self.w)
        self.assertEqual(self.w.log, ["setzt aus: Vollladen ist in dieser Nacht fällig"])
        w = Welt(ort(2026, 12, 14, 22, 0, 50))  # Vollladen nur erinnern: kein Grund
        standard(w)
        w.set(E["voll_zuletzt"], "2026-11-20 14:00:00", {"timestamp": ort(2026, 11, 20, 14).timestamp()})
        w.set(E["voll_stufe"], "Nur erinnern")
        takt(kern(), w)
        self.assertEqual(merker(w)["s"], "plan")

    def test_vollladen_ab_start_der_ladung(self):
        """1.x 1.70.1 / B-155: „fällig“ wie der Wächter – ab dem Start seiner letzten Ladung, 30 min Spielraum.

        1.x 1.71.1 / B-156: nach einem Fehlversuch nicht in der Sperre „Neuer Versuch“ (Feinwert n, sonst die Einstellung des
        Wächters), gerechnet zur Prüfzeit."""
        def lauf(zuletzt, merker, werte="{}", **e):
            w = Welt(ort(2026, 12, 14, 22, 0, 50))
            standard(w)
            w.set(E["voll_tage"], 1)
            w.set(E["voll_zuletzt"], zuletzt.strftime("%Y-%m-%d %H:%M:%S"), {"timestamp": zuletzt.timestamp()})
            w.set(E["voll_merker"], merker)
            w.set(E["voll_werte"], werte)
            takt(kern(**e), w)
            return w

        def t(*a):
            return json.dumps({"t": ort(*a).timestamp()})
        start = ort(2026, 12, 14, 1)  # der Wächter startete gestern zur Prüfzeit 01:00 und war um 04:00 voll
        fall = {"vom Wächter geladen": (ort(2026, 12, 14, 4), json.dumps({"t": start.timestamp()}), {}, True),
                "ohne Merker": (ort(2026, 12, 14, 4), "", {}, False),
                "Merker kaputt": (ort(2026, 12, 14, 4), "{kaputt", {}, False),
                "30 min Spielraum": (ort(2026, 12, 14, 1, 20), "", {}, True),
                "23 h 20 min": (ort(2026, 12, 14, 1, 40), "", {}, False),
                # B-156: Prüfzeit heute Nacht 15.12. 01:00
                "Fehlversuch gestern: Sperre 3 Tage": (ort(2026, 12, 13, 23), t(2026, 12, 14, 1), {}, False),
                "Fehlversuch vor genau 3 Tagen": (ort(2026, 12, 11, 23), t(2026, 12, 12, 1), {}, True),
                "Sperre endet 1 s nach der Prüfzeit": (ort(2026, 12, 11, 23), t(2026, 12, 12, 1, 0, 1), {}, False),
                "Feinwert n = 1": (ort(2026, 12, 13, 23), t(2026, 12, 14, 1), {"werte": '{"n":1}'}, True),
                "Feinwert n Unsinn → Einstellung": (ort(2026, 12, 11, 23), t(2026, 12, 12, 1), {"werte": '{"n":"x"}'}, True),
                "Einstellung des Wächters 5 Tage": (ort(2026, 12, 10, 23), t(2026, 12, 11, 1), {"neuer_versuch": 5}, False),
                "Feinwert n = 3 vor der Einstellung 5": (ort(2026, 12, 10, 23), t(2026, 12, 11, 1),
                                                         {"werte": '{"n":3}', "neuer_versuch": 5}, True)}
        for name, (zuletzt, m, x, faellig) in fall.items():
            with self.subTest(name):
                w = lauf(zuletzt, m, **x)
                if faellig:
                    self.assertEqual(w.log, ["setzt aus: Vollladen ist in dieser Nacht fällig"])
                else:
                    self.assertEqual(merker(w)["s"], "plan")

    def test_zeitplan_weichen(self):
        self.w.set(E["zp_stufe"], "Aktiv")
        self.w.set(E["zp_plan"], "02:00-03:00 - 1234567")
        takt(kern(), self.w)
        m = merker(self.w)
        self.assertTrue(m["e"] <= int(ort(2026, 12, 15, 2).timestamp()) or m["a"] >= int(ort(2026, 12, 15, 3).timestamp()))
        w = Welt(ort(2026, 12, 14, 22, 0, 50))  # Zeitplan belegt die ganze Nacht
        standard(w)
        w.set(E["zp_stufe"], "Aktiv")
        w.set(E["zp_plan"], "22:00-06:00 60 1234567")
        takt(kern(), w)
        self.assertEqual(w.log, ["setzt aus: Zeitplan belegt die günstigen Stunden"])
        w = Welt(ort(2026, 12, 14, 22, 0, 50))  # Wochentag passt nicht (14.12. = Montag)
        standard(w)
        w.set(E["zp_stufe"], "Aktiv")
        w.set(E["zp_plan"], "22:00-06:00 60 67")
        takt(kern(), w)
        self.assertEqual(merker(w)["s"], "plan")

    def test_gruende_beim_start(self):
        faelle = [
            ("halten", lambda w: w.set(E["halten"], "on"), "setzt aus: Laden & Halten läuft schon"),
            ("modus", lambda w: w.set(E["modus"], "Manuell"), "setzt aus: Akku-Modus ist „Manuell“"),
            ("notstrom", lambda w: w.set("sensor.netzstatus", "off_grid"), "setzt aus: Stromausfall erkannt"),
            ("kalib", lambda w: w.set(E["kalib"], "on"), "setzt aus: die Kalibrierhilfe greift ein"),
            ("erreicht", lambda w: w.set(E["soc"], 79.6), "setzt aus: Ladestand schon 79,6 %"),
        ]
        for name, vorher, text in faelle:
            with self.subTest(name):
                w = Welt(ort(2026, 12, 14, 22, 0, 50))
                standard(w)
                k = kern()
                takt(k, w)
                bis_ende(k, w, ort(2026, 12, 15, 0, 59, 50))
                vorher(w)
                bis_ende(k, w, ort(2026, 12, 15, 1, 0, 50))
                self.assertEqual(w.log[-1], text)
                self.assertEqual(merker(w)["s"], "aus")
                self.assertNotIn("input_boolean.turn_on", [s[1] for s in w.spur])

    def test_wartet_aufs_aufraeumen(self):
        k = kern()
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 15, 0, 59, 50))
        self.w.set(E["vorher"], 30)
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 5, 50))
        self.assertEqual(merker(self.w)["s"], "plan")
        self.w.set(E["vorher"], 0)
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 6, 50))
        self.assertEqual(merker(self.w)["s"], "an")

    def test_wartet_auf_die_entladesperre(self):
        """Sie hängt noch vom letzten Lauf: Laden & Halten lehnte den Start ab, und der ganze Block fiele aus (Z-150)."""
        k = kern()
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 15, 0, 59, 50))
        self.w.set(E["sperre"], "on")
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 5, 50))
        self.assertEqual(merker(self.w)["s"], "plan")
        self.w.set(E["sperre"], "off")
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 6, 50))
        self.assertEqual(merker(self.w)["s"], "an")

    def test_beobachtet_alle_rollen(self):
        rollen = {x for v in E.values() for x in (v if isinstance(v, tuple) else (v,))}
        self.assertEqual(set(kern().beobachtet()), rollen)

    def test_entladesperre_bleibt(self):
        """Sie geht nie weg: am Ende aussetzen statt für immer warten. Und läuft Laden & Halten gerade damit, ist das der Grund."""
        for halten, bis, text in (("off", ort(2026, 12, 15, 3, 50, 50), "setzt aus: weniger als 15 Minuten übrig"),
                                  ("on", ort(2026, 12, 15, 1, 0, 50), "setzt aus: Laden & Halten läuft schon")):
            with self.subTest(halten):
                w = Welt(ort(2026, 12, 14, 22, 0, 50))
                standard(w)
                k = kern()
                takt(k, w)
                bis_ende(k, w, ort(2026, 12, 15, 0, 59, 50))
                w.set(E["sperre"], "on")
                w.set(E["halten"], halten)
                bis_ende(k, w, bis)
                self.assertEqual((w.log[-1], merker(w)["s"]), (text, "aus"))

    def test_zu_spaet(self):
        k = kern()
        takt(k, self.w)
        self.w.now = ort(2026, 12, 15, 3, 50, 50)  # HA war aus
        takt(k, self.w)
        self.assertEqual(self.w.log[-1], "setzt aus: weniger als 15 Minuten übrig")

    def test_freigabe_wenn_halten_weiterlaeuft(self):
        k = kern()
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 0, 50))
        self.w.set(E["bis"], "x", {"timestamp": int(ort(2026, 12, 15, 4).timestamp())})
        bis_ende(k, self.w, ort(2026, 12, 15, 4, 12))
        self.assertIn("Achtung: Laden & Halten hat am Blockende nicht beendet", self.w.log)
        self.assertEqual(merker(self.w)["s"], "fertig")
        self.assertEqual(self.w.st[E["ziel"]], "80.0")

    def test_beobachten_texte(self):
        k = kern(beobachten=True)
        takt(k, self.w)
        self.assertTrue(self.w.log[0].startswith("Nur beobachten – plant 01:00–04:00"))
        bis_ende(k, self.w, ort(2026, 12, 15, 1, 0, 50))
        self.assertEqual(self.w.log[-1], "Nur beobachten – würde starten: lädt bis 80 % bis 04:00 (Ladestand 35 %)")
        # Laden & Halten läuft im Probelauf nicht: 30 s nach dem Blockende „beendet“, keine „Achtung“-Zeile
        bis_ende(k, self.w, ort(2026, 12, 15, 4, 20))
        self.assertEqual(self.w.log[-1], "Nur beobachten – beendet · Ziel wieder 50 %")
        self.assertFalse(any("Achtung" in x or "läuft nach dem Blockende" in x for x in self.w.log), self.w.log)
        self.assertEqual(merker(self.w)["s"], "fertig")
        self.assertEqual(self.w.st[E["halten"]], "off")  # im Schatten wieder aus
        # zweite beobachtete Nacht: wieder geplant und „würde starten“, nicht „Laden & Halten läuft schon“
        self.w.now = ort(2026, 12, 15, 22, 0, 50)
        self.w.set(E["preis"], 0.25, {"unit_of_measurement": "EUR/kWh", "data": stunden_preise(ort(2026, 12, 15, 18), NACHT)})
        n = len(self.w.log)
        takt(k, self.w)
        bis_ende(k, self.w, ort(2026, 12, 16, 1, 0, 50))
        self.assertEqual(self.w.log[n:], ["Nur beobachten – plant 01:00–04:00: lädt bis 80 % (Ø 0,083 EUR/kWh, 68 % unter "
                                          "dem Mittel danach; Prognose 4,2 kWh)",
                                          "Nur beobachten – würde starten: lädt bis 80 % bis 04:00 (Ladestand 35 %)"])

    def test_englisch(self):
        takt(kern(sprache="en"), self.w)
        self.assertEqual(self.w.log, ["plans 01:00–04:00: charges to 80 % (avg 0.083 EUR/kWh, 68 % below the average "
                                      "after; forecast 4.2 kWh)"])

    def test_akku_modus_englisch(self):
        """Der Helfer kennt den Akku-Modus nur auf Deutsch; der englische Text nennt ihn wie die Karte (1.x B-208)."""
        for sp, modus, text in (("en", "Laden aus Netz", "skips: battery mode is “Charge from grid”"),
                                ("en", "Entladen", "skips: battery mode is “Discharge”"),
                                ("en", "Manuell", "skips: battery mode is “Manuell”"),  # unbekannt: wie er ist
                                ("it", "Entladen", "skips: battery mode is “Discharge”"),  # Logbuch: nur Deutsch und Englisch
                                ("de", "Entladen", "setzt aus: Akku-Modus ist „Entladen“")):
            with self.subTest(sprache=sp, modus=modus):
                w = Welt(ort(2026, 12, 14, 22, 0, 50))
                standard(w)
                k = kern(sprache=sp)
                takt(k, w)
                bis_ende(k, w, ort(2026, 12, 15, 0, 59, 50))
                w.set(E["modus"], modus)
                bis_ende(k, w, ort(2026, 12, 15, 1, 0, 50))
                self.assertEqual(w.log[-1], text)
                self.assertEqual((merker(w)["s"], merker(w)["w"]), ("aus", "modus"))

    def test_prognose_heute_von_gestern_wartet(self):
        w = Welt(ort(2026, 12, 15, 0, 0, 50))
        standard(w)
        w.reported[E["prognose_heute"]] = ort(2026, 12, 14, 23, 30)
        k = kern(von="00:00", bis="06:00")
        takt(k, w)
        self.assertEqual(w.log, [])
        w.now = ort(2026, 12, 15, 0, 20, 50)
        w.set(E["prognose_heute"], 2.5)  # neu gemeldet
        takt(k, w)
        self.assertEqual(merker(w)["s"], "plan")
        w2 = Welt(ort(2026, 12, 15, 0, 0, 50))
        standard(w2)
        w2.reported[E["prognose_heute"]] = ort(2026, 12, 14, 23, 30)
        w2.now = ort(2026, 12, 15, 1, 0, 50)
        takt(kern(von="00:00", bis="06:00"), w2)
        self.assertEqual(w2.log, ["setzt aus: PV-Prognose noch von gestern"])

    def test_merker_nicht_da(self):
        del self.w.st[E["merker"]]
        self.assertEqual(takt(kern(), self.w), [])
        self.w.set(E["merker"], "unavailable")
        self.assertEqual(takt(kern(), self.w), [])

    def test_ausserhalb_des_fensters_nichts(self):
        self.w.now = ort(2026, 12, 14, 12)
        self.assertEqual(takt(kern(), self.w), [])


if __name__ == "__main__":
    unittest.main()
