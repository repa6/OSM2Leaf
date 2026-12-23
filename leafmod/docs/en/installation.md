# Installation

[Polski](../pl/instalacja.md) · [← README](../../README.en.md)

## What you need

- A **Nissan Leaf ZE0** with the Clarion QY7 navigation and a **working map card** (8 GB SD, SDC08-EVEUR).
  You cannot start without a working card: the head unit only runs a card locked to that car
  (details in [card lock](card-lock.md)).
- A **Windows 10/11** computer with **WSL** (Ubuntu), about **40 GB** free. A map of the whole of
  Poland needs time more than space: tens of minutes to a few hours.
- An **SD card reader** (USB or built in).
- A Windows tool for 1:1 card images, e.g. **ImageUSB** or **Win32DiskImager**.

## 1. Copy of the original card

The card in the car is locked with a CMD42 password. A PC card reader sees such a card as empty or
reports an error. To copy it you first have to unlock it:

- if you already have a leafmod card: in the head unit **Settings > Others > Unlock Map SD Card**,
- if not: LeafSDTools in software update mode (instructions in the LeafSDTools repository).

Then in Windows make an image of the whole card (the whole disk, not a partition) to a file, e.g.
`D:\Leaf\MapBackup\oryginal.bin`. **Keep this image safe and never share it**: it belongs to your car.
Put the original card aside as a spare.

## 2. WSL

In PowerShell as administrator:

```
wsl --install -d Ubuntu
```

After the restart start “Ubuntu” from the Start menu and create a user.

## 3. leafmod

**From the package (Windows):** download `leafmod-…zip` from [Releases](https://github.com/wbielak-stack/OSM2Leaf/releases/latest),
unzip it and run `uruchom.cmd`. The script copies leafmod into WSL, runs `leafmod setup` on the first
run (asks for the `sudo` password) and then opens the wizard. Later runs open the wizard straight away.

**From the repository**, in Ubuntu:

```
sudo apt update && sudo apt install -y git
git clone https://github.com/wbielak-stack/OSM2Leaf ~/leaf/OSM2Leaf
bash ~/leaf/OSM2Leaf/leafmod/instaluj.sh
```

The installer copies leafmod to `~/leaf/leafmod`, adds the `leafmod` command and runs
`leafmod setup`, which:

- installs packages (`dialog`/`whiptail`, `mtools`, `osmium-tool`, `wget`, `curl`, `unzip`) and `uv`,
- clones or updates the repositories in `~/leaf`: this OSM2Leaf fork and osm2clarion,
- asks for the copy of the original card; give the WSL path, e.g. `/mnt/d/Leaf/MapBackup/oryginal.bin`.
  An ImageUSB image (with a 512-byte header) is turned into a clean `~/leaf/baza.img`,
- asks for a Windows folder for finished images (e.g. `/mnt/d/Leaf/MapBackup`) so you can write them
  from Windows later,
- checks osm2clarion (`osm2clarion doctor`).

## Updating

```
cd ~/leaf/OSM2Leaf && git pull && bash leafmod/instaluj.sh
```

Card plans, map sets and settings (`~/leaf/leafmod-dane`) stay.

If you installed leafmod earlier from a ZIP package and `~/leaf/OSM2Leaf` pointed at the OSM2Leaf
author's repository, `leafmod setup` switches it to this fork. The fork has the author's whole history,
so nothing is lost.

## Where things are

| Path | Contents |
| --- | --- |
| `~/leaf/OSM2Leaf/` | this repository (OSM2Leaf tools + `leafmod/`) |
| `~/leaf/leafmod/` | installed leafmod (replaced on update) |
| `~/leaf/leafmod-dane/` | settings, map sets, card plans, OSM data, `alerty.json` |
| `~/leaf/baza.img` | clean copy of the original card (read only) |
| `~/leaf/mapy/` | map images (osm2clarion output) |
| `~/leaf/karty/` | finished card images and build logs |
| `~/leaf/work/` | osm2clarion work folders |

Next: **[the wizard step by step](wizard.md)**.
