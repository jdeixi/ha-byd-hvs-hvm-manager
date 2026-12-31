"""Prüfstand S-1 für Laden & Halten: dieselbe kleine Welt treibt den alten Blueprint oder den neuen Python-Ablauf.

Die Welt ist die ``Sim`` aus ``dev/akku-steuerung/test_laden_halten.py`` des Karten-Pakets 1.x (Stand v1.44.2): Sekunden-
Schritte, Modus „queued“ (max 10), Wechselrichter mit 70 s Modbus-Störung nach dem Schreiben der Notstromreserve,
vereinfachte Akku-Steuerung (auch ihr direktes Sperren ab 1.38.0), Nachbau der Lade-Bremse, Rückfall, verlorene
Schreibbefehle, Neustarts von Home Assistant. Umgebaut ist nur, was zwei Ausführer braucht:

- ``BlueprintAusfuehrer``: der Blueprint (YAML + Jinja) genau wie in der ``Sim`` von 1.x – Auslöser, Variablen und
  Bedingung beim Auslösen, ``choose``/``if``/``repeat`` mit inneren Variablen, ``continue_on_error``.
- ``KernAusfuehrer``: ``laden_halten_kern.LadenHalten`` – dieselben Auslöser als Beschreibung, dieselben Wartezeiten.

Beide schreiben dieselbe Spur (jeder Dienstaufruf, jede Meldung, jeder Logbuch-Eintrag, jeder Fehlversuch und Abbruch,
mit Sekunde). Texte von Meldung und Logbuch kommen mit zusammengezogenem Leerraum in die Spur: Der Blueprint bricht sie
im YAML um, das ist kein Verhalten. Der Blueprint-Ausführer braucht jinja2 und pyyaml, der Kern-Ausführer nichts.

Abweichung von 1.x: Die Ausgabe einer Vorlage wird wie in Home Assistant erst beschnitten, dann gelesen. Ein
Vorlagen-Auslöser, der beim Einhängen (Start, Neustart) schon wahr ist, löst wie in HA erst nach falsch → wahr aus
(ab B-088 wichtig: der Merker der Lade-Bremse steht beim Start auf „off“).

Zusatz für B-085 (1.45.1): ``web_dauer`` – Sekunden, bis ein angenommenes Schreiben der Notstromreserve wirkt (der
Web-Zugang ist langsam). Vorgabe 0 wie bisher: sofort.

Zusatz für 1.75.1 (B-183, B-184, B-187, B-196):
- Jede Änderung trägt einen **Kontext** mit Kennung, jeder Lauf hat einen eigenen. Was der Blueprint über ``this`` sieht (Kontext der
  Automation: der zuletzt ausgelöste Lauf, höchstens 5 s über dessen Ende hinaus; ``current``: laufende und wartende Läufe), ist wie in
  der ``Sim`` von 1.x nachgebaut. Der Kern-Ausführer kennt wie der Treiber in 2.0 die Kennungen seiner eigenen Läufe.
- Der Benutzer eines Ereignisses darf ``(Benutzer, parent_id[, Kennung])`` sein: ``(None, "knopf")`` ist eine andere Automation, mit
  gleicher Kennung mehrmals derselbe Lauf von ihr.
- ``einheit``: Einheit der Akku-Leistung („kW“ liefert ein Tausendstel). ``flackert``: ``("vorher" | "nachher", Sekunden)`` – der
  Steuermodus ist bei jedem Schreiben kurz „unavailable“, bevor bzw. nachdem er den neuen Wert zeigt. ``direkt_dauer``: Sekunden, bis die
  direkte Sperre der Akku-Steuerung ankommt (Schreibbefehle danach warten so lange). ``steuerung_verloren``: Zeiträume, in denen
  Schreibbefehle der Akku-Steuerung verloren gehen. ``meldung_dauer``: Sekunden, die der Meldedienst braucht (der Lauf wartet darauf).

Zusatz für 1.80.0 (B-277): Was ein Lauf ändert, verweist wie in Home Assistant auf seinen Auslöser (``parent_id``), und der Auslöser kennt den
Kontext des Zustands davor. Als parent_id eines Ereignisses heißt „@davor“: eine Automation, die auf den Wechsel davor reagiert hat. In
2.0 haben alle Läufe dieselbe parent_id („verbund“); der Kern-Ausführer merkt sich wie der Treiber, welches Einschalten einen Start auslöste.

Zusatz für 1.78.1 (B-206): Laden & Halten schreibt in den Text-Helfer der Feineinstellungen (``werte_log``), und die Akku-Steuerung
vergleicht wie in der ``Sim`` den **angezeigten** Ladestand (eine Kommastelle) mit dem Ziel.

Zusatz für 1.79.0 (B-214, B-216, B-217, wie in der ``Sim``): ``auto_aus`` – Zeiträume, in denen nur diese Automation nicht läuft
(ausgeschaltet oder „Automationen neu laden“, danach kein „start“). ``stand``: ``(Zeit, Ladestand)``, der Ladestand springt (Sonne,
Eigenverbrauch über Stunden). ``spaet``: ``(Zeit, Option)``, ein hängen gebliebener Befehl der Akku-Steuerung kommt erst jetzt an.
``soc_versatz``: Der Sensor zeigt so viele Punkte mehr als der Wechselrichter, und der lädt unter seiner Reserve aus dem Netz nach.
``soc_weg``: ``(von, bis)``, der Ladestand ist nicht lesbar. Notstromreserve und Ziel dürfen als Ereignis „unavailable“ werden (der
Wechselrichter behält dann, was er hatte), „Halten bis“ mit ``None``. ``soc_weg`` darf auch eine Liste solcher Zeiten sein. ``absturz``: wie
``ha_aus``, aber danach stehen in den Helfern die zuletzt gesicherten Werte (B-251) – vom Anfang oder vom letzten
``homeassistant.save_persistent_states``; die Sicherung von Home Assistant alle 15 min fehlt (der ungünstigste Fall). Anders als in der ``Sim`` steht bei ``web_dauer`` auch das
Schreiben selbst (``web``, Störung) erst dann in der Welt, wenn es wirkt.
"""
from __future__ import annotations

import ast
import functools
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welt import kern_laden  # noqa: E402

A = kern_laden("ablauf")
LH = kern_laden("laden_halten_kern")

STOER = 70  # Sekunden Modbus-Störung nach dem Schreiben der Reserve
T0 = datetime(2026, 12, 2, 15, 30, tzinfo=timezone.utc)
HOLD, BIS, VORHER, MODUS, ZIEL, SOC, RES, STM = ("input_boolean.halten", "input_datetime.bis", "input_number.vorher",
                                                  "input_select.akku_modus", "input_number.ziel", "sensor.soc", "number.reserve",
                                                  "select.steuermodus")
MARKER, LADESPERRE, BREMSE, POWER, BACKUP = ("input_boolean.akku_halten_sperre_eingriff", "input_boolean.akku_halten_ladesperre",
                                             "input_boolean.akku_bremse_eingriff", "sensor.byd_power", "binary_sensor.backup")
WERTE = "input_text.akku_halten_werte"
OPTIONEN = ["auto", "charge_from_grid", "discharge_to_grid", "block_discharging", "block_charging", "pv_charge_limit"]
SOLL = {"Automatik": "auto", "Laden aus Netz": "charge_from_grid", "Entladen": "discharge_to_grid"}
# Knöpfe und Link (ab Baustein 5): nur Vollladen und Laden & Halten haben sie; leer bleibt die Spur wie vorher
NOTIFY = [{"action": "notify.handy", "data": {"title": "{{ title }}", "message": "{{ message }}", "anlass": "{{ anlass }}",
                                              "knoepfe": "{{ knoepfe }}", "url": "{{ url }}"}}]


def St(**kw):
    return SimpleNamespace(**kw)


class DienstFehler(Exception):
    """Fehler eines Dienstaufrufs (wie ``HomeAssistantError``): ``continue_on_error`` bzw. ``Aufruf.weiter`` fangen ihn."""


def _zeit(x):
    return x if isinstance(x, datetime) or x is None else T0 + timedelta(seconds=x)


def _text(t):
    return " ".join(str(t).split())


class Welt:
    def __init__(self, aus, soc, reserve=5, ziel=50, storage=STM, modus="Automatik", user_events=(), modbus_tot=(), lehnt_ab=None,
                 standard_meldung=False, eingaben=None, werte=None, web_tot=(), neustart=(), modbus_verloren=(), rueckfall=None,
                 bremse=(), ohne=(), optionen=None, ladesperre="off", vorher=0.0, merker="off", ha_aus=(), anzeige=None, direkt=False, web_dauer=0,
                 einheit=None, flackert=None, direkt_dauer=1, steuerung_verloren=(), meldung_dauer=0, auto_aus=(), stand=(), spaet=(),
                 soc_versatz=0, soc_weg=None, absturz=()):
        self.now, self.soc = T0, soc
        self.ids = 0
        self.einheit, self.flackert, self.direkt_dauer, self.meldung_dauer = einheit, flackert, direkt_dauer, meldung_dauer
        self.steuerung_verloren = [(_zeit(a), _zeit(b)) for a, b in steuerung_verloren]
        self.web_dauer, self.web_offen = web_dauer, []
        self.auto_aus = [(_zeit(a), _zeit(b)) for a, b in auto_aus]
        self.stand, self.spaet = [(_zeit(t), v) for t, v in stand], [(_zeit(t), o) for t, o in spaet]
        weg = [] if not soc_weg else soc_weg if isinstance(soc_weg[0], (list, tuple)) else [soc_weg]
        self.soc_versatz, self.soc_weg = soc_versatz, [(_zeit(a), _zeit(b)) for a, b in weg]
        self.absturz, self.platte, self.gesichert, self.halb = [(_zeit(a), _zeit(b)) for a, b in absturz], None, [], 0
        self.res = float(reserve)  # Notstromreserve im Wechselrichter
        self.web_tot = [(_zeit(a), _zeit(b)) for a, b in web_tot]
        self.neustart = [_zeit(t) for t in neustart]
        self.lehnt_ab, self.abgelehnt, self.seite = lehnt_ab, [], []
        self.user_events = [(_zeit(t), e, _zeit(v) if e == BIS else v, u) for t, e, v, u in user_events]
        self.modbus_tot = [(_zeit(a), _zeit(b)) for a, b in modbus_tot]
        self.st, self.attrs, self.changed, self.ctx = {}, {}, {}, {}
        self.davor = {}  # Entität → (Kontext, seit) des Zustands vor der letzten Änderung (``trigger.from_state``)
        self.modbus_verloren = [(_zeit(a), _zeit(b)) for a, b in modbus_verloren]
        self.rueckfall = (_zeit(rueckfall[0]), rueckfall[1]) if rueckfall else None
        # (ein, aus[, skript]): skript = Sekunden nach dem Merker „aus“, bis ihr Rücksetz-Skript noch einmal „auto“ schreibt
        self.bremse = [(_zeit(x[0]), _zeit(x[1]), *x[2:]) for x in bremse]
        self.ha_aus, self.anzeige = [(_zeit(a), _zeit(b)) for a, b in ha_aus] + self.absturz, dict(anzeige or {})
        self.direkt, self.direkt_seit = direkt, None
        self.neustart += [b for _, b in self.ha_aus]
        self.out = 100
        self.sperre, self.lh_modbus, self.logbuch, self.fehlversuche = False, [], [], []
        self.spur = []
        self.werte_log = []  # (Zeit, Text): Schreiben der Feineinstellungen durch Laden & Halten (B-206)
        self.queue, self.cur = [], None
        self.notes, self.errors, self.web, self.modbus = [], [], [], []
        self.pending = []
        self.stoer_bis = T0 - timedelta(seconds=1)
        self.aus = None  # vor dem Setzen der Anfangszustände: keine Auslöser
        for e, v in {HOLD: "off", VORHER: str(float(vorher)), MODUS: modus, ZIEL: str(float(ziel)), RES: str(reserve), STM: SOLL[modus],
                     "number.netz_laden": "2500", MARKER: merker, LADESPERRE: ladesperre, BREMSE: "off", POWER: "0", BACKUP: "off"}.items():
            if e not in ohne:
                self.set(e, v, None, init=True)
        self.attrs[STM] = {"options": list(optionen or OPTIONEN)}
        self.set_dt(BIS, T0 - timedelta(hours=8), init=True)
        if werte is not None:
            self.st[WERTE] = werte
        if einheit is not None:
            self.attrs[POWER] = {"unit_of_measurement": einheit}
        self.update_soc()
        self.peak = soc
        self.tief = soc
        self.aus = aus
        aus.binden(self, storage=storage, standard_meldung=standard_meldung, eingaben=dict(eingaben or {}))

    # ---- Zustände ----
    def neue_id(self):
        self.ids += 1
        return f"k{self.ids}"

    def set(self, e, v, user, init=False, parent=None, cid=None):
        old = self.st.get(e)
        self.st[e] = str(v)
        if init or old != str(v):
            self.davor[e] = (self.ctx.get(e), self.changed.get(e))
            self.changed[e] = self.now
            self.ctx[e] = St(id=cid or self.neue_id(), user_id=user, parent_id=parent)
        if not init and old != str(v):
            self.on_state(e, old, str(v), user, parent)

    def set_dt(self, e, dt, init=False, user=None, parent=None, cid=None):
        self.attrs[e] = {"timestamp": dt.timestamp()}
        self.set(e, dt.strftime("%Y-%m-%d %H:%M:%S"), user, init=init, parent=parent, cid=cid)

    def update_soc(self):
        if self.soc_versatz and self.st[STM] == "auto" and self.soc < self.res:  # lädt unter seiner Reserve nach
            self.soc = min(self.res, self.soc + 2500 / 3600 / 128)
        self.st[SOC] = f"{min(100, self.soc + self.soc_versatz):.1f}"
        if any(a <= self.now < b for a, b in self.soc_weg):
            self.st[SOC] = "unavailable"

    def on_state(self, e, old, new, user, parent):
        self.queue.extend(self.aus.auf_zustand(e, old, new, user, parent))
        # Nachbildung Akku-Steuerung: Moduswechsel → Steuermodus über Modbus setzen. Ab 1.38.0 (direkt): Steht schon die Sperre
        # für Laden & Halten, nach „Automatik“ nicht „auto“ schreiben.
        if e == MODUS:
            if not (self.direkt and new == "Automatik" and self.st.get(STM) == "block_discharging" and self.st.get(HOLD) == "on"
                    and self.st.get(MARKER) == "on"):
                self.pending.append([self.now + timedelta(seconds=1), "steuermodus", SOLL[new]])

    def sichern(self):  # Home Assistant schreibt den Stand aller Helfer auf die Platte
        self.platte = {e: (v, dict(self.attrs.get(e, {}))) for e, v in self.st.items() if e.startswith("input_")}

    def nach_absturz(self):  # der gesicherte Stand
        for e, (v, attrs) in self.platte.items():
            self.st[e] = v
            if attrs:
                self.attrs[e] = attrs

    def seit_neu(self):  # nach jedem Neustart: „seit wann“ und Auslöser beginnen bei allen Entitäten neu, der Wert bleibt (1.x B-267)
        for e in self.changed:
            self.changed[e], self.ctx[e] = self.now, St(id=self.neue_id(), user_id=None, parent_id=None)

    # ---- Dienste und Ausgaben (gemeinsam für beide Ausführer) ----
    def zeit(self):
        return int((self.now - T0).total_seconds())

    def dienst(self, a, ent, data, cid=None, eltern=None):
        """``cid``: Kennung des Laufs, der den Dienst ruft (sein Kontext). ``eltern``: seine ``parent_id`` – bei einer Automation der Kontext
        ihres Auslösers (B-277), in 2.0 immer dieselbe Kennung."""
        self.spur.append((self.zeit(), "dienst", a, ent, {k: data[k] for k in sorted(data)}))
        try:
            if a == "homeassistant.save_persistent_states":  # 1.x B-251: Helfer gleich sichern, ohne Ziel und Daten
                assert not ent and not data, (a, ent, data)
                self.sichern()
                self.gesichert.append(self.now)
                self.halb += self.st[HOLD] == "off" and self.st[MODUS] == "Laden aus Netz"
                return
            self._dienst(a, ent, data, cid, eltern)
        except AssertionError:
            raise
        except Exception as e:  # noqa: BLE001 – wie HA: Fehler des Dienstes
            raise DienstFehler(f"{type(e).__name__}: {e}") from e

    def _dienst(self, a, ent, data, cid, eltern):
        if a == "number.set_value" and ent == RES and (
                (self.lehnt_ab is not None and float(data["value"]) >= self.lehnt_ab) or any(x <= self.now < y for x, y in self.web_tot)):
            self.abgelehnt.append((self.now, int(float(data["value"]))))
        elif a == "number.set_value" and ent == RES and self.web_dauer:  # angenommen, wirkt erst nach web_dauer s
            self.web_offen.append((self.now + timedelta(seconds=self.web_dauer), int(float(data["value"]))))
        elif a == "number.set_value" and ent == RES:  # Web-Zugang: stört Modbus
            self.web.append((self.now, int(float(data["value"]))))
            self.stoer_bis = self.now + timedelta(seconds=STOER)
            self.set(ent, int(float(data["value"])), None, parent=eltern, cid=cid)
        elif a in ("input_select.select_option", "input_number.set_value"):
            self.set(ent, data.get("option", data.get("value")), None, parent=eltern, cid=cid)
        elif a in ("input_boolean.turn_off", "input_boolean.turn_on"):
            self.set(ent, "on" if a.endswith("on") else "off", None, parent=eltern, cid=cid)
        elif a == "input_datetime.set_datetime":
            self.set_dt(ent, datetime.fromtimestamp(float(data["timestamp"]), timezone.utc), parent=eltern, cid=cid)
        elif a == "select.select_option":
            assert ent == STM, f"select.select_option auf {ent!r}"
            self.lh_modbus.append((self.now, data["option"]))
            if data["option"] not in self.attrs[STM]["options"]:
                raise ValueError(f"Option {data['option']} is not valid")
            if any(x <= self.now < y for x, y in self.modbus_verloren):
                raise TimeoutError("Modbus: keine Antwort")
            self.pending.append([self.now, "steuermodus", data["option"], "lh"])
        elif a == "input_text.set_value":  # B-206: Der Start nimmt „e“ aus den Feineinstellungen
            assert ent == WERTE and ent in self.st, f"input_text.set_value auf {ent!r}"
            assert isinstance(data["value"], str) and len(data["value"]) <= 120, f"Feineinstellungen {data['value']!r}"
            self.werte_log.append((self.now, data["value"]))
            self.set(ent, data["value"], None, parent=eltern, cid=cid)
        elif a.startswith("script."):
            pass
        else:
            raise AssertionError("unbekannte Aktion " + a)

    def melde(self, anlass, kennung, titel, text, knoepfe=None, url=None):
        zusatz = (list(knoepfe or []), url or "") if knoepfe or url else ()
        self.spur.append((self.zeit(), "meldung", anlass, kennung, titel, _text(text), *zusatz))
        self.notes.append((self.now, anlass, text))
        if kennung is not None:
            self.seite.append((self.now, kennung, text))

    def log(self, name, text, ent):
        self.spur.append((self.zeit(), "logbuch", name, _text(text), ent))
        self.logbuch.append((self.now, _text(text)))

    def fehlversuch(self, text):
        self.spur.append((self.zeit(), "fehlversuch", text))
        self.fehlversuche.append((self.now, text))

    def abbruch(self, text):
        self.spur.append((self.zeit(), "abbruch", text))
        self.errors.append((self.now, text))

    # ---- Wechselrichter und Akku-Steuerung (wie 1.x) ----
    def wechselrichter(self):
        for t, v in [x for x in self.web_offen if x[0] <= self.now]:  # verzögertes Schreiben der Reserve wirkt jetzt
            self.web_offen.remove((t, v))
            self.web.append((self.now, v))
            self.stoer_bis = self.now + timedelta(seconds=STOER)
            self.set(RES, v, None, parent="lh")
        self.soc = next((v for t, v in self.stand if t == self.now), self.soc)
        self.pending += [[t, "steuermodus", o] for t, o in self.spaet if t == self.now]
        tot = any(a <= self.now < b for a, b in self.modbus_tot)
        geschrieben = False
        for p in [p for p in self.pending if p[0] <= self.now]:
            if tot or self.now < self.stoer_bis:
                continue
            if self.direkt_dauer > 1 and p[1] == "steuermodus":
                if geschrieben or any(q[1] == "steuermodus" and q[0] > self.now for q in self.pending[:self.pending.index(p)]):
                    continue  # die direkte Sperre ist noch unterwegs, spätere Schreibbefehle warten dahinter, einer nach dem anderen
                geschrieben = True
            self.pending.remove(p)
            wer = p[3] if len(p) > 3 else "steuerung"
            if p[1] == "steuermodus" and wer == "steuerung" and any(a <= self.now < b for a, b in self.steuerung_verloren):
                continue
            self.modbus.append((p[0], self.now, f"{p[1]}={p[2]}" + ("" if wer == "steuerung" else f" ({wer})")))
            if p[1] == "steuermodus":
                zeigt = self.anzeige.get(p[2], p[2]) if wer == "lh" else p[2]
                if self.flackert and self.flackert[0] == "vorher":
                    self.set(STM, "unavailable", None, parent=wer)
                    self.pending.append([self.now + timedelta(seconds=self.flackert[1]), "zeigt", zeigt, wer])
                else:
                    self.set(STM, zeigt, None, parent=wer)
                    if self.flackert:
                        self.pending.append([self.now + timedelta(seconds=1), "zeigt", "unavailable", wer])
                        self.pending.append([self.now + timedelta(seconds=1 + self.flackert[1]), "zeigt", zeigt, wer])
                self.sperre = p[2] == "block_discharging"
                self.out = 0 if p[2] in ("block_discharging", "charge_from_grid") else 100
                if p[2] == "auto" and wer != "lh":
                    self.pending.append([self.now + timedelta(seconds=3), "reset", "raten", wer])
            elif p[1] == "reset":
                self.sperre = False
                self.out = 100
            elif p[1] == "zeigt":
                self.set(STM, p[2], None, parent=wer)
            elif p[1] == "merker":
                self.set(p[2], p[3 + 1], None, parent=wer)
        if self.rueckfall and self.now == self.rueckfall[0] and self.sperre:
            self.sperre = False
            if self.rueckfall[1]:
                self.set(STM, "auto", None, parent="wechselrichter")
        for a, b, *skript in self.bremse:
            if self.now == a:
                self.pending.append([self.now, "steuermodus", "pv_charge_limit", "lb"])
                self.set(BREMSE, "on", None, parent="lb")
            if self.now == b:
                self.pending.append([self.now, "steuermodus", "auto", "lb"])
                self.pending.append([self.now + timedelta(seconds=4), "merker", BREMSE, "lb", "off"])
                if skript:  # release_actions ohne Warten (script.turn_on): schreiben nach dem Merker noch einmal „auto“
                    self.pending.append([self.now + timedelta(seconds=4 + skript[0]), "steuermodus", "auto", "lb"])
        if self.st[MODUS] == "Laden aus Netz" and _flt(self.st[SOC], -1) >= _flt(self.st[ZIEL], 999):
            halten = self.st.get(HOLD) == "on" and self.st.get(MARKER) == "on"
            if (self.direkt and self.direkt_seit is None and halten and self.st.get(BREMSE) != "on" and self.st[STM] not in ("unavailable", "unknown")
                    and "block_discharging" in self.attrs[STM]["options"]):
                self.direkt_seit = self.now
                self.pending.append([self.now + timedelta(seconds=self.direkt_dauer), "steuermodus", "block_discharging"])
            elif (self.direkt_seit is None or self.st[STM] == "block_discharging" or not halten
                  or self.now - self.direkt_seit >= timedelta(seconds=60)):
                self.direkt_seit = None
                self.set(MODUS, "Automatik", None, parent="steuerung")
        mode = self.st[STM]
        res = self.res = _flt(self.st[RES], self.res)
        if mode == "charge_from_grid":
            self.soc = min(100, self.soc + 2500 / 3600 / 128)
        elif mode == "discharge_to_grid":
            self.soc = max(res, self.soc - 2500 / 3600 / 128)
        elif self.soc > res and not self.sperre:
            self.soc = max(res, self.soc - 400 / 3600 / 128)
        p = "-2500" if mode == "charge_from_grid" else "2500" if mode == "discharge_to_grid" else "400" if self.soc > res and not self.sperre else "0"
        self.st[POWER] = str(float(p) / 1000) if self.einheit == "kW" else p
        self.tief = min(self.tief, self.soc)
        self.peak = max(self.peak, self.soc)
        self.update_soc()

    def step(self):
        prev = self.now
        if self.platte is None:
            self.sichern()
        self.now += timedelta(seconds=1)
        self.wechselrichter()
        for t, e, v, u in [x for x in self.user_events if x[0] == self.now]:
            u, parent, cid = (*u, None)[:3] if isinstance(u, (tuple, list)) else (u, None, None)  # (None, "knopf"[, "x"]): eine Automation
            if parent == "@davor":  # … die auf den Wechsel davor reagiert hat (B-277)
                parent = self.ctx[e].id
            if e == BIS and v is None:  # nicht lesbar
                self.attrs[e] = {}
                self.set(e, "unavailable", u, parent=parent, cid=cid)
            elif e == BIS:
                self.set_dt(e, v, user=u, parent=parent, cid=cid)
            else:
                if e == STM:
                    self.sperre = v == "block_discharging"
                self.set(e, v, u, parent=parent, cid=cid)
        if any(a <= self.now < b for a, b in self.ha_aus):
            self.queue, self.cur = [], None
            self.aus.ha_aus()
            if any(self.now == b - timedelta(seconds=1) for _, b in self.absturz):
                self.nach_absturz()
            if any(self.now == b - timedelta(seconds=1) for _, b in self.ha_aus):
                self.seit_neu()
            return
        if any(a <= self.now < b for a, b in self.auto_aus):
            self.queue, self.cur = [], None
            self.aus.neu_geladen()
            return
        self.queue.extend(self.aus.takt(prev))
        while True:
            if self.cur is None:
                if not self.queue:
                    return
                assert len(self.queue) <= 10, "mehr als max: 10 Läufe in der Schlange"
                self.cur = self.aus.lauf(self.queue.pop(0))
            try:
                next(self.cur)
                return
            except StopIteration:
                self.cur = None
            except AssertionError:
                raise
            except Exception as e:  # noqa: BLE001 – wie HA: der Lauf bricht ab
                self.abbruch(f"{type(e).__name__}: {e}")
                self.cur = None
            self.aus.lauf_aus()

    def ende(self):
        return {"zustaende": {k: self.st[k] for k in sorted(self.st)}, "soc": round(self.soc, 3), "spitze": round(self.peak, 3),
                "sperre": self.sperre, "raten": self.out}


# ---------------------------------------------------------------------------------------------------------------------
# Kern-Ausführer


class KernWelt:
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
        return None

    # ---- wie die Welt des Treibers in halten.py ----
    def kontext(self, e):
        return self.w.ctx[e].id if e in self.w.ctx else None

    def eigen(self, kontext):
        return kontext in self.w.aus.eigene

    def laeuft(self):
        return bool(self.w.queue) or self.w.cur is not None

    def einschalten(self):
        c = self.w.ctx.get(HOLD) if self.w.st.get(HOLD) == "on" else self.w.davor.get(HOLD, (None,))[0]
        return c.id if c is not None else None

    def folge(self, e, einschalten):
        c = self.w.ctx.get(e)
        return c is not None and einschalten is not None and self.w.aus.starts.get(c.id, c.parent_id) == einschalten


class KernAusfuehrer:
    def __init__(self, sprache="de"):
        self.sprache = sprache

    def binden(self, welt, storage, standard_meldung, eingaben):
        self.welt, self.kw = welt, KernWelt(welt)
        self.eigene = set()  # Kennungen der eigenen Läufe
        self.starts = {}  # davon die Starts: Kennung → Herkunft des Einschaltens, das ihn ausgelöst hat
        self.standard = standard_meldung
        e = eingaben
        rollen = LH.HaltenRollen(halten=HOLD, bis=BIS, vorher=VORHER, modus=MODUS, ziel=ZIEL, soc=SOC, reserve=RES,
                                 steuermodus=storage or None, merker=e.get("block_marker_entity", MARKER),
                                 ladesperre=e.get("charge_lock_entity", LADESPERRE), bremse=e.get("brake_active_entity", BREMSE),
                                 werte=e.get("values_entity", WERTE), leistung=e.get("power_entity", POWER),
                                 backup=tuple(e.get("backup_entities", ())), netzstatus=tuple(e.get("grid_status_entities", ())))
        einst = LH.HaltenEinstellungen(netzladen=e.get("grid_charge", True), sperre=e.get("hold_block", False),
                                       max_tage=e.get("max_days", 3), reserve_max=e.get("reserve_max", 95),
                                       vorzeichen=e.get("power_positive", "discharge"), sprache=self.sprache,
                                       link=e.get("dashboard_url", ""))
        self.kern = LH.LadenHalten(rollen, einst)
        self.specs = self.kern.ausloeser()
        self.tpl_prev = {}

    def _fire(self, a):
        x = self.kern.schnappschuss(self.kw, a)
        return [x] if x is not None else []

    def auf_zustand(self, e, old, new, user, parent):
        out = []
        for t in self.specs:
            if isinstance(t, A.AufZustand) and e in t.entitaeten and A.passt_zustand(t, old, new, False):
                out += self._fire(A.Ausloeser(t.id, e, old, new, e, user, parent))
        return out

    def ha_aus(self):
        self.tpl_prev = {}

    neu_geladen = ha_aus

    def lauf_aus(self):
        pass

    def takt(self, prev):
        now, out = self.welt.now, []
        for i, t in enumerate(self.specs):
            if isinstance(t, A.AufVorlage):
                v = bool(t.bedingung(self.kw))
                if i not in self.tpl_prev:  # Einhängen (Start, Neustart): Wert übernehmen, ohne auszulösen – wie HA
                    self.tpl_prev[i] = [now, True] if v else None
                    continue
                if not v:
                    self.tpl_prev[i] = None
                elif self.tpl_prev.get(i) is None:
                    self.tpl_prev[i] = [now, False]
                p = self.tpl_prev.get(i)
                if p and not p[1] and (now - p[0]).total_seconds() >= t.dauer:
                    p[1] = True
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufUhrzeit):
                ts = self.kw.attribut(t.entity_id, "timestamp")
                if ts and prev.timestamp() < ts <= now.timestamp():
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufTakt):
                if now.second == 0 and now.minute % t.minuten == 0:
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufStart):
                if now in self.welt.neustart:
                    out += self._fire(A.Ausloeser(t.id))
        return out

    def lauf(self, a):
        gen = self.kern.lauf(self.kw, a)
        cid = self.welt.neue_id()
        self.eigene.add(cid)
        if a.id == "an":
            self.starts[cid] = a.daten.einschalten
        wert = None
        while True:
            try:
                req = gen.send(wert)
            except StopIteration:
                return
            wert = None
            if isinstance(req, A.Aufruf):
                try:
                    self.welt.dienst(req.dienst, req.entity_id, dict(req.daten), cid, "verbund")
                    wert = True
                except DienstFehler as e:
                    if not req.weiter:
                        self.welt.abbruch(str(e))
                        gen.close()
                        return
                    self.welt.fehlversuch(str(e))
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
                if self.standard:  # Vorgabe des Blueprints: Seitenleiste, Fehler als eigene Meldung
                    self.welt.melde(None, "akku_laden_halten_fehler" if req.anlass == "fehler" else "akku_laden_halten", req.titel, req.text)
                else:
                    self.welt.melde(req.anlass, None, req.titel, req.text, req.knoepfe, req.link)
                for _ in range(self.welt.meldung_dauer):
                    yield 1
            elif isinstance(req, A.Logbuch):
                self.welt.log(req.name, req.text, req.entity_id)
            else:
                raise AssertionError(f"unbekannter Schritt {req!r}")


# ---------------------------------------------------------------------------------------------------------------------
# Blueprint-Ausführer (aus der Sim von 1.x)


class _Stop(Exception):
    pass


def _flt(v, d="__x"):
    try:
        return float(v)
    except (TypeError, ValueError):
        if d == "__x":
            raise
        return d


def _rnd(v, p=0, method="common", default="__x"):
    try:
        x = float(v)
    except (TypeError, ValueError):
        if default == "__x":
            raise ValueError(f"round got invalid input '{v}' but no default was specified")
        return default
    return round(x, int(p)) if int(p) else int(round(x))


def _is_number(v):
    try:
        float(v)
        return not isinstance(v, bool)
    except (TypeError, ValueError):
        return False


def _native(r):
    s = r.strip()
    try:
        v = ast.literal_eval(s)
        return v if not isinstance(v, set) else s
    except Exception:  # noqa: BLE001
        return {"True": True, "False": False, "None": None}.get(s, s)


def _vorgaben(node):
    out = {}
    for k, v in (node or {}).items():
        if isinstance(v, dict) and "input" in v:
            out.update(_vorgaben(v["input"]))
        elif isinstance(v, dict) and "default" in v:
            out[k] = v["default"]
    return out


_AKTUELL = [None]  # Welt des laufenden Blueprint-Ausführers (für den Filter ``states``)


@functools.lru_cache(None)
def _blueprint(pfad):
    """YAML und Jinja-Umgebung je Datei nur einmal (jede Vorlage wird nur einmal übersetzt)."""
    import jinja2
    import yaml

    class L(yaml.SafeLoader):
        pass

    L.add_constructor("!input", lambda l, n: {"__input__": l.construct_scalar(n)})
    D = yaml.load(Path(pfad).read_text(encoding="utf-8"), Loader=L)
    env = jinja2.Environment(extensions=["jinja2.ext.loopcontrols"])
    env.from_string = functools.lru_cache(None)(env.from_string)
    env.filters["float"] = _flt
    env.filters["int"] = lambda v, d=0: int(_flt(v, d))
    env.filters["round"] = _rnd
    env.filters["is_number"] = _is_number
    env.tests["is_number"] = _is_number
    env.filters["timestamp_custom"] = lambda ts, fmt="%Y-%m-%d %H:%M:%S", local=True: datetime.fromtimestamp(float(ts), timezone.utc).strftime(fmt)
    env.filters["states"] = lambda e: _AKTUELL[0].st.get(e, "unknown")
    env.filters["from_json"] = lambda v: json.loads(v)
    env.filters["to_json"] = lambda v: json.dumps(v, separators=(",", ":"), ensure_ascii=False)  # kompakt wie Home Assistant (orjson)
    env.tests["match"] = lambda v, pat: re.match(pat, str(v)) is not None
    return D, env


class BlueprintAusfuehrer:
    def __init__(self, pfad):
        self.D, self.env = _blueprint(str(pfad))
        self.vorg = _vorgaben(self.D["blueprint"]["input"])

    def binden(self, welt, storage, standard_meldung, eingaben):
        self.welt = welt
        _AKTUELL[0] = welt
        d = dict(hold_entity=HOLD, until_entity=BIS, before_entity=VORHER, mode_entity=MODUS, target_entity=ZIEL, soc_entity=SOC,
                 backup_entities=[], grid_status_entities=[], reserve_entity=RES, storage_mode_entity=storage, grid_charge=True, max_days=3,
                 notify_actions=NOTIFY)
        if standard_meldung:
            del d["notify_actions"]
        d.update(eingaben)
        self.BLUE = self._resolve({k: v for k, v in self.D.items() if k != "blueprint"}, d)
        self.tpl_prev = {}
        self.this_ctx, self.this_seit = {"id": "start", "parent_id": None, "user_id": None}, welt.now - timedelta(hours=1)

    def _resolve(self, x, inputs):
        if isinstance(x, dict) and "__input__" in x:
            n = x["__input__"]
            return inputs[n] if n in inputs else self.vorg[n]
        if isinstance(x, dict):
            return {k: self._resolve(v, inputs) for k, v in x.items()}
        if isinstance(x, list):
            return [self._resolve(v, inputs) for v in x]
        return x

    def g(self, extra=None):
        w = self.welt

        def gueltig(e, lesen=False):
            if lesen and e == "":  # wie in Home Assistant (nachgesehen in 2026.12.3): states('') ist „unknown“, nur states[''] ein Fehler
                return e
            if not isinstance(e, str) or "." not in e:
                raise ValueError(f"Invalid entity ID '{e}'")
            return e

        class States:
            def __call__(self, e):
                return w.st.get(gueltig(e, True), "unknown")

            def __getitem__(self, e):
                return St(state=w.st[e], last_changed=w.changed.get(e, w.now), context=w.ctx.get(e)) if gueltig(e) in w.st else None

        g = dict(states=States(), is_state=lambda e, v: w.st.get(gueltig(e, True)) == v,
                 state_attr=lambda e, a: w.attrs.get(gueltig(e, True), {}).get(a),
                 now=lambda: w.now, timedelta=timedelta, none=None,
                 as_timestamp=lambda v, d=None: v.timestamp() if isinstance(v, datetime) else d)
        if extra:
            g.update(extra)
        return g

    def render(self, t, ctx):
        if isinstance(t, str) and ("{{" in t or "{%" in t):
            return _native(self.env.from_string(t).render(**ctx))
        return t

    # ---- Auslöser ----
    def _fire(self, trig):
        ctx = self.base_ctx(trig)
        if all(self.cond(c, ctx) for c in self.BLUE.get("conditions") or []):
            # Jeder Lauf hat einen eigenen Kontext, die Automation (``this``) zeigt den des zuletzt ausgelösten
            to = trig.get("to_state")
            ctx["_lauf"], ctx["_eltern"] = self.welt.neue_id(), to.context.id if to is not None else None
            self.this_ctx = {"id": ctx["_lauf"], "parent_id": ctx["_eltern"], "user_id": None}
            self.this_seit = self.welt.now
            return [(trig, ctx)]
        return []

    def lauf_aus(self):
        """Der Kontext gilt 5 s: Endet ein Lauf später, bekommt die Automation dabei einen neuen."""
        if self.welt.now - self.this_seit > timedelta(seconds=5):
            self.this_ctx = {"id": self.welt.neue_id(), "parent_id": None, "user_id": None}

    def auf_zustand(self, e, old, new, user, parent):
        out = []
        # last_changed: Zeit der Änderung (ab 1.44.6 im Blueprint gelesen, B-079)
        to = St(state=new, name=e, context=self.welt.ctx[e], last_changed=self.welt.now)
        for t in self.BLUE["triggers"]:
            if t["trigger"] != "state":
                continue
            ids = t["entity_id"] if isinstance(t["entity_id"], list) else [t["entity_id"]]
            if e not in ids:
                continue
            if "from" in t and old != t["from"]:
                continue
            if "to" in t and new != t["to"]:
                continue
            if new in (t.get("not_to") or []):
                continue
            davor = self.welt.davor.get(e) or (None, None)
            out += self._fire({"id": t["id"], "entity_id": e, "from_state": St(state=old, context=davor[0], last_changed=davor[1]), "to_state": to})
        return out

    def ha_aus(self):
        self.tpl_prev = {}
        self.this_ctx = {"id": self.welt.neue_id(), "parent_id": None, "user_id": None}

    def neu_geladen(self):
        self.tpl_prev = {}

    def trig_ctx(self):
        ctx = self.g({})
        for k, v in self.BLUE.get("trigger_variables", {}).items():
            ctx[k] = self.render(v, ctx) if isinstance(v, str) else v
        return ctx

    def takt(self, prev):
        now, out = self.welt.now, []
        for i, t in enumerate(self.BLUE["triggers"]):
            if t["trigger"] == "template":
                v = self.render(t["value_template"], self.trig_ctx()) is True
                dauer = sum(int((t.get("for") or {}).get(k, 0)) * n for k, n in (("seconds", 1), ("minutes", 60), ("hours", 3600)))
                if i not in self.tpl_prev:  # Einhängen (Start, Neustart): Wert übernehmen, ohne auszulösen – wie HA
                    self.tpl_prev[i] = [now, True] if v else None
                    continue
                if not v:
                    self.tpl_prev[i] = None
                elif self.tpl_prev.get(i) is None:
                    self.tpl_prev[i] = [now, False]
                p = self.tpl_prev.get(i)
                if p and not p[1] and (now - p[0]).total_seconds() >= dauer:
                    p[1] = True
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "time":
                ts = self.welt.attrs.get(t["at"], {}).get("timestamp")
                if ts and prev.timestamp() < ts <= now.timestamp():
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "time_pattern":
                m = int(str(t["minutes"]).strip("/"))
                if now.second == 0 and now.minute % m == 0:
                    out += self._fire({"id": t["id"], "now": now})
            elif t["trigger"] == "homeassistant" and now in self.welt.neustart:
                out += self._fire({"id": t["id"]})
        return out

    def base_ctx(self, trig):
        laeufe = len(self.welt.queue) + (self.welt.cur is not None)
        ctx = self.g({"trigger": trig, "this": {"context": dict(self.this_ctx), "attributes": {"current": laeufe}}})
        for part in ("trigger_variables", "variables"):
            for k, v in self.BLUE.get(part, {}).items():
                ctx[k] = self.render(v, ctx) if isinstance(v, str) else v
        return ctx

    # ---- Ablauf ----
    def lauf(self, item):
        trig, ctx = item
        try:
            yield from self.seq(self.BLUE["actions"], ctx)
        except _Stop:
            return

    def cond(self, c, ctx):
        k = c["condition"]
        if k == "template":
            return self.render(c["value_template"], ctx) is True
        if k == "trigger":
            return ctx["trigger"]["id"] in (c["id"] if isinstance(c["id"], list) else [c["id"]])
        raise AssertionError("Bedingung " + k)

    def seq(self, seq, ctx):
        for step in seq:
            if "choose" in step:
                for opt in step["choose"]:
                    if all(self.cond(c, ctx) for c in opt["conditions"]):
                        yield from self.seq(opt["sequence"], dict(ctx))
                        break
                else:
                    if step.get("default"):
                        yield from self.seq(step["default"], dict(ctx))
            elif "if" in step:
                if all(self.cond(c, ctx) for c in step["if"]):
                    yield from self.seq(step["then"], dict(ctx))
                elif step.get("else"):
                    yield from self.seq(step["else"], dict(ctx))
            elif "repeat" in step:
                r, i = step["repeat"], 0
                while True:
                    i += 1
                    assert i <= 50, "repeat ohne Ende"
                    innen = dict(ctx, repeat=St(index=i, first=i == 1))
                    yield from self.seq(r["sequence"], innen)
                    if "until" in r and all(self.cond(c, innen) for c in r["until"]):
                        break
                    if "count" in r and i >= int(self.render(r["count"], ctx)):
                        break
            elif "variables" in step:
                for k, t in step["variables"].items():
                    ctx[k] = self.render(t, ctx)
            elif "delay" in step:
                for _ in range(int(float(self.render(step["delay"]["seconds"], ctx)))):
                    yield 1
            elif "wait_template" in step:
                for _ in range(self.dauer(step["timeout"], ctx)):
                    if self.render(step["wait_template"], ctx) is True:
                        break
                    yield 1
            elif "stop" in step:
                raise _Stop()
            elif "action" in step:
                if step.get("continue_on_error"):
                    try:
                        self.action(step, ctx)
                    except DienstFehler as e:
                        self.welt.fehlversuch(str(e))
                else:
                    self.action(step, ctx)
                if step["action"] == "notify.handy":
                    for _ in range(self.welt.meldung_dauer):
                        yield 1
            else:
                raise AssertionError("unbekannter Schritt " + str(step))

    def dauer(self, t, ctx):
        """„00:02:00“ oder eine Vorlage, die Sekunden ergibt."""
        t = str(self.render(t, ctx))
        return int(sum(int(x) * n for x, n in zip(t.split(":"), (3600, 60, 1)))) if ":" in t else int(float(t))

    def action(self, step, ctx):
        a = step["action"]
        if a == "input_text.set_value":  # Home Assistant schreibt den Text der Vorlage, nicht das Objekt daraus (ResultWrapper)
            data = {k: self.env.from_string(v).render(**ctx).strip() for k, v in step["data"].items()}
        else:
            data = {k: self.render(v, ctx) for k, v in (step.get("data") or {}).items()}
        ent = self.render((step.get("target") or {}).get("entity_id"), ctx)
        if a == "logbook.log":
            self.welt.log(data.get("name"), data.get("message"), data.get("entity_id"))
        elif a == "notify.handy":
            self.welt.melde(data.get("anlass"), None, data.get("title"), data.get("message"), data.get("knoepfe"), data.get("url"))
        elif a == "persistent_notification.create":
            self.welt.melde(None, data.get("notification_id"), data.get("title"), data.get("message"))
        else:
            self.welt.dienst(a, ent, data, ctx.get("_lauf"), ctx.get("_eltern"))
