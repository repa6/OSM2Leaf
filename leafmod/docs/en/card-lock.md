# Card lock

[Polski](../pl/blokada-karty.md) · [← README](../../README.en.md)

## Why

The head unit only reads a card **locked with a CMD42 password**, which is the PIN of that particular
unit (stored in its memory, not on the card). A card without a password, or locked to another car,
gives the blue **SD UNLOCK NG** screen and nothing on it starts: neither the map nor the button programs.
A PC card reader, on the other hand, only reads an **unlocked** card.

Without leafmod you need LeafSDTools to change this. leafmod has two patches that replace it:

- **Self-lock**: a new card locks itself to the car on first insertion, in software update mode,
- **Unlock from the menu**: Settings > Others > **Unlock Map SD Card**.

The PIN never appears on screen, in a log or on the card.

## First insertion of a new card

Update mode can only be started from a card that already works in this car (the old card or the original).

1. **Old, working card** in slot B. On the map: **MAP ×3, POWER ×2, MAP**, all within about 5 s
   (or a button with the “Service menu” function) → **Confirmation/Adjustment → Software Update** → start.
   The unit restarts.
2. The question “Do you wish to cancel the update?” appears. **Do not answer.** Take the old card out
   and put the new one into slot B.
3. Switch the car off and on. The **card lock screen** (BLOKADA KARTY MAPY) appears: after 10 s “LOCKED”
   (ZABLOKOWANA).
4. Touch **RESTART** or switch the car off and on. The map starts from the new card.

If after the restart the lock screen is back with “The card is already locked…”, the unit stayed in
update mode: touch RESTART. Beneath it is the factory “Yes” button of the update program, which clears
the update request and restarts the unit.

If you see “NOT LOCKED” (NIE ZABLOKOWANO): put the old card back and touch RESTART. Nothing changed in
the unit.

## Unlocking (to read the card on a PC)

**Settings > Others > Unlock Map SD Card > OK** → “Map card unlocked”. The maps keep working until the
car is switched off. After taking the card out, a PC reader can read it. To use it in the car again,
repeat the first insertion, steps 1–4.

## If something goes wrong

- **The original card** always brings the unit back to factory state: leafmod does not change the
  unit's internal memory. The only writes are factory calls (boot mode, the update's “Yes” button).
- **The unit is stuck in update mode**: put the original card in; the factory update program lets you
  cancel the update.
- **No working card at all** (lost, damaged): without one you cannot enter update mode. What remains is
  reading the PIN from the unit over the service port (opening the unit, see OSM2Leaf
  `docs/hardware/no-map-card.md`) or LeafSDTools with the unit's PIN.

`leafmod info IMAGE` shows whether an image has the self-lock.
