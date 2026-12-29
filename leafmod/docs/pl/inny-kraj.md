# Nie mieszkam w Polsce: mapy, POI i ładowarki w moim kraju

[English](../en/other-country.md) · [← README](../../README.md)

leafmod powstał w Polsce i na polskich danych, ale większość działa w każdym kraju Europy. Ta strona
mówi, co dostaniesz od razu, co trzeba ustawić samemu i czego (jeszcze) nie ma.

| Funkcja | Poza Polską |
|---|---|
| Mapy z OpenStreetMap | ✓ każdy kraj Europy z Geofabrik (profil generowany, eksperymentalnie) |
| POI w wyszukiwarce (apteki, sklepy, stacje…) | ✓ z OSM Twojego kraju, kategorie do wyboru i własne |
| Ikony sieci na mapie (Orlen, Biedronka…) | częściowo: zestaw ikon jest polski, sieci międzynarodowe (BP, Shell, Lidl, IKEA, McDonald's, Burger King, Kaufland) działają wszędzie |
| Ekran baterii, 12 V, przejazdy, DOOM, przyciski | ✓ bez zmian (dane z auta) |
| Home Assistant: alerty, logi, kanały, pogoda | ✓ (Open-Meteo i radar RainViewer są globalne) |
| Ładowarki w pobliżu | ✓ z OpenStreetMap Twojego kraju (bez cen i stanu na żywo) - zobacz niżej |
| Fotoradary z listy CANARD | ✗ tylko Polska; fotoradary z OSM działają wszędzie |
| Polskie menu i lektor | to opcja: polski zastępuje włoski, inne fabryczne języki zostają |

Ekrany leafmoda (bateria, ładowarki, logi) mają na razie tylko polskie napisy. Tłumaczenie to dobry
pierwszy wkład do projektu: napisy są w kilku plikach C w `zrodla/`.

## 1. Mapa Twojego kraju

W kreatorze: **Mapy > Nowy zestaw > Kraj mapy > Inny kraj Europy**. Lista krajów pochodzi z indeksu
Geofabrik (`download.geofabrik.de/europe`). Potem wybierasz obszar: cały kraj, regiony albo promień od
punktu (mniejszy obszar = szybsza budowa).

Polska ma ręcznie dopracowany profil osm2clarion (litery, ikony, adresy). Dla innych krajów leafmod
generuje profil sam (`gen_profile.py` z osm2clarion), więc:

- nazwy z literami spoza polskiego alfabetu (ä, ø, é…) radio pokaże tak, jak pozwala jego czcionka - sprawdź
  na kilku miejscowościach;
- wyszukiwanie adresów i układ kafelków mogą wymagać poprawek; opisz w zgłoszeniu (issue), co nie działa,
  z nazwą kraju i obszarem.

Karta fabryczna jest europejska, więc mapa musi leżeć w Europie.

## 2. Twoje POI

Łatka kreatora **Wyszukiwarka POI z wybranych kategorii** (potrzebny zestaw map zbudowany w leafmod)
bierze POI z tego samego wyciągu OSM co mapa, więc działa dla każdego kraju. Kategorie wybierasz w
kreatorze (apteki, supermarkety, stacje paliw, dworce, restauracje z rodzajem kuchni…).

**Własne kategorie** (tryb zaawansowany):

1. Skopiuj `leafmod/zasoby/poi/kategorie.toml` do `~/leaf/leafmod-dane/poi.toml`.
2. Dopisz albo zmień kategorie. Każda to warunki OSM i kod kategorii karty (lista kodów jest w nagłówku
   pliku), na przykład:

   ```toml
   [[kategoria]]
   id = "biergarten"
   nazwa = "Ogródki piwne"
   kod = 69                      # bar i pub
   osm = ["amenity=biergarten"]
   domyslnie = true

   [[kategoria]]
   id = "aldi"
   nazwa = "Aldi"
   kod = 35                      # supermarket
   osm = ["shop=supermarket,brand=Aldi Süd|Aldi Nord|ALDI"]
   marka = true                  # bez name= nazwa z brand=
   domyslnie = true
   ```

3. W kreatorze, przy łatkach POI: **Własny plik kategorii POI** > `~/leaf/leafmod-dane/poi.toml`.

Obiekt trafia do pierwszej kategorii, której warunki spełnia, więc bardziej szczegółowe kategorie (np.
konkretna sieć) wpisz przed ogólnymi. `narzedzia/poi.py OSM.pbf wynik.json --kategorie poi.toml --lista`
pokazuje, co jest w pliku, a bez `--lista` liczy, ile obiektów trafi do każdej kategorii.

**Ikony sieci na mapie** to inna rzecz: małe znaczki na samej mapie (nie w wyszukiwarce) pochodzą z
polskiego zestawu w `skins/green-grid/chain-badges/bicon-pl.txt` i profilu `poland.toml`. Własna sieć
wymaga obrazka 30×30 i wpisu w obu plikach - opis formatu jest w `chain-badges/README.md`.

## 3. Ładowarki

Ekran **Ładowarki w pobliżu** bierze katalog stacji z kraju zestawu map:

- **Polska**: EIPA (ustawowy rejestr: złącza, moc, ceny, stan na żywo) i Elocity (Lidl, Noxo,
  Interparking…), jak dotąd.
- **Inny kraj**: stacje z **OpenStreetMap** (`amenity=charging_station`) z tego samego wyciągu Geofabrik, z
  którego powstaje mapa. Nie trzeba klucza ani dodatkowego serwisu, a katalog odświeża się razem z danymi
  mapy.

Wystarczy w kreatorze zbudować mapę swojego kraju i włączyć ładowarki (łatka „Ładowarki w pobliżu zamiast
fabrycznego wyszukiwania” albo przycisk na kierownicy). Z OSM brane są:

| Tag OSM | Na ekranie |
|---|---|
| `socket:chademo`, `socket:type2_combo` / `type1_combo`, `socket:type2`, `socket:type2_cable`, `socket:type1` | złącza (CHAdeMO, CCS, AC) |
| `socket:*:output`, a gdy jest jeden rodzaj złącza także `charging_station:output` | moc w kW |
| `capacity` (albo liczba gniazd) | liczba punktów |
| `name`, `operator` / `network` / `brand`, `addr:*` | nazwa, operator, adres |
| `payment:credit_cards`, `payment:contactless`… | znaczek płatności kartą |

Pomijane są stacje prywatne (`access=private`), rowerowe i oznaczone jako nieczynne. Stacja bez tagów
`socket:*` zostaje w katalogu, ale bez złączy, więc filtr złączy (np. tylko CHAdeMO) ją ukrywa.

Czego z OSM nie ma: **cen** i **stanu na żywo** (wolne/zajęte). Jakość zależy od tego, jak dobrze stacje są
opisane w Twoim kraju; brakujące złącze najlepiej dopisać w OSM - trafi na kartę przy następnej budowie.

Na PC możesz sprawdzić, co wyjdzie, zanim nagrasz kartę:

```bash
cd ~/leaf/osm2clarion   # środowisko z pyosmium
uv run python ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py osm ~/leaf/leafmod-dane/osm/germany-latest.osm.pbf -o /tmp/osm.json
python3 ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py zbuduj -o /tmp/WBLAD.BIN --katalog /tmp/pusty --osm /tmp/osm.json
python3 ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py pokaz /tmp/WBLAD.BIN 48.137 11.575
```

Kanał OCW „ladowarki” w Home Assistant (lista z cenami i stanem) zostaje polski, bo żyje ze stanu na żywo.
Lepsze źródło dla Twojego kraju (Open Charge Map, rejestr krajowy jak Ladesäulenregister czy NDW) można
dołożyć obok OSM - format katalogu na karcie od kraju nie zależy. Zgłoś issue, jeśli znasz takie, które u
Ciebie działa.
