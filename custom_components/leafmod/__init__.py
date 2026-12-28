"""Leafmod – Home Assistant dla nawigacji Nissana Leafa ZE0 z kartą leafmod (OSM2Leaf).

Jedna integracja zamiast trzech dawnych części (leaf_alerty, leaf_kanaly + AppDaemon):
  * alerty w nawigacji i dane akumulatora 12 V z zapytań auta (alerty.py, protokol.py),
  * kanały OpenCARWINGS: dom, brama, nagrzej, pogoda, ładowarki (kanaly/),
  * logi z karty wysyłane z ekranu „Wyślij logi do HA”, raport przejazdów i panel (logi.py, panel.py).

Konfiguracja w interfejsie (Ustawienia > Urządzenia i usługi > Dodaj > Leafmod). Klucz 32 B jest
wspólny z kartą (leafmod-dane/alerty.json), token kanałów – z adresami kanałów w OpenCARWINGS.
"""
from __future__ import annotations

import logging
from datetime import timedelta

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval

from . import protokol as P
from .alerty import Alerty
from .const import (CONF_KANALY, CONF_KLUCZ, CONF_MAKS_MB, CONF_TOKEN, CONF_WH_GID, CONF_ZGODNOSC,
                    DOMAIN)
from .kanaly.obsluga import Kanaly
from .logi import Logi
from . import panel, widoki

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

WYSLIJ_SCHEMA = vol.Schema({
    vol.Required("tytul"): vol.All(cv.string, vol.Length(min=1, max=200)),
    vol.Optional("tekst", default=""): cv.string,
    vol.Optional("poziom", default="uwaga"): vol.In(list(P.POZIOMY)),
    vol.Optional("waznosc_min", default=30): vol.All(vol.Coerce(int), vol.Range(min=1, max=24 * 60)),
    vol.Optional("sekundy", default=15): vol.All(vol.Coerce(int), vol.Range(min=3, max=120)),
    vol.Optional("id"): vol.Match(P.ID_RE.pattern),
})
USUN_SCHEMA = vol.Schema({vol.Optional("id"): cv.string})


class Hub:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        o = {**entry.data, **entry.options}
        self.entry = entry
        self.klucz = P.klucz_z_hex(o[CONF_KLUCZ])
        self.token = o.get(CONF_TOKEN) or ""
        self.alerty = Alerty(hass)
        self.kanaly = Kanaly(hass, o.get(CONF_KANALY) or {})
        self.logi = Logi(hass, float(o.get(CONF_WH_GID, 80)), int(o.get(CONF_MAKS_MB, 200)))


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    return True


def _usun_stare_encje(hass: HomeAssistant) -> None:
    """Encje dawnego leaf_alerty: zwolnij ich identyfikatory (sensor.leaf_12v_* itd. zostają te same)."""
    reg = er.async_get(hass)
    for e in list(reg.entities.values()):
        if e.platform in ("leaf_alerty", "leaf_kanaly"):
            _LOGGER.info("usuwam encję starej integracji %s", e.entity_id)
            reg.async_remove(e.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if "leaf_alerty" in hass.config.components or "leaf_kanaly" in hass.config.components:
        _LOGGER.warning("Działa jeszcze stara integracja leaf_alerty/leaf_kanaly - usuń ją z custom_components "
                        "i z YAML; do tego czasu odpowiada ona na stare adresy")
    _usun_stare_encje(hass)
    hub = Hub(hass, entry)
    await hub.alerty.wczytaj()
    await hub.logi.wczytaj()
    hass.data.setdefault(DOMAIN, {})["hub"] = hub
    entry.runtime_data = hub
    widoki.zarejestruj(hass)
    await panel.zarejestruj(hass)

    async def _wyslij(call: ServiceCall) -> dict:
        return {"id": hub.alerty.dodaj(dict(call.data))}

    async def _usun(call: ServiceCall) -> None:
        hub.alerty.usun(call.data.get("id"))

    async def _analizuj(call: ServiceCall) -> dict:
        await hub.logi.analizuj()
        return {"przejazdow": len(hub.logi.przejazdy)}

    hass.services.async_register(DOMAIN, "wyslij_alert", _wyslij, schema=WYSLIJ_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "usun_alert", _usun, schema=USUN_SCHEMA)
    hass.services.async_register(DOMAIN, "analizuj_logi", _analizuj, supports_response=SupportsResponse.OPTIONAL)
    if {**entry.data, **entry.options}.get(CONF_ZGODNOSC) and not hass.services.has_service("leaf_alerty", "wyslij"):
        # automatyzacje sprzed przeniesienia wołają leaf_alerty.wyslij / leaf_alerty.usun
        hass.services.async_register("leaf_alerty", "wyslij", _wyslij, schema=WYSLIJ_SCHEMA,
                                     supports_response=SupportsResponse.OPTIONAL)
        hass.services.async_register("leaf_alerty", "usun", _usun, schema=USUN_SCHEMA)

    # katalog stacji ładowania wokół domu uczy się w tle (EIPA zwraca tylko stacje z wolnym punktem)
    if (hub.kanaly.args or {}).get("ladowarki") is not None:
        hass.loop.call_later(30, lambda: hass.async_add_executor_job(hub.kanaly.nauka_ladowarek))
        entry.async_on_unload(async_track_time_interval(
            hass, lambda _t: hass.async_add_executor_job(hub.kanaly.nauka_ladowarek), timedelta(hours=6)))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_po_zmianie))
    return True


async def _po_zmianie(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data.get(DOMAIN, {}).pop("hub", None)
        panel.usun(hass)
        for s in ("wyslij_alert", "usun_alert", "analizuj_logi"):
            hass.services.async_remove(DOMAIN, s)
        for s in ("wyslij", "usun"):
            if hass.services.has_service("leaf_alerty", s) and "leaf_alerty" not in hass.config.components:
                hass.services.async_remove("leaf_alerty", s)
    return ok
