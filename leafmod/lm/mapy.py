"""Zestawy map: obszar (promień, województwa, cała Polska), zapis, budowa i aktualizacja przez osm2clarion."""
import glob
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time

from . import konf as K
from . import ui

POLSKA = {'id': 49715, 'nazwa': 'Polska', 'bbox': [14.1, 49.0, 24.2, 54.9]}
PL = {'id': 'poland', 'nazwa': 'Polska', 'iso2': 'PL', 'url': 'https://download.geofabrik.de/europe/poland-latest.osm.pbf'}
ISO_NUM = {'AL': 8, 'AD': 20, 'AT': 40, 'BY': 112, 'BE': 56, 'BA': 70, 'BG': 100, 'HR': 191, 'CY': 196, 'CZ': 203,
           'DK': 208, 'EE': 233, 'FI': 246, 'FR': 250, 'DE': 276, 'GR': 300, 'HU': 348, 'IS': 352, 'IE': 372,
           'IT': 380, 'LV': 428, 'LI': 438, 'LT': 440, 'LU': 442, 'MT': 470, 'MD': 498, 'MC': 492, 'ME': 499,
           'NL': 528, 'MK': 807, 'NO': 578, 'PL': 616, 'PT': 620, 'RO': 642, 'RU': 643, 'SM': 674, 'RS': 688,
           'SK': 703, 'SI': 705, 'ES': 724, 'SE': 752, 'CH': 756, 'UA': 804, 'GB': 826, 'VA': 336}


_o2c = K.o2c


def kraje():
    """kraje Europy z indeksu Geofabrik: [{id, nazwa, iso2, url}], Polska pierwsza"""
    _o2c()
    import geofab
    idx = geofab.fetch_index(os.path.join(K.OSM, 'geofabrik-index.json'))
    out = []
    for f in geofab.load_index(idx):
        pr = f['properties']
        iso = pr.get('iso3166-1:alpha2') or []
        if pr.get('parent') != 'europe' or len(iso) != 1 or 'pbf' not in pr.get('urls', {}):
            continue
        out.append({'id': pr['id'], 'nazwa': pr['name'], 'iso2': iso[0], 'url': pr['urls']['pbf']})
    out.sort(key=lambda k: k['nazwa'])
    return [PL] + [k for k in out if k['iso2'] != 'PL']


def kraj_z(z):
    return z.get('kraj') or PL
KOMORKI_PL = ['B48R050R', 'B48R058R', 'B50R050R', 'B50R058R']     # kafelki karty QY7 2011 nad Polską


# ---------------------------------------------------------------- dane OSM

def pbf(kraj=None):
    kraj = kraj or PL
    url = K.ustawienia()['osm_url'] if kraj['iso2'] == 'PL' else kraj['url']
    return os.path.join(K.OSM, os.path.basename(url))


def wiek_dni(path):
    return (time.time() - os.path.getmtime(path)) / 86400 if os.path.exists(path) else None


def pobierz_osm(pytaj=True, kraj=None):
    """Ściąga wyciąg OSM (Geofabrik). Zwraca ścieżkę."""
    kraj = kraj or PL
    p = pbf(kraj)
    url = K.ustawienia()['osm_url'] if kraj['iso2'] == 'PL' else kraj['url']
    w = wiek_dni(p)
    maks = K.ustawienia()['osm_max_dni']
    if w is not None and w <= maks:
        return p
    if w is not None and pytaj and not ui.tak_nie('Dane OSM mają %.0f dni (%s).\nPobrać aktualne (ok. 2 GB)?' % (w, p)):
        return p
    os.makedirs(K.OSM, exist_ok=True)
    ui.naglowek('pobieranie danych OSM: %s' % url)
    tmp = p + '.part'
    K.run(['wget', '-c', '--progress=dot:giga', '-O', tmp, url], opis='pobieranie danych OSM',
          postep=_wget_postep)
    os.replace(tmp, p)
    for f in glob.glob(os.path.join(K.OSM, '%s-granice.*' % kraj['iso2'])):
        os.remove(f)
    return p


def _ksztalty(g):
    polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
    rings = []
    for poly in polys:
        ring = poly[0]
        step = max(1, len(ring) // 1500)
        rings.append([[round(x, 5), round(y, 5)] for x, y in ring[::step]])
    xs = [x for r in rings for x, _ in r]
    ys = [y for r in rings for _, y in r]
    return rings, [min(xs), min(ys), max(xs), max(ys)]


def granice(kraj=None):
    """{'kraj': {id, iso_num, bbox}, 'regiony': [{id, nazwa, bbox, ringi}], 'poziom'} z wyciągu OSM (osmium)."""
    kraj = kraj or PL
    out = os.path.join(K.OSM, '%s-granice.json' % kraj['iso2'])
    src = pbf(kraj)
    if not os.path.exists(src):
        src = pobierz_osm(pytaj=False, kraj=kraj)
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        return K.wczytaj_json(out)
    if not shutil.which('osmium'):
        raise SystemExit('brak osmium (sudo apt install osmium-tool) - uruchom: leafmod setup')
    ui.naglowek('granice administracyjne z danych OSM (%s)' % kraj['nazwa'])
    f1 = os.path.join(K.OSM, '%s-granice.osm.pbf' % kraj['iso2'])
    f2 = os.path.join(K.OSM, '%s-granice.geojson' % kraj['iso2'])
    K.run(['osmium', 'tags-filter', '-O', '-o', f1, src, 'r/admin_level=2,4,6'], opis='wybór granic')
    K.run(['osmium', 'export', '-O', '-o', f2, '-f', 'geojson', '--geometry-types=polygon', '-a', 'type,id', f1],
          opis='kształty granic')
    with open(f2, encoding='utf-8') as f:
        feats = json.load(f)['features']
    panstwo, poz = None, {'4': [], '6': []}
    for ft in feats:
        pr = ft.get('properties', {})
        if pr.get('boundary') != 'administrative' or pr.get('@type') not in (None, 'relation'):
            continue
        rid = pr.get('@id')
        if isinstance(rid, str):
            rid = int(re.sub(r'\D', '', rid) or 0)
        lvl = pr.get('admin_level')
        if lvl == '2' and kraj['iso2'] in (pr.get('ISO3166-1'), pr.get('ISO3166-1:alpha2')):
            rings, bb = _ksztalty(ft['geometry'])
            num = pr.get('ISO3166-1:numeric')
            panstwo = {'id': rid, 'iso_num': int(num) if num and num.isdigit() else ISO_NUM.get(kraj['iso2']),
                       'bbox': bb, 'ringi': rings}
        elif lvl in poz:
            iso2 = pr.get('ISO3166-2', '')
            if iso2 and not iso2.startswith(kraj['iso2'] + '-'):
                continue                                  # region sąsiada, który zahacza o wyciąg
            rings, bb = _ksztalty(ft['geometry'])
            poz[lvl].append({'id': rid, 'nazwa': pr.get('name', str(rid)), 'bbox': bb, 'ringi': rings})
    if not panstwo and kraj['iso2'] == 'PL':
        panstwo = {'id': POLSKA['id'], 'iso_num': 616, 'bbox': POLSKA['bbox'], 'ringi': []}
    if not panstwo:
        raise SystemExit('nie znalazłem granicy państwa %s (admin_level=2) w %s' % (kraj['iso2'], src))
    lvl = '4' if len(poz['4']) >= 2 else '6'
    reg = sorted(poz[lvl], key=lambda r: r['nazwa'])
    if panstwo['ringi']:
        # bez regionów, których środek leży poza państwem (sąsiedzi bez tagu ISO3166-2)
        reg = [r for r in reg if any(_w_srodku((r['bbox'][0] + r['bbox'][2]) / 2, (r['bbox'][1] + r['bbox'][3]) / 2, rg)
                                     for rg in panstwo['ringi'])] or reg
    res = {'kraj': panstwo, 'regiony': reg, 'poziom': int(lvl)}
    K.zapisz_json(out, res)
    return res


def indeks_woj(kraj=None):
    return granice(kraj)['regiony']


# ---------------------------------------------------------------- geometria

def _xy(lon, lat, lon0, lat0):
    return ((lon - lon0) * 111.32 * math.cos(math.radians(lat0)), (lat - lat0) * 110.57)


def _w_srodku(x, y, ring):
    hit = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def odleglosc_km(lon, lat, woj):
    """Odległość punktu od województwa (0 = w środku)."""
    best = 1e9
    for ring in woj['ringi']:
        pts = [_xy(x, y, lon, lat) for x, y in ring]
        if _w_srodku(0, 0, pts):
            return 0.0
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            dx, dy = x1 - x0, y1 - y0
            t = 0 if dx == dy == 0 else max(0, min(1, -(x0 * dx + y0 * dy) / (dx * dx + dy * dy)))
            best = min(best, math.hypot(x0 + t * dx, y0 + t * dy))
    return best


def komorka_box(n):
    lat = int(n[1:3], 16) * 2 / 3
    lon = 100 - int(n[4:7], 16)
    return lon, lat, lon + 8, lat + 16 / 3


def _kafelki_ze1(baza):
    """kafelki MAPAL001 karty QY8: wolumen z mapą nie musi być pierwszą partycją, więc szukamy we wszystkich"""
    _o2c()
    import cardinfo
    import cws_sys
    with open(baza, 'rb') as f:
        for lba in cws_sys.partitions(f):
            try:
                v = cws_sys.Volume(f, lba)
            except (ValueError, struct.error):
                continue
            hit = None if v.exfat else cardinfo.find_dir(v, ['MAPAL001'])
            if hit:
                t = sorted(e[0].upper()[:-4] for e in v.entries(*hit)
                           if not e[1] and re.fullmatch(r'B[0-9A-F]{2}R[0-9A-F]{3}R\.DAT', e[0].upper()))
                if t:
                    return t
    raise SystemExit('nie znalazłem kafelków mapy (MAPAL001) na karcie %s' % baza)


def kafelki_karty():
    """nazwy kafelków mapy na karcie bazowej (MAPAL001), z pamięci podręcznej"""
    p = os.path.join(K.DANE, 'kafelki.txt')
    if os.path.exists(p):
        return [l.strip() for l in open(p) if l.strip()]
    from . import srodowisko
    baza = srodowisko.baza_ok()
    if K.ZE1:
        t = _kafelki_ze1(baza)
        with open(p, 'w') as f:
            f.write('\n'.join(t) + '\n')
        return t
    off = srodowisko.partycja_fat(baza)
    r = subprocess.run(['mdir', '-b', '-i', '%s@@%d' % (baza, off), '::MAPAL001'], capture_output=True, text=True,
                       env=dict(os.environ, MTOOLS_SKIP_CHECK='1'))
    t = sorted({l.rsplit('/', 1)[-1].split('.')[0] for l in r.stdout.splitlines()
                if re.match(r'B[0-9A-F]{2}R[0-9A-F]{3}R', l.rsplit('/', 1)[-1])})
    if not t:
        return list(KOMORKI_PL)
    with open(p, 'w') as f:
        f.write('\n'.join(t) + '\n')
    return t


def komorki(bbox, kafelki=None):
    m = 1 / 60
    x0, y0, x1, y1 = bbox
    out = []
    for n in (kafelki or KOMORKI_PL):
        a, b, c, d = komorka_box(n)
        if x0 < c + m and x1 > a - m and y0 < d + m and y1 > b - m:
            out.append(n)
    return out


def suma_bbox(boxy):
    return [round(min(b[0] for b in boxy) - 0.05, 2), round(min(b[1] for b in boxy) - 0.05, 2),
            round(max(b[2] for b in boxy) + 0.05, 2), round(max(b[3] for b in boxy) + 0.05, 2)]


# ---------------------------------------------------------------- zestawy

def plik(slug):
    return os.path.join(K.ZESTAWY, slug, 'zestaw.json')


PRESETY = [
    {'nazwa': 'Małopolska i Śląsk', 'slug': 'malopolska-slask', 'typ': 'wojewodztwa',
     'relacje': [224459, 224462], 'nazwy': ['województwo małopolskie', 'województwo śląskie'],
     'bbox': [17.95, 49.1, 21.5, 51.15], 'komorki': ['B48R050R', 'B48R058R']},
    {'nazwa': 'Cała Polska', 'slug': 'polska', 'typ': 'kraj', 'relacje': [POLSKA['id']], 'nazwy': ['Polska'],
     'bbox': POLSKA['bbox'], 'komorki': list(KOMORKI_PL)},
]


def presety():
    """gotowe zestawy przy pierwszym uruchomieniu"""
    if glob.glob(os.path.join(K.ZESTAWY, '*', 'zestaw.json')):
        return
    for z in PRESETY:
        z = dict(z, utworzono=K.teraz())
        K.zapisz_json(plik(z['slug']), z)


def wszystkie():
    presety()
    out = []
    for p in sorted(glob.glob(os.path.join(K.ZESTAWY, '*', 'zestaw.json'))):
        z = K.wczytaj_json(p)
        if z:
            out.append(z)
    return out


def obraz(z):
    return os.path.join(K.MAPY, z['slug'] + '.img')


def opis(z):
    if z['typ'] == 'promien':
        t = 'promień %(km)s km od %(lat)s, %(lon)s' % z.get('parametry', {})
    else:
        t = {'wojewodztwa': 'województwa', 'kraj': 'cała Polska'}.get(z['typ'], z['typ'])
    s = '%s [%s]: %s (%s)' % (z['nazwa'], kraj_z(z)['nazwa'], t, ', '.join(z['nazwy']))
    b = z.get('zbudowano')
    s += '\n   ' + ('zbudowany %s, dane OSM z %s' % (b['data'], b['osm']) if b else 'jeszcze nie zbudowany')
    img = obraz(z)
    if os.path.exists(img):
        t = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(img)))
        if not b or t > b['data']:
            s += '\n   obraz mapy z %s (zbudowany poza kreatorem leafmod)' % t
    return s


def nowy():
    nazwa = ui.tekst('Nazwa zestawu map (np. "Malopolska i Slask", "100 km od domu"):', '')
    if not nazwa:
        return None
    s = K.slug(nazwa)
    if os.path.exists(plik(s)) and not ui.tak_nie('Zestaw "%s" już jest. Zastąpić?' % s, False):
        return None
    kr = ui.menu('Kraj mapy:', [('PL', 'Polska' if K.ZE1 else 'Polska (profil dopracowany: polskie litery, ikony, adresy)'),
                                ('inny', 'Inny kraj Europy (profil generowany - eksperymentalnie)')], 'PL')
    kraj = PL
    if kr == 'inny':
        lista = [k for k in kraje() if k['iso2'] != 'PL']
        iso = ui.menu('Który kraj?', [(k['iso2'], '%s (%s)' % (k['nazwa'], k['iso2'])) for k in lista])
        kraj = next(k for k in lista if k['iso2'] == iso)
    typ = ui.wybor_jednego('Jaki obszar ma mieć mapa?', [
        ('promien', 'Promień od punktu (całe regiony/województwa, które zahaczają o koło)'),
        ('wojewodztwa', 'Wybrane regiony/województwa'),
        ('kraj', 'Cały kraj (najdłuższa budowa)')], 'promien')
    z = {'nazwa': nazwa, 'slug': s, 'typ': typ, 'utworzono': K.teraz(), 'kraj': kraj}
    kaf = kafelki_karty()
    if typ == 'kraj':
        if kraj['iso2'] == 'PL':
            z.update(relacje=[POLSKA['id']], nazwy=['Polska'], bbox=POLSKA['bbox'], komorki=list(KOMORKI_PL))
        else:
            g = granice(kraj)['kraj']
            z.update(relacje=[g['id']], nazwy=[kraj['nazwa']], bbox=suma_bbox([g['bbox']]))
            z['komorki'] = komorki(z['bbox'], kaf)
            if not z['komorki']:
                ui.info('Karta nie ma kafelków nad tym krajem.')
                return None
    else:
        wo = indeks_woj(kraj)
        if typ == 'promien':
            while True:
                t = ui.tekst('Punkt środka: szerokość, długość geograficzna (np. 50.0617, 19.9373 - Kraków):',
                             '50.0617, 19.9373')
                km = ui.tekst('Promień w km:', '100')
                try:
                    lat, lon = [float(v) for v in t.replace(';', ',').split(',')[:2]]
                    km = float(km.replace(',', '.'))
                    break
                except ValueError:
                    ui.info('Nie rozumiem współrzędnych albo promienia. Przykład: 50.0617, 19.9373 i 100')
            wyb = [w for w in wo if odleglosc_km(lon, lat, w) <= km]
            z['parametry'] = {'lat': lat, 'lon': lon, 'km': km}
            if not wyb:
                ui.info('W tym promieniu nie ma żadnego województwa.')
                return None
        else:
            ids = ui.wybor_wielu('Zaznacz województwa (spacja zaznacza, Enter zatwierdza):',
                                 [(str(w['id']), w['nazwa'], False) for w in wo])
            wyb = [w for w in wo if str(w['id']) in ids]
            if not wyb:
                return None
        z.update(relacje=[w['id'] for w in wyb], nazwy=[w['nazwa'] for w in wyb],
                 bbox=suma_bbox([w['bbox'] for w in wyb]))
        z['komorki'] = komorki(z['bbox'], kaf)
        if not z['komorki']:
            ui.info('Karta nie ma kafelków nad tym obszarem.')
            return None
    co = 'Drogi i adresy' if K.ZE1 else 'Drogi, adresy, POI i tło'
    tekst = ('Zestaw: %s (%s)\nObszar: %s\nRelacje OSM: %s\nKafelki karty: %s\n\n' + co +
             ' wewnątrz obszaru będą z OSM. Uwaga: w tych kafelkach drogi '
             'POZA obszarem znikną (tak buduje osm2clarion), reszta Europy zostaje jak na karcie.\n\nZapisać?'
             % (nazwa, kraj['nazwa'], ', '.join(z['nazwy']), ', '.join(map(str, z['relacje'])), ', '.join(z['komorki'])))
    if not ui.tak_nie(tekst):
        return None
    K.zapisz_json(plik(s), z)
    return z


# ---------------------------------------------------------------- budowa

def _profil_inny(z):
    """profil kraju bez własnego profilu: gen_profile.py osm2clarion z obszarem tego zestawu"""
    from . import srodowisko
    _o2c()
    import cardinfo
    import gen_profile as G
    kraj = kraj_z(z)
    g = granice(kraj)['kraj']
    info = cardinfo.read(srodowisko.baza_ok())
    try:
        d = G.profile_data(info, kraj['nazwa'], g['iso_num'], z['relacje'], z['komorki'], z['bbox'], pbf(kraj))
    except G.ProfileError as e:
        raise SystemExit('osm2clarion nie zrobi profilu dla %s: %s' % (kraj['nazwa'], e))
    d['name'] = 'leafmod-%s' % z['slug']
    d['areas'] = {z['slug']: d['areas'].popitem()[1]}
    dst = os.path.join(K.ZESTAWY, z['slug'], 'profil.toml')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'w', encoding='utf-8') as f:
        f.write(G.render(d, '# wygenerowane przez leafmod (gen_profile.py osm2clarion), %s' % K.teraz()))
    return dst


def _profil(z, ev=True):
    """profil osm2clarion: profiles/poland.toml z jednym obszarem tego zestawu (inne kraje: gen_profile)."""
    if K.ZE1 or kraj_z(z)['iso2'] != 'PL':        # poland.toml jest dla kart QY7 (ZE0)
        return _profil_inny(z)
    src = os.path.join(K.ustawienia()['osm2clarion'], 'profiles', 'poland.toml')
    with open(src, encoding='utf-8') as f:
        txt = f.read()
    # usuń wszystkie tabele [areas.*] (do następnego nagłówka, który nie jest areas)
    txt = re.sub(r'(?ms)^\[areas\.[^\]]+\]\n.*?(?=^\[(?!areas\.)|\Z)', '', txt)
    area = '[areas.%s]\nrelations = [%s]\ncells = [%s]\nbbox = [%s]\n\n' % (
        z['slug'], ', '.join(map(str, z['relacje'])), ', '.join('"%s"' % c for c in z['komorki']),
        ', '.join(str(v) for v in z['bbox']))
    txt = txt.replace('\n[grid]', '\n' + area + '[grid]', 1)
    txt = re.sub(r'(?m)^name = "poland"', 'name = "leafmod-%s"' % z['slug'], txt)
    if not ev:
        txt = re.sub(r'(?m)^ev = true', 'ev = false', txt)
        # z [addr.tree] osm2clarion wymaga ev (pliki stacji nazywają wiersze drzewa obszarów),
        # a ev nie działa na kartach .181 - bez ev karta zostaje przy fabrycznym drzewie obszarów
        txt = re.sub(r'(?ms)^\[addr\.tree\]\n.*?(?=^\[(?!addr\.tree)|\Z)', '', txt)
    dst = os.path.join(K.ZESTAWY, z['slug'], 'profil.toml' if ev else 'profil-bez-ev.toml')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'w', encoding='utf-8') as f:
        f.write('# wygenerowane przez leafmod z %s (%s)\n' % (src, K.teraz()) + txt)
    return dst


def _git(repo):
    try:
        return subprocess.run(['git', '-C', repo, 'log', '-1', '--format=%h %cs'], capture_output=True,
                              text=True).stdout.strip()
    except OSError:
        return '?'


def _ostatni_krok(tail):
    kroki = [l[6:].strip() for l in tail if l.startswith('===== ')]
    return kroki[-1] if kroki else None


def _wget_postep(line):
    m = re.search(r'(\d+)%\s+(\S+)\s+(\S+)', line)
    if m:
        return int(m.group(1)) / 100, '%s/s, zostało %s' % (m.group(2), m.group(3))


def _kroki(prof, repo):
    r = subprocess.run(['uv', 'run', 'build.py', '--profile', prof, '--list'], cwd=repo, capture_output=True, text=True)
    return [l.strip() for l in r.stdout.splitlines() if l.strip() and ' ' not in l.strip()]


def _krok_postep(kroki):
    def f(line):
        if line.startswith('===== '):
            k = line[6:].strip()
            i = kroki.index(k) if k in kroki else 0
            return (i / len(kroki) if kroki else None), 'krok %d/%d: %s' % (i + 1, len(kroki), k)
    return f


def zbuduj(z, aktualizuj=False):
    from . import srodowisko
    u = K.ustawienia()
    baza = srodowisko.baza_ok()
    repo = u['osm2clarion']
    if not os.path.isdir(repo):
        raise SystemExit('brak osm2clarion w %s - uruchom: leafmod setup' % repo)
    if aktualizuj or ui.tak_nie('Pobrać najnowszy osm2clarion (git pull)?'):
        kod, _ = K.run(['git', '-C', repo, 'pull', '--ff-only'], check=False, opis='aktualizacja osm2clarion')
        if kod and not ui.tak_nie('osm2clarion NIE został zaktualizowany (lokalne zmiany? git -C %s status).\n'
                                  'Budować na obecnej wersji %s?' % (repo, _git(repo)), False):
            return None
    if K.ZE1:
        srodowisko.karta_ze1(baza)
        brak = sorted(set(z['komorki']) - set(kafelki_karty()))
        if brak:
            raise SystemExit('karta nie ma kafelków %s z zestawu "%s"' % (', '.join(brak), z['nazwa']))
    osm = pobierz_osm(pytaj=True, kraj=kraj_z(z))
    out = obraz(z)
    work = os.path.join(K.PRACA, z['slug'])
    need = (30 if z['typ'] == 'kraj' else 22) + (16 if K.ZE1 else 0)      # karta QY8 ma 16 GB, QY7 8 GB, a kopie są dwie
    if K.wolne_gb(K.LEAF) < need:
        if not ui.tak_nie('Na dysku WSL jest %.0f GB wolnego, budowa potrzebuje ok. %d GB. Próbować mimo to?'
                          % (K.wolne_gb(K.LEAF), need), False):
            return None
    for f in (out, out + '.partial'):
        if os.path.exists(f):
            os.remove(f)
    log = os.path.join(K.ZESTAWY, z['slug'], 'budowa.log')
    prof = _profil(z)
    cmd = ['uv', 'run', 'build.py', '--profile', prof, '--base', baza, '--out', out, '--work', work,
           '--osm', osm, '--area', z['slug']]
    ui.naglowek('budowa mapy "%s" (może potrwać od kilkudziesięciu minut do kilku godzin)' % z['nazwa'])
    kroki = _kroki(prof, repo)
    kod, tail = K.run(cmd, log=log, cwd=repo, check=False, opis='budowa mapy', postep=_krok_postep(kroki))
    if kod and not K.ZE1 and _ostatni_krok(tail) == 'ev' and kraj_z(z)['iso2'] == 'PL':
        prof2 = _profil(z, ev=False)
        drzewo = '[addr.tree]' in open(prof, encoding='utf-8').read()
        ui.uwaga('krok "ev" (stacje ładowania) się nie udał - znany problem kart .181 (COORD001). '
                 'Kontynuuję bez stacji ładowania z OSM' +
                 (' i bez nowego drzewa obszarów (osm2clarion wymaga do niego ev): wyszukiwanie adresów '
                  'zostaje przy fabrycznym podziale na gminy, ulice są nowe. Od kroku "icode".' if drzewo else '.'))
        cmd2 = [c if c != prof else prof2 for c in cmd] + ['--from', 'icode' if drzewo else 'ev']
        kod, tail = K.run(cmd2, log=log, cwd=repo, check=False, opis='budowa mapy (bez stacji ładowania)',
                          postep=_krok_postep(kroki))
    if kod:
        krok = _ostatni_krok(tail)
        if krok == 'check' and K.ZE1:
            raise SystemExit('mapa zbudowana, ale końcowa kontrola (card_check) zgłosiła błędy - nie nagrywaj jej.\n'
                             'Obraz: %s.partial\nLog: %s' % (out, log))
        if krok == 'check' and os.path.exists(out + '.partial'):
            if ui.tak_nie('Mapa zbudowana, ale końcowa kontrola (card_check) zgłosiła błędy.\n'
                          'Na kartach .181 zdarzają się fałszywe alarmy (road_continuity, drives), a karta działa.\n'
                          'Szczegóły: %s\n\nUżyć tej mapy?' % log):
                os.replace(out + '.partial', out)
            else:
                return None
        else:
            raise SystemExit('budowa mapy przerwana na kroku "%s" - log: %s' % (krok, log))
    z['zbudowano'] = {'data': K.teraz(), 'osm': time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(osm))),
                      'osm2clarion': _git(repo), 'obraz': out}
    K.zapisz_json(plik(z['slug']), z)
    ui.naglowek('mapa gotowa: %s' % out)
    if K.ZE1:                               # na ZE1 obraz z mapą jest gotową kartą (bez kroku "Karta")
        srodowisko.kopia_dla_windows(out)
    return out


def menu():
    while True:
        zs = wszystkie()
        poz = [('nowy', 'Nowy zestaw map')]
        if zs:
            poz += [('budowa', 'Zbuduj / zaktualizuj zestaw'), ('lista', 'Pokaż zestawy'), ('usun', 'Usuń zestaw')]
        poz += [('wroc', 'Wróć')]
        try:
            w = ui.menu('Zestawy map (%d zapisanych)' % len(zs), poz)
        except ui.Anulowano:
            return
        if w == 'wroc':
            return
        try:
            if w == 'nowy':
                z = nowy()
                if z and ui.tak_nie('Zbudować mapę "%s" teraz?' % z['nazwa']):
                    zbuduj(z)
            elif w == 'lista':
                ui.info('\n\n'.join(opis(z) for z in zs))
            elif w in ('budowa', 'usun'):
                s = ui.menu('Który zestaw?', [(z['slug'], z['nazwa']) for z in zs])
                z = next(z for z in zs if z['slug'] == s)
                if w == 'budowa':
                    zbuduj(z, aktualizuj=bool(z.get('zbudowano')))
                elif ui.tak_nie('Usunąć zestaw "%s" razem z obrazem mapy i katalogiem roboczym?' % z['nazwa'], False):
                    shutil.rmtree(os.path.join(K.ZESTAWY, s), ignore_errors=True)
                    shutil.rmtree(os.path.join(K.PRACA, s), ignore_errors=True)
                    for f in (obraz(z), obraz(z) + '.partial'):
                        if os.path.exists(f):
                            os.remove(f)
        except ui.Anulowano:
            pass
