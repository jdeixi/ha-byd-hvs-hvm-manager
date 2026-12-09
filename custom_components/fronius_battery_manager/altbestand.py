"""Altbestand aus 1.x erkennen (Z-038 im Backlog 2.0): die Warn-Automationen aus den Blueprints von 1.x.

Ändert und löscht nichts. Nur gelesen wird:

- **Beim Umzug** (Dialog „Von 1.x übernehmen“): die Eingaben der Blueprint-Automationen „Zellwarnung“ und
  „Frühwarnung“ (gleiche Namen wie die Felder in 2.0, siehe ``ZELL_OPTIONEN``/``FRUEH_OPTIONEN``) werden zu Vorgaben
  der Warnungen in 2.0. Nur, wenn es je Warnung genau eine solche Automation gibt; Werte außerhalb der Grenzen des
  Formulars bleiben weg. „Wohin“ und „Link“ nur, wenn alle gefundenen dasselbe sagen. Meldet eine Automation in HA und
  an genau einen Dienst notify.<…>, gilt der Dienst (2.0 kennt nur ein Ziel). Die Stufe bleibt „Nur
  beobachten“: auf „Aktiv“ stellt der Nutzer selbst, wenn er die alten ausschaltet (sonst kommt jede Meldung doppelt).
- Handgeschriebene Automationen (ohne Blueprint) werden für die Übernahme nicht ausgewertet.
- **Doppelt** (``alte_warnungen``, für den Hinweis unter „Reparaturen“): eingeschaltete Automationen aus einem der
  beiden Warn-Blueprints, dazu für die Zellwarnung alle **ohne Blueprint**, die laut HA die Kennzahl-Sensoren „tiefste
  Zellspannung“ oder „Zellen-Spreizung“ lesen (so findet HA auch eine handgeschriebene). Automationen aus anderen
  Blueprints (z. B. der Steuerung) zählen nie mit, auch wenn sie dieselben Sensoren lesen. Eine handgeschriebene Frühwarnung, die ihre
  Sensoren nur als Text in ``variables`` hat, findet HA so nicht (gemessen auf 2024.11.3 und 2026.12.0).
"""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Any

from homeassistant.core import HomeAssistant, callback

from .const import (CONF_WARN_LINK, CONF_WARN_ZIEL, FRUEH_OPTIONEN, KENNZAHL_IDS, WARN_SEITENLEISTE, WARN_ZAHLEN,
                    ZELL_OPTIONEN)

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


@callback
def warn_automationen(hass: HomeAssistant) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """{Warnung: [(entity_id, Eingaben)]} aller geladenen Automationen aus den beiden Warn-Blueprints von 1.x.

    Erkannt über ``referenced_blueprint`` (dasselbe liefert das öffentliche ``blueprint_in_automation``)."""
    gefunden: dict[str, list[tuple[str, dict[str, Any]]]] = {ZELL: [], FRUEH: []}
    komponente = hass.data.get("automation")  # EntityComponent der Automationen (DATA_COMPONENT, in beiden Fassungen)
    for ent in list(getattr(komponente, "entities", None) or []):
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

