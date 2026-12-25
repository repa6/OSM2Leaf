#!/usr/bin/env python3
"""Fotoradary na karcie tylko z listy CANARD (GITD): w gotowych kafelkach mapy (MAPAL001/B*.DAT) usuwa
radary wewnątrz Polski i wstawia urządzenia CANARD. Uruchamiać w środowisku osm2clarion (uv run).

    radary.py CANARD.txt GRANICE.geojson TILEDIR OUTDIR [--raport PLIK]

CANARD.txt: rekordy "rodzaj,lat,lon,lat2,lon2" rozdzielone ';' (pp = punktowy, po = odcinkowy: początek i
koniec, pc = czerwone światło), jak zapisuje je leafmod z mapy urządzeń canard.gitd.gov.pl.

Typ w rekordzie radaru (bity 13-15 słowa 6) jak w fabrycznych danych EU 2011: 0 = punktowy, 1 = czerwone
światło (?), 3/4 = początek/koniec odcinka (pary w fabrycznych danych). Kierunek i limit prędkości bierze
od radaru, który był na karcie w promieniu 150 m (OSM ma kierunek i limit drogi); bez takiego: oba
kierunki i 50 km/h. Kafelki bez zmian nie są zapisywane.
"""
import glob
import json
import math
import os
import struct
import sys

CAMERA = 0x0050
TYP = {'pp': 0, 'pc': 1, 'po': 3, 'po2': 4}


def metry(la1, lo1, la2, lo2):
    return math.hypot((lo1 - lo2) * 111320 * math.cos(math.radians(la1)), (la1 - la2) * 110570)


def wczytaj_canard(path):
    out = []
    for r in open(path).read().strip().split(';'):
        f = r.strip().split(',')
        if len(f) < 3 or f[0] not in ('pp', 'po', 'pc'):
            continue
        out.append((f[0], float(f[1]), float(f[2])))
        if f[0] == 'po' and len(f) >= 5 and f[3]:
            out.append(('po2', float(f[3]), float(f[4])))
    # te same punkty podane dwa razy (CANARD ma duplikaty)
    uniq = []
    for c in out:
        if not any(c[0] == u[0] and metry(c[1], c[2], u[1], u[2]) < 5 for u in uniq):
            uniq.append(c)
    return uniq


def main(argv):
    import clarion_bg as cb
    import clarion_tile
    import bg_osm
    import clarion_format
    import shapely
    from shapely.geometry import shape
    raport = None
    if '--raport' in argv:
        i = argv.index('--raport'); raport = argv[i + 1]; del argv[i:i + 2]
    can_path, gran_path, tiledir, outdir = argv[:4]
    gj = json.load(open(gran_path))
    feats = gj.get('features') or [gj]
    kraj = [f for f in feats if str((f.get('properties') or {}).get('admin_level')) == '2']
    geom = (shape(kraj[0]['geometry']) if kraj else
            shapely.unary_union([shape(f.get('geometry', f)) for f in feats]))
    shapely.prepare(geom)
    pl = lambda lon, lat: shapely.contains_xy(geom, lon, lat)
    canard = wczytaj_canard(can_path)
    fmt = clarion_format.get('x08-02')
    os.makedirs(outdir, exist_ok=True)

    # 1. radary, które są teraz na karcie (do kierunku i limitu)
    stare = []
    pliki = [f for f in sorted(glob.glob(os.path.join(tiledir, 'B*.DAT'))) if not f.endswith('.nosec4.DAT')]
    kafle = {}
    for f in pliki:
        try:
            t = clarion_tile.read_tile(open(f, 'rb').read())
            parcele = list(bg_osm.tile_parcels(t, fmt))
        except Exception as e:      # kafelek pusty albo w innym formacie: zostaje jak jest
            print('%s: pomijam (%s)' % (os.path.basename(f), e.__class__.__name__))
            continue
        kafle[f] = t
        for level, (lon0, lat0, w, h), plain, store in parcele:
            if level != 1:
                continue
            rec = cb.parse_record(plain); g = rec['layers'].get(25)
            if not g or 'shapes' not in g:
                continue
            sec = rec['sections'].get('points', b'')
            for sh in g['shapes']:
                if sh['type'] != CAMERA or 'idx' not in sh:
                    continue
                x, y = sh['pts'][0]
                lon, lat = lon0 + x / 2048 * w, lat0 + (y & 0x7fff) / 2048 * h
                r = struct.unpack_from('>10H', sec, 2 * sh['idx'])
                stare.append((lat, lon, r[1], ((r[6] & 0x1f) + 1) * 5))

    # 2. lista nowych radarów: kierunki i limit od sąsiadów z karty
    nowe = []
    for i, (k, lat, lon) in enumerate(canard):
        if not pl(lon, lat):
            continue
        sas = [s for s in stare if metry(lat, lon, s[0], s[1]) < 150 and pl(s[1], s[0])]
        kier = sorted({s[2] for s in sas if s[2] != 64}) or [64]
        spd = max((s[3] for s in sas), default=50)
        for d in kier[:2]:
            nowe.append(dict(lat=lat, lon=lon, typ=TYP[k], kier=d, spd=spd, id=100001 + len(nowe), rodzaj=k,
                             zrodlo=len(sas)))

    # 3. kafelki: usuń radary w Polsce, wstaw nowe
    usuniete = dodane = 0
    for f, t in kafle.items():
        zmiana = False
        for level, (lon0, lat0, w, h), plain, store in bg_osm.tile_parcels(t, fmt):
            if level not in (1, 2):
                continue
            moje = [c for c in nowe if lon0 <= c['lon'] < lon0 + w and lat0 <= c['lat'] < lat0 + h]
            rec = cb.parse_record(plain)
            g = rec['layers'].get(25)
            if g is not None and ('shapes' not in g or g.get('more')):
                continue
            gone = 0
            if g is not None:
                sec = rec['sections'].get('points', b'')
                starts = sorted({sh['idx'] for sh in g['shapes'] if 'idx' in sh})
                ends = dict(zip(starts, starts[1:] + [len(sec) // 2]))
                def precz(sh):
                    if sh['type'] != CAMERA or 'idx' not in sh:
                        return False
                    x, y = sh['pts'][0]
                    return pl(lon0 + x / 2048 * w, lat0 + (y & 0x7fff) / 2048 * h)
                drop = [sh for sh in g['shapes'] if precz(sh)]
                if drop:
                    keep = [sh for sh in g['shapes'] if not precz(sh)]
                    new, moved = b'', {}
                    for sh in keep:
                        if 'idx' in sh:
                            i = sh['idx']
                            if i not in moved:
                                moved[i] = len(new) // 2
                                new += sec[2 * i:2 * ends[i]]
                            sh['idx'] = moved[i]
                    g['shapes'] = keep
                    rec['sections']['points'] = new
                    gone = len(drop)
            if not gone and not moje:
                continue
            for c in moje:
                x = max(0, min(2047, round((c['lon'] - lon0) / w * 2048)))
                y = max(0, min(2047, round((c['lat'] - lat0) / h * 2048)))
                code = max(0, min(28, round(c['spd'] / 5) - 1))
                side = cb.camera_service_record(c['kier'], code, c['id'], cam_type=c['typ'])
                s = cb.add_point(rec, CAMERA, x, y, side=side)
                shapes = rec['layers'][25]['shapes']
                shapes.remove(s)
                shapes.insert(next((i for i, o in enumerate(shapes) if o['type'] & 0xff > CAMERA), len(shapes)), s)
            store(cb.build_record(rec))
            zmiana = True
            if level == 1:
                usuniete += gone; dodane += len(moje)
        if zmiana:
            open(os.path.join(outdir, os.path.basename(f)), 'wb').write(clarion_tile.write_tile(t))
            print('%s: zapisany' % os.path.basename(f))
    print('radary na karcie: %d (w tym w Polsce: %d); CANARD w Polsce: %d punktów -> %d wpisów; poziom 1: usunięte %d, dodane %d'
          % (len(stare), sum(1 for s in stare if pl(s[1], s[0])), len({(c['lat'], c['lon']) for c in nowe}),
             len(nowe), usuniete, dodane))
    if raport:
        json.dump(nowe, open(raport, 'w'), ensure_ascii=False, indent=0)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
