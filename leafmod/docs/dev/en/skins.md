# Skins

[Polski](../pl/skorki.md) · [← README](../../../README.en.md)

The navigation skin is `substance.skn` in the card's TFAT16 volume (AUITK format, described in OSM2Leaf
`docs/format/skins.md`). leafmod has three skins: **Polish** (Polish texts, factory colours), **olive**
and **graphite** (flat). They are stored as **differences** (`zasoby/skorki/*.skd`,
`narzedzia/skn_delta.py`): an XOR against the X210ECNI.181 factory skin, zlib-compressed, with SHA-256
sums of the base and the result. The wizard reads the factory skin from the card, applies the difference,
checks the sum and writes the result (`skin_recolour.write_back`). On a card with another skin the
difference does not apply, and the wizard reports it.

A new difference: `skn_delta.py zrob FACTORY.skn NEW.skn NEW.skd`.

## Olive and graphite fixes (2026-12-22)

Scripts in `zrodla/skorka/` (working tools, with paths from the author's machine):

- list and button bars are made of three pieces; 14 middle pieces had a different gradient than the
  ends, which showed as steps. The middle is rebuilt from the edge of the left piece (`fix_mid.py`),
- 62 RGB565 pictures had lost the transparency key colour `0x03FF`, so squares and blocks were drawn,
  e.g. in the bottom left corner of the map (`fix_key.py`),
- the map clock background (picture 1583) is back to the factory navy, because the program draws the
  clock frame from its own memory, always in blue (`fix_clock.py`),
- 107 pictures of format `0x37` (the “Map Menu” buttons, bars, shadows, background) are **X1R5G5B5**, not
  RGB565: bit 15 means semi-transparency (about 65%). Both skins take them from the factory ones and keep
  the transparency bit and the `0x03FF` key (`a1555.py`),
- graphite is olive with the olive hue replaced by an almost neutral, slightly cool graphite at the same
  brightness. Functional colours (orange selection, battery, signs) stay (`grafit.py`).

The turquoise shadow under the map menu buttons and the blue clock frame are drawn by the navigation
program itself, not the skin, so they are the same in every skin.

## POI categories (ICADM001)

The points-of-interest category lists are not in the skin but in the map data:
`REFER001/ICADM001.DAT` (.cmp/.ind, zlib in 64 KiB blocks). The frame table is as in ICODE: kind-0
frames are category trees, one per language (2 English, 4 French, 5 German, 6 Spanish, 7 Italian,
8 Portuguese, 10 Dutch), 63 top categories and 272 nodes, row `>HHIHH` (length | 0x8000 no sublist,
name length, sublist offset, count, code) plus a Latin-1 name. The codes (petrol 2 with chains
400–480, hotels 5 with chains 3500–3618, restaurants 6 with cuisines 901–938) are shared by all
languages.

`narzedzia/poi_nazwy.py` rewrites the Italian frame (the slot of the Polish UI) with Polish names:
codes, order and chain names unchanged, the other frames checked byte for byte. Polish letters go
into Latin-1 symbol slots (osm2clarion `MAP_SLOTS['pl']`) when the card font has them (`map_font`),
otherwise plain letters. When the frame grows, the later frames move by 0x800 sectors.
