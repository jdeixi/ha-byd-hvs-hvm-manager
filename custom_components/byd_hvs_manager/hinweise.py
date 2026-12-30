"""Hinweise unter Einstellungen → Reparaturen (ab 0.8.0).

Die Integration meldet dort nur, was sie sicher erkennt (siehe pruefung.py), und ändert nie etwas. Jeder Hinweis
verschwindet von selbst, sobald die Ursache weg ist – ohne Neustart.

Gegen Fehlalarm:
- Die erste Prüfung läuft erst 2 Minuten nach dem Start von Home Assistant (byd_hvs braucht seine erste Abfrage);
  Änderungen am Register oder am Eintrag von byd_hvs ziehen sie nicht vor.
- Ein Befund muss zweimal hintereinander gelten (60 s Abstand), bevor der Hinweis erscheint. Weg ist er sofort.
- Lebt kein Sensor von byd_hvs (Akku nicht erreichbar), wird „Modul-Sensoren fehlen“ nicht beurteilt.
- „Adresse des Akkus fehlt“ (ab 0.9.0) kommt nur aus den eigenen Einstellungen: BMS-Log liest die Integration selbst,
  das Lesen ist an, das Feld ist leer.
- „Kennzahl-Sensoren liefern nichts mehr“ (ab 0.9.0): nur wenn ein fremder Sensor unter einer der vier festen IDs nur
  noch im Register steht (Zustand ``restored``) – zweimal hintereinander, also frühestens 3 Minuten nach dem Start.
- „Winter-Schonung: Ziel bleibt erhöht“ (ab 2.0, Baustein 4): Merker „an“, Laden & Halten aus, Ziel noch auf dem
  Winter-Wert, und weder 2.0 („Aktiv“) noch eine alte Automation stellt es zurück.
- „Alte Warn-Automation läuft noch“ (ab 2.0, Z-038): Zell- oder Frühwarnung steht in 2.0 auf „Aktiv“ und eine alte
  Automation derselben Art ist an. Geprüft auch gleich nach jedem Ein- oder Ausschalten einer Automation.
- „Kopf-Sensoren deaktiviert“ (ab 1.0.1): „Modules“, „Module Cell Count“ oder bei mehreren Türmen „Towers“ von
  byd_hvs ist deaktiviert und keiner mit derselben Kennung lebt; nur wenn byd_hvs lebt und Modul-Sensoren da sind.
- „Zwei verschiedene Ladestand-Sensoren“ (ab 2.0.0b22): Das Ausgleichs-Halten liest einen anderen Ladestand als die
  Akku-Steuerung. Mit und ohne „Ziel selbst suchen“ ist die Folge verschieden, darum zwei Texte.
- „Vollladen: niemand lädt“ (ab 2.0.0b26): Vollladen „Aktiv“ im Dialog und in der Karte, aber weder die Akku-Steuerung von 2.0
  („Aktiv“) noch eine alte Automation. Nicht am eigenen Kostal oder SMA.
- „Helfer fehlen“ (ab 2.0.0b26): nur Pflicht-Helfer einer eingeschalteten Funktion, deren Stufe in der Karte nicht „Aus“ ist.
- „Akku nicht erreichbar“ (ab 2.0.0b26): byd_hvs liefert seit 30 Minuten keinen einzigen Wert. Die Zeit misst warnungen.py; es
  schickt die Meldung, wenn die Zellwarnung auf „Aktiv“ steht.

„Ignorieren“ bleibt: Home Assistant vergisst es, sobald ein Hinweis gelöscht wird. Beim bloßen Neuladen der Integration
(z. B. nach „Konfigurieren“) bleiben die Hinweise deshalb stehen; entfernt werden sie, wenn die Ursache weg ist oder die
Integration deaktiviert bzw. gelöscht wird.
"""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.start import async_at_started

from . import pruefung
from .const import BYD_DOMAIN, DOMAIN
from .warnungen_kern import AUSFALL_MIN

_LOGGER = logging.getLogger(__name__)

START_S = 120  # erste Prüfung nach dem Start von Home Assistant
NEU_GELADEN_S = 20  # … bzw. wenn nur diese Integration neu geladen wurde
BESTAETIGEN_S = 60  # ein neuer Befund muss nach dieser Zeit noch gelten
ENTPRELLEN_S = 10  # nach einer Änderung im Entitäts-Register oder am Eintrag von byd_hvs
TAKT_MIN = 15  # sonst so oft


class Hinweise:
    """Hält die Hinweise unter „Reparaturen“ auf dem Stand der Prüfung."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.befund: pruefung.Befund | None = None  # letzter Stand (für die Diagnose)
        self.aktiv: set[str] = set()  # gemeldete Hinweise
        self._gesehen: set[str] = set()  # Befund der vorigen Prüfung (noch nicht gemeldet)
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timer: CALLBACK_TYPE | None = None
        self._faellig = 0.0
        self._nicht_vor = 0.0  # vor diesem Zeitpunkt wird nicht geprüft (Frist nach dem Start)

    @callback
    def async_start(self) -> None:
        # Hinweise, die schon stehen (die Integration wurde nur neu geladen), gelten weiter
        register = ir.async_get(self.hass)
        self.aktiv = {k for k in pruefung.HINWEISE if (i := register.async_get_issue(DOMAIN, k)) is not None and i.active}
        erste = NEU_GELADEN_S if self.hass.is_running else START_S

        @callback
        def _gestartet(_hass: HomeAssistant) -> None:  # @callback: sonst liefe es in einem Arbeits-Thread
            self._los(erste)

        self._unsubs.append(async_at_started(self.hass, _gestartet))

    @callback
    def _los(self, erste: int) -> None:
        self._nicht_vor = self.hass.loop.time() + erste
        self._spaeter(0)
        self._unsubs.append(self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._register_geaendert))
        self._unsubs.append(async_dispatcher_connect(self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._eintrag_geaendert))
        # ab 2.0: eine Automation wurde ein- oder ausgeschaltet (alte Warn-Automationen, Z-038)
        self._unsubs.append(self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._automation_geschaltet,
                                                       event_filter=_automation_an_aus))
        self._unsubs.append(async_track_time_interval(self.hass, self._pruefen, timedelta(minutes=TAKT_MIN)))

    @callback
    def _register_geaendert(self, _event) -> None:
        self._spaeter(ENTPRELLEN_S)

    @callback
    def _eintrag_geaendert(self, _art, entry: ConfigEntry) -> None:
        """byd_hvs wurde eingerichtet, geändert, neu geladen oder entfernt (das Register ändert sich dabei nicht immer) –
        oder die eigenen Einstellungen wurden gespeichert (Adresse des Akkus eingetragen)."""
        if entry.domain in (BYD_DOMAIN, DOMAIN):
            self._spaeter(ENTPRELLEN_S)

    @callback
    def _automation_geschaltet(self, _event: Event) -> None:
        self._spaeter(ENTPRELLEN_S)

    @callback
    def anstossen(self) -> None:
        """Etwas hat sich geändert, das keiner der Auslöser sieht (Akku nicht erreichbar oder wieder da)."""
        if self._unsubs:
            self._spaeter(0)

    @callback
    def _spaeter(self, sekunden: int) -> None:
        """Prüfung in so vielen Sekunden – nie vor der ersten Frist; eine schon früher angesetzte bleibt stehen."""
        jetzt = self.hass.loop.time()
        faellig = max(jetzt + sekunden, self._nicht_vor)
        if self._timer and self._faellig <= faellig:
            return
        if self._timer:
            self._timer()
        self._faellig = faellig
        self._timer = async_call_later(self.hass, faellig - jetzt, self._pruefen)

    @callback
    def _pruefen(self, _now=None) -> None:
        if self._timer:
            self._timer()
            self._timer = None
        self.befund = b = pruefung.pruefen(self.hass)
        soll = pruefung.hinweise(b)
        soc2 = b.ausgleich_sensor or b.ausgleich_sensor_fest
        _LOGGER.debug("Prüfung: Befund %s, gemeldet %s, zuvor gesehen %s", sorted(soll), sorted(self.aktiv), sorted(self._gesehen))
        for key in pruefung.HINWEISE:
            if key in soll and (key in self.aktiv or key in self._gesehen):
                ir.async_create_issue(
                    self.hass, DOMAIN, key, is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key=key,
                    translation_placeholders={"sensoren": ", ".join(b.balancing_aus),
                                              "kennzahlen": ", ".join(b.kennzahlen_verwaist),
                                              # ab 0.11.0: je Sensor ein Link, der die Entitäten gefiltert öffnet (P18)
                                              "kennzahlen_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.kennzahlen_verwaist),
                                              # ab 1.0.1: deaktivierte Kopf-Sensoren von byd_hvs, je einer mit Link
                                              "kopf_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.kopf_aus),
                                              # ab 2.0: alte Warn-Automationen, die noch laufen (Z-038)
                                              "warn_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.warn_doppelt),
                                              # ab 2.0, Baustein 1: alte Automationen „Akku-Steuerung“, die noch laufen (Z-031)
                                              "steuer_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.steuer_doppelt),
                                              "halten_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.halten_doppelt),
                                              # ab 2.0, Baustein 2: alte Automationen „Ladesperre“
                                              "ladesperre_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.ladesperre_doppelt),
                                              # ab 2.0, Baustein 2: alte Lade-Bremsen (auch handgeschriebene)
                                              "lade_bremse_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.lade_bremse_doppelt),
                                              "entlade_bremse_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.entlade_bremse_doppelt),
                                              # ab 2.0 mit der Lade-Grenze aus 1.x 1.53.0
                                              "lade_grenze_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.lade_grenze_doppelt),
                                              "vollladen_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.vollladen_doppelt),
                                              # ab 2.0, Baustein 3
                                              "sanft_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.sanft_doppelt),
                                              "zeitplan_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.zeitplan_doppelt),
                                              "netzziel_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.netzziel_doppelt),
                                              # ab 2.0, Baustein 4
                                              "lastspitzen_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.lastspitzen_doppelt),
                                              "spitzen_modbus_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.spitzen_modbus_doppelt),
                                              "reserve_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.reserve_doppelt),
                                              "winter_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.winter_doppelt),
                                              # ab 2.0, Baustein 5
                                              "kalib_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.kalib_doppelt),
                                              "ausgleich_soc": _link(soc2[:1]), "steuer_soc": _link(soc2[1:]),
                                              "ausgleich_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.ausgleich_doppelt),
                                              "knoepfe_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.knoepfe_doppelt),
                                              "woche_links": ", ".join(f"[{e}](/config/entities?search={e})" for e in b.woche_doppelt),
                                              # ab 2.0.0b26 (Z-175): je Zeile ein Helfer
                                              "helfer_liste": "\n".join(f"- `{eid}`" for _opt, eid in b.helfer_fehlen),
                                              "minuten": str(AUSFALL_MIN),
                                              **pruefung.links(self.hass)})
                if key not in self.aktiv:
                    _LOGGER.info("Hinweis unter Reparaturen: %s", key)
                self.aktiv.add(key)
            elif key not in soll and key in self.aktiv:
                ir.async_delete_issue(self.hass, DOMAIN, key)
                self.aktiv.discard(key)
                _LOGGER.info("Hinweis erledigt: %s", key)
        self._gesehen = soll
        if soll - self.aktiv:  # neuer Befund: gilt er gleich noch, wird er gemeldet
            self._spaeter(BESTAETIGEN_S)

    @callback
    def async_stop(self, entfernen: bool = False) -> None:
        """Entladen: Takt beenden. Die Hinweise bleiben beim bloßen Neuladen stehen (sonst ginge „Ignorieren“ verloren);
        ``entfernen``: die Integration wird deaktiviert – dann meldet sie nichts mehr."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._timer:
            self._timer()
            self._timer = None
        if entfernen:
            alle_entfernen(self.hass)
        self.aktiv.clear()
        self._gesehen = set()


def _link(ids: tuple[str, ...]) -> str:
    """Je Entität ein Link, der die Liste der Entitäten gefiltert öffnet."""
    return ", ".join(f"[{e}](/config/entities?search={e})" for e in ids)


@callback
def _automation_an_aus(event_data) -> bool:
    """Nur Automationen, die zwischen an und aus wechseln (nicht jedes Auslösen: das ändert nur ein Attribut)."""
    eid = str(event_data.get("entity_id") or "")
    if not eid.startswith("automation."):
        return False
    alt, neu = event_data.get("old_state"), event_data.get("new_state")
    return (alt.state if alt else None) != (neu.state if neu else None)


@callback
def alle_entfernen(hass: HomeAssistant) -> None:
    """Alle Hinweise der Integration entfernen (deaktiviert oder gelöscht)."""
    for key in pruefung.HINWEISE:
        ir.async_delete_issue(hass, DOMAIN, key)
