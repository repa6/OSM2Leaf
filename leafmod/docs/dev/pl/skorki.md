# Skórki

[English](../en/skins.md) · [← README](../../../README.md)

Skórka nawigacji to `substance.skn` w wolumenie TFAT16 karty (format AUITK, opis w OSM2Leaf
`docs/format/skins.md`). leafmod ma trzy skórki: **polską** (polskie teksty, kolory fabryczne),
**oliwkową** i **grafitową** (płaskie). Są zapisane jako **różnice** (`zasoby/skorki/*.skd`,
`narzedzia/skn_delta.py`): XOR względem fabrycznej skórki X210ECNI.181, skompresowany zlib, z sumami
SHA-256 bazy i wyniku. Kreator czyta fabryczną skórkę z karty, nakłada różnicę, sprawdza sumę i zapisuje
wynik (`skin_recolour.write_back`). Na karcie z inną skórką różnica się nie nałoży, a kreator to zgłosi.

Nowa różnica: `skn_delta.py zrob FABRYCZNA.skn NOWA.skn NOWA.skd`.

## Poprawki oliwki i grafitu (22.12.2026)

Skrypty w `zrodla/skorka/` (narzędzia robocze, ze ścieżkami z maszyny autora):

- paski list i przycisków składają się z trzech kawałków; 14 środkowych miało inny gradient niż końce,
  więc widać było schodki. Środek jest odtwarzany z krawędzi lewego kawałka (`fix_mid.py`),
- 62 obrazki RGB565 straciły kolor-klucz przezroczystości `0x03FF`, więc rysowały się kwadraty i bloki,
  np. w lewym dolnym rogu mapy (`fix_key.py`),
- tło zegara na mapie (obrazek 1583) wróciło do fabrycznego granatu, bo ramkę zegara rysuje program z
  własnej pamięci, zawsze na niebiesko (`fix_clock.py`),
- 107 obrazków formatu `0x37` (przyciski „Map Menu”, paski, cienie, tło) jest w **X1R5G5B5**, nie RGB565:
  bit 15 oznacza półprzezroczystość (około 65%). Obie skórki biorą je z fabrycznych i zachowują bit
  przezroczystości i klucz `0x03FF` (`a1555.py`),
- grafit to oliwka z oliwkowym odcieniem zamienionym na prawie neutralny, lekko chłodny grafit, przy tej
  samej jasności. Kolory funkcyjne (pomarańczowe zaznaczenie, bateria, znaki) zostają (`grafit.py`).

Turkusowy cień pod przyciskami menu mapy i niebieską ramkę zegara rysuje sam program nawigacji, nie
skórka, więc są takie same we wszystkich skórkach.
