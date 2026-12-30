"""Logbuch-Zeilen der Abläufe, wenn 2.0 nur beobachtet (Z-166). Der Ablauf schreibt „bremst: …“ auch dann, wenn eine alte
Automation schaltet. Der Treiber hängt einen Zusatz an, damit weder ein Mensch noch der Prüfstand der Karte noch der
Wochenbericht (der von 2.0 und der alte von 1.x) das für einen Eingriff hält. Ohne Home Assistant, ohne pytest:

    python3 -m unittest discover -s tests -p "test_treiber_zeile.py" -v
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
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



@dataclass
class Rollen:
    steuermodus: str
    netz_laden: str = "number.fremd"


class EigenerName(unittest.TestCase):
    """Kostal und SMA steuert 2.0 selbst: Meldungen nennen dort nicht „fronius_modbus“ (Z-225)."""

    def treiber(self, eigene: dict[str, str], rolle: str, wirksam: str = C.STUFE_AKTIV):
        gesendet: list = []

        async def rufen(_domain, _dienst, daten, **_k):
            gesendet.append((daten["title"], daten["message"]))
        t = T.Treiber.__new__(T.Treiber)
        t.kern, t.beobachtet = SimpleNamespace(r=Rollen(rolle)), set()
        t._wr = lambda: SimpleNamespace(steuer_entitaeten=lambda: eigene)  # noqa: SLF001
        t.wirksam = lambda: wirksam
        t.entry = SimpleNamespace(options={})
        t.hass = SimpleNamespace(config=SimpleNamespace(language="de"), services=SimpleNamespace(
            has_service=lambda *_a: False, async_call=rufen))
        t._log = lambda name, text, ent, zeile=None, anlass=None: gesendet.append((name, text))  # noqa: SLF001
        return t, gesendet

    def test_nur_mit_eigenen_entitaeten(self):
        satz = "Läuft fronius_modbus?"
        self.assertEqual(self.treiber({"steuermodus": "select.eigen"}, "select.eigen")[0]._eigener_name(satz),  # noqa: SLF001
                         "Läuft BYD HVS/HVM Manager?")
        for eigene, rolle in (({}, "select.speicher"), ({"steuermodus": "select.eigen"}, "select.speicher")):
            self.assertEqual(self.treiber(eigene, rolle)[0]._eigener_name(satz), satz)  # noqa: SLF001

    def test_meldung_und_zeile(self):
        m = T.Meldung(titel="Akku", text="fronius_modbus prüfen", anlass="fehler")
        for wirksam in (C.STUFE_AKTIV, C.STUFE_BEOBACHTEN):
            for eigene, soll in (({"steuermodus": "select.x"}, "BYD HVS/HVM Manager prüfen"), ({}, "fronius_modbus prüfen")):
                t, gesendet = self.treiber(eigene, "select.x", wirksam)
                asyncio.run(t._melde(m))  # noqa: SLF001
                self.assertEqual(len(gesendet), 1)
                self.assertTrue(gesendet[0][1].endswith(soll), gesendet)

    def test_kein_kern_text_bleibt_uebrig(self):
        """Jeder Satz der Kerne, der die fremde Integration nennt, geht durch dieselbe Ersetzung."""
        t = self.treiber({"steuermodus": "select.x"}, "select.x")[0]
        betroffen = [(m, x) for m, _sp, x in texte() if "fronius_modbus" in x]
        self.assertGreater(len(betroffen), 20)
        for m, x in betroffen:
            self.assertNotIn("fronius", t._eigener_name(x), m)  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
