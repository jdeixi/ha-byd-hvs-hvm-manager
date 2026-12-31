"""„Alles zurücksetzen“: der ganze Ablauf mit Diensten, die ablehnen, hängen oder zu spät wirken (Z-185, Z-190, Z-191). Mit dem echten
Kern von Home Assistant, ohne Anlage. Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_zuruecksetzen_ablauf.py

Die Zeiten des Ablaufs laufen hundertmal schneller.
"""
import asyncio
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, ".")
from homeassistant.core import CoreState, HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402

from custom_components.byd_hvs_manager import preisladen as P, zuruecksetzen as Z, zuruecksetzen_kern as ZK  # noqa: E402

for k in ("MAX_S", "KARENZ_S", "NACH_HILFE_S", "NOCHMAL_S", "TAKT_S", "PAUSE_S"):
    setattr(ZK, k, getattr(ZK, k) / 100)
P.merker_id = lambda _hass, _entry_id: None  # Netzladen nach Strompreis gibt es hier nicht
fehler = gesamt = 0
MODI = {"options": ["Automatik", "Laden aus Netz", "Entladen"]}
WR = {"options": ["auto", "charge_from_grid", "discharge_to_grid", "block_charging", "block_discharging", "discharge_limit"]}
STUFE = {"options": ["Aus", "Nur beobachten", "Aktiv"]}
WRS, LS, ST, KAL, HALTEN = ("select.wr", "input_boolean.akku_ladesperre_eingriff", "input_boolean.akku_halten_sperre_eingriff",
                            "input_boolean.akku_kalibrierhilfe_eingriff", "input_boolean.akku_laden_halten")
ZP, MODUS = "input_select.akku_zeitplan", "input_select.akku_modus"
WARTET = {LS: "on", WRS: "unavailable"}  # damit der Ablauf noch wartet, wenn etwas neu beginnt
MERKER, BREMSE, SKRIPT = "input_text.akku_zeitplan_merker", "input_boolean.akku_bremse_eingriff", "script.zuruecksetzen"


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


class Aufbau:
    def __init__(self, hass, **zustaende):
        self.hass, self.rufe, self.log, self.gesichert = hass, [], [], []
        self.ablehnen = {}  # Entität → wie oft noch
        self.verschlucken = {}
        self.spaet = 0  # Sekunden, bis „auto“ ankommt
        self.steuerung = SimpleNamespace(nachhelfen=self.nachhelfen)
        self.steuerung_aktiv = True
        wr = SimpleNamespace(trocken=lambda e: self.trocken)
        self.trocken = False
        rd = SimpleNamespace(steuerung=self.steuerung, netzziel=None, wr=wr, preisladen=None)
        self.entry = SimpleNamespace(options={"st_steuermodus": WRS}, runtime_data=rd, entry_id="t")
        self.entry.async_create_background_task = lambda h, coro, name: h.async_create_background_task(coro, name)
        hass.config.language = "de"
        hass.bus.async_listen("logbook_entry", lambda e: self.log.append(e.data["message"]))
        for d, namen in {"input_select": ("select_option",), "input_boolean": ("turn_on", "turn_off"), "input_datetime": ("set_datetime",),
                         "input_text": ("set_value",)}.items():
            for n in namen:
                hass.services.async_register(d, n, self.dienst)
        hass.services.async_register("homeassistant", "save_persistent_states", self.sichern)
        self.setze(MODUS, "Automatik", MODI)
        self.setze(WRS, "auto", WR)
        for e in (HALTEN, LS, ST, KAL):
            self.setze(e, "off")
        self.setze(ZP, "Aus", STUFE)
        for e, w in zustaende.items():
            self.setze(e, w)
        self.z = Z.Zuruecksetzen(hass, self.entry)

    def setze(self, eid, wert, attrs=None):
        alt = self.hass.states.get(eid)
        self.hass.states.async_set(eid, wert, attrs if attrs is not None else dict(alt.attributes) if alt else {})

    def wert(self, eid):
        return self.hass.states.get(eid).state

    def frei(self, stand="auto"):
        """Die alte Sperre (``WARTET``) hat sich gelöst."""
        self.setze(WRS, stand)
        self.setze(LS, "off")

    async def dienst(self, call):
        eid = call.data["entity_id"]
        neu = {"turn_on": "on", "turn_off": "off"}.get(call.service) or str(call.data.get("option", call.data.get("value")))
        self.rufe.append((eid, neu))
        if self.verschlucken.get(eid, 0) > 0:  # angenommen, aber ohne Wirkung
            self.verschlucken[eid] -= 1
            return
        if self.ablehnen.get(eid, 0) > 0:
            self.ablehnen[eid] -= 1
            raise HomeAssistantError("abgelehnt")
        self.setze(eid, neu)

    async def sichern(self, call):
        assert call.context.user_id is None
        self.gesichert.append((self.wert(HALTEN), self.wert(MODUS), self.wert(ZP)))

    async def nachhelfen(self, s):
        """Der Treiber der Akku-Steuerung: None, wenn sie nicht „Aktiv“ ist."""
        if not self.steuerung_aktiv:
            return None
        self.rufe.append((s.entity_id, s.daten.get("option")))
        self.auto_nach = time.monotonic() - self.t0
        if self.ablehnen.get(s.entity_id, 0) > 0:
            self.ablehnen[s.entity_id] -= 1
            return False
        if self.spaet:
            self.hass.loop.call_later(self.spaet, self.setze, s.entity_id, s.daten["option"])
        else:
            self.setze(s.entity_id, s.daten["option"])
        return True

    async def lauf(self, waehrend=None):
        self.t0 = time.monotonic()
        self.z.starten("ich")
        if waehrend:
            await waehrend()
        for _ in range(1200):
            if not self.z.laeuft:
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.02)
        return self.z.stand


async def fall(name, f, **zustaende):
    hass = HomeAssistant(tempfile.mkdtemp())
    hass.set_state(CoreState.running)
    a = Aufbau(hass, **zustaende)
    try:
        await f(a, lambda n, ok, info="": check(f"{name}: {n}", ok, info))
    finally:
        a.z.stop()
        await hass.async_stop(force=True)


async def nichts(a, check):
    s = await a.lauf()
    check("fertig, nichts gestellt", s.phase == "fertig" and not a.rufe, a.rufe)


async def ganz(a, check):
    s = await a.lauf()
    check("fertig", (s.phase, s.offen, s.gestellt) == ("fertig", [], ["zp"]), s.als_dict())
    check("Reihenfolge: Stufe, Laden & Halten, Modus", a.rufe[:3] == [(ZP, "Aus"), (HALTEN, "off"), (MODUS, "Automatik")], a.rufe)
    check("gesichert erst, als alles umgestellt war, und am Ende", a.gesichert == [("off", "Automatik", "Aus")] * 2, a.gesichert)


async def nicht_lesbar(a, check):
    s = await a.lauf()
    check("der Merker bleibt an", a.wert(LS) == "on", a.rufe)
    check("„nicht alles“ und nennt die Sperre", (s.phase, s.offen) == ("fehlgeschlagen", ["lock"]), s.als_dict())
    check("im Logbuch auch", "Sperre von Laden & Halten" in a.log[-1], a.log[-1])
    check("ein misslungenes Ende sichert nicht", not a.gesichert, a.gesichert)


async def kommt_zurueck(a, check):
    async def wieder():
        await asyncio.sleep((ZK.MAX_S + ZK.NACH_HILFE_S / 2))
        a.setze(WRS, "auto")
    s = await a.lauf(wieder)
    check("ist er wieder da und frei, geht der Merker aus", (s.phase, a.wert(LS)) == ("nachgeholfen", "off"), s.als_dict())
    check("und steht als nachgeholt da", s.nachgeholfen == ["Merker Laden & Halten aus"], s.nachgeholfen)


async def schreiben_scheitert(a, check):
    a.ablehnen[WRS] = 99
    s = await a.lauf()
    check("der Merker bleibt an, nichts als erledigt gemeldet", a.wert(LS) == "on" and s.nachgeholfen == [], s.als_dict())
    check("offen: Sperre und Wechselrichter", (s.phase, s.offen) == ("fehlgeschlagen", ["lock", "inv"]), s.offen)


async def geht(a, check):
    s = await a.lauf()
    check("„auto“ zuerst, dann der Merker", a.rufe == [(WRS, "auto"), (LS, "off")], a.rufe)
    check("nachgeholfen: Steuermodus und Merker", s.phase == "nachgeholfen"
          and s.nachgeholfen == ["Steuermodus auf „auto“", "Merker Laden & Halten aus"], s.nachgeholfen)


async def spaet(a, check):
    a.spaet = 0.3
    s = await a.lauf()
    check("„auto“ kommt 30 s später: Merker erst danach aus", (s.phase, a.wert(KAL)) == ("nachgeholfen", "off")
          and a.rufe == [(WRS, "auto"), (KAL, "off")], a.rufe)


async def zu_spaet(a, check):
    a.spaet = 5
    s = await a.lauf()
    check("„auto“ kommt nie an: Merker bleibt, Kalibrierhilfe offen", (s.phase, s.offen, a.wert(KAL)) == ("fehlgeschlagen", ["cal"], "on"),
          s.als_dict())


async def beide_merker(a, check):
    s = await a.lauf()
    check("der Merker ohne Sperre geht gleich aus, der andere nach „auto“; einmal genannt",
          a.rufe == [(ST, "off"), (WRS, "auto"), (LS, "off")] and s.nachgeholfen == ["Merker Laden & Halten aus", "Steuermodus auf „auto“"],
          f"{a.rufe} {s.nachgeholfen}")


async def nur_beobachtet(a, check):
    a.steuerung_aktiv = False
    s = await a.lauf()
    check("nichts geschrieben, Merker bleibt", not a.rufe and a.wert(LS) == "on", a.rufe)
    check("„nicht alles“", s.phase == "fehlgeschlagen" and s.offen == ["lock", "inv"], s.offen)


async def trocken(a, check):
    a.trocken = True
    s = await a.lauf()
    check("dieser Wechselrichter kann nichts halten: Merker aus", (s.phase, a.wert(LS)) == ("nachgeholfen", "off"), s.als_dict())


async def halten_neu(a, check):
    async def neu():
        await asyncio.sleep(ZK.MAX_S / 2)
        a.setze(HALTEN, "on")
        a.setze(WRS, "block_charging")
    s = await a.lauf(neu)
    check("kein „auto“ gegen seine Sperre, sein Merker bleibt", (WRS, "auto") not in a.rufe and a.wert(LS) == "on", a.rufe)
    check("neu begonnen: bleibt, und das Ergebnis nennt es (1.x B-257)", (s.phase, s.offen, s.neu) == ("fertig", [], ["hold"])
          and a.log[-1] == "Zurückgesetzt. Laden & Halten greift gerade ein – das bleibt so.", f"{s.als_dict()} {a.log[-1]}")


async def halten_gleich_wieder(a, check):
    async def neu():
        await asyncio.sleep(ZK.PAUSE_S / 2)
        a.setze(HALTEN, "on")
        a.frei()
    s = await a.lauf(neu)
    check("nach 5 Sekunden Pause gilt es nicht als neu: offen", (s.phase, s.offen, s.neu) == ("fehlgeschlagen", ["hold"], []), s.als_dict())


async def laden_neu(a, check):
    async def neu():
        await asyncio.sleep(ZK.PAUSE_S * 1.5)
        a.setze(MODUS, "Laden aus Netz")
        a.frei("charge_from_grid")
    s = await a.lauf(neu)
    check("„Laden aus Netz“ bleibt, der Wechselrichter auch", (a.wert(MODUS), a.wert(WRS), (WRS, "auto") in a.rufe) == ("Laden aus Netz", "charge_from_grid", False), a.rufe)
    check("das Ergebnis nennt es", (s.phase, s.neu) == ("fertig", ["charge"])
          and a.log[-1] == "Zurückgesetzt. Akku-Modus „Laden aus Netz“ greift gerade ein – das bleibt so.", f"{s.als_dict()} {a.log[-1]}")


async def zeitplan_neu(a, check):
    async def neu():
        await asyncio.sleep(0.05)
        a.setze(ZP, "Aktiv")
        a.setze(MERKER, '{"s":"an"}')
        a.setze(HALTEN, "on")
        a.frei()
    s = await a.lauf(neu)
    check("genannt wird nur er, nicht auch Laden & Halten", (s.phase, s.neu, a.wert(HALTEN), a.wert(ZP)) == ("fertig", ["zp"], "on", "Aktiv"), s.als_dict())


async def skript(a, check):
    """Zwischen „auto“ und dem Skript greift eine Bremse ein: Das Skript hebt sonst auch ihre Grenze auf."""
    a.entry.options["steuerung_skript"] = SKRIPT
    a.setze(SKRIPT, "off")
    for wer, stellen in (("niemand", {}), ("die Lade-Bremse", {BREMSE: "on", WRS: "block_charging"}), ("jemand anderes", {WRS: "discharge_limit"}),
                         ("Laden aus Netz, der Wechselrichter folgt gleich", {MODUS: "Laden aus Netz"})):
        for e, w in {BREMSE: "off", WRS: "block_discharging", MODUS: "Automatik"}.items():
            a.setze(e, w)
        a.rufe.clear()
        schlafen = asyncio.sleep

        async def pause(s, *rest):
            if s == 3:  # die Pause vor dem Skript
                for e, w in stellen.items():
                    a.setze(e, w)
                s = 0.01
            await schlafen(s, *rest)
        Z.asyncio.sleep = pause
        try:
            await a.lauf()
        finally:
            Z.asyncio.sleep = schlafen
        check(f"es greift ein: {wer}", (WRS, "auto") in a.rufe and ((SKRIPT, None) in a.rufe) == (not stellen), a.rufe)


async def stufe_einmal(a, check):
    a.ablehnen[ZP] = 1
    s = await a.lauf()
    check("zweiter Versuch, dann fertig", (s.phase, s.gestellt, a.wert(ZP)) == ("fertig", ["zp"], "Aus") and a.rufe == [(ZP, "Aus")] * 2,
          f"{s.als_dict()} {a.rufe}")


async def stufe_und_wr(a, check):
    a.ablehnen[ZP] = 1
    s = await a.lauf()
    check("nach dem zweiten Versuch beginnt die Wartezeit neu", s.phase == "nachgeholfen" and a.auto_nach >= (ZK.NOCHMAL_S + ZK.KARENZ_S) * 0.98,
          round(a.auto_nach * 100))


async def stufe_ohne_wirkung(a, check):
    a.verschlucken[ZP] = 1
    s = await a.lauf()
    check("beim Nachhelfen noch einmal, und es steht im Ergebnis", (s.phase, s.gestellt, s.nachgeholfen)
          == ("nachgeholfen", ["zp"], ["Stufe von Zeitplan auf „Aus“"]), s.als_dict())


async def neue_marken(a, check):
    async def danach():
        await asyncio.sleep(ZK.MAX_S + 0.15)  # nachgeholfen ist schon
        a.setze(ST, "off")
        await asyncio.sleep(0.1)
        a.setze(ST, "on")
        a.setze(KAL, "on")
        await asyncio.sleep(0.05)
        a.setze(WRS, "auto")
    await a.lauf(danach)
    check("nur der Merker von vorher geht aus; ein neuer und ein wieder eingeschalteter bleiben", (a.wert(LS), a.wert(ST), a.wert(KAL))
          == ("off", "on", "on"), a.rufe)


async def halten_neu_spaet(a, check):
    async def danach():
        await asyncio.sleep(ZK.MAX_S + 0.15)
        a.setze(HALTEN, "on")
        a.setze(WRS, "auto")
    await a.lauf(danach)
    check("läuft Laden & Halten wieder, bleibt sein Merker, auch wenn die Sperre gerade nicht steht", a.wert(LS) == "on", a.rufe)


async def stufe_nie(a, check):
    a.ablehnen[ZP] = 99
    s = await a.lauf()
    check("höchstens zwei Versuche", a.rufe == [(ZP, "Aus")] * 2, a.rufe)
    check("„nicht alles“, offen: Zeitplan", (s.phase, s.offen, s.gestellt) == ("fehlgeschlagen", ["zp"], []), s.als_dict())
    check("im Logbuch: welche Stufe", "Stufe von Zeitplan noch „Aktiv“" in a.log[-1], a.log[-1])


async def stufe_wieder_an(a, check):
    async def wieder():
        await asyncio.sleep(0.05)
        a.setze(ZP, "Aktiv")
    a.setze(ST, "on")  # damit der Ablauf noch etwas zu tun hat
    a.setze(WRS, "unavailable")
    await a.lauf(wieder)
    check("stellt sie jemand währenddessen selbst auf „Aktiv“, bleibt sie so", a.wert(ZP) == "Aktiv" and a.rufe.count((ZP, "Aus")) == 1, a.rufe)


async def main():
    an, sperrt = {ZP: "Aktiv", HALTEN: "on", MODUS: "Laden aus Netz"}, {LS: "on", WRS: "block_charging"}
    await asyncio.gather(
        fall("Nichts läuft", nichts), fall("Alles läuft", ganz, **an),
        fall("Steuermodus nicht lesbar", nicht_lesbar, **{LS: "on", WRS: "unavailable"}),
        fall("Steuermodus erst nicht lesbar", kommt_zurueck, **{LS: "on", WRS: "unavailable"}),
        fall("Sperre, Schreiben scheitert", schreiben_scheitert, **sperrt), fall("Sperre hängt", geht, **sperrt),
        fall("Entladegrenze, träge", spaet, **{KAL: "on", WRS: "discharge_limit"}),
        fall("Entladegrenze, keine Wirkung", zu_spaet, **{KAL: "on", WRS: "discharge_limit"}),
        fall("Beide Merker an", beide_merker, **sperrt, **{ST: "on"}), fall("Akku-Steuerung beobachtet nur", nur_beobachtet, **sperrt),
        fall("Wechselrichter nur gelesen", trocken, **sperrt), fall("Laden & Halten startet neu", halten_neu, **{HALTEN: "on", LS: "on", WRS: "unavailable"}),
        fall("Stufe einmal abgelehnt", stufe_einmal, **{ZP: "Aktiv"}), fall("Stufe immer abgelehnt", stufe_nie, **{ZP: "Aktiv"}),
        fall("Stufe einmal abgelehnt, Wechselrichter weicht ab", stufe_und_wr, **{ZP: "Aktiv", WRS: "block_discharging"}),
        fall("Stufe angenommen, aber ohne Wirkung", stufe_ohne_wirkung, **{ZP: "Aktiv"}),
        fall("Merker nach dem Nachhelfen", neue_marken, **{LS: "on", ST: "on", WRS: "unavailable"}),
        fall("Laden & Halten startet nach dem Nachhelfen", halten_neu_spaet, **{LS: "on", WRS: "unavailable"}),
        fall("Stufe wieder eingeschaltet", stufe_wieder_an, **{ZP: "Aktiv"}),
        fall("Laden & Halten gleich wieder an", halten_gleich_wieder, **WARTET, **{HALTEN: "on"}),
        fall("Laden neu begonnen", laden_neu, **WARTET, **{MODUS: "Entladen"}),
        fall("Zeitplan neu begonnen", zeitplan_neu, **WARTET, **{ZP: "Aktiv", HALTEN: "on"}))
    await fall("Skript zum Zurücksetzen", skript)


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
