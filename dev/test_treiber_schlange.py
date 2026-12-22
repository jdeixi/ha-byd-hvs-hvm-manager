"""Treiber: höchstens ein Lauf je Funktion, wie „mode: queued“ (Z-119). Mit dem echten Kern von Home Assistant, ohne Anlage.
Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_treiber_schlange.py

Home Assistant führt einen neuen Task schon beim Anlegen bis zum ersten echten Warten aus. Stellt der Lauf „Höchstdauer
abgelaufen“ dabei den Akku-Modus um, kommt dieses Ereignis in denselben Treiber zurück, bevor der Task eingetragen ist. Bis
b17 begann dann ein zweiter Lauf neben dem ersten, von dem der Treiber nichts wusste: Nahm der Wechselrichter „auto“ nicht
gleich an, überschrieb er später einen neuen Modus, und eine Änderung im Dialog hielt ihn nicht an.

Dazu: Der Meldedienst hängt, der Dialog wird mitten in einem Lauf gespeichert, ein Dienst reicht einen Abbruch durch oder
verschluckt ihn, die Verbindung zum Wechselrichter bricht mehrmals ab.
"""
import asyncio
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import Context, CoreState, HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.byd_hvs_manager import steuerung as S  # noqa: E402
from custom_components.byd_hvs_manager.ablauf import Pause, Warte  # noqa: E402
from custom_components.byd_hvs_manager.const import (CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, CONF_STEUER_STUFE,  # noqa: E402
                                                     CONF_STEUER_ZIEL, STEUER_ROLLEN)
try:
    from custom_components.byd_hvs_manager import push  # noqa: E402
    push.FRIST_LAUF_S = 0.3
    from custom_components.byd_hvs_manager import treiber  # noqa: E402
    treiber.FRIST_LAUF_S = 0.3
except ImportError:  # Stand vor der Frist
    pass

ZEIT = 0.02  # Pausen und Fristen des Ablaufs: 10 s → 0,2 s
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


class Aufbau:
    """Echte Akku-Steuerung (Treiber und Ablauf) auf einem echten HA-Kern; Helfer und Wechselrichter sind Dienste."""

    def __init__(self, hass, stufe="aktiv", push_dienst=None, **optionen):
        self.hass, self.klemmt, self.geschrieben, self.laeufe, self.meiste = hass, False, [], 0, 0
        self.abbruch = self.verschluckt = False
        self.in_ha = []  # Meldungen in Home Assistant
        opt = {k: v or f"sensor.{f}" for k, (f, v, _) in STEUER_ROLLEN.items()}
        for k, (f, _, _) in STEUER_ROLLEN.items():
            if f in ("steuermodus", "netz_laden", "netz_entladen"):
                opt[k] = ("select." if f == "steuermodus" else "number.") + f
        if push_dienst:
            opt[CONF_STEUER_ZIEL] = "handy"
        self.entry = SimpleNamespace(options={**opt, CONF_STEUER_STUFE: stufe, **optionen}, runtime_data=None, entry_id="t")
        self.entry.async_create_background_task = lambda h, coro, name, eager_start=True: h.async_create_background_task(coro, name, eager_start)
        self.r = S.rollen(self.entry.options)
        self.t = S.Steuerung(hass, self.entry)
        self.t.alte = lambda: []

        async def keine_meldung(_m):
            return None
        if push_dienst:
            async def handy(_call):
                await push_dienst()

            async def merken(call):
                self.in_ha.append(call.data["title"])
            hass.services.async_register("notify", "handy", handy)
            hass.services.async_register("persistent_notification", "create", merken)
        else:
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
                try:
                    await asyncio.sleep(0.05 if self.verschluckt else 0.005)  # Modbus
                except asyncio.CancelledError:
                    if self.verschluckt:
                        raise HomeAssistantError("Writing to the inverter failed") from None
                    raise
                if self.abbruch:
                    self.abbruch = False
                    raise asyncio.CancelledError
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
        if m == "Entladen":
            self.setze(self.r.ziel, "20")  # sonst wäre das Ziel gleich erreicht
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


async def fall(name, f, stufe="aktiv", **mehr):
    print(f"\n{name}")
    hass = HomeAssistant("/tmp/treiber_schlange")
    hass.set_state(CoreState.running) if hasattr(hass, "set_state") else setattr(hass, "state", CoreState.running)
    a = Aufbau(hass, stufe, **mehr)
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


async def nie():
    await asyncio.sleep(3600)


async def langsam():
    await asyncio.sleep(0.2)


async def push_haengt(a):
    a.frist()
    await asyncio.sleep(0.8)
    check("der Meldedienst antwortet nie: „auto“ kommt trotzdem", a.wert(a.r.steuermodus) == "auto", a.geschrieben)
    check("die Meldung steht dann in Home Assistant", len(a.in_ha) == 1, a.in_ha)
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.3)
    check("danach geht der nächste Moduswechsel", a.wert(a.r.steuermodus) == "charge_from_grid", a.geschrieben)


async def push_langsam(a):
    a.frist()
    await asyncio.sleep(0.6)
    check("langsamer Meldedienst: „auto“ steht, keine zweite Meldung in Home Assistant",
          a.wert(a.r.steuermodus) == "auto" and a.in_ha == [], (a.geschrieben, a.in_ha))


async def gespeichert(a, aendern, soll):
    """Während der Meldung „Höchstdauer abgelaufen“ wartet der Lauf, der „auto“ schreibt. Jetzt speichert jemand den Dialog."""
    a.frist()
    await asyncio.sleep(0.05)
    check("Akku-Modus steht schon auf Automatik, „auto“ wartet noch",
          (a.wert(a.r.modus), a.geschrieben) == ("Automatik", []), (a.wert(a.r.modus), a.geschrieben))
    a.entry.options = {**a.entry.options, **aendern}
    a.t.apply()
    await asyncio.sleep(0.4)
    check("danach: " + ("„auto“ kommt gleich" if soll else "nichts geschrieben"),
          a.geschrieben == (["auto"] if soll else []), a.geschrieben)
    check("nichts mehr offen", not a.t.beschaeftigt and a.laeufe == 0)


async def gespeichert_aktiv(a):
    await gespeichert(a, {CONF_STEUER_SKRIPT: "script.anders"}, True)


async def gespeichert_beobachten(a):
    await gespeichert(a, {CONF_STEUER_STUFE: "beobachten"}, False)


async def gespeichert_aus(a):
    await gespeichert(a, {CONF_STEUER_STUFE: "aus"}, False)


async def gespeichert_schreibend(a):
    """Der Wechselrichter nimmt „auto“ nicht an, jemand speichert den Dialog, dann geht es wieder."""
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    a.entry.options = {**a.entry.options, CONF_STEUER_SKRIPT: "script.anders"}
    a.t.apply()
    await asyncio.sleep(0.002)  # siehe neu_eingehaengt
    a.meiste = a.laeufe
    await asyncio.sleep(0.05)
    a.klemmt = False
    await asyncio.sleep(0.6)
    check("„auto“ wird nach dem Speichern weiter versucht", a.wert(a.r.steuermodus) == "auto", a.geschrieben)
    check("höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)


async def durchgereicht(a):
    a.abbruch = True  # wie ein Skript, das jemand anhält: Der Dienst endet mit CancelledError
    a.modus("Automatik")
    await asyncio.sleep(0.05)
    check("ein Dienst reicht einen Abbruch durch: nur dieser Lauf endet", not a.t.beschaeftigt and a.t._marke is None)
    a.modus("Entladen")
    await asyncio.sleep(0.3)
    check("der nächste Moduswechsel geht", a.wert(a.r.steuermodus) == "discharge_to_grid", a.geschrieben)


async def durchgereicht_wartend(a):
    a.abbruch = True
    a.modus("Automatik")
    a.modus("Entladen")  # wartet schon, wenn der erste Lauf abgebrochen wird
    await asyncio.sleep(0.3)
    check("der wartende Lauf kommt trotzdem dran", a.wert(a.r.steuermodus) == "discharge_to_grid", a.geschrieben)


async def verschluckt(a):
    a.klemmt = a.verschluckt = True
    a.modus("Automatik")
    await asyncio.sleep(0.02)
    n = len(a.geschrieben)
    a.entry.options = {**a.entry.options, CONF_STEUER_STUFE: "aus"}
    a.t.apply()
    await asyncio.sleep(1.2)
    check("ein Dienst verschluckt den Abbruch: Der angehaltene Lauf schreibt nicht weiter",
          n > 0 and len(a.geschrieben) == n and a.laeufe == 0, a.geschrieben)


async def schatten(a):
    """Beobachtend mit eigenem Schatten (gedacht „auto“ nach dem Ende) auf „Aus“."""
    a.frist()
    await asyncio.sleep(0.3)
    check("der Probelauf hat einen Schatten", any(s.wer is a.t for s in a.t.verbund.schatten.values()))
    a.entry.options = {**a.entry.options, CONF_STEUER_STUFE: "aus"}
    a.t.apply()
    await asyncio.sleep(0.05)
    check("auf „Aus“: kein Schatten übrig, nicht beschäftigt",
          not a.t.verbund.schatten and not a.t.beschaeftigt and a.t._marke is None and a.laeufe == 0,
          (dict(a.t.verbund.schatten), a.t.beschaeftigt))


async def verbindung(a):
    a.klemmt = True
    a.modus("Automatik")
    await asyncio.sleep(0.02)
    for _ in range(4):
        for w in ("unavailable", "charge_from_grid"):
            a.setze(a.r.steuermodus, w)
        for e in (a.r.netz_laden, a.r.netz_entladen):
            a.setze(e, "unavailable")
            a.setze(e, "0")
    a.modus("Entladen")
    a.klemmt = False
    await asyncio.sleep(1.2)
    check("Verbindung bricht mehrmals ab: Kein Auslöser geht verloren", a.t.verworfen == 0, a.t.verworfen)
    check("der neue Akku-Modus kommt an", a.wert(a.r.steuermodus) == "discharge_to_grid", a.geschrieben)


async def sperre(a):
    """Nur „chef“ darf: Ein anderer Benutzer stellt den Steuermodus direkt um."""
    for wer, soll in (("chef", "auto"), ("gast", "charge_from_grid")):
        a.setze(a.r.steuermodus, "charge_from_grid")
        await asyncio.sleep(0.05)
        a.hass.states.async_set(a.r.steuermodus, "auto", dict(a.hass.states.get(a.r.steuermodus).attributes), context=Context(user_id=wer))
        await asyncio.sleep(0.1)
        check(f"Sperre für Benutzer: „{wer}“ stellt den Steuermodus um", a.wert(a.r.steuermodus) == soll, a.wert(a.r.steuermodus))


async def main():
    await fall("Höchstdauer läuft ab", gesund)
    await fall("Höchstdauer läuft ab, der Wechselrichter klemmt, gleich darauf wieder „Laden aus Netz“", klemmt)
    await fall("Dialog auf „Aus“, während der Wechselrichter klemmt", umgestellt)
    await fall("Andere Einstellung im Dialog, während der Wechselrichter klemmt", neu_eingehaengt)
    await fall("Nur beobachten", probelauf, "beobachten")
    await fall("Lauf von außen abgebrochen", abgebrochen)
    await fall("Der Meldedienst hängt", push_haengt, push_dienst=nie)
    await fall("Der Meldedienst ist langsam", push_langsam, push_dienst=langsam)
    await fall("Dialog gespeichert, während die Meldung rausgeht", gespeichert_aktiv, push_dienst=langsam)
    await fall("Dialog auf „Nur beobachten“, während die Meldung rausgeht", gespeichert_beobachten, push_dienst=langsam)
    await fall("Dialog auf „Aus“, während die Meldung rausgeht", gespeichert_aus, push_dienst=langsam)
    await fall("Dialog gespeichert, während „auto“ wiederholt wird", gespeichert_schreibend)
    await fall("Ein Dienst reicht einen Abbruch durch", durchgereicht)
    await fall("Ein Dienst reicht einen Abbruch durch, der nächste Lauf wartet schon", durchgereicht_wartend)
    await fall("Ein Dienst verschluckt den Abbruch", verschluckt)
    await fall("Nur beobachten mit Schatten, dann „Aus“", schatten, "beobachten")
    await fall("Die Verbindung zum Wechselrichter bricht mehrmals ab", verbindung)
    await fall("Sperre für Benutzer", sperre, **{CONF_STEUER_ERLAUBT: "chef"})


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
