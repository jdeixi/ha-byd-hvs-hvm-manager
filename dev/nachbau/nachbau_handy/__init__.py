"""Test-Handy für den Wegwerf-HA 2.0: Aktion notify.mobile_app_testhandy merkt sich jede Meldung.

In configuration.yaml: ``nachbau_handy:``. Die Meldungen stehen in sensor.nachbau_handy (Zustand = Anzahl, Attribut
meldungen = Liste {title, message, data}). Leeren: nachbau_handy.leeren; Handy weg/da: nachbau_handy.abmelden/anmelden.
"""

from homeassistant.core import HomeAssistant, ServiceCall

DOMAIN = "nachbau_handy"


async def async_setup(hass: HomeAssistant, config) -> bool:
    meldungen: list = []

    def schreiben() -> None:
        hass.states.async_set("sensor.nachbau_handy", str(len(meldungen)), {"meldungen": list(meldungen)})

    async def senden(call: ServiceCall) -> None:
        meldungen.append({k: call.data.get(k) for k in ("title", "message", "data")})
        schreiben()

    async def leeren(call: ServiceCall) -> None:
        meldungen.clear()
        schreiben()

    async def abmelden(call: ServiceCall) -> None:  # Handy weg (App abgemeldet)
        hass.services.async_remove("notify", "mobile_app_testhandy")

    async def anmelden(call: ServiceCall) -> None:
        hass.services.async_register("notify", "mobile_app_testhandy", senden)

    hass.services.async_register("notify", "mobile_app_testhandy", senden)
    hass.services.async_register(DOMAIN, "leeren", leeren)
    hass.services.async_register(DOMAIN, "abmelden", abmelden)
    hass.services.async_register(DOMAIN, "anmelden", anmelden)
    schreiben()
    return True
