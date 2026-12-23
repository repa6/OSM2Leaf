# Architecture

[Polski](../pl/architektura.md) · [← README](../../../README.en.md)

This page describes the card, how the head unit starts it, and the build flow in leafmod. Most of the
format knowledge comes from [OSM2Leaf](https://github.com/neutrinus/OSM2Leaf) (`docs/`); this page
covers only what leafmod needs, plus what was added while working on X210ECNI.181.

## Head unit

Clarion QY7 (Nissan Leaf ZE0, 2011–2013): a Renesas processor with an SH-4 core, Windows CE 5. The NOR
flash in the unit holds the boot loader, the kernel and the unit data (the PROD block with the card PIN).
The whole application system (Navi.exe, ScreenStateCC.dll, BT_MGR.dll etc.) **is loaded from the card**.
That is what makes it possible to change the unit's behaviour without touching its memory.

## Card (SDC08-EVEUR, 8,057,257,984 B)

| Offset | Contents |
| --- | --- |
| `0x0` | MBR (one FAT32 partition) |
| `0x200000` | **image A**, copy 1: `SUM4` header (length, sum), then a CE ROM with the navigation system modules |
| `0x2000000` | image A, copy 2 (identical; copy offset `0x1e00000`) |
| `0x3e00000`, `0x4800000` | **image B**: two banks of the update kernel with `PRGUpdate.exe` |
| `0x5200000` | image C (not needed by leafmod) |
| `0x6400400` | FAT32 partition (`\SystemSD\` in the unit): maps, speech, icons, our programs and logs |
| `0x1C8400400` | TFAT16 volume with the skin `substance.skn` |

The firmware version is in the image A header: the name (`X210ECNI.181`) at `+0x16`, the part number
(`470-2824-51`) at `+0x50`. Every change to image A or B requires recomputing the `SUM4` sum of that
copy; the patch tools do this.

## Operating modes

- **Normal**: the kernel from NOR checks the card and unlocks it with the PIN (CMD42). A card without a
  password gives “SD UNLOCK NG”. Then it loads image A and starts the navigation.
- **Update**: started from the service menu. It writes a request into NOR (the VEUP record at
  `0x3b0000`, byte `+0x10` = `0x5A`); after a restart the kernel runs image B, i.e. `PRGUpdate.exe`,
  which accepts a card **without** a password. The self-lock is built on this: leafmod replaces
  `PRGUpdate.exe` with `wblock.exe`.

## Modules that matter to leafmod

| Module | Role |
| --- | --- |
| `Navi.exe` | the navigation application (a process), including the card settings menu |
| `ScreenStateCC.dll` | the screen state machine: events (`SK_*`), transitions, reactions to buttons |
| `ScreenState.dll` | the state machine engine (`StateContext::EventHandler`, `SetVariableValue`…) |
| `BT_MGR.dll` | Bluetooth: HFP, AT commands to the phone |
| `kepdrv.dll` (NOR) | touch panel and keys: posts `WM_LBUTTON*`/`WM_KEY*` to the window of class `AUIAPP` |
| `Vehicle.exe` | car CAN data (a “last frame of each ID” table) |

## Build flow (`lm/karta.py: zbuduj`)

1. Source: an osm2clarion map set (`~/leaf/mapy/*.img`) or the copy of the original card.
2. **Compatibility** (`lm/zgodnosc.py`, `narzedzia/adresy.py`): card version, patch locations, event
   numbers, ratings ✓ ? ✗ =, consents from the plan.
3. A working copy (sparse, `cp --sparse`).
4. Patches in a fixed order: consent screen → skin → icons → stations → marker → unlock (+ texts) →
   voice → animation → buttons (+ programs, parameters, BT_MGR, DOOM) → alerts (the autostart must come
   **after** the buttons) → self-lock (image B, last).
5. Checks: every patch has a `--check`/`--verify` mode; at the end the image size and the MBR.
6. A copy for Windows and the plan saved with the build date.

Every step goes to the log `~/leaf/karty/NAME.log`.

## Code

| Path | What |
| --- | --- |
| `leafmod.py`, `lm/` | the wizard (`dialog`/`whiptail` menus, plans, build, writing) |
| `lm/zgodnosc.py` | compatibility ratings for the wizard |
| `narzedzia/` | image patches: `leaf_hook.py`, `bt_bvra.py`, `card_unlock.py`, `card_selflock.py`, `skn_teksty.py`, `skn_delta.py`, `adresy.py` + `sygnatury.json`, `ze0_consent_181.py` |
| `zrodla/` | programs for the card (C, SH-4) and `mkpe.py` (build into a WinCE PE) |
| `zasoby/` | built programs, skin differences, animations, texts, DOOM |
| `ha/` | the Home Assistant integration for alerts |

OSM2Leaf tools (`../tools/`) are used directly: `cerom.py`, `nk_decomp.py`, `skin_recolour.py`,
`opng.py`, `imgpatch.py`, `gid_voice.py`, `rom_png.py`, `landmark_kinds.py` and others.
