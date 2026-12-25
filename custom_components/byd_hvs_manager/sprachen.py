"""Sprachen der Texte, die der Python-Code erzeugt – ohne Home Assistant.

Quelle bleiben die deutschen und englischen Texte im Code. Die übrigen Sprachen liegen in ``uebersetzungen/<sprache>.json``
(Modul → englischer Text → Übersetzung). Fehlt etwas, gilt Englisch: ein Text, eine Datei oder die ganze Sprache.
Braucht ein Text Mehrzahlformen, steht statt der Übersetzung ``{"one": …, "few": …, "other": …}``; zählt nicht ``{n}``,
nennt „zahl“ den Platzhalter (``"zahl": "tage"``).

Von der Platte liest nur ``laden`` (im Executor rufen); alles andere darf in der Ereignisschleife laufen.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
import logging
from pathlib import Path
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)

SPRACHEN = ("de", "en", "it", "fr", "es", "pt", "cs", "pl", "sl", "hr", "sk", "nl")
IM_CODE = ("de", "en")
ES_PUNKT = "es-419"  # Spanisch in Lateinamerika: Texte aus es.json, aber Dezimalpunkt
ZEICHEN = {**dict.fromkeys(("de", "cs", "sk", "sl"), ("„", "“")), **dict.fromkeys(("pl", "hr"), ("„", "”")),
           **dict.fromkeys(("en", "nl"), ("“", "”")), **dict.fromkeys(("it", "es", "pt"), ("«", "»")),
           "fr": ("«\u202f", "\u202f»")}
ORDNER = Path(__file__).with_name("uebersetzungen")
_GELADEN: dict[str, dict[str, dict[str, Any]]] = {}
_PAKET = __name__.rpartition(".")[0]  # so heißt ``__init__.py`` zur Laufzeit; in der Sprachdatei steht „__init__“


def _klein(code: str | None) -> str:
    return str(code or "").lower().replace("_", "-")


def basis(code: str | None) -> str:
    """„pt-BR“ → „pt“, „de_AT“ → „de“; was es nicht gibt → „en“."""
    b = _klein(code).split("-", 1)[0]
    return b if b in SPRACHEN else "en"


def laden(code: str | None) -> str:
    """Die eine Sprache laden (liest eine Datei: im Executor rufen). → die Sprache, die danach gilt."""
    b = basis(code)
    if b not in IM_CODE and b not in _GELADEN:
        try:
            datei = json.loads((ORDNER / f"{b}.json").read_text(encoding="utf-8"))
            _GELADEN[b] = {m: t for m, t in datei.items() if isinstance(t, dict)}
        except FileNotFoundError:
            _LOGGER.debug("Für „%s“ gibt es keine Texte – sie kommen auf Englisch", b)
        except (OSError, ValueError, AttributeError) as err:
            _LOGGER.warning("Sprachdatei „%s“ nicht lesbar (%s) – die Texte kommen auf Englisch", b, err)
    return sprache(code)


def sprache(code: str | None) -> str:
    """Die Sprache, in der die Texte wirklich kommen: nicht geladen → „en“ (dann passen auch Zahlen und Daten dazu).
    Nur „es-419“ behält seinen Zusatz, sonst ginge der Dezimalpunkt verloren (``komma``)."""
    b = code if code in _GELADEN else basis(code)
    if b not in IM_CODE and b not in _GELADEN:
        return "en"
    return ES_PUNKT if b == "es" and _klein(code) == ES_PUNKT else b


def logsprache(code: str | None) -> str:
    """Sprache der Logbuch-Zeilen der Automatiken: Deutsch oder Englisch. Der Wochenbericht und die Karte
    „Akku-Steuerung“ erkennen Warnung, „würde“ und Eingriff an deutschen und englischen Wörtern."""
    return "de" if basis(code) == "de" else "en"


# Die Auswahl-Helfer kennen Akku-Modus und Stufe nur auf Deutsch. Auf Englisch heißen sie wie in der Karte und wie in den englischen
# Vorlagen von 1.x (B-208); die übrigen Sprachen brauchen hier nichts, ihre Logbuch-Zeilen sind englisch (``logsprache``).
_HELFER_EN = {"Automatik": "Automatic", "Laden aus Netz": "Charge from grid", "Entladen": "Discharge",
              "Aus": "Off", "Nur beobachten": "Observe", "Nur erinnern": "Remind", "Aktiv": "Active"}


def helferwert(wert: Any, code: str | None) -> Any:
    """Wert eines Auswahl-Helfers (Akku-Modus, Stufe) so, wie er im Text der Sprache steht: deutsch, sonst englisch."""
    return wert if basis(code) == "de" else _HELFER_EN.get(wert, wert)


def zitat(text: str, code: str | None) -> str:
    """``text`` in den Anführungszeichen der Sprache, in der er kommt, etwa für den Namen eines Schritts."""
    auf, zu = ZEICHEN[basis(sprache(code))]
    return f"{auf}{text}{zu}"


def komma(code: str | None) -> bool:
    """Zahlen mit Komma: alle außer Englisch und „es-419“."""
    return sprache(code) not in ("en", ES_PUNKT)


def form(sp: str, n: Any) -> str:
    """Mehrzahl nach CLDR (dieselben Namen wie ``Intl.PluralRules`` in den Karten)."""
    try:
        z = abs(float(n))
        n = int(z)
    except (TypeError, ValueError, OverflowError):
        return "other"
    if sp in ("fr", "pt"):
        return "one" if n in (0, 1) else "other"
    if z != n:  # Bruchzahl: in den Sprachen mit „few“ eine eigene Form, hier genügt die allgemeine
        return "other"
    e, h = n % 10, n % 100
    if sp in ("cs", "sk"):
        return "one" if n == 1 else "few" if 2 <= n <= 4 else "other"
    if sp == "pl":
        return "one" if n == 1 else "few" if 2 <= e <= 4 and not 12 <= h <= 14 else "many"
    if sp == "sl":
        return "one" if h == 1 else "two" if h == 2 else "few" if h in (3, 4) else "other"
    if sp == "hr":
        return "one" if e == 1 and h != 11 else "few" if 2 <= e <= 4 and not 12 <= h <= 14 else "other"
    return "one" if n == 1 else "other"


class Uebersetzung(str):
    """Übersetzter Text mit seinem englischen Original: Passt ein Platzhalter nicht, kommt der englische Satz."""

    en: str

    def __new__(cls, text: str, en: str) -> Uebersetzung:
        neu = super().__new__(cls, text)
        neu.en = en
        return neu

    def __getnewargs__(self) -> tuple[Any, ...]:  # zum Kopieren (``dataclasses.asdict``)
        return str(self), self.en

    def _wahl(self, werte: Mapping[str, Any]) -> str:
        return str(self)

    def format(self, *a: Any, **w: Any) -> str:
        try:
            return self._wahl(w).format(*a, **w)
        except (KeyError, IndexError, ValueError, AttributeError, TypeError):
            return self.en.format(*a, **w)


class Mehrzahl(Uebersetzung):
    """Übersetzung mit mehreren Formen; ``.format`` wählt sie nach dem zählenden Platzhalter („zahl“, sonst „n“)."""

    sp: str
    formen: Mapping[str, str]

    def __new__(cls, sp: str, formen: Mapping[str, str], en: str) -> Mehrzahl:
        neu = super().__new__(cls, formen.get("other") or formen.get("many") or en, en)
        neu.sp, neu.formen = sp, formen
        return neu

    def __getnewargs__(self) -> tuple[Any, ...]:
        return self.sp, self.formen, self.en

    def _wahl(self, werte: Mapping[str, Any]) -> str:
        return self.formen.get(form(self.sp, werte.get(self.formen.get("zahl", "n")))) or str(self)


def _holen(katalog: Mapping[str, Any], sp: str, en: Any) -> Any:
    if isinstance(en, Mapping):
        return {k: _holen(katalog, sp, v) for k, v in en.items()}
    if isinstance(en, (tuple, list)):
        return type(en)(_holen(katalog, sp, v) for v in en)
    v = katalog.get(en) if isinstance(en, str) else None
    if isinstance(v, Mapping) and all(isinstance(x, str) for x in v.values()):
        return Mehrzahl(sp, v, en)
    return Uebersetzung(v, en) if v and isinstance(v, str) else en


def _uebersetzt(en: Any, modul: str, sp: str) -> Any:
    b = sp if sp in _GELADEN else basis(sp)
    name = "__init__" if modul == _PAKET else modul.rpartition(".")[2]
    return _holen(_GELADEN[b].get(name, {}), b, en)


def texte(tabelle: Mapping[str, Any], modul: str, code: str | None) -> Any:
    """Tabelle ``{"de": …, "en": …}`` in der Sprache, auch verschachtelt. Deutsch und Englisch: genau das Objekt aus
    dem Code. ``modul`` ist ``__name__``."""
    sp = sprache(code)
    return tabelle[sp] if sp in IM_CODE else _uebersetzt(tabelle["en"], modul, sp)


def satz(paar: tuple[Any, Any], modul: str, code: str | bool | None) -> Any:
    """Paar ``(deutsch, englisch)`` in der Sprache; True/False = Deutsch/Englisch."""
    sp = ("de" if code else "en") if isinstance(code, bool) else sprache(code)
    return paar[IM_CODE.index(sp)] if sp in IM_CODE else _uebersetzt(paar[1], modul, sp)
