"""Ende des Netzladens und Lade-Bremse zugleich (1.x B-269). Mit dem echten Kern von Home Assistant, ohne Anlage. Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_ende_und_bremse.py [Sekunden]

Endet „Laden aus Netz“, während die Zelle hoch steht und die PV weiterlädt, löst derselbe Wechsel auf „Automatik“ auch die Lade-Bremse aus.
Kommt „auto“ der Akku-Steuerung erst nach deren Begrenzung an, ist sie wieder aufgehoben, bis der 30-s-Takt sie zurückholt. Hier laufen beide
Treiber mit einem Wechselrichter, der seine Befehle nacheinander abarbeitet und je Befehl ``dauer`` Sekunden braucht. Bis b21 kam die Bremse
nur beim Ablauf der Höchstdauer zuerst dran; seit die Akku-Steuerung vor „auto“ sichert, wäre es immer so.
"""
import asyncio
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import Context, CoreState, HomeAssistant  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.byd_hvs_manager import lade_bremse as LB, steuerung as S  # noqa: E402
from custom_components.byd_hvs_manager.const import CONF_LADE_BREMSE_STUFE, CONF_STEUER_STUFE, STEUER_ROLLEN  # noqa: E402
from custom_components.byd_hvs_manager.treiber import Verbund  # noqa: E402

fehler = gesamt = 0
WARTEN_S = float(sys.argv[1]) if len(sys.argv) > 1 else 34  # die Steuerung schriebe ihr zweites „auto“ erst nach 20 s


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


async def fall(wie: str, dauer: float, sichern_s: float, melden_s: float = 0) -> None:
    """``sichern_s``: so lange braucht Home Assistant zum Sichern. Dauert es länger als ein Befehl, hat die Bremse schon begrenzt, bis
    die Akku-Steuerung nachsieht, ob ihr „auto“ ankam – dann darf sie es nicht noch einmal schreiben. ``melden_s``: Erst so lange nach
    dem Befehl zeigt die Integration des Wechselrichters den neuen Steuermodus (sie fragt ihn regelmäßig ab)."""
    hass = HomeAssistant(tempfile.mkdtemp())
    hass.set_state(CoreState.running)
    hass.config_entries = SimpleNamespace(async_entries=lambda *_a, **_k: [])
    opt = {k: v or f"sensor.{f}" for k, (f, v, _) in STEUER_ROLLEN.items()}
    opt |= {"st_steuermodus": "select.steuermodus", "st_netz_laden": "number.netz_laden", "st_netz_entladen": "number.netz_entladen",
            "lb_pv_grenze": "number.pv_grenze", CONF_STEUER_STUFE: "aktiv", CONF_LADE_BREMSE_STUFE: "aktiv"}
    entry = SimpleNamespace(options=opt, data={}, runtime_data=None, entry_id="t")
    entry.async_create_background_task = lambda h, coro, name, eager_start=True: h.async_create_background_task(coro, name, eager_start)
    st, lb = S.rollen(opt), LB.lade_bremse_rollen(opt)
    befehle: list[tuple[float, str]] = []
    leitung, t0 = asyncio.Lock(), [time.monotonic()]

    def setze(eid, wert, attrs=None):
        alt = hass.states.get(eid)
        hass.states.async_set(eid, wert, attrs if attrs is not None else dict(alt.attributes) if alt else {})

    async def stellen(call):
        eid = call.data["entity_id"]
        wert = str(call.data.get("option", call.data.get("value")))
        if eid.startswith(("select.", "number.")):
            if dauer:  # 0: ohne eine einzige Pause, dann stellt die Bremse schon um, bevor die Akku-Steuerung nachsieht (Z-237)
                async with leitung:
                    await asyncio.sleep(dauer)
            befehle.append((round(time.monotonic() - t0[0], 1), f"{eid.split('.')[1]}={wert}"))
        if melden_s and eid == st.steuermodus:
            hass.loop.call_later(melden_s, setze, eid, wert)
        else:
            setze(eid, wert)

    async def schalten(call):
        setze(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    async def zeit(call):
        setze(call.data["entity_id"], "gesetzt", {"timestamp": call.data["timestamp"]})

    async def sichern(_call):
        await asyncio.sleep(sichern_s)

    async def keine_meldung(_m):
        return None

    hass.services.async_register("homeassistant", "save_persistent_states", sichern)
    for d in ("select", "input_select"):
        hass.services.async_register(d, "select_option", stellen)
    for d in ("number", "input_number"):
        hass.services.async_register(d, "set_value", stellen)
    for d in ("turn_on", "turn_off"):
        hass.services.async_register("input_boolean", d, schalten)
    hass.services.async_register("input_datetime", "set_datetime", zeit)

    setze(st.modus, "Automatik", {"options": ["Automatik", "Laden aus Netz", "Entladen"]})
    setze(st.steuermodus, "auto", {"options": ["auto", "charge_from_grid", "discharge_to_grid", "block_discharging", "pv_charge_limit"]})
    setze(lb.pv_grenze, "12800", {"max": 12800})
    for e, w in ((st.leistung, "2500"), (st.ziel, "90"), (st.dauer, "3"), (st.soc, "89"), (st.netz_laden, "0"), (st.netz_entladen, "0"),
                 (lb.zelle_max, "3.30"), (lb.leistung, "-6000"), (lb.zelle_nr, "7"), (lb.zellen_je_modul, "32"), (lb.start, "3.45"),
                 (lb.frei, "3.37"), (lb.mindest, "1800"), (lb.grenze, "0"), (lb.stufe, "Aktiv")):
        setze(e, w)
    setze(st.ende, "alt", {"timestamp": dt_util.utcnow().timestamp() - 9000})
    for e in (st.halten, st.merker, st.bremse):
        setze(e, "off")

    verbund = Verbund(hass)
    treiber = [S.Steuerung(hass, entry, verbund), LB.LadeBremseTreiber(hass, entry, verbund)]
    for t in treiber:
        t.alte = lambda: []
        t._melde = keine_meldung
        t.async_start()
    await asyncio.sleep(0.1)
    setze(st.modus, "Laden aus Netz")
    await asyncio.sleep(4 * dauer + 2 * sichern_s + 2 * melden_s + 0.5)  # das Laden hat wirklich begonnen: auch der Beginn sichert erst
    # gleich nach einem 30-s-Takt der Lade-Bremse: Sonst hülfe er ihr zufällig, und die Messung sagte nichts
    while not 1 <= time.time() % 30 <= 15:
        await asyncio.sleep(0.2)
    setze(lb.zelle_max, "3.46")
    vorher = hass.states.get(st.steuermodus).state
    befehle.clear()
    t0[0] = time.monotonic()
    if wie == "Ziel":
        setze(st.soc, "90")
    elif wie == "Höchstdauer":
        jetzt = dt_util.utcnow()
        setze(st.ende, "jetzt", {"timestamp": jetzt.timestamp()})
        hass.loop.call_soon(treiber[0]._ende, jetzt)
    else:
        hass.states.async_set(st.modus, "Automatik", dict(hass.states.get(st.modus).attributes), context=Context(user_id="ich"))
    await asyncio.sleep(WARTEN_S)
    ende = hass.states.get(st.steuermodus).state
    zuletzt = [b for b in befehle if b[1].startswith("steuermodus")]
    check(f"{wie}, {dauer:g} s je Befehl, {sichern_s:g} s zum Sichern{f', nach {melden_s:g} s gemeldet' if melden_s else ''}: die Begrenzung der Lade-Bremse bleibt stehen",
          vorher == "charge_from_grid" and ende == "pv_charge_limit", f"{ende}: " + ", ".join(f"{t:g} s {b}" for t, b in befehle))
    check("… gleich nach „auto“", [b[1].split("=")[1] for b in zuletzt] == ["auto", "pv_charge_limit"] and zuletzt[-1][0] <= 2 * dauer + melden_s + 1,
          zuletzt[-1][0] if zuletzt else "–")
    for t in treiber:
        t.async_stop()
    await hass.async_stop(force=True)


async def main():
    await asyncio.gather(*(fall(wie, d, s) for wie in ("Ziel", "Höchstdauer", "Von Hand") for d in (0, 0.01, 0.4, 0.7, 3)
                           for s in (0.1, 1.2)),
                         # „auto“ kommt und geht, während noch gesichert wird: 2.0 sieht es, weil es nebenher schon darauf wartet
                         *(fall(wie, 0.01, s, 0.4) for wie in ("Ziel", "Höchstdauer", "Von Hand") for s in (0.1, 2.5)))


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
