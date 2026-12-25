"""Texte zu SMA und Kostal in Dialog, Anleitung und Logbuch: Sagen sie, was es wirklich gibt? Ohne Home Assistant, ohne
pytest:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import re
import sys
import types
import unittest

_REPO = Path(__file__).resolve().parents[1]
_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or _REPO / "custom_components" / "byd_hvs_manager")
if "fbm" not in sys.modules:
    _pkg = types.ModuleType("fbm")
    _pkg.__path__ = [str(_ORDNER)]
    sys.modules["fbm"] = _pkg
SK = importlib.import_module("fbm.steuern_kern")
KB, KS, SB, SS = (importlib.import_module(f"fbm.{n}") for n in ("kostal_befehle", "kostal_steuern", "sma_befehle",
                                                                "sma_steuern"))

ANLEITUNG = {"de": "docs/anleitung.md", "en": "docs/guide.md"}
TEXTE = {s: json.loads((_ORDNER / "translations" / f"{s}.json").read_text("utf-8")) for s in ANLEITUNG}


def anleitung(sprache: str) -> str:
    """Der Text in einer Zeile: Zitate gehen über Zeilenumbrüche."""
    return re.sub(r"\s+", " ", (_REPO / ANLEITUNG[sprache]).read_text("utf-8"))


class TexteWechselrichter(unittest.TestCase):
    def test_strings_wie_en(self) -> None:
        self.assertEqual((_ORDNER / "strings.json").read_bytes(), (_ORDNER / "translations" / "en.json").read_bytes())

    def test_auswahl(self) -> None:
        """„nur lesen“ heißt nur noch, was 2.0 wirklich nur lesen kann."""
        for sprache, nur_lesen, test in (("de", "nur lesen", "(Test)"), ("en", "read-only", "(test)")):
            wahl = TEXTE[sprache]["selector"]["wr_typ"]["options"]
            self.assertEqual({k for k, v in wahl.items() if nur_lesen in v}, {"sungrow"})
            self.assertEqual({k for k, v in wahl.items() if v.endswith(test)}, {"sma", "kostal", "sungrow"})
            schritt = TEXTE[sprache]["options"]["step"]
            self.assertNotIn(nur_lesen, schritt["init"]["menu_options"]["wechselrichter"])
            self.assertNotRegex(schritt["wechselrichter"]["description"], rf"\([Tt]est, {nur_lesen}\)")

    def test_anleitung_zitiert_die_auswahl(self) -> None:
        for sprache in ANLEITUNG:
            wahl = TEXTE[sprache]["selector"]["wr_typ"]["options"]
            zitate = re.findall(r"(?:Wechselrichter|Inverter)\*\* → [„“]([^“”]+)[“”]", anleitung(sprache))
            self.assertEqual(zitate, [wahl["sma"], wahl["kostal"], wahl["sungrow"]], sprache)

    def test_anleitung_zitiert_den_takt(self) -> None:
        """„würde … schreiben, alle … s neu“: der Takt, mit dem 2.0 beim Steuern wirklich schreibt."""
        soll = [("SMA", int(SK.WERTE_SMA.schreiben_s)), ("Kostal", int(SK.WERTE_KOSTAL.schreiben_s))]
        for sprache, muster in (("de", r"„(SMA|Kostal): würde [^“]*, alle (\d+) s neu“"),
                                ("en", r"[“\"](SMA|Kostal): would write [^”\"]*, every (\d+) s[”\"]")):
            self.assertEqual([(n, int(s)) for n, s in re.findall(muster, anleitung(sprache))], soll, sprache)

    def test_logbuch_wie_beim_steuern(self) -> None:
        """„Nur beobachten“ nennt genau die Register und Werte, die das Steuern schreibt."""
        watt = {"netz_laden": 500, "netz_entladen": 400}
        kostal = {"werte": {"steuerung": 2, "soc": 57, "soc_genau": 57.3, "lade_max_w": 6900.0, "entlade_max_w": 6500.0}}
        sma = {"zustand": SB.BESTANDEN, "werte": {}}
        for befehle, regeln, probe in ((KB.befehle, KS.Regeln(SK.WERTE_KOSTAL), kostal),
                                       (SB.befehle, SS.Regeln(SK.WERTE_SMA), sma)):
            for modus, w in (("charge_from_grid", 500), ("discharge_to_grid", 400), ("block_charging", 0),
                             ("block_discharging", 0)):
                satz = regeln.satz(modus, w, SK.Freigabe(True, offen=(6900.0, 6500.0)))
                v = befehle(modus, watt, probe)
                self.assertEqual({r: x for r, _typ, x in v.schreiben}, satz, modus)
                self.assertEqual(v.nachschreiben_s, regeln.werte.schreiben_s)

    def test_dialog_steuern(self) -> None:
        """Nur die ersten beiden Häkchen stellen die Stufe zurück, und wer am Gerät steuert, erfährt vom Akku-Modus."""
        for sprache, haekchen, am_geraet in (
                ("de", "die ersten beiden Häkchen setzt oder herausnimmst",
                 "Stell dafür die Akku-Steuerung auf „Nur beobachten“"),
                ("en", "set or remove the first two ticks", "Set battery control to “Observe only” for this")):
            text = TEXTE[sprache]["options"]["step"]["wr_steuern"]["description"]
            self.assertIn(haekchen, text)
            self.assertIn(am_geraet, text)
            self.assertTrue(("ersten beiden Häkchen" if sprache == "de" else "first two ticks") in anleitung(sprache))


if __name__ == "__main__":
    unittest.main()
