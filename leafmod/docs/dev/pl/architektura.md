# Architektura

[English](../en/architecture.md) · [← README](../../../README.md)

Ta strona opisuje kartę, sposób jej uruchamiania przez radio i przebieg budowy w leafmodzie. Wiedza o
formatach pochodzi w większości z [OSM2Leaf](https://github.com/neutrinus/OSM2Leaf) (`docs/`):
tutaj jest tylko to, czego leafmod potrzebuje, plus to, co doszło przy pracy nad X210ECNI.181.

## Radio

Clarion QY7 (Nissan Leaf ZE0, 2011–2013): procesor Renesas z rdzeniem SH-4, Windows CE 5. Pamięć NOR
w radiu ma bootloader, jądro i dane jednostki (blok PROD z PIN-em karty). Cały system aplikacji
(Navi.exe, ScreenStateCC.dll, BT_MGR.dll itd.) **ładuje się z karty**. To właśnie pozwala zmieniać
działanie radia bez dotykania jego pamięci.

## Karta (SDC08-EVEUR, 8 057 257 984 B)

| Offset | Zawartość |
| --- | --- |
| `0x0` | MBR (jedna partycja FAT32) |
| `0x200000` | **obraz A**, kopia 1: nagłówek `SUM4` (długość, suma), potem ROM CE z modułami systemu nawigacji |
| `0x2000000` | obraz A, kopia 2 (identyczna; przesunięcie kopii `0x1e00000`) |
| `0x3e00000`, `0x4800000` | **obraz B**: dwa banki jądra aktualizacji z `PRGUpdate.exe` |
| `0x5200000` | obraz C (niepotrzebny leafmodowi) |
| `0x6400400` | partycja FAT32 (`\SystemSD\` w radiu): mapy, mowa, ikony, nasze programy i logi |
| `0x1C8400400` | wolumen TFAT16 ze skórką `substance.skn` |

Wersję oprogramowania niesie nagłówek obrazu A: nazwa (`X210ECNI.181`) pod `+0x16`, numer części
(`470-2824-51`) pod `+0x50`. Każda zmiana obrazu A albo B wymaga przeliczenia sumy `SUM4` danej kopii;
robią to narzędzia łatek.

## Tryby pracy

- **Normalny**: jądro z NOR sprawdza kartę i odblokowuje ją PIN-em (CMD42). Karta bez hasła daje
  „SD UNLOCK NG”. Potem ładuje obraz A i uruchamia nawigację.
- **Aktualizacja**: włączana z menu serwisowego. Zapisuje w NOR żądanie (rekord VEUP pod `0x3b0000`,
  bajt `+0x10` = `0x5A`), po restarcie jądro uruchamia obraz B, czyli `PRGUpdate.exe`, który przyjmuje
  kartę **bez** hasła. Na tym opiera się samoblokada: leafmod zamienia `PRGUpdate.exe` na `wblock.exe`.

## Moduły ważne dla leafmoda

| Moduł | Rola |
| --- | --- |
| `Navi.exe` | aplikacja nawigacji (proces), m.in. menu ustawień karty |
| `ScreenStateCC.dll` | maszyna stanów ekranów: zdarzenia (`SK_*`), przejścia, reakcje na przyciski |
| `ScreenState.dll` | silnik maszyny stanów (`StateContext::EventHandler`, `SetVariableValue`…) |
| `BT_MGR.dll` | Bluetooth: HFP, komendy AT do telefonu |
| `kepdrv.dll` (NOR) | panel dotykowy i klawisze: wysyła `WM_LBUTTON*`/`WM_KEY*` do okna klasy `AUIAPP` |
| `Vehicle.exe` | dane z CAN auta (tabela „ostatnia ramka każdego ID”) |

## Przebieg budowy (`lm/karta.py: zbuduj`)

1. Wybór źródła: zestaw map z osm2clarion (`~/leaf/mapy/*.img`) albo kopia oryginalnej karty.
2. **Zgodność** (`lm/zgodnosc.py`, `narzedzia/adresy.py`): wersja karty, miejsca łatek, numery zdarzeń,
   oceny ✓ ? ✗ =, zgody z planu.
3. Kopia robocza (rzadka, `cp --sparse`).
4. Łatki w ustalonej kolejności: ekran zgody → skórka → ikony → stacje → znacznik → odblokowanie
   (+ teksty) → lektor → animacja → przyciski (+ programy, parametry, BT_MGR, DOOM) → alerty
   (autostart musi iść **po** przyciskach) → samoblokada (obraz B, ostatnia).
5. Kontrole: każda łatka ma tryb `--check`/`--verify`; na koniec wielkość obrazu i MBR.
6. Kopia dla Windows i zapis planu z datą budowy.

Każdy krok trafia do logu `~/leaf/karty/NAZWA.log`.

## Kod

| Ścieżka | Co |
| --- | --- |
| `leafmod.py`, `lm/` | kreator (menu `dialog`/`whiptail`, plany, budowa, nagrywanie) |
| `lm/zgodnosc.py` | oceny zgodności dla kreatora |
| `narzedzia/` | łatki obrazu: `leaf_hook.py`, `bt_bvra.py`, `card_unlock.py`, `card_selflock.py`, `skn_teksty.py`, `skn_delta.py`, `adresy.py` + `sygnatury.json`, `ze0_consent_181.py` |
| `zrodla/` | programy na kartę (C, SH-4) i `mkpe.py` (kompilacja do PE WinCE) |
| `zasoby/` | gotowe programy, różnice skórek, animacje, teksty, DOOM |
| `ha/` | integracja Home Assistanta dla alertów |

Narzędzia OSM2Leaf (`../tools/`) są używane bezpośrednio: `cerom.py`, `nk_decomp.py`, `skin_recolour.py`,
`opng.py`, `imgpatch.py`, `gid_voice.py`, `rom_png.py`, `landmark_kinds.py` i inne.
