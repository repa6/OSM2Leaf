"""Testy integracji Leafmod (pytest-homeassistant-custom-component).

  pip install pytest-homeassistant-custom-component
  pytest leafmod/ha/testy -q        # z katalogu głównego forka
Pliki z karty do testu logów: zmienna LEAFMOD_LOGI (katalog z WB_CAN.TXT i WBFAST.TXT), inaczej sztuczne dane.
"""
import os
import time

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.leafmod import logi_protokol as L
from custom_components.leafmod.const import DOMAIN

KLUCZ = "11" * 32
TOKEN = "t" * 30


async def _wejscie(hass, opcje=None):
    await async_setup_component(hass, "http", {})
    e = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={"klucz": KLUCZ, "token": TOKEN},
                        options={"kanaly": {}, "wh_gid": 80, "logi_maks_mb": 200, "zgodnosc": True, **(opcje or {})})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    return e


async def test_flow(hass):
    await async_setup_component(hass, "http", {})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert r["type"] == "form"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klucz": "zz"})
    assert r["errors"] == {"klucz": "zly_klucz"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] == "create_entry" and len(r["data"]["klucz"]) == 64 and len(r["data"]["token"]) >= 24


async def test_alerty(hass, hass_client_no_auth):
    await _wejscie(hass)
    await hass.services.async_call(DOMAIN, "wyslij_alert", {"tytul": "Test", "tekst": "abc", "id": "x1"}, blocking=True)
    assert hass.services.has_service("leaf_alerty", "wyslij")
    c = await hass_client_no_auth()
    k = bytes.fromhex(KLUCZ)
    n = os.urandom(12)
    for url in ("/api/leafmod/a", "/api/leaf_alerty/p"):
        tag = ChaCha20Poly1305(k).encrypt(n, b"", b"LA1q|" + n.hex().encode() + b"|" + b"|a=a0c8c321")
        r = await c.get(url, params={"v": "1", "n": n.hex(), "s": "", "a": "a0c8c321", "m": tag.hex()})
        assert r.status == 200
        b = await r.read()
        tresc = ChaCha20Poly1305(k).decrypt(b[:12], b[12:], b"LA1r|" + n)
        assert b"A x1\t1\t15\tTest\tabc" in tresc
    r = await c.get("/api/leafmod/a", params={"v": "1", "n": n.hex(), "s": "", "m": "00" * 16})
    assert r.status == 404
    await hass.async_block_till_done()
    assert hass.states.get("sensor.leaf_12v_przed_ready").state == "10.0"
    assert hass.states.get("sensor.leaf_alerty_aktywne").state == "1"


def _dane():
    d = os.environ.get("LEAFMOD_LOGI")
    if d:
        return {n: open(os.path.join(d, n), "rb").read() for n in ("WB_CAN.TXT", "WBFAST.TXT")}
    return {"WB_CAN.TXT": b"=== WB leafspy start 2026-12-27 13:20\r\n" + b"x" * 100000, "wba.log": b"log\r\n" * 3000}


async def _wyslij(c, k, plik, gen, off, dane, url="/api/leafmod/l"):
    n = os.urandom(12)
    q, body = L.zapytanie(k, n, plik, gen, off, dane)
    r = await c.post(url, params=q, data=body)
    assert r.status == 200
    b = await r.read()
    odp = ChaCha20Poly1305(k).decrypt(b[:12], b[12:], b"LL1r|" + n)
    return int(odp.split()[1])


async def test_logi(hass, hass_client_no_auth, hass_client):
    await _wejscie(hass)
    c = await hass_client_no_auth()
    k = bytes.fromhex(KLUCZ)
    dane = _dane()
    t0 = time.time()
    for plik, d in dane.items():
        assert await _wyslij(c, k, plik, 0, 0, b"") == 0         # pytanie o stan
        off = 0
        while off < len(d):
            kaw = d[off:off + 32768]
            ile = await _wyslij(c, k, plik, 0, off, kaw)
            assert ile == off + len(kaw)
            off = ile
        assert await _wyslij(c, k, plik, 0, 0, d[:100]) == len(d)   # powtórka: HA już ma, nic nie dopisuje
    # przeskok: auto ma za duży offset -> HA prosi od swojego miejsca
    assert await _wyslij(c, k, "wba.log", 0, 999999999, b"zz") == len(dane.get("wba.log", b""))
    # nowa generacja (log obcięty na karcie) - doklejona na końcu
    assert await _wyslij(c, k, "NOWY.LOG", 0, 0, b"a" * 10) == 10
    assert await _wyslij(c, k, "NOWY.LOG", 1, 0, b"b" * 5, url="/api/leaf_alerty/p") == 5    # logi na adresie alertów
    await _wyslij(c, k, "KONIEC", 0, 0, b"")
    await hass.async_block_till_done()
    print("wysłanie: %.1f s" % (time.time() - t0))
    hub = hass.data[DOMAIN]["hub"]
    for plik, d in dane.items():
        assert open(os.path.join(hub.logi.katalog, plik), "rb").read() == d
    assert open(os.path.join(hub.logi.katalog, "NOWY.LOG"), "rb").read() == b"a" * 10 + b"b" * 5
    assert len(hub.logi.wysylki) == 1
    a = await hass_client()
    r = await a.get("/api/leafmod/panel/stan")
    assert r.status == 200
    s = await r.json()
    assert {p["nazwa"] for p in s["pliki"]} >= set(dane)
    if os.environ.get("LEAFMOD_LOGI"):
        assert len(s["przejazdy"]) > 5
        assert float(hass.states.get("sensor.leaf_ostatnia_jazda_dystans").state) > 0
        r = await a.get("/api/leafmod/panel/raport", params={"strona": "raport.html"})
        assert r.status == 200 and "<svg" in await r.text()
    r = await a.get("/api/leafmod/panel/plik", params={"nazwa": "NOWY.LOG", "ogon": "4"})
    assert await r.text() == "bbbb"
    r = await a.get("/api/leafmod/panel/plik", params={"nazwa": "../secrets.yaml"})
    assert r.status in (400, 404)
    r = await a.get("/api/leafmod/panel/plik", params={"nazwa": "secrets.yaml"})
    assert r.status == 404


async def test_kanaly(hass, hass_client_no_auth):
    await _wejscie(hass, {"kanaly": {"brama": {"encja": "script.brama", "czujnik": "binary_sensor.brama", "promien_m": 500}}})
    hass.states.async_set("binary_sensor.brama", "off")
    hass.config.latitude, hass.config.longitude = 50.1, 19.8
    c = await hass_client_no_auth()
    r = await c.get(f"/api/leafmod/k/{TOKEN}/test")
    assert r.status == 200 and isinstance(await r.json(), list)
    r = await c.get(f"/api/leaf_kanaly/{TOKEN}/dom")             # bez sekcji: slajd z informacją
    assert r.status == 200 and "brak ustawień" in (await r.json())[0]["title2"]
    r = await c.get(f"/api/leafmod/k/zly{TOKEN}/test")
    assert r.status == 404
    wolania = []
    hass.services.async_register("script", "brama", lambda call: None)
    hass.services.async_register("script", "turn_on", lambda call: wolania.append(call.data))
    hub = hass.data[DOMAIN]["hub"]
    st = hass.states.get("binary_sensor.brama")
    st.last_changed = st.last_changed.replace(year=2020)      # brama stoi od dawna
    r = await c.post(f"/api/leafmod/k/{TOKEN}/brama", json={"lat": 50.1001, "lon": 19.8})
    assert r.status == 200
    await hass.async_block_till_done()
    assert wolania and wolania[0]["entity_id"] == "script.brama"
    r = await c.post(f"/api/leafmod/k/{TOKEN}/brama", json={"lat": 50.1001, "lon": 19.8})   # zaraz drugi raz: odstęp
    assert "cooldown" in str(await r.json()) or r.status == 200
