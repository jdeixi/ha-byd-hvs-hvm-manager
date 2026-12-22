"""Treiber: höchstens ein Lauf je Funktion, wie „mode: queued“ (Z-119). Mit dem echten Kern von Home Assistant, ohne Anlage.
Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_treiber_schlange.py

Home Assistant führt einen neuen Task schon beim Anlegen bis zum ersten echten Warten aus. Stellt der Lauf „Höchstdauer
abgelaufen“ dabei den Akku-Modus um, kommt dieses Ereignis in denselben Treiber zurück, bevor der Task eingetragen ist. Bis
b17 begann dann ein zweiter Lauf neben dem ersten, von dem der Treiber nichts wusste: Nahm der Wechselrichter „auto“ nicht
gleich an, überschrieb er später einen neuen Modus, und eine Änderung im Dialog hielt ihn nicht an.
"""
import asyncio
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import CoreState, HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.byd_hvs_manager import steuerung as S  # noqa: E402
from custom_components.byd_hvs_manager.ablauf import Pause, Warte  # noqa: E402
from custom_components.byd_hvs_manager.const import CONF_STEUER_SKRIPT, CONF_STEUER_STUFE, STEUER_ROLLEN  # noqa: E402

ZEIT = 0.02  # Pausen und Fristen des Ablaufs: 10 s → 0,2 s
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


class Aufbau:
    """Echte Akku-Steuerung (Treiber und Ablauf) auf einem echten HA-Kern; Helfer und Wechselrichter sind Dienste."""

    def __init__(self, hass, stufe="aktiv"):
        self.hass, self.klemmt, self.geschrieben, self.laeufe, self.meiste = hass, False, [], 0, 0
        opt = {k: v or f"sensor.{f}" for k, (f, v, _) in STEUER_ROLLEN.items()}
        for k, (f, _, _) in STEUER_ROLLEN.items():
            if f in ("steuermodus", "netz_laden", "netz_entladen"):
                opt[k] = ("select." if f == "steuermodus" else "number.") + f
        self.entry = SimpleNamespace(options={**opt, CONF_STEUER_STUFE: stufe}, runtime_data=None, entry_id="t")
        self.entry.async_create_background_task = lambda h, coro, name, eager_start=True: h.async_create_background_task(coro, name, eager_start)
        self.r = S.rollen(self.entry.options)
        self.t = S.Steuerung(hass, self.entry)
        self.t.alte = lambda: []

        async def keine_meldung(_m):
            return None
        self.t._melde = keine_meldung
        lauf, bauen = self.t._lauf, self.t._bauen

        async def gezaehlt(a):
            self.laeufe += 1
            self.meiste = max(self.meiste, self.laeufe)
            try:
                return await lauf(a)
            finally:
                self.laeufe -= 1

        def kurz():
            ok = bauen()
            if ok and not hasattr(self.t.kern, "_echt"):
                echt = self.t.kern._echt = self.t.kern.lauf
                self.t.kern.lauf = lambda w, a: self.raffen(echt(w, a))
            return ok
        self.t._lauf, self.t._bauen = gezaehlt, kurz

    @staticmethod
    def raffen(gen):
        wert = None
        while True:
            try:
                s = gen.send(wert)
            except StopIteration:
                return
            if isinstance(s, Pause):
                s = Pause(s.sekunden * ZEIT)
            elif isinstance(s, Warte):
                s = Warte(s.bedingung, s.timeout * ZEIT)
            wert = yield s

    def dienste(self):
        async def auswahl(call):
            eid, o = call.data["entity_id"], call.data["option"]
            if eid == self.r.steuermodus:
                self.geschrieben.append(o)
                await asyncio.sleep(0.005)  # Modbus
                if self.klemmt:
                    raise HomeAssistantError("Writing to the inverter failed")
            self.setze(eid, o)

        async def zahl(call):
            self.setze(call.data["entity_id"], str(float(call.data["value"])))

        async def zeit(call):
            self.setze(call.data["entity_id"], "gesetzt", {"timestamp": call.data["timestamp"]})
        for d in ("select", "input_select"):
            self.hass.services.async_register(d, "select_option", auswahl)
        for d in ("number", "input_number"):
            self.hass.services.async_register(d, "set_value", zahl)
        self.hass.services.async_register("input_datetime", "set_datetime", zeit)

    def setze(self, eid, wert, attrs=None):
        alt = self.hass.states.get(eid)
        self.hass.states.async_set(eid, wert, attrs if attrs is not None else dict(alt.attributes) if alt else {})

    async def start(self):
        r = self.r
        self.dienste()
        self.setze(r.modus, "Automatik", {"options": ["Automatik", "Laden aus Netz", "Entladen"]})
        self.setze(r.steuermodus, "auto", {"options": ["auto", "charge_from_grid", "discharge_to_grid", "block_discharging"]})
        for e, w in ((r.leistung, "2500"), (r.ziel, "90"), (r.dauer, "3"), (r.soc, "50"), (r.netz_laden, "0"), (r.netz_entladen, "0")):
            self.setze(e, w)
        self.setze(r.ende, "alt", {"timestamp": dt_util.utcnow().timestamp() - 9000})
        for e in (r.halten, r.merker, r.bremse):
            if e:
                self.setze(e, "off")
        self.t.async_start()
        await asyncio.sleep(0.1)
        self.modus("Laden aus Netz")
        await asyncio.sleep(0.2)

    def modus(self, m):
        self.setze(self.r.modus, m)

    def wert(self, eid):
        return self.hass.states.get(eid).state

    def frist(self):
        """Die Höchstdauer ist um: Home Assistant ruft den Zeitgeber auf (außerhalb eines Ereignisses)."""
        jetzt = dt_util.utcnow()
        self.setze(self.r.ende, "jetzt", {"timestamp": jetzt.timestamp()})
        self.geschrieben.clear()
        self.meiste = 0
        self.hass.loop.call_soon(self.t._ende, jetzt)


async def fall(name, f, stufe="aktiv"):
    print(f"\n{name}")
    hass = HomeAssistant("/tmp/treiber_schlange")
    hass.set_state(CoreState.running) if hasattr(hass, "set_state") else setattr(hass, "state", CoreState.running)
    a = Aufbau(hass, stufe)
    await a.start()
    try:
        await f(a)
    finally:
        a.t.async_stop()
        await hass.async_stop(force=True)


async def gesund(a):
    check("Vorbereitung: lädt aus dem Netz", a.wert(a.r.steuermodus) == "charge_from_grid", a.wert(a.r.steuermodus))
    a.frist()
    await asyncio.sleep(0.4)
    check("Höchstdauer um: Akku-Modus und Wechselrichter auf Automatik",
          (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == ("Automatik", "auto"), a.geschrieben)
    check("höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)
    check("danach nichts mehr offen", not a.t.beschaeftigt and getattr(a.t, "_marke", None) is None)


async def klemmt(a):
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.12)  # 6 s
    check("solange „auto“ wiederholt wird, gilt die Steuerung als beschäftigt", a.t.beschaeftigt)
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.02)
    a.klemmt = False
    await asyncio.sleep(1.2)  # 60 s
    check("höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)
    check("das letzte Schreiben gehört zum letzten Modus", a.geschrieben[-1:] == ["charge_from_grid"], a.geschrieben)
    check("Akku-Modus und Wechselrichter passen zusammen",
          (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == ("Laden aus Netz", "charge_from_grid"),
          (a.wert(a.r.modus), a.wert(a.r.steuermodus)))


async def umgestellt(a):
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    n = len(a.geschrieben)
    a.entry.options = {**a.entry.options, CONF_STEUER_STUFE: "aus"}
    a.t.apply()
    await asyncio.sleep(1.5)
    check("Dialog auf „Aus“ mitten in den Wiederholungen: nichts mehr geschrieben", n > 0 and len(a.geschrieben) == n, a.geschrieben)
    check("kein Lauf übrig", a.laeufe == 0 and not a.t.beschaeftigt, a.laeufe)


async def neu_eingehaengt(a):
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    a.entry.options = {**a.entry.options, CONF_STEUER_SKRIPT: "script.anders"}
    n = len(a.geschrieben)
    a.t.apply()  # hält den alten Lauf an, der neue beginnt gleich
    await asyncio.sleep(0.002)  # der Abbruch kommt beim alten Lauf erst in der nächsten Runde der Schleife an
    a.meiste = a.laeufe
    check("der alte Lauf ist weg und hat nichts mehr geschrieben", a.laeufe <= 1 and len(a.geschrieben) - n <= 1,
          (a.laeufe, a.geschrieben))
    a.klemmt = False
    a.modus("Laden aus Netz")
    await asyncio.sleep(1.2)
    check("nach der Änderung im Dialog arbeitet die Steuerung weiter", a.wert(a.r.steuermodus) == "charge_from_grid", a.geschrieben)
    check("höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)
    check("danach nichts mehr offen", not a.t.beschaeftigt and getattr(a.t, "_marke", None) is None and a.laeufe == 0)


async def probelauf(a):
    a.frist()
    await asyncio.sleep(0.6)
    check("nur beobachten: nichts geschrieben", a.geschrieben == [], a.geschrieben)
    check("nur beobachten: höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)
    check("nur beobachten: danach nichts mehr offen", not a.t.beschaeftigt and getattr(a.t, "_marke", None) is None)


async def abgebrochen(a):
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    task = a.t._task
    check("der laufende Lauf ist bekannt", task is not None and not task.done())
    if task is not None:
        task.cancel()  # wie Home Assistant beim Entladen des Eintrags
    await asyncio.sleep(0.05)
    a.klemmt = False
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.4)
    check("nach einem Abbruch von außen geht der nächste Auslöser", a.wert(a.r.steuermodus) == "charge_from_grid", a.geschrieben)


async def main():
    await fall("Höchstdauer läuft ab", gesund)
    await fall("Höchstdauer läuft ab, der Wechselrichter klemmt, gleich darauf wieder „Laden aus Netz“", klemmt)
    await fall("Dialog auf „Aus“, während der Wechselrichter klemmt", umgestellt)
    await fall("Andere Einstellung im Dialog, während der Wechselrichter klemmt", neu_eingehaengt)
    await fall("Nur beobachten", probelauf, "beobachten")
    await fall("Lauf von außen abgebrochen", abgebrochen)


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
