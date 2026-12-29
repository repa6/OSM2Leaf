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
| Ładowarki w pobliżu | ✗ na razie tylko polskie źródła (EIPA, Elocity) - zobacz niżej |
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

Ekran **Ładowarki w pobliżu** (i kanał OCW „ladowarki” w HA) korzysta dziś z dwóch polskich źródeł:

- **EIPA**: ustawowy rejestr stacji w Polsce (złącza, moc, ceny, stan na żywo),
- **Elocity**: polski system płatności (Lidl, Noxo, Interparking…).

Poza Polską katalog będzie więc pusty. Format katalogu na karcie (`WBLAD.BIN`) nie zależy od kraju: rekord to
położenie, złącza z mocą, ceny i opis, więc wystarczy inne źródło danych. Kandydaci:

| Źródło | Zasięg | Uwagi |
|---|---|---|
| **OpenStreetMap** (`amenity=charging_station`, `socket:chademo`, `socket:type2_combo`…) | cała Europa, z tego samego wyciągu co mapa | bez kluczy i bez sieci przy budowie; jakość zależy od kraju, cen i stanu na żywo brak |
| **Open Charge Map** | cały świat | darmowy klucz API, dobre pokrycie, licencja CC BY-SA |
| rejestry krajowe (np. Ladesäulenregister w Niemczech, NDW w Holandii) | jeden kraj | zwykle CSV/JSON do pobrania, czasem ze stanem na żywo |

Stan „na żywo” na ekranie (wolne/zajęte, aktualne ceny) jest dziś tylko z EIPA. Dla innych źródeł ekran
pokaże dane z katalogu.

Jeśli chcesz pomóc z ładowarkami w swoim kraju, zgłoś issue z nazwą źródła, które dobrze działa u Ciebie.
