# Raport przejazdów

`leafmod przejazdy ŹRÓDŁO [-o KATALOG]` czyta logi ekranu baterii (`WB_CAN.TXT`, `WBFAST.TXT`) i robi
raport: `raport.html` z listą wszystkich uruchomień radia, osobną stronę na każdą jazdę i każde ładowanie
(`NN-jazda.html`, `NN-ladowanie.html`: wykresy prędkości, mocy, GID i napięcia 12 V) oraz
`przejazdy.csv` (do arkusza).

Pod listą są dwa wykresy dla wszystkich jazd: zużycie (sam napęd i całość) względem średniej
prędkości oraz energia na ogrzewanie i resztę odbiorników z udziałem w zużyciu i temperaturą zewnętrzną.

Śmieci w danych są odrzucane: ramki puste i oznaczone jako nieważne (moc `0x260` = 0xfff, GID 511,
prędkość ponad 200 km/h, 12 V bez bitu ważności) oraz moc spoza −80…110 kW.

ŹRÓDŁO to katalog z logami (np. skopiowanymi z karty albo karta zamontowana w WSL: `/mnt/f` po
`sudo mount -t drvfs F: /mnt/f`), obraz karty albo urządzenie (`/dev/sdX`) – wtedy pliki wyciąga
`leafmod log`.

Logi zapisuje ekran baterii, więc potrzebna jest łatka „Stan baterii jako ekran domyślny” (program
pracuje od startu radia). Radio działa tylko przy włączonym aucie: ładowanie przy zgaszonym aucie widać
tylko jako skok GID między uruchomieniami.

## Co liczy

| Pole | Skąd |
|---|---|
| dystans | całka prędkości z `0x355` (licznik `0x5c5` ma tylko pełne km) |
| z baterii | ΔGID × 80 Wh (`--wh-gid`) |
| napęd, odzysk | moc z `0x260` × 0,162 kW, co 100 ms z `WBFAST.TXT` |
| ogrzewanie i reszta | z baterii − napęd netto: ogrzewanie, klimatyzacja, światła, ładowanie 12 V |
| klima wg 0x510 | odczyt mocy klimatyzacji z `0x510`; zaniżony, tylko pomocniczo |
| 12 V | `0x625`: przed READY (bez ładowania), szczyt, minimum w READY, po ilu minutach podtrzymanie |

Skala mocy `0x260` sprawdzona na 9 jazdach z grudnia 2026: przy małym ogrzewaniu energia napędu i ΔGID
zgadzają się do 1%. Dokładność energii z baterii to ±1 GID (±0,08 kWh), więc krótkie jazdy mają duży
rozrzut Wh/km.

Czas: nagłówek sesji to zegar radia (domyślnie UTC−8, `--strefa-radia`); rok sprzed 2020 to zegar z
GPS bez poprawki 1024 tygodni i jest poprawiany. Raport podaje czas polski.
