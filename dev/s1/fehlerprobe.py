"""Fehlerprobe für einen S-1-Prüfstand: Jede absichtliche Änderung am Kern muss mindestens eine Spur kippen.

Kopiert die Integration in einen Ordner auf Zeit, baut je eine Änderung in ``datei`` ein und fährt ``<skript> pruefen``
damit (``FBM_KOMPONENTE`` zeigt auf die Kopie). Was überlebt und nicht als gleichwertig vermerkt ist, zeigt eine Lücke in
den Szenarien.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
SRC = Path(os.environ.get("FBM_KOMPONENTE") or REPO / "custom_components" / "byd_hvs_manager")


def probe(datei, skript, aenderungen, gleichwertig=()):
    ueberlebt = []
    for i, (a, b) in enumerate(aenderungen):
        d = tempfile.mkdtemp()
        try:
            shutil.copytree(SRC, d + "/k")
            p = Path(d) / "k" / datei
            t = p.read_text(encoding="utf-8")
            if t.count(a) != 1:
                print(f"{i:2d} PASST NICHT ({t.count(a)}×): {a[:60]!r}")
                ueberlebt.append(a)
                continue
            p.write_text(t.replace(a, b), encoding="utf-8")
            r = subprocess.run([sys.executable, str(REPO / "dev" / "s1" / skript), "pruefen"],
                               env=dict(os.environ, FBM_KOMPONENTE=d + "/k", FP_KURZ="1"), capture_output=True, text=True)
            gefangen = r.returncode != 0
            gleich = a in gleichwertig or (a, b) in gleichwertig  # nur der Text oder genau diese Änderung
            if not gefangen and not gleich:
                ueberlebt.append(a)
            print(f"{i:2d} {'gefangen' if gefangen else 'ÜBERLEBT' + (' (gleichwertig)' if gleich else '')}  ← {a[:60]!r}",
                  flush=True)
        finally:
            shutil.rmtree(d)
    print(f"\n{len(aenderungen) - len(ueberlebt)}/{len(aenderungen)} gefangen oder gleichwertig")
    return not ueberlebt
