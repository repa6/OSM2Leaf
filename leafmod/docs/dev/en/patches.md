# Patch catalogue

[Polski](../pl/latki.md) · [← README](../../../README.en.md)

Addresses are for **X210ECNI.181**. On other versions `narzedzia/adresy.py` finds the same locations
([address search](addresses.md)). Every patch changes **both copies** of image A and recomputes `SUM4`.

## Buttons: `narzedzia/leaf_hook.py`

A button should load a program from the card (`LoadLibraryW("\SystemSD\wb.dll")`). The calling code has
to fit somewhere, so leafmod uses two dead handlers of the Japanese ETC system in ScreenStateCC (ETC
events never arrive in a European car):

- **CAVE1** `0x02b49cac` (handler of `SS_INTERRUPT_REDIRECT_ETCS_CC_ITR_CARD_OUT_INTERRUPT`, 112 B):
  `rts; mov #0,r0`, then trampoline 1 (`+0x04`: `r4 = path; jmp LoadLibraryW`) with the string
  `\SystemSD\wb.dll`, and trampoline 2 (`+0x38`) with `\SystemSD\wb2.dll`,
- **CAVE2** `0x02b49e28` (handler of `TIMEOUT_IMP_ETC_CARD_INSERT_ON_USE`, up to `0x02b49ecc`):
  trampoline 3 (`wb3.dll`, TALK held) and the autostart code.

`LoadLibraryW` is called through the module's import stub (`0x02b36180`).

| Site | Button | Change |
| --- | --- | --- |
| `vr` | TALK short on the map | the handler calls `SetVariableValue(118, "VR")`, which switches to the voice recognition screen. The `mov.l` loading the function address (`0x02b65b54`) → `mov r6,r0`, and the constant holding the address of the “VR” string (`0x02b65e18`) → the trampoline address. So the call lands in the trampoline |
| `ev` | ZERO EMISSION | the same at `SetVariableValue(118, "EvMenu")`: `0x02b476d8` → `mov r6,r1`, constant `0x02b4772c` |
| `range` | blue | the common handler of `SK_HWK_ARRIVE_AREA_CLICK`, `SetVariableValue(92, "false")`: `0x02b6c914` → `mov r6,r1`, the “false” constant `0x02b6cb9c` → trampoline, and the call that shows the range (`jsr @r3`, `0x02b6c926`) → `nop` |
| `vrlong` | TALK held | the `SK_HWK_VR_LONG_PRESS` block (`0x02b65ba2`, 10 B) → `mov.l @(slot),r0; jsr @r0; nop; bra epilogue; nop`. The slot `0x02b65be0` (a pair of constants `0x161/0x15f` used only by this block) gets the address of trampoline 3, and the jump goes to the function's “return 1” epilogue (`0x02b65b12`) |

When two buttons have different functions (`--site2`), the constant at their site points to trampoline 2.

## Autostart (alerts): `leaf_hook.py --site auto`

All calls of `StateContext::EventHandler` in ScreenStateCC go through the import stub `0x02c89b54`
(`mov.l @(pool),r0; mov.l @r0,r0; jmp @r0`, pool `0x02c89b5c` = IAT slot `0x01cd81e4`). The patch
points the pool at a word in CAVE2 (`0x02b49e8c`) that holds the address of the autostart code
(`0x02b49e60`). The autostart code:

1. if the flag (`0x01cfaff0`, the unused tail of the last `.data` page) ≠ 0 → jump to the real
   EventHandler,
2. otherwise sets the flag, saves `pr`, `r4`, `r5`, reserves the 16 B argument area (MS SH-4 ABI) and
   calls `LoadLibraryW("\SystemSD\wba.dll")`,
3. restores the registers and jumps to EventHandler through the IAT, so the battery screen's IAT hook
   keeps working.

The program is loaded once per head unit start, on the first UI event. A missing `wba.dll` causes no
further attempts. The autostart needs the CAVE2 entry to be `rts` (as with `vrlong`), so it runs after
the button patch.

## Assistant: `narzedzia/bt_bvra.py`

BT_MGR sends HFP AT commands to the BT module through `HOST_HFP_CUSTOM_CMD_REQ` (`0x59`). The text of
command no. 1 (IOCTL `0x801920e4`, `bt_hfp_rap_sendCustomCmd`) is assembled character by character by
function `0x036799f4` (`mov #char,r0; mov.b r0,@(n,gbr)`). The factory text is `AT+CIND=?`. The patch
changes 5 `mov #imm` constants (`0x03679a84…0x03679a9e`) so this entry sends `AT+BVRA=1` (same length).
It is triggered by `wb_asystent.dll`.

## Unlock from the menu: `narzedzia/card_unlock.py`

A port of OSM2Leaf's `ze0_mapcard_unlock.py` (target .158) to .181. The Settings > Others
> “Initialisation of Map SD Memory Card” entry in Navi.exe:

1. the string `L"DSK8:"` (`0x1cec58`) → `L"DSK1:"`: work on the map card (slot B), not slot A,
2. `0x4bf1be` `jsr @r3` (check of the slot A card) → `mov #0,r0` (“card OK” without touching a card),
3. `0x4ddd5a` `tst r2,r2` → `clrt`,
4. `0x4ddd6e` → `bra 0x4ddd94; nop`: after `CLR_PWD` skip zeroing and formatting.

**`--veup`** (.181 only; the wizard adds it with the self-lock): edit 4 is different. In the skipped
code (`0x4ddd6e`) there is `r4 = path; jsr LoadLibraryW` (Navi.exe import `0x53ac34`) and
`bra 0x4ddd94` with `r0 = 1`. The path `L"\\SystemSD\\wbveup.dll"` lies at `0x55d500`, in the tail of the
`.text` page past `vsize` (`0x55d40a`): the page is mapped, the code does not use it. `wbveup.dll`
(source `zrodla/veup.c`) does what the factory NaviSetCC code does (`0x2e47e8c`, `0x2e47edc`,
`0x2e482d2`): reads block 66 through `FMD1:` (`0x80112000`), checks the `VEUP` header, sets the word
`+0x10 = 0x005A`, the byte sum of `0..0xFF` as u16 at `+0x100`, erases the block (`0x8011200c`,
`{66, 1}`), writes `0x102` B (`0x80112004`, `{66, 0x102, buffer, &len}`) and compares after reading it
back. It does not call NaviSetCC's functions, because NaviSetCC runs in another process than Navi.exe.
Checked in the emulator: only block `0x3b0000` changes, the next start goes into update mode, and the
self-lock closes it by itself.

The text “Unlock Map SD Card” (Polish: “Odblokuj kartę SD z mapami”) is written into the skin by
`narzedzia/skn_teksty.py` (OSM2Leaf's `aui_translate.py` engine; in .181 the text table is at a different
address than in .158, so it is searched for).

## Self-lock: `narzedzia/card_selflock.py` + `zasoby/exe/wblock.exe`

The OSM2Leaf tool replaces `PRGUpdate.exe` in both image B banks with `wblock.exe` (source
`zrodla/wblock.c`, a port of OSM2Leaf's MapCardLock). In update mode the program:

1. calls `CApi_SetBootMode(0)` (in the car this is not enough, see step 5),
2. waits up to 20 s for `DSK1:` to appear (checking too early took a locked card for one without a password),
3. reads the PIN (`FMD1:` IOCTL `0x80112000`, block 5, `+0x100`, 16 B, like LeafSDTools),
4. if the card has no password: after 10 s `SET_PWD` on `DSK1:` and a check. A card with a password is
   left alone,
5. the RESTART button lies over the factory “Yes” of the UpdateMng program, which clears the VEUP record
   (`0x5A` → `0xFFFF`) and restarts the unit. After 8 s the program sends that touch itself, the way
   kepdrv does: `WM_LBUTTONDOWN/UP` at `(269, 391)` to the window of class `AUIAPP`. UpdateMng has no
   window of its own, and `mouse_event` does not reach it.

The PIN never goes to the screen, a log or the card.

## GPS clock: `zrodla/czas.c` (`wbczas.dll`) + `zrodla/start.c` (`wb_start.dll`)

The GPS receiver reports a date 1024 weeks back (10-bit week number); in 2026 the unit thinks it is
2007. `navdrv.dll` (NK1 in the unit flash, VA `0x03cf4988`; the same code in card image B at
`0x039e4988`) calls `SetSystemTime` for every date frame from the receiver (bytes `+0x10…+0x15`)
through the import thunk `0x03cf6ea8` and import slot `0x01fac070` (navdrv's data section in RAM).

The autostart (`leaf_hook --site auto`) loads `wba.dll` = `wb_start.dll`, which registers
`\SystemSD\wbczas.dll` as a driver (`RegisterDevice("WBC", 1, ...)`) and loads the alerts
(`wbalert.dll`). The device manager loads the driver into its own process, the one with `navdrv.dll`.
`WBC_Init` finds the navdrv function by its first 64 code bytes (known addresses, then the ROM module
area 0x02000000-0x04000000), reads the thunk from `+0x8a` and the import slot from the thunk, checks
that the slot points to coredll's `SetSystemTime` and writes `wbc_settime` there.

`wbc_settime`: year 1980–2018 → +1024 weeks (`0x1600A391000000` × 100 ns, up to 3 times), then the
real `SetSystemTime`. One word in RAM changes; without the card the unit works as before. When the
code or import slot does not match, nothing changes. Log `\SystemSD\wbczas.log`.

Emulator: `-M clarion-qy7,gps=on,gps-rollover=on` sends frames dated 7168 days back; with the card the
log shows `GPS podal 2007-05-09 ... / ustawiam 2026-12-23 ...`. LeafSDTools Companion ("Fix GPS
Time Rollover") fixes the same, but by changing `navdrv.dll` in the unit flash (NK1).

## Other patches (OSM2Leaf tools)

| Patch | Tool | Where |
| --- | --- | --- |
| Consent screen | `narzedzia/ze0_consent_181.py` (from OSM2Leaf + .181 numbers: `SK_SCT_AGREE_CLICK 0x08ab`, `SK_OTH_SCREEN_UNLOCK 0x0896`) | ScreenStateCC, consent state handler |
| Petrol stations | `landmark_kinds.py` | setting block 0 in image A |
| Chain icons | `bicon_badges.py` + `imgpatch.py` | `BICON001/BICON001.DAT` on FAT |
| Leaf marker | `rom_png.py replace` | PNG pictures in image A |
| Skin | `skin_recolour.write_back` + `skn_delta.py` | `substance.skn` in TFAT16 |
| Voice | `gid_voice.py` (Piper), `speech_swap.py`, `imgpatch.py` | `SPEECH/IT/…` (and `BE`) on FAT |
| Animation | `opng.py card --write` | `OPNG/MKR_OPNG/NISSAN/OIXXEVNI.001` on FAT |

## Button programs: parameters

The wizard writes a `WBn.TXT` file next to each program (comma-separated numbers, decimal or `0x…`):

| Program | Parameters |
| --- | --- |
| `wb_kanal.dll` | channel number, state `CWS_INFO_FAVORITE_CHANNEL_LIST_INI` (114), event `SK_SCT_FAVORITE_LIST_CLICK` (`0x9b2`) |
| `wb_leafspy.dll` | event of the button that toggles the screen (e.g. `0x86a`), IAT slot of `EventHandler` (`0x01cd81e4`), reversing camera on/off events (`0x68`, `0x67`; the screen hides while the camera is shown) |
| `wb_zdarzenie.dll` | list of events to send: `SK_HWK_MAP_CLICK` (`0x872`), `SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK` (`0xbaf`) |

The values in brackets are for .181. On another version the wizard writes the numbers found by event
name; without the file the programs use the .181 values.
