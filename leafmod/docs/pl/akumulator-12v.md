# Akumulator 12 V

Druga karta ekranu baterii („12 V” w nagłówku, dotyk przełącza) pokazuje akumulator 12 V:
napięcie, czy przetwornica DC-DC go ładuje, wykres od startu radia i napięcie z ostatnich startów.
Ostrzeżenia wyświetla pasek u góry ekranu (ten sam co alerty z HA, z napisem „AUTO”).

![ekran 12 V](../img/akumulator-12v.png)

## Skąd dane

- Napięcie: ramka `0x625` (moduł nadwozia), bajt 2, w krokach 1/16 V, ważne tylko z bitem 4 bajtu 3
  (bez niego bajt 2 ma 0xFF = brak odczytu). Opis szyny Leafa nie zna
  tego bajtu; rozpoznany z zapisu sondy CAN: 11,6 V przed READY, 14,3–14,75 V po READY
  (DC-DC ładuje), po ok. 9 minutach 12,9 V (podtrzymanie). **Sprawdź raz multimetrem** na klemach
  (zapłon bez READY i w READY); jeśli wychodzi inaczej, popraw `skala` w `wb12v.cfg`.
- READY: ramka `0x50a`, bajt 0, bit 7.
- Radio widzi akumulator tylko wtedy, gdy samo działa (zapłon). Postoju z wyłączonym autem nie widać.

## Stany

| Stan | Znaczenie |
|---|---|
| bez ładowania | DC-DC wyłączona (zapłon bez READY): napięcie samego akumulatora pod obciążeniem |
| ładowanie | napięcie od 13,5 V: DC-DC ładuje akumulator (w READY albo przy ładowaniu z wtyczki) |
| podtrzymanie | READY, 12,7–13,5 V: akumulator naładowany, DC-DC trzyma niższe napięcie |
| za niskie | READY, po pierwszej minucie poniżej progu `niskie` |
| przepięcie | powyżej progu `wysokie` |

## Ostrzeżenia

Każde najwyżej raz na uruchomienie radia. Domyślne progi (w nawiasach klucz w `wb12v.cfg`):

| Ostrzeżenie | Kiedy | Poziom |
|---|---|---|
| Akumulator 12 V słaby | najniższe napięcie przed READY < 11,5 V (`start_uwaga`) | uwaga |
| Akumulator 12 V rozładowany | przed READY < 11,0 V (`start_alarm`) albo bez ładowania i bez READY poniżej 11,0 V przez 30 s (zapłon bez READY rozładowuje 12 V) | alarm |
| 12 V: przetwornica nie ładuje | 40 s po READY (`czas_ladowania`) napięcie nie przekroczyło 13,2 V (`ladowanie_min`) | alarm |
| 12 V za niskie w READY | po pierwszej minucie READY przez 30 s < 12,5 V (`niskie`) | alarm |
| 12 V: za wysokie napięcie | przez 5 s > 15,2 V (`wysokie`) | alarm |

Napięcie przed READY mierzone jest pod obciążeniem (radio, moduły, pompy), więc jest niższe niż
napięcie spoczynkowe na klemach. Pojedynczy pomiar niewiele mówi; ważny jest trend z kolejnych
startów (słupki na ekranie, a z HA – wykres encji `sensor.leaf_12v_przed_ready`).

Gdy ekran baterii jest otwarty, nowe ostrzeżenie przełącza go na kartę „12 V”, a pasek pojawi się
po zamknięciu ekranu.

## Pliki na karcie

| Plik | Co |
|---|---|
| `WB12V.TXT` | jedna linia na uruchomienie (3 min po READY): data, napięcie przed READY i szczyt ładowania w setnych wolta, alarmy |
| `wb12v.cfg` | progi (opcjonalnie), wzór: `zasoby/wb12v.cfg.przyklad`; leafmod wgrywa `~/leaf/leafmod-dane/wb12v.cfg` |
| `WB_CAN.TXT` | linie `12V <stan> <cV>` i `12V alarm <kod> <cV>` |

Ekran i ostrzeżenia działają, gdy włączona jest łatka „Stan baterii jako ekran domyślny” (program
pracuje od startu). Pasek ostrzeżeń pokazuje `wbalert.dll`; bez alertów z HA leafmod wgrywa go sam,
bez konfiguracji sieci (tylko ostrzeżenia z auta).

## Home Assistant

Z alertami z HA (integracja [Leafmod](home-assistant.md); dawniej `leaf_alerty` od 1.1.0) auto dołącza do każdego zapytania dane
12 V. W HA są encje `sensor.leaf_12v_napiecie`, `sensor.leaf_12v_przed_ready` (raz na uruchomienie,
z atrybutami `srednia_5`, `srednia_poprzednich_5` i listą startów), `sensor.leaf_12v_szczyt_ladowania`
i `sensor.leaf_12v_stan`, oraz zdarzenia `leaf_12v_start` i `leaf_12v_alarm` – patrz
[Alerty z HA](alerty-ha.md#akumulator-12-v). Starsza integracja odrzuca zapytanie z danymi 12 V;
auto zauważa to (404) i pyta dalej bez nich.
