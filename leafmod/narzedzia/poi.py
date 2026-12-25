#!/usr/bin/env python3
"""POI do wyszukiwarki karty z wybranych kategorii (zasoby/poi/kategorie.toml albo własny plik).

    poi.py OSM.pbf POIS.json [--kategorie PLIK.toml] [--tylko id,id,...] [--lista]

Wynik ma format extract_pois.py z osm2clarion (id, name, cat, sub, lat, lon, phone), więc dalej
idzie do jego build_point.py. Uruchamiać w środowisku osm2clarion (uv run, PYTHONPATH=tools):
korzysta z jego kodów kuchni, sieci hoteli, marek paliw, czyszczenia nazw i usuwania duplikatów.
--lista wypisuje kategorie pliku (id, kod, domyślnie, nazwa) i kończy.
"""
import json
import os
import sys

try:
    import tomllib
except ImportError:          # Python < 3.11
    import tomli as tomllib

TU = os.path.dirname(os.path.abspath(__file__))
DOMYSLNE = os.path.join(TU, '..', 'zasoby', 'poi', 'kategorie.toml')
NO_SUB = 0xffff


def wczytaj(plik):
    with open(plik, 'rb') as f:
        k = tomllib.load(f).get('kategoria', [])
    ids = set()
    for c in k:
        for pole in ('id', 'nazwa', 'kod', 'osm'):
            if pole not in c:
                raise SystemExit('%s: kategoria %s bez pola "%s"' % (plik, c.get('id', '?'), pole))
        if c['id'] in ids:
            raise SystemExit('%s: id "%s" dwa razy' % (plik, c['id']))
        ids.add(c['id'])
        c['_osm'] = [warunek(w) for w in c['osm']]
        c['_bez'] = [warunek(w) for w in c.get('bez', [])]
    return k


def warunek(tekst):
    """'k=v1|v2,k2=*' -> [(k, {v1, v2}), (k2, None)]"""
    out = []
    for para in tekst.split(','):
        k, _, v = para.strip().partition('=')
        out.append((k.strip(), None if v.strip() in ('', '*') else set(x.strip() for x in v.split('|'))))
    return out


def spelnia(tags, w):
    return all(k in tags and (vs is None or tags[k] in vs) for k, vs in w)


def klucze(kategorie):
    return sorted({k for c in kategorie for w in c['_osm'] for k, _ in w})


def klasyfikuj(tags, kategorie, E):
    for c in kategorie:
        if any(spelnia(tags, w) for w in c['_osm']) and not any(spelnia(tags, w) for w in c['_bez']):
            p = c.get('pod')
            if p == 'kuchnia':
                sub = E.cuisine_code(tags.get('cuisine'))
            elif p == 'sieci_hoteli':
                sub = E.chain_code(tags.get('brand'))
            elif p == 'paliwo':
                b = (tags.get('brand') or tags.get('operator') or tags.get('name') or '').upper().strip()
                sub = E.FUEL_BRANDS.get(b) or next((v for n, v in E.FUEL_BRANDS.items() if b.startswith(n + ' ')),
                                                   E.FUEL_OTHER)
            elif isinstance(p, int):
                sub = p
            else:
                sub = NO_SUB
            return c, sub
    return None


def main(argv):
    plik = DOMYSLNE
    if '--kategorie' in argv:
        i = argv.index('--kategorie'); plik = argv[i + 1]; del argv[i:i + 2]
    kategorie = wczytaj(plik)
    if '--lista' in argv:
        for c in kategorie:
            print('%s\t%d\t%d\t%s' % (c['id'], c['kod'], bool(c.get('domyslnie')), c['nazwa']))
        return 0
    if '--tylko' in argv:
        i = argv.index('--tylko'); tylko = set(argv[i + 1].split(',')); del argv[i:i + 2]
        nie = tylko - {c['id'] for c in kategorie}
        if nie:
            print('uwaga: nie ma kategorii %s w %s' % (', '.join(sorted(nie)), plik))
        kategorie = [c for c in kategorie if c['id'] in tylko]
    src, dest = argv
    import extract_pois as E
    import osmium
    import osmium.filter
    import osmium.geom
    from shapely import wkb
    fab = osmium.geom.WKBFactory()
    out, bez_nazwy, ile = [], {}, {}

    def take(kind, oid, tags, lon, lat):
        r = klasyfikuj(tags, kategorie, E)
        if r is None:
            return
        c, sub = r
        name = tags.get('name')
        if not name and c.get('marka'):
            name = tags.get('brand') or tags.get('operator')
        if not name:
            bez_nazwy[c['id']] = bez_nazwy.get(c['id'], 0) + 1
            return
        poi = dict(id='%s%d' % (kind, oid), name=E.clean_name(name), cat=c['kod'], sub=sub,
                   lat=round(lat, 7), lon=round(lon, 7))
        phone = E.phone_text(tags.get('phone') or tags.get('contact:phone'))
        if phone:
            poi['phone'] = phone
        poi['_k'] = c['id']
        out.append(poi)

    class H(osmium.SimpleHandler):
        def node(self, n):
            if n.location.valid():
                take('n', n.id, {t.k: t.v for t in n.tags}, n.location.lon, n.location.lat)

        def area(self, a):
            tags = {t.k: t.v for t in a.tags}
            if klasyfikuj(tags, kategorie, E) is None:
                return
            try:
                g = wkb.loads(bytes.fromhex(fab.create_multipolygon(a)))
            except (RuntimeError, osmium.InvalidLocationError):
                return
            c = g.centroid
            take('w' if a.from_way() else 'r', a.orig_id(), tags, c.x, c.y)

    H().apply_file(src, locations=True, filters=[osmium.filter.KeyFilter(*klucze(kategorie))])
    out, twins = E.dedupe(out)
    for p in out:
        ile[p['_k']] = ile.get(p['_k'], 0) + 1
        del p['_k']
    out.sort(key=lambda p: (p['cat'], p['lat'], p['lon'], p['id']))
    with open(dest, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print('POI %d w %d kategoriach (%s), duplikaty %d' % (len(out), len(kategorie), os.path.basename(plik), len(twins)))
    for c in kategorie:
        print('  %-16s kod %3d: %6d%s' % (c['id'], c['kod'], ile.get(c['id'], 0),
                                         ('  (bez nazwy pominięte: %d)' % bez_nazwy[c['id']]) if c['id'] in bez_nazwy else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
