#!/usr/bin/env python3
"""przejazdy.py ŹRÓDŁO [-o KATALOG] - analiza przejazdów z logów ekranu baterii (wb_leafspy).

ŹRÓDŁO: katalog z WB_CAN.TXT i WBFAST.TXT (np. karta zamontowana w WSL: /mnt/f, albo pliki
skopiowane z karty) albo obraz karty / urządzenie (wtedy pliki wyciąga leaf_log.py).

Wynik w KATALOGU (domyślnie ./przejazdy): raport.html (tabela uruchomień, szczegóły każdej jazdy
z wykresami) i przejazdy.csv. Tylko biblioteka standardowa Pythona.

Każde uruchomienie radia to osobna sesja w obu plikach. Rodzaj sesji:
  jazda      - przejechane co najmniej 0,3 km,
  ładowanie  - 0x510 podaje tryb ładowania (albo GID wzrosły o 3 w sesji od 5 min),
  postój     - reszta (zapłon/ACC bez jazdy).

Dane i skale (ramki szyny AV-CAN z tabeli VcanLIB radia):
  0x5b3  GID (bajt 4 bit 0 + bajt 5), SOH, paski naładowania, temperatura pakietu (bajt 0 × 0,5 - 40 °C,
         zgodna z 0x5C0 i wskaźnikiem w aucie; 0xfe/0xff = brak)
  0x5c5  licznik km (bajty 1-3)
  0x355  prędkość (bajty 0-1 / 100 km/h)
  0x260  moc napędu: ((b2<<8|b3)>>4) - 400, × 0,162 kW (sprawdzone na 9 jazdach: energia
         napędu z tej skali i ΔGID zgadzają się do 1%, gdy reszta odbiorników jest mała)
  0x510  klimatyzacja/ogrzewanie: ((b3>>1)&0x3f) × 0,25 kW (bit 7 b3 = włączona); temperatura
         zewnętrzna b7 / 2 - 40 °C. Odczyt mocy klimy jest zaniżony (z ΔGID wychodzi ~2,9× więcej
         na ogrzewanie), więc raport pokazuje go tylko pomocniczo.
  0x50a  READY: bajt 0 bit 7
  0x510  ładowanie: bajt 1 bity 0-2 (1 AC 110 V, 2 AC, 3 CHAdeMO)
  0x625  akumulator 12 V: bajt 2 / 16 V, ważny gdy bit 4 bajtu 3 (0xFF przy zgaszonym bicie = brak)
Energia z baterii = ΔGID × Wh/GID (domyślnie 80, --wh-gid). „Napęd" to dodatnia energia z 0x260
(--skala-mocy), „odzysk" ujemna, „ogrzewanie i reszta" = energia z baterii - napęd netto.

Czas: nagłówek sesji to zegar systemowy radia. Rok przed 2020 = zegar ustawiony z GPS bez
poprawki tygodni (+1024 tygodnie). Strefa radia domyślnie UTC-8 (--strefa-radia), raport w
czasie polskim.
"""
import argparse
import csv
import datetime as dt
import html
import os
import re
import subprocess
import sys
import tempfile

try:
    from zoneinfo import ZoneInfo
    PL = ZoneInfo('Europe/Warsaw')
except Exception:                      # bez tzdata: stałe +1 h
    PL = dt.timezone(dt.timedelta(hours=1))

MOC_MIN, MOC_MAX = 80, 110       # kW: odzysk / napęd, z zapasem (ZE0: ok. 30 / 80 kW)
RE_REC = re.compile(rb'(\d+) ([0-9a-f]{3}) ([01]) ([0-9a-f]{16})')
RE_HDR = re.compile(rb'=== WB leafspy start (\d+)-(\d+)-(\d+) (\d+):(\d+)')


# ---------------------------------------------------------------- wczytanie
class Sesja:
    def __init__(self, czas):
        self.czas = czas               # datetime UTC albo None
        self.ram = {}                  # id -> [(t_s, bajty)]
        self.fast = []                 # (t_s, kw_napedu, kw_klimy, gid)
        self.linie = []                # tekstowe linie programu

    def ramki(self, i):
        return self.ram.get(i, [])


def czas_naglowka(m, strefa):
    y, mo, d, h, mi = (int(x) for x in m.groups())
    try:
        t = dt.datetime(y, mo, d, h, mi)
    except ValueError:
        return None
    if y < 2020:
        t += dt.timedelta(weeks=1024)
    return (t - dt.timedelta(hours=strefa)).replace(tzinfo=dt.timezone.utc)


def wczytaj_can(p, strefa):
    ses = []
    cur = None
    with open(p, 'rb') as f:
        for l in f:
            if l.startswith(b'==='):
                m = RE_HDR.match(l)
                cur = Sesja(czas_naglowka(m, strefa) if m else None)
                ses.append(cur)
                continue
            if cur is None:
                continue
            m = RE_REC.match(l)
            if not m:
                cur.linie.append(l.decode('utf-8', 'replace').strip())
                continue
            if m.group(3) != b'1':
                continue
            i = int(m.group(2), 16)
            cur.ram.setdefault(i, []).append((int(m.group(1)) / 1000, bytes.fromhex(m.group(4).decode())))
    return ses


def wczytaj_fast(p, skala):
    ses, cur, pt = [], None, None
    with open(p, 'rb') as f:
        for l in f:
            q = l.split()
            if len(q) != 4:
                continue
            try:
                t, a, k, g = int(q[0]), int(q[1], 16), int(q[2], 16), int(q[3])
            except ValueError:
                continue
            if pt is None or t < pt:
                cur = []
                ses.append(cur)
            pt = t
            b, c = a.to_bytes(4, 'little'), k.to_bytes(4, 'little')
            raw = ((b[2] << 8) | b[3]) >> 4
            if not a or raw == 0 or raw >= 0xff0:   # brak ramki (same zera) albo znacznik nieważnej (0xfff0)
                continue
            kw = (raw - 400) * skala
            if not -MOC_MIN <= kw <= MOC_MAX:        # poza zakresem napędu Leafa: śmieć
                continue
            kl = ((c[3] >> 1) & 0x3f) * 0.25 if k else 0.0
            cur.append((t / 1000, kw, kl, g))
    return ses


def gid_5b3(b):
    g = ((b[4] & 1) << 8) | b[5]
    return g if 0 < g < 500 else None


def paruj(can, fast):
    """WBFAST nie ma nagłówków: sesje idą w tej samej kolejności co w WB_CAN.TXT. Dopasowanie po
    pierwszym poprawnym GID (z tolerancją 1), z przeskakiwaniem sesji bez szybkiego logu."""
    j = 0
    for s in can:
        g0 = next((gid_5b3(b) for t, b in s.ramki(0x5b3) if gid_5b3(b)), None)
        for k in range(j, min(j + 3, len(fast))):
            fg = next((x[3] for x in fast[k] if 0 < x[3] < 500), None)
            if g0 is None or fg is None or abs(fg - g0) <= 1:
                s.fast = fast[k]
                j = k + 1
                break


# ---------------------------------------------------------------- analiza
def schodki(lista, t):
    """wartość z ostatniej zmiany przed t (log zapisuje tylko zmiany)"""
    v = None
    for tt, x in lista:
        if tt > t:
            break
        v = x
    return v


def analiza(s, wh_gid):
    r = {'czas': s.czas}
    ready = [(t, (b[0] >> 7) & 1) for t, b in s.ramki(0x50a)]
    t_ready = next((t for t, x in ready if x), None)
    koniec = max([t for lst in s.ram.values() for t, _ in lst] + [s.fast[-1][0] if s.fast else 0] + [0])
    r['min'] = koniec / 60
    r['ready_od'] = t_ready
    r['ready_min'] = sum(t1 - t0 for (t0, x), (t1, _) in zip(ready, ready[1:] + [(koniec, 0)]) if x) / 60
    # prędkość i dystans
    v = [(t, ((b[0] << 8) | b[1]) / 100) for t, b in s.ramki(0x355)]
    km = 0.0
    for (t0, x), (t1, _) in zip(v, v[1:] + [(koniec, 0)]):
        if 0 <= x < 200:
            km += x * (t1 - t0) / 3600
    r['km_v'] = km
    odo = [((b[1] << 16) | (b[2] << 8) | b[3]) for t, b in s.ramki(0x5c5)]
    odo = [o for o in odo if 0 < o < 1000000]
    r['odo0'], r['odo1'] = (odo[0], odo[-1]) if odo else (None, None)
    r['km'] = km if km > 0.05 or not odo else float(odo[-1] - odo[0])
    r['vmax'] = max([x for t, x in v if x < 200], default=0)
    jazda = sum(t1 - t0 for (t0, x), (t1, _) in zip(v, v[1:] + [(koniec, 0)]) if 2 < x < 200)
    r['vsr'] = km / (jazda / 3600) if jazda > 60 else None
    r['jazda_min'] = jazda / 60
    # bateria
    gids = [(t, gid_5b3(b)) for t, b in s.ramki(0x5b3) if gid_5b3(b)]
    if not gids and s.fast:
        gids = [(t, g) for t, kw, kl, g in s.fast if 0 < g < 500]
    r['gid0'], r['gid1'] = (gids[0][1], gids[-1][1]) if gids else (None, None)
    b5 = [b for t, b in s.ramki(0x5b3) if gid_5b3(b)]
    r['soh'] = b5[-1][1] >> 1 if b5 else None
    r['paski'] = (b5[-1][6] >> 3) & 0x1f if b5 else None
    tp = [b[0] / 2 - 40 for b in b5 if b[0] < 0xfe]
    r['t_pakietu'] = tp[-1] if tp else None
    r['t_pakietu0'] = tp[0] if tp else None
    tryby = [b[1] & 7 for t, b in s.ramki(0x510)]
    r['lad_tryb'] = max(set(tryby), key=tryby.count) if tryby and any(tryby) else 0
    tz = [b[7] / 2 - 40 for t, b in s.ramki(0x510) if b[7] not in (0, 0xff)]
    r['t_zewn'] = sorted(tz)[len(tz) // 2] if tz else None
    dg = (r['gid0'] - r['gid1']) if gids else 0
    r['kwh'] = dg * wh_gid / 1000
    # energia z szybkiego logu (co ~100 ms)
    e_nap = e_odz = e_kl = 0.0
    for (t0, kw, kl, g), (t1, *_x) in zip(s.fast, s.fast[1:]):
        d = t1 - t0
        if 0 < d <= 1:
            if kw > 0:
                e_nap += kw * d / 3600
            else:
                e_odz -= kw * d / 3600
            e_kl += kl * d / 3600
    r['nap'], r['odz'], r['klima'] = e_nap, e_odz, e_kl
    r['reszta'] = r['kwh'] - (e_nap - e_odz) if dg > 0 and s.fast else None
    r['wh_km'] = r['kwh'] * 1000 / r['km'] if r['km'] >= 1 and dg > 0 else None
    if dg < 0 and gids:                       # ładowanie: średnia moc od pierwszego do ostatniego wzrostu GID
        t_a = next(t for t, g in gids if g > gids[0][1])
        t_b = next(t for t, g in gids if g == gids[-1][1])
        r['lad_kw'] = -r['kwh'] / ((t_b - t_a) / 3600) if t_b - t_a > 120 else None
    else:
        r['lad_kw'] = None
    # 12 V
    u = [(t, b[2] / 16) for t, b in s.ramki(0x625) if b[3] & 0x10]
    przed = [x for t, x in u if (t_ready is None or t < t_ready) and x < 13.0]
    r['v12_przed'] = min(przed) if przed else None
    po = [(t, x) for t, x in u if t_ready is not None and t >= t_ready]
    r['v12_szczyt'] = max([x for t, x in po], default=None)
    pozn = [x for t, x in po if t > t_ready + 60 and (schodki(ready, t) or 0)]
    r['v12_min_ready'] = min(pozn) if pozn else None
    r['v12_podtrz'] = next(((t - t_ready) / 60 for t, x in po if t > t_ready + 60 and x <= 13.3), None)
    r['v12_bez_lad_min'] = min([x for t, x in u if x < 13.0], default=None)
    # rodzaj
    if r['km'] >= 0.3:
        r['rodzaj'] = 'jazda'
    elif r['lad_tryb'] or (gids and r['gid1'] - r['gid0'] >= 3 and r['min'] >= 5):   # tryb ładowania z 0x510
        r['rodzaj'] = 'ładowanie'
    else:
        r['rodzaj'] = 'postój'
    r['_u'], r['_v'], r['_g'] = u, v, gids
    return r


# ---------------------------------------------------------------- raport
def f(x, n=1, suf=''):
    if x is None:
        return '–'
    return ('%.*f' % (n, x)).replace('.', ',') + suf


def kiedy(t):
    return t.astimezone(PL).strftime('%Y-%m-%d %H:%M') if t else '?'


def wykres(serie, t_max, h=150, w=760, y_min=None, y_max=None, jedn=''):
    """serie: [(nazwa, kolor, [(t, y)], schodki)] -> SVG"""
    pts = [y for _, _, d, _ in serie for _, y in d]
    if not pts or t_max <= 0:
        return ''
    lo = min(pts) if y_min is None else y_min
    hi = max(pts) if y_max is None else y_max
    if hi - lo < 1e-6:
        hi = lo + 1
    L, T, W, H = 46, 8, w - 56, h - 30
    X = lambda t: L + W * t / t_max
    Y = lambda y: T + H - H * (min(max(y, lo), hi) - lo) / (hi - lo)
    o = ['<svg viewBox="0 0 %d %d" width="100%%" class="w">' % (w, h)]
    for k in range(5):
        y = lo + (hi - lo) * k / 4
        o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="g"/><text x="%d" y="%.1f" class="l" text-anchor="end">%s</text>'
                 % (L, L + W, Y(y), Y(y), L - 4, Y(y) + 4, f(y, 1 if hi - lo < 10 else 0)))
    for k in range(0, int(t_max / 60) + 1, max(1, int(t_max / 60 / 8) or 1)):
        o.append('<text x="%.1f" y="%d" class="l" text-anchor="middle">%d min</text>' % (X(k * 60), h - 6, k))
    for nazwa, kol, d, sch in serie:
        if not d:
            continue
        if len(d) > 1500:                         # rzadziej, ale z ekstremami
            krok = len(d) // 750
            d2 = []
            for i in range(0, len(d), krok):
                part = d[i:i + krok]
                d2 += [min(part, key=lambda p: p[1]), max(part, key=lambda p: p[1])]
            d = sorted(d2)
        p = []
        for i, (t, y) in enumerate(d):
            if sch and i:
                p.append('%.1f,%.1f' % (X(t), Y(d[i - 1][1])))
            p.append('%.1f,%.1f' % (X(t), Y(y)))
        if sch:
            p.append('%.1f,%.1f' % (X(t_max), Y(d[-1][1])))
        o.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.4"/>' % (' '.join(p), kol))
    o.append('<text x="%d" y="14" class="l">%s</text>' % (L + 4, html.escape(jedn)))
    leg = ' · '.join('<tspan fill="%s">■</tspan> %s' % (k, html.escape(n)) for n, k, d, _ in serie if d)
    o.append('<text x="%d" y="14" class="l" text-anchor="end">%s</text></svg>' % (L + W, leg))
    return ''.join(o)


CSS = """body{font:14px/1.45 system-ui,sans-serif;margin:24px auto;max-width:1100px;color:#222;background:#fafafa}
h1{font-size:22px}a{color:#1f6fb2}h2{font-size:17px;margin-top:34px;border-top:1px solid #ccc;padding-top:14px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:4px 7px;border-bottom:1px solid #e3e3e3;text-align:right}
th{background:#eee;position:sticky;top:0}td.t,th.t{text-align:left}tr.jazda td{background:#fff}tr.postój td{color:#888}
.w{background:#fff;border:1px solid #ddd;margin:6px 0}.g{stroke:#e6e6e6}.l{font:11px system-ui;fill:#666}
.k{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px;margin:8px 0}
.k div{background:#fff;border:1px solid #ddd;padding:6px 9px}.k b{display:block;font-size:18px}td.u{color:#a35a00!important;font-weight:600}
.m{color:#666;font-size:12px}"""


def wykres_zuzycia(jazdy, w=760, h=300):
    """każda jazda: kreska od zużycia na sam napęd do zużycia całkowitego (różnica = ogrzewanie i reszta),
    oś x: średnia prędkość w ruchu; kółko ∝ dystans; numer jazdy"""
    pk = [r for n, r in jazdy if r['wh_km'] and r['vsr'] and r['reszta'] is not None]
    if not pk:
        return ''
    nap = lambda r: (r['nap'] - r['odz']) * 1000 / r['km']
    xs = [r['vsr'] for r in pk]
    ys = [v for r in pk for v in (r['wh_km'], nap(r))]
    x0, x1 = 10 * int(min(xs) / 10), 10 * int(max(xs) / 10 + 1)
    y0, y1 = 0, 50 * int(max(ys) / 50 + 1)
    L, T, W, H = 50, 26, w - 66, h - 60
    X = lambda x: L + W * (x - x0) / (x1 - x0)
    Y = lambda y: T + H - H * (y - y0) / (y1 - y0)
    o = ['<svg viewBox="0 0 %d %d" width="100%%" class="w">' % (w, h)]
    for k in range(0, y1 + 1, 50):
        o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="g"/><text x="%d" y="%.1f" class="l" text-anchor="end">%d</text>'
                 % (L, L + W, Y(k), Y(k), L - 4, Y(k) + 4, k))
    for k in range(x0, x1 + 1, 10):
        o.append('<text x="%.1f" y="%d" class="l" text-anchor="middle">%d</text>' % (X(k), T + H + 16, k))
    o.append('<text x="%d" y="%d" class="l" text-anchor="middle">średnia prędkość w ruchu, km/h</text>' % (L + W / 2, h - 8))
    o.append('<text x="%d" y="14" class="l">Wh/km</text>' % (L - 40))
    o.append('<text x="%d" y="14" class="l" text-anchor="end"><tspan fill="#1f6fb2">●</tspan> sam napęd  '
             '<tspan fill="#555">●</tspan> razem z ogrzewaniem i resztą</text>' % (L + W))
    etyk = []
    for n, r in jazdy:
        if r not in pk:
            continue
        x, yt, yn = X(r['vsr']), Y(r['wh_km']), Y(nap(r))
        rr = 3 + min(6, r['km'] / 3)
        o.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="#bbb" stroke-width="3"/>' % (x, x, yt, yn))
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#1f6fb2"/><circle cx="%.1f" cy="%.1f" r="%.1f" fill="#555"/>' % (x, yn, rr, x, yt, rr))
        ly = yt + 4
        while any(abs(ly - py) < 12 and abs(x - px) < 34 for px, py in etyk):   # numery nie mogą na siebie wchodzić
            ly -= 12
        etyk.append((x, ly))
        o.append('<a href="%s"><text x="%.1f" y="%.1f" class="l">%d</text></a>' % (nazwa_strony(n, r), x + rr + 3, ly, n))
    o.append('</svg>')
    return ''.join(o)


def wykres_ogrzewania(jazdy, w=760, h=230):
    """słupki: energia na ogrzewanie i resztę w każdej jeździe, z udziałem w zużyciu i temp. zewnętrzną"""
    pk = [(n, r) for n, r in jazdy if r['reszta'] is not None and r['kwh'] > 0]
    if not pk:
        return ''
    hi = max(0.5, max(max(r['reszta'], 0) for n, r in pk) * 1.15)
    L, T, W, H = 50, 26, w - 66, h - 66
    bw = W / len(pk)
    Y = lambda y: T + H - H * y / hi
    o = ['<svg viewBox="0 0 %d %d" width="100%%" class="w">' % (w, h)]
    for k in range(5):
        y = hi * k / 4
        o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="g"/><text x="%d" y="%.1f" class="l" text-anchor="end">%s</text>'
                 % (L, L + W, Y(y), Y(y), L - 4, Y(y) + 4, f(y, 1)))
    o.append('<text x="%d" y="14" class="l">kWh na ogrzewanie i resztę (nad słupkiem: udział w zużyciu jazdy)</text>' % (L - 40))
    for i, (n, r) in enumerate(pk):
        x = L + i * bw + bw * 0.2
        v = max(r['reszta'], 0)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#a35a00"/>' % (x, Y(v), bw * 0.6, Y(0) - Y(v)))
        o.append('<text x="%.1f" y="%.1f" class="l" text-anchor="middle">%d%%</text>' % (x + bw * 0.3, Y(v) - 4, round(100 * v / r['kwh'])))
        o.append('<a href="%s"><text x="%.1f" y="%.1f" class="l" text-anchor="middle">%d</text></a>' % (nazwa_strony(n, r), x + bw * 0.3, T + H + 15, n))
        o.append('<text x="%.1f" y="%.1f" class="l" text-anchor="middle">%s °C</text>' % (x + bw * 0.3, T + H + 30, f(r['t_zewn'], 0)))
    o.append('<text x="%d" y="%d" class="l">jazda / temp. zewn.</text>' % (4, T + H + 15))
    o.append('</svg>')
    return ''.join(o)


def strona(tytul, tresc):
    return ('<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>%s</body></html>'
            % (html.escape(tytul), CSS, tresc))


def nazwa_strony(n, r):
    return '%02d-%s.html' % (n, 'jazda' if r['rodzaj'] == 'jazda' else 'ladowanie')


def raport(wyn, zrodlo, wh_gid, skala):
    """-> {plik: html}: raport.html z listą, osobna strona na każdą jazdę i każde ładowanie"""
    jazdy = [r for r in wyn if r['rodzaj'] == 'jazda']
    o = []
    o.append('<h1>Przejazdy Leaf</h1><p class="m">Źródło: %s · %d uruchomień radia, %d jazd · %s Wh/GID, %s kW/jedn. mocy napędu</p>'
             % (html.escape(zrodlo), len(wyn), len(jazdy), f(wh_gid, 0), f(skala, 3)))
    if jazdy:
        km = sum(r['km'] for r in jazdy)
        kwh = sum(r['kwh'] for r in jazdy if r['kwh'] > 0)
        nap = sum(r['nap'] - r['odz'] for r in jazdy if r['reszta'] is not None)
        res = sum(r['reszta'] for r in jazdy if r['reszta'] is not None)
        o.append('<div class="k"><div>dystans<b>%s km</b></div><div>z baterii<b>%s kWh</b></div><div>średnio<b>%s Wh/km</b></div>'
                 '<div>napęd netto<b>%s kWh</b></div><div>ogrzewanie i reszta<b>%s kWh</b></div><div>odzysk<b>%s kWh</b></div></div>'
                 % (f(km), f(kwh, 2), f(kwh * 1000 / km if km else None, 0), f(nap, 2), f(res, 2),
                    f(sum(r['odz'] for r in jazdy), 2)))
    o.append('<table><tr><th class="t">#</th><th class="t">kiedy</th><th class="t">rodzaj</th><th>min</th><th>km</th><th>śr/max km/h</th>'
             '<th>GID</th><th>kWh</th><th>Wh/km</th><th>napęd</th><th>odzysk</th><th>ogrz.+reszta</th><th>°C zewn.</th>'
             '<th>12 V przed READY</th><th>12 V szczyt</th><th>podtrz. po</th></tr>')
    for n, r in enumerate(wyn, 1):
        o.append('<tr class="%s"><td class="t">%s</td><td class="t">%s</td><td class="t">%s</td><td>%s</td><td>%s</td><td>%s</td>'
                 '<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class="%s">%s</td><td>%s</td><td>%s</td></tr>'
                 % (r['rodzaj'], ('<a href="%s">%d</a>' % (nazwa_strony(n, r), n)) if r['rodzaj'] != 'postój' else n, kiedy(r['czas']), r['rodzaj'],
                    f(r['min']), f(r['km']) if r['rodzaj'] == 'jazda' else '–',
                    ('%s / %s' % (f(r['vsr'], 0), f(r['vmax'], 0))) if r['rodzaj'] == 'jazda' else '–',
                    '%s→%s' % (r['gid0'], r['gid1']) if r['gid0'] is not None else '–',
                    (f(r['kwh'], 2) if r['kwh'] > 0 else '+' + f(-r['kwh'], 2)) if r['gid0'] is not None and r['kwh'] else '–', f(r['wh_km'], 0),
                    f(r['nap'], 2) if r['nap'] else '–', f(r['odz'], 2) if r['odz'] else '–', f(r['reszta'], 2),
                    f(r['t_zewn'], 1), 'u' if r['v12_przed'] is not None and r['v12_przed'] < 11.5 else '',
                    f(r['v12_przed'], 2), f(r['v12_szczyt'], 2), f(r['v12_podtrz'], 0, ' min')))
    o.append('</table><p class="m">Energia z baterii = ΔGID × %s Wh. Napęd/odzysk z ramki 0x260, „ogrzewanie i reszta” = z baterii − napęd netto '
             '(ogrzewanie, klimatyzacja, światła, 12 V; dokładność ±1 GID = ±%s kWh). 12 V przed READY: najniższe napięcie bez ładowania '
             'przed READY (pomarańczowe poniżej 11,5 V; brak, gdy radio wstało już w READY).</p>' % (f(wh_gid, 0), f(wh_gid / 1000, 2)))
    jz = [(n, r) for n, r in enumerate(wyn, 1) if r['rodzaj'] == 'jazda']
    if jz:
        o.append('<h2>Zużycie a prędkość</h2><p class="m">Każda jazda: niebieski punkt = sam napęd (z ramki 0x260, po odliczeniu '
                 'odzysku), szary = całe zużycie z baterii. Szara kreska między nimi to ogrzewanie i reszta. Wielkość punktu ∝ dystans, '
                 'numer prowadzi do jazdy. Krótkie jazdy mają duży błąd (±1 GID).</p>')
        o.append(wykres_zuzycia(jz))
        o.append('<h2>Ogrzewanie i reszta odbiorników</h2>')
        o.append(wykres_ogrzewania(jz))
    strony = {'raport.html': strona('Przejazdy Leaf', ''.join(o))}
    szcz = [(n, r) for n, r in enumerate(wyn, 1) if r['rodzaj'] != 'postój']
    for k, (n, r) in enumerate(szcz):
        o = []
        nav = ['<a href="raport.html">↑ lista</a>']
        if k:
            nav.insert(0, '<a href="%s">← %d</a>' % (nazwa_strony(*szcz[k - 1]), szcz[k - 1][0]))
        if k + 1 < len(szcz):
            nav.append('<a href="%s">%d →</a>' % (nazwa_strony(*szcz[k + 1]), szcz[k + 1][0]))
        o.append('<p class="m">%s</p>' % ' · '.join(nav))
        tm = r['min'] * 60
        o.append('<h1>%d. %s · %s · %s min</h1>' % (n, r['rodzaj'], kiedy(r['czas']), f(r['min'])))
        if r['rodzaj'] == 'ładowanie':
            moc = []
            g = r['_g']
            kroki = [(t, x) for (t, x), (t0, x0) in zip(g[1:], g) if x > x0]
            for i in range(3, len(kroki)):           # moc z 3 ostatnich przyrostów GID
                (ta, ga), (tb, gb) = kroki[i - 3], kroki[i]
                if tb > ta:
                    moc.append((tb, (gb - ga) * wh_gid / 1000 / ((tb - ta) / 3600)))
            r['lad_max'] = max([m for t, m in moc], default=None)
            o.append('<div class="k"><div>rodzaj<b>%s</b></div><div>naładowano<b>%s kWh</b></div><div>GID<b>%s → %s</b></div><div>średnia moc<b>%s kW</b></div>'
                     '<div>najwyższa moc<b>%s kW</b></div><div>pakiet<b>%s → %s °C</b></div><div>12 V najniżej bez ładowania<b>%s V</b></div></div>'
                     % ({1: 'AC 110 V', 2: 'AC', 3: 'CHAdeMO'}.get(r['lad_tryb'], '?'), f(-r['kwh'], 2), r['gid0'], r['gid1'],
                        f(r['lad_kw'], 1), f(r['lad_max'], 1), f(r['t_pakietu0'], 1), f(r['t_pakietu'], 1), f(r['v12_bez_lad_min'], 2)))
            if moc:
                o.append(wykres([('moc ładowania (z przyrostu GID)', '#2e7d32', moc, False)], tm, y_min=0, jedn='kW'))
        else:
            o.append('<div class="k"><div>dystans<b>%s km</b></div><div>licznik<b>%s → %s km</b></div><div>GID<b>%s → %s</b></div>'
                     '<div>z baterii<b>%s kWh</b></div><div>zużycie<b>%s Wh/km</b></div><div>napęd / odzysk<b>%s / %s kWh</b></div>'
                     '<div>ogrzewanie i reszta<b>%s kWh</b></div><div>klima wg 0x510<b>%s kWh</b></div><div>temp. zewn. / pakietu<b>%s / %s → %s °C</b></div>'
                     '<div>SOH / paski naładowania<b>%s %% / %s</b></div><div>12 V przed READY<b>%s V</b></div><div>12 V szczyt / min w READY<b>%s / %s V</b></div></div>'
                     % (f(r['km']), r['odo0'] or '–', r['odo1'] or '–', r['gid0'], r['gid1'], f(r['kwh'], 2), f(r['wh_km'], 0),
                        f(r['nap'], 2), f(r['odz'], 2), f(r['reszta'], 2), f(r['klima'], 2), f(r['t_zewn'], 1), f(r['t_pakietu0'], 1), f(r['t_pakietu'], 1),
                        r['soh'] if r['soh'] is not None else '–', r['paski'] if r['paski'] is not None else '–',
                        f(r['v12_przed'], 2), f(r['v12_szczyt'], 2), f(r['v12_min_ready'], 2)))
        s = r['_s']
        if r['_v']:
            o.append(wykres([('prędkość', '#555', r['_v'], True)], tm, y_min=0, jedn='km/h'))
        if s.fast:
            krok = max(1, len(s.fast) // 700)            # średnie z kilku sekund: czytelny przebieg
            sr = []
            for i in range(0, len(s.fast), krok):
                part = s.fast[i:i + krok]
                sr.append((part[0][0], sum(p[1] for p in part) / len(part)))
            kl = [(t, k) for t, kw, k, g in s.fast[::krok]]
            o.append(wykres([('napęd (0x260)', '#1f6fb2', sr, False), ('klima wg 0x510', '#a35a00', kl, True)], tm, jedn='kW'))
        if r['_g']:
            o.append(wykres([('GID', '#2e7d32', r['_g'], True)], tm, jedn='GID'))
        if r['_u']:
            o.append(wykres([('12 V', '#555', r['_u'], True)], tm, y_min=10, y_max=15, jedn='V'))
        strony[nazwa_strony(n, r)] = strona('%d. %s %s' % (n, r['rodzaj'], kiedy(r['czas'])), ''.join(o))
    return strony


POLA = ['kiedy', 'rodzaj', 'lad_tryb', 'lad_kw', 'min', 'ready_min', 'jazda_min', 'km', 'odo0', 'odo1', 'vsr', 'vmax', 'gid0', 'gid1', 'kwh', 'wh_km',
        'nap', 'odz', 'reszta', 'klima', 't_zewn', 't_pakietu0', 't_pakietu', 'soh', 'paski', 'v12_przed', 'v12_szczyt', 'v12_min_ready',
        'v12_podtrz', 'v12_bez_lad_min']


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('zrodlo')
    ap.add_argument('-o', '--wynik', default='przejazdy')
    ap.add_argument('--wh-gid', type=float, default=80.0)
    ap.add_argument('--skala-mocy', type=float, default=0.162)
    ap.add_argument('--strefa-radia', type=float, default=-8.0, help='strefa zegara radia, godziny od UTC (domyślnie -8)')
    a = ap.parse_args(argv)
    src = a.zrodlo
    tmp = None
    if not os.path.isdir(src):
        tmp = tempfile.mkdtemp(prefix='leaflog')
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'leaf_log.py'), src, tmp], check=True)
        src = tmp
    try:
        wyn = analizuj(src, a.wynik, a.wh_gid, a.skala_mocy, a.strefa_radia, opis=a.zrodlo)
    except FileNotFoundError as e:
        sys.exit(str(e))
    j = [r for r in wyn if r['rodzaj'] == 'jazda']
    print('%d uruchomień, %d jazd, %s km, %s kWh z baterii' % (len(wyn), len(j), f(sum(r['km'] for r in j)),
                                                              f(sum(r['kwh'] for r in j if r['kwh'] > 0), 2)))
    print('raport: %s' % os.path.join(a.wynik, 'raport.html'))


def analizuj(src, wynik, wh_gid=80.0, skala=0.162, strefa=-8.0, opis=None):
    """Analiza katalogu z WB_CAN.TXT (+ WBFAST.TXT): zapisuje raport w `wynik`, zwraca listę wyników sesji
    (słowniki z analiza(), bez pól zaczynających się od '_'). Używane też przez integrację HA leafmod."""
    def plik(n):
        for x in os.listdir(src):
            if x.upper() == n:
                return os.path.join(src, x)
    pc = plik('WB_CAN.TXT')
    if not pc:
        raise FileNotFoundError('brak WB_CAN.TXT w %s (ekran baterii zapisuje go od startu radia)' % src)
    can = wczytaj_can(pc, strefa)
    pf = plik('WBFAST.TXT')
    if pf:
        paruj(can, wczytaj_fast(pf, skala))
    wyn = []
    for s in can:
        if not s.ram:
            continue
        r = analiza(s, wh_gid)
        r['_s'] = s
        wyn.append(r)
    os.makedirs(wynik, exist_ok=True)
    for x in os.listdir(wynik):                      # stare strony jazd z poprzedniego raportu
        if re.fullmatch(r'\d\d-(jazda|ladowanie)\.html', x):
            os.remove(os.path.join(wynik, x))
    for nazwa, tresc in raport(wyn, opis or src, wh_gid, skala).items():
        with open(os.path.join(wynik, nazwa), 'w', encoding='utf-8') as fo:
            fo.write(tresc)
    with open(os.path.join(wynik, 'przejazdy.csv'), 'w', newline='', encoding='utf-8') as fo:
        w = csv.writer(fo, delimiter=';')
        w.writerow(POLA)
        for r in wyn:
            w.writerow([kiedy(r['czas']) if k == 'kiedy' else ('' if r.get(k) is None else
                        (('%.3f' % r[k]).replace('.', ',') if isinstance(r[k], float) else r[k])) for k in POLA])
    return [{k: v for k, v in r.items() if not k.startswith('_')} for r in wyn]

if __name__ == '__main__':
    main()
