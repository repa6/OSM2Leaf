"""Konfiguracja Leafmod w interfejsie HA.

Krok 1: klucz (wspólny z kartą) i token kanałów OCW. Puste pola = HA wylosuje nowe. Jeśli działają
jeszcze stare integracje leaf_alerty / leaf_kanaly, ich klucz i token można przejąć jednym
przełącznikiem (wtedy karta i OpenCARWINGS nie wymagają zmian).
Opcje: ustawienia kanałów (dom, temperatury, brama, nagrzej, pogoda, ładowarki – jak w dawnym
leaf_kanaly.yaml AppDaemona), Wh na GID do raportu, limit logów, zgodność ze starymi usługami.
"""
from __future__ import annotations

import logging
import re
import secrets

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector as sel

from .const import (CONF_KANALY, CONF_KLUCZ, CONF_MAKS_MB, CONF_TOKEN, CONF_WH_GID, CONF_ZGODNOSC,
                    DOMAIN)

_LOGGER = logging.getLogger(__name__)
HASLO = sel.TextSelector(sel.TextSelectorConfig(type=sel.TextSelectorType.PASSWORD))

PRZYKLAD_KANALOW = {
    "dom": {"grid_status": "sensor.falownik_stan_sieci", "grid_ok": "OnGrid",
            "soc": "sensor.magazyn_soc", "pv": "sensor.pv_moc", "house": "sensor.dom_moc"},
    "temperatury": [{"name": "ZEWN", "temp": "sensor.temperatura_zewnetrzna", "zewn": True},
                    {"name": "SALON", "temp": "sensor.salon_temperatura", "climate": "climate.salon"}],
    "brama": {"encja": "script.brama_impuls", "czujnik": "binary_sensor.brama", "promien_m": 500},
    "nagrzej": {"nastawa": 23, "minuty": 120, "pokoje": [{"name": "SALON", "climate": "climate.salon"}]},
    "pogoda": {"stacja": {}},
    "ladowarki": {"promien_km": 15, "maks": 4, "domyslnie": ["CHADEMO"]},
}


async def _stare(hass) -> dict:
    """klucz i token ze starych integracji (YAML z pakietami i !secret), jeśli są."""
    try:
        from homeassistant.config import async_hass_config_yaml
        conf = await async_hass_config_yaml(hass)
    except Exception as e:   # noqa: BLE001
        _LOGGER.debug("odczyt YAML: %r", e)
        return {}
    out = {}
    k = (conf.get("leaf_alerty") or {}).get("klucz")
    if isinstance(k, str) and re.fullmatch(r"[0-9a-fA-F]{64}", k.strip()):
        out[CONF_KLUCZ] = k.strip().lower()
    t = (conf.get("leaf_kanaly") or {}).get("token")
    if isinstance(t, str) and len(t) >= 24:
        out[CONF_TOKEN] = t
    return out


def _sprawdz(d: dict) -> dict:
    bl = {}
    if d.get(CONF_KLUCZ) and not re.fullmatch(r"[0-9a-fA-F]{64}", d[CONF_KLUCZ].strip()):
        bl[CONF_KLUCZ] = "zly_klucz"
    if d.get(CONF_TOKEN) and (len(d[CONF_TOKEN]) < 24 or not re.fullmatch(r"[A-Za-z0-9_-]+", d[CONF_TOKEN])):
        bl[CONF_TOKEN] = "zly_token"
    return bl


class LeafmodFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        stare = await _stare(self.hass)
        bledy = {}
        if user_input is not None:
            d = dict(user_input)
            if d.pop("przejmij", False):
                d.update({k: v for k, v in stare.items() if not d.get(k)})
            bledy = _sprawdz(d)
            if not bledy:
                data = {CONF_KLUCZ: (d.get(CONF_KLUCZ) or secrets.token_hex(32)).strip().lower(),
                        CONF_TOKEN: d.get(CONF_TOKEN) or secrets.token_urlsafe(24)}
                opcje = {CONF_KANALY: {}, CONF_WH_GID: 80, CONF_MAKS_MB: 200, CONF_ZGODNOSC: bool(stare)}
                return self.async_create_entry(title="Nissan Leaf (leafmod)", data=data, options=opcje)
        schema = {}
        if stare:
            schema[vol.Optional("przejmij", default=True)] = sel.BooleanSelector()
        schema[vol.Optional(CONF_KLUCZ)] = HASLO
        schema[vol.Optional(CONF_TOKEN)] = HASLO
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(schema), errors=bledy,
            description_placeholders={"stare": ", ".join(
                {"klucz": "klucz alertów (leaf_alerty)", "token": "token kanałów (leaf_kanaly)"}[k] for k in stare) or "brak"})

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return LeafmodOpcje()


class LeafmodOpcje(OptionsFlow):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        e = self.config_entry
        bledy = {}
        if user_input is not None:
            d = dict(user_input)
            klucz, token = d.pop(CONF_KLUCZ, ""), d.pop(CONF_TOKEN, "")
            bledy = _sprawdz({CONF_KLUCZ: klucz, CONF_TOKEN: token})
            if not isinstance(d.get(CONF_KANALY) or {}, dict):
                bledy[CONF_KANALY] = "zle_kanaly"
            if not bledy:
                nowe = dict(e.data)
                if klucz:
                    nowe[CONF_KLUCZ] = klucz.strip().lower()
                if token:
                    nowe[CONF_TOKEN] = token
                if nowe != dict(e.data):
                    self.hass.config_entries.async_update_entry(e, data=nowe)
                d[CONF_KANALY] = d.get(CONF_KANALY) or {}
                return self.async_create_entry(data=d)
        o = e.options
        schema = vol.Schema({
            vol.Optional(CONF_KANALY, description={"suggested_value": o.get(CONF_KANALY) or PRZYKLAD_KANALOW}): sel.ObjectSelector(),
            vol.Optional(CONF_WH_GID, default=o.get(CONF_WH_GID, 80)): sel.NumberSelector(
                sel.NumberSelectorConfig(min=50, max=100, step=0.5, unit_of_measurement="Wh", mode=sel.NumberSelectorMode.BOX)),
            vol.Optional(CONF_MAKS_MB, default=o.get(CONF_MAKS_MB, 200)): sel.NumberSelector(
                sel.NumberSelectorConfig(min=10, max=5000, step=10, unit_of_measurement="MB", mode=sel.NumberSelectorMode.BOX)),
            vol.Optional(CONF_ZGODNOSC, default=o.get(CONF_ZGODNOSC, False)): sel.BooleanSelector(),
            vol.Optional(CONF_KLUCZ, description={"suggested_value": e.data.get(CONF_KLUCZ)}): HASLO,
            vol.Optional(CONF_TOKEN, description={"suggested_value": e.data.get(CONF_TOKEN)}): HASLO,
        })
        return self.async_show_form(step_id="init", data_schema=schema, errors=bledy)
