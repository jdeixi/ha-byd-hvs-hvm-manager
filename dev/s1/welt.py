"""Prüfstand für S-1: dieselbe kleine Welt treibt den alten Blueprint oder den neuen Python-Ablauf.

Die Welt (Zustände, Wechselrichter mit Fehler-Fenstern, Ladestand, Sekunden-Takt, Modus „queued“) ist aus dem Test
``dev/akku-steuerung/test_blueprint.py`` des Karten-Pakets 1.x kopiert (Stand v1.44.2) und nur so weit umgebaut, dass
zwei Ausführer daran hängen:

- ``BlueprintAusfuehrer`` liest den Blueprint (YAML + Jinja wie dort) und läuft ihn Schritt für Schritt ab.
- ``KernAusfuehrer`` treibt die Generatoren aus ``steuerung_kern.py`` mit denselben Wartezeiten (Sekunden-Schritte).

Ab v1.74.0 dazu ``parallel:`` (beide Zweige je Sekunde nacheinander, der Lauf geht weiter, wenn beide fertig sind) und Kontexte wie
in Home Assistant: Jeder Lauf hat einen eigenen, die Automation (``this``) zeigt den des zuletzt ausgelösten. Scheitert ein Aufruf ohne
``continue_on_error``, endet der ganze Lauf; steckt er in einem Zweig von ``parallel:``, laufen die anderen Zweige vorher zu Ende.

Beide schreiben dieselbe Spur: jeden Dienstaufruf, jede Meldung, jeden Logbuch-Eintrag, jeden Abbruch, mit Uhrzeit.
Der Vergleich dieser Spuren ist der Beweis, dass der Ablauf sich verhält wie der Blueprint.

Der Blueprint-Ausführer braucht jinja2 und pyyaml (im Image von Home Assistant vorhanden), der Kern-Ausführer nichts.
"""
from __future__ import annotations

import ast
import functools
import importlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import types
from types import SimpleNamespace

KOMPONENTE = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[2] / "custom_components" / "byd_hvs_manager")


def kern_laden(name: str):
    """Module der Integration ohne deren ``__init__`` (das Home Assistant braucht) laden."""
    if "fbm" not in sys.modules:
        pkg = types.ModuleType("fbm")
        pkg.__path__ = [str(KOMPONENTE)]
        sys.modules["fbm"] = pkg
    return importlib.import_module(f"fbm.{name}")


A = kern_laden("ablauf")
SK = kern_laden("steuerung_kern")

ADMIN, GAST = "admin-id", "gast-id"
T0 = datetime(2026, 12, 1, 21, 30, tzinfo=timezone.utc)
E = dict(modus="input_select.akku_modus", leistung="input_number.akku_ladeleistung", ziel="input_number.akku_ziel",
         dauer="input_number.akku_dauer", ende="input_datetime.akku_ende", soc="sensor.soc", steuermodus="select.steuermodus",
         netz_laden="number.netz_laden", netz_entladen="number.netz_entladen", halten="input_boolean.akku_laden_halten",
         merker="input_boolean.akku_halten_sperre_eingriff", bremse="input_boolean.akku_bremse_eingriff",
         handbetrieb="input_datetime.akku_handbetrieb_bis")  # ab 1.56.0 (B-118); in der Welt nur, wenn ein Szenario ihn setzt
E["spitzen"] = "input_text.akku_spitzen_modbus_merker"  # ab 1.79.5 (B-261), ebenso
SKRIPT = "script.reset_charging"
OPTIONEN = ("auto", "charge_from_grid", "discharge_to_grid", "block_discharging", "block_charging", "pv_charge_limit")


class St(SimpleNamespace):
    pass


class LaufEnde(Exception):
    """Ein Aufruf ohne ``continue_on_error`` ist gescheitert (steht schon in der Spur): Der Lauf endet."""


def nebeneinander(zweige):
    """``parallel:`` – alle Zweige zugleich; weiter geht es, wenn alle fertig sind. Der erste Fehler beendet dann den Lauf."""
    fehler, offen = [], list(zweige)
    while offen:
        weiter = []
        for z in offen:
            try:
                next(z)
                weiter.append(z)
            except StopIteration:
                pass
            except LaufEnde as err:
                fehler.append(err)
        offen = weiter
        if offen:
            yield 1
    if fehler:
        raise fehler[0]


def _zeit(x):
    return x if isinstance(x, datetime) or x is None else T0 + timedelta(seconds=x)


class Welt:
    """Zustände und Wechselrichter; ``ausfuehrer`` bekommt Auslöser und liefert Läufe (Generatoren, je ``yield`` 1 s)."""

    def __init__(self, ausfuehrer, soc=10.0, fail=(), unavail=(), extern=(), user_events=(), drop_template=(), gone=(),
                 halten=None, optionen=OPTIONEN, st=None, changed=None, attrs=None, fail_zahl=(), stumm=(), rueck=None,
                 rueckfall=(), verloren=(), meldung_s=0, antwort_s=0, spaet_s=0, skript_s=0, skript_fehler=(), sichern_s=0):
        self.now = T0
        self.soc = soc
        self.fail = [(_zeit(a), _zeit(b)) for a, b in fail]
        # ab 1.44.6 (B-083): nur das Schreiben der Netz-Lade-/Entladeleistung scheitert (fail_zahl) oder wird still
        # verworfen (stumm, kein Fehler, Wert bleibt); rueck = der Wechselrichter liest auf Vielfache davon gerundet zurück
        self.fail_zahl = [(_zeit(a), _zeit(b)) for a, b in fail_zahl]
        self.stumm = [(_zeit(a), _zeit(b)) for a, b in stumm]
        self.rueck = rueck
        # ab 1.47.0 (B-073): rueckfall = [(von, bis, nach_s, wert)] – ein zweites Programm schreibt den Steuermodus
        # nach_s Sekunden nach jedem Setzen durch die Automation (auf einen anderen Wert) wieder auf ``wert``;
        # verloren = [(von, bis)] – Schreiben des Steuermodus geht ohne Fehler verloren, er ist dabei 2 s „unavailable“
        self.rueckfall = [(_zeit(a), _zeit(b), int(n), str(v)) for a, b, n, v in rueckfall]
        self.verloren = [(_zeit(a), _zeit(b)) for a, b in verloren]
        self.meldung_s = meldung_s  # ab 1.73.2 (B-175): so lange braucht der Meldedienst (Sekunden), der Lauf wartet darauf
        self.antwort_s = antwort_s  # so lange braucht der Wechselrichter, bis ein neuer Steuermodus gilt; der Lauf wartet darauf
        # ab 1.74.0: Der Dienst kommt gleich zurück, der neue Steuermodus steht aber erst nach spaet_s (die Integration liest später)
        self.spaet_s = spaet_s
        self.sichern_s = sichern_s  # ab 1.79.1 (B-274): so lange dauert homeassistant.save_persistent_states (langsamer Datenträger)
        self.skript_s = skript_s  # so lange brauchen die Zusatz-Aktionen (B-178, B-180), der Zweig wartet darauf …
        self.skript_fehler = [(_zeit(a), _zeit(b)) for a, b in skript_fehler]  # … oder sie scheitern
        self.unavail = [(_zeit(a), _zeit(b)) for a, b in unavail]
        self.gone = [(_zeit(a), _zeit(b)) for a, b in gone]
        self.drop_template = [(_zeit(a), _zeit(b)) for a, b in drop_template]
        self.extern = [(_zeit(t), e, v, u) for t, e, v, u in extern]
        self.user_events = [(_zeit(t), e, v, u) for t, e, v, u in user_events]
        self.st, self.attrs, self.changed, self.ctx = {}, {}, {}, {}
        self.automationen = []  # Kontexte anderer Automationen, die gerade laufen (B-276)
        self.ids, self.lauf_id = 0, None  # Kennungen der Kontexte; lauf_id nur, solange ein Lauf selbst etwas tut
        for e, v in {E["modus"]: "Automatik", E["leistung"]: "2500", E["ziel"]: "25", E["dauer"]: "6",
                     E["ende"]: "2026-11-30 01:00:00", E["steuermodus"]: "auto", E["netz_laden"]: "0", E["netz_entladen"]: "0"}.items():
            self.set(e, v, None, init=True)
        for e, v in (halten or {}).items():
            self.set(e, v, None, init=True)
        self.attrs[E["steuermodus"]] = {"options": list(optionen)}
        self.attrs[E["ende"]] = {"timestamp": (T0 - timedelta(days=2)).timestamp()}
        for e, v in (st or {}).items():
            self.st[e] = v
        for e, s in (changed or {}).items():
            self.changed[e] = T0 + timedelta(seconds=s)
        for e, a in (attrs or {}).items():
            self.attrs[e] = a
        self.update_soc()
        self.queue, self.cur = [], None
        self.spur = []  # (Zeit, Art, …) – alles, was nach außen geht
        self.writes = []
        self.peak = soc
        self._held, self._held_n = "auto", "0"
        self.aus = ausfuehrer
        self.aus.binden(self)

    # ---- Zustände ----
    def neue_id(self):
        self.ids += 1
        return f"k{self.ids}"

    def set(self, e, v, user, init=False):
        """``user`` darf auch „[Benutzer, Herkunft]“ sein (B-276): „folge“ = eine Automation reagiert auf den letzten Wechsel des
        Akku-Modus und ist schon fertig, „takt“ = eine mit Zeit-Auslöser, die noch läuft, „fertig“ = so eine, die nicht mehr läuft."""
        user, herkunft = user if isinstance(user, (list, tuple)) else (user, None)
        old = self.st.get(e)
        self.st[e] = str(v)
        if init or old != str(v):
            self.changed[e] = self.now
            eltern = self.ctx[E["modus"]].id if herkunft == "folge" else None
            self.ctx[e] = St(user_id=user, parent_id=eltern, id=(self.lauf_id if user is None and herkunft is None else None) or self.neue_id())
            if herkunft == "takt":
                self.automationen.append(self.ctx[e].id)
        if not init and old != str(v):
            self.queue.extend(self.aus.auf_zustand(e, old, str(v), user))

    def obj(self, e):
        if e not in self.st:
            return None
        return St(entity_id=e, state=self.st[e], name=e, last_changed=self.changed[e], attributes=self.attrs.get(e, {}),
                  context=self.ctx.get(e) or St(user_id=None, parent_id=None, id=None))

    def is_gone(self):
        return any(a <= self.now < b for a, b in self.gone)

    def update_soc(self):
        self.st[E["soc"]] = "unknown" if self.is_gone() else f"{self.soc:.1f}"

    def broken(self):
        return any(a <= self.now < b for a, b in self.fail + self.unavail)

    # ---- Dienste (gemeinsam für beide Ausführer) ----
    def dienst(self, a, ent, data):
        """Wie in Home Assistant: RuntimeError = Fehler des Dienstes."""
        self.spur.append((self.zeit(), "dienst", a, ent, {k: data[k] for k in sorted(data)}))
        if self.is_gone() and (a.startswith("select.") or (a == "number.set_value" and str(ent).startswith("number.netz"))):
            return  # Entität gibt es gerade nicht – HA führt nichts aus
        if a == "homeassistant.save_persistent_states":  # 1.x B-251: Helfer gleich sichern, ohne Ziel und Daten
            assert not ent and not data, (a, ent, data)
            return
        if a == "select.select_option":
            if self.broken():
                raise RuntimeError("Writing to the inverter failed: ModbusConnectionError")
            if any(a_ <= self.now < b_ for a_, b_ in self.verloren):
                alt = self.st.get(ent)
                if alt != "unavailable":
                    self.set(ent, "unavailable", None)
                    self.extern.append((self.now + timedelta(seconds=2), ent, alt, None))
                return
            self.writes.append((self.now, data["option"]))
            if self.spaet_s:
                self.extern.append((self.now + timedelta(seconds=self.spaet_s), ent, data["option"], None))
            else:
                self.set(ent, data["option"], None)
            for a_, b_, n_, v_ in self.rueckfall:
                if a_ <= self.now < b_ and str(data["option"]) != v_:
                    self.extern.append((self.now + timedelta(seconds=n_), ent, v_, None))
        elif a == "number.set_value":
            netz = str(ent).startswith("number.netz")
            if netz and (self.broken() or any(a_ <= self.now < b_ for a_, b_ in self.fail_zahl)):
                raise RuntimeError("Writing to the inverter failed: ModbusConnectionError")
            if netz and any(a_ <= self.now < b_ for a_, b_ in self.stumm):
                return
            v = data["value"]
            if netz and self.rueck:
                v = int(round(float(v) / self.rueck) * self.rueck)
            self.set(ent, v, None)
        elif a in ("input_select.select_option", "input_number.set_value"):
            self.set(ent, data.get("option", data.get("value")), None)
        elif a in ("input_boolean.turn_on", "input_boolean.turn_off"):
            self.set(ent, "on" if a.endswith("_on") else "off", None)
        elif a == "input_datetime.set_datetime":
            ts = float(data["timestamp"])
            self.attrs[ent] = {"timestamp": ts}
            self.set(ent, datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), None)
        elif a.startswith("script."):
            if self.broken() or any(a_ <= self.now < b_ for a_, b_ in self.skript_fehler):
                raise RuntimeError("Modbus Error: Not connected")
        else:
            raise AssertionError("unbekannte Aktion " + a)

    def melde(self, anlass, titel, text):
        self.spur.append((self.zeit(), "meldung", anlass, titel, text))

    def logbuch(self, name, text, ent):
        self.spur.append((self.zeit(), "logbuch", name, text, ent))

    def abbruch(self, text):
        self.spur.append((self.zeit(), "abbruch", text))

    def zeit(self):
        return int((self.now - T0).total_seconds())

    # ---- Physik und Takt ----
    def physik(self):
        mode = self.st[E["steuermodus"]]
        if mode in ("unavailable", "unknown"):
            mode = self._held
        if mode == "charge_from_grid":
            n = self.st[E["netz_laden"]]
            self.soc = min(100, self.soc + float(self._held_n if n in ("unknown", "unavailable") else n) / 3600 / 128)
        elif mode == "auto":
            self.soc = max(5, self.soc - 400 / 3600 / 128)
        self.peak = max(self.peak, self.soc)
        self.update_soc()

    def check_triggers(self, prev_now):
        drop = any(a <= self.now < b for a, b in self.drop_template)
        self.queue.extend(self.aus.vorlagen(drop))
        ts = self.attrs.get(E["ende"], {}).get("timestamp")
        if ts and prev_now.timestamp() < ts <= self.now.timestamp():
            self.queue.append(self.aus.ausloesen({"id": "ende"}))
        if self.now.second == 0 and self.now.minute % 5 == 0:
            self.queue.append(self.aus.ausloesen({"id": "pruefung"}))

    def step(self):
        prev = self.now
        self.now += timedelta(seconds=1)
        self.physik()
        sm = E["steuermodus"]
        un = any(a <= self.now < b for a, b in self.unavail)
        if un and self.st[sm] != "unavailable":
            self._held = self.st[sm]
            self.set(sm, "unavailable", None)
        elif not un and self.st[sm] == "unavailable":
            self.set(sm, self._held, None)
        weg = self.is_gone()
        if weg and self.st[sm] != "unknown":
            self._held, self._held_n = self.st[sm], self.st[E["netz_laden"]]
            self.set(sm, "unknown", None)
            self.set(E["netz_laden"], "unknown", None)
        elif not weg and self.st[sm] == "unknown":
            self.set(sm, self._held, None)
            self.set(E["netz_laden"], self._held_n, None)
        for t, e, v, u in [x for x in self.extern if x[0] == self.now]:
            self.set(e, v, u)
        for t, e, v, u in [x for x in self.user_events if x[0] == self.now]:
            self.set(e, v, u)
        self.check_triggers(prev)
        while True:  # Modus „queued“: ein Lauf nach dem anderen
            if self.cur is None:
                if not self.queue:
                    return
                assert len(self.queue) <= 10, "mehr als max: 10 Läufe in der Schlange"
                trig = self.queue.pop(0)
                self.cur, self.cur_id = self.aus.lauf(trig), trig.get("_lauf")
            self.lauf_id = self.cur_id
            try:
                next(self.cur)
                return  # Lauf wartet 1 s
            except (StopIteration, LaufEnde):
                self.cur = None
            except AssertionError:  # Fehler des Prüfstands: laut, nicht als Abbruch auf beiden Seiten gleich
                raise
            except Exception as e:  # z. B. Vorlagenfehler: HA bricht den Lauf ab
                self.abbruch(f"{type(e).__name__}: {e}")
                self.cur = None
            finally:
                self.lauf_id = None
            self.aus.lauf_aus()

    def ende(self):
        return {"zustaende": {k: self.st[k] for k in sorted(self.st)}, "spitze": round(self.peak, 3), "soc": round(self.soc, 3)}


# ---------------------------------------------------------------------------------------------------------------------
# Kern-Ausführer: Generatoren aus steuerung_kern.py, Wartezeiten wie im Blueprint-Prüfstand (Sekunden-Schritte)


class KernWelt:
    """Die Sicht des Ablaufs auf die Welt (Protokoll ``ablauf.Welt``)."""

    def __init__(self, welt):
        self.w = welt

    def jetzt(self):
        return self.w.now

    def zustand(self, e):
        return self.w.st.get(e, "unknown") if e else "unknown"

    def gibt_es(self, e):
        return bool(e) and e in self.w.st

    def attribut(self, e, name):
        return self.w.attrs.get(e, {}).get(name) if e else None

    def geaendert(self, e):
        return self.w.changed.get(e) if e in self.w.st else None

    def person(self, user_id):
        return {ADMIN: "Admin", GAST: "Gast"}.get(user_id)

    def gestellt(self, e, modus):  # wie der Treiber; die eigenen Läufe erkennt er an ihrer Kennung
        c, wechsel = self.w.ctx[e], self.w.ctx[modus]
        return c.user_id is not None or c.parent_id == wechsel.id or (c.id != wechsel.id and c.id in self.w.automationen)


class KernAusfuehrer:
    def __init__(self, sprache="de", erlaubt=ADMIN, skript=SKRIPT, rollen=None):
        self.kern = SK.Grundsteuerung(SK.SteuerRollen(**(rollen or E)), SK.SteuerOptionen(),
                                      SK.SteuerEinstellungen(erlaubt=SK.erlaubte(erlaubt), skript=skript, sprache=sprache))

    def binden(self, welt):
        self.welt = welt
        self.kw = KernWelt(welt)
        self.kern.vorlagen_start(self.kw)

    def auf_zustand(self, e, old, new, user):
        return [{"a": a} for a in self.kern.ausloeser_zustand(e, old, new, e, user) if self.kern.wirkt(a)]

    def vorlagen(self, drop):
        aus = self.kern.ausloeser_vorlagen(self.kw)
        return [] if drop else [{"a": a} for a in aus]

    def ausloesen(self, trig):
        return trig

    def lauf_aus(self):
        pass

    def lauf(self, trig):
        a = trig.get("a") or A.Ausloeser(trig["id"], trig.get("entity_id"), trig.get("from"), trig.get("to"),
                                          trig.get("entity_id"), trig.get("user"))
        yield from self._treiben(self.kern.lauf(self.kw, a))

    def _treiben(self, gen):
        wert = None
        while True:
            try:
                req = gen.send(wert)
            except StopIteration:
                return
            wert = None
            if isinstance(req, SK.Zugleich):
                try:
                    yield from nebeneinander(self._treiben(z) for z in req.zweige)
                except LaufEnde:
                    gen.close()
                    raise
            elif isinstance(req, A.Aufruf):
                for _ in range(self.welt.antwort_s if req.dienst == "select.select_option" else
                               self.welt.sichern_s if req.dienst == "homeassistant.save_persistent_states" else
                               self.welt.skript_s if req.dienst.startswith("script.") else 0):
                    yield 1
                try:
                    self.welt.dienst(req.dienst, req.entity_id, dict(req.daten))
                    wert = True
                except RuntimeError as e:
                    if not req.weiter:
                        self.welt.abbruch(str(e))
                        gen.close()
                        raise LaufEnde from e
                    wert = False
            elif isinstance(req, A.Pause):
                for _ in range(int(req.sekunden)):
                    yield 1
            elif isinstance(req, A.Warte):
                for _ in range(int(req.timeout)):
                    if req.bedingung():
                        break
                    yield 1
            elif isinstance(req, A.Meldung):
                self.welt.melde(req.anlass, req.titel, req.text)
                for _ in range(self.welt.meldung_s):
                    yield 1
            elif isinstance(req, A.Logbuch):
                self.welt.logbuch(req.name, req.text, req.entity_id)
            else:
                raise AssertionError(f"unbekannter Schritt {req!r}")


# ---------------------------------------------------------------------------------------------------------------------
# Blueprint-Ausführer (aus dem Test von 1.x): YAML + Jinja


class BlueprintAusfuehrer:
    def __init__(self, pfad, erlaubt=ADMIN, skript=SKRIPT, rollen=None):
        import jinja2
        import yaml

        class L(yaml.SafeLoader):
            pass

        L.add_constructor("!input", lambda l, n: {"__input__": l.construct_scalar(n)})
        self.D = yaml.load(Path(pfad).read_text(encoding="utf-8"), Loader=L)
        r = rollen or E
        self.inputs = dict(mode_entity=r["modus"], power_entity=r["leistung"], target_entity=r["ziel"], duration_entity=r["dauer"],
                           end_entity=r["ende"], soc_entity=r["soc"], storage_mode_entity=r["steuermodus"],
                           grid_charge_entity=r["netz_laden"], grid_discharge_entity=r["netz_entladen"], option_auto="auto",
                           option_charge="charge_from_grid", option_discharge="discharge_to_grid", hold_entity=r["halten"],
                           block_marker_entity=r["merker"], brake_active_entity=r["bremse"], option_block="block_discharging",
                           manual_entity=r.get("handbetrieb") or "", peak_memo_entity=r.get("spitzen") or "",
                           auto_actions=[{"action": skript}] if skript else [], allowed_users=erlaubt,
                           notify_actions=[{"action": "notify.handy", "data": {"title": "{{ title }}", "message": "{{ message }}",
                                                                                 "anlass": "{{ anlass }}"}}])
        self.BLUE = self._resolve({k: v for k, v in self.D.items() if k != "blueprint"})
        self.env = jinja2.Environment(extensions=["jinja2.ext.loopcontrols"])
        self.env.from_string = functools.lru_cache(None)(self.env.from_string)  # jede Vorlage nur einmal übersetzen
        self.env.tests["search"] = lambda v, muster: re.search(muster, str(v)) is not None  # wie in Home Assistant
        self.env.filters["float"] = self._flt
        self.env.filters["int"] = lambda v, d=0: int(self._flt(v, d))
        self.env.filters["round"] = self._rnd
        # Ortszeit der Welt = UTC (wie T0); der Kern nimmt die Zeitzone von jetzt()
        self.env.filters["timestamp_custom"] = (lambda ts, fmt="%Y-%m-%d %H:%M:%S", local=True:
                                                datetime.fromtimestamp(float(ts), timezone.utc).strftime(fmt))

    @staticmethod
    def _flt(v, d="__x"):
        try:
            return float(v)
        except (TypeError, ValueError):
            if d == "__x":
                raise
            return d

    @staticmethod
    def _rnd(v, p=0, method="common", default="__x"):
        try:
            x = float(v)
        except (TypeError, ValueError):
            if default == "__x":
                raise ValueError(f"round got invalid input '{v}' but no default was specified")
            return default
        return round(x, int(p)) if int(p) else int(round(x))

    def _resolve(self, x):
        if isinstance(x, dict) and "__input__" in x:
            return self.inputs[x["__input__"]]
        if isinstance(x, dict):
            return {k: self._resolve(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self._resolve(v) for v in x]
        return x

    def binden(self, welt):
        self.welt = welt
        self.tpl_prev = self._tpl_werte()  # beim Einhängen den Wert übernehmen, ohne auszulösen – wie Home Assistant
        self.this_id, self.this_seit = "start", welt.now - timedelta(hours=1)

    @staticmethod
    def _native(r):
        r = r.strip()
        try:
            return ast.literal_eval(r)
        except Exception:
            return {"True": True, "False": False, "None": None, "true": True, "false": False}.get(r, r)

    def render(self, t, ctx):
        if isinstance(t, str) and ("{{" in t or "{%" in t):
            return self._native(self.env.from_string(t).render(**ctx))
        return t

    def g(self, extra=None):
        w, aus = self.welt, self

        class States:
            def __call__(self, e):
                return w.st.get(e, "unknown")

            def __getitem__(self, e):
                return w.obj(e)

            def __getattr__(self, dom):
                if dom == "person":
                    return [St(name="Admin", attributes={"user_id": ADMIN}), St(name="Gast", attributes={"user_id": GAST})]
                if dom == "automation":  # die eigene und die, die gerade laufen (B-276)
                    return [St(context=St(id=i, user_id=None, parent_id=None)) for i in [aus.this_id, *w.automationen]]
                return []

        g = dict(states=States(), is_state=lambda e, v: w.st.get(e) == v, state_attr=lambda e, a: w.attrs.get(e, {}).get(a),
                 now=lambda: w.now, timedelta=timedelta, none=None)
        if extra:
            g.update(extra)
        return g

    def _tpl_werte(self):
        ctx = self.g()  # Vorlagen-Auslöser kennen nur ``trigger_variables``
        for k, v in self.BLUE.get("trigger_variables", {}).items():
            ctx[k] = self.render(v, ctx)
        return [self.render(t["value_template"], ctx) is True for t in self._tpl()]

    def _tpl(self):
        return [t for t in self.BLUE["triggers"] if t["trigger"] == "template"]

    def auf_zustand(self, e, old, new, user):
        out = []
        frm, to = St(state=old), St(state=new, name=e, last_changed=self.welt.now, context=self.welt.ctx[e])
        for t in self.BLUE["triggers"]:
            if t["trigger"] != "state":
                continue
            ids = t["entity_id"] if isinstance(t["entity_id"], list) else [t["entity_id"]]
            if e in ids:
                trig = {"id": t["id"], "entity_id": e, "from_state": frm, "to_state": to}
                if self.BLUE.get("conditions"):  # ab 1.73.2 (B-176): geprüft vor dem Einreihen
                    ctx = self.base_ctx(trig)
                    if not all(self.cond(c, ctx) for c in self.BLUE["conditions"]):
                        continue
                out.append(self.ausloesen(trig))
        return out

    def ausloesen(self, trig):
        """``this`` festhalten (die Automation, wie sie beim Auslösen dasteht), dann bekommt der neue Lauf seinen Kontext."""
        trig = dict(trig, _this={"context": {"id": self.this_id}}, _lauf=self.welt.neue_id())
        self.this_id, self.this_seit = trig["_lauf"], self.welt.now
        return trig

    def lauf_aus(self):
        """Der Kontext gilt 5 s: Endet ein Lauf später, bekommt die Automation dabei einen neuen."""
        if self.welt.now - self.this_seit > timedelta(seconds=5):
            self.this_id = self.welt.neue_id()

    def vorlagen(self, drop):
        out = []
        neu = self._tpl_werte()
        for t, war, v in zip(self._tpl(), self.tpl_prev, neu):
            if v and not war and not drop:
                out.append(self.ausloesen({"id": t["id"]}))
        self.tpl_prev = neu
        return out

    def base_ctx(self, trig):
        ctx = self.g({"trigger": trig, "this": trig.get("_this")})
        for k, v in self.BLUE["variables"].items():
            ctx[k] = self.render(v, ctx) if isinstance(v, str) else v
        return ctx

    def lauf(self, trig):
        if "to" in trig or "from" in trig:  # vorbereiteter Auslöser aus einem Szenario
            trig = {"id": trig["id"], "_this": trig.get("_this"), "entity_id": trig.get("entity_id"),
                    "from_state": St(state=trig["from"]) if trig.get("from") is not None else None,
                    "to_state": St(state=trig["to"], name=trig.get("entity_id"), context=St(user_id=trig.get("user"), id=None))
                    if trig.get("to") is not None else None}
        ctx = self.base_ctx(trig)
        yield from self.seq(self.BLUE["actions"], ctx)

    def cond(self, c, ctx):
        k = c["condition"]
        if k == "template":
            return self.render(c["value_template"], ctx) is True
        if k == "trigger":
            return ctx["trigger"]["id"] in (c["id"] if isinstance(c["id"], list) else [c["id"]])
        if k == "state":
            soll = c["state"] if isinstance(c["state"], list) else [c["state"]]  # Liste: einer davon (Blueprint ab 1.73.0)
            return self.welt.st.get(c["entity_id"]) in soll
        if k == "not":
            return not any(self.cond(x, ctx) for x in c["conditions"])  # wie HA: keine davon ist wahr
        if k == "or":
            return any(self.cond(x, ctx) for x in c["conditions"])
        raise AssertionError("Bedingung " + k)

    def seq(self, seq, ctx):
        for step in seq:
            if "choose" in step:
                for opt in step["choose"]:
                    if all(self.cond(c, ctx) for c in opt["conditions"]):
                        yield from self.seq(opt["sequence"], ctx)
                        break
                else:
                    if step.get("default"):
                        yield from self.seq(step["default"], ctx)
            elif "if" in step:
                if all(self.cond(c, ctx) for c in step["if"]):
                    yield from self.seq(step["then"], ctx)
                elif step.get("else"):
                    yield from self.seq(step["else"], ctx)
            elif "repeat" in step:
                i = 0
                while True:
                    i += 1
                    ctx["repeat"] = {"index": i}
                    yield from self.seq(step["repeat"]["sequence"], ctx)
                    if all(self.cond(c, ctx) for c in step["repeat"]["until"]):
                        break
                    assert i < 50, "Endlosschleife"
            elif "variables" in step:
                for k, t in step["variables"].items():
                    ctx[k] = self.render(t, ctx)
            elif "delay" in step:
                s = int(float(self.render(step["delay"]["seconds"], ctx)))
                for _ in range(s):
                    yield 1
            elif "wait_template" in step:
                if "{{" in str(step["timeout"]):  # ab 1.47.0: Zeitlimit als Vorlage (Sekunden)
                    sek = int(float(self.render(step["timeout"], ctx)))
                else:
                    h, m, s = (int(x) for x in step["timeout"].split(":"))
                    sek = h * 3600 + m * 60 + s
                for _ in range(sek):
                    if self.render(step["wait_template"], ctx) is True:
                        break
                    yield 1
            elif "parallel" in step:  # jeder Zweig mit eigenen Variablen
                yield from nebeneinander(self.seq([z], dict(ctx)) for z in step["parallel"])
            elif "action" in step:
                a = step["action"]
                data = {k: self.render(v, ctx) for k, v in (step.get("data") or {}).items()}
                ent = self.render((step.get("target") or {}).get("entity_id"), ctx)
                if a == "logbook.log":
                    self.welt.logbuch(data["name"], data["message"], data.get("entity_id"))
                elif a.startswith("notify."):
                    self.welt.melde(data.get("anlass"), data.get("title"), data.get("message"))
                    for _ in range(self.welt.meldung_s):
                        yield 1
                else:
                    for _ in range(self.welt.antwort_s if a == "select.select_option" else
                                   self.welt.sichern_s if a == "homeassistant.save_persistent_states" else
                                   self.welt.skript_s if a.startswith("script.") else 0):
                        yield 1
                    try:
                        self.welt.dienst(a, ent, data)
                    except RuntimeError as e:
                        if not step.get("continue_on_error"):
                            self.welt.abbruch(str(e))
                            raise LaufEnde from e
            else:
                raise AssertionError("unbekannter Schritt " + str(step))
