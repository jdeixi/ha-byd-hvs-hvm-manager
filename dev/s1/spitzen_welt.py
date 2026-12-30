"""Prüfstand S-1 für „Spitzen kappen ohne Web-Zugang“ (Z-117): Anlage, die anderen Funktionen und die zwei Ausführer.

Übernommen aus dem Ablauf-Test von 1.x (``dev/akku-steuerung/test_spitzen_modbus.py``, Stand 7ff9eae, B-172). Neu ist nur, dass dieselbe
Welt den Blueprint oder den Kern treibt (``Blueprint``, ``Kern``) und beide dieselbe Spur schreiben.

Die Automation läuft in Sekunden-Schritten gegen eine einfache Anlage: Haus, Akku, Netz und ein Wechselrichter mit Steuermodus und
Entladebegrenzung. Die Zahl gibt es nur in „discharge_limit“; beim Wählen steht sie auf dem Maximum. Akku-Steuerung, Laden & Halten,
Lade-Bremse und Kalibrierhilfe sind so weit nachgebaut, wie sie am Wechselrichter schreiben und ihre Merker setzen. Werte sind erfunden.

- Jeder eigene Befehl kann verspätet (jeder für sich, auch einer nach dem anderen überholt) oder gar nicht ankommen. Der Nachbau merkt sich,
  von wem der Steuermodus gerade ist: Steht eine eigene Sperre oder Begrenzung ohne eigenen Merker da, ist der Ablauf nicht bestanden.
- Regeln, die in JEDEM Ablauf gelten (siehe ``regeln``): Sperren, Begrenzen und Regeln nur bei „Aktiv“, eingeschaltet, Akku-Modus „Automatik“
  und ohne andere Funktion; nie eine Zahl unter 500 W; höchstens ein Zahlenschritt je Minute; nie „auto“, wenn der Steuermodus einem anderen
  gehört; Merker höchstens 120 Zeichen und nur mit den vereinbarten Schlüsseln; Logbuch-Texte passen zu AKS_REV in der Karte; höchstens eine
  Meldung in 30 min je Eingriff. Zahlenschritt = ein neuer Wert. Ein weiterer Versuch mit demselben Wert und das Maximum beim Lösen (direkt
  vor „auto“) zählen nicht.
- Wie in Home Assistant: oberste Variablen und Bedingungen beim Auslösen, mode: queued mit max, Variablen (auch „wait“) aus inneren Blöcken
  gelten außen nicht, ein Fehler in einer Vorlage oder in einem Dienst ohne continue_on_error beendet den Lauf (hier: nicht bestanden).
"""
from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welt import KOMPONENTE, kern_laden  # noqa: E402

A = kern_laden("ablauf")
SM = kern_laden("spitzen_modbus_kern")

STUFE, WERTE, MONATE, MERKER = "input_select.stufe", "input_text.werte", "input_text.monate", "input_text.merker"
MODUS, HOLD, HMARK, BREMSE, KALIB = "input_select.modus", "input_boolean.halten", "input_boolean.halten_sperre", "input_boolean.bremse", "input_boolean.kalib"
NETZZIEL, HAND = "input_text.netzziel", "input_datetime.hand"
SOC, NETZ, POWER = "sensor.soc", "sensor.netz", "sensor.akku"
WR, ZAHL, BACKUP, STATUS = "select.steuer", "number.entladen", "binary_sensor.backup", "sensor.netzstatus"
ALLE = (SOC, POWER)  # byd_hvs macht alle seine Sensoren zugleich „nicht verfügbar“
AUTO, BLOCK, LIMIT, PV, LADEN, ENTLADEN = "auto", "block_discharging", "discharge_limit", "pv_charge_limit", "charge_from_grid", "discharge_to_grid"
OPT = [AUTO, BLOCK, LIMIT, PV, LADEN, ENTLADEN, "block_charging"]
STEUER = {"Automatik": AUTO, "Laden aus Netz": LADEN, "Entladen": ENTLADEN}
ABW = {"Automatik": [LADEN, ENTLADEN], "Laden aus Netz": [AUTO, ENTLADEN, BLOCK], "Entladen": [AUTO, LADEN, BLOCK]}
EIN = dict(grid_power_entity=NETZ, soc_entity=SOC, power_entity=POWER, storage_mode_entity=WR, discharge_limit_entity=ZAHL, stage_entity=STUFE,
           values_entity=WERTE, months_entity=MONATE, memo_entity=MERKER, mode_entity=MODUS, hold_entity=HOLD, hold_block_marker_entity=HMARK,
           brake_active_entity=BREMSE, cal_active_entity=KALIB, grid_target_memo_entity=NETZZIEL, manual_entity=HAND, backup_entities=[BACKUP],
           grid_status_entities=[STATUS], release_actions=[{"action": "script.raten"}],
           notify_actions=[{"action": "notify.x", "data": {"title": "{{ title }}", "message": "{{ message }}"}}])
T0 = datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc)
AN = '{"l":2000,"la":0,"ka":0,"k":[[24,500],[15,1200],[10,1900]],"m":[1,2,3,10,11,12],"kd":1,"s":20}'  # wie die Karte
AUS = AN.replace('"kd":1', '"kd":0')
WELT = None

# Einordnung der Logbuch-Texte: aus der (gespiegelten) Karte gelesen, damit sie nie auseinanderlaufen
_karte = (KOMPONENTE / "frontend" / "akku-steuerung-card.js").read_text(encoding="utf-8")
_rev = _karte[_karte.index("const AKS_REV = {"):]
WARN, WOULD, DID = (re.compile(re.search(p, _rev)[1], fl) for p, fl in ((r"warn: /(.+?)/i,", re.I), (r"would: /(.+?)/i,", re.I), (r"peaks: /(.+?)/,", 0)))


def art(m):
    return "warn" if WARN.search(m) else "would" if WOULD.search(m) else "did" if DID.search(m) else ""


def St(**kw):
    return SimpleNamespace(**kw)


class Welt:
    """bedarf, soc: Zahl oder Funktion Sekunde → Wert (bedarf = was das Haus über die Sonne hinaus braucht, in W).
    ereignisse: [(Sekunde, Funktion(welt))]; ausfall: [(von, bis, Sensoren)]; fehlt: Entitäten, die es nicht gibt; neustart, absturz: [(aus, an)] –
    nach einem Absturz stehen in den Helfern die zuletzt gesicherten Werte (alle 15 min oder mit homeassistant.save_persistent_states);
    verzug: Sekunden, bis ein eigener Befehl ankommt – Zahl oder Funktion (nr, was, wert) → Sekunden, None (kommt nie an) oder "fehler"
    (der Dienst meldet einen Fehler); seit: Entität → wie viele Sekunden sie beim Start schon so steht (sonst eine Stunde)."""

    def __init__(self, aus, bedarf=400, soc=15, stufe="Aktiv", werte=AN, monate="", merker="", wr=AUTO, zahl=None, modus="Automatik", ereignisse=(),
                 ausfall=(), fehlt=(), neustart=(), kw=False, zahl_max=12800, verzug=1, optionen=OPT, seit=None, st=None, t0=T0, hand=0, besitzer=None,
                 kalib_will=False, zahl_da=True, absturz=(), halt_warte=20, nach=1):
        self.aus, self.t, self.t0, self.v = aus, 0, t0, 0
        self.bedarf, self.soc, self.kw, self.max, self.optionen, self.verzug = bedarf, soc, kw, zahl_max, optionen, verzug
        self.ereignisse, self.ausfall, self.fehlt = sorted(ereignisse, key=lambda x: x[0]), [(a, b, set(s), *x) for a, b, s, *x in ausfall], set(fehlt)
        self.neustart, self.hand, self.ha_aus, self.zahl_da = list(neustart), hand, False, zahl_da
        self.z, self.offen, self.fuer, self.warte, self.lauf, self.notstrom_war = {}, [], [], [], None, False
        self.gesichert_um = []
        self.befehle, self.log, self.notiz, self.fehler, self.verstoss, self.merker, self.verlauf, self.raten = [], [], [], [], [], [], [], []
        self.laeufe, self.ankunft = [], []
        self.absturz, self.halt_warte, self.nach = list(absturz), halt_warte, nach  # nach: so lange brauchen die Befehle der anderen
        self.echt, self.echt_w, self.wr_weg = wr, zahl if zahl is not None else zahl_max, False
        self.verloren = {}  # wessen Merker ein Absturz gelöscht hat: {Besitzer: Sekunde}
        self.besitzer = besitzer or ("wir" if wr in (BLOCK, LIMIT) and merker else "fremd" if wr != AUTO else "")
        self.st_jobs, self.lh_jobs, self.bremse_will, self.bremse_zaeh, self.kalib_will = [], [], False, False, kalib_will
        self.auf = [self.a_steuerung(), self.a_halten(), self.a_bremse(), self.a_kalib()]
        alt = self.jetzt - timedelta(hours=1)
        for e, v in {STUFE: stufe, WERTE: werte, MONATE: monate, MERKER: merker, MODUS: modus, HOLD: "off", HMARK: "off", BREMSE: "off", KALIB: "off",
                     NETZZIEL: "", HAND: "2026-01-01 00:00:00", WR: wr, ZAHL: "unavailable", BACKUP: "off", STATUS: "on_grid",
                     SOC: "0", NETZ: "0", POWER: "0", **(st or {})}.items():
            if e not in self.fehlt:
                self.z[e] = St(state=str(v), last_changed=alt - timedelta(seconds=0) if e not in (seit or {}) else self.jetzt - timedelta(seconds=seit[e]),
                               last_reported=self.jetzt)
        self.sichern()
        self.states = Zustaende(self)
        self.glob = dict(states=self.states, now=lambda: self.jetzt, is_state=lambda e, v: (self.zustand(e) or St(state=None)).state == v,
                         state_attr=self.attr, none=None, timedelta=timedelta)
        self.ha_aus = True  # erste Werte ohne Auslöser
        self.zeige_wr(), self.fuehler()
        for e in (SOC, NETZ, POWER, ZAHL):
            if e in self.z:
                self.z[e].last_changed = alt
        self.ha_aus = False

    @property
    def jetzt(self):
        return self.t0 + timedelta(seconds=self.t)

    def sichern(self):
        self.gesichert = {e: z.state for e, z in self.z.items() if e.startswith("input_")}

    # ---- Zustände ----
    def zustand(self, e):
        if not isinstance(e, str) or "." not in e:
            raise ValueError(f"Invalid entity ID '{e}'")
        if e in self.fehlt:
            return None
        return self.z[e]  # eine Entität, die der Nachbau nicht kennt, ist ein Fehler

    def ist(self, e):
        return self.z[e].state if e in self.z else "unknown"

    def attr(self, e, a):
        z = self.zustand(e)
        if z is None or z.state == "unavailable":
            return None
        return {(ZAHL, "max"): self.max, (NETZ, "unit_of_measurement"): "kW" if self.kw else "W", (POWER, "unit_of_measurement"): "kW" if self.kw else "W",
                (WR, "options"): self.optionen, (HAND, "timestamp"): self.hand}.get((e, a))

    def setze(self, e, v):
        if e in self.fehlt:
            return
        v, alt = str(v), self.z[e]
        if alt.state == v:
            alt.last_reported = self.jetzt
            return
        self.v += 1
        self.z[e] = St(state=v, last_changed=self.jetzt, last_reported=self.jetzt)
        if e == MERKER:
            self.merker.append((self.t, v))
        if e == WR:
            self.verlauf.append((self.t, v, self.besitzer))
        if self.ha_aus:
            return
        self.aus.auf_zustand(self, e, alt.state, v)

    # ---- Anlage ----
    def bedarf_jetzt(self):
        return self.bedarf(self.t) if callable(self.bedarf) else self.bedarf

    def akku_w(self):
        b = self.bedarf_jetzt()
        if self.echt == LADEN:
            return -2500
        if self.echt == ENTLADEN:
            return 2500
        if self.echt == BLOCK:
            return min(b, 0)
        return min(b, self.echt_w) if self.echt == LIMIT else b

    def fuehler(self):
        p = self.akku_w()
        soc, netz = self.soc(self.t) if callable(self.soc) else self.soc, self.bedarf_jetzt() - p
        for e, v in ((SOC, soc), (NETZ, netz / 1000 if self.kw else netz), (POWER, p / 1000 if self.kw else p)):
            if e in self.fehlt:
                continue
            self.setze(e, next(((x or ["unavailable"])[0] for a, b, s, *x in self.ausfall if a <= self.t < b and e in s), v))

    def zeige_wr(self):
        self.setze(WR, "unavailable" if self.wr_weg else self.echt)
        self.setze(ZAHL, str(float(self.echt_w)) if self.echt == LIMIT and not self.wr_weg and self.zahl_da else "unavailable")

    def stelle(self, option, wer):  # der Befehl ist im Wechselrichter angekommen
        if option == LIMIT and self.echt != LIMIT:
            self.echt_w = self.max
        if not (wer == "wir" and option == self.echt and self.besitzer not in ("", "wir")):  # stellt nichts um: gehört weiter dem anderen
            self.besitzer = wer
        self.echt = option
        self.verlauf.append((self.t, option, wer))
        self.zeige_wr(), self.fuehler()

    def eigener(self, was, v):  # ein Befehl dieser Automation kommt an
        self.ankunft.append((self.t, was, v))
        self.stelle(v, "wir") if was == "modus" else self.stelle_zahl(v)

    def stelle_zahl(self, w):
        if self.echt == LIMIT:
            self.echt_w = w
            self.zeige_wr(), self.fuehler()

    def sende(self, wer, option, nach=None):
        self.offen.append((self.t + (nach or self.nach), lambda: self.stelle(option, wer)))

    # ---- die anderen Funktionen (nur, was am Wechselrichter und an ihren Merkern passiert) ----
    def an(self, e):
        return self.ist(e) == "on"

    def notstrom(self):
        return self.an(BACKUP) or self.ist(STATUS) in ("off_grid", "off_grid_operating")

    def seit(self, e):
        return (self.jetzt - self.z[e].last_changed).total_seconds()

    def versuche(self, wer, option, n, noch=lambda: True):
        for i in range(1, n + 1):
            if not noch():
                return
            self.sende(wer, option)
            for _ in range(10):
                yield
                if self.ist(WR) == option:
                    return
            for _ in range(i * 10 if i < n else 0):
                yield

    def a_steuerung(self):  # nach einem Moduswechsel immer schreiben, alle 5 Minuten prüfen (rf_abw), im Handbetrieb nichts korrigieren
        while True:
            if not self.st_jobs:
                yield
                continue
            job, modus = self.st_jobs.pop(0), self.ist(MODUS)
            haelt = lambda: self.an(HOLD) and self.an(HMARK)
            if job == "pruefung" and (self.seit(MODUS) <= 120 or self.hand > self.jetzt.timestamp() or self.ist(WR) not in ABW.get(modus, [])):
                continue
            if modus not in STEUER or (modus == "Automatik" and haelt() and self.ist(WR) == BLOCK):
                continue
            yield from self.versuche("steuerung", STEUER[modus], 5, lambda: not (STEUER[modus] == AUTO and self.ist(WR) == BLOCK and haelt()))

    def a_halten(self):  # über die Entladesperre: Merker zuerst, 20 s später sperren (auch, wenn schon gesperrt ist), alle 5 Minuten Abgleich
        while True:
            if not self.lh_jobs:
                yield
                continue
            job = self.lh_jobs.pop(0)
            darf = lambda: self.an(HOLD) and self.an(HMARK) and self.ist(MODUS) == "Automatik" and not self.an(BREMSE) and not self.notstrom()
            if job == "start" and self.an(HOLD):
                self.setze(HMARK, "on")
                for _ in range(self.halt_warte):
                    if self.an(HOLD):
                        yield
                if darf():
                    yield from self.versuche("halten", BLOCK, 5, darf)
            elif self.an(HMARK) and (not self.an(HOLD) or self.notstrom()):
                self.setze(HOLD, "off")
                if self.ist(WR) == BLOCK:
                    yield from self.versuche("halten", AUTO, 5, lambda: self.ist(WR) == BLOCK)
                elif self.ist(WR) == AUTO and self.ist(MODUS) == "Automatik":
                    self.sende("halten", AUTO)
                yield
                if self.ist(WR) not in (BLOCK, "unavailable"):
                    self.setze(HMARK, "off")
            elif job == "abgleich" and darf() and self.seit(MODUS) > 120 and self.ist(WR) not in (BLOCK, LADEN, ENTLADEN, "unavailable"):
                yield from self.versuche("halten", BLOCK, 5, darf)

    def a_bremse(self):  # stellt um, dann erst ihr Merker; steht etwas anderes da, setzt sie sich zurück und bremst – wenn nötig – neu
        while True:
            yield
            if self.t % 30 or self.ist(WR) == "unavailable":
                continue
            if self.an(BREMSE) and self.ist(WR) != PV:
                self.setze(BREMSE, "off")
                self.bremse_will = self.bremse_will and self.bremse_zaeh
            elif self.an(BREMSE) and not self.bremse_will:
                self.sende("bremse", AUTO)
                for _ in range(4):
                    yield
                self.setze(BREMSE, "off")
            elif self.bremse_will and not self.an(BREMSE) and self.ist(MODUS) == "Automatik":
                self.sende("bremse", PV)
                yield
                self.setze(BREMSE, "on")

    def a_kalib(self):  # beginnt nur aus „auto“; löst nur, wenn der Steuermodus noch auf der Begrenzung steht
        while True:
            yield
            if self.t % 60 or self.ist(WR) == "unavailable":
                continue
            stoert = self.ist(MODUS) != "Automatik" or self.an(BREMSE) or self.an(HOLD)
            if not self.an(KALIB) and self.kalib_will and self.ist(WR) == AUTO and not stoert:
                self.sende("kalib", LIMIT)
                yield
                yield
                self.offen.append((self.t + 1, lambda: self.stelle_zahl(300)))
                self.setze(KALIB, "on")
            elif self.an(KALIB) and (not self.kalib_will or stoert or self.ist(WR) != LIMIT):
                if self.ist(WR) == LIMIT:
                    self.sende("kalib", AUTO)
                    yield
                    yield
                self.setze(KALIB, "off")

    def pruefe_frei(self, was):
        """Sperren, Begrenzen und Regeln nur, wenn genau jetzt alles stimmt"""
        w = self.ist(WERTE)
        grund = [n for n, x in (("Stufe " + self.ist(STUFE), self.ist(STUFE) != "Aktiv"), ("ausgeschaltet", not self.aus.ein if self.aus.ein is not None else '"kd":1' not in w.replace(" ", "")),
                                ("Akku-Modus", self.ist(MODUS) != "Automatik"), ("Halten", self.an(HOLD) or self.an(HMARK)), ("Bremse", self.an(BREMSE)),
                                ("Kalibrierhilfe", self.an(KALIB)), ("Stromausfall", self.notstrom()), ("ohne Merker", '"an"' not in self.ist(MERKER)),
                                ("fremder Steuermodus", self.ist(WR) not in (AUTO, BLOCK, LIMIT))) if x]
        if grund:
            self.verstoss.append((self.t, f"{was} geschrieben trotz: {', '.join(grund)}"))

    def tu(self, a, ziel, data, weiter):
        """Ein Schritt nach außen, von beiden Ausführern: Dienst, Meldung oder Logbuch (fertige Werte)."""
        if a == "logbook.log":
            m = " ".join(data["message"].split())
            assert data["name"] in ("Akku Spitzen ohne Web", "Battery peaks without web") and data["entity_id"] == STUFE, data
            self.log.append((self.t, m))
        elif a == "notify.x":
            self.notiz.append((self.t, data["title"], " ".join(data["message"].split())))
        elif a == "script.raten":
            self.raten.append(self.t)
            if self.echt != AUTO or self.an(HMARK):
                self.verstoss.append((self.t, "Zusatz-Aktionen, obwohl nicht mehr „auto“ steht"))
        elif a == "input_text.set_value":
            v = str(data["value"])
            assert ziel == MERKER and ziel not in self.fehlt, "Merker gibt es nicht"
            self.pruefe_merker(v)
            self.setze(ziel, v)
        elif a == "homeassistant.save_persistent_states":
            assert weiter and not ziel
            self.sichern()
            self.gesichert_um.append(self.t)
        elif a in ("select.select_option", "number.set_value"):
            if not weiter:
                self.verstoss.append((self.t, f"{a} ohne continue_on_error"))
            was, v = ("modus", data["option"]) if a.startswith("select") else ("zahl", float(data["value"]))
            assert ziel == (WR if was == "modus" else ZAHL), ziel
            self.befehle.append((self.t, was, v))
            if self.wr_weg:
                self.verstoss.append((self.t, "geschrieben, obwohl der Wechselrichter nicht erreichbar ist"))
            if was == "modus" and v == AUTO:
                if self.ist(WR) not in (BLOCK, LIMIT) or (self.besitzer != "wir" and self.besitzer not in self.verloren) or self.andere():
                    self.verstoss.append((self.t, f"„auto“ geschrieben, aber der Steuermodus „{self.ist(WR)}“ ist von: {self.besitzer}"))
                if self.an(HMARK) and self.ist(MODUS) == "Automatik" and self.seit(HMARK) < 600 and not self.notstrom():
                    self.verstoss.append((self.t, "„auto“ geschrieben, obwohl Laden & Halten gerade sperrt"))
                if self.ist(MODUS) in (  # ein eigenes „auto“ könnte den Befehl der Akku-Steuerung überholen
                        "Laden aus Netz", "Entladen") and self.seit(MODUS) < 60 and not self.notstrom():
                    self.verstoss.append((self.t, "„auto“ geschrieben, gleich nachdem der Akku-Modus umgestellt wurde"))
            elif was == "modus":
                self.pruefe_frei(v)
            if was == "zahl" and v < 500:
                self.verstoss.append((self.t, f"Zahl {v}"))
            if was == "zahl" and v != min(12800, self.max):
                self.pruefe_frei(f"Zahl {v}")
            if (was == "modus" and v not in self.optionen) or (was == "zahl" and (self.ist(ZAHL) == "unavailable" or v > self.max)):
                return  # Home Assistant lehnt ab bzw. lässt die Entität aus; der Lauf geht weiter (continue_on_error)
            d = self.verzug(len(self.befehle) - 1, was, v) if callable(self.verzug) else self.verzug
            if d is not None and d != "fehler":
                self.offen.append((self.t + d, lambda: self.eigener(was, v)))
        else:
            raise AssertionError(f"unbekannt: {a} {ziel}")

    def pruefe_merker(self, v):
        m = json.loads(v) if v else {"s": "an", "m": "r"}
        ok = (len(v) <= 120 and set(m) <= {"s", "m", "w", "t", "u", "f"} and m["s"] in ("an", "beob") and m["m"] in ("r", "k")
              and all(isinstance(m.get(k, 0), int) for k in "wtuf") and (m["m"] == "r" or m.get("w", 0) >= 500))
        if not ok:
            self.verstoss.append((self.t, f"Merker {v}"))

    def ausloesen(self, kennung):
        try:
            x = self.aus.starten(self, kennung)
            if x is not None and len(self.warte) + (self.lauf is not None) < self.aus.max:
                self.warte.append(x)
                self.laeufe.append((self.t, kennung))
        except Exception as e:  # noqa: BLE001 – gilt als nicht bestanden
            self.fehler.append((self.t, f"{type(e).__name__}: {e}"))

    def weiter(self):
        while True:
            if self.lauf is None:
                if not self.warte:
                    return
                self.lauf = self.aus.lauf(self, self.warte.pop(0))
            try:
                next(self.lauf)
                return
            except StopIteration:
                self.lauf = None
            except Exception as e:  # noqa: BLE001 – gilt als nicht bestanden
                self.fehler.append((self.t, f"{type(e).__name__}: {e}"))
                self.lauf = None

    def schritt(self):
        global WELT
        WELT = self  # für die Verzögerungen in den Szenarien
        self.t += 1
        if self.t % 900 == 0 and not self.ha_aus:
            self.sichern()
        for a, b in self.neustart + self.absturz:
            if self.t == a:
                if (a, b) in self.neustart:
                    self.sichern()  # beim Beenden
                self.ha_aus, self.lauf, self.warte, self.fuer = True, None, [], []
            elif self.t == b:
                if (a, b) in self.absturz:
                    self.verloren.update({wer: b for x, wer in ((HMARK, "halten"), (KALIB, "kalib"), (BREMSE, "bremse")) if self.an(x) and self.gesichert.get(x) != "on"})
                    for x, v in self.gesichert.items():
                        self.setze(x, v)
                self.ha_aus = False
                for z in self.z.values():
                    z.last_changed = z.last_reported = self.jetzt
                self.ausloesen("start")
        if self.offen:
            faellig = [f for wann, f in self.offen if wann <= self.t]
            self.offen = [x for x in self.offen if x[0] > self.t]
            for f in faellig:
                f()
        while self.ereignisse and self.ereignisse[0][0] <= self.t:
            self.ereignisse.pop(0)[1](self)
        if self.t % 5 == 0 or self.ausfall:
            self.fuehler()
        if self.ha_aus:
            return
        if self.fuer:
            faellig = [x for x in self.fuer if x[0] <= self.t]
            self.fuer = [x for x in self.fuer if x[0] > self.t]
            for _, e, seit, k in faellig:
                if self.z[e].last_changed == seit:
                    self.ausloesen(k)
        self.aus.takt(self)
        s = (self.t0.second + self.t) % 60
        if s == 0 and self.jetzt.minute % 5 == 0:
            self.st_jobs.append("pruefung"), self.lh_jobs.append("abgleich")
        for g in self.auf:
            next(g)
        self.weiter()
        # Nie eine eigene Sperre oder Begrenzung ohne eigenen Merker – niemand löste sie mehr
        if self.besitzer == "wir" and self.echt in (BLOCK, LIMIT) and not self.andere() and '"an"' not in self.ist(MERKER) and not self.verwaist:
            self.verwaist = True
            self.verstoss.append((self.t, f"eigene Einstellung „{self.echt}“ ohne Merker"))

    verwaist = False

    def andere(self):  # Mit ihrem Merker haben Laden & Halten (Sperre) und Kalibrierhilfe (Begrenzung) die Einstellung übernommen: sie lösen sie auch
        return (self.echt == BLOCK and self.an(HMARK)) or (self.echt == LIMIT and self.an(KALIB))

    # ---- Auswertung ----
    def b(self, ab=0, bis=10**9):
        """eigene Befehle: (was, Wert)"""
        return [(w, v) for t, w, v in self.befehle if ab <= t < bis]

    def m(self):
        s = self.ist(MERKER)
        return json.loads(s) if s.startswith("{") else {}

    def regeln(self):
        out = list(self.verstoss)
        # Nach Absturz oder Neustart darf ein Schritt oder eine Meldung früher kommen: Der gesicherte Merker kann älter sein, und „start“ meldet noch einmal
        neu = lambda a, b: any(a < an <= b for _, an in self.neustart + self.absturz)
        letzter = None
        for i, (t, was, v) in enumerate(self.befehle):
            if was != "zahl":
                continue
            danach = [(w, x) for u, w, x in self.befehle[i + 1:] if u - t <= 60]  # Lösen: volle Leistung, dann „auto“ – oder nichts mehr, weil inzwischen ein anderer übernommen hat
            loesen = v == min(12800, self.max) and (not danach or ("modus", AUTO) in danach[:3])
            if loesen:
                continue
            if letzter and v != letzter[1] and t - letzter[0] < 59 and not neu(letzter[0], t):
                out.append((t, f"zwei Zahlenschritte in {t - letzter[0]} s: {letzter[1]} → {v}"))
            if not letzter or v != letzter[1]:
                letzter = (t, v)
        beob = [a for a in self.log if self.ist(STUFE) == "Nur beobachten" and art(a[1]) == "did"]
        out += [(t, "falsch eingeordnet: " + m) for t, m in beob if len(self.stufen) == 1]
        zeiten = [t for t, *m in self.notiz if not re.search("Spitzen werden nicht gekappt|Peaks are not", str(m))]  # die kommt bei jedem Einschalten der Stufe
        leer = [t for t, v in self.merker if v == ""]  # Eingriff zu Ende: Der nächste darf wieder melden
        out += [(b, f"zwei Meldungen in {b - a} s") for a, b in zip(zeiten, zeiten[1:]) if b - a < 1740 and not any(a <= t <= b for t in leer) and not neu(a, b)]
        for t, m in self.log:
            soll = "warn" if m.startswith(("Achtung", "Warning")) else "would" if m.startswith(("würde", "would")) else "" if m.startswith(("gelöst (", "released (")) else "did"
            if art(m) != soll or (soll == "did" and not m.startswith(("begrenzt das Entladen", "limits discharging"))) or (
                    soll == "would" and not m.startswith(("würde das Entladen begrenzen", "would limit discharging"))) or "None" in m or "  " in m or "\n" in m:
                out.append((t, f"Logbuch-Text passt nicht zur Karte ({art(m) or 'nichts'}): {m}"))
        return out

    stufen = (1,)

    def frei(self):
        """nichts mehr eingestellt und nichts gemerkt"""
        return self.echt == AUTO and self.ist(MERKER) == ""

    def spur(self):
        """alles, was die Automation getan hat – für den Vergleich"""
        return {"laeufe": self.laeufe, "befehle": self.befehle, "merker": self.merker, "logbuch": self.log, "meldungen": self.notiz,
                "skript": self.raten, "gesichert": self.gesichert_um, "fehler": self.fehler,
                "ende": [self.echt, self.echt_w, self.besitzer, self.ist(MERKER)]}

    def ruhe(self):
        return self.echt == BLOCK and self.besitzer == "wir" and self.m().get("s") == "an" and self.m().get("m") == "r"

    def spitze(self, w):
        return self.echt == LIMIT and self.echt_w == w and self.m().get("m") == "k" and self.m().get("w") == w


# ---------------------------------------------------------------------------------------------------------------------
# Ausführer: Kern


class _KernWelt:
    def __init__(self, w):
        self.w = w

    def jetzt(self):
        return self.w.jetzt

    def _z(self, e):
        return self.w.zustand(e) if e else None

    def zustand(self, e):
        z = self._z(e)
        return z.state if z else "unknown"

    def gibt_es(self, e):
        return self._z(e) is not None

    def attribut(self, e, name):
        return self.w.attr(e, name) if e else None

    def geaendert(self, e):
        z = self._z(e)
        return z.last_changed if z else None

    def gemeldet(self, e):
        z = self._z(e)
        return z.last_reported if z else None

    def aktualisiert(self, e):
        raise AssertionError("nicht gebraucht")

    def person(self, user_id):
        return None


class Kern:
    """Der Ablauf aus der Integration. ``einst``: Einstellungen, die der Blueprint nicht hat (``ein``, ``vorrat``)."""

    def __init__(self, sprache="de", **einst):
        self.ein = einst.get("ein")  # None = Schalter „kd“ im Helfer
        self.kern = SM.SpitzenModbus(
            SM.SpitzenModbusRollen(netzleistung=NETZ, steuermodus=WR, entladegrenze=ZAHL, soc=SOC, leistung=POWER, stufe=STUFE, werte=WERTE, monate=MONATE,
                                   merker=MERKER, modus=MODUS, halten=HOLD, halte_sperre=HMARK, bremse=BREMSE, kalib=KALIB, netzziel=NETZZIEL,
                                   handbetrieb=HAND, backup=(BACKUP,), netzstatus=(STATUS,)),
            SM.SpitzenModbusEinstellungen(skript="script.raten", sprache=sprache, **einst))
        assert self.kern.MODUS == "queued"
        self.max, self.specs = self.kern.MAX, self.kern.ausloeser()

    def auf_zustand(self, w, e, alt, neu):
        kw = _KernWelt(w)
        assert e in self.kern.beobachtet() or e not in {x for s in self.specs if isinstance(s, A.AufZustand) for x in s.entitaeten}, e
        for s in self.specs:
            if isinstance(s, A.AufZustand) and e in s.entitaeten and A.passt_zustand(s, alt, neu, False):
                if s.dauer:
                    w.fuer.append((w.t + s.dauer, e, w.z[e].last_changed, s.id))
                else:
                    w.ausloesen(s.id)
            elif isinstance(s, A.AufVorlage) and e in (BACKUP, STATUS):
                ja = s.bedingung(kw)
                if ja and not w.notstrom_war:
                    w.ausloesen(s.id)
                w.notstrom_war = ja

    def takt(self, w):
        for s in self.specs:
            if isinstance(s, A.AufTakt) and w.jetzt.second % s.sekunden == s.versatz:
                w.ausloesen(s.id)

    def starten(self, w, kennung):
        assert any(s.id == kennung for s in self.specs), kennung
        return self.kern.schnappschuss(_KernWelt(w), A.Ausloeser(kennung))

    def lauf(self, w, a):
        gen, wert_ = self.kern.lauf(_KernWelt(w), a), None
        while True:
            try:
                x = gen.send(wert_)
            except StopIteration:
                return
            wert_ = None
            if isinstance(x, A.Aufruf):
                w.tu(x.dienst, x.entity_id, dict(x.daten), x.weiter)
                wert_ = True
            elif isinstance(x, A.Pause):
                for _ in range(x.sekunden):
                    yield
            elif isinstance(x, A.Warte):
                gesehen, da = None, False
                for i in range(x.timeout + 1):
                    if gesehen != w.v:  # neu rechnen nur, wenn sich etwas geändert hat
                        gesehen, da = w.v, bool(x.bedingung())
                    if da or i == x.timeout:
                        break
                    yield
                wert_ = da
            elif isinstance(x, A.Logbuch):
                w.tu("logbook.log", None, {"name": x.name, "message": x.text, "entity_id": x.entity_id}, False)
            elif isinstance(x, A.Meldung):
                assert x.log and len(x.log) == 2 and x.anlass == "", x
                w.tu("notify.x", None, {"title": x.titel, "message": x.text}, False)
            else:
                raise AssertionError(f"unbekannter Schritt {x!r}")


# ---------------------------------------------------------------------------------------------------------------------
# Ausführer: Blueprint (braucht jinja2 und pyyaml – läuft im Home-Assistant-Abbild)


def wert(s):
    """Ergebnis einer Vorlage wie in Home Assistant: ohne Rand, Zahlen, Listen und Wahrheitswerte als solche"""
    s = s.strip()
    if s in ("True", "False"):
        return s == "True"
    if not s or s[0] not in "-+0123456789[({'\"N":
        return s
    try:
        v = ast.literal_eval(s)
        if isinstance(v, (int, float)) and not re.match(r"^[+-]?(?!0\d)\d*(?:\.\d*)?$", s):
            return s  # „1e+16“ bleibt in Home Assistant ein Text (_IS_NUMERIC in helpers/template)
        return s if isinstance(v, (str, set)) else v
    except (ValueError, SyntaxError, MemoryError):
        return s


class Zustaende:
    def __init__(self, w):
        self.w = w

    def __call__(self, e):
        z = self.w.zustand(e)
        return z.state if z else "unknown"

    def __getitem__(self, e):
        return self.w.zustand(e)


class Blueprint:
    ein = None  # immer der Schalter „kd“ im Helfer

    def __init__(self, pfad):
        import jinja2

        import b2_welt as B

        d, self.env = B._blueprint(str(pfad))
        self.env.undefined = jinja2.StrictUndefined  # eine Variable, die es (noch) nicht gibt, ist ein Fehler
        self.env.filters["states"] = lambda e: Zustaende(WELT)(e)
        vorg = B._vorgaben(d["blueprint"]["input"])

        def einsetzen(x):
            if isinstance(x, dict) and "__input__" in x:
                return {**vorg, **EIN}[x["__input__"]]
            if isinstance(x, dict):
                return {k: einsetzen(v) for k, v in x.items()}
            return [einsetzen(v) for v in x] if isinstance(x, list) else x

        self.bp = einsetzen({k: v for k, v in d.items() if k != "blueprint"})
        assert self.bp["mode"] == "queued"
        self.max = self.bp["max"]

    def glob(self, w):
        return dict(states=Zustaende(w), now=lambda: w.jetzt, is_state=lambda e, v: (w.zustand(e) or St(state=None)).state == v,
                    state_attr=w.attr, none=None, timedelta=timedelta)

    def auf_zustand(self, w, e, _alt, _neu):
        for tr in self.bp["triggers"]:
            if tr["trigger"] == "state" and e in (tr["entity_id"] if isinstance(tr["entity_id"], list) else [tr["entity_id"]]):
                assert "to" in tr and tr["to"] is None and "from" not in tr
                if tr.get("for"):
                    w.fuer.append((w.t + tr["for"]["seconds"], e, w.z[e].last_changed, tr["id"]))
                else:
                    w.ausloesen(tr["id"])
            elif tr["trigger"] == "template" and e in (BACKUP, STATUS):
                ja = self.r(w, tr["value_template"], {**self.glob(w), **self.bp["trigger_variables"]}) is True
                if ja and not w.notstrom_war:
                    w.ausloesen(tr["id"])
                w.notstrom_war = ja

    def takt(self, w):
        for tr in self.bp["triggers"]:
            if tr["trigger"] == "time_pattern":
                assert set(tr) == {"trigger", "seconds", "id"}
                if w.jetzt.second == int(tr["seconds"]):
                    w.ausloesen(tr["id"])

    def starten(self, w, kennung):
        ctx = {**self.glob(w), "trigger": St(id=kennung)}
        for k, v in self.bp["variables"].items():
            ctx[k] = self.r(w, v, ctx)
        return ctx if self.wahr(w, self.bp["conditions"], ctx) else None

    def lauf(self, w, ctx):
        return self.seq(w, self.bp["actions"], ctx)

    def roh(self, w, x, ctx):
        global WELT
        WELT = w
        return self.env.from_string(str(x)).render(**ctx).strip()

    def r(self, w, x, ctx):
        if isinstance(x, dict):
            return {k: self.r(w, v, ctx) for k, v in x.items()}
        if isinstance(x, list):
            return [self.r(w, v, ctx) for v in x]
        return wert(self.roh(w, x, ctx)) if isinstance(x, str) and ("{{" in x or "{%" in x) else x

    def wahr(self, w, bedingungen, ctx):
        assert all(c["condition"] == "template" for c in bedingungen)
        return all(self.r(w, c["value_template"], ctx) is True for c in bedingungen)

    def seq(self, w, schritte, ctx):
        for s in schritte or []:
            if "variables" in s:
                for k, v in s["variables"].items():
                    ctx[k] = self.r(w, v, ctx)
            elif "if" in s:
                yield from self.seq(w, s["then"] if self.wahr(w, s["if"], ctx) else s.get("else"), dict(ctx))
            elif "choose" in s:
                yield from self.seq(w, next((c["sequence"] for c in s["choose"] if self.wahr(w, c["conditions"], ctx)), s.get("default")), dict(ctx))
            elif "repeat" in s:
                for i in range(1, 20):
                    innen = {**ctx, "repeat": St(index=i)}
                    yield from self.seq(w, s["repeat"]["sequence"], innen)
                    if self.wahr(w, s["repeat"]["until"], innen):
                        break
                else:
                    raise AssertionError("repeat ohne Ende")
            elif "delay" in s:
                for _ in range(int(self.r(w, s["delay"]["seconds"], ctx))):
                    yield
            elif "wait_template" in s:
                z = str(self.r(w, s["timeout"], ctx))
                dauer = sum(int(x) * n for x, n in zip(z.split(":"), (3600, 60, 1))) if ":" in z else int(z)
                assert s["continue_on_timeout"] is True
                gesehen, da = None, False
                for i in range(dauer + 1):
                    if gesehen != w.v:  # neu rechnen nur, wenn sich etwas geändert hat
                        gesehen, da = w.v, self.r(w, s["wait_template"], ctx) is True
                    if da or i == dauer:
                        break
                    yield
                ctx["wait"] = St(completed=da)
            elif "action" in s:
                a, ziel, data = s["action"], self.r(w, (s.get("target") or {}).get("entity_id"), ctx), s.get("data") or {}
                # Texte und Merker als Text, Option und Zahl als Wert (wie im 1.x-Test)
                fertig = {k: (self.r if a in ("select.select_option", "number.set_value") else self.roh)(w, v, ctx) for k, v in data.items()}
                w.tu(a, ziel, fertig, s.get("continue_on_error") is True)
            else:
                raise AssertionError(f"unbekannter Schritt {s}")
