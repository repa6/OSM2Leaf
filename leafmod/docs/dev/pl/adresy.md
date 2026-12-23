# Wyszukiwanie adresów i ocena zgodności

[English](../en/addresses.md) · [← README](../../../README.md)

Do wersji 0.5.3 łatki miały na sztywno wpisane adresy z X210ECNI.181. Od 0.6.0 `narzedzia/adresy.py`
znajduje je na każdej karcie, a kreator na tej podstawie ocenia, co się da.

## Wzorce (`narzedzia/sygnatury.json`)

Każde miejsce łatki to **okno kodu** z karty .181 (`OKNA` w `adresy.py`). Generator (`--generuj`)
dekoduje instrukcje SH-4 w oknie i ustala maskę:

- **zostają** bajty instrukcji i skoki wewnątrz okna, bo okno przesuwa się w całości,
- **maskowane** są pola przesunięć (`mov.l/mov.w/mova @(disp,PC)`, `bra/bsr`, `bt/bf`), które
  wychodzą poza okno, oraz stałe w oknie, które są adresami.

Stałe, do których okno się odwołuje, są zapisywane **po znaczeniu**:

| Rodzaj | Znaczenie | Warunek na innej karcie |
| --- | --- | --- |
| `stub` | adres zaślepki importu, np. `screenstate.dll!?SetVariableValue@…` | wskazuje zaślepkę tego samego importu |
| `str` | adres napisu (ASCII albo UTF-16), np. `"VR"` | wskazuje ten sam napis |
| `zdarz` | numer zdarzenia porównywany z `r5` (`cmp/eq`), np. `SK_HWK_VR_LONG_PRESS` | numer zdarzenia o tej samej nazwie |
| `w16` | inna liczba 16-bitowa | równa albo (jeśli to numer zdarzenia) przenumerowana z tą samą nazwą |
| `wsk` | inny adres w module | tylko zakres (słabe) |
| `stala` | liczba 32-bitowa | równa |

W repozytorium **nie ma bajtów kodu**. Dla każdego okna zapisane są: długość, maska, **kotwica**
(najdłuższy niemaskowany ciąg, najwyżej 16 B) i **SHA-256** bajtów okna po masce. Na karcie szukana
jest kotwica, a każde trafienie sprawdzane skrótem i znaczeniami stałych. Wzorzec musi trafić
**dokładnie raz**.

## Źródła informacji o karcie

- moduły, sekcje, importy: `cerom.py` z OSM2Leaf (`CERom`, `imports`, `exports`),
- zaślepki importów: wzorzec `01d0 0260 2b40 0900` + słowo slotu IAT (`mov.l @(1,PC),r0; mov.l @r0,r0; jmp @r0; nop`),
- `coredll.dll` nie leży w obrazie A, ale jego numery eksportów są stałe w CE 5 (`LoadLibraryW` = 528),
- **nazwy zdarzeń i stanów**: tablica wskaźników na nazwy w sekcji `.data` ScreenStateCC, rozpakowanej
  przez `nk_decomp.py` (procedura dekompresji samego jądra w emulatorze PySh4). Numer zdarzenia to
  indeks w tablicy + 3. Sprawdzian: znane numery z innych wersji (`ZNANE_ZDARZENIA`, np. .158:
  `SK_SCT_AGREE_CLICK = 0x08a4`). Numer stanu: indeks względem `AAUXBase` = 1.

## Wynik

`adresy.py KARTA.img --json A.json` zapisuje: wersję, wynik każdego okna (adres albo powód), adresy
łatek (`SEC_VA`, `SEC_OFF`, `LL_STUB`, `EVH_IAT`, `THUNK_POOL`, `AUTO_FLAG`, `CAVE1/2` z bajtami
fabrycznymi, miejsca `vr/ev/range/vrlong`, BT_MGR, odblokowanie), numery zdarzeń i stanów oraz
**oceny funkcji**. Łatki przyjmują ten plik: `leaf_hook.py --adresy`, `bt_bvra.py --adresy`,
`card_unlock.py --adresy`. `leaf_hook.py` bez `--adresy` liczy adresy sam.

Ocena:
- **pewne**: wersja X210ECNI.181 i każde okno w tym samym miejscu co na karcie wzorcowej,
- **mozliwe**: inna wersja, wszystkie okna trafione jednoznacznie, znaczenia się zgadzają,
- **niemozliwe**: okno nie trafione, trafione kilka razy albo znaczenia się nie zgadzają.

`lm/zgodnosc.py` dokłada oceny łatek spoza `adresy.py` (ekran zgody, stacje, samoblokada, skórka…)
i obsługuje zgody w planie (`plan["zgody"][klucz] = wersja`).

## Testy

```
python3 narzedzia/adresy.py --selftest KARTA_181.img --osm2leaf ~/leaf/OSM2Leaf
```

Na karcie .181 każdy wyszukany adres musi być równy dawnej stałej (lista w `selftest()`), a każda
funkcja musi dostać ocenę „pewne”. Dodatkowo obraz zbudowany z wyszukanymi adresami porównuje się
z obrazem z wersji ze stałymi: identyczne obrazy A i B.

## Nowa wersja oprogramowania: co zrobić

1. `leafmod info KARTA.img`: raport zgodności.
2. Okna „niemozliwe”: sprawdź w deasemblerze (`cerom.py`, `objdump -m sh4`), czy kod jest inny,
   czy tylko wzorzec za ciasny, np. przez stałą `w16`, która w tej wersji ma inną wartość.
3. Gdy kod jest ten sam: popraw okno albo rodzaj stałej, wygeneruj wzorce z karty .181 i sprawdź,
   że `--selftest` dalej przechodzi.
4. Sprawdź łatkę w emulatorze ([testy w emulatorze](emulator.md)), potem w aucie.
5. Dopisz znane numery zdarzeń tej wersji do `ZNANE_ZDARZENIA` (np. z narzędzia ekranu zgody).
