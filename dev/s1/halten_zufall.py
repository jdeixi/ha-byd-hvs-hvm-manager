"""Viele zufällige Abfolgen: Blueprint und Kern direkt nebeneinander, ohne eingefrorene Spuren (braucht jinja2, pyyaml).

  python3 dev/s1/halten_zufall.py <blueprint_de.yaml> <von> <bis>

Für jede Kennzahl laufen ``zufall`` und ``zufall_eng`` aus ``halten_s1.py``. Gezeigt wird je Folge der erste Unterschied, am Ende die Zahl
der gleichen Spuren. Bekannte Unterschiede: siehe „Bewusste Abweichungen“ in ``laden_halten_kern.py``."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import halten_s1 as S  # noqa: E402
import halten_welt as W  # noqa: E402


def eine(art, i, pfad):
    minuten, welt = (S.zufall if art == "z" else S.zufall_eng)(i)
    sz = {"minuten": minuten, "welt": welt}
    try:
        soll, ist = (json.loads(json.dumps(S.spur(S.lauf(a, sz)), ensure_ascii=False, default=str))
                     for a in (W.BlueprintAusfuehrer(pfad), W.KernAusfuehrer("de")))
    except AssertionError as e:  # mehr als 10 Läufe in der Schlange
        return art, i, "aus", str(e)[:80]
    if ist == soll:
        return art, i, "gleich", ""
    a, b = ist["spur"], soll["spur"]
    k = next((k for k in range(max(len(a), len(b))) if (a[k:k + 1] or None) != (b[k:k + 1] or None)), None)
    sichern = [[x for x in s if "save_persistent_states" not in str(x)] for s in (a, b)]
    nur = sichern[0] == sichern[1] and all(ist[x] == soll[x] for x in ist if x != "spur")
    return art, i, "nur gesichert" if nur else "anders", f"Kern {(a[k:k + 1] or ['–'])[0]}\n         Blueprint {(b[k:k + 1] or ['–'])[0]}" if k is not None else "nur am Ende"


if __name__ == "__main__":
    pfad, von, bis = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    aufgaben = [(art, i, pfad) for i in range(von, bis) for art in "ze"]
    zahl = Counter()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        for art, i, was, text in pool.map(eine, *zip(*aufgaben), chunksize=8):
            zahl[was] += 1
            if was != "gleich":
                print(f"{art}{i} {was}: {text}"[:420])
    print(dict(zahl))
