#!/usr/bin/env python3
"""Polskie nazwy kategorii POI w REFER001/ICADM001.DAT (ramka języka 7, włoskiego).

Polskie menu OSM2Leaf siedzi w miejscu włoskiego, więc wyszukiwarka POI pokazuje nazwy
kategorii z włoskiej ramki słownika POI (FARMACIA, STAZIONE DI SERVIZIO, RISTORANTE i rodzaje
kuchni). To narzędzie podmienia je na polskie; marki paliw i sieci hoteli zostają.

    icadm_pl.py ICADMnnn.DAT.cmp ICADMnnn.DAT.ind OUT_DIR

Pisze OUT_DIR/ICADMnnn.DAT.cmp, .ind i ICADMnnn.rozmiar (rozmiar rozpakowanego pliku dla DRSTR001).
Słownik POI ma ICADM001 i każdy plik kraju (Polska: ICADM021, przebudowany krokiem icode osm2clarion).

Budowa ramki (zmierzona na karcie QSD-309-103): łańcuch kategorii, każdy rekord
[rlen|nosub][nlen][roff 4 B][cnt][kod][nazwa][kod], terminator 12 B; dalej łańcuchy podkategorii
(hotele 5, restauracje 6, paliwa 2) od adresów podzielnych przez 4, rekordy bez końcowego kodu.
roff to adres łańcucha w półsłowach od początku ramki. Rekord tomu (0x4c00, 26 B): adres,
długość ramki w półsłowach, długość łańcucha kategorii w półsłowach, największy rlen.
"""
import os
import struct
import sys
import zlib

POLSKIE = {'Ł': '\xa3', 'Ą': '\xa4', 'Ć': '\xa2', 'Ś': '\xbc', 'Ę': '\xa9', 'Ń': '\xa5', 'Ź': '\xb1', 'Ż': '\xb3'}
JEZYK = 7

KATEGORIE = {
    72: 'APTEKA', 55: 'SALON SAMOCHODOWY', 3: 'WYPOŻYCZALNIA SAMOCHODÓW', 1: 'WARSZTAT SAMOCHODOWY',
    24: 'DWORZEC KOLEJOWY', 14: 'BANK', 69: 'BAR I PUB', 36: 'BIBLIOTEKA', 74: 'AMBASADA I KONSULAT',
    45: 'KRĘGIELNIA', 78: 'KSIĘGARNIA', 26: 'DWORZEC AUTOBUSOWY', 77: 'HERBACIARNIA', 46: 'KASYNO',
    20: 'SKLEPY I CENTRA HANDLOWE', 48: 'LODOWISKO', 15: 'PRZEPRAWA PROMOWA', 25: 'LOTNISKO',
    7: 'INFORMACJA TURYSTYCZNA', 34: 'BANKOMAT', 39: 'SĄD', 70: 'PRZYCHODNIA I LEKARZ',
    75: 'STREFA PRZEMYSŁOWA', 33: 'POLE GOLFOWE', 73: 'KOŚCIÓŁ I MIEJSCE KULTU', 56: 'PRZEJŚCIE GRANICZNE',
    41: 'ZABYTEK', 5: 'HOTEL', 23: 'FIRMA I ZAKŁAD', 64: 'DEALER INFINITI', 37: 'PRZYSTAŃ I MARINA',
    47: 'KINO', 27: 'CENTRUM WYSTAWIENNICZE', 11: 'SZPITAL', 16: 'DOM KULTURY', 66: 'SALON MOTOCYKLOWY',
    8: 'MUZEUM', 49: 'KLUB NOCNY', 38: 'METRO I KOLEJ MIEJSKA', 43: 'DEALER NISSANA', 28: 'PARKING P+R',
    19: 'PARK I OGRÓD', 4: 'PARKING', 76: 'PENSJONAT', 12: 'POLICJA', 71: 'POCZTA',
    30: 'MIEJSCE OBSŁUGI PODRÓŻNYCH', 13: 'URZĄD MIASTA I GMINY', 65: 'DEALER RENAULT', 6: 'RESTAURACJA',
    51: 'SZKOŁA', 21: 'ATRAKCJA TURYSTYCZNA', 44: 'STACJA NARCIARSKA', 50: 'OBIEKT SPORTOWY',
    53: 'LOTNISKO SPORTOWE', 10: 'STADION I HALA SPORTOWA', 31: 'CENTRUM MIASTA',
    35: 'SUPERMARKET I SKLEP SPOŻYWCZY', 2: 'STACJA PALIW', 9: 'TEATR I SALA KONCERTOWA', 22: 'UCZELNIA',
    40: 'PARK ROZRYWKI', 54: 'WINIARNIA',
}
KUCHNIE = {
    901: 'AFRYKAŃSKA', 902: 'AMERYKAŃSKA, GRILL', 903: 'AUSTRIACKA', 904: 'PIWIARNIA', 905: 'CHIŃSKA',
    906: 'FAST FOOD', 915: 'RYBY I OWOCE MORZA', 907: 'FRANCUSKA', 908: 'NIEMIECKA', 909: 'GRECKA',
    912: 'INDYJSKA', 913: 'MIĘDZYNARODOWA', 910: 'WŁOSKA, PIZZERIA', 911: 'JAPOŃSKA',
    914: 'MEKSYKAŃSKA, LATYNOSKA', 924: 'INNA', 921: 'INNA AZJATYCKA', 922: 'POLSKA I WSCHODNIA',
    923: 'INNA EUROPEJSKA', 938: 'ROSYJSKA', 916: 'HISZPAŃSKA', 917: 'SZWAJCARSKA', 918: 'TURECKA',
    919: 'WEGETARIAŃSKA', 920: 'WIETNAMSKA, TAJSKA',
}
BLK = 0x10000


def unwrap(c, ind):
    n, _, blocks, _ = struct.unpack_from('<IIII', ind)
    offs = list(struct.unpack_from('<%dI' % blocks, ind, 16)) + [len(c)]
    out = b''.join(zlib.decompress(c[offs[i]:offs[i + 1]]) for i in range(blocks))
    assert len(out) == n
    return out


def wrap(d):
    blocks = [zlib.compress(d[i:i + BLK], 6) for i in range(0, len(d), BLK)] or [zlib.compress(b'', 6)]
    offs, o = [], 0
    for b in blocks:
        offs.append(o)
        o += len(b)
    return b''.join(blocks), struct.pack('<IIII', len(d), o, len(blocks), BLK) + b''.join(struct.pack('<I', x) for x in offs)


def unaddr(a):
    return (a >> 8) * 0x800 + (a & 0xff) * 0x100


def addr(o):
    assert o % 0x100 == 0
    return (o // 0x800) << 8 | (o % 0x800) // 0x100


def tekst(s):
    t = ''.join(POLSKIE.get(c, c) for c in s).encode('latin-1')
    return t + b'\0' * (len(t) % 2)


def lancuch(fr, o):
    rows = []
    while True:
        rlen, nlen, roff, cnt, idx = struct.unpack_from('>HHIHH', fr, o)
        n = (rlen & 0x7fff) * 2
        if nlen == 0 or n == 0:
            break
        rows.append(dict(nosub=rlen & 0x8000, roff=roff, cnt=cnt, idx=idx, name=fr[o + 12:o + 12 + nlen * 2],
                         extra=fr[o + 12 + nlen * 2:o + n]))
        o += n
    t0 = o
    while o + 12 <= len(fr):
        rlen, nlen = struct.unpack_from('>HH', fr, o)
        if nlen != 0 or rlen & 0x7fff == 0:
            break
        o += (rlen & 0x7fff) * 2
    return rows, fr[t0:o], o


def rekord(r, name=None, roff=None):
    nm = r['name'] if name is None else tekst(name)
    rl = 6 + len(nm) // 2 + len(r['extra']) // 2
    return struct.pack('>HHIHH', rl | r['nosub'], len(nm) // 2, r['roff'] if roff is None else roff,
                       r['cnt'], r['idx']) + nm + r['extra'], rl


def ramka(fr):
    """(nowa ramka, długość łańcucha kategorii w półsłowach, największy rlen, ile zmienionych)"""
    top, term, koniec = lancuch(fr, 0)
    dzieci = sorted((r['roff'] * 2, i) for i, r in enumerate(top) if r['roff'] != 0xffffffff)
    lan = {}
    for o, i in dzieci:
        rows, t, _ = lancuch(fr, o)
        lan[i] = (rows, t)
    zm, maks = 0, 0
    # podkategorie: kuchnie po kodzie, reszta (marki, sieci) bez zmian
    nowe_dzieci = {}
    for i, (rows, t) in lan.items():
        b = b''
        for r in rows:
            nazwa = KUCHNIE.get(r['idx']) if top[i]['idx'] == 6 else None
            zm += nazwa is not None
            x, rl = rekord(r, nazwa)
            maks = max(maks, rl)
            b += x
        nowe_dzieci[i] = b + t
    # łańcuch kategorii: najpierw długość (z nowymi nazwami), potem adresy podkategorii
    dl = sum(len(rekord(r, KATEGORIE.get(r['idx']))[0]) for r in top) + len(term)
    poz, o = {}, dl
    for _, i in dzieci:
        o += -o % 4
        poz[i] = o
        o += len(nowe_dzieci[i])
    b = b''
    for i, r in enumerate(top):
        nazwa = KATEGORIE.get(r['idx'])
        zm += nazwa is not None
        x, rl = rekord(r, nazwa, poz[i] // 2 if i in poz else None)
        maks = max(maks, rl)
        b += x
    b += term
    for _, i in dzieci:
        b += b'\0' * (-len(b) % 4)
        assert len(b) == poz[i]
        b += nowe_dzieci[i]
    return b, dl // 2, maks, zm


def przebuduj(d):
    vol = unaddr(struct.unpack_from('>I', d, 0x800 + 6 * 13)[0])
    recs, p = [], vol
    while True:
        r = list(struct.unpack_from('>HIIIHHBBHHH', d, p))
        recs.append(r)
        if r[0] == 0xffff:
            break
        p += 26
    k = next(i for i, r in enumerate(recs) if r[6] == JEZYK and r[7] == 0)
    stary = unaddr(recs[k][1])
    fr = d[stary:stary + recs[k][2] * 2]
    nowa, flc, maks, zm = ramka(fr)
    nastepny = min((unaddr(r[1]) for r in recs if unaddr(r[1]) > stary), default=len(d))
    out = bytearray(d)
    if stary + len(nowa) <= nastepny:            # mieści się w miejscu starej
        out[stary:nastepny] = nowa + b'\0' * (nastepny - stary - len(nowa))
    else:                                        # przesuń dalsze ramki o pełne 0x100
        przes = (stary + len(nowa) - nastepny + 0xff) // 0x100 * 0x100
        out = bytearray(d[:stary]) + nowa + b'\0' * (nastepny + przes - stary - len(nowa)) + d[nastepny:]
        for r in recs:
            if unaddr(r[1]) > stary:
                r[1] = addr(unaddr(r[1]) + przes)
    recs[k][2], recs[k][4], recs[k][8] = len(nowa) // 2, flc, maks
    for i, r in enumerate(recs):
        struct.pack_into('>HIIIHHBBHHH', out, vol + 26 * i, *r)
    return bytes(out), zm


def main(argv):
    c, ind, wy = argv
    d = unwrap(open(c, 'rb').read(), open(ind, 'rb').read())
    nowy, zm = przebuduj(d)
    os.makedirs(wy, exist_ok=True)
    c2, i2 = wrap(nowy)
    nazwa = os.path.basename(c).split('.')[0]
    open(os.path.join(wy, nazwa + '.DAT.cmp'), 'wb').write(c2)
    open(os.path.join(wy, nazwa + '.DAT.ind'), 'wb').write(i2)
    open(os.path.join(wy, nazwa + '.rozmiar'), 'w').write(str(len(nowy)))
    print('%s: %d polskich nazw kategorii i kuchni, %d -> %d B' % (nazwa, zm, len(d), len(nowy)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
