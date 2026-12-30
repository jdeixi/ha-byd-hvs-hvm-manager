"""Nachbau SMA-Wechselrichter für das Wegwerf-HA (Z-069): Modbus-TCP-Server auf 127.0.0.1:5502 im Container.

``sma_wr:`` in configuration.yaml startet ihn. Aktionen:
- ``sma_wr.setzen``: ``werte`` {Register: Rohwert}, ``weg`` [Register], ``versatz``, ``geraet``, ``stumm``, ``nur_04``,
  ``still`` [Register ohne Antwort]; Stufe 4: ``schreiben_erlaubt``, ``rueckfall_s``, ``geraet_max_w`` und die Schalter
  aus ``server.py``
- ``sma_wr.zustand`` (mit Antwort): Anfragen je Funktion, Zahl der Schreib-Anfragen, Verbindungen
- ``sma_wr.zuruecksetzen``: Vorgabewerte, Zähler auf 0
Nur Testwerte. Schreib-Anfragen werden ab Werk nie ausgeführt, nur gezählt (Stufe 4: ``schreiben_erlaubt``).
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
        for name in ("schreiben_erlaubt", "folgt_nicht", "kein_netzladen", "kein_rueckfall", "offen_ist_null",
                     "zwang_bleibt", "laedt_nach_sperre", "entladen_nur_grenze", "akku_voll"):
            if name in call.data:
                setattr(nb, name, bool(call.data[name]))
        for name in ("rueckfall_s", "geraet_max_w", "stoss_w", "zu_viel_w", "laden_hoechstens_w"):
            if name in call.data:
                setattr(nb, name, float(call.data[name]))
        for name in ("ablehnen_ab", "ausnahme_schreiben", "stumm_nach"):
            if name in call.data:
                setattr(nb, name, int(call.data[name] or 0))
        if "ablehnen" in call.data:
            nb.ablehnen = {int(k): [int(x) for x in v] for k, v in (call.data["ablehnen"] or {}).items()}

    async def zustand(call: ServiceCall) -> dict:
        return nb.zustand()

    async def zuruecksetzen(call: ServiceCall) -> None:
        nb.werte = vorgaben()
        nb.versatz, nb.geraet, nb.stumm, nb.nur_04, nb.still = 0, 3, False, set(), set()
        nb.anfragen, nb.schreiben, nb.verbindungen, nb.hoechstens_offen = {}, [], 0, nb.offen
        nb.zuruecksetzen_schreiben()

    hass.services.async_register(DOMAIN, "setzen", setzen)
    hass.services.async_register(DOMAIN, "zustand", zustand, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "zuruecksetzen", zuruecksetzen)
    return True
