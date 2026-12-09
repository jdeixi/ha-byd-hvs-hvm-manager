"""Echte Tage, Frühwarnung (Z-020): Verlauf der drei 1.x-Sensoren → Zustand je Prüfzeit 09:00 → Vorhersage, wann der
Blueprint gemeldet hat, und Fälle fürs Text-Orakel (ECHT=… node dev/test_warnungen_vorlagen.mjs).

  node ../../tools/ha_ws.mjs '{"type":"history/history_during_period", … "minimal_response":false}' > <Ordner>/echt_verlauf.json
  python3 dev/echt_fruehwarnung.py <Ordner> <Zeitzone>     (schreibt <Ordner>/echt_faelle.json; Ordner nie im Repository)

Ergebnisse mit echten Daten stehen nicht hier, sondern im Backlog 2.0 (Z-020, außerhalb des Repositorys).
"""
import json, sys, datetime, importlib.util
from zoneinfo import ZoneInfo
S = sys.argv[1]  # Ordner mit den Daten (außerhalb des Repositorys)
R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
spec = importlib.util.spec_from_file_location("warnungen_kern", R + "/custom_components/fronius_battery_manager/warnungen_kern.py")
K = importlib.util.module_from_spec(spec); sys.modules["warnungen_kern"] = K; spec.loader.exec_module(K)
TZ = ZoneInfo(sys.argv[2])  # Zeitzone des HA (wie in den Einstellungen), z. B. Europe/Berlin
h = json.load(open(f"{S}/echt_verlauf.json"))
M, J, C = ("sensor.byd_hvs_hvm_logger_" + x for x in ("schwachstes_modul", "soc_sprung_unten", "nutzbare_kapazitat"))
WEG = {"state_class", "unit_of_measurement", "device_class", "friendly_name", "icon"}
def stand(e, t):
    zeile = None
    for r in h[e]:
        if datetime.datetime.fromtimestamp(r["lu"], TZ) <= t: zeile = r
    return (zeile["s"], {k: v for k, v in zeile["a"].items() if k not in WEG}) if zeile else ("unknown", {})
def huelle(x):  # Kommazahlen für das Orakel markieren (JS verliert sonst „.0“)
    if isinstance(x, float): return {"f": repr(x)}
    if isinstance(x, list): return [huelle(y) for y in x]
    if isinstance(x, dict): return {k: huelle(v) for k, v in x.items()}
    return x
faelle, zuletzt, vorhersage = [], None, []
E = K.FruehEinstellungen()
ALLES = {"module_limit_mv": -1, "module_change_mv": 0.001, "jump_limit": 0.001, "capacity_limit_pct": 100, "max_age_days": 400, "repeat_days": 7}
erster = min(datetime.datetime.fromtimestamp(r["lu"], TZ) for rows in h.values() for r in rows)
letzter = datetime.datetime.now(TZ)  # Verlauf bis jetzt abgefragt: Zustand gilt bis heute
tag = (erster + datetime.timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)  # erste Prüfzeit mit Daten
while tag <= letzter:
    (ms, ma), (js, ja), (cs, ca) = stand(M, tag), stand(J, tag), stand(C, tag)
    q = K.FruehQuellen(modul_zustand=ms, modul=ma, sprung=ja, kapazitaet_zustand=cs, kapazitaet=ca)
    b = K.frueh_befunde(q, E, tag.replace(tzinfo=None), "de")
    darf = K.frueh_darf(zuletzt, tag, E.repeat_days)
    if b and darf: zuletzt = tag
    vorhersage.append((tag.date().isoformat(), len(b), bool(b and darf), b))
    qd = {"modul_zustand": ms, "modul": ma, "sprung": ja, "kapazitaet_zustand": cs, "kapazitaet": ca}
    for lang in ("de", "en"):
        faelle.append({"name": f"echt {tag.date()} Vorgaben {lang}", "lang": lang, "quellen": huelle(qd), "einstellungen": {**E.__dict__}, "url": "/lovelace/pv-auswertung#akku"})
        faelle.append({"name": f"echt {tag.date()} alles {lang}", "lang": lang, "quellen": huelle(qd), "einstellungen": ALLES, "url": ""})
    tag += datetime.timedelta(days=1)
for v in faelle: v["einstellungen"].pop("check_time", None)
json.dump(faelle, open(f"{S}/echt_faelle.json", "w"), ensure_ascii=False)
for d, n, ausgeloest, b in vorhersage: print(d, f"{n} Befunde", "→ MELDUNG" if ausgeloest else "", (b[0][:90] if b else ""))
print(len(faelle), "Fälle")
