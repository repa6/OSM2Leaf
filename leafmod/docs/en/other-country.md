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
| Nearby chargers | ✓ from your country's OpenStreetMap (no prices or live status), see below |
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

The **Nearby chargers** screen takes its station catalog from the map set's country:

- **Poland**: EIPA (the statutory register: connectors, power, prices, live status) and Elocity (Lidl, Noxo,
  Interparking…), as before.
- **Any other country**: stations from **OpenStreetMap** (`amenity=charging_station`) in the same Geofabrik
  extract the map is built from. No API key or extra service, and the catalog refreshes with the map data.

Build a map of your country in the wizard and turn chargers on (the wizard patch "Ładowarki w pobliżu zamiast
fabrycznego wyszukiwania", nearby chargers instead of the factory search, or a steering-wheel button). From OSM it takes:

| OSM tag | On screen |
|---|---|
| `socket:chademo`, `socket:type2_combo` / `type1_combo`, `socket:type2`, `socket:type2_cable`, `socket:type1` | connectors (CHAdeMO, CCS, AC) |
| `socket:*:output`, plus `charging_station:output` when there is one connector type | power in kW |
| `capacity` (or the socket count) | number of points |
| `name`, `operator` / `network` / `brand`, `addr:*` | name, operator, address |
| `payment:credit_cards`, `payment:contactless`… | card payment badge |

Private (`access=private`), bicycle-only and disused stations are skipped. A station with no `socket:*` tags
stays in the catalog without connectors, so a connector filter (say CHAdeMO only) hides it.

What OSM does not have: **prices** and **live status** (free/occupied). Quality depends on how well stations
are mapped in your country; if a connector is missing, add it in OSM and it reaches the card on the next build.

To check the result on your PC before writing a card:

```bash
cd ~/leaf/osm2clarion   # environment with pyosmium
uv run python ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py osm ~/leaf/leafmod-dane/osm/germany-latest.osm.pbf -o /tmp/osm.json
python3 ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py zbuduj -o /tmp/WBLAD.BIN --katalog /tmp/empty --osm /tmp/osm.json
python3 ~/leaf/OSM2Leaf/leafmod/narzedzia/ladowarki.py pokaz /tmp/WBLAD.BIN 48.137 11.575
```

The "ladowarki" OCW channel in Home Assistant (a list with prices and status) stays Polish, since it depends
on live status. A better source for your country (Open Charge Map, a national register such as
Ladesäulenregister or NDW) can be added next to OSM; the card catalog format does not depend on the country.
Open an issue if you know one that works well where you live.
