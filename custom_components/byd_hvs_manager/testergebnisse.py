"""Ergebnisse der Gerätetests (Kostal, SMA): was am Gerät belegt ist – reine Funktionen, ohne Home Assistant (die Unit-Tests
prüfen es ohne HA). Laden, speichern und löschen macht ``testspeicher.py``.

``daten`` ist ein JSON-taugliches dict, je Hersteller::

    {"kostal": {"rahmen": {"modell": …, "firmware": …, "ui": …, "anlage": …},
                "befehle": {"netzladen": {"500": {"datum": …, "urteil": "folgt", "grund": None, "gemessen_w": -498.0,
                                                  "teil": 1, "fassung": 1}, "1500": {…}},
                            "laden_sperren": {"0": {…}}},
                "rueckfall": {"entladen": {"datum": …, "urteil": "faellt_zurueck", "zeit_s": 185, "zeit_max_s": 187,
                                           "teil": 2, "fassung": 1}},
                "befunde": {"A1": {"datum": …, "code": …, "zeit_s": None, "zeit_max_s": None, "teil": 2, "fassung": 1}},
                "offen": {"laden_w": 6900.0, "entladen_w": 6900.0, "datum": …},
                "voll": {"datum": …, "soc": 100.0, "zelle_v": 3.48, "dauer_s": 21600}}}

- **Rahmen:** Modell, Firmware, UI-Version (nur Kostal) und ``anlage`` (Zufallszahl aus den Optionen, neu bei anderer
  Adresse). Ändert sich etwas davon, gilt nichts mehr. Ist etwas gerade nicht lesbar, wird nichts gelöscht, aber auch
  nichts als belegt angesehen und nichts gespeichert. Adresse und Seriennummer stehen hier nie.
- **Befehle:** ein Eintrag je Befehl, bei Netzladen und Entladen je befohlener Leistung („folgt bei 500 W“ und „folgt bei
  3000 W nicht“ gelten beide). Der Schlüssel ist die Leistung in W, bei allen anderen Befehlen "0".
- **Rückfall** (fällt der Wechselrichter ohne neues Schreiben zurück?) je Befehl, unabhängig von dessen Eintrag.
- **Befunde:** was kein Befehl ist (Name → Code). Sie ändern kein Urteil eines Befehls.
- **Zeiten:** ``zeit_s`` gehört wie das Datum zum letzten Lauf. ``zeit_max_s`` ist die größte, die an diesem Gerät mit dieser
  Fassung je gemessen wurde, egal wie das letzte Urteil lautet (``laengste_zeit``): So lange könnte ein alter Befehl noch
  gelten. Belegt wird damit nie etwas.
- **Voll:** das letzte Vollladen, das 2.0 an diesem Gerät bis zum Ende gebracht hat (Z-218). Kein Gerätetest, aber genauso an
  Modell und Firmware gebunden.
- **Fassung:** Zahl im Code je Hersteller und Befehl bzw. Befund. Ein Eintrag mit anderer Fassung bleibt sichtbar
  (``uebersicht``), belegt aber nichts mehr.

Grundsatz: Ein „nicht prüfbar“ nimmt nie ein „folgt“ oder „folgt nicht“ weg, ein „folgt nicht“ immer ein „folgt“, auch das
bei höheren Leistungen. Teil 1 nimmt kein „folgt nicht“ und kein „fällt nicht zurück“ aus Teil 2 weg; seine Rückfallzeit
zählt trotzdem für ``zeit_max_s``. Bestätigt Teil 1 so ein Nein, bekommt es das neue Datum, bleibt aber eines aus Teil 2.
Nur beim „Entladen“ des SMA zählt ein neueres „folgt“ aus Teil 1 trotzdem (``NUR_TEIL_1``). Fällt ein SMA aus dem Laden
zurück und aus dem Entladen nicht (oder umgekehrt), gilt nur „fällt nicht zurück“. Der Speicher schaltet nie etwas frei.
Keine Funktion ändert ``daten`` an Ort und Stelle, keine wirft bei kaputten Daten.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re
from typing import Any

VERSION = 1  # Hauptfassung der Datei (Store). Eine höhere braucht eine Umwandlung alter Dateien, sonst gelten sie nicht mehr
KOSTAL, SMA = "kostal", "sma"
HERSTELLER = (KOSTAL, SMA)
NETZLADEN, ENTLADEN, LADEN_SPERREN, ENTLADEN_SPERREN = "netzladen", "entladen", "laden_sperren", "entladen_sperren"
LADEGRENZE, ENTLADEGRENZE, FREI_LADEN, FREI_ENTLADEN = "ladegrenze", "entladegrenze", "frei_laden", "frei_entladen"
BEFEHLE = (NETZLADEN, ENTLADEN, LADEN_SPERREN, ENTLADEN_SPERREN, LADEGRENZE, ENTLADEGRENZE, FREI_LADEN, FREI_ENTLADEN)
MIT_LEISTUNG = (NETZLADEN, ENTLADEN)  # je befohlener Leistung ein Eintrag
# Was Teil 2 nie mit „folgt“ bestätigt (``sma_teil2``: „Entladen“ dort immer ``wie_grenze``). Den Rückfall daraus schon
NUR_TEIL_1 = ((SMA, ENTLADEN),)

# Urteile je Befehl – dieselben Wörter wie in kostal_geraetetest (nicht von dort: das Modul hängt an Kostal)
FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, UEBERSPRUNGEN = "folgt", "folgt_nicht", "nicht_pruefbar", "uebersprungen"
URTEILE = (FOLGT, FOLGT_NICHT, NICHT_PRUEFBAR, UEBERSPRUNGEN)
OHNE_AUSSAGE = (NICHT_PRUEFBAR, UEBERSPRUNGEN)  # ersetzen nie ein gültiges „folgt“ oder „folgt nicht“
FAELLT_ZURUECK, FAELLT_NICHT_ZURUECK, NICHT_GEMESSEN = "faellt_zurueck", "faellt_nicht_zurueck", "nicht_gemessen"
RUECKFALL_URTEILE = (FAELLT_ZURUECK, FAELLT_NICHT_ZURUECK, NICHT_GEMESSEN)
BEFUNDE: dict[str, tuple[str, ...]] = {KOSTAL: ("A1", "A2", "A3", "A4"), SMA: ("T1",)}

# Steigt nur, wenn der Schritt anders schreibt oder urteilt: dann hier die eine Zahl erhöhen, etwa
# ``FASSUNG[KOSTAL][LADEGRENZE] = 2``. Eintrag und Rückfall dieses Befehls belegen dann nichts mehr.
FASSUNG: dict[str, dict[str, int]] = {h: {name: 1 for name in (*BEFEHLE, *BEFUNDE[h])} for h in HERSTELLER}

RICHTUNG_W = 100.0  # ab hier lädt bzw. entlädt der Akku erkennbar
BESTANDEN = "bestanden"  # Zustand der Lese-Probe (wie sma_lesen)
_MODBUS_BESCHAEFTIGT = (5, 6)  # Modbus-Ausnahmen „noch nicht fertig“, „beschäftigt“: sagen nichts über den Befehl
_GILT_FUER_BEIDE = ("schreiben_abgelehnt", "zurueckgelesen")  # Abbruchgründe ohne Richtung
_OHNE_LEISTUNG = "0"  # Schlüssel der Befehle, die nicht in MIT_LEISTUNG stehen
_LEISTUNG = re.compile(r"[1-9][0-9]{0,8}")  # Schlüssel in W, ohne führende Null
_GROESSTE_ZAHL = 2**63 - 1  # mehr kann Home Assistant nicht in die Datei schreiben, und dann scheitert die ganze Datei


# ---- Prüfen einzelner Werte ------------------------------------------------------------------------------------------


def _ganz(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and abs(x) <= _GROESSTE_ZAHL


def _zahl(x: Any) -> bool:
    """Eine endliche Zahl (bool zählt nicht)."""
    return math.isfinite(x) if isinstance(x, float) else _ganz(x)


def _text(x: Any) -> str | None:
    """Getrimmter Text; leer oder kein Text → None."""
    return (x.strip() or None) if isinstance(x, str) else None


def _ui(x: Any) -> str | None:
    """UI-Version, wie sie jemand eintippt → einheitlich („V01.30.00“ und „1.30“ sind dieselbe); ohne Ziffern → None."""
    teile = [int(z) for z in re.findall(r"[0-9]{1,9}", x)] if isinstance(x, str) else []
    while len(teile) > 1 and not teile[-1]:
        teile.pop()
    return ".".join(map(str, teile)) or None


def _watt(x: Any) -> str | None:
    """Befohlene Leistung → Schlüssel (Betrag in ganzen W); keine Leistung > 0 → None."""
    schluessel = str(int(round(abs(x)))) if _zahl(x) else ""
    return schluessel if _LEISTUNG.fullmatch(schluessel) else None


def _sekunden(x: Any) -> int | None:
    return int(round(x)) if _zahl(x) and 0 <= x <= _GROESSTE_ZAHL // 2 else None  # „// 2“: float rundet nach oben


# ---- Eingaben --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rahmen:
    """An welchem Gerät gemessen wurde. ``ui`` (vom Besitzer eingetragene UI-Version) zählt nur bei Kostal."""

    hersteller: str
    modell: str | None
    firmware: str | None
    anlage: int | None
    ui: str | None = None

    def fehlt(self) -> tuple[str, ...]:
        """Namen der fehlenden Teile, in fester Reihenfolge."""
        d = self.als_dict()
        return tuple(k for k in ("modell", "firmware", "ui", "anlage")
                     if d[k] is None and (k != "ui" or self.hersteller == KOSTAL))

    @property
    def vollstaendig(self) -> bool:
        return not self.fehlt()

    def als_dict(self) -> dict[str, Any]:
        """So steht er im Speicher (ohne Hersteller); was keinen brauchbaren Wert hat, ist None."""
        return {"modell": _text(self.modell), "firmware": _text(self.firmware),
                "ui": _text(self.ui) if self.hersteller == KOSTAL else None,
                "anlage": self.anlage if _ganz(self.anlage) else None}


@dataclass(frozen=True)
class Ergebnis:
    """Urteil über einen Befehl. ``befohlen_w`` zählt nur bei ``MIT_LEISTUNG`` (Betrag)."""

    befehl: str
    urteil: str
    grund: str | None = None
    befohlen_w: int = 0
    gemessen_w: float | None = None


@dataclass(frozen=True)
class Rueckfall:
    """Fiel der Wechselrichter aus diesem Befehl heraus zurück, als 2.0 nichts mehr schrieb?"""

    befehl: str
    urteil: str
    zeit_s: int | None = None


@dataclass(frozen=True)
class Befund:
    """Was kein Befehl ist. ``code`` ist frei; „nicht_pruefbar“ ist der eine, der nie etwas ersetzt."""

    name: str
    code: str
    zeit_s: int | None = None


@dataclass(frozen=True)
class Lauf:
    """Ein Lauf des Gerätetests, fertig beurteilt. ``offen``: Grenzen des Geräts ohne Befehl (laden_w, entladen_w), nur
    Kostal."""

    teil: int
    ergebnisse: tuple[Ergebnis, ...] = ()
    rueckfaelle: tuple[Rueckfall, ...] = ()
    befunde: tuple[Befund, ...] = ()
    offen: tuple[float, float] | None = None


# ---- Was aus der Datei kommt -----------------------------------------------------------------------------------------


def _eintrag(roh: Any, felder: dict[str, Callable[[Any], bool]]) -> dict[str, Any] | None:
    """Ein Eintrag mit genau den bekannten Schlüsseln; passt ein Wert nicht, fällt der ganze Eintrag weg."""
    felder = {"datum": lambda x: isinstance(x, str), "teil": _ganz, "fassung": _ganz, **felder}
    if not isinstance(roh, dict) or not all(ok(roh.get(k)) for k, ok in felder.items()):
        return None
    return {k: roh[k] for k in roh if k in felder}


def _zeit_ok(x: Any) -> bool:
    return x is None or (_ganz(x) and x >= 0)


_FELDER_BEFEHL: dict[str, Callable[[Any], bool]] = {
    "urteil": lambda x: x in URTEILE, "grund": lambda x: x is None or isinstance(x, str),
    "gemessen_w": lambda x: x is None or _zahl(x)}
_ZEITEN = {"zeit_s": _zeit_ok, "zeit_max_s": _zeit_ok}  # die zweite fehlt in Dateien von früher: Das ist erlaubt
_FELDER_RUECKFALL: dict[str, Callable[[Any], bool]] = {"urteil": lambda x: x in RUECKFALL_URTEILE, **_ZEITEN}
_FELDER_BEFUND: dict[str, Callable[[Any], bool]] = {"code": lambda x: isinstance(x, str), **_ZEITEN}


def _schluessel_ok(befehl: str, schluessel: Any) -> bool:
    if befehl not in MIT_LEISTUNG:
        return schluessel == _OHNE_LEISTUNG
    return isinstance(schluessel, str) and _LEISTUNG.fullmatch(schluessel) is not None


def _bekannte(roh: dict[str, Any], namen: tuple[str, ...], felder: dict[str, Callable[[Any], bool]]) -> dict[str, Any]:
    """Rückfälle bzw. Befunde: nur bekannte Namen, nur brauchbare Einträge."""
    aus = {}
    for name in roh:
        if name in namen and (e := _eintrag(roh[name], felder)) is not None:
            aus[name] = e
    return aus


def _offen_ok(roh: Any) -> bool:
    return (isinstance(roh, dict) and isinstance(roh.get("datum"), str)
            and all(_zahl(roh.get(k)) and roh[k] > 0 for k in ("laden_w", "entladen_w")))


def _voll_ok(roh: Any) -> bool:
    return (isinstance(roh, dict) and isinstance(roh.get("datum"), str) and _zahl(roh.get("soc")) and 0 <= roh["soc"] <= 100
            and _zeit_ok(roh.get("dauer_s")) and (roh.get("zelle_v") is None or _zahl(roh["zelle_v"])))


def _block(daten: Any, hersteller: Any) -> dict[str, Any] | None:
    """Alles Brauchbare eines Herstellers (neue dicts). Ohne vollständigen Rahmen None: dann gilt nichts davon."""
    if hersteller not in HERSTELLER or not isinstance(daten, dict) or not isinstance(roh := daten.get(hersteller), dict):
        return None
    r = roh.get("rahmen")
    if not isinstance(r, dict):
        return None
    rahmen = Rahmen(hersteller, r.get("modell"), r.get("firmware"), r.get("anlage"), r.get("ui"))
    if not rahmen.vollstaendig:
        return None
    aus: dict[str, Any] = {"rahmen": rahmen.als_dict()}
    if isinstance(befehle := roh.get("befehle"), dict):
        aus["befehle"] = {}
        for befehl, eintraege in befehle.items():
            if befehl not in BEFEHLE or not isinstance(eintraege, dict):
                continue
            gut = {s: e for s, x in eintraege.items()
                   if _schluessel_ok(befehl, s) and (e := _eintrag(x, _FELDER_BEFEHL)) is not None}
            if gut:
                aus["befehle"][befehl] = gut
    if isinstance(rueckfaelle := roh.get("rueckfall"), dict):
        aus["rueckfall"] = _bekannte(rueckfaelle, BEFEHLE, _FELDER_RUECKFALL)
    if isinstance(befunde := roh.get("befunde"), dict):
        aus["befunde"] = _bekannte(befunde, BEFUNDE[hersteller], _FELDER_BEFUND)
    if hersteller == KOSTAL and _offen_ok(o := roh.get("offen")):
        aus["offen"] = {k: o[k] for k in ("laden_w", "entladen_w", "datum")}
    if _voll_ok(v := roh.get("voll")):
        aus["voll"] = {k: v.get(k) for k in ("datum", "soc", "zelle_v", "dauer_s")}
    return aus


def sauber(roh: Any) -> dict[str, Any]:
    """Prüft, was aus der Datei kommt: Unbekanntes und Einträge mit falschem Typ fallen einzeln weg, der Rest bleibt."""
    if not isinstance(roh, dict):
        return {}
    return {h: b for h in roh if (b := _block(roh, h)) is not None}


# ---- Ändern ----------------------------------------------------------------------------------------------------------


def _kopie(daten: Any) -> dict[str, Any]:
    return copy.deepcopy(daten) if isinstance(daten, dict) else {}


def _gilt(eintrag: dict[str, Any], hersteller: str, name: str) -> bool:
    """Fassung des Eintrags = Fassung im Code (Name: Befehl oder Befund)."""
    return eintrag["fassung"] == FASSUNG[hersteller][name]


def _bleibt(eintrag: dict[str, Any] | None, hersteller: str, name: str, feld: str, ohne_aussage: tuple[str, ...]) -> bool:
    """Bleibt der Eintrag stehen, wenn das Neue nichts aussagt? Nur, wenn er gilt und selbst etwas aussagt."""
    return eintrag is not None and _gilt(eintrag, hersteller, name) and eintrag[feld] not in ohne_aussage


def _genauer_verneint(eintrag: dict[str, Any] | None, hersteller: str, befehl: str, nein: str) -> bool:
    """Steht hier ein gültiges Nein aus Teil 2 („folgt nicht“ oder „fällt nicht zurück“)? Teil 1 misst kürzer und ohne
    Gegenprobe."""
    return (eintrag is not None and _gilt(eintrag, hersteller, befehl) and eintrag["urteil"] == nein
            and eintrag["teil"] == 2)


def _groesste_zeit(eintraege: list[dict[str, Any]]) -> int | None:
    """Die größte je gemessene Zeit aus diesen Rückfällen und Befunden. Wer nichts aussagt, hat auch nichts gemessen."""
    zeiten = [e.get("zeit_max_s") for e in eintraege]
    zeiten += [e.get("zeit_s") for e in eintraege if e.get("urteil", e.get("code")) not in (NICHT_GEMESSEN, NICHT_PRUEFBAR)]
    return max((s for s in zeiten if s is not None), default=None)


def _mit_groesster_zeit(neu: dict[str, Any], da: dict[str, Any] | None, hersteller: str, name: str) -> dict[str, Any]:
    """``neu`` ersetzt ``da``; die größte Zeit bleibt, wenn sie mit derselben Fassung gemessen ist."""
    return {**neu, "zeit_max_s": _groesste_zeit([neu] if da is None or not _gilt(da, hersteller, name) else [neu, da])}


def _ergebnisse(block: dict[str, Any], hersteller: str, lauf: Lauf, datum: str) -> bool:
    neu = False
    for x in lauf.ergebnisse:
        if x.befehl not in BEFEHLE or x.urteil not in URTEILE:
            continue
        schluessel = _watt(x.befohlen_w) if x.befehl in MIT_LEISTUNG else _OHNE_LEISTUNG
        if schluessel is None:
            continue
        da = block["befehle"].get(x.befehl, {})
        if x.urteil in OHNE_AUSSAGE and _bleibt(da.get(schluessel), hersteller, x.befehl, "urteil", OHNE_AUSSAGE):
            continue
        genauer = lauf.teil == 1 and _genauer_verneint(da.get(schluessel), hersteller, x.befehl, FOLGT_NICHT)
        if x.urteil == FOLGT and genauer and (hersteller, x.befehl) not in NUR_TEIL_1:
            continue
        if x.urteil == FOLGT_NICHT and x.befehl in MIT_LEISTUNG:
            # Höheren Leistungen folgt er damit auch nicht. Ein „folgt nicht“ dort bleibt: Es gilt, bis es jemand widerlegt
            da = {s: e for s, e in da.items() if int(s) <= int(schluessel) or e["urteil"] != FOLGT}
        da[schluessel] = {"datum": datum, "urteil": x.urteil, "grund": x.grund if isinstance(x.grund, str) else None,
                          "gemessen_w": x.gemessen_w if _zahl(x.gemessen_w) else None,
                          "teil": 2 if genauer and x.urteil == FOLGT_NICHT else lauf.teil,
                          "fassung": FASSUNG[hersteller][x.befehl]}
        block["befehle"][x.befehl] = da
        neu = True
    return neu


def _rueckfaelle(block: dict[str, Any], hersteller: str, lauf: Lauf, datum: str) -> bool:
    neu = False
    for x in lauf.rueckfaelle:
        if x.befehl not in BEFEHLE or x.urteil not in RUECKFALL_URTEILE:
            continue
        da = block["rueckfall"].get(x.befehl)
        if x.urteil == NICHT_GEMESSEN and _bleibt(da, hersteller, x.befehl, "urteil", (NICHT_GEMESSEN,)):
            continue
        genauer = lauf.teil == 1 and _genauer_verneint(da, hersteller, x.befehl, FAELLT_NICHT_ZURUECK)
        eintrag = {"datum": datum, "urteil": x.urteil, "zeit_s": _sekunden(x.zeit_s),
                   "teil": 2 if genauer and x.urteil == FAELLT_NICHT_ZURUECK else lauf.teil,
                   "fassung": FASSUNG[hersteller][x.befehl]}
        eintrag = _mit_groesster_zeit(eintrag, da, hersteller, x.befehl)
        if x.urteil == FAELLT_ZURUECK and genauer:
            if eintrag["zeit_max_s"] == da.get("zeit_max_s"):
                continue
            eintrag = {**da, "zeit_max_s": eintrag["zeit_max_s"]}  # das Nein bleibt, gewartet wird trotzdem so lange
        block["rueckfall"][x.befehl] = eintrag
        neu = True
    if hersteller == SMA:
        for befehl, anderer in ((NETZLADEN, ENTLADEN), (ENTLADEN, NETZLADEN)):
            if all((e := block["rueckfall"].get(b)) is not None and _gilt(e, hersteller, b) and e["urteil"] == u
                   for b, u in ((befehl, FAELLT_ZURUECK), (anderer, FAELLT_NICHT_ZURUECK))):
                block["rueckfall"][befehl].update(datum=datum, urteil=NICHT_GEMESSEN, zeit_s=None)
                neu = True
    return neu


def _befunde(block: dict[str, Any], hersteller: str, lauf: Lauf, datum: str) -> bool:
    neu = False
    for x in lauf.befunde:
        if x.name not in BEFUNDE[hersteller] or not isinstance(x.code, str):
            continue
        da = block["befunde"].get(x.name)
        if x.code == NICHT_PRUEFBAR and _bleibt(da, hersteller, x.name, "code", (NICHT_PRUEFBAR,)):
            continue
        eintrag = {"datum": datum, "code": x.code, "zeit_s": _sekunden(x.zeit_s), "teil": lauf.teil,
                   "fassung": FASSUNG[hersteller][x.name]}
        block["befunde"][x.name] = _mit_groesster_zeit(eintrag, da, hersteller, x.name)
        neu = True
    return neu


def _offen(block: dict[str, Any], hersteller: str, lauf: Lauf, datum: str) -> bool:
    if hersteller != KOSTAL or not isinstance(lauf.offen, (tuple, list)) or len(lauf.offen) != 2:
        return False
    laden_w, entladen_w = lauf.offen
    neu = {"laden_w": laden_w, "entladen_w": entladen_w, "datum": datum}
    if not _offen_ok(neu):
        return False
    block["offen"] = {**neu, "laden_w": float(laden_w), "entladen_w": float(entladen_w)}
    return True


def uebernehmen(alt: dict[str, Any], rahmen: Rahmen, lauf: Lauf, jetzt: datetime) -> dict[str, Any]:
    """Einen fertigen Lauf eintragen → neue Daten. Trägt er nichts bei, bleibt ``alt``; nur ein anderer Rahmen löscht auch
    dann, was vom bisherigen Gerät da ist."""
    if rahmen.hersteller not in HERSTELLER or not rahmen.vollstaendig or not _ganz(lauf.teil):
        return _kopie(alt)
    h = rahmen.hersteller
    neu, _geloescht = ausmustern(alt, rahmen)
    block = _block(neu, h) or {"rahmen": rahmen.als_dict()}
    for k in ("befehle", "rueckfall", "befunde"):
        block.setdefault(k, {})
    datum = jetzt.astimezone(timezone.utc).isoformat(timespec="seconds")
    beitraege = [f(block, h, lauf, datum) for f in (_ergebnisse, _rueckfaelle, _befunde, _offen)]
    if any(beitraege):
        neu[h] = block
    return neu


def voll_eintragen(alt: dict[str, Any], rahmen: Rahmen, soc: float, zelle_v: float | None, dauer_s: float,
                   jetzt: datetime) -> dict[str, Any]:
    """Ein Vollladen ging an diesem Gerät bis zum Ende (Z-218) → neue Daten. Ohne bestandenen Gerätetest gibt es dafür
    keinen Platz: Dann bleibt ``alt``."""
    neu = _kopie(alt)
    block = _passend(alt, rahmen)
    eintrag = {"datum": jetzt.astimezone(timezone.utc).isoformat(timespec="seconds"), "soc": soc, "zelle_v": zelle_v,
               "dauer_s": _sekunden(dauer_s)}
    if block is not None and _voll_ok(eintrag):
        neu[rahmen.hersteller] = {**block, "voll": eintrag}
    return neu


def ausmustern(daten: dict[str, Any], rahmen: Rahmen) -> tuple[dict[str, Any], bool]:
    """Anderes Modell, andere Firmware, andere Anlage → (Daten ohne diesen Hersteller, True), sonst (Kopie, False).
    Ist etwas vom Rahmen gerade nicht lesbar, wird nie gelöscht."""
    neu = _kopie(daten)
    block = _block(daten, rahmen.hersteller)
    if block is None or not rahmen.vollstaendig or block["rahmen"] == rahmen.als_dict():
        return neu, False
    del neu[rahmen.hersteller]
    return neu, True


# ---- Lesen -----------------------------------------------------------------------------------------------------------


def _passend(daten: Any, rahmen: Rahmen) -> dict[str, Any] | None:
    """Der Block des Herstellers, wenn der Rahmen vollständig ist und passt; sonst None (nichts ist belegt)."""
    if not rahmen.vollstaendig or (block := _block(daten, rahmen.hersteller)) is None:
        return None
    return block if block["rahmen"] == rahmen.als_dict() else None


def _gueltiger(daten: Any, rahmen: Rahmen, art: str, name: str) -> dict[str, Any] | None:
    """Rückfall bzw. Befund ``name``, wenn der Rahmen passt und die Fassung gilt."""
    e = ((_passend(daten, rahmen) or {}).get(art) or {}).get(name)
    return e if e is not None and _gilt(e, rahmen.hersteller, name) else None


def passt(daten: dict[str, Any], rahmen: Rahmen) -> bool:
    return _passend(daten, rahmen) is not None


def _urteile(daten: Any, rahmen: Rahmen, befehl: str) -> dict[int, str]:
    """Gültige Urteile eines Befehls: Leistung (W, sonst 0) → Urteil, steigend."""
    eintraege = ((_passend(daten, rahmen) or {}).get("befehle") or {}).get(befehl) or {}
    return {int(s): eintraege[s]["urteil"] for s in sorted(eintraege, key=int)
            if _gilt(eintraege[s], rahmen.hersteller, befehl)}


def belegt(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> bool:
    """Folgt dieses Gerät dem Befehl? Bei Netzladen und Entladen: bei irgendeiner Leistung (``hoechste_leistung``)."""
    if befehl in MIT_LEISTUNG:
        return hoechste_leistung(daten, rahmen, befehl) is not None
    return _urteile(daten, rahmen, befehl).get(0) == FOLGT


def widerlegt(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> bool:
    """Tat dieses Gerät im Gerätetest etwas anderes als befohlen (bei irgendeiner Leistung)? „Nicht belegt“ heißt auch, dass
    es nie jemand gemessen hat."""
    return FOLGT_NICHT in _urteile(daten, rahmen, befehl).values()


def unklar(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> bool:
    """Lief der Schritt zu diesem Befehl, ohne etwas zu zeigen (bei irgendeiner Leistung)? Ohne Häkchen ist er übersprungen."""
    return NICHT_PRUEFBAR in _urteile(daten, rahmen, befehl).values()


def hoechste_leistung(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> int | None:
    """Höchste befohlene Leistung (W), der das Gerät folgte – nur unterhalb der kleinsten, der es nicht folgte.
    Nur Netzladen und Entladen: Eine belegte Grenze von 500 W ist keine Höchstleistung."""
    if befehl not in MIT_LEISTUNG:
        return None
    hoechste = None
    for watt, urteil in _urteile(daten, rahmen, befehl).items():
        if urteil == FOLGT_NICHT:
            break
        if urteil == FOLGT:
            hoechste = watt
    return hoechste


def rueckfall(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> int | None:
    """Nach so vielen Sekunden ohne Schreiben regelt das Gerät wieder selbst (nur, wenn es das tat)."""
    e = _gueltiger(daten, rahmen, "rueckfall", befehl)
    return e.get("zeit_s") if e is not None and e["urteil"] == FAELLT_ZURUECK else None


def rueckfall_urteil(daten: dict[str, Any], rahmen: Rahmen, befehl: str) -> str | None:
    """„fällt nicht zurück“ ist etwas anderes als „nicht gemessen“."""
    e = _gueltiger(daten, rahmen, "rueckfall", befehl)
    return e["urteil"] if e is not None else None


def befund(daten: dict[str, Any], rahmen: Rahmen, name: str) -> str | None:
    e = _gueltiger(daten, rahmen, "befunde", name)
    return e["code"] if e is not None and e["code"] != NICHT_PRUEFBAR else None


def befund_zeit(daten: dict[str, Any], rahmen: Rahmen, name: str) -> int | None:
    """Die Sekunden zu ``befund`` (nur, wenn der Befund gilt und eine Zeit hat)."""
    e = _gueltiger(daten, rahmen, "befunde", name)
    return e.get("zeit_s") if e is not None and e["code"] != NICHT_PRUEFBAR else None


def datum(daten: dict[str, Any], rahmen: Rahmen, name: str) -> str | None:
    """Wann der Rückfall aus einem Befehl (``name``: der Befehl) oder ein Befund zuletzt geurteilt hat (ISO, UTC)."""
    e = _gueltiger(daten, rahmen, "rueckfall" if name in BEFEHLE else "befunde", name)
    return e["datum"] if e is not None else None


def laengste_zeit(daten: dict[str, Any], hersteller: str, namen: Collection[str]) -> int | None:
    """Größte je gemessene Zeit (s), nach der das Gerät ohne neues Schreiben wieder selbst regelte, aus den Rückfällen
    (Befehl) und Befunden ``namen``. Zum Warten, nie als Beleg.

    Fragt nicht nach dem Rahmen: Beim Start ist das Gerät noch nicht gelesen, und gerade da kann ein alter Befehl gelten.
    Ergebnisse eines anderen Geräts löscht die erste bestandene Lese-Probe, bis dahin wartet 2.0 höchstens länger."""
    block = _block(daten, hersteller) or {}
    alle = [(name, e) for bereich in ("rueckfall", "befunde") for name, e in block.get(bereich, {}).items()]
    return _groesste_zeit([e for name, e in alle if name in namen and _gilt(e, hersteller, name)])


def kuerzeste_zeit(daten: dict[str, Any], hersteller: str, namen: Collection[str]) -> int | None:
    """Kleinste zuletzt gemessene Zeit (s) aus den Rückfällen ``namen``: Ab da regelt das Gerät vielleicht schon selbst.
    Fragt wie ``laengste_zeit`` nicht nach dem Rahmen und ist nie ein Beleg."""
    alle = ((_block(daten, hersteller) or {}).get("rueckfall") or {}).items()
    return min((e["zeit_s"] for name, e in alle if name in namen and _gilt(e, hersteller, name)
                and e.get("urteil") == FAELLT_ZURUECK and e.get("zeit_s") is not None), default=None)


def offen(daten: dict[str, Any], rahmen: Rahmen) -> tuple[float, float] | None:
    """(laden_w, entladen_w): Grenzen des Geräts ohne Befehl, nur Kostal."""
    o = (_passend(daten, rahmen) or {}).get("offen")
    return (o["laden_w"], o["entladen_w"]) if o is not None else None


def voll(daten: dict[str, Any], rahmen: Rahmen) -> dict[str, Any] | None:
    """Das letzte Vollladen, das an diesem Gerät mit dieser Firmware bis zum Ende ging: datum, soc, zelle_v, dauer_s."""
    return (_passend(daten, rahmen) or {}).get("voll")


def uebersicht(daten: dict[str, Any], hersteller: str) -> list[dict[str, Any]]:
    """Alles Gespeicherte flach, in fester Reihenfolge, für Sensor und Diagnose. ``gilt``: Fassung ist die von heute;
    der Rückfall steht beim ersten Eintrag seines Befehls und hat eine eigene (``rueckfall_gilt``)."""
    block = _block(daten, hersteller)
    if block is None:
        return []
    zeilen: list[dict[str, Any]] = []
    for befehl in BEFEHLE:
        eintraege = block.get("befehle", {}).get(befehl, {})
        rf = block.get("rueckfall", {}).get(befehl)
        zeilen_befehl = [{"befehl": befehl, "befohlen_w": int(s), "urteil": e["urteil"], "grund": e.get("grund"),
                          "gemessen_w": e.get("gemessen_w"), "datum": e["datum"], "teil": e["teil"],
                          "gilt": _gilt(e, hersteller, befehl), "rueckfall": None, "rueckfall_s": None,
                          "rueckfall_gilt": None}
                         for s, e in ((s, eintraege[s]) for s in sorted(eintraege, key=int))]
        if rf is not None:
            rf_gilt = _gilt(rf, hersteller, befehl)
            if not zeilen_befehl:  # nur der Rückfall ist da: Datum, Teil und Fassung sind seine
                zeilen_befehl = [{"befehl": befehl, "befohlen_w": 0, "urteil": None, "grund": None, "gemessen_w": None,
                                  "datum": rf["datum"], "teil": rf["teil"], "gilt": rf_gilt}]
            zeilen_befehl[0].update(rueckfall=rf["urteil"], rueckfall_s=rf.get("zeit_s"), rueckfall_gilt=rf_gilt)
        zeilen += zeilen_befehl
    for name in BEFUNDE[hersteller]:
        if (b := block.get("befunde", {}).get(name)) is not None:
            zeilen.append({"befund": name, "code": b["code"], "zeit_s": b.get("zeit_s"), "datum": b["datum"],
                           "teil": b["teil"], "gilt": _gilt(b, hersteller, name)})
    return zeilen


# ---- Vom Gerätetest zum Speicher -------------------------------------------------------------------------------------


def abbruch_urteil(grund: str, ausnahme: int | None) -> str:
    """Urteil des laufenden Schritts bei einem Abbruch. „folgt nicht“ nur, wenn das Gerät selbst den Grund lieferte."""
    if grund in ("leistung_zu_hoch", "zurueckgelesen"):
        return FOLGT_NICHT
    if grund == "schreiben_abgelehnt" and ausnahme not in _MODBUS_BESCHAEFTIGT:
        return FOLGT_NICHT
    return NICHT_PRUEFBAR


def richtung(laden: str, entladen: str, urteil: str, grund: str | None, gemessen_w: float | None,
             davor_w: float | None) -> list[Ergebnis]:
    """Ein Schritt, der beide Richtungen setzt (Grenzen, Automatik offen), zählt nur für die, in die der Akku davor lief
    (minus = laden → Befehl ``laden``, plus → ``entladen``). Lief er davor nicht erkennbar, zählt er gar nicht.

    „Folgt nicht“ geht dabei nie verloren: Lehnt das Gerät das Schreiben ab, gilt es für beide Richtungen, und wer eine
    Grenze überfährt, widerlegt sie – egal, wohin der Akku davor lief."""
    def befehl(w: float | None) -> str | None:
        if not _zahl(w) or abs(w) < RICHTUNG_W:
            return None
        return laden if w < 0 else entladen

    if urteil == FOLGT_NICHT and grund in _GILT_FUER_BEIDE:
        return [Ergebnis(b, urteil, grund, gemessen_w=gemessen_w) for b in (laden, entladen)]
    davor, danach = befehl(davor_w), befehl(gemessen_w)
    if urteil == FOLGT_NICHT and laden == LADEGRENZE and danach not in (None, davor):
        return [Ergebnis(danach, urteil, grund, gemessen_w=gemessen_w)] + (
            [Ergebnis(davor, NICHT_PRUEFBAR, "andere_richtung", gemessen_w=gemessen_w)] if davor is not None else [])
    if urteil not in (FOLGT, FOLGT_NICHT):
        return [Ergebnis(davor, urteil, grund, gemessen_w=gemessen_w)] if davor is not None else []
    if davor is None:  # ohne Messung davor bleibt nur, wohin er danach lief; stand er davor, ist nichts belegt
        return [Ergebnis(danach, urteil, grund, gemessen_w=gemessen_w)] if davor_w is None and danach is not None else []
    if danach is not None and danach != davor:
        return [Ergebnis(davor, NICHT_PRUEFBAR, "andere_richtung", gemessen_w=gemessen_w)]
    return [Ergebnis(davor, urteil, grund, gemessen_w=gemessen_w)]


def _aus_probe(probe: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """(Probe, Werte) einer bestandenen Lese-Probe, sonst leer."""
    if not isinstance(probe, dict) or probe.get("zustand") != BESTANDEN:
        return {}, {}
    werte = probe.get("werte")
    return probe, werte if isinstance(werte, dict) else {}


def rahmen_kostal(probe: dict[str, Any] | None, ui: str | None, anlage: int | None) -> Rahmen:
    """Firmware nur aus MC **und** IOC: Mit einem allein sähe ein Lesefehler wie eine andere Firmware aus. ``ui`` tippt der
    Besitzer ein, darum einheitlich gemacht."""
    p, werte = _aus_probe(probe)
    mc, ioc = _text(werte.get("mc")), _text(werte.get("ioc"))
    return Rahmen(KOSTAL, _text(p.get("modell")), f"MC {mc} · IOC {ioc}" if mc and ioc else None, anlage, _ui(ui))


def rahmen_sma(probe: dict[str, Any] | None, anlage: int | None) -> Rahmen:
    """Firmware roh (z. B. 0x04082704) und Gerätetyp als Nummer: Die lesbaren Texte gibt es nicht für jedes Gerät, und lernt
    2.0 später einen dazu, sähe dasselbe Gerät sonst wie ein anderes aus."""
    p, werte = _aus_probe(probe)
    typ = werte.get("geraetetyp")
    modell = f"Typ {typ}" if _ganz(typ) else _text(p.get("modell"))
    return Rahmen(SMA, modell, _text(werte.get("firmware")), anlage)
