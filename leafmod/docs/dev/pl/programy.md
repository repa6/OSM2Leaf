# Programy na kartę (WinCE 5, SH-4)

[English](../en/programs.md) · [← README](../../../README.md)

## Kompilacja

Kompilator: `gcc` dla `sh4-linux-gnu` (pakiet Ubuntu `gcc-sh4-linux-gnu`). Linuksowy kompilator
generuje kod SH-4, a `zrodla/mkpe.py` składa z niego plik PE dla Windows CE:

```
python3 zrodla/mkpe.py -o wb_x.dll zrodla/x.c                 # DLL
python3 zrodla/mkpe.py --exe --base 0x10000 --entry WinMainCRTStartup -o x.exe x.c   # EXE
python3 zrodla/mkpe.py ... --cflag=-DCOS=1 ...                # dodatkowe flagi gcc
```

Wszystkie programy naraz: `sh zrodla/budowa.sh`. Wynik jest powtarzalny: pliki w `zasoby/` są bajt w bajt
takie, jakie dają źródła.

`mkpe.py` kompiluje z `-ffreestanding -nostdlib -fno-builtin -fshort-wchar` (`wchar_t` = 16 bit jak
w CE), linkuje z `cecall.S` i libgcc, robi relokacje i importy z `coredll.dll`. Każdy import sprawdza
z listą eksportów coredll tego radia (`coredll-qy7-main.txt`).

## Wywołania systemu (`ce.h`, `cecall.S`)

Konwencja Microsoftu dla SH-4 różni się od gcc: argumenty idą w `r4–r7`, ale wołający rezerwuje
16 B obszaru na argumenty na stosie, a piąty i dalsze argumenty leżą za nim. `IMPORT(Fn)`
deklaruje import, a `CE(Fn, a, b, …)` woła go przez `ce_call` z poprawnym stosem. Wartości przekazuje
się jako `u32` (makro `U(x)`). Funkcje wołane przez system (procedury okien, wątki) mają najwyżej
4 argumenty, więc mogą być zwykłymi funkcjami gcc.

## Ekran: własna płaszczyzna DU

Nawigacja rysuje na płaszczyznach sterownika wyświetlacza (DU, rejestry od `0xfff80000`).
W aucie widać tylko płaszczyznę **P5**. Programy (ekran baterii, alerty, DOOM) przejmują ją:

- bufor RGB565 800×480 z `AllocPhysMem` (adres fizyczny do rejestru `DSA`),
- rejestry płaszczyzny `PL(n, o)` = `0xfff80000 + n*0x100 + o`: `0x00` tryb (`0x4001`), `0x04` szerokość
  w pamięci, `0x10/0x14` rozmiar, `0x18/0x1c` położenie, `0x20` adres bufora,
- kolejność płaszczyzn `DPPR` (`+0x18`): nasza na wierzchu; `DPTSR` (`+0x11004`): bit płaszczyzny = 0, żeby nie szła na drugi tor,
- **wątek-strażnik** (priorytet 150, `SetKMode(1)`) co 2 ms przywraca nasze ustawienia, gdy nawigacja
  zmieni `DPPR` albo rejestry; przy zamknięciu oddaje stan sprzed przejęcia.

Czcionki: `fonts.h` generuje `zrodla/gen_font.py` z Fira Sans i B612.

## Dotyk

Panel dotykowy obsługuje `kepdrv.dll`. Przez `PostMessageW` wysyła `WM_LBUTTONDOWN/MOVE/UP`
i `WM_KEYDOWN/UP` do okna klasy **`AUIAPP`** (Navi.exe), którego uchwyt zapamiętuje przy pierwszym
dotknięciu. Program, który chce dotyku (DOOM), musi więc działać w procesie Navi albo mieć pomocnika
w Navi: `wb_doom.dll` podmienia procedurę okna `AUIAPP` (`SetWindowLongW(GWL_WNDPROC)`) i przekazuje
komunikaty do okna Dooma (`LeafmodDoom`), a po końcu procesu gry przywraca oryginał.

## Zdarzenia ScreenState

`ss.h` ładuje `ScreenState.dll` i bierze eksporty `StateContext::EventHandler`, `ForwardState`…
Program może wysłać zdarzenie tak, jakby przyszło z ekranu, np. menu serwisowe:
`SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK`. Numery zdarzeń dostaje w pliku `WBn.TXT`
(z [wyszukiwania adresów](adresy.md)).

Ekran baterii **podsłuchuje** zdarzenia: podmienia slot IAT `EventHandler` w ScreenStateCC
(`VirtualProtect` + zapis) na własną funkcję, która przełącza ekran po zdarzeniu przycisku i woła oryginał.

## Pozycja auta

`OBJDLL.dll` w procesie Navi.exe: `OBJ_GpsInfo_getObjID(&id, 0)`, potem `OBJ_GpsInfo_read(id, bufor44)`.
Słowo 0 to stan (3 = pozycja z odbiornika), słowa 2 i 3 to szerokość i długość w 1/512 sekundy kątowej
(stopnie × 1 843 200; sprawdzone w emulatorze: 50,0617° → 92 273 725). `OBJ_CarPos_read` (36 B) daje
pozycję dopasowaną do mapy w innych jednostkach (nierozszyfrowane). Używa tego ekran ładowarek
(`ladowarki.c`), katalog stacji robi `narzedzia/ladowarki.py` (format opisany w nagłówku pliku).

## Dane CAN

`Vehicle.exe` trzyma tabelę „ostatnia ramka każdego ID” (rekordy co `0x5c` B: `id`, `valid`, `data[8]`…).
Ekran baterii znajduje ją skanowaniem RAM w trybie jądra (charakterystyczna kolejność ID `0x260, 0x280,
0x2de, …`) i czyta co sekundę. Między innymi ramka `0x002` to kąt skrętu kierownicy.

## Modem TCU

Modem 2G jest w systemie jako wpis RAS nawigacji (`DCCRasEntry`). `RasEnumConnections` pokazuje
istniejące połączenie, a `RasDial` z pierwszego wpisu zestawia nowe (około 8,5 s). Winsock działa
normalnie; TLS w systemie nie ma (brak schannel/crypt32), stąd własne szyfrowanie alertów.

## DOOM: pułapki

- **libgcc z sh4-linux to kod PIC** (skoki przez GOT w `r12`): `__udivdi3` i podobne wywalają się poza
  Linuksem. `qy7libc.c` ma własne dzielenie 64-bitowe.
- Duży `malloc` z coredll zawieszał system, więc bloki od 64 KB idą przez `VirtualAlloc`.
- Własna mini-libc (`qy7libc.c`): pliki przez `CreateFileW` (ścieżki względne → `\SystemSD\doom\`),
  `printf` i `sscanf` bez CRT radia, `stdout` do `doom.log` i `OutputDebugStringW`.
- Gra to osobny proces; `wb_doom.dll` uruchamia go przez `CreateProcessW` i czeka na koniec.

Budowa: `zrodla/doom/budowa.sh` (doomgeneric, commit `e257a09`).

## Logi i odpluskwianie

Programy piszą logi na kartę (`WBn.LOG`, `WB_CAN.TXT`, `wba.log`…) i przez `OutputDebugStringW`.
To drugie widać w emulatorze ([testy w emulatorze](emulator.md)).

## Arytmetyka 64-bitowa

Nie używać dzielenia `unsigned long long` (`__udivdi3` z libgcc): w radiu i w emulatorze wątek, który
je wywołał, stawał (ekran logów zamarzał przy pierwszym rozmiarze w MB). Procenty i rozmiary liczyć
na 32 bitach, np. `(v >> 10) * 100 >> 10` zamiast `v * 100 / 1048576`.
