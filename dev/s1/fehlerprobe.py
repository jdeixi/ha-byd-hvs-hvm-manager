"""Fehlerprobe für einen S-1-Prüfstand: Jede absichtliche Änderung am Kern muss mindestens eine Spur kippen.

Kopiert die Integration in einen Ordner auf Zeit, baut je eine Änderung in ``datei`` ein und fährt ``<skript> pruefen``
damit (``FBM_KOMPONENTE`` zeigt auf die Kopie). Was überlebt und nicht als gleichwertig vermerkt ist, zeigt eine Lücke in
den Szenarien.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
SRC = Path(os.environ.get("FBM_KOMPONENTE") or REPO / "custom_components" / "byd_hvs_manager")


def _heil(skript):
    """Ohne Änderung muss alles gleich sein – sonst gälte jede Änderung als gefangen."""
    r = subprocess.run([sys.executable, str(REPO / "dev" / "s1" / skript), "pruefen"], env=dict(os.environ, FBM_KOMPONENTE=str(SRC), FP_KURZ="1"),
                       capture_output=True, text=True)
    return r.returncode == 0


def _eine(datei, skript, a, b, gleichwertig):
    """Eine Änderung: (gefangen oder gleichwertig, Text für die Zeile)."""
    d = tempfile.mkdtemp()
    try:
        shutil.copytree(SRC, d + "/k")
        p = Path(d) / "k" / datei
        t = p.read_text(encoding="utf-8")
        if t.count(a) != 1:
            return False, f"PASST NICHT ({t.count(a)}×): {a[:60]!r}"
        try:
            compile(t.replace(a, b), datei, "exec")
        except SyntaxError as e:  # fiele immer durch und prüfte nichts
            return False, f"SYNTAXFEHLER ({e.msg}): {b[:60]!r}"
        p.write_text(t.replace(a, b), encoding="utf-8")
        r = subprocess.run([sys.executable, str(REPO / "dev" / "s1" / skript), "pruefen"],
                           env=dict(os.environ, FBM_KOMPONENTE=d + "/k", FP_KURZ="1"), capture_output=True, text=True)
        gefangen = r.returncode != 0
        gleich = a in gleichwertig or (a, b) in gleichwertig  # nur der Text oder genau diese Änderung
        wort = "gefangen" if gefangen else "ÜBERLEBT" + (" (gleichwertig)" if gleich else "")
        return gefangen or gleich, f"{wort}  ← {a[:60]!r}" + ("" if gefangen or gleich else f" → {b[:90]!r}")
    finally:
        shutil.rmtree(d)


def probe(datei, skript, aenderungen, gleichwertig=()):
    """Alle Änderungen, mehrere zugleich (FP_ZUGLEICH, sonst die halbe Zahl der Kerne)."""
    if not _heil(skript):
        print(f"{skript} ist schon ohne Änderung rot – erst dort nachsehen")
        return False
    aenderungen = aenderungen[int(os.environ.get("FP_AB") or 0):]  # nur ab dieser Nummer (neu ergänzte stehen hinten)
    zugleich = int(os.environ.get("FP_ZUGLEICH") or max(1, (os.cpu_count() or 2) // 2))
    gut = 0
    with ThreadPoolExecutor(zugleich) as pool:
        for i, (ok, text) in enumerate(pool.map(lambda x: _eine(datei, skript, x[0], x[1], gleichwertig), aenderungen)):
            print(f"{i:2d} {text}", flush=True)
            gut += ok
    print(f"\n{gut}/{len(aenderungen)} gefangen oder gleichwertig")
    return gut == len(aenderungen)
