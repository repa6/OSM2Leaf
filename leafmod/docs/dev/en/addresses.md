# Address search and compatibility rating

[Polski](../pl/adresy.md) · [← README](../../../README.en.md)

Up to 0.5.3 the patches had X210ECNI.181 addresses hard-coded. Since 0.6.0 `narzedzia/adresy.py` finds
them on any card, and the wizard rates what is possible from that.

## Patterns (`narzedzia/sygnatury.json`)

Each patch location is a **code window** from a .181 card (`OKNA` in `adresy.py`). The generator
(`--generuj`) decodes the SH-4 instructions in the window and builds a mask:

- **kept**: instruction bytes and jumps inside the window, because the window moves as a whole,
- **masked**: displacement fields (`mov.l/mov.w/mova @(disp,PC)`, `bra/bsr`, `bt/bf`) that point
  outside the window, and constants inside the window that are addresses.

Constants the window refers to are stored **by meaning**:

| Kind | Meaning | Condition on another card |
| --- | --- | --- |
| `stub` | address of an import stub, e.g. `screenstate.dll!?SetVariableValue@…` | points at the stub of the same import |
| `str` | address of a string (ASCII or UTF-16), e.g. `"VR"` | points at the same string |
| `zdarz` | an event number compared with `r5` (`cmp/eq`), e.g. `SK_HWK_VR_LONG_PRESS` | the number of the event with the same name |
| `w16` | another 16-bit number | equal, or (if it is an event number) renumbered with the same name |
| `wsk` | another address in the module | range only (weak) |
| `stala` | a 32-bit number | equal |

The repository holds **no code bytes**. For each window it stores: the length, the mask, an **anchor**
(the longest unmasked run, at most 16 B) and the **SHA-256** of the window bytes after masking. The
anchor is searched for on the card, and every hit is checked against the digest and the meanings of the
constants. A pattern must match **exactly once**.

## Sources of information about the card

- modules, sections, imports: OSM2Leaf's `cerom.py` (`CERom`, `imports`, `exports`),
- import stubs: the pattern `01d0 0260 2b40 0900` + the IAT slot word (`mov.l @(1,PC),r0; mov.l @r0,r0; jmp @r0; nop`),
- `coredll.dll` is not in image A, but its export ordinals are fixed in CE 5 (`LoadLibraryW` = 528),
- **event and state names**: the table of pointers to names in ScreenStateCC's `.data` section, unpacked
  by `nk_decomp.py` (the kernel's own decompression routine run in the PySh4 emulator). An event number
  is the table index + 3. Check: known numbers from other versions (`ZNANE_ZDARZENIA`, e.g. .158:
  `SK_SCT_AGREE_CLICK = 0x08a4`). A state number: index relative to `AAUXBase` = 1.

## Output

`adresy.py CARD.img --json A.json` writes: the version, the result of each window (address or reason),
the patch addresses (`SEC_VA`, `SEC_OFF`, `LL_STUB`, `EVH_IAT`, `THUNK_POOL`, `AUTO_FLAG`, `CAVE1/2` with
their factory bytes, the `vr/ev/range/vrlong` sites, BT_MGR, unlock), event and state numbers, and the
**feature ratings**. The patches take this file: `leaf_hook.py --adresy`, `bt_bvra.py --adresy`,
`card_unlock.py --adresy`. Without `--adresy`, `leaf_hook.py` computes the addresses itself.

Rating:
- **pewne** (certain): version X210ECNI.181 and every window at the same place as on the reference card,
- **mozliwe** (possible): another version, all windows matched unambiguously, meanings agree,
- **niemozliwe** (impossible): a window did not match, matched several times, or the meanings disagree.

`lm/zgodnosc.py` adds the ratings of patches outside `adresy.py` (consent screen, stations, self-lock,
skin…) and handles consents in the plan (`plan["zgody"][key] = version`).

## Tests

```
python3 narzedzia/adresy.py --selftest CARD_181.img --osm2leaf ~/leaf/OSM2Leaf
```

On a .181 card every address found must equal the former constant (list in `selftest()`), and every
feature must be rated “pewne”. In addition, an image built with the searched addresses is compared with
an image from the version with constants: images A and B identical.

## A new firmware version: what to do

1. `leafmod info CARD.img`: the compatibility report.
2. “niemozliwe” windows: check in a disassembler (`cerom.py`, `objdump -m sh4`) whether the code is
   different or the pattern is just too tight, e.g. because of a `w16` constant that has another value
   in this version.
3. If the code is the same: adjust the window or the constant kind, regenerate the patterns from a .181
   card and check that `--selftest` still passes.
4. Test the patch in the emulator ([testing in the emulator](emulator.md)), then in a car.
5. Add the known event numbers of this version to `ZNANE_ZDARZENIA` (e.g. from the consent screen tool).
