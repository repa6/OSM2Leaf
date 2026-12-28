# Home Assistant: the Leafmod integration

[Polski](../pl/home-assistant.md) · [← README](../../README.en.md)

One HA integration holds everything the leafmod card needs on the home side:

- **alerts in the navigation** and **12 V battery** data from the car's polls ([alerts](ha-alerts.md), [12 V](battery-12v.md)),
- **OpenCARWINGS channels**: home, gate, preheat, weather (home and here), nearby chargers,
- **logs from the card** sent from the car with the "Send logs to HA" screen, a trip report and a
  **Leafmod** sidebar panel.

It replaces the old `leaf_alerty`, `leaf_kanaly` and the `leaf_kanaly` AppDaemon app. No AppDaemon and
no YAML: everything is set in the HA UI.

## 1. Installation

**HACS**: HACS > Integrations > ⋮ > Custom repositories > this repository
(`https://github.com/wbielak-stack/OSM2Leaf`), category "Integration", then install **Leafmod**.
**Manually**: copy `custom_components/leafmod` to `config/custom_components/`.

Restart Home Assistant, then **Settings > Devices & services > Add integration > Leafmod**. Empty
fields make HA generate a new key (64 hex characters, the same as in `~/leaf/leafmod-dane/alerty.json`)
and a channel token (part of the channel URLs in OpenCARWINGS). Both can be viewed and changed later
under **Configure**.

## 2. Moving from the old integrations

1. Install Leafmod **without** removing `leaf_alerty`/`leaf_kanaly` yet, restart HA.
2. Add Leafmod and keep **Take over the key and token from the old integrations** on. The card and
   the OCW channel URLs stay as they are.
3. Remove `custom_components/leaf_alerty`, `custom_components/leaf_kanaly`, their YAML entries and the
   AppDaemon app, restart HA.

Entity ids (`sensor.leaf_12v_*`, `sensor.leaf_alerty_*`, `button.leaf_testowy_alert`), events, the old
URLs and - with the **compatibility** option - the services `leaf_alerty.wyslij`/`usun` keep working.
New service names: `leafmod.wyslij_alert`, `leafmod.usun_alert`.

## 3. OpenCARWINGS channels

Options > **Channel settings** take a YAML dictionary laid out like the old AppDaemon
`leaf_kanaly.yaml` (see the Polish page for a full example). A channel without its section shows what
is missing. URLs: `https://YOUR_HA/api/leafmod/k/TOKEN/dom` (`brama`, `nagrzej`, `pogoda_dom`,
`pogoda_tu`, `ladowarki`, `test`). `nagrzej` without a `script:` sets the climate entities itself
and restores them after `minuty`.

## 4. Logs from the car

The wizard patch **Send logs to HA** adds **Information > LeafMod > Send logs to HA** (in place of
Traffic Information > Weather, unused without TMC). The screen lists how much of each log is not yet
in HA; **Send** takes over the TCU modem (existing connection, CARWINGS' RAS entry or its own temporary
`WBLOGI` entry), uploads 48 KB LZ4 chunks encrypted with the alert key over one HTTP connection, with a
progress bar, speed and time left, and resumes where HA stopped. The car posts to the alert URL, so the
Cloudflare HTTP rule for alerts covers it.

In HA the files land in `config/leafmod/logi/`, the trip report in `config/leafmod/raport/`; the
**Leafmod** panel shows trips, logs (tail, download), uploads, alerts and 12 V. Sensors for the last
trip and charge, SOH, last upload; event `leafmod_logi_odebrane`; button and service to recalculate.
