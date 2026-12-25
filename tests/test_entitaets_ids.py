"""Entitäts-IDs: Deutsch auf einem deutschen System, sonst Englisch, in jeder Sprache (entity.py, ``IdMixin``).
Ohne Home Assistant, ohne pytest; mit ihm prüft es dev/test_sprach_ids_ha.mjs.

    python3 -m unittest discover -s tests -p "test_entitaets_ids.py" -v
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import types
import unicodedata
import unittest
from unittest import mock

_ORDNER = Path(os.environ.get("FBM_KOMPONENTE") or Path(__file__).resolve().parents[1] / "custom_components"
               / "byd_hvs_manager")
_PAKET = "fbm_ids"
DOMAIN = "byd_hvs_manager"
ANDERE = ("en", "it", "fr", "es", "pt", "cs", "pl", "sl", "hr", "sk", "nl", "pt-BR", "es-419", "en-GB", "gsw")
# Was Home Assistant statt des übersetzten Namens nähme; dann stimmten Name und ID nicht mehr zusammen
EIGENER_NAME = {"_attr_name", "name", "entity_description", "suggested_object_id", "_attr_translation_placeholders",
                "translation_placeholders"}

NAMEN = {s: json.loads((_ORDNER / "translations" / f"{s}.json").read_text(encoding="utf-8"))["entity"] for s in ("de", "en")}


# ---- entity.py mit nachgestelltem Home Assistant ---------------------------------------------------------------------

class Speicher:
    """Die geladenen Übersetzungen, wie ``async_get_cached_translations`` sie liefert: eine je Sprache."""

    def __init__(self) -> None:
        self.texte: dict[str, dict[str, str]] = {}

    def lesen(self, _hass, sprache, kategorie, integration=None):
        assert (kategorie, integration) == ("entity", DOMAIN)
        return self.texte.get(sprache, {})


SPEICHER = Speicher()


def _entity():
    """entity.py laden; von Home Assistant braucht es nur ein paar Namen."""
    irgendwas = type("Irgendwas", (), {})
    da = {"homeassistant": {}, "homeassistant.config_entries": {"ConfigEntry": irgendwas}, "homeassistant.helpers": {},
          "homeassistant.helpers.device_registry": {"DeviceEntryType": irgendwas, "DeviceInfo": dict},
          "homeassistant.helpers.translation": {"async_get_cached_translations": SPEICHER.lesen}}
    module = {_PAKET: types.ModuleType(_PAKET)}
    module[_PAKET].__path__ = [str(_ORDNER)]
    for name, inhalt in da.items():
        module[name] = types.ModuleType(name)
        vars(module[name]).update(inhalt)
    with mock.patch.dict(sys.modules, module):
        spec = importlib.util.spec_from_file_location(f"{_PAKET}.entity", _ORDNER / "entity.py")
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
    return modul


ENTITY = _entity()


class VonHomeAssistant:
    """Entität von Home Assistant: Der Name für die ID kommt aus der Sprache des Systems."""

    def __init__(self, sprache: str, domain: str, schluessel: str) -> None:
        self.hass = types.SimpleNamespace(config=types.SimpleNamespace(language=sprache))
        self.platform = types.SimpleNamespace(domain=domain)
        self.translation_key = schluessel

    @property
    def suggested_object_id(self) -> str:
        return f"System {self.hass.config.language}"


class IdMixinTest(unittest.TestCase):
    def setUp(self):
        SPEICHER.texte = {"en": {f"component.{DOMAIN}.entity.{dom}.{k}.name": v["name"]
                                 for dom, x in NAMEN["en"].items() for k, v in x.items()}}

    def _id(self, sprache: str, domain: str = "sensor", schluessel: str = "tagesarchiv") -> str:
        klasse = type("Eigene", (ENTITY.IdMixin, VonHomeAssistant), {})
        return klasse(sprache, domain, schluessel).suggested_object_id

    def test_jede_andere_sprache_bekommt_englische_ids(self):
        for sprache in ANDERE:
            with self.subTest(sprache):
                self.assertEqual({(dom, k): self._id(sprache, dom, k) for dom, x in NAMEN["en"].items() for k in x},
                                 {(dom, k): v["name"] for dom, x in NAMEN["en"].items() for k, v in x.items()})

    def test_deutsch_bleibt_wie_home_assistant_es_macht(self):
        self.assertEqual(self._id("de"), "System de")

    def test_ohne_englischen_text_gilt_home_assistant(self):
        self.assertEqual(self._id("fr", "sensor", "gibt_es_nicht"), "System fr")
        SPEICHER.texte = {}
        self.assertEqual(self._id("fr"), "System fr")


# ---- Quelltext der Integration ---------------------------------------------------------------------------------------

def _name(k: ast.AST) -> str:
    return k.attr if isinstance(k, ast.Attribute) else k.id if isinstance(k, ast.Name) else ""


def _entitaeten() -> tuple[dict[str, ast.ClassDef], dict[str, ast.ClassDef]]:
    """→ (Klassen, die direkt von einer Entität von Home Assistant erben; Klassen, die von solchen erben)."""
    direkt: dict[str, ast.ClassDef] = {}
    weitere: dict[str, ast.ClassDef] = {}
    for pfad in sorted(_ORDNER.glob("*.py")):
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        fremd = {a.asname or a.name for k in ast.walk(baum) if isinstance(k, ast.ImportFrom) and not k.level
                 and (k.module or "").startswith("homeassistant.") for a in k.names}
        eigen: set[str] = set()
        for k in baum.body:
            if not isinstance(k, ast.ClassDef):
                continue
            basen = [_name(b) for b in k.bases]
            if any(b in fremd and re.search(r"(Entity|RestoreSensor|RestoreNumber)\Z", b) for b in basen):
                direkt[f"{pfad.stem}.{k.name}"] = k
                eigen.add(k.name)
            elif eigen & set(basen):
                weitere[f"{pfad.stem}.{k.name}"] = k
                eigen.add(k.name)
    return direkt, weitere


class QuelltextTest(unittest.TestCase):
    def test_idmixin_ist_die_erste_basisklasse_jeder_entitaet(self):
        direkt, weitere = _entitaeten()
        self.assertLessEqual({"sensor", "button", "select", "number", "text", "kennzahlen", "uebersetzer"},
                             {k.partition(".")[0] for k in direkt}, "Klassen nicht gefunden")
        falsch = [k for k, c in direkt.items() if _name(c.bases[0]) != "IdMixin"]
        self.assertEqual(falsch, [], "IdMixin muss die erste Basisklasse sein, sonst wird die ID übersetzt")
        doppelt = [k for k, c in weitere.items() if "IdMixin" in map(_name, c.bases)]
        self.assertEqual(doppelt, [], "erbt IdMixin schon")

    def test_keine_entitaet_nennt_sich_selbst(self):
        direkt, weitere = _entitaeten()
        for name, klasse in {**direkt, **weitere}.items():
            gesetzt = {_name(z) for k in ast.walk(klasse) for z in
                       (k.targets if isinstance(k, ast.Assign) else [k.target] if isinstance(k, ast.AnnAssign) else [])}
            gesetzt |= {k.name for k in klasse.body if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef))}
            with self.subTest(name):
                self.assertEqual(gesetzt & EIGENER_NAME, set())

    def test_englische_texte_vor_den_plattformen_geladen(self):
        baum = ast.parse((_ORDNER / "__init__.py").read_text(encoding="utf-8"))
        setup = next(k for k in baum.body if isinstance(k, ast.AsyncFunctionDef) and k.name == "async_setup_entry")
        rufe = [ast.unparse(a) for a in setup.body]  # nur die oberste Ebene: Hinter einem „if“ zählte es nicht
        laden = "await async_get_translations(hass, 'en', 'entity', {DOMAIN})"
        self.assertIn(laden, rufe)
        self.assertLess(rufe.index(laden), next(i for i, a in enumerate(rufe) if "async_forward_entry_setups" in a))


class NamenTest(unittest.TestCase):
    @staticmethod
    def _slug(name: str) -> str:
        ohne = unicodedata.normalize("NFKD", name.replace("ß", "ss")).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "_", ohne).strip("_")

    def test_gleiche_entitaeten_in_beiden_sprachen(self):
        self.assertEqual(*({(dom, k) for dom, x in NAMEN[s].items() for k in x} for s in ("de", "en")))

    def test_jeder_name_ist_da_und_ohne_platzhalter(self):
        for sprache, d in NAMEN.items():
            for dom, x in d.items():
                for k, v in x.items():
                    with self.subTest(sprache=sprache, entitaet=f"{dom}.{k}"):
                        self.assertTrue(v.get("name", "").strip())
                        self.assertNotRegex(v["name"], r"[{}]")

    def test_keine_zwei_gleichen_ids(self):
        """Zwei gleiche Namen einer Art: Eine der beiden IDs endete auf „_2“, welche, hinge von der Reihenfolge ab."""
        for sprache, d in NAMEN.items():
            for dom, x in d.items():
                slugs = [self._slug(v["name"]) for v in x.values()]
                with self.subTest(sprache=sprache, art=dom):
                    self.assertEqual(sorted({s for s in slugs if slugs.count(s) > 1}), [])


if __name__ == "__main__":
    unittest.main()
