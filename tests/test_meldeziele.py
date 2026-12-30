"""Eigenes Meldeziel je Funktion (Z-114): Menü „Meldungen“, Vorschlag aus 1.x und was der Treiber daraus macht. Ohne Home
Assistant; mit ihm prüft es dev/test_reserve_ha.mjs.

    python3 -m unittest discover -s tests -p "test_meldeziele.py" -v
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any
import unittest
from unittest import mock

from ablauf_teil2 import nur_neu
import test_ladestand_rollen as TL

AB, C, TR = TL._module("altbestand", "const", "treiber") if TL.CF else [None] * 3  # noqa: SLF001
CF = TL.CF
KOMPONENTE = Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager"
HANDY, TABLET, HIER, GLEICH = "mobile_app_a", "mobile_app_b", "seitenleiste", "wie_steuerung"


def _an(dienst: str) -> dict[str, Any]:
    return {"notify_actions": [{"action": dienst, "data": {"message": "{{ message }}"}}]}


@nur_neu
class Ziel(unittest.TestCase):
    def _ziel(self, funktion: str, **optionen: Any) -> str:
        return TR.Treiber.meldeziel(SimpleNamespace(MELDEZIEL=funktion, entry=SimpleNamespace(options=optionen)))

    def test_ohne_eigene_wahl_wie_bis_b25(self) -> None:
        for funktion in ("", *C.MELDEZIELE):
            with self.subTest(funktion):
                self.assertEqual(self._ziel(funktion), HIER)
                self.assertEqual(self._ziel(funktion, steuerung_ziel=HANDY), HANDY)

    def test_eigene_wahl(self) -> None:
        o = {"steuerung_ziel": HANDY, "meldeziel_woche": HIER, "meldeziel_vollladen": TABLET, "meldeziel_reserve": GLEICH}
        self.assertEqual([self._ziel(f, **o) for f in ("woche", "vollladen", "reserve", "halten", "")], [HIER, TABLET, HANDY, HANDY, HANDY])

    def test_jeder_treiber_nennt_sein_ziel(self) -> None:
        """Genau die Funktionen, die Meldungen schicken – sonst stünde im Menü etwas, das nichts tut, oder es fehlte etwas."""
        genannt, melden = set(), set()
        for datei in KOMPONENTE.glob("*.py"):
            text = datei.read_text(encoding="utf-8")
            genannt |= set(re.findall(r'^    MELDEZIEL = "(\w+)"', text, re.M))
            kern = KOMPONENTE / f"{datei.stem}_kern.py" if datei.stem != "halten" else KOMPONENTE / "laden_halten_kern.py"
            if re.search(r"^    MELDUNG = ", text, re.M) and kern.exists() and re.search(r"\bMeldung\(", kern.read_text(encoding="utf-8")):
                melden.add(datei.stem)
        self.assertEqual(genannt, set(C.MELDEZIELE))
        namen = {"kalibrierhilfe": "kalib", "wochenbericht": "woche"}
        self.assertEqual({namen.get(m, m) for m in melden} - {"steuerung"}, set(C.MELDEZIELE))


@nur_neu
class AusDenAlten(unittest.TestCase):
    def _ziele(self, *automationen: Any) -> dict[str, str]:
        return AB.meldeziele(TL._hass(*automationen))  # noqa: SLF001

    def test_je_funktion(self) -> None:
        self.assertEqual(self._ziele(TL._auto("automation.a", "akku_wochenbericht.yaml"),  # noqa: SLF001
                                     TL._auto("automation.b", "fronius_akku_vollladen_en.yaml", **_an(f"notify.{HANDY}"))),  # noqa: SLF001
                         {"meldeziel_woche": HIER, "meldeziel_vollladen": HANDY})

    def test_unklar_heisst_kein_vorschlag(self) -> None:
        zwei = [TL._auto(f"automation.{x}", "akku_wochenbericht.yaml") for x in "ab"]  # noqa: SLF001
        self.assertEqual(self._ziele(*zwei), {})
        self.assertEqual(self._ziele(TL._auto("automation.a", "akku_wochenbericht.yaml", **_an("script.melden"))), {})  # noqa: SLF001
        unlesbar = SimpleNamespace(entity_id="automation.a", referenced_blueprint="jdeixi/akku_wochenbericht.yaml")
        self.assertEqual(self._ziele(unlesbar), {}, "nicht verfügbar: Eingaben unbekannt, nicht „Vorgabe“")


@nur_neu
class Dialog(unittest.TestCase):
    def _vorgaben(self, optionen: dict[str, Any], alte: dict[str, str]) -> dict[str, str]:
        felder: dict[str, str] = {}

        def feld(opt: str, default: Any = None) -> str:
            felder[opt] = default
            return opt

        with mock.patch.object(CF.vol, "Required", feld), mock.patch.object(CF, "_ziele", lambda _h, _z: []):
            CF._meldeziel_schema(None, optionen, alte)  # noqa: SLF001
        return felder

    def test_vorgaben(self) -> None:
        gleich = dict.fromkeys(C.MELDEZIELE.values(), GLEICH)
        self.assertEqual(self._vorgaben({}, {}), gleich)
        alte = {"meldeziel_woche": HIER, "meldeziel_vollladen": HANDY}
        self.assertEqual(self._vorgaben({"steuerung_ziel": HANDY}, alte), {**gleich, "meldeziel_woche": HIER}, "gleiches Ziel: kein eigenes")
        self.assertEqual(self._vorgaben({}, alte), {**gleich, "meldeziel_vollladen": HANDY})

    def test_gespeichert_geht_vor(self) -> None:
        o = {"steuerung_ziel": HANDY, "meldeziel_woche": GLEICH, "meldeziel_reserve": TABLET}
        v = self._vorgaben(o, {"meldeziel_woche": HIER, "meldeziel_reserve": HIER})
        self.assertEqual((v["meldeziel_woche"], v["meldeziel_reserve"]), (GLEICH, TABLET))

    def test_texte(self) -> None:
        for sprache in ("de", "en"):
            d = json.loads((KOMPONENTE / "translations" / f"{sprache}.json").read_text(encoding="utf-8"))
            schritte = d["options"]["step"]
            self.assertEqual(list(schritte["meldungen"]["data"]), list(C.MELDEZIELE.values()))
            self.assertIn("meldungen", schritte["init"]["menu_options"])
            self.assertEqual(set(d["selector"]["meldeziel"]["options"]), {GLEICH, HIER})


if __name__ == "__main__":
    unittest.main()
