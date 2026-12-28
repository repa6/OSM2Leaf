"""Pogoda dla kanałów OCW: Open-Meteo (prognoza), reguły ryzyka, radar RainViewer.

Bez zależności od AppDaemona. Sieć: urllib (biblioteka standardowa).
"""
import io
import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime

from PIL import Image

from . import slajdy as S

UA = {"User-Agent": "leaf-kanaly/1.0 (Home Assistant)"}

# Miejscowości do podpisów na radarze (lat, lon). Rysowane, jeśli są w zasięgu.
MIASTA = [
    ("KRAKÓW", 50.0614, 19.9366), ("KRZESZOWICE", 50.1371, 19.6347),
    ("CHRZANÓW", 50.1355, 19.4022), ("OLKUSZ", 50.2813, 19.5649),
    ("SKAWINA", 49.9752, 19.8283), ("WIELICZKA", 49.9871, 20.0647),
    ("MYŚLENICE", 49.8338, 19.9383), ("WOLBROM", 50.3794, 19.7584),
    ("WADOWICE", 49.8833, 19.4931), ("NIEPOŁOMICE", 50.0346, 20.2167),
]


def _get_json(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _get_bytes(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def dystans_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def kierunek(lat1, lon1, lat2, lon2):
    """Kierunek z punktu 1 do 2 jako N, NE, E…"""
    y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
    x = (math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) -
         math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.cos(math.radians(lon2 - lon1)))
    b = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((b + 22.5) // 45) % 8]


# ---------------------------------------------------------------- Open-Meteo

def open_meteo(lat, lon):
    q = {
        "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
        "current": "temperature_2m,apparent_temperature,dew_point_2m,"
                   "relative_humidity_2m,pressure_msl,wind_speed_10m,precipitation",
        "hourly": "temperature_2m,dew_point_2m,relative_humidity_2m,"
                  "precipitation_probability,precipitation,visibility,"
                  "wind_speed_10m,pressure_msl",
        "past_hours": 3, "forecast_hours": 13,
        "timezone": "auto", "wind_speed_unit": "kmh",
    }
    d = _get_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q))
    h = d["hourly"]
    rows = []
    for i, ts in enumerate(h["time"]):
        rows.append({
            "time": ts, "hh": ts[11:13],
            "t": h["temperature_2m"][i], "dew": h["dew_point_2m"][i],
            "rh": h["relative_humidity_2m"][i],
            "pp": h["precipitation_probability"][i] or 0,
            "pr": h["precipitation"][i] or 0.0,
            "vis": h["visibility"][i], "wind": h["wind_speed_10m"][i],
            "p": h["pressure_msl"][i],
        })
    cur = d["current"]
    now = {"t": cur["temperature_2m"], "feels": cur["apparent_temperature"],
           "dew": cur["dew_point_2m"], "rh": cur["relative_humidity_2m"],
           "p": cur["pressure_msl"], "wind": cur["wind_speed_10m"],
           "pr": cur["precipitation"] or 0.0}
    now_key = cur["time"][:13]
    past = [r for r in rows if r["time"][:13] < now_key]
    future = [r for r in rows if r["time"][:13] >= now_key]
    return now, past, future


# ---------------------------------------------------------------- reguły

def trend_txt(dp):
    """Tendencja ciśnienia za 3 h wg klas Met Office."""
    if dp is None:
        return "---"
    a = abs(dp)
    if a < 0.1:
        return "→ stałe"
    arrow = "↑" if dp > 0 else "↓"
    if a <= 1.5:
        word = "powoli"
    elif a <= 3.5:
        word = "rośnie" if dp > 0 else "spada"
    elif a <= 6.0:
        word = "szybko"
    else:
        word = "b.szybko"
    return f"{arrow}{dp:+.1f} {word}"


def _okna_opadu(future):
    okna, start, last, pmax = [], None, None, 0
    for r in future:
        wet = r["pp"] >= 50 or r["pr"] >= 0.2
        if wet:
            if start is None:
                start, pmax = r["hh"], 0
            last, pmax = r["hh"], max(pmax, r["pp"])
        elif start is not None:
            okna.append((start, last, pmax))
            start = None
    if start is not None:
        okna.append((start, last, pmax))
    return okna


def analiza(now, past, future, dp3h=None, mokro_wstecz=None):
    """now: bieżące warunki; past: 3 h wstecz; future: prognoza godzinowa.

    dp3h – zmiana ciśnienia za 3 h (jeśli None: z Open-Meteo).
    mokro_wstecz – czy padało w ostatnich 3 h (np. ze stacji); None = z Open-Meteo.
    """
    if dp3h is None and past and now.get("p") is not None and past[0]["p"] is not None:
        dp3h = now["p"] - past[0]["p"]
    if mokro_wstecz is None:
        mokro_wstecz = any(r["pr"] >= 0.1 for r in past) or now.get("pr", 0) >= 0.1

    okna = _okna_opadu(future)
    if okna:
        s, e, pm = okna[0]
        opad_txt = f"opad {s}–{e} ({pm:.0f}%)" if s != e else f"opad ok. {s} ({pm:.0f}%)"
    else:
        opad_txt = "bez opadów do 12 h"

    # Ślisko: ≤ +1° i (mokro przed tą godziną albo mała różnica temp. i punktu rosy).
    slisko, slisko_powod = None, ""
    mokro = mokro_wstecz
    seq = [dict(now, hh="teraz")] + future
    for r in seq:
        if r.get("pr", 0) >= 0.1 or r.get("pp", 0) >= 50:
            mokro = True
        if r["t"] is None:
            continue
        if r["t"] <= 1.0:
            if mokro:
                slisko, slisko_powod = r["hh"], "mokro i mróz"
                break
            if r["dew"] is not None and r["t"] - r["dew"] <= 1.0:
                slisko, slisko_powod = r["hh"], "szron lub oszronienie"
                break

    # Mgła: mała różnica temp./rosy, wysoka wilgotność, słaby wiatr – albo widoczność < 1 km.
    mgla = None
    for r in seq:
        vis = r.get("vis")
        spread = None if r["dew"] is None or r["t"] is None else r["t"] - r["dew"]
        wind = r.get("wind")
        if (vis is not None and vis < 1000) or (
                spread is not None and spread <= 1.5 and (r.get("rh") or 0) >= 95
                and wind is not None and wind < 10):
            mgla = r["hh"]
            break

    risk = None
    if slisko:
        od = "teraz" if slisko == "teraz" else f"od {slisko}"
        detail = f"{slisko_powod}, {od}"
        if mgla:
            detail += f"; mgła {'teraz' if mgla == 'teraz' else 'od ' + mgla}"
        risk = {"level": "amber", "head": "UWAGA: MOŻE BYĆ ŚLISKO", "detail": detail}
    elif mgla:
        risk = {"level": "amber", "head": "UWAGA: MGŁA",
                "detail": "teraz" if mgla == "teraz" else f"możliwa od {mgla}"}

    return {"now": now, "hours": future[::2], "trend_txt": trend_txt(dp3h),
            "opad": bool(okna), "opad_txt": opad_txt, "risk": risk}


# ---------------------------------------------------------------- radar

_cache = {}


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


ZOOM = 7            # maksymalny zoom bez klucza (od 1.01.2026)
COLOR = 2           # Universal Blue – jedyny schemat w darmowym API
R_KM = 50
RING_PX = 112       # promień pierścienia 50 km na slajdzie


def _kolory_radaru(img, n=24):
    """Do 24 najczęstszych barw radaru (dołączane do stałej palety slajdu)."""
    q = img.convert("RGB").quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: 3 * n]
    return [pal[i:i + 3] for i in range(0, len(pal), 3)]


def _px(lat, lon, z):
    n = 256 * 2 ** z
    x = (lon + 180.0) / 360.0 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


def radar_slide(lat, lon, title, tz=None):
    """Slajd z radarem opadów wokół (lat, lon)."""
    try:
        maps = _cached("maps", 300, lambda: _get_json(
            "https://api.rainviewer.com/public/weather-maps.json"))
        frame = maps["radar"]["past"][-1]
        host, path, ts = maps["host"], frame["path"], frame["time"]
    except Exception:   # noqa: BLE001 – radar jest opcjonalny
        c = S.Canvas(title, "---")
        c.text(S.W // 2, S.H // 2, "RADAR NIEDOSTĘPNY", S.GREY, 22, anchor="mm")
        return S.slide(title, "Radar niedostępny", img=c.b64(), save=False)

    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** ZOOM
    scale = RING_PX / (R_KM * 1000 / mpp)
    map_h = S.H - S.HDR
    cw, ch = S.W / scale, map_h / scale
    cx, cy = _px(lat, lon, ZOOM)
    x0, y0 = cx - cw / 2, cy - ch / 2
    tx0, ty0 = int(x0 // 256), int(y0 // 256)
    tx1, ty1 = int((x0 + cw) // 256), int((y0 + ch) // 256)

    mosaic = Image.new("RGBA", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (0, 0, 0, 0))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            url = f"{host}{path}/256/{ZOOM}/{tx}/{ty}/{COLOR}/1_1.png"
            try:
                raw = _cached(url, 600, lambda u=url: _get_bytes(u))
                mosaic.paste(Image.open(io.BytesIO(raw)).convert("RGBA"),
                             ((tx - tx0) * 256, (ty - ty0) * 256))
            except Exception:   # noqa: BLE001 – brakujący kafel zostaje pusty
                pass
    ox, oy = x0 - tx0 * 256, y0 - ty0 * 256
    crop = mosaic.crop((int(ox), int(oy), int(ox + cw), int(oy + ch)))
    crop = crop.resize((S.W, map_h), Image.Resampling.NEAREST)

    hhmm = datetime.fromtimestamp(ts, tz).strftime("%H:%M")
    c = S.Canvas(title, hhmm)
    base = Image.new("RGBA", (S.W, map_h), (0, 0, 0, 255))
    base.alpha_composite(crop)
    c.img.paste(base.convert("RGB"), (0, S.HDR))

    mx, my = S.W / 2, S.HDR + map_h / 2
    zajete = [(mx - 10, my - 10, mx + 10, my + 10)]
    for km in (25, 50):
        r = RING_PX * km / R_KM
        c.d.ellipse([mx - r, my - r, mx + r, my + r], outline=(90, 90, 90), width=1)
        if my - r - 2 > S.HDR + 10:
            c.text(mx + 4, my - r - 2, f"{km} km", S.GREY, 13)
            zajete.append((mx + 2, my - r - 14, mx + 60, my - r))

    def wolne(b):
        return all(b[2] < z[0] or b[0] > z[2] or b[3] < z[1] or b[1] > z[3] for z in zajete)

    for name, la, lo in MIASTA:
        d = dystans_m(lat, lon, la, lo)
        if d < 12000 or d > 60000:
            continue
        px, py = _px(la, lo, ZOOM)
        sx, sy = mx + (px - cx) * scale, my + (py - cy) * scale
        if not (S.HDR + 12 < sy < S.H - 6 and 4 < sx < S.W - 4):
            continue
        tw = 8 * len(name)
        prawo = (sx + 4, sy - 8, sx + 8 + tw, sy + 8)
        lewo = (sx - 8 - tw, sy - 8, sx - 4, sy + 8)
        for box, tx, anchor in ((prawo, sx + 6, "ls"), (lewo, sx - 6, "rs")):
            if 2 < box[0] and box[2] < S.W - 2 and wolne(box):
                zajete.append(box)
                c.d.rectangle([sx - 2, sy - 2, sx + 2, sy + 2], fill=S.GREY)
                c.text(tx, sy + 5, name, S.GREY, 13, anchor=anchor)
                break
    c.d.polygon([(mx, my - 8), (mx + 6, my + 6), (mx - 6, my + 6)], fill=S.WHITE)
    radar_cols = [tuple(v) for v in _kolory_radaru(base)]
    return S.slide(title, f"Radar opadów, promień {R_KM} km, {hhmm}",
                   f"Radar RainViewer z {hhmm}, pierścienie 25 i 50 km.",
                   img=c.b64(extra=radar_cols), save=True)