# Home Assistant alerts

[Polski](../pl/alerty-ha.md) · [← README](../../README.en.md)

After start-up, every few minutes the head unit asks Home Assistant over the car's **TCU modem**.
A new alert is shown once, as a bar at the top of the screen that does not cover the navigation: a
thunderstorm, an open garage door, charging finished at home.

- Bar colour by severity: **info** cyan, **uwaga** (warning) amber, **alarm** red.
- While the battery screen is open, the alert waits until it closes.
- In the next request the car tells Home Assistant which alerts it has shown.

## 1. The Home Assistant integration

1. Copy `leafmod/ha/custom_components/leaf_alerty/` to `config/custom_components/` in HA.
2. Generate a key (64 hex characters), e.g. `openssl rand -hex 32`.
3. Add to the configuration, e.g. as a package `packages/leaf_alerty.yaml`, following
   `leafmod/ha/packages/leaf_alerty.yaml.przyklad`:

   ```yaml
   leaf_alerty:
     klucz: "YOUR_64_HEX_CHARACTER_KEY"
   ```

4. Restart Home Assistant.

The integration provides:
- the service **`leaf_alerty.wyslij`** (send: `tytul` title, `tekst` text, `poziom` severity
  `info`/`uwaga`/`alarm`, `waznosc_min` validity in minutes, `sekundy` seconds on screen, optional
  `id`), which returns the alert id, and **`leaf_alerty.usun`** (remove),
- the button **Leaf testowy alert** (test alert),
- the sensors **Leaf alerty aktywne** (active, with lists of pending and delivered) and
  **Leaf alerty ostatnie odpytanie** (last request),
- the event **`leaf_alert_pokazany`** (shown) after the car confirms.

Example action:

```yaml
action: leaf_alerty.wyslij
data:
  tytul: "Storm"
  tekst: "Lightning 8 km from home"
  poziom: uwaga
  waznosc_min: 60    # minutes, then the alert expires
  sekundy: 15        # time on screen
```

## 2. The path from the car to HA: plain HTTP

There is no TLS in the head unit, so the car asks over **plain HTTP on port 80**. The content is still
protected: request and response are encrypted and signed with the key (ChaCha20-Poly1305). HA answers
404 to every request without a valid signature.

So the path `/api/leaf_alerty/p` has to be reachable over HTTP without a redirect to HTTPS. With
**Cloudflare**: **Rules → Configuration Rules → Create rule**, condition `Hostname equals your.domain`
**and** `URI Path equals /api/leaf_alerty/p`, settings:
- **Automatic HTTPS Rewrites: Off**,
- **Browser Integrity Check: Off**: the car sends a bare HTTP/1.0 request without browser headers,
- **SSL: Off**, if **Always Use HTTPS** is on under SSL/TLS.

Bot Fight Mode on the free plan cannot be bypassed with a rule. If it blocks the car, `wba.log` shows
code 403.

## 3. Settings in leafmod

File `~/leaf/leafmod-dane/alerty.json`:

```json
{"host": "your.domain", "port": 80, "sciezka": "/api/leaf_alerty/p",
 "klucz": "SAME_KEY_AS_IN_HA", "co_ile": 180, "start": 90}
```

`co_ile` is the interval between requests in seconds; the optional `grzecznosc` (default 120 s) is how long
the program does not dial after it has seen a CARWINGS connection (see below); and `start` (default 90 s) is the delay of the first request after
the unit starts. In the wizard tick the **Alerty z Home Assistanta** patch and build the card. The
wizard writes the settings to the card as `WBA.CFG`.

## 4. Test

1. In HA press **Leaf testowy alert**.
2. In the car, with the head unit on, the bar should appear within `co_ile` seconds, 3 minutes by default.
3. In HA the sensor **Leaf alerty ostatnie odpytanie** shows when the car last asked.

Log in the unit: `wba.log` on the card, without the key or alert texts.

## 12 V battery

From integration version 1.1.0 the car adds the 12 V battery data to its request (field `a=`,
covered by the tag): voltage before READY, peak charging voltage, current voltage, state and alarms.
Entities: `sensor.leaf_12v_napiecie`, `sensor.leaf_12v_przed_ready` (once per start; attributes
`srednia_5`, `srednia_poprzednich_5`, `starty`), `sensor.leaf_12v_szczyt_ladowania`,
`sensor.leaf_12v_stan`. Events: `leaf_12v_start`, `leaf_12v_alarm`. Example automations are in
`ha/packages/leaf_alerty.yaml.przyklad`; thresholds: [12 V battery](battery-12v.md).
Restart HA after updating the integration. An old integration answers 404 to a request with `a=`;
the car then carries on without the 12 V data until the next start.

## Modem and data use

If a connection already exists (e.g. the navigation is downloading an OCW channel), the program uses it.
Otherwise it dials the navigation's RAS entry (about 8.5 s) and hangs up after the request. One request
is a few hundred bytes, but an operator may round every session, e.g. to 100 kB. Check your tariff and
choose `co_ile` accordingly.

**Working alongside CARWINGS.** The RAS entry is created by the unit's CARWINGS software (Telema.exe),
which also sets the APN in the modem, picks the device (TCU or a BT phone) and dials by itself. The
alerts should not get in its way, so since 0.6.2 they do not dial for `grzecznosc` s after seeing a
foreign connection, the intervals get a random ±15% offset, after a dial error the interval doubles
(up to 30 min), and when the RAS entry is missing `wba.log` lists the RAS devices and connections.
In a car the entry once disappeared for several hours; the cause is not certain yet.
