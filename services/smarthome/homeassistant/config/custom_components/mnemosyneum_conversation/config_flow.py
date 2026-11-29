"""Minimal config flow -- no user-provided fields (the Ask API's URL and
shared secret are fixed/bind-mounted, see __init__.py's module docstring),
just a confirmation step so Home Assistant creates the ConfigEntry a
conversation agent registration requires."""
from __future__ import annotations

from homeassistant import config_entries

from .const import DOMAIN


class MnemosyneumConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Mnemosyneum", data={})
        return self.async_show_form(step_id="user")
