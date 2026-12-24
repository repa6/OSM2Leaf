# Katalog łatek

[English](../en/patches.md) · [← README](../../../README.md)

Adresy dotyczą **X210ECNI.181**. Na innych wersjach te same miejsca znajduje `narzedzia/adresy.py`
([wyszukiwanie adresów](adresy.md)). Każda łatka zmienia **obie kopie** obrazu A i przelicza `SUM4`.

## Przyciski: `narzedzia/leaf_hook.py`

Przycisk ma ładować program z karty (`LoadLibraryW("\SystemSD\wb.dll")`). Kod wywołujący trzeba gdzieś
zmieścić, więc leafmod używa dwóch martwych handlerów japońskiego systemu ETC w ScreenStateCC (zdarzenia
ETC nigdy nie przychodzą w europejskim aucie):

- **CAVE1** `0x02b49cac` (handler `SS_INTERRUPT_REDIRECT_ETCS_CC_ITR_CARD_OUT_INTERRUPT`, 112 B):
  `rts; mov #0,r0`, potem trampolina 1 (`+0x04`: `r4 = ścieżka; jmp LoadLibraryW`) z napisem
  `\SystemSD\wb.dll` i trampolina 2 (`+0x38`) z `\SystemSD\wb2.dll`,
- **CAVE2** `0x02b49e28` (handler `TIMEOUT_IMP_ETC_CARD_INSERT_ON_USE`, do `0x02b49ecc`): trampolina 3
  (`wb3.dll`, TALK przytrzymany) i kod autostartu.

`LoadLibraryW` jest wołane przez zaślepkę importu modułu (`0x02b36180`).

| Miejsce | Przycisk | Zmiana |
| --- | --- | --- |
| `vr` | TALK krótko na mapie | handler wywołuje `SetVariableValue(118, "VR")`, co przełącza na ekran rozpoznawania mowy. `mov.l` ładujący adres funkcji (`0x02b65b54`) → `mov r6,r0`, a stała z adresem napisu „VR” (`0x02b65e18`) → adres trampoliny. Wywołanie trafia więc w trampolinę |
| `ev` | ZERO EMISSION | to samo przy `SetVariableValue(118, "EvMenu")`: `0x02b476d8` → `mov r6,r1`, stała `0x02b4772c` |
| `range` | niebieski | wspólny handler `SK_HWK_ARRIVE_AREA_CLICK`, `SetVariableValue(92, "false")`: `0x02b6c914` → `mov r6,r1`, stała „false” `0x02b6cb9c` → trampolina, a wywołanie pokazujące zasięg (`jsr @r3`, `0x02b6c926`) → `nop` |
| `vrlong` | TALK przytrzymany | blok `SK_HWK_VR_LONG_PRESS` (`0x02b65ba2`, 10 B) → `mov.l @(slot),r0; jsr @r0; nop; bra epilog; nop`. Slot `0x02b65be0` (para stałych `0x161/0x15f` używanych tylko przez ten blok) dostaje adres trampoliny 3, a skok idzie do epilogu „return 1” funkcji (`0x02b65b12`) |

Gdy dwa przyciski mają różne funkcje (`--site2`), stała w ich miejscu wskazuje trampolinę 2.

## Autostart (alerty): `leaf_hook.py --site auto`

Wszystkie wywołania `StateContext::EventHandler` w ScreenStateCC idą przez zaślepkę importu
`0x02c89b54` (`mov.l @(pool),r0; mov.l @r0,r0; jmp @r0`, pool `0x02c89b5c` = slot IAT `0x01cd81e4`).
Łatka zmienia pool na adres słowa w CAVE2 (`0x02b49e8c`), które zawiera adres kodu autostartu
(`0x02b49e60`). Kod autostartu:

1. jeśli flaga (`0x01cfaff0`, nieużywany ogon ostatniej strony `.data`) ≠ 0 → skok do prawdziwego
   EventHandlera,
2. inaczej ustawia flagę, zachowuje `pr`, `r4`, `r5`, rezerwuje 16 B obszaru argumentów (ABI MS SH-4)
   i woła `LoadLibraryW("\SystemSD\wba.dll")`,
3. przywraca rejestry i skacze do EventHandlera przez IAT, więc podsłuch IAT ekranu baterii dalej działa.

Program ładuje się raz na uruchomienie radia, przy pierwszym zdarzeniu UI. Brak `wba.dll` nie
powoduje kolejnych prób. Autostart wymaga wejścia CAVE2 = `rts` (jak przy `vrlong`), więc idzie po łatce przycisków.

## Asystent: `narzedzia/bt_bvra.py`

BT_MGR wysyła do modułu BT komendy AT HFP przez `HOST_HFP_CUSTOM_CMD_REQ` (`0x59`). Tekst komendy nr 1
(IOCTL `0x801920e4`, `bt_hfp_rap_sendCustomCmd`) funkcja `0x036799f4` składa znak po znaku
(`mov #znak,r0; mov.b r0,@(n,gbr)`). Fabrycznie to `AT+CIND=?`. Łatka zmienia 5 stałych `mov #imm`
(`0x03679a84…0x03679a9e`), tak że ta pozycja wysyła `AT+BVRA=1` (ta sama długość). Wywołuje ją
`wb_asystent.dll`.

## Odblokowanie z menu: `narzedzia/card_unlock.py`

Port łatki OSM2Leaf `ze0_mapcard_unlock.py` (cel .158) na .181. Pozycja Ustawienia > Inne
> „Initialisation of Map SD Memory Card” w Navi.exe:

1. napis `L"DSK8:"` (`0x1cec58`) → `L"DSK1:"`: operacje na karcie mapy (slot B), nie na slocie A,
2. `0x4bf1be` `jsr @r3` (sprawdzenie karty slotu A) → `mov #0,r0` („karta OK” bez dotykania karty),
3. `0x4ddd5a` `tst r2,r2` → `clrt`,
4. `0x4ddd6e` → `bra 0x4ddd94; nop`: po `CLR_PWD` pomija zerowanie i formatowanie.

**`--veup`** (tylko .181, kreator dodaje je przy samoblokadzie): zmiana 4 jest inna. W miejscu
pominiętego kodu (`0x4ddd6e`) jest `r4 = ścieżka; jsr LoadLibraryW` (import Navi.exe `0x53ac34`) i
`bra 0x4ddd94` z `r0 = 1`. Ścieżka `L"\\SystemSD\\wbveup.dll"` leży pod `0x55d500`, w końcówce strony
`.text` za `vsize` (`0x55d40a`): strona jest mapowana, kod jej nie używa. `wbveup.dll` (źródło
`zrodla/veup.c`) robi to samo, co fabryczny kod NaviSetCC (`0x2e47e8c`, `0x2e47edc`, `0x2e482d2`):
czyta blok 66 przez `FMD1:` (`0x80112000`), sprawdza nagłówek `VEUP`, ustawia słowo `+0x10 = 0x005A`,
sumę bajtów `0..0xFF` jako u16 pod `+0x100`, kasuje blok (`0x8011200c`, `{66, 1}`), zapisuje `0x102` B
(`0x80112004`, `{66, 0x102, bufor, &dł}`) i porównuje po ponownym odczycie. Funkcji NaviSetCC nie woła,
bo NaviSetCC działa w innym procesie niż Navi.exe. Sprawdzone w emulatorze: zmienia się tylko blok
`0x3b0000`, kolejny start idzie w tryb aktualizacji, samoblokada zamyka go sama.

Napis „Odblokuj kartę SD z mapami” wstawia `narzedzia/skn_teksty.py` do skórki (silnik OSM2Leaf
`aui_translate.py`; w .181 tablica tekstów leży pod innym adresem niż w .158, więc jest wyszukiwana).

## Samoblokada: `narzedzia/card_selflock.py` + `zasoby/exe/wblock.exe`

Narzędzie OSM2Leaf zamienia `PRGUpdate.exe` w obu bankach obrazu B na `wblock.exe` (źródło
`zrodla/wblock.c`, port MapCardLock z OSM2Leaf). Program w trybie aktualizacji:

1. wywołuje `CApi_SetBootMode(0)` (w aucie to nie wystarcza, patrz punkt 5),
2. czeka do 20 s, aż pojawi się `DSK1:` (za wczesne sprawdzenie brało zablokowaną kartę za kartę bez hasła),
3. czyta PIN (`FMD1:` IOCTL `0x80112000`, blok 5, `+0x100`, 16 B, tak samo jak LeafSDTools),
4. jeśli karta nie ma hasła: po 10 s `SET_PWD` na `DSK1:` i sprawdzenie. Karty z hasłem nie zmienia,
5. przycisk RESTART leży nad fabrycznym „Yes” programu UpdateMng, który kasuje rekord VEUP
   (`0x5A` → `0xFFFF`) i restartuje radio. Po 8 s program sam wysyła ten dotyk, tak jak kepdrv:
   `WM_LBUTTONDOWN/UP` z punktem `(269, 391)` do okna klasy `AUIAPP`. UpdateMng nie ma własnego okna,
   a `mouse_event` do niego nie dociera.

PIN nie trafia na ekran, do logu ani na kartę.

## Zegar z GPS: `zrodla/czas.c` (`wbczas.dll`) + `zrodla/start.c` (`wb_start.dll`)

Odbiornik GPS podaje datę 1024 tygodnie wstecz (10-bitowy numer tygodnia), w 2026 radio ma rok 2007.
`navdrv.dll` (NK1 w pamięci radia, VA `0x03cf4988`; ten sam kod w obrazie B karty pod `0x039e4988`)
przy każdej ramce daty z odbiornika (bajty `+0x10…+0x15`) woła `SetSystemTime` przez pośrednik
importu `0x03cf6ea8` i pozycję importu `0x01fac070` (sekcja danych navdrv w RAM).

Autostart (`leaf_hook --site auto`) ładuje `wba.dll` = `wb_start.dll`, który rejestruje
`\SystemSD\wbczas.dll` jako sterownik (`RegisterDevice("WBC", 1, ...)`) i ładuje alerty
(`wbalert.dll`). Menedżer urządzeń ładuje sterownik do swojego procesu, tego z `navdrv.dll`. `WBC_Init`:

1. szuka funkcji navdrv po pierwszych 64 B kodu (znane adresy, potem obszar modułów ROM 0x02000000-0x04000000),
2. z `+0x8a` (`mov.l @(disp,pc),r3; jsr @r3`) czyta pośrednik, z pośrednika (`mov.l @(disp,pc),r0;
   mov.l @r0,r0; jmp @r0`) pozycję importu,
3. sprawdza, że pozycja wskazuje `SetSystemTime` z coredll, i wpisuje tam `wbc_settime`.

`wbc_settime`: rok 1980–2018 → +1024 tygodnie (`0x1600A391000000` × 100 ns, do 3 razy), potem
prawdziwe `SetSystemTime`. Zmienia jedno słowo w RAM; bez karty radio działa po staremu. Gdy kod lub
pozycja importu się nie zgadza, nic nie zmienia. Log `\SystemSD\wbczas.log`.

Emulator: `-M clarion-qy7,gps=on,gps-rollover=on` wysyła ramki z datą cofniętą o 7168 dni; po
starcie z kartą log pokazuje `GPS podal 2007-05-09 ... / ustawiam 2026-12-23 ...`.
To samo naprawia LeafSDTools Companion („Fix GPS Time Rollover”), ale przez zmianę `navdrv.dll`
we flashu radia (NK1).

## Pozostałe łatki (narzędzia OSM2Leaf)

| Łatka | Narzędzie | Gdzie |
| --- | --- | --- |
| Ekran zgody | `narzedzia/ze0_consent_181.py` (z OSM2Leaf + numery .181: `SK_SCT_AGREE_CLICK 0x08ab`, `SK_OTH_SCREEN_UNLOCK 0x0896`) | ScreenStateCC, handler stanu zgody |
| Stacje paliw | `landmark_kinds.py` | blok ustawień 0 w obrazie A |
| Ikony sieci | `bicon_badges.py` + `imgpatch.py` | `BICON001/BICON001.DAT` na FAT |
| Znacznik Leaf | `rom_png.py replace` | obrazki PNG w obrazie A |
| Skórka | `skin_recolour.write_back` + `skn_delta.py` | `substance.skn` w TFAT16 |
| Lektor | `gid_voice.py` (Piper), `speech_swap.py`, `imgpatch.py` | `SPEECH/IT/…` (i `BE`) na FAT |
| Animacja | `opng.py card --write` | `OPNG/MKR_OPNG/NISSAN/OIXXEVNI.001` na FAT |

## Programy pod przyciskami: parametry

Kreator zapisuje obok programu plik `WBn.TXT` (liczby po przecinku, dziesiętnie albo `0x…`):

| Program | Parametry |
| --- | --- |
| `wb_kanal.dll` | numer kanału, stan `CWS_INFO_FAVORITE_CHANNEL_LIST_INI` (114), zdarzenie `SK_SCT_FAVORITE_LIST_CLICK` (`0x9b2`) |
| `wb_leafspy.dll` | zdarzenie przycisku przełączającego ekran (np. `0x86a`), slot IAT `EventHandler` (`0x01cd81e4`), zdarzenia włączenia i wyłączenia kamery cofania (`0x68`, `0x67`; przy kamerze ekran znika) |
| `wb_zdarzenie.dll` | lista zdarzeń do wysłania: `SK_HWK_MAP_CLICK` (`0x872`), `SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK` (`0xbaf`) |

Wartości w nawiasach dotyczą .181. Na innej wersji kreator wpisuje numery znalezione po nazwach
zdarzeń, a bez pliku programy używają wartości .181.
