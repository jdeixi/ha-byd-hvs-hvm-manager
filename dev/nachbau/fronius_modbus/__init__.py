"""Nachbau von fronius_modbus für den Wegwerf-HA 2.0 (nur Tests, nie in einem echten HA).

In configuration.yaml: ``fronius_modbus:``. Legt an (Plattform fronius_modbus, also auch im Filter „integration:
fronius_modbus“ der Dialoge zu finden):

- ``select.nachbau_wr_speicher_steuermodus`` – Optionen wie fronius_modbus (auto, charge_from_grid, …)
- ``number.nachbau_wr_netz_ladeleistung``, ``number.nachbau_wr_netz_entladeleistung``, ``number.nachbau_wr_notstromreserve``,
  ``number.nachbau_wr_pv_ladegrenze`` (Lade-Bremse; Vorgabe 12800 W)
- ``sensor.nachbau_wr_ladestand``

Aktion ``fronius_modbus.nachbau_setzen`` (alles optional):
  fehler: true  → jedes Schreiben scheitert mit „Writing to the inverter failed: ModbusConnectionError“ (wie 01.12.)
  weg: true     → alle Entitäten nicht verfügbar (HA überspringt dann Aufrufe ohne Fehler)
  soc: 42.5     → Ladestand
  modus: "auto" → Steuermodus von außen (kein Schreiben, z. B. der Wechselrichter fällt selbst zurück)
Jeder gelungene Schreibvorgang steht in ``sensor.nachbau_wr_schreiben`` (Zustand = Anzahl, Attribut ``liste``).
"""

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.discovery import async_load_platform

DOMAIN = "fronius_modbus"
OPTIONEN = ["auto", "pv_charge_limit", "discharge_limit", "charge_and_discharge_limit", "charge_from_grid",
            "discharge_to_grid", "block_discharging", "block_charging"]


class Zustand:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.fehler = False
        self.weg = False
        self.soc = 50.0
        self.modus = "auto"
        self.zahlen = {"netz_ladeleistung": 0.0, "netz_entladeleistung": 0.0, "notstromreserve": 5.0, "pv_ladegrenze": 12800.0}
        self.liste: list = []
        self.entitaeten: list = []

    def schreiben(self, was: str, wert) -> None:
        from homeassistant.exceptions import HomeAssistantError  # noqa: PLC0415
        if self.fehler:
            raise HomeAssistantError("Writing to the inverter failed: ModbusConnectionError")
        self.liste.append([was, wert])
        self.hass.states.async_set("sensor.nachbau_wr_schreiben", str(len(self.liste)), {"liste": list(self.liste)})

    def aktualisieren(self) -> None:
        for e in self.entitaeten:
            e.async_write_ha_state()


async def async_setup(hass: HomeAssistant, config) -> bool:
    z = hass.data[DOMAIN] = Zustand(hass)
    hass.states.async_set("sensor.nachbau_wr_schreiben", "0", {"liste": []})

    async def setzen(call: ServiceCall) -> None:
        d = call.data
        if "fehler" in d:
            z.fehler = bool(d["fehler"])
        if "weg" in d:
            z.weg = bool(d["weg"])
        if "soc" in d:
            z.soc = float(d["soc"])
        if "modus" in d:
            z.modus = str(d["modus"])
        if d.get("liste_leeren"):
            z.liste.clear()
            hass.states.async_set("sensor.nachbau_wr_schreiben", "0", {"liste": []})
        z.aktualisieren()

    hass.services.async_register(DOMAIN, "nachbau_setzen", setzen)
    for plattform in ("select", "number", "sensor"):
        hass.async_create_task(async_load_platform(hass, plattform, DOMAIN, {}, config))
    return True
