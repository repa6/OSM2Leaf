"""Stałe integracji Leafmod."""
DOMAIN = "leafmod"
SYGNAL = "leafmod_zmiana"            # dispatcher: odśwież encje
SYGNAL_LOGI = "leafmod_logi"

CONF_KLUCZ = "klucz"                 # 64 hex, wspólny z kartą (alerty i logi)
CONF_TOKEN = "token"                 # kanały OCW: token w ścieżce
CONF_KANALY = "kanaly"               # ustawienia kanałów (słownik jak dawny leaf_kanaly.yaml AppDaemona)
CONF_ZGODNOSC = "zgodnosc"           # stare usługi leaf_alerty.* (po przeniesieniu)
CONF_WH_GID = "wh_gid"
CONF_MAKS_MB = "logi_maks_mb"

# adresy (stałe, bo widoków HTTP nie da się wyrejestrować; stare zostają dla kart sprzed 0.7)
URL_ALERTY = "/api/leafmod/a"
URL_ALERTY_STARY = "/api/leaf_alerty/p"
URL_LOGI = "/api/leafmod/l"
URL_KANAL = "/api/leafmod/k/{token}/{kanal}"
URL_KANAL_STARY = "/api/leaf_kanaly/{token}/{kanal}"
URL_PANEL_API = "/api/leafmod/panel/{co}"
URL_PANEL_JS = "/leafmod_static"
