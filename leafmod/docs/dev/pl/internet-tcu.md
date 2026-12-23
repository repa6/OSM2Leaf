# Internet z modemu TCU

[English](../en/internet-tcu.md) · [← README](../../../README.md)

Nawigacja QY7 w ZE0 ma **pełny dostęp do internetu (TCP/IP) przez modem 2G w module TCU**, czyli ten
sam modem, którym fabrycznie łączy się z CARWINGS (dziś z [OpenCARWINGS](https://github.com/developerfromjokela/opencarwings)).
Program z karty może zestawić połączenie standardowym API Windows CE (RAS), a potem używać zwykłych
gniazd Winsock: DNS, TCP, ICMP. Nie trzeba niczego lutować ani zmieniać w TCU. Wystarczy karta SIM z
transmisją danych w TCU (taka sama jak dla OpenCARWINGS).

Na tym działają [alerty z Home Assistanta](../../pl/alerty-ha.md), a sonda modemu (`wb_modem.dll`,
przycisk „Sonda modemu” w kreatorze) pozwala to sprawdzić we własnym aucie.

## Co widzi system nawigacji

Wynik sondy z auta (ZE0, X210ECNI.181, karta SIM w TCU), czasy w ms od naciśnięcia przycisku:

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

Z tego wynika:

- **Modem TCU** jest podłączony do nawigacji przez USB i widoczny jako urządzenie RAS **`DCM on USB:`**
  (DCM: Data Communication Module). Obok jest `BT (DUN) on COM8:`, czyli internet przez telefon Bluetooth
  (profil DUN, nietestowany).
- **Wpis RAS `DCCRasEntry`** zakłada fabryczne oprogramowanie (to nim łączy się CARWINGS). Nie ma w nim
  numeru, użytkownika ani hasła, a `RasGetEntryDialParams` zwraca błąd 1062, mimo to `RasDial` tym wpisem
  działa. Własny wpis nie jest potrzebny.
- **Port AT modemu** to `COM3:`. Odpowiada na zwykłe komendy 3GPP w około 55 ms: zasięg (`AT+CSQ`),
  rejestracja (`AT+CREG?`), APN (`AT+CGDCONT?`, tu `internet`), podłączenie do GPRS (`AT+CGATT?`).
  Port może być zajęty, gdy korzysta z niego oprogramowanie CARWINGS; sonda wtedy to zapisuje i idzie dalej.
- **Zestawienie połączenia trwa około 8,5 s** (oba przebiegi: 8469 i 8487 ms).
- **Opóźnienie** to 190–250 ms (ping, DNS, nawiązanie TCP), czyli typowe GPRS/EDGE.
- **Czas w nawigacji jest nieustawiony** (log ma datę 2007): nie polegaj na zegarze systemowym, np. przy
  certyfikatach albo podpisach z datą. Alerty biorą czas z odpowiedzi serwera.

## Jak to wywołać

Trzy kroki, wszystkie z `coredll.dll`, `ws2.dll` i `iphlpapi.dll` (lista eksportów: `zrodla/coredll-qy7-main.txt`):

1. **Sprawdź, czy połączenie już jest** (`RasEnumConnections` + `RasGetConnectStatus`, stan
   `RASCS_Connected` = `0x2000`). Jeśli tak, po prostu go użyj: mogło je zestawić CARWINGS albo inny
   program. Takiego połączenia **nie rozłączaj**.
2. **Jeśli nie ma, zadzwoń pierwszym wpisem** (`RasEnumEntries` → nazwa, `RasGetEntryDialParams`,
   `RasDial` synchronicznie, bez okna i bez powiadomień). Zapamiętaj, że to połączenie jest Twoje.
3. **Winsock jak na PC**: `WSAStartup`, `gethostbyname`, `socket/connect/send/recv`. ICMP przez
   `IcmpSendEcho` z `iphlpapi`. Na koniec `RasHangUp` tylko dla własnego połączenia; po rozłączeniu modem
   potrzebuje kilku sekund (sonda czeka 3 s).

Pełny przykład: `zrodla/modem.c` (sonda) i funkcja `net_up()` w `zrodla/alerty.c`. Fragment:

```c
static u32 net_up(u32 *ours)
{
    static u32 con[52 / 4 * 8]; u32 cb = sizeof(con), cnt = 0; *ours = 0;
    con[0] = 52;                                           /* RASCONNW */
    if (!CE(RasEnumConnections, U(con), U(&cb), U(&cnt)))
        for (u32 i = 0; i < cnt && i < 8; i++) {
            static u32 st[304 / 4]; st[0] = 304;           /* RASCONNSTATUSW */
            if (!CE(RasGetConnectStatus, con[i * 13 + 1], U(st)) && st[1] == 0x2000)
                return con[i * 13 + 1];                    /* już połączone: używamy, nie rozłączamy */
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

Rozmiary struktur (`52`, `304`, `48`, `1464`) to wersje „W” z nagłówków Windows CE 5; system sprawdza
pole `dwSize`.

## Ograniczenia

- **Brak TLS.** W obrazie systemu nie ma `schannel` ani `crypt32`, więc HTTPS „z pudełka” nie zadziała.
  Wyjścia: zwykły HTTP do własnego serwera (Cloudflare musi wtedy przepuszczać HTTP bez przekierowania na
  HTTPS, patrz [alerty](../../pl/alerty-ha.md)) z własnym szyfrowaniem, tak jak w alertach
  (ChaCha20-Poly1305, [protokół alertów](protokol-alertow.md)), albo własna biblioteka TLS skompilowana na
  SH-4 (np. BearSSL; nie próbowaliśmy).
- **2G.** Modem ZE0 to GPRS/EDGE. Przepustowości nie mierzyliśmy (strona 888 B przyszła w 0,6–1,5 s);
  GPRS/EDGE to zwykle kilkadziesiąt kbit/s. Nadaje się do komunikatów, małych plików i zapytań, nie do map. Działa tylko tam, gdzie operator utrzymuje sieć 2G.
- **Transfer z karty SIM.** Każde połączenie zużywa dane z pakietu karty w TCU. Sonda to kilka kB, alerty
  przy domyślnym odpytywaniu co 3 minuty: jedno małe zapytanie HTTP i odpowiedź, plus narzut zestawienia
  połączenia (zużycia w aucie jeszcze nie zmierzyliśmy).
- **Współdzielenie z CARWINGS.** Modem ma jedno połączenie danych. Programy leafmod korzystają z
  istniejącego połączenia i rozłączają tylko własne, ale dokładnego zachowania przy jednoczesnym połączeniu
  OpenCARWINGS nie badaliśmy. Nie trzymaj połączenia otwartego bez potrzeby.
- **Tylko w trybie pracy nawigacji**, czyli przy włączonym aucie (ACC/ON). Kiedy auto śpi, nawigacja jest
  wyłączona, a TCU budzi się sam na SMS (OpenCARWINGS).

## Pomysły do dalszych zabaw

To otwiera nawigację na dowolne dane z sieci. Kilka kierunków, których jeszcze nie zrobiliśmy:

- pogoda, ostrzeżenia, stan ładowarek na trasie na własnym ekranie (jak alerty),
- wysyłanie danych z auta na własny serwer: stan baterii i log CAN z ekranu baterii, pozycja GPS,
- pobieranie drobnych aktualizacji na kartę (punkty, ikony, programy leafmod),
- synchronizacja zegara nawigacji (NTP albo czas z własnego serwera),
- internet przez telefon (`BT (DUN) on COM8:`), jeśli telefon wciąż obsługuje profil DUN.

Jeśli coś z tego zrobisz, chętnie przyjmiemy zgłoszenie albo pull request.
