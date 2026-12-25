"""Logbuch-Zeilen der Abläufe, wenn 2.0 nur beobachtet (Z-166). Der Ablauf schreibt „bremst: …“ auch dann, wenn eine alte
Automation schaltet. Der Treiber hängt einen Zusatz an, damit weder ein Mensch noch der Prüfstand der Karte noch der
Wochenbericht (der von 2.0 und der alte von 1.x) das für einen Eingriff hält. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_treiber_zeile.py" -v
"""

from __future__ import annotations

from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_sprache_treiber as TT  # noqa: E402 – lädt die Module mit nachgestelltem Home Assistant

_P = TT._PAKET  # noqa: SLF001
T, WB, C = (sys.modules[f"{_P}.{n}"] for n in ("treiber", "wochenbericht_kern", "const"))
KERNE = [m for n, m in sorted(sys.modules.items()) if n.startswith(f"{_P}.") and n.endswith("_kern")
         and isinstance(getattr(m, "TEXTE", None), dict) and {"de", "en"} <= set(m.TEXTE)]
KARTE = Path(__file__).resolve().parents[1] / "custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js"


def zeile(text: str, sprache: str = "de", wirksam: str = C.STUFE_BEOBACHTEN) -> str:
    return T.Treiber._zeile(SimpleNamespace(wirksam=lambda: wirksam, hass=SimpleNamespace(  # noqa: SLF001
        config=SimpleNamespace(language=sprache))), text)


def klasse(text: str) -> int:
    """Wie Prüfstand und Wochenbericht von 1.x: 2 Warnung, 1 hätte, 0 Eingriff, -1 zählt nicht."""
    return 2 if WB.WARN_RE.search(text) else 1 if WB.WOULD_RE.search(text) else 0 if WB.DID_RE.search(text) else -1


def texte():
    """Alle Sätze der Abläufe, Platzhalter mit einer Zahl gefüllt."""
    def tief(wert):
        if isinstance(wert, str):
            yield re.sub(r"\{[^{}]*\}", "9", wert)
        elif isinstance(wert, dict):
            for w in wert.values():
                yield from tief(w)
    for m in KERNE:
        for sp in ("de", "en"):
            for text in tief(m.TEXTE[sp]):
                yield m.__name__.rsplit(".", 1)[1], sp, text


class Zeile(unittest.TestCase):
    def test_beispiele(self):
        self.assertEqual(zeile("bremst: Notstromreserve 5 → 12 %"), "bremst: Notstromreserve 5 → 12 % (nur beobachtet)")
        self.assertEqual(zeile("brakes: backup reserve 5 → 12 %", "en"), "brakes: backup reserve 5 → 12 % (observed only)")
        self.assertEqual(zeile("heute nicht gestartet: Laden & Halten läuft"),
                         "heute nicht gestartet: Laden & Halten läuft (2.0 beobachtet)")
        self.assertEqual(zeile("gelöst", "fr"), "gelöst (2.0 is observing)")  # Logbuch: nur Deutsch oder Englisch

    def test_aktiv_unveraendert(self):
        for _m, sp, text in texte():
            self.assertEqual(zeile(text, sp, C.STUFE_AKTIV), text)

    def test_schon_gesagt(self):
        for text in ("würde bremsen (nur beobachtet): Notstromreserve 5 → 12 %", "nur beobachtet: lädt mit 500 W",
                     "Nur beobachten – lädt ab 01:00", "Observe only – charges from 01:00", "would brake (observed only)"):
            self.assertEqual(zeile(text), text)

    def test_nie_ein_eingriff(self):
        """Kein Satz zählt beim Beobachten als Eingriff, und keiner, der bisher nicht zählte, zählt jetzt."""
        eingriffe = set()
        for modul, sp, text in texte():
            vorher, nachher = klasse(text), klasse(zeile(text, sp))
            self.assertEqual(nachher, 1 if vorher == 0 else vorher, (modul, sp, text))
            if vorher == 0:
                eingriffe.add(modul)
        self.assertLessEqual({"entlade_bremse_kern", "lade_bremse_kern", "reserve_kern", "netzladen_sanft_kern"}, eingriffe)
        self.assertGreater(len(KERNE), 12)

    def test_karte_kennt_dieselben_worte(self):
        """Der Prüfstand der Karte ordnet mit eigenen Regeln ein: „nur beobachtet“ ja, „2.0 beobachtet“ nein."""
        muster = re.search(r"^  would: /(.+)/i,$", KARTE.read_text(encoding="utf-8"), re.M).group(1)
        for sp in ("de", "en"):
            self.assertRegex(zeile({"de": "senkt auf 9 W", "en": "lowers to 9 W"}[sp], sp), re.compile(muster, re.I))
            self.assertNotRegex(zeile({"de": "gelöst", "en": "released"}[sp], sp), re.compile(muster, re.I))


if __name__ == "__main__":
    unittest.main()
