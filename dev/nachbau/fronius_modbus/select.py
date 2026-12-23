import asyncio

from homeassistant.components.select import SelectEntity

from . import DOMAIN, OPTIONEN


async def async_setup_platform(hass, config, add, discovery_info=None):
    z = hass.data[DOMAIN]
    es = [Steuermodus(z), Optimierung(z)]
    z.entitaeten.extend(es)
    add(es)


class Steuermodus(SelectEntity):
    _attr_name = "Nachbau WR Speicher-Steuermodus"
    _attr_unique_id = "nachbau_wr_steuermodus"
    _attr_options = OPTIONEN
    _attr_should_poll = False

    def __init__(self, z) -> None:
        self.z = z

    @property
    def available(self) -> bool:
        return not self.z.weg

    @property
    def current_option(self):
        return self.z.modus

    async def async_select_option(self, option: str) -> None:
        sek = self.z.verzoegern.get("steuermodus", 0)
        if not sek:
            return self._stellen(option)
        async with self.z.bus:  # ein Befehl nach dem anderen, wie am echten Wechselrichter
            await asyncio.sleep(sek)
            self._stellen(option)

    def _stellen(self, option: str) -> None:
        self.z.schreiben("steuermodus", option)
        self.z.modus = option
        self.z.modus_gewaehlt(str(option))
        self.z.aktualisieren() if self.z.pv_echt else self.async_write_ha_state()
        rf = self.z.rueckfall
        if rf and str(option) != str(rf.get("wert")):  # B-073: ein zweites Programm stellt zurück
            from homeassistant.core import callback  # noqa: PLC0415
            from homeassistant.helpers.event import async_call_later  # noqa: PLC0415

            @callback
            def zurueck(_jetzt) -> None:  # im Event-Loop
                self.z.modus = str(rf.get("wert"))
                self.async_write_ha_state()

            async_call_later(self.hass, float(rf.get("nach", 9)), zurueck)


class Optimierung(SelectEntity):
    """Eigenverbrauchs-Optimierung (fronius_modbus mit Web-Zugang)."""

    _attr_name = "Nachbau WR Eigenverbrauchs-Optimierung"
    _attr_unique_id = "nachbau_wr_eigenverbrauchs_optimierung"
    _attr_options = ["auto", "manual"]
    _attr_should_poll = False

    def __init__(self, z) -> None:
        self.z = z

    @property
    def available(self) -> bool:
        return not self.z.weg

    @property
    def current_option(self):
        return self.z.optimierung

    async def async_select_option(self, option: str) -> None:
        if self.z.web_schreiben("optimierung", option):
            self.z.optimierung_setzen(option)
        self.z.aktualisieren()
