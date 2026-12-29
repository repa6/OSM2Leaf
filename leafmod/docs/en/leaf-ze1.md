# Leaf ZE1 (2018 and later)

[Polski](../pl/leaf-ze1.md) · [← README](../../README.en.md)

`leafmod-ze1` builds a map card for the European **Leaf ZE1 with the Clarion QY8 unit** (software G218, for
example QY8602NB). It puts today's OpenStreetMap roads and addresses on a copy of your own card.

**Status:** checked on synthetic cards only. No card built this way has been in a car. The compiler underneath,
[albertbm/osm2clarion](https://github.com/albertbm/osm2clarion), lists the QY8602NB as tested, but says that no
*country update* on a QY8 card has been driven. Keep the original card: putting it back undoes everything.

## What carries over from the ZE0

| Feature | ZE1 |
| --- | --- |
| OSM roads, road names, address search, crossings | yes (osm2clarion, `x08-03`) |
| Map sets: radius, regions, whole country; any European country the card has | yes |
| Writing the SD card from WSL or Windows | yes |
| Polish menus and voice | no patch: the 2014 QY8 card has them from the factory; check yours in Settings > Language |
| POI search, charging stations, motorway list | the card keeps its own; osm2clarion writes these for QY7 only |
| Map background and place names | the card keeps its own |
| Buttons, battery screen, chargers screen, Home Assistant alerts, trip logs, DOOM | no |
| Skins, start-up animation, car marker, chain icons, consent screen, card lock and unlock | no |

The last two rows change or run inside the ZE0's X210 software (`Navi.exe`, its event table, its CAN messages).
The G218 software is another build. Porting them needs a ZE1 card image to study, and there is none in this
project yet. `leafmod-ze1` refuses those commands instead of guessing.

Not supported: units that have no Clarion map card, and North American and Japanese cards. The wizard reads
the card and stops with the reason. A 2014-2017 (AZE0) card is refused too.

## Steps

You need about 50 GB free in WSL; a QY8 card is 16 GB.

1. Copy the whole card to an image (Win32DiskImager, ImageUSB or `dd` of the device, not of a partition).
2. Install: run `uruchom-ze1.cmd` on Windows, or `bash leafmod/instaluj.sh --ze1` in WSL. The first run asks for
   the image. Use the card from your own car: the unit refuses another map or software version.
3. `leafmod-ze1 info IMAGE` shows the software, DATA VERSION and free space.
4. `leafmod-ze1`, then Maps: make a set and build it. Roads outside the chosen area disappear in the map tiles
   it touches, a neighbouring country's too. A whole country takes hours.
5. Write the image to a **spare** card from the menu. On the ZE1 the map image is the finished card.

If the final check fails, leafmod does not offer the image for writing.

Everything for the ZE1 is in `~/leaf-ze1`, so it never mixes with ZE0 images in `~/leaf`. From a source tree,
use `python3 leafmod.py --ze1` (or `LEAFMOD_AUTO=ZE1`).

## Tests

```
OSM2CLARION=~/leaf-ze1/osm2clarion python3 -m unittest discover -s leafmod/testy
```
