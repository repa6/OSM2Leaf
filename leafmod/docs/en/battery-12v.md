# 12 V battery

The battery screen has a second tab (“12 V” in the header, touch to switch) for the 12 V battery:
voltage, whether the DC-DC converter is charging it, a chart since the radio started and the voltage
of recent starts. Warnings show in the bar at the top of the screen (the same as Home Assistant
alerts, labelled “AUTO”).

![12 V screen](../img/akumulator-12v.png)

## Where the data comes from

- Voltage: frame `0x625` (body control module), byte 2, in 1/16 V steps. The public Leaf bus
  description does not know this byte; it was recognised from a CAN probe log: 11.6 V before READY,
  14.3–14.75 V after READY (DC-DC charging), 12.9 V after about 9 minutes (maintenance).
  **Check it once with a multimeter** on the terminals (ignition without READY, and READY); if it
  differs, fix `skala` in `wb12v.cfg`.
- READY: frame `0x50a`, byte 0, bit 7.
- The radio only sees the battery while it runs itself (ignition on). A parked, switched-off car is not seen.

## Warnings

Each at most once per radio start. Defaults (`wb12v.cfg` key in brackets): weak before READY
< 11.5 V (`start_uwaga`, warning), flat before READY < 11.0 V (`start_alarm`), DC-DC not charging:
40 s after READY (`czas_ladowania`) still not above 13.2 V (`ladowanie_min`), too low in READY for
30 s < 12.5 V (`niskie`), too high for 5 s > 15.2 V (`wysokie`). The voltage before READY is
measured under the ignition load, so it is lower than the resting voltage; the trend over starts
matters more than one reading.

## Files on the card

`WB12V.TXT` (one line per start: date, before-READY and peak charging voltage in hundredths of a
volt, alarms), `wb12v.cfg` (optional thresholds, template `zasoby/wb12v.cfg.przyklad`; leafmod copies
`~/leaf/leafmod-dane/wb12v.cfg`), `WB_CAN.TXT` (`12V ...` lines).

The screen and warnings work with the patch “Battery status as the default screen” (the program runs
from start). Without Home Assistant alerts leafmod installs the warning bar on its own, without network settings.

## Home Assistant

With HA alerts (the [Leafmod](home-assistant.md) integration; formerly `leaf_alerty` 1.1.0+) the car adds the 12 V data to every
request: entities `sensor.leaf_12v_napiecie`, `sensor.leaf_12v_przed_ready` (once per start, with
`srednia_5`, `srednia_poprzednich_5` and the list of starts), `sensor.leaf_12v_szczyt_ladowania`,
`sensor.leaf_12v_stan`, and events `leaf_12v_start`, `leaf_12v_alarm`. An older integration rejects a
request with 12 V data; the car notices (404) and carries on without it.
