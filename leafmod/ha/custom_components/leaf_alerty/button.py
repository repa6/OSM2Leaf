"""Przycisk testowego alertu: wrzuca alert, który auto pokaże przy najbliższym odpytaniu."""
from __future__ import annotations

from datetime import datetime

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant

from . import DOMAIN


async def async_setup_platform(hass: HomeAssistant, config, add, discovery_info=None) -> None:
    if discovery_info is None:
        return
    add([TestowyAlert(hass.data[DOMAIN])])


class TestowyAlert(ButtonEntity):
    _attr_name = "Leaf testowy alert"
    _attr_unique_id = "leaf_testowy_alert"
    _attr_icon = "mdi:message-flash"

    def __init__(self, a) -> None:
        self._a = a

    async def async_press(self) -> None:
        self._a.dodaj({
            "id": "test" + datetime.now().strftime("%H%M%S"),
            "tytul": "Test alertu",
            "tekst": "Alert testowy z Home Assistanta, " + datetime.now().strftime("%H:%M"),
            "poziom": "uwaga", "waznosc_min": 15, "sekundy": 12,
        })
