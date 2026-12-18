"""Nachbau Sungrow SH-RT für das Wegwerf-HA (Z-072): Modbus-TCP-Server auf 127.0.0.1:7502 im Container.

``sungrow_wr:`` in configuration.yaml startet ihn. Aktionen:
- ``sungrow_wr.setzen``: ``eingang`` / ``halte`` {Adresse: [Typ, Wert]}, ``weg`` [Adresse] (aus beiden Tabellen),
  ``abcd``, ``geraet``, ``stumm``, ``still`` [Adressen ohne Antwort]
- ``sungrow_wr.zustand`` (mit Antwort): Anfragen je Funktion, Schreib-Anfragen, Seriennummer-Anfragen, falsche Funktion,
  Verbindungen
- ``sungrow_wr.zuruecksetzen``: Vorgabewerte, Zähler auf 0
Nur Testwerte. Schreib-Anfragen werden nie ausgeführt, nur gezählt.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .server import Nachbau, vorgaben

DOMAIN = "sungrow_wr"
PORT = 7502


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    nb = Nachbau()
    await nb.start("127.0.0.1", PORT)
    hass.data[DOMAIN] = nb

    async def setzen(call: ServiceCall) -> None:
        for tab, ziel in (("eingang", nb.eingang), ("halte", nb.halte)):
            for k, v in (call.data.get(tab) or {}).items():
                ziel[int(k)] = (str(v[0]), v[1])
        for k in call.data.get("weg") or []:
            nb.eingang.pop(int(k), None)
            nb.halte.pop(int(k), None)
        for name in ("abcd", "stumm"):
            if name in call.data:
                setattr(nb, name, bool(call.data[name]))
        if "geraet" in call.data:
            nb.geraet = int(call.data["geraet"])
        if "still" in call.data:
            nb.still = {int(x) for x in call.data["still"]}

    async def zustand(call: ServiceCall) -> dict:
        return nb.zustand()

    async def zuruecksetzen(call: ServiceCall) -> None:
        nb.eingang, nb.halte = vorgaben()
        nb.abcd, nb.geraet, nb.stumm, nb.still = False, 1, False, set()
        nb.anfragen, nb.schreiben, nb.serien, nb.falsch, nb.gelesen = {}, [], 0, 0, []
        nb.verbindungen, nb.hoechstens_offen = 0, nb.offen

    hass.services.async_register(DOMAIN, "setzen", setzen)
    hass.services.async_register(DOMAIN, "zustand", zustand, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "zuruecksetzen", zuruecksetzen)
    return True
