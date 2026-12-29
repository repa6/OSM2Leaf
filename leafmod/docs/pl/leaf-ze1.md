# Leaf ZE1 (od 2018)

[English](../en/leaf-ze1.md) · [← README](../../README.md)

`leafmod-ze1` buduje kartę mapy do europejskiego **Leafa ZE1 z radiem Clarion QY8** (oprogramowanie G218,
np. QY8602NB). Na kopię Twojej karty wpisuje dzisiejsze drogi i adresy z OpenStreetMap.

**Stan:** sprawdzone tylko na sztucznych kartach. Żadna karta zbudowana w ten sposób nie była jeszcze w aucie.
Kompilator map, [albertbm/osm2clarion](https://github.com/albertbm/osm2clarion), podaje QY8602NB jako
sprawdzone, ale zaznacza, że *aktualizacją kraju* na karcie QY8 nikt jeszcze nie jeździł. Zachowaj oryginalną
kartę: jej włożenie cofa wszystko.

## Co przechodzi z ZE0

| Funkcja | ZE1 |
| --- | --- |
| Drogi z OSM, nazwy dróg, wyszukiwanie adresów, skrzyżowania | tak (osm2clarion, `x08-03`) |
| Zestawy map: promień, regiony, cały kraj; każdy kraj Europy, który jest na karcie | tak |
| Nagrywanie karty SD z WSL albo Windows | tak |
| Polskie menu i lektor | bez łatki: karta QY8 z 2014 ma je fabrycznie; sprawdź u siebie w Ustawienia > Język |
| Wyszukiwarka POI, stacje ładowania, lista autostrad | zostają z karty; osm2clarion pisze je tylko dla QY7 |
| Tło mapy i nazwy miejscowości | zostają z karty |
| Przyciski, ekran baterii i ładowarek, alerty z Home Assistanta, logi jazd, DOOM | nie |
| Skórki, animacja startowa, znacznik auta, ikony sieci, ekran zgody, blokada i odblokowanie karty | nie |

Dwa ostatnie wiersze zmieniają oprogramowanie X210 z ZE0 albo działają w jego środku (`Navi.exe`, tablica
zdarzeń, ramki CAN). G218 to inne oprogramowanie. Do przeniesienia tych funkcji trzeba zbadać obraz karty ZE1,
a w projekcie jeszcze go nie ma. `leafmod-ze1` odmawia tych poleceń, zamiast zgadywać.

Nieobsługiwane: radia bez karty mapy Clarion oraz karty z Ameryki Północnej i Japonii. Kreator czyta kartę
i podaje powód odmowy. Kartę z Leafa 2014-2017 (AZE0) też odrzuca.

## Kroki

Potrzeba ok. 50 GB wolnego miejsca w WSL; karta QY8 ma 16 GB.

1. Skopiuj całą kartę do obrazu (Win32DiskImager, ImageUSB albo `dd` urządzenia, nie partycji).
2. Instalacja: `uruchom-ze1.cmd` w Windows albo `bash leafmod/instaluj.sh --ze1` w WSL. Pierwsze uruchomienie
   zapyta o obraz. Użyj karty z własnego auta: radio odrzuca inną wersję mapy albo oprogramowania.
3. `leafmod-ze1 info OBRAZ` pokaże oprogramowanie, DATA VERSION i wolne miejsce.
4. `leafmod-ze1`, potem Mapy: utwórz zestaw i zbuduj go. Drogi poza wybranym obszarem znikają w kafelkach,
   których on dotyka, także te w sąsiednim kraju. Cały kraj to kilka godzin.
5. Nagraj obraz z menu na **zapasową** kartę. Na ZE1 obraz z mapą jest gotową kartą.

Gdy końcowa kontrola się nie powiedzie, leafmod nie podsuwa obrazu do nagrania.

Wszystko dla ZE1 jest w `~/leaf-ze1`, więc nie miesza się z obrazami ZE0 z `~/leaf`. Ze źródeł:
`python3 leafmod.py --ze1` (albo `LEAFMOD_AUTO=ZE1`).

## Testy

```
OSM2CLARION=~/leaf-ze1/osm2clarion python3 -m unittest discover -s leafmod/testy
```
