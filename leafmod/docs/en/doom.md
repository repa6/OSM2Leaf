# DOOM

[Polski](../pl/doom.md) · [← README](../../README.en.md)

Yes, DOOM runs on the Leaf's navigation. **Only when parked.**

Choose the **DOOM** function for one of the buttons. The wizard puts a `DOOM` folder on the card with
`doom.exe` (a [doomgeneric](https://github.com/ozkl/doomgeneric) port, sources in `zrodla/doom/`) and
`doom1.wad`. This is shareware release 1.9, the first episode; id Software allows it to be redistributed
unmodified.

## Controls (touch, one finger)

```
┌────────┬─────────────────────────────┬────────┐
│  ESC   │                             │ WEAPON │
├────────┤      upper: forward         ├────────┤
│  turn  │                             │  turn  │
│  left  │   CENTRE: fire + use        │ right  │
│        │      lower: back            │        │
└────────┴─────────────────────────────┴────────┘
```

- **Centre**: fire and “use” (doors, switches); in menus: select (Enter) and confirm (y).
- **Above / below** the centre: forward / back.
- **Left / right** part of the screen: turn; the corners of the middle area combine moving and turning.
- **Top left corner**: ESC (game menu). **Top right corner**: next weapon.
- Dragging the finger changes direction without lifting it.
- A panel key (e.g. MAP) works as ESC in the game.

**Exit:** ESC (top left) → Quit Game → centre of the screen. The game closes and the map comes back.

## Limitations

- No sound.
- Saved games go to the card (`DOOM\.savegame\`).
- **Do not press the DOOM button during a game.** The launcher would then be loaded twice, and until the
  unit restarts another press will not start the game.
- The navigation keeps running underneath and comes back after the game.
