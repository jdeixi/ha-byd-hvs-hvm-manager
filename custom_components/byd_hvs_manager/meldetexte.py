"""Ergebnisse und Gründe von Tagesarchiv, Tageslogs und BMS-Log in der Sprache des Nutzers – ohne Home Assistant.

Die Texte entstehen tief im Lesen und Schreiben, wo niemand die Sprache kennt, und sie werden gespeichert (Statusdatei,
Datenbank des BMS-Logs). Ein ``Meldetext`` ist deshalb der deutsche Text wie bisher – so steht er im Protokoll und im
Gespeicherten – und trägt dazu seinen Code und seine Werte. Übersetzt wird erst beim Anzeigen (``in_sprache``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import json
from typing import Any

from .sprachen import texte

TEXTE = {
    "de": {
        # ---- überall ----
        "fehler": "Fehler: {fehler}",
        "abgebrochen": "abgebrochen (Integration entladen oder Home Assistant fährt herunter)",
        "nichts_neues": "nichts Neues",
        # ---- Datenbank von Home Assistant ----
        "db_lesen": "Datenbank nicht lesbar ({fehler})",
        "db_ohne_recorder": "Datenbank nicht lesbar (keine Verbindung zum Recorder von Home Assistant)",
        "db_stumm": "Datenbank antwortet nicht (über {n} s)",
        "db_abgebrochen": "Abfrage abgebrochen",
        "db_ha_zu": "Home Assistant nimmt keine Aufträge mehr an ({fehler})",
        "recorder_fehlt": "Recorder nicht verfügbar ({fehler})",
        "recorder_aus": "Der Recorder von Home Assistant läuft nicht – ohne ihn gibt es keine Daten für das Tagesarchiv.",
        # ---- Tagesarchiv ----
        "archiv": "archiviert: {liste}",
        "archiv_tag": "{tag} ({n} Schritte, {typ})",
        "archiv_nachgerechnet": "Kennzahlen für {n} ältere Tage nachgerechnet",
        "archiv_vom_zaehler": "Energie vom Zähler an {n} von {alle} Tagen",
        "archiv_zaehler_weg": "Akku-Zähler nicht lesbar ({fehler}) – Energie dieses Laufs vom BMS",
        "archiv_ohne_module": "Keine Modul-Sensoren {sensoren} in der Datenbank – byd_hvs mit „Zelldaten pro Modul "
                              "aggregieren“ einrichten.",
        "archiv_laeuft": "übersprungen – es läuft schon ein Lauf",
        "archiv_gesperrt": "übersprungen – das Archiv wird gerade geschrieben",
        "archiv_belegt": "Das Tagesarchiv wird gerade geschrieben.",
        "archiv_nochmal": "Das Tagesarchiv wird gerade geschrieben – bitte gleich noch einmal speichern.",
        "archiv_sperrdatei": "Sperrdatei {pfad} lässt sich nicht anlegen",
        "archiv_aktion_fehlt": "Aktion {name} fehlt – Paketteil archiv einbauen oder „Tagesarchiv schreiben durch“ auf "
                               "Integration stellen",
        "archiv_rueckgabe": "Rückgabewert {n}",
        # ---- Akku-Zähler ----
        "zaehler_zwei": "Akku-Zähler: zwei Sensoren angeben (geladen und entladen).",
        "zaehler_gleich": "Akku-Zähler: geladen und entladen müssen verschiedene Sensoren sein.",
        "zaehler_statistik": "Keine Langzeitstatistik für {name} – einen Energiezähler (state_class total_increasing) "
                             "wählen.",
        "zaehler_summe": "{name} hat keine Summen in der Langzeitstatistik – einen Energiezähler (total_increasing) wählen.",
        "zaehler_einheit": "{name}: Einheit {typ} unbekannt (erwartet Wh, kWh oder MWh).",
        # ---- Tageslogs ----
        "logs": "Tageslogs: {liste}",
        "logs_fehler": "Tageslogs: Fehler ({fehler})",
        "logs_tag": "{tag} ({n} Zeilen)",
        "logs_heute": "{tag} ({n} Zeilen, bis jetzt)",
        "logs_spaeter": "weitere Tage beim nächsten Lauf",
        "logs_fremd": "{tag}: vorhandene Dateien stammen nicht von hier – nicht überschrieben",
        "logs_ausgleich": "{tag}: Ausgleichs-Worte nicht korrigiert – HA hat den Verlauf dieses Tages nicht mehr ganz",
        "logs_ohne_werte": "{tag}: keine Werte von {liste}",
        "logs_max": "Tageslogs: im Format des BYD-Loggers höchstens {max} Türme (hier {n})",
        "logs_luecke": "Tageslogs: Türme nicht lückenlos ab 1 ({liste})",
        "logs_ungleich": "Tageslogs: Türme mit verschieden vielen Modulen ({liste}) – dafür gibt es im Format des "
                         "BYD-Loggers keinen Platz",
        "logs_nur_hvs": "Tageslogs: im Format des BYD-Loggers bisher nur für HVS (hier {typ})",
        "logs_nur_hvs_zellen": "Tageslogs: im Format des BYD-Loggers bisher nur für HVS (hier {n} Zellen je Modul)",
        "logs_sensoren": "Tageslogs: Sensoren fehlen (in byd_hvs deaktiviert?): {liste}",
        "logs_ohne_module": "Tageslogs: keine Modul-Sensoren {sensoren} in der Datenbank",
        "logs_kein_ordner": "Kein Ordner für die Tageslogs eingestellt (Einstellungen der Integration: "
                            "„Tageslogs – Ordner“).",
        "logs_nur_intern": "Tageslogs gibt es nur, wenn die Integration das Tagesarchiv schreibt "
                           "(„Tagesarchiv schreiben durch“).",
        "ordner_www": "Zielordner {pfad} liegt unter www – dort wäre alles ohne Anmeldung abrufbar",
        "ordner_getrennt": "Zielordner {pfad} lag bisher auf dem eingebundenen Speicher {name}, der jetzt nicht da ist "
                           "(Freigabe nicht verbunden?) – nichts geschrieben",
        "ordner_fehlt": "Zielordner {pfad} fehlt (Freigabe nicht verbunden?) – er wird nicht von selbst angelegt",
        "ordner_gesperrt": "Zielordner {pfad} ist nicht beschreibbar ({fehler})",
        # ---- BMS-Log ----
        "bms_ok": "{zeit} ok, {n} neu, {d} s",
        "bms_fehler": "{zeit} Fehler: {fehler}",
        "bms_laeuft": "übersprungen – es läuft schon ein Lesevorgang",
        "bms_skript": "{zeit} übersprungen – das Skript liest gerade (PID {n})",
        "bms_belegt": "Das BMS-Log wird gerade gelesen.",
        "bms_adresse": "Adresse des Akkus fehlt – unter „Konfigurieren“ eintragen",
        "bms_aktion_fehlt": "Aktion {name} fehlt – Paketteil bmslog einbauen oder „BMS-Log lesen durch“ auf Integration "
                            "stellen",
        "bms_vorabversion": "{pfad}: Datenbank aus einer Vorabversion – bitte löschen und neu einlesen",
        "bms_weg": "Akku nicht erreichbar",
        "bms_lesen": "Lesen fehlgeschlagen ({fehler})",
        "bms_uhr": "Uhr des Akkus nicht lesbar und kein aktueller Messwert – abgebrochen",
        "bms_getrennt": "Verbindung vom Akku beendet",
        "bms_modbus": "Modbus-Fehler {n} auf {was}",
        "bms_pruefsumme": "Prüfsumme der Antwort falsch",
        "bms_ohne_log": "Akku hat das Log nicht bereitgestellt (0x05A1 ≠ 0x8801)",
    },
    "en": {
        # ---- überall ----
        "fehler": "Error: {fehler}",
        "abgebrochen": "cancelled (integration unloaded or Home Assistant is shutting down)",
        "nichts_neues": "nothing new",
        # ---- Datenbank von Home Assistant ----
        "db_lesen": "database cannot be read ({fehler})",
        "db_ohne_recorder": "database cannot be read (no connection to the recorder of Home Assistant)",
        "db_stumm": "database does not respond (for over {n} s)",
        "db_abgebrochen": "query cancelled",
        "db_ha_zu": "Home Assistant no longer accepts jobs ({fehler})",
        "recorder_fehlt": "recorder not available ({fehler})",
        "recorder_aus": "The recorder of Home Assistant is not running. Without it there is no data for the daily archive.",
        # ---- Tagesarchiv ----
        "archiv": "archived: {liste}",
        "archiv_tag": "{tag} ({n} steps, {typ})",
        "archiv_nachgerechnet": "older days with recalculated key figures: {n}",
        "archiv_vom_zaehler": "energy from the counter on {n} of {alle} days",
        "archiv_zaehler_weg": "battery energy counters cannot be read ({fehler}), so this run takes the energy from the BMS",
        "archiv_ohne_module": "no module sensors {sensoren} in the database. Set up byd_hvs with “Aggregate cell data per "
                              "module”.",
        "archiv_laeuft": "skipped, a run is already in progress",
        "archiv_gesperrt": "skipped, the archive is being written right now",
        "archiv_belegt": "The daily archive is being written right now.",
        "archiv_nochmal": "The daily archive is being written right now. Please save again in a moment.",
        "archiv_sperrdatei": "lock file {pfad} cannot be created",
        "archiv_aktion_fehlt": "Action {name} is missing. Install the package part archiv or set “Write daily archive by” "
                               "to Integration",
        "archiv_rueckgabe": "return code {n}",
        # ---- Akku-Zähler ----
        "zaehler_zwei": "Battery energy counters: choose two sensors (charged and discharged).",
        "zaehler_gleich": "Battery energy counters: charged and discharged must be two different sensors.",
        "zaehler_statistik": "no long-term statistics for {name}. Choose an energy counter (state_class total_increasing).",
        "zaehler_summe": "{name} has no sums in the long-term statistics. Choose an energy counter (total_increasing).",
        "zaehler_einheit": "{name}: unknown unit {typ} (expected Wh, kWh or MWh).",
        # ---- Tageslogs ----
        "logs": "Daily logs: {liste}",
        "logs_fehler": "Daily logs: error ({fehler})",
        "logs_tag": "{tag} ({n} lines)",
        "logs_heute": "{tag} ({n} lines so far)",
        "logs_spaeter": "more days in the next run",
        "logs_fremd": "{tag}: the existing files were not written by this integration, so they were not overwritten",
        "logs_ausgleich": "{tag}: balancing data not corrected, because Home Assistant no longer has all of that day's "
                          "history",
        "logs_ohne_werte": "{tag}: no values from {liste}",
        "logs_max": "Daily logs: the BYD logger format has room for at most {max} towers (here {n})",
        "logs_luecke": "Daily logs: the towers must be numbered from 1 without gaps (here {liste})",
        "logs_ungleich": "Daily logs: the towers have different numbers of modules ({liste}). The BYD logger format has no "
                         "room for that",
        "logs_nur_hvs": "Daily logs: the BYD logger format exists only for HVS so far (here {typ})",
        "logs_nur_hvs_zellen": "Daily logs: the BYD logger format exists only for HVS so far (here {n} cells per module)",
        "logs_sensoren": "Daily logs: sensors are missing (disabled in byd_hvs?): {liste}",
        "logs_ohne_module": "Daily logs: no module sensors {sensoren} in the database",
        "logs_kein_ordner": "No folder is set for the daily logs (settings of the integration: “Daily logs – folder”).",
        "logs_nur_intern": "Daily logs only work if the integration writes the daily archive (“Write daily archive by”).",
        "ordner_www": "target folder {pfad} is inside www, where anyone could open everything without logging in",
        "ordner_getrennt": "target folder {pfad} used to be on the mounted storage {name}, which is not there now (share "
                           "not connected?), so nothing was written",
        "ordner_fehlt": "target folder {pfad} is missing (share not connected?) and is not created automatically",
        "ordner_gesperrt": "target folder {pfad} is not writable ({fehler})",
        # ---- BMS-Log ----
        "bms_ok": "{zeit} ok, {n} new, {d} s",
        "bms_fehler": "{zeit} error: {fehler}",
        "bms_laeuft": "skipped, the log is already being read",
        "bms_skript": "{zeit} skipped, the script is reading right now (PID {n})",
        "bms_belegt": "The BMS log is being read right now.",
        "bms_adresse": "The battery's address is missing. Enter it under “Configure”",
        "bms_aktion_fehlt": "Action {name} is missing. Install the package part bmslog or set “Read BMS log by” to "
                            "Integration",
        "bms_vorabversion": "{pfad}: this database is from a preview version. Please delete it and read the log again",
        "bms_weg": "battery cannot be reached",
        "bms_lesen": "reading failed ({fehler})",
        "bms_uhr": "the battery's clock cannot be read and there is no recent measurement, so reading was cancelled",
        "bms_getrennt": "the battery closed the connection",
        "bms_modbus": "Modbus error {n} in reply to {was}",
        "bms_pruefsumme": "wrong checksum in the reply",
        "bms_ohne_log": "the battery did not provide the log (0x05A1 ≠ 0x8801)",
    },
}
_KETTE = ""  # Code einer Aneinanderreihung: Werte „teile“ und „mit“ (Trennzeichen), ohne eigenen Text


def _wert(v: Any, code: str | None) -> Any:
    """Ein Platzhalter in der Sprache; Listen mit Komma."""
    if isinstance(v, tuple):
        return ", ".join(str(_wert(x, code)) for x in v)
    return in_sprache(v, code) if isinstance(v, str) else v


def _text(code: str, werte: Mapping[str, Any], sprache: str | None) -> str:
    if code == _KETTE:
        return werte["mit"].join(str(_wert(x, sprache)) for x in werte["teile"])
    return str(texte(TEXTE, __name__, sprache)[code].format(**{k: _wert(v, sprache) for k, v in werte.items()}))


class Meldetext(str):
    """Der deutsche Text mit seinem Code und seinen Werten; ein Wert darf selbst ein Meldetext sein oder eine Liste."""

    code: str
    werte: dict[str, Any]

    def __new__(cls, code: str, **werte: Any) -> Meldetext:
        werte = {k: tuple(v) if isinstance(v, (list, tuple)) else v for k, v in werte.items()}
        neu = super().__new__(cls, _text(code, werte, "de"))
        neu.code, neu.werte = code, werte
        return neu

    def __reduce__(self) -> tuple[Any, ...]:  # zum Kopieren (``copy.deepcopy``, ``dataclasses.asdict``)
        return _neu, (self.code, self.werte)


def _neu(code: str, werte: Mapping[str, Any]) -> Meldetext:
    return Meldetext(code, **werte)


def verbinden(teile: Iterable[str], mit: str = "; ") -> Meldetext:
    """Mehrere Texte hintereinander; jeder behält seine Übersetzung."""
    return Meldetext(_KETTE, teile=list(teile), mit=mit)


def aus_fehler(err: BaseException) -> str:
    """Text einer Ausnahme – mit Code, wenn sie einen Meldetext trägt."""
    teil = err.args[0] if len(err.args) == 1 else None
    return teil if isinstance(teil, Meldetext) else str(err)


def mit_art(err: BaseException) -> Meldetext:
    """„TimeoutError: …“ für Ausnahmen, mit denen niemand gerechnet hat."""
    return verbinden((type(err).__name__, aus_fehler(err)), ": ")


def in_sprache(text: str | None, sprache: str | None) -> str | None:
    """Zum Anzeigen: ein Meldetext in der Sprache, jeder andere Text unverändert."""
    return _text(text.code, text.werte, sprache) if isinstance(text, Meldetext) else text


# ---- Speichern: Der deutsche Text bleibt, wo er schon immer stand; Code und Werte stehen daneben ---------------------

def _packen(v: Any) -> Any:
    if isinstance(v, Meldetext):
        return {"code": v.code, "werte": {k: _packen(x) for k, x in v.werte.items()}}
    if isinstance(v, tuple):
        return [_packen(x) for x in v]
    return v if isinstance(v, (int, float)) or v is None else str(v)


def _auspacken(v: Any) -> Any:
    if isinstance(v, dict):
        return Meldetext(v["code"], **{k: _auspacken(x) for k, x in v["werte"].items()})
    return tuple(_auspacken(x) for x in v) if isinstance(v, list) else v


def als_json(text: str | None) -> str | None:
    """Code und Werte zum Speichern; None = der Text hat keine."""
    return json.dumps(_packen(text), ensure_ascii=False) if isinstance(text, Meldetext) else None


def aus_json(gespeichert: Any, text: str | None) -> str | None:
    """Gespeicherter Text mit seinem Code. Passt der nicht dazu – der Text ist älter, neuer oder kommt vom Skript des
    Pakets –, bleibt der Text, wie er ist."""
    try:
        neu = _auspacken(json.loads(gespeichert))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return text
    return neu if isinstance(neu, Meldetext) and str(neu) == text else text
