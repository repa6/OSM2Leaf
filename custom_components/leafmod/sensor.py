"""Sensory: alerty, akumulator 12 V (z zapytań auta), logi z auta i ostatnie przejazdy."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfEnergy, UnitOfInformation, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import slugify
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SYGNAL


async def async_setup_entry(hass: HomeAssistant, entry, add) -> None:
    hub = entry.runtime_data
    a, lg = hub.alerty, hub.logi
    urz = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Nissan Leaf (leafmod)", manufacturer="leafmod",
                     model="nawigacja ZE0 (Clarion QY7)")
    ent = [Aktywne(a), OstatnieOdpytanie(a), Napiecie12V(a), PrzedReady12V(a), Szczyt12V(a), Stan12V(a),
           OstatniaWysylka(lg), LogiRozmiar(lg), JazdaKm(lg), JazdaKwh(lg), JazdaZuzycie(lg), LadowanieKwh(lg), Soh(lg)]
    for e in ent:
        e._attr_device_info = urz
        e.entity_id = f"sensor.{slugify(e._attr_name)}"     # bez przedrostka nazwy urządzenia (jak w leaf_alerty)
    add(ent)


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


def _ts(t):
    return datetime.fromtimestamp(t, timezone.utc) if t else None


class OstatniaWysylka(_Baza):
    _attr_name = "Leaf logi ostatnia wysyłka"
    _attr_unique_id = "leafmod_logi_ostatnia_wysylka"
    _attr_icon = "mdi:file-upload"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self):
        return _ts(self._a.wysylki[-1]["koniec"]) if self._a.wysylki else None

    @property
    def extra_state_attributes(self) -> dict:
        w = self._a.wysylki[-1] if self._a.wysylki else {}
        return {"bajtow": w.get("bajtow"), "pliki": w.get("pliki"), "przerwana": w.get("przerwana"),
                "trwa": self._a.biezaca is not None}


class LogiRozmiar(_Baza):
    _attr_name = "Leaf logi w HA"
    _attr_unique_id = "leafmod_logi_rozmiar"
    _attr_icon = "mdi:folder-text"
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.MEGABYTES
    _attr_suggested_display_precision = 1

    @property
    def native_value(self):
        return round(sum(p["bajtow"] for p in self._a.lista_plikow()) / 1048576, 2)

    @property
    def extra_state_attributes(self) -> dict:
        return {"pliki": {p["nazwa"]: p["bajtow"] for p in self._a.lista_plikow()}}


class _Przejazd(_Baza):
    _rodzaj = "jazda"
    _pole = ""

    def _r(self):
        return self._a.ostatnia(self._rodzaj)

    @property
    def native_value(self):
        r = self._r()
        v = r.get(self._pole) if r else None
        return round(v, 2) if isinstance(v, float) else v

    @property
    def extra_state_attributes(self) -> dict:
        r = self._r() or {}
        return {"kiedy": _ts(r.get("czas")).isoformat() if r.get("czas") else None,
                "km": r.get("km"), "kwh": r.get("kwh"), "min": r.get("min"), "t_zewn": r.get("t_zewn")}


class JazdaKm(_Przejazd):
    _attr_name = "Leaf ostatnia jazda dystans"
    _attr_unique_id = "leafmod_jazda_km"
    _attr_icon = "mdi:map-marker-distance"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _pole = "km"


class JazdaKwh(_Przejazd):
    _attr_name = "Leaf ostatnia jazda energia"
    _attr_unique_id = "leafmod_jazda_kwh"
    _attr_icon = "mdi:battery-arrow-down"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _pole = "kwh"


class JazdaZuzycie(_Przejazd):
    _attr_name = "Leaf ostatnia jazda zużycie"
    _attr_unique_id = "leafmod_jazda_zuzycie"
    _attr_icon = "mdi:gauge"
    _attr_native_unit_of_measurement = "kWh/100 km"

    @property
    def native_value(self):
        r = self._r()
        return round(r["wh_km"] / 10, 1) if r and r.get("wh_km") else None


class LadowanieKwh(_Przejazd):
    _attr_name = "Leaf ostatnie ładowanie energia"
    _attr_unique_id = "leafmod_ladowanie_kwh"
    _attr_icon = "mdi:ev-station"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _rodzaj = "ładowanie"

    @property
    def native_value(self):
        r = self._r()
        return round(-r["kwh"], 2) if r and r.get("kwh") is not None else None

    @property
    def extra_state_attributes(self) -> dict:
        r = self._r() or {}
        return {"kiedy": _ts(r.get("czas")).isoformat() if r.get("czas") else None,
                "srednia_kw": r.get("lad_kw"), "tryb": {1: "AC 110 V", 2: "AC", 3: "CHAdeMO"}.get(r.get("lad_tryb"))}


class Soh(_Baza):
    _attr_name = "Leaf SOH baterii"
    _attr_unique_id = "leafmod_soh"
    _attr_icon = "mdi:battery-heart-variant"
    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        for r in reversed(self._a.przejazdy):
            if r.get("soh"):
                return r["soh"]
        return None
