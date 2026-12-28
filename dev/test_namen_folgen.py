"""Eigene Sensoren umbenannt (Z-199): Einstellungen und laufende Automatiken folgen. Mit dem echten Register von Home Assistant, ohne Anlage:
docker run --rm --network none -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<Fassung> dev/test_namen_folgen.py"""
import asyncio
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import CoreState, HomeAssistant  # noqa: E402
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir  # noqa: E402

from custom_components.byd_hvs_manager import entlade_bremse as EB, lade_bremse as LB, namen  # noqa: E402
from custom_components.byd_hvs_manager.const import CONF_ENTLADE_BREMSE_STUFE, CONF_LADE_BREMSE_STUFE  # noqa: E402
from custom_components.byd_hvs_manager.treiber import Verbund  # noqa: E402

namen.WARTEN_S = 0.3
D = "byd_hvs_manager"
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    gesamt += 1
    fehler += not ok
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if not ok else ""))


async def anlage(optionen, gemerkt=None):
    """Home Assistant mit Register, einem Eintrag, den zwei Bremsen und zwei eigenen Sensoren."""
    hass = HomeAssistant(tempfile.mkdtemp())
    hass.set_state(CoreState.running)
    entry = SimpleNamespace(options=optionen, data={namen.GEMERKT: gemerkt} if gemerkt else {}, runtime_data=None, entry_id="t", domain=D, title="t",
                            subentries={}, pref_disable_new_entities=False, disabled_by=None)
    entry.async_create_background_task = lambda h, coro, name, eager_start=True: h.async_create_background_task(coro, name, eager_start)
    geschrieben = []
    treiber = []

    async def fertig():
        return None

    def aendern(e, *, options=None, data=None):
        if options is not None:
            geschrieben.append(options)
            e.options = options
            for t in treiber:
                t.apply()  # wie _options_updated
        if data is not None:
            e.data = data

    hass.config_entries = SimpleNamespace(async_entries=lambda *_a, **_k: [entry], async_get_entry=lambda i: entry if i == "t" else None,
                                          async_update_entry=aendern, async_wait_initialized=fertig)
    if hasattr(dr, "async_setup"):  # ab 2026 vor dem Laden
        dr.async_setup(hass)
    for laden in (dr.async_load, er.async_load, ir.async_load):
        r = laden(hass)
        if asyncio.iscoroutine(r):
            await r
    reg = er.async_get(hass)
    for key, eid in (("soc_sprung_unten", "soc_unten"), ("tiefste_zelle", "tiefste")):
        reg.async_get_or_create("sensor", D, f"t_{key}", config_entry=entry, suggested_object_id=eid)
    reg.async_get_or_create("sensor", "andere", "x", suggested_object_id="fremd")
    verbund = Verbund(hass)
    treiber += [EB.EntladeBremseTreiber(hass, entry, verbund), LB.LadeBremseTreiber(hass, entry, verbund)]
    for t in treiber:
        t.alte = lambda: []
        t.async_start()
    ab = namen.async_beobachten(hass, entry, verbund.treiber)
    return SimpleNamespace(hass=hass, entry=entry, reg=reg, eb=treiber[0], lb=treiber[1], ab=ab, geschrieben=geschrieben)


OPT = {CONF_ENTLADE_BREMSE_STUFE: "beobachten", CONF_LADE_BREMSE_STUFE: "beobachten", "eb_reserve": "number.reserve", "eb_leistung": "sensor.leistung",
       "eb_zelle_min": "sensor.tiefste", "lb_zelle_max": "sensor.hoechste", "lb_leistung": "sensor.leistung", "lb_pv_grenze": "number.pv", "st_steuermodus": "select.steuermodus", "ag_backup": ["sensor.tiefste", "sensor.fremd"]}


async def main():
    a = await anlage(dict(OPT))
    kern_eb, kern_lb = a.eb.kern, a.lb.kern
    rollen = lambda t: [getattr(t.kern.r, f) for f in t.kern.r.__dataclass_fields__]  # noqa: E731
    check("vorher: Entlade-Bremse kennt beide eigenen Sensoren", kern_eb is not None and {"sensor.soc_unten", "sensor.tiefste"} <= {x for x in rollen(a.eb) if isinstance(x, str)},
          kern_eb and rollen(a.eb))
    a.reg.async_update_entity("sensor.soc_unten", new_entity_id="sensor.raum_soc_unten")
    await asyncio.sleep(0.6)
    check("Sensor umbenannt, der nicht in den Optionen steht: Die Entlade-Bremse liest den neuen Namen", "sensor.raum_soc_unten" in rollen(a.eb) and "sensor.soc_unten" not in rollen(a.eb))
    check("… die Optionen bleiben, die Lade-Bremse läuft ungestört weiter", not a.geschrieben and a.lb.kern is kern_lb and kern_lb is not None)
    a.reg.async_update_entity("sensor.tiefste", new_entity_id="sensor.zwischen")
    a.reg.async_update_entity("sensor.zwischen", new_entity_id="sensor.raum_tiefste")
    await asyncio.sleep(0.6)
    check("Rolle in den Optionen: folgt, auch über zwei Schritte, einmal geschrieben", a.entry.options["eb_zelle_min"] == "sensor.raum_tiefste" and len(a.geschrieben) == 1, a.geschrieben)
    check("… auch in einer Liste, Fremdes bleibt", a.entry.options["ag_backup"] == ["sensor.raum_tiefste", "sensor.fremd"], a.entry.options["ag_backup"])
    check("… und die Entlade-Bremse liest ihn", "sensor.raum_tiefste" in rollen(a.eb))
    kern_eb = a.eb.kern
    a.reg.async_update_entity("sensor.fremd", new_entity_id="sensor.fremd_neu")
    await asyncio.sleep(0.6)
    check("ein fremder Sensor umbenannt: 2.0 fasst nichts an", len(a.geschrieben) == 1 and a.eb.kern is kern_eb and a.entry.options["ag_backup"][1] == "sensor.fremd")
    a.reg.async_update_entity("sensor.raum_tiefste", new_entity_id="sensor.weg")
    a.reg.async_update_entity("sensor.weg", new_entity_id="sensor.raum_tiefste")
    await asyncio.sleep(0.6)
    check("hin und gleich zurück: nichts geschrieben, nichts neu eingehängt", len(a.geschrieben) == 1 and a.eb.kern is kern_eb)
    a.reg.async_update_entity("sensor.raum_tiefste", new_entity_id="sensor.spaet")
    a.ab()
    check("beim Neuladen in der Wartezeit: die Optionen sind schon richtig", a.entry.options["eb_zelle_min"] == "sensor.spaet")
    for t in (a.eb, a.lb):
        t.async_stop()
    await a.hass.async_stop(force=True)

    # Zurückholen: Der Nutzer hatte inzwischen den neuen Namen ausgewählt
    a = await anlage({**OPT, "eb_zelle_min": "sensor.raum_tiefste"}, {"soc_sprung_unten": "sensor.soc_unten", "tiefste_zelle": "sensor.tiefste"})
    a.reg.async_update_entity("sensor.soc_unten", new_entity_id="sensor.raum_soc_unten")
    a.reg.async_update_entity("sensor.tiefste", new_entity_id="sensor.raum_tiefste")
    await asyncio.sleep(0.6)
    check("umbenannt: der Hinweis ist da", ir.async_get(a.hass).async_get_issue(D, namen.ISSUE) is not None)
    rest = namen.async_zurueckholen(a.hass, a.entry)
    check("zurückgeholt: die Rolle zeigt sofort auf den alten Namen", not rest and a.entry.options["eb_zelle_min"] == "sensor.tiefste", a.entry.options["eb_zelle_min"])
    await asyncio.sleep(0.6)
    check("… beide Sensoren in der Entlade-Bremse, Hinweis weg", {"sensor.soc_unten", "sensor.tiefste"} <= {x for x in rollen(a.eb) if isinstance(x, str)}
          and ir.async_get(a.hass).async_get_issue(D, namen.ISSUE) is None, rollen(a.eb))
    a.ab()
    for t in (a.eb, a.lb):
        t.async_stop()
    await a.hass.async_stop(force=True)


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
