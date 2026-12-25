"""Welche Modul-Sensoren das Ausgleichs-Halten für seine Suche bekommt (Kennzahlen.modul_sensoren), ohne Home Assistant:
Die zwei Methoden werden aus dem Quelltext geholt und an einem kleinen Ersatz aufgerufen."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace as N
import unittest

QUELLE = Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager" / "kennzahlen.py"


def _kennzahlen(je_turm: int, tuerme: int, module: dict, zustaende: dict[str, bool]):
    """→ Ersatz mit den echten Methoden; zustaende: Entität → „restored“ (nur im Register, in diesem Lauf nicht angelegt)."""
    klasse = next(k for k in ast.parse(QUELLE.read_text(encoding="utf-8")).body if isinstance(k, ast.ClassDef) and any(
        getattr(m, "name", "") == "modul_sensoren" for m in k.body))
    baum = ast.parse("from __future__ import annotations\nclass K: pass")
    baum.body[1].body = [m for m in klasse.body if getattr(m, "name", "") in ("_zustand", "modul_sensoren")]
    raum: dict = {}
    exec(compile(baum, str(QUELLE), "exec"), raum)  # noqa: S102 – eigener Quelltext
    k = raum["K"]()
    st = {e: N(entity_id=e, attributes={"restored": True} if alt else {}) for e, alt in zustaende.items()}
    k.je_turm, k.tuerme, k._module, k.hass = je_turm, tuerme, module, N(states=st)
    return k


class ModulSensorenTest(unittest.TestCase):
    def test_drei_tuerme(self):
        module = {(t, m): [f"sensor.t{t}m{m}"] for t in (1, 2, 3) for m in (1, 2)}
        k = _kennzahlen(2, 3, module, {ids[0]: False for ids in module.values()})
        self.assertEqual(k.modul_sensoren(), (2, {tm: ids[0] for tm, ids in module.items()}))

    def test_reste_ueber_der_anzahl_zaehlen_nicht(self):
        """Ein Turm oder Modul weniger als früher: Die alten Einträge stünden sonst für immer auf „nicht lesbar“."""
        module = {(1, 1): ["a"], (1, 2): ["b"], (1, 3): ["c"], (2, 1): ["d"]}
        k = _kennzahlen(2, 1, module, {"a": False, "b": False, "c": True, "d": True})
        self.assertEqual(k.modul_sensoren(), (2, {(1, 1): "a", (1, 2): "b"}))

    def test_der_angelegte_geht_vor_dem_eintrag_aus_einem_frueheren_lauf(self):
        k = _kennzahlen(2, 1, {(1, 1): ["alt", "neu"], (1, 2): ["nur_alt"]}, {"alt": True, "neu": False, "nur_alt": True})
        self.assertEqual(k.modul_sensoren()[1], {(1, 1): "neu", (1, 2): "nur_alt"})

    def test_ohne_zustand_kein_sensor(self):
        k = _kennzahlen(0, 1, {(1, 1): ["fehlt"], (4, 8): ["da"]}, {"da": False})
        self.assertEqual(k.modul_sensoren(), (0, {(4, 8): "da"}))


if __name__ == "__main__":
    unittest.main()
