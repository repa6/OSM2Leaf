"""Panel „Leafmod” w pasku bocznym: logi z auta, wysyłki, raport przejazdów, alerty i 12 V."""
from __future__ import annotations

import os

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, URL_PANEL_JS

PLIK = os.path.join(os.path.dirname(__file__), "frontend", "leafmod-panel.js")


async def zarejestruj(hass: HomeAssistant) -> None:
    d = hass.data.setdefault(DOMAIN, {})
    if d.get("panel"):
        return
    d["panel"] = True
    if not d.get("statyczne"):
        d["statyczne"] = True
        await hass.http.async_register_static_paths([StaticPathConfig(URL_PANEL_JS, os.path.dirname(PLIK), False)])
    wersja = int(await hass.async_add_executor_job(os.path.getmtime, PLIK))
    await panel_custom.async_register_panel(
        hass, webcomponent_name="leafmod-panel", frontend_url_path="leafmod", sidebar_title="Leafmod",
        sidebar_icon="mdi:car-electric", module_url=f"{URL_PANEL_JS}/leafmod-panel.js?v={wersja}",
        require_admin=False, config={})


def usun(hass: HomeAssistant) -> None:
    d = hass.data.get(DOMAIN, {})
    if d.pop("panel", None):
        frontend.async_remove_panel(hass, "leafmod")
