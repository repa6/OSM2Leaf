"""Sensory: ile alertów czeka na auto i kiedy auto ostatnio pytało."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import DOMAIN, SYGNAL


async def async_setup_platform(hass: HomeAssistant, config, add, discovery_info=None) -> None:
    if discovery_info is None:
        return
    a = hass.data[DOMAIN]
    add([Aktywne(a), OstatnieOdpytanie(a), Napiecie12V(a), PrzedReady12V(a), Szczyt12V(a), Stan12V(a)])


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


class _Volt(_Baza):
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "V"
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:car-battery"
    _pole = ""

    @property
    def native_value(self):
        return self._a.aku.get(self._pole)


class Napiecie12V(_Volt):
    """Ostatnie napięcie z auta (aktualizuje się co kilka minut, gdy auto pyta HA)."""
    _attr_name = "Leaf 12V napięcie"
    _attr_unique_id = "leaf_12v_napiecie"
    _pole = "teraz"


class PrzedReady12V(_Volt):
    """Przed READY (zapłon, DC-DC wyłączona) - raz na uruchomienie; jego trend pokazuje starzenie akumulatora."""
    _attr_name = "Leaf 12V przed READY"
    _attr_unique_id = "leaf_12v_przed_ready"
    _pole = "przed_ready"

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "srednia_5": self._a.srednia_startow(5),
            "srednia_poprzednich_5": (round(sum(s["przed_ready"] for s in self._a.starty[-10:-5]) / 5, 2)
                                      if len(self._a.starty) >= 10 else None),
            "starty": [{"czas": datetime.fromtimestamp(s["czas"], timezone.utc).isoformat(),
                        "przed_ready": s["przed_ready"], "szczyt": s["szczyt"]} for s in self._a.starty[-10:]],
        }


class Szczyt12V(_Volt):
    _attr_name = "Leaf 12V szczyt ładowania"
    _attr_unique_id = "leaf_12v_szczyt_ladowania"
    _pole = "szczyt"


class Stan12V(_Baza):
    _attr_name = "Leaf 12V stan"
    _attr_unique_id = "leaf_12v_stan"
    _attr_icon = "mdi:car-battery"

    @property
    def native_value(self):
        return self._a.aku.get("stan")

    @property
    def extra_state_attributes(self) -> dict:
        t = self._a.aku.get("czas")
        return {"alarmy": self._a.aku.get("alarmy", []), "uruchomienie": self._a.aku.get("uruchomienie"),
                "odczyt": datetime.fromtimestamp(t, timezone.utc).isoformat() if t else None}
