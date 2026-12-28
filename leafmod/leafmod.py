#!/usr/bin/env python3
"""leafmod - budowa karty nawigacji Nissan Leaf ZE0 (Clarion QY7): mapy z OSM, przyciski, łatki, nagrywanie.

  leafmod              menu główne
  leafmod setup        przygotowanie WSL (pakiety, repozytoria, obraz bazowy)
  leafmod mapy         zestawy map
  leafmod karta        przyciski, łatki, budowa obrazu
  leafmod nagraj [IMG] nagranie obrazu na kartę SD
  leafmod info IMG     co jest na obrazie karty
  leafmod log IMG      wyciągnij logi naszych programów z obrazu albo karty
  leafmod przejazdy Ź  raport przejazdów z logów ekranu baterii (katalog z logami, karta albo obraz)
  leafmod zbuduj PLAN  budowa bez pytań z zapisanego planu (leafmod-dane/plany/PLAN.json)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lm import konf as K          # noqa: E402
from lm import ui                 # noqa: E402


def glowne():
    from lm import karta, mapy, nagraj, srodowisko
    while True:
        u = K.ustawienia()
        stan = 'baza: %s' % (u.get('baza') or 'NIE USTAWIONA - zacznij od "Środowisko"')
        try:
            w = ui.menu('leafmod: karta nawigacji Leaf ZE0\n%s' % stan, [
                ('mapy', '1. Mapy: zestawy obszarów, budowa i aktualizacja'),
                ('karta', '2. Karta: przyciski, łatki, budowa obrazu'),
                ('nagraj', '3. Nagraj obraz na kartę SD'),
                ('setup', '4. Środowisko: pakiety, repozytoria, obraz bazowy'),
                ('info', '5. Co jest na obrazie karty'),
                ('koniec', 'Wyjście')])
        except ui.Anulowano:
            return
        try:
            if w == 'koniec':
                return
            if w == 'mapy':
                mapy.menu()
            elif w == 'karta':
                karta.menu()
            elif w == 'nagraj':
                nagraj.nagraj()
            elif w == 'setup':
                srodowisko.setup()
            elif w == 'info':
                p = ui.tekst('Ścieżka obrazu:', u.get('baza', ''))
                ui.info(srodowisko.opis_karty(p))
        except ui.Anulowano:
            continue
        except SystemExit as e:
            if e.code not in (None, 0):
                ui.blad(str(e.code))
                ui.info('Błąd: %s' % e.code)


def main(argv):
    K.katalogi()
    if not argv:
        return glowne()
    c, rest = argv[0], argv[1:]
    from lm import karta, mapy, nagraj, srodowisko
    if c in ('-h', '--help', 'help', 'pomoc'):
        print(__doc__)
    elif c == 'setup':
        srodowisko.setup()
    elif c == 'mapy':
        mapy.menu()
    elif c == 'karta':
        karta.menu()
    elif c == 'nagraj':
        nagraj.nagraj(rest[0] if rest else None)
    elif c == 'info':
        print(srodowisko.opis_karty(rest[0]))
    elif c == 'log':
        K.py(K.narzedzie('leaf_log.py'), *rest)
    elif c == 'przejazdy':
        K.py(K.narzedzie('przejazdy.py'), *rest)
    elif c == 'zbuduj':
        plan = K.wczytaj_json(karta.plan_plik(rest[0]))
        if not plan:
            sys.exit('nie ma planu %s' % rest[0])
        karta.migruj(plan)
        print(karta.podsumowanie(plan))
        karta.zbuduj(plan)
    elif c == 'zbuduj-mape':
        z = K.wczytaj_json(mapy.plik(rest[0]))
        if not z:
            sys.exit('nie ma zestawu %s' % rest[0])
        mapy.zbuduj(z, aktualizuj=True)
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print('\nprzerwane')
        sys.exit(130)
