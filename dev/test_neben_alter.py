"""Beobachten neben der eingeschalteten alten Automation (Z-177): Beide haben dieselben Auslöser, 2.0 muss trotzdem aufschreiben, was es
selbst getan hätte. Mit dem echten Kern von Home Assistant und echten Automationen, ohne Anlage, etwa 15 s. Braucht das HA-Image:

    docker run --rm --network none -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_neben_alter.py

Vier Auslöser: ein Zustand, eine Vorlage mit Dauer (``for:``), eine Uhrzeit aus einem Helfer und ein Takt. Jedes Mal stellt der Ablauf einen Wert, wenn er noch
nicht passt. Kommt die alte Automation zuerst dran, passt er schon – bis b21 schrieb 2.0 dann nichts.
"""
import asyncio
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant import bootstrap, loader  # noqa: E402
from homeassistant.config_entries import ConfigEntries  # noqa: E402
from homeassistant.core import CoreState, HomeAssistant  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402

from custom_components.byd_hvs_manager.ablauf import Aufruf, AufTakt, AufUhrzeit, AufVorlage, AufZustand, Logbuch  # noqa: E402
from custom_components.byd_hvs_manager.ausloeser_treiber import AusloeserTreiber  # noqa: E402
from custom_components.byd_hvs_manager.treiber import Verbund  # noqa: E402

AN, MODUS, FOLGE = "input_boolean.an", "input_select.modus", "input_text.folge"
MERKER = "input_text.merker"  # liest der Ablauf nur, er wartet nicht darauf
DAUER, TAKT, UHR, UM = "input_number.dauer", "input_number.takt", "input_number.uhr", "input_datetime.um"
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


class Kern:
    """Zustand: Modus auf „Laden“. Dauer: 1 s nach „an“ den Wert um 1 erhöhen. Takt: alle 3 s ebenso. Uhr: zur Uhrzeit aus einem
    Helfer ebenso, aber nur, wenn sie wirklich schon da ist."""

    MODUS, MAX = "queued", 5

    def ausloeser(self):
        return [AufZustand("an", (AN,), nach="on"), AufVorlage("dauer", lambda w: w.zustand(AN) == "on", 1), AufTakt("takt", 1, sekunden=3),
                AufZustand("modus", (MODUS,)), AufUhrzeit("uhr", UM)]

    def beobachtet(self):
        return [AN, MODUS, UM]

    def schnappschuss(self, _w, a):
        return a

    def lauf(self, w, a):
        if a.id == "an":
            if w.zustand(MODUS) != "Laden":
                yield Logbuch("x", f"an: {w.zustand(MODUS)} → Laden")
                yield Aufruf("input_select.select_option", MODUS, {"option": "Laden"})
        elif a.id == "modus":
            yield Logbuch("x", f"modus: {a.alt} → {a.neu}")
            if a.neu == "Laden":
                yield Logbuch("x", f"merker: {w.zustand(MERKER)}")
                yield Aufruf("input_text.set_value", MERKER, {"value": "von 2.0"})
        elif a.id != "uhr" or w.jetzt().timestamp() >= float(w.attribut(UM, "timestamp")):
            eid = {"dauer": DAUER, "uhr": UHR}.get(a.id, TAKT)
            alt = float(w.zustand(eid))
            yield Logbuch("x", f"{a.id}: {alt:.0f} → {alt + 1:.0f}")
            yield Aufruf("input_number.set_value", eid, {"value": alt + 1})


class Neu(AusloeserTreiber):
    NAME = "Neu"
    stufe = "aktiv"

    def __init__(self, hass, verbund):
        entry = SimpleNamespace(options={}, data={}, runtime_data=None, entry_id="t")
        entry.async_create_background_task = lambda h, coro, name, eager_start=True: h.async_create_background_task(coro, name, eager_start)
        super().__init__(hass, entry, verbund)
        self.zeilen = []

    def alte(self):
        st = self.hass.states.get("automation.alte")
        return ["automation.alte"] if st is not None and st.state == "on" else []

    def _stand(self):
        return ()

    def _bauen(self):
        self._kern_setzen(Kern())
        self.beobachtet |= {DAUER, TAKT, UHR}  # wie bei echten Abläufen: Der Schatten fällt, wenn die alte stellt
        return True

    def _log(self, _name, text, _entity_id=None, _zeile=None):
        self.zeilen.append((time.time(), text.partition(" (")[0]))  # ohne „(2.0 is observing)“


def nummer(eid):
    return {"action": "input_number.set_value", "target": {"entity_id": eid}, "data": {"value": f"{{{{ states('{eid}') | float + 1 }}}}"}}


ALTE = {"id": "alte", "alias": "alte", "mode": "queued", "max": 5,
        "triggers": [{"trigger": "state", "entity_id": AN, "to": "on", "id": "an"},
                     {"trigger": "template", "value_template": f"{{{{ is_state('{AN}', 'on') }}}}", "for": 1, "id": "dauer"},
                     {"trigger": "time_pattern", "seconds": "/3", "id": "takt"}, {"trigger": "time", "at": UM, "id": "uhr"}],
        "actions": [{"choose": [
            {"conditions": "{{ trigger.id == 'an' }}",
             "sequence": [{"action": "input_select.select_option", "target": {"entity_id": MODUS}, "data": {"option": "Laden"}}]},
            {"conditions": "{{ trigger.id == 'dauer' }}", "sequence": [nummer(DAUER)]},
            {"conditions": "{{ trigger.id == 'uhr' }}", "sequence": [nummer(UHR)]},
            {"conditions": "{{ trigger.id == 'takt' }}", "sequence": [nummer(TAKT)]}]}]}


async def main():
    with tempfile.TemporaryDirectory() as ordner:
        h = HomeAssistant(ordner)
        loader.async_setup(h)
        h.config_entries = ConfigEntries(h, {})
        await bootstrap.async_load_base_functionality(h)
        h.set_state(CoreState.running)
        for dom, conf in (("input_boolean", {"an": {}}), ("input_select", {"modus": {"options": ["Automatik", "Laden"]}}),
                          ("input_number", {k: {"min": 0, "max": 100, "initial": 0} for k in ("dauer", "takt", "uhr")}),
                          ("input_text", {"merker": {"initial": "Anfang"}}), ("input_datetime", {"um": {"has_date": True, "has_time": True}}),
                          ("automation", [ALTE])):
            assert await async_setup_component(h, dom, {dom: conf}), dom
        await h.async_block_till_done()
        gestellt = []
        h.bus.async_listen("state_changed", lambda e: gestellt.append((time.time(), e.data["entity_id"], e.data["new_state"].state)))
        verbund = Verbund(h)
        t = Neu(h, verbund)
        # nicht in der Sekunde eines Takts anfangen: Dann käme er sofort noch einmal, wie bei jedem Zeitplan von Home Assistant
        while not 1 < time.time() % 3 < 2.5:
            await asyncio.sleep(0.05)
        takt_davor = int(float(h.states.get(TAKT).state))  # so oft war die alte schon dran, bevor 2.0 anfing
        t.async_start()
        check("2.0 beobachtet neben der alten", t.wirksam() == "beobachten", t.wirksam())
        await asyncio.sleep(0.2)

        dienst = h.services.async_call
        davor = []
        for i in range(3):
            await dienst("input_datetime", "set_datetime", {"entity_id": UM, "timestamp": int(time.time()) + 2}, blocking=True)
            await dienst("input_boolean", "turn_on", {"entity_id": AN}, blocking=True)
            await asyncio.sleep(2)
            davor.append(t.welt.zustand(MERKER))
            await dienst("input_text", "set_value", {"entity_id": MERKER, "value": f"von der alten {i}"}, blocking=True)
            await dienst("input_select", "select_option", {"entity_id": MODUS, "option": "Automatik"}, blocking=True)
            await dienst("input_boolean", "turn_off", {"entity_id": AN}, blocking=True)
            await asyncio.sleep(0.5)
        while 0.6 > time.time() % 3 or time.time() % 3 > 2.5:  # nicht mitten in einem Takt aufhören
            await asyncio.sleep(0.1)
        texte = [x for _, x in t.zeilen]
        art = lambda name: [x for x in texte if x.startswith(name)]  # noqa: E731
        check("Zustand: jedes Mal der Wechsel, den 2.0 gemacht hätte", art("an") == ["an: Automatik → Laden"] * 3, art("an"))
        check("Zustand: Jeder Wechsel kommt genau einmal an", art("modus") == ["modus: Automatik → Laden", "modus: Laden → Automatik"] * 3,
              art("modus"))
        check("Merker, auf den niemand wartet: 2.0 rechnet mit seinem eigenen, bis die alte ihn stellt (Z-179)",
              davor == ["von 2.0"] * 3 and art("merker") == ["merker: Anfang", "merker: von der alten 0", "merker: von der alten 1"], (davor, art("merker")))
        await dienst("input_boolean", "turn_on", {"entity_id": AN}, blocking=True)
        await asyncio.sleep(0.3)
        st = h.states.get(MERKER)
        for z in ("unavailable", st.state):
            h.states.async_set(MERKER, z, st.attributes)
        await h.async_block_till_done()
        check("Merker nur kurz nicht verfügbar: der eigene bleibt", t.welt.zustand(MERKER) == "von 2.0", t.welt.zustand(MERKER))
        await dienst("input_boolean", "turn_off", {"entity_id": AN}, blocking=True)
        await dienst("input_select", "select_option", {"entity_id": MODUS, "option": "Automatik"}, blocking=True)
        check("Dauer: dieselben Schritte wie die alte", art("dauer") == [f"dauer: {i} → {i + 1}" for i in range(3)], art("dauer"))
        check("Uhrzeit aus einem Helfer: dieselben Schritte wie die alte", art("uhr") == [f"uhr: {i} → {i + 1}" for i in range(3)], art("uhr"))
        n = int(float(h.states.get(TAKT).state))
        check("Takt: dieselben Schritte wie die alte, jeder einmal", n - takt_davor >= 2 and art("takt") == [f"takt: {i} → {i + 1}" for i in range(takt_davor, n)],
              (takt_davor, n, art("takt")))
        check("Nichts gestellt außer von der alten", sum(e == DAUER for _, e, _ in gestellt) == 3 and not verbund.schatten.get(MODUS),
              sum(e == DAUER for _, e, _ in gestellt))

        # ohne die alte: Aktiv, zum Zeitplan von Home Assistant, einmal je Takt
        await dienst("automation", "turn_off", {"entity_id": "automation.alte"}, blocking=True)
        check("Alte aus: 2.0 ist „Aktiv“", t.wirksam() == "aktiv")
        t.zeilen.clear()
        vorher = float(h.states.get(TAKT).state)
        an = time.time()
        await dienst("input_boolean", "turn_on", {"entity_id": AN}, blocking=True)
        await asyncio.sleep(4)
        zeiten = {x.split(":")[0]: z for z, x in t.zeilen}
        takte = [z for z, x in t.zeilen if x.startswith("takt")]
        check("Aktiv: der Takt einmal je 3 s, frühestens 50 ms nach der vollen Sekunde",
              len(takte) == float(h.states.get(TAKT).state) - vorher and len(takte) in (1, 2) and all(z % 3 >= 0.05 for z in takte),
              [round(z % 3, 3) for z in takte])
        check("Aktiv: die Dauer ganz abgewartet", zeiten.get("dauer", 0) - an >= 1, round(zeiten.get("dauer", 0) - an, 3))
        check("Aktiv: gestellt", h.states.get(MODUS).state == "Laden" and h.states.get(DAUER).state == "4.0", h.states.get(DAUER).state)
        t.async_stop()
        n = len(t.zeilen)
        await asyncio.sleep(3.2)
        check("Ausgehängt: kein Zeitgeber läuft weiter", len(t.zeilen) == n and not getattr(verbund, "gemeldet", None))
        await h.async_stop(force=True)


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
