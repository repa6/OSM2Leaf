# Buttons and programs

[Polski](../pl/przyciski.md) · [← README](../../README.en.md)

## Which buttons

| Button | Factory | Notes |
| --- | --- | --- |
| TALK short (on the map screen) | voice recognition | stays factory on other screens |
| TALK held (on the map screen) | “not available” message | separate slot, always available |
| blue range button (steering wheel) | shows the range | |
| ZERO EMISSION (panel) | Zero Emission menu | |

**Limit:** TALK short, blue and ZE together can have at most **two different** functions. Two buttons
with the same function use one slot. TALK held has its own slot. The reason is technical: the code that
loads programs from the card fits in Navi.exe in only two unused places (left over from the Japanese ETC
system). The battery screen can be on one button only, and so can the chargers screen (neither on TALK held).

## Functions

| Function | What it does | File on the card |
| --- | --- | --- |
| **Battery screen + CAN logger** | a mini LeafSpy on the navigation screen: SoC, GIDs, kWh, distance to LBW/VLBW, temperatures; “Zamknij” in the top right corner (touch) and the radio buttons (MAP, MENU, TEL...) hide the screen; at the bottom three bars: drive power as a share of the available power, regeneration as a share of the available regeneration (both limits from frame `0x260`, as on the cluster), climate/heating as a share of 7 kW (`0x510`); on the right energy since start: drive, regeneration and other than driving (for now climate/heating only). The drive power scale (0.162 kW per `0x260` unit) is still to be checked: for that the screen writes `WBFAST.TXT` (frames `0x260` and `0x510` and GIDs every 100 ms, up to 20 MB); press again to close. It disappears while the reversing camera picture is on (and comes back after reversing). Every second it writes changed CAN frames to `WB_CAN.TXT`. Second tab “12 V”: the 12 V battery, DC-DC charging and warnings ([details](battery-12v.md)) | `wb_leafspy.dll` |
| **Chargers nearby** | the 7 nearest charging stations: straight-line distance and direction, name, operator, address, connectors with power (CHAdeMO in green). No Home Assistant and no internet: the wizard writes a station catalogue (EIPA + Elocity, about 6,000 stations, about 550 KB) to the card as `WBLAD.BIN`; the position comes from the navigation GPS (without a fix: the last saved one). Refreshes every 5 s. While the screen is open it owns the touch: connector switches at the bottom (saved on the card), touching a station opens its details (connectors with power, points, terminal, AC/DC prices from the catalogue date), “Zamknij” hides the screen. In the wizard you pick the default connectors; for a Leaf ZE0: CHAdeMO, AC with a Type 2 socket (own cable) and AC with a Type 1 cable. A Type 2 cable tethered to the post does not fit a ZE0. The battery screen button hides this screen and the other way round. While the screen is open the program asks over the TCU modem for live status (HTTPS through its own TLS, BearSSL): EIPA (the 30 nearest pools with a free point) and Elocity (port states within about 17 km; the wizard writes the portal API key to the card as `WBLAD.KEY`), every 3 minutes; the list shows “wolne” (free), “zajęte” (occupied), “brak wolnych” (none free), “nieczynna” (out of order). EIPA station details load when touched: free and occupied points and current prices. The screen can also replace the factory charging station search (patch “Chargers nearby instead of the factory search”: Destination > Charging Station and ZE > Nearby Stations); then the program starts from the card and no button is needed | `wb_ladowarki.dll` |
| **CARWINGS channel N** | opens favourite channel N (Information > Favourite Channels), e.g. an OpenCARWINGS channel | `wb_kanal.dll` |
| **Phone voice assistant** | sends `AT+BVRA=1` to the phone, the standard hands-free command that wakes the assistant (Siri, Gemini) | `wb_asystent.dll` + BT_MGR patch |
| **Service menu** | System Diagnostic Menu in one press instead of MAP×3, POWER×2, MAP | `wb_zdarzenie.dll` |
| **Modem probe** | TCU modem test: RAS, `AT+CSQ`, `AT+COPS?`…, connection, ping, DNS, page download; output in `WBn.LOG` and `WBNET.HTM` | `wb_modem.dll` |
| **BT/USB probe** | diagnostics for leafmod development | `wb_sonda.dll` |
| **OBD adapter probe (Bluetooth)** | tests whether the radio connects to a classic OBD adapter (ELM327, SPP) while the phone stays connected: device search, the adapter's services, pairing with a list of PINs (default 1234, 0000, 6789, 1111), a serial link over the DUN profile (`COM8:`) and ELM327 commands (`ATZ`, `ATI`, `ATRV`, `0100`). The wizard writes the adapter address and PINs to `WBOBD.TXT`; without an address the probe only searches. The screen shows the current step and the last log lines; “Zamknij” hides it while the probe keeps running, after the end the screen stays for 60 s. One run takes up to about 4 minutes, the full result is in `WBOBD.LOG`. Nothing is stored in the radio permanently except a possible pairing with the adapter | `wb_obd.dll` |
| **DOOM** | see [DOOM](doom.md) | `wb_doom.dll` + `DOOM\` |

### Assistant: phone limitations

The head unit acts like a Bluetooth headset: the phone reacts as to a headset button. Since September
2026 Google has replaced the Assistant with Gemini, which on many phones (e.g. Samsung) listens through
the phone's microphone, not the car's, after waking up, and asks to unlock a locked screen. A voice
conversation (Gemini Live) does go through the car. Another default assistant, e.g. Perplexity, is an
alternative. There is no way to stop the assistant from the car (`AT+BVRA=0`).

### Modem probe: data use

The probe uses a few kB on the SIM in the TCU. The ZE0 modem is 2G (GPRS); check how your operator
charges data outside a bundle.

## Files on the card

| File | What it is |
| --- | --- |
| `WB.DLL`, `WB2.DLL`, `WB3.DLL` | programs loaded by buttons (`WB3` always by TALK held) |
| `WB.TXT`, `WB2.TXT`, `WB3.TXT` | program parameters: channel number, event numbers, memory address (written by the wizard) |
| `WB_CAN.TXT` | battery screen and CAN logger log |
| `WBLAD.BIN`, `WBLAD.CFG`, `WBLAD.KEY`, `WBLAD.POS`, `WBLAD.LOG`, `WBLAD.NET` | station catalogue, chosen connectors, Elocity key, last GPS position, chargers screen log and connection log |
| `WB.LOG` etc. | logs of the channel, assistant and probes |
| `WBSONDA.TXT` | BT/USB probe output |
| `WBA.DLL`, `WBA.CFG`, `wba.log`, `wba.cnt` | HA alerts (autostart), configuration, log, start counter |
| `wblock.log` | self-lock log (no PIN) |
| `DOOM\` | DOOM: `doom.exe`, `doom1.wad`, `doom.log`, saved games |

Get the logs from a card in the reader with `leafmod log /dev/sdX`, or from an image. The card in the
reader must be unlocked ([card lock](card-lock.md)).
