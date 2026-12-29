# Historia zmian / Changelog

## Leaf ZE1 (branch ze1)

**PL**
- **Leaf ZE1 (Clarion QY8, G218)**: polecenie `leafmod-ze1` buduje karty z drogami i adresami z OSM na bazie
  europejskiej karty ZE1. Osobny katalog `~/leaf-ze1`; karty innych aut są odrzucane. Bez łatek i programów z ZE0.
  Niesprawdzone w aucie. Zobacz [Leaf ZE1](docs/pl/leaf-ze1.md).

**EN**
- **Leaf ZE1 (Clarion QY8, G218)**: `leafmod-ze1` builds cards with OSM roads and addresses from a European ZE1
  card. Separate `~/leaf-ze1` directory; cards of other cars are refused. None of the ZE0 patches or programs.
  Not tested in a car. See [Leaf ZE1](docs/en/leaf-ze1.md).

## 0.7.2 (2026-12-29)

**PL**
- **Ładowarki poza Polską**: gdy zestaw map jest z innego kraju, katalog `WBLAD.BIN` powstaje ze stacji
  OpenStreetMap (`amenity=charging_station`) z tego samego wyciągu Geofabrik co mapa: złącza i moc z tagów
  `socket:*`, operator, adres, płatność kartą; bez cen i stanu na żywo. Nowe polecenie `ladowarki.py osm`
  i opcja `zbuduj --osm`. Katalog polski bez zmian (bajt w bajt).
- Nazwy na ekranie ładowarek: ß, æ, ø, œ, đ, þ zamieniane na litery łacińskie zamiast znikać.
- Dokumentacja: „Nie mieszkam w Polsce” (mapy, POI i ładowarki w innym kraju), w README plany, zaproszenie do
  współpracy i podziękowania (w tym OpenCARWINGS).

**EN**
- **Chargers outside Poland**: when the map set is for another country, `WBLAD.BIN` is built from OpenStreetMap
  stations (`amenity=charging_station`) in the map's own Geofabrik extract: connectors and power from `socket:*`,
  operator, address, card payment; no prices or live status. New `ladowarki.py osm` command and `zbuduj --osm`.
  The Polish catalog is unchanged (byte for byte).
- Charger names: ß, æ, ø, œ, đ, þ are transliterated instead of dropped.
- Docs: "Not in Poland?" (maps, POI and chargers for another country); README plans, invitation to contribute
  and thanks (including OpenCARWINGS).

## 0.7.1 (2026-12-29)

**PL**
- Ekran „Wyślij logi do HA”: po udanej wysyłce pokazuje „Wysłano … (N min temu)”, a to, co przybyło od tego czasu (logi bieżącej jazdy rosną cały czas), szarym jako „pójdzie z następną wysyłką”, z przyciskiem „Wyślij nowe”. Wcześniej lista nigdy się nie zerowała.

**EN**
- "Send logs to HA" screen: after a successful upload it shows the result and lists bytes written since then (the current drive keeps logging) greyed out as "goes with the next upload", with a "Send new" button.

## 0.7.0 (2026-12-28)

**PL**
- **Integracja Home Assistanta Leafmod** (`custom_components/leafmod` w głównym katalogu repozytorium, HACS): zastępuje `leaf_alerty`, `leaf_kanaly` i aplikację AppDaemona. Konfiguracja w interfejsie (klucz, token kanałów, ustawienia kanałów jako słownik YAML), przejęcie klucza, tokenu, stanu alertów i identyfikatorów encji ze starych integracji, stare adresy i (opcjonalnie) usługi `leaf_alerty.*` działają dalej. Nowe usługi `leafmod.wyslij_alert`, `leafmod.usun_alert`, `leafmod.analizuj_logi`. Opis: `docs/pl/home-assistant.md`.
- Kanały OpenCARWINGS w integracji: dom, brama, nagrzej, pogoda_dom, pogoda_tu, ladowarki, test (logika z AppDaemona, w wątku wykonawcy HA). Brama: dowolna encja impulsu (script/button/switch); nagrzej bez własnego skryptu ustawia klimatyzacje sama i po czasie przywraca stan.
- **Ekran „Wyślij logi do HA”** (`wb_logi.dll`, łatka kreatora): Informacje > LeafMod > Wyślij logi do HA (w miejscu Informacje o ruchu > Pogoda, teksty menu w skórce PL i EN). Ile każdego logu nie ma w HA, przejęcie modemu TCU (istniejące połączenie, wpis CARWINGS albo własny tymczasowy wpis RAS `WBLOGI`), kawałki 48 KB z kompresją LZ4 i szyfrowaniem kluczem alertów przez jedno połączenie HTTP/1.1, pasek postępu, prędkość, pozostały czas, wznawianie od miejsca, które HA ma, praca w tle po zamknięciu ekranu. Protokół LL1: `docs/dev/pl/protokol-alertow.md`.
- Logi w HA: `config/leafmod/logi`, raport przejazdów po każdej wysyłce (`przejazdy.py` w integracji), panel **Leafmod** w pasku bocznym (przejazdy, logi z podglądem i pobieraniem, wysyłki, alerty i 12 V), sensory ostatniej jazdy, ładowania, SOH, ostatniej wysyłki, zdarzenie `leafmod_logi_odebrane`.
- Auto wysyła logi POST-em na adres alertów (wystarcza ta sama reguła HTTP w Cloudflare); domyślna ścieżka nowych kart: `/api/leafmod/a`.
- `przejazdy.py`: funkcja `analizuj()` (używa jej integracja).
- Usunięte z `leafmod/ha`: stara integracja `leaf_alerty` i jej pakiet przykładowy (nowy: `ha/packages/leafmod.yaml.przyklad`), testy integracji w `ha/testy`.

**EN**
- **Leafmod Home Assistant integration** (`custom_components/leafmod`, HACS) replacing `leaf_alerty`, `leaf_kanaly` and the AppDaemon app: UI configuration, migration of key, token, alert state and entity ids; OCW channels built in.
- **"Send logs to HA" screen** (Information > LeafMod): pending log sizes, TCU modem takeover, LZ4 chunks over keep-alive HTTP with a progress bar, resume; in HA a trip report after each upload, a sidebar panel and sensors.

## 0.6.22 (2026-12-28)

**PL**
- Ekran baterii ustępuje komunikatom klimatyzacji jak fabryczny ekran zasięgu: na `HVAC_CC_ITR_*` chowa się, a wraca po `TIMEOUT_IMP_HVAC_*` (koniec komunikatu) albo najpóźniej po 8 s. Numery zdarzeń z karty (`adresy.py`, `WBBAT.TXT`/`WB.TXT`), na .181 0x1e5–0x1ed i 0xed1–0xed5.
- `selfcfg.h`: dłuższa lista parametrów w pliku `.TXT` (160 znaków).

**EN**
- The battery screen gives way to the navigation's climate messages (hides on `HVAC_CC_ITR_*`, returns on `TIMEOUT_IMP_HVAC_*` or after 8 s), like the factory range screen.

## 0.6.21 (2026-12-28)

**PL**
- Ekran baterii przy ładowaniu: rodzaj (AC/CHAdeMO z `0x510`), moc teraz i średnia (z przyrostu GID), przybyło kWh, czas – w miejscu pasków mocy.
- Temperatura pakietu poprawiona: `0x5b3` bajt 0 × 0,5 − 40 °C (było /4 – przy 0 °C pokazywało 20 °C); zgodna z `0x5C0` i wskaźnikiem w aucie.
- „Od startu auta”: z baterii (GID), napęd, odzysk, ogrzewanie i reszta; odrzucane puste i nieważne ramki `0x260` (dawały fałszywe kWh).
- Kamera: ekran nie zasłania obrazu z kamery także bez zdarzenia (wsteczny przed startem programu) – nawigacja wyłącza wtedy swój najwyższy poziom DPPR; ekran wraca, gdy kamera zgaśnie.
- Przycisk: przez 1,5 s po pokazaniu inne zdarzenia nie chowają ekranu (ekran znikał zaraz po pokazaniu); w logu powód schowania i zdarzenia ScreenState przy otwartym ekranie.
- 12 V: odczyt tylko z bitem ważności (0xFF dawało 15,94 V), stan „ładowanie” także bez READY (ładowanie z wtyczki), ostrzeżenie o rozładowaniu na zapłonie bez READY (< 11,0 V przez 30 s), napięcie przed READY tylko bez ładowania.
- `leafmod przejazdy`: ładowanie z trybu `0x510` (rodzaj, wykres mocy, najwyższa moc), temperatura pakietu na początku i końcu.

**EN**
- Battery screen while charging: type, current and average power, energy added, time. Pack temperature fixed (×0.5 − 40 °C). Trip energy from GID, garbage `0x260` frames dropped. Screen no longer covers the camera without an event; less flicker on toggle. 12 V validity bit, charging without READY, drain warning.

## 0.6.20 (2026-12-28)

**PL**
- `leafmod przejazdy`: raport przejazdów z logów ekranu baterii (`narzedzia/przejazdy.py`), lista uruchomień i osobna strona na każdą jazdę i ładowanie, bez śmieci z pustych/nieważnych ramek; wykresy zużycia względem prędkości i udziału ogrzewania: dystans, energia z GID, napęd i odzysk z `0x260`, ogrzewanie i reszta, 12 V, ładowania; HTML z wykresami i CSV. Opis: `docs/pl/przejazdy.md`.

**EN**
- `leafmod przejazdy`: trip report from the battery screen logs (HTML with charts, CSV).

## 0.6.19 (2026-12-25)

**PL**
- Akumulator 12 V: druga karta ekranu baterii („12 V”) – napięcie z ramki `0x625` (bajt 2, 1/16 V), stan ładowania z DC-DC (READY z `0x50a`), napięcie przed READY i szczyt ładowania, wykres od startu, słupki z ostatnich startów (`WB12V.TXT`). Logika w `zrodla/aku12.h`, sprawdzana na PC na zapisie sondy (`narzedzia/aku12_test.c`).
- Ostrzeżenia 12 V (słaby/rozładowany przed READY, DC-DC nie ładuje, za niskie w READY, przepięcie) na pasku `wbalert.dll`, także bez HA; progi w `leafmod-dane/wb12v.cfg` (wzór `zasoby/wb12v.cfg.przyklad`).
- `leaf_alerty` 1.1.0: dane 12 V w zapytaniu auta (`a=`), encje `sensor.leaf_12v_*`, zdarzenia `leaf_12v_start`/`leaf_12v_alarm`, przykładowe automatyzacje. Auto ze starą integracją przechodzi na zapytania bez `a=`.

**EN**
- 12 V battery: second battery screen tab (“12 V”) – voltage from frame `0x625` (byte 2, 1/16 V), DC-DC charging state (READY from `0x50a`), voltage before READY and peak, chart since start, recent starts (`WB12V.TXT`).
- 12 V warnings on the `wbalert.dll` bar, also without HA; thresholds in `leafmod-dane/wb12v.cfg`.
- `leaf_alerty` 1.1.0: 12 V data in the car's request (`a=`), `sensor.leaf_12v_*` entities, `leaf_12v_start`/`leaf_12v_alarm` events.

## 0.6.18 (2026-12-25)

**PL**
- Lista zestawów map pokazuje datę obrazu mapy, gdy mapę zbudowano poza kreatorem (np. ręcznie przez osm2clarion).
- Polskie nazwy kategorii POI także w pliku Polski REFER001/ICADM021.DAT (ma własną kopię słownika POI).

**EN**
- Polish POI category names also in Poland's own REFER001/ICADM021.DAT, which carries its own copy of the POI dictionary.

## 0.6.17 (2026-12-25)

**PL**
- Polskie nazwy kategorii POI (łatka „poi_nazwy”, domyślnie włączona): 63 kategorie i 25 rodzajów kuchni we włoskiej ramce słownika POI (REFER001/ICADM001.DAT i plik Polski ICADM021.DAT) po polsku; struktura ramki rozpisana w `narzedzia/icadm_pl.py` (przepisanie bez zmian daje plik bajt w bajt).
- Kategorie POI: poprawione kody według słownika karty (1 warsztat, 55 salon samochodowy, 43 dealer Nissana, 20 sklepy - tu Action/Pepco), nowe: dealerzy Nissana (domyślnie), stadiony, biblioteki, księgarnie, domy kultury.

**EN**
- Polish POI category names (patch "poi_nazwy", on by default): 63 categories and 25 cuisines in the Italian frame of the POI dictionary (REFER001/ICADM001.DAT) in Polish.
- POI categories: codes fixed after the card's dictionary; new: Nissan dealers, stadiums, libraries, bookshops, community centres.

## 0.6.16 (2026-12-25)

**PL**
- Wyszukiwarka POI z wybranych kategorii (łatka „poi”): lista ok. 50 kategorii w `zasoby/poi/kategorie.toml` (kody fabrycznej karty EU 2011, warunki OSM), wybór w kreatorze, w trybie zaawansowanym własny plik. `narzedzia/poi.py` wyciąga POI z OSM, `build_point.py` osm2clarion robi z nich POINT kraju na plikach roboczych zestawu map, leafmod wpisuje go do obrazu karty. Nowe w stosunku do osm2clarion: Żabka i sklepy osiedlowe, Action/Pepco, P+R, metro, przychodnie, warsztaty, salony, urzędy, kościoły, zabytki i inne.

**EN**
- POI search from picked categories (patch "poi"): about 50 categories in `zasoby/poi/kategorie.toml`, chosen in the wizard, or your own file. `narzedzia/poi.py` extracts them from OSM, osm2clarion's `build_point.py` writes the country's POINT file on the map set's work files, leafmod puts it on the card image.

## 0.6.15 (2026-12-25)

**PL**
- Budowa mapy całej Polski: nowy osm2clarion przebudowuje drzewo obszarów ([addr.tree]) i odmawia budowy bez kroku „ev”, który na kartach .181 się nie udaje (COORD001). Zapasowy profil bez ev usuwa teraz też [addr.tree] i wznawia budowę od kroku „icode” (adresy na fabrycznym podziale na gminy, ulice z OSM).

**EN**
- Whole-Poland map build: current osm2clarion rewrites the area tree ([addr.tree]) and refuses to build without the "ev" step, which fails on .181 cards (COORD001). The fallback profile without ev now drops [addr.tree] too and resumes from the "icode" step.

## 0.6.14 (2026-12-25)

**PL**
- Lektor bez żartów: 19 komunikatów z OSM2Leaf `voice-pl.tsv` z dopiskami („Kontrol zet na drodze”, „Nul pojnter”, „kernel panik”…) ma w `zasoby/teksty/lektor-poprawki.tsv` zwykłą treść. Wersje z żartami są w `lektor-zarty.tsv` (`lektor.py nagraj … --teksty`). Piper w kreatorze też czyta teksty z poprawkami.

**EN**
- Voice without jokes: 19 prompts of OSM2Leaf `voice-pl.tsv` that carry jokes get plain text in `zasoby/teksty/lektor-poprawki.tsv`; the joke versions live in `lektor-zarty.tsv`. Piper in the wizard reads the corrected texts too.

## 0.6.13 (2026-12-25)

**PL**
- Lektor: przed kodowaniem na kartę klipy przechodzą przez filtr dolnoprzepustowy 5 kHz (`lektor.py pasmo`). Głos Gemini ma bardzo głośne „s/ś/sz” w paśmie 8-11 kHz, którego radio nie odtwarza; ADPCM gubił się na nich i w aucie słychać było stuknięcia i szum na początku słów (nagranie z auta: początek „skręć w lewo/prawo”).

**EN**
- Voice: clips go through a 5 kHz low-pass filter before they are encoded for the card (`lektor.py pasmo`). The Gemini voice has very loud sibilants at 8-11 kHz, which the unit does not play; ADPCM lost track on them and the car played clicks and hiss at the start of words.

## 0.6.12 (2026-12-25)

**PL**
- Fotoradary tylko z CANARD (łatka w kreatorze, domyślnie wyłączona): w kafelkach mapy nad Polską radary z OSM zastępuje lista urządzeń CANARD (GITD), `narzedzia/radary.py`. Na karcie z mapą „polska”: w 10 km od Rudawy z 11 miejsc zostają 3, które są w CANARD. Typy urządzeń (odcinkowe 3/4, czerwone światło 1) jak w fabrycznych danych EU, niesprawdzone w aucie.

**EN**
- Speed cameras from CANARD only (wizard patch, off by default): in the map tiles over Poland the OSM cameras are replaced with the CANARD (GITD) device list, `narzedzia/radary.py`. Device types (average-speed 3/4, red light 1) as in the factory EU data, not yet checked in the car.

## 0.6.11 (2026-12-25)

**PL**
- Znacznik auta: czarny Leaf ZE0 (własny rysunek: duże reflektory na błotnikach, klapka gniazda ładowania, przeszklenie, pionowe lampy tylne, jasny obrys widoczny na ciemnej mapie), dopasowany do miejsca strzałek na karcie (`narzedzia/znacznik`). Dawny zielony do wyboru w kreatorze.

**EN**
- Car marker: a black Leaf ZE0 (own drawing: big headlamps on the wings, charge-port lid, glasshouse, upright tail lamps, a light outline that shows on a dark map), fitted to the room of the arrows on the card (`narzedzia/znacznik`). The earlier green one can be chosen in the wizard.

## 0.6.10 (2026-12-25)

**PL**
- Sonda OBD pokazuje na ekranie bieżący krok i ostatnie wiersze logu („Zamknij” chowa ekran, sonda biegnie dalej).

**EN**
- The OBD probe shows the current step and the last log lines on screen (“Zamknij” hides the screen, the probe keeps running).

## 0.6.9 (2026-12-25)

**PL**
- Nowa funkcja przycisku: sonda adaptera OBD przez Bluetooth (wyszukiwanie, parowanie z listą PIN-ów, łącze DUN `COM8:`, komendy ELM327). Do testu, czy radio obsłuży adapter obok telefonu.

**EN**
- New button function: Bluetooth OBD adapter probe (search, pairing with a list of PINs, DUN link `COM8:`, ELM327 commands). A test of whether the radio can use an adapter alongside the phone.

## 0.6.8 (2026-12-24)

**PL**
- Ekran baterii: przycisk „Zamknij” w tym samym miejscu co na ekranie ładowarek (dotyk), a przyciski radia (MAPA, MENU, TEL i inne) chowają ekran.
- Kreator: łatka „Stan baterii jako ekran domyślny”: ekran baterii od razu po uruchomieniu zamiast mapy (startuje z karty jako `WBBAT.DLL`; przycisk z ekranem baterii przełącza tę samą kopię).

**EN**
- Battery screen: a “Zamknij” (close) button in the same place as on the chargers screen (touch), and the radio buttons (MAP, MENU, TEL and others) hide the screen.
- Wizard: patch “Battery status as the default screen”: the battery screen right after start instead of the map (starts from the card as `WBBAT.DLL`; the battery screen button toggles the same copy).

## 0.6.7 (2026-12-24)

**PL**
- Ekran baterii: nowy dół z trzema paskami (napęd / dostępna moc, odzysk / dostępny odzysk, klimatyzacja / 7 kW) i energia od startu z pozycją „inne niż jazda”. Dostępna moc i dostępny odzysk to bajty 0 i 1 ramki `0x260` w kW wprost (tak jak dla zegarów); moc napędu z bajtów 2–3 tak samo jak w fabrycznym `Vehicle.exe` (`(b2<<4)|(b3>>4)`, zero przy 400), skala nadal z jednej jazdy. Szybki log `WBFAST.TXT` do kalibracji.

**EN**
- Battery screen: new bottom part with three bars (drive / available power, regeneration / available regeneration, climate / 7 kW) and energy since start with “other than driving”. Available power and available regeneration are bytes 0 and 1 of frame `0x260`, in kW directly (as for the cluster); drive power from bytes 2–3 as in the factory `Vehicle.exe` (`(b2<<4)|(b3>>4)`, zero at 400), the scale still from one drive. Fast log `WBFAST.TXT` for calibration.

## 0.6.6 (2026-12-24)

**PL**
- Łatka „Ładowarki w pobliżu zamiast fabrycznego wyszukiwania”: Cel > Stacja ładowania i menu ZE > Stacje w pobliżu otwierają ekran ładowarek (zdarzenia `SK_SCT_CHARGING_STATION_CLICK`, `SK_SCT_CHARGE_SPOT_SHOW_CLICK`, sprawdzone w emulatorze). Program startuje z karty (`wb_start.dll` ładuje `wblad.dll`), przycisk nie jest potrzebny; jeśli jest, przełącza ten sam ekran.
- Stan na żywo przez modem TCU i HTTPS (BearSSL 0.6 w programie na karcie, 16 certyfikatów głównych): EIPA (najbliższe bazy z wolnym punktem) i Elocity (stan portów), co 3 minuty przy otwartym ekranie; szczegóły stacji EIPA po dotknięciu (wolne i zajęte punkty, ceny teraz). TLS sprawdzony w emulatorze (klient i serwer w radiu, pełne uzgodnienie 0,9 s); z prawdziwymi serwerami sprawdza go `test_tls` na PC, połączenie przez modem tylko w aucie.
- Połączenia: osobny log `WBLAD.NET` zapisywany od razu (każdy etap: modem, DNS, połączenie, TLS), połączenie TCP z limitem 20 s, zapamiętane adresy DNS, w nagłówku „modem nie odpowiada” po 90 s (w pierwszym teście w aucie wątek sieci utknął po „modem: jest połączenie”).
- TLS układa łańcuch certyfikatów sam (api.elo.city wysyła certyfikat główny przed pośrednim, a BearSSL wymaga kolejności: wcześniej błąd 55, DN_MISMATCH).
- Katalog `WBLAD.BIN` w wersji 3 (id bazy EIPA). `narzedzia/ladowarki.py klucz`: klucz API portalu Elocity na kartę (`WBLAD.KEY`). `zrodla/test_tls.c`: ten sam kod TLS na PC. `mkpe.py` przyjmuje biblioteki `.a`.

**EN**
- Patch “Chargers nearby instead of the factory search”: Destination > Charging Station and ZE menu > Nearby Stations open the chargers screen (events `SK_SCT_CHARGING_STATION_CLICK`, `SK_SCT_CHARGE_SPOT_SHOW_CLICK`, checked in the emulator). The program starts from the card (`wb_start.dll` loads `wblad.dll`), no button needed; a button with this function toggles the same screen.
- Live status over the TCU modem and HTTPS (BearSSL 0.6 in the card program, 16 root certificates): EIPA (nearest pools with a free point) and Elocity (port states), every 3 minutes while the screen is open; EIPA station details when touched (free and occupied points, current prices). TLS checked in the emulator (client and server on the unit, full handshake 0.9 s); `test_tls` checks it against the real servers on a PC, the modem connection only in the car.
- Connections: separate log `WBLAD.NET` written at once (each step: modem, DNS, connect, TLS), TCP connect with a 20 s limit, cached DNS addresses, “modem nie odpowiada” (modem not answering) in the header after 90 s (in the first car test the network thread got stuck after “modem: jest połączenie”).
- TLS orders the certificate chain itself (api.elo.city sends the root before the intermediate and BearSSL needs the order: previously error 55, DN_MISMATCH).
- Catalogue `WBLAD.BIN` version 3 (EIPA pool id). `narzedzia/ladowarki.py klucz`: the Elocity portal API key to the card (`WBLAD.KEY`). `zrodla/test_tls.c`: the same TLS code on a PC. `mkpe.py` accepts `.a` libraries.

## 0.6.5 (2026-12-24)

**PL**
- Ekran ładowarek obsługuje dotyk (tylko gdy jest otwarty; okno AUIAPP Navi): przełączniki złączy na dole (CHAdeMO, CCS, AC, kabel T1, kabel T2; zapamiętane w `WBLAD.CFG`), dotknięcie stacji otwiera szczegóły (odległość, operator, adres, złącza z mocą, liczba punktów, terminal, ceny), „Zamknij” i „Wróć”.
- Ceny AC i DC w katalogu (format `WBLAD.BIN` w wersji 2): z cenników EIPA i Elocity z dnia pobrania; na liście przy stacji, w szczegółach z datą. Szczegóły stacji EIPA pobrane przed 0.6.5 nie mają cen, więc kreator pobierze je raz jeszcze (kilka minut).

**EN**
- The chargers screen takes touch (only while it is open; Navi's AUIAPP window): connector switches at the bottom (CHAdeMO, CCS, AC, T1 cable, T2 cable; saved in `WBLAD.CFG`), touching a station opens its details (distance, operator, address, connectors with power, number of points, terminal, prices), “Zamknij” (close) and “Wróć” (back).
- AC and DC prices in the catalogue (`WBLAD.BIN` format version 2): from the EIPA and Elocity price lists on the download day; shown in the list and, with the date, in the details. EIPA station details downloaded before 0.6.5 have no prices, so the wizard downloads them once more (a few minutes).

## 0.6.4 (2026-12-24)

**PL**
- Nowa funkcja przycisku „Ładowarki w pobliżu”: 7 najbliższych stacji z odległością, kierunkiem, operatorem, adresem i złączami z mocą, bez Home Assistanta i bez internetu. Pozycja z GPS nawigacji (`OBJ_GpsInfo_read` z OBJDLL), katalog stacji na karcie (`WBLAD.BIN`) z EIPA (lista baz z mapy EIPA i ich szczegóły) i Elocity (także stacje, których w EIPA nie ma). Kreator pobiera dane raz dziennie (`narzedzia/ladowarki.py`), pyta o złącza (domyślnie CHAdeMO, AC z gniazdem Type 2, AC z kablem Type 1). Sprawdzone w emulatorze na pełnym katalogu (6092 stacje, wczytanie 0,12 s, wyszukanie i rysowanie 0,02 s), do potwierdzenia w aucie.
- Ekran baterii: przycisk ekranu ładowarek go chowa (oba używają płaszczyzny P5) i działa także wtedy, gdy ekran ładowarek podmienił już slot EventHandler.

**EN**
- New button function “Chargers nearby”: the 7 nearest stations with distance, direction, operator, address and connectors with power, without Home Assistant and without internet. Position from the navigation GPS (`OBJ_GpsInfo_read` in OBJDLL), station catalogue on the card (`WBLAD.BIN`) from EIPA (the pool list of the EIPA map and pool details) and Elocity (including stations missing from EIPA). The wizard downloads the data once a day (`narzedzia/ladowarki.py`) and asks for connectors (default CHAdeMO, AC with a Type 2 socket, AC with a Type 1 cable). Checked in the emulator with the full catalogue (6092 stations, load 0.12 s, search and draw 0.02 s), to be confirmed in the car.
- Battery screen: the chargers screen button hides it (both use plane P5), and it also works when the chargers screen has already taken the EventHandler slot.

## 0.6.3 (2026-12-24)

**PL**
- Łatka „Zegar z GPS bez błędu 2007”: odbiornik GPS podaje datę 1024 tygodnie wstecz, więc radio miało rok 2007 (nie działają timery ładowania i klimatyzacji). Sterownik `wbczas.dll` z karty poprawia datę, zanim navdrv ustawi zegar - tylko w RAM, flash radia bez zmian. Sprawdzone w emulatorze z cofniętym GPS, do potwierdzenia w aucie. Autostart z karty ładuje teraz `wb_start.dll` (zegar + alerty, alerty jako `wbalert.dll`).
- Wybór lektora w kreatorze: Piper (gosia) albo paczka z `~/leaf/lektory`; niepełną paczkę kreator uzupełnia Piperem. `narzedzia/lektor.py`: silniki Piper, Gemini (Cloud TTS i Gemini API), Amazon Polly (Jacek, Jan, Ewa, Maja, Ola) i własne wtyczki; próbki, nagrywanie z kontrolą długości, import własnych nagrań, sprawdzanie, odsłuch. Dokumentacja: docs/pl/lektor.md.
- Z polską skórką rodzaje miejsc ciekawych są po polsku (było po włosku: „BAR E PUB”, „SALONE DA TÈ”,
  kuchnie restauracji): `narzedzia/poi_nazwy.py` przepisuje ramkę włoską w `REFER001/ICADM001.DAT`.
  Polskie litery, gdy czcionka karty je ma (karta z profilem PL), inaczej bez ogonków.
- Pozycja menu „Miejsca ciekawe” (Cel i nagłówek listy) nazywa się „POI”.
- `narzedzia/glos_odsluch.py`: komunikaty lektora do odsłuchu w przeglądarce (PL i EN), synteza tylko zmienionych klipów.
- `narzedzia/glos_porownanie.py`: jeden komunikat we wszystkich polskich głosach Pipera i kilku ustawieniach, surowo i „jak w radiu”.
- `narzedzia/glos_chatterbox.py`: to samo porównanie z Chatterbox Multilingual (GPU), z opcjonalnym klonowaniem głosu z próbki.
- `narzedzia/glos_gemini.py` (porównanie stylów Gemini TTS) i `narzedzia/lektor_gemini.py` (cały lektor z Gemini TTS przez Cloud Text-to-Speech, kontrola długości, `--zastosuj` dla kreatora). `zasoby/teksty/lektor-poprawki.tsv`: „Fotoradar.” zamiast żartu.

**EN**
- Patch "GPS clock without the 2007 bug": the GPS receiver reports a date 1024 weeks back, so the unit thought it was 2007 (charge and climate timers fail). The card driver `wbczas.dll` fixes the date before navdrv sets the clock - RAM only, unit flash unchanged. Checked in the emulator with a rolled-back GPS, to be confirmed in the car. The card autostart now loads `wb_start.dll` (clock + alerts, alerts as `wbalert.dll`).
- Voice choice in the wizard: Piper (gosia) or a pack from `~/leaf/lektory`; an incomplete pack is filled with Piper. `narzedzia/lektor.py`: Piper, Gemini (Cloud TTS and Gemini API), Amazon Polly (Jacek, Jan, Ewa, Maja, Ola) and own engine plugins; samples, recording with a length check, importing own recordings, checking, listening. Docs: docs/en/voice.md.
- With a Polish skin the points-of-interest categories are in Polish (they were Italian: “BAR E PUB”,
  “SALONE DA TÈ”, restaurant cuisines): `narzedzia/poi_nazwy.py` rewrites the Italian frame in
  `REFER001/ICADM001.DAT`. Polish letters when the card font has them (a card built with the PL
  profile), plain letters otherwise.
- The menu item “Miejsca ciekawe” (Destination and the list header) is called “POI”.
- `narzedzia/glos_odsluch.py`: voice prompts to listen to in the browser (PL and EN), speaking only changed clips.
- `narzedzia/glos_porownanie.py`: one prompt in every Polish Piper voice and several settings, raw and “as on the radio”.
- `narzedzia/glos_chatterbox.py`: the same comparison with Chatterbox Multilingual (GPU), optionally cloning a voice from a sample.
- `narzedzia/glos_gemini.py` (Gemini TTS style comparison) and `narzedzia/lektor_gemini.py` (the whole voice from Gemini TTS via Cloud Text-to-Speech, length check, `--zastosuj` for the wizard). `zasoby/teksty/lektor-poprawki.tsv`: “Fotoradar.” instead of the joke.

## 0.6.2 (2026-12-24)

**PL**
- Alerty grzeczniej korzystają z modemu, który dzielą z CARWINGS (Telema.exe tworzy wpis RAS i sam
  się łączy): nie dzwonią przez `grzecznosc` s (domyślnie 120) po zobaczeniu cudzego połączenia,
  odstępy mają losowe przesunięcie ±15%, po błędzie połączenia odstęp rośnie (do 30 min), pierwsze
  zapytanie po 90 s, a przy braku wpisu RAS log pokazuje urządzenia i połączenia RAS.
- Kopiowanie obrazu karty pokazuje postęp co 0,1% w jednej linii, z MB/s i czasem do końca.

**EN**
- The alerts use the modem they share with CARWINGS more politely (Telema.exe creates the RAS entry and
  dials by itself): no dialling for `grzecznosc` s (default 120) after seeing a foreign connection, a
  random ±15% offset on the interval, a growing interval after dial errors (up to 30 min), the first
  request after 90 s, and the RAS devices and connections in the log when the RAS entry is missing.
- Copying the card image shows progress every 0.1% on one line, with MB/s and the time left.

## 0.6.1 (2026-12-24)

**PL**
- Ekran baterii znika, gdy nawigacja pokazuje obraz z kamery cofania (zdarzenia
  `CAMERA_CC_ITR_VIDEO_SCREEN_ON/OFF_REAR`), i wraca po zakończeniu cofania. Do potwierdzenia w aucie.
- Samoblokada: czeka, aż karta będzie gotowa, zanim sprawdzi hasło (zablokowana karta nie jest już
  brana za kartę bez hasła), i po 8 s sama naciska fabryczne „Yes” aktualizacji, więc radio wychodzi
  z trybu aktualizacji bez drugiego restartu.
- Odblokowanie z menu na X210ECNI.181 z samoblokadą ustawia żądanie aktualizacji (`wbveup.dll`): po
  włożeniu karty z powrotem radio samo ją blokuje. Nowe teksty okienek odblokowania.

**EN**
- The battery screen disappears while the navigation unit shows the reversing camera
  (`CAMERA_CC_ITR_VIDEO_SCREEN_ON/OFF_REAR` events) and comes back afterwards. To be confirmed in a car.
- Self-lock: waits until the card is ready before checking its password (a locked card is no longer
  taken for one without a password) and presses the factory update “Yes” after 8 s, so the unit leaves
  update mode without a second restart.
- Unlocking from the menu on X210ECNI.181 with the self-lock sets the update request (`wbveup.dll`): when
  the card goes back in, the unit locks it by itself. New texts for the unlock dialogs.

## 0.6.0 (2026-12-23)

**PL**
- Łatki szukają swoich miejsc w kodzie karty same (`narzedzia/adresy.py`, wzorce z karty .181),
  zamiast używać stałych adresów X210ECNI.181.
- Kreator sprawdza kartę źródłową i ocenia każdą łatkę i przycisk: ✓ działa, ? może działać
  (pyta o zgodę i zapisuje ją w planie razem z wersją karty), ✗ nie da się (pomija z podaniem
  powodu), = już jest.
- Numery zdarzeń dla programów pod przyciskami czytane z tablicy nazw zdarzeń ScreenStateCC.
- Repozytorium bez plików Nissana i Clariona: skórki jako różnice względem fabrycznej skórki
  z karty, wzorce kodu jako skróty SHA-256 z krótkimi kotwicami.
- leafmod w forku OSM2Leaf, dokumentacja po polsku i angielsku, opis internetu z modemu TCU, zrzuty ekranu.
- Paczka do pobrania z `uruchom.cmd` (start z Windows przez WSL) i `zrodla/budowa.sh` (powtarzalna kompilacja programów).
- Na .181 obraz bajt w bajt taki jak z 0.5.3 (poza godziną w katalogu FAT i plikami parametrów).

**EN**
- Patches find their own locations in the card's code (`narzedzia/adresy.py`, patterns taken from a
  .181 card) instead of fixed X210ECNI.181 addresses.
- The wizard checks the source card and rates every patch and button: ✓ works, ? may work (asks for
  consent and stores it in the plan together with the card version), ✗ impossible (skipped, with the
  reason), = already there.
- Event numbers for button programs are read from ScreenStateCC's event name table.
- Download package with `uruchom.cmd` (start from Windows through WSL) and `zrodla/budowa.sh` (reproducible build of the card programs).
- No Nissan or Clarion files in the repository: skins as differences against the factory skin read from
  the user's card, code patterns as SHA-256 digests with short anchors.
- leafmod lives in a fork of OSM2Leaf; documentation in Polish and English, notes on internet from the TCU modem, screenshots.
- On .181 the image is byte-identical to 0.5.3 (apart from FAT timestamps and parameter files).

## 0.5.3 (2026-12-23)

- **DOOM** pod przyciskiem / DOOM on a button (doomgeneric, touch control, exit back to the map).
- Animacja startowa „Leaf z boku” / “Leaf side view” boot animation.

## 0.5.2 (2026-12-22)

- **Alerty z Home Assistanta** / **Home Assistant alerts**: autostart, modem TCU, ChaCha20-Poly1305,
  HA integration `leaf_alerty`.

## 0.5.1 (2026-12-22)

- **Samoblokada karty** w obrazie B (tryb aktualizacji) / card **self-lock** in image B (update mode).
- **Odblokowanie karty z menu** z polskimi i angielskimi tekstami / **unlock from the settings menu**
  with Polish and English texts.
- Plany z 0.5.0 (samoblokada pod przyciskiem, która nie mogła działać) poprawiane same /
  0.5.0 plans (self-lock on a button, which could not work) are migrated automatically.

## 0.4.0 (2026-12-21)

- Asystent głosowy telefonu (AT+BVRA), menu serwisowe jednym przyciskiem, sonda modemu TCU /
  phone voice assistant (AT+BVRA), one-button service menu, TCU modem probe.
- Skórki oliwkowa i grafitowa / olive and graphite skins.

## 0.1–0.3 (2026-12)

- Kreator: zestawy map OSM (osm2clarion), przyciski (ekran baterii, kanał CARWINGS), łatki OSM2Leaf
  (ekran zgody, lektor, ikony, stacje, znacznik, polskie menu), animacje, nagrywanie karty z WSL /
  Wizard: OSM map sets (osm2clarion), buttons (battery screen, CARWINGS channel), OSM2Leaf patches
  (consent screen, voice, icons, stations, marker, Polish menus), animations, writing the card from WSL.
