"""Treiber: höchstens ein Lauf je Funktion, wie „mode: queued“ (Z-119). Mit dem echten Kern von Home Assistant, ohne Anlage.
Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_treiber_schlange.py

Home Assistant führt einen neuen Task schon beim Anlegen bis zum ersten echten Warten aus. Stellt der Lauf „Höchstdauer
abgelaufen“ dabei den Akku-Modus um, kommt dieses Ereignis in denselben Treiber zurück, bevor der Task eingetragen ist. Bis
b17 begann dann ein zweiter Lauf neben dem ersten, von dem der Treiber nichts wusste: Nahm der Wechselrichter „auto“ nicht
gleich an, überschrieb er später einen neuen Modus, und eine Änderung im Dialog hielt ihn nicht an.

Dazu: Der Meldedienst hängt, der Dialog wird mitten in einem Lauf gespeichert, ein Dienst reicht einen Abbruch durch oder
verschluckt ihn, die Verbindung zum Wechselrichter bricht mehrmals ab. Ab Z-126: Wechselrichter oder Skript antworten nie, der
Dialog wird gespeichert oder der Eintrag neu geladen, während ein neuer Akku-Modus oder eine neue Leistung noch wartet.
Ab b21 (B-178, B-180): Am Ende laufen Zusatz-Aktionen und Meldung nebeneinander, eines hält das andere nicht auf.
"""
import asyncio
import dataclasses
from functools import partial
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import Context, CoreState, HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.byd_hvs_manager import steuerung as S, steuerung_kern as SK  # noqa: E402
from custom_components.byd_hvs_manager.ablauf import Pause, Warte  # noqa: E402
from custom_components.byd_hvs_manager.const import (CONF_STEUER_ERLAUBT, CONF_STEUER_SKRIPT, CONF_STEUER_STUFE,  # noqa: E402
                                                     CONF_STEUER_ZIEL, STEUER_ROLLEN)
try:
    from custom_components.byd_hvs_manager import push  # noqa: E402
    push.FRIST_LAUF_S = 0.3
    from custom_components.byd_hvs_manager import treiber  # noqa: E402
    treiber.FRIST_LAUF_S = 0.3
    treiber.FRIST_DIENST_S = treiber.FRIST_SKRIPT_S = 0.15
except ImportError:  # Stand vor der Frist
    pass

ZEIT = 0.02  # Pausen und Fristen des Ablaufs: 10 s → 0,2 s
fehler = gesamt = 0
EINMAL = {}  # so viele Zuhörer und Zeitgeber hat die Steuerung nach einem normalen Start


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


class Aufbau:
    """Echte Akku-Steuerung (Treiber und Ablauf) auf einem echten HA-Kern; Helfer und Wechselrichter sind Dienste."""

    def __init__(self, hass, stufe="aktiv", push_dienst=None, **optionen):
        self.hass, self.klemmt, self.geschrieben, self.laeufe, self.meiste = hass, False, [], 0, 0
        self.abbruch = self.verschluckt = self.stumm = False
        self.modbus = 0.005
        self.skripte = 0
        self.skript_scheitert = False
        self.in_ha = []  # Meldungen in Home Assistant
        self.gepusht = 0  # fertig zugestellt
        self.langsam_zahl = False
        self.gesichert, self.logbuch = 0, []
        hass.bus.async_listen("logbook_entry", lambda e: self.logbuch.append(e.data["message"]))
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
                self.gepusht += 1

            async def merken(call):
                self.in_ha.append(call.data["title"])
            hass.services.async_register("notify", "handy", handy)
            hass.services.async_register("persistent_notification", "create", merken)
        self.keine_meldung = None if push_dienst else keine_meldung
        self.einrichten()

    def einrichten(self):
        if self.keine_meldung:
            self.t._melde = self.keine_meldung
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
            elif isinstance(s, SK.Zugleich):
                s = dataclasses.replace(s, zweige=tuple(Aufbau.raffen(z) for z in s.zweige))
            wert = yield s

    def dienste(self):
        async def auswahl(call):
            eid, o = call.data["entity_id"], call.data["option"]
            if eid == self.r.steuermodus:
                self.geschrieben.append(o)
                if self.stumm:  # dieser eine Aufruf bekommt nie eine Antwort
                    self.stumm = False
                    await asyncio.sleep(3600)
                try:
                    await asyncio.sleep(0.05 if self.verschluckt else self.modbus)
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
            if self.langsam_zahl:
                await asyncio.sleep(0.1)
            self.setze(call.data["entity_id"], str(float(call.data["value"])))

        async def skript(_call):
            self.skripte += 1
            if self.skript_scheitert:
                raise HomeAssistantError("Skript gescheitert")
            await asyncio.sleep(3600)

        self.hass.services.async_register("script", "anders", skript)

        async def zeit(call):
            self.setze(call.data["entity_id"], "gesetzt", {"timestamp": call.data["timestamp"]})

        async def sichern(call):
            assert not call.data, call.data
            self.gesichert += 1
        self.hass.services.async_register("homeassistant", "save_persistent_states", sichern)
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
        EINMAL.setdefault("ab", len(self.t._ab))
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
    check("der Beginn ist gleich gesichert", a.gesichert == 1, a.gesichert)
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
    check("nur beobachten: nichts gesichert, kein Wort davon im Logbuch",
          a.gesichert == 0 and a.logbuch and not [x for x in a.logbuch if "save_persistent" in x or "sicher" in x], (a.gesichert, a.logbuch))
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
    """Während der Meldung „Höchstdauer abgelaufen“ wartet der Lauf, der „auto“ prüft. Jetzt speichert jemand den Dialog."""
    a.frist()
    await asyncio.sleep(0.05)
    check("Akku-Modus steht auf Automatik, „auto“ kam vor der Meldung",
          (a.wert(a.r.modus), a.geschrieben) == ("Automatik", ["auto"]), (a.wert(a.r.modus), a.geschrieben))
    a.geschrieben.clear()
    a.entry.options = {**a.entry.options, **aendern}
    a.t.apply()
    await asyncio.sleep(0.4)
    check("danach: " + ("der Abgleich kommt gleich" if soll else "nichts geschrieben"),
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


async def wechselrichter_stumm(a):
    a.stumm = True
    a.frist()
    await asyncio.sleep(0.6)
    check("der Wechselrichter antwortet einmal nie: „auto“ kommt mit dem nächsten Versuch",
          a.wert(a.r.steuermodus) == "auto" and len(a.geschrieben) >= 2, a.geschrieben)
    check("danach nichts mehr offen", not a.t.beschaeftigt and a.laeufe == 0)


async def skript_haengt(a):
    a.modus("Automatik")
    await asyncio.sleep(0.12)  # „auto“ steht, 3 s Pause vorbei, das Skript läuft
    check("das Skript nach „Automatik“ läuft und endet nie", a.skripte == 1, a.skripte)
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.4)
    check("trotzdem kommt „Laden aus Netz“ an", a.wert(a.r.steuermodus) == "charge_from_grid", a.geschrieben)


async def ende_nebeneinander(a, skript, meldung):
    """Höchstdauer um: Zusatz-Aktionen und Meldung laufen nebeneinander; was hängt oder scheitert, hält das andere nicht auf."""
    a.skript_scheitert = skript == "scheitert"
    a.frist()
    await asyncio.sleep(0.12)
    check("„auto“ steht, das Skript läuft schon", (a.wert(a.r.steuermodus), a.skripte) == ("auto", 1), (a.geschrieben, a.skripte))
    if meldung == "kommt":
        check("die Meldung ist da, ohne auf das Skript zu warten", a.gepusht == 1 and a.in_ha == [], (a.gepusht, a.in_ha))
    await asyncio.sleep(0.6)
    if meldung == "hängt":
        check("die hängende Meldung steht dann in Home Assistant", len(a.in_ha) == 1, a.in_ha)
    check("Skript und „auto“ genau einmal", (a.skripte, a.geschrieben) == (1, ["auto"]), (a.skripte, a.geschrieben))
    check("danach nichts mehr offen", not a.t.beschaeftigt and a.laeufe == 0, a.laeufe)
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.2)
    check("der nächste Moduswechsel geht", a.wert(a.r.steuermodus) == "charge_from_grid", a.geschrieben)


async def sofort():
    pass


def speichern(a, wie):
    """Dialog gespeichert, oder der Eintrag neu geladen (neue Steuerung, wie nach „Wechselrichter“ oder „Neu laden“)."""
    if wie == "dialog":
        a.entry.options = {**a.entry.options, CONF_STEUER_ERLAUBT: "chef" if not a.entry.options.get(CONF_STEUER_ERLAUBT) else ""}
        a.t.apply()
        return
    alt = a.t
    alt.async_stop()
    a.t = S.Steuerung(a.hass, a.entry)
    a.t.alte = alt.alte
    a.einrichten()
    a.t.async_start()


async def gespeichert_wartend(a, wie, modus, soll):
    """Der Wechselrichter nimmt „auto“ nicht an, jemand stellt einen neuen Akku-Modus, der wartet – dann wird gespeichert.
    „Ende“ liegt da noch in der Vergangenheit."""
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    a.modus(modus)
    await asyncio.sleep(0.01)
    speichern(a, wie)
    a.klemmt = False
    await asyncio.sleep(0.8)
    check(f"„{modus}“ kommt trotz des alten Endes an", (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == (modus, soll),
          (a.wert(a.r.modus), a.geschrieben))
    check("danach nichts mehr offen", not a.t.beschaeftigt and a.laeufe == 0)


async def neu_geladen(a):
    """Eintrag neu geladen, während „auto“ noch wiederholt wird."""
    a.klemmt = True
    a.modus("Automatik")
    await asyncio.sleep(0.05)
    speichern(a, "neu laden")
    a.klemmt = False
    await asyncio.sleep(0.6)
    check("„auto“ kommt nach dem Neuladen gleich", a.wert(a.r.steuermodus) == "auto", a.geschrieben)


async def zu_alt(a):
    """Zwischen Aushängen und Einhängen liegt mehr Zeit: Der alte Wechsel gilt nicht mehr."""
    a.klemmt = True
    a.modus("Automatik")
    await asyncio.sleep(0.05)
    a.t.async_stop()
    a.klemmt = False
    n = len(a.geschrieben)
    S.OFFEN_S, alt = 0.05, S.OFFEN_S
    await asyncio.sleep(0.1)
    a.t.async_start()
    await asyncio.sleep(0.3)
    S.OFFEN_S = alt
    check("nach langer Pause wird nichts nachgeholt", len(a.geschrieben) == n, a.geschrieben)


async def ziel_erreicht_gespeichert(a):
    """Laden wartet noch, das Ziel ist beim Speichern schon erreicht: Der Lauf „start“ danach beendet es."""
    a.klemmt = True
    a.modus("Automatik")
    await asyncio.sleep(0.02)
    a.modus("Laden aus Netz")
    a.setze(a.r.soc, "95")
    speichern(a, "dialog")
    a.klemmt = False
    await asyncio.sleep(0.8)
    check("Ziel schon erreicht: endet auf Automatik", (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == ("Automatik", "auto"),
          (a.wert(a.r.modus), a.geschrieben))


async def pruefung_wartet(a):
    a.klemmt = True
    a.frist()
    await asyncio.sleep(0.1)
    a.t._pruefung(dt_util.utcnow())  # die 5-Minuten-Prüfung wartet schon, dann kommt der neue Akku-Modus
    a.modus("Laden aus Netz")
    a.klemmt = False
    await asyncio.sleep(1.2)
    check("die wartende Prüfung beendet das neue Laden nicht",
          (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == ("Laden aus Netz", "charge_from_grid"), (a.wert(a.r.modus), a.geschrieben))


async def andere_funktion(a):
    """„auto“ steht, der Lauf macht seine 3-s-Pause, eine andere Funktion sperrt das Laden, dann wird gespeichert."""
    a.modus("Automatik")
    await asyncio.sleep(0.03)
    check("„auto“ steht, der Lauf ist noch nicht fertig", a.wert(a.r.steuermodus) == "auto" and a.t.beschaeftigt)
    a.setze(a.r.steuermodus, "block_charging")
    speichern(a, "dialog")
    await asyncio.sleep(0.4)
    check("die andere Funktion wird nicht überschrieben", a.wert(a.r.steuermodus) == "block_charging", a.geschrieben)


async def leistung_wartet(a, wie):
    a.setze(a.r.ende, "später", {"timestamp": dt_util.utcnow().timestamp() + 9000})
    a.langsam_zahl = True
    a.setze(a.r.leistung, "3000")
    await asyncio.sleep(0.01)
    a.setze(a.r.leistung, "5000")  # wartet hinter dem Lauf mit 3000 W
    a.langsam_zahl = False
    speichern(a, wie)
    await asyncio.sleep(0.4)
    check("die neue Leistung kommt nach dem Speichern an", float(a.wert(a.r.netz_laden)) == 5000, a.wert(a.r.netz_laden))


async def modus_ohne_leistung(a):
    """„Laden aus Netz“ steht beim Wechselrichter, die Leistung noch nicht – dann wird gespeichert."""
    a.modus("Automatik")
    await asyncio.sleep(0.2)
    a.setze(a.r.netz_laden, "0")
    a.langsam_zahl = True
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.03)
    check("Steuermodus steht, Leistung noch nicht", (a.wert(a.r.steuermodus), float(a.wert(a.r.netz_laden))) == ("charge_from_grid", 0))
    a.langsam_zahl = False
    a.geschrieben.clear()
    speichern(a, "dialog")
    await asyncio.sleep(0.4)
    check("die Leistung kommt, der Steuermodus wird nicht noch einmal geschrieben",
          float(a.wert(a.r.netz_laden)) == 2500 and a.geschrieben == [], (a.wert(a.r.netz_laden), a.geschrieben))


async def nur_gedacht(a):
    """2.0 beobachtet (die alte Automation ist an), dann geht die alte aus, und jemand speichert den Dialog."""
    a.t.alte = lambda: ["automation.alt"]
    a.modus("Automatik")
    await asyncio.sleep(0.03)
    a.setze(a.r.steuermodus, "block_charging")
    a.geschrieben.clear()
    a.t.alte = lambda: []
    speichern(a, "dialog")
    await asyncio.sleep(0.4)
    check("ein nur gedachter Lauf schreibt nach dem Speichern nichts", a.geschrieben == [], a.geschrieben)


async def push_doppelt(a):
    """Der Dienst braucht länger als die Frist: Die Meldung kommt doppelt, aber der Dienst wird nicht abgebrochen."""
    a.frist()
    await asyncio.sleep(0.4)
    check("nach der Frist steht die Meldung in Home Assistant", len(a.in_ha) == 1, a.in_ha)
    ergebnis = await push.async_push(a.hass, "handy", {"message": "zweite"}, 0.3)
    check("solange eine Meldung hängt, wartet die nächste nicht", ergebnis is False and a.gepusht == 0, (ergebnis, a.gepusht))
    await asyncio.sleep(0.4)
    check("der langsame Dienst wurde nicht abgebrochen", a.gepusht == 1, a.gepusht)
    doch = []
    check("danach geht es wieder", await push.async_push(a.hass, "handy", {"message": "dritte"}, 5, lambda: doch.append(1)) and not doch)
    check("nach der Frist doch noch angekommen: der Aufrufer erfährt es",
          await push.async_push(a.hass, "handy", {"message": "vierte"}, 0.05, lambda: doch.append(1)) is False and not doch)
    await asyncio.sleep(0.8)
    check("… und zwar einmal", doch == [1], doch)


async def halb_langsam():
    await asyncio.sleep(0.7)


async def sperre(a):
    """Nur „chef“ darf: Ein anderer Benutzer stellt den Steuermodus direkt um."""
    for wer, soll in (("chef", "auto"), ("gast", "charge_from_grid")):
        a.setze(a.r.steuermodus, "charge_from_grid")
        await asyncio.sleep(0.05)
        a.hass.states.async_set(a.r.steuermodus, "auto", dict(a.hass.states.get(a.r.steuermodus).attributes), context=Context(user_id=wer))
        await asyncio.sleep(0.1)
        check(f"Sperre für Benutzer: „{wer}“ stellt den Steuermodus um", a.wert(a.r.steuermodus) == soll, a.wert(a.r.steuermodus))


async def sperre_haengt(a, scheitert):
    """Laden & Halten endet, während der Wechselrichter die Entladesperre gerade annimmt: Sie darf danach nicht stehen bleiben."""
    a.setze(a.r.halten, "on")
    a.setze(a.r.merker, "on")
    a.modbus = 0.06
    a.geschrieben.clear()
    a.setze(a.r.soc, "95")  # Ziel erreicht
    await asyncio.sleep(0.03)
    check("Vorbereitung: Die Entladesperre ist unterwegs, noch lädt der Akku",
          (a.geschrieben, a.wert(a.r.steuermodus)) == (["block_discharging"], "charge_from_grid"), (a.geschrieben, a.wert(a.r.steuermodus)))
    a.modus("Automatik")
    a.setze(a.r.merker, "off")
    a.setze(a.r.halten, "off")
    if scheitert:
        await asyncio.sleep(0.05)
        check("Vorbereitung: Die Entladesperre steht", a.wert(a.r.steuermodus) == "block_discharging", a.wert(a.r.steuermodus))
        a.klemmt = True
        await asyncio.sleep(0.05)
        a.klemmt = False
    await asyncio.sleep(1.2)
    check("Akku-Modus und Wechselrichter auf Automatik, keine Sperre", (a.wert(a.r.modus), a.wert(a.r.steuermodus)) == ("Automatik", "auto"),
          (a.wert(a.r.modus), a.wert(a.r.steuermodus), a.geschrieben))
    check("höchstens ein Lauf zur Zeit", a.meiste == 1, a.meiste)


async def nach_dem_ende(a):
    """Optionen ändern sich, während Home Assistant den Eintrag entlädt oder bevor die Funktion angefangen hat."""
    a.t.async_stop()
    a.entry.options = {**a.entry.options, CONF_STEUER_ZIEL: "anders"}
    a.t.apply()
    a.geschrieben.clear()
    a.modus("Automatik")
    await asyncio.sleep(0.3)
    check("angehalten, dann gespeichert: Die Funktion fängt nicht noch einmal an", (a.t.kern, a.geschrieben) == (None, []),
          (a.t.kern is not None, a.geschrieben))
    a.t = S.Steuerung(a.hass, a.entry)
    a.t.alte = lambda: []
    a.einrichten()
    a.entry.options = {**a.entry.options, CONF_STEUER_ZIEL: "noch anders"}
    a.t.apply()
    a.t.async_start()
    await asyncio.sleep(0.3)
    check("vor dem Start gespeichert: hängt trotzdem nur einmal an ihren Auslösern", len(a.t._ab) == EINMAL["ab"], (len(a.t._ab), EINMAL))
    a.geschrieben.clear()
    a.modus("Laden aus Netz")
    await asyncio.sleep(0.3)
    check("danach arbeitet sie normal", a.geschrieben == ["charge_from_grid"] and a.meiste == 1, (a.geschrieben, a.meiste))


async def beim_entladen(a):
    """Der ganze Eintrag: Optionen ändern sich, während Home Assistant noch auf die Plattformen wartet."""
    import custom_components.byd_hvs_manager as M
    angewendet = []

    class Ding:
        def __getattr__(self, name):
            return lambda *_a, **_k: angewendet.append(name) if name == "apply" else None
    rt = SimpleNamespace(**{f.name: None for f in dataclasses.fields(M.Runtime)})
    rt.poller = rt.bms = rt.health = rt.archiv = rt.warnungen = Ding()
    rt.steuerung, rt.entladen, a.entry.runtime_data, a.entry.disabled_by = a.t, False, rt, None

    async def plattformen(_entry, _p):
        a.entry.options = {**a.entry.options, CONF_STEUER_ZIEL: "anders"}
        await M._options_updated(a.hass, a.entry)
        return True
    a.hass.config_entries = SimpleNamespace(async_unload_platforms=plattformen)
    aus, M.karten.aus = M.karten.aus, lambda *_a: None
    try:
        fertig = await M.async_unload_entry(a.hass, a.entry)
    finally:
        M.karten.aus = aus
    await asyncio.sleep(0.1)
    check("beim Entladen gespeichert: nichts fängt noch einmal an, auch nicht Abfrage und Warnungen",
          fertig and (angewendet, a.t.kern) == ([], None), (angewendet, a.t.kern is not None))


async def task_scheitert(a):
    """Home Assistant legt den Task einmal nicht an; eine Funktion mit „single“ darf danach nicht stehen bleiben."""
    a.t.modus = "single"
    echt = a.entry.async_create_background_task

    def kaputt(_h, coro, _name, eager_start=True):
        coro.close()
        raise RuntimeError("kein Task")
    a.entry.async_create_background_task = kaputt
    try:
        a.t.ausloesen(S.Ausloeser("pruefung"))
        geworfen = False
    except RuntimeError:
        geworfen = True
    a.entry.async_create_background_task = echt
    laeufe = a.t.letzte.get("lauf", {}).get("id")
    a.t.letzte.clear()
    a.t.ausloesen(S.Ausloeser("pruefung"))
    await asyncio.sleep(0.2)
    check("ein Task ließ sich nicht anlegen: Der nächste Auslöser kommt trotzdem dran",
          geworfen and a.t.letzte.get("lauf", {}).get("id") == "pruefung" and not a.t.beschaeftigt, (geworfen, laeufe, a.t.letzte))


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
    await fall("Der Wechselrichter antwortet nie", wechselrichter_stumm)
    await fall("Das Skript nach „Automatik“ endet nie", skript_haengt, **{CONF_STEUER_SKRIPT: "script.anders"})
    mit = {CONF_STEUER_SKRIPT: "script.anders"}
    await fall("Höchstdauer: das Skript endet nie", partial(ende_nebeneinander, skript="hängt", meldung="kommt"), push_dienst=sofort, **mit)
    await fall("Höchstdauer: das Skript scheitert", partial(ende_nebeneinander, skript="scheitert", meldung="kommt"), push_dienst=sofort, **mit)
    await fall("Höchstdauer: der Meldedienst hängt", partial(ende_nebeneinander, skript="scheitert", meldung="hängt"), push_dienst=nie, **mit)
    for wie in ("dialog", "neu laden"):
        for modus, soll in (("Laden aus Netz", "charge_from_grid"), ("Entladen", "discharge_to_grid")):
            await fall(f"„{modus}“ wartet noch, gespeichert ({wie})", partial(gespeichert_wartend, wie=wie, modus=modus, soll=soll))
        await fall(f"Neue Leistung wartet noch, gespeichert ({wie})", partial(leistung_wartet, wie=wie))
    await fall("Eintrag neu geladen, während „auto“ wiederholt wird", neu_geladen)
    await fall("Lange Pause zwischen Aushängen und Einhängen", zu_alt)
    await fall("Laden wartet, Ziel schon erreicht, gespeichert", ziel_erreicht_gespeichert)
    await fall("Die 5-Minuten-Prüfung wartet vor dem neuen Akku-Modus", pruefung_wartet)
    await fall("Andere Funktion stellt den Steuermodus, dann gespeichert", andere_funktion)
    await fall("Steuermodus geschrieben, Leistung noch nicht, gespeichert", modus_ohne_leistung)
    await fall("Erst nur beobachtet, dann „Aktiv“ und gespeichert", nur_gedacht)
    await fall("Der Meldedienst braucht länger als die Frist", push_doppelt, push_dienst=halb_langsam)
    await fall("Gespeichert, während die Funktion nicht läuft", nach_dem_ende)
    await fall("Gespeichert, während der Eintrag entladen wird", beim_entladen)
    await fall("Ein Task lässt sich nicht anlegen", task_scheitert)
    await fall("Laden & Halten endet, während die Entladesperre geschrieben wird", partial(sperre_haengt, scheitert=False))
    await fall("Laden & Halten endet, während die Entladesperre geschrieben wird, „auto“ scheitert einmal", partial(sperre_haengt, scheitert=True))
    await fall("Sperre für Benutzer", sperre, **{CONF_STEUER_ERLAUBT: "chef"})


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
