# Internet from the TCU modem

[Polski](../pl/internet-tcu.md) · [← README](../../../README.en.md)

The ZE0's QY7 navigation unit has **full internet access (TCP/IP) through the 2G modem in the TCU**: the
same modem it uses for CARWINGS (today, [OpenCARWINGS](https://github.com/developerfromjokela/opencarwings)).
A program on the card can bring up a connection with the standard Windows CE API (RAS) and then use
ordinary Winsock sockets: DNS, TCP, ICMP. Nothing has to be soldered or changed in the TCU. All you need
is a SIM card with data in the TCU (the same one you use for OpenCARWINGS).

The [Home Assistant alerts](../../en/ha-alerts.md) run on this, and the modem probe (`wb_modem.dll`, the
“Modem probe” button in the wizard) lets you check it in your own car.

## What the navigation system sees

Output of the probe in a car (ZE0, X210ECNI.181, a SIM in the TCU), times in ms since the button press:

```
[19] RAS urzadzenia r=0 n=3
[19]    typ=modem nazwa=BT (DUN) on COM8:
[20]    typ=modem nazwa=DCM on USB:
[21]    typ=modem nazwa=DCM on USB:
[21] RAS wpisy r=0 n=1
[22]    wpis=DCCRasEntry r=1062 numer= user= haslo=brak
[22] RAS polaczenia r=0 n=0
[102] COM3 open ok
[269]    AT+CSQ -> (57 ms) +CSQ: 19,99 OK
[325]    AT+CREG? -> (56 ms) +CREG: 0,1 OK
[439]    AT+CGDCONT? -> (57 ms) +CGDCONT: 1,"IP","internet","0.0.0.0",0,0 OK
[496]    AT+CGATT? -> (57 ms) +CGATT: 1 OK
[640] RasDial DCCRasEntry ...
[9116] RasDial r=0 (8469 ms)
[9684] ping 8.8.8.8 OK rtt=248 ms
[9876] ping 8.8.8.8 OK rtt=192 ms
[10340] DNS example.com -> 172.66.147.243 (250 ms)
[10579] TCP connect :80 r=0 (231 ms)
[11178] HTTP GET: 888 B, pierwszy bajt 599 ms, calosc 599 ms
[11178]    HTTP/1.1 200 OK
[16058] RasHangUp (nasze polaczenie)
```

(The probe's log is in Polish: *urzadzenia* = devices, *wpisy* = entries, *polaczenia* = connections,
*pierwszy bajt* = first byte, *calosc* = total, *nasze polaczenie* = our connection.)

What this shows:

- **The TCU modem** is connected to the navigation unit over USB and appears as the RAS device
  **`DCM on USB:`** (DCM: Data Communication Module). Next to it is `BT (DUN) on COM8:`, i.e. internet
  through a Bluetooth phone (DUN profile, not tested).
- **The RAS entry `DCCRasEntry`** is created by the factory software (CARWINGS connects with it). It has
  no number, user or password, and `RasGetEntryDialParams` returns error 1062, yet `RasDial` with this
  entry works. You don't need an entry of your own.
- **The modem's AT port** is `COM3:`. It answers ordinary 3GPP commands in about 55 ms: signal
  (`AT+CSQ`), registration (`AT+CREG?`), APN (`AT+CGDCONT?`, here `internet`), GPRS attach
  (`AT+CGATT?`). The port may be busy while the CARWINGS software uses it; the probe then logs that and
  carries on.
- **Bringing the connection up takes about 8.5 s** (both runs: 8469 and 8487 ms).
- **Latency** is 190–250 ms (ping, DNS, TCP connect), typical of GPRS/EDGE.
- **The unit's clock is not set** (the log is dated 2007): don't rely on the system clock, e.g. for
  certificates or dated signatures. The alerts take the time from the server's reply.

## How to use it

Three steps, all from `coredll.dll`, `ws2.dll` and `iphlpapi.dll` (export list:
`zrodla/coredll-qy7-main.txt`):

1. **Check whether a connection already exists** (`RasEnumConnections` + `RasGetConnectStatus`, state
   `RASCS_Connected` = `0x2000`). If it does, just use it: CARWINGS or another program may have brought it
   up. **Don't hang up** such a connection.
2. **If there is none, dial the first entry** (`RasEnumEntries` → name, `RasGetEntryDialParams`,
   synchronous `RasDial`, no window, no notifications). Remember that this connection is yours.
3. **Winsock as on a PC**: `WSAStartup`, `gethostbyname`, `socket/connect/send/recv`. ICMP through
   `IcmpSendEcho` from `iphlpapi`. At the end, `RasHangUp` only your own connection; after hanging up the
   modem needs a few seconds (the probe waits 3 s).

Full examples: `zrodla/modem.c` (the probe) and the `net_up()` function in `zrodla/alerty.c`. Excerpt:

```c
static u32 net_up(u32 *ours)
{
    static u32 con[52 / 4 * 8]; u32 cb = sizeof(con), cnt = 0; *ours = 0;
    con[0] = 52;                                           /* RASCONNW */
    if (!CE(RasEnumConnections, U(con), U(&cb), U(&cnt)))
        for (u32 i = 0; i < cnt && i < 8; i++) {
            static u32 st[304 / 4]; st[0] = 304;           /* RASCONNSTATUSW */
            if (!CE(RasGetConnectStatus, con[i * 13 + 1], U(st)) && st[1] == 0x2000)
                return con[i * 13 + 1];                    /* already up: use it, don't hang up */
        }
    static u32 ent[48 / 4 * 4]; ent[0] = 48; cb = sizeof(ent); cnt = 0;   /* RASENTRYNAMEW */
    if (CE(RasEnumEntries, 0, 0, U(ent), U(&cb), U(&cnt)) || !cnt) return 0;
    static u32 dp[1464 / 4]; dp[0] = 1464;                 /* RASDIALPARAMSW */
    WCHAR *w = (WCHAR *)((char *)dp + 4); const WCHAR *nm = (const WCHAR *)((char *)ent + 4);
    for (int k = 0; k < 20 && nm[k]; k++) w[k] = nm[k];
    u32 pw = 0; CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
    u32 h = 0;
    if (CE(RasDial, 0, 0, U(dp), 0, 0, U(&h))) { if (h) CE(RasHangUp, h); return 0; }
    *ours = 1; return h;
}
```

The structure sizes (`52`, `304`, `48`, `1464`) are the “W” versions from the Windows CE 5 headers; the
system checks the `dwSize` field.

## Limitations

- **No TLS.** The system image has neither `schannel` nor `crypt32`, so HTTPS does not work out of the
  box. Options: plain HTTP to your own server (Cloudflare then has to let HTTP through without
  redirecting to HTTPS, see [alerts](../../en/ha-alerts.md)) with your own encryption, as the alerts do
  (ChaCha20-Poly1305, [alert protocol](alerts-protocol.md)), or your own TLS library compiled for SH-4
  (e.g. BearSSL; we have not tried it).
- **2G.** The ZE0 modem is GPRS/EDGE. We have not measured throughput (an 888 B page arrived in
  0.6–1.5 s); GPRS/EDGE is usually a few tens of kbit/s. Good for messages, small files and queries, not
  for maps. It works only where the operator still runs a 2G network.
- **SIM data.** Every connection uses data from the TCU SIM's plan. The probe uses a few kB; the alerts,
  at the default poll every 3 minutes, one small HTTP request and reply each time plus the connection
  setup overhead (we have not measured the usage in the car yet).
- **Sharing with CARWINGS.** The modem has one data connection. leafmod programs use an existing
  connection and hang up only their own, but we have not studied exactly what happens when OpenCARWINGS
  connects at the same time. Don't keep a connection open without need.
- **Only while the navigation unit runs**, i.e. with the car switched on (ACC/ON). While the car sleeps
  the navigation unit is off, and the TCU wakes on its own on an SMS (OpenCARWINGS).

## Ideas for further play

This opens the navigation unit to any data from the network. A few directions we have not done yet:

- weather, warnings, the status of chargers along the route on a screen of your own (like the alerts),
- sending data from the car to your own server: battery state and the CAN log from the battery screen,
  GPS position,
- downloading small updates to the card (points, icons, leafmod programs),
- setting the unit's clock (NTP or the time from your own server),
- internet through the phone (`BT (DUN) on COM8:`), if the phone still supports the DUN profile.

If you build any of these, issues and pull requests are welcome.
