# Home Assistant: integracja Leafmod

[English](../en/home-assistant.md) · [← README](../../README.md)

Jedna integracja HA zbiera wszystko, czego karta leafmod potrzebuje po stronie domu:

- **alerty w nawigacji** i dane **akumulatora 12 V** z zapytań auta ([alerty](alerty-ha.md), [12 V](akumulator-12v.md)),
- **kanały OpenCARWINGS**: dom, brama, nagrzej, pogoda (dom i tu), ładowarki w pobliżu,
- **logi z karty** wysłane z auta ekranem „Wyślij logi do HA”, z raportem przejazdów
  ([przejazdy](przejazdy.md)) i panelem **Leafmod** w pasku bocznym.

Zastępuje dawne `leaf_alerty`, `leaf_kanaly` i aplikację AppDaemona `leaf_kanaly`. Działa bez
AppDaemona i bez YAML-a: wszystko ustawia się w interfejsie HA.

## 1. Instalacja

**HACS**: HACS > Integracje > menu ⋮ > Własne repozytoria > adres tego repozytorium
(`https://github.com/wbielak-stack/OSM2Leaf`), kategoria „Integracja”. Potem zainstaluj **Leafmod**.

**Ręcznie**: skopiuj katalog `custom_components/leafmod` z repozytorium do `config/custom_components/`.

Po instalacji trzeba zrestartować Home Assistanta. Potem: **Ustawienia > Urządzenia i usługi >
Dodaj integrację > Leafmod**.

Pierwszy krok pyta o dwie rzeczy (puste pola = HA wylosuje nowe):

| Pole | Do czego |
|---|---|
| Klucz | 64 znaki hex, ten sam co w `~/leaf/leafmod-dane/alerty.json` na komputerze z leafmodem; szyfruje alerty i logi |
| Token kanałów | część adresu kanałów w OpenCARWINGS: `http(s)://TWÓJ_HA/api/leafmod/k/TOKEN/NAZWA` |

Klucz i token można później podejrzeć i zmienić w opcjach integracji (**Konfiguruj**). Zmiana klucza
wymaga przebudowania karty, zmiana tokenu - nowych adresów w OpenCARWINGS.

## 2. Przejście ze starych integracji

Jeśli działają jeszcze `leaf_alerty` i `leaf_kanaly`:

1. Zainstaluj Leafmod, **nie usuwając** na razie starych integracji. Zrestartuj HA.
2. Dodaj integrację Leafmod. Formularz pokaże przełącznik **Przejmij klucz i token ze starych
   integracji** - zostaw włączony. Karta i adresy kanałów w OpenCARWINGS zostają bez zmian.
3. Usuń `custom_components/leaf_alerty`, `custom_components/leaf_kanaly` i ich wpisy w YAML
   (`leaf_alerty:` z kluczem, `leaf_kanaly:` z tokenem). Wyłącz aplikację AppDaemona `leaf_kanaly`
   (usuń jej wpis z `apps.yaml` / `leaf_kanaly.yaml`).
4. Zrestartuj HA.

Co zostaje takie samo:
- encje `sensor.leaf_12v_*`, `sensor.leaf_alerty_*`, `button.leaf_testowy_alert` (Leafmod
  przejmuje ich identyfikatory i stan alertów),
- zdarzenia `leaf_alert_pokazany`, `leaf_12v_start`, `leaf_12v_alarm`,
- adresy `/api/leaf_alerty/p` i `/api/leaf_kanaly/TOKEN/KANAŁ` (karty i OCW sprzed 0.7 działają dalej),
- usługi `leaf_alerty.wyslij` i `leaf_alerty.usun`, dopóki w opcjach jest włączona **zgodność**
  (włącza się sama przy przejęciu). Nowe nazwy: `leafmod.wyslij_alert`, `leafmod.usun_alert`.

Skrypty `leaf_brama` i `leaf_nagrzej_dom` z pakietu `leaf.yaml` mogą zostać: kanały wołają je tak jak
dawniej, jeśli są wpisane w ustawieniach (poniżej).

## 3. Kanały OpenCARWINGS

Opcje integracji > **Ustawienia kanałów**: słownik YAML o tym samym układzie co dawny
`leaf_kanaly.yaml` AppDaemona (bez `module`, `class`, `log_level`). Kanał bez swojej sekcji
pokazuje w aucie slajd z informacją, czego brakuje.

```yaml
dom:
  grid_status: sensor.solax_grid_status   # stan sieci falownika
  grid_ok: OnGrid                          # wartość = sieć jest
  lte_backup: binary_sensor.lte_failover_active
  soc: sensor.magazyn_soc
  endur: sensor.autonomia_h               # opcjonalnie
  pv: sensor.pv_moc
  house: sensor.dom_moc
  house_eps: sensor.eps_moc               # przy braku sieci
  klima: sensor.klima_moc
temperatury:                              # lewa kolumna 5 pierwszych, prawa reszta
  - {name: ZEWN, temp: sensor.temperatura_zewn, zewn: true}
  - {name: SALON, temp: sensor.salon_temp, climate: climate.salon}
brama:
  encja: script.brama_impuls              # albo button.*, switch.*; dawne `script:` też działa
  czujnik: binary_sensor.brama            # on/open = otwarta
  promien_m: 500
  odstep_s: 45
  ruch_s: 30
nagrzej:
  nastawa: 23
  minuty: 120
  tryb: input_select.tryb_ogrzewania      # opcjonalnie: wartość tryb_grzanie = grzanie, inna = chłodzenie
  tryb_grzanie: grzanie
  # script: script.leaf_nagrzej_dom       # własny skrypt; bez niego integracja sama ustawia
  pokoje:                                 # klimatyzacje i po czasie przywraca poprzedni stan
    - {name: SALON, temp: sensor.salon_temp, climate: climate.salon}
pogoda:
  stacja: {t: sensor.stacja_temp, odczuwalna: sensor.stacja_odczuwalna, rosa: sensor.stacja_rosa,
           wilgotnosc: sensor.stacja_wilgotnosc, cisnienie: sensor.stacja_cisnienie, opad_h: sensor.stacja_opad_h}
ladowarki:
  promien_km: 15
  maks: 4
  budzet_s: 7
  przelaczniki: {CHADEMO: input_boolean.leaf_lad_chademo, AC: input_boolean.leaf_lad_ac, CCS: input_boolean.leaf_lad_ccs}
  domyslnie: [CHADEMO]
```

Adresy w OpenCARWINGS (kanały własne): `https://TWÓJ_HA/api/leafmod/k/TOKEN/dom` (i tak samo
`brama`, `nagrzej`, `pogoda_dom`, `pogoda_tu`, `ladowarki`, `test`). Kanał `test` działa bez
ustawień. W przeglądarce ten sam adres (GET) pokazuje odpowiedź kanału bez lokalizacji auta.

Dom (pozycja do pogody, odległości bramy i ładowarek) to lokalizacja z **Ustawienia > System >
Ogólne**. Pogoda: Open-Meteo i radar RainViewer, ładowarki: Elocity i EIPA (bez kluczy). Trend
ciśnienia ze stacji domowej bierze historię z recordera.

## 4. Logi z auta

Łatka kreatora **Wyślij logi do HA** (wymaga ustawień alertów w `alerty.json`) dodaje w menu radia
**Informacje > LeafMod > Wyślij logi do HA** (w miejscu nieczynnego w Polsce „Informacje o ruchu >
Pogoda”; tytuł i przycisk menu nazywają się „LeafMod”).

![menu Informacje > LeafMod](../img/menu-leafmod.png)

![ekran Wyślij logi do HA](../img/logi-ekran.png) ![wysyłanie](../img/logi-wysylanie.png)

Ekran pokazuje, ile każdego logu z karty (`WB_CAN.TXT`, `WBFAST.TXT`, `wba.log`, `WBLAD.LOG`…) nie
ma jeszcze w HA. **Wyślij**:

1. przejmuje modem TCU: używa istniejącego połączenia albo dzwoni sam - wpisem RAS CARWINGS, a gdy go
   nie ma („brak wpisu RAS” w logach alertów), własnym tymczasowym wpisem `WBLOGI` na modemie (usuwa
   go po wysyłce); nie czeka odstępu grzeczności alertów i ponawia przy zajętym modemie;
2. wysyła kawałki po 48 KB (kompresja LZ4, zwykle 2,5-3×), szyfrowane tym samym kluczem co alerty,
   przez jedno połączenie HTTP; pasek pokazuje postęp, prędkość i pozostały czas;
3. na koniec mówi HA, że skończył - HA przelicza raport przejazdów.

Przerwana wysyłka (koniec zasięgu, wyłączone auto, „Przerwij”) wznawia się od miejsca, które HA już
ma. „Zamknij” chowa ekran, wysyłka idzie dalej w tle. Pierwsza wysyłka obejmuje całe logi (kilka MB, po kompresji
mniej więcej 40%; modem TCU to 2G, więc to może potrwać kilkanaście minut), następne tylko to, co przybyło
(po jeździe zwykle kilkaset KB).

Auto wysyła logi na **ten sam adres co alerty** (POST zamiast GET), więc reguła HTTP w Cloudflare z
[alertów](alerty-ha.md#2-droga-z-auta-do-ha-zwykły-http) wystarcza. Inny adres: `"logi": "/api/leafmod/l"`
w `alerty.json`.

W HA:
- pliki leżą w `config/leafmod/logi/` (kolejne „generacje” pliku - gdy program na karcie obetnie swój
  log - są doklejane na końcu), raport w `config/leafmod/raport/`;
- panel **Leafmod**: zakładki Przejazdy (raport z wykresami, każda jazda i ładowanie osobno), Logi z auta
  (rozmiary, końcówka pliku, pobieranie), Wysyłki, Alerty i 12 V;
- sensory: `sensor.leaf_logi_ostatnia_wysylka`, `sensor.leaf_logi_w_ha`, `sensor.leaf_ostatnia_jazda_dystans`,
  `…_energia`, `…_zuzycie` (kWh/100 km), `sensor.leaf_ostatnie_ladowanie_energia`, `sensor.leaf_soh_baterii`;
- zdarzenie `leafmod_logi_odebrane` (`bajtow`, `pliki`, `przerwana`), przycisk **Leaf przelicz przejazdy**
  i usługa `leafmod.analizuj_logi` (np. po zmianie Wh na GID w opcjach).

Limit wielkości jednego pliku w HA (domyślnie 200 MB) jest w opcjach.

Log programu w radiu: `WBLOGI.LOG` na karcie (bez klucza), stan wysłanych: `WBLOGI.STN`.

## 5. Automatyzacje

`leafmod/ha/packages/leafmod.yaml.przyklad`: powiadomienie o ostrzeżeniu 12 V, o słabnącym akumulatorze
i o odebranych logach.
