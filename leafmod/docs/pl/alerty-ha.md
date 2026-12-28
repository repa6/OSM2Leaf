# Alerty z Home Assistanta

[English](../en/ha-alerts.md) · [← README](../../README.md)

Radio po starcie co kilka minut pyta Home Assistanta przez **modem TCU** auta. Nowy alert pokazuje
raz, jako pasek u góry ekranu, bez zasłaniania nawigacji: na przykład burzę, otwarte drzwi garażu
albo koniec ładowania w domu.

- Kolor paska według wagi: **info** cyjan, **uwaga** bursztyn, **alarm** czerwień.
- Gdy otwarty jest ekran baterii, alert czeka, aż ekran się zamknie.
- W następnym zapytaniu auto potwierdza Home Assistantowi, które alerty pokazało.

## 1. Integracja w Home Assistancie

Alerty obsługuje integracja **Leafmod** (od 0.7, dawniej osobna `leaf_alerty`): instalacja,
klucz i przejście ze starej integracji - [Home Assistant: integracja Leafmod](home-assistant.md).

Integracja daje:
- usługę **`leafmod.wyslij_alert`** (tytuł, tekst, poziom `info`/`uwaga`/`alarm`, czas ważności `waznosc_min`,
  czas na ekranie `sekundy`, opcjonalny `id`), która zwraca identyfikator alertu, i **`leafmod.usun_alert`**
  (z opcją zgodności także stare `leaf_alerty.wyslij` / `leaf_alerty.usun`),
- przycisk **Leaf testowy alert**,
- sensory **Leaf alerty aktywne** (z listą czekających i doręczonych) i **Leaf alerty ostatnie odpytanie**,
- zdarzenie **`leaf_alert_pokazany`** po potwierdzeniu przez auto.

Przykład automatyzacji:

```yaml
action: leafmod.wyslij_alert
data:
  tytul: "Burza"
  tekst: "Wyładowania 8 km od domu"
  poziom: uwaga
  waznosc_min: 60    # minut, potem alert przepada
  sekundy: 15        # czas na ekranie
```

## 2. Droga z auta do HA: zwykły HTTP

W radiu nie ma TLS, więc auto pyta po **zwykłym HTTP na porcie 80**. Treść i tak jest chroniona:
zapytanie i odpowiedź są szyfrowane i podpisane kluczem (ChaCha20-Poly1305). Na każde zapytanie
bez poprawnego podpisu HA odpowiada 404.

Trzeba więc wystawić ścieżkę alertów (`/api/leafmod/a`, a na kartach sprzed 0.7 `/api/leaf_alerty/p`) po HTTP, bez przekierowania na HTTPS. Z **Cloudflare**:
**Rules → Configuration Rules → Create rule**, warunek `Hostname equals twoja.domena` **i**
`URI Path equals` ta ścieżka, ustawienia (auto wysyła tam też [logi](home-assistant.md#4-logi-z-auta) - POST-em):
- **Automatic HTTPS Rewrites: Off**,
- **Browser Integrity Check: Off**: auto wysyła gołe zapytanie HTTP/1.0 bez nagłówków przeglądarki,
- **SSL: Off**, jeśli w SSL/TLS masz włączone **Always Use HTTPS**.

Bot Fight Mode na darmowym planie nie da się wyłączyć regułą. Jeśli blokuje auto, w `wba.log`
zobaczysz kod 403.

## 3. Ustawienia w leafmodzie

Plik `~/leaf/leafmod-dane/alerty.json`:

```json
{"host": "twoja.domena", "port": 80, "sciezka": "/api/leafmod/a",
 "klucz": "TEN_SAM_KLUCZ_CO_W_HA", "co_ile": 180, "start": 90}
```

`co_ile` to odstęp między zapytaniami w sekundach, a `start` to opóźnienie pierwszego zapytania
po starcie radia (domyślnie 90 s). Opcjonalne `grzecznosc` (domyślnie 120 s): tyle program nie dzwoni
po zobaczeniu połączenia CARWINGS (patrz niżej). W kreatorze włącz łatkę **Alerty z Home Assistanta** i zbuduj kartę. Kreator
zapisze ustawienia na kartę jako `WBA.CFG`.

## 4. Test

1. W HA naciśnij **Leaf testowy alert**.
2. W aucie z włączonym radiem pasek powinien się pojawić w ciągu `co_ile` sekund, domyślnie 3 minut.
3. W HA sensor **Leaf alerty ostatnie odpytanie** pokazuje, kiedy auto ostatnio pytało.

Log w radiu: `wba.log` na karcie, bez klucza i treści alertów.

## Akumulator 12 V

Od wersji 1.1.0 integracji auto dołącza do zapytania dane akumulatora 12 V (pole `a=`, objęte tagiem):
napięcie przed READY, szczyt ładowania, bieżące napięcie, stan i alarmy. Encje:

| Encja | Co |
|---|---|
| `sensor.leaf_12v_napiecie` | ostatnie napięcie (odświeża się przy każdym zapytaniu auta, domyślnie co 3 min) |
| `sensor.leaf_12v_przed_ready` | napięcie przed READY, raz na uruchomienie; atrybuty `srednia_5`, `srednia_poprzednich_5`, `starty` |
| `sensor.leaf_12v_szczyt_ladowania` | najwyższe napięcie w READY (ładowanie z DC-DC) |
| `sensor.leaf_12v_stan` | bez ładowania / ładowanie / podtrzymanie / za niskie / przepięcie; atrybut `alarmy` |

Zdarzenia: `leaf_12v_start` (raz na uruchomienie) i `leaf_12v_alarm` (`alarm`, `napiecie`). Auto
pokazuje ostrzeżenie samo; zdarzenie służy do powiadomień poza autem. Przykładowe automatyzacje są
w `ha/packages/leafmod.yaml.przyklad`. Opis progów: [Akumulator 12 V](akumulator-12v.md).

Po aktualizacji integracji trzeba zrestartować HA. Integracja sprzed 12 V (`leaf_alerty` 1.0) odpowiada 404
na zapytanie z `a=`; auto przechodzi wtedy na zapytania bez danych 12 V do końca jazdy, więc alerty działają dalej.

## Modem i transfer

Jeśli połączenie już jest (np. nawigacja pobiera kanał OCW), program z niego korzysta. Inaczej
dzwoni wpisem RAS nawigacji (około 8,5 s) i po zapytaniu się rozłącza. Jedno zapytanie to kilkaset
bajtów, ale operator może liczyć każdą sesję w zaokrągleniu, np. do 100 kB. Sprawdź swój cennik
i dobierz `co_ile`.

**Współpraca z CARWINGS.** Wpis RAS tworzy oprogramowanie CARWINGS w nawigacji (Telema.exe): ono
też ustawia APN w modemie, wybiera urządzenie (TCU albo telefon BT) i samo się łączy. Alerty nie
powinny mu przeszkadzać, dlatego od 0.6.2: nie dzwonią przez `grzecznosc` s po zobaczeniu cudzego
połączenia, odstępy mają losowe przesunięcie ±15%, po błędzie połączenia odstęp rośnie dwukrotnie
(do 30 min), a gdy wpisu RAS nie ma, `wba.log` pokazuje urządzenia i połączenia RAS. Zdarzyło się
w aucie, że wpis zniknął na kilka godzin; przyczyna nie jest jeszcze pewna.
