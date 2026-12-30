"""Altbestand aus 1.x erkennen (Z-038 im Backlog 2.0): die Warn-Automationen aus den Blueprints von 1.x.

Ändert und löscht nichts. Nur gelesen wird:

- **Beim Umzug** (Dialog „Von 1.x übernehmen“): die Eingaben der Blueprint-Automationen „Zellwarnung“ und
  „Frühwarnung“ (gleiche Namen wie die Felder in 2.0, siehe ``ZELL_OPTIONEN``/``FRUEH_OPTIONEN``) werden zu Vorgaben
  der Warnungen in 2.0. Nur, wenn es je Warnung genau eine solche Automation gibt; Werte außerhalb der Grenzen des
  Formulars bleiben weg. „Wohin“ und „Link“ nur, wenn alle gefundenen dasselbe sagen. Meldet eine Automation in HA und
  an genau einen Dienst notify.<…>, gilt der Dienst (2.0 kennt nur ein Ziel). Die Stufe bleibt „Nur
  beobachten“: auf „Aktiv“ stellt der Nutzer selbst, wenn er die alten ausschaltet (sonst kommt jede Meldung doppelt).
- Handgeschriebene Automationen (ohne Blueprint) werden für die Übernahme nicht ausgewertet.
- **Steuerung** (Baustein 1): Automationen aus dem Blueprint „Akku-Steuerung“ (``fronius_akku_steuerung``). Ihre
  Eingaben werden Vorgaben im Dialog „Akku-Steuerung“ (``steuer_vorgaben``), und solange eine davon an ist, arbeitet die
  Steuerung in 2.0 höchstens als „Nur beobachten“ (``alte_steuerung``, Z-031). Eine handgeschriebene Steuerung erkennt
  2.0 nicht: Bezüge auf den Steuermodus haben auch alle anderen Steuer-Blueprints (Vollladen, Zeitplan …), die neben
  2.0 weiterlaufen sollen.
- **Umzug, Steuerung** (``steuer_fuer_umzug``): die Eingaben aller alten Steuer-Automationen werden in ``entry.data``
  gemerkt und sind Vorgaben der Dialoge, wenn die alte Automation weg ist (``vorgaben``). Stufen nie, Optionen bleiben.
- **Doppelt** (``alte_warnungen``, für den Hinweis unter „Reparaturen“): eingeschaltete Automationen aus einem der
  beiden Warn-Blueprints, dazu für die Zellwarnung alle **ohne Blueprint**, die laut HA die Kennzahl-Sensoren „tiefste
  Zellspannung“ oder „Zellen-Spreizung“ lesen (so findet HA auch eine handgeschriebene). Automationen aus anderen
  Blueprints (z. B. der Steuerung) zählen nie mit, auch wenn sie dieselben Sensoren lesen. Eine handgeschriebene Frühwarnung, die ihre
  Sensoren nur als Text in ``variables`` hat, findet HA so nicht (gemessen auf 2024.11.3 und 2026.12.0).
"""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
import re
from typing import Any

from homeassistant.core import HomeAssistant, callback

from . import const as _const
from .const import (CONF_LADE_BREMSE_SKRIPT, CONF_LADE_GRENZE_SKRIPT, LADE_GRENZE_BP_EINGABEN, LADE_GRENZE_ROLLEN,
                    CONF_STEUER_SKRIPT, CONF_STEUER_ZIEL, CONF_WARN_LINK, CONF_WARN_ZIEL,
                    ENTLADE_BREMSE_BP_EINGABEN, ENTLADE_BREMSE_ROLLEN, FRUEH_OPTIONEN, HALTEN_BP_EINGABEN,
                    KENNZAHL_IDS, LADESPERRE_BP_EINGABEN, LADE_BREMSE_BP_EINGABEN, LADE_BREMSE_ROLLEN,
                    SOC_WIE_STEUERUNG, STEUER_BP_EINGABEN, STEUER_ROLLEN, SANFT_BP_EINGABEN, SANFT_ROLLEN, VOLLLADEN_BP_EINGABEN, VOLLLADEN_ROLLEN,
                    ZEITPLAN_BP_EINGABEN, ZEITPLAN_ROLLEN, NETZZIEL_BP_EINGABEN, NETZZIEL_ROLLEN, LASTSPITZEN_BP_EINGABEN,
                    LASTSPITZEN_ROLLEN, RESERVE_BP_EINGABEN, RESERVE_ROLLEN, WINTER_BP_EINGABEN, WINTER_ROLLEN, WARN_SEITENLEISTE, WARN_ZAHLEN,
                    AUSGLEICH_BP_EINGABEN, AUSGLEICH_ROLLEN, AUSGLEICH_SUCHE, CONF_KALIB_SKRIPT, KALIB_BP_EINGABEN, KALIB_ROLLEN,
                    ZELL_OPTIONEN, CONF_KNOEPFE_LINK, CONF_KNOEPFE_PERSONEN, WOCHE_BP_EINGABEN, WOCHE_ROLLEN,
                    CONF_SPITZEN_MODBUS_EIN, CONF_SPITZEN_MODBUS_SKRIPT, SPITZEN_MODBUS_BP_EINGABEN)
from .spitzen_modbus_kern import lesen as _sm_lesen

_LOGGER = logging.getLogger(__name__)

ZELL, FRUEH = "zellwarnung", "fruehwarnung"
BLUEPRINTS = {ZELL: ("byd_akku_zellwarnung.yaml", "byd_akku_zellwarnung_en.yaml"),
              FRUEH: ("byd_akku_fruehwarnung.yaml", "byd_akku_fruehwarnung_en.yaml")}
_OPTIONEN = {ZELL: ZELL_OPTIONEN, FRUEH: FRUEH_OPTIONEN}
_KEIN_ZIEL = ("notify", "send_message", "persistent_notification")
_ZELL_SENSOREN = (KENNZAHL_IDS["tiefste_zellspannung"], KENNZAHL_IDS["zellen_spreizung"])


def art(pfad: str | None) -> str | None:
    """Welche Warnung ein Blueprint-Pfad ist (Ordner egal, nur der Dateiname zählt)."""
    name = PurePosixPath(str(pfad or "")).name
    return next((a for a, namen in BLUEPRINTS.items() if name in namen), None)


def _automationen(hass: HomeAssistant) -> list[Any]:
    """Alle geladenen Automationen, nur zum Lesen. Die einzige Stelle, die dafür in ``hass.data`` von Home Assistant sieht.

    Welche Automation welchen Blueprint nutzt, sagt HA öffentlich (``automations_with_blueprint``), ihre **Eingaben** aber
    nicht. Ohne sie ließen sich die Einstellungen von 1.x nicht vorschlagen. Fehlt die Komponente, ist die Liste leer."""
    return list(getattr(hass.data.get("automation"), "entities", None) or [])  # EntityComponent (DATA_COMPONENT)


def _eingaben(ent: Any) -> dict[str, Any]:
    """Die Eingaben einer Blueprint-Automation, wie sie in ihrer Konfiguration stehen (ohne die Vorgaben des Blueprints).

    ``raw_config`` taugt dafür nicht: dort steht die schon ausgefüllte Automation (gemessen auf 2024.11.3 und 2026.12.0).
    Ab HA 2024.12 heißt das Feld ``raw_blueprint_inputs``, bis 2024.11 ``_blueprint_inputs``."""
    roh = getattr(ent, "raw_blueprint_inputs", None)
    if roh is None:
        roh = getattr(ent, "_blueprint_inputs", None)
    ub = roh.get("use_blueprint") if isinstance(roh, dict) else None
    eingaben = ub.get("input") if isinstance(ub, dict) else None
    return dict(eingaben) if isinstance(eingaben, dict) else {}


def _lesbar(ent: Any) -> bool:
    """False: „nicht verfügbar“, etwa weil die Blueprint-Datei fehlt – dann nennt HA ihre Eingaben nicht."""
    return getattr(ent, "raw_blueprint_inputs", None) is not None or getattr(ent, "_blueprint_inputs", None) is not None


@callback
def warn_automationen(hass: HomeAssistant) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """{Warnung: [(entity_id, Eingaben)]} aller geladenen Automationen aus den beiden Warn-Blueprints von 1.x.

    Erkannt über ``referenced_blueprint`` (dasselbe liefert das öffentliche ``blueprint_in_automation``)."""
    gefunden: dict[str, list[tuple[str, dict[str, Any]]]] = {ZELL: [], FRUEH: []}
    for ent in _automationen(hass):
        if a := art(getattr(ent, "referenced_blueprint", None)):
            gefunden[a].append((ent.entity_id, _eingaben(ent)))
    return gefunden


def _ziel(eingaben: dict[str, Any]) -> str | None:
    """Wohin die Automation meldet: ein Dienst notify.<…>, „seitenleiste“ (Vorgabe des Blueprints) oder None (unklar)."""
    aktionen = eingaben.get("notify_actions")
    if aktionen is None:
        return WARN_SEITENLEISTE
    if isinstance(aktionen, dict):
        aktionen = [aktionen]
    if not isinstance(aktionen, list) or not aktionen or not all(isinstance(a, dict) for a in aktionen):
        return None
    dienste = [str(a.get("action") or a.get("service") or "") for a in aktionen]
    andere = [d for d in dienste if d != "persistent_notification.create"]
    if not andere:
        return WARN_SEITENLEISTE
    if len(andere) != 1:
        return None
    domain, _, name = andere[0].partition(".")
    return name if domain == "notify" and name and name not in _KEIN_ZIEL else None


@callback
def meldeziele(hass: HomeAssistant) -> dict[str, str]:
    """{Option: Ziel} für das Menü „Meldungen“ (Z-114): wohin die alte Automation einer Funktion meldet – nur, wenn es genau
    eine lesbare gibt und ihr Ziel eindeutig ist. In 1.x hat jede Automation ihr eigenes. Nie eine Ausnahme."""
    erg: dict[str, str] = {}
    for art_, opt in _const.MELDEZIELE.items():
        try:
            alte = [ent for ent in _automationen(hass) if PurePosixPath(_bp_pfad(ent)).name in _AUFRAEUM[art_][2]]
            if len(alte) == 1 and _lesbar(alte[0]) and (ziel := _ziel(_eingaben(alte[0]))) is not None:
                erg[opt] = ziel
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Meldeziel der alten Automation nicht lesbar (%s)", art_)
    return erg


def _zahl(opt: str, wert: Any) -> float | None:
    try:
        z = float(wert)
    except (TypeError, ValueError):
        return None
    lo, hi, _step, _unit = WARN_ZAHLEN[opt]
    return z if lo <= z <= hi else None


def warn_optionen(gefunden: dict[str, list[tuple[str, dict[str, Any]]]]) -> tuple[dict[str, Any], list[str]]:
    """Vorgaben für die Warnungen in 2.0 aus den gefundenen Automationen, dazu Notizen (was nicht übernommen wurde)."""
    optionen: dict[str, Any] = {}
    notizen: list[str] = []
    eindeutig: list[dict[str, Any]] = []
    for a, liste in gefunden.items():
        if len(liste) > 1:
            notizen.append(f"{a}: {len(liste)} Automationen ({', '.join(e for e, _ in liste)}) – nichts übernommen")
            continue
        if not liste:
            continue
        eingaben = liste[0][1]
        eindeutig.append(eingaben)
        for opt, feld in _OPTIONEN[a].items():
            if feld not in eingaben:
                continue
            if opt == "frueh_zeit":
                optionen[opt] = str(eingaben[feld])
            elif (z := _zahl(opt, eingaben[feld])) is not None:
                optionen[opt] = z
            else:
                notizen.append(f"{a}: {feld} = {eingaben[feld]!r} passt nicht – Vorgabe bleibt")
    ziele = {_ziel(e) for e in eindeutig}
    if len(ziele) == 1 and None not in ziele:
        optionen[CONF_WARN_ZIEL] = ziele.pop()
    elif eindeutig:
        notizen.append("Wohin: nicht eindeutig – Vorgabe bleibt")
    links = {str(e.get("dashboard_url") or "").strip() for e in eindeutig}
    if len(links) == 1 and (link := links.pop()):
        optionen[CONF_WARN_LINK] = link
    return optionen, notizen


@callback
def fuer_umzug(hass: HomeAssistant) -> tuple[dict[str, Any], list[str], list[str]]:
    """(Optionen, Notizen, gefundene entity_ids) für den Umzug; nie eine Ausnahme nach außen."""
    try:
        gefunden = warn_automationen(hass)
        optionen, notizen = warn_optionen(gefunden)
    except Exception:  # noqa: BLE001 – Altbestand lesen darf den Umzug nie verhindern
        _LOGGER.exception("Warn-Automationen von 1.x nicht lesbar – Vorgaben bleiben")
        return {}, ["Warn-Automationen nicht lesbar"], []
    return optionen, notizen, [e for liste in gefunden.values() for e, _ in liste]


@callback
def alte_warnungen(hass: HomeAssistant) -> dict[str, list[str]]:
    """{Warnung: [entity_id]} der eingeschalteten alten Warn-Automationen (siehe oben). Ändert nichts."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        gefunden = {a: {e for e, _ in liste} for a, liste in warn_automationen(hass).items()}
        for sensor in _ZELL_SENSOREN:
            gefunden[ZELL].update(e for e in automations_with_entity(hass, sensor) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.debug("Alte Warn-Automationen nicht prüfbar", exc_info=True)
        return {ZELL: [], FRUEH: []}
    return {a: sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")
            for a, ids in gefunden.items()}


# ---------------------------------------------------------------------------------------------------------------------
# Akku-Steuerung (Baustein 1)

STEUER_BLUEPRINTS = ("fronius_akku_steuerung.yaml", "fronius_akku_steuerung_en.yaml")


@callback
def steuer_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Akku-Steuerung“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in STEUER_BLUEPRINTS]


@callback
def alte_steuerung(hass: HomeAssistant) -> list[str] | None:
    """Eingeschaltete Automationen aus dem Blueprint „Akku-Steuerung“ (dann bleibt 2.0 bei „Nur beobachten“).
    None = nicht prüfbar (dann gilt für die Steuerung ebenfalls „Nur beobachten“ – lieber nichts schreiben)."""
    try:
        ids = [e for e, _ in steuer_automationen(hass)]
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Akku-Steuerung“ nicht prüfbar – die Steuerung schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


def _skript(aktionen: Any) -> str | None:
    """„Zusätzliche Aktionen nach Automatik“ als ein Skript-Aufruf: ``script.x`` direkt oder ``script.turn_on`` auf
    genau ein Skript. Leer → "" (keins). Alles andere → None (nicht übernehmbar)."""
    if aktionen in (None, []):
        return ""
    if isinstance(aktionen, dict):
        aktionen = [aktionen]
    if not isinstance(aktionen, list) or len(aktionen) != 1 or not isinstance(aktionen[0], dict):
        return None
    a = aktionen[0]
    dienst = str(a.get("action") or a.get("service") or "")
    if set(a) - {"action", "service", "target", "data", "metadata"} or a.get("data"):
        return None
    if dienst.startswith("script.") and dienst != "script.turn_on" and not a.get("target"):
        return dienst
    ziel = (a.get("target") or {}).get("entity_id") if isinstance(a.get("target"), dict) else None
    if dienst == "script.turn_on" and isinstance(ziel, str) and ziel.startswith("script."):
        return ziel
    return None


@callback
def steuer_vorgaben(hass: HomeAssistant) -> tuple[dict[str, Any], list[str]]:
    """Vorgaben für den Dialog „Akku-Steuerung“ aus der alten Automation (nur, wenn es genau eine gibt).

    Nur, was in ihren Eingaben steht; Lücken füllen die Vorgaben des Blueprints (const.STEUER_ROLLEN). Nie eine Ausnahme."""
    try:
        liste = steuer_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Steuer-Automation von 1.x nicht lesbar – keine Vorgaben")
        return {}, ["Steuer-Automation nicht lesbar"]
    if len(liste) != 1:
        return {}, ([f"{len(liste)} Steuer-Automationen ({', '.join(e for e, _ in liste)}) – nichts übernommen"]
                    if liste else [])
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    notizen: list[str] = []
    for feld, opt in STEUER_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
    ziel = _ziel(eingaben)
    if ziel is not None:
        optionen[CONF_STEUER_ZIEL] = ziel
    else:
        notizen.append("Meldung: nicht eindeutig – Vorgabe bleibt")
    skript = _skript(eingaben.get("auto_actions"))
    if skript:
        optionen[CONF_STEUER_SKRIPT] = skript
    elif skript is None:
        notizen.append("Zusätzliche Aktionen nach „Automatik“: kein einzelnes Skript – nicht übernommen")
    return optionen, notizen


# ---------------------------------------------------------------------------------------------------------------------
# Laden & Halten (Baustein 1)

HALTEN_BLUEPRINTS = ("fronius_akku_laden_halten.yaml", "fronius_akku_laden_halten_en.yaml")


@callback
def halten_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Laden & Halten“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in HALTEN_BLUEPRINTS]


@callback
def alte_halten(hass: HomeAssistant) -> list[str] | None:
    """Eingeschaltete Automationen aus dem Blueprint „Laden & Halten“ (dann bleibt 2.0 bei „Nur beobachten“).
    None = nicht prüfbar (dann ebenfalls „Nur beobachten“)."""
    try:
        ids = [e for e, _ in halten_automationen(hass)]
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Laden & Halten“ nicht prüfbar – Laden & Halten schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def halten_vorgaben(hass: HomeAssistant) -> tuple[dict[str, Any], list[str]]:
    """Vorgaben für den Dialog „Laden & Halten“ aus der alten Automation (nur, wenn es genau eine gibt). Nur die eigenen
    Entitäten und Einstellungen; die gemeinsamen kommen aus dem Dialog der Steuerung. Nie eine Ausnahme."""
    try:
        liste = halten_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Laden & Halten“ von 1.x nicht lesbar – keine Vorgaben")
        return {}, ["Automation „Laden & Halten“ nicht lesbar"]
    if len(liste) != 1:
        return {}, ([f"{len(liste)} Automationen „Laden & Halten“ ({', '.join(e for e, _ in liste)}) – nichts übernommen"]
                    if liste else [])
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in HALTEN_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, bool) or (isinstance(wert, (int, float)) and not isinstance(wert, bool)):
            optionen[opt] = wert
        elif isinstance(wert, list) and all(isinstance(w, str) for w in wert):
            optionen[opt] = [w.strip() for w in wert if w.strip()]
    return optionen, []


# ---------------------------------------------------------------------------------------------------------------------
# Ladesperre beim Halten (Baustein 2)

LADESPERRE_BLUEPRINTS = ("fronius_akku_ladesperre.yaml", "fronius_akku_ladesperre_en.yaml")


@callback
def ladesperre_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Ladesperre“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in LADESPERRE_BLUEPRINTS]


@callback
def alte_ladesperre(hass: HomeAssistant) -> list[str] | None:
    """Eingeschaltete Automationen aus dem Blueprint „Ladesperre“ (dann bleibt 2.0 bei „Nur beobachten“).
    None = nicht prüfbar (dann ebenfalls „Nur beobachten“)."""
    try:
        ids = [e for e, _ in ladesperre_automationen(hass)]
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Ladesperre“ nicht prüfbar – die Ladesperre schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def ladesperre_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Abschnitt „Ladesperre“ aus der alten Automation (nur, wenn es genau eine gibt): Merker, „Ziel
    vorher“ und die Option „Laden sperren“. Nie eine Ausnahme."""
    try:
        liste = ladesperre_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Ladesperre“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    return {opt: wert.strip() for feld, opt in LADESPERRE_BP_EINGABEN.items()
            if isinstance(wert := eingaben.get(feld), str) and wert.strip()}


# ---------------------------------------------------------------------------------------------------------------------
# Lade-Bremse (Baustein 2)

LADE_BREMSE_BLUEPRINTS = ("fronius_akku_lade_bremse.yaml", "fronius_akku_lade_bremse_en.yaml")


@callback
def lade_bremse_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Lade-Bremse“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in LADE_BREMSE_BLUEPRINTS]


def lade_bremse_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene Lade-Bremse zu erkennen ist: sie schreibt die Grenze oder schaltet nach der Stufe."""
    return tuple(e for opt in ("lb_grenze", "lb_stufe")
                 if (e := str(options.get(opt) or LADE_BREMSE_ROLLEN[opt][1] or "").strip()))


@callback
def alte_lade_bremse(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Lade-Bremsen: aus dem Blueprint von 1.x – und **ohne Blueprint** jede, die laut HA die Grenze
    oder die Stufe der Lade-Bremse nennt (die Lade-Bremse gab es vor dem Blueprint als eigene Automation). Dann bleibt
    2.0 bei „Nur beobachten“. None = nicht prüfbar (dann ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in lade_bremse_automationen(hass)}
        for merkmal in lade_bremse_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Lade-Bremse“ nicht prüfbar – die Lade-Bremse schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def lade_bremse_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Abschnitt „Lade-Bremse“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt; eine handgeschriebene liest 2.0 nicht aus). Nie eine Ausnahme."""
    try:
        liste = lade_bremse_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Lade-Bremse“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in LADE_BREMSE_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
    skript = _skript(eingaben.get("release_actions"))
    if skript:
        optionen[CONF_LADE_BREMSE_SKRIPT] = skript
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Lade-Grenze (aus 1.x 1.53.0, fa55ba9)

LADE_GRENZE_BLUEPRINTS = ("fronius_akku_lade_grenze.yaml", "fronius_akku_lade_grenze_en.yaml")


def lade_grenze_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene Lade-Grenze zu erkennen ist: sie schreibt den Merker oder schaltet nach der Stufe."""
    return tuple(e for opt in ("lg_merker", "lg_stufe")
                 if (e := str(options.get(opt) or LADE_GRENZE_ROLLEN[opt][1] or "").strip()))


@callback
def alte_lade_grenze(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Lade-Grenzen: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA den Merker oder die
    Stufe der Lade-Grenze nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    return _alte_bp(hass, LADE_GRENZE_BLUEPRINTS, lade_grenze_merkmale(options), "Lade-Grenze")


@callback
def lade_grenze_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Abschnitt „Lade-Grenze“ (und die PV-Ladebegrenzung, Akku-Leistung, Stufe und Grenze der Bremse im
    Abschnitt „Lade-Bremse“) aus der alten Automation – nur aus dem Blueprint und nur, wenn es genau eine gibt."""
    optionen, eingaben = _bp_vorgaben(hass, LADE_GRENZE_BLUEPRINTS, LADE_GRENZE_BP_EINGABEN, "Lade-Grenze")
    skript = _skript(eingaben.get("release_actions"))
    if skript:
        optionen[CONF_LADE_GRENZE_SKRIPT] = skript
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Entlade-Bremse (Baustein 2)

ENTLADE_BREMSE_BLUEPRINTS = ("fronius_akku_entlade_bremse.yaml", "fronius_akku_entlade_bremse_en.yaml")


@callback
def entlade_bremse_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Entlade-Bremse“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in ENTLADE_BREMSE_BLUEPRINTS]


def entlade_bremse_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene Entlade-Bremse zu erkennen ist: sie schreibt den Merker der Reserve oder schaltet
    nach der Stufe der Entlade-Bremse."""
    return tuple(e for opt in ("eb_merker", "eb_stufe")
                 if (e := str(options.get(opt) or ENTLADE_BREMSE_ROLLEN[opt][1] or "").strip()))


@callback
def alte_entlade_bremse(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Entlade-Bremsen: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA den Merker
    oder die Stufe der Entlade-Bremse nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in entlade_bremse_automationen(hass)}
        for merkmal in entlade_bremse_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Entlade-Bremse“ nicht prüfbar – die Entlade-Bremse schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def entlade_bremse_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Abschnitt „Entlade-Bremse“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es
    genau eine gibt). Nie eine Ausnahme."""
    try:
        liste = entlade_bremse_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Entlade-Bremse“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in ENTLADE_BREMSE_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
        elif isinstance(wert, list):
            optionen[opt] = [str(x).strip() for x in wert if isinstance(x, str) and x.strip()]
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Vollladen-Wächter (Baustein 2)

VOLLLADEN_BLUEPRINTS = ("fronius_akku_vollladen.yaml", "fronius_akku_vollladen_en.yaml")


@callback
def vollladen_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Vollladen“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in VOLLLADEN_BLUEPRINTS]


def vollladen_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebener Vollladen-Wächter zu erkennen ist: er schreibt den Merker oder schaltet den Eingriff
    (beide gehören nur dem Wächter; die Stufe schaltet auch die Karte)."""
    return tuple(e for opt in ("vl_merker", "vl_eingriff")
                 if (e := str(options.get(opt) or VOLLLADEN_ROLLEN[opt][1] or "").strip()))


@callback
def alte_vollladen(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Vollladen-Wächter: aus dem Blueprint von 1.x und ohne Blueprint jeder, der laut HA den Merker
    oder den Eingriff nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in vollladen_automationen(hass)}
        for merkmal in vollladen_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Vollladen“ nicht prüfbar – der Vollladen-Wächter schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def vollladen_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Vollladen“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau eine
    gibt). Nie eine Ausnahme."""
    try:
        liste = vollladen_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Vollladen“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in VOLLLADEN_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
    # Nennt die alte Automation keinen Ladestand, liest sie den des BMS (Vorgabe des Blueprints), auch wenn die Steuerung den
    # des Wechselrichters nimmt. Heißt er hier anders, las sie nichts: Dann bleibt es bei dem der Steuerung. Sind ihre
    # Eingaben nicht lesbar, bleibt alles leer: Sonst verdeckte der eine Wert, was beim Umzug gemerkt wurde (vorgaben)
    if "vl_soc" not in optionen and hass.states.get(STEUER_ROLLEN["st_soc"][1]) is not None and any(
            ent.entity_id == liste[0][0] and _lesbar(ent) for ent in _automationen(hass)):
        optionen["vl_soc"] = STEUER_ROLLEN["st_soc"][1]
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Sanftes Netzladen (Baustein 3)

SANFT_BLUEPRINTS = ("fronius_akku_netzladen_sanft.yaml", "fronius_akku_netzladen_sanft_en.yaml")


@callback
def sanft_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Sanftes Netzladen“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in SANFT_BLUEPRINTS]


def sanft_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebenes „Sanftes Netzladen“ zu erkennen ist: es schreibt den Merker (der gehört nur ihm; die
    Stufe schaltet auch die Karte, und der Vollladen-Wächter liest sie)."""
    e = str(options.get("ns_merker") or SANFT_ROLLEN["ns_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_sanft(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Sanftes Netzladen“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA
    den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in sanft_automationen(hass)}
        for merkmal in sanft_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Sanftes Netzladen“ nicht prüfbar – Sanftes Netzladen schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def sanft_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Sanftes Netzladen“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt). Nie eine Ausnahme."""
    try:
        liste = sanft_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Sanftes Netzladen“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in SANFT_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, bool):
            if feld == "per_tower":  # „Leistung je Turm“ (1.x 1.63.0)
                optionen[opt] = wert
        elif isinstance(wert, (int, float)):
            optionen[opt] = wert
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Zeitplan (Baustein 3)

ZEITPLAN_BLUEPRINTS = ("fronius_akku_zeitplan.yaml", "fronius_akku_zeitplan_en.yaml")


@callback
def zeitplan_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Zeitplan“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in ZEITPLAN_BLUEPRINTS]


def zeitplan_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebener „Zeitplan“ zu erkennen ist: er schreibt den Merker (der gehört nur ihm; Stufe und
    Zeiten schreibt auch die Karte)."""
    e = str(options.get("zp_merker") or ZEITPLAN_ROLLEN["zp_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_zeitplan(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Zeitplan“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA
    den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in zeitplan_automationen(hass)}
        for merkmal in zeitplan_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Zeitplan“ nicht prüfbar – Zeitplan schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def zeitplan_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Zeitplan“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt). Nie eine Ausnahme."""
    try:
        liste = zeitplan_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Zeitplan“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in ZEITPLAN_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Netzziel – Spitzen kappen und Einspeisen (Baustein 3)

NETZZIEL_BLUEPRINTS = ("fronius_akku_netzziel.yaml", "fronius_akku_netzziel_en.yaml")


@callback
def netzziel_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Netzziel“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in NETZZIEL_BLUEPRINTS]


def netzziel_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebener „Netzziel“ zu erkennen ist: er schreibt den Merker (der gehört nur ihm; Stufen und
    Einstellungen schreibt auch die Karte)."""
    e = str(options.get("nz_merker") or NETZZIEL_ROLLEN["nz_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_netzziel(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Netzziel“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA
    den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in netzziel_automationen(hass)}
        for merkmal in netzziel_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Netzziel“ nicht prüfbar – Netzziel schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def netzziel_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Netzziel“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt). Nie eine Ausnahme."""
    try:
        liste = netzziel_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Netzziel“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in NETZZIEL_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Lastspitzen – Monatsspitze und Netzladen begrenzen (Baustein 4)

LASTSPITZEN_BLUEPRINTS = ("fronius_akku_lastspitzen.yaml", "fronius_akku_lastspitzen_en.yaml")


@callback
def lastspitzen_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Lastspitzen“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in LASTSPITZEN_BLUEPRINTS]


def lastspitzen_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene „Lastspitzen“ zu erkennen ist: sie schreibt den Merker (nur sie). Nicht die
    Monatsspitzen – die liest auch die Karte, und eine Automation, die sie nur liest, darf „Aktiv“ nicht sperren."""
    e = str(options.get("sp_merker") or LASTSPITZEN_ROLLEN["sp_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_lastspitzen(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Lastspitzen“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA
    den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in lastspitzen_automationen(hass)}
        for merkmal in lastspitzen_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Lastspitzen“ nicht prüfbar – Lastspitzen schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def lastspitzen_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Lastspitzen“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt). Nie eine Ausnahme."""
    try:
        liste = lastspitzen_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Lastspitzen“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    return {opt: wert.strip() for feld, opt in LASTSPITZEN_BP_EINGABEN.items()
            if isinstance(wert := eingaben.get(feld), str) and wert.strip()}


# ---------------------------------------------------------------------------------------------------------------------
# Reserve nachführen (Baustein 4)

RESERVE_BLUEPRINTS = ("akku_reserve_nachfuehren.yaml", "akku_reserve_nachfuehren_en.yaml")  # ohne „fronius_“ (1.x)


@callback
def reserve_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Reserve nachführen“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in RESERVE_BLUEPRINTS]


def reserve_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene „Reserve nachführen“ zu erkennen ist: sie schreibt den Merker (nur sie). Nicht die
    Notstromreserve – die stellen auch Laden & Halten und die Entlade-Bremse."""
    e = str(options.get("rn_merker") or RESERVE_ROLLEN["rn_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_reserve(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Reserve nachführen“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut
    HA den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in reserve_automationen(hass)}
        for merkmal in reserve_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Reserve nachführen“ nicht prüfbar – Reserve nachführen schreibt nicht",
                        exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def reserve_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Reserve nachführen“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es
    genau eine gibt). Nie eine Ausnahme."""
    try:
        liste = reserve_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Reserve nachführen“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in RESERVE_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
        elif isinstance(wert, list):
            optionen[opt] = [str(x).strip() for x in wert if isinstance(x, str) and x.strip()]
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Winter-Schonung (Baustein 4)

WINTER_BLUEPRINTS = ("fronius_akku_winter_schonung.yaml", "fronius_akku_winter_schonung_en.yaml")


@callback
def winter_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus dem Blueprint „Winter-Schonung“ von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in WINTER_BLUEPRINTS]


def winter_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene „Winter-Schonung“ zu erkennen ist: sie schreibt den Merker (nur sie). Nicht Ziel oder
    „Laden & Halten“ – die stellen auch die Karte, der Zeitplan und der Vollladen-Wächter."""
    e = str(options.get("ws_merker") or WINTER_ROLLEN["ws_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def alte_winter(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Winter-Schonung“: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA
    den Merker nennt. Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in winter_automationen(hass)}
        for merkmal in winter_merkmale(options):
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „Winter-Schonung“ nicht prüfbar – Winter-Schonung schreibt nicht", exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def winter_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Winter-Schonung“ aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau
    eine gibt). Nie eine Ausnahme."""
    try:
        liste = winter_automationen(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „Winter-Schonung“ von 1.x nicht lesbar – keine Vorgaben")
        return {}
    if len(liste) != 1:
        return {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in WINTER_BP_EINGABEN.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
        elif isinstance(wert, list):
            optionen[opt] = [str(x).strip() for x in wert if isinstance(x, str) and x.strip()]
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Kalibrierhilfe und Ausgleichs-Halten (Baustein 5): gleiche Form wie oben, darum gemeinsam

KALIB_BLUEPRINTS = ("fronius_akku_kalibrierhilfe.yaml", "fronius_akku_kalibrierhilfe_en.yaml")
AUSGLEICH_BLUEPRINTS = ("fronius_akku_ausgleich.yaml", "fronius_akku_ausgleich_en.yaml")


@callback
def _bp_automationen(hass: HomeAssistant, namen: tuple[str, ...]) -> list[tuple[str, dict[str, Any]]]:
    """[(entity_id, Eingaben)] aller geladenen Automationen aus einem Blueprint von 1.x."""
    return [(ent.entity_id, _eingaben(ent)) for ent in _automationen(hass)
            if PurePosixPath(str(getattr(ent, "referenced_blueprint", None) or "")).name in namen]


@callback
def _alte_bp(hass: HomeAssistant, namen: tuple[str, ...], merkmale: tuple[str, ...], titel: str) -> list[str] | None:
    """Eingeschaltete alte Automationen: aus dem Blueprint von 1.x und ohne Blueprint jede, die laut HA ein Merkmal nennt.
    None = nicht prüfbar."""
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ids = {e for e, _ in _bp_automationen(hass, namen)}
        for merkmal in merkmale:
            ids.update(e for e in automations_with_entity(hass, merkmal) if blueprint_in_automation(hass, e) is None)
    except Exception:  # noqa: BLE001 – die Prüfung darf nie scheitern
        _LOGGER.warning("Alte Automationen „%s“ nicht prüfbar – 2.0 schreibt dafür nicht", titel, exc_info=True)
        return None
    return sorted(e for e in ids if (st := hass.states.get(e)) is not None and st.state == "on")


@callback
def _bp_vorgaben(hass: HomeAssistant, namen: tuple[str, ...], tabelle: dict[str, str], titel: str) -> tuple[dict[str, Any],
                                                                                                          dict[str, Any]]:
    """(Optionen, Eingaben) aus der alten Automation (nur aus dem Blueprint und nur, wenn es genau eine gibt). Nie eine
    Ausnahme."""
    try:
        liste = _bp_automationen(hass, namen)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Automation „%s“ von 1.x nicht lesbar – keine Vorgaben", titel)
        return {}, {}
    if len(liste) != 1:
        return {}, {}
    eingaben = liste[0][1]
    optionen: dict[str, Any] = {}
    for feld, opt in tabelle.items():
        wert = eingaben.get(feld)
        if isinstance(wert, str) and wert.strip():
            optionen[opt] = wert.strip()
        elif isinstance(wert, (int, float)) and not isinstance(wert, bool):
            optionen[opt] = wert
        elif isinstance(wert, list):
            optionen[opt] = [str(x).strip() for x in wert if isinstance(x, str) and x.strip()]
    return optionen, eingaben


def kalib_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran eine handgeschriebene Kalibrierhilfe zu erkennen ist: sie schreibt „zuletzt“ (nur sie). Nicht der Merker
    „greift ein“ – den lesen die Entlade-Bremse, die Winter-Schonung und das Ausgleichs-Halten."""
    e = str(options.get("kh_zuletzt") or KALIB_ROLLEN["kh_zuletzt"][1] or "").strip()
    return (e,) if e else ()


@callback
def kalib_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    return _bp_automationen(hass, KALIB_BLUEPRINTS)


@callback
def alte_kalib(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Kalibrierhilfe“ (Blueprint oder handgeschrieben mit „zuletzt“). Dann bleibt 2.0
    bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    return _alte_bp(hass, KALIB_BLUEPRINTS, kalib_merkmale(options), "Kalibrierhilfe")


@callback
def kalib_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Kalibrierhilfe“ aus der alten Automation, dazu das Skript nach dem Lösen."""
    optionen, eingaben = _bp_vorgaben(hass, KALIB_BLUEPRINTS, KALIB_BP_EINGABEN, "Kalibrierhilfe")
    if skript := _skript(eingaben.get("release_actions")):
        optionen[CONF_KALIB_SKRIPT] = skript
    return optionen


# Spitzen kappen ohne Web-Zugang (Z-117)

SPITZEN_MODBUS_BLUEPRINTS = ("fronius_akku_spitzen_modbus.yaml", "fronius_akku_spitzen_modbus_en.yaml")


@callback
def alte_spitzen_modbus(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Spitzen kappen ohne Web-Zugang“, nur aus dem Blueprint: Ihren Merker nennen auch andere, die
    ihn bloß lesen (Akku-Steuerung ab 1.79.5). Dann bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    return _alte_bp(hass, SPITZEN_MODBUS_BLUEPRINTS, (), "Spitzen kappen ohne Web-Zugang")


@callback
def spitzen_modbus_schalter(hass: HomeAssistant, helfer: Any) -> dict[str, Any]:
    """Schalter und Vorrat, wie sie die Karte von 1.x im Helfer „Einstellungen Lastspitzen“ ablegt („kd“ und „s“)."""
    st = hass.states.get(str(helfer or NETZZIEL_ROLLEN["nz_werte_k"][1]))
    werte = _sm_lesen(st.state, listen=True) if st is not None else {}
    optionen: dict[str, Any] = {CONF_SPITZEN_MODBUS_EIN: True} if werte.get("kd") == 1 else {}
    s = werte.get("s")
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        optionen["sm_vorrat"] = int(min(max(round(s), 10), 50))
    return optionen


@callback
def spitzen_modbus_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog aus der alten Automation, dazu Schalter und Vorrat aus ihrem Helfer und das Skript nach dem Lösen."""
    optionen, eingaben = _bp_vorgaben(hass, SPITZEN_MODBUS_BLUEPRINTS, SPITZEN_MODBUS_BP_EINGABEN, "Spitzen kappen ohne Web-Zugang")
    if not optionen:
        return {}
    if skript := _skript(eingaben.get("release_actions")):
        optionen[CONF_SPITZEN_MODBUS_SKRIPT] = skript
    return {**optionen, **spitzen_modbus_schalter(hass, eingaben.get("values_entity"))}


def ausgleich_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebenes Ausgleichs-Halten zu erkennen ist: es schreibt den Merker (nur es)."""
    e = str(options.get("ag_merker") or AUSGLEICH_ROLLEN["ag_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def ausgleich_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    return _bp_automationen(hass, AUSGLEICH_BLUEPRINTS)


@callback
def alte_ausgleich(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Ausgleichs-Halten“ (Blueprint oder handgeschrieben mit dem Merker)."""
    return _alte_bp(hass, AUSGLEICH_BLUEPRINTS, ausgleich_merkmale(options), "Ausgleichs-Halten")


@callback
def ausgleich_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Ausgleichs-Halten“ aus der alten Automation."""
    optionen, eingaben = _bp_vorgaben(hass, AUSGLEICH_BLUEPRINTS, AUSGLEICH_BP_EINGABEN, "Ausgleichs-Halten")
    if eingaben.get("search") is True:  # „Ziel selbst suchen“ (experimentell) steht in der alten Automation an
        optionen[AUSGLEICH_SUCHE] = True
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Knöpfe in Meldungen (Baustein 5): Blueprint ohne Helfer; eine handgeschriebene ist nicht zu erkennen (sie nennt nur
# Schalter und Helfer, die viele lesen)

KNOEPFE_BLUEPRINTS = ("akku_knoepfe.yaml", "akku_knoepfe_en.yaml")


@callback
def knoepfe_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    return _bp_automationen(hass, KNOEPFE_BLUEPRINTS)


@callback
def alte_knoepfe(hass: HomeAssistant) -> list[str] | None:
    """Eingeschaltete alte Automationen „Akku – Knöpfe in Meldungen“. Dann bleibt 2.0 bei „Nur beobachten“."""
    return _alte_bp(hass, KNOEPFE_BLUEPRINTS, (), "Knöpfe in Meldungen")


@callback
def knoepfe_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Knöpfe in Meldungen“: die Personen aus der alten Automation, der Link aus den alten
    Automationen „Laden & Halten“, „Vollladen“ und „Wochenbericht“ (nur wenn dort genau einer steht)."""
    optionen, _ = _bp_vorgaben(hass, KNOEPFE_BLUEPRINTS, {"people": CONF_KNOEPFE_PERSONEN}, "Knöpfe in Meldungen")
    try:
        links = {str(e.get("dashboard_url") or "").strip()
                 for namen in (HALTEN_BLUEPRINTS, VOLLLADEN_BLUEPRINTS, WOCHE_BLUEPRINTS)
                 for _ent, e in _bp_automationen(hass, namen)} - {""}
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Link der alten Automationen nicht lesbar – keine Vorgabe")
        links = set()
    if len(links) == 1:
        optionen[CONF_KNOEPFE_LINK] = links.pop()
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Wochenbericht (Baustein 5): Blueprint mit Merker; eine handgeschriebene erkennt man am Merker (nur sie schreibt ihn)

WOCHE_BLUEPRINTS = ("akku_wochenbericht.yaml", "akku_wochenbericht_en.yaml")


def woche_merkmale(options: dict[str, Any]) -> tuple[str, ...]:
    """Woran ein handgeschriebener Wochenbericht zu erkennen ist: er schreibt den Merker."""
    e = str(options.get("wb_merker") or WOCHE_ROLLEN["wb_merker"][1] or "").strip()
    return (e,) if e else ()


@callback
def woche_automationen(hass: HomeAssistant) -> list[tuple[str, dict[str, Any]]]:
    return _bp_automationen(hass, WOCHE_BLUEPRINTS)


@callback
def alte_wochenbericht(hass: HomeAssistant, options: dict[str, Any]) -> list[str] | None:
    """Eingeschaltete alte Automationen „Akku – Wochenbericht“ (Blueprint oder handgeschrieben mit dem Merker). Dann
    bleibt 2.0 bei „Nur beobachten“. None = nicht prüfbar (ebenfalls)."""
    return _alte_bp(hass, WOCHE_BLUEPRINTS, woche_merkmale(options), "Wochenbericht")


@callback
def woche_vorgaben(hass: HomeAssistant) -> dict[str, Any]:
    """Vorgaben für den Dialog „Wochenbericht“ aus der alten Automation (Wochentag als Text "0" … "6")."""
    optionen = _bp_vorgaben(hass, WOCHE_BLUEPRINTS, WOCHE_BP_EINGABEN, "Wochenbericht")[0]
    if "wb_tag" in optionen:
        optionen["wb_tag"] = str(optionen["wb_tag"]).strip()
    return optionen


# ---------------------------------------------------------------------------------------------------------------------
# Umzug: die Eingaben aller alten Steuer-Automationen einmal merken (Z-038)
#
# Die Helfer von 1.x bleiben der Speicher von 2.0 (Rollen, live gelesen) – zu übernehmen gibt es dort nichts. Was beim
# Umzug verloren gehen könnte, sind die Eingaben der Blueprint-Automationen (z. B. ein anderer Helfer für die
# Ladeleistung): Die Dialoge lesen sie erst beim Öffnen aus der alten Automation. Darum merkt der Umzug sie alle in
# ``entry.data`` (umzug.VORGABEN). Ein Dialog nimmt weiter zuerst die alte Automation, wenn es sie (genau einmal) gibt,
# sonst das Gemerkte. Gemerkt wird nie eine Stufe von 2.0: jede Funktion bleibt „Aus“, bis der Nutzer sie im Dialog
# einschaltet. Die Optionen ändert der Umzug dafür nicht.

UMZUG_VORGABEN: dict[str, Any] = {
    "steuerung": lambda h: steuer_vorgaben(h)[0], "halten": lambda h: halten_vorgaben(h)[0],
    "ladesperre": ladesperre_vorgaben, "lade_bremse": lade_bremse_vorgaben, "entlade_bremse": entlade_bremse_vorgaben,
    "lade_grenze": lade_grenze_vorgaben,
    "vollladen": vollladen_vorgaben, "sanft": sanft_vorgaben, "zeitplan": zeitplan_vorgaben,
    "netzziel": netzziel_vorgaben, "lastspitzen": lastspitzen_vorgaben, "reserve": reserve_vorgaben,
    "spitzen_modbus": spitzen_modbus_vorgaben,
    "winter": winter_vorgaben, "kalib": kalib_vorgaben, "ausgleich": ausgleich_vorgaben, "knoepfe": knoepfe_vorgaben,
    "woche": woche_vorgaben,
}
_STUFEN = frozenset(v for k, v in vars(_const).items() if k.startswith("CONF_") and k.endswith("_STUFE"))


def _ohne_stufen(werte: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in (werte or {}).items() if k not in _STUFEN}


@callback
def steuer_fuer_umzug(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """{Funktion: Vorgaben} aus den alten Blueprint-Automationen, nur nicht leere. Nie eine Ausnahme."""
    gemerkt: dict[str, dict[str, Any]] = {}
    for art, lesen in UMZUG_VORGABEN.items():
        try:
            werte = _ohne_stufen(lesen(hass))
        except Exception:  # noqa: BLE001 – Altbestand lesen darf den Umzug nie verhindern
            _LOGGER.exception("Vorgaben „%s“ von 1.x nicht lesbar – nicht gemerkt", art)
            continue
        if werte:
            gemerkt[art] = werte
    return gemerkt


@callback
def vorgaben(hass: HomeAssistant, gemerkt: Any, art: str) -> dict[str, Any]:
    """Vorgaben für einen Dialog: aus der alten Automation, wenn sie etwas liefert, sonst das beim Umzug Gemerkte."""
    jetzt = _ohne_stufen(UMZUG_VORGABEN[art](hass))
    if jetzt:
        return jetzt
    alt = gemerkt.get(art) if isinstance(gemerkt, dict) else None
    return _ohne_stufen(alt) if isinstance(alt, dict) else {}


def _schon_gespeichert(art: str, options: dict[str, Any]) -> bool:
    """Der Dialog dieser Funktion wurde in 2.0 schon einmal gespeichert: Er legt ihre Stufe immer ab, auch „Aus“."""
    return _AUFRAEUM[art][0] in options


@callback
def dialog_vorgaben(hass: HomeAssistant, gemerkt: Any, art: str, options: dict[str, Any]) -> dict[str, Any]:
    """Wie ``vorgaben``, aber einen eigenen Ladestand (SOC_WIE_STEUERUNG) schlägt der Dialog nur vor, solange er noch nie
    gespeichert wurde. Danach heißt „keiner gespeichert“: der der Steuerung. Sonst käme der alte bei jedem Öffnen wieder,
    und wer nur eine Zahl ändert, stellte damit den Sensor um."""
    alle = vorgaben(hass, gemerkt, art)
    if not _schon_gespeichert(art, options):
        return alle
    return {k: v for k, v in alle.items() if k not in SOC_WIE_STEUERUNG}


# ---------------------------------------------------------------------------------------------------------------------
# Aufräum-Liste (Z-038): alte Automationen und Blueprint-Dateien von 1.x, nur lesend. Urteil und Text: aufraeumen.py.
# Die Zeilen „an“ müssen genau die sein, die die Sperre im Betrieb (alte_…) sieht – sonst „nicht prüfbar“.

def _ohne_optionen(fn: Any) -> Any:
    return lambda h, o: fn(h)


# art: (Stufe-Option, Vorgabe der Stufe, Blueprint-Namen, Merkmale(options) oder None, alte(hass, options))
_AUFRAEUM: dict[str, tuple[str, str, tuple[str, ...], Any, Any]] = {
    "zell": (_const.CONF_ZELL_STUFE, _const.STUFE_DEFAULT, BLUEPRINTS[ZELL], lambda o: _ZELL_SENSOREN,
             lambda h, o: alte_warnungen(h).get(ZELL)),
    "frueh": (_const.CONF_FRUEH_STUFE, _const.STUFE_DEFAULT, BLUEPRINTS[FRUEH], None,
              lambda h, o: alte_warnungen(h).get(FRUEH)),
    "steuerung": (_const.CONF_STEUER_STUFE, _const.STUFE_AUS, STEUER_BLUEPRINTS, None, _ohne_optionen(alte_steuerung)),
    "halten": (_const.CONF_HALTEN_STUFE, _const.STUFE_AUS, HALTEN_BLUEPRINTS, None, _ohne_optionen(alte_halten)),
    "ladesperre": (_const.CONF_LADESPERRE_STUFE, _const.STUFE_AUS, LADESPERRE_BLUEPRINTS, None,
                   _ohne_optionen(alte_ladesperre)),
    "lade_bremse": (_const.CONF_LADE_BREMSE_STUFE, _const.STUFE_AUS, LADE_BREMSE_BLUEPRINTS, lade_bremse_merkmale,
                    alte_lade_bremse),
    "entlade_bremse": (_const.CONF_ENTLADE_BREMSE_STUFE, _const.STUFE_AUS, ENTLADE_BREMSE_BLUEPRINTS,
                       entlade_bremse_merkmale, alte_entlade_bremse),
    "lade_grenze": (_const.CONF_LADE_GRENZE_STUFE, _const.STUFE_AUS, LADE_GRENZE_BLUEPRINTS, lade_grenze_merkmale,
                    alte_lade_grenze),
    "vollladen": (_const.CONF_VOLLLADEN_STUFE, _const.STUFE_AUS, VOLLLADEN_BLUEPRINTS, vollladen_merkmale, alte_vollladen),
    "sanft": (_const.CONF_SANFT_STUFE, _const.STUFE_AUS, SANFT_BLUEPRINTS, sanft_merkmale, alte_sanft),
    "zeitplan": (_const.CONF_ZEITPLAN_STUFE, _const.STUFE_AUS, ZEITPLAN_BLUEPRINTS, zeitplan_merkmale, alte_zeitplan),
    "netzziel": (_const.CONF_NETZZIEL_STUFE, _const.STUFE_AUS, NETZZIEL_BLUEPRINTS, netzziel_merkmale, alte_netzziel),
    "lastspitzen": (_const.CONF_LASTSPITZEN_STUFE, _const.STUFE_AUS, LASTSPITZEN_BLUEPRINTS, lastspitzen_merkmale,
                    alte_lastspitzen),
    "spitzen_modbus": (_const.CONF_SPITZEN_MODBUS_STUFE, _const.STUFE_AUS, SPITZEN_MODBUS_BLUEPRINTS, None, alte_spitzen_modbus),
    "reserve": (_const.CONF_RESERVE_STUFE, _const.STUFE_AUS, RESERVE_BLUEPRINTS, reserve_merkmale, alte_reserve),
    "winter": (_const.CONF_WINTER_STUFE, _const.STUFE_AUS, WINTER_BLUEPRINTS, winter_merkmale, alte_winter),
    "kalib": (_const.CONF_KALIB_STUFE, _const.STUFE_AUS, KALIB_BLUEPRINTS, kalib_merkmale, alte_kalib),
    "ausgleich": (_const.CONF_AUSGLEICH_STUFE, _const.STUFE_AUS, AUSGLEICH_BLUEPRINTS, ausgleich_merkmale, alte_ausgleich),
    "knoepfe": (_const.CONF_KNOEPFE_STUFE, _const.STUFE_AUS, KNOEPFE_BLUEPRINTS, None, _ohne_optionen(alte_knoepfe)),
    "woche": (_const.CONF_WOCHE_STUFE, _const.STUFE_AUS, WOCHE_BLUEPRINTS, woche_merkmale, alte_wochenbericht),
}
ALLE_BLUEPRINTS = frozenset(n for (_s, _v, namen, _m, _a) in _AUFRAEUM.values() for n in namen)


def _bp_pfad(ent: Any) -> str:
    """Blueprint-Pfad einer Automation. Ist die Datei schon weg, ist die Automation „nicht verfügbar“: dann nennt 2026.12
    den Pfad noch (``referenced_blueprint``), 2024.11 nicht – dort steht er nur in ``raw_config``."""
    pfad = getattr(ent, "referenced_blueprint", None)
    if not pfad:
        roh = getattr(ent, "raw_config", None)
        ub = roh.get("use_blueprint") if isinstance(roh, dict) else None
        pfad = ub.get("path") if isinstance(ub, dict) else None
    return str(pfad or "")


def blueprint_dateien(wurzel: str) -> list[str]:
    """Blueprint-Dateien von 1.x unter ``wurzel`` (blueprints/automation), als Pfad wie in den Automationen. Liest die
    Platte – nur im Executor aufrufen."""
    from pathlib import Path  # noqa: PLC0415

    p = Path(wurzel)
    if not p.is_dir():
        return []
    return sorted(f.relative_to(p).as_posix() for f in p.rglob("*.yaml") if f.name in ALLE_BLUEPRINTS)


def _gleich(a: Any, b: Any) -> bool:
    """Gleicher Wert im Dialog wie in der alten Automation (Zahlen als Zahl, Texte ohne Rand)."""
    zahl = (int, float)
    if isinstance(a, zahl) and isinstance(b, zahl) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) < 1e-9
    return str(a).strip() == str(b).strip()


_ENTITAET = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z0-9_]+$")


def _texte(x: Any) -> set[str]:
    """Alle Texte in einem Wert (auch in Listen und Abschnitten)."""
    if isinstance(x, str):
        return {x.strip()}
    if isinstance(x, dict):
        return set().union(*(_texte(v) for v in x.values())) if x else set()
    if isinstance(x, (list, tuple)):
        return set().union(*(_texte(v) for v in x)) if x else set()
    return set()


def _bekannt(options: dict[str, Any], gemerkt: Any) -> set[str]:
    """Was in 2.0 irgendwo als Entität eingetragen ist: Optionen, beim Umzug Gemerktes, Vorgaben aller Rollen, Kennzahlen."""
    bekannt = _texte(dict(options))
    if isinstance(gemerkt, dict):
        bekannt |= _texte(gemerkt)
    for name, wert in vars(_const).items():
        if name.endswith("_ROLLEN") and isinstance(wert, dict):
            bekannt |= {t[1].strip() for t in wert.values() if isinstance(t, tuple) and len(t) > 1 and isinstance(t[1], str)}
    return bekannt | {str(v) for v in KENNZAHL_IDS.values()}


def _fremd(eingaben: dict[str, Any], bekannt: set[str]) -> tuple[str, ...]:
    """Entitäten aus den Eingaben (Text oder Liste von Texten, keine Aktionen), die in 2.0 nirgends eingetragen sind."""
    ids: set[str] = set()
    for wert in eingaben.values():
        for t in ([wert] if isinstance(wert, str) else wert if isinstance(wert, list) else []):
            if isinstance(t, str) and _ENTITAET.match(t.strip()):
                ids.add(t.strip())
    return tuple(sorted(ids - bekannt))


def _eingaben_urteil(hass: HomeAssistant, art: str, options: dict[str, Any], gemerkt: Any,
                     ent: Any) -> tuple[str, tuple[str, ...]]:
    """Was geschähe mit den Eingaben der EINZIGEN alten Blueprint-Automation einer Funktion, wenn man sie löscht.

    Die Dialoge nehmen jeden Wert so: eigene Option → alte Automation (nur wenn es genau eine lesbare gibt) → beim Umzug
    Gemerktes → Vorgabe. Also je Wert der alten Automation: steht er schon so in den Optionen oder (ohne Option) im
    Gemerkten, geht nichts verloren; fehlt er nur, zeigt ihn der Dialog und Speichern übernimmt ihn; steht in den Optionen
    etwas anderes, übernimmt Speichern nichts. Die Warnungen lesen alte Automationen im Dialog nie (nur der Umzug).
    Eigener Ladestand (SOC_WIE_STEUERUNG): Ist der Dialog schon einmal gespeichert, zählt ohne Option der der Steuerung.
    Eingaben ohne Feld im Dialog der Funktion (Rollen anderer Dialoge, z. B. die Notstromreserve im Zeitplan) zählen
    als Entität: Steht sie in 2.0 nirgends (Optionen, Gemerktes, Vorgaben), heißt es „selbst prüfen“ (FREMD). Aktionen
    und Zahlen ohne Feld vergleicht das nicht. Gibt (Urteil, fremde Entitäten) zurück."""
    from . import aufraeumen as AR  # noqa: PLC0415

    if not getattr(ent, "referenced_blueprint", None) or not _lesbar(ent):
        return AR.UNLESBAR, ()  # „nicht verfügbar“ (Blueprint-Datei weg) – der Dialog findet ihre Eingaben nicht
    warnung = art in ("zell", "frueh")
    if warnung:
        jetzt = warn_optionen({ZELL if art == "zell" else FRUEH: [(ent.entity_id, _eingaben(ent))]})[0]
        merk: dict[str, Any] = {}
    else:
        jetzt = _ohne_stufen(UMZUG_VORGABEN[art](hass))
        alt = gemerkt.get(art) if isinstance(gemerkt, dict) else None
        merk = _ohne_stufen(alt) if isinstance(alt, dict) else {}
    anders = fehlt = False
    for k, v in jetzt.items():
        if k in options:
            anders = anders or not _gleich(options[k], v)
        elif k in SOC_WIE_STEUERUNG and _schon_gespeichert(art, options):  # keiner gespeichert = der der Steuerung
            anders = anders or not _gleich(v, options.get("st_soc") or STEUER_ROLLEN["st_soc"][1])
        elif k in SOC_WIE_STEUERUNG and _gleich(v, options.get("st_soc")) and _gleich(merk.get(k, v), v):
            continue  # leer heißt dasselbe, der Dialog speichert es nicht (und zeigt ohne die alte keinen anderen)
        elif k not in merk or not _gleich(merk[k], v):
            fehlt = True
    if anders or (fehlt and warnung):
        return AR.ANDERS, ()
    if fehlt:
        return AR.SPEICHERN, ()
    fremd = _fremd(_eingaben(ent), _bekannt(options, gemerkt) | _texte(jetzt))
    return (AR.FREMD, fremd) if fremd else (AR.WEG, ())


@callback
def aufraeum_daten(hass: HomeAssistant, options: dict[str, Any], gemerkt: Any,
                   dateien: list[str]) -> tuple[list[Any], list[Any]]:
    """(Funktionen, Dateien) für ``aufraeumen.text``. Ändert nichts, nie eine Ausnahme (dann „nicht prüfbar“)."""
    from . import aufraeumen as AR  # noqa: PLC0415

    funktionen: list[Any] = []
    try:
        from homeassistant.components.automation import automations_with_entity, blueprint_in_automation  # noqa: PLC0415
        ents = {ent.entity_id: ent for ent in _automationen(hass)}
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Aufräum-Liste: Automationen nicht lesbar", exc_info=True)
        ents = None
    for art, (stufe_opt, stufe_vorgabe, namen, merkmale, alte) in _AUFRAEUM.items():
        stufe = str(options.get(stufe_opt) or stufe_vorgabe)
        doppelt = art in ("zell", "frueh")
        try:
            if ents is None:
                raise RuntimeError("Automationen nicht lesbar")
            bp = sorted(e for e, ent in ents.items() if PurePosixPath(_bp_pfad(ent)).name in namen)
            hand: set[str] = set()
            for m in (merkmale(options) if merkmale else ()):
                hand.update(e for e in automations_with_entity(hass, m) if blueprint_in_automation(hass, e) is None)
            hand -= set(bp)
            zeilen = []
            for e in [*bp, *sorted(hand)]:
                st = hass.states.get(e)
                zeilen.append(AR.Alte(e, st.name if st is not None else e, st.state if st is not None else "unknown",
                                      e in bp))
            sperre = alte(hass, options)
            an = sorted(a.entity_id for a in zeilen if a.zustand == "on")
            if sperre is None or sorted(sperre) != an:
                _LOGGER.warning("Aufräum-Liste „%s“: an %s, die Sperre sieht %s – nicht prüfbar", art, an, sperre)
                funktionen.append(AR.Funktion(art, stufe, None, doppelt))
                continue
            if len(bp) == 1:
                eingaben = {bp[0]: _eingaben_urteil(hass, art, options, gemerkt, ents[bp[0]])}
            else:  # mehrere: der Dialog liest keine davon
                eingaben = {e: (AR.MEHRERE, ()) for e in bp}
            zeilen = [AR.Alte(a.entity_id, a.name, a.zustand, a.blueprint, *eingaben.get(a.entity_id, (AR.UNLESBAR, ())))
                      for a in zeilen]
            funktionen.append(AR.Funktion(art, stufe, tuple(zeilen), doppelt))
        except Exception:  # noqa: BLE001 – die Liste darf nie scheitern
            _LOGGER.warning("Aufräum-Liste „%s“ nicht prüfbar", art, exc_info=True)
            funktionen.append(AR.Funktion(art, stufe, None, doppelt))
    liste = []
    for pfad in dateien:
        benutzt = sum(1 for ent in (ents or {}).values() if _bp_pfad(ent) == pfad) if ents is not None else 1
        liste.append(AR.Datei(pfad, benutzt))
    return funktionen, liste
