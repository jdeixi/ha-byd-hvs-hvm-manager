"""Ein Schritt, keine Fragen. Jeder weitere Eintrag ist eine weitere Anlage."""

from homeassistant.config_entries import ConfigFlow


class NachbauFlow(ConfigFlow, domain="fronius"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        n = len(self._async_current_entries()) + 1
        return self.async_create_entry(title=f"SolarNet {n}", data={"nr": n})
