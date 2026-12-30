"""Nachbau Kostal Plenticore für das Wegwerf-HA (Z-071): Modbus-TCP-Server auf 127.0.0.1:6502 im Container.

``kostal_wr:`` in configuration.yaml startet ihn. Aktionen:
- ``kostal_wr.setzen``: ``werte`` {Register: [Typ, Wert]}, ``weg`` [Register], ``abcd``, ``g1``, ``alte_fw``, ``geraet``,
  ``stumm``, ``still`` [Register ohne Antwort]; Stufe 4: ``schreiben_erlaubt``, ``wartezeit_s``, ``folgt_nicht``,
  ``ausnahme_schreiben``, ``zeigt_grenze``, ``zeigt_sollwert``, ``stumm_nach``, ``kappt_nach``, ``kappt_noch``; für Teil 2
  des Gerätetests: ``sollwert_nach_sperre``, ``sofort_s``, ``wacht_auf``, ``nach_rueckfall_taub``, ``null_ist_frei``,
  ``laden_hoechstens_w``; ``grenzen_bleiben`` (geschriebene Grenzen stehen auch nach der Wartezeit weiter),
  ``akku_voll`` (nimmt nichts mehr auf)
- ``kostal_wr.zustand`` (mit Antwort): Anfragen je Funktion, Schreib-Anfragen, Lese-Anfragen auf Seriennummern,
  Verbindungen
- ``kostal_wr.zuruecksetzen``: Vorgabewerte, Zähler auf 0
Nur Testwerte. Schreib-Anfragen werden ab Werk nie ausgeführt, nur gezählt (Stufe 4: ``schreiben_erlaubt``).
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .server import Nachbau

DOMAIN = "kostal_wr"
PORT = 6502


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    nb = Nachbau()
    await nb.start("127.0.0.1", PORT)
    hass.data[DOMAIN] = nb

    async def setzen(call: ServiceCall) -> None:
        for k, v in (call.data.get("werte") or {}).items():
            nb.werte[int(k)] = (str(v[0]), v[1])
        for k in call.data.get("weg") or []:
            nb.werte.pop(int(k), None)
        for name in ("abcd", "g1", "alte_fw", "stumm", "schreiben_erlaubt", "folgt_nicht", "zeigt_grenze",
                     "zeigt_sollwert", "wacht_auf", "nach_rueckfall_taub", "null_ist_frei", "grenzen_bleiben",
                     "akku_voll"):
            if name in call.data:
                setattr(nb, name, bool(call.data[name]))
        for name in ("wartezeit_s", "sofort_s", "laden_hoechstens_w", "pause_s"):
            if name in call.data:
                setattr(nb, name, float(call.data[name]))
        if "sollwert_nach_sperre" in call.data:
            nb.sollwert_nach_sperre = str(call.data["sollwert_nach_sperre"])
        if "stumm_nach" in call.data:
            nb.stumm_nach = int(call.data["stumm_nach"] or 0)
        if "kappt_nach" in call.data:
            nb.kappt_nach, nb.kappt_noch = int(call.data["kappt_nach"] or 0), int(call.data.get("kappt_noch", -1))
        if "ausnahme_schreiben" in call.data:
            nb.ausnahme_schreiben = int(call.data["ausnahme_schreiben"] or 0)
        if "geraet" in call.data:
            nb.geraet = int(call.data["geraet"])
        if "still" in call.data:
            nb.still = {int(x) for x in call.data["still"]}

    async def zustand(call: ServiceCall) -> dict:
        return nb.zustand()

    async def zuruecksetzen(call: ServiceCall) -> None:
        nb.zuruecksetzen_werte()
        nb.abcd, nb.g1, nb.alte_fw, nb.geraet, nb.stumm, nb.still = False, False, False, 71, False, set()
        nb.anfragen, nb.schreiben, nb.serien, nb.gelesen = {}, [], 0, []
        nb.verbindungen, nb.hoechstens_offen = 0, nb.offen
        nb.zuruecksetzen_schreiben()

    hass.services.async_register(DOMAIN, "setzen", setzen)
    hass.services.async_register(DOMAIN, "zustand", zustand, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "zuruecksetzen", zuruecksetzen)
    return True
