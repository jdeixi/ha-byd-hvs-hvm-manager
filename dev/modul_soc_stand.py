"""Erfundene Recorder-Daten für „Rückstand je Modul“ (modul_soc, B-096) – keine echten Messwerte.

Ein Turm, drei Module zu je 32 Zellen (wie eine HVS), Abfrage alle 10 s:

1. **Lernen** (20 min): Strom springt zwischen 0 und −3 A, Ladestand 50 %. Zellspannung = Ruhespannung + |I| × R.
   R je Zelle: Modul 1 und 2 1,0 mΩ, Modul 3 2,0 mΩ (ohne Berichtigung käme Modul 3 um 0,6 Ah zu früh an die Stufe).
2. **Pause** (10 min, 0 A) – damit Lernen und Laden zwei Ladeabschnitte sind.
3. **Laden** (2,5 h mit 3 A = 7,5 Ah): Ruhespannung steigt um 5 mV je Ah, von 3320 mV an. Modul 2 hat 0,5 Ah weniger
   als Modul 1, Modul 3 0,3 Ah mehr – erwarteter Rückstand gegen den Median: 0 / +0,5 / −0,3 Ah.
4. **Ruhe** (20 min, 0 A) – der Ladeabschnitt ist abgeschlossen.

Alles endet RUHE_BIS_JETZT_S vor ``jetzt``, also „gemessen“ (unter 24 h).

    python3 dev/modul_soc_stand.py <Komponentenordner> [jetzt]   → Inhalt für .storage/<domain>.modul_soc (JSON)

Für dev/test_karten.mjs (Zeile „Rückstand“ in Akku-Zellen) und tests/test_modul_soc.py.
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import types

TAKT_S = 10.0
MODULE = 3
ZELLEN = 32
R_MODUL = (1.0, 1.0, 2.0)  # mΩ je Zelle
VERSATZ_AH = (0.0, -0.5, 0.3)  # Ladung des Moduls gegenüber Modul 1 (− = weniger geladen)
ERWARTET_AH = (0.0, 0.5, -0.3)  # Rückstand gegen den Median der Module (+ = weniger geladen)
STROM_A = 3.0
LERNEN_S, PAUSE_S, LADEN_S, RUHE_S = 20 * 60, 10 * 60, 150 * 60, 20 * 60
RUHE_BIS_JETZT_S = 2 * 3600  # so lange vor „jetzt“ endet die Ruhe
U0, STEIGUNG = 3320.0, 5.0  # mV, mV je Ah
U_LERNEN = 3310.0  # Ruhespannung beim Lernen (unter allen Stufen)
SOC = 50


def kern(komponente: str | Path):
    """modul_soc (mit archiv_core) ohne Home Assistant laden: als Unterpaket eines Ersatzpakets – __init__.py der
    Integration läuft dabei nicht."""
    name = "fbm_kern"
    if f"{name}.modul_soc" in sys.modules:
        return sys.modules[f"{name}.modul_soc"]
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(komponente)]
    sys.modules[name] = pkg
    spec = importlib.util.spec_from_file_location(f"{name}.modul_soc", Path(komponente) / "modul_soc.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _abfragen(jetzt: float):
    """(t, Strom A, Zellspannungen je Modul) – Strom negativ = Laden."""
    t = jetzt - RUHE_BIS_JETZT_S - RUHE_S - LADEN_S - PAUSE_S - LERNEN_S
    k = 0
    while k * TAKT_S < LERNEN_S:  # 1. lernen
        i = -STROM_A if k % 2 else 0.0
        yield t, i, [[U_LERNEN + abs(i) * R_MODUL[m]] * ZELLEN for m in range(MODULE)]
        t += TAKT_S
        k += 1
    for _ in range(int(PAUSE_S / TAKT_S)):  # 2. Pause
        yield t, 0.0, [[U_LERNEN] * ZELLEN for _m in range(MODULE)]
        t += TAKT_S
    q = 0.0
    for _ in range(int(LADEN_S / TAKT_S)):  # 3. laden
        q += STROM_A * TAKT_S / 3600
        yield t, -STROM_A, [[U0 + STEIGUNG * (q + VERSATZ_AH[m]) + STROM_A * R_MODUL[m]] * ZELLEN for m in range(MODULE)]
        t += TAKT_S
    for _ in range(int(RUHE_S / TAKT_S)):  # 4. Ruhe
        yield t, 0.0, [[U0 + STEIGUNG * (q + VERSATZ_AH[m])] * ZELLEN for m in range(MODULE)]
        t += TAKT_S


def recorder(jetzt: float, prefix: str = "byd") -> sqlite3.Connection:
    """SQLite im Speicher mit den Tabellen, die archiv_core liest (states_meta, states, state_attributes)."""
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
        CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
        CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, state TEXT, last_updated_ts REAL,
                             attributes_id INTEGER);
        CREATE INDEX ix ON states (metadata_id, last_updated_ts);
    """)
    meta = {}

    def mid(eid):
        if eid not in meta:
            meta[eid] = con.execute("INSERT INTO states_meta (entity_id) VALUES (?)", (eid,)).lastrowid
        return meta[eid]

    def zeile(eid, t, state, attrs=None):
        aid = None
        if attrs is not None:
            aid = con.execute("INSERT INTO state_attributes (shared_attrs) VALUES (?)", (json.dumps(attrs),)).lastrowid
        con.execute("INSERT INTO states (metadata_id, state, last_updated_ts, attributes_id) VALUES (?, ?, ?, ?)",
                    (mid(eid), state, t, aid))

    erste = True
    for t, i, zellen in _abfragen(jetzt):
        if erste:
            zeile(f"sensor.{prefix}_tower_1_soc_diagnosis", t - 1, str(SOC))
            erste = False
        for m, c in enumerate(zellen):  # alle Module einer Abfrage kurz nacheinander, wie byd_hvs
            zeile(f"sensor.{prefix}_tower_1_module_{m + 1}", t + 0.01 * m, str(round(sum(c) / len(c) / 1000, 3)),
                  {"cell_voltages": [round(x, 3) for x in c]})
        zeile(f"sensor.{prefix}_tower_1_current", t + 0.05, str(i))
    con.commit()
    return con


def stand(komponente: str | Path, jetzt: float) -> dict:
    """Zustand nach einem Lauf über die erfundenen Daten (Form wie im Speicher von HA)."""
    ms = kern(komponente)
    return ms.lauf(recorder(jetzt), "byd", None, jetzt)


if __name__ == "__main__":
    jetzt = float(sys.argv[2]) if len(sys.argv) > 2 else datetime.now(timezone.utc).timestamp()
    z = stand(sys.argv[1], jetzt)
    print(json.dumps({"zustand": z, "letzter_lauf": datetime.fromtimestamp(jetzt, timezone.utc).isoformat()}))
