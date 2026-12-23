#!/usr/bin/env python3
"""skn_delta.py - skórki leafmod jako pliki różnic względem fabrycznej skórki z karty użytkownika.

Repozytorium nie zawiera plików Nissana ani Clariona. Skórka leafmod (polskie menu, oliwka,
grafit) jest zapisana jako różnica (XOR, zlib) względem fabrycznej skórki X210ECNI.181
(substance.skn): bez fabrycznej skórki z własnej karty plik różnic jest bezużyteczny. Ten sam
sposób stosuje się przy poprawkach do gier (pliki IPS/BPS zamiast obrazów ROM).

Format .skd: b'LMSKD1\\n' + JSON (linia: sha256 bazy, sha256 wyniku, długość) + zlib(XOR).

  skn_delta.py zrob BAZA.skn SKORKA.skn WYJSCIE.skd
  skn_delta.py naloz BAZA.skn PLIK.skd WYJSCIE.skn
  skn_delta.py info PLIK.skd
"""
import hashlib, json, sys, zlib

MAGIC = b'LMSKD1\n'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def zrob(baza, skorka):
    if len(baza) != len(skorka):
        raise ValueError('skórki mają różną długość (%d, %d)' % (len(baza), len(skorka)))
    x = (int.from_bytes(baza, 'little') ^ int.from_bytes(skorka, 'little')).to_bytes(len(baza), 'little')
    h = {'baza': sha(baza), 'wynik': sha(skorka), 'dlugosc': len(baza)}
    return MAGIC + json.dumps(h).encode() + b'\n' + zlib.compress(x, 9)


def naglowek(delta):
    if not delta.startswith(MAGIC):
        raise ValueError('to nie jest plik różnic skórki leafmod')
    k = delta.index(b'\n', len(MAGIC))
    return json.loads(delta[len(MAGIC):k]), k + 1


def naloz(baza, delta):
    h, k = naglowek(delta)
    if sha(baza) != h['baza']:
        raise ValueError('skórka na karcie nie jest fabryczną skórką, do której pasuje ta różnica '
                         '(potrzebna %s..., jest %s...)' % (h['baza'][:16], sha(baza)[:16]))
    x = zlib.decompress(delta[k:])
    wynik = (int.from_bytes(baza, 'little') ^ int.from_bytes(x, 'little')).to_bytes(len(baza), 'little')
    if sha(wynik) != h['wynik']:
        raise ValueError('wynik nałożenia różnicy ma złą sumę SHA-256')
    return wynik


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == 'zrob':
        open(sys.argv[4], 'wb').write(zrob(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read()))
    elif cmd == 'naloz':
        open(sys.argv[4], 'wb').write(naloz(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read()))
    elif cmd == 'info':
        print(naglowek(open(sys.argv[2], 'rb').read())[0])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
