# Kreator krok po kroku

[English](../en/wizard.md) · [← README](../../README.md)

`leafmod` otwiera menu. Strzałki albo mysz, Enter wybiera, Esc wraca, spacja zaznacza na listach
z kwadracikami. Bez pakietu `dialog` menu jest w `whiptail` i działa tylko z klawiatury.

## 1. Mapy

**Mapy → Nowy zestaw**: nazwa, kraj i obszar.

- **Kraj**: Polska ma dopracowany profil (polskie litery, ikony sieci, adresy). Inne kraje Europy
  z listy Geofabrik dostają profil generowany przez osm2clarion; to wariant eksperymentalny.
- **Obszar**:
  - *promień od punktu*: całe regiony (w Polsce województwa), które zahaczają o koło,
  - *wybrane regiony*,
  - *cały kraj*: najdłuższa budowa.

**Zbuduj / zaktualizuj** pobiera świeże dane OSM, gdy mają ponad 14 dni, robi `git pull`
osm2clarion i buduje mapę od nowa. Wynik: `~/leaf/mapy/NAZWA.img`.

Znane kłopoty obsłużone automatycznie:
- krok `ev` (stacje ładowania) wywraca się na kartach .181, więc leafmod kończy budowę bez niego,
- `card_check` zgłasza na .181 fałszywe błędy, więc leafmod pyta, czy użyć mapy mimo to.

## 2. Karta

**Karta → Nowa karta** (albo istniejący plan do poprawy):

1. **Zestaw map** albo mapa z oryginalnej karty, bez przebudowy.
2. **Zgodność karty źródłowej**: kreator sprawdza oprogramowanie karty i pokazuje, co da się na niej
   zrobić (✓ działa, ? może działać, ✗ nie da się, = już jest). Szczegóły w [zgodności](zgodnosc.md).
3. **Przyciski**: dla każdego przycisku funkcja albo `[FABRYCZNE]`. Lista funkcji i ograniczenia:
   [przyciski i programy](przyciski.md).
4. **Łatki**:

   | Łatka | Co robi |
   | --- | --- |
   | Bez ekranu zgody | radio startuje bez ekranu z przyciskiem „OK” |
   | Polski lektor | komunikaty nawigacji po polsku (Piper, głos gosia) w miejscu włoskiego; opcjonalnie też w miejscu angielskiego |
   | Ikony sieci | ikony Orlenu, BP, Biedronki, Żabki, IKEA, McDonald's… na mapie |
   | Stacje paliw | stacje paliw zawsze widoczne na mapie |
   | Znacznik Leaf | auto na mapie jako Leaf widziany z góry |
   | Odblokowanie z menu | Ustawienia > Inne > „Odblokuj kartę SD z mapami” zamiast formatowania slotu A |
   | Samoblokada | karta sama blokuje się do auta przy pierwszym włożeniu (tryb aktualizacji) |
   | Alerty z HA | pasek z alertami z Home Assistanta, zobacz [alerty](alerty-ha.md) |

5. **Skórka i język menu**: fabryczna, polska (kolory fabryczne), oliwkowa albo grafitowa (płaskie).
   Z polską skórką także rodzaje POI (Cel → POI: kategorie i kuchnie restauracji) są po polsku;
   nazwy sieci zostają.
6. **Animacja startowa**: fabryczna, Leaf z boku, liść, wiedźma, „how dare you” albo z własnego rysunku.

Konfiguracja zapisuje się jako **plan** (`~/leaf/leafmod-dane/plany/NAZWA.json`), który można
poprawić i zbudować ponownie. Wynik: `~/leaf/karty/NAZWA.img` i kopia w katalogu Windows.

### Animacja z własnego rysunku

Podaj plik PNG; działa też ścieżka Windows, np. `C:\Users\...\leaf.png`. Najlepszy jest rysunek
z ciemnymi liniami na jasnym tle, np. auto z boku, szerszy niż 1000 px. leafmod:
- usuwa linię drogi (długie poziome kreski),
- wykrywa koła i rysuje je jako równe okręgi,
- zamyka małe przerwy i wygładza linie.

Linie rysują się od najdłuższych, potem pojawia się napis i podpis (można zmienić albo wyłączyć
znakiem `-`). Są trzy poziomy detali. Przed budową powstaje podgląd
`leafmod-dane/podglad_animacji.gif`, z kopią w katalogu Windows.

## 3. Nagrywanie

**Nagraj** rozpoznaje czytnik:
- widoczny w WSL jako `/dev/sdX` (np. USB podłączony przez `usbipd attach --wsl`): zapis przez `dd`,
- inaczej przez Windows: PowerShell jako administrator (okno UAC) zapisuje na
  `\\.\PhysicalDriveN`. Działa z czytnikiem USB i wbudowanym.

Na liście są tylko dyski USB/SD od 7,5 do 64 GB, bez dysków systemowych; numer dysku wpisujesz
ręcznie. Po zapisie można porównać całą kartę z obrazem.

**Nowa karta musi zostać zablokowana do auta.** Z łatką samoblokady robi to sama: procedura
w [blokadzie karty](blokada-karty.md).

## Bez menu

```
leafmod zbuduj NAZWA_PLANU          # obraz z zapisanego planu
leafmod zbuduj-mape ZESTAW          # aktualizacja mapy zestawu
leafmod nagraj [OBRAZ]
leafmod info OBRAZ                  # oprogramowanie, skórka, zgodność z łatkami, samoblokada
leafmod log OBRAZ|/dev/sdX [KATALOG]  # logi programów z karty (WB*.TXT, WB*.LOG, wba.log...)
```

Na ekranie jest jedna linia na krok. Pełne wyjście poleceń trafia do logu
(`~/leaf/karty/NAZWA.log`, `~/leaf/leafmod-dane/zestawy/*/budowa.log`). Wszystkie szczegóły
na ekranie: `LEAFMOD_GADATLIWY=1 leafmod`.

## Praca nad lektorem

Komunikaty głosowe to klipy sklejane według tabeli nawigacji (1118 komunikatów z 688 klipów).
Teksty klipów są w `OSM2Leaf/skins/polish-ui/voice-pl.tsv` (kolumna 3). Do odsłuchu na komputerze:

```
python3 narzedzia/glos_odsluch.py --synteza -o "/mnt/c/Users/<ty>/Downloads/navi leaf/glos"
```

Potrzebny jest katalog `~/leaf/work-pl-ui` z jednej budowy karty z polskim lektorem (Piper i głos).
`--synteza` syntezuje tylko klipy, których tekst się zmienił. Wynik `glos/index.html` odtwarza każdy
komunikat po polsku i po angielsku, tak jak po obróbce zagra radio; kliknięcie słowa odtwarza sam klip.
Kolejna budowa karty bierze poprawione nagrania. Klipy angielskie to nagrania fabryczne: tylko do
odsłuchu u siebie.

### Chatterbox (lepszy głos, GPU)

`narzedzia/glos_chatterbox.py` robi to samo porównanie co `glos_porownanie.py`, silnikiem Chatterbox
Multilingual (Resemble AI, MIT, polski w zestawie). Potrzebuje karty NVIDIA widocznej w WSL
(`nvidia-smi`) i osobnego venv, kilka GB:

```
uv venv -q --python 3.12 ~/leaf/cb-venv
uv pip install --python ~/leaf/cb-venv/bin/python chatterbox-tts
~/leaf/cb-venv/bin/python narzedzia/glos_chatterbox.py [--probka moj-glos.wav]
```

`--probka`: 5–15 s czystej polskiej mowy jednej osoby; Chatterbox sklonuje ten głos. Bez próbki
mówi wbudowanym głosem modelu. `--probka piper:gosia` robi próbkę głosem Pipera (kobiecy głos).
Każde nagranie ma niesłyszalny znak wodny (PerTh); moduł znaku wodnego potrzebuje `setuptools<81`.
Model v3 (mniej dopowiedzeń po końcu zdania) jest w pakiecie z GitHuba:
`uv pip install --python ~/leaf/cb-venv/bin/python "chatterbox-tts @ git+https://github.com/resemble-ai/chatterbox.git"`.
