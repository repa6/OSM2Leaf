"""Widoki HTTP Leafmod. Rejestrowane raz na uruchomienie HA (nie da się ich wyrejestrować), więc
każde zapytanie szuka bieżącej konfiguracji w hass.data – po przeładowaniu integracji działają dalej,
a bez skonfigurowanej integracji odpowiadają 404.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import mimetypes
import os
import re
import time

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from . import logi_protokol as L
from . import protokol as P
from .const import (DOMAIN, URL_ALERTY, URL_ALERTY_STARY, URL_KANAL, URL_KANAL_STARY, URL_LOGI,
                    URL_PANEL_API)
from .kanaly.obsluga import KANALY

_LOGGER = logging.getLogger(__name__)


def _hub(request: web.Request):
    hass: HomeAssistant = request.app["hass"]
    return hass.data.get(DOMAIN, {}).get("hub")


def zarejestruj(hass: HomeAssistant) -> None:
    d = hass.data.setdefault(DOMAIN, {})
    if d.get("widoki"):
        return
    d["widoki"] = True
    for url, stary in ((URL_ALERTY, False), (URL_ALERTY_STARY, True)):
        hass.http.register_view(AlertyView(url, stary))
    hass.http.register_view(LogiView())
    for url, stary in ((URL_KANAL, False), (URL_KANAL_STARY, True)):
        hass.http.register_view(KanalView(url, stary))
    hass.http.register_view(PanelApiView())


class AlertyView(HomeAssistantView):
    requires_auth = False          # auto nie ma tokenu HA; uwierzytelnia je tag AEAD (protokol.py)

    def __init__(self, url: str, stary: bool) -> None:
        self.url = url
        self.name = "api:leafmod:alerty" + (":stary" if stary else "")

    async def get(self, request: web.Request) -> web.Response:
        hub = _hub(request)
        if hub is None:
            return web.Response(status=404)
        z = P.sprawdz_zapytanie(hub.klucz, dict(request.query))
        if z is None:
            return web.Response(status=404)
        lista = hub.alerty.odpytanie(z)
        body = P.odpowiedz(hub.klucz, z, P.tresc(time.time(), lista))
        return web.Response(body=body, content_type="application/octet-stream", headers={"Cache-Control": "no-store"})

    async def post(self, request: web.Request) -> web.Response:
        """Logi z auta na adresie alertów: jedna reguła HTTP (np. w Cloudflare) wystarcza dla obu."""
        return await _logi(request)


class LogiView(HomeAssistantView):
    url = URL_LOGI
    name = "api:leafmod:logi"
    requires_auth = False          # jak alerty: tag AEAD

    async def post(self, request: web.Request) -> web.Response:
        return await _logi(request)


async def _logi(request: web.Request) -> web.Response:
    hub = _hub(request)
    if hub is None:
        return web.Response(status=404)
    cialo = await request.content.read(L.MAKS_KAWALEK + 2048)
    k = L.sprawdz(hub.klucz, dict(request.query), cialo)
    if k is None:
        return web.Response(status=404)
    ile = await hub.logi.kawalek(k)
    return web.Response(body=L.odpowiedz(hub.klucz, k, ile), content_type="application/octet-stream",
                    headers={"Cache-Control": "no-store"})


def _awaria(kanal: str, tekst: str) -> list[dict]:
    return [{"title1": "HA: BŁĄD KANAŁU", "title2": f"Kanał {kanal}: {tekst}",
             "onscreen": f"Kanał {kanal}: {tekst}.", "save": False, "bell": False}]


class KanalView(HomeAssistantView):
    """OCW wysyła POST na /api/leafmod/k/<token>/<kanał> (dawniej /api/leaf_kanaly/...)."""
    requires_auth = False          # OCW nie wysyła tokenu HA – zabezpiecza token w ścieżce

    def __init__(self, url: str, stary: bool) -> None:
        self.url = url
        self.name = "api:leafmod:kanal" + (":stary" if stary else "")

    async def _obsluz(self, request, token, kanal, payload):
        hub = _hub(request)
        if hub is None or not hub.token or not hmac.compare_digest(token, hub.token) or kanal not in KANALY:
            return web.Response(status=404)            # 404, a nie 401 – bez blokad IP
        hass: HomeAssistant = request.app["hass"]
        try:
            slides = await asyncio.wait_for(hass.async_add_executor_job(hub.kanaly.obsluz, kanal, payload), 9)
        except asyncio.TimeoutError:                   # OCW czeka 10 s
            _LOGGER.warning("kanał %s: nie zdążył w 9 s", kanal)
            slides = _awaria(kanal, "przekroczono czas")
        return self.json(slides)

    async def post(self, request: web.Request, token: str, kanal: str):
        try:
            payload = await request.json()
        except ValueError:
            payload = {}
        return await self._obsluz(request, token, kanal, payload if isinstance(payload, dict) else {})

    async def get(self, request: web.Request, token: str, kanal: str):
        """Test z przeglądarki: ten sam kanał, ale bez lokalizacji auta."""
        if "favicon" in request.query:
            return web.Response(status=404)
        return await self._obsluz(request, token, kanal, {})


_STRONA_RE = re.compile(r"^(raport\.html|\d\d-(jazda|ladowanie)\.html|przejazdy\.csv)$")


class PanelApiView(HomeAssistantView):
    """Dane dla panelu w pasku bocznym (z uwierzytelnieniem HA)."""
    url = URL_PANEL_API
    name = "api:leafmod:panel"
    requires_auth = True

    async def get(self, request: web.Request, co: str):
        hub = _hub(request)
        if hub is None:
            return web.Response(status=404)
        hass: HomeAssistant = request.app["hass"]
        lg = hub.logi
        if co == "stan":
            return self.json({
                "pliki": lg.lista_plikow(), "wysylki": lg.wysylki[::-1], "przejazdy": lg.przejazdy[::-1],
                "analiza_czas": lg.analiza_czas, "biezaca": lg.biezaca,
                "alerty": {"aktywne": list(hub.alerty.aktywne.values()), "ostatnie_odpytanie": hub.alerty.ostatnie_odpytanie,
                           "aku": hub.alerty.aku},
                "kanaly": hub.kanaly.ostatnie,
            })
        if co == "plik":
            n = request.query.get("nazwa", "")
            if not L.NAZWA_RE.match(n) or n not in lg.pliki:
                return web.Response(status=404)
            p = os.path.join(lg.katalog, n)
            ogon = int(request.query.get("ogon", "0") or 0)
            if ogon:
                def czytaj():
                    with open(p, "rb") as f:
                        f.seek(0, 2)
                        f.seek(max(0, f.tell() - min(ogon, 1 << 20)))
                        return f.read()
                return web.Response(body=await hass.async_add_executor_job(czytaj), content_type="text/plain", charset="utf-8")
            return web.FileResponse(p, headers={"Content-Disposition": f'attachment; filename="{n}"'})
        if co == "raport":
            n = request.query.get("strona", "raport.html")
            if not _STRONA_RE.match(n):
                return web.Response(status=404)
            p = os.path.join(lg.raport_dir, n)
            if not await hass.async_add_executor_job(os.path.exists, p):
                return web.Response(status=404, text="Raport jeszcze nie powstał – wyślij logi z auta.")
            return web.FileResponse(p, headers={"Content-Type": mimetypes.guess_type(n)[0] or "text/html"})
        return web.Response(status=404)

    async def post(self, request: web.Request, co: str):
        hub = _hub(request)
        if hub is None or co != "analizuj":
            return web.Response(status=404)
        await hub.logi.analizuj()
        return self.json({"ok": True, "przejazdow": len(hub.logi.przejazdy)})
