"""Echte Tage, Zellwarnung (Z-020): Verlauf von tiefster Zelle, Spreizung und Fehlernummer durch den Kern spielen.

  node ../../tools/ha_ws.mjs '{"type":"history/history_during_period", … "minimal_response":true}' > <Ordner>/echt_zellen.json
  python3 dev/echt_zellwarnung.py <Ordner> <Zeitzone>

Ergebnisse mit echten Daten stehen nicht hier, sondern im Backlog 2.0 (Z-020, außerhalb des Repositorys).
"""
import json, sys, datetime, importlib.util
from zoneinfo import ZoneInfo
S = sys.argv[1]  # Ordner mit den Daten (außerhalb des Repositorys)
R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
spec = importlib.util.spec_from_file_location("warnungen_kern", R + "/custom_components/fronius_battery_manager/warnungen_kern.py")
K = importlib.util.module_from_spec(spec); sys.modules["warnungen_kern"] = K; spec.loader.exec_module(K)
TZ = ZoneInfo(sys.argv[2])  # Zeitzone des HA (wie in den Einstellungen), z. B. Europe/Berlin
h = json.load(open(f"{S}/echt_zellen.json"))
ev = []
for e, rows in h.items():
    for r in rows:
        t = r.get("lu") if "lu" in r else r.get("last_changed")
        t = datetime.datetime.fromtimestamp(t, TZ) if isinstance(t, (int, float)) else datetime.datetime.fromisoformat(t)
        ev.append((t, e, r.get("s", r.get("state"))))
ev.sort()
print({e: len(r) for e, r in h.items()}, "von", ev[0][0].isoformat(timespec="minutes"), "bis", ev[-1][0].isoformat(timespec="minutes"))
def lauf(e: K.ZellEinstellungen):
    z = K.Zellwarnung(e); meldungen = []; erst = {}
    for t, ent, s in ev:
        # Fristen, die vor diesem Ereignis ablaufen
        while (n := z.naechste()) is not None and n <= t:
            for g in z.faellig(n):
                if z.ausloesen(g, n): meldungen.append((n, g))
        if ent not in erst:
            erst[ent] = True
            if ent.endswith("tiefste_zellspannung"): z.tief.start(s)
            elif ent.endswith("spreizung"): z.spreizung.start(s)
            else: z.fehler.wert = s
            continue
        if ent.endswith("tiefste_zellspannung"): g = [K.TIEF] if z.tief.neu(s, t) else []
        elif ent.endswith("spreizung"): g = [K.SPREIZUNG] if z.spreizung.neu(s, t) else []
        else: g = z.bms(t, s)
        for x in g:
            if z.ausloesen(x, t): meldungen.append((t, x))
    return meldungen
for name, e in (("deine Schwellen (2,80 V/1 min, 350 mV/10 min, Fehler 2 min)", K.ZellEinstellungen()),
                ("Spreizung 250 mV/10 min", K.ZellEinstellungen(spread_mv=250)),
                ("Zelle 3,00 V/1 min", K.ZellEinstellungen(min_cell_v=3.0))):
    m = lauf(e)
    print(f"{name}: {len(m)} Meldungen", [f"{t:%d.%m. %H:%M} {g}" for t, g in m][:8])
mins = min(float(s) for t, e, s in ev if e.endswith("tiefste_zellspannung") and s not in ("unknown", "unavailable", None))
maxs = max(float(s) for t, e, s in ev if e.endswith("spreizung") and s not in ("unknown", "unavailable", None))
fehler = sorted({s for t, e, s in ev if e.endswith("error_number")})
print(f"tiefste Zelle im Verlauf {mins} V, größte Spreizung {maxs} mV, Fehlernummern {fehler}")
