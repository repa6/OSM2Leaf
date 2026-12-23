/* modem.c - diagnostyczna sonda modemu TCU (USB, COM3) i internetu, log z czasami (ms od naciśnięcia).
 * Kolejność:
 *  1. RAS: urządzenia, wpisy (nazwa, numer, użytkownik), aktywne połączenia i ich stan.
 *  2. Jeśli nie ma połączenia: COM3 (modem TCU) - ATI, AT+CSQ, AT+CREG?, AT+COPS?, AT+CGDCONT? z czasem odpowiedzi
 *     (port otwierany tylko na chwilę; gdy zajęty przez Telema, sonda to zapisuje i idzie dalej).
 *  3. Jeśli nie ma połączenia, a jest wpis RAS: RasDial (synchronicznie) pierwszym wpisem - czas zestawienia.
 *  4. Przy połączeniu: ping 8.8.8.8 x3, DNS example.com, HTTP GET http://example.com/ -> \SystemSD\WBNET.HTM
 *     (czas do pierwszego bajtu i całości).
 *  5. Rozłącza tylko połączenie, które sama zestawiła.
 * Log: plik o nazwie DLL z rozszerzeniem .log. */
#include "ce.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(FreeLibraryAndExitThread); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(ReadFile); IMPORT(SetFilePointer); IMPORT(GetLastError);
IMPORT(GetLocalTime); IMPORT(GetTickCount); IMPORT(SetCommTimeouts); IMPORT(PurgeComm);
IMPORT(RasEnumDevicesW); IMPORT(RasEnumEntries); IMPORT(RasEnumConnections); IMPORT(RasGetConnectStatus);
IMPORT(RasGetEntryDialParams); IMPORT(RasDial); IMPORT(RasHangUp);
IMPORT(RasGetEntryProperties); IMPORT(RasSetEntryProperties); IMPORT(RasDeleteEntry);
IMPORT(WS2__WSAStartup); IMPORT(WS2__socket); IMPORT(WS2__connect); IMPORT(WS2__send); IMPORT(WS2__recv);
IMPORT(WS2__closesocket); IMPORT(WS2__gethostbyname); IMPORT(WS2__WSAGetLastError); IMPORT(WS2__setsockopt);
IMPORT(IPHLPAPI__IcmpCreateFile); IMPORT(IPHLPAPI__IcmpSendEcho); IMPORT(IPHLPAPI__IcmpCloseHandle);
#include "selfcfg.h"

static void *g_self; static u32 T0;
static char lb[8192]; static int ll;
static unsigned char big[32768];

static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int wcpy(char *d, const WCHAR *s, int max) { int n = 0; while (n < max && s[n]) { d[n] = s[n] < 128 ? (char)s[n] : '?'; n++; } return n; }
static int ip4(char *d, u32 a) { int n = wdec(d, a & 255); d[n++] = '.'; n += wdec(d + n, (a >> 8) & 255); d[n++] = '.'; n += wdec(d + n, (a >> 16) & 255); d[n++] = '.'; return n + wdec(d + n, a >> 24); }
static void flush(void)
{
    if (!ll) return;
    self_path(g_self, L"log");
    u32 f = CE(CreateFileW, U(g_selfpath), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
/* każda linia zaczyna się od [ms od startu] */
static void line(const char *s, int n)
{
    char t[16]; int k = 0; t[k++] = '['; k += wdec(t + k, CE0(GetTickCount) - T0); t[k++] = ']'; t[k++] = ' ';
    if (ll + n + k + 2 > (int)sizeof(lb)) flush();
    for (int i = 0; i < k; i++) lb[ll++] = t[i];
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}
static void lines(const char *s) { int n = 0; while (s[n]) n++; line(s, n); }

/* ---------------- RAS ---------------- */
#define RAS_CONNECTED 0x2000
static WCHAR g_entry[21]; static int g_have_entry; static WCHAR g_dev[130]; static int g_have_dev;

static void ras_info(u32 *hconn_out)
{
    char b[300]; int n; u32 cb, cnt;
    /* urządzenia: RASDEVINFOW = 4 + 17*2 + 129*2 = 296 */
    static u32 dev[296 / 4 * 8];
    dev[0] = 296; cb = sizeof(dev); cnt = 0;
    u32 r = CE(RasEnumDevicesW, U(dev), U(&cb), U(&cnt));
    n = scpy(b, "RAS urzadzenia r="); n += wdec(b + n, r); n += scpy(b + n, " n="); n += wdec(b + n, cnt); line(b, n);
    for (u32 i = 0; !r && i < cnt && i < 8; i++) {
        const WCHAR *p = (const WCHAR *)((char *)dev + i * 296 + 4);
        n = scpy(b, "   typ="); n += wcpy(b + n, p, 17); n += scpy(b + n, " nazwa="); n += wcpy(b + n, p + 17, 129); line(b, n);
        if (!g_have_dev && p[17] == 'D' && p[18] == 'C' && p[19] == 'M') { for (int k = 0; k < 129; k++) g_dev[k] = p[17 + k]; g_have_dev = 1; }
    }
    /* wpisy: RASENTRYNAMEW = 48 */
    static u32 ent[48 / 4 * 16];
    ent[0] = 48; cb = sizeof(ent); cnt = 0;
    r = CE(RasEnumEntries, 0, 0, U(ent), U(&cb), U(&cnt));
    n = scpy(b, "RAS wpisy r="); n += wdec(b + n, r); n += scpy(b + n, " n="); n += wdec(b + n, cnt); line(b, n);
    for (u32 i = 0; !r && i < cnt && i < 16; i++) {
        const WCHAR *nm = (const WCHAR *)((char *)ent + i * 48 + 4);
        static u32 dp[1464 / 4]; for (u32 k = 0; k < 1464 / 4; k++) dp[k] = 0;
        dp[0] = 1464; WCHAR *w = (WCHAR *)((char *)dp + 4); for (int k = 0; k < 20 && nm[k]; k++) w[k] = nm[k];
        u32 pw = 0, r2 = CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
        n = scpy(b, "   wpis="); n += wcpy(b + n, nm, 21);
        n += scpy(b + n, " r="); n += wdec(b + n, r2);
        n += scpy(b + n, " numer="); n += wcpy(b + n, w + 21, 60);
        n += scpy(b + n, " user="); n += wcpy(b + n, w + 21 + 129 + 49, 60);
        n += scpy(b + n, pw ? " haslo=jest" : " haslo=brak"); line(b, n);
        if (!g_have_entry) { for (int k = 0; k < 21; k++) g_entry[k] = nm[k]; g_have_entry = 1; }
    }
    /* połączenia: RASCONNW = 52 */
    static u32 con[52 / 4 * 8];
    con[0] = 52; cb = sizeof(con); cnt = 0;
    r = CE(RasEnumConnections, U(con), U(&cb), U(&cnt));
    n = scpy(b, "RAS polaczenia r="); n += wdec(b + n, r); n += scpy(b + n, " n="); n += wdec(b + n, cnt); line(b, n);
    for (u32 i = 0; !r && i < cnt && i < 8; i++) {
        u32 h = con[i * 13 + 1];
        static u32 st[304 / 4]; st[0] = 304;
        u32 r2 = CE(RasGetConnectStatus, h, U(st));
        n = scpy(b, "   "); n += wcpy(b + n, (const WCHAR *)&con[i * 13 + 2], 21);
        n += scpy(b + n, " stan=0x"); n += whex(b + n, st[1], 4); n += scpy(b + n, " blad="); n += wdec(b + n, st[2]);
        n += scpy(b + n, " r="); n += wdec(b + n, r2); n += scpy(b + n, " urz="); n += wcpy(b + n, (const WCHAR *)&st[3] + 17, 60); line(b, n);
        if (!r2 && st[1] == RAS_CONNECTED) *hconn_out = h;
    }
    flush();
}

/* tymczasowy wpis WBNET na modemie TCU: szablon z RasGetEntryProperties(""), numer, urządzenie */
static unsigned char g_re[4096];
static int create_entry(void)
{
    char b[120]; int n; u32 sz = sizeof(g_re), dsz = 0;
    for (u32 i = 0; i < sizeof(g_re); i++) g_re[i] = 0;
    static const u32 kand[] = { 3472, 3468, 3476, 3480, 3464, 3488 };
    u32 r = 1;
    for (u32 i = 0; i < sizeof(kand) / 4; i++) {
        for (u32 j = 0; j < sizeof(g_re); j++) g_re[j] = 0;
        sz = kand[i]; *(u32 *)g_re = sz; u32 sz2 = sizeof(g_re); dsz = 0;
        r = CE(RasGetEntryProperties, 0, U(L""), U(g_re), U(&sz2), 0, U(&dsz));
        n = scpy(b, "RASENTRY dwSize="); n += wdec(b + n, sz); n += scpy(b + n, " r="); n += wdec(b + n, r);
        n += scpy(b + n, " cb="); n += wdec(b + n, sz2); line(b, n);
        if (!r) break;
    }
    if (r) return 0;
    WCHAR *num = (WCHAR *)(g_re + 38), *typ = (WCHAR *)(g_re + 1892), *dev = (WCHAR *)(g_re + 1926);
    const char *nr = "*99***1#"; int k; for (k = 0; nr[k]; k++) num[k] = nr[k]; num[k] = 0;
    const char *ty = "modem"; for (k = 0; ty[k]; k++) typ[k] = ty[k]; typ[k] = 0;
    for (k = 0; k < 128 && g_dev[k]; k++) dev[k] = g_dev[k]; dev[k] = 0;
    *(u32 *)(g_re + 8) = 0; *(u32 *)(g_re + 12) = 0;        /* bez kodu kraju */
    *(u32 *)(g_re + 4) &= ~0x1u;                              /* RASEO_UseCountryAndAreaCodes off */
    r = CE(RasSetEntryProperties, 0, U(L"WBNET"), U(g_re), sz, 0, 0);
    n = scpy(b, "RasSetEntryProperties WBNET r="); n += wdec(b + n, r); line(b, n);
    if (r) return 0;
    const WCHAR *w = L"WBNET"; for (k = 0; w[k]; k++) g_entry[k] = w[k]; g_entry[k] = 0; g_have_entry = 1;
    return 1;
}

/* ---------------- COM3: komendy AT ---------------- */
static void at(u32 h, const char *cmd, u32 wait_ms)
{
    char b[300]; int n, len = scpy(b, cmd); b[len++] = '\r';
    u32 wr = 0, t = CE0(GetTickCount);
    CE(PurgeComm, h, 0x0F);
    CE(WriteFile, h, U(b), len, U(&wr), 0);
    char resp[200]; int rl = 0; u32 first = 0;
    while (CE0(GetTickCount) - t < wait_ms && rl < 190) {
        u32 rd = 0;
        if (!CE(ReadFile, h, U(resp + rl), 190 - rl, U(&rd), 0)) break;
        if (rd) { if (!first) first = CE0(GetTickCount) - t; rl += rd;
            resp[rl] = 0;
            int ok = 0; for (int i = 0; i + 1 < rl; i++) if ((resp[i] == 'O' && resp[i + 1] == 'K') || (resp[i] == 'E' && resp[i + 1] == 'R')) ok = 1;
            if (ok) break; }
    }
    n = scpy(b, "   "); n += scpy(b + n, cmd); n += scpy(b + n, " -> ("); n += wdec(b + n, first); n += scpy(b + n, " ms) ");
    for (int i = 0; i < rl && n < 290; i++) b[n++] = (resp[i] == '\r' || resp[i] == '\n') ? '|' : (resp[i] >= 32 && resp[i] < 127 ? resp[i] : '.');
    if (!rl) n += scpy(b + n, "(brak odpowiedzi)");
    line(b, n);
}
static void com3(void)
{
    char b[80]; int n;
    u32 h = CE(CreateFileW, U(L"COM3:"), 0xC0000000u, 0, 0, 3, 0, 0);
    if (h == 0xFFFFFFFF) { n = scpy(b, "COM3 open FAILED err="); n += wdec(b + n, CE0(GetLastError)); line(b, n); flush(); return; }
    lines("COM3 open ok");
    u32 to[5]; to[0] = 50; to[1] = 0; to[2] = 200; to[3] = 0; to[4] = 1000;           /* ReadIntervalTimeout, ..., ReadTotalTimeoutConstant=200 ms */
    CE(SetCommTimeouts, h, U(to));
    at(h, "AT", 3000); at(h, "ATI", 3000); at(h, "AT+CSQ", 3000); at(h, "AT+CREG?", 3000);
    at(h, "AT+COPS?", 8000); at(h, "AT+CGDCONT?", 3000); at(h, "AT+CGATT?", 3000);
    CE(CloseHandle, h); flush();
}

/* ---------------- sieć ---------------- */
static void net(void)
{
    char b[200]; int n;
    u32 wsa[100]; u32 r = CE(WS2__WSAStartup, 0x0202, U(wsa));
    n = scpy(b, "WSAStartup r="); n += wdec(b + n, r); line(b, n);
    u32 ic = CE0(IPHLPAPI__IcmpCreateFile);
    if (ic != 0xFFFFFFFF && ic) {
        for (int i = 0; i < 3; i++) {
            static u32 rep[64]; u32 t = CE0(GetTickCount);
            u32 k = CE(IPHLPAPI__IcmpSendEcho, ic, 0x08080808u, U("wbping"), 6, 0, U(rep), sizeof(rep), 8000);
            n = scpy(b, "ping 8.8.8.8 "); n += scpy(b + n, k ? "OK rtt=" : "brak, czas=");
            n += wdec(b + n, k ? rep[2] : CE0(GetTickCount) - t); n += scpy(b + n, " ms status="); n += wdec(b + n, rep[1]); line(b, n);
        }
        CE(IPHLPAPI__IcmpCloseHandle, ic);
    } else lines("IcmpCreateFile FAILED");
    flush();
    u32 t = CE0(GetTickCount);
    u32 he = CE(WS2__gethostbyname, U("example.com"));
    u32 addr = 0;
    if (he) { u32 *list = *(u32 **)(he + 12); if (list && list[0]) addr = *(u32 *)list[0]; }
    n = scpy(b, "DNS example.com -> "); if (addr) n += ip4(b + n, addr); else { n += scpy(b + n, "BLAD "); n += wdec(b + n, CE0(WS2__WSAGetLastError)); }
    n += scpy(b + n, " ("); n += wdec(b + n, CE0(GetTickCount) - t); n += scpy(b + n, " ms)"); line(b, n); flush();
    if (!addr) return;
    u32 s = CE(WS2__socket, 2, 1, 6);
    u32 tv = 15000; CE(WS2__setsockopt, s, 0xFFFF, 0x1006, U(&tv), 4);       /* SO_RCVTIMEO */
    u16 sa[8]; for (int i = 0; i < 8; i++) sa[i] = 0; sa[0] = 2; sa[1] = 0x5000; sa[2] = addr & 0xFFFF; sa[3] = addr >> 16;     /* AF_INET, port 80 */
    t = CE0(GetTickCount);
    r = CE(WS2__connect, s, U(sa), 16);
    n = scpy(b, "TCP connect :80 r="); n += wdec(b + n, r); if (r) { n += scpy(b + n, " err="); n += wdec(b + n, CE0(WS2__WSAGetLastError)); }
    n += scpy(b + n, " ("); n += wdec(b + n, CE0(GetTickCount) - t); n += scpy(b + n, " ms)"); line(b, n);
    if (!r) {
        const char *rq = "GET / HTTP/1.0\r\nHost: example.com\r\nUser-Agent: leafmod-sonda\r\nConnection: close\r\n\r\n";
        { int rqn = 0; while (rq[rqn]) rqn++; CE(WS2__send, s, U(rq), rqn, 0); }
        u32 tot = 0, tf = 0, t1 = CE0(GetTickCount);
        for (;;) { int k = (int)CE(WS2__recv, s, U(big + tot), sizeof(big) - 1 - tot, 0); if (k <= 0) break; if (!tf) tf = CE0(GetTickCount) - t1; tot += k; if (tot >= sizeof(big) - 1) break; }
        n = scpy(b, "HTTP GET: "); n += wdec(b + n, tot); n += scpy(b + n, " B, pierwszy bajt "); n += wdec(b + n, tf);
        n += scpy(b + n, " ms, calosc "); n += wdec(b + n, CE0(GetTickCount) - t1); n += scpy(b + n, " ms"); line(b, n);
        if (tot) {
            int e = 0; while (e < (int)tot && e < 60 && big[e] != '\r') e++;
            n = scpy(b, "   "); for (int i = 0; i < e; i++) b[n++] = big[i]; line(b, n);
            u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBNET.HTM"), 0x40000000, 0, 0, 2, 0x80, 0);
            if (f != 0xFFFFFFFF) { u32 wr; CE(WriteFile, f, U(big), tot, U(&wr), 0); CE(CloseHandle, f); lines("   zapisano \\SystemSD\\WBNET.HTM"); }
        }
    }
    CE(WS2__closesocket, s); flush();
}

static u32 worker(void *arg)
{
    char b[120]; int n; u16 st[8]; CE(GetLocalTime, U(st));
    T0 = CE0(GetTickCount);
    n = scpy(b, "=== WB modem "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); b[n++] = ':';
    n += wdec(b + n, st[6]); n += scpy(b + n, " tick="); n += wdec(b + n, T0); line(b, n); flush();
    u32 hc = 0, ours = 0;
    ras_info(&hc);
    if (!hc) com3();
    int created = 0;
    if (!hc && !g_have_entry && g_have_dev) created = create_entry();
    if (!hc && g_have_entry) {
        static u32 dp[1464 / 4]; for (u32 k = 0; k < 1464 / 4; k++) dp[k] = 0;
        dp[0] = 1464; WCHAR *w = (WCHAR *)((char *)dp + 4); for (int k = 0; k < 21; k++) w[k] = g_entry[k];
        u32 pw = 0; CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
        n = scpy(b, "RasDial "); n += wcpy(b + n, g_entry, 21); n += scpy(b + n, " ..."); line(b, n); flush();
        u32 t = CE0(GetTickCount), h = 0;
        u32 r = CE(RasDial, 0, 0, U(dp), 0, 0, U(&h));
        n = scpy(b, "RasDial r="); n += wdec(b + n, r); n += scpy(b + n, " ("); n += wdec(b + n, CE0(GetTickCount) - t); n += scpy(b + n, " ms)"); line(b, n);
        if (!r && h) { hc = h; ours = 1; }
        else if (h) CE(RasHangUp, h);
        flush();
    }
    if (hc) net(); else lines("brak polaczenia - testy sieci pominiete");
    if (ours) { CE(RasHangUp, hc); CE(Sleep, 3000); lines("RasHangUp (nasze polaczenie)"); }
    if (created) { u32 r = CE(RasDeleteEntry, 0, U(L"WBNET")); n = scpy(b, "RasDeleteEntry WBNET r="); n += wdec(b + n, r); line(b, n); }
    lines("=== koniec"); flush();
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
