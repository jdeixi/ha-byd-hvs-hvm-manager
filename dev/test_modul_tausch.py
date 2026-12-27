"""„Modul getauscht am“ und die Einheit der Leistung mit dem echten Kern von Home Assistant (1.x Begleit-Integration 1.6.0): was die Option auslöst,
Mitternacht in Ortszeit, Attribute der Sensoren, Umzug von 1.x, Startwerte der Tageslogs in W. Ohne Anlage, wenige Sekunden. Im HA-Image:

    docker run --rm --network none -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_modul_tausch.py

Die Rechnung selbst prüfen tests/test_modul_tausch.py und tests/test_leistung_einheit.py, Dialog und Diagnose dev/test_einrichten.mjs.
"""
import asyncio
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant import bootstrap, loader  # noqa: E402
from homeassistant.config_entries import ConfigEntries  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

import custom_components.byd_hvs_manager as B  # noqa: E402
from custom_components.byd_hvs_manager import sensor, umzug  # noqa: E402

OPT = "modul_getauscht_am"
ENDE = date(2026, 12, 20)
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" and not ok else ""))


def index(ordner, wechsel):
    """40 Tage Tagesarchiv; bis ``wechsel`` Tage vor dem Ende ist Modul 1 das schwächste, danach Modul 3."""
    tage = []
    for i in range(39, -1, -1):
        alt = i >= wechsel
        tage.append({"day": (ENDE - timedelta(days=i)).isoformat(), "msoc": 8, "ml": [[-40, 0, -12] if alt else [0, 0, -12]],
                     "bm": [[10, 20, 30]] if alt else [[30, 20, 10]]})
    (ordner / "archiv").mkdir(exist_ok=True)
    (ordner / "archiv" / "index.json").write_text(json.dumps(tage), encoding="utf-8")


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        ordner = Path(tmp)
        h = HomeAssistant(tmp)
        loader.async_setup(h)
        h.config_entries = ConfigEntries(h, {})
        await bootstrap.async_load_base_functionality(h)
        await h.config.async_set_time_zone("Europe/Vienna")
        entry = SimpleNamespace(options={}, data={}, entry_id="t", runtime_data=None)

        # 1) Frühwarnung und Ausgleich
        index(ordner, 3)
        hl = B.Health(h, entry, ordner)
        gemeldet = []
        hl.add_listener(lambda: gemeldet.append(1))
        await hl.async_refresh()
        check("ohne Datum: das alte Modul 1 zählt mit", hl.weakest["modul"] == 1 and hl.balancing["modul"] == 1, (hl.weakest, hl.balancing))
        n = len(gemeldet)
        await hl.async_refresh()
        check("nichts geändert: nicht noch einmal gelesen", len(gemeldet) == n)
        entry.options = {OPT: (ENDE - timedelta(days=3)).isoformat()}
        await hl.async_refresh()
        check("Datum gesetzt, Datei gleich: sofort neu gerechnet und gemeldet", len(gemeldet) == n + 1)
        check("Schwächstes Modul und Ausgleich nur aus den Tagen danach", (hl.weakest["modul"], hl.weakest["tage"]) == (3, 3)
              and (hl.balancing["modul"], hl.balancing["tage_30"]) == (3, [3]), (hl.weakest, hl.balancing))
        check("das Tagesarchiv selbst bleibt vollständig", hl.info["tage"] == 40, hl.info)
        entry.options = {OPT: ENDE.isoformat()}
        await hl.async_refresh()
        check("noch kein Tag danach: kein Wert, kein Fehler", hl.weakest is None and hl.balancing is None and hl.info["tage"] == 40)
        for weg in ({}, {OPT: ""}, {OPT: "gestern"}):
            entry.options = weg
            await hl.async_refresh()
            check(f"Option {weg}: wie ohne", hl.weakest is not None and hl.weakest["modul"] == 1, hl.weakest)

        # 2) Rückstand je Modul: Tag und Mitternacht danach in Ortszeit
        ms = B.ModulSoc(h, entry)
        check("ohne Datum: kein Tausch", ms.tausch is None and ms.tausch_geaendert() is False)
        for tag, soll in (("2026-12-10", "2026-12-10T23:00"), ("2026-07-01", "2026-07-01T22:00"), ("2026-10-24", "2026-10-24T22:00"),
                          ("2026-10-25", "2026-10-25T23:00"), ("2026-12-31", "2026-12-31T23:00")):
            entry.options = {OPT: tag}
            t = ms.tausch
            ist = datetime.fromtimestamp(t[1], timezone.utc).strftime("%Y-%m-%dT%H:%M")
            check(f"{tag}: zählt ab Mitternacht danach in Ortszeit", (t[0], ist) == (tag, soll), (t[0], ist))
        check("Änderung wird einmal gemeldet", [ms.tausch_geaendert(), ms.tausch_geaendert()] == [True, False])
        check("Sensor nicht aktiviert: kein Lauf", ms.aktiv() is False)

        # 3) Sensoren
        entry.runtime_data = SimpleNamespace(health=hl, modul_soc=ms)
        ms.data = {"tuerme": []}
        for klasse in (sensor.WeakestModuleSensor, sensor.BalancingGainSensor, sensor.ModuleLagSensor):
            s = klasse(entry)
            s.hass = h
            entry.options = {}
            try:
                ohne = s.extra_state_attributes or {}
                entry.options = {OPT: "2026-12-10"}
                mit = s.extra_state_attributes or {}
            except Exception as err:  # noqa: BLE001
                check(f"{klasse.__name__}: Attribute", False, repr(err))
                continue
            check(f"{klasse.__name__}: Attribut nur mit Datum, sonst gleich", OPT not in ohne and len(ohne) > 2 and mit == {**ohne, OPT: "2026-12-10"}, (ohne, mit))
        s = sensor.CapacitySensor(entry)
        s.hass = h
        check("Nutzbare Kapazität: ohne das Attribut", OPT not in (s.extra_state_attributes or {}))

        # 4) Umzug von 1.x nimmt das Datum mit
        alt = SimpleNamespace(data={"akku_port": 8080}, options={"abfrage_s": 20, OPT: "2026-12-10"})
        check("Umzug von 1.x: das Datum kommt mit", umzug.einstellungen(alt).get(OPT) == "2026-12-10")

        # 5) Tageslogs: Startwert der Leistung in W
        entry.options = {}
        a = B.ArchivScheduler(h, entry, ordner, hl)
        for wert, einheit, soll in (("-1.5", "kW", "-1500.0"), ("207.40", "W", "207.40"), ("0.002", "MW", "2000.0"), ("unavailable", "kW", "unavailable")):
            h.states.async_set("sensor.byd_power", wert, {"unit_of_measurement": einheit})
            h.states.async_set("sensor.byd_current", "-3.0", {"unit_of_measurement": "A"})
            live = a._live()
            check(f"Leistung {wert} {einheit}: Startwert {soll}", live["sensor.byd_power"][0] == soll and live["sensor.byd_current"][0] == "-3.0", live)
        h.states.async_remove("sensor.byd_power")
        check("ohne Leistungssensor: kein Fehler", "sensor.byd_power" not in a._live())
        await h.async_stop(force=True)
    print(f"\n{gesamt - fehler} von {gesamt} bestanden")
    return 1 if fehler else 0


sys.exit(asyncio.run(main()))
