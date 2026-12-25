"""Leaf · alerty – komunikaty z HA na ekranie nawigacji Leafa (przez modem TCU).

Auto samo co kilka minut pyta HA (wb_alerty.dll, autostart z karty leafmod) i pokazuje nowe
alerty jako pasek u góry ekranu. HA nie może nic „wypchnąć” do auta – wysłany alert czeka,
aż auto zapyta (albo minie jego czas ważności). Po pokazaniu auto potwierdza to w następnym
zapytaniu: HA zdejmuje alert i wysyła zdarzenie `leaf_alert_pokazany`.

Konfiguracja (packages/leaf_alerty.yaml):
  leaf_alerty:
    klucz: <64 znaki hex, ten sam co w ~/leaf/leafmod-dane/alerty.json>
    sciezka: /api/leaf_alerty/p      # opcjonalnie

Usługi:  leaf_alerty.wyslij (tytul, tekst, poziom info|uwaga|alarm, waznosc_min, sekundy, id)
         leaf_alerty.usun   (id – bez id: wszystkie)
Encje:   button.leaf_testowy_alert, sensor.leaf_alerty_aktywne, sensor.leaf_alerty_ostatnie_odpytanie
         akumulator 12 V (z zapytań auta, pole a=): sensor.leaf_12v_napiecie, sensor.leaf_12v_przed_ready
         (raz na uruchomienie - trend starzenia), sensor.leaf_12v_szczyt_ladowania, sensor.leaf_12v_stan
Zdarzenia: leaf_alert_pokazany, leaf_12v_start (przed_ready, szczyt, uruchomienie),
         leaf_12v_alarm (alarm, napiecie) - auto pokazało już ostrzeżenie samo, to do powiadomień w HA
"""
from __future__ import annotations

import logging
import time
import uuid

import voluptuous as vol
from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.helpers import discovery
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from . import protokol as P

_LOGGER = logging.getLogger(__name__)
DOMAIN = "leaf_alerty"
SYGNAL = "leaf_alerty_zmiana"
ZDARZENIE_POKAZANY = "leaf_alert_pokazany"
ZDARZENIE_12V_START = "leaf_12v_start"
ZDARZENIE_12V_ALARM = "leaf_12v_alarm"

CONFIG_SCHEMA = vol.Schema(
    {DOMAIN: vol.Schema({
        vol.Required("klucz"): vol.All(cv.string, vol.Match(r"^[0-9a-fA-F]{64}$")),
        vol.Optional("sciezka", default="/api/leaf_alerty/p"): vol.All(cv.string, vol.Match(r"^/api/[A-Za-z0-9_/-]+$")),
    })},
    extra=vol.ALLOW_EXTRA,
)

WYSLIJ_SCHEMA = vol.Schema({
    vol.Required("tytul"): vol.All(cv.string, vol.Length(min=1, max=200)),
    vol.Optional("tekst", default=""): cv.string,
    vol.Optional("poziom", default="uwaga"): vol.In(list(P.POZIOMY)),
    vol.Optional("waznosc_min", default=30): vol.All(vol.Coerce(int), vol.Range(min=1, max=24 * 60)),
    vol.Optional("sekundy", default=15): vol.All(vol.Coerce(int), vol.Range(min=3, max=120)),
    vol.Optional("id"): vol.Match(P.ID_RE.pattern),
})
USUN_SCHEMA = vol.Schema({vol.Optional("id"): cv.string})


class Alerty:
    """Stan: aktywne alerty (czekają na auto) + krótka historia doręczeń."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store = Store(hass, 1, f"{DOMAIN}.stan")
        self.aktywne: dict[str, dict] = {}
        self.doreczone: list[dict] = []
        self.ostatnie_odpytanie: float | None = None
        self.odpytan = 0
        self.aku: dict = {}              # ostatnie dane 12 V z auta
        self.starty: list[dict] = []     # napięcie przed READY z kolejnych uruchomień

    async def wczytaj(self) -> None:
        d = await self.store.async_load() or {}
        self.aktywne = d.get("aktywne", {})
        self.doreczone = d.get("doreczone", [])[-10:]
        self.ostatnie_odpytanie = d.get("ostatnie_odpytanie")
        self.aku = d.get("aku", {})
        self.starty = d.get("starty", [])[-30:]
        self._wygas()

    def _zapisz(self) -> None:
        self.store.async_delay_save(lambda: {
            "aktywne": self.aktywne, "doreczone": self.doreczone[-10:],
            "ostatnie_odpytanie": self.ostatnie_odpytanie, "aku": self.aku, "starty": self.starty[-30:]}, 5)
        async_dispatcher_send(self.hass, SYGNAL)

    def _wygas(self) -> None:
        teraz = time.time()
        for k in [k for k, a in self.aktywne.items() if a["wygasa"] < teraz]:
            _LOGGER.info("alert %s wygasł, auto go nie pobrało", k)
            del self.aktywne[k]

    @callback
    def dodaj(self, d: dict) -> str:
        aid = d.get("id") or uuid.uuid4().hex[:8]
        self.aktywne[aid] = {
            "id": aid, "tytul": d["tytul"], "tekst": d.get("tekst", ""), "poziom": d.get("poziom", "uwaga"),
            "sekundy": d.get("sekundy", 15), "utworzony": time.time(),
            "wygasa": time.time() + 60 * d.get("waznosc_min", 30)}
        self._zapisz()
        return aid

    @callback
    def usun(self, aid: str | None) -> None:
        if aid:
            self.aktywne.pop(aid, None)
        else:
            self.aktywne.clear()
        self._zapisz()

    @callback
    def odpytanie(self, z: P.Zapytanie) -> list[dict]:
        teraz = time.time()
        self.ostatnie_odpytanie = teraz
        self.odpytan += 1
        for aid in z.pokazane:
            a = self.aktywne.pop(aid, None)
            if a:
                self.doreczone.append({"id": aid, "tytul": a["tytul"], "pokazany": teraz})
                self.hass.bus.async_fire(ZDARZENIE_POKAZANY, {"id": aid, "tytul": a["tytul"]})
        if z.aku:
            self._akumulator(z, teraz)
        self._wygas()
        self._zapisz()
        return sorted(self.aktywne.values(), key=lambda a: (-P.POZIOMY[a["poziom"]], a["utworzony"]))


    def _akumulator(self, z: P.Zapytanie, teraz: float) -> None:
        d = P.akumulator(z.aku)
        nowe = z.uruchomienie != self.aku.get("uruchomienie")
        stare_alarmy = [] if nowe else self.aku.get("alarmy", [])
        self.aku = {**d, "uruchomienie": z.uruchomienie, "czas": teraz,
                    "start_zapisany": False if nowe else self.aku.get("start_zapisany", False)}
        if d["przed_ready"] and d["szczyt"] and not self.aku["start_zapisany"]:
            # przed READY znane od razu; szczyt rośnie w pierwszych sekundach READY - wystarczy pierwszy odczyt
            self.aku["start_zapisany"] = True
            self.starty.append({"czas": teraz, "uruchomienie": z.uruchomienie,
                                "przed_ready": d["przed_ready"], "szczyt": d["szczyt"]})
            self.starty = self.starty[-30:]
            self.hass.bus.async_fire(ZDARZENIE_12V_START, {"przed_ready": d["przed_ready"], "szczyt": d["szczyt"],
                                                          "uruchomienie": z.uruchomienie})
        for a in d["alarmy"]:
            if a not in stare_alarmy:
                v = d["przed_ready"] if "na starcie" in a else d["szczyt"] if "nie ładuje" in a else d["teraz"]
                self.hass.bus.async_fire(ZDARZENIE_12V_ALARM, {"alarm": a, "napiecie": v})

    def srednia_startow(self, ile: int = 5) -> float | None:
        v = [s["przed_ready"] for s in self.starty[-ile:]]
        return round(sum(v) / len(v), 2) if v else None


class AlertyView(HomeAssistantView):
    name = "api:leaf_alerty"
    requires_auth = False          # auto nie ma tokenu HA; uwierzytelnia je tag AEAD (protokol.py)

    def __init__(self, url: str, klucz: bytes, alerty: Alerty) -> None:
        self.url = url
        self._klucz = klucz
        self._alerty = alerty

    async def get(self, request: web.Request) -> web.Response:
        z = P.sprawdz_zapytanie(self._klucz, dict(request.query))
        if z is None:
            return web.Response(status=404)
        lista = self._alerty.odpytanie(z)
        body = P.odpowiedz(self._klucz, z, P.tresc(time.time(), lista))
        return web.Response(body=body, content_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    conf = config[DOMAIN]
    klucz = P.klucz_z_hex(conf["klucz"])
    alerty = Alerty(hass)
    await alerty.wczytaj()
    hass.data[DOMAIN] = alerty
    hass.http.register_view(AlertyView(conf["sciezka"], klucz, alerty))

    async def _wyslij(call: ServiceCall) -> dict:
        return {"id": alerty.dodaj(dict(call.data))}

    async def _usun(call: ServiceCall) -> None:
        alerty.usun(call.data.get("id"))

    hass.services.async_register(DOMAIN, "wyslij", _wyslij, schema=WYSLIJ_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "usun", _usun, schema=USUN_SCHEMA)
    for platforma in ("sensor", "button"):
        hass.async_create_task(discovery.async_load_platform(hass, platforma, DOMAIN, {}, config))
    _LOGGER.info("Leaf · alerty: auto pyta pod %s", conf["sciezka"])
    return True
