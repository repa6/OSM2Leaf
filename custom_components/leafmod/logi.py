"""Logi z auta: odbiór kawałków (logi_protokol.py), zapis w <config>/leafmod/logi, raport przejazdów.

Każdy plik z karty ma w HA jeden plik o tej samej nazwie. Stan (ile bajtów każdej generacji już
jest) leży w .storage/leafmod.logi. Po ostatnim kawałku wysyłki (auto wysyła na koniec pytanie
o stan pliku „KONIEC”) – albo po minucie ciszy – HA przelicza raport przejazdów (przejazdy.py)
do <config>/leafmod/raport i odświeża sensory.
"""
from __future__ import annotations

import logging
import os
import time

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from . import logi_protokol as L
from . import przejazdy as PJ
from .const import DOMAIN, SYGNAL, SYGNAL_LOGI

_LOGGER = logging.getLogger(__name__)
ZDARZENIE_LOGI = "leafmod_logi_odebrane"
KONIEC = "KONIEC"           # nazwa „pliku” w ostatnim pytaniu o stan: koniec wysyłki
CISZA_S = 60


class Logi:
    def __init__(self, hass: HomeAssistant, wh_gid: float = 80.0, maks_mb: int = 200) -> None:
        self.hass = hass
        self.katalog = hass.config.path(DOMAIN, "logi")
        self.raport_dir = hass.config.path(DOMAIN, "raport")
        self.store = Store(hass, 1, f"{DOMAIN}.logi")
        self.wh_gid = wh_gid
        self.maks = maks_mb * 1024 * 1024
        self.pliki: dict[str, dict] = {}      # nazwa -> {gen, baza, ile, czas}
        self.wysylki: list[dict] = []         # historia wysyłek (ostatnie 30)
        self.biezaca: dict | None = None      # trwająca wysyłka
        self.przejazdy: list[dict] = []       # wynik ostatniej analizy (bez danych surowych)
        self.analiza_czas: float | None = None
        self._cisza = None
        self._analiza_trwa = False

    async def wczytaj(self) -> None:
        d = await self.store.async_load() or {}
        self.pliki = d.get("pliki", {})
        self.wysylki = d.get("wysylki", [])[-30:]
        self.przejazdy = d.get("przejazdy", [])
        self.analiza_czas = d.get("analiza_czas")
        await self.hass.async_add_executor_job(os.makedirs, self.katalog, 0o755, True)

    def _zapisz(self) -> None:
        self.store.async_delay_save(lambda: {
            "pliki": self.pliki, "wysylki": self.wysylki[-30:], "przejazdy": self.przejazdy,
            "analiza_czas": self.analiza_czas}, 5)
        async_dispatcher_send(self.hass, SYGNAL)
        async_dispatcher_send(self.hass, SYGNAL_LOGI)

    # ------------------------------------------------------------ odbiór

    def _dopisz(self, sciezka: str, pozycja: int, dane: bytes) -> None:
        tryb = "r+b" if os.path.exists(sciezka) else "wb"
        with open(sciezka, tryb) as f:
            f.seek(pozycja)
            f.write(dane)
            f.truncate()

    async def kawalek(self, k: L.Kawalek) -> int:
        """Przyjmuje kawałek, zwraca liczbę bajtów tej generacji, które HA już ma."""
        teraz = time.time()
        if self.biezaca is None or teraz - self.biezaca["koniec"] > CISZA_S:
            self.biezaca = {"start": teraz, "koniec": teraz, "bajtow": 0, "pliki": {}, "zakonczona": False}
        self.biezaca["koniec"] = teraz
        if k.plik == KONIEC:
            self.biezaca["zakonczona"] = True
            self._koniec_wysylki()
            return 0
        p = self.pliki.get(k.plik)
        if p is None or k.gen > p["gen"]:            # nowy plik albo auto zaczęło nową generację
            baza = (p["baza"] + p["ile"]) if p else 0
            p = self.pliki[k.plik] = {"gen": k.gen, "baza": baza, "ile": 0, "czas": teraz}
        elif k.gen < p["gen"]:                        # stara generacja (np. karta z kopii) – nie mieszamy
            return 0
        if k.dane and k.offset <= p["ile"] < k.offset + len(k.dane):
            nowe = k.dane[p["ile"] - k.offset:]
            if p["baza"] + p["ile"] + len(nowe) > self.maks:
                _LOGGER.warning("log %s przekroczyłby %d MB - pomijam (zmień limit w opcjach)", k.plik, self.maks >> 20)
                return p["ile"]
            await self.hass.async_add_executor_job(
                self._dopisz, os.path.join(self.katalog, k.plik), p["baza"] + p["ile"], nowe)
            p["ile"] += len(nowe)
            p["czas"] = teraz
            self.biezaca["bajtow"] += len(nowe)
            self.biezaca["pliki"][k.plik] = self.biezaca["pliki"].get(k.plik, 0) + len(nowe)
        self._zapisz()
        if self._cisza:
            self._cisza()
        self._cisza = async_call_later(self.hass, CISZA_S, self._po_ciszy)
        return p["ile"]

    @callback
    def _po_ciszy(self, _now) -> None:
        self._cisza = None
        if self.biezaca and not self.biezaca["zakonczona"]:
            self.biezaca["zakonczona"] = True
            self.biezaca["przerwana"] = True
            self._koniec_wysylki()

    @callback
    def _koniec_wysylki(self) -> None:
        b = self.biezaca
        if self._cisza:
            self._cisza()
            self._cisza = None
        if b and (b["bajtow"] or not b.get("przerwana")):
            self.wysylki.append({"start": b["start"], "koniec": b["koniec"], "bajtow": b["bajtow"],
                                 "pliki": b["pliki"], "przerwana": bool(b.get("przerwana"))})
            self.wysylki = self.wysylki[-30:]
            self.hass.bus.async_fire(ZDARZENIE_LOGI, {"bajtow": b["bajtow"], "pliki": list(b["pliki"]),
                                                      "przerwana": bool(b.get("przerwana"))})
            _LOGGER.info("logi z auta: %d B (%s)", b["bajtow"], ", ".join(b["pliki"]) or "nic nowego")
        self.biezaca = None
        self._zapisz()
        if b and b["bajtow"]:
            self.hass.async_create_task(self.analizuj())

    # ------------------------------------------------------------ analiza

    def _analiza(self) -> list[dict]:
        os.makedirs(self.raport_dir, exist_ok=True)
        return PJ.analizuj(self.katalog, self.raport_dir, self.wh_gid, opis="logi z auta (Home Assistant)")

    async def analizuj(self) -> None:
        if self._analiza_trwa:
            return
        self._analiza_trwa = True
        try:
            wyn = await self.hass.async_add_executor_job(self._analiza)
        except FileNotFoundError:
            wyn = []
        except Exception:   # noqa: BLE001
            _LOGGER.exception("analiza przejazdów")
            return
        finally:
            self._analiza_trwa = False
        self.przejazdy = [_czyste(r) for r in wyn]
        self.analiza_czas = time.time()
        self._zapisz()

    # ------------------------------------------------------------ dla panelu i sensorów

    def ostatnia(self, rodzaj: str) -> dict | None:
        for r in reversed(self.przejazdy):
            if r.get("rodzaj") == rodzaj:
                return r
        return None

    def lista_plikow(self) -> list[dict]:
        out = []
        for n, p in sorted(self.pliki.items()):
            out.append({"nazwa": n, "bajtow": p["baza"] + p["ile"], "generacja": p["gen"], "czas": p["czas"]})
        return out


def _czyste(r: dict) -> dict:
    """Do JSON-a w .storage: czas jako znacznik, liczby zaokrąglone."""
    o = {}
    for k, v in r.items():
        if hasattr(v, "timestamp"):
            o[k] = v.timestamp()
        elif isinstance(v, float):
            o[k] = round(v, 3)
        elif isinstance(v, (int, str)) or v is None:
            o[k] = v
    return o
