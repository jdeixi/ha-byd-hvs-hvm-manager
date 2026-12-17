"""Nachbau SMA-Wechselrichter für das Wegwerf-HA (Z-069): Modbus-TCP-Server auf 127.0.0.1:5502 im Container.

``sma_wr:`` in configuration.yaml startet ihn. Aktionen:
- ``sma_wr.setzen``: ``werte`` {Register: Rohwert}, ``weg`` [Register], ``versatz``, ``geraet``, ``stumm``, ``nur_04``,
  ``still`` [Register ohne Antwort]
- ``sma_wr.zustand`` (mit Antwort): Anfragen je Funktion, Zahl der Schreib-Anfragen, Verbindungen
- ``sma_wr.zuruecksetzen``: Vorgabewerte, Zähler auf 0
Nur Testwerte. Schreib-Anfragen werden nie ausgeführt, nur gezählt.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .server import Nachbau, vorgaben

DOMAIN = "sma_wr"
PORT = 5502


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    nb = Nachbau()
    await nb.start("127.0.0.1", PORT)
    hass.data[DOMAIN] = nb

    async def setzen(call: ServiceCall) -> None:
        for k, v in (call.data.get("werte") or {}).items():
            nb.werte[int(k)] = int(v) & 0xFFFFFFFF
        for k in call.data.get("weg") or []:
            nb.werte.pop(int(k), None)
        if "versatz" in call.data:
            nb.versatz = int(call.data["versatz"])
        if "geraet" in call.data:
            nb.geraet = int(call.data["geraet"])
        if "stumm" in call.data:
            nb.stumm = bool(call.data["stumm"])
        if "nur_04" in call.data:
            nb.nur_04 = {int(x) for x in call.data["nur_04"]}
        if "still" in call.data:
            nb.still = {int(x) for x in call.data["still"]}

    async def zustand(call: ServiceCall) -> dict:
        return nb.zustand()

    async def zuruecksetzen(call: ServiceCall) -> None:
        nb.werte = vorgaben()
        nb.versatz, nb.geraet, nb.stumm, nb.nur_04, nb.still = 0, 3, False, set(), set()
        nb.anfragen, nb.schreiben, nb.verbindungen, nb.hoechstens_offen = {}, [], 0, nb.offen

    hass.services.async_register(DOMAIN, "setzen", setzen)
    hass.services.async_register(DOMAIN, "zustand", zustand, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "zuruecksetzen", zuruecksetzen)
    return True
