"""Prüfstand S-1 für Baustein 2: eine allgemeine Welt, die einen alten Blueprint oder einen neuen Python-Ablauf treibt.

Aufgebaut wie ``halten_welt.py`` (die ``Sim`` aus 1.x), aber ohne festen Blueprint: Eine Unterklasse je Funktion legt
die Anfangszustände fest, bildet Wechselrichter und Akku nach (``physik``) und nimmt Dienste an (``_dienst``).

- ``BlueprintAusfuehrer``: der Blueprint (YAML + Jinja) – Auslöser, Variablen und Bedingung beim Auslösen,
  ``choose``/``if``/``repeat`` mit inneren Variablen, ``continue_on_error``, ``mode``/``max`` aus dem Blueprint.
- ``KernAusfuehrer``: ein Ablauf aus ``custom_components`` – dieselben Auslöser als Beschreibung, ``MODUS``/``MAX`` aus
  der Klasse.

Beide schreiben dieselbe Spur (jeder Dienstaufruf, jede Meldung, jeder Logbuch-Eintrag, jeder Fehlversuch, Abbruch und
verworfene Lauf, mit Sekunde). Texte kommen mit zusammengezogenem Leerraum in die Spur (YAML bricht sie um).

Wie Home Assistant: Ein Lauf über ``max`` (Lauf + Wartende) wird verworfen; bei ``mode: single`` jeder, solange einer
läuft. Ein Zeit-Auslöser löst in der Sekunde aus, in der er fällig wird; eine Vorlage löst beim Wechsel auf wahr aus
(mit ``for:`` erst, wenn sie so lange wahr blieb). Ein Zustands-Auslöser mit ``for:`` (ab der Lade-Grenze) löst aus,
wenn die Entität so lange auf dem neuen Zustand blieb; ein anderer Zustand vorher lässt ihn verfallen, eine neue
passende Änderung beginnt von vorn (``async_track_same_state``). Fällig wird er im Takt, an seiner Stelle in der Liste
der Auslöser; ein Neustart von HA lässt ihn verfallen.
"""
from __future__ import annotations

import ast
import functools
import json
import math
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welt import kern_laden  # noqa: E402

A = kern_laden("ablauf")

T0 = datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc)
U = "nutzer"
# Knöpfe und Link (ab Baustein 5): nur Vollladen und Laden & Halten haben sie; leer bleibt die Spur wie vorher
NOTIFY = [{"action": "notify.handy", "data": {"title": "{{ title }}", "message": "{{ message }}", "anlass": "{{ anlass }}",
                                              "knoepfe": "{{ knoepfe }}", "url": "{{ url }}"}}]


def St(**kw):
    return SimpleNamespace(**kw)


class DienstFehler(Exception):
    """Fehler eines Dienstaufrufs (wie ``HomeAssistantError``): ``continue_on_error`` bzw. ``Aufruf.weiter`` fangen ihn."""


class HartFehler(DienstFehler):
    """Beendet den Lauf auch mit ``continue_on_error`` (wie ``vol.Invalid``), etwa ein Wert außerhalb der Grenzen eines input_number."""


def zeit(x):
    return x if isinstance(x, datetime) or x is None else T0 + timedelta(seconds=x)


def text(t):
    return " ".join(str(t).split())


SICHERN = "homeassistant.save_persistent_states"


class Welt:
    """Zustände, Zeit, Schlange und Spur. Unterklassen: ``anfang``, ``physik``, ``_dienst``."""

    def __init__(self, aus, ereignisse=(), neustart=(), ha_aus=(), eingaben=None, bus=(), **kw):
        self.now = T0
        self.kw = kw
        self.st, self.attrs, self.changed, self.ctx = {}, {}, {}, {}
        self.reported = {}  # last_reported: jedes Schreiben, auch ohne Änderung
        self.updated = {}  # last_updated: Zustand oder Attribute haben sich geändert
        self.ereignisse = [(zeit(t), e, v, u) for t, e, v, u in ereignisse]
        # Ereignisse auf dem Bus (ab Baustein 5): (Zeit, event_type, data, user_id)
        self.bus = [(zeit(t), typ, dict(d), u) for t, typ, d, u in bus]
        self.ha_aus = [(zeit(a), zeit(b)) for a, b in ha_aus]
        self.neustart = [zeit(t) for t in neustart] + [b for _, b in self.ha_aus]
        self.spur, self.notes, self.logbuch, self.fehlversuche, self.errors, self.verworfen = [], [], [], [], [], []
        self.queue, self.cur, self.pending = [], None, []
        self.aus = None  # vor dem Setzen der Anfangszustände: keine Auslöser
        self.anfang()
        self.aus = aus
        aus.binden(self, dict(eingaben or {}))

    # ---- für Unterklassen ----
    def anfang(self):
        raise NotImplementedError

    def physik(self):
        pass

    def _dienst(self, a, ent, data):
        raise AssertionError("unbekannte Aktion " + a)

    def eingaben_vorgabe(self):
        return {}

    def ende(self):
        return {"zustaende": {k: self.st[k] for k in sorted(self.st)}}

    # ---- Zustände ----
    def set(self, e, v, user=None, init=False, parent=None, attrs=None):
        old = self.st.get(e)
        self.st[e] = str(v)
        if init or old != str(v) or (attrs is not None and self.attrs.get(e) != dict(attrs)):
            self.updated[e] = self.now
        if attrs is not None:
            self.attrs[e] = dict(attrs)
        self.reported[e] = self.now
        if init or old != str(v):
            self.davor = self.changed.get(e)  # from_state.last_changed für die Auslöser
            self.changed[e] = self.now
            self.ctx[e] = (user, parent)
        if not init and old != str(v) and self.aus is not None:
            self.neu(self.aus.auf_zustand(e, old, str(v), user, parent))
            self.nach_zustand(e, old, str(v), user, parent)

    def nach_zustand(self, e, old, new, user, parent):
        """Für Unterklassen: andere Teilnehmer (z. B. die Akku-Steuerung) reagieren."""

    def seit_neu(self):
        """Nach einem Neustart von Home Assistant beginnt „seit wann“ bei allen Entitäten neu, der Wert bleibt (1.x B-267)."""
        for e in self.changed:
            self.changed[e] = self.updated[e] = self.reported[e] = self.now
            self.ctx[e] = (None, None)

    def zeit(self):
        return int((self.now - T0).total_seconds())

    # ---- Dienste und Ausgaben (gemeinsam für beide Ausführer) ----
    def dienst(self, a, ent, data):
        self.spur.append((self.zeit(), "dienst", a, ent, {k: data[k] for k in sorted(data)}))
        try:
            if a == SICHERN:  # 1.x B-251: Helfer gleich sichern, ohne Ziel und Daten
                assert not ent and not data, (a, ent, data)
                return
            self._dienst(a, ent, data)
        except (AssertionError, HartFehler):
            raise
        except Exception as e:  # noqa: BLE001 – wie HA: Fehler des Dienstes
            raise DienstFehler(f"{type(e).__name__}: {e}") from e

    def melde(self, anlass, titel, txt, knoepfe=None, url=None):
        zusatz = (list(knoepfe or []), url or "") if knoepfe or url else ()
        self.spur.append((self.zeit(), "meldung", anlass, titel, text(txt), *zusatz))
        self.notes.append((self.now, anlass, text(txt)))

    def log(self, name, txt, ent):
        self.spur.append((self.zeit(), "logbuch", name, text(txt), ent))
        self.logbuch.append((self.now, text(txt)))

    def fehlversuch(self, txt):
        self.spur.append((self.zeit(), "fehlversuch", txt))
        self.fehlversuche.append((self.now, txt))

    def abbruch(self, txt):
        self.spur.append((self.zeit(), "abbruch", txt))
        self.errors.append((self.now, txt))

    # ---- Schlange (mode/max wie HA) ----
    def neu(self, items):
        for it in items:
            laufend = (1 if self.cur is not None else 0) + len(self.queue)
            if laufend and (self.aus.modus == "single" or laufend >= self.aus.max):
                self.spur.append((self.zeit(), "verworfen", self.aus.item_id(it)))
                self.verworfen.append((self.now, self.aus.item_id(it)))
                continue
            self.queue.append(it)

    def step(self):
        prev = self.now
        self.now += timedelta(seconds=1)
        if any(self.now == b for _, b in self.ha_aus):  # nur nach einem Neustart; ``neustart`` allein heißt: neu eingehängt
            self.seit_neu()
        self.physik()
        for t, e, v, u in [x for x in self.ereignisse if x[0] == self.now]:
            u, parent = tuple(u) if isinstance(u, (tuple, list)) else (u, None)  # (None, "x"): von einer Automation
            if isinstance(v, dict):  # {"state": ..., "attrs": {...}}
                self.set(e, v["state"], u, parent=parent, attrs=v.get("attrs"))
            else:
                self.set(e, v, u, parent=parent)
        for _t, typ, d, u in [x for x in self.bus if x[0] == self.now]:
            if not any(a <= self.now < b for a, b in self.ha_aus):
                self.neu(self.aus.auf_ereignis(typ, d, u))
        if any(a <= self.now < b for a, b in self.ha_aus):
            self.queue, self.cur = [], None
            self.aus.ha_aus()
            return
        self.neu(self.aus.takt(prev))
        while True:
            if self.cur is None:
                if not self.queue:
                    return
                self.cur = self.aus.lauf(self.queue.pop(0))
            try:
                next(self.cur)
                return
            except StopIteration:
                self.cur = None
            except AssertionError:
                raise
            except DienstFehler as e:  # ein Dienst ohne continue_on_error: der Lauf bricht ab
                self.abbruch(str(e))
                self.cur = None
            except Exception as e:  # noqa: BLE001 – wie HA: der Lauf bricht ab
                self.abbruch(f"{type(e).__name__}: {e}")
                self.cur = None


# ---------------------------------------------------------------------------------------------------------------------
# Zeit-Muster wie homeassistant/components/homeassistant/triggers/time_pattern.py


def _muster(t):
    h, m, s = t.get("hours"), t.get("minutes"), t.get("seconds")
    if s is None:
        s = 0 if (h is not None or m is not None) else "*"
    if m is None:
        m = 0 if h is not None else "*"
    if h is None:
        h = "*"
    return h, m, s


def _passt(feld, wert):
    f = str(feld).strip()
    if f == "*":
        return True
    if f.startswith("/"):
        return wert % int(f[1:]) == 0
    return wert == int(f)


def muster_passt(h, m, s, now):
    return _passt(h, now.hour) and _passt(m, now.minute) and _passt(s, now.second)


class _Wartend:
    """Zustands-Auslöser mit ``for:``: je (Auslöser, Entität) höchstens einer, mit dem Zustand, auf dem er wartet."""

    def __init__(self):
        self.w = {}

    def aenderung(self, i, e, new, passt, dauer, now, payload):
        x = self.w.get((i, e))
        if x is not None and x[0] != new:
            del self.w[(i, e)]
        if passt:
            self.w[(i, e)] = (new, now + timedelta(seconds=dauer), payload)

    def faellig(self, i, now):
        out = []
        for k in sorted(k for k in self.w if k[0] == i and self.w[k][1] <= now):
            out.append(self.w.pop(k)[2])
        return out

    def leeren(self):
        self.w = {}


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

    def gemeldet(self, e):
        return self.w.reported.get(e) if e in self.w.st else None

    def aktualisiert(self, e):
        return self.w.updated.get(e) if e in self.w.st else None

    def person(self, user_id):
        return None


class KernAusfuehrer:
    """``fabrik(eingaben, sprache)`` baut den Kern (mit ``ausloeser``, ``schnappschuss``, ``lauf``, ``MODUS``, ``MAX``)."""

    def __init__(self, fabrik, sprache="de"):
        self.fabrik, self.sprache = fabrik, sprache

    def binden(self, welt, eingaben):
        self.welt, self.kw = welt, KernWelt(welt)
        self.kern = self.fabrik(eingaben, self.sprache)
        self.modus, self.max = self.kern.MODUS, self.kern.MAX
        self.specs = self.kern.ausloeser()
        self.tpl_prev = {}
        self.wartend = _Wartend()

    def item_id(self, a):
        return a.id

    def _fire(self, a):
        try:
            x = self.kern.schnappschuss(self.kw, a)
        except AssertionError:
            raise
        except Exception:  # noqa: BLE001 – wie ausloeser_treiber.feuern: Variablen nicht berechenbar → kein Lauf
            return []
        return [x] if x is not None else []

    def auf_zustand(self, e, old, new, user, parent):
        out = []
        for i, t in enumerate(self.specs):
            if isinstance(t, A.AufZustand) and e in t.entitaeten and getattr(t, "dauer", 0):
                self.wartend.aenderung(i, e, new, A.passt_zustand(t, old, new, False), t.dauer, self.welt.now,
                                       A.Ausloeser(t.id, e, old, new, e, user, parent, alt_seit=self.welt.davor))
            elif isinstance(t, A.AufZustand) and e in t.entitaeten and A.passt_zustand(t, old, new, False):
                out += self._fire(A.Ausloeser(t.id, e, old, new, e, user, parent, alt_seit=self.welt.davor))
        return out

    def ha_aus(self):
        self.tpl_prev = {}
        self.wartend.leeren()

    def auf_ereignis(self, typ, data, user):
        out = []
        for t in self.specs:
            if isinstance(t, getattr(A, "AufEreignis", ())) and t.typ == typ:  # erst ab Baustein 5 im Unterbau
                out += self._fire(A.Ausloeser(t.id, user_id=user, ereignis=dict(data)))
        return out

    def takt(self, prev):
        now, out = self.welt.now, []
        for i, t in enumerate(self.specs):
            if isinstance(t, A.AufVorlage):
                v = bool(t.bedingung(self.kw))
                if not v:
                    self.tpl_prev[i] = None
                elif self.tpl_prev.get(i) is None:
                    self.tpl_prev[i] = [now, False]
                p = self.tpl_prev.get(i)
                if p and not p[1] and (now - p[0]).total_seconds() >= t.dauer:
                    p[1] = True
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, getattr(A, "AufTageszeit", ())):  # erst ab Baustein 5 im Unterbau
                if now.strftime("%H:%M:%S") == t.zeit:
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufUhrzeit):
                ts = self.kw.attribut(t.entity_id, "timestamp")
                if ts and prev.timestamp() < ts <= now.timestamp():
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufTakt):
                sek, versatz = getattr(t, "sekunden", None), getattr(t, "versatz", 0)
                if (now.second % sek == versatz if sek else muster_passt("*", f"/{t.minuten}", 0, now)):
                    out += self._fire(A.Ausloeser(t.id))
            elif isinstance(t, A.AufZustand) and getattr(t, "dauer", 0):
                for a in self.wartend.faellig(i, now):
                    out += self._fire(a)
            elif isinstance(t, A.AufStart):
                if now in self.welt.neustart:
                    out += self._fire(A.Ausloeser(t.id))
        return out

    def lauf(self, a):
        gen = self.kern.lauf(self.kw, a)
        wert = None
        while True:
            try:
                req = gen.send(wert)
            except StopIteration:
                return
            wert = None
            if isinstance(req, A.Aufruf):
                try:
                    self.welt.dienst(req.dienst, req.entity_id, dict(req.daten))
                    wert = True
                except DienstFehler as e:
                    if not req.weiter or isinstance(e, HartFehler):
                        self.welt.abbruch(str(e))
                        gen.close()
                        return
                    self.welt.fehlversuch(str(e))
                    wert = False
            elif isinstance(req, A.Pause):
                for _ in range(int(req.sekunden)):
                    yield 1
            elif isinstance(req, A.Warte):  # gibt zurück, ob die Bedingung erfüllt wurde (wie ``wait.completed``)
                wert = False
                for _ in range(int(req.timeout)):
                    if req.bedingung():
                        wert = True
                        break
                    yield 1
            elif isinstance(req, A.Meldung):
                self.welt.melde(req.anlass, req.titel, req.text, req.knoepfe, req.link)
            elif isinstance(req, A.Logbuch):
                self.welt.log(req.name, req.text, req.entity_id)
            else:
                raise AssertionError(f"unbekannter Schritt {req!r}")


# ---------------------------------------------------------------------------------------------------------------------
# Blueprint-Ausführer


class _Stop(Exception):
    pass


def _flt(v, d="__x"):
    try:
        return float(v)
    except (TypeError, ValueError):
        if d == "__x":
            raise
        return d


def _int(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError, OverflowError):
            return d


def _rnd(v, p=0, method="common", default="__x"):
    try:
        x = float(v)
    except (TypeError, ValueError):
        if default == "__x":
            raise ValueError(f"round got invalid input '{v}' but no default was specified")
        return default
    if method == "ceil":
        x = math.ceil(x * 10 ** int(p)) / 10 ** int(p)
    elif method == "floor":
        x = math.floor(x * 10 ** int(p)) / 10 ** int(p)
    elif method == "half":
        x = round(x * 2) / 2.0
    else:
        x = round(x, int(p))
    return int(x) if int(p) == 0 else x


def _is_number(v):
    """Wie ``is_number`` von HA (2024.11 und 2026.12): lesbar und endlich („nan“, „inf“ nicht)."""
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return False
    return not isinstance(v, bool) and math.isfinite(x)


class _DictText(dict):
    """Wie ``ResultWrapper`` von HA: ein Wörterbuch, das als Text das ursprüngliche Ergebnis bleibt (z. B. JSON für
    ``input_text.set_value``)."""

    def __init__(self, v, text):
        super().__init__(v)
        self.text = text

    def __str__(self):
        return self.text


class _ListText(list):
    def __init__(self, v, text):
        super().__init__(v)
        self.text = text

    def __str__(self):
        return self.text


def _native(r):
    s = r.strip()
    try:
        v = ast.literal_eval(s)
    except Exception:  # noqa: BLE001
        return {"True": True, "False": False, "None": None}.get(s, s)
    if isinstance(v, set):
        return s
    if isinstance(v, dict):
        return _DictText(v, s)
    if isinstance(v, list):
        return _ListText(v, s)
    return v


def _parse_time(t):
    """``today_at``: ``dt_util.parse_time`` von HA („H:M“ oder „H:M:S“, weitere Teile zählen nicht)."""
    p = str(t).split(":")
    try:
        if len(p) < 2:
            raise ValueError
        return dtime(int(p[0]), int(p[1]), int(p[2]) if len(p) > 2 else 0)
    except (ValueError, OverflowError):
        raise ValueError(f"could not convert {type(t).__name__} to datetime: '{t}'") from None


def _strptime(text, fmt, default="__x"):
    try:
        return datetime.strptime(text, fmt)
    except (ValueError, TypeError):
        if default == "__x":
            raise
        return default


def _as_timestamp(d, default="__x"):
    """Wie HA ``as_timestamp``: Zeitpunkt oder Text mit einem Zeitpunkt, sonst der Ersatzwert."""
    try:
        return (datetime.fromisoformat(d) if isinstance(d, str) else d).timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError):
        if default == "__x":
            raise ValueError(f"Template error: as_timestamp got invalid input '{d}'") from None
        return default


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
    env.filters["int"] = _int
    env.filters["round"] = _rnd
    env.filters["is_number"] = _is_number
    env.tests["is_number"] = _is_number
    env.filters["timestamp_custom"] = lambda ts, fmt="%Y-%m-%d %H:%M:%S", local=True: datetime.fromtimestamp(float(ts), timezone.utc).strftime(fmt)
    env.filters["states"] = lambda e: _AKTUELL[0].st.get(e, "unknown")
    env.filters["from_json"] = lambda v: json.loads(v)
    # wie HA (orjson): ohne Leerzeichen
    env.filters["to_json"] = lambda v, ensure_ascii=False, pretty_print=False, sort_keys=False: json.dumps(
        v, ensure_ascii=ensure_ascii, sort_keys=sort_keys, separators=(",", ":"))
    env.tests["match"] = lambda v, pat, ignorecase=False: re.match(pat, str(v), re.I if ignorecase else 0) is not None
    env.tests["search"] = lambda v, pat, ignorecase=False: re.search(pat, str(v), re.I if ignorecase else 0) is not None
    env.filters["regex_search"] = lambda v, pat, ignorecase=False: re.search(pat, str(v), re.I if ignorecase else 0) is not None
    # ab 1.73.0 (Wochenbericht, B-169): wie HA ``regex_findall(value, find, ignorecase)``
    env.filters["regex_findall"] = lambda v, find="", ignorecase=False: re.findall(find, str(v), re.I if ignorecase else 0)
    # ab Baustein 5 (Wochenbericht): wie HA ``regex_replace(value, find, replace, ignorecase)``
    env.filters["regex_replace"] = lambda v="", find="", replace="", ignorecase=False: re.sub(
        find, replace, str(v), flags=re.I if ignorecase else 0)
    return D, env


class BlueprintAusfuehrer:
    def __init__(self, pfad):
        self.D, self.env = _blueprint(str(pfad))
        self.vorg = _vorgaben(self.D["blueprint"]["input"])
        self.modus = self.D.get("mode", "single")
        self.max = int(self.D.get("max", 10))

    def binden(self, welt, eingaben):
        self.welt = welt
        _AKTUELL[0] = welt
        d = dict(welt.eingaben_vorgabe(), notify_actions=NOTIFY)
        d.update(eingaben)
        self.BLUE = self._resolve({k: v for k, v in self.D.items() if k != "blueprint"}, d)
        self.tpl_prev = {}
        self.wartend = _Wartend()

    def item_id(self, item):
        return item[0]["id"]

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

        def gueltig(e):
            if not isinstance(e, str) or "." not in e:
                raise ValueError(f"Invalid entity ID '{e}'")
            return e

        def objekt(e):
            return St(entity_id=e, state=w.st[e], last_changed=w.changed[e], last_reported=w.reported.get(e, w.changed[e]), last_updated=w.updated.get(e, w.changed[e]),
                      attributes=w.attrs.get(e, {}))

        class States:
            def __call__(self, e):
                return w.st.get(gueltig(e), "unknown")

            def __getitem__(self, e):
                return objekt(e) if gueltig(e) in w.st else None

        def expand(*args):
            ids = []
            for a in args:
                ids += a if isinstance(a, (list, tuple)) else [a]
            return sorted((objekt(e) for e in ids if isinstance(e, str) and e in w.st), key=lambda s: s.entity_id)

        g = dict(states=States(), is_state=lambda e, v: w.st.get(gueltig(e)) == v, state_attr=lambda e, a: w.attrs.get(gueltig(e), {}).get(a),
                 now=lambda: w.now, timedelta=timedelta, none=None, expand=expand, strptime=_strptime,
                 today_at=lambda t="": (datetime.combine(w.now.date(), _parse_time(t), w.now.tzinfo) if t
                                        else w.now.replace(hour=0, minute=0, second=0, microsecond=0)),
                 as_timestamp=_as_timestamp)
        if extra:
            g.update(extra)
        return g

    def render(self, t, ctx):
        if isinstance(t, str) and ("{{" in t or "{%" in t):
            return _native(self.env.from_string(t).render(**ctx))
        return t

    # ---- Auslöser ----
    def _fire(self, trig):
        try:
            ctx = self.base_ctx(trig)
        except Exception:  # noqa: BLE001 – wie HA: Fehler in den Variablen → die Automation läuft nicht
            return []
        try:
            if all(self.cond(c, ctx) for c in self.BLUE.get("conditions") or []):
                return [(trig, ctx)]
        except AssertionError:
            raise
        except Exception:  # noqa: BLE001 – wie HA: Fehler in der Bedingung → die Automation läuft nicht
            return []
        return []

    def auf_zustand(self, e, old, new, user, parent):
        out = []
        to = None if new is None else St(state=new, name=e, last_changed=self.welt.changed.get(e), context=St(user_id=user, parent_id=parent))
        for i, t in enumerate(self.BLUE["triggers"]):
            if t["trigger"] != "state":
                continue
            ids = t["entity_id"] if isinstance(t["entity_id"], list) else [t["entity_id"]]
            if e not in ids:
                continue
            # ``to: ~``/``from: ~`` = jede Änderung (hier ändert sich der Zustand immer; nur Attribute kommen nicht vor)
            passt = not ((t.get("from") is not None and old != t["from"]) or (t.get("to") is not None and new != t["to"])
                         or new in (t.get("not_to") or []) or old in (t.get("not_from") or []))
            trig = {"id": t["id"], "entity_id": e, "from_state": St(state=old, last_changed=self.welt.davor) if old is not None else None, "to_state": to}
            if t.get("for"):
                self.wartend.aenderung(i, e, new, passt, self._sekunden(t["for"], {}), self.welt.now, trig)
            elif passt:
                out += self._fire(trig)
        return out

    def ha_aus(self):
        self.tpl_prev = {}
        self.wartend.leeren()

    def auf_ereignis(self, typ, data, user):
        out = []
        for t in self.BLUE["triggers"]:
            if t["trigger"] == "event" and t["event_type"] == typ and all(data.get(k) == v for k, v in (t.get("event_data") or {}).items()):
                out += self._fire({"id": t.get("id"), "event": St(event_type=typ, data=dict(data), context=St(user_id=user))})
        return out

    def trig_ctx(self):
        ctx = self.g({})
        for k, v in self.BLUE.get("trigger_variables", {}).items():
            ctx[k] = self.render(v, ctx) if isinstance(v, str) else v
        return ctx

    def takt(self, prev):
        now, out = self.welt.now, []
        for i, t in enumerate(self.BLUE["triggers"]):
            if t["trigger"] in ("template", "numeric_state"):
                if t["trigger"] == "template":
                    try:
                        v = self.render(t["value_template"], self.trig_ctx()) is True
                    except Exception:  # noqa: BLE001 – Fehler in der Vorlage: hier wie „falsch“ (der Kern ebenso)
                        v = False
                else:  # wie HA: nur eine Zahl zählt; ``above``/``below`` als Grenzen ohne Gleichheit
                    x = _flt(self._zahlenwert(t), None)
                    v = (x is not None and ("above" not in t or x > float(t["above"]))
                         and ("below" not in t or x < float(t["below"])))
                dauer = sum(int((t.get("for") or {}).get(k, 0)) * n for k, n in (("seconds", 1), ("minutes", 60), ("hours", 3600)))
                if not v:
                    self.tpl_prev[i] = None
                elif self.tpl_prev.get(i) is None:
                    self.tpl_prev[i] = [now, False]
                p = self.tpl_prev.get(i)
                if p and not p[1] and (now - p[0]).total_seconds() >= dauer:
                    p[1] = True
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "time" and re.match(r"^\d\d:\d\d(:\d\d)?$", str(t["at"])):  # feste Uhrzeit
                if now.strftime("%H:%M:%S") == (t["at"] if len(t["at"]) == 8 else t["at"] + ":00"):
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "time":
                ts = self.welt.attrs.get(t["at"], {}).get("timestamp")
                if ts and prev.timestamp() < ts <= now.timestamp():
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "time_pattern":
                if muster_passt(*_muster(t), now):
                    out += self._fire({"id": t["id"]})
            elif t["trigger"] == "homeassistant" and now in self.welt.neustart:
                out += self._fire({"id": t["id"]})
            elif t["trigger"] == "state" and t.get("for"):
                for trig in self.wartend.faellig(i, now):
                    out += self._fire(trig)
            elif t["trigger"] not in ("state", "homeassistant", "event"):
                raise AssertionError("Auslöser " + t["trigger"])
        return out

    def _zahlenwert(self, t):
        """Wert eines ``numeric_state``: der Zustand oder (ab 1.74.0) ``value_template`` mit ``state`` als Zustandsobjekt."""
        e = t["entity_id"]
        if "value_template" not in t or e not in self.welt.st:
            return self.welt.st.get(e)
        try:
            return self.render(t["value_template"], dict(self.trig_ctx(), state=St(
                entity_id=e, state=self.welt.st[e], attributes=self.welt.attrs.get(e, {}))))
        except Exception:  # noqa: BLE001 – wie HA: ein Fehler in der Vorlage löst nicht aus
            return None

    def base_ctx(self, trig):
        ctx = self.g({"trigger": trig})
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

    def _sekunden(self, x, ctx):
        if isinstance(x, dict):
            return sum(int(float(self.render(x.get(k, 0), ctx))) * n for k, n in (("seconds", 1), ("minutes", 60), ("hours", 3600)))
        h, m, s = (int(v) for v in str(self.render(x, ctx)).split(":"))
        return h * 3600 + m * 60 + s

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
            elif "repeat" in step and "for_each" in step["repeat"]:  # ab 1.79.4: die Liste gilt vom Beginn an, wie in HA
                liste = self.render(step["repeat"]["for_each"], ctx)
                assert isinstance(liste, list), f"for_each ohne Liste: {liste!r}"  # HA bräche den Lauf ab
                for i, x in enumerate(liste, 1):
                    yield from self.seq(step["repeat"]["sequence"], dict(ctx, repeat=St(index=i, first=i == 1, last=i == len(liste), item=x)))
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
                for _ in range(self._sekunden(step["delay"], ctx)):
                    yield 1
            elif "wait_template" in step:
                fertig = False
                for _ in range(self._sekunden(step["timeout"], ctx)):
                    if self.render(step["wait_template"], ctx) is True:
                        fertig = True
                        break
                    yield 1
                ctx["wait"] = St(completed=fertig)
                if not fertig and step.get("continue_on_timeout", True) is False:
                    raise _Stop()
            elif "stop" in step:
                raise _Stop()
            elif "condition" in step:  # wie HA: nicht erfüllt → der ganze Lauf endet (ohne Fehler)
                if not self.cond(step, ctx):
                    raise _Stop()
            elif "action" in step:
                if step.get("continue_on_error"):
                    try:
                        self.action(step, ctx)
                    except HartFehler:
                        raise
                    except DienstFehler as e:
                        self.welt.fehlversuch(str(e))
                else:
                    self.action(step, ctx)
            else:
                raise AssertionError("unbekannter Schritt " + str(step))

    def action(self, step, ctx):
        a = step["action"]
        data = {k: self.render(v, ctx) for k, v in (step.get("data") or {}).items()}
        if a == "input_text.set_value" and "value" in data:  # Schema cv.string: ein Wörterbuch bleibt sein Text (HA)
            data["value"] = str(data["value"])
        ent = self.render((step.get("target") or {}).get("entity_id"), ctx)
        if a == "logbook.log":
            self.welt.log(data.get("name"), data.get("message"), data.get("entity_id"))
        elif a == "notify.handy":
            self.welt.melde(data.get("anlass"), data.get("title"), data.get("message"), data.get("knoepfe"), data.get("url"))
        else:
            self.welt.dienst(a, ent, data)
