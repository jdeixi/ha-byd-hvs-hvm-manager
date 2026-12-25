"""Ausgleichs-Halten (Akku einmal ins Ausgleichsfenster fahren und dort halten) in Home Assistant (Baustein 5, Z-036).

Hängt den Ablauf aus ausgleich_kern.py an Home Assistant (Auslöser: ausloeser_treiber.py; Schlange, Schreiben, Stufen
und Schatten: treiber.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Ausgleichs-Halten“. Gemeinsam: Akku-Modus, Ziel,
Schalter „Laden & Halten“ und Merker „hält über die Entladesperre“ (Akku-Steuerung), „Halten bis“, Feinwerte und
Akku-Leistung samt Vorzeichen (Laden & Halten), Merker der Kalibrierhilfe (Bremsen), Helfer und Prüfzeit des
Vollladen-Wächters (Vollladen). Eigen: tiefste und höchste Zelle, Spreizung, Ladestand, Notstromreserve und
Notstrom-Sensoren (leer = die der Bremsen, der Steuerung bzw. von Laden & Halten), die Helfer Stufe und Merker.

Das Ausgleichs-Halten schreibt nie in den Wechselrichter: Es setzt Ziel und „Halten bis“ und schaltet „Laden & Halten“
ein; laden und halten übernehmen die Steuerung und Laden & Halten.

**Zwei Stufen:** Der Helfer „Akku Ausgleichs-Halten“ von 1.x bleibt der Schalter der Karte (Aus / Nur beobachten /
Aktiv). Die Stufe der Integration sagt nur, wer ausführt: „Aktiv“ gilt nur, solange keine alte Automation
„Ausgleichs-Halten“ an ist (Z-031) – auch keine handgeschriebene, die den Merker nennt.

**Ziel selbst suchen** (experimentell, Vorgabe aus): Die Zellwerte je Modul kommen aus den Modul-Sensoren von byd_hvs,
welche das sind, wissen die Kennzahlen (kennzahlen.py). Ohne sie gilt ein festes Ziel. Ob der Akku zwischendurch lädt, sagt
die Akku-Leistung von Laden & Halten; ohne sie zählt nur der Ladestand.

**Probelauf („Nur beobachten“):** Im Logbuch steht, was 2.0 gestellt hätte („würde … stellen“). Der Merker und die
gefundenen Ziele gehen still in den Schatten (Buchhaltung, kein Eingriff).
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any

from homeassistant.core import Context

from . import altbestand
from . import ausgleich_kern as AG
from . import tuerme
from .ablauf import Aufruf, sprache
from .ausloeser_treiber import AusloeserTreiber
from .const import (AUSGLEICH_EINSTELLUNGEN, AUSGLEICH_GEMEINSAM, AUSGLEICH_LISTEN, AUSGLEICH_PFLICHT_GEMEINSAM,
                    AUSGLEICH_ROLLEN, AUSGLEICH_SUCHE, AUSGLEICH_ZEITEN, CONF_AUSGLEICH_STUFE, CONF_VOLLLADEN_PRUEFZEIT,
                    ENTLADE_BREMSE_ROLLEN, HALTEN_EINSTELLUNGEN, HALTEN_ROLLEN, KENNZAHL_IDS, STEUER_ROLLEN,
                    STUFE_AKTIV, STUFE_AUS, VOLLLADEN_ROLLEN)
from .entlade_bremse import _liste
from .kalibrierhilfe import _zeit
from .steuerung import stufe
from .vollladen import neuer_versuch_tage, pruefzeit
from .wochenbericht import eigene_kalibrierung

_LOGGER = logging.getLogger(__name__)

_VORGABEN = {k: v[1] for tabelle in (STEUER_ROLLEN, HALTEN_ROLLEN, ENTLADE_BREMSE_ROLLEN, VOLLLADEN_ROLLEN)
             for k, v in tabelle.items()}


def vorgabe_gemeinsam(opt: str) -> str | None:
    """Vorgabe einer gemeinsamen Option aus der Tabelle, der sie gehört."""
    return _VORGABEN.get(opt)


def vorgabe_eigen(opt: str, options: dict[str, Any]) -> str | None:
    """Vorgabe einer eigenen Rolle; Zellen, Ladestand und Notstromreserve: die der Bremsen, der Steuerung bzw. von
    Laden & Halten."""
    if opt == "ag_zelle_min":
        return options.get("eb_zelle_min") or KENNZAHL_IDS["tiefste_zellspannung"]
    if opt == "ag_zelle_max":
        return options.get("lb_zelle_max") or KENNZAHL_IDS["hoechste_zellspannung"]
    if opt == "ag_soc":
        return options.get("st_soc") or STEUER_ROLLEN["st_soc"][1]
    if opt == "ag_reserve":
        return options.get("lh_reserve")
    return AUSGLEICH_ROLLEN[opt][1]


def ausgleich_rollen(options: dict[str, Any]) -> AG.AusgleichRollen | None:
    """Rollen aus den Optionen (leer = Vorgabe). None, wenn eine Pflicht fehlt."""
    werte: dict[str, Any] = {}
    for opt, feld in AUSGLEICH_GEMEINSAM.items():
        wert = str(options.get(opt) or vorgabe_gemeinsam(opt) or "").strip() or None
        if not wert and opt in AUSGLEICH_PFLICHT_GEMEINSAM:
            return None
        werte[feld] = wert
    for opt, (feld, _vorgabe, pflicht) in AUSGLEICH_ROLLEN.items():
        wert = str(options.get(opt) or vorgabe_eigen(opt, options) or "").strip() or None
        if pflicht and not wert:
            return None
        werte[feld] = wert
    for opt, (feld, ersatz) in AUSGLEICH_LISTEN.items():
        werte[feld] = _liste(options[opt] if opt in options else options.get(ersatz))
    return AG.AusgleichRollen(**werte)


def ausgleich_einstellungen(options: dict[str, Any], sprache_code: str | None) -> AG.AusgleichEinstellungen:
    e: dict[str, Any] = {}
    for opt, (feld, vorgabe) in AUSGLEICH_EINSTELLUNGEN.items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        e[feld] = int(x) if x == int(x) and isinstance(vorgabe, int) else x
    for opt, (feld, vorgabe) in AUSGLEICH_ZEITEN.items():
        e[feld] = _zeit(options.get(opt), vorgabe)
    vorzeichen = options.get("lh_vorzeichen", HALTEN_EINSTELLUNGEN["lh_vorzeichen"][1])
    return AG.AusgleichEinstellungen(**e, suche=options.get(AUSGLEICH_SUCHE) is True,
                                     vorzeichen="charge" if str(vorzeichen) == "charge" else "discharge",
                                     pruefzeit=pruefzeit(options), neuer_versuch=neuer_versuch_tage(options),
                                     sprache=sprache(sprache_code))


class AusgleichTreiber(AusloeserTreiber):
    """Ausgleichs-Halten: lädt zur Startzeit über Laden & Halten nach oben, senkt ins Ausgleichsfenster und hält dort."""

    NAME = "Ausgleichs-Halten"
    MELDUNG = "akku_ausgleich"

    @property
    def stufe(self) -> str:
        return stufe(self.entry.options, CONF_AUSGLEICH_STUFE)

    def alte(self) -> list[str] | None:
        return altbestand.alte_ausgleich(self.hass, self.entry.options)

    def _stand(self) -> tuple:
        o = self.entry.options
        keys = (CONF_AUSGLEICH_STUFE, CONF_VOLLLADEN_PRUEFZEIT, "vl_neuer_versuch", "eb_zelle_min", "lb_zelle_max", "st_soc",
                "lh_reserve", "lh_backup", "lh_netzstatus", "lh_vorzeichen", *AUSGLEICH_GEMEINSAM, *AUSGLEICH_ROLLEN, *AUSGLEICH_LISTEN,
                *AUSGLEICH_EINSTELLUNGEN, *AUSGLEICH_ZEITEN, AUSGLEICH_SUCHE)
        return tuple(str(o.get(k)) for k in keys)

    def _bauen(self) -> bool:
        o = self.entry.options
        r = ausgleich_rollen(o)
        if self.stufe == STUFE_AUS or r is None:
            if self.stufe != STUFE_AUS:
                _LOGGER.warning("Ausgleichs-Halten: Entitäten im Dialog unvollständig – es bleibt aus")
            return False
        if not r.kal_letzte:
            r = replace(r, kal_letzte=eigene_kalibrierung(self.hass, self.entry.entry_id))
        r = replace(r, leistung=tuerme.leistung(self.hass, r.leistung))  # wie die Modul-Sensoren auch bei anderen IDs finden
        self._kern_setzen(AG.Ausgleich(r, ausgleich_einstellungen(o, self.hass.config.language), self._module))
        return True

    def _module(self) -> tuple[int, dict[tuple[int, int], str]]:
        """Module je Turm und ihre Sensoren (byd_hvs), bei jeder Prüfung frisch: byd_hvs kann später starten."""
        kennzahlen = getattr(getattr(self.entry, "runtime_data", None), "kennzahlen", None)
        return kennzahlen.modul_sensoren() if kennzahlen is not None else (0, {})

    def _log_ziel(self) -> tuple[str, str | None]:
        return (self.kern.tl["log"], self.kern.r.stufe) if self.kern else (self.NAME, None)

    async def _aufruf(self, s: Aufruf, ctx: Context) -> bool:
        # Probelauf: Merker und gefundene Ziele still in den Schatten (Buchhaltung, kein Eingriff)
        if (self.wirksam() != STUFE_AKTIV and self.kern is not None and s.dienst == "input_text.set_value"
                and s.entity_id in (self.kern.r.merker, self.kern.r.gelernt)):
            self.verbund.schatten_setzen(self, s)
            return True
        return await super()._aufruf(s, ctx)
