"""Sensory: ile alertów czeka na auto i kiedy auto ostatnio pytało."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import DOMAIN, SYGNAL


async def async_setup_platform(hass: HomeAssistant, config, add, discovery_info=None) -> None:
    if discovery_info is None:
        return
    a = hass.data[DOMAIN]
    add([Aktywne(a), OstatnieOdpytanie(a)])


class _Baza(SensorEntity):
    _attr_should_poll = False

    def __init__(self, a) -> None:
        self._a = a

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SYGNAL, self.async_write_ha_state))


class Aktywne(_Baza):
    _attr_name = "Leaf alerty aktywne"
    _attr_unique_id = "leaf_alerty_aktywne"
    _attr_icon = "mdi:message-alert"
    _attr_native_unit_of_measurement = "szt."

    @property
    def native_value(self) -> int:
        return len(self._a.aktywne)

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "czekaja": [{"id": x["id"], "tytul": x["tytul"], "poziom": x["poziom"]} for x in self._a.aktywne.values()],
            "doreczone": [{"id": d["id"], "tytul": d["tytul"],
                           "pokazany": datetime.fromtimestamp(d["pokazany"], timezone.utc).isoformat()}
                          for d in self._a.doreczone[-10:]],
        }


class OstatnieOdpytanie(_Baza):
    _attr_name = "Leaf alerty ostatnie odpytanie"
    _attr_unique_id = "leaf_alerty_ostatnie_odpytanie"
    _attr_icon = "mdi:car-connected"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self):
        t = self._a.ostatnie_odpytanie
        return datetime.fromtimestamp(t, timezone.utc) if t else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"odpytan_od_startu_ha": self._a.odpytan}
