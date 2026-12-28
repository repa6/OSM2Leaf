"""Alerty w nawigacji (zapytania auta co kilka minut) i dane akumulatora 12 V z tych zapytań.

Protokół: protokol.py. Auto nie ma tokenu HA – uwierzytelnia je tag AEAD; obcy dostają 404.
Zdarzenia: leaf_alert_pokazany, leaf_12v_start, leaf_12v_alarm (nazwy jak w dawnym leaf_alerty).
"""
from __future__ import annotations

import logging
import time
import uuid

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from . import protokol as P
from .const import DOMAIN, SYGNAL

_LOGGER = logging.getLogger(__name__)
ZDARZENIE_POKAZANY = "leaf_alert_pokazany"
ZDARZENIE_12V_START = "leaf_12v_start"
ZDARZENIE_12V_ALARM = "leaf_12v_alarm"


class Alerty:
    """Stan: aktywne alerty (czekają na auto) + krótka historia doręczeń."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store = Store(hass, 1, f"{DOMAIN}.alerty")
        self.aktywne: dict[str, dict] = {}
        self.doreczone: list[dict] = []
        self.ostatnie_odpytanie: float | None = None
        self.odpytan = 0
        self.aku: dict = {}              # ostatnie dane 12 V z auta
        self.starty: list[dict] = []     # napięcie przed READY z kolejnych uruchomień

    async def wczytaj(self) -> None:
        d = await self.store.async_load()
        if d is None:                       # pierwsze uruchomienie: stan starej integracji leaf_alerty
            d = await Store(self.hass, 1, "leaf_alerty.stan").async_load() or {}
            if d:
                _LOGGER.info("przejęto stan alertów i 12 V z leaf_alerty")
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
