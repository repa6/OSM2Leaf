# Compatibility with other firmware versions

[Polski](../pl/zgodnosc.md) · [← README](../../README.en.md)

leafmod was built on head unit firmware **X210ECNI.181** (part 470-2824-51). `leafmod info IMAGE` and
the compatibility report in the wizard show your card's version. Before building, the wizard checks the
source card and rates every patch:

| Mark | Rating | What the wizard does |
| --- | --- | --- |
| ✓ | works | version .181 and everything as on the card where the patches were tested in a car |
| ? | MAY work | another version, but the patch locations were found unambiguously; the wizard asks for consent |
| ✗ | IMPOSSIBLE | the patch does not match this version's code; the wizard skips it and gives the reason |
| = | already there | this change is already on the source card |

Consent to “MAY work” is stored in the plan together with the card version, so with a different source
card the wizard asks again. The original card always stays untouched.

## Known versions

| Version | Car | State |
| --- | --- | --- |
| **X210ECNI.181** (EU) | ZE0 | everything ✓, tested in a car |
| X210ECNI.158 (EU) | ZE0, original 2011 release | consent screen ✓ (OSM2Leaf tool); the rest to be checked |
| X210NBNI.147 (US) | US ZE0 | consent screen ✓; the rest to be checked |
| X212ECNI.080 | AZE0 (facelift), a different unit | buttons, autostart, unlock ✗; BT_MGR patch, stations, self-lock ? |

**Do you have another version?** Run `leafmod info` on a copy of your card and send the output (the
compatibility report, not the card image) in an issue in this repository. That is enough to check the
patches in the emulator. Do not send a card image or the PIN.

## How it works (in short)

The button, autostart, assistant and unlock patches do not use fixed addresses. Every patch location
has a pattern taken from a .181 card, and the wizard searches for it in your card's code. The pattern
has to match exactly once, and every reference has to mean the same as on .181: the same system
function, the same string, the same event. Details for developers: [address search](../dev/en/addresses.md).
