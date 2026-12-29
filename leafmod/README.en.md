# leafmod

**[Wersja polska](README.md)**

A card builder for the navigation of the **Nissan Leaf ZE0 (2011–2013)**, a Clarion QY7 head unit
running Windows CE. From a copy of your own map card it builds a new card with:

- **OpenStreetMap maps** (Poland or another European country), with local characters, addresses, POI and chargers,
- **Polish menus**, flat skins (olive, graphite) and a **Polish voice**,
- **new button functions**: battery screen with a CAN logger, a favourite CARWINGS channel, the phone's
  voice assistant, the service menu in one press, a modem probe… and DOOM,
- **Home Assistant alerts** on the navigation screen, fetched over the car's modem,
- **a card that locks itself to the car**, and unlocking the card from the head unit's menu, without LeafSDTools.

**leafmod does not change the head unit's internal memory.** Everything lives on the card, so going
back to factory state means putting the original card back. The wizard works on a copy and only ever
reads the copy of your original card.

**Leaf ZE1 (2018 and later, Clarion QY8 unit):** `leafmod-ze1` builds new maps and addresses; buttons, screens
and skins are for the ZE0 only. See [Leaf ZE1](docs/en/leaf-ze1.md).

## What it looks like

![The menu in three skins: Polish (factory colours), olive, graphite](docs/img/skorki.png)

| | |
| --- | --- |
| ![Battery screen with CAN data](docs/img/bateria.png) | ![Unlocking the card from the unit's menu](docs/img/unlock-en.png) |
| Battery screen (blue steering-wheel button): SoC, GIDs, SOH, temperatures, power, CAN logger (labels in Polish) | Unlocking the card from the menu: Settings → Other |
| ![DOOM on the navigation unit](docs/img/doom.png) | ![Boot animation: the Leaf from the side](docs/img/anim-leaf-auto.gif) |
| DOOM with touch controls (parked only) | Boot animation “Leaf from the side”; there are also [leaves](docs/img/anim-liscie.gif), [witch](docs/img/anim-wiedzma.gif) and [“How dare you…”](docs/img/anim-howdare.gif) |

![An alert from Home Assistant at the top of the screen](docs/img/alert.png)

*An alert from Home Assistant, fetched through the car's modem (text in Polish: “Storm nearby”).
Screenshots are from the [leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator) (the
emulator does not draw the map, hence the black background under the alert); the battery screen
shows a few test CAN frames fed to the emulator.*

## What's next

- **Bluetooth OBD**: experiments with a Bluetooth OBD adapter, to show more live battery data than the unit's
  own bus provides.
- **DOOM from the steering wheel**, Tesla style. Flying is not planned.
- **Cheap Bluetooth ambient lighting** driven by the unit.
- **Live traffic through a "fake TMC"**: current traffic data fed to the navigation's factory TMC layer.
- **A few amateur radio surprises.**

## Want to help?

Have a ZE0 (or an AZE0), another firmware version, another country or an idea? Try leafmod on your car,
translate the screens, add a charger source for your country, port the patches to another version. Every
report from a car (works / doesn't, with the firmware version) helps. Issues and pull requests are welcome at
[wbielak-stack/OSM2Leaf](https://github.com/wbielak-stack/OSM2Leaf), which is also the easiest way to get in
touch.

## Thanks

leafmod would not exist without the work of **Marek Hobler ([neutrinus](https://github.com/neutrinus))**:
the **[OSM2Leaf](https://github.com/neutrinus/OSM2Leaf)** project (reverse engineering of the card, the CE
images, skins, the card lock and dozens of tools leafmod uses at every step), the
**[osm2clarion](https://github.com/neutrinus/osm2clarion)** fork that builds the maps, and the
**[leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator)** head unit emulator where every patch
is tested before it goes into a car. This repository is a fork of OSM2Leaf, made at the author's
suggestion and with his blessing. Thank you!

leafmod is not a competitor to **[OpenCARWINGS](https://github.com/developerfromjokela/opencarwings)**
(developerfromjokela) but a complement to it. OCW brought the car's connected services back (remote climate,
charging, TCU data), and leafmod builds on it: the Home Assistant channels are OCW custom channels, and the TCU
modem leafmod borrows is the one that normally talks to OCW. They work best together.

Further, in the order leafmod uses them:
- [albertbm/osm2clarion](https://github.com/albertbm/osm2clarion): the original Clarion map generator,
- [developerfromjokela/LeafSDTools](https://github.com/developerfromjokela/leafsdtools): the first card
  tools and the knowledge about the CMD42 lock,
- [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors and [Geofabrik](https://download.geofabrik.de/) (map data),
- [Piper](https://github.com/rhasspy/piper) and the `gosia` voice (Polish voice),
- [ozkl/doomgeneric](https://github.com/ozkl/doomgeneric), id Software (DOOM and its shareware release),
- the [Fira Sans](https://github.com/mozilla/Fira) and [B612](https://github.com/polarsys/b612) fonts (OFL).

## What works and where it was tested

Everything was built and is tested on firmware **X210ECNI.181** (part 470-2824-51). On other versions
the wizard checks what is possible by itself (see [compatibility](docs/en/compatibility.md)).

| Feature | Emulator | In the car |
| --- | :---: | :---: |
| OSM maps of Poland, Polish menus, skins, voice, icons | ✓ | ✓ |
| Battery screen + CAN logger (blue button) | ✓ | ✓ |
| TCU modem probe (connection, ping, HTTP) | — | ✓ |
| Phone voice assistant (AT+BVRA) | — | ✓ (limits on Gemini's side) |
| Home Assistant alerts | ✓ | ✓ |
| DOOM | ✓ | ✓ |
| Card self-lock and unlock from the menu | ✓ | to be confirmed |
| Cards with firmware other than .181 | ✓ (.181, X212ECNI.080) | — |

## Quick start

The easiest way: download the package from **[Releases](https://github.com/wbielak-stack/OSM2Leaf/releases/latest)**,
unzip it on Windows and run `uruchom.cmd`. You need WSL with Ubuntu (`wsl --install -d Ubuntu` in
PowerShell as administrator). The first run installs leafmod and asks for the `sudo` password.

Or by hand, in Ubuntu on WSL (Windows 10/11):

```
git clone https://github.com/wbielak-stack/OSM2Leaf ~/leaf/OSM2Leaf
bash ~/leaf/OSM2Leaf/leafmod/instaluj.sh
leafmod
```

The menus of the wizard are in Polish for now. Full instructions: **[installation](docs/en/installation.md)**,
then **[the wizard step by step](docs/en/wizard.md)**.

## Documentation

For users:
- [Installation](docs/en/installation.md): WSL, copy of the original card, first run
- [The wizard step by step](docs/en/wizard.md): maps, buttons, patches, writing the card
- [Buttons and programs](docs/en/buttons.md): what can go on which button
- [Card lock](docs/en/card-lock.md): first insertion, unlocking, recovery
- [Voice packs](docs/en/voice.md): Piper, Gemini, Amazon Polly, your own recordings, style prompt
- [Home Assistant: the Leafmod integration](docs/en/home-assistant.md): alerts, 12 V, OCW channels, logs from the car, trip panel
- [Home Assistant alerts](docs/en/ha-alerts.md): navigation bar, Cloudflare, test
- [DOOM](docs/en/doom.md): controls, exit, limitations
- [Compatibility with other firmware versions](docs/en/compatibility.md)
- [Not in Poland?](docs/en/other-country.md): maps, POI and chargers for another country
- [Questions and problems](docs/en/faq.md)

For those who want to develop leafmod or study the head unit:
- [Architecture](docs/dev/en/architecture.md): the card, images A and B, the build flow
- [Patch catalogue](docs/dev/en/patches.md): what and where each patch changes
- [Address search](docs/dev/en/addresses.md): patterns, compatibility rating, a new firmware version
- [Programs for the card](docs/dev/en/programs.md): building for WinCE/SH-4, ABI, screen, touch
- [Internet from the TCU modem](docs/dev/en/internet-tcu.md): RAS, Winsock, timings from the car, limits, ideas
- [Alert protocol](docs/dev/en/alerts-protocol.md)
- [Testing in the emulator](docs/dev/en/emulator.md)
- [Skins](docs/dev/en/skins.md): differences against the factory skin, fixes

History: [CHANGELOG.md](CHANGELOG.md). Licenses: [NOTICE.md](NOTICE.md).

## Safety and law

- The repository **contains no** Nissan, Clarion or Hitachi files. leafmod skins are stored as
  differences against the factory skin that the wizard reads from your card; without it they are useless.
  Code patterns are SHA-256 digests with short anchors.
- Do not publish a copy of your card, head unit memory dumps or the card PIN.
- The reverse engineering serves interoperability (your own maps and functions in your own car).
- Play the game only when parked. Button functions do not replace attention on the road.
