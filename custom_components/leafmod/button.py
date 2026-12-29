"""Przycisk testowego alertu: wrzuca alert, który auto pokaże przy najbliższym odpytaniu."""
from __future__ import annotations

from datetime import datetime

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import slugify

from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry, add) -> None:
    hub = entry.runtime_data
    urz = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
    b = [TestowyAlert(hub.alerty), Analizuj(hub.logi)]
    for e in b:
        e._attr_device_info = urz
        e.entity_id = f"button.{slugify(e._attr_name)}"
    add(b)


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


class Analizuj(ButtonEntity):
    """Przelicza raport przejazdów z logów, które już są w HA (np. po zmianie Wh/GID)."""
    _attr_name = "Leaf przelicz przejazdy"
    _attr_unique_id = "leafmod_przelicz_przejazdy"
    _attr_icon = "mdi:chart-timeline-variant"

    def __init__(self, lg) -> None:
        self._lg = lg

    async def async_press(self) -> None:
        await self._lg.analizuj()
