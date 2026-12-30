"""Speicher der Gerätetest-Ergebnisse (``.storage/byd_hvs_manager.geraetetest``): laden, merken, löschen.

Die Regeln macht ``testergebnisse`` (ohne Home Assistant). Hier gilt nur:

- **Ein Objekt für die ganze Laufzeit von Home Assistant** (``hass.data``), nicht je geladenem Eintrag; immer über
  ``async_testspeicher`` holen, dann ist es geladen. Beim Neuladen mitten im Gerätetest schreibt der alte Lauf noch seinen
  Rückweg und speichert vielleicht erst danach – beide arbeiten dann mit demselben Stand. „Lesen, ändern, merken“ läuft
  ohne ``await``, so überschreibt keiner den anderen.
- **Wird die Integration gelöscht,** wird auch die Datei gelöscht; ein alter Lauf legt sie nicht wieder an.
- **Lässt sich die Datei nicht laden** (2.0 zurückgestellt und die Datei neuer, Lesefehler), bleibt sie unangetastet: Bis zum
  nächsten Start gilt nichts, und nichts wird gespeichert. Sonst überschriebe das nächste Ergebnis alle früheren.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from . import testergebnisse as TE
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
SPEICHER = f"{DOMAIN}_testspeicher"  # hass.data: Testspeicher
_SPERRE = f"{SPEICHER}_sperre"  # hass.data: Laden und Löschen der Datei nacheinander, auch über zwei Objekte hinweg

GESPEICHERT, UNVOLLSTAENDIG, NICHTS, AUS = "gespeichert", "unvollstaendig", "nichts", "aus"


def _sperre(hass: HomeAssistant) -> asyncio.Lock:
    return hass.data.setdefault(_SPERRE, asyncio.Lock())


def _andere_fassung(err: Exception) -> bool:
    """Hat ``Store`` die Datei wegen ihrer Hauptfassung abgelehnt (nur für die Meldung)? HA 2026.12:
    ``UnsupportedStorageVersionError`` (über den Namen, ältere HA kennen sie nicht); HA 2024.11: ``NotImplementedError``
    aus der Umwandlung, die es nicht gibt. Kaputtes JSON kommt hier nie an: Da benennt HA die Datei um und liefert None."""
    return isinstance(err, NotImplementedError) or any(
        k.__name__ == "UnsupportedStorageVersionError" for k in type(err).__mro__)


class Testspeicher:
    """Was die Gerätetests belegt haben. ``daten`` nie an Ort und Stelle ändern: HA 2024.11 schreibt sie in einem Thread."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store: Store = Store(hass, TE.VERSION, f"{DOMAIN}.geraetetest")
        self.daten: dict[str, Any] = {}
        self.nur_lesen = False  # Datei nicht lesbar: nie überschreiben
        self.geloescht = False
        self._geladen = False

    async def async_laden(self) -> None:
        """Liest die Datei genau einmal; weitere Aufrufe warten, bis das fertig ist. Wirft nicht."""
        async with _sperre(self.hass):
            if self._geladen or self.geloescht:
                return
            try:
                self.daten = TE.sauber(await self.store.async_load())
            except Exception as err:  # noqa: BLE001 – ohne Speicher ist nichts belegt, sonst ändert sich nichts
                self.daten, self.nur_lesen = {}, True
                _LOGGER.warning("Gerätetest-Ergebnisse %s – sie gelten bis zum nächsten Start nicht, und neue werden nicht "
                                "gespeichert (%s: %s)", "stammen aus einer anderen Fassung" if _andere_fassung(err)
                                else "nicht lesbar", type(err).__name__, err)
            self._geladen = True

    @callback
    def _merken(self, daten: dict[str, Any]) -> None:
        self.daten = daten
        self.store.async_delay_save(lambda: self.daten, 1)

    @callback
    def uebernehmen(self, rahmen: TE.Rahmen, lauf: TE.Lauf, jetzt: datetime) -> str:
        """Einen fertigen Lauf eintragen → „gespeichert“, „unvollstaendig“ (Rahmen), „nichts“ (nichts Neues) oder „aus“."""
        if self.geloescht or self.nur_lesen:
            return AUS
        if not rahmen.vollstaendig:
            return UNVOLLSTAENDIG
        neu = TE.uebernehmen(self.daten, rahmen, lauf, jetzt)
        if neu == self.daten:
            return NICHTS
        self._merken(neu)
        return GESPEICHERT

    @callback
    def voll_eintragen(self, rahmen: TE.Rahmen | None, soc: float, zelle_v: float | None, dauer_s: float, jetzt: datetime) -> bool:
        """Ein Vollladen ging bis zum Ende. → gespeichert?"""
        if self.geloescht or self.nur_lesen or rahmen is None:
            return False
        neu = TE.voll_eintragen(self.daten, rahmen, soc, zelle_v, dauer_s, jetzt)
        if neu == self.daten:
            return False
        self._merken(neu)
        return True

    @callback
    def ausmustern(self, rahmen: TE.Rahmen) -> bool:
        """Anderes Gerät oder andere Firmware: dessen Einträge löschen. → gelöscht?"""
        if self.geloescht or self.nur_lesen:
            return False
        neu, weg = TE.ausmustern(self.daten, rahmen)
        if weg:
            self._merken(neu)
        return weg

    async def async_loeschen(self) -> None:
        """Die Integration wird gelöscht: Datei weg. Ab sofort nimmt dieses Objekt nichts mehr an; ein neuer Eintrag bekommt
        ein neues, das erst nach dem Löschen lädt (``_sperre``)."""
        if self.geloescht:
            return  # die Datei gehört vielleicht schon dem nächsten Objekt
        self.geloescht, self.daten = True, {}
        if self.hass.data.get(SPEICHER) is self:
            self.hass.data.pop(SPEICHER)
        async with _sperre(self.hass):
            # HA 2024.11 wartet beim Löschen nicht auf ein gerade laufendes Schreiben – die Datei stünde danach wieder da.
            # Ein eigenes Schreiben wartet darauf (nur nicht, während HA herunterfährt; dann bliebe sie im schlimmsten Fall).
            await self.store.async_save({})
            await self.store.async_remove()


async def async_testspeicher(hass: HomeAssistant) -> Testspeicher:
    """Der eine Speicher dieser Laufzeit, fertig geladen (auch bei gleichzeitigen Aufrufen)."""
    while True:
        speicher = hass.data.get(SPEICHER)
        if speicher is None:
            speicher = hass.data[SPEICHER] = Testspeicher(hass)
        await speicher.async_laden()
        if hass.data.get(SPEICHER) is speicher:
            return speicher
        # während des Wartens gelöscht: ein neues Objekt
