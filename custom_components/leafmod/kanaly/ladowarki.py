"""Leaf · kanał „ładowarki” – stacje w promieniu od auta, ze statusem i ceną.

Źródła (tylko odczyt, bez logowania):
  * Elocity – publiczny portal płatności bez aplikacji (zaplac.elo.city). Te same
    zapytania, które wykonuje mapa portalu; klucz API jest wbudowany w jego stronę,
    pobieramy go z niej przy starcie i po każdym 401/403. Obejmuje stacje działające
    na systemie Elocity (Lidl, Noxo, Interparking, Budimex…), ze stanem portów i cennikiem.
  * EIPA (UDT) – rejestr ustawowy. Stacje pozostałych operatorów (Orlen, GO+,
    GreenWay, Powerdot…), status punktów z mapy statusów rejestru.

Ograniczenia, o których trzeba pamiętać:
  * EIPA: endpoint „najbliższe” zwraca tylko stacje z co najmniej jednym wolnym
    punktem, dlatego katalog stacji uczy się w tle (siatka zapytań wokół domu
    i auta) i trzyma znane stacje w pamięci podręcznej. Stacja, która nigdy nie
    była wolna, może nie trafić na listę.
  * EIPA: punkt bez raportu w mapie statusów = „brak danych”, nawet jeśli strona
    EIPA pokazuje go jako wolny.
  * Odległość jest w linii prostej, nie po drogach.
  * Endpointy Elocity są nieoficjalne – mogą się zmienić bez ostrzeżenia.

Moduł nie importuje AppDaemona: dostaje funkcję `log` i słownik konfiguracji,
więc da się go testować poza HA.
"""
import html as _html
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait

from . import pogoda as P
from . import slajdy as S

UA = "Mozilla/5.0 (leaf_kanaly; prywatny kanal nawigacji)"
ELO_WEB = "https://zaplac.elo.city/"
EIPA = "https://eipa.udt.gov.pl"
XHR = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}

# ---------------------------------------------------------------- kategorie złączy

CHADEMO, CCS, AC_GNIAZDO, AC_T1, AC_T2_KABEL = (
    "CHADEMO", "CCS", "AC_GNIAZDO", "AC_T1", "AC_T2_KABEL")
NAZWA_KAT = {CHADEMO: "CHAdeMO", CCS: "CCS", AC_GNIAZDO: "AC gniazdo T2",
             AC_T1: "AC kabel T1", AC_T2_KABEL: "AC kabel T2"}
# przełącznik w HA -> kategorie złączy
GRUPY = {"CHADEMO": [CHADEMO], "CCS": [CCS], "AC": [AC_GNIAZDO, AC_T1]}

WOLNE, ZAJETE, NIECZYNNE, BRAK = "wolne", "zajęte", "nieczynne", "brak danych"
KOLOR = {WOLNE: S.GREEN, ZAJETE: S.AMBER, NIECZYNNE: S.RED, BRAK: S.GREY}

DNI = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]

TTL_STATUS = 60            # mapa statusów EIPA, lista stacji Elocity (s)
TTL_SZCZEGOLY = 24 * 3600  # szczegóły lokalizacji Elocity
TTL_PULA = 7 * 24 * 3600   # szczegóły stacji EIPA (punkty, złącza, ceny)
TTL_KLUCZ = 24 * 3600      # klucz API portalu Elocity
TTL_NAUKA = 6 * 3600       # jak często uczyć katalog EIPA dla tej samej okolicy


# ---------------------------------------------------------------- HTTP

def _get(url, headers=None, timeout=6):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def _get_json(url, headers=None, timeout=6):
    return json.loads(_get(url, headers, timeout))


def dystans_km(lat1, lon1, lat2, lon2):
    return P.dystans_m(lat1, lon1, lat2, lon2) / 1000.0


# ---------------------------------------------------------------- normalizacja

def kat_elocity(connector_type, has_cable):
    t = (connector_type or "").upper()
    if t == "CHADEMO":
        return CHADEMO
    if t.startswith("CCS"):
        return CCS
    if t == "TYPE_2":
        return AC_T2_KABEL if has_cable else AC_GNIAZDO
    if t == "TYPE_1":
        return AC_T1
    return None


def stan_elocity(state, online=True):
    if state == "DISABLED":
        return NIECZYNNE
    if not online:
        return BRAK
    if state in ("AVAILABLE", "AVAILABLE_NO_PRICE_LIST"):
        return WOLNE
    if state == "OCCUPIED":
        return ZAJETE
    return BRAK


def kat_eipa(nazwa):
    n = nazwa.upper()
    if n == "CHADEMO":
        return CHADEMO
    if "COMBO" in n:
        return CCS
    if n.startswith("IEC-62196-T2"):
        return AC_T2_KABEL if n.endswith("-CABLE") and "NOCABLE" not in n else AC_GNIAZDO
    if n.startswith("IEC-62196-T1"):
        return AC_T1
    return None


_SUFIKSY = re.compile(
    r"\s*(spółka z ograniczoną odpowiedzialnością|spółka komandytowa|spółka akcyjna|"
    r"sp\.\s*z\s*o\.\s*o\.?|sp\.\s*k\.?|s\.\s*a\.?|sp\.\s*j\.?|\bpl\b)\s*",
    re.IGNORECASE)


def krotki_operator(nazwa):
    s = _SUFIKSY.sub(" ", nazwa or "").strip(" ,.-")
    s = re.sub(r"\s{2,}", " ", s)
    if s.isupper() and len(s) >= 4:
        s = s.title()
    return s or (nazwa or "?")


def bez_kodu(adres):
    return re.sub(r"\b\d{2}-\d{3}\s+", "", adres or "").strip(", ")


def krotka_nazwa(nazwa):
    """Nazwa do listy: bez numeru sklepu, „ORLEN Stacja Paliw … SŁ8147” -> „Orlen …”."""
    s = re.sub(r"\s*\(\d+\)\s*$", "", (nazwa or "").strip())
    s = re.sub(r"^ORLEN Stacja Paliw\s*", "Orlen ", s, flags=re.I)
    s = re.sub(r"\s*S[ŁL]\s?\d{3,5}\b", "", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def _tokeny(nazwa):
    return {t for t in re.findall(r"[a-ząćęłńóśźż]+", (nazwa or "").lower()) if len(t) >= 4}


def cena_fmt(v):
    return "" if v is None else f"{v:.2f}".replace(".", ",") + " zł"


def _liczba(s):
    m = re.search(r"(\d+[.,]\d+|\d+)", s or "")
    return float(m.group(1).replace(",", ".")) if m else None


# ---------------------------------------------------------------- pamięć podręczna

class Cache:
    """Słownik zapisywany do JSON. Dane trwałe (klucz, szczegóły, katalog EIPA)."""

    def __init__(self, path, log=None):
        self.path = path
        self.log = log or (lambda *a, **k: None)
        self.lock = threading.RLock()
        self.d = {"elo_loc": {}, "eipa_pule": {}, "nauka": {}}
        self.tmp = {}          # dane krótkotrwałe, tylko w pamięci
        try:
            with open(path, encoding="utf-8") as f:
                self.d.update(json.load(f))
        except (OSError, ValueError):
            pass

    def zapisz(self):
        with self.lock:
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.d, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            except OSError as e:
                self.log(f"Ładowarki: zapis pamięci podręcznej: {e!r}", level="WARNING")


# ---------------------------------------------------------------- Elocity

class Elocity:
    def __init__(self, cache, log):
        self.c = cache
        self.log = log

    def klucz(self, odswiez=False):
        with self.c.lock:
            k = self.c.d.get("elo_klucz")
            if k and not odswiez and time.time() - k["t"] < TTL_KLUCZ:
                return k["url"], k["key"]
        strona = _get(ELO_WEB)
        js = re.search(r'src="(/assets/index-[^"]+\.js)"', strona)
        if not js:
            raise RuntimeError("Elocity: nie znaleziono skryptu portalu")
        kod = _get(ELO_WEB.rstrip("/") + js.group(1), timeout=10)
        url = re.search(r'API_URL:"([^"]+)"', kod)
        key = re.search(r'API_KEY:"([^"]+)"', kod)
        if not (url and key):
            raise RuntimeError("Elocity: nie znaleziono adresu/klucza API w portalu")
        with self.c.lock:
            self.c.d["elo_klucz"] = {"t": time.time(), "url": url.group(1), "key": key.group(1)}
        self.c.zapisz()
        return url.group(1), key.group(1)

    def _api(self, sciezka, timeout=6):
        url, key = self.klucz()
        try:
            return _get_json(url.rstrip("/") + sciezka, {"Api-Key": key}, timeout)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                url, key = self.klucz(odswiez=True)
                return _get_json(url.rstrip("/") + sciezka, {"Api-Key": key}, timeout)
            raise

    def lista(self, lat, lon, promien_km):
        """Ładowarki w prostokącie wokół punktu: uuid, położenie, stany portów (na żywo)."""
        dlat = promien_km / 111.0
        dlon = promien_km / (111.0 * math.cos(math.radians(lat)))
        klucz = f"elo_lista:{lat:.3f}:{lon:.3f}:{promien_km}"
        hit = self.c.tmp.get(klucz)
        if hit and time.time() - hit[0] < TTL_STATUS:
            return hit[1]
        items, nxt, n = [], None, 0
        while True:
            q = (f"/ad-hoc/chargers?fromLat={lat - dlat:.5f}&fromLng={lon - dlon:.5f}"
                 f"&toLat={lat + dlat:.5f}&toLng={lon + dlon:.5f}")
            if nxt:
                q += f"&nextKey={nxt}"
            j = self._api(q)
            items += j.get("items") or []
            nxt, n = j.get("next_key"), n + 1
            if not nxt or n >= 10:
                break
        self.c.tmp[klucz] = (time.time(), items)
        return items

    @staticmethod
    def _kompakt(j):
        out = []
        for c in j.get("chargers") or []:
            a = c.get("address") or {}
            porty = []
            for p in c.get("ports") or []:
                tabs = {}
                for t in (p.get("price_list_v2") or {}).get("tabs") or []:
                    tabs[t.get("day_of_week")] = [
                        [x.get("from_time"), x.get("to_time"), (x.get("belt") or [""])[0]]
                        for x in t.get("templates") or []]
                porty.append({"uuid": p.get("uuid"), "nazwa": p.get("name"),
                              "kat": kat_elocity(p.get("connector_type"), p.get("has_cable")),
                              "typ": p.get("connector_type"), "kw": p.get("power"),
                              "darmowe": bool((p.get("price_list_v2") or {}).get("is_free")),
                              "ceny": tabs})
            ulica = " ".join(x for x in (a.get("street"), a.get("street_apartment_number"))
                             if x and x.strip("- "))
            out.append({"uuid": c.get("uuid"), "nazwa": c.get("name"),
                        "operator": c.get("operator_name"),
                        "adres": ", ".join(x for x in (ulica, a.get("city")) if x),
                        "lat": a.get("lat"), "lon": a.get("lng"),
                        "terminal": bool(c.get("has_terminal")), "porty": porty})
        return out

    def szczegoly(self, lat, lng):
        k = f"{lat}/{lng}"
        with self.c.lock:
            hit = self.c.d["elo_loc"].get(k)
            if hit and time.time() - hit["t"] < TTL_SZCZEGOLY:
                return hit["d"]
        d = self._kompakt(self._api(f"/ad-hoc/location/{lat}/{lng}", timeout=8))
        with self.c.lock:
            self.c.d["elo_loc"][k] = {"t": time.time(), "d": d}
        return d

    def znane(self, lat, lng):
        hit = self.c.d["elo_loc"].get(f"{lat}/{lng}")
        return hit["d"] if hit else None


def cena_elocity(port, teraz):
    """Cena portu w tej chwili (zł/kWh) z cennika dziennego, None gdy brak."""
    if port.get("darmowe"):
        return 0.0
    tab = port.get("ceny", {}).get(DNI[teraz.weekday()]) or next(iter(port.get("ceny", {}).values()), [])
    hm = teraz.strftime("%H:%M")
    for od, do, belt in tab:
        if (od or "00:00") <= hm < (do or "24:00").replace("24:00", "24:01"):
            return _liczba(belt)
    return None


# ---------------------------------------------------------------- EIPA

_RE_PUNKT = re.compile(r'id="point_(\d+)"')
_RE_ZLACZE = re.compile(r"(CHADEMO|IEC-62196-[A-Z0-9-]+|AVCON|TESLA[A-Z0-9-]*)\s*\((\d+(?:[.,]\d+)?)&nbsp;kW\)")
_RE_CENA = re.compile(r"Cennik</small>\s*<small>\s*([\d.,]+)\s*zł&nbsp;/&nbsp;kWh")
_RE_OPER = re.compile(r"Nazwa operatora</small>.*?&nbsp;([^<]+)<", re.S)
_RE_GEO = re.compile(r"mapsNavigateTo\(([\d.]+),\s*([\d.]+)\)")
_RE_ADRES = re.compile(r"Nazwa i adres</small>.*?&nbsp;([^<]+)<", re.S)


def parsuj_pule(pid, j):
    """Odpowiedź /ajax/pool_html/<id> -> słownik stacji z punktami i złączami."""
    h = j.get("html") or ""
    tytul = _html.unescape((j.get("title") or "").split(" / ")[0]).strip()
    oper = _RE_OPER.search(h)
    geo = _RE_GEO.search(h)
    adres = _RE_ADRES.search(h)
    punkty = []
    starty = [m for m in _RE_PUNKT.finditer(h)]
    for i, m in enumerate(starty):
        kawalek = h[m.end(): starty[i + 1].start() if i + 1 < len(starty) else len(h)]
        zl = []
        for z, kw in _RE_ZLACZE.findall(kawalek):
            k = kat_eipa(z)
            if k:
                zl.append({"kat": k, "kw": float(kw.replace(",", "."))})
        cena = _RE_CENA.search(kawalek)
        punkty.append({"id": m.group(1), "zlacza": zl,
                       "cena": float(cena.group(1).replace(",", ".")) if cena else None})
    adr = _html.unescape(adres.group(1)).strip() if adres else ""
    return {"id": str(pid), "nazwa": tytul, "adres": adr,
            "operator": _html.unescape(oper.group(1)).strip() if oper else "",
            "lat": float(geo.group(1)) if geo else None,
            "lon": float(geo.group(2)) if geo else None,
            "punkty": punkty}


class Eipa:
    def __init__(self, cache, log):
        self.c = cache
        self.log = log

    def statusy(self):
        hit = self.c.tmp.get("eipa_status")
        if hit and time.time() - hit[0] < TTL_STATUS:
            return hit[1]
        st = _get_json(EIPA + "/ajax/status", XHR, timeout=8)
        self.c.tmp["eipa_status"] = (time.time(), st)
        return st

    def najblizsze(self, lat, lon):
        """Do 20 najbliższych stacji z co najmniej jednym wolnym punktem; zapamiętuje id."""
        j = _get_json(f"{EIPA}/ajax/nearest/{lat:.4f}/{lon:.4f}/20", XHR)
        with self.c.lock:
            for s in j:
                pid = str(s["id"])
                pula = self.c.d["eipa_pule"].get(pid)
                if not pula:
                    self.c.d["eipa_pule"][pid] = {"t": 0, "lat": float(s["latitude"]),
                                                  "lon": float(s["longitude"]), "d": None}
        return [str(s["id"]) for s in j]

    def pula(self, pid):
        with self.c.lock:
            hit = self.c.d["eipa_pule"].get(pid)
            if hit and hit.get("d") and time.time() - hit["t"] < TTL_PULA:
                return hit["d"]
        d = parsuj_pule(pid, _get_json(f"{EIPA}/ajax/pool_html/{pid}", XHR, timeout=8))
        with self.c.lock:
            self.c.d["eipa_pule"][pid] = {"t": time.time(), "lat": d["lat"], "lon": d["lon"], "d": d}
        return d

    def znane_w_promieniu(self, lat, lon, promien_km):
        with self.c.lock:
            return [pid for pid, p in self.c.d["eipa_pule"].items()
                    if p.get("lat") is not None
                    and dystans_km(lat, lon, p["lat"], p["lon"]) <= promien_km]

    def ucz(self, lat, lon, promien_km=15, krok_km=5.5):
        """Siatka zapytań „najbliższe” – katalog stacji z okolicy (w tle)."""
        k = f"{lat:.1f}:{lon:.1f}"
        with self.c.lock:
            if time.time() - self.c.d["nauka"].get(k, 0) < TTL_NAUKA:
                return 0
            self.c.d["nauka"][k] = time.time()
        punkty = []
        n = int(promien_km // krok_km)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                dlat = i * krok_km / 111.0
                dlon = j * krok_km / (111.0 * math.cos(math.radians(lat)))
                if dystans_km(lat, lon, lat + dlat, lon + dlon) <= promien_km + 1:
                    punkty.append((lat + dlat, lon + dlon))
        nowe = 0
        for la, lo in punkty:
            try:
                przed = len(self.c.d["eipa_pule"])
                self.najblizsze(la, lo)
                nowe += len(self.c.d["eipa_pule"]) - przed
            except Exception as e:   # noqa: BLE001
                self.log(f"Ładowarki: nauka EIPA {la:.3f},{lo:.3f}: {e!r}", level="WARNING")
            time.sleep(0.3)          # grzecznie wobec serwera UDT
        for pid in self.znane_w_promieniu(lat, lon, promien_km):
            try:
                self.pula(pid)
            except Exception as e:   # noqa: BLE001
                self.log(f"Ładowarki: pula {pid}: {e!r}", level="WARNING")
            time.sleep(0.2)
        self.c.zapisz()
        return nowe


# ---------------------------------------------------------------- scalanie

def _stan_stacji(stany):
    if not stany:
        return BRAK
    if WOLNE in stany:
        return WOLNE
    if ZAJETE in stany:
        return ZAJETE
    if all(s == NIECZYNNE for s in stany):
        return NIECZYNNE
    return BRAK


def stacje_elocity(elo, lista, teraz):
    """Grupuje ładowarki Elocity po lokalizacji; tylko te ze znanymi szczegółami."""
    stan_portu = {}
    online = {}
    lok = {}
    for c in lista:
        if c.get("is_roaming"):
            continue                       # roaming Elocity – bez stanów, bierzemy z EIPA
        online[c["uuid"]] = c.get("is_online", True)
        for i, p in enumerate(c.get("ports") or []):
            stan_portu[(c["uuid"], i)] = p.get("state")          # szczegóły nie zawsze mają uuid portu
            if p.get("uuid"):
                stan_portu[(c["uuid"], p["uuid"])] = p.get("state")
        lok.setdefault((c["lat"], c["lng"]), []).append(c["uuid"])
    out, brakujace = [], []
    for (la, ln), uuids in lok.items():
        det = elo.znane(la, ln)
        if det is None:
            brakujace.append((la, ln))
            continue
        zlacza = []
        nazwy, oper, adres, term = [], "", "", False
        for ch in det:
            if ch["uuid"] not in uuids:
                continue
            nazwy.append(ch["nazwa"])
            oper, adres = oper or ch["operator"], adres or ch["adres"]
            term = term or ch["terminal"]
            for i, p in enumerate(ch["porty"]):
                if not p["kat"]:
                    continue
                st = stan_portu.get((ch["uuid"], p.get("uuid"))) if p.get("uuid") else None
                if st is None:
                    st = stan_portu.get((ch["uuid"], i))
                zlacza.append({"kat": p["kat"], "kw": p["kw"], "cena": cena_elocity(p, teraz),
                               "stan": stan_elocity(st, online.get(ch["uuid"], True))})
        if zlacza:
            out.append({"zrodlo": "Elocity", "nazwa": krotka_nazwa(_wspolna_nazwa(nazwy)),
                        "operator": oper, "adres": adres, "lat": la, "lon": ln,
                        "terminal": term, "zlacza": zlacza})
    return out, brakujace


def _wspolna_nazwa(nazwy):
    if not nazwy:
        return "?"
    if len(nazwy) == 1:
        return nazwy[0]
    pref = os.path.commonprefix(nazwy).rstrip(" 0123456789-_/")
    return pref if len(pref) >= 6 else nazwy[0]


def stacja_eipa(pula, statusy):
    zlacza = []
    for p in pula["punkty"]:
        v = statusy.get(p["id"])
        stan = BRAK if v is None else (WOLNE if v == 1 else ZAJETE)
        for z in p["zlacza"]:
            zlacza.append({"kat": z["kat"], "kw": z["kw"], "cena": p["cena"], "stan": stan})
    nazwa = krotka_nazwa(pula["nazwa"])
    miasto = re.search(r"\d{2}-\d{3}\s+([^,]+)$", pula["adres"] or "")
    if "," in pula["nazwa"] or re.match(r"^[\w\s.]+ \d+[a-z]?$", nazwa):
        # nazwa w rejestrze to adres – czytelniej: operator + miejscowość
        oper = krotki_operator(pula["operator"]).split(" ")[0]
        nazwa = f"{oper} {miasto.group(1)}" if miasto else nazwa
    return {"zrodlo": "EIPA", "nazwa": nazwa, "operator": pula["operator"],
            "adres": bez_kodu(", ".join(pula["adres"].split(", ")[-2:])) if pula["adres"] else "",
            "lat": pula["lat"], "lon": pula["lon"], "terminal": False, "zlacza": zlacza}


def duplikat(a, b):
    """Ta sama stacja w dwóch źródłach: blisko siebie i wspólne słowo w operatorze."""
    if dystans_km(a["lat"], a["lon"], b["lat"], b["lon"]) > 0.06:
        return False
    return bool(_tokeny(a["operator"]) & _tokeny(b["operator"]))


def zbierz(lat, lon, promien_km, kategorie, teraz, elo, eipa, log, budzet_s=7.0):
    """Zwraca (lista stacji w promieniu z pasującymi złączami, uwagi)."""
    t0 = time.monotonic()
    uwagi = []
    pool = ThreadPoolExecutor(max_workers=8)
    try:
        f_elo = pool.submit(elo.lista, lat, lon, promien_km)
        f_st = pool.submit(eipa.statusy)
        f_near = pool.submit(eipa.najblizsze, lat, lon)
        wait([f_elo, f_st, f_near], timeout=max(0.5, budzet_s - 2.5))

        lista = _wynik(f_elo, "Elocity", uwagi, log) or []
        statusy = _wynik(f_st, "EIPA status", uwagi, log)
        _wynik(f_near, "EIPA najbliższe", uwagi, log)

        st_elo, brak_elo = stacje_elocity(elo, lista, teraz)
        # szczegóły nieznanych jeszcze lokalizacji – ile zdążymy
        pids = eipa.znane_w_promieniu(lat, lon, promien_km)
        zad = {pool.submit(elo.szczegoly, la, ln): ("elo", la, ln) for la, ln in brak_elo}
        zad.update({pool.submit(eipa.pula, pid): ("eipa", pid) for pid in pids})
        wait(list(zad), timeout=max(0.3, budzet_s - (time.monotonic() - t0)))
        if any(not f.done() for f in zad):
            uwagi.append("część stacji jeszcze się wczytuje – otwórz kanał ponownie")
        if brak_elo:
            st_elo, _ = stacje_elocity(elo, lista, teraz)

        stacje = list(st_elo)
        if statusy is not None:
            for f, (typ, *arg) in zad.items():
                if typ != "eipa" or not f.done() or f.exception():
                    continue
                s = stacja_eipa(f.result(), statusy)
                if s["lat"] is None or any(duplikat(s, e) for e in st_elo):
                    continue
                stacje.append(s)
        else:
            uwagi.append("EIPA niedostępne – tylko stacje Elocity")
    finally:
        pool.shutdown(wait=False, cancel_futures=False)

    wynik = []
    for s in stacje:
        s["km"] = dystans_km(lat, lon, s["lat"], s["lon"])
        s["pasujace"] = [z for z in s["zlacza"] if z["kat"] in kategorie]
        if s["km"] <= promien_km and s["pasujace"]:
            s["stan"] = _stan_stacji([z["stan"] for z in s["pasujace"]])
            s["wolne"] = sum(1 for z in s["pasujace"] if z["stan"] == WOLNE)
            ceny = [z["cena"] for z in s["pasujace"] if z["cena"] is not None]
            s["cena"] = min(ceny) if ceny else None
            wynik.append(s)
    wynik.sort(key=lambda s: s["km"])
    return wynik, uwagi


def _wynik(f, nazwa, uwagi, log):
    if not f.done():
        uwagi.append(f"{nazwa}: przekroczono czas")
        return None
    if f.exception():
        log(f"Ładowarki: {nazwa}: {f.exception()!r}", level="WARNING")
        uwagi.append(f"{nazwa}: błąd")
        return None
    return f.result()


# ---------------------------------------------------------------- slajdy

ETYKIETA = {WOLNE: "WOLNE", ZAJETE: "ZAJĘTE", NIECZYNNE: "AWARIA", BRAK: "BRAK DANYCH"}


def _liczniki(s):
    n = len(s["pasujace"])
    if s["stan"] == WOLNE:
        return f"{s['wolne']}/{n}"
    return ""


def tytul_listy(s):
    """Pozycja na liście w nawigacji (32 znaki): odległość, stan, cena, nazwa."""
    st = {WOLNE: "WOLNE", ZAJETE: "ZAJĘTE", NIECZYNNE: "AWARIA", BRAK: "B.D."}[s["stan"]]
    cena = f"{s['cena']:.2f}".replace(".", ",") if s["cena"] is not None else "-"
    return f"{s['km']:.1f} {st} {cena} {s['nazwa']}"[:32]


def _grupuj(zlacza):
    """Złącza tej samej kategorii i mocy łączone w jeden wiersz z licznikiem."""
    g = {}
    for z in zlacza:
        k = (z["kat"], z["kw"], z["cena"])
        g.setdefault(k, []).append(z["stan"])
    out = []
    for (kat, kw, cena), stany in g.items():
        out.append({"kat": kat, "kw": kw, "cena": cena, "stan": _stan_stacji(stany),
                    "wolne": stany.count(WOLNE), "n": len(stany)})
    out.sort(key=lambda r: (r["kat"] != CHADEMO, -(r["kw"] or 0)))
    return out


def _linia_zlacza(r):
    kw = f"{r['kw']:.0f} kW" if r["kw"] else ""
    st = ETYKIETA[r["stan"]]
    if r["stan"] == WOLNE:
        st += f" {r['wolne']}/{r['n']}"
    return f"{NAZWA_KAT[r['kat']]} {kw}: {st.lower()}", st, cena_fmt(r["cena"])


def _dopasuj(c, txt, size, maxw, bold=False):
    """Najwięcej znaków tekstu, które mieszczą się w maxw pikseli (font stałej szerokości)."""
    f = S._font(size, bold)
    while txt and c.d.textlength(txt, font=f) > maxw:
        txt = txt[:-1]
    return txt


def slajd_stacji(s, lat, lon, now, kategorie, nr=None, ile=None):
    """Slajd czytany z samego obrazka (OCW pokazuje tekst drobno i dopiero po pauzie):
    duża nazwa, odległość, stan i złącza z cenami."""
    kier = P.kierunek(lat, lon, s["lat"], s["lon"])
    oper = krotki_operator(s["operator"])
    c = S.Canvas("ŁADOWARKA" + (f" {nr}/{ile}" if nr and ile else ""), now)
    # odległość i kierunek - największe, po prawej
    c.text(S.W - 12, 76, f"{s['km']:.1f} km", S.WHITE, 30, bold=True, anchor="rs")
    c.text(S.W - 12, 100, kier, S.GREY, 20, anchor="rs")
    szer = S.W - 24 - c.d.textlength(f"{s['km']:.1f} km", font=S._font(30, True)) - 14
    c.text(12, 70, _dopasuj(c, s["nazwa"], 24, szer, bold=True), S.WHITE, 24, bold=True)
    c.text(12, 98, _dopasuj(c, oper, 18, szer), S.GREY, 18)
    # stan stacji: duży napis w kolorze stanu
    st = ETYKIETA[s["stan"]] + (f" {s['wolne']}/{len(s['pasujace'])}" if s["stan"] == WOLNE else "")
    c.text(12, 142, st, KOLOR[s["stan"]], 34, bold=True)
    c.hline(156)
    y = 182
    wiersze = _grupuj(s["pasujace"]) + _grupuj([z for z in s["zlacza"] if z["kat"] not in kategorie])
    for r in wiersze[:3]:
        pasuje = r["kat"] in kategorie
        kol = KOLOR[r["stan"]] if pasuje else S.GREY
        bial = S.WHITE if pasuje else S.GREY
        nazwa = {CHADEMO: "CHAdeMO", CCS: "CCS", AC_GNIAZDO: "AC T2", AC_T1: "AC T1",
                 AC_T2_KABEL: "AC T2k"}[r["kat"]]
        c.text(12, y, nazwa, bial, 22, bold=pasuje)
        c.text(200, y, f"{r['kw']:.0f}kW" if r["kw"] else "", bial, 22, anchor="rs")
        stan = {WOLNE: f"{r['wolne']}/{r['n']}", ZAJETE: "zaj.", NIECZYNNE: "awaria", BRAK: "b.d."}[r["stan"]]
        c.text(290, y, stan, kol, 22, bold=pasuje, anchor="rs")
        c.text(W_PRAWO, y, cena_fmt(r["cena"]).replace(" zł", "zł") or "-", bial, 22, anchor="rs")
        y += 28
    stopka = s["zrodlo"] + (" · terminal" if s.get("terminal") else "")
    c.text(12, S.H - 4, stopka, S.GREY, 13)
    img = c.b64()

    linie = [s["nazwa"], f"Operator: {oper}"]
    if s["adres"]:
        linie.append(s["adres"])
    linie.append(f"{s['km']:.1f} km {kier} w linii prostej")
    for r in _grupuj(s["pasujace"]):
        txt, _st, cena = _linia_zlacza(r)
        linie.append(txt + (f", {cena}/kWh" if cena else ""))
    linie.append(f"Źródło: {s['zrodlo']}, {now}")
    stan = f"{ETYKIETA[s['stan']].lower()} {_liczniki(s)}".strip()
    title2 = " · ".join(x for x in (s["nazwa"], oper, stan, cena_fmt(s["cena"])) if x)
    return S.slide(tytul_listy(s), title2, "\n".join(linie), img=img, save=False,
                   map_point={"lat": round(s["lat"], 6), "lon": round(s["lon"], 6)})


W_PRAWO = S.W - 12


# Test jednorazowy (ladowarki: warianty_testowe: true): ta sama najbliższa stacja w 4 wariantach,
# żeby sprawdzić w aucie, przy czym nawigacja pokazuje obrazek, a przy czym tylko tekst na dole.
WARIANTY = [("A", True, False, "punkt na mapie, save=0 (jak teraz)"),
            ("B", False, False, "bez punktu na mapie, save=0"),
            ("C", True, True, "punkt na mapie, save=1"),
            ("D", False, True, "bez punktu na mapie, save=1")]


def warianty_testowe(s, lat, lon, now, kategorie):
    baza = slajd_stacji(s, lat, lon, now, kategorie)
    out = []
    for lit, punkt, save, opis in WARIANTY:
        c = S.Canvas("TEST %s" % lit, now)
        c.text(S.W // 2, 120, "WARIANT " + lit, S.AMBER, 40, bold=True, anchor="mm")
        c.text(S.W // 2, 170, opis, S.WHITE, 18, anchor="mm")
        c.text(S.W // 2, 200, s["nazwa"][:34], S.GREY, 16, anchor="mm")
        sl = S.slide("TEST %s %s save=%d" % (lit, "MAPA" if punkt else "BEZ MAPY", save), "Wariant %s: %s" % (lit, opis),
                     "Wariant %s: %s. %s" % (lit, opis, baza.get("onscreen", "")), img=c.b64(), save=save,
                     map_point=baza.get("map_point") if punkt else None)
        out.append(sl)
    return out


def slajd_komunikat(tytul, linia1, linia2, now, kolor=None):
    c = S.Canvas("ŁADOWARKI", now)
    c.text(S.W // 2, 128, linia1, kolor or S.AMBER, 24, bold=True, anchor="mm")
    if linia2:
        c.text(S.W // 2, 170, linia2, S.GREY, 16, anchor="mm")
    return S.slide(tytul, linia1, f"{linia1}. {linia2}".strip(". "), img=c.b64(), save=False)


def kategorie_z_ha(cfg, get_state):
    """Włączone przełączniki złączy z HA; gdy żaden nie działa – domyślne z konfiguracji."""
    wyb, znane = [], False
    for grupa, encja in (cfg.get("przelaczniki") or {}).items():
        st = get_state(encja) if encja else None
        if st in ("on", "off"):
            znane = True
            if st == "on":
                wyb += GRUPY.get(grupa.upper(), [])
    if not znane:
        for grupa in cfg.get("domyslnie", ["CHADEMO"]):
            wyb += GRUPY.get(grupa.upper(), [])
    return wyb


def opis_kategorii(kategorie):
    nazwy = []
    for g, ks in GRUPY.items():
        if any(k in kategorie for k in ks):
            nazwy.append({"CHADEMO": "CHAdeMO", "CCS": "CCS", "AC": "AC"}[g])
    return "+".join(nazwy) or "brak"


class Ladowarki:
    """Jeden obiekt na aplikację: trzyma pamięć podręczną i klientów źródeł."""

    def __init__(self, cache_path, log):
        self.log = log
        self.cache = Cache(cache_path, log)
        self.elo = Elocity(self.cache, log)
        self.eipa = Eipa(self.cache, log)
        self._ucze = threading.Lock()

    def ucz_w_tle(self, lat, lon, promien_km):
        if lat is None or not self._ucze.acquire(blocking=False):
            return

        def praca():
            try:
                n = self.eipa.ucz(lat, lon, promien_km)
                try:
                    for c in self.elo.lista(lat, lon, promien_km):
                        if not c.get("is_roaming") and self.elo.znane(c["lat"], c["lng"]) is None:
                            self.elo.szczegoly(c["lat"], c["lng"])
                            time.sleep(0.2)
                except Exception as e:   # noqa: BLE001
                    self.log(f"Ładowarki: nauka Elocity: {e!r}", level="WARNING")
                self.cache.zapisz()
                if n:
                    self.log(f"Ładowarki: katalog EIPA +{n} stacji")
            finally:
                self._ucze.release()

        threading.Thread(target=praca, name="ladowarki_nauka", daemon=True).start()

    def kanal(self, lat, lon, cfg, kategorie, teraz):
        now = teraz.strftime("%H:%M")
        promien = float(cfg.get("promien_km", 15))
        maks = min(12, int(cfg.get("maks", 12)))
        if lat is None:
            return [slajd_komunikat("ŁADOWARKI", "BRAK LOKALIZACJI",
                                    "włącz lokalizację dla kanału w OCW", now)]
        if not kategorie:
            return [slajd_komunikat("ŁADOWARKI", "NIE WYBRANO ZŁĄCZY",
                                    "włącz złącze w HA (Leaf · ładowarki)", now)]
        stacje, uwagi = zbierz(lat, lon, promien, kategorie, teraz, self.elo, self.eipa,
                               self.log, float(cfg.get("budzet_s", 7)))
        self.cache.zapisz()
        self.ucz_w_tle(lat, lon, promien)
        if not stacje:
            return [slajd_komunikat("ŁADOWARKI: BRAK", f"BRAK {opis_kategorii(kategorie)}",
                                    f"w promieniu {promien:.0f} km" +
                                    (f" ({uwagi[0]})" if uwagi else ""), now)]
        if cfg.get("warianty_testowe"):
            return warianty_testowe(stacje[0], lat, lon, now, kategorie)
        wyb = stacje[:maks]
        slajdy = [slajd_stacji(s, lat, lon, now, kategorie, i + 1, len(wyb)) for i, s in enumerate(wyb)]
        if uwagi:
            self.log("Ładowarki: " + "; ".join(uwagi), level="INFO")
        return slajdy
