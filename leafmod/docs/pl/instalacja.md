# Instalacja

[English](../en/installation.md) · [← README](../../README.md)

## Czego potrzebujesz

- **Nissan Leaf ZE0** z nawigacją Clarion QY7 i **działającą kartą mapy** (SD 8 GB, SDC08-EVEUR).
  Bez działającej karty nie da się zacząć: radio uruchamia tylko kartę zablokowaną do tego auta
  (szczegóły w [blokadzie karty](blokada-karty.md)).
- Komputer z **Windows 10/11** i **WSL** (Ubuntu), około **40 GB** wolnego miejsca. Mapa całej
  Polski potrzebuje więcej czasu niż miejsca: kilkadziesiąt minut do kilku godzin.
- **Czytnik kart SD** (USB albo wbudowany).
- Program do kopii karty 1:1 w Windows, np. **ImageUSB** albo **Win32DiskImager**.

## 1. Kopia oryginalnej karty

Karta w aucie jest zablokowana hasłem CMD42. Taką kartę czytnik w PC widzi jako pustą albo zgłasza
błąd. Żeby ją skopiować, trzeba ją najpierw odblokować:

- jeśli masz już kartę z leafmodem: w radiu **Ustawienia > Inne > Odblokuj kartę SD z mapami**,
- jeśli nie: LeafSDTools w trybie aktualizacji oprogramowania (instrukcja w repo LeafSDTools).

Potem w Windows zrób kopię całej karty (cały dysk, nie partycja) do pliku, np.
`D:\Leaf\MapBackup\oryginal.bin`. **Tę kopię przechowuj bezpiecznie i nikomu nie dawaj**: jest
przypisana do Twojego auta. Oryginalną kartę odłóż jako zapas.

## 2. WSL

W PowerShell jako administrator:

```
wsl --install -d Ubuntu
```

Po restarcie uruchom „Ubuntu” z menu Start i załóż użytkownika.

## 3. leafmod

**Z paczki (Windows):** pobierz `leafmod-…zip` z [Releases](https://github.com/wbielak-stack/OSM2Leaf/releases/latest),
rozpakuj i uruchom `uruchom.cmd`. Skrypt kopiuje leafmod do WSL, przy pierwszym uruchomieniu robi
`leafmod setup` (pyta o hasło `sudo`), a potem otwiera kreator. Kolejne uruchomienia od razu otwierają kreator.

**Z repozytorium**, w Ubuntu:

```
sudo apt update && sudo apt install -y git
git clone https://github.com/wbielak-stack/OSM2Leaf ~/leaf/OSM2Leaf
bash ~/leaf/OSM2Leaf/leafmod/instaluj.sh
```

Instalator kopiuje leafmod do `~/leaf/leafmod`, dodaje polecenie `leafmod` i uruchamia
`leafmod setup`, który:

- doinstalowuje pakiety (`dialog`/`whiptail`, `mtools`, `osmium-tool`, `wget`, `curl`, `unzip`) i `uv`,
- pobiera albo aktualizuje repozytoria w `~/leaf`: ten fork OSM2Leaf i osm2clarion,
- pyta o kopię oryginalnej karty; podaj ścieżkę w WSL, np. `/mnt/d/Leaf/MapBackup/oryginal.bin`.
  Obraz z ImageUSB (z 512-bajtowym nagłówkiem) sam zamienia na czysty `~/leaf/baza.img`,
- pyta o katalog Windows na gotowe obrazy (np. `/mnt/d/Leaf/MapBackup`), żeby nagrać je potem
  z Windows,
- sprawdza osm2clarion (`osm2clarion doctor`).

## Aktualizacja

```
cd ~/leaf/OSM2Leaf && git pull && bash leafmod/instaluj.sh
```

Plany kart, zestawy map i ustawienia (`~/leaf/leafmod-dane`) zostają.

Jeśli instalowałeś leafmod wcześniej z paczki ZIP, a `~/leaf/OSM2Leaf` wskazywał na repozytorium
autora OSM2Leaf, `leafmod setup` sam przełączy je na ten fork. Fork ma całą historię autora, więc
nic się nie gubi.

## Gdzie co leży

| Ścieżka | Zawartość |
| --- | --- |
| `~/leaf/OSM2Leaf/` | to repozytorium (narzędzia OSM2Leaf + `leafmod/`) |
| `~/leaf/leafmod/` | zainstalowany leafmod (podmieniany przy aktualizacji) |
| `~/leaf/leafmod-dane/` | ustawienia, zestawy map, plany kart, dane OSM, `alerty.json` |
| `~/leaf/baza.img` | czysta kopia oryginalnej karty (tylko do odczytu) |
| `~/leaf/mapy/` | obrazy z mapą (wynik osm2clarion) |
| `~/leaf/karty/` | gotowe obrazy kart i logi budowy |
| `~/leaf/work/` | katalogi robocze osm2clarion |

Dalej: **[kreator krok po kroku](kreator.md)**.
