#!/usr/bin/env python3
"""Katalog ładowarek na kartę nawigacji (ekran „Ładowarki w pobliżu”, wb_ladowarki.dll).

Źródła (publiczne, tylko odczyt):
  * EIPA (UDT): rejestr ustawowy. Lista wszystkich baz ładowania jest w stronie głównej mapy
    eipa.udt.gov.pl, szczegóły bazy (nazwa, operator, adres, złącza z mocą) z /ajax/pool_html/<id>,
    pamiętane w katalogu danych i odświeżane co 30 dni.
  * OpenStreetMap (poza Polską): amenity=charging_station z tego samego wyciągu Geofabrik, z którego
    kreator robi mapę (polecenie „osm”). Bez cen i bez stanu na żywo; złącza i moc z tagów socket:*.
  * Elocity: stacje na systemie Elocity (Lidl, Noxo, Interparking, Budimex…), których część nie ma w EIPA.
    Te same zapytania co mapa portalu zaplac.elo.city; klucz API jest wbudowany w stronę portalu
    i pobierany z niej przy każdym uruchomieniu (nigdzie go nie zapisujemy).

Polecenia:
  ladowarki.py pobierz [--katalog DIR]          pobiera dane do DIR (domyślnie ~/leaf/ladowarki)
  ladowarki.py osm KRAJ.osm.pbf -o STACJE.json   stacje z wyciągu OSM (potrzebny pyosmium, np. venv osm2clarion)
  ladowarki.py zbuduj -o WBLAD.BIN [--zlacza chademo,ccs,ac] [--katalog DIR] [--osm STACJE.json ...]
  ladowarki.py pokaz WBLAD.BIN LAT LON          najbliższe stacje z pliku (sprawdzenie na PC)
  ladowarki.py test -o WBLAD.BIN                mały katalog testowy (okolice Krakowa)

Format WBLAD.BIN (little-endian):
  nagłówek 64 B: 'WBLD', u16 wersja=3, u16 rozmiar rekordu=28, u32 liczba, u32 offset rekordów,
                 u32 offset napisów, u32 długość napisów, u32 filtr złączy, char[16] data, u32 z EIPA, u32 z Elocity
  rekord 28 B:   i32 szer., i32 dł. (1/512 sekundy kątowej, jak OBJ_GpsInfo), u32 offset napisu,
                 u16 kW CCS, u8 kW CHAdeMO, u8 kW AC, u8 złącza, u8 punkty, u8 źródło, u8 flagi,
                 u16 cena AC, u16 cena DC (grosze za kWh, 0xffff = brak; stan z dnia pobrania),
                 u32 id bazy EIPA (0 = stacja tylko z Elocity; do stanu na żywo)
  napisy:        UTF-8 "nazwa\\0operator\\0adres\\0" (tylko ASCII i polskie litery, jak czcionka ekranu)
Złącza: 1 CHAdeMO, 2 CCS, 4 AC gniazdo Type 2, 8 AC z kablem Type 2, 16 AC Type 1.
Źródło (bity): 1 EIPA, 2 Elocity, 4 OpenStreetMap.  Flagi: 1 terminal płatniczy.
"""
import argparse
import datetime
import json
import math
import os
import re
import struct
import sys
import time
import html
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (leafmod; katalog ladowarek na karte nawigacji)"
ELO_WEB = "https://zaplac.elo.city/"
POLSKA = (49.0, 14.1, 54.9, 24.2)          # prostokąt: szer. min, dł. min, szer. max, dł. max
K_CHADEMO, K_CCS, K_AC_GN, K_AC_T2, K_AC_T1 = 1, 2, 4, 8, 16
ZLACZA = {"chademo": K_CHADEMO, "ccs": K_CCS, "ac": K_AC_GN, "ac_t1": K_AC_T1, "ac_t2_kabel": K_AC_T2}
JEDN = 1843200                             # 1/512" na stopień
REC = struct.Struct("<iiIHBBBBBBHHI")
BRAK_CENY = 0xffff
DOM = os.path.join(os.path.expanduser("~"), "leaf", "ladowarki")
PL = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def _get(url, hdr=None, timeout=60):
    r = urllib.request.Request(url, headers={"User-Agent": UA, **(hdr or {})})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return f.read()


ZAMIANY = {"ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "œ": "oe", "Œ": "OE",
           "đ": "d", "Đ": "D", "þ": "th", "Þ": "Th", "ð": "d", "Ð": "D", "ı": "i", "ħ": "h"}   # bez rozkładu NFKD


def czysc(s):
    """Napis do czcionki ekranu: ASCII + polskie litery, reszta bez znaków diakrytycznych."""
    s = re.sub(r"\s+", " ", (s or "").replace("\u00a0", " ")).strip()
    out = []
    for ch in s:
        if ch in PL or 32 <= ord(ch) < 127:
            out.append(ch)
        elif ch in "–—":
            out.append("-")
        elif ch in "„”“\"«»":
            out.append('"')
        elif ch in "’‘`´":
            out.append("'")
        elif ch in ZAMIANY:
            out.append(ZAMIANY[ch])
        else:
            d = unicodedata.normalize("NFKD", ch)
            d = "".join(c for c in d if 32 <= ord(c) < 127)
            out.append(d)
    return "".join(out).strip()


# ------------------------------------------------------------------ EIPA

# Mapa EIPA ma w stronie głównej listę wszystkich baz ładowania („let pools = [...]”: id, położenie,
# kody złączy, moc maks.), a szczegóły bazy (nazwa, operator, adres, złącza z mocą) zwraca /ajax/pool_html/<id>.
# Kody złączy sprawdzone na szczegółach baz (24.12.2026):
KOD_EIPA = {10: K_AC_GN, 17: K_AC_T2, 11: K_CHADEMO, 29: K_CCS, 30: K_CCS, 19: K_AC_T1, 20: K_AC_T1}
XHR = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
# wzorce z leaf_ladowarki.py (AppDaemon, kanał ładowarek)
_RE_PUNKT = re.compile(r'id="point_(\d+)"')
_RE_ZLACZE = re.compile(r"(CHADEMO|IEC-62196-[A-Z0-9-]+)\s*\((\d+(?:[.,]\d+)?)&nbsp;kW\)")
_RE_CENA = re.compile(r"Cennik</small>\s*<small>\s*([\d.,]+)\s*zł&nbsp;/&nbsp;kWh")
_RE_OPER = re.compile(r"Nazwa operatora</small>.*?&nbsp;([^<]+)<", re.S)
_RE_ADRES = re.compile(r"Nazwa i adres</small>.*?&nbsp;([^<]+)<", re.S)
_SUFIKSY = re.compile(
    r"\s*(spółka z ograniczoną odpowiedzialnością|spółka komandytowa|spółka akcyjna|spółka jawna|"
    r"sp\.\s*z\s*o\.\s*o\.?|sp\.\s*k\.?|s\.\s*a\.?|sp\.\s*j\.?|\bpl\b)\s*", re.IGNORECASE)


def kat_eipa(nazwa):
    n = nazwa.upper()
    if n == "CHADEMO":
        return K_CHADEMO
    if "COMBO" in n:
        return K_CCS
    if n.startswith("IEC-62196-T2"):
        return K_AC_T2 if n.endswith("-CABLE") and "NOCABLE" not in n else K_AC_GN
    if n.startswith("IEC-62196-T1"):
        return K_AC_T1
    return 0


def krotki_operator(nazwa):
    s = _SUFIKSY.sub(" ", nazwa or "").strip(" ,.-")
    s = re.sub(r"\s{2,}", " ", s)
    if s.isupper() and len(s) >= 4:
        s = s.title()
    return s


def krotka_nazwa(nazwa):
    s = re.sub(r"\s*\(\d+\)\s*$", "", (nazwa or "").strip())
    s = re.sub(r"^ORLEN Stacja Paliw\s*", "Orlen ", s, flags=re.I)
    s = re.sub(r"\s*S[ŁL]\s?\d{3,5}\b", "", s)
    return re.sub(r"\s{2,}", " ", s).strip(" ,-")


def bez_kodu(adres):
    a = re.sub(r"\b\d{2}-\d{3}\s+", "", adres or "")
    a = re.sub(r"\s+(_+|N/A|-)(?=,|$)", "", a)
    a = re.sub(r"\s+-\s*,", ",", a)
    czesci = []
    for c in (x.strip(" -") for x in a.split(",")):
        if c and c not in czesci:          # EIPA często powtarza adres dwa razy
            czesci.append(c)
    return ", ".join(czesci)


def jak_adres(nazwa):
    return bool(re.search(r"\d{2}-\d{3}", nazwa or "")) or not (nazwa or "").strip()


def lista_eipa():
    h = _get("https://eipa.udt.gov.pl/", timeout=120).decode("utf-8", "replace")
    m = re.search(r"let pools\s*=\s*(\[.*?\]);", h, re.S)
    if not m:
        raise RuntimeError("EIPA: nie znaleziono listy baz na stronie głównej")
    return [p for p in json.loads(m.group(1)) if p.get("charging") and not p.get("suspended")]


def parsuj_pule(j):
    """Odpowiedź /ajax/pool_html/<id> -> nazwa, operator, adres, maks. kW na rodzaj złącza, liczba punktów."""
    h = j.get("html") or ""
    tytul = html.unescape((j.get("title") or "").split(" / ")[0]).strip()
    oper, adres = _RE_OPER.search(h), _RE_ADRES.search(h)
    kw, maska, ceny = {"cha": 0, "ccs": 0, "ac": 0}, 0, {"ac": None, "dc": None}
    starty = list(_RE_PUNKT.finditer(h))
    kawalki = [h[m.end(): starty[i + 1].start() if i + 1 < len(starty) else len(h)] for i, m in enumerate(starty)] or [h]
    for kaw in kawalki:
        rodzaj = None
        for z, moc in _RE_ZLACZE.findall(kaw):
            k = kat_eipa(z)
            if not k:
                continue
            maska |= k
            klucz = "cha" if k == K_CHADEMO else "ccs" if k == K_CCS else "ac"
            kw[klucz] = max(kw[klucz], float(moc.replace(",", ".")))
            rodzaj = "dc" if k in (K_CHADEMO, K_CCS) else (rodzaj or "ac")
        c = _RE_CENA.search(kaw)
        if rodzaj and c:
            v = float(c.group(1).replace(",", "."))
            if ceny[rodzaj] is None or v < ceny[rodzaj]:
                ceny[rodzaj] = v
    return {"nazwa": tytul, "operator": html.unescape(oper.group(1)).strip() if oper else "",
            "adres": html.unescape(adres.group(1)).strip() if adres else "", "kw": kw, "zlacza": maska,
            "punkty": len(set(_RE_PUNKT.findall(h))), "ceny": ceny}


def stacja_eipa(p, d):
    """Baza z listy mapy + szczegóły (albo None, gdy szczegółów brak) -> stacja."""
    maska = 0
    for k in (p.get("connector_interfaces") or "").split(";"):
        if k.isdigit():
            maska |= KOD_EIPA.get(int(k), 0)
    kw = {"cha": 0, "ccs": 0, "ac": 0}
    nazwa = oper = adres = ""
    punkty = 0
    ceny = {"ac": None, "dc": None}
    if d:
        ceny = d.get("ceny") or ceny
        maska |= d["zlacza"]
        kw, punkty = d["kw"], d["punkty"]
        adres = bez_kodu(d["adres"])
        nazwa = krotka_nazwa(d["nazwa"])
        if jak_adres(nazwa) or bez_kodu(nazwa) == adres:
            nazwa = ""
        pierwszy = adres.split(",")[0].strip().lower()
        if "," in adres and pierwszy in (nazwa.lower(), bez_kodu(d["nazwa"]).lower()) or re.search(r"\bs[łl]\s?\d{3,5}\b", pierwszy):
            adres = adres.split(",", 1)[1].strip()
        oper = krotki_operator(d["operator"])
    else:
        mx = (p.get("power_range") or {}).get("max") or 0
        if maska & K_CHADEMO:
            kw["cha"] = min(mx, 62.5)
        if maska & K_CCS:
            kw["ccs"] = mx
        if maska & (K_AC_GN | K_AC_T2 | K_AC_T1):
            kw["ac"] = min(mx, 43)
    return {"lat": float(p["latitude"]), "lon": float(p["longitude"]), "nazwa": czysc(nazwa),
            "operator": czysc(oper), "adres": czysc(adres), "zlacza": maska, "kw": kw, "punkty": punkty,
            "zrodlo": 1, "flagi": 0, "ceny": dict(ceny), "eipa": int(p["id"])}


# ------------------------------------------------------------------ Elocity

def kat_elocity(connector_type, has_cable):
    t = (connector_type or "").upper()
    if t == "CHADEMO":
        return K_CHADEMO
    if t.startswith("CCS"):
        return K_CCS
    if t == "TYPE_2":
        return K_AC_T2 if has_cable else K_AC_GN
    if t == "TYPE_1":
        return K_AC_T1
    return 0


class Elocity:
    def __init__(self, log=print):
        self.log = log
        strona = _get(ELO_WEB).decode("utf-8", "replace")
        js = re.search(r'src="(/assets/index-[^"]+\.js)"', strona)
        if not js:
            raise RuntimeError("Elocity: nie znaleziono skryptu portalu")
        kod = _get(ELO_WEB.rstrip("/") + js.group(1), timeout=60).decode("utf-8", "replace")
        url = re.search(r'API_URL:"([^"]+)"', kod)
        key = re.search(r'API_KEY:"([^"]+)"', kod)
        if not (url and key):
            raise RuntimeError("Elocity: nie znaleziono adresu/klucza API w portalu")
        self.api, self.hdr = url.group(1).rstrip("/"), {"Api-Key": key.group(1), "Accept": "application/json"}

    def _json(self, sciezka, timeout=20, proby=3):
        for i in range(proby):
            try:
                return json.loads(_get(self.api + sciezka, self.hdr, timeout))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and i + 1 < proby:
                    time.sleep(2 + 3 * i)
                    continue
                raise
            except OSError:
                if i + 1 < proby:
                    time.sleep(2 + 3 * i)
                    continue
                raise

    def lista(self, s0, d0, s1, d1):
        items, nxt = [], None
        for _ in range(50):
            q = f"/ad-hoc/chargers?fromLat={s0:.5f}&fromLng={d0:.5f}&toLat={s1:.5f}&toLng={d1:.5f}"
            if nxt:
                q += "&nextKey=" + urllib.parse.quote(str(nxt), safe="")
            j = self._json(q)
            items += j.get("items") or []
            nxt = j.get("next_key")
            if not nxt:
                break
        return items

    def lokalizacja(self, lat, lng):
        return self._json(f"/ad-hoc/location/{lat}/{lng}")


def surowe_elocity(j):
    """Z odpowiedzi /ad-hoc/location tylko to, czego potrzebuje katalog (bez cenników: plik 20x mniejszy)."""
    out = []
    for c in j.get("chargers") or []:
        a = c.get("address") or {}
        out.append({"name": c.get("name"), "operator_name": c.get("operator_name"), "has_terminal": c.get("has_terminal"),
                    "address": {k: a.get(k) for k in ("street", "street_apartment_number", "city", "lat", "lng")},
                    "ports": [dict({k: p.get(k) for k in ("connector_type", "has_cable", "power")}, cena=cena_portu(p))
                              for p in c.get("ports") or []]})
    return out


def cena_portu(p):
    """zł/kWh z cennika portu Elocity: poniedziałek w południe (typowa cena), None gdy brak."""
    if "cena" in p:
        return p["cena"]
    cl = p.get("price_list_v2") or {}
    if cl.get("is_free"):
        return 0.0
    tabs = cl.get("tabs") or []
    tab = next((t for t in tabs if t.get("day_of_week") == "MONDAY"), tabs[0] if tabs else None)
    for t in (tab or {}).get("templates") or []:
        if (t.get("from_time") or "00:00") <= "12:00" < (t.get("to_time") or "24:00"):
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*PLN/kWh", " ".join(t.get("belt") or []))
            if m:
                return float(m.group(1).replace(",", "."))
    return None


def stacje_elocity(j):
    """Szczegóły lokalizacji Elocity -> lista stacji jak ze stacja_eipa."""
    out = []
    for c in (j if isinstance(j, list) else j.get("chargers") or []):
        a = c.get("address") or {}
        if a.get("lat") is None or a.get("lng") is None:
            continue
        maska, kw, ceny = 0, {"cha": 0, "ccs": 0, "ac": 0}, {"ac": None, "dc": None}
        for p in c.get("ports") or []:
            k = kat_elocity(p.get("connector_type"), p.get("has_cable"))
            if not k:
                continue
            maska |= k
            klucz = "cha" if k == K_CHADEMO else "ccs" if k == K_CCS else "ac"
            r = "dc" if k in (K_CHADEMO, K_CCS) else "ac"
            v = cena_portu(p)
            if v is not None and (ceny[r] is None or v < ceny[r]):
                ceny[r] = v
            try:
                kw[klucz] = max(kw[klucz], float(p.get("power") or 0))
            except (TypeError, ValueError):
                pass
        if not maska:
            continue
        ulica = " ".join(x for x in (a.get("street"), a.get("street_apartment_number")) if x and x.strip("- "))
        out.append({"lat": float(a["lat"]), "lon": float(a["lng"]), "nazwa": czysc(krotka_nazwa(c.get("name"))),
                    "operator": czysc(krotki_operator(c.get("operator_name"))),
                    "adres": czysc(", ".join(x for x in (ulica, a.get("city")) if x)),
                    "zlacza": maska, "kw": kw, "punkty": len(c.get("ports") or []), "zrodlo": 2,
                    "flagi": 1 if c.get("has_terminal") else 0, "ceny": ceny, "eipa": 0})
    return out


def _pamiec(sciezka):
    try:
        return json.load(open(sciezka, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _zapisz_json(d, sciezka):
    tmp = sciezka + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, sciezka)


def _szczegoly(klucze, pobierz_jeden, pam, sciezka, opis, log, rownolegle=4, ttl=30 * 86400, wazny=lambda d: True):
    """Uzupełnia pam {klucz: {t, d}} o brakujące i stare wpisy; zapis co 500, żeby przerwane pobieranie
    nie przepadło."""
    teraz = time.time()
    braki = [k for k in klucze if k not in pam or teraz - pam[k]["t"] > ttl or not wazny(pam[k]["d"])]
    if braki:
        log(f"{opis}: pobieram szczegóły {len(braki)} z {len(klucze)} (pierwszy raz kilka minut)")
    bledy = 0

    def jeden(k):
        try:
            return k, pobierz_jeden(k)
        except Exception as e:  # noqa: BLE001 - jedna pozycja nie może zatrzymać całości
            return k, e
    with ThreadPoolExecutor(rownolegle) as ex:
        for i, (k, d) in enumerate(ex.map(jeden, braki), 1):
            if isinstance(d, Exception):
                bledy += 1
            else:
                pam[k] = {"t": teraz, "d": d}
            if i % 500 == 0:
                _zapisz_json(pam, sciezka)
                log(f"  {opis}: {i}/{len(braki)}")
    for k in [k for k in pam if k not in klucze]:
        del pam[k]
    _zapisz_json(pam, sciezka)
    if bledy:
        log(f"  {opis}: {bledy} pozycji bez szczegółów (spróbuję przy następnym pobieraniu)")


def pobierz(katalog, log=print):
    os.makedirs(katalog, exist_ok=True)
    t = time.time()
    pule = lista_eipa()
    _zapisz_json(pule, os.path.join(katalog, "eipa_pule.json"))
    log(f"EIPA: {len(pule)} czynnych baz ładowania ({time.time() - t:.0f} s)")
    sc = os.path.join(katalog, "eipa_szczegoly.json")

    def pula(pid):
        return parsuj_pule(json.loads(_get(f"https://eipa.udt.gov.pl/ajax/pool_html/{pid}", XHR, 30)))
    _szczegoly([str(p["id"]) for p in pule], pula, _pamiec(sc), sc, "EIPA", log,
               wazny=lambda d: "ceny" in d)          # wpisy sprzed 0.6.5 nie mają cen

    t = time.time()
    elo = Elocity(log)
    s0, d0, s1, d1 = POLSKA
    pozycje = {i["uuid"]: i for i in elo.lista(s0, d0, s1, d1) if i.get("uuid")}
    wlasne = sorted({f"{i['lat']}/{i['lng']}" for i in pozycje.values() if not i.get("is_roaming")})
    log(f"Elocity: {len(pozycje)} ładowarek, na systemie Elocity {len(wlasne)} lokalizacji ({time.time() - t:.0f} s)")
    sc = os.path.join(katalog, "elocity_lokalizacje.json")
    pam = _pamiec(sc)
    for v in pam.values():                     # starszy format: surowa odpowiedź API
        if isinstance(v.get("d"), dict):
            v["d"] = surowe_elocity(v["d"])
    _szczegoly(wlasne, lambda k: surowe_elocity(elo.lokalizacja(*k.split("/"))), pam, sc, "Elocity", log)
    with open(os.path.join(katalog, "pobrano.txt"), "w") as f:
        f.write(datetime.date.today().isoformat() + "\n")


# ------------------------------------------------------------------ OpenStreetMap

OSM_GNIAZDA = {"chademo": K_CHADEMO, "type2_combo": K_CCS, "type1_combo": K_CCS,
               "type2": K_AC_GN, "type2_cable": K_AC_T2, "type1": K_AC_T1}


def _moc_kw(v):
    """'50 kW', '22kW', '7400 W', '50;22 kW', '3.7' -> największa moc w kW (0 = brak)"""
    best = 0.0
    for cz in re.split(r"[;/]", v or ""):
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kw|w|kva)?", cz.strip(), re.I)
        if not m:
            continue
        x = float(m.group(1).replace(",", "."))
        jedn = (m.group(2) or "").lower()
        if jedn == "w" or (not jedn and x > 1000):
            x /= 1000
        best = max(best, x)
    return best


def _liczba(v):
    m = re.match(r"\s*(\d+)", v or "")
    return int(m.group(1)) if m else 0


def stacja_osm(t, lat, lon):
    """Tagi OSM amenity=charging_station -> stacja (None: prywatna, rowerowa, nieczynna)."""
    if t.get("amenity") != "charging_station":
        return None
    if t.get("access") in ("private", "no", "customers") or t.get("motorcar") == "no":
        return None
    if t.get("disused") == "yes" or t.get("operational_status") in ("closed", "out_of_order"):
        return None
    maska, ile = 0, 0
    kw = {"cha": 0, "ccs": 0, "ac": 0}
    for g, bit in OSM_GNIAZDA.items():
        v = t.get("socket:" + g)
        if v is None or v in ("no", "0"):
            continue
        maska |= bit
        ile += _liczba(v) or 1
        r = "cha" if bit == K_CHADEMO else "ccs" if bit == K_CCS else "ac"
        kw[r] = max(kw[r], _moc_kw(t.get("socket:%s:output" % g)))
    rodzaje = [r for r, b in (("cha", K_CHADEMO), ("ccs", K_CCS), ("ac", K_AC_GN | K_AC_T2 | K_AC_T1)) if maska & b]
    ogolna = _moc_kw(t.get("charging_station:output") or t.get("maxpower") or "")
    if len(rodzaje) == 1 and not kw[rodzaje[0]] and ogolna:
        kw[rodzaje[0]] = ogolna
    if not maska and (t.get("bicycle") == "yes" or t.get("scooter") == "yes") and t.get("motorcar") != "yes":
        return None
    kw["cha"] = min(kw["cha"], 62.5)
    kw["ac"] = min(kw["ac"], 43)
    ulica = t.get("addr:street") or t.get("addr:place") or ""
    if ulica and t.get("addr:housenumber"):
        ulica += " " + t["addr:housenumber"]
    adres = ", ".join(x for x in (ulica, t.get("addr:city") or "") if x)
    karta = any(t.get(k) == "yes" for k in ("payment:credit_cards", "payment:debit_cards", "payment:contactless",
                                              "payment:visa", "payment:mastercard"))
    nazwa = t.get("name") or ""
    oper = t.get("operator") or t.get("network") or t.get("brand") or ""
    if nazwa.lower() == oper.lower():
        nazwa = ""
    return {"lat": round(lat, 7), "lon": round(lon, 7), "nazwa": czysc(nazwa), "operator": czysc(oper),
            "adres": czysc(adres), "zlacza": maska, "kw": kw, "punkty": _liczba(t.get("capacity")) or ile,
            "zrodlo": 4, "flagi": 1 if karta else 0, "ceny": {"ac": None, "dc": None}, "eipa": 0}


def wyciag_osm(pbf, wyj, log=print):
    """Stacje ładowania z wyciągu OSM (węzły i obrysy) -> JSON z listą stacji."""
    import osmium
    import osmium.filter
    out, pominiete = [], 0

    class H(osmium.SimpleHandler):
        def node(self, n):
            nonlocal pominiete
            if n.location.valid():
                s = stacja_osm({x.k: x.v for x in n.tags}, n.location.lat, n.location.lon)
                if s:
                    out.append(s)
                else:
                    pominiete += 1

        def way(self, w):
            nonlocal pominiete
            pkt = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
            if not pkt:
                return
            s = stacja_osm({x.k: x.v for x in w.tags}, sum(p[0] for p in pkt) / len(pkt), sum(p[1] for p in pkt) / len(pkt))
            if s:
                out.append(s)
            else:
                pominiete += 1

    t = time.time()
    H().apply_file(pbf, locations=True, filters=[osmium.filter.TagFilter(("amenity", "charging_station"))])
    _zapisz_json(out, wyj)
    log(f"OSM: {len(out)} stacji ładowania z {os.path.basename(pbf)}, pominięte (prywatne, rowerowe, nieczynne) "
        f"{pominiete}, z CHAdeMO {sum(1 for s in out if s['zlacza'] & K_CHADEMO)}, bez opisu złączy "
        f"{sum(1 for s in out if not s['zlacza'])} ({time.time() - t:.0f} s)")
    return len(out)


# ------------------------------------------------------------------ łączenie i zapis

def odl_m(a, b):
    dy = (a["lat"] - b["lat"]) * 111320.0
    dx = (a["lon"] - b["lon"]) * 111320.0 * math.cos(math.radians(a["lat"]))
    return math.hypot(dx, dy)


def polacz(eipa, elo, prog_m=60):
    """EIPA jako podstawa; stacja Elocity w odległości < prog_m od stacji EIPA uzupełnia ją (terminal,
    złącza, nazwa), dalsza jest dodawana jako nowa."""
    siatka = {}
    for i, s in enumerate(eipa):
        siatka.setdefault((round(s["lat"], 3), round(s["lon"], 3)), []).append(i)
    wynik = [dict(s, ceny=dict(s["ceny"])) for s in eipa]
    dodane = 0
    for s in elo:
        best, bd = None, prog_m
        ks, kd = round(s["lat"], 3), round(s["lon"], 3)
        for a in (-0.001, 0, 0.001):
            for b in (-0.001, 0, 0.001):
                for i in siatka.get((round(ks + a, 3), round(kd + b, 3)), ()):
                    d = odl_m(s, eipa[i])
                    if d < bd:
                        best, bd = i, d
        if best is None:
            wynik.append(dict(s))
            dodane += 1
        else:
            w = wynik[best]
            w["zrodlo"] |= s["zrodlo"]
            w["flagi"] |= s["flagi"]
            w["zlacza"] |= s["zlacza"]
            for k in ("cha", "ccs", "ac"):
                w["kw"][k] = max(w["kw"][k], s["kw"][k])
            w["ceny"] = {r: s["ceny"][r] if s["ceny"][r] is not None else w["ceny"][r] for r in ("ac", "dc")}
            if not w["nazwa"]:
                w["nazwa"] = s["nazwa"]
    return wynik, dodane


def _wspolny_poczatek(a, b):
    n = 0
    while n < min(len(a), len(b)) and a[n].lower() == b[n].lower():
        n += 1
    return re.sub(r"[\s\-,.#/]*\d*$", "", a[:n]).strip()


def scal_bliskie(stacje, prog_m=30):
    """Kilka stacji tego samego operatora w jednym miejscu (np. „Dynamik Krzeszowice 1” i „… 2”) -> jedna."""
    siatka = {}
    for i, s in enumerate(stacje):
        siatka.setdefault((round(s["lat"], 3), round(s["lon"], 3)), []).append(i)
    zjedzone, wynik = set(), []
    for i, s in enumerate(stacje):
        if i in zjedzone:
            continue
        w = dict(s, kw=dict(s["kw"]), ceny=dict(s["ceny"]))
        ks, kd = round(s["lat"], 3), round(s["lon"], 3)
        for a in (-0.001, 0, 0.001):
            for b in (-0.001, 0, 0.001):
                for j in siatka.get((round(ks + a, 3), round(kd + b, 3)), ()):
                    t = stacje[j]
                    if j <= i or j in zjedzone or odl_m(s, t) >= prog_m:
                        continue
                    if s["operator"] and t["operator"] and s["operator"].lower() != t["operator"].lower():
                        continue
                    zjedzone.add(j)
                    w["zlacza"] |= t["zlacza"]
                    w["zrodlo"] |= t["zrodlo"]
                    w["flagi"] |= t["flagi"]
                    w["punkty"] += t["punkty"]
                    for k in ("cha", "ccs", "ac"):
                        w["kw"][k] = max(w["kw"][k], t["kw"][k])
                    for r in ("ac", "dc"):
                        v = [x for x in (w["ceny"][r], t["ceny"][r]) if x is not None]
                        w["ceny"][r] = min(v) if v else None
                    if w["nazwa"] != t["nazwa"]:
                        p = _wspolny_poczatek(w["nazwa"], t["nazwa"])
                        w["nazwa"] = p if len(p) >= 4 else (w["nazwa"] or t["nazwa"])
                    w["operator"] = w["operator"] or t["operator"]
                    w["eipa"] = w.get("eipa") or t.get("eipa", 0)
        wynik.append(w)
    return wynik, len(zjedzone)


def zapisz_bin(stacje, sciezka, filtr=0, data=None):
    data = (data or datetime.date.today().isoformat()).encode()[:16].ljust(16, b"\0")
    stacje = sorted(stacje, key=lambda s: (s["lat"], s["lon"]))
    napisy, rek = bytearray(), bytearray()
    for s in stacje:
        off = len(napisy)
        for x in (s["nazwa"], s["operator"], s["adres"]):
            napisy += x.encode("utf-8")[:120] + b"\0"
        kw = s["kw"]
        rek += REC.pack(round(s["lat"] * JEDN), round(s["lon"] * JEDN), off, min(65535, round(kw["ccs"])),
                        min(255, round(kw["cha"])), min(255, round(kw["ac"])), s["zlacza"] & 0xff,
                        min(255, s["punkty"]), s["zrodlo"], s["flagi"],
                        *[BRAK_CENY if s["ceny"][r] is None else min(65534, round(s["ceny"][r] * 100)) for r in ("ac", "dc")],
                        s.get("eipa", 0))
    n_eipa = sum(1 for s in stacje if s["zrodlo"] & 1)
    n_elo = sum(1 for s in stacje if s["zrodlo"] == 2)
    hdr = struct.pack("<4sHHIIIII16sII", b"WBLD", 3, REC.size, len(stacje), 64, 64 + len(rek), len(napisy),
                      filtr, data, n_eipa, n_elo)
    hdr = hdr.ljust(64, b"\0")
    with open(sciezka, "wb") as f:
        f.write(hdr + bytes(rek) + bytes(napisy))
    return len(stacje), 64 + len(rek) + len(napisy)


def czytaj_bin(sciezka):
    b = open(sciezka, "rb").read()
    mg, ver, rs, n, roff, soff, sl, filtr, data, ne, nl = struct.unpack_from("<4sHHIIIII16sII", b)
    assert mg == b"WBLD" and ver == 3 and rs == REC.size
    out = []
    for i in range(n):
        la, lo, so, kc, kh, ka, m, p, z, fl, ca, cd, ei = REC.unpack_from(b, roff + i * rs)
        nz, op, ad = b[soff + so:].split(b"\0")[:3]
        out.append({"lat": la / JEDN, "lon": lo / JEDN, "nazwa": nz.decode(), "operator": op.decode(),
                    "adres": ad.decode(), "zlacza": m, "kw": {"ccs": kc, "cha": kh, "ac": ka}, "punkty": p,
                    "zrodlo": z, "flagi": fl,
                    "ceny": {"ac": None if ca == BRAK_CENY else ca / 100, "dc": None if cd == BRAK_CENY else cd / 100},
                    "eipa": ei})
    return {"filtr": filtr, "data": data.rstrip(b"\0").decode(), "eipa": ne, "elocity": nl}, out


def zbuduj(katalog, wyj, zlacza=None, log=print, osm=None):
    pule = _pamiec(os.path.join(katalog, "eipa_pule.json"))
    if not pule and not osm:
        raise SystemExit(f"brak danych EIPA w {katalog}: najpierw 'ladowarki.py pobierz' (albo --osm)")
    stacje = []
    if pule:
        sz = _pamiec(os.path.join(katalog, "eipa_szczegoly.json"))
        eipa = [stacja_eipa(p, (sz.get(str(p["id"])) or {}).get("d")) for p in pule]
        eipa = [s for s in eipa if s["zlacza"]]
        log(f"EIPA: {len(eipa)} stacji ze złączami ({sum(1 for p in pule if str(p['id']) in sz)} ze szczegółami)")
        elo = []
        for v in _pamiec(os.path.join(katalog, "elocity_lokalizacje.json")).values():
            elo += stacje_elocity(v["d"])
        stacje, dodane = polacz(eipa, elo)
        log(f"Elocity: {len(elo)} stacji, {dodane} spoza EIPA")
    for plik in osm or []:
        with open(plik) as f:
            o = json.load(f)
        stacje, dodane = polacz(stacje, o)
        log(f"OSM {os.path.basename(plik)}: {len(o)} stacji, {dodane} nowych")
    stacje, scalone = scal_bliskie(stacje)
    log(f"scalone stacje w tym samym miejscu: {scalone}")
    filtr = 0
    for z in zlacza or []:
        filtr |= ZLACZA[z]
    try:
        data = open(os.path.join(katalog, "pobrano.txt")).read().strip()
    except OSError:
        data = None
    n, rozm = zapisz_bin(stacje, wyj, filtr, data)
    log(f"{wyj}: {n} stacji, {rozm // 1024} KB, filtr złączy {filtr}")
    return n


def najblizsze(stacje, lat, lon, filtr=0, ile=7):
    p = {"lat": lat, "lon": lon}
    w = [(odl_m(p, s), s) for s in stacje if not filtr or s["zlacza"] & filtr]
    return sorted(w, key=lambda x: x[0])[:ile]


TEST = [  # (nazwa, operator, adres, lat, lon, złącza, kW cha, kW ccs, kW ac)
    ("Lidl Kraków Wielicka", "Elocity", "ul. Wielicka 59, Kraków", 50.0335, 19.9729, K_CCS | K_AC_GN, 0, 150, 22),
    ("GreenWay Bonarka", "GreenWay", "ul. Kamieńskiego 11, Kraków", 50.0290, 19.9510, K_CHADEMO | K_CCS | K_AC_GN, 50, 50, 22),
    ("Orlen Charge Rynek", "Orlen", "pl. Wszystkich Świętych, Kraków", 50.0590, 19.9380, K_AC_GN, 0, 0, 22),
    ("Powerdot Zabierzów", "Powerdot", "ul. Krakowska 280, Zabierzów", 50.1128, 19.7920, K_CCS | K_CHADEMO, 50, 150, 0),
    ("Tauron Krzeszowice", "Tauron", "Rynek 1, Krzeszowice", 50.1355, 19.6330, K_AC_GN | K_AC_T2, 0, 0, 22),
    ("Noxo Rudawa", "Elocity", "ul. Przemysłowa 1, Rudawa", 50.1215, 19.7210, K_AC_GN, 0, 0, 11),
    ("GO+EAuto Balice", "GO+", "ul. Kapitana Medweckiego 1, Balice", 50.0778, 19.7848, K_CHADEMO | K_CCS, 50, 100, 0),
    ("Ionity Brzezie A4", "Ionity", "MOP Brzezie, A4", 49.9890, 20.2520, K_CCS, 0, 350, 0),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("pobierz")
    a.add_argument("--katalog", default=DOM)
    a = sub.add_parser("zbuduj")
    a.add_argument("-o", required=True)
    a.add_argument("--katalog", default=DOM)
    a.add_argument("--zlacza", default="", help="chademo, ccs, ac (gniazdo Type 2), ac_t1 (kabel Type 1), ac_t2_kabel; domyślnie wszystkie")
    a.add_argument("--osm", action="append", default=[], help="stacje z 'ladowarki.py osm' (można kilka razy)")
    a = sub.add_parser("osm", help="stacje ładowania z wyciągu OSM (.osm.pbf) do pliku JSON")
    a.add_argument("pbf")
    a.add_argument("-o", required=True)
    a = sub.add_parser("pokaz")
    a.add_argument("plik")
    a.add_argument("lat", type=float)
    a.add_argument("lon", type=float)
    a = sub.add_parser("klucz", help="klucz API portalu Elocity do pliku (na kartę, do stanu na żywo)")
    a.add_argument("-o", required=True)
    a = sub.add_parser("test")
    a.add_argument("-o", required=True)
    a.add_argument("--zlacza", default="")
    a = ap.parse_args()
    if a.cmd == "pobierz":
        pobierz(a.katalog)
    elif a.cmd == "zbuduj":
        zbuduj(a.katalog, a.o, [z for z in a.zlacza.split(",") if z], osm=a.osm)
    elif a.cmd == "osm":
        wyciag_osm(a.pbf, a.o)
    elif a.cmd == "pokaz":
        hdr, st = czytaj_bin(a.plik)
        print(f"{len(st)} stacji, dane z {hdr['data']}, filtr {hdr['filtr']}")
        for d, s in najblizsze(st, a.lat, a.lon, hdr["filtr"]):
            print(f"{d / 1000:6.1f} km  {s['nazwa'] or s['operator']:<36.36} {s['adres']:<40.40} z={s['zlacza']} {s['kw']} {s['ceny']}")
    elif a.cmd == "klucz":
        e = Elocity()
        fd = os.open(a.o, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(e.hdr["Api-Key"])
        print(f"{a.o}: klucz zapisany (nie wypisuję go)")
    elif a.cmd == "test":
        st = [{"nazwa": n, "operator": o, "adres": ad, "lat": la, "lon": lo, "zlacza": m,
               "kw": {"cha": kc, "ccs": kcc, "ac": ka}, "punkty": 2, "zrodlo": 1, "flagi": 0,
               "ceny": {"ac": 1.97 if ka else None, "dc": 2.49 if kc or kcc else None}, "eipa": 0}
              for n, o, ad, la, lo, m, kc, kcc, ka in TEST]
        filtr = 0
        for z in [z for z in a.zlacza.split(",") if z]:
            filtr |= ZLACZA[z]
        print(zapisz_bin(st, a.o, filtr, "test"))


if __name__ == "__main__":
    main()
