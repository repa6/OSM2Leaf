# Questions and problems

[Polski](../pl/faq.md) · [← README](../../README.en.md)

**The unit shows the blue “SD UNLOCK NG” screen.**
The card is not locked to this car (e.g. freshly written, or unlocked from the menu). Lock it:
[first insertion of a new card](card-lock.md#first-insertion-of-a-new-card).

**The unit shows “NO SD CARD”.**
There is no card in slot B or the unit cannot see it. If you have no working card at all:
[if something goes wrong](card-lock.md#if-something-goes-wrong).

**The PC reader does not see the card or sees it empty.**
The card is locked. Unlock it in the car (Settings > Others > Unlock Map SD Card).

**The wizard says “IMPOSSIBLE” for the buttons.**
The card has firmware other than .181 and the patterns did not match. See [compatibility](compatibility.md).

**A button does nothing.**
- TALK short works only on the map screen.
- Check the program logs: `leafmod log` on a card in the reader, or on an image.
- The battery screen and DOOM stay in memory. After a failed start, switching the car off and on helps.

**The assistant wakes up but listens through the phone's microphone.**
That is how Gemini behaves on many phones; it is not the head unit. See [buttons](buttons.md#assistant-phone-limitations).

**An alert does not arrive.**
1. In HA the sensor “Leaf alerty ostatnie odpytanie” shows when the car last asked.
2. If never: check `wba.log` on the card. Code 403 means Cloudflare is blocking (Bot Fight Mode, a rule),
   301 a redirect to HTTPS, no connection the modem's signal or the SIM.
3. The key in HA and in `alerty.json` must be the same.

**The map build failed in the `ev` step.**
A known osm2clarion bug on .181 cards; leafmod finishes the build without the charging stations from that step.

**Can leafmod damage the head unit?**
leafmod does not write the unit's internal memory. Everything is on the card. The original card restores
the factory state.
