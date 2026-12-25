"""Python-Seite für dev/test_warnungen_vorlagen.mjs: liest Fälle (JSON auf stdin), rechnet sie mit warnungen_kern.py.

Eingabe: {"jetzt": "2026-12-09T12:00:00", "frueh": [{lang, quellen, einstellungen, url}], "zell": [{grund, lang, werte,
module, tuerme, je_turm}]}. Ausgabe: {"frueh": [{befunde, titel, text}], "zell": [{titel, text}]}.
"""

from __future__ import annotations

from datetime import datetime
import importlib
import json
from pathlib import Path
import sys
import types

sys.modules["fbm"] = types.ModuleType("fbm")  # die Integration ohne ihr __init__ (das Home Assistant braucht)
sys.modules["fbm"].__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager")]
K = importlib.import_module("fbm.warnungen_kern")

ein = json.load(sys.stdin)
jetzt = datetime.fromisoformat(ein["jetzt"])
aus = {"frueh": [], "zell": []}
for f in ein["frueh"]:
    q = K.FruehQuellen(**f["quellen"])
    e = K.FruehEinstellungen(**f["einstellungen"])
    b = K.frueh_befunde(q, e, jetzt, f["lang"])
    titel, txt = K.frueh_meldung(b, f.get("url", ""), f["lang"])
    aus["frueh"].append({"befunde": b, "titel": titel, "text": txt})
for f in ein["zell"]:
    module = {(int(k.split(".")[0]), int(k.split(".")[1])): v for k, v in f["module"].items()}
    zelle = K.schwaechste_zelle(module, f["tuerme"], f["je_turm"])
    titel, txt = K.zell_meldung(f["grund"], f["lang"], zelle=zelle, **f["werte"])
    aus["zell"].append({"titel": titel, "text": txt, "zelle": zelle})
json.dump(aus, sys.stdout, ensure_ascii=False)
