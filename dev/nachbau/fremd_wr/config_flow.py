"""Ein Schritt, keine Fragen."""

from homeassistant.config_entries import ConfigFlow


class NachbauFlow(ConfigFlow, domain="fremd_wr"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id("nachbau")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title="Nachbau fremder Wechselrichter", data={})
