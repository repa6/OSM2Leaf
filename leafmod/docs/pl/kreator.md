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
   | Fotoradary tylko z CANARD | w kafelkach Polski usuwa wszystkie radary z OSM (stare, niepewne, „miejsca kontroli”) i wstawia urządzenia z rządowej listy CANARD (punktowe, odcinkowe: początek i koniec, na czerwonym świetle). Kierunek i limit bierze z radaru z OSM w promieniu 150 m, inaczej oba kierunki i 50 km/h. Lista: `zasoby/radary/canard.txt` (stan 2026-12-25). Poza Polską bez zmian |
   | Wyszukiwarka POI | wyszukiwarka POI (Cel > POI) z kategorii wybranych z listy (`zasoby/poi/kategorie.toml`: apteki, Żabka i sklepy osiedlowe, Action/Pepco, supermarkety, stacje paliw z markami, bankomaty, dworce, P+R, warsztaty, kościoły… - ok. 50 kategorii, domyślnie zaznaczone najczęstsze). Tryb zaawansowany: własny plik w tym samym formacie (własne drzewo kategorii i warunki OSM). Robi się przy budowie karty z plików roboczych zestawu map (bez przebudowy mapy). Ikony na mapie mają tylko stacje paliw, restauracje, hotele, szpitale i MOP-y - reszta jest tylko w wyszukiwarce |
   | Polskie nazwy kategorii POI | polskie menu siedzi w miejscu włoskiego, więc wyszukiwarka POI pokazywała włoskie nazwy kategorii (FARMACIA, STAZIONE DI SERVIZIO) i kuchni; łatka wpisuje polskie (APTEKA, STACJA PALIW, WŁOSKA, PIZZERIA) do słownika REFER001/ICADM001 (`narzedzia/icadm_pl.py`). Marki paliw i sieci hoteli zostają |
   | Znacznik Leaf | auto na mapie jako Leaf widziany z góry: czarny Leaf ZE0 (duże reflektory, klapka ładowania, jasny obrys) albo dawny zielony |
   | Odblokowanie z menu | Ustawienia > Inne > „Odblokuj kartę SD z mapami” zamiast formatowania slotu A |
   | Samoblokada | karta sama blokuje się do auta przy pierwszym włożeniu (tryb aktualizacji) |
   | Alerty z HA | pasek z alertami z Home Assistanta, zobacz [alerty](alerty-ha.md) |
   | Ładowarki zamiast fabrycznego wyszukiwania | Cel > Stacja ładowania i ZE > Stacje w pobliżu otwierają ekran „Ładowarki w pobliżu” (katalog EIPA + Elocity na karcie, stan na żywo przez modem); program startuje z karty, kreator pyta o złącza |
   | Stan baterii jako ekran domyślny | ekran baterii widać od razu po uruchomieniu radia zamiast mapy; chowa go „Zamknij”, przycisk MAPA, MENU i inne przyciski radia, przycisk z ekranem baterii (jeśli jest) pokazuje go znowu; program startuje z karty (`WBBAT.DLL`); od startu pilnuje też akumulatora 12 V ([ostrzeżenia](akumulator-12v.md)) |
   | Wyślij logi do HA | Informacje > LeafMod > „Wyślij logi do HA” (w miejscu Informacje o ruchu > Pogoda): ile logów z karty nie ma jeszcze w HA, wysyłka przez modem TCU z paskiem postępu, wznawianie; w HA raport przejazdów i panel, zobacz [Home Assistant](home-assistant.md#4-logi-z-auta). Wymaga `alerty.json` |
   | Zegar z GPS | poprawia datę z GPS cofniętą o 1024 tygodnie (radio myśli, że jest 2007): działają timery ładowania i klimatyzacji, daty w logach; tylko w RAM, z karty |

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

## Lektor

Po zaznaczeniu łatki „Polski lektor” kreator pyta, którą paczką lektora mówić: Piperem (głos gosia,
darmowy, nagrywa się sam przy budowie) albo paczką z `~/leaf/lektory`. Paczki robi, importuje
i sprawdza `narzedzia/lektor.py` - zobacz [lektor](lektor.md).
