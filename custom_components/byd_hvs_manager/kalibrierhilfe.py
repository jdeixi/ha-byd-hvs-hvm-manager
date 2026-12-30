"""Kalibrierhilfe (SOC-Feinkalibrierung des BMS begünstigen) in Home Assistant (Baustein 5, Z-036 im Backlog 2.0).

Hängt den Ablauf aus kalibrierhilfe_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben,
Stufen und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Kalibrierhilfe“. Gemeinsam: Akku-Modus,
Ladestand, Speicher-Steuermodus, Merker „Bremse greift ein“, Schalter „Laden & Halten“ und Option „auto“ (Steuerung),
Merker „Kalibrierhilfe greift ein“ (Bremsen). Eigen: Akku-Leistung, tiefste Zelle (leer = die der Entlade-Bremse),
Akkuspannung, Türme, Entladebegrenzung, die Helfer Stufe, zuletzt und Feineinstellungen, Skript nach dem Lösen.

**Zwei Stufen:** Der Helfer „Akku Kalibrierhilfe“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten / Aktiv).
Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation „Kalibrierhilfe“ an ist
(Z-031) – auch keine handgeschriebene, die den Helfer „zuletzt“ nennt.

**Wie Home Assistant (mode: queued, max: 10).**
"""

from __future__ import annotations

import logging
from typing import Any

from . import altbestand
from . import kalibrierhilfe_kern as KH
from . import tuerme
from .ablauf import sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (CONF_KALIB_SKRIPT, CONF_KALIB_STUFE, ENTLADE_BREMSE_ROLLEN, KALIB_EINSTELLUNGEN, KALIB_GEMEINSAM,
                    KALIB_PFLICHT_GEMEINSAM, KALIB_ROLLEN, KALIB_TEXTE, KALIB_ZEITEN, KENNZAHL_IDS, STEUER_OPTIONEN,
                    STEUER_ROLLEN, STUFE_AUS)
from .steuerung import stufe

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {k: v[1] for tabelle in (STEUER_ROLLEN, ENTLADE_BREMSE_ROLLEN) for k, v in tabelle.items()}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> str | None:
    """Vorgabe einer eigenen Rolle; tiefste Zelle: die der Entlade-Bremse."""
    if opt == "kh_zelle_min":
        return options.get("eb_zelle_min") or KENNZAHL_IDS["tiefste_zellspannung"]
    return KALIB_ROLLEN[opt][1]


def kalib_rollen(options: dict[str, Any]) -> KH.KalibRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in KALIB_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in KALIB_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in KALIB_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    return KH.KalibRollen(**werte)


def _zeit(wert: Any, vorgabe: str) -> str:
    """„HH:MM:SS“ (aus dem Zeit-Feld des Dialogs); sonst die Vorgabe."""
    z = str(wert or "").strip()
    if len(z) == 5:
        z += ":00"
    return z if KH.UHR.match(z[:5]) and len(z) == 8 else vorgabe


def kalib_einstellungen(options: dict[str, Any], sprache_code: str | None) -> KH.KalibEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in KALIB_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) and isinstance(vorgabe, int) else x
    for opt, (feld, vorgabe) in KALIB_ZEITEN.items():
        e[feld] = _zeit(options.get(opt), vorgabe)
    for opt, (feld, vorgabe) in KALIB_TEXTE.items():
        e[feld] = str(options.get(opt) or vorgabe).strip() or vorgabe
    return KH.KalibEinstellungen(
        **e, opt_auto=str(options.get("st_opt_auto") or STEUER_OPTIONEN["st_opt_auto"][1]),
        skript=str(options.get(CONF_KALIB_SKRIPT) or "").strip() or None, sprache=sprache(sprache_code))


class KalibrierhilfeTreiber(AusloeserTreiber):
    """Kalibrierhilfe: begrenzt im Zeitfenster das Entladen, damit die tiefste Zelle langsam durch die Kalibrierfenster
    des BMS läuft."""

    NAME = "Kalibrierhilfe"
    MELDUNG = "akku_kalibrierhilfe"
    MELDEZIEL = "kalib"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_KALIB_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_kalib(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_KALIB_STUFE, CONF_KALIB_SKRIPT, "st_opt_auto", "eb_zelle_min", *KALIB_GEMEINSAM, *KALIB_ROLLEN,
                *KALIB_EINSTELLUNGEN, *KALIB_ZEITEN, *KALIB_TEXTE)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = tuerme.mit_tuerme(self.hass, self.entry.options)  # Türme-Sensor wie die Karte finden
        r = kalib_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Kalibrierhilfe: Entitäten im Dialog unvollständig – sie bleibt aus")
            return False
        r = tuerme.mit_kopf(self.hass, r, "leistung", "spannung")  # wie die Türme (Z-163)
        self._kern_setzen(KH.Kalibrierhilfe(r, kalib_einstellungen(o, self.hass.config.language)))
        return True

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)
