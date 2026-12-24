#!/usr/bin/env python3
"""poi_nazwy.py - polskie nazwy rodzajów POI w slocie włoskim (REFER001/ICADM001.DAT).

Lista rodzajów POI (Cel > Miejsca ciekawe > rodzaj > podrodzaj: kuchnie restauracji, sieci stacji
paliw i hoteli) nie pochodzi ze skórki, tylko z danych mapy: REFER001/ICADM001.DAT ma ramkę
rodzajów dla każdego języka (tabela ramek jak w ICODE, rodzaj 0). Polski interfejs leafmod
siedzi w slocie włoskim, więc ta lista była po włosku. Narzędzie przepisuje ramkę języka 7
(włoski) na polskie nazwy (kolejność list bez zmian, nawigacja i tak grupuje rodzaje po swojemu),
a nazwy sieci zostawia. Kody rodzajów (idx)
się nie zmieniają, więc wyszukiwanie i punkty działają jak przed zmianą.

Czyta i zapisuje plik przez mtools na partycji FAT obrazu karty (.cmp/.ind, zlib w blokach
64 KiB jak fabryka). Ramki i zapis: osm2clarion tools/addr/icode_tree.py (frame_tree,
serialize, przesunięcie kolejnych ramek o sektory 0x800, gdy ramka urośnie).

  poi_nazwy.py OBRAZ --osm2clarion DIR [--litery pl|bez] [--check] [--pokaz]

--litery auto (domyślnie): pl, gdy czcionka karty ma już polskie litery, inaczej bez.
--litery pl: polskie litery jak listy POI osm2clarion z list_letters (Ł Ą Ć Ś Ę Ń Ź Ż w miejscach
symboli Latin-1; czcionka karty musi mieć je wgrane, map_letters = "pl"). --litery bez: bez
polskich znaków (Ó zostaje, jest w Latin-1).
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zlib

PL = {   # idx rodzaju -> nazwa (wielkie litery, jak na karcie)
    1: 'SERWIS SAMOCHODOWY', 2: 'STACJA PALIW', 3: 'WYPOŻYCZALNIA AUT', 4: 'PARKING', 5: 'HOTEL',
    6: 'RESTAURACJA', 7: 'INFORMACJA TURYSTYCZNA', 8: 'MUZEUM', 9: 'TEATR I SALA KONCERTOWA',
    10: 'STADION I OBIEKT SPORTOWY', 11: 'SZPITAL', 12: 'POLICJA', 13: 'URZĄD MIASTA I GMINY',
    14: 'BANK', 15: 'PROM', 16: 'DOM KULTURY', 19: 'PARK I OGRÓD', 20: 'CENTRUM HANDLOWE',
    21: 'ATRAKCJA TURYSTYCZNA', 22: 'UCZELNIA', 23: 'FIRMA I ZAKŁAD', 24: 'DWORZEC KOLEJOWY',
    25: 'LOTNISKO', 26: 'DWORZEC AUTOBUSOWY', 27: 'CENTRUM WYSTAWOWE', 28: 'PARKUJ I JEDŹ',
    30: 'MIEJSCE OBSŁUGI PODRÓŻNYCH', 31: 'CENTRUM MIASTA', 33: 'POLE GOLFOWE', 34: 'BANKOMAT',
    35: 'SUPERMARKET I SKLEP', 36: 'BIBLIOTEKA', 37: 'PRZYSTAŃ JACHTOWA',
    38: 'STACJA KOLEI MIEJSKIEJ I METRA', 39: 'SĄD', 40: 'PARK ROZRYWKI', 41: 'ZABYTEK',
    43: 'DEALER NISSANA', 44: 'OŚRODEK NARCIARSKI', 45: 'KRĘGIELNIA', 46: 'KASYNO', 47: 'KINO',
    48: 'LODOWISKO', 49: 'ŻYCIE NOCNE', 50: 'CENTRUM SPORTOWE', 51: 'SZKOŁA',
    53: 'LOTNISKO SPORTOWE', 54: 'WINIARNIA', 55: 'SALON SAMOCHODOWY', 56: 'PRZEJŚCIE GRANICZNE',
    64: 'DEALER INFINITI', 65: 'DEALER RENAULT', 66: 'SALON MOTOCYKLOWY', 69: 'BAR I PUB',
    70: 'PRZYCHODNIA', 71: 'POCZTA', 72: 'APTEKA', 73: 'MIEJSCE KULTU', 74: 'AMBASADA I KONSULAT',
    75: 'STREFA PRZEMYSŁOWA', 76: 'PENSJONAT', 77: 'HERBACIARNIA', 78: 'KSIĘGARNIA',
    # kuchnie (podrodzaje restauracji)
    901: 'AFRYKAŃSKA', 902: 'AMERYKAŃSKA, GRILL', 903: 'AUSTRIACKA', 904: 'PIWIARNIA',
    905: 'CHIŃSKA', 906: 'FAST FOOD', 907: 'FRANCUSKA', 908: 'NIEMIECKA', 909: 'GRECKA',
    910: 'WŁOSKA, PIZZERIA', 911: 'JAPOŃSKA', 912: 'INDYJSKA', 913: 'MIĘDZYNARODOWA',
    914: 'MEKSYKAŃSKA, LATYNOSKA', 915: 'RYBY I OWOCE MORZA', 916: 'HISZPAŃSKA', 917: 'SZWAJCARSKA',
    918: 'TURECKA', 919: 'WEGETARIAŃSKA', 920: 'WIETNAMSKA, TAJSKA', 921: 'INNA AZJATYCKA',
    922: 'POLSKA I WSCHODNIOEUROPEJSKA', 923: 'INNA ZACHODNIOEUROPEJSKA', 924: 'INNA', 938: 'ROSYJSKA',
    # "inne" w listach sieci
    400: 'INNE', 3500: 'INNE',
}
JEZYK = 7              # ramka języka włoskiego = slot polskiego interfejsu leafmod
PL_SLOTY = {'Ł': '\xa3', 'Ą': '\xa4', 'Ć': '\xa2', 'Ś': '\xbc', 'Ę': '\xa9', 'Ń': '\xa5', 'Ź': '\xb1', 'Ż': '\xb3'}
KOLEJNOSC = 'AĄBCĆDEĘFGHIJKLŁMNŃOÓPQRSŚTUVWXYZŹŻ'
PLIK = 'REFER001/ICADM001.DAT'
BLK = 65536


def nazwa_bajty(s, litery):
    if litery == 'pl':
        s = ''.join(PL_SLOTY.get(c, c) for c in s)
    else:
        s = ''.join(c if c in 'Ó' else unicodedata.normalize('NFKD', c)[0] for c in s).replace('Ł', 'L')
    return s.encode('latin-1')


def klucz(s):
    return [KOLEJNOSC.index(c) if c in KOLEJNOSC else 100 + ord(c) for c in s]


def fat_off(img):
    with open(img, 'rb') as f:
        mbr = f.read(512)
    return struct.unpack_from('<I', mbr, 0x1be + 8)[0] * 512


def mt(args, img):
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    return subprocess.run(args[:1] + ['-i', '%s@@%d' % (img, fat_off(img))] + args[1:], env=env,
                          check=True, capture_output=True)


def czytaj(img, tmp):
    for e in ('cmp', 'ind'):
        mt(['mcopy', '-o', '-n', '::%s.%s' % (PLIK, e), os.path.join(tmp, 'ICADM001.DAT.' + e)], img)
    ind = open(os.path.join(tmp, 'ICADM001.DAT.ind'), 'rb').read()
    cmp_ = open(os.path.join(tmp, 'ICADM001.DAT.cmp'), 'rb').read()
    unc, _comp, nb, _bs = struct.unpack_from('<IIII', ind, 0)
    offs = list(struct.unpack_from('<%dI' % nb, ind, 16)) + [len(cmp_)]
    d = b''.join(zlib.decompress(cmp_[offs[i]:offs[i + 1]]) for i in range(nb))
    if len(d) != unc:
        sys.exit('ICADM001: rozmiar po rozpakowaniu %d, w .ind %d' % (len(d), unc))
    return d


def zapisz(img, tmp, d):
    blocks = [zlib.compress(d[i:i + BLK], 6) for i in range(0, len(d), BLK)]
    offs, o = [], 0
    for b in blocks:
        offs.append(o)
        o += len(b)
    cmp_ = b''.join(blocks)
    ind = struct.pack('<IIII', len(d), len(cmp_), len(blocks), BLK) + b''.join(struct.pack('<I', x) for x in offs)
    for e, data in (('cmp', cmp_), ('ind', ind)):
        p = os.path.join(tmp, 'nowy.' + e)
        open(p, 'wb').write(data)
        mt(['mcopy', '-o', p, '::%s.%s' % (PLIK, e)], img)


def przepisz(T, ic, d, litery):
    """Nowe bajty pliku z polską ramką języka 7 (rodzaje); None, gdy już jest polska."""
    ramki = [f for f in T.all_frames(d) if f[1] == 0 and f[2] == JEZYK]
    if not ramki:
        sys.exit('ICADM001: brak ramki rodzajów języka %d' % JEZYK)
    e, _kind, _lang, base, tot = ramki[0]
    top = T.frame_tree(d, base)
    rest = bytes(d[base + len(T.serialize(top)):base + tot * 2])
    zmian = 0

    def node(n):
        nonlocal zmian
        rows = []
        for p, sub in n.kids:
            r = ic.read_row(n.raw, p)
            rlen = r.rlen * 2
            nowa = PL.get(r.idx)
            raw = bytes(n.raw[p:p + rlen])
            if nowa is not None:
                nb = nazwa_bajty(nowa, litery)
                nb += b'\0' * (-len(nb) % 2)
                if raw[12:12 + r.nlen * 2].rstrip(b'\0') != nb.rstrip(b'\0'):
                    zmian += 1
                raw = struct.pack('>HHIHH', (len(nb) // 2 + 6) | (ic.NOSUB if r.nosub else 0), len(nb) // 2,
                                  r.roff, r.cnt, r.idx) + nb
            if sub is not None:
                node(sub)
            rows.append((nowa or r.name.decode('latin-1'), raw, sub, r.idx in PL))
        tail = bytes(n.raw[n.kids[-1][0] + ic.read_row(n.raw, n.kids[-1][0]).rlen * 2:]) if n.kids else bytes(n.raw)
        raw, kids, o = bytearray(), [], 0
        for _nm, rb, sub, _t in rows:
            kids.append([o, sub])
            raw += rb
            o += len(rb)
        for k in n.extra:
            k[0] += len(raw) - (n.kids[-1][0] + ic.read_row(n.raw, n.kids[-1][0]).rlen * 2 if n.kids else 0)
        n.raw = bytearray(raw + tail)
        n.kids = kids
    node(top)
    if not zmian:
        return None
    new = T.serialize(top) + rest
    d = bytearray(d)
    limit = min((f[3] for f in T.all_frames(d) if f[3] > base), default=len(d))
    if base + len(new) > limit:                # ramka urosła: kolejne ramki w dół o całe sektory
        pad = -(-(base + len(new) - limit) // 0x800) * 0x800
        d[limit:limit] = bytes(pad)
        for e2, _k2, _l2, b2, _t2 in T.all_frames(d):
            if b2 >= limit:
                nb_ = b2 + pad
                struct.pack_into('>I', d, e2 + 2, ((nb_ // 0x800) << 8) | ((nb_ % 0x800) // 0x100))
    old_end = base + tot * 2
    d[base:base + len(new)] = new
    if base + len(new) < old_end:
        d[base + len(new):old_end] = bytes(old_end - base - len(new))
    struct.pack_into('>I', d, e + 6, len(new) // 2)
    return bytes(d)


def drzewo(T, ic, d, jezyk=JEZYK):
    e, _k, _l, base, _t = [f for f in T.all_frames(d) if f[1] == 0 and f[2] == jezyk][0]
    out = []

    def lst(n, gl):
        for p, sub in n.kids:
            r = ic.read_row(n.raw, p)
            out.append((gl, r.idx, r.name.decode('latin-1')))
            if sub is not None and gl < 1:
                lst(sub, gl + 1)
    lst(T.frame_tree(d, base), 0)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image')
    ap.add_argument('--osm2clarion', required=True)
    ap.add_argument('--litery', choices=('auto', 'pl', 'bez'), default='auto',
                    help='auto: pl, gdy czcionka karty ma polskie litery (map_font), inaczej bez')
    ap.add_argument('--check', action='store_true', help='tylko sprawdź, czy ramka jest już polska')
    ap.add_argument('--pokaz', action='store_true', help='wypisz rodzaje i kuchnie w slocie włoskim')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2clarion, 'tools'))
    sys.path.insert(0, os.path.join(a.osm2clarion, 'tools', 'addr'))
    import icode_io as ic
    import icode_tree as T
    if a.litery == 'auto':
        import map_font
        try:
            a.litery = 'pl' if map_font.write_card(a.image, 'pl', dry_run=True)[1] == 0 else 'bez'
        except map_font.FontError:
            a.litery = 'bez'
    with tempfile.TemporaryDirectory() as tmp:
        d = czytaj(a.image, tmp)
        if a.pokaz:
            for gl, idx, nm in drzewo(T, ic, d):
                if gl == 0 or idx >= 900 and idx < 1000:
                    print('%s%4d %s' % ('    ' * gl, idx, nm))
            return
        new = przepisz(T, ic, d, a.litery)
        if new is None:
            print('ICADM001: ramka rodzajów w slocie włoskim już jest polska')
            return
        if a.check:
            sys.exit('ICADM001: ramka rodzajów w slocie włoskim nie jest polska')
        # kontrola: odczyt nowego pliku daje te same kody i polskie nazwy
        po = drzewo(T, ic, new)
        przed = drzewo(T, ic, d)
        if sorted(i for _g, i, _n in po) != sorted(i for _g, i, _n in przed):
            sys.exit('ICADM001: po zmianie inne kody rodzajów - nic nie zapisuję')
        for jez in [f[2] for f in T.all_frames(d) if f[1] == 0 and f[2] != JEZYK]:
            if drzewo(T, ic, new, jez) != drzewo(T, ic, d, jez):
                sys.exit('ICADM001: zmieniła się ramka języka %d - nic nie zapisuję' % jez)
        zapisz(a.image, tmp, new)
        print('ICADM001: polskie nazwy rodzajów POI zapisane (%d pozycji, litery: %s)'
              % (sum(1 for _g, i, _n in po if i in PL), a.litery))


if __name__ == '__main__':
    main()
