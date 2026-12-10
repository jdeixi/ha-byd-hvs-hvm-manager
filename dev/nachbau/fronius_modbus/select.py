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
        self.z.schreiben("steuermodus", option)
        self.z.modus = option
        self.async_write_ha_state()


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
