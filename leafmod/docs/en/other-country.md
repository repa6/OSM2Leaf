# Not in Poland? Maps, POI and chargers for your country

[Polski](../pl/inny-kraj.md) · [← README](../../README.en.md)

leafmod was made in Poland on Polish data, but most of it works in any European country. This page says
what you get straight away, what you set up yourself and what is not there (yet).

| Feature | Outside Poland |
|---|---|
| OpenStreetMap maps | ✓ any European country from Geofabrik (generated profile, experimental) |
| POI search (pharmacies, shops, fuel…) | ✓ from your country's OSM, categories to pick and your own |
| Chain icons on the map (Orlen, Biedronka…) | partly: the icon set is Polish; international chains (BP, Shell, Lidl, IKEA, McDonald's, Burger King, Kaufland) work everywhere |
| Battery screen, 12 V, trips, DOOM, buttons | ✓ unchanged (data from the car) |
| Home Assistant: alerts, logs, channels, weather | ✓ (Open-Meteo and the RainViewer radar are global) |
| Nearby chargers | ✗ Polish sources only for now (EIPA, Elocity), see below |
| Speed cameras from the CANARD list | ✗ Poland only; cameras from OSM work everywhere |
| Polish menu and voice | optional: Polish replaces Italian, the other factory languages stay |

leafmod's own screens (battery, chargers, logs) are in Polish only for now. Translating them is a good
first contribution: the texts live in a few C files under `zrodla/`.

## 1. A map of your country

In the wizard: **Mapy > Nowy zestaw > Kraj mapy > Inny kraj Europy** (Maps > New set > Map country >
Another European country). The list comes from the Geofabrik index. Then pick the area: the whole
country, regions, or a radius around a point (smaller area = faster build).

Poland has a hand-tuned osm2clarion profile. For other countries leafmod generates one
(`gen_profile.py` from osm2clarion), so:

- names with letters outside the Polish alphabet (ä, ø, é…) show as far as the unit's font allows; check a
  few towns;
- address search and tiling may need fixes; open an issue with the country and area if something is off.

The factory card is the European one, so the map has to be in Europe.

## 2. Your POI

The wizard patch **Wyszukiwarka POI z wybranych kategorii** (POI search from chosen categories; needs a
map set built in leafmod) takes POI from the same OSM extract as the map, so it works for any country.
Pick the categories in the wizard.

**Your own categories** (advanced):

1. Copy `leafmod/zasoby/poi/kategorie.toml` to `~/leaf/leafmod-dane/poi.toml`.
2. Add or change categories: OSM conditions plus the card's category code (the code list is in the
   file header), for example:

   ```toml
   [[kategoria]]
   id = "biergarten"
   nazwa = "Beer gardens"
   kod = 69                      # bar and pub
   osm = ["amenity=biergarten"]
   domyslnie = true

   [[kategoria]]
   id = "aldi"
   nazwa = "Aldi"
   kod = 35                      # supermarket
   osm = ["shop=supermarket,brand=Aldi Süd|Aldi Nord|ALDI"]
   marka = true                  # no name=: take it from brand=
   domyslnie = true
   ```

3. In the wizard, at the POI step: **Własny plik kategorii POI** (own POI category file) >
   `~/leaf/leafmod-dane/poi.toml`.

An object lands in the first category it matches, so put specific ones (a chain) before general ones.
`narzedzia/poi.py OSM.pbf out.json --kategorie poi.toml --lista` lists the file; without `--lista` it
counts the objects per category.

**Chain icons on the map** are a separate thing: the small badges on the map itself come from the Polish
set in `skins/green-grid/chain-badges/bicon-pl.txt` and the `poland.toml` profile. A chain of your own
needs a 30×30 picture and an entry in both files; see `chain-badges/README.md`.

## 3. Chargers

The **Nearby chargers** screen (and the "ladowarki" OCW channel in HA) uses two Polish sources today:
**EIPA**, the statutory register of Polish stations (connectors, power, prices, live status), and
**Elocity**, a Polish payment network. Outside Poland the catalogue is empty.

The card format (`WBLAD.BIN`) does not depend on the country: a record is a position, connectors with power,
prices and a description, so only the data source has to change. Candidates:

| Source | Coverage | Notes |
|---|---|---|
| **OpenStreetMap** (`amenity=charging_station`, `socket:chademo`, `socket:type2_combo`…) | all of Europe, from the map's own extract | no keys, no network while building; quality varies by country, no prices or live status |
| **Open Charge Map** | worldwide | free API key, good coverage, CC BY-SA |
| national registers (Germany's Ladesäulenregister, NDW in the Netherlands…) | one country | usually CSV/JSON downloads, sometimes with live status |

Live status on the screen (free/busy, current prices) comes only from EIPA today; with other sources the
screen shows the catalogue data.

If you want to help with chargers for your country, open an issue naming a source that works well there.
