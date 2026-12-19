"""Akku-Steuerung ohne Modus-Helfer: keine Meldung „unknown beendet“ (Fund am SMA-Nachbau, 19.12.2026).

  python3 dev/test_steuerung_ohne_helfer.py

Unter 2.0 läuft der Ablauf auch, bevor die Helfer angelegt sind. Der Modus-Helfer fehlt dann („unknown“), das Ende liegt
in der Vergangenheit – die Prüfung alle 5 Minuten hielt das für „läuft noch, Höchstdauer abgelaufen“ und meldete
„Akku-Steuerung beendet: unknown beendet: Höchstdauer abgelaufen“. Gegenprobe: Mit „Laden aus Netz“ und abgelaufenem
Ende kommt die Meldung weiter (sonst prüfte der Test nichts).
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "s1"))
import welt as W  # noqa: E402

ok = fehler = 0


def pruefe(name, bedingung, info=""):
    global ok, fehler
    if bedingung:
        ok += 1
        print(f"  ✓ {name}")
    else:
        fehler += 1
        print(f"  ✗ {name} {info}")


def lauf(modus, minuten=12):
    w = W.Welt(W.KernAusfuehrer(), st={W.E["modus"]: modus})
    w.queue.append({"id": "start"})
    for _ in range(minuten * 60):
        w.step()
    return w


for modus in ("unknown", "unavailable"):
    w = lauf(modus)
    meldungen = [s for s in w.spur if s[1] == "meldung"]
    dienste = [s for s in w.spur if s[1] == "dienst" and s[3] == W.E["modus"]]
    pruefe(f"Modus „{modus}“: keine Ende-Meldung", not meldungen, meldungen)
    pruefe(f"Modus „{modus}“: Modus-Helfer nicht angefasst", not dienste, dienste)

w = lauf("Laden aus Netz")
ende = [s for s in w.spur if s[1] == "meldung" and "beendet" in s[4]]
pruefe("Gegenprobe „Laden aus Netz“, Ende abgelaufen: Ende-Meldung kommt", bool(ende), w.spur[:5])

print(f"{ok}/{ok + fehler}")
sys.exit(1 if fehler else 0)
