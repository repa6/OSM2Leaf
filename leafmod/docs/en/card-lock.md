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
4. After another 8 s the unit “presses” the factory “Yes” button of the update program by itself
   (beneath the RESTART button): it clears the update request and restarts the unit. The map starts
   from the new card. You can also touch **RESTART** straight away.

Since 0.6.1 the lock screen waits until the card is ready before checking its password (before, it
sometimes took an already locked card for one without a password and showed an error), and it leaves
update mode by itself. `CApi_SetBootMode(0)` alone did not do that in the car.

If you see “NOT LOCKED” (NIE ZABLOKOWANO): put the old card back and touch RESTART. Nothing changed in
the unit.

## Unlocking (to read the card on a PC)

**Settings > Others > Unlock Map SD Card > OK** → “Map card unlocked”. The maps keep working until the
car is switched off. Switch off and take the card out: a PC reader can read it.

**On X210ECNI.181 with the self-lock** (since 0.6.1) unlocking also sets the software-update request,
the same way the factory service menu does (the VEUP record in the unit's memory, word 0x5A; done by
`wbveup.dll`, log in `wbveup.log`). When you put the card back, the unit enters update mode on the next
start, the lock screen locks the card and restarts the unit by itself. You need neither the old card
nor LeafSDTools. Note: until the card is back, the unit enters update mode on every start. Put back
**the same leafmod card** (with the self-lock image B), not the original. If you want to use the
original card, answer “Yes” to “Do you wish to cancel the update?”.

On other versions (or without the self-lock), to use the card in the car again after unlocking,
repeat the first insertion, steps 1–4.

## If something goes wrong

- **The original card** always brings the unit back to factory state: leafmod does not change the
  unit's internal memory except the update request: unlocking from the menu writes it (the VEUP record,
  as the factory service menu does), and the update's factory “Yes” button clears it.
- **The unit is stuck in update mode**: put the original card in; the factory update program lets you
  cancel the update.
- **No working card at all** (lost, damaged): without one you cannot enter update mode. What remains is
  reading the PIN from the unit over the service port (opening the unit, see OSM2Leaf
  `docs/hardware/no-map-card.md`) or LeafSDTools with the unit's PIN.

`leafmod info IMAGE` shows whether an image has the self-lock.
