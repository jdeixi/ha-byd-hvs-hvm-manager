"""Stufe 5 (Kostal, SMA): Nur die Akku-Steuerung und die Hand steuern den Akku. Mit echtem Home Assistant und dem ganzen
Eintrag von 2.0, gegen den Nachbau auf 127.0.0.1. Braucht das HA-Image:

    docker run --rm --network none -v "$PWD:/w:ro" -w /w --entrypoint python \\
        ghcr.io/home-assistant/home-assistant:<tag> dev/test_steuern_nur_steuerung.py

Je Hersteller, jede Funktion steht dabei auf „Aktiv“:

1. Ohne Häkchen erreicht nichts ``wr_steuern``, auch die Akku-Steuerung und die Hand nicht.
2. Mit Freigabe bleibt jede Funktion, die mit den Steuer-Entitäten arbeitet, bei „Nur beobachten“. Was sie stellen wollte
   (Akku-Modus, Auswahl, Leistungen), landet nur im Logbuch. Laden & Halten läuft dazu mit seinem echten Ablauf, und das
   fällige Vollladen erinnert nur. Als Grund gegen den Gerätetest zählt es nicht.
3. Der Akku-Modus steht nur dann auf „Laden aus Netz“ oder „Entladen“, wenn ihn ein Mensch gestellt hat.
4. Gegenproben: Die Akku-Steuerung kommt durch, die Hand auch – und eine Funktion käme durch, bliebe sie nicht gesperrt.
5. Was ``wr_steuern`` der Akku-Steuerung ablehnt, meldet es einmal mit dem Grund; der Akku-Modus geht auf „Automatik“. Die
   Akku-Steuerung sagt dazu nicht noch „versucht es alle 5 Minuten wieder“; nach jedem anderen Fehler sagt sie es.
"""
import ast
import asyncio
from dataclasses import fields, is_dataclass
from datetime import timedelta
import importlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import re
import sys
import tempfile
import traceback

from homeassistant import bootstrap, runner
from homeassistant.core import Context, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

WURZEL = Path(__file__).resolve().parent.parent
QUELLE = WURZEL / "custom_components" / "byd_hvs_manager"
PAKET = "custom_components.byd_hvs_manager"
EINTRAG = "steuerntest"
HELFER, LADEN_AN, SOC = "input_select.akku_modus", "input_boolean.akku_laden_halten", "sensor.byd_state_of_charge"
H_AUTO, H_LADEN, H_ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"
MODI = ("block_discharging", "block_charging", "charge_from_grid", "discharge_to_grid", "pv_charge_limit", "discharge_limit",
        "charge_and_discharge_limit")
OPTIONEN = {
    "kostal": {"wr_geraet": 71, "kt_ui": "01.30.12092", "kt_wartezeit": 180, "wr_steuern_netz": True, "kt_erlaubt": True,
               "kt_bestaetigt": True},
    "sma": {"wr_geraet": 3, "smt_erlaubt": True, "smt_bestaetigt": True},
}
# Entitäten, die sonst ein Fronius bzw. ein anderer Zähler liefert: Damit baut jede Funktion ihren Ablauf
FREMDE = {"lh_reserve": ("number.t_reserve", 10, {"min": 5, "max": 100}), "lb_pv_grenze": ("number.t_pv_grenze", 12800, {}),
          "kh_entladegrenze": ("number.t_entladegrenze", 12800, {}), "nz_optimierung": ("select.t_optimierung", "auto", {}),
          "nz_einspeisung": ("number.t_einspeisung", 0, {}), "sp_zaehler": ("sensor.t_bezug", 1000, {}),
          "sp_netzleistung": ("sensor.t_netz", 300, {}), "pl_preis": ("sensor.t_preis", 0.2, {}),
          "pl_prognose_morgen": ("sensor.t_prognose", 3, {}),
          "lb_zelle_max": ("sensor.t_zelle_max", 3.32, {}), "eb_zelle_min": ("sensor.t_zelle_min", 3.29, {}),
          "ag_spreizung": ("sensor.t_spreizung", 30, {})}
PORT = {"kostal": 8124, "sma": 8125}
fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""), flush=True)


def modul(name):
    return importlib.import_module(f"{PAKET}.{name}")


def nachbau(typ):
    spec = importlib.util.spec_from_file_location(f"nachbau_{typ}", WURZEL / "dev" / "nachbau" / f"{typ}_wr" / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    nb = m.Nachbau()
    nb.schreiben_erlaubt = True
    if typ == "kostal":
        nb.g1, nb.wartezeit_s = True, 180.0
        nb.werte[1080] = ("u16", 2)
    return nb


def helfer():
    """Dieselben Helfer, die die Karte anlegt."""
    karte = (QUELLE / "frontend" / "akku-steuerung-card.js").read_text(encoding="utf-8")
    erg = {}
    for eid, _namen, einstellung in json.loads(re.search(r"const AKS_HELPERS = (\[.*?\]);\n", karte)[1]):
        domain, name = eid.split(".")
        einstellung = {k: v for k, v in einstellung.items() if k not in ("icon", "initial")}
        erg.setdefault(domain, {})[name] = {**einstellung, **HELFER_START.get(eid, {})}
    return erg


HELFER_START = {
    "input_number.akku_ladeleistung": {"initial": 1500}, "input_number.akku_ziel_ladestand": {"initial": 80},
    "input_number.akku_hochstdauer": {"initial": 1}, "input_number.akku_vollladen_tage": {"initial": 14},
    "input_select.akku_vollladen": {"initial": "Aktiv"},
}


class Anlage:
    def __init__(self, typ):
        self.typ = typ
        self.gerufen = []  # was wr_steuern erreicht
        self.gestellt = []  # (Akku-Modus, hat ihn ein Mensch gestellt?)
        self.logbuch, self.meldungen = [], []
        self.nb = nachbau(typ)

    async def start(self, ordner):
        self.port = await self.nb.start()
        (ordner / "custom_components").mkdir()
        (ordner / "custom_components" / "byd_hvs_manager").symlink_to(QUELLE)
        (ordner / "configuration.yaml").write_text(json.dumps({
            "homeassistant": {"name": "Test", "time_zone": "Europe/Vienna", "language": "de"},
            "http": {"server_port": PORT[self.typ]}, "automation": [], "logger": {"default": "critical"}, **helfer(),
        }), encoding="utf-8")
        (ordner / ".storage").mkdir()
        self.sm, self.nl, self.ne = (f"select.{self.typ}_speicher_steuermodus", f"number.{self.typ}_netz_ladeleistung",
                                     f"number.{self.typ}_netz_entladeleistung")
        const = {k: v for k, v in _konstanten().items() if k.startswith("CONF_") and k.endswith("_STUFE")}
        self.optionen = {
            "abfrage_s": 0, "bmslog_h": "0", **{v: "aktiv" for v in const.values()}, "steuerung_ziel": "seitenleiste",
            **{k: eid for k, (eid, _wert, _attr) in FREMDE.items()}, "st_soc": SOC, "st_steuermodus": self.sm,
            "st_netz_laden": self.nl, "st_netz_entladen": self.ne, "wr_typ": self.typ, "wr_host": "127.0.0.1",
            "wr_port": self.port, "wr_anlage": 1234, **OPTIONEN[self.typ]}
        (ordner / ".storage" / "core.config_entries").write_text(json.dumps({
            "version": 1, "minor_version": 1, "key": "core.config_entries", "data": {"entries": [{
                "entry_id": EINTRAG, "domain": "byd_hvs_manager", "title": "BYD", "data": {}, "options": self.optionen,
                "source": "user", "version": 1, "minor_version": 2, "unique_id": None, "disabled_by": None,
                "pref_disable_new_entities": False, "pref_disable_polling": False}]}}), encoding="utf-8")
        hass = self.hass = await bootstrap.async_setup_hass(runner.RuntimeConfig(config_dir=str(ordner), skip_pip=True))
        for eid, wert, attr in FREMDE.values():
            hass.states.async_set(eid, str(wert), attr)
        for eid, wert in ((SOC, 57), ("sensor.byd_power", 0), ("sensor.byd_battery_voltage", 208), ("sensor.byd_towers", 1)):
            hass.states.async_set(eid, str(wert))
        hass.bus.async_listen("state_changed", self._zustand)
        hass.bus.async_listen("logbook_entry", callback(lambda ev: self.logbuch.append(ev.data["message"])))
        modul("wr_steuern")
        self._mithoeren()
        self.mensch = (await hass.auth.async_create_user("Test", group_ids=["system-admin"])).id
        await hass.async_start()
        await self.bis(lambda: self.entry.state.value == "loaded" and self.rt.wr.probe, "der Eintrag läuft")

    @callback
    def _zustand(self, ev):
        if ev.data["entity_id"] == HELFER and (neu := ev.data["new_state"]) is not None:
            self.gestellt.append((neu.state, neu.context.user_id is not None))

    def _mithoeren(self):
        """Alles, was ``wr_steuern`` erreicht, und jede Meldung in Home Assistant."""
        leser = modul("sma_lesen").Leser
        init = leser.__init__

        def ohne_abstand(selbst, *a, **kw):  # sonst dauert jede Lese-Probe 15 s
            init(selbst, *a, **kw)
            selbst.abstand_s = 0
        leser.__init__ = ohne_abstand
        klasse = modul("wr_steuern").WrSteuern
        for name, n in (("async_modus", 1), ("async_leistung", 2)):
            async def mit(selbst, *a, _echt=getattr(klasse, name), _n=n, **kw):
                self.gerufen.append(a[:_n])
                return await _echt(selbst, *a, **kw)
            setattr(klasse, name, mit)
        pn = importlib.import_module("homeassistant.components.persistent_notification")

        @callback
        def meldung(art, neue):
            if art in (pn.UpdateType.ADDED, pn.UpdateType.UPDATED):
                self.meldungen.extend(f"{m['title']}: {m['message']}" for m in neue.values())
        pn.async_register_callback(self.hass, meldung)

    @property
    def entry(self):
        return self.hass.config_entries.async_get_entry(EINTRAG)

    @property
    def rt(self):
        return self.entry.runtime_data

    def treiber(self):
        """Alle Funktionen des Eintrags; eine neue ist von selbst dabei."""
        basis = modul("treiber").Treiber
        return {n: t for n, t in ((f.name, getattr(self.rt, f.name)) for f in fields(self.rt)) if isinstance(t, basis)}

    def mit_steuer_entitaet(self, t):
        r = t.kern.r
        rollen = {getattr(r, f.name) for f in fields(r)} if is_dataclass(r) else set()
        return bool({self.sm, self.nl, self.ne} & {x for x in rollen if isinstance(x, str)})

    async def bis(self, bedingung, was, s=60.0):
        ende = self.hass.loop.time() + s
        while not bedingung():
            if self.hass.loop.time() > ende:
                check(f"{self.typ}: {was}", False, "kam nicht")
                return False
            await asyncio.sleep(0.05)
        return True

    async def dienst(self, name, eid, mensch=False, **daten):
        ctx = Context(user_id=self.mensch) if mensch else Context()
        try:
            await self.hass.services.async_call(*name.split("."), {"entity_id": eid, **daten}, blocking=True, context=ctx)
        except HomeAssistantError as err:
            return err
        return None

    async def neu(self, **optionen):
        """Einstellungen geändert: speichern und neu laden, wie nach dem Dialog."""
        self.optionen = {k: v for k, v in {**self.optionen, **optionen}.items() if v is not None}
        self.hass.config_entries.async_update_entry(self.entry, options=self.optionen)
        await self.hass.async_block_till_done()
        await self.hass.config_entries.async_reload(EINTRAG)
        await self.hass.async_block_till_done()
        await self.bis(lambda: self.entry.state.value == "loaded" and self.rt.wr.probe, "neu geladen")

    async def belegen(self, *ohne):
        """Ein Gerätetest, in dem alles folgte (``ohne``: diese Befehle nicht)."""
        TE, wr = modul("testergebnisse"), self.rt.wr
        await wr.async_probe()
        erg = [(TE.NETZLADEN, 500), (TE.NETZLADEN, 1500), (TE.NETZLADEN, 3000), (TE.ENTLADEN, 500), (TE.LADEN_SPERREN, 0),
               (TE.ENTLADEN_SPERREN, 0)]
        rueckfall = ([(TE.ENTLADEN, 185)] if self.typ == "kostal"
                     else [(TE.NETZLADEN, 309), (TE.ENTLADEN, 311), (TE.ENTLADEN_SPERREN, 309)])
        befunde = ({"A1": "sofort_weg", "A2": "steht", "A3": "regelt_selbst", "A4": "grenze_wirkt"} if self.typ == "kostal"
                   else {"T1": "wirkt_sofort"})
        lauf = TE.Lauf(teil=2, offen=(6900.0, 6800.0) if self.typ == "kostal" else None,
                       rueckfaelle=tuple(TE.Rueckfall(b, TE.FAELLT_ZURUECK, s) for b, s in rueckfall),
                       ergebnisse=tuple(TE.Ergebnis(b, TE.FOLGT, befohlen_w=w) for b, w in erg if b not in ohne),
                       befunde=tuple(TE.Befund(n, c) for n, c in befunde.items()))
        speicher = await modul("testspeicher").async_testspeicher(self.hass)
        speicher.daten = {}
        check(f"{self.typ}: Gerätetest eingetragen{' (ohne ' + ', '.join(ohne) + ')' if ohne else ''}",
              speicher.uebernehmen(wr.rahmen(), lauf, dt_util.utcnow()) == "gespeichert")

    # ---- was eine Funktion stellen könnte ----

    async def alles_versuchen(self, t):
        """Statt des Ablaufs der Funktion: jeder Aufruf, mit dem sich der Akku steuern ließe. → Wie viele sie machte."""
        A = modul("ablauf")
        aufrufe = ([A.Aufruf("input_select.select_option", HELFER, {"option": o}, weiter=True)
                    for o in (H_LADEN, H_ENTLADEN)]
                   + [A.Aufruf("select.select_option", self.sm, {"option": m}, weiter=True) for m in MODI]
                   + [A.Aufruf("number.set_value", eid, {"value": w}, weiter=True)
                      for eid, w in ((self.nl, 1500), (self.ne, 500))])
        fertig, n = asyncio.Event(), 0
        await self.bis(lambda: not t.beschaeftigt, f"{t.NAME} ist fertig")

        def ablauf(_welt, a):
            nonlocal n
            for s in aufrufe if a.id == "versuch" else ():
                yield s
                n += 1
            if a.id == "versuch":
                fertig.set()
        echt = t.kern.lauf
        t.kern.lauf = ablauf
        try:
            t.ausloesen(A.Ausloeser("versuch"))
            await asyncio.wait_for(fertig.wait(), 30)
        except asyncio.TimeoutError:
            pass
        finally:
            t.kern.lauf = echt
        return n, len(aufrufe)

    @staticmethod
    def raffen(kern):
        """Die Wiederholungen der Akku-Steuerung (sonst 2,5 min) in wenigen Sekunden."""
        A, echt = modul("ablauf"), kern.lauf

        def lauf(welt, a):
            gen, wert = echt(welt, a), None
            while True:
                try:
                    s = gen.send(wert)
                except StopIteration:
                    return
                if isinstance(s, A.Pause):
                    s = A.Pause(s.sekunden * 0.05)
                elif isinstance(s, A.Warte):
                    s = A.Warte(s.bedingung, s.timeout * 0.05)
                wert = yield s
        kern.lauf = lauf

    def leer(self):
        """Nichts kam an: kein Aufruf an ``wr_steuern``, keine Schreib-Anfrage am Nachbau (auch keine abgelehnte)."""
        return not self.gerufen and not self.nb.schreiben

    def neu_zaehlen(self):
        for liste in (self.gerufen, self.gestellt, self.nb.schreiben, self.nb.geschrieben_werte):
            liste.clear()

    def spur(self):
        return (f"gerufen {self.gerufen[:4]}, geschrieben {self.nb.geschrieben_werte[:4]}, Schreib-Anfragen "
                f"{len(self.nb.schreiben)}, Akku-Modus {self.gestellt}")


def _konstanten():
    baum = ast.parse((QUELLE / "const.py").read_text(encoding="utf-8"))
    return {z.targets[0].id: z.value.value for z in baum.body
            if isinstance(z, ast.Assign) and isinstance(z.targets[0], ast.Name) and isinstance(z.value, ast.Constant)}


async def pruefen(typ, ordner):
    a = Anlage(typ)
    await a.start(ordner)
    alle = a.treiber()
    check(f"{typ}: jede Funktion steht auf „Aktiv“ und hat alles, was sie braucht",
          len(alle) >= 18 and all(t.stufe == "aktiv" and t.kern is not None for t in alle.values()),
          ", ".join(n for n, t in alle.items() if t.stufe != "aktiv" or t.kern is None) or len(alle))
    a.gestellt.clear()

    # 1. ohne Häkchen
    check(f"{typ}, ohne Häkchen: die Akku-Steuerung beobachtet nur", a.rt.steuerung.wirksam() == "beobachten")
    for name, t in a.treiber().items():
        if a.mit_steuer_entitaet(t):
            n, von = await a.alles_versuchen(t)
            if n != von:
                check(f"{typ}, ohne Häkchen: {name} machte alle Aufrufe", False, f"{n} von {von}")
    await a.dienst("input_select.select_option", HELFER, True, option=H_LADEN)
    await a.bis(lambda: any("würde" in x and "charge_from_grid" in x for x in a.logbuch), "die Akku-Steuerung will laden")
    await a.dienst("input_select.select_option", HELFER, True, option=H_AUTO)
    for m in (*MODI, "auto"):
        await a.dienst("select.select_option", a.sm, True, option=m)
    for eid in (a.nl, a.ne):
        await a.dienst("number.set_value", eid, True, value=1500)
    await asyncio.sleep(2)
    check(f"{typ}, ohne Häkchen: null Aufrufe, null Schreib-Anfragen", a.leer(), a.spur())

    # 2. mit Freigabe
    await a.belegen()
    a.logbuch.clear()
    await a.neu(wr_steuern_erlaubt=True, wr_steuern_allein=True)
    frei = await a.bis(lambda: a.rt.steuerung.wirksam() == "aktiv", "mit Freigabe wirkt die Akku-Steuerung")
    check(f"{typ}, mit Freigabe: Die Akku-Steuerung ist wirksam „Aktiv“", frei)
    a.neu_zaehlen()
    fremd = {n: t for n, t in a.treiber().items() if n != "steuerung" and a.mit_steuer_entitaet(t)}
    mindestens = {"halten", "ladesperre", "lade_bremse", "lade_grenze", "sanft", "netzziel", "lastspitzen", "kalib"}
    check(f"{typ}: geprüft werden {', '.join(fremd)}", mindestens <= set(fremd))
    offen = {n for n, t in a.treiber().items() if t.WR_FREI}
    check(f"{typ}: freigegeben ist nur die Akku-Steuerung", offen == {"steuerung"}, offen)
    for name, t in fremd.items():
        n, von = await a.alles_versuchen(t)
        await asyncio.sleep(0.3)
        check(f"{typ}: {name} bleibt bei „Nur beobachten“ und erreicht nichts",
              n == von and t.wirksam() == "beobachten" and a.leer() and not a.gestellt, f"{n} von {von}, {a.spur()}")
        a.neu_zaehlen()

    # Laden & Halten eingeschaltet, wie es Zeitplan, Strompreis, Winter-Schonung und Ausgleich tun: echter Ablauf
    a.logbuch.clear()
    morgen = (dt_util.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    await a.dienst("input_datetime.set_datetime", "input_datetime.akku_halten_bis", datetime=morgen)
    await a.dienst("input_boolean.turn_on", LADEN_AN)
    wollte = await a.bis(lambda: any("würde" in x and H_LADEN in x for x in a.logbuch), "Laden & Halten will laden")
    await asyncio.sleep(1)
    check(f"{typ}: Laden & Halten will laden, der Akku-Modus bleibt und nichts kommt an",
          wollte and a.leer() and not a.gestellt, a.spur())
    await a.dienst("input_boolean.turn_off", LADEN_AN)
    await asyncio.sleep(1)

    # Vollladen fällig
    voll = a.rt.vollladen
    FK = modul("funktionen_kern")
    check(f"{typ}: Vollladen erinnert auch mit Freigabe nur und zählt nicht als Grund gegen den Gerätetest",
          voll.nur_erinnern and modul("vollladen").ohne_steuerung(a.hass, a.optionen)
          and not any("vollladen" in x for x in FK.aktive(a.rt)), FK.aktive(a.rt))
    nur_erinnern = type(voll).nur_erinnern
    type(voll).nur_erinnern = False
    check(f"{typ}: … und täte es, sobald es selbst lädt", any("vollladen" in x for x in FK.aktive(a.rt)), FK.aktive(a.rt))
    type(voll).nur_erinnern = nur_erinnern
    alt = (dt_util.now() - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S")
    await a.dienst("input_datetime.set_datetime", "input_datetime.akku_zuletzt_voll", datetime=alt)
    await a.dienst("input_select.select_option", "input_select.akku_vollladen", option="Aktiv")
    a.meldungen.clear()
    gleich = dt_util.now() + timedelta(seconds=65)  # die nächste volle Minute, mindestens 5 s entfernt
    a.hass.config_entries.async_update_entry(a.entry, options={**a.optionen, "vl_pruefzeit": gleich.strftime("%H:%M:00")})
    erinnert = await a.bis(lambda: any("oll" in m for m in a.meldungen), "die Erinnerung ans Vollladen", 80)
    await asyncio.sleep(2)
    check(f"{typ}: Vollladen fällig → nur die Erinnerung", erinnert and a.leer() and not a.gestellt
          and a.hass.states.get("input_boolean.akku_vollladen_eingriff").state == "off", f"{a.meldungen}, {a.spur()}")

    # 3. und 4. Gegenproben: Akku-Steuerung, Hand, eine freigegebene Funktion
    await a.dienst("input_select.select_option", HELFER, True, option=H_LADEN)
    await a.bis(lambda: ("charge_from_grid",) in a.gerufen and len(a.nb.geschrieben_werte) >= 3, "die Akku-Steuerung lädt")
    check(f"{typ}: Die Akku-Steuerung erreicht wr_steuern und der Nachbau bekommt Register",
          ("charge_from_grid",) in a.gerufen and a.nb.geschrieben_werte, a.spur())
    await a.dienst("input_select.select_option", HELFER, True, option=H_AUTO)
    await a.bis(lambda: a.gerufen[-1:] == [("auto",)] or not a.rt.wr.steuern.laeuft, "die Akku-Steuerung endet")
    await a.bis(lambda: not a.rt.wr.steuern.laeuft and not a.rt.steuerung.beschaeftigt, "der Akku ist wieder frei")
    a.gerufen.clear()
    err = await a.dienst("select.select_option", a.sm, True, option="block_discharging")
    check(f"{typ}: Die Hand erreicht wr_steuern", err is None and a.gerufen == [("block_discharging",)], err or a.spur())
    await a.dienst("select.select_option", a.sm, True, option="auto")
    await a.bis(lambda: not a.rt.wr.steuern.laeuft, "die Hand gibt frei")
    check(f"{typ}: Den Akku-Modus stellte nur der Mensch auf „Laden aus Netz“ oder „Entladen“",
          all(mensch for stand, mensch in a.gestellt if stand != H_AUTO) and (H_LADEN, True) in a.gestellt, a.gestellt)
    a.gerufen.clear()
    a.rt.halten.wirksam = lambda: "aktiv"
    await a.alles_versuchen(a.rt.halten)
    check(f"{typ}: Gegenprobe – ohne die Sperre käme Laden & Halten durch",
          len(a.gerufen) >= 1 and any(not mensch for stand, mensch in a.gestellt if stand != H_AUTO), a.spur())
    del a.rt.halten.wirksam
    await a.dienst("input_select.select_option", HELFER, True, option=H_AUTO)
    await a.dienst("select.select_option", a.sm, True, option="auto")

    # 5. abgelehnt: Netzladen ist nicht belegt
    await a.belegen(modul("testergebnisse").NETZLADEN)
    await a.neu()
    await a.bis(lambda: a.rt.steuerung.wirksam() == "aktiv", "die Sperren sind frei")
    a.raffen(a.rt.steuerung.kern)
    a.neu_zaehlen(), a.meldungen.clear()
    for mal in (1, 2):
        await a.dienst("input_select.select_option", HELFER, True, option=H_LADEN)
        await a.bis(lambda: a.hass.states.get(HELFER).state == H_AUTO, "der Akku-Modus geht auf „Automatik“")
        await a.bis(lambda: not a.rt.steuerung.beschaeftigt, "die Akku-Steuerung hat alle Versuche hinter sich")
        check(f"{typ}: abgelehnt, {mal}. Mal: Akku-Modus auf „Automatik“, auch die weiteren Versuche schreiben nichts",
              len(a.gerufen) >= mal and not a.nb.schreiben and a.hass.states.get(HELFER).state == H_AUTO, a.spur())
    meldungen = list(a.meldungen)
    err = await a.dienst("select.select_option", a.sm, True, option="charge_from_grid")
    grund = (getattr(err, "translation_placeholders", None) or {}).get("grund")
    check(f"{typ}: … und der Grund steht in genau einer Meldung", bool(grund) and sum(grund in m for m in meldungen) == 1,
          f"Grund: {grund}, Meldungen: {meldungen}")
    wieder = "alle 5 Minuten wieder"
    check(f"{typ}: … ohne „versucht es {wieder}“", len(meldungen) == 1 and wieder not in "".join(meldungen), len(meldungen))

    # … und scheitert es, ohne dass 2.0 ablehnt, meldet es die Akku-Steuerung
    async def kaputt(*_a, **_kw):
        raise HomeAssistantError("kaputt")
    a.meldungen.clear()
    a.rt.wr.steuern.async_modus = kaputt
    await a.dienst("input_select.select_option", HELFER, True, option=H_LADEN)
    gemeldet = await a.bis(lambda: any(wieder in m for m in a.meldungen), "der Fehler wird gemeldet")
    check(f"{typ}: anderer Fehler: „versucht es {wieder}“, der Akku-Modus bleibt",
          gemeldet and len(a.meldungen) == 1 and a.hass.states.get(HELFER).state == H_LADEN, a.meldungen)
    del a.rt.wr.steuern.async_modus
    await a.hass.async_stop(force=True)
    await a.nb.stop()


def schreiber():
    """Welche Abläufe stellen den Akku-Modus? Kommt einer dazu, gehört er oben geprüft."""
    erg = set()
    for datei in sorted(QUELLE.glob("*_kern.py")):
        for k in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if (isinstance(k, ast.Call) and isinstance(k.func, ast.Name) and k.func.id == "Aufruf" and len(k.args) > 2
                    and isinstance(k.args[1], ast.Attribute) and k.args[1].attr == "modus"):
                option = ast.unparse(k.args[2])
                if "AUTOMATIK" not in option:
                    erg.add(datei.name.removesuffix("_kern.py"))
    return erg


async def main():
    if len(sys.argv) > 1:
        logging.disable(logging.CRITICAL)
        with tempfile.TemporaryDirectory() as ordner:
            try:
                await pruefen(sys.argv[1], Path(ordner))
            except Exception:  # sonst schluckt ihn der Fänger von Home Assistant
                traceback.print_exc(file=sys.stdout)
                check("Lauf bis zum Ende", False)
    else:
        check("Den Akku-Modus auf etwas anderes als „Automatik“ stellen nur Laden & Halten und Vollladen",
              schreiber() == {"laden_halten", "vollladen"}, schreiber())
        laeufe = [await asyncio.create_subprocess_exec(sys.executable, __file__, typ, stdout=asyncio.subprocess.PIPE,
                                                       stderr=asyncio.subprocess.STDOUT) for typ in PORT]
        global fehler, gesamt
        for lauf, (aus, _) in zip(laeufe, await asyncio.gather(*(x.communicate() for x in laeufe))):
            text = aus.decode()
            print(text, end="")
            gut, schlecht = len(re.findall("^✓ ", text, re.M)), len(re.findall("^✗ ", text, re.M))
            gesamt += gut + schlecht
            fehler += schlecht
            if lauf.returncode not in (0, 1) or (lauf.returncode == 1 and not schlecht) or not gut:
                check("Lauf bis zum Ende", False, f"Ende mit {lauf.returncode}")
        print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
    sys.stdout.flush()
    os._exit(1 if fehler else 0)  # Home Assistant lässt Threads zurück


if __name__ == "__main__":
    asyncio.run(main())
