"""Reparaturen mit Knopf: „alte Fassung entfernen“ nach dem Umstieg vom alten Namen (Z-067) und „Namen zurückholen“ (Z-199,
siehe ``namen.py``).

Bis 2.0.0b10 hieß 2.0 „Fronius Battery Manager“ (``fronius_battery_manager``). Ein Update über den Marketplace legt die
neue Fassung in einen neuen Ordner; der alte Ordner und der (nach dem Umstieg ausgeschaltete) alte Eintrag bleiben
liegen. Der Hinweis erscheint, solange davon noch etwas da ist und diese Fassung läuft. Mit Bestätigung räumt er weg:

- den alten Eintrag (HA entfernt dabei nur, was noch an ihm hängt: Entitäten und Gerät sind schon umgezogen),
- den Ordner ``custom_components/fronius_battery_manager``, aber nur, wenn seine ``manifest.json`` genau die alte Fassung
  ist (Domain ``fronius_battery_manager`` und Adresse des alten Repositorys). Sonst bleibt er, und der Text sagt es.

Nichts davon passiert, bevor diese Fassung übernommen hat: Der Hinweis entsteht erst nach ``umzug.async_ausfuehren``.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import shutil
from typing import Any

import voluptuous as vol

from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from . import namen
from .const import ALT_DOMAIN, ALT_REPO, DOMAIN

_LOGGER = logging.getLogger(__name__)
ISSUE = "alt2_entfernen"


def _ordner(hass: HomeAssistant) -> Path:
    return Path(hass.config.path("custom_components", ALT_DOMAIN))


def _ordner_ist_alt(ordner: Path) -> bool | None:
    """None = kein Ordner; True = genau die alte Fassung; False = etwas anderes (bleibt unangetastet)."""
    if not ordner.is_dir():
        return None
    try:
        m = json.loads((ordner / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (isinstance(m, dict) and m.get("domain") == ALT_DOMAIN
            and f"/{ALT_REPO}" in str(m.get("documentation") or ""))


def _ordner_loeschen(ordner: Path) -> bool:
    if _ordner_ist_alt(ordner) is not True:
        return False
    shutil.rmtree(ordner)
    return True


async def async_pruefen(hass: HomeAssistant) -> None:
    """Hinweis anlegen, solange der alte Eintrag oder der alte Ordner da ist; sonst entfernen."""
    eintraege = hass.config_entries.async_entries(ALT_DOMAIN)
    ordner = await hass.async_add_executor_job(_ordner_ist_alt, _ordner(hass))
    if not eintraege and ordner is not True:  # ein fremder Ordner gleichen Namens bleibt, ohne Hinweis
        ir.async_delete_issue(hass, DOMAIN, ISSUE)
        return
    ir.async_create_issue(hass, DOMAIN, ISSUE, is_fixable=True, is_persistent=False,
                          severity=ir.IssueSeverity.WARNING, translation_key=ISSUE)


class AltEntfernen(RepairsFlow):
    """Bestätigen, dann alten Eintrag und alten Ordner entfernen."""

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        hass = self.hass
        if user_input is None:
            ordner = await hass.async_add_executor_job(_ordner_ist_alt, _ordner(hass))
            return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}), description_placeholders={
                "eintraege": str(len(hass.config_entries.async_entries(ALT_DOMAIN))),
                "ordner": f"custom_components/{ALT_DOMAIN}" if ordner else "–"})
        for alt in hass.config_entries.async_entries(ALT_DOMAIN):
            if not alt.disabled_by:
                return self.async_abort(reason="alt2_laeuft")  # wieder eingeschaltet: nichts löschen
        entfernt = 0
        for alt in hass.config_entries.async_entries(ALT_DOMAIN):
            await hass.config_entries.async_remove(alt.entry_id)
            entfernt += 1
        geloescht = await hass.async_add_executor_job(_ordner_loeschen, _ordner(hass))
        rest = await hass.async_add_executor_job(_ordner_ist_alt, _ordner(hass))
        _LOGGER.info("Alte Fassung (%s): %s Eintrag/Einträge entfernt, Ordner %s", ALT_DOMAIN, entfernt,
                     "gelöscht" if geloescht else ("bleibt (nicht die alte Fassung)" if rest is False else "war nicht da"))
        await async_pruefen(hass)
        if rest is False:
            return self.async_abort(reason="ordner_fremd")
        return self.async_create_entry(data={})


class NamenZurueck(RepairsFlow):
    """Home Assistant hat die Sensoren umbenannt: die Namen von vorher zurückholen oder die neuen behalten."""

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        anders = namen.umbenannte(self.hass, entry) if entry else []
        if not anders:
            ir.async_delete_issue(self.hass, DOMAIN, namen.ISSUE)
            return self.async_abort(reason="nichts_umbenannt")
        return self.async_show_menu(step_id="init", menu_options=["zurueck", "behalten"], description_placeholders={
            "anzahl": str(len(anders)), "liste": _namen(anders)})

    async def async_step_zurueck(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        if entry := self.hass.config_entries.async_get_entry(self._entry_id):
            if rest := namen.async_zurueckholen(self.hass, entry):
                return self.async_abort(reason="name_belegt", description_placeholders={"liste": _namen(rest)})
        return self.async_create_entry(data={})

    async def async_step_behalten(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        if entry := self.hass.config_entries.async_get_entry(self._entry_id):
            namen.async_behalten(self.hass, entry)
        return self.async_create_entry(data={})


def _namen(paare: list[tuple[str, str]]) -> str:
    return "\n".join(f"- `{jetzt}` → `{alt}`" for jetzt, alt in paare)


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    """Von HA aufgerufen, wenn der Nutzer unter „Reparaturen“ auf den Hinweis klickt."""
    if issue_id == namen.ISSUE:
        return NamenZurueck(str((data or {}).get("entry_id")))
    return AltEntfernen()
