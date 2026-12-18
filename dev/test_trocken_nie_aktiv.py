"""Stufe 3 (Übersetzer): Ein Treiber mit trockenen Steuer-Entitäten ist nie „Aktiv“, und sie schreiben nichts.
Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_trocken_nie_aktiv.py

1. ``Treiber.wirksam()`` liefert bei Stufe „aktiv“ nur dann „aktiv“, wenn keine Rolle und keine beobachtete Entität eine
   trockene Steuer-Entität ist (Kostal/SMA, Stufe 3). Damit schreibt auch ``nachhelfen`` (nur bei ``aktiv``) nichts.
2. Jede Unterklasse, die ``wirksam()`` überschreibt, ruft ``super().wirksam()`` – sonst ginge die Sperre verloren.
3. ``uebersetzer.py`` kennt keinen Weg zum Wechselrichter (kein Modbus, kein Dienst-Aufruf, kein ``wr_lesen``-Schreiben).
"""
import ast
import asyncio
import importlib
import inspect
import pkgutil
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, ".")
from custom_components.byd_hvs_manager import treiber as T  # noqa: E402
from custom_components.byd_hvs_manager.ablauf import Aufruf  # noqa: E402
from custom_components.byd_hvs_manager.const import STUFE_AKTIV, STUFE_BEOBACHTEN  # noqa: E402
from custom_components.byd_hvs_manager.steuerung_kern import SteuerRollen  # noqa: E402

fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info else ""))


SM, NL, NE = "select.kostal_speicher_steuermodus", "number.kostal_netz_ladeleistung", "number.kostal_netz_entladeleistung"
TROCKEN = {"steuermodus": SM, "netz_laden": NL, "netz_entladen": NE}


class Probe(T.Treiber):
    _s = STUFE_AKTIV

    @property
    def stufe(self):
        return self._s


def treiber(rollen=None, beobachtet=(), trocken=TROCKEN, stufe=STUFE_AKTIV):
    t = Probe.__new__(Probe)
    wr = None if trocken is None else SimpleNamespace(steuer_entitaeten=lambda: dict(trocken))
    t.entry = SimpleNamespace(runtime_data=SimpleNamespace(wr=wr))
    t.kern = SimpleNamespace(r=rollen)
    t.beobachtet = set(beobachtet)
    t._s = stufe
    return t


def rollen(sm, nl, ne):
    return SteuerRollen(modus="input_select.akku_modus", leistung="input_number.l", ziel="input_number.z",
                        dauer="input_number.d", ende="input_datetime.e", soc="sensor.soc", steuermodus=sm,
                        netz_laden=nl, netz_entladen=ne)


# 1. wirksam()
t = treiber(rollen(SM, NL, NE))
check("Akku-Steuerung mit Kostal-Entitäten, Stufe aktiv → beobachten", t.wirksam() == STUFE_BEOBACHTEN, t.wirksam())
check("… und sieht den Schatten (schreibt nicht, beobachtet)", t.sieht_schatten())
t = treiber(rollen("select.fm_steuermodus", NL, "number.fm_entladen"))
check("eine Rolle trocken (Netz-Ladeleistung) reicht → beobachten", t.wirksam() == STUFE_BEOBACHTEN, t.wirksam())
t = treiber(None, beobachtet={SM, "sensor.soc"})
check("Treiber beobachtet den trockenen Steuermodus (z. B. Sanft) → beobachten", t.wirksam() == STUFE_BEOBACHTEN)
t = treiber(rollen("select.fm_steuermodus", "number.fm_laden", "number.fm_entladen"))
check("fronius_modbus-Entitäten bei vorhandenem Übersetzer → aktiv bleibt", t.wirksam() == STUFE_AKTIV, t.wirksam())
t = treiber(rollen("select.fm_steuermodus", "number.fm_laden", "number.fm_entladen"), trocken=None)
check("kein Übersetzer (Fronius) → aktiv unverändert", t.wirksam() == STUFE_AKTIV, t.wirksam())
t = treiber(rollen(SM, NL, NE), trocken={})
check("Übersetzer ohne trockene Entitäten (nur lesen) → aktiv unverändert", t.wirksam() == STUFE_AKTIV, t.wirksam())
for s in (STUFE_BEOBACHTEN, "aus"):
    t = treiber(rollen(SM, NL, NE), stufe=s)
    check(f"Stufe {s} bleibt {s}", t.wirksam() == s, t.wirksam())

# 1b. nachhelfen („Alles zurücksetzen“, Z-046) schreibt mit trockenen Entitäten nichts
aufrufe = []


async def _aufruf(s, ctx):
    aufrufe.append(s.entity_id)
    return True


def helfen(t):
    t._aufruf, t.verbund = _aufruf, SimpleNamespace(kennung="probe")
    return asyncio.run(t.nachhelfen(Aufruf("select.select_option", SM, {"option": "auto"}, weiter=True)))


check("nachhelfen mit Kostal-Entitäten, Stufe aktiv → nichts (None), kein Aufruf",
      helfen(treiber(rollen(SM, NL, NE))) is None and not aufrufe, aufrufe)
check("nachhelfen mit fronius_modbus-Entitäten, Stufe aktiv → ruft auf",
      helfen(treiber(rollen("select.fm_steuermodus", "number.fm_laden", "number.fm_entladen"))) is True and aufrufe,
      aufrufe)

# 2. Unterklassen
pkg = importlib.import_module("custom_components.byd_hvs_manager")
for m in pkgutil.iter_modules(pkg.__path__):
    try:
        importlib.import_module(f"{pkg.__name__}.{m.name}")
    except Exception as e:  # noqa: BLE001 – Module, die nur in laufendem HA laden, zählen hier nicht
        print(f"  (nicht geladen: {m.name}: {type(e).__name__})")
klassen, stack = [], list(T.Treiber.__subclasses__())
while stack:
    k = stack.pop()
    klassen.append(k)
    stack.extend(k.__subclasses__())
klassen = [k for k in klassen if k is not Probe]
check("Treiber-Unterklassen gefunden", len(klassen) >= 10, len(klassen))
for k in klassen:
    if "wirksam" in k.__dict__:
        check(f"{k.__name__}.wirksam ruft super().wirksam()", "super().wirksam()" in inspect.getsource(k.wirksam))

# 3. Übersetzer schreibt nichts
quelle = Path("custom_components/byd_hvs_manager/uebersetzer.py").read_text()
baum = ast.parse(quelle)
namen = {n.attr for n in ast.walk(baum) if isinstance(n, ast.Attribute)} | {
    n.id for n in ast.walk(baum) if isinstance(n, ast.Name)}
verboten = {"async_call", "write_register", "write_registers", "schreiben", "_aufruf", "pymodbus", "AsyncModbusTcpClient"}
check("uebersetzer.py ruft keinen Dienst und kein Modbus auf", not (namen & verboten), sorted(namen & verboten))
importe = {a.name for n in ast.walk(baum) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | {
    n.module or "" for n in ast.walk(baum) if isinstance(n, ast.ImportFrom)}
check("uebersetzer.py importiert keinen Modbus-Leser/-Schreiber", not any("modbus" in i.lower() for i in importe), sorted(importe))

print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
