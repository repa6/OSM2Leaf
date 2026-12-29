/* logi.c (wb_logi.dll) - ekran "Wyślij logi do HA" na nawigacji QY7 (X210ECNI.181).
 *
 * Start: autostart z karty (wb_start ładuje \SystemSD\wblogi.dll). Program czeka w pamięci; ekran otwiera
 * pozycja menu Informacje > LeafMod > "Wyślij logi do HA" (fabrycznie Informacje o ruchu > Pogoda,
 * zdarzenie SK_SCT_WEATHER_CLICK - podsłuch StateContext::EventHandler w ScreenStateCC, zdarzenie nie
 * idzie dalej, więc fabryczny ekran pogody TMC się nie otwiera).
 *
 * Ekran pokazuje, ile bajtów każdego logu z karty jeszcze nie trafiło do HA (stan w \SystemSD\WBLOGI.STN),
 * "Wyślij" przejmuje modem TCU: używa istniejącego połączenia, a gdy go nie ma - dzwoni wpisem RAS nawigacji
 * albo, gdy CARWINGS go nie utworzył ("brak wpisu RAS"), własnym tymczasowym wpisem WBLOGI na modemie DCM
 * (*99***1#, kontekst PDP ustawiony przez CARWINGS). Bez odstępu grzeczności alertów i z ponawianiem.
 * Wysyła kawałki (do 48 KB, LZ4) przez jedno połączenie HTTP/1.1 keep-alive, każdy chroniony
 * ChaCha20-Poly1305 kluczem z wba.cfg (protokół: custom_components/leafmod/logi_protokol.py).
 * HA odpowiada, ile bajtów danego pliku już ma - przerwana wysyłka wznawia się od tego miejsca.
 * Pasek postępu, prędkość, pozostały czas; "Przerwij" kończy po bieżącym kawałku.
 *
 * Konfiguracja: \SystemSD\wba.cfg (host=, port=, klucz=; logi= ścieżka, domyślnie ta sama co sciezka= alertów).
 * Lista plików: \SystemSD\WBLOGI.LST (nazwa w wierszu), bez niej wbudowana. Parametry: WBLOGI.TXT
 * (przycisk, slot IAT, kamera wł./wył., 3 zdarzenia innych ekranów, 3 zdarzenia menu, tryb).
 * Log: \SystemSD\WBLOGI.LOG (bez klucza).
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
#include "fonts.h"
#include "aead.h"
typedef unsigned char u8; typedef signed int s32;
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep); IMPORT(SetKMode); IMPORT(GetTickCount);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(ReadFile); IMPORT(SetFilePointer); IMPORT(GetFileSize);
IMPORT(GetLocalTime); IMPORT(AllocPhysMem); IMPORT(VirtualProtect); IMPORT(LoadLibraryW); IMPORT(GetProcAddressW);
IMPORT(CreateEventW); IMPORT(EventModify); IMPORT(WaitForSingleObject); IMPORT(CeSetThreadPriority); IMPORT(GetLastError);
IMPORT(FindWindowW); IMPORT(SetWindowLongW); IMPORT(CallWindowProcW); IMPORT(FreeLibraryAndExitThread);
IMPORT(RasEnumDevicesW); IMPORT(RasEnumEntries); IMPORT(RasEnumConnections); IMPORT(RasGetConnectStatus);
IMPORT(RasGetEntryDialParams); IMPORT(RasDial); IMPORT(RasHangUp); IMPORT(RasGetEntryProperties);
IMPORT(RasSetEntryProperties); IMPORT(RasDeleteEntry);
IMPORT(WS2__WSAStartup); IMPORT(WS2__socket); IMPORT(WS2__connect); IMPORT(WS2__send); IMPORT(WS2__recv);
IMPORT(WS2__closesocket); IMPORT(WS2__gethostbyname); IMPORT(WS2__WSAGetLastError); IMPORT(WS2__setsockopt);
#include "selfcfg.h"

#define W 800
#define H 480
#define DU 0xfff80000u
#define R(o) (*(volatile u32 *)(DU + (o)))
#define DPPR 0x18
#define DPTSR 0x11004
#define PL(n, o) R((n) * 0x100 + (o))
#define MYPL 5
#define MYNIB (0x8 | (MYPL - 1))
#define NSAVE 40
static volatile u32 *IAT_EVENTHANDLER = (volatile u32 *)0x01cd81e4;
static u32 EV_TOGGLE, EV_CAMON = 0x0068, EV_CAMOFF = 0x0067, EV_INNE[3], EV_MENU[3] = { 0xc17 }, g_tryb = 1;

#define C_BLACK 0x0000
#define C_TEXT  0xe73c
#define C_GREY  0x9d14
#define C_DIM   0x8c92
#define C_LINE  0x2945
#define C_CYAN  0x065f
#define C_GREEN 0x068d
#define C_AMBER 0xfd80
#define C_RED   0xf9c6

/* ---------------- drobne ---------------- */
static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int bhex(char *d, const u8 *p, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) { d[2 * i] = h[p[i] >> 4]; d[2 * i + 1] = h[p[i] & 15]; } return 2 * n; }
static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int slen(const char *s) { int n = 0; while (s[n]) n++; return n; }
static int sncmp(const char *a, const char *b, int n) { for (int i = 0; i < n; i++) if (a[i] != b[i]) return 1; return 0; }
static int hexv(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
static u32 atou(const char *s) { u32 v = 0; while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0'); return v; }
static int low(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }

static char lb[4096]; static int ll; static u32 T0;
static void lflush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLOGI.LOG"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void line(const char *s, int n)
{
    char t[16]; int k = 0; t[k++] = '['; k += wdec(t + k, (CE0(GetTickCount) - T0) / 1000); t[k++] = 's'; t[k++] = ']'; t[k++] = ' ';
    if (ll + n + k + 2 > (int)sizeof(lb)) lflush();
    for (int i = 0; i < k; i++) lb[ll++] = t[i];
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}
static void logs(const char *s) { line(s, slen(s)); }
static void logn(const char *s, u32 v) { char b[120]; int n = scpy(b, s); b[n++] = ' '; n += wdec(b + n, v); line(b, n); }

static int rdfile(const WCHAR *p, char *buf, int max)
{
    u32 f = CE(CreateFileW, U(p), 0x80000000, 3, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return -1;
    u32 rd = 0; CE(ReadFile, f, U(buf), max - 1, U(&rd), 0); CE(CloseHandle, f);
    buf[rd] = 0; return (int)rd;
}

/* ---------------- konfiguracja (wba.cfg - ta sama co alertów) ---------------- */
static char cfg_host[64], cfg_path[64];
static u32 cfg_port = 80;
static u8 cfg_key[32]; static int cfg_haskey;
static int read_cfg(void)
{
    static char b[1024];
    if (rdfile(L"\\SystemSD\\wba.cfg", b, sizeof(b)) < 0) { logs("brak wba.cfg"); return 0; }
    static char sc[64]; sc[0] = 0;
    for (char *p = b; *p; ) {
        char *e = p; while (*e && *e != '\n' && *e != '\r') e++;
        char save = *e; *e = 0;
        char *v = p; while (*v && *v != '=') v++;
        if (*v == '=') {
            *v++ = 0;
            if (!sncmp(p, "host", 5)) { int n = 0; while (v[n] && n < 63) { cfg_host[n] = v[n]; n++; } cfg_host[n] = 0; }
            else if (!sncmp(p, "logi", 5)) { int n = 0; while (v[n] && n < 63) { cfg_path[n] = v[n]; n++; } cfg_path[n] = 0; }
            else if (!sncmp(p, "sciezka", 8)) { int n = 0; while (v[n] && n < 63) { sc[n] = v[n]; n++; } sc[n] = 0; }
            else if (!sncmp(p, "port", 5)) cfg_port = atou(v);
            else if (!sncmp(p, "klucz", 6)) {
                int ok = 1; for (int i = 0; i < 32; i++) { int a = hexv(v[2 * i]), c = a < 0 ? -1 : hexv(v[2 * i + 1]); if (c < 0) { ok = 0; break; } cfg_key[i] = a * 16 + c; }
                cfg_haskey = ok;
            }
        }
        *e = save; p = e; while (*p == '\n' || *p == '\r') p++;
        for (char *q = b; q < p; q++) *q = 0;        /* klucz nie zostaje w buforze */
    }
    /* bez logi=: ten sam adres co alerty (HA przyjmuje logi jako POST na adresie alertów; jedna reguła HTTP
     * w Cloudflare wystarcza), a bez obu - /api/leafmod/a */
    if (!cfg_path[0]) { const char *d = sc[0] ? sc : "/api/leafmod/a"; int n = 0; while (d[n] && n < 63) { cfg_path[n] = d[n]; n++; } cfg_path[n] = 0; }
    return cfg_host[0] && cfg_haskey;
}

/* ---------------- lista plików i stan wysłanych ---------------- */
#define NPL 24
typedef struct { char nazwa[25]; u32 gen, wyslane, rozmiar, do_wyslania; } plik_t;
static plik_t g_pl[NPL]; static int g_npl;
static const char *DOMYSLNE[] = { "WB_CAN.TXT", "WBFAST.TXT", "wba.log", "wbstart.log", "wbczas.log", "WBLAD.LOG", "WBLAD.NET",
    "WBOBD.LOG", "wbveup.log", "wblock.log", "WB_KANAL.LOG", "WBKANAL3.LOG", "WBSONDA.TXT", "WB_LOG.TXT", "wb.log", "wb2.log",
    "wb3.log", "WBLOGI.LOG", 0 };
static void dodaj(const char *n, int k)
{
    if (g_npl >= NPL || k < 1 || k > 24) return;
    for (int i = 0; i < k; i++) { char c = n[i]; if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-')) return; }
    plik_t *p = &g_pl[g_npl++];
    for (int i = 0; i < 25; i++) p->nazwa[i] = i < k ? n[i] : 0;
    p->gen = p->wyslane = p->rozmiar = p->do_wyslania = 0;
}
static void lista(void)
{
    static char b[1024];
    g_npl = 0;
    if (rdfile(L"\\SystemSD\\WBLOGI.LST", b, sizeof(b)) > 0) {
        for (char *p = b; *p; ) {
            char *e = p; while (*e && *e != '\n' && *e != '\r') e++;
            if (*p != '#') dodaj(p, e - p);
            p = e; while (*p == '\n' || *p == '\r') p++;
        }
    }
    if (!g_npl) for (int i = 0; DOMYSLNE[i]; i++) dodaj(DOMYSLNE[i], slen(DOMYSLNE[i]));
}
static int ta_sama(const char *a, const char *b, int n) { for (int i = 0; i < n; i++) if (low(a[i]) != low(b[i])) return 0; return !a[n]; }
static void wczytaj_stan(void)
{
    static char b[2048];
    if (rdfile(L"\\SystemSD\\WBLOGI.STN", b, sizeof(b)) <= 0) return;
    for (char *p = b; *p; ) {                          /* "NAZWA gen wyslane" */
        char *e = p; while (*e && *e != '\n' && *e != '\r') e++;
        char *s = p; while (s < e && *s != ' ') s++;
        for (int i = 0; i < g_npl; i++)
            if (ta_sama(g_pl[i].nazwa, p, s - p)) {
                char *q = s + 1; g_pl[i].gen = atou(q); while (q < e && *q != ' ') q++;
                if (q < e) g_pl[i].wyslane = atou(q + 1);
            }
        p = e; while (*p == '\n' || *p == '\r') p++;
    }
}
static void zapisz_stan(void)
{
    static char b[2048]; int n = 0;
    for (int i = 0; i < g_npl; i++) {
        if (!g_pl[i].gen && !g_pl[i].wyslane) continue;
        n += scpy(b + n, g_pl[i].nazwa); b[n++] = ' '; n += wdec(b + n, g_pl[i].gen); b[n++] = ' ';
        n += wdec(b + n, g_pl[i].wyslane); b[n++] = '\r'; b[n++] = '\n';
    }
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLOGI.STN"), 0x40000000, 0, 0, 2, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(WriteFile, f, U(b), n, U(&wr), 0); CE(CloseHandle, f); }
}
static WCHAR g_wp[40];
static const WCHAR *sciezka(const char *n)
{
    const char *d = "\\SystemSD\\"; int k = 0;
    while (*d) g_wp[k++] = *d++;
    while (*n && k < 38) g_wp[k++] = *n++;
    g_wp[k] = 0; return g_wp;
}
static volatile u32 g_suma, g_nplikow;
static void policz(void)
{
    u32 s = 0, np = 0;
    for (int i = 0; i < g_npl; i++) {
        plik_t *p = &g_pl[i];
        u32 f = CE(CreateFileW, U(sciezka(p->nazwa)), 0x80000000, 3, 0, 3, 0x80, 0);
        p->rozmiar = 0;
        if (f != 0xFFFFFFFF) { p->rozmiar = CE(GetFileSize, f, 0); CE(CloseHandle, f); if (p->rozmiar == 0xFFFFFFFF) p->rozmiar = 0; }
        if (p->rozmiar < p->wyslane) { p->gen++; p->wyslane = 0; }   /* plik obcięty na karcie: nowa generacja */
        p->do_wyslania = p->rozmiar - p->wyslane;
        if (p->do_wyslania) { s += p->do_wyslania; np++; }
    }
    g_suma = s; g_nplikow = np;
}

/* ---------------- LZ4 (format blokowy) ---------------- */
#define KAW 49152
static u8 g_we[KAW], g_wy[KAW + KAW / 255 + 64];
static u16 g_hash[4096];
static u32 rd32(const u8 *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((u32)p[3] << 24); }
static int lz4(const u8 *src, int n, u8 *dst)
{
    int o = 0, i = 0, anchor = 0, lim = n - 12;
    for (int k = 0; k < 4096; k++) g_hash[k] = 0xffff;
    while (i < lim) {
        u32 v = rd32(src + i), h = (v * 2654435761u) >> 20;
        int j = g_hash[h]; g_hash[h] = i;
        if (j == 0xffff || rd32(src + j) != v) { i++; continue; }
        int ml = 4; while (i + ml < n - 5 && src[j + ml] == src[i + ml]) ml++;
        int lit = i - anchor;
        u8 *tok = dst + o++;
        *tok = (lit >= 15 ? 15 : lit) << 4;
        if (lit >= 15) { int x = lit - 15; while (x >= 255) { dst[o++] = 255; x -= 255; } dst[o++] = x; }
        for (int k = 0; k < lit; k++) dst[o++] = src[anchor + k];
        int off = i - j; dst[o++] = off & 255; dst[o++] = off >> 8;
        int m = ml - 4; *tok |= m >= 15 ? 15 : m;
        if (m >= 15) { m -= 15; while (m >= 255) { dst[o++] = 255; m -= 255; } dst[o++] = m; }
        i += ml; anchor = i;
    }
    int lit = n - anchor;
    dst[o++] = (lit >= 15 ? 15 : lit) << 4;
    if (lit >= 15) { int x = lit - 15; while (x >= 255) { dst[o++] = 255; x -= 255; } dst[o++] = x; }
    for (int k = 0; k < lit; k++) dst[o++] = src[anchor + k];
    return o;
}

/* ---------------- modem ---------------- */
#define RAS_CONNECTED 0x2000
static u32 g_hc, g_nasze, g_wpis_nasz;
static WCHAR g_wpis[21];
static void wname(char *b, int *n, const WCHAR *w, int max) { for (int k = 0; k < max && w[k] && *n < 110; k++) b[(*n)++] = w[k] < 128 ? (char)w[k] : '?'; }
static u32 polaczenie(void)                       /* istniejące połączenie RAS (czyjekolwiek) */
{
    static u32 con[52 / 4 * 8]; u32 cb = sizeof(con), cnt = 0; con[0] = 52;
    if (CE(RasEnumConnections, U(con), U(&cb), U(&cnt))) return 0;
    for (u32 i = 0; i < cnt && i < 8; i++) {
        static u32 st[304 / 4]; st[0] = 304;
        if (!CE(RasGetConnectStatus, con[i * 13 + 1], U(st)) && st[1] == RAS_CONNECTED) {
            char b[80]; int n = scpy(b, "polaczenie "); wname(b, &n, (const WCHAR *)&con[i * 13 + 2], 20); line(b, n);
            return con[i * 13 + 1];
        }
    }
    return 0;
}
static int wpis_nawigacji(void)
{
    static u32 ent[48 / 4 * 4]; u32 cb = sizeof(ent), cnt = 0; ent[0] = 48;
    if (CE(RasEnumEntries, 0, 0, U(ent), U(&cb), U(&cnt)) || !cnt) return 0;
    const WCHAR *nm = (const WCHAR *)((char *)ent + 4);
    int k; for (k = 0; k < 20 && nm[k]; k++) g_wpis[k] = nm[k]; g_wpis[k] = 0;
    return 1;
}
/* tymczasowy wpis WBLOGI na modemie TCU (jak sonda modemu, modem.c): szablon z RasGetEntryProperties("") */
static u8 g_re[4096];
static int wpis_wlasny(void)
{
    static u32 dev[296 / 4 * 8]; u32 cb = sizeof(dev), cnt = 0; dev[0] = 296;
    WCHAR *dcm = 0;
    if (!CE(RasEnumDevicesW, U(dev), U(&cb), U(&cnt)))
        for (u32 i = 0; i < cnt && i < 8; i++) {
            WCHAR *p = (WCHAR *)((char *)dev + i * 296 + 4);
            if (p[17] == 'D' && p[18] == 'C' && p[19] == 'M') { dcm = p + 17; break; }
        }
    if (!dcm) { logs("brak modemu DCM w RAS"); return 0; }
    static const u32 kand[] = { 3472, 3468, 3476, 3480, 3464, 3488 };
    u32 r = 1, sz = 0;
    for (u32 i = 0; i < sizeof(kand) / 4 && r; i++) {
        for (u32 j = 0; j < sizeof(g_re); j++) g_re[j] = 0;
        sz = kand[i]; *(u32 *)g_re = sz; u32 sz2 = sizeof(g_re), dsz = 0;
        r = CE(RasGetEntryProperties, 0, U(L""), U(g_re), U(&sz2), 0, U(&dsz));
    }
    if (r) { logn("RasGetEntryProperties blad", r); return 0; }
    WCHAR *num = (WCHAR *)(g_re + 38), *typ = (WCHAR *)(g_re + 1892), *dv = (WCHAR *)(g_re + 1926);
    const char *nr = "*99***1#"; int k; for (k = 0; nr[k]; k++) num[k] = nr[k]; num[k] = 0;
    const char *ty = "modem"; for (k = 0; ty[k]; k++) typ[k] = ty[k]; typ[k] = 0;
    for (k = 0; k < 128 && dcm[k]; k++) dv[k] = dcm[k]; dv[k] = 0;
    *(u32 *)(g_re + 8) = 0; *(u32 *)(g_re + 12) = 0; *(u32 *)(g_re + 4) &= ~0x1u;
    r = CE(RasSetEntryProperties, 0, U(L"WBLOGI"), U(g_re), sz, 0, 0);
    if (r) { logn("RasSetEntryProperties blad", r); return 0; }
    const WCHAR *w = L"WBLOGI"; for (k = 0; w[k]; k++) g_wpis[k] = w[k]; g_wpis[k] = 0;
    g_wpis_nasz = 1; logs("utworzony wpis RAS WBLOGI");
    return 1;
}
static u32 g_blad_ras;
static int dzwon(void)
{
    static u32 dp[1464 / 4]; for (u32 k = 0; k < 1464 / 4; k++) dp[k] = 0;
    dp[0] = 1464; WCHAR *w = (WCHAR *)((char *)dp + 4);
    for (int k = 0; k < 21; k++) w[k] = g_wpis[k];
    u32 pw = 0; CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
    u32 t = CE0(GetTickCount), h = 0, r = CE(RasDial, 0, 0, U(dp), 0, 0, U(&h));
    if (r) { logn("RasDial blad", r); g_blad_ras = r; if (h) CE(RasHangUp, h); return 0; }
    logn("RasDial ms", CE0(GetTickCount) - t);
    g_hc = h; g_nasze = 1; return 1;
}
static volatile u32 g_faza;                         /* 0 nic, 1 modem, 2 wysyłanie, 3 gotowe, 4 błąd, 5 przerwane */
static volatile int g_przerwij;
static const char *volatile g_opis = "";
static int modem_wez(void)
{
    if (g_hc) {                                   /* to samo połączenie dalej żyje? */
        static u32 st[304 / 4]; st[0] = 304;
        if (!CE(RasGetConnectStatus, g_hc, U(st)) && st[1] == RAS_CONNECTED) return 1;
        if (g_nasze) CE(RasHangUp, g_hc);
        g_hc = 0; g_nasze = 0;
    }
    for (int proba = 0; proba < 4 && !g_przerwij; proba++) {
        u32 h = polaczenie();
        if (h) { g_hc = h; g_nasze = 0; return 1; }
        g_opis = "Łączę przez modem TCU...";
        if (!g_wpis[0] && !wpis_nawigacji() && !wpis_wlasny()) return 0;
        if (dzwon()) return 1;
        g_opis = "Modem zajęty - ponawiam...";
        CE(Sleep, 4000 + proba * 3000);
        if (g_wpis_nasz == 0 && !wpis_nawigacji()) g_wpis[0] = 0;   /* wpis CARWINGS mógł zniknąć */
    }
    return 0;
}
static void modem_oddaj(void)
{
    if (g_hc && g_nasze) { CE(RasHangUp, g_hc); CE(Sleep, 3000); logs("rozlaczone"); }
    g_hc = 0; g_nasze = 0;
    if (g_wpis_nasz) { u32 r = CE(RasDeleteEntry, 0, U(L"WBLOGI")); logn("RasDeleteEntry WBLOGI", r); g_wpis_nasz = 0; g_wpis[0] = 0; }
}

/* ---------------- HTTP keep-alive ---------------- */
static u32 g_sock = 0xFFFFFFFF, g_addr;
static u32 resolve(const char *host)
{
    u32 a = 0, part = 0, dots = 0; const char *p = host;
    for (; *p; p++) { if (*p == '.') { a |= part << (dots * 8); part = 0; dots++; } else if (*p >= '0' && *p <= '9') part = part * 10 + (*p - '0'); else break; }
    if (!*p && dots == 3) return a | (part << 24);
    u32 he = CE(WS2__gethostbyname, U(host));
    if (!he) { logn("DNS blad", CE0(WS2__WSAGetLastError)); return 0; }
    u32 *l = *(u32 **)(he + 12);
    return l && l[0] ? *(u32 *)l[0] : 0;
}
static void zamknij(void) { if (g_sock != 0xFFFFFFFF) CE(WS2__closesocket, g_sock); g_sock = 0xFFFFFFFF; }
static int otworz(void)
{
    if (g_sock != 0xFFFFFFFF) return 1;
    if (!g_addr) g_addr = resolve(cfg_host);
    if (!g_addr) return 0;
    u32 s = CE(WS2__socket, 2, 1, 6);
    u32 tv = 30000; CE(WS2__setsockopt, s, 0xFFFF, 0x1006, U(&tv), 4); CE(WS2__setsockopt, s, 0xFFFF, 0x1005, U(&tv), 4);
    u16 sa[8]; for (int i = 0; i < 8; i++) sa[i] = 0;
    sa[0] = 2; sa[1] = (u16)(((cfg_port & 0xff) << 8) | (cfg_port >> 8)); sa[2] = g_addr & 0xFFFF; sa[3] = g_addr >> 16;
    if (CE(WS2__connect, s, U(sa), 16)) { logn("connect blad", CE0(WS2__WSAGetLastError)); CE(WS2__closesocket, s); g_addr = 0; return 0; }
    g_sock = s; return 1;
}
static int wyslij_wszystko(const u8 *p, int n)
{
    while (n > 0) { int k = (int)CE(WS2__send, g_sock, U(p), n, 0); if (k <= 0) return 0; p += k; n -= k; }
    return 1;
}
static u8 g_rx[2048];
/* odpowiedź: status, ciało (do max); -1 = błąd połączenia */
static int odbierz(u8 **cialo, int *dl)
{
    int tot = 0, nagl = -1;
    for (;;) {
        int k = (int)CE(WS2__recv, g_sock, U(g_rx + tot), sizeof(g_rx) - 1 - tot, 0);
        if (k <= 0) return -1;
        tot += k;
        for (int i = 0; i + 3 < tot; i++) if (g_rx[i] == '\r' && g_rx[i + 1] == '\n' && g_rx[i + 2] == '\r' && g_rx[i + 3] == '\n') { nagl = i + 4; break; }
        if (nagl >= 0 || tot >= (int)sizeof(g_rx) - 1) break;
    }
    if (nagl < 0 || tot < 12 || sncmp((char *)g_rx, "HTTP/1.", 7)) return -1;
    int status = (g_rx[9] - '0') * 100 + (g_rx[10] - '0') * 10 + (g_rx[11] - '0');
    int cl = -1, zamk = g_rx[7] == '0';
    for (int i = 0; i < nagl; i++) {
        if (g_rx[i] != '\n') continue;
        const char *h = (const char *)g_rx + i + 1; const char *a = "content-length:", *c = "connection: close";
        int j = 0; while (a[j] && low(h[j]) == a[j]) j++;
        if (!a[j]) { const char *v = h + j; while (*v == ' ') v++; cl = atou(v); }
        j = 0; while (c[j] && low(h[j]) == c[j]) j++;
        if (!c[j]) zamk = 1;
    }
    if (cl < 0 || nagl + cl > (int)sizeof(g_rx) - 1) return -1;
    while (tot < nagl + cl) { int k = (int)CE(WS2__recv, g_sock, U(g_rx + tot), nagl + cl - tot, 0); if (k <= 0) return -1; tot += k; }
    if (zamk) zamknij();
    *cialo = g_rx + nagl; *dl = cl;
    return status;
}
static u32 g_boot, g_seq;
static char g_req[512];
/* jeden kawałek pliku p od offsetu o (n bajtów w g_we, 0 = pytanie o stan); wynik: ile HA ma, -1 błąd sieci, -2 odmowa */
static s32 kawalek(const char *nazwa, u32 gen, u32 o, int n)
{
    u8 nonce[12], tag[16];
    u32 t = CE0(GetTickCount); g_seq++;
    for (int i = 0; i < 4; i++) { nonce[i] = g_boot >> (8 * i); nonce[4 + i] = t >> (8 * i); nonce[8 + i] = g_seq >> (8 * i); }
    int c = 0, bl = 0;
    if (n > 0) { bl = lz4(g_we, n, g_wy); c = 1; if (bl >= n) { for (int i = 0; i < n; i++) g_wy[i] = g_we[i]; bl = n; c = 0; } }
    char nh[25]; bhex(nh, nonce, 12); nh[24] = 0;
    static char aad[160]; int an = scpy(aad, "LL1q|"); an += scpy(aad + an, nh); aad[an++] = '|';
    an += scpy(aad + an, nazwa); aad[an++] = '|'; an += wdec(aad + an, gen); aad[an++] = '|'; an += wdec(aad + an, o); aad[an++] = '|';
    an += wdec(aad + an, n); aad[an++] = '|'; aad[an++] = '0' + c;
    aead_seal(cfg_key, nonce, (u8 *)aad, an, g_wy, bl, tag);
    for (int i = 0; i < 16; i++) g_wy[bl + i] = tag[i];
    int q = scpy(g_req, "POST "); q += scpy(g_req + q, cfg_path); q += scpy(g_req + q, "?v=1&n="); q += scpy(g_req + q, nh);
    q += scpy(g_req + q, "&f="); q += scpy(g_req + q, nazwa); q += scpy(g_req + q, "&g="); q += wdec(g_req + q, gen);
    q += scpy(g_req + q, "&o="); q += wdec(g_req + q, o); q += scpy(g_req + q, "&r="); q += wdec(g_req + q, n);
    q += scpy(g_req + q, "&c="); g_req[q++] = '0' + c;
    q += scpy(g_req + q, " HTTP/1.1\r\nHost: "); q += scpy(g_req + q, cfg_host);
    q += scpy(g_req + q, "\r\nUser-Agent: leafmod-logi/1\r\nContent-Type: application/octet-stream\r\nContent-Length: ");
    q += wdec(g_req + q, bl + 16); q += scpy(g_req + q, "\r\nConnection: keep-alive\r\n\r\n");
    for (int proba = 0; proba < 2; proba++) {               /* serwer mógł zamknąć bezczynne połączenie */
        if (!otworz()) return -1;
        if (!wyslij_wszystko((u8 *)g_req, q) || !wyslij_wszystko(g_wy, bl + 16)) { zamknij(); continue; }
        u8 *b; int dl;
        int st = odbierz(&b, &dl);
        if (st < 0) { zamknij(); continue; }
        if (st != 200) { logn("HTTP", st); zamknij(); return -2; }
        if (dl < 28) return -2;
        u8 raad[17]; scpy((char *)raad, "LL1r|"); for (int i = 0; i < 12; i++) raad[5 + i] = nonce[i];
        int cn = dl - 28;
        if (!aead_open(cfg_key, b, raad, 17, b + 12, cn, b + 12 + cn)) { logs("odpowiedz: zly tag"); return -2; }
        b[12 + cn] = 0;
        if (b[12] != 'O' || b[13] != 'K') return -2;
        return (s32)atou((char *)b + 15);
    }
    return -1;
}

/* ---------------- wysyłka (osobny wątek) ---------------- */
static volatile u32 g_wyslane, g_razem, g_t0, g_tk, g_bajtow_sieci;
static volatile int g_biezacy = -1;
/* ostatnia udana wysyłka w tym uruchomieniu radia: logi (WBFAST.TXT co 100 ms, WB_CAN.TXT, nasz WBLOGI.LOG) rosną
 * dalej, więc po wysyłce zawsze "coś jest" - ekran pokazuje wtedy sukces, a przyrost jako zapis bieżącej jazdy */
static volatile u32 g_ok_t, g_ok_bajtow;
static char g_blad[64];
static void blad(const char *s) { int n = 0; while (s[n] && n < 63) { g_blad[n] = s[n]; n++; } g_blad[n] = 0; logs(s); }
static u32 g_ev;
static int jeden_plik(plik_t *p)
{
    char b[96]; int n;
    s32 ma = kawalek(p->nazwa, p->gen, 0, 0);               /* ile HA już ma */
    if (ma < 0) return ma;
    if ((u32)ma > p->rozmiar) { p->gen++; p->wyslane = 0; ma = kawalek(p->nazwa, p->gen, 0, 0); if (ma < 0) return ma; }
    if ((u32)ma != p->wyslane) {
        n = scpy(b, p->nazwa); n += scpy(b + n, ": HA ma "); n += wdec(b + n, ma); n += scpy(b + n, ", karta mowila "); n += wdec(b + n, p->wyslane); line(b, n);
        s32 d = (s32)ma - (s32)p->wyslane; g_wyslane += d; if ((s32)g_wyslane < 0) g_wyslane = 0;
        p->wyslane = ma;
    }
    u32 f = CE(CreateFileW, U(sciezka(p->nazwa)), 0x80000000, 3, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return 0;
    int wynik = 0;
    while (p->wyslane < p->rozmiar && !g_przerwij) {
        u32 ile = p->rozmiar - p->wyslane; if (ile > KAW) ile = KAW;
        CE(SetFilePointer, f, p->wyslane, 0, 0);
        u32 rd = 0; CE(ReadFile, f, U(g_we), ile, U(&rd), 0);
        if (!rd) break;
        s32 ma2 = kawalek(p->nazwa, p->gen, p->wyslane, rd);
        if (ma2 < 0) { wynik = ma2; break; }
        g_bajtow_sieci += rd;
        if ((u32)ma2 == p->wyslane) { logs("HA nie przyjmuje dalej (limit?)"); wynik = -2; break; }
        s32 d = ma2 - (s32)p->wyslane;                    /* < 0: HA czegoś nie ma, wysyłamy od jego miejsca */
        g_wyslane += d; if ((s32)g_wyslane < 0) g_wyslane = 0;
        p->wyslane = ma2;
        zapisz_stan();
        if (g_ev) CE(EventModify, g_ev, 3);
    }
    CE(CloseHandle, f);
    return wynik;
}
static u32 nadawca(void *arg)
{
    CE(SetKMode, 1);
    char b[96]; int n;
    logs("nadawca start"); lflush();
    g_przerwij = 0; g_blad[0] = 0; g_bajtow_sieci = 0; g_biezacy = -1;
    lista(); wczytaj_stan(); policz();
    g_razem = g_suma; g_wyslane = 0; g_t0 = CE0(GetTickCount);
    n = scpy(b, "=== wysylka: "); n += wdec(b + n, g_suma); n += scpy(b + n, " B w "); n += wdec(b + n, g_nplikow); n += scpy(b + n, " plikach"); line(b, n); lflush();
    /* licznik wysyłek (część nonce, nie może się powtórzyć dla klucza); 0x4c w najstarszym bajcie odróżnia od alertów */
    { char c[16]; if (rdfile(L"\\SystemSD\\WBLOGI.CNT", c, sizeof(c)) > 0) g_boot = atou(c); g_boot++;
      int k = wdec(c, g_boot); u32 fh = CE(CreateFileW, U(L"\\SystemSD\\WBLOGI.CNT"), 0x40000000, 0, 0, 2, 0x80, 0);
      if (fh != 0xFFFFFFFF) { u32 wr; CE(WriteFile, fh, U(c), k, U(&wr), 0); CE(CloseHandle, fh); } else g_boot ^= CE0(GetTickCount) << 12; }
    u32 g_boot_n = 0x4c000000u | (g_boot & 0xffffff); g_boot = g_boot_n;
    g_faza = 1; g_opis = "Przejmuję modem...";
    static int wsa; if (!wsa) { static u32 d[100]; CE(WS2__WSAStartup, 0x0202, U(d)); wsa = 1; }
    int ok = 0, bledy = 0;
    if (!modem_wez()) { blad(g_blad_ras ? "Modem nie łączy się (RasDial)" : "Brak modemu / wpisu RAS"); goto koniec; }
    g_faza = 2;
    for (int i = 0; i < g_npl && !g_przerwij; ) {
        plik_t *p = &g_pl[i];
        if (!p->rozmiar) { i++; continue; }
        g_biezacy = i; g_opis = p->nazwa;
        int r = jeden_plik(p);
        if (r == -2) { blad("HA odrzuca dane - sprawdź klucz i integrację"); goto koniec; }
        if (r == -1) {                                         /* sieć: połączenie od nowa, potem modem od nowa */
            zamknij();
            if (++bledy > 6) { blad("Połączenie z HA się urywa"); goto koniec; }
            g_opis = "Połączenie przerwane - wznawiam...";
            CE(Sleep, 2000);
            if (!modem_wez()) { blad("Modem nie łączy się ponownie"); goto koniec; }
            continue;
        }
        i++;
    }
    if (!g_przerwij) kawalek("KONIEC", 0, 0, 0);                /* HA: koniec wysyłki, przelicz przejazdy */
    ok = !g_przerwij;
koniec:
    zamknij();
    modem_oddaj();
    zapisz_stan();
    g_tk = CE0(GetTickCount);
    g_biezacy = -1;
    n = scpy(b, ok ? "=== koniec, wyslane " : g_przerwij ? "=== przerwane, wyslane " : "=== blad, wyslane "); n += wdec(b + n, g_wyslane);
    n += scpy(b + n, " B, siec "); n += wdec(b + n, g_bajtow_sieci); n += scpy(b + n, " B, s "); n += wdec(b + n, (g_tk - g_t0) / 1000); line(b, n); lflush();
    lista(); wczytaj_stan(); policz();
    if (ok) { g_ok_t = g_tk; g_ok_bajtow = g_wyslane; }
    g_faza = ok ? 3 : g_przerwij ? 5 : 4;
    if (g_ev) CE(EventModify, g_ev, 3);
    return 0;
}

/* ---------------- rysowanie ---------------- */
static volatile u16 *fb;
static u32 fbphys[2], cur;
typedef struct { short x, y, w, h; u32 co; } strefa_t;
#define NSTR 8
static strefa_t g_stref[NSTR]; static int g_nstr;
#define S_ZAMKNIJ 1
#define S_WYSLIJ 2
#define S_PRZERWIJ 3
static void strefa(int x, int y, int w, int h, u32 co) { if (g_nstr < NSTR) { strefa_t *z = &g_stref[g_nstr++]; z->x = x; z->y = y; z->w = w; z->h = h; z->co = co; } }
static void fill(int x, int y, int w, int h, u16 c)
{
    if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; }
    if (x + w > W) w = W - x; if (y + h > H) h = H - y;
    for (int j = y; j < y + h; j++) { volatile u16 *p = fb + j * W + x; for (int i = 0; i < w; i++) p[i] = c; }
}
static void frame(int x, int y, int w, int h, int t, u16 c) { fill(x, y, w, t, c); fill(x, y + h - t, w, t, c); fill(x, y, t, h, c); fill(x + w - t, y, t, h, c); }
static u16 blend(u16 bg, u16 fg, int a)
{
    int rb = (bg >> 11) & 31, gb = (bg >> 5) & 63, bb = bg & 31, rf = (fg >> 11) & 31, gf = (fg >> 5) & 63, bf = fg & 31;
    return (((rb * (15 - a) + rf * a) / 15) << 11) | (((gb * (15 - a) + gf * a) / 15) << 5) | ((bb * (15 - a) + bf * a) / 15);
}
static const glyph_t *findg(const font_t *f, int cp)
{
    int lo = 0, hi = f->n - 1;
    while (lo <= hi) { int m = (lo + hi) / 2; if (f->g[m].cp == cp) return &f->g[m]; if (f->g[m].cp < cp) lo = m + 1; else hi = m - 1; }
    return 0;
}
static int utf8(const char **s)
{
    const unsigned char *p = (const unsigned char *)*s; int c = *p++;
    if (c >= 0xe0) { c = ((c & 15) << 12) | ((p[0] & 63) << 6) | (p[1] & 63); p += 2; }
    else if (c >= 0xc0) { c = ((c & 31) << 6) | (p[0] & 63); p += 1; }
    *s = (const char *)p; return c;
}
static int gadv(const font_t *f, int cp) { const glyph_t *g = findg(f, cp); if (!g) g = findg(f, '?'); return g ? g->adv : 0; }
static int glyph(const font_t *f, int x, int y, int cp, u16 fg)
{
    const glyph_t *g = findg(f, cp);
    if (!g) { g = findg(f, '?'); if (!g) return x; }
    const unsigned char *d = f->data + g->off; int k = 0;
    for (int j = 0; j < g->h; j++) {
        int yy = y + g->yo + j;
        for (int i = 0; i < g->w; i++, k++) {
            int a = (d[k >> 1] >> ((k & 1) * 4)) & 15, xx = x + g->xo + i;
            if (!a || xx < 0 || xx >= W || yy < 0 || yy >= H) continue;
            fb[yy * W + xx] = a == 15 ? fg : blend(fb[yy * W + xx], fg, a);
        }
    }
    return x + g->adv;
}
static int text(const font_t *f, int x, int y, const char *s, u16 fg) { while (*s) x = glyph(f, x, y, utf8(&s), fg); return x; }
static int twidth(const font_t *f, const char *s) { int w = 0; while (*s) w += gadv(f, utf8(&s)); return w; }
static void przycisk(int x, int y, int w, int h, const char *t, u16 c, u32 co)
{
    frame(x, y, w, h, 2, c);
    text(&f20m, x + (w - twidth(&f20m, t)) / 2, y + (h - 25) / 2, t, c);
    strefa(x - 6, y - 6, w + 12, h + 12, co);
}
static int rozmiar_txt(char *b, u32 v)                /* 1 234 567 -> "1,23 MB", 12 345 -> "12,1 KB" */
{
    int n;
    if (v < 1024) { n = wdec(b, v); return n + scpy(b + n, " B"); }
    if (v < 1048576) { u32 x = v * 10 / 1024; n = wdec(b, x / 10); b[n++] = ','; n += wdec(b + n, x % 10); return n + scpy(b + n, " KB"); }
    u32 x = (v >> 10) * 100 >> 10; n = wdec(b, x / 100); b[n++] = ','; b[n++] = '0' + x % 100 / 10; b[n++] = '0' + x % 10;
    return n + scpy(b + n, " MB");
}
static int czas_txt(char *b, u32 s) { int n = wdec(b, s / 60); b[n++] = ':'; b[n++] = '0' + s % 60 / 10; b[n++] = '0' + s % 10; return n; }

static u32 promil(u32 a, u32 c) { if (!c) return 0; if (a >= c) return 1000; return c > 4000000 ? a / (c / 1000) : a * 1000 / c; }
static void render(void)
{
    char b[120]; int n;
    fill(0, 0, W, H, C_BLACK);
    g_nstr = 0;
    u32 f = g_faza;
    przycisk(W - 18 - 128, 8, 128, 38, "Zamknij", C_GREY, S_ZAMKNIJ);     /* w trakcie: wysyłka idzie dalej w tle */
    text(&f22b, 18, 14, "Wyślij logi do HA", C_TEXT);
    fill(18, 52, W - 36, 1, C_LINE);
    if (!cfg_host[0] || !cfg_haskey) {
        text(&f26m, 18, 90, "Brak konfiguracji HA", C_AMBER);
        text(&f20m, 18, 140, "Kreator leafmod: alerty z HA (wba.cfg: host i klucz).", C_GREY);
        return;
    }
    n = scpy(b, "HA: "); n += scpy(b + n, cfg_host); if (cfg_port != 80) { b[n++] = ':'; n += wdec(b + n, cfg_port); } b[n] = 0;
    text(&f15, 18, 62, b, C_GREY);
    if (f == 0 || f >= 3) {
        int y = 92;
        const int po_ok = g_ok_t && (f == 0 || f == 3);
        if (po_ok) {                                   /* była udana wysyłka: sukces + to, co przybyło od tego czasu */
            u32 min = (CE0(GetTickCount) - g_ok_t) / 60000;
            n = scpy(b, "Wysłano "); n += rozmiar_txt(b + n, g_ok_bajtow);
            if (f == 3) { n += scpy(b + n, " w "); n += czas_txt(b + n, (g_tk - g_t0) / 1000); }
            else if (min < 1) n += scpy(b + n, " przed chwilą");
            else { n += scpy(b + n, ", "); n += wdec(b + n, min); n += scpy(b + n, " min temu"); }
            b[n] = 0; text(&f26m, 18, y, b, C_GREEN); y += 48;
            if (g_suma) {
                n = scpy(b, "Od tego czasu przybyło "); n += rozmiar_txt(b + n, g_suma);
                n += scpy(b + n, " - zapis bieżącej jazdy,"); b[n] = 0; text(&f20m, 18, y, b, C_GREY); y += 30;
                text(&f20m, 18, y, "pójdzie z następną wysyłką.", C_GREY); y += 46;
            } else { text(&f20m, 18, y, "Wszystko jest w HA.", C_GREY); y += 46; }
        } else {
            if (f == 4) { text(&f26m, 18, y, g_blad, C_AMBER); y += 48; }
            else if (f == 5) { n = scpy(b, "Przerwane, wysłano "); n += rozmiar_txt(b + n, g_wyslane); b[n] = 0; text(&f26m, 18, y, b, C_AMBER); y += 48; }
            const font_t *fz = f ? &f20m : &f26m;
            if (g_suma) { n = scpy(b, "Do wysłania: "); n += rozmiar_txt(b + n, g_suma); n += scpy(b + n, " w "); n += wdec(b + n, g_nplikow);
                n += scpy(b + n, g_nplikow == 1 ? " pliku" : " plikach"); b[n] = 0; text(fz, 18, y, b, C_TEXT); }
            else text(fz, 18, y, "Wszystko jest już w HA", C_GREEN);
            y += f ? 36 : 46;
        }
        int k = 0;
        for (int i = 0; i < g_npl && k < (po_ok ? 4 : 7); i++) {
            plik_t *p = &g_pl[i];
            if (!p->do_wyslania) continue;
            u16 c = po_ok ? C_GREY : C_TEXT;
            text(&f20m, 36, y, p->nazwa, c);
            n = rozmiar_txt(b, p->do_wyslania); b[n] = 0;
            text(&f20m, 420 - twidth(&f20m, b), y, b, c);
            if (p->wyslane && !po_ok) { n = scpy(b, "(w HA już "); n += rozmiar_txt(b + n, p->wyslane); b[n++] = ')'; b[n] = 0; text(&f15, 440, y + 4, b, C_GREY); }
            y += 30; k++;
        }
        if (g_suma) przycisk(W - 18 - 260, H - 18 - 64, 260, 64, f == 4 || f == 5 ? "Ponów" : po_ok ? "Wyślij nowe" : "Wyślij", C_CYAN, S_WYSLIJ);
        if (f == 3) text(&f15, 18, H - 30, "HA przelicza raport przejazdów (panel Leafmod).", C_GREY);
        return;
    }
    /* w trakcie */
    text(&f26m, 18, 96, f == 1 ? "Modem" : "Wysyłanie", C_CYAN);
    const char *o = g_opis; text(&f20m, 18, 140, o ? o : "", C_TEXT);
    int bx = 18, by = 196, bw = W - 36, bh = 34;
    frame(bx, by, bw, bh, 2, C_GREY);
    u32 raz = g_razem ? g_razem : 1, wys = g_wyslane > raz ? raz : g_wyslane;
    int pw = (bw - 8) * (int)promil(wys, raz) / 1000;
    fill(bx + 4, by + 4, pw, bh - 8, C_CYAN);
    n = rozmiar_txt(b, wys); n += scpy(b + n, " / "); n += rozmiar_txt(b + n, g_razem); n += scpy(b + n, " · ");
    n += wdec(b + n, promil(wys, raz) / 10); b[n++] = '%'; b[n] = 0;
    text(&f20m, 18, 266, b, C_TEXT);
    u32 dt = (CE0(GetTickCount) - g_t0) / 1000;
    if (f == 2 && dt > 3 && g_bajtow_sieci) {
        u32 v = g_bajtow_sieci / dt;                         /* B/s danych logów (przed kompresją) */
        n = rozmiar_txt(b, v); n += scpy(b + n, "/s");
        if (v && g_razem > wys) { n += scpy(b + n, " · zostało ok. "); n += czas_txt(b + n, (g_razem - wys) / v); }
        b[n] = 0; text(&f20m, 18, 300, b, C_GREY);
    }
    n = scpy(b, "czas "); n += czas_txt(b + n, dt); n += scpy(b + n, " · po zamknięciu ekranu wysyłka trwa dalej"); b[n] = 0; text(&f15, 18, 340, b, C_GREY);
    przycisk(W - 18 - 200, H - 18 - 64, 200, 64, g_przerwij ? "Kończę..." : "Przerwij", g_przerwij ? C_GREY : C_AMBER, S_PRZERWIJ);
}

/* ---------------- płaszczyzna P5 (jak ladowarki.c) ---------------- */
static void *g_hinst;
static u32 g_started;
static volatile u32 g_cam, g_camhid, g_want, g_visible, g_ready, g_front, g_tap, g_tapx, g_tapy, g_lastacc;
static u32 orig_evh, g_aui, g_auiold;
static u32 s8[NSAVE], sdptsr;
static volatile u32 mydppr, navdppr;
static u32 strip_me(u32 v) { u32 o = 0; int k = 0; for (int i = 0; i < 8; i++) { u32 nb = (v >> (i * 4)) & 0xf; if (nb == MYNIB) continue; o |= nb << (k * 4); k++; } return o; }
static u32 with_me(u32 nav) { return (strip_me(nav) << 4) | MYNIB; }
static void plane_regs(u32 dsa)
{
    static const u16 off[] = { 0x04, 0x10, 0x14, 0x18, 0x1c, 0x30, 0x34, 0x08, 0x90 };
    const u32 val[] = { W, W, H, 0, 0, 0, 0, 0xff, 0 };
    for (int i = 0; i < 9; i++) if (PL(MYPL, off[i]) != val[i]) PL(MYPL, off[i]) = val[i];
    if (PL(MYPL, 0x20) != fbphys[0] && PL(MYPL, 0x20) != fbphys[1]) PL(MYPL, 0x20) = dsa;
    if (PL(MYPL, 0x00) != 0x4001) PL(MYPL, 0x00) = 0x4001;
}
static void plane_show(void)
{
    for (int i = 0; i < NSAVE; i++) s8[i] = PL(MYPL, i * 4);
    navdppr = strip_me(R(DPPR)); sdptsr = R(DPTSR);
    PL(MYPL, 0x20) = g_front; plane_regs(g_front);
    R(DPTSR) = sdptsr & ~(1u << (MYPL - 1));
    mydppr = with_me(navdppr); R(DPPR) = mydppr;
}
static void plane_hide(void)
{
    R(DPPR) = navdppr; R(DPTSR) = sdptsr;
    for (int i = NSAVE - 1; i >= 0; i--) PL(MYPL, i * 4) = s8[i];
}
static u32 keeper(void *arg)
{
    CE(SetKMode, 1);
    for (;;) {
        if (g_want != g_visible) {
            if (g_want) { plane_show(); g_visible = 1; }
            else { g_visible = 0; plane_hide(); }
        }
        if (g_visible) {
            u32 d = R(DPPR);
            if (d != mydppr) {
                u32 mask = 0;
                for (int i = 0; i < 8; i++) if (((d ^ mydppr) >> (i * 4)) & 0xf) mask |= 0xfu << (i * 4);
                navdppr = (navdppr & ~mask) | (d & mask);
                mydppr = with_me(navdppr); R(DPPR) = mydppr;
            }
            if (R(DPTSR) & (1u << (MYPL - 1))) R(DPTSR) &= ~(1u << (MYPL - 1));
            if (PL(MYPL, 0x20) != g_front) PL(MYPL, 0x20) = g_front;
            plane_regs(g_front);
        }
        CE(Sleep, 1);
    }
    return 0;
}
static u32 aui_hook(u32 hwnd, u32 msg, u32 wp, u32 lp)
{
    if (g_visible && msg >= 0x200 && msg <= 0x202) {
        if (msg == 0x201) { g_tapx = lp & 0xffff; g_tapy = lp >> 16; g_tap = 1; if (g_ev) CE(EventModify, g_ev, 3); }
        return 0;
    }
    return CE(CallWindowProcW, g_auiold, hwnd, msg, wp, lp);
}
static volatile u32 g_otworz;
static void hook_evh(u32 ctx, u32 id)
{
    for (int i = 0; i < 3; i++)
        if (EV_MENU[i] && id == EV_MENU[i]) {            /* Informacje > LeafMod > Wyślij logi do HA */
            if (g_ready && !g_cam) { g_otworz = 1; if (g_ev) CE(EventModify, g_ev, 3); }
            return;                                       /* fabryczny ekran pogody TMC się nie otwiera */
        }
    if (EV_CAMON && id == EV_CAMON) { g_cam = 1; if (g_want) { g_want = 0; g_camhid = 1; } }
    else if (EV_CAMOFF && id == EV_CAMOFF) { g_cam = 0; if (g_camhid) { g_camhid = 0; g_want = 1; } }
    if (EV_TOGGLE && id == EV_TOGGLE) {
        u32 t = CE0(GetTickCount);
        if (t - g_lastacc > 400) { g_lastacc = t; if (!g_cam && g_ready) { if (g_want) g_want = 0; else g_otworz = 1; } if (g_ev) CE(EventModify, g_ev, 3); }
        if (g_tryb & 1) return;
    } else for (int i = 0; i < 3; i++)
        if (EV_INNE[i] && id == EV_INNE[i] && g_want) { g_want = 0; g_camhid = 0; }
    const u32 a[4] = { ctx, id, 0, 0 };
    ce_call((void *)orig_evh, 2, a);
}
static void install_hook(void)
{
    u32 ss = CE(LoadLibraryW, U(L"ScreenState.dll"));
    u32 evh = ss ? CE(GetProcAddressW, ss, U(L"?EventHandler@StateContext@ScreenState@HCXFC@@QAAXH@Z")) : 0;
    u32 old = 0; CE(VirtualProtect, U(IAT_EVENTHANDLER), 4, 0x04, U(&old));
    orig_evh = *IAT_EVENTHANDLER;
    char b[80]; int n;
    if (evh && orig_evh) {
        *IAT_EVENTHANDLER = U(hook_evh);
        n = scpy(b, orig_evh == evh ? "hook ok" : "hook ok (za innym programem ");
        if (orig_evh != evh) { n += whex(b + n, orig_evh, 8); b[n++] = ')'; }
    } else n = scpy(b, "hook FAILED");
    line(b, n);
}
static int dotyk(int x, int y)
{
    for (int i = 0; i < g_nstr; i++) {
        strefa_t *z = &g_stref[i];
        if (x < z->x || y < z->y || x >= z->x + z->w || y >= z->y + z->h) continue;
        if (z->co == S_ZAMKNIJ) { g_want = 0; return 0; }
        if (z->co == S_WYSLIJ && g_faza != 1 && g_faza != 2) {
            g_faza = 1; g_opis = "Przejmuję modem..."; g_wyslane = 0; g_razem = g_suma; g_t0 = CE0(GetTickCount);
            u32 h = CE(CreateThread, 0, 0, U(nadawca), 0, 0, 0);
            if (h) CE(CloseHandle, h); else g_faza = 0;
            return 1;
        }
        if (z->co == S_PRZERWIJ) { g_przerwij = 1; return 1; }
    }
    return 0;
}

/* ---------------- główna pętla ---------------- */
static u32 g_przel;
static u32 worker(void *arg)
{
    char b[96]; int n;
    g_przel = CE(CreateEventW, 0, 0, 0, U(L"WBLOGI_PRZELACZ"));
    if (g_przel && CE0(GetLastError) == 183) {        /* druga kopia (przycisk): przełącz pierwszą i koniec */
        CE(EventModify, g_przel, 3); CE(CloseHandle, g_przel);
        CE(FreeLibraryAndExitThread, U(g_hinst), 0);
        return 0;
    }
    CE(SetKMode, 1);
    T0 = CE0(GetTickCount);
    u16 st[8]; CE(GetLocalTime, U(st));
    n = scpy(b, "=== WB logi start "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); line(b, n);
    {
        u32 p[11] = { 0, 0x01cd81e4, 0x0068, 0x0067, 0, 0, 0, 0xc17, 0, 0, 1 };
        self_params(g_hinst, p, 11);
        EV_TOGGLE = p[0]; IAT_EVENTHANDLER = (volatile u32 *)p[1]; EV_CAMON = p[2]; EV_CAMOFF = p[3];
        EV_INNE[0] = p[4]; EV_INNE[1] = p[5]; EV_INNE[2] = p[6]; EV_MENU[0] = p[7]; EV_MENU[1] = p[8]; EV_MENU[2] = p[9]; g_tryb = p[10];
        n = scpy(b, "menu 0x"); n += whex(b + n, EV_MENU[0], 3); n += scpy(b + n, " przycisk 0x"); n += whex(b + n, EV_TOGGLE, 3); line(b, n);
    }
    int cfg = read_cfg();
    n = scpy(b, cfg ? "konfiguracja ok, host " : "konfiguracja NIEPELNA (wba.cfg)"); if (cfg) n += scpy(b + n, cfg_host); line(b, n);
    install_hook();
    g_aui = CE(FindWindowW, U(L"AUIAPP"), 0);
    if (g_aui) g_auiold = CE(SetWindowLongW, g_aui, (u32)-4, U(aui_hook));
    logs(g_auiold ? "dotyk ok" : "dotyk NIEDOSTEPNY");
    int duok = PL(1, 0x10) == W && PL(1, 0x14) == H;
    if (duok) {
        u32 phys = 0, va = CE(AllocPhysMem, W * H * 2 * 2, 0x04 | 0x200, 0, 0, U(&phys));
        if (va && phys) { fbphys[0] = phys & 0x1ffffff0u; fbphys[1] = (phys + W * H * 2) & 0x1ffffff0u; } else duok = 0;
    }
    logs(duok ? "ekran ok" : "ekran NIEDOSTEPNY");
    lflush();
    if (!duok) return 0;
    g_ev = CE(CreateEventW, 0, 0, 0, 0);
    u32 h = CE(CreateThread, 0, 0, U(keeper), 0, 0, 0);
    if (h) { CE(CeSetThreadPriority, h, 150); CE(CloseHandle, h); }
    lista(); wczytaj_stan(); policz();
    fb = (volatile u16 *)(0xa0000000u | fbphys[0]); render(); g_front = fbphys[0]; cur = 1;
    g_ready = 1;
    g_want = !(g_tryb & 1);
    u32 tod = 0, wasvis = 0, fz = g_faza;
    for (;;) {
        u32 now = CE0(GetTickCount); int redraw = 0;
        if (g_otworz) {
            g_otworz = 0;
            if (g_faza != 1 && g_faza != 2) { if (g_faza) g_faza = 0; lista(); wczytaj_stan(); policz(); }
            n = scpy(b, "ekran: do wyslania "); n += wdec(b + n, g_suma); n += scpy(b + n, " B"); line(b, n); lflush();
            g_want = 1; redraw = 1;
        }
        if (g_przel && !CE(WaitForSingleObject, g_przel, 0)) { if (g_want) g_want = 0; else g_otworz = 1; }
        if (g_visible && !wasvis) redraw = 1;
        wasvis = g_visible;
        if (g_tap) {
            g_tap = 0; int r = dotyk(g_tapx, g_tapy);
            n = scpy(b, "dotyk "); n += wdec(b + n, g_tapx); b[n++] = ','; n += wdec(b + n, g_tapy); n += scpy(b + n, " faza "); n += wdec(b + n, g_faza); line(b, n); lflush();
            if (r) redraw = 1;
        }
        if (g_visible && (g_faza == 1 || g_faza == 2) && now - tod >= 500) redraw = 1;
        if (g_faza != fz) { fz = g_faza; redraw = 1; }
        if (redraw && g_visible) {
            tod = now;
            fb = (volatile u16 *)(0xa0000000u | fbphys[cur]);
            render();
            g_front = fbphys[cur]; cur ^= 1;
        }
        if (g_ev) CE(WaitForSingleObject, g_ev, 250); else CE(Sleep, 250);
    }
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1 && !g_started) { g_started = 1; g_hinst = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
