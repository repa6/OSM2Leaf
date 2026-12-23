#!/usr/bin/env python3
"""skn_teksty.py - własne teksty menu w skórce karty .181 (leafmod).

Nakłada wiersze TSV (chunk, napis, tekst) na skórkę substance.skn zapisaną na karcie,
w wybranym slocie języka. Silnik to OSM2Leaf tools/aui_translate.py (apply), ale
tamten szuka tekstów pod stałym adresem skórki .158 (0x754b4); na .181 leżą gdzie
indziej (0x75d30), więc tu adres jest wyszukiwany. Każdy chunk zachowuje rozmiar
i położenie (radio nie wczyta skórki z przesuniętymi rekordami - EXP H160), więc
rozmiar skórki się nie zmienia.

  skn_teksty.py OBRAZ --osm2leaf DIR --tsv PLIK --slot it [--tsv PLIK2 --slot en ...]
  skn_teksty.py OBRAZ --osm2leaf DIR --check PLIK --slot it     # czy na karcie są te teksty

Zapis skórki z powrotem na kartę: skin_recolour.write_back (tylko jej klastry FAT).
"""
import argparse, os, struct, sys


def start_of(A, data):
    """pierwszy offset, od którego parse() znajduje ciąg >= 10 chunków tekstów"""
    want = struct.pack('<I', A.MAGIC)
    i = data.find(want)
    while i >= 0:
        off = i - 4
        if off >= 0 and off % 4 == 0:
            try:
                if len(A.parse(data, off)) >= 10:
                    return off
            except ValueError:
                pass
        i = data.find(want, i + 1)
    raise SystemExit('nie znalazłem tekstów menu w skórce')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('obraz')
    ap.add_argument('--osm2leaf', required=True)
    ap.add_argument('--tsv', action='append', default=[])
    ap.add_argument('--check', action='append', default=[])
    ap.add_argument('--slot', action='append', default=[])
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    import aui_translate as A
    import skin_recolour as R
    pliki = a.tsv or a.check
    if len(a.slot) != len(pliki):
        raise SystemExit('każdy plik TSV potrzebuje swojego --slot')
    cur, chain, data_off, clus = R.card_skn(a.obraz)
    start = start_of(A, cur)
    print('teksty menu w skórce od 0x%x' % start)
    if a.check:
        ch = A.parse(cur, start)
        zle = 0
        for p, sl in zip(a.check, a.slot):
            for c, i, t, *_ in A.read_tsv(open(p, encoding='utf-8')):
                if ch[c]['langs'][A.SLOTS[sl]][i] != t:
                    print('  ✗ %s %d/%d inny tekst' % (sl, c, i)); zle += 1
        print('  ✓ teksty na miejscu' if not zle else '  %d tekstów się nie zgadza' % zle)
        return 1 if zle else 0
    new = cur
    for p, sl in zip(a.tsv, a.slot):
        rows = A.read_tsv(open(p, encoding='utf-8'))
        new, refused, free = A.apply(new, rows, start=start, slot=A.SLOTS[sl])
        if refused:
            raise SystemExit('teksty odrzucone (%s): %s' % (os.path.basename(p), '; '.join(refused)))
        print('  %s: %d tekstów (slot %s)' % (os.path.basename(p), len(rows), sl))
    if len(new) != len(cur):
        raise SystemExit('skórka zmieniłaby rozmiar - przerywam')
    R.write_back(a.obraz, new, chain, data_off, clus)
    if R.card_skn(a.obraz)[0] != new:
        raise SystemExit('po zapisie skórka na karcie różni się od oczekiwanej')
    print('  ✓ teksty zapisane')
    return 0


if __name__ == '__main__':
    sys.exit(main())
