/* alerty.c (wba.dll) - alerty z Home Assistanta na ekranie nawigacji QY7 (X210ECNI.181).
 *
 * Start: autostart z karty (leaf_hook --site auto): przy pierwszym zdarzeniu interfejsu po
 * uruchomieniu radia ScreenStateCC ładuje \SystemSD\wba.dll (wb_start.dll), a ten ładuje ten plik
 * jako \SystemSD\wbalert.dll. Program zostaje w pamięci.
 *
 * Co robi: co `co_ile` sekund pyta HA przez modem TCU (RAS + gołe HTTP, w systemie nie ma TLS),
 * zapytanie i odpowiedź chronione ChaCha20-Poly1305 (aead.h, protokół w HA: leaf_alerty/protokol.py).
 * Nowy alert pokazuje raz jako pasek u góry ekranu (płaszczyzna P5, jak ekran baterii), na
 * `sekundy` sekund; w następnym zapytaniu potwierdza HA, że go pokazał.
 * Modem: jeśli jest już połączenie (np. nawigacja pobiera kanał OCW) - używa go i nie rozłącza;
 * inaczej dzwoni wpisem RAS nawigacji i po zapytaniu się rozłącza (modem wolny między zapytaniami).
 * Współpraca z CARWINGS (Telema.exe tworzy wpis RAS, zarządza APN i sam dzwoni): nie dzwonimy przez
 * `grzecznosc` s po zobaczeniu cudzego połączenia, po błędzie RasDial odstęp rośnie (do 30 min),
 * odstępy mają losowe przesunięcie, a przy braku wpisu RAS log pokazuje urządzenia i połączenia.
 * Gdy płaszczyzna P5 jest zajęta (ekran baterii otwarty), alert czeka, aż się zwolni.
 *
 * Konfiguracja: \SystemSD\wba.cfg (z leafmod): host=, port=, sciezka=, klucz= (64 hex),
 *   co_ile= (s, domyślnie 180), start= (s po starcie, domyślnie 90), grzecznosc= (s, domyślnie 120), test= (1: zamiast sieci
 *   czyta \SystemSD\wba_test.txt w formacie treści protokołu - do emulatora).
 * Log: \SystemSD\wba.log (bez klucza i treści alertów, tylko id i wyniki).
 *
 * Akumulator 12 V (wb_leafspy, aku12.h): ostrzeżenia przychodzą zdarzeniem WB12V_ALERT
 * (GetEventData: numer<<16 | kod<<8 | napięcie w 1/16 V) i są pokazywane od razu, także bez HA;
 * ich id zaczyna się od '!', więc nie trafiają do potwierdzeń. Bieżące dane (WB12V_DANE, 8 hex)
 * idą do HA w zapytaniu jako a= (objęte tagiem). Gdy HA ich nie zna (404), wysyłamy dalej bez a=.
 */
#include "ce.h"
#include "fonts.h"
#include "aead.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep); IMPORT(SetKMode); IMPORT(GetTickCount);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(ReadFile); IMPORT(SetFilePointer); IMPORT(GetFileSize);
IMPORT(GetLocalTime); IMPORT(AllocPhysMem); IMPORT(CeSetThreadPriority); IMPORT(GetLastError);
IMPORT(RasEnumDevicesW); IMPORT(RasEnumEntries); IMPORT(RasEnumConnections); IMPORT(RasGetConnectStatus);
IMPORT(RasGetEntryDialParams); IMPORT(RasDial); IMPORT(RasHangUp); IMPORT(CreateEventW); IMPORT(GetEventData);
IMPORT(WS2__WSAStartup); IMPORT(WS2__socket); IMPORT(WS2__connect); IMPORT(WS2__send); IMPORT(WS2__recv);
IMPORT(WS2__closesocket); IMPORT(WS2__gethostbyname); IMPORT(WS2__WSAGetLastError); IMPORT(WS2__setsockopt);

#define W 800
#define H 480
#define BH 100                       /* wysokość paska */
#define DU 0xfff80000u
#define R(o) (*(volatile u32 *)(DU + (o)))
#define DPPR 0x18
#define DPTSR 0x11004
#define PL(n, o) R((n) * 0x100 + (o))
#define MYPL 5                       /* w aucie widoczna jest tylko P5 */
#define MYNIB (0x8 | (MYPL - 1))
#define NSAVE 40

#define C_BG    0x0841
#define C_TEXT  0xe73c
#define C_GREY  0x9d14
#define C_CYAN  0x065f
#define C_AMBER 0xfd80
#define C_RED   0xf9c6

/* ---------------- drobiazgi ---------------- */
static int slen(const char *s) { int n = 0; while (s[n]) n++; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int whex(char *d, const unsigned char *p, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) { d[2 * i] = h[p[i] >> 4]; d[2 * i + 1] = h[p[i] & 15]; } return 2 * n; }
static int hexv(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
static u32 atou(const char *s) { u32 v = 0; while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0'); return v; }
static int sncmp(const char *a, const char *b, int n) { for (int i = 0; i < n; i++) if (a[i] != b[i]) return 1; return 0; }

/* ---------------- log ---------------- */
static char lb[4096]; static int ll; static u32 T0;
static void flush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\wba.log"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void logs(const char *s)
{
    char t[16]; int k = 0; t[k++] = '['; k += wdec(t + k, (CE0(GetTickCount) - T0) / 1000); t[k++] = 's'; t[k++] = ']'; t[k++] = ' ';
    int n = slen(s); if (ll + n + k + 2 > (int)sizeof(lb)) flush();
    for (int i = 0; i < k; i++) lb[ll++] = t[i];
    for (int i = 0; i < n && ll < (int)sizeof(lb) - 2; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}
static void logn(const char *s, u32 v) { char b[120]; int n = scpy(b, s); b[n++] = ' '; n += wdec(b + n, v); b[n] = 0; logs(b); }

/* ---------------- pliki ---------------- */
static int rdfile(const WCHAR *p, char *buf, int max)
{
    u32 f = CE(CreateFileW, U(p), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return -1;
    u32 got = 0; CE(ReadFile, f, U(buf), max - 1, U(&got), 0); CE(CloseHandle, f);
    buf[got] = 0; return (int)got;
}

/* ---------------- konfiguracja ---------------- */
static char cfg_host[64], cfg_path[64];
static u32 cfg_port = 80, cfg_every = 180, cfg_start = 90, cfg_test, cfg_polite = 120;
static unsigned char cfg_key[32]; static int cfg_haskey;
static int read_cfg(void)
{
    static char b[1024];
    if (rdfile(L"\\SystemSD\\wba.cfg", b, sizeof(b)) < 0) { logs("brak wba.cfg"); return 0; }
    cfg_path[0] = '/'; cfg_path[1] = 0;
    for (char *p = b; *p; ) {
        char *e = p; while (*e && *e != '\n' && *e != '\r') e++;
        char save = *e; *e = 0;
        char *v = p; while (*v && *v != '=') v++;
        if (*v == '=') {
            *v++ = 0;
            if (!sncmp(p, "host", 5)) { int n = 0; while (v[n] && n < 63) { cfg_host[n] = v[n]; n++; } cfg_host[n] = 0; }
            else if (!sncmp(p, "sciezka", 8)) { int n = 0; while (v[n] && n < 63) { cfg_path[n] = v[n]; n++; } cfg_path[n] = 0; }
            else if (!sncmp(p, "port", 5)) cfg_port = atou(v);
            else if (!sncmp(p, "co_ile", 7)) cfg_every = atou(v);
            else if (!sncmp(p, "start", 6)) cfg_start = atou(v);
            else if (!sncmp(p, "grzecznosc", 11)) cfg_polite = atou(v);
            else if (!sncmp(p, "test", 5)) cfg_test = atou(v);
            else if (!sncmp(p, "klucz", 6)) {
                int ok = 1; for (int i = 0; i < 32; i++) { int a = hexv(v[2 * i]), c = a < 0 ? -1 : hexv(v[2 * i + 1]); if (c < 0) { ok = 0; break; } cfg_key[i] = a * 16 + c; }
                cfg_haskey = ok;
            }
        }
        *e = save; p = e; while (*p == '\n' || *p == '\r') p++;
        for (char *q = b; q < p; q++) *q = 0;        /* klucz nie zostaje w buforze */
    }
    if (cfg_every < 30) cfg_every = 30;
    return cfg_test || (cfg_host[0] && cfg_haskey);
}

/* ---------------- ekran: pasek na płaszczyźnie P5 ---------------- */
static u32 fbphys; static volatile u16 *fb;
static volatile u32 g_want, g_visible, g_lost;
static u32 s8[NSAVE], sdptsr; static volatile u32 mydppr, navdppr;
static u32 strip_me(u32 v) { u32 o = 0; int k = 0; for (int i = 0; i < 8; i++) { u32 nb = (v >> (i * 4)) & 0xf; if (nb == MYNIB) continue; o |= nb << (k * 4); k++; } return o; }
static u32 with_me(u32 nav) { return (strip_me(nav) << 4) | MYNIB; }
static void plane_regs(void)
{
    static const u16 off[] = { 0x04, 0x10, 0x14, 0x18, 0x1c, 0x30, 0x34, 0x08, 0x90 };
    const u32 val[] = { W, W, BH, 0, 0, 0, 0, 0xff, 0 };
    for (int i = 0; i < 9; i++) if (PL(MYPL, off[i]) != val[i]) PL(MYPL, off[i]) = val[i];
    if (PL(MYPL, 0x20) != fbphys) PL(MYPL, 0x20) = fbphys;
    if (PL(MYPL, 0x00) != 0x4001) PL(MYPL, 0x00) = 0x4001;
}
static void plane_show(void)
{
    for (int i = 0; i < NSAVE; i++) s8[i] = PL(MYPL, i * 4);
    navdppr = strip_me(R(DPPR)); sdptsr = R(DPTSR);
    plane_regs();
    R(DPTSR) = sdptsr & ~(1u << (MYPL - 1));
    mydppr = with_me(navdppr); R(DPPR) = mydppr;
}
static void plane_hide(void)
{
    R(DPPR) = navdppr; R(DPTSR) = sdptsr;
    for (int i = NSAVE - 1; i >= 0; i--) PL(MYPL, i * 4) = s8[i];
}
static int p5_busy(void) { return (PL(MYPL, 0x00) & 0x3) != 0; }   /* włączona przez kogoś innego (ekran baterii) */
static u32 keeper(void *arg)
{
    CE(SetKMode, 1);
    for (;;) {
        if (g_want != g_visible) {
            if (g_want) { plane_show(); g_visible = 1; }
            else { g_visible = 0; if (!g_lost) plane_hide(); g_lost = 0; }
        }
        if (g_visible && !g_lost) {
            if (PL(MYPL, 0x20) != fbphys) { g_lost = 1; continue; }     /* P5 przejął ekran baterii: ustępujemy */
            u32 d = R(DPPR);
            if (d != mydppr) {
                u32 mask = 0;
                for (int i = 0; i < 8; i++) if (((d ^ mydppr) >> (i * 4)) & 0xf) mask |= 0xfu << (i * 4);
                navdppr = (navdppr & ~mask) | (d & mask);
                mydppr = with_me(navdppr); R(DPPR) = mydppr;
            }
            if (R(DPTSR) & (1u << (MYPL - 1))) R(DPTSR) &= ~(1u << (MYPL - 1));
            plane_regs();
        }
        CE(Sleep, g_visible ? 2 : 50);
    }
    return 0;
}

static void fill(int x, int y, int w, int h, u16 c)
{
    for (int j = y; j < y + h && j < BH; j++) { volatile u16 *p = fb + j * W + x; for (int i = 0; i < w && x + i < W; i++) p[i] = c; }
}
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
    if (c >= 0xf0) { c = '?'; p += 3; }
    else if (c >= 0xe0) { c = ((c & 15) << 12) | ((p[0] & 63) << 6) | (p[1] & 63); p += 2; }
    else if (c >= 0xc0) { c = ((c & 31) << 6) | (p[0] & 63); p += 1; }
    *s = (const char *)p; return c;
}
static int text(const font_t *f, int x, int y, const char *s, u16 fg, u16 bg, int xmax)
{
    while (*s) {
        const glyph_t *g = findg(f, utf8(&s));
        if (!g) { g = findg(f, '?'); if (!g) continue; }
        if (x + g->adv > xmax) break;
        const unsigned char *d = f->data + g->off; int k = 0;
        for (int j = 0; j < g->h; j++) {
            int yy = y + g->yo + j;
            for (int i = 0; i < g->w; i++, k++) {
                int a = (d[k >> 1] >> ((k & 1) * 4)) & 15, xx = x + g->xo + i;
                if (a && xx >= 0 && xx < W && yy >= 0 && yy < BH) fb[yy * W + xx] = a == 15 ? fg : blend(bg, fg, a);
            }
        }
        x += g->adv;
    }
    return x;
}
static void render(int poziom, const char *tytul, const char *tresc, int auto_)
{
    u16 c = poziom >= 2 ? C_RED : poziom == 1 ? C_AMBER : C_CYAN;
    fill(0, 0, W, BH, C_BG);
    fill(0, 0, 12, BH, c);
    fill(12, BH - 3, W - 12, 3, c);
    static const char *P[2][3] = { { "INFO · DOM", "UWAGA · DOM", "ALARM · DOM" }, { "INFO · AUTO", "UWAGA · AUTO", "ALARM · AUTO" } };
    text(&f13, 32, 10, P[auto_ ? 1 : 0][poziom >= 2 ? 2 : poziom], c, C_BG, W - 20);
    text(&f26m, 32, 30, tytul, C_TEXT, C_BG, W - 20);
    text(&f15, 32, 66, tresc, C_GREY, C_BG, W - 20);
}

/* ---------------- alerty ---------------- */
#define MAXA 8
typedef struct { char id[17]; int poziom, sek; char tytul[128], tresc[256]; } alert_t;
static alert_t q[MAXA]; static int nq;
static char shown[16][17]; static int nshown;          /* pokazane w tej jeździe */
static char confirm[200]; static int nconfirm;          /* do potwierdzenia w następnym zapytaniu */
static int was_shown(const char *id) { for (int i = 0; i < nshown; i++) { int k = 0; while (id[k] && id[k] == shown[i][k]) k++; if (!id[k] && !shown[i][k]) return 1; } return 0; }
static int queued(const char *id) { for (int i = 0; i < nq; i++) { int k = 0; while (id[k] && id[k] == q[i].id[k]) k++; if (!id[k] && !q[i].id[k]) return 1; } return 0; }

/* treść: "T <unix>\n" + "A id\tpoziom\tsek\ttytuł\ttekst\n" */
static void parse(char *p)
{
    while (*p) {
        char *e = p; while (*e && *e != '\n') e++;
        char save = *e; *e = 0;
        if (p[0] == 'T' && p[1] == ' ') logn("czas HA", atou(p + 2));
        else if (p[0] == 'A' && p[1] == ' ' && nq < MAXA) {
            char *f[5]; int nf = 0; f[nf++] = p + 2;
            for (char *x = p + 2; *x && nf < 5; x++) if (*x == '\t') { *x = 0; f[nf++] = x + 1; }
            if (nf == 5 && slen(f[0]) <= 16 && !was_shown(f[0]) && !queued(f[0])) {
                alert_t *a = &q[nq++];
                int k = 0; while (f[0][k]) { a->id[k] = f[0][k]; k++; } a->id[k] = 0;
                a->poziom = atou(f[1]); a->sek = atou(f[2]); if (a->sek < 3) a->sek = 3; if (a->sek > 120) a->sek = 120;
                k = 0; while (f[3][k] && k < 127) { a->tytul[k] = f[3][k]; k++; } a->tytul[k] = 0;
                k = 0; while (f[4][k] && k < 255) { a->tresc[k] = f[4][k]; k++; } a->tresc[k] = 0;
                char b[60]; int n = scpy(b, "nowy alert "); n += scpy(b + n, a->id); b[n] = 0; logs(b);
            }
        }
        *e = save; p = e; if (*p) p++;
    }
}

/* ---------------- akumulator 12 V (lokalne, z wb_leafspy) ---------------- */
static u32 ev12a, ev12d, seq12, aku_ha = 1;
static int wvolt(char *d, u32 v16)                 /* 1/16 V -> "11,6 V" */
{
    u32 dv = (v16 * 100 + 8) / 16; int n = wdec(d, dv / 100); d[n++] = ',';
    u32 f = dv % 100; d[n++] = '0' + f / 10; d[n++] = '0' + f % 10; n += scpy(d + n, " V"); d[n] = 0; return n;
}
static void lokalne(void)
{
    if (!ev12a) { ev12a = CE(CreateEventW, 0, 1, 0, U(L"WB12V_ALERT")); ev12d = CE(CreateEventW, 0, 1, 0, U(L"WB12V_DANE")); }
    if (!ev12a) return;
    u32 d = CE(GetEventData, ev12a), s = d >> 16, kod = (d >> 8) & 0xff, v = d & 0xff;
    if (!d || s == seq12) return;
    seq12 = s;
    if (nq >= MAXA) nq = MAXA - 1;
    for (int i = nq; i > 0; i--) q[i] = q[i - 1];      /* na początek kolejki */
    nq++;
    alert_t *a = &q[0];
    char vt[16]; wvolt(vt, v);
    const char *t = "Akumulator 12 V", *x1 = "", *x2 = "";
    a->poziom = 2; a->sek = 25;
    switch (kod) {
    case 1: t = "Akumulator 12 V słaby"; x1 = "Przed READY "; x2 = ". Sprawdź go albo doładuj prostownikiem."; a->poziom = 1; a->sek = 15; break;
    case 2: t = "Akumulator 12 V rozładowany"; x1 = "Przed READY tylko "; x2 = ". Następny start może się nie udać."; break;
    case 4: t = "12 V: przetwornica nie ładuje"; x1 = "W READY najwyżej "; x2 = " (powinno być ponad 13,2 V). Auto może stanąć."; break;
    case 8: t = "12 V za niskie w READY"; x1 = "Teraz "; x2 = ". Duży pobór albo słabnie przetwornica DC-DC."; break;
    case 16: t = "12 V: za wysokie napięcie"; x1 = "Teraz "; x2 = ". Sprawdź przetwornicę i akumulator."; break;
    }
    int n = scpy(a->id, "!12v-"); n += wdec(a->id + n, kod); a->id[n] = 0;
    n = scpy(a->tytul, t); a->tytul[n] = 0;
    n = scpy(a->tresc, x1); n += scpy(a->tresc + n, vt); n += scpy(a->tresc + n, x2); a->tresc[n] = 0;
    for (int i = 0; i < nshown; i++) if (!sncmp(shown[i], a->id, slen(a->id) + 1)) { for (int j = 0; j < nq - 1; j++) q[j] = q[j + 1]; nq--; return; }
    char b[40]; n = scpy(b, "lokalny alert "); n += scpy(b + n, a->id); b[n] = 0; logs(b);
}
static u32 aku_dane(void) { return ev12d ? CE(GetEventData, ev12d) : 0; }

/* ---------------- sieć ---------------- */
#define RAS_CONNECTED 0x2000
static unsigned char rx[8192];
static u32 boot_ctr, seq;
static u32 t_foreign, t_lastdiag, n_dialerr;        /* ostatnie cudze połączenie, diagnostyka, błędy */
static void wname(char *b, int *n, const WCHAR *w, int max)
{
    for (int k = 0; k < max && w[k] && *n < 110; k++) b[(*n)++] = w[k] < 128 ? (char)w[k] : '?';
}
static void diag_ras(void)                          /* urządzenia i połączenia RAS do logu (co najwyżej co 10 min) */
{
    u32 now = CE0(GetTickCount);
    if (t_lastdiag && now - t_lastdiag < 600000) return;
    t_lastdiag = now;
    static u32 dev[(4 + 34 + 258) / 4 * 6 + 4]; u32 cb = sizeof(dev), cnt = 0;   /* RASDEVINFOW: 4 + 17*2 + 129*2 B */
    dev[0] = 4 + 34 + 258;
    u32 r = CE(RasEnumDevicesW, U(dev), U(&cb), U(&cnt));
    logn("  RAS urzadzenia", r ? 1000000 + r : cnt);
    for (u32 i = 0; !r && i < cnt && i < 6; i++) {
        const char *e = (const char *)dev + i * (4 + 34 + 258);
        char b[120]; int n = scpy(b, "    "); wname(b, &n, (const WCHAR *)(e + 4), 16); b[n++] = ' ';
        wname(b, &n, (const WCHAR *)(e + 38), 40); b[n] = 0; logs(b);
    }
    static u32 con[52 / 4 * 8]; cb = sizeof(con); cnt = 0; con[0] = 52;
    r = CE(RasEnumConnections, U(con), U(&cb), U(&cnt));
    logn("  RAS polaczenia", r ? 1000000 + r : cnt);
}
static u32 net_up(u32 *ours)
{
    static u32 con[52 / 4 * 8]; u32 cb = sizeof(con), cnt = 0; *ours = 0;
    con[0] = 52;
    if (!CE(RasEnumConnections, U(con), U(&cb), U(&cnt)))
        for (u32 i = 0; i < cnt && i < 8; i++) {
            static u32 st[304 / 4]; st[0] = 304;
            if (!CE(RasGetConnectStatus, con[i * 13 + 1], U(st)) && st[1] == RAS_CONNECTED) {
                char b[80]; int n = scpy(b, "cudze polaczenie "); wname(b, &n, (const WCHAR *)&con[i * 13 + 2], 20); b[n] = 0; logs(b);
                t_foreign = CE0(GetTickCount);
                return con[i * 13 + 1];                 /* używamy, nie rozłączamy */
            }
        }
    if (t_foreign && CE0(GetTickCount) - t_foreign < cfg_polite * 1000) {
        logs("CARWINGS niedawno polaczony - czekam"); return 0;
    }
    static u32 ent[48 / 4 * 4]; ent[0] = 48; cb = sizeof(ent); cnt = 0;
    if (CE(RasEnumEntries, 0, 0, U(ent), U(&cb), U(&cnt)) || !cnt) { logs("brak wpisu RAS"); diag_ras(); return 0; }
    static u32 dp[1464 / 4]; for (u32 k = 0; k < 1464 / 4; k++) dp[k] = 0;
    dp[0] = 1464; WCHAR *w = (WCHAR *)((char *)dp + 4); const WCHAR *nm = (const WCHAR *)((char *)ent + 4);
    for (int k = 0; k < 20 && nm[k]; k++) w[k] = nm[k];
    u32 pw = 0; CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
    u32 t = CE0(GetTickCount), h = 0, r = CE(RasDial, 0, 0, U(dp), 0, 0, U(&h));
    if (r) { logn("RasDial blad", r); if (h) CE(RasHangUp, h); n_dialerr++; diag_ras(); return 0; }
    logn("RasDial ms", CE0(GetTickCount) - t);
    n_dialerr = 0;
    *ours = 1; return h;
}
static u32 resolve(const char *host)
{
    u32 a = 0, part = 0, dots = 0; const char *p = host;           /* adres IP wprost */
    for (; *p; p++) { if (*p == '.') { a |= part << (dots * 8); part = 0; dots++; } else if (*p >= '0' && *p <= '9') part = part * 10 + (*p - '0'); else break; }
    if (!*p && dots == 3) return a | (part << 24);
    u32 he = CE(WS2__gethostbyname, U(host));
    if (!he) { logn("DNS blad", CE0(WS2__WSAGetLastError)); return 0; }
    u32 *list = *(u32 **)(he + 12);
    return list && list[0] ? *(u32 *)list[0] : 0;
}
/* jedno zapytanie; 1 = odpowiedź poprawna (nawet bez alertów) */
static int poll_once(void)
{
    unsigned char nonce[12], tag[16];
    u32 t = CE0(GetTickCount); seq++;
    for (int i = 0; i < 4; i++) { nonce[i] = boot_ctr >> (8 * i); nonce[4 + i] = t >> (8 * i); nonce[8 + i] = seq >> (8 * i); }
    char nh[25]; whex(nh, nonce, 12); nh[24] = 0;
    static char aad[260]; int an = scpy(aad, "LA1q|"); an += scpy(aad + an, nh); aad[an++] = '|';
    for (int i = 0; i < nconfirm; i++) aad[an++] = confirm[i];
    char ah[9]; u32 ad = aku_ha ? aku_dane() : 0;
    if (ad) { unsigned char ab[4] = { ad >> 24, ad >> 16, ad >> 8, ad }; whex(ah, ab, 4); ah[8] = 0; an += scpy(aad + an, "|a="); an += scpy(aad + an, ah); }
    aead_seal(cfg_key, nonce, (unsigned char *)aad, an, 0, 0, tag);
    static char req[600]; int n = scpy(req, "GET "); n += scpy(req + n, cfg_path);
    n += scpy(req + n, "?v=1&n="); n += scpy(req + n, nh); n += scpy(req + n, "&s=");
    for (int i = 0; i < nconfirm; i++) req[n++] = confirm[i];
    if (ad) { n += scpy(req + n, "&a="); n += scpy(req + n, ah); }
    n += scpy(req + n, "&m="); n += whex(req + n, tag, 16);
    n += scpy(req + n, " HTTP/1.0\r\nHost: "); n += scpy(req + n, cfg_host);
    n += scpy(req + n, "\r\nUser-Agent: leafmod-alerty/1\r\nConnection: close\r\n\r\n");

    u32 addr = resolve(cfg_host); if (!addr) return 0;
    u32 s = CE(WS2__socket, 2, 1, 6);
    u32 tv = 20000; CE(WS2__setsockopt, s, 0xFFFF, 0x1006, U(&tv), 4); CE(WS2__setsockopt, s, 0xFFFF, 0x1005, U(&tv), 4);
    u16 sa[8]; for (int i = 0; i < 8; i++) sa[i] = 0;
    sa[0] = 2; sa[1] = (u16)(((cfg_port & 0xff) << 8) | (cfg_port >> 8)); sa[2] = addr & 0xFFFF; sa[3] = addr >> 16;
    if (CE(WS2__connect, s, U(sa), 16)) { logn("connect blad", CE0(WS2__WSAGetLastError)); CE(WS2__closesocket, s); return 0; }
    CE(WS2__send, s, U(req), n, 0);
    int tot = 0;
    for (;;) { int k = (int)CE(WS2__recv, s, U(rx + tot), sizeof(rx) - 1 - tot, 0); if (k <= 0) break; tot += k; if (tot >= (int)sizeof(rx) - 1) break; }
    CE(WS2__closesocket, s);
    rx[tot] = 0;
    if (tot < 12 || sncmp((char *)rx, "HTTP/1.", 7) || sncmp((char *)rx + 9, "200", 3)) {
        char b[40]; int m = scpy(b, "HTTP odpowiedz: "); for (int i = 9; i < 12 && i < tot; i++) b[m++] = rx[i]; b[m] = 0; logs(tot ? b : "HTTP brak odpowiedzi");
        if (ad && tot >= 12 && !sncmp((char *)rx + 9, "404", 3)) { aku_ha = 0; logs("HA nie zna a= (stary leaf_alerty?) - dalej bez danych 12 V"); return poll_once(); }
        return 0;
    }
    int body = 0; for (int i = 0; i + 3 < tot; i++) if (rx[i] == '\r' && rx[i + 1] == '\n' && rx[i + 2] == '\r' && rx[i + 3] == '\n') { body = i + 4; break; }
    int bl = tot - body;
    if (!body || bl < 28) { logs("odpowiedz za krotka"); return 0; }
    unsigned char *ns = rx + body, *ct = rx + body + 12; int cn = bl - 28;
    unsigned char raad[17]; scpy((char *)raad, "LA1r|"); for (int i = 0; i < 12; i++) raad[5 + i] = nonce[i];
    if (!aead_open(cfg_key, ns, raad, 17, ct, cn, ct + cn)) { logs("odpowiedz: zly tag"); return 0; }
    ct[cn] = 0;
    nconfirm = 0;                          /* HA przyjęło potwierdzenia */
    parse((char *)ct);
    for (int i = 0; i < cn; i++) ct[i] = 0;
    return 1;
}
static void poll_test(void)
{
    static char b[2048];
    if (rdfile(L"\\SystemSD\\wba_test.txt", b, sizeof(b)) > 0) { logs("test: wba_test.txt"); parse(b); }
}

/* ---------------- pokaz ---------------- */
static void show_next(void)
{
    if (!nq) return;
    if (p5_busy() && !g_visible) return;              /* ekran baterii otwarty: poczekaj */
    alert_t a = q[0];
    for (int i = 1; i < nq; i++) q[i - 1] = q[i];
    nq--;
    render(a.poziom, a.tytul, a.tresc, a.id[0] == '!');
    g_want = 1;
    char b[60]; int n = scpy(b, "pokaz "); n += scpy(b + n, a.id); b[n] = 0; logs(b); flush();
    for (u32 t0 = CE0(GetTickCount); CE0(GetTickCount) - t0 < (u32)a.sek * 1000 && !g_lost; ) CE(Sleep, 200);
    g_want = 0;
    while (g_visible) CE(Sleep, 20);
    if (nshown < 16) { int k = 0; while (a.id[k]) { shown[nshown][k] = a.id[k]; k++; } shown[nshown][k] = 0; nshown++; }
    int k = slen(a.id);
    if (a.id[0] != '!' && nconfirm + k + 1 < (int)sizeof(confirm)) { if (nconfirm) confirm[nconfirm++] = ','; for (int i = 0; i < k; i++) confirm[nconfirm++] = a.id[i]; }
    CE(Sleep, 1500);
}

static void *g_self;
static u32 worker(void *arg)
{
    T0 = CE0(GetTickCount);
    CE(SetKMode, 1);
    { static char old[8]; u32 f = CE(CreateFileW, U(L"\\SystemSD\\wba.log"), 0x80000000, 1, 0, 3, 0x80, 0);
      if (f != 0xFFFFFFFF) { u32 sz = CE(GetFileSize, f, 0); CE(CloseHandle, f);
        if (sz > 65536) { f = CE(CreateFileW, U(L"\\SystemSD\\wba.log"), 0x40000000, 0, 0, 2, 0x80, 0); if (f != 0xFFFFFFFF) CE(CloseHandle, f); } } (void)old; }
    u16 st[8]; CE(GetLocalTime, U(st));
    { char b[80]; int n = scpy(b, "=== wba start "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-'; n += wdec(b + n, st[3]);
      b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); b[n] = 0; logs(b); }
    /* licznik rozruchów - część nonce (nie może się powtórzyć dla klucza) */
    { char b[16]; if (rdfile(L"\\SystemSD\\wba.cnt", b, sizeof(b)) > 0) boot_ctr = atou(b); boot_ctr++;
      int n = wdec(b, boot_ctr); u32 f = CE(CreateFileW, U(L"\\SystemSD\\wba.cnt"), 0x40000000, 0, 0, 2, 0x80, 0);
      if (f != 0xFFFFFFFF) { u32 wr; CE(WriteFile, f, U(b), n, U(&wr), 0); CE(CloseHandle, f); } else boot_ctr ^= CE0(GetTickCount); }
    int siec = read_cfg();
    if (!siec) logs("konfiguracja niepelna - tylko lokalne alerty (12 V)");
    else { logn("co_ile s", cfg_every); if (cfg_test) logs("TRYB TESTOWY"); }
    u32 phys = 0, va = CE(AllocPhysMem, W * BH * 2, 0x04 | 0x200, 0, 0, U(&phys));
    if (!va || !phys) { logs("AllocPhysMem blad"); flush(); return 0; }
    fbphys = phys & 0x1ffffff0u; fb = (volatile u16 *)(0xa0000000u | fbphys);
    if (!(PL(1, 0x10) == W && PL(1, 0x14) == H)) { logs("DU: inny uklad ekranu - koniec"); flush(); return 0; }
    u32 h = CE(CreateThread, 0, 0, U(keeper), 0, 0, 0);
    if (h) { CE(CeSetThreadPriority, h, 150); CE(CloseHandle, h); }
    if (siec && !cfg_test) { static u32 wsa[100]; CE(WS2__WSAStartup, 0x0202, U(wsa)); }
    flush();
    for (u32 t0 = CE0(GetTickCount); !siec || CE0(GetTickCount) - t0 < cfg_start * 1000; ) {   /* bez sieci: tu zostajemy */
        CE(Sleep, 1000);
        lokalne();
        if (nq && !p5_busy()) { show_next(); flush(); }
    }
    for (;;) {
        if (cfg_test) poll_test();
        else {
            u32 ours = 0, hc = net_up(&ours);
            if (hc) {
                int ok = poll_once();
                logs(ok ? "zapytanie ok" : "zapytanie nieudane");
                if (ours) { CE(RasHangUp, hc); CE(Sleep, 3000); }
            }
        }
        flush();
        while (nq) { show_next(); if (nq && p5_busy() && !g_visible) break; }
        flush();
        u32 odstep = cfg_every;                       /* po błędach RasDial: 2x, 4x... (do 30 min) */
        for (u32 k = 0; k < n_dialerr && k < 4 && odstep < 1800; k++) odstep *= 2;
        if (odstep > 1800 && cfg_every <= 1800) odstep = 1800;
        if (!cfg_test) {                               /* losowe przesunięcie ±15%: nie trafiamy stale w CARWINGS */
            u32 los = (CE0(GetTickCount) * 2654435761u) >> 16;
            odstep = odstep * 85 / 100 + los % (odstep * 30 / 100 + 1);
        }
        if (n_dialerr) logn("nastepna proba za s", odstep);
        for (u32 t0 = CE0(GetTickCount); CE0(GetTickCount) - t0 < odstep * 1000; ) {
            CE(Sleep, 1000);
            lokalne();
            if (nq && !p5_busy()) show_next();       /* zaległy alert po zamknięciu ekranu baterii */
        }
        if (cfg_test) cfg_every = 0x7fffffff / 1000;  /* test: tylko raz */
    }
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
